from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TransactionRequest(BaseModel):
    transaction_id: Optional[str] = None
    user_id: str
    amount: float
    merchant: str
    device_id: str
    location: str
    merchant_type: Optional[str] = None
    merchant_category: Optional[str] = None
    usual_country: Optional[str] = "US"
    current_country: Optional[str] = None
    timestamp: Optional[str] = None
    card_number: Optional[str] = None
    account_number: Optional[str] = None


class EngineExplanation(BaseModel):
    label: str
    status: str
    score: Optional[float] = None
    decision: Optional[str] = None
    why: List[str] = Field(default_factory=list)
    citations: List[str] = Field(default_factory=list)
    example_trigger: Optional[str] = None


class DecisionExplanation(BaseModel):
    primary_classification: str
    final_decision: str
    risk_score: int
    summary: str
    engines: Dict[str, EngineExplanation]


class AgentResult(BaseModel):
    agent: str
    risk_score: Optional[float] = None
    decision: Optional[str] = None
    flagged: bool = False
    reasons: List[str] = Field(default_factory=list)
    citations: List[str] = Field(default_factory=list)
    model: Optional[str] = None
    model_version: Optional[str] = None
    rule_version: Optional[str] = None
    latency_ms: Optional[int] = None
    confidence_score: Optional[float] = None
    evidence: List[str] = Field(default_factory=list)
    timestamp: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class OrchestratedDecision(BaseModel):
    transaction_id: str
    risk_score: int
    decision: str
    abnormal_detected: bool
    escalation_required: bool
    escalation_reasons: List[str]
    decision_explanation: DecisionExplanation
    reasoning_chain: List[Dict[str, Any]]
    citations: List[str]
    model: str
    model_version: str
    rule_version: str
    latency_ms: int
    confidence_score: float
    evidence: List[str]
    agent_results: Dict[str, Dict[str, Any]]
    timestamp: str
