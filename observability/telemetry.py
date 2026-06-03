from collections import Counter
from threading import Lock
from typing import Any, Dict


class Telemetry:
    def __init__(self):
        self._lock = Lock()
        self._metrics = Counter()
        self._risk_total = 0
        self._latency_total = 0

    def record_transaction(self, analysis: Dict[str, Any]) -> None:
        decision = analysis.get("decision", "UNKNOWN")
        risk_score = int(analysis.get("risk_score", 0) or 0)
        latency_ms = int(analysis.get("latency_ms", 0) or 0)

        with self._lock:
            self._metrics["transactions_total"] += 1
            self._metrics[f"decision_{decision.lower()}"] += 1
            self._risk_total += risk_score
            self._latency_total += latency_ms

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            total = self._metrics["transactions_total"]
            return {
                "transactions_total": total,
                "decisions": {
                    key.replace("decision_", "").upper(): value
                    for key, value in self._metrics.items()
                    if key.startswith("decision_")
                },
                "avg_risk_score": round(self._risk_total / total, 2) if total else 0,
                "avg_latency_ms": round(self._latency_total / total, 2) if total else 0,
            }


telemetry = Telemetry()
