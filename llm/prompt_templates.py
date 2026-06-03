import json
from typing import Any, Dict, List


FRAUD_REASONING_PROMPT_VERSION = "fraud-explanation-json-v1.0.0"


FRAUD_REASONING_PROMPT = """
You are a fraud risk explanation engine for a regulated financial institution.

Task:
Explain the fraud risk using ONLY the supplied evidence. Do not invent facts.
Do not infer customer intent. Do not cite any rule or regulation not provided
in the citations list. If evidence is missing, list it in missing_evidence.

Output requirements:
- Return valid JSON only.
- Do not include markdown.
- Do not include hidden chain-of-thought.
- Keep reasoning_summary concise and audit-friendly.
- recommended_action must be one of: APPROVE, REVIEW, BLOCK.
- Use this deterministic system recommendation unless the supplied evidence is missing:
  {recommended_action}

JSON schema:
{{
  "prompt_version": "{prompt_version}",
  "reasoning_summary": "short visible explanation based only on evidence",
  "risk_drivers": ["driver from detected_signals"],
  "recommended_action": "APPROVE | REVIEW | BLOCK",
  "confidence": 0.0,
  "missing_evidence": ["evidence that would help but was not supplied"],
  "citations_used": ["citation id from citations"]
}}

Transaction:
{transaction}

Recent Transactions:
{recent_transactions}

Device History:
{device_history}

Detected Signals:
{reasons}

Citations:
{citations}
"""


def build_fraud_reasoning_prompt(
    transaction: Dict[str, Any],
    recent_transactions: List[Dict[str, Any]],
    device_history: List[Dict[str, Any]],
    reasons: List[str],
    citations: List[str],
    recommended_action: str,
) -> str:
    return FRAUD_REASONING_PROMPT.format(
        prompt_version=FRAUD_REASONING_PROMPT_VERSION,
        transaction=json.dumps(transaction, indent=2),
        recent_transactions=json.dumps(recent_transactions, indent=2),
        device_history=json.dumps(device_history, indent=2),
        reasons=json.dumps(reasons, indent=2),
        citations=json.dumps(citations, indent=2),
        recommended_action=recommended_action,
    )
