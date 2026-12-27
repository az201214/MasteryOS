"""
Gemini Misconception Diagnosis, Multi-Turn Socratic Tutoring, and Reassessment Service
using the official google-genai SDK. Never falls back to fabricated AI responses.
"""
import copy
import difflib
import logging
import re
from typing import Any, Dict, List, Literal, Optional, Type, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import is_api_key_configured, settings
from app.core.user_api_key import get_user_gemini_api_key
from app.schemas.decision import (
    GeneratedReassessment,
    MisconceptionDiagnosis,
    ReassessmentEvaluation,
    SocraticTutorResponse,
)

logger = logging.getLogger(__name__)

_OPENAI_CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"
_OPENAI_STRICT_UNSUPPORTED_KEYWORDS = {
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "pattern",
    "default",
}
UNCERTAINTY_CONFIDENCE_THRESHOLD = 0.6
_SchemaT = TypeVar("_SchemaT", bound=BaseModel)

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "to", "of",
    "in", "on", "for", "and", "or", "but", "you", "your", "what", "which",
    "who", "how", "do", "does", "did", "when", "where", "if", "that", "this",
    "these", "those", "with", "by", "at", "as", "from", "it", "its", "will",
    "would", "should", "could", "can", "may", "might",
}


class GeminiServiceError(Exception):
    """Base transparent error raised when Gemini service cannot complete a request."""

    status_code: int = 502
    public_message: str = "Gemini service is unavailable."

    def __init__(self, message: Optional[str] = None, status_code: Optional[int] = None):
        if status_code is not None:
            self.status_code = status_code
        if message is not None:
            self.public_message = message
        super().__init__(self.public_message)


class GeminiConfigError(GeminiServiceError):
    status_code = 503
    public_message = "Gemini service is unavailable: GEMINI_API_KEY is not configured."


class GeminiTimeoutError(GeminiServiceError):
    status_code = 504
    public_message = "Gemini request timed out. Please retry."


class GeminiMalformedResponseError(GeminiServiceError):
    status_code = 502
    public_message = "Gemini returned a malformed or invalid structured payload."


class GeminiDuplicateQuestionError(GeminiServiceError):
    status_code = 502
    public_message = "Generated reassessment question was insufficiently different from existing questions."


class GeminiUnalignedQuestionError(GeminiServiceError):
    status_code = 502
    public_message = "Generated reassessment question did not align with the supplied learning objective."


class GeminiAPIError(GeminiServiceError):
    status_code = 502
    public_message = "Gemini request failed due to an upstream API error."


class _GeminiDiagnosisOutput(BaseModel):
    """Strict schema requested from Gemini for P1 diagnosis."""

    model_config = ConfigDict(extra="forbid")

    correctness_assessment: Literal["correct", "incorrect", "uncertain"]
    identified_misconception: str = Field(..., min_length=1, max_length=300)
    reasoning_explanation: str = Field(..., min_length=1, max_length=1000)
    confidence: float = Field(..., ge=0.0, le=1.0, allow_inf_nan=False)
    uncertainty_reason: Optional[str] = Field(default=None, max_length=400)
    evidence_quote: Optional[str] = Field(default=None, max_length=400)
    socratic_hint: str = Field(..., min_length=1, max_length=600)


class _GeminiTutorOutput(BaseModel):
    """Strict schema requested from Gemini for P2 multi-turn Socratic tutoring."""

    model_config = ConfigDict(extra="forbid")

    tutor_message: str = Field(..., min_length=1, max_length=1200)
    targeted_hint: str = Field(..., min_length=1, max_length=500)
    scaffolding_level: int = Field(..., ge=1, le=3)
    response_classification: Literal[
        "correct_understanding",
        "misconception",
        "uncertain",
        "irrelevant",
        "answer_request",
    ]
    understanding_progressing: bool
    evidence_quote: Optional[str] = Field(default=None, max_length=400)


class _GeminiReassessmentQuestionOutput(BaseModel):
    """Strict schema requested from Gemini for P3 reassessment generation."""

    model_config = ConfigDict(extra="forbid")

    new_context: str = Field(..., min_length=20, max_length=1200)
    new_question: str = Field(..., min_length=15, max_length=600)
    expected_answer: str = Field(..., min_length=15, max_length=1000)
    expected_concept: str = Field(..., min_length=5, max_length=300)
    preserves_learning_objective: bool
    conceptual_equivalence_rationale: str = Field(..., min_length=10, max_length=600)
    evidence_quote: Optional[str] = Field(default=None, max_length=400)


class _GeminiReassessmentEvalOutput(BaseModel):
    """Strict schema requested from Gemini for P3 reassessment evaluation."""

    model_config = ConfigDict(extra="forbid")

    evaluation_outcome: Literal[
        "demonstrated",
        "partially_correct",
        "uncertain",
        "incorrect",
    ]
    misconception_corrected: bool
    conceptual_reasoning_valid: bool
    evaluation_explanation: str = Field(..., min_length=1, max_length=1000)
    ai_confidence: float = Field(..., ge=0.0, le=1.0, allow_inf_nan=False)
    evidence_quote: Optional[str] = Field(default=None, max_length=400)
    feedback_message: str = Field(..., min_length=1, max_length=800)


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def _content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def is_question_sufficiently_different(
    *,
    original_context: str,
    original_question: str,
    new_context: str,
    new_question: str,
    prior_questions: Optional[List[str]] = None,
) -> bool:
    """
    Duplicate-detection heuristic ONLY (not proof of conceptual alignment).
    Rejects exact duplicates or superficial paraphrases of the original or prior questions.
    """
    norm_new_q = _normalize_whitespace(new_question)
    norm_new_full = _normalize_whitespace(f"{new_context} {new_question}")

    comparisons = [
        (_normalize_whitespace(original_question), _normalize_whitespace(f"{original_context} {original_question}")),
    ]
    for pq in prior_questions or []:
        norm_pq = _normalize_whitespace(pq)
        if norm_pq:
            comparisons.append((norm_pq, norm_pq))

    new_q_tokens = _content_tokens(new_question)
    new_full_tokens = _content_tokens(f"{new_context} {new_question}")

    for ref_q, ref_full in comparisons:
        if norm_new_q == ref_q or norm_new_full == ref_full:
            return False
        if difflib.SequenceMatcher(None, norm_new_q, ref_q).ratio() >= 0.72:
            return False
        if difflib.SequenceMatcher(None, norm_new_full, ref_full).ratio() >= 0.72:
            return False

        ref_q_tokens = _content_tokens(ref_q)
        if new_q_tokens and ref_q_tokens:
            q_jaccard = len(new_q_tokens & ref_q_tokens) / len(new_q_tokens | ref_q_tokens)
            if q_jaccard >= 0.55:
                return False

        ref_full_tokens = _content_tokens(ref_full)
        if new_full_tokens and ref_full_tokens:
            full_jaccard = len(new_full_tokens & ref_full_tokens) / len(new_full_tokens | ref_full_tokens)
            if full_jaccard >= 0.55:
                return False

    return True


def is_conceptually_aligned(
    *,
    learning_material: str,
    original_expected_answer: str,
    target_concept: str,
    preserves_learning_objective: bool,
    expected_concept: str,
    conceptual_equivalence_rationale: str,
    new_context: str,
    new_question: str,
    new_expected_answer: str,
    evidence_verified: bool,
) -> bool:
    """
    Verify that a generated reassessment question preserves the learning objective
    and aligns conceptually with the supplied learning material.
    """
    if not preserves_learning_objective or not evidence_verified:
        return False

    reference_tokens = _content_tokens(
        f"{learning_material} {original_expected_answer} {target_concept}"
    )
    concept_tokens = _content_tokens(f"{expected_concept} {conceptual_equivalence_rationale}")
    transfer_tokens = _content_tokens(f"{new_context} {new_question} {new_expected_answer}")

    if not reference_tokens or not concept_tokens or not transfer_tokens:
        return False

    concept_overlap = len(reference_tokens & concept_tokens)
    transfer_overlap = len(reference_tokens & transfer_tokens)
    return concept_overlap >= 1 and transfer_overlap >= 2


_MAX_EVIDENCE_ELLIPSES = 2
_MIN_EVIDENCE_SEGMENT_TOKENS = 3
_MAX_EVIDENCE_GAP_TOKENS = 25
_MIN_EVIDENCE_ALNUM_CHARS = 8
_TOKEN_SPAN_RE = re.compile(
    r"(?:(?<=^)|(?<=[\s(\[{\"'“‘,:;=<>]))-\d+(?:\.\d+)?"
    r"|[A-Za-z]+\d+(?:[.-]\d+)+"
    r"|\d+(?:\.\d+)+"
    r"|\d+(?:-\d+)+"
    r"|[A-Za-z0-9]+"
)
_SENTENCE_OR_PARA_RE = re.compile(r"[.!?](?=[\s\"'”’)\]]|$)|\n\s*\n")
_OUTER_QUOTE_CHARS = set("\"'“”‘’`")
_DASH_TRANSLATION = str.maketrans({"–": "-", "—": "-", "−": "-", "‑": "-"})
_POLARITY_GAP_TOKENS = {
    "not",
    "never",
    "no",
    "none",
    "nothing",
    "nowhere",
    "nobody",
    "neither",
    "nor",
    "without",
    "unless",
    "until",
    "except",
    "excepting",
    "excluding",
    "only",
    "however",
    "nevertheless",
    "nonetheless",
    "but",
    "although",
    "though",
    "instead",
    "prohibited",
    "prohibit",
    "prohibits",
    "forbidden",
    "forbid",
    "forbids",
    "avoid",
    "avoids",
    "avoided",
    "hardly",
    "scarcely",
    "barely",
    "rarely",
    "seldom",
    "cannot",
    "must",
    "may",
}
_NEGATED_CONTRACTION_RE = re.compile(
    r"\b(?:can't|don't|doesn't|didn't|won't|isn't|aren't|wasn't|weren't|shouldn't|couldn't|wouldn't|mustn't|needn't|haven't|hasn't|hadn't)\b",
    re.IGNORECASE,
)


def _split_on_ellipses(text: str) -> List[str]:
    """Deterministically split text on '...', '…', or '. . .' in strictly linear O(n) time."""
    segments: List[str] = []
    seg_start = 0
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]
        if ch == "…":
            segments.append(text[seg_start:i].strip())
            i += 1
            seg_start = i
            continue

        if ch == ".":
            # 1. Contiguous ellipsis ('...' or more)
            j = i
            while j < n and text[j] == ".":
                j += 1
            if j - i >= 3:
                segments.append(text[seg_start:i].strip())
                i = j
                seg_start = i
                continue

            # 2. Spaced 3-dot ellipsis ('. . .') with bounded spaces (<= 3 spaces per gap)
            p = i + 1
            spaces_1 = 0
            while p < n and text[p] == " " and spaces_1 < 3:
                p += 1
                spaces_1 += 1
            if spaces_1 >= 1 and p < n and text[p] == ".":
                p += 1
                spaces_2 = 0
                while p < n and text[p] == " " and spaces_2 < 3:
                    p += 1
                    spaces_2 += 1
                if spaces_2 >= 1 and p < n and text[p] == ".":
                    segments.append(text[seg_start:i].strip())
                    i = p + 1
                    seg_start = i
                    continue

        i += 1

    segments.append(text[seg_start:].strip())
    return segments


def _clean_outer_evidence_quote(quote: str) -> str:
    """Strip outer whitespace, wrapping quotes/backticks, and leading/trailing ellipses in O(n) time."""
    text = quote or ""
    left = 0
    right = len(text)

    while left < right:
        changed = False
        while left < right and (text[left].isspace() or text[left] in _OUTER_QUOTE_CHARS):
            left += 1
            changed = True
        if left < right and text[left] == "…":
            left += 1
            changed = True
        elif left < right and text[left] == ".":
            probe = left
            dots = 0
            last_dot = left
            while probe < right and (text[probe] == "." or text[probe].isspace()):
                if text[probe] == ".":
                    dots += 1
                    last_dot = probe
                probe += 1
            if dots >= 3:
                left = last_dot + 1
                changed = True

        while left < right and (text[right - 1].isspace() or text[right - 1] in _OUTER_QUOTE_CHARS):
            right -= 1
            changed = True
        if left < right and text[right - 1] == "…":
            right -= 1
            changed = True
        elif left < right and text[right - 1] == ".":
            probe = right - 1
            dots = 0
            first_dot = right - 1
            while probe >= left and (text[probe] == "." or text[probe].isspace()):
                if text[probe] == ".":
                    dots += 1
                    first_dot = probe
                probe -= 1
            if dots >= 3:
                right = first_dot
                changed = True

        if not changed:
            break

    return text[left:right]


def _tokenize_with_spans(text: str) -> List[tuple[str, int, int]]:
    """
    Tokenize text into ordered lowercase tokens preserving decimals, hyphenated numbers,
    stopwords, and negations, with exact offsets in the original un-lowercased source text.
    """
    normalized = (text or "").translate(_DASH_TRANSLATION)
    return [(m.group(0).lower(), m.start(), m.end()) for m in _TOKEN_SPAN_RE.finditer(normalized)]


def _boundary_kind(gap_text: str) -> Optional[str]:
    """Return strong boundary marker ('?', '!', or '.') if gap crosses a sentence or paragraph boundary."""
    if not gap_text:
        return None
    if "?" in gap_text:
        return "?"
    if "!" in gap_text:
        return "!"
    if _SENTENCE_OR_PARA_RE.search(gap_text):
        return "."
    return None


def _segment_punctuation_matches(
    seg_text: str,
    seg_tokens: List[tuple[str, int, int]],
    learning_material: str,
    material_tokens: List[tuple[str, int, int]],
    start_idx: int,
) -> bool:
    """Ensure sentence/paragraph boundaries within a segment match identically between quote and material."""
    for offset in range(len(seg_tokens) - 1):
        q_gap = seg_text[seg_tokens[offset][2] : seg_tokens[offset + 1][1]]
        m_gap = learning_material[
            material_tokens[start_idx + offset][2] : material_tokens[start_idx + offset + 1][1]
        ]
        if _boundary_kind(q_gap) != _boundary_kind(m_gap):
            return False
    return True


def verify_evidence_quote(quote: Optional[str], learning_material: Optional[str]) -> tuple[Optional[str], bool]:
    """
    Verify that an evidence quote is genuinely grounded in the supplied learning material
    using exact contiguous ordered token-span matching (preserving decimals, punctuation
    boundaries, stopwords, and negations) with bounded same-sentence ellipsis support,
    and extract canonical verbatim spans from learning_material.
    """
    if not quote or not learning_material:
        return None, False

    cleaned_quote = _clean_outer_evidence_quote(quote)
    if not cleaned_quote:
        return None, False

    raw_segments = _split_on_ellipses(cleaned_quote)
    if len(raw_segments) - 1 > _MAX_EVIDENCE_ELLIPSES:
        return None, False

    segment_token_spans: List[List[tuple[str, int, int]]] = []
    segment_words_list: List[List[str]] = []
    for seg in raw_segments:
        token_spans = _tokenize_with_spans(seg)
        if len(token_spans) < _MIN_EVIDENCE_SEGMENT_TOKENS:
            return None, False
        segment_token_spans.append(token_spans)
        segment_words_list.append([tok for tok, _, _ in token_spans])

    total_alnum_chars = sum(len(tok) for words in segment_words_list for tok in words)
    if total_alnum_chars < _MIN_EVIDENCE_ALNUM_CHARS:
        return None, False

    material_tokens = _tokenize_with_spans(learning_material)
    material_words = [tok for tok, _, _ in material_tokens]

    candidate_positions: List[List[int]] = []
    for seg_text, seg_spans, seg_words in zip(raw_segments, segment_token_spans, segment_words_list):
        seg_len = len(seg_words)
        matches = [
            idx
            for idx in range(0, len(material_words) - seg_len + 1)
            if material_words[idx : idx + seg_len] == seg_words
            and _segment_punctuation_matches(seg_text, seg_spans, learning_material, material_tokens, idx)
        ]
        if not matches:
            return None, False
        candidate_positions.append(matches)

    def _gap_is_safe(prev_end: int, next_start: int) -> bool:
        if next_start - prev_end > _MAX_EVIDENCE_GAP_TOKENS:
            return False
        skipped_words = material_words[prev_end:next_start]
        if any(tok in _POLARITY_GAP_TOKENS for tok in skipped_words):
            return False
        gap_text = learning_material[
            material_tokens[prev_end - 1][2] : material_tokens[next_start][1]
        ]
        if _boundary_kind(gap_text) is not None:
            return False
        if _NEGATED_CONTRACTION_RE.search(gap_text):
            return False
        return True

    def _find_ordered_chain(seg_idx: int, prev_end: Optional[int]) -> Optional[List[int]]:
        if seg_idx == len(candidate_positions):
            return []
        seg_len = len(segment_words_list[seg_idx])
        for start_idx in candidate_positions[seg_idx]:
            if prev_end is not None:
                if start_idx < prev_end:
                    continue
                if start_idx - prev_end > _MAX_EVIDENCE_GAP_TOKENS:
                    break
                if not _gap_is_safe(prev_end, start_idx):
                    continue
            rest = _find_ordered_chain(seg_idx + 1, start_idx + seg_len)
            if rest is not None:
                return [start_idx] + rest
        return None

    chosen_starts = _find_ordered_chain(0, None)
    if chosen_starts is None:
        return None, False

    canonical_spans = [
        learning_material[
            material_tokens[start_idx][1] : material_tokens[start_idx + len(seg_words) - 1][2]
        ]
        for start_idx, seg_words in zip(chosen_starts, segment_words_list)
    ]
    return " ... ".join(canonical_spans), True


def to_openai_strict_schema(model_or_schema: Type[BaseModel] | Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert a Pydantic model or JSON Schema into OpenAI Strict Structured Outputs schema.
    Preserves supported metadata ($defs, $ref, title, description, enum, anyOf, arrays),
    removes strict-unsupported validation keywords, enforces additionalProperties=False on
    every object, and marks all object properties as required (while keeping nullable types nullable).
    """
    raw = (
        model_or_schema.model_json_schema()
        if isinstance(model_or_schema, type) and issubclass(model_or_schema, BaseModel)
        else copy.deepcopy(model_or_schema)
    )

    def _normalize_node(node: Any) -> Any:
        if isinstance(node, list):
            return [_normalize_node(item) for item in node]
        if not isinstance(node, dict):
            return node

        # OpenAI strict mode forbids sibling keywords alongside $ref
        if "$ref" in node:
            return {"$ref": node["$ref"]}

        out: Dict[str, Any] = {}
        for key, value in node.items():
            if key in _OPENAI_STRICT_UNSUPPORTED_KEYWORDS:
                continue
            if key in ("$defs", "definitions") and isinstance(value, dict):
                out[key] = {k: _normalize_node(v) for k, v in value.items()}
            elif key == "properties" and isinstance(value, dict):
                out[key] = {k: _normalize_node(v) for k, v in value.items()}
            elif key in ("anyOf", "oneOf", "allOf", "prefixItems") and isinstance(value, list):
                out[key] = [_normalize_node(item) for item in value]
            elif key == "items":
                out[key] = _normalize_node(value)
            elif key == "additionalProperties" and isinstance(value, dict):
                out[key] = _normalize_node(value)
            else:
                out[key] = copy.deepcopy(value)

        is_object = out.get("type") == "object" or "properties" in out
        if is_object:
            props = out.get("properties")
            if isinstance(props, dict):
                out["required"] = list(props.keys())
            else:
                out["properties"] = {}
                out["required"] = []
            out["additionalProperties"] = False

        return out

    return _normalize_node(raw)


class GeminiDiagnosisService:
    """Grounded diagnosis, Socratic tutoring, and reassessment powered by Gemini (default) or optional OpenAI."""

    def _get_api_key(self) -> str:
        key = (get_user_gemini_api_key() or settings.GEMINI_API_KEY or "").strip()
        if not is_api_key_configured(key):
            raise GeminiConfigError()
        return key

    def _get_openai_api_key(self) -> str:
        key = (settings.OPENAI_API_KEY or "").strip()
        if not is_api_key_configured(key):
            raise GeminiConfigError("AI service is unavailable: OPENAI_API_KEY is not configured.")
        return key

    def _build_client(self, api_key: str, timeout_seconds: float) -> genai.Client:
        timeout_ms = max(1000, int(timeout_seconds * 1000))
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )

    def _invoke_gemini_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: Type[_SchemaT],
        client: Optional[Any] = None,
        temperature: float = 0.2,
    ) -> _SchemaT:
        api_key = self._get_api_key()
        active_client = client or self._build_client(api_key, settings.GEMINI_TIMEOUT_SECONDS)

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        try:
            response = active_client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=config,
            )
        except (TimeoutError, httpx.TimeoutException) as exc:
            logger.warning("Gemini request timed out (%s).", type(exc).__name__)
            raise GeminiTimeoutError() from exc
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            logger.warning("Gemini APIError (code=%s).", code)
            if code in (408, 504):
                raise GeminiTimeoutError() from exc
            raise GeminiAPIError(f"Gemini API request failed (upstream status {code or 'unknown'}).") from exc
        except Exception as exc:
            logger.warning("Unexpected Gemini failure (%s).", type(exc).__name__)
            raise GeminiAPIError() from exc

        raw_text = getattr(response, "text", None)
        if not raw_text or not isinstance(raw_text, str):
            raise GeminiMalformedResponseError()

        try:
            return response_schema.model_validate_json(raw_text)
        except (ValidationError, ValueError) as exc:
            logger.warning("Gemini returned malformed structured JSON (%s).", type(exc).__name__)
            raise GeminiMalformedResponseError() from exc

    def _invoke_openai_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: Type[_SchemaT],
        client: Optional[Any] = None,
        temperature: float = 0.2,
    ) -> _SchemaT:
        api_key = self._get_openai_api_key()
        timeout_seconds = max(1.0, float(settings.OPENAI_TIMEOUT_SECONDS))
        strict_schema = to_openai_strict_schema(response_schema)

        payload = {
            "model": settings.OPENAI_MODEL,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": response_schema.__name__,
                    "strict": True,
                    "schema": strict_schema,
                },
            },
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            if client is not None and hasattr(client, "post"):
                response = client.post(
                    _OPENAI_CHAT_COMPLETIONS_URL,
                    headers=headers,
                    json=payload,
                    timeout=timeout_seconds,
                )
            else:
                response = httpx.post(
                    _OPENAI_CHAT_COMPLETIONS_URL,
                    headers=headers,
                    json=payload,
                    timeout=timeout_seconds,
                )
        except (TimeoutError, httpx.TimeoutException) as exc:
            logger.warning("OpenAI request timed out (%s).", type(exc).__name__)
            raise GeminiTimeoutError("OpenAI request timed out. Please retry.") from exc
        except httpx.HTTPError as exc:
            logger.warning("OpenAI transport error (%s).", type(exc).__name__)
            raise GeminiAPIError("OpenAI request failed due to an upstream network error.") from exc
        except Exception as exc:
            logger.warning("Unexpected OpenAI failure (%s).", type(exc).__name__)
            raise GeminiAPIError("OpenAI request failed due to an upstream API error.") from exc

        status_code = getattr(response, "status_code", None)
        if status_code in (408, 504):
            logger.warning("OpenAI upstream timeout (status=%s).", status_code)
            raise GeminiTimeoutError("OpenAI request timed out. Please retry.")
        if status_code != 200:
            logger.warning("OpenAI API returned non-200 status=%s.", status_code)
            raise GeminiAPIError(f"OpenAI API request failed (upstream status {status_code or 'unknown'}).")

        try:
            body = response.json()
        except (ValueError, TypeError) as exc:
            logger.warning("OpenAI returned non-JSON HTTP response (%s).", type(exc).__name__)
            raise GeminiMalformedResponseError("OpenAI returned a malformed or invalid structured payload.") from exc

        if not isinstance(body, dict):
            raise GeminiMalformedResponseError("OpenAI returned a malformed or invalid structured payload.")

        choices = body.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise GeminiMalformedResponseError("OpenAI returned a malformed or invalid structured payload.")

        choice = choices[0]
        message = choice.get("message")
        if not isinstance(message, dict):
            raise GeminiMalformedResponseError("OpenAI returned a malformed or invalid structured payload.")

        if message.get("refusal"):
            logger.warning("OpenAI refused structured request.")
            raise GeminiMalformedResponseError("OpenAI refused to complete the structured request.")

        finish_reason = choice.get("finish_reason")
        if finish_reason not in (None, "stop"):
            logger.warning("OpenAI returned incomplete finish_reason=%s.", finish_reason)
            raise GeminiMalformedResponseError("OpenAI returned an incomplete structured payload.")

        raw_text = message.get("content")
        if not raw_text or not isinstance(raw_text, str):
            raise GeminiMalformedResponseError("OpenAI returned a malformed or invalid structured payload.")

        try:
            return response_schema.model_validate_json(raw_text)
        except (ValidationError, ValueError) as exc:
            logger.warning("OpenAI returned invalid schema JSON (%s).", type(exc).__name__)
            raise GeminiMalformedResponseError("OpenAI returned a malformed or invalid structured payload.") from exc

    def _invoke_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: Type[_SchemaT],
        client: Optional[Any] = None,
        temperature: float = 0.2,
    ) -> _SchemaT:
        provider = (settings.LLM_PROVIDER or "gemini").strip().lower()
        if provider == "gemini":
            return self._invoke_gemini_structured(
                system_instruction=system_instruction,
                prompt=prompt,
                response_schema=response_schema,
                client=client,
                temperature=temperature,
            )
        if provider == "openai":
            return self._invoke_openai_structured(
                system_instruction=system_instruction,
                prompt=prompt,
                response_schema=response_schema,
                client=client,
                temperature=temperature,
            )
        raise GeminiConfigError(f"AI service is unavailable: unsupported LLM_PROVIDER '{provider}'.")

    def _build_diagnosis_prompt(
        self,
        *,
        learning_material: str,
        question: str,
        expected_answer: str,
        learner_choice: str,
        learner_reasoning: str,
        is_optimal_choice: bool,
    ) -> str:
        reasoning_block = (
            learner_reasoning.strip()
            if learner_reasoning and learner_reasoning.strip()
            else "(No written reasoning provided by learner.)"
        )
        return (
            "Diagnose the learner's conceptual understanding strictly from the supplied inputs.\n\n"
            f"SUPPLIED LEARNING MATERIAL:\n{learning_material}\n\n"
            f"QUESTION / SCENARIO DECISION POINT:\n{question}\n\n"
            f"EXPECTED ANSWER & RATIONALE:\n{expected_answer}\n\n"
            f"LEARNER SELECTED CHOICE:\n{learner_choice}\n"
            f"SELECTED CHOICE OPTIMAL FLAG (metadata): {is_optimal_choice}\n"
            f"LEARNER WRITTEN REASONING:\n{reasoning_block}\n\n"
            "DIAGNOSIS INSTRUCTIONS:\n"
            "1. Assess correctness_assessment as one of: 'correct', 'incorrect', or 'uncertain'.\n"
            "   - Use 'uncertain' (NOT 'incorrect') when the learner's reasoning is missing, ambiguous, "
            "partially right, or when you cannot reliably confirm whether they understand the concept.\n"
            "   - Use 'incorrect' when the choice or reasoning shows a clear misconception.\n"
            "   - Use 'correct' only when both the choice and reasoning align with the expected rationale.\n"
            "2. Identify the specific underlying misconception in identified_misconception "
            "(or state 'No misconception detected' if correct, or 'Insufficient reasoning evidence' if uncertain).\n"
            "3. Explain the learner's likely reasoning concisely in reasoning_explanation.\n"
            "4. Set confidence between 0.0 and 1.0 reflecting actual diagnostic certainty (treat low confidence as uncertainty).\n"
            "5. If uncertain or confidence < 0.6, explain why in uncertainty_reason.\n"
            "6. Provide an exact verbatim substring quote from SUPPLIED LEARNING MATERIAL in evidence_quote if relevant.\n"
            "7. Provide ONE targeted socratic_hint question addressing the misconception/uncertainty WITHOUT revealing the full expected answer or optimal choice letter."
        )

    def diagnose_misconception(
        self,
        *,
        learning_material: str,
        question: str,
        expected_answer: str,
        learner_choice: str,
        learner_reasoning: str = "",
        is_optimal_choice: bool = False,
        client: Optional[Any] = None,
    ) -> MisconceptionDiagnosis:
        prompt = self._build_diagnosis_prompt(
            learning_material=learning_material or "No reference material supplied.",
            question=question,
            expected_answer=expected_answer or "No expected answer supplied.",
            learner_choice=learner_choice,
            learner_reasoning=learner_reasoning,
            is_optimal_choice=is_optimal_choice,
        )
        parsed = self._invoke_structured(
            system_instruction=(
                "You are a Socratic diagnostic engine. Return strict JSON matching the schema. "
                "Never reveal the full expected answer in socratic_hint. "
                "Distinguish diagnostic uncertainty from an incorrect answer."
            ),
            prompt=prompt,
            response_schema=_GeminiDiagnosisOutput,
            client=client,
        )

        assessment = parsed.correctness_assessment
        uncertainty_reason = parsed.uncertainty_reason

        if parsed.confidence < UNCERTAINTY_CONFIDENCE_THRESHOLD and assessment != "uncertain":
            assessment = "uncertain"
            if not uncertainty_reason:
                uncertainty_reason = (
                    "Diagnostic confidence is below the threshold; learner reasoning requires clarification."
                )
        elif assessment == "uncertain" and not uncertainty_reason:
            uncertainty_reason = "Learner reasoning is ambiguous or incomplete to confirm mastery."

        verified_quote, is_verified = verify_evidence_quote(parsed.evidence_quote, learning_material)

        return MisconceptionDiagnosis(
            correctness_assessment=assessment,
            identified_misconception=parsed.identified_misconception.strip(),
            reasoning_explanation=parsed.reasoning_explanation.strip(),
            confidence=round(float(parsed.confidence), 4),
            uncertainty_reason=uncertainty_reason.strip() if uncertainty_reason else None,
            evidence_quote=verified_quote,
            evidence_verified=is_verified,
            socratic_hint=parsed.socratic_hint.strip(),
        )

    def _build_tutor_prompt(
        self,
        *,
        learning_material: str,
        question: str,
        expected_answer: str,
        learner_initial_answer: str,
        diagnosed_correctness: str,
        diagnosed_misconception: str,
        diagnosis_explanation: str,
        previous_turns: List[Dict[str, str]],
        latest_learner_message: str,
    ) -> str:
        history_lines = []
        for idx, turn in enumerate(previous_turns, start=1):
            role_label = "TUTOR" if turn.get("role") == "tutor" else "LEARNER"
            history_lines.append(f"[Turn {idx} - {role_label}]: {turn.get('content', '')}")
        history_block = "\n".join(history_lines) if history_lines else "(No prior tutoring turns.)"

        return (
            "Continue this multi-turn Socratic tutoring session strictly grounded in the context below.\n\n"
            f"SUPPLIED LEARNING MATERIAL:\n{learning_material}\n\n"
            f"ORIGINAL QUESTION / SCENARIO:\n{question}\n\n"
            f"EXPECTED ANSWER (CONFIDENTIAL SERVER-SIDE REFERENCE — DO NOT REVEAL VERBATIM):\n{expected_answer}\n\n"
            f"LEARNER INITIAL SUBMITTED ANSWER:\n{learner_initial_answer}\n\n"
            f"P1 MISCONCEPTION DIAGNOSIS:\n"
            f"- Assessment: {diagnosed_correctness}\n"
            f"- Identified Misconception: {diagnosed_misconception}\n"
            f"- Reasoning Explanation: {diagnosis_explanation}\n\n"
            f"PREVIOUS TUTORING CONVERSATION TURNS:\n{history_block}\n\n"
            f"LATEST LEARNER RESPONSE:\n{latest_learner_message}\n\n"
            "SOCRATIC TUTORING INSTRUCTIONS:\n"
            "1. Classify the learner's latest response as one of:\n"
            "   - 'correct_understanding': learner demonstrates sound grasp of the core concept.\n"
            "   - 'misconception': learner repeats or introduces a conceptual flaw.\n"
            "   - 'uncertain': learner expresses doubt, hesitation, or incomplete thinking.\n"
            "   - 'irrelevant': learner's message is off-topic, nonsensical, or ignores the scenario.\n"
            "   - 'answer_request': learner asks you to just give them the answer.\n"
            "2. Adapt your response directly to LATEST LEARNER RESPONSE and PREVIOUS TUTORING CONVERSATION TURNS.\n"
            "3. NEVER reveal the complete expected answer or tell them which option is correct—especially if they ask for the answer ('answer_request').\n"
            "4. If 'irrelevant', politely acknowledge and redirect them back to the scenario trade-off.\n"
            "5. If 'correct_understanding', affirm their reasoning and ask a deeper boundary/application Socratic question.\n"
            "6. Set scaffolding_level (1=open probe, 2=guided hint, 3=focused contrast) and provide an incremental targeted_hint.\n"
            "7. Optionally cite a verbatim substring quote from SUPPLIED LEARNING MATERIAL in evidence_quote."
        )

    def generate_socratic_turn(
        self,
        *,
        learning_material: str,
        question: str,
        expected_answer: str,
        learner_initial_answer: str,
        diagnosed_correctness: str,
        diagnosed_misconception: str,
        diagnosis_explanation: str,
        previous_turns: List[Dict[str, str]],
        latest_learner_message: str,
        client: Optional[Any] = None,
    ) -> SocraticTutorResponse:
        prompt = self._build_tutor_prompt(
            learning_material=learning_material or "No reference material supplied.",
            question=question,
            expected_answer=expected_answer or "No expected answer supplied.",
            learner_initial_answer=learner_initial_answer,
            diagnosed_correctness=diagnosed_correctness,
            diagnosed_misconception=diagnosed_misconception,
            diagnosis_explanation=diagnosis_explanation,
            previous_turns=previous_turns,
            latest_learner_message=latest_learner_message,
        )
        parsed = self._invoke_structured(
            system_instruction=(
                "You are a Socratic tutor. Return strict JSON matching the schema. "
                "Guide the learner incrementally with targeted hints and probing questions. "
                "Never reveal the complete expected answer immediately, even when directly asked."
            ),
            prompt=prompt,
            response_schema=_GeminiTutorOutput,
            client=client,
        )

        verified_quote, is_verified = verify_evidence_quote(parsed.evidence_quote, learning_material)

        return SocraticTutorResponse(
            tutor_message=parsed.tutor_message.strip(),
            targeted_hint=parsed.targeted_hint.strip(),
            scaffolding_level=parsed.scaffolding_level,
            response_classification=parsed.response_classification,
            understanding_progressing=parsed.understanding_progressing,
            evidence_quote=verified_quote,
            evidence_verified=is_verified,
        )

    def generate_reassessment_question(
        self,
        *,
        learning_material: str,
        original_context: str,
        original_question: str,
        expected_answer: str,
        target_concept: str,
        prior_questions: Optional[List[str]] = None,
        client: Optional[Any] = None,
    ) -> GeneratedReassessment:
        prior_block = (
            "\n".join(f"- {q}" for q in prior_questions)
            if prior_questions
            else "(None yet)"
        )
        base_prompt = (
            "Generate a genuinely NEW, distinct reassessment scenario and question to verify whether "
            "the learner has mastered the underlying concept without reusing the original wording.\n\n"
            f"SUPPLIED LEARNING MATERIAL:\n{learning_material}\n\n"
            f"TARGET CONCEPT / MISCONCEPTION TO VERIFY:\n{target_concept}\n\n"
            f"ORIGINAL SCENARIO CONTEXT (DO NOT REUSE THIS CONTEXT OR SETTING):\n{original_context}\n\n"
            f"ORIGINAL QUESTION (DO NOT SUPERFICIALLY REWORD):\n{original_question}\n\n"
            f"ORIGINAL EXPECTED RATIONALE:\n{expected_answer}\n\n"
            f"PREVIOUS REASSESSMENT QUESTIONS (DO NOT REPEAT):\n{prior_block}\n\n"
            "REQUIREMENTS:\n"
            "1. Use a completely different domain/application context (e.g., database deployment, API migration, "
            "CI/CD hotfix, partner integration) that tests the SAME underlying principle from SUPPLIED LEARNING MATERIAL.\n"
            "2. Do not copy or lightly paraphrase the original scenario or question.\n"
            "3. Provide the server-side expected_answer, expected_concept, and conceptual_equivalence_rationale.\n"
            "4. Include a verbatim substring evidence_quote from SUPPLIED LEARNING MATERIAL."
        )

        last_failure: Optional[GeminiServiceError] = None
        for attempt in range(2):
            prompt = base_prompt
            if attempt == 1:
                prompt += (
                    "\n\nCRITICAL RETRY NOTICE: Ensure the question uses a genuinely different operational "
                    "scenario (not a superficial paraphrase) AND remains strictly aligned with the supplied "
                    "learning material and objective, citing a verbatim evidence_quote."
                )

            parsed = self._invoke_structured(
                system_instruction=(
                    "You are an educational assessment designer. Return strict JSON matching the schema. "
                    "Create a genuinely different transfer question testing the exact same underlying concept "
                    "and set preserves_learning_objective=true only if it tests the same objective."
                ),
                prompt=prompt,
                response_schema=_GeminiReassessmentQuestionOutput,
                client=client,
                temperature=0.4 if attempt == 0 else 0.6,
            )

            if not is_question_sufficiently_different(
                original_context=original_context,
                original_question=original_question,
                new_context=parsed.new_context,
                new_question=parsed.new_question,
                prior_questions=prior_questions,
            ):
                last_failure = GeminiDuplicateQuestionError()
                continue

            verified_quote, is_verified = verify_evidence_quote(parsed.evidence_quote, learning_material)
            if not is_conceptually_aligned(
                learning_material=learning_material,
                original_expected_answer=expected_answer,
                target_concept=target_concept,
                preserves_learning_objective=parsed.preserves_learning_objective,
                expected_concept=parsed.expected_concept,
                conceptual_equivalence_rationale=parsed.conceptual_equivalence_rationale,
                new_context=parsed.new_context,
                new_question=parsed.new_question,
                new_expected_answer=parsed.expected_answer,
                evidence_verified=is_verified,
            ):
                last_failure = GeminiUnalignedQuestionError()
                continue

            return GeneratedReassessment(
                new_context=parsed.new_context.strip(),
                new_question=parsed.new_question.strip(),
                expected_answer=parsed.expected_answer.strip(),
                expected_concept=parsed.expected_concept.strip(),
                preserves_learning_objective=parsed.preserves_learning_objective,
                conceptual_equivalence_rationale=parsed.conceptual_equivalence_rationale.strip(),
                evidence_quote=verified_quote,
                evidence_verified=is_verified,
            )

        raise last_failure or GeminiDuplicateQuestionError()

    def evaluate_reassessment(
        self,
        *,
        learning_material: str,
        new_context: str,
        new_question: str,
        expected_answer: str,
        expected_concept: str,
        original_misconception: str,
        learner_answer: str,
        learner_reasoning: str,
        client: Optional[Any] = None,
    ) -> ReassessmentEvaluation:
        prompt = (
            "Evaluate the learner's response to this transfer reassessment question.\n\n"
            f"SUPPLIED LEARNING MATERIAL:\n{learning_material}\n\n"
            f"REASSESSMENT CONTEXT:\n{new_context}\n\n"
            f"REASSESSMENT QUESTION:\n{new_question}\n\n"
            f"EXPECTED ANSWER (CONFIDENTIAL SERVER-SIDE REFERENCE):\n{expected_answer}\n\n"
            f"EXPECTED CONCEPT:\n{expected_concept}\n\n"
            f"ORIGINAL MISCONCEPTION BEING VERIFIED:\n{original_misconception}\n\n"
            f"LEARNER ANSWER:\n{learner_answer}\n\n"
            f"LEARNER REASONING:\n{learner_reasoning}\n\n"
            "EVALUATION INSTRUCTIONS:\n"
            "1. Classify evaluation_outcome strictly as one of:\n"
            "   - 'demonstrated': Learner gives the right decision AND valid conceptual reasoning showing the original misconception is corrected.\n"
            "   - 'partially_correct': Right direction or partial principle, but incomplete or missing key conceptual reasoning.\n"
            "   - 'uncertain': Ambiguous, guessed, or insufficient reasoning to confirm genuine understanding.\n"
            "   - 'incorrect': Wrong decision or original misconception still persists.\n"
            "2. Set misconception_corrected and conceptual_reasoning_valid booleans accurately.\n"
            "3. Set ai_confidence between 0.0 and 1.0 as your diagnostic uncertainty (do NOT equate high confidence with mastery without valid reasoning).\n"
            "4. Cite a verbatim substring evidence_quote from SUPPLIED LEARNING MATERIAL.\n"
            "5. Write concise, constructive feedback_message telling the learner whether understanding was demonstrated or what still needs practice."
        )

        parsed = self._invoke_structured(
            system_instruction=(
                "You are a strict mastery verification evaluator. Return strict JSON matching the schema. "
                "Distinguish genuine conceptual understanding from guessing, uncertainty, and partially correct answers."
            ),
            prompt=prompt,
            response_schema=_GeminiReassessmentEvalOutput,
            client=client,
        )

        verified_quote, is_verified = verify_evidence_quote(parsed.evidence_quote, learning_material)

        return ReassessmentEvaluation(
            evaluation_outcome=parsed.evaluation_outcome,
            misconception_corrected=parsed.misconception_corrected,
            conceptual_reasoning_valid=parsed.conceptual_reasoning_valid,
            evaluation_explanation=parsed.evaluation_explanation.strip(),
            ai_confidence=round(float(parsed.ai_confidence), 4),
            evidence_quote=verified_quote,
            evidence_verified=is_verified,
            feedback_message=parsed.feedback_message.strip(),
        )


gemini_diagnosis_service = GeminiDiagnosisService()
