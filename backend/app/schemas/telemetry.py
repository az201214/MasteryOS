from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class MetricRate(BaseModel):
    numerator: int
    denominator: int
    rate_percent: Optional[float] = None
    eligibility: str
    definition: str


class ReassessmentParticipationMetric(MetricRate):
    total_evaluated_reassessments: int


class SampleSizeStatus(BaseModel):
    is_empty: bool
    small_sample: bool
    threshold: int
    sample_size: int
    note: Optional[str] = None


class CreatorEvidenceDashboard(BaseModel):
    course_id: int
    course_title: str
    total_learners: int
    total_attempts: int
    sample_size_status: SampleSizeStatus
    reassessment_participation: ReassessmentParticipationMetric
    demonstrated_understanding_rate: MetricRate
    state_breakdown: Dict[str, int]
    misconception_patterns: List[Dict[str, Any]]
    progress_over_time: Dict[str, Any]
    scenario_metrics: List[Dict[str, Any]]
