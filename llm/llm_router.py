from enum import Enum
from dataclasses import dataclass
from typing import Dict, Any, Optional
import re


class ModelName(str, Enum):
    GPT_4_1_MINI = "gpt-4.1-mini"
    GPT_4_1 = "gpt-4.1"


@dataclass
class LLMRequest:
    prompt: str
    metadata: Optional[Dict[str, Any]] = None


class ComplexityScorer:
    """
    Lightweight heuristic-based complexity classifier.
    Replace later with ML classifier or LLM-based router if needed.
    """

    COMPLEX_KEYWORDS = [
        "regulation", "compliance", "audit", "fraud",
        "risk", "explain", "why", "analyze", "multi-step",
        "investigate", "pattern", "correlation"
    ]

    def score(self, text: str) -> str:
        text_lower = text.lower()

        keyword_hits = sum(1 for kw in self.COMPLEX_KEYWORDS if kw in text_lower)

        length_score = len(text.split())

        # Simple heuristic:
        # - short + few keywords => low
        # - long or keyword-rich => high
        if keyword_hits <= 1 and length_score < 80:
            return "low"

        return "high"


class LLMRouter:
    """
    Cost-aware LLM Router

    Strategy:
    - low complexity → gpt-4.1-mini (cheaper, faster)
    - high complexity → gpt-4.1 (more reasoning power)

    JPMC Talking Point:
    Dynamic LLM routing reduces inference cost while maintaining latency budgets.
    """

    def __init__(self):
        self.scorer = ComplexityScorer()

    def route(self, request: LLMRequest) -> ModelName:
        complexity = self.scorer.score(request.prompt)

        if complexity == "low":
            return ModelName.GPT_4_1_MINI

        return ModelName.GPT_4_1

    def route_with_reason(self, request: LLMRequest) -> Dict[str, Any]:
        """
        Returns both model choice and reasoning (useful for audit logs).
        """
        complexity = self.scorer.score(request.prompt)
        model = self.route(request)

        return {
            "model": model.value,
            "complexity": complexity,
            "reason": (
                "Low complexity prompt routed to mini model for cost optimization"
                if complexity == "low"
                else "High complexity prompt routed to full model for deeper reasoning"
            )
        }