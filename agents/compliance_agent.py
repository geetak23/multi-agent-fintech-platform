from datetime import datetime
from typing import Any, Dict, List
import uuid

from policies.rule_loader import load_compliance_rules


class ComplianceAgent:
    """
    Compliance and regulatory analysis agent for AML/KYC style checks.
    """

    def __init__(self):
        config = load_compliance_rules()
        self.rule_version = config["version"]
        self.review_threshold = config["review_threshold"]
        self.baseline_risk = config["baseline_risk"]
        self.regulation_rules = config["rules"]

    async def run(
        self,
        transaction: Dict[str, Any],
        recent_transactions: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        findings = []
        findings.extend(self.detect_structuring(transaction, recent_transactions))
        findings.extend(self.detect_velocity(recent_transactions))
        findings.extend(self.detect_geolocation_mismatch(transaction))
        findings.extend(self.detect_high_risk_merchant(transaction))
        findings.extend(self.detect_layering_patterns(recent_transactions))

        overall_risk = self.calculate_risk(findings)

        return {
            "agent": "ComplianceAgent",
            "transaction_id": transaction.get("transaction_id"),
            "timestamp": datetime.utcnow().isoformat(),
            "compliance_status": "REVIEW_REQUIRED" if overall_risk >= self.review_threshold else "APPROVED",
            "overall_risk_score": round(overall_risk, 2),
            "risk_score": round(overall_risk * 100),
            "flagged": overall_risk >= 0.75,
            "findings": findings,
            "audit_trail": self.build_audit_trail(transaction, findings, overall_risk),
            "model_version": "compliance-agent-v1",
            "rule_version": self.rule_version,
            "traceability": {
                "model_version": "compliance-agent-v1",
                "reasoning_version": self.rule_version,
                "reproducible": True,
                "explainable_ai": True,
            },
        }

    def detect_structuring(
        self,
        transaction: Dict[str, Any],
        recent_transactions: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        total_recent_amount = sum(tx.get("amount", 0) for tx in recent_transactions)
        current_amount = transaction.get("amount", 0)
        rule = self.regulation_rules["AML-102"]

        if (
            current_amount >= rule["current_amount_threshold"]
            and total_recent_amount >= rule["recent_total_threshold"]
        ):
            return [{
                "rule": "AML-102",
                "citation": rule["citation"],
                "finding": "Structuring behavior suspected",
                "confidence": rule["confidence"],
                "policy_rule": rule["name"],
                "evidence": {
                    "current_transaction_amount": current_amount,
                    "recent_transaction_total": total_recent_amount,
                },
            }]

        return []

    def detect_velocity(self, recent_transactions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rule = self.regulation_rules["AML-201"]
        if len(recent_transactions) >= rule["recent_transaction_count"]:
            return [{
                "rule": "AML-201",
                "citation": rule["citation"],
                "finding": "Rapid transaction velocity detected",
                "confidence": rule["confidence"],
                "policy_rule": rule["name"],
                "evidence": {"recent_transaction_count": len(recent_transactions)},
            }]

        return []

    def detect_geolocation_mismatch(self, transaction: Dict[str, Any]) -> List[Dict[str, Any]]:
        usual_country = transaction.get("usual_country", "US")
        current_country = transaction.get("current_country") or transaction.get("location")

        if usual_country and current_country and usual_country.lower() != current_country.lower():
            rule = self.regulation_rules["KYC-301"]
            return [{
                "rule": "KYC-301",
                "citation": rule["citation"],
                "finding": "Geolocation mismatch detected",
                "confidence": rule["confidence"],
                "policy_rule": rule["name"],
                "evidence": {
                    "usual_country": usual_country,
                    "current_country": current_country,
                },
            }]

        return []

    def detect_high_risk_merchant(self, transaction: Dict[str, Any]) -> List[Dict[str, Any]]:
        merchant_category = (
            transaction.get("merchant_category")
            or transaction.get("merchant_type")
            or transaction.get("merchant")
            or ""
        ).lower()

        rule = self.regulation_rules["FRAUD-401"]
        if any(term in merchant_category for term in rule["high_risk_categories"]):
            return [{
                "rule": "FRAUD-401",
                "citation": rule["citation"],
                "finding": "High-risk merchant category detected",
                "confidence": rule["confidence"],
                "policy_rule": rule["name"],
                "evidence": {"merchant_category": merchant_category},
            }]

        return []

    def detect_layering_patterns(
        self,
        recent_transactions: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        unique_merchants = {
            tx.get("merchant_name") or tx.get("merchant")
            for tx in recent_transactions
            if tx.get("merchant_name") or tx.get("merchant")
        }

        rule = self.regulation_rules["AML-555"]
        if len(unique_merchants) >= rule["unique_merchant_threshold"]:
            return [{
                "rule": "AML-555",
                "citation": rule["citation"],
                "finding": "Potential layering pattern identified",
                "confidence": rule["confidence"],
                "policy_rule": rule["name"],
                "evidence": {"merchant_count": len(unique_merchants)},
            }]

        return []

    def calculate_risk(self, findings: List[Dict[str, Any]]) -> float:
        if not findings:
            return self.baseline_risk
        return min(sum(finding["confidence"] for finding in findings) / len(findings), 1.0)

    def build_audit_trail(
        self,
        transaction: Dict[str, Any],
        findings: List[Dict[str, Any]],
        overall_risk: float,
    ) -> Dict[str, Any]:
        return {
            "audit_id": str(uuid.uuid4()),
            "generated_at": datetime.utcnow().isoformat(),
            "transaction_reference": transaction.get("transaction_id"),
            "decision_summary": {
                "overall_risk_score": overall_risk,
                "finding_count": len(findings),
                "review_required": overall_risk >= self.review_threshold,
            },
            "reasoning_chain": [
                {
                    "step": index + 1,
                    "rule": finding["rule"],
                    "finding": finding["finding"],
                    "citation": finding["citation"],
                    "confidence": finding["confidence"],
                }
                for index, finding in enumerate(findings)
            ],
            "compliance_metadata": {
                "framework": "Fidelity Governance Grade",
                "audit_enabled": True,
                "traceable_reasoning": True,
                "regulatory_alignment": ["BSA", "FinCEN", "OFAC", "FATF", "KYC"],
            },
        }
