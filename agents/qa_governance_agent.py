# agents/qa_agent.py

"""
QA Governance Agent

Responsibilities:
- Hallucination detection
- PII redaction validation
- Policy enforcement
- Confidence threshold validation
- Escalation override
- Audit-ready governance output

IMPORTANT:
NEVER send raw PAN/account information to external LLMs.
All sensitive data must be tokenized/masked before inference.
"""

from dataclasses import dataclass, asdict
from typing import Dict, Any, List
import hashlib
import re
import uuid
import logging
from datetime import datetime


# =========================================================
# LOGGING
# =========================================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("qa_governance_agent")


# =========================================================
# CONFIG
# =========================================================

CONFIDENCE_THRESHOLD = 0.80

RESTRICTED_TERMS = [
    "social security number",
    "full card number",
    "cvv",
    "password",
    "pin"
]

POLICY_RULES = {
    "PII-101": "Raw PAN/account data must never be sent externally",
    "GOV-201": "Low confidence decisions require escalation",
    "LLM-301": "LLM outputs must contain evidence/citations",
    "SAFE-401": "Potential hallucinations must be flagged",
}


# =========================================================
# DATA CLASSES
# =========================================================

@dataclass
class QAResult:
    passed: bool
    confidence_score: float
    hallucination_detected: bool
    pii_violation: bool
    escalation_required: bool
    escalation_reason: str
    policy_violations: List[str]
    masked_fields: List[str]
    audit_id: str
    timestamp: str


# =========================================================
# TOKENIZATION / MASKING
# =========================================================

def tokenize(value: str) -> str:
    """
    Tokenize sensitive values before external LLM usage.
    NEVER expose raw values.
    """

    hashed = hashlib.sha256(value.encode()).hexdigest()

    return f"TOKEN_{hashed[:12]}"


def mask_card_number(card_number: str) -> str:
    """
    Mask PAN data.
    Example:
    4111111111111111 -> XXXX-XXXX-XXXX-1111
    """

    clean = re.sub(r"\D", "", card_number)

    if len(clean) < 4:
        return "INVALID_CARD"

    return f"XXXX-XXXX-XXXX-{clean[-4:]}"


# =========================================================
# PII VALIDATION
# =========================================================

class PIIRedactionValidator:

    @staticmethod
    def contains_raw_pan(text: str) -> bool:
        """
        Detect raw PAN/card patterns.
        """

        pattern = r"\b\d{13,19}\b"

        matches = re.findall(pattern, text)

        return len(matches) > 0

    @staticmethod
    def validate_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and sanitize payload before LLM usage.
        """

        sanitized_payload = payload.copy()

        violations = []
        masked_fields = []

        # PAN/Card Number
        if "card_number" in sanitized_payload:

            raw_card = str(sanitized_payload["card_number"])

            violations.append("PII-101")

            sanitized_payload["card_number"] = tokenize(raw_card)

            sanitized_payload["masked_card"] = mask_card_number(raw_card)

            masked_fields.append("card_number")

        # Account Number
        if "account_number" in sanitized_payload:

            raw_account = str(sanitized_payload["account_number"])

            violations.append("PII-101")

            sanitized_payload["account_number"] = tokenize(raw_account)

            masked_fields.append("account_number")

        return {
            "sanitized_payload": sanitized_payload,
            "violations": violations,
            "masked_fields": masked_fields
        }


# =========================================================
# HALLUCINATION CHECKER
# =========================================================

class HallucinationDetector:

    @staticmethod
    def detect(llm_response: Dict[str, Any]) -> bool:
        """
        Simple hallucination heuristics.

        Rules:
        - Missing citations
        - Missing evidence
        - Unsupported claims
        """

        citations = llm_response.get("citations", [])
        evidence = llm_response.get("evidence", [])

        if not citations:
            return True

        if not evidence:
            return True

        return False


# =========================================================
# POLICY ENFORCEMENT
# =========================================================

class PolicyEnforcer:

    @staticmethod
    def validate(response: Dict[str, Any]) -> List[str]:

        violations = []

        response_text = str(response).lower()

        # Restricted content
        for term in RESTRICTED_TERMS:
            if term in response_text:
                violations.append(f"Restricted term detected: {term}")

        # Check citations
        if not response.get("citations"):
            violations.append("LLM-301")

        return violations


# =========================================================
# CONFIDENCE VALIDATION
# =========================================================

class ConfidenceValidator:

    @staticmethod
    def validate(score: float) -> Dict[str, Any]:

        if score < CONFIDENCE_THRESHOLD:
            return {
                "escalate": True,
                "reason": f"Confidence score below threshold ({score})"
            }

        return {
            "escalate": False,
            "reason": ""
        }


# =========================================================
# QA GOVERNANCE AGENT
# =========================================================

class QAGovernanceAgent:

    def __init__(self):
        self.agent_name = "QA Governance Agent"

    def run(
        self,
        input_payload: Dict[str, Any],
        llm_response: Dict[str, Any]
    ) -> Dict[str, Any]:

        logger.info("Starting QA governance validation...")

        audit_id = str(uuid.uuid4())

        # =================================================
        # STEP 1 — PII SANITIZATION
        # =================================================

        pii_validation = PIIRedactionValidator.validate_payload(
            input_payload
        )

        sanitized_payload = pii_validation["sanitized_payload"]

        pii_violations = pii_validation["violations"]

        masked_fields = pii_validation["masked_fields"]

        logger.info("PII validation completed.")

        # =================================================
        # STEP 2 — HALLUCINATION CHECK
        # =================================================

        hallucination_detected = HallucinationDetector.detect(
            llm_response
        )

        logger.info(
            f"Hallucination detected: {hallucination_detected}"
        )

        # =================================================
        # STEP 3 — POLICY ENFORCEMENT
        # =================================================

        policy_violations = PolicyEnforcer.validate(
            llm_response
        )

        policy_violations.extend(pii_violations)

        logger.info(
            f"Policy violations: {policy_violations}"
        )

        # =================================================
        # STEP 4 — CONFIDENCE VALIDATION
        # =================================================

        confidence_score = llm_response.get(
            "confidence_score",
            0.0
        )

        confidence_check = ConfidenceValidator.validate(
            confidence_score
        )

        escalation_required = confidence_check["escalate"]

        escalation_reason = confidence_check["reason"]

        # =================================================
        # STEP 5 — ESCALATION OVERRIDE
        # =================================================

        if hallucination_detected:
            escalation_required = True
            escalation_reason = "Potential hallucination detected"

        if policy_violations:
            escalation_required = True

            if not escalation_reason:
                escalation_reason = (
                    "Policy violations detected"
                )

        # =================================================
        # STEP 6 — FINAL QA RESULT
        # =================================================

        passed = (
            not hallucination_detected
            and not policy_violations
            and confidence_score >= CONFIDENCE_THRESHOLD
        )

        result = QAResult(
            passed=passed,
            confidence_score=confidence_score,
            hallucination_detected=hallucination_detected,
            pii_violation=len(pii_violations) > 0,
            escalation_required=escalation_required,
            escalation_reason=escalation_reason,
            policy_violations=policy_violations,
            masked_fields=masked_fields,
            audit_id=audit_id,
            timestamp=datetime.utcnow().isoformat()
        )

        logger.info("QA governance validation completed.")

        return {
            "agent": self.agent_name,
            "sanitized_payload": sanitized_payload,
            "qa_result": asdict(result),
            "applied_policies": POLICY_RULES
        }


# =========================================================
# SAMPLE EXECUTION
# =========================================================

if __name__ == "__main__":

    incoming_transaction = {
        "transaction_id": "TXN-9001",
        "amount": 9500,
        "card_number": "4111111111111111",
        "account_number": "998877665544",
        "merchant": "CRYPTO-EXCHANGE"
    }

    simulated_llm_response = {
        "finding": "Potential structuring behavior",
        "confidence_score": 0.72,
        "citations": [
            "Bank Secrecy Act Section 5318"
        ],
        "evidence": [
            "Multiple rapid transactions",
            "Geo mismatch"
        ]
    }

    qa_agent = QAGovernanceAgent()

    result = qa_agent.run(
        input_payload=incoming_transaction,
        llm_response=simulated_llm_response
    )

    from pprint import pprint

    pprint(result)