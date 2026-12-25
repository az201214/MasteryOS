from typing import Any, Dict

from sqlalchemy.sql import func

from app.db.base import SessionLocal
from app.models.interaction import LearnerInteraction
from app.models.mastery import MasteryProgress

MASTERY_NOT_ASSESSED = "Not assessed"
MASTERY_DEVELOPING = "Developing"
MASTERY_REASSESSMENT_REQUIRED = "Reassessment required"
MASTERY_DEMONSTRATED = "Demonstrated understanding"


class TelemetryCapture:
    def log_interaction(self, payload: Dict[str, Any]) -> LearnerInteraction:
        db = SessionLocal()
        try:
            interaction = LearnerInteraction(
                learner_id=payload["learner_id"],
                scenario_id=payload["scenario_id"],
                branch_chosen=payload["branch_chosen"],
                accuracy=payload.get("accuracy"),
                time_spent_seconds=payload.get("time_spent_seconds"),
                hints_used=payload.get("hints_used", ""),
                cognitive_load_signal=payload.get("cognitive_load_signal", ""),
                reflection_text=payload.get("reflection_text", ""),
                reflective_writing_score=payload.get("reflective_writing_score"),
            )
            db.add(interaction)
            db.commit()
            db.refresh(interaction)
            return interaction
        finally:
            db.close()

    def _get_or_create_progress(self, db, learner_id: int, scenario_id: int) -> MasteryProgress:
        progress = (
            db.query(MasteryProgress)
            .filter_by(learner_id=learner_id, scenario_id=scenario_id)
            .first()
        )
        if not progress:
            progress = MasteryProgress(
                learner_id=learner_id,
                scenario_id=scenario_id,
                attempts=0,
                success_rate=0.0,
                mastery_state=MASTERY_NOT_ASSESSED,
                reassessment_attempts_count=0,
                verified_reassessments=0,
            )
            db.add(progress)
        return progress

    def record_initial_attempt(self, learner_id: int, scenario_id: int, accuracy: int) -> MasteryProgress:
        """Record initial decision attempt; never grants mastery from an initial answer alone."""
        db = SessionLocal()
        try:
            progress = self._get_or_create_progress(db, learner_id, scenario_id)
            progress.attempts = (progress.attempts or 0) + 1
            interactions = (
                db.query(LearnerInteraction)
                .filter_by(learner_id=learner_id, scenario_id=scenario_id)
                .all()
            )
            correct = sum(1 for i in interactions if i.accuracy == 1)
            progress.success_rate = round(correct / progress.attempts, 2) if progress.attempts > 0 else 0.0
            if progress.mastery_state in (None, MASTERY_NOT_ASSESSED):
                progress.mastery_state = MASTERY_DEVELOPING
            db.commit()
            db.refresh(progress)
            return progress
        finally:
            db.close()

    def update_mastery(self, learner_id: int, scenario_id: int, accuracy: int) -> MasteryProgress:
        """Backward-compatible alias for recording initial decision attempts."""
        return self.record_initial_attempt(learner_id, scenario_id, accuracy)

    def mark_reassessment_required(self, learner_id: int, scenario_id: int) -> MasteryProgress:
        """Transition state to Reassessment required once tutoring unlocks verification."""
        db = SessionLocal()
        try:
            progress = self._get_or_create_progress(db, learner_id, scenario_id)
            if progress.mastery_state != MASTERY_DEMONSTRATED:
                progress.mastery_state = MASTERY_REASSESSMENT_REQUIRED
            db.commit()
            db.refresh(progress)
            return progress
        finally:
            db.close()

    def record_reassessment_outcome(
        self,
        learner_id: int,
        scenario_id: int,
        *,
        demonstrated: bool,
    ) -> MasteryProgress:
        """Update mastery state strictly from verified reassessment evidence."""
        db = SessionLocal()
        try:
            progress = self._get_or_create_progress(db, learner_id, scenario_id)
            progress.reassessment_attempts_count = (progress.reassessment_attempts_count or 0) + 1
            if demonstrated:
                progress.verified_reassessments = (progress.verified_reassessments or 0) + 1
                progress.mastery_state = MASTERY_DEMONSTRATED
                if not progress.mastery_achieved_at:
                    progress.mastery_achieved_at = func.now()
            else:
                if progress.mastery_state != MASTERY_DEMONSTRATED:
                    progress.mastery_state = MASTERY_REASSESSMENT_REQUIRED
            db.commit()
            db.refresh(progress)
            return progress
        finally:
            db.close()


telemetry = TelemetryCapture()
