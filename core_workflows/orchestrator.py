import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

from config.settings import settings
from observability.audit_logger import AuditLogger
from policies.rule_loader import load_risk_rules


class Orchestrator:
    """
    Runs the fraud, compliance, and QA agents as one transaction risk workflow.
    """

    def __init__(self, fraud_agent, compliance_agent, qa_agent):
        self.fraud_agent = fraud_agent
        self.compliance_agent = compliance_agent
        self.qa_agent = qa_agent
        self.rule_config = load_risk_rules()
        self.orchestrator_rules = self.rule_config["orchestrator"]
        self.rule_version = self.rule_config["version"]

    async def run(self, transaction: Dict[str, Any]) -> Dict[str, Any]:
        start_time = time.time()

        fraud_result = await self.fraud_agent.run(transaction)

        recent_transactions = fraud_result.get("context", {}).get("recent_transactions", [])
        compliance_result = await self.compliance_agent.run(transaction, recent_transactions)

        qa_input = self._build_qa_response(fraud_result, compliance_result)
        qa_result = await asyncio.to_thread(self.qa_agent.run, transaction, qa_input)

        risk_score = self._compute_risk_score(fraud_result, compliance_result, qa_result)
        decision = self._make_decision(risk_score, fraud_result, compliance_result, qa_result)
        latency_ms = int((time.time() - start_time) * 1000)

        citations = self._collect_citations(fraud_result, compliance_result)
        reasoning_chain = self._build_reasoning_chain(fraud_result, compliance_result, qa_result)
        agents_called = self._build_agents_called(
            fraud_result,
            compliance_result,
            qa_result,
        )
        decision_explanation = self._build_decision_explanation(
            risk_score,
            decision,
            fraud_result,
            compliance_result,
            qa_result,
        )
        abnormal_detected = self._has_abnormal_signal(decision, decision_explanation)
        escalation_reasons = self._build_escalation_reasons(decision_explanation)

        result = {
            "transaction_id": transaction.get("transaction_id"),
            "risk_score": risk_score,
            "decision": decision,
            "abnormal_detected": abnormal_detected,
            "escalation_required": abnormal_detected,
            "escalation_reasons": escalation_reasons,
            "decision_explanation": decision_explanation,
            "orchestrator": {
                "workflow": "transaction_risk_analysis",
                "agents_called": agents_called,
                "agent_count": len(agents_called),
            },
            "reasons": [step["finding"] for step in reasoning_chain],
            "reasoning_chain": reasoning_chain,
            "citations": citations,
            "model": fraud_result.get("model", "rules+llm-router"),
            "model_version": settings.default_model_version,
            "rule_version": self.rule_version,
            "latency_ms": latency_ms,
            "confidence_score": qa_input.get("confidence_score", 0),
            "evidence": qa_input.get("evidence", []),
            "agent_results": {
                "fraud": fraud_result,
                "compliance": compliance_result,
                "qa": qa_result,
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        await self._log_audit(transaction, result, citations, latency_ms)
        return result

    def _build_qa_response(
        self,
        fraud_result: Dict[str, Any],
        compliance_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        findings = compliance_result.get("findings", [])
        evidence = list(fraud_result.get("evidence", []))
        evidence.extend(finding.get("finding", "") for finding in findings)
        evidence = [item for item in evidence if item]

        citations = self._collect_citations(fraud_result, compliance_result)
        if not evidence:
            evidence = ["No material fraud or compliance risk signals detected"]
        if not citations:
            citations = ["INTERNAL-RISK-CLEAR"]

        fraud_confidence = fraud_result.get("confidence_score", 0)
        compliance_confidence = max(
            [finding.get("confidence", 0) for finding in findings] or [0]
        )
        confidence_score = max(fraud_confidence, compliance_confidence)
        if evidence == ["No material fraud or compliance risk signals detected"]:
            confidence_score = 0.95

        return {
            "finding": "; ".join(evidence) or "No material risk signals detected",
            "confidence_score": confidence_score,
            "citations": citations,
            "evidence": evidence,
        }

    def _compute_risk_score(
        self,
        fraud_result: Dict[str, Any],
        compliance_result: Dict[str, Any],
        qa_result: Dict[str, Any],
    ) -> int:
        fraud_score = float(fraud_result.get("risk_score", 0))
        compliance_score = float(compliance_result.get("overall_risk_score", 0)) * 100
        qa_escalation = qa_result.get("qa_result", {}).get("escalation_required", False)
        qa_score = self.orchestrator_rules["qa_escalation_score"] if qa_escalation else 0

        return min(round(
            (self.orchestrator_rules["fraud_weight"] * fraud_score)
            + (self.orchestrator_rules["compliance_weight"] * compliance_score)
            + qa_score
        ), 100)

    def _has_abnormal_signal(
        self,
        decision: str,
        decision_explanation: Dict[str, Any],
    ) -> bool:
        engines = decision_explanation.get("engines", {})
        return (
            decision in {"REVIEW", "BLOCK"}
            or any(
                engine.get("status") == "triggered"
                for engine in engines.values()
            )
        )

    def _build_escalation_reasons(
        self,
        decision_explanation: Dict[str, Any],
    ) -> List[str]:
        reasons = []
        engines = decision_explanation.get("engines", {})

        for engine in engines.values():
            if engine.get("status") != "triggered":
                continue

            label = engine.get("label", "Risk Engine")
            for item in engine.get("why", []):
                if item:
                    reasons.append(f"{label}: {item}")

        return reasons

    def _build_decision_explanation(
        self,
        risk_score: int,
        decision: str,
        fraud_result: Dict[str, Any],
        compliance_result: Dict[str, Any],
        qa_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        fraud_triggers = fraud_result.get("reasons", [])
        compliance_findings = compliance_result.get("findings", [])
        qa_summary = qa_result.get("qa_result", {})
        policy_violations = qa_summary.get("policy_violations", [])

        fraud_active = bool(fraud_triggers) and fraud_result.get("decision") != "APPROVE"
        compliance_active = bool(compliance_findings) or compliance_result.get("compliance_status") == "REVIEW_REQUIRED"
        governance_active = bool(policy_violations) or bool(qa_summary.get("escalation_required"))
        safe_active = not fraud_active and not compliance_active and not governance_active and decision == "APPROVE"

        if governance_active:
            primary_classification = "Governance / Policy Risk"
            summary = "Internal governance checks require attention before this transaction can be treated as safe."
        elif compliance_active:
            primary_classification = "Compliance Alert"
            summary = "Regulatory or compliance rules found reviewable risk signals."
        elif fraud_active:
            primary_classification = "Fraud Detection"
            summary = "Fraud detection signals indicate suspicious behavior."
        else:
            primary_classification = "Safe Transaction"
            summary = "No material fraud, compliance, or governance risk signals were found."

        return {
            "primary_classification": primary_classification,
            "final_decision": decision,
            "risk_score": risk_score,
            "summary": summary,
            "engines": {
                "fraud_detection": {
                    "label": "Fraud Detection",
                    "status": "triggered" if fraud_active else "clear",
                    "score": fraud_result.get("risk_score", 0),
                    "decision": fraud_result.get("decision"),
                    "why": fraud_triggers or ["No unusual amount, location, device, velocity, or vector-match fraud signal was detected."],
                    "example_trigger": "Unusual amount/location/device",
                },
                "compliance_alert": {
                    "label": "Compliance Alert",
                    "status": "triggered" if compliance_active else "clear",
                    "score": compliance_result.get("risk_score", 0),
                    "decision": compliance_result.get("compliance_status"),
                    "why": [
                        finding.get("finding")
                        for finding in compliance_findings
                        if finding.get("finding")
                    ] or ["No AML, KYC, sanctioned geography, or high-risk merchant compliance rule was triggered."],
                    "citations": [
                        finding.get("citation")
                        for finding in compliance_findings
                        if finding.get("citation")
                    ],
                    "example_trigger": "Sanctioned country, AML threshold",
                },
                "governance_policy_risk": {
                    "label": "Governance / Policy Risk",
                    "status": "triggered" if governance_active else "clear",
                    "score": None,
                    "decision": "ESCALATE" if governance_active else "PASS",
                    "why": policy_violations
                    or ([qa_summary.get("escalation_reason")] if qa_summary.get("escalation_reason") else [])
                    or ["No internal policy, PII, hallucination, or confidence governance rule was triggered."],
                    "example_trigger": "Blacklisted merchant, repeated attempts, low confidence, PII risk",
                },
                "safe_transaction": {
                    "label": "Safe Transaction",
                    "status": "selected" if safe_active else "not_selected",
                    "score": 100 - risk_score,
                    "decision": "APPROVE" if safe_active else "NOT_SAFE",
                    "why": ["Transaction is safe only when fraud, compliance, and governance engines are all clear."]
                    if not safe_active
                    else ["All engines cleared the transaction and the final decision is APPROVE."],
                    "example_trigger": "No meaningful risk signals",
                },
            },
        }

    def _build_agents_called(
        self,
        fraud_result: Dict[str, Any],
        compliance_result: Dict[str, Any],
        qa_result: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        qa_summary = qa_result.get("qa_result", {})

        return [
            {
                "order": 1,
                "agent": "FraudAgent",
                "status": "called",
                "decision": fraud_result.get("decision"),
                "risk_score": fraud_result.get("risk_score"),
            },
            {
                "order": 2,
                "agent": "ComplianceAgent",
                "status": "called",
                "decision": compliance_result.get("compliance_status"),
                "risk_score": compliance_result.get("risk_score"),
            },
            {
                "order": 3,
                "agent": "QAGovernanceAgent",
                "status": "called",
                "decision": "ESCALATE" if qa_summary.get("escalation_required") else "PASS",
                "risk_score": None,
            },
        ]

    def _make_decision(
        self,
        risk_score: int,
        fraud_result: Dict[str, Any],
        compliance_result: Dict[str, Any],
        qa_result: Dict[str, Any],
    ) -> str:
        qa_escalation = qa_result.get("qa_result", {}).get("escalation_required", False)
        compliance_status = compliance_result.get("compliance_status")
        fraud_decision = fraud_result.get("decision")

        if risk_score >= self.orchestrator_rules["block_threshold"] or fraud_decision == "ESCALATE":
            return "BLOCK"

        if (
            risk_score >= self.orchestrator_rules["review_threshold"]
            or fraud_decision == "REVIEW"
            or compliance_status == "REVIEW_REQUIRED"
            or qa_escalation
        ):
            return "REVIEW"

        return "APPROVE"

    def _collect_citations(
        self,
        fraud_result: Dict[str, Any],
        compliance_result: Dict[str, Any],
    ) -> List[str]:
        citations = list(fraud_result.get("citations", []))
        citations.extend(
            finding.get("citation")
            for finding in compliance_result.get("findings", [])
            if finding.get("citation")
        )
        return sorted(set(citations))

    def _build_reasoning_chain(
        self,
        fraud_result: Dict[str, Any],
        compliance_result: Dict[str, Any],
        qa_result: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        chain = [
            {
                "agent": "FraudAgent",
                "finding": reason,
                "citation": None,
            }
            for reason in fraud_result.get("reasons", [])
        ]

        chain.extend(
            {
                "agent": "ComplianceAgent",
                "finding": finding.get("finding"),
                "citation": finding.get("citation"),
                "rule": finding.get("rule"),
            }
            for finding in compliance_result.get("findings", [])
        )

        qa_summary = qa_result.get("qa_result", {})
        if qa_summary.get("escalation_required"):
            chain.append({
                "agent": "QAGovernanceAgent",
                "finding": qa_summary.get("escalation_reason"),
                "citation": "GOV-201",
            })

        if not chain:
            chain.append({
                "agent": "Orchestrator",
                "finding": "No material fraud, compliance, or QA risk signals detected",
                "citation": None,
            })

        return chain

    async def _log_audit(
        self,
        transaction: Dict[str, Any],
        result: Dict[str, Any],
        citations: List[str],
        latency_ms: int,
    ) -> None:
        await asyncio.to_thread(
            AuditLogger.log_event,
            prompt={
                "transaction_id": transaction.get("transaction_id"),
                "user_id": transaction.get("user_id"),
                "amount": transaction.get("amount"),
                "merchant": transaction.get("merchant"),
                "location": transaction.get("location"),
                "device_id": transaction.get("device_id"),
            },
            response=result,
            model_used=result.get("model", "orchestrator"),
            confidence=result.get("confidence_score", 0),
            latency=latency_ms,
            escalation_reason="; ".join(result.get("reasons", []))
            if result.get("decision") in {"REVIEW", "BLOCK"}
            else None,
            citations=citations,
            agent_name="Orchestrator",
        )
