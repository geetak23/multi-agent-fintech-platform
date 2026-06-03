import json
import os
from dataclasses import dataclass
from typing import List, Dict, Any

from config.settings import settings


@dataclass
class PredictionRecord:
    """
    Represents a single prediction + ground truth record
    """
    predicted_label: str   # "fraud" or "legit"
    actual_label: str      # "fraud or legit"
    escalated: bool        # whether case was escalated to human review


class ModelDriftMonitor:
    """
    Tracks model performance + drift signals over time
    """

    def __init__(self, records: List[PredictionRecord]):
        self.records = records

    # -----------------------------
    # 1. Fraud Detection Accuracy
    # -----------------------------
    def fraud_detection_accuracy(self) -> float:
        """
        (TP + TN) / Total
        """
        if not self.records:
            return 0.0

        correct = 0

        for r in self.records:
            if r.predicted_label == r.actual_label:
                correct += 1

        return correct / len(self.records)

    # -----------------------------
    # 2. False Positive Rate
    # -----------------------------
    def false_positive_rate(self) -> float:
        """
        FP / (FP + TN)
        Fraud incorrectly flagged as fraud when it's actually legit
        """
        fp = 0
        tn = 0

        for r in self.records:
            if r.predicted_label == "fraud" and r.actual_label == "legit":
                fp += 1
            elif r.predicted_label == "legit" and r.actual_label == "legit":
                tn += 1

        denom = fp + tn
        return fp / denom if denom > 0 else 0.0

    # -----------------------------
    # 3. Escalation Rate
    # -----------------------------
    def escalation_rate(self) -> float:
        """
        Escalated cases / Total cases
        """
        if not self.records:
            return 0.0

        escalated_count = sum(1 for r in self.records if r.escalated)

        return escalated_count / len(self.records)

    # -----------------------------
    # Summary Dashboard
    # -----------------------------
    def summary(self) -> Dict[str, Any]:
        return {
            "fraud_detection_accuracy": self.fraud_detection_accuracy(),
            "false_positive_rate": self.false_positive_rate(),
            "escalation_rate": self.escalation_rate(),
            "total_records": len(self.records),
        }


def predicted_label_from_decision(decision: str) -> str:
    return "fraud" if decision in {"REVIEW", "BLOCK", "ESCALATE"} else "legit"


def actual_label_from_review(decision: str) -> str:
    return "legit" if decision == "APPROVED" else "fraud"


class DriftStore:
    def __init__(self, path: str | None = None):
        self.path = path or settings.drift_log_file
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

    def append_review_outcome(
        self,
        case: Dict[str, Any],
        review: Dict[str, Any],
    ) -> Dict[str, Any]:
        record = {
            "case_id": case.get("case_id") or case.get("transaction_id"),
            "predicted_label": predicted_label_from_decision(case.get("decision", "")),
            "actual_label": actual_label_from_review(review.get("decision", "")),
            "escalated": case.get("decision") in {"REVIEW", "BLOCK", "ESCALATE"},
            "risk_score": case.get("risk_score"),
            "review_decision": review.get("decision"),
            "review_timestamp": review.get("timestamp"),
        }

        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        return record

    def load_records(self) -> List[PredictionRecord]:
        if not os.path.exists(self.path):
            return []

        records = []
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                records.append(
                    PredictionRecord(
                        predicted_label=row["predicted_label"],
                        actual_label=row["actual_label"],
                        escalated=bool(row["escalated"]),
                    )
                )

        return records

    def summary(self) -> Dict[str, Any]:
        return ModelDriftMonitor(self.load_records()).summary()
