import os
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="masteryos_ev_", ignore_cleanup_errors=True)
_TEST_DB_PATH = Path(_TEST_DB_DIR.name) / "evidence_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB_PATH.as_posix()}")

from app.services.gemini_service import verify_evidence_quote  # noqa: E402


SAMPLE_MATERIAL = (
    "Zero-Trust Launch Governance Standard: Mandatory security validation gates may never be "
    "bypassed for press or commercial deadlines. Unverified overrides create unmonitored "
    "vulnerability exposure after launch, whereas partial or undisclosed testing causes "
    "inconsistent regional state and erodes cross-team trust. Under executive pressure, "
    "engineers must refuse unverified overrides, communicate the concrete security risk, "
    "and escalate immediately to the Incident Commander."
)


def test_verify_evidence_quote_supports_wrapping_quotes_and_backticks():
    q1, v1 = verify_evidence_quote(
        '"Mandatory security validation gates may never be bypassed"',
        SAMPLE_MATERIAL,
    )
    assert v1 is True
    assert q1 == "Mandatory security validation gates may never be bypassed"

    q2, v2 = verify_evidence_quote(
        "“Unverified overrides create unmonitored vulnerability exposure after launch.”",
        SAMPLE_MATERIAL,
    )
    assert v2 is True
    assert q2 == "Unverified overrides create unmonitored vulnerability exposure after launch"

    q3, v3 = verify_evidence_quote(
        "`escalate immediately to the Incident Commander`",
        SAMPLE_MATERIAL,
    )
    assert v3 is True
    assert q3 == "escalate immediately to the Incident Commander"


def test_verify_evidence_quote_supports_punctuation_unicode_dashes_whitespace_and_case():
    q1, v1 = verify_evidence_quote(
        "ZERO—TRUST LAUNCH GOVERNANCE STANDARD   MANDATORY\nsecurity\tvalidation gates may never be bypassed!",
        SAMPLE_MATERIAL,
    )
    assert v1 is True
    assert q1 == "Zero-Trust Launch Governance Standard: Mandatory security validation gates may never be bypassed"

    mat_with_possessive = "A client's emergency deadline cannot override Zero-Trust validation gates."
    q2, v2 = verify_evidence_quote(
        "client’s emergency deadline cannot override Zero–Trust validation gates",
        mat_with_possessive,
    )
    assert v2 is True
    assert q2 == "client's emergency deadline cannot override Zero-Trust validation gates"


def test_verify_evidence_quote_supports_valid_same_sentence_leading_trailing_and_spaced_ellipses():
    # Within same sentence across harmless colon
    q1, v1 = verify_evidence_quote(
        "Zero-Trust Launch Governance Standard ... Mandatory security validation gates may never be bypassed",
        SAMPLE_MATERIAL,
    )
    assert v1 is True
    assert (
        q1
        == "Zero-Trust Launch Governance Standard ... Mandatory security validation gates may never be bypassed"
    )

    # Same sentence with 2 internal Unicode ellipses across harmless commas (without hiding "must")
    q2, v2 = verify_evidence_quote(
        "Under executive pressure, engineers must refuse… communicate the concrete security risk… escalate immediately to the Incident Commander",
        SAMPLE_MATERIAL,
    )
    assert v2 is True
    assert (
        q2
        == "Under executive pressure, engineers must refuse ... communicate the concrete security risk ... escalate immediately to the Incident Commander"
    )

    # Spaced ellipsis (. . .) + leading/trailing ellipses within same sentence
    q3, v3 = verify_evidence_quote(
        "... Unverified overrides create unmonitored vulnerability . . . inconsistent regional state and erodes cross-team trust ...",
        SAMPLE_MATERIAL,
    )
    assert v3 is True
    assert (
        q3
        == "Unverified overrides create unmonitored vulnerability ... inconsistent regional state and erodes cross-team trust"
    )


def test_verify_evidence_quote_rejects_sentence_and_paragraph_boundary_ellipses():
    # Reviewer's exact reproduction: crosses period AND skips "never"
    reviewer_material = "Bypassing gates is allowed in drills. Bypassing gates is never allowed in production."
    q_rev, v_rev = verify_evidence_quote("Bypassing gates is ... allowed in production", reviewer_material)
    assert v_rev is False
    assert q_rev is None

    # Crosses period even without negation in gap
    cross_sentence_material = "Teams review all release metrics. Incident commanders approve emergency holds."
    q_sent, v_sent = verify_evidence_quote("Teams review all release ... commanders approve emergency holds", cross_sentence_material)
    assert v_sent is False
    assert q_sent is None

    # Crosses paragraph boundary
    para_material = "Mandatory security validation gates apply to launches\n\nIncident commanders review overrides promptly"
    q_para, v_para = verify_evidence_quote("Mandatory security validation gates ... review overrides promptly", para_material)
    assert v_para is False
    assert q_para is None


def test_verify_evidence_quote_rejects_negation_hidden_inside_ellipsis_gap():
    for material, quote in [
        (
            "Engineers who verify outputs should not bypass audit logging controls",
            "Engineers who verify outputs ... bypass audit logging controls",
        ),
        (
            "Deployment teams should never deploy unverified releases to customers",
            "Deployment teams should ... deploy unverified releases to customers",
        ),
        (
            "Automated security gates allow no manual overrides during freeze windows",
            "Automated security gates allow ... manual overrides during freeze windows",
        ),
        (
            "Legacy services cannot skip mandatory schema checks before launch",
            "Legacy services ... skip mandatory schema checks before launch",
        ),
        (
            "On-call engineers must first verify staging telemetry before rollback",
            "On-call engineers ... verify staging telemetry before rollback",
        ),
        (
            "Guest accounts may only access sandbox environments during audits",
            "Guest accounts ... access sandbox environments during audits",
        ),
        (
            "Release freezes block deployments unless security signoff arrives first",
            "Release freezes block deployments ... security signoff arrives first",
        ),
        (
            "Standard endpoints can't expose internal tokens in debug logs",
            "Standard endpoints ... expose internal tokens in debug logs",
        ),
        (
            "Access is granted only after security audit signoff",
            "Access is granted ... security audit signoff",
        ),
        (
            "Metrics help triage, however overriding gates breaks compliance",
            "Metrics help triage ... overriding gates breaks compliance",
        ),
        (
            "Fast fixes help teams, but skipping validation harms users",
            "Fast fixes help teams ... skipping validation harms users",
        ),
        (
            "Rollouts save time, although unverified deploys introduce outages",
            "Rollouts save time ... unverified deploys introduce outages",
        ),
        (
            "Never approve overrides, instead escalate immediately to leadership",
            "Never approve overrides ... escalate immediately to leadership",
        ),
        (
            "Direct production edits are strictly prohibited during active launches",
            "Direct production edits ... during active launches",
        ),
        (
            "Unreviewed hotfix merges remain forbidden across all production services",
            "Unreviewed hotfix merges ... across all production services",
        ),
        (
            "Emergency hotfixes should avoid skipping automated rollback validation checks",
            "Emergency hotfixes should ... skipping automated rollback validation checks",
        ),
        (
            "Automated alerts don't allow bypassing incident commander escalation",
            "Automated alerts allow ... bypassing incident commander escalation",
        ),
        (
            "Legacy workers doesn't permit skipping schema validation checks",
            "Legacy workers permit ... skipping schema validation checks",
        ),
    ]:
        q, v = verify_evidence_quote(quote, material)
        assert v is False, f"Should reject hidden polarity word in gap: {quote}"
        assert q is None


def test_verify_evidence_quote_preserves_signed_numbers_versions_decimals_and_punctuation():
    # Signed negative numbers vs positive numbers
    signed_material = "Threshold delta must stay at -1.5 percent while retries stay positive."
    q_neg_ok, v_neg_ok = verify_evidence_quote("Threshold delta must stay at -1.5 percent", signed_material)
    assert v_neg_ok is True
    assert q_neg_ok == "Threshold delta must stay at -1.5 percent"

    q_neg_vs_pos, v_neg_vs_pos = verify_evidence_quote("Threshold delta must stay at 1.5 percent", signed_material)
    assert v_neg_vs_pos is False
    assert q_neg_vs_pos is None

    positive_material = "Threshold delta must stay at 1.5 percent during rollout."
    q_pos_vs_neg, v_pos_vs_neg = verify_evidence_quote("Threshold delta must stay at -1.5 percent", positive_material)
    assert v_pos_vs_neg is False
    assert q_pos_vs_neg is None

    # Version identifiers (v1.5 vs v1-5)
    version_material = "Deployment pipeline strictly targets v1.5 schema rules."
    q_ver_ok, v_ver_ok = verify_evidence_quote("pipeline strictly targets v1.5 schema rules", version_material)
    assert v_ver_ok is True
    assert q_ver_ok == "pipeline strictly targets v1.5 schema rules"

    q_ver_bad, v_ver_bad = verify_evidence_quote("pipeline strictly targets v1-5 schema rules", version_material)
    assert v_ver_bad is False
    assert q_ver_bad is None

    version_hyphen_material = "Deployment pipeline strictly targets v1-5 schema rules."
    q_vh_ok, v_vh_ok = verify_evidence_quote("pipeline strictly targets v1-5 schema rules", version_hyphen_material)
    assert v_vh_ok is True
    assert q_vh_ok == "pipeline strictly targets v1-5 schema rules"

    q_vh_bad, v_vh_bad = verify_evidence_quote("pipeline strictly targets v1.5 schema rules", version_hyphen_material)
    assert v_vh_bad is False
    assert q_vh_bad is None

    # Ordinary hyphenated prose and Unicode dashes remain flexible
    prose_material = "A 15-minute launch delay preserves Zero-Trust governance."
    q_prose, v_prose = verify_evidence_quote("15–minute launch delay preserves Zero—Trust governance", prose_material)
    assert v_prose is True
    assert q_prose == "15-minute launch delay preserves Zero-Trust governance"

    decimal_material = "Timeout threshold must stay at 1.5 seconds rather than 1-5 or 1, 5 retries."
    q_dec_ok, v_dec_ok = verify_evidence_quote("Timeout threshold must stay at 1.5 seconds", decimal_material)
    assert v_dec_ok is True
    assert q_dec_ok == "Timeout threshold must stay at 1.5 seconds"

    # 1.5 must NOT match 1-5 or 1, 5 (or vice versa)
    for bad_num in ("1-5", "1, 5", "1 5"):
        q_bad, v_bad = verify_evidence_quote(
            f"Timeout threshold must stay at {bad_num} seconds",
            decimal_material,
        )
        assert v_bad is False
        assert q_bad is None

    range_material = "Teams should maintain 1-5 validation stages per service."
    q_rng_bad, v_rng_bad = verify_evidence_quote(
        "Teams should maintain 1.5 validation stages",
        range_material,
    )
    assert v_rng_bad is False
    assert q_rng_bad is None

    q_comma_bad, v_comma_bad = verify_evidence_quote(
        "Teams should maintain 1, 5 validation stages",
        range_material,
    )
    assert v_comma_bad is False
    assert q_comma_bad is None

    # Question marks and sentence periods must not collapse inside a contiguous segment
    question_material = "Engineers must approve overrides? No, refuse them immediately."
    q_qmark, v_qmark = verify_evidence_quote("Engineers must approve overrides no refuse", question_material)
    assert v_qmark is False
    assert q_qmark is None

    # Literal matching of consecutive sentences WITH the period intact remains valid
    q_two_sent, v_two_sent = verify_evidence_quote(
        "bypassed for press or commercial deadlines. Unverified overrides create unmonitored vulnerability",
        SAMPLE_MATERIAL,
    )
    assert v_two_sent is True
    assert q_two_sent == "bypassed for press or commercial deadlines. Unverified overrides create unmonitored vulnerability"


def test_verify_evidence_quote_unicode_source_span_offsets():
    # U+0130 ('İ') expands from 1 char to 2 chars under .lower()
    unicode_material = "İtem: Mandatory security validation gates may never be bypassed."
    q, v = verify_evidence_quote("Mandatory security validation gates may never be bypassed", unicode_material)
    assert v is True
    assert q == "Mandatory security validation gates may never be bypassed"
    assert q.startswith("Mandatory")


def test_verify_evidence_quote_rejects_paraphrases_and_negation_flips():
    q_para, v_para = verify_evidence_quote(
        "Required security checks must never be skipped for press timing",
        SAMPLE_MATERIAL,
    )
    assert v_para is False
    assert q_para is None

    q_neg, v_neg = verify_evidence_quote(
        "Mandatory security validation gates may be bypassed",
        SAMPLE_MATERIAL,
    )
    assert v_neg is False
    assert q_neg is None


def test_verify_evidence_quote_rejects_ellipsis_abuse_two_word_phrases_and_short_fragments():
    # Out-of-order segments across ellipsis
    q_order, v_order = verify_evidence_quote(
        "escalate immediately to the Incident Commander ... Mandatory security validation gates",
        SAMPLE_MATERIAL,
    )
    assert v_order is False
    assert q_order is None

    # Consecutive empty ellipsis segments
    q_consec, v_consec = verify_evidence_quote(
        "Mandatory security validation ... ... gates may never",
        SAMPLE_MATERIAL,
    )
    assert v_consec is False
    assert q_consec is None

    # Short segment (< 3 tokens) inside ellipsis
    q_short_seg, v_short_seg = verify_evidence_quote(
        "security gates ... Incident Commander",
        SAMPLE_MATERIAL,
    )
    assert v_short_seg is False
    assert q_short_seg is None

    # Single-word and two-word non-ellipsis phrases >= 8 chars must be rejected
    for too_few_tokens in ("vulnerability", "security gates", "validation gates"):
        q_tok, v_tok = verify_evidence_quote(too_few_tokens, SAMPLE_MATERIAL)
        assert v_tok is False
        assert q_tok is None

    # > 2 internal ellipses (4 segments)
    q_too_many, v_too_many = verify_evidence_quote(
        "Unverified overrides create ... whereas partial or ... inconsistent regional state ... cross team trust",
        SAMPLE_MATERIAL,
    )
    assert v_too_many is False
    assert q_too_many is None

    # > 25 unmatched tokens within the same sentence -> rejected
    long_filler = " ".join(f"filler{i}" for i in range(26))
    long_material = f"First valid claim {long_filler} second valid claim here."
    q_gap, v_gap = verify_evidence_quote("First valid claim ... second valid claim", long_material)
    assert v_gap is False
    assert q_gap is None

    # Exactly 25 unmatched tokens within the same sentence -> allowed
    ok_filler = " ".join(f"filler{i}" for i in range(25))
    ok_material = f"First valid claim {ok_filler} second valid claim here."
    q_ok_gap, v_ok_gap = verify_evidence_quote("First valid claim ... second valid claim", ok_material)
    assert v_ok_gap is True
    assert q_ok_gap == "First valid claim ... second valid claim"


def test_verify_evidence_quote_handles_adversarial_dot_and_whitespace_runs_in_linear_time():
    adversarial_inputs = [
        "Mandatory security gates " + "." * 380 + "x",
        "x" + "." * 450 + " Mandatory security gates",
        "Mandatory " + ". . . " * 120 + "bypassed",
        "." * 2000 + "x",
        " " * 25000,
        "a" + " " * 25000 + "b",
        "a." + " " * 25000 + "b",
    ]
    start = time.perf_counter()
    for adv in adversarial_inputs:
        q, v = verify_evidence_quote(adv, SAMPLE_MATERIAL)
        assert v is False
        assert q is None
    elapsed = time.perf_counter() - start
    assert elapsed < 0.25, f"Adversarial dot/whitespace handling took too long: {elapsed:.3f}s"


def test_verify_evidence_quote_rejects_fabricated_empty_and_tiny_inputs():
    for bad in (
        None,
        "",
        "   ",
        "...",
        ". . .",
        "a b c",
        "Enterprise teams should prioritize commercial press deadlines first.",
    ):
        q, v = verify_evidence_quote(bad, SAMPLE_MATERIAL)
        assert v is False
        assert q is None
