import random
import time
from dataclasses import dataclass, asdict
from typing import Dict, Any, List
from datetime import datetime


# -----------------------------
# Request + Result Models
# -----------------------------

@dataclass
class ABRequest:
    prompt: str
    user_id: str
    metadata: Dict[str, Any]


@dataclass
class ABResult:
    model: str
    response: str
    latency: float
    hallucination_score: float
    escalated: bool
    timestamp: str


# -----------------------------
# A/B Tester Core
# -----------------------------

class ABTester:
    """
    50/50 traffic splitter for LLM experiments.
    Tracks:
    - latency
    - hallucination score (mock or evaluator agent)
    - escalation frequency
    """

    def __init__(self, gpt_client, gemini_client, evaluator):
        self.gpt = gpt_client
        self.gemini = gemini_client
        self.evaluator = evaluator

        self.logs: List[ABResult] = []

    # -------------------------
    # Traffic Split
    # -------------------------
    def route_model(self) -> str:
        return "gpt-4.1" if random.random() < 0.5 else "gemini"

    # -------------------------
    # Run inference
    # -------------------------
    def run(self, request: ABRequest) -> ABResult:
        model = self.route_model()

        start = time.time()

        if model == "gpt-4.1":
            response = self.gpt.generate(request.prompt)
        else:
            response = self.gemini.generate(request.prompt)

        latency = time.time() - start

        # -------------------------
        # Evaluate output quality
        # -------------------------
        hallucination_score = self.evaluator.score_hallucination(
            request.prompt, response
        )

        escalated = hallucination_score > 0.7

        result = ABResult(
            model=model,
            response=response,
            latency=latency,
            hallucination_score=hallucination_score,
            escalated=escalated,
            timestamp=str(datetime.utcnow())
        )

        self.logs.append(result)
        return result

    # -------------------------
    # Analytics Dashboard
    # -------------------------
    def summary(self):
        gpt_logs = [r for r in self.logs if r.model == "gpt-4.1"]
        gemini_logs = [r for r in self.logs if r.model == "gemini"]

        def avg(lst, key):
            return sum(getattr(x, key) for x in lst) / len(lst) if lst else 0

        return {
            "gpt_4_1": {
                "avg_latency": avg(gpt_logs, "latency"),
                "avg_hallucination": avg(gpt_logs, "hallucination_score"),
                "escalations": sum(r.escalated for r in gpt_logs),
            },
            "gemini": {
                "avg_latency": avg(gemini_logs, "latency"),
                "avg_hallucination": avg(gemini_logs, "hallucination_score"),
                "escalations": sum(r.escalated for r in gemini_logs),
            },
        }