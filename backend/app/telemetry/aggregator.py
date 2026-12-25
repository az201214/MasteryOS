"""Real SQLite evidence aggregator for the MasteryOS Creator Dashboard."""
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.db.base import SessionLocal
from app.models.course import Course
from app.models.interaction import LearnerInteraction
from app.models.mastery import MasteryProgress
from app.models.reassessment import ReassessmentAttempt
from app.models.scenario import Scenario
from app.models.tutoring import TutoringSession
from app.telemetry.capture import (
    MASTERY_DEMONSTRATED,
    MASTERY_DEVELOPING,
    MASTERY_NOT_ASSESSED,
    MASTERY_REASSESSMENT_REQUIRED,
)

SMALL_SAMPLE_THRESHOLD = 5
MIN_DISTINCT_DATES_FOR_TREND = 2


def _to_date_str(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if hasattr(dt, "date"):
        return dt.date().isoformat()
    return str(dt)[:10]


class TelemetryAggregator:
    """Computes traceable, privacy-safe evidence metrics strictly from persisted SQLite rows."""

    def compute_course_metrics(
        self,
        course_id: int,
        db: Optional[Session] = None,
    ) -> Optional[Dict[str, Any]]:
        owns_session = db is None
        session = db or SessionLocal()
        try:
            course = session.query(Course).filter(Course.course_id == course_id).first()
            if not course:
                return None

            scenarios = session.query(Scenario).filter(Scenario.course_id == course_id).all()
            scenario_ids = [s.scenario_id for s in scenarios]

            interactions = (
                session.query(LearnerInteraction)
                .filter(LearnerInteraction.scenario_id.in_(scenario_ids))
                .all()
                if scenario_ids
                else []
            )
            progress_records = (
                session.query(MasteryProgress)
                .filter(MasteryProgress.scenario_id.in_(scenario_ids))
                .all()
                if scenario_ids
                else []
            )
            tutor_sessions = (
                session.query(TutoringSession)
                .filter(TutoringSession.scenario_id.in_(scenario_ids))
                .all()
                if scenario_ids
                else []
            )
            reassessments = (
                session.query(ReassessmentAttempt)
                .filter(ReassessmentAttempt.scenario_id.in_(scenario_ids))
                .all()
                if scenario_ids
                else []
            )

            active_learner_ids = (
                {i.learner_id for i in interactions}
                | {p.learner_id for p in progress_records if (p.mastery_state or MASTERY_NOT_ASSESSED) != MASTERY_NOT_ASSESSED}
                | {t.learner_id for t in tutor_sessions}
                | {r.learner_id for r in reassessments}
            )
            total_learners = len(active_learner_ids)
            total_attempts = len(interactions)

            # Assessed progress records (excludes "Not assessed")
            assessed_records = [
                p
                for p in progress_records
                if (p.mastery_state or MASTERY_NOT_ASSESSED) != MASTERY_NOT_ASSESSED
            ]
            assessed_count = len(assessed_records)

            developing_records = [
                p for p in assessed_records if p.mastery_state == MASTERY_DEVELOPING
            ]
            reassess_req_records = [
                p for p in assessed_records if p.mastery_state == MASTERY_REASSESSMENT_REQUIRED
            ]
            demonstrated_records = [
                p for p in assessed_records if p.mastery_state == MASTERY_DEMONSTRATED
            ]

            developing_learners = len({p.learner_id for p in developing_records})
            reassess_req_learners = len({p.learner_id for p in reassess_req_records})
            demonstrated_learners = len({p.learner_id for p in demonstrated_records})

            # Reassessment participation (distinct learners with >= 1 evaluated reassessment / active learners)
            evaluated_reassessments = [r for r in reassessments if r.status == "evaluated"]
            participating_learners = len({r.learner_id for r in evaluated_reassessments})
            reassessment_rate = (
                round((participating_learners / total_learners) * 100, 1)
                if total_learners > 0
                else None
            )

            # Demonstrated understanding rate (demonstrated assessed records / all assessed records)
            demonstrated_count = len(demonstrated_records)
            demonstrated_rate = (
                round((demonstrated_count / assessed_count) * 100, 1)
                if assessed_count > 0
                else None
            )

            is_empty = total_learners == 0 and total_attempts == 0 and assessed_count == 0
            is_small_sample = (not is_empty) and (total_learners < SMALL_SAMPLE_THRESHOLD)

            if is_empty:
                sample_note = "No learner activity recorded yet for this course."
            elif is_small_sample:
                sample_note = (
                    f"Small sample size (n = {total_learners} learner"
                    f"{'' if total_learners == 1 else 's'}; threshold {SMALL_SAMPLE_THRESHOLD}): "
                    "interpret percentages cautiously."
                )
            else:
                sample_note = None

            # Concept-level misconception patterns (aggregated strictly from TutoringSession + ReassessmentAttempt)
            concept_groups: Dict[str, Dict[str, Any]] = {}
            session_by_id = {ts.session_id: ts for ts in tutor_sessions}
            total_diagnosed_sessions = len(tutor_sessions)

            for ts in tutor_sessions:
                concept = (ts.diagnosed_misconception or "Unspecified").strip()
                bucket = concept_groups.setdefault(
                    concept,
                    {
                        "concept": concept,
                        "occurrences": 0,
                        "learner_ids": set(),
                        "corrected_count": 0,
                        "evaluated_reassessments": 0,
                    },
                )
                bucket["occurrences"] += 1
                bucket["learner_ids"].add(ts.learner_id)

            for r in evaluated_reassessments:
                ts = session_by_id.get(r.session_id)
                concept = (
                    (ts.diagnosed_misconception if ts else r.target_concept) or "Unspecified"
                ).strip()
                if concept in concept_groups:
                    concept_groups[concept]["evaluated_reassessments"] += 1
                    if r.evaluation_outcome == "demonstrated":
                        concept_groups[concept]["corrected_count"] += 1

            misconception_patterns = []
            for bucket in sorted(
                concept_groups.values(),
                key=lambda b: (-b["occurrences"], b["concept"]),
            ):
                misconception_patterns.append(
                    {
                        "concept": bucket["concept"],
                        "occurrences": bucket["occurrences"],
                        "unique_learners": len(bucket["learner_ids"]),
                        "evaluated_reassessments": bucket["evaluated_reassessments"],
                        "corrected_count": bucket["corrected_count"],
                        "share_percent": (
                            round((bucket["occurrences"] / total_diagnosed_sessions) * 100, 1)
                            if total_diagnosed_sessions > 0
                            else None
                        ),
                        "sample_size": total_diagnosed_sessions,
                    }
                )

            # Learning progress over time (only when >= 2 distinct calendar dates exist)
            by_date: Dict[str, Dict[str, int]] = defaultdict(
                lambda: {
                    "initial_attempts": 0,
                    "optimal_initial_attempts": 0,
                    "reassessments_evaluated": 0,
                    "demonstrated_reassessments": 0,
                }
            )
            for interaction in interactions:
                d = _to_date_str(interaction.created_at)
                if d:
                    by_date[d]["initial_attempts"] += 1
                    if interaction.accuracy == 1:
                        by_date[d]["optimal_initial_attempts"] += 1

            for r in evaluated_reassessments:
                d = _to_date_str(r.evaluated_at)
                if d:
                    by_date[d]["reassessments_evaluated"] += 1
                    if r.evaluation_outcome == "demonstrated":
                        by_date[d]["demonstrated_reassessments"] += 1

            distinct_dates = sorted(by_date.keys())
            if len(distinct_dates) >= MIN_DISTINCT_DATES_FOR_TREND:
                progress_over_time = {
                    "available": True,
                    "distinct_dates": len(distinct_dates),
                    "reason": None,
                    "points": [
                        {"date": d, **by_date[d]} for d in distinct_dates
                    ],
                }
            else:
                progress_over_time = {
                    "available": False,
                    "distinct_dates": len(distinct_dates),
                    "reason": (
                        "Insufficient multi-day timestamped data to display a trend "
                        f"(requires at least {MIN_DISTINCT_DATES_FOR_TREND} distinct dates; "
                        f"currently {len(distinct_dates)})."
                    ),
                    "points": [],
                }

            # Per-scenario evidence metrics (zero fabricated time defaults)
            scenario_metrics = []
            for s in scenarios:
                s_ints = [i for i in interactions if i.scenario_id == s.scenario_id]
                s_reassess = [
                    r for r in evaluated_reassessments if r.scenario_id == s.scenario_id
                ]
                s_progress = [
                    p for p in assessed_records if p.scenario_id == s.scenario_id
                ]
                timed = [
                    float(i.time_spent_seconds)
                    for i in s_ints
                    if i.time_spent_seconds is not None
                ]
                avg_time = round(sum(timed) / len(timed), 1) if timed else None
                scenario_metrics.append(
                    {
                        "scenario_id": s.scenario_id,
                        "title": s.decision_point,
                        "initial_attempts": len(s_ints),
                        "optimal_initial_count": sum(1 for i in s_ints if i.accuracy == 1),
                        "avg_time_seconds": avg_time,
                        "reassessments_evaluated": len(s_reassess),
                        "demonstrated_count": sum(
                            1 for p in s_progress if p.mastery_state == MASTERY_DEMONSTRATED
                        ),
                    }
                )

            return {
                "course_id": course.course_id,
                "course_title": course.title,
                "total_learners": total_learners,
                "total_attempts": total_attempts,
                "sample_size_status": {
                    "is_empty": is_empty,
                    "small_sample": is_small_sample,
                    "threshold": SMALL_SAMPLE_THRESHOLD,
                    "sample_size": total_learners,
                    "note": sample_note,
                },
                "reassessment_participation": {
                    "numerator": participating_learners,
                    "denominator": total_learners,
                    "total_evaluated_reassessments": len(evaluated_reassessments),
                    "rate_percent": reassessment_rate,
                    "eligibility": "Active learners with at least one recorded interaction, tutoring session, or reassessment in the course.",
                    "definition": "Distinct learners with at least 1 evaluated reassessment divided by total active learners.",
                },
                "demonstrated_understanding_rate": {
                    "numerator": demonstrated_count,
                    "denominator": assessed_count,
                    "rate_percent": demonstrated_rate,
                    "eligibility": "Learner-scenario progress records in an assessed state (excludes 'Not assessed').",
                    "definition": "Assessed learner-scenario records with mastery_state = 'Demonstrated understanding' divided by total assessed records.",
                },
                "state_breakdown": {
                    "developing_records": len(developing_records),
                    "developing_learners": developing_learners,
                    "reassessment_required_records": len(reassess_req_records),
                    "reassessment_required_learners": reassess_req_learners,
                    "demonstrated_records": demonstrated_count,
                    "demonstrated_learners": demonstrated_learners,
                    "total_assessed_records": assessed_count,
                },
                "misconception_patterns": misconception_patterns,
                "progress_over_time": progress_over_time,
                "scenario_metrics": scenario_metrics,
            }
        finally:
            if owns_session:
                session.close()


telemetry_aggregator = TelemetryAggregator()
