from typing import Any, Dict, List

from vectordb.vector_store import VectorStore


DEFAULT_FRAUD_PATTERNS: List[Dict[str, Any]] = [
    {
        "text": "High-value transaction from foreign location using VPN or anonymized device.",
        "metadata": {"risk_level": "HIGH", "fraud_type": "account_takeover"},
    },
    {
        "text": "Multiple rapid purchases across unrelated merchants from the same user.",
        "metadata": {"risk_level": "MEDIUM", "fraud_type": "velocity"},
    },
    {
        "text": "Crypto exchange transaction with device reuse and geolocation mismatch.",
        "metadata": {"risk_level": "HIGH", "fraud_type": "crypto_risk"},
    },
]

DEFAULT_COMPLIANCE_RULES: List[Dict[str, Any]] = [
    {
        "text": "Transactions above reporting thresholds may require AML review.",
        "metadata": {"rule": "AML-102", "framework": "BSA"},
    },
    {
        "text": "Unusual country compared with customer profile requires KYC review.",
        "metadata": {"rule": "KYC-301", "framework": "FinCEN CDD"},
    },
    {
        "text": "High-risk merchant categories such as crypto, gambling, and offshore services require enhanced due diligence.",
        "metadata": {"rule": "FRAUD-401", "framework": "OFAC"},
    },
]


class DocumentLoader:
    """
    Loads seed fraud/compliance knowledge into the vector store.
    """

    def __init__(self, vector_store: VectorStore | None = None):
        self.vector_store = vector_store or VectorStore()

    def seed_defaults(self) -> Dict[str, Any]:
        fraud_ids = [
            self.vector_store.add_fraud_pattern(item["text"], item["metadata"])
            for item in DEFAULT_FRAUD_PATTERNS
        ]
        compliance_ids = [
            self.vector_store.add_compliance_rule(item["text"], item["metadata"])
            for item in DEFAULT_COMPLIANCE_RULES
        ]

        return {
            "fraud_patterns_added": len(fraud_ids),
            "compliance_rules_added": len(compliance_ids),
            "fraud_ids": fraud_ids,
            "compliance_ids": compliance_ids,
            "stats": self.vector_store.stats(),
        }
