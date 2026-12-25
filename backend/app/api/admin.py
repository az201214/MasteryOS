from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.config import get_llm_status, settings
from app.db.base import get_db
from app.models.user import User
from app.models.course import Course
from app.models.scenario import Scenario
from app.models.interaction import LearnerInteraction
from app.models.tutoring import TutoringSession
from app.models.reassessment import ReassessmentAttempt

router = APIRouter()


@router.get("/system-overview")
def get_system_overview(db: Session = Depends(get_db)):
    users_count = db.query(User).count()
    courses_count = db.query(Course).count()
    scenarios_count = db.query(Scenario).count()
    interactions_count = db.query(LearnerInteraction).count()
    tutoring_sessions_count = db.query(TutoringSession).count()
    reassessments_count = db.query(ReassessmentAttempt).count()
    llm_status = get_llm_status()

    return {
        "status": "online",
        "total_users": users_count,
        "total_courses": courses_count,
        "total_scenarios": scenarios_count,
        "total_interactions_logged": interactions_count,
        "total_tutoring_sessions": tutoring_sessions_count,
        "total_reassessments": reassessments_count,
        "database_backend": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "external",
        **llm_status,
        "pii_sanitizer": "regex_model_armor_fallback",
    }
