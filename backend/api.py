from fastapi import FastAPI, HTTPException
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from uuid import uuid4
from agents.compliance_agent import ComplianceAgent
from agents.fraud_agent import FraudAgent
from agents.qa_governance_agent import QAGovernanceAgent
from case_management.case_repository import CaseRepository
from config.settings import settings
from core_workflows.orchestrator import Orchestrator
from monitoring.model_drift import DriftStore
from observability.audit_logger import AuditLogger
from observability.tracing_config import init_tracing
from observability.telemetry import telemetry
from llm.llm_client import LLMClient
from schemas.review import ReviewDecision
from schemas.transaction import TransactionRequest
from security.pii import sanitize_transaction
from vectordb.document_loader import DocumentLoader

init_tracing()   # 👈 MUST BE FIRST LINE BEFORE LLM CALLS

# --- Initialize FastAPI app ---
app = FastAPI(
    title="Fraud Risk Intelligence API",
    version="1.0.0"
)
llm = LLMClient()
orchestrator = Orchestrator(
    fraud_agent=FraudAgent(llm_client=llm),
    compliance_agent=ComplianceAgent(),
    qa_agent=QAGovernanceAgent(),
)
drift_store = DriftStore()
case_repository = CaseRepository()

@app.post("/analyze")
def analyze(payload: dict):
    prompt = payload["prompt"]

    result = llm.call_llm(prompt)

    return result
# -----------------------------
# Mock in-memory stores (replace with Redis/DB later)
# -----------------------------
AUDIT_LOGS: List[Dict[str, Any]] = []
REVIEW_QUEUE: List[Dict[str, Any]] = []

# -----------------------------
# Utility: Risk Engine (stub)
# Replace with LLM + rules + vector DB later
# -----------------------------
def analyze_risk(payload: dict) -> dict:
    risk_score = 0

    # Simple rule-based scoring (placeholder logic)
    if payload["amount"] > 5000:
        risk_score += 40

    if payload["location"].lower() not in ["us", "usa", "united states"]:
        risk_score += 30

    if "vpn" in payload.get("device_id", "").lower():
        risk_score += 20

    decision = "APPROVE"
    if risk_score >= 70:
        decision = "BLOCK"
    elif risk_score >= 40:
        decision = "REVIEW"

    return {
        "risk_score": risk_score,
        "decision": decision,
        "reasons": [
            "High transaction amount" if payload["amount"] > 5000 else None,
            "Unusual location" if decision != "APPROVE" else None
        ]
    }


# -----------------------------
# Endpoint 1: Analyze Transaction
# -----------------------------
@app.post("/analyze_transaction")
async def analyze_transaction(request: TransactionRequest):
    try:
        transaction = sanitize_transaction(request.model_dump())
        transaction_id = transaction.get("transaction_id") or (
            f"TXN-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:6].upper()}"
        )
        transaction["transaction_id"] = transaction_id

        if not transaction.get("current_country"):
            transaction["current_country"] = transaction.get("location")

        result = await orchestrator.run(transaction)
        telemetry.record_transaction(result)

        log_entry = {
            "case_id": transaction_id,
            "transaction_id": transaction_id,
            "user_id": request.user_id,
            "result": result,
            "risk_score": result["risk_score"],
            "decision": result["decision"],
            "abnormal_detected": result.get("abnormal_detected", False),
            "escalation_required": result.get("escalation_required", False),
            "escalation_reasons": result.get("escalation_reasons", []),
            "model": result.get("model"),
            "latency_ms": result.get("latency_ms"),
            "reasoning_chain": result.get("reasoning_chain", []),
            "citations": result.get("citations", []),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

        # Save to audit logs
        AUDIT_LOGS.append(log_entry)

        # Push any abnormal transaction to the analyst review queue.
        if result.get("abnormal_detected") or result["decision"] in {"REVIEW", "BLOCK"}:
            REVIEW_QUEUE.append(log_entry.copy())
            case_repository.upsert_case(log_entry.copy())

        return {
            "status": "success",
            "transaction_id": transaction_id,
            "analysis": result
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -----------------------------
# Endpoint 2: Health Check
# -----------------------------
@app.get("/health")
def health_check():
    metrics = telemetry.snapshot()
    return {
        "status": "ok",
        "service": "Fraud Risk API",
        "storage_backend": settings.storage_backend,
        "rules_loaded": 5,
        "avg_latency": metrics["avg_latency_ms"],
        "telemetry": metrics,
        "timestamp": datetime.utcnow().isoformat()
    }


# -----------------------------
# Endpoint 3: Audit Logs
# -----------------------------
@app.get("/audit_logs")
def get_audit_logs():
    persisted_logs = AuditLogger.list_events()
    if persisted_logs:
        return {
            "count": len(persisted_logs),
            "logs": persisted_logs
        }

    return {
        "count": len(AUDIT_LOGS),
        "logs": AUDIT_LOGS
    }


# -----------------------------
# Endpoint 4: Review Queue
# -----------------------------
@app.get("/review_queue")
def get_review_queue():
    db_cases = case_repository.list_cases(status="OPEN")
    if db_cases:
        return {
            "count": len(db_cases),
            "queue": db_cases
        }

    return {
        "count": len(REVIEW_QUEUE),
        "queue": REVIEW_QUEUE
    }


@app.post("/review_queue")
def submit_review(review: ReviewDecision):
    review_payload = {
        "decision": review.decision,
        "notes": review.notes,
        "reviewer": review.reviewer,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    db_case = case_repository.get_case(review.case_id)
    if db_case:
        reviewed_case = case_repository.submit_review(review.case_id, review_payload)
        drift_record = drift_store.append_review_outcome(reviewed_case, review_payload)
        AUDIT_LOGS.append({
            **reviewed_case,
            "event": "human_review_submitted"
        })
        return {
            "status": "success",
            "case_id": review.case_id,
            "review": review_payload,
            "case_status": reviewed_case["status"],
            "drift_record": drift_record
        }

    for index, case in enumerate(REVIEW_QUEUE):
        if case.get("case_id") == review.case_id:
            reviewed_case = REVIEW_QUEUE.pop(index)
            reviewed_case["review"] = review_payload
            drift_record = drift_store.append_review_outcome(
                reviewed_case,
                reviewed_case["review"]
            )
            AUDIT_LOGS.append({
                **reviewed_case,
                "event": "human_review_submitted"
            })
            return {
                "status": "success",
                "case_id": review.case_id,
                "review": reviewed_case["review"],
                "case_status": "CLOSED",
                "drift_record": drift_record
            }

    raise HTTPException(status_code=404, detail="Case not found in review queue")


@app.get("/monitoring/drift")
def get_drift_metrics():
    return drift_store.summary()


@app.get("/telemetry")
def get_telemetry():
    return telemetry.snapshot()


@app.post("/vector_seed")
def seed_vector_documents():
    try:
        return DocumentLoader().seed_defaults()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
