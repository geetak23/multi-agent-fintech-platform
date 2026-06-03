from typing import List

from pydantic import BaseModel, Field, ValidationError


class FraudExplanationOutput(BaseModel):
    prompt_version: str
    reasoning_summary: str
    risk_drivers: List[str] = Field(default_factory=list)
    recommended_action: str
    confidence: float = Field(ge=0.0, le=1.0)
    missing_evidence: List[str] = Field(default_factory=list)
    citations_used: List[str] = Field(default_factory=list)


def validate_fraud_explanation(payload: dict) -> FraudExplanationOutput:
    try:
        return FraudExplanationOutput.model_validate(payload)
    except AttributeError:
        return FraudExplanationOutput.parse_obj(payload)
    except ValidationError:
        raise
