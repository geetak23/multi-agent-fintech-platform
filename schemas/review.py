from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ReviewDecision(BaseModel):
    case_id: str
    decision: str
    notes: str = ""
    reviewer: str = "analyst"


class ReviewCase(BaseModel):
    case_id: str
    transaction_id: str
    user_id: str
    status: str = "OPEN"
    decision: str
    risk_score: int
    abnormal_detected: bool = False
    escalation_required: bool = False
    escalation_reasons: List[str] = Field(default_factory=list)
    result: Dict[str, Any]
    created_at: str
    updated_at: str
    review: Optional[Dict[str, Any]] = None
