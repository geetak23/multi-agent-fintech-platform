import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from llm.llm_client import LLMClient
from llm.prompt_templates import FRAUD_REASONING_PROMPT_VERSION, build_fraud_reasoning_prompt
from memory.memory_manager import MemoryManager
from observability.audit_logger import AuditLogger
from policies.rule_loader import load_risk_rules
from security.pii import safe_prompt_payload
from schemas.llm_outputs import FraudExplanationOutput, validate_fraud_explanation
from utils.logger import get_logger


class FraudAgent:
    """
    Fraud detection agent that combines Redis memory, vector similarity,
    lightweight rules, LLM reasoning, and audit logging.
    """

    def __init__(
        self,
        memory_manager: Optional[MemoryManager] = None,
        chroma_client: Optional[Any] = None,
        llm_client: Optional[LLMClient] = None,
    ):
        self.memory = memory_manager or MemoryManager()
        self.chroma = chroma_client
        self.llm = llm_client or LLMClient()
        self.logger = get_logger("fraud_agent")
        self.rule_config = load_risk_rules()
        self.fraud_rules = self.rule_config["fraud"]
        self.rule_version = self.rule_config["version"]

    def _safe_init(self, name, factory):
        try:
            return factory()
        except Exception as exc:
            self.logger.warning("%s unavailable for FraudAgent: %s", name, exc)
            return None

    def _build_chroma(self):
        from vectordb.vector_store import VectorStore

        return VectorStore()

    async def run(self, transaction: Dict[str, Any]) -> Dict[str, Any]:
        start_time = time.time()

        user_id = transaction.get("user_id", "")
        device_id = transaction.get("device_id", "")

        recent_tx_task = asyncio.create_task(self._get_recent_transactions(user_id, limit=20))
        device_history_task = asyncio.create_task(self._get_device_history(device_id, limit=20))
        vector_task = asyncio.create_task(self._vector_fraud_check(transaction))

        recent_tx, device_history, vector_matches = await asyncio.gather(
            recent_tx_task,
            device_history_task,
            vector_task,
        )

        reasons: List[str] = []
        citations: List[str] = []
        risk_score = 0

        amount = float(transaction.get("amount", 0) or 0)
        location = (transaction.get("location") or transaction.get("current_country") or "").lower()
        merchant = (transaction.get("merchant") or "").lower()
        device = device_id.lower()

        if amount > self.fraud_rules["high_amount_threshold"]:
            risk_score += self.fraud_rules["high_amount_score"]
            reasons.append("High transaction amount")
            citations.append("FRD-AMOUNT-001")

        if location and location not in {"us", "usa", "united states"}:
            risk_score += self.fraud_rules["foreign_location_score"]
            reasons.append("Unusual transaction location")
            citations.append("FRD-GEO-003")

        if "vpn" in device:
            risk_score += self.fraud_rules["vpn_device_score"]
            reasons.append("VPN-like device signal detected")
            citations.append("FRD-DEVICE-002")

        if len(recent_tx) >= self.fraud_rules["velocity_transaction_count"]:
            risk_score += self.fraud_rules["velocity_score"]
            reasons.append("Recent user transaction velocity detected")
            citations.append("FRD-VELOCITY-001")

        if len(device_history) > 1:
            risk_score += self.fraud_rules["device_reuse_score"]
            reasons.append("Device reused in recent transaction history")
            citations.append("FRD-DEVICE-003")

        if any(term in merchant for term in self.fraud_rules["high_risk_merchant_terms"]):
            risk_score += self.fraud_rules["high_risk_merchant_score"]
            reasons.append("High-risk merchant signal detected")
            citations.append("AML-102")

        if vector_matches:
            risk_score += self.fraud_rules["vector_match_score"]
            reasons.append("Similar known fraud pattern found in vector database")
            citations.append("FRD-VECTOR-004")

        preliminary_decision = self._make_decision(min(risk_score, 100))
        recommended_action = "BLOCK" if preliminary_decision == "ESCALATE" else preliminary_decision
        llm_output = {
            "model_used": "rules+llm-router",
            "response": "",
            "explanation": self._fallback_explanation(reasons, citations, recommended_action),
        }
        if reasons:
            llm_output = await self._llm_reasoning(
                transaction,
                recent_tx[:5],
                device_history[:5],
                reasons,
                citations,
                recommended_action,
            )
        explanation = llm_output["explanation"]
        if reasons and explanation.reasoning_summary:
            reasons.append(explanation.reasoning_summary)

        risk_score = min(risk_score, 100)
        decision = self._make_decision(risk_score)
        latency_ms = int((time.time() - start_time) * 1000)
        confidence = round(float(explanation.confidence), 2)

        result = {
            "agent": "FraudAgent",
            "risk_score": risk_score,
            "decision": decision,
            "flagged": decision in {"REVIEW", "ESCALATE", "BLOCK"},
            "reasons": reasons,
            "citations": citations,
            "model": llm_output.get("model_used", "rules+llm-router"),
            "model_version": llm_output.get("model_used", "rules+llm-router"),
            "rule_version": self.rule_version,
            "prompt_version": explanation.prompt_version,
            "llm_explanation": explanation.model_dump() if hasattr(explanation, "model_dump") else explanation.dict(),
            "latency_ms": latency_ms,
            "confidence_score": confidence,
            "evidence": reasons,
            "vector_matches": vector_matches,
            "context": {
                "recent_transactions": recent_tx,
                "device_history": device_history,
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        await self._save_transaction_analysis(user_id, transaction, result)
        await self._log_audit(transaction, result, confidence, latency_ms, citations)

        return result

    async def _get_recent_transactions(self, user_id: str, limit: int) -> List[Dict[str, Any]]:
        return await self.memory.get_recent_transactions(user_id, limit)

    async def _get_device_history(self, device_id: str, limit: int) -> List[Dict[str, Any]]:
        return await self.memory.get_device_history(device_id, limit)

    async def _vector_fraud_check(self, transaction: Dict[str, Any]) -> List[Dict[str, Any]]:
        if not self.chroma:
            self.chroma = self._safe_init("ChromaDB", self._build_chroma)
            if not self.chroma:
                return []

        query_text = " ".join(
            str(transaction.get(field, ""))
            for field in ("amount", "merchant", "device_id", "location")
        )

        try:
            return await asyncio.to_thread(
                self.chroma.search_fraud_patterns,
                query=query_text,
                top_k=3,
            )
        except Exception as exc:
            self.logger.warning("Vector fraud search failed: %s", exc)
            return []

    async def _llm_reasoning(
        self,
        transaction: Dict[str, Any],
        recent_tx: List[Dict[str, Any]],
        device_history: List[Dict[str, Any]],
        reasons: List[str],
        citations: List[str],
        recommended_action: str,
    ) -> Dict[str, Any]:
        prompt = build_fraud_reasoning_prompt(
            transaction=safe_prompt_payload(transaction),
            recent_transactions=recent_tx,
            device_history=device_history,
            reasons=reasons,
            citations=citations,
            recommended_action=recommended_action,
        )
        try:
            llm_result = await self.llm.generate(prompt)
            parsed = self.llm.parse_json_response(llm_result.get("response", "{}"))
            explanation = validate_fraud_explanation(parsed)
            return {
                "model_used": llm_result.get("model_used"),
                "response": llm_result.get("response", ""),
                "explanation": explanation,
            }
        except Exception as exc:
            self.logger.warning("LLM reasoning failed: %s", exc)
            return {
                "model_used": "rules-only",
                "response": "",
                "explanation": self._fallback_explanation(reasons, citations, recommended_action),
            }

    def _fallback_explanation(
        self,
        reasons: List[str],
        citations: List[str],
        recommended_action: str,
    ) -> FraudExplanationOutput:
        return FraudExplanationOutput(
            prompt_version=FRAUD_REASONING_PROMPT_VERSION,
            reasoning_summary=(
                "Fraud risk is elevated based on deterministic risk signals."
                if reasons
                else "No deterministic fraud signals were detected."
            ),
            risk_drivers=reasons,
            recommended_action=recommended_action,
            confidence=0.80 if reasons else 0.95,
            missing_evidence=[],
            citations_used=citations,
        )

    async def _save_transaction_analysis(
        self,
        user_id: str,
        transaction: Dict[str, Any],
        result: Dict[str, Any],
    ) -> None:
        await self.memory.save_transaction_analysis(user_id, transaction, result)

    async def _log_audit(
        self,
        transaction: Dict[str, Any],
        result: Dict[str, Any],
        confidence: float,
        latency_ms: int,
        citations: List[str],
    ) -> None:
        safe_prompt = {
            "transaction_id": transaction.get("transaction_id"),
            "user_id": transaction.get("user_id"),
            "amount": transaction.get("amount"),
            "merchant": transaction.get("merchant"),
            "location": transaction.get("location"),
            "device_id": transaction.get("device_id"),
            "masked_fields": transaction.get("_pii_masked_fields", []),
        }
        await asyncio.to_thread(
            AuditLogger.log_event,
            prompt=safe_prompt,
            response=result,
            model_used=result.get("model", "rules+llm-router"),
            confidence=confidence,
            latency=latency_ms,
            escalation_reason="; ".join(result["reasons"]) if result["flagged"] else None,
            citations=citations,
            agent_name="FraudAgent",
        )

    def _make_decision(self, risk_score: int) -> str:
        if risk_score >= self.fraud_rules["escalate_threshold"]:
            return "ESCALATE"
        if risk_score >= self.fraud_rules["review_threshold"]:
            return "REVIEW"
        return "APPROVE"
