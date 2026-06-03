from llm.llm_router import LLMRouter, LLMRequest
import asyncio
import json
import os

router = LLMRouter()


class LLMClient:
    """
    Central gateway for all LLM calls
    """

    def __init__(self):
        self.router = router

    def call_llm(self, prompt: str):
        # 1. Wrap request
        req = LLMRequest(prompt=prompt)

        # 2. Route model
        decision = self.router.route_with_reason(req)

        model = decision["model"]

        # 3. Simulated LLM call (replace with OpenAI / Azure / etc.)
        response = self._mock_llm_call(prompt, model)

        return {
            "model_used": model,
            "routing": decision,
            "response": response
        }

    async def generate(self, prompt: str):
        """
        Async wrapper used by agents so the orchestration layer can stay async.
        """
        return await asyncio.to_thread(self.call_llm, prompt)

    def parse_json_response(self, response: str):
        """
        Parse strict JSON responses. Keeps validation concerns outside agents.
        """
        return json.loads(response)

    def _mock_llm_call(self, prompt: str, model: str):
        """
        Replace with real API call (OpenAI/Azure OpenAI)
        """
        if '"prompt_version": "fraud-explanation-json-v1.0.0"' in prompt:
            signals = self._extract_json_section(prompt, "Detected Signals")
            citations = self._extract_json_section(prompt, "Citations")
            recommended_action = self._extract_recommended_action(prompt)

            return json.dumps({
                "prompt_version": "fraud-explanation-json-v1.0.0",
                "reasoning_summary": (
                    "Fraud risk is elevated based on the supplied detected signals."
                    if signals
                    else "No supplied fraud signals require escalation."
                ),
                "risk_drivers": signals,
                "recommended_action": recommended_action,
                "confidence": 0.85 if signals else 0.95,
                "missing_evidence": [],
                "citations_used": citations,
            })

        return f"[{model}] processed: {prompt}"

    def _extract_json_section(self, prompt: str, label: str):
        marker = f"{label}:\n"
        if marker not in prompt:
            return []

        section = prompt.split(marker, 1)[1]
        next_markers = ["\n\nCitations:", "\n\nTransaction:", "\n\nRecent Transactions:", "\n\nDevice History:"]
        for next_marker in next_markers:
            if next_marker in section:
                section = section.split(next_marker, 1)[0]
                break

        try:
            value = json.loads(section.strip())
            return value if isinstance(value, list) else []
        except json.JSONDecodeError:
            return []

    def _extract_recommended_action(self, prompt: str):
        marker = "Use this deterministic system recommendation unless the supplied evidence is missing:\n  "
        if marker not in prompt:
            return "REVIEW"
        action = prompt.split(marker, 1)[1].splitlines()[0].strip()
        return action if action in {"APPROVE", "REVIEW", "BLOCK"} else "REVIEW"
