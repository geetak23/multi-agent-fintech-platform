# vectordb/chroma_client.py

"""
ChromaDB Client for AI Risk Intelligence Platform

Purpose:
- Store fraud embeddings
- Retrieve similar fraud cases
- Support semantic risk lookup

Collections:
- fraud_patterns
- compliance_rules
- audit_logs
"""

import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional

import chromadb
from chromadb.config import Settings
from config.settings import settings
from utils.logger import get_logger
from vectordb.embedding_service import EmbeddingService


class ChromaDBClient:
    """
    Wrapper around ChromaDB for:
    - Fraud pattern similarity search
    - Compliance semantic lookup
    - Audit trail vector storage
    """

    def __init__(
        self,
        persist_directory: str | None = None,
        embedding_model: str | None = None
    ):

        self.logger = get_logger("chroma_client")
        self.logger.info("Initializing ChromaDB")

        # Persistent local database
        self.client = chromadb.PersistentClient(
            path=persist_directory or settings.chroma_persist_directory,
            settings=Settings(anonymized_telemetry=False),
        )

        self.embedding_service = EmbeddingService(embedding_model)

        # Collections
        self.fraud_collection = self.client.get_or_create_collection(
            name="fraud_patterns",
            metadata={"description": "Known fraud patterns and attack vectors"}
        )

        self.compliance_collection = self.client.get_or_create_collection(
            name="compliance_rules",
            metadata={"description": "Compliance and regulatory requirements"}
        )

        self.audit_collection = self.client.get_or_create_collection(
            name="audit_logs",
            metadata={"description": "Audit reasoning chains and risk decisions"}
        )

        self.logger.info("ChromaDB initialized successfully")

    # =========================================================
    # EMBEDDING GENERATION
    # =========================================================

    def generate_embedding(self, text: str) -> List[float]:
        """
        Convert text into vector embedding.
        """
        return self.embedding_service.embed(text)

    # =========================================================
    # FRAUD PATTERN METHODS
    # =========================================================

    def add_fraud_pattern(
        self,
        case_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store fraud case/pattern into vector database.
        """

        record_id = str(uuid.uuid4())

        embedding = self.generate_embedding(case_text)

        metadata = metadata or {}
        metadata["created_at"] = datetime.utcnow().isoformat()

        self.fraud_collection.add(
            ids=[record_id],
            documents=[case_text],
            embeddings=[embedding],
            metadatas=[metadata]
        )

        self.logger.info("Fraud pattern stored: %s", record_id)

        return record_id

    def search_similar_fraud_cases(
        self,
        query_text: str,
        top_k: int = 5
    ) -> Dict[str, Any]:
        """
        Retrieve similar fraud patterns using semantic similarity.
        """

        query_embedding = self.generate_embedding(query_text)

        results = self.fraud_collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )

        return results

    def search(
        self,
        collection: str,
        query: str,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Generic search adapter used by agents.
        """

        if collection == "fraud_patterns":
            results = self.search_similar_fraud_cases(query, top_k)
        elif collection == "compliance_rules":
            results = self.search_compliance_rules(query, top_k)
        elif collection == "audit_logs":
            results = self.search_audit_logs(query, top_k)
        else:
            raise ValueError(f"Unknown ChromaDB collection: {collection}")

        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        ids = results.get("ids", [[]])[0]

        matches = []
        for index, document in enumerate(documents):
            distance = distances[index] if index < len(distances) else None
            score = 1 / (1 + distance) if isinstance(distance, (int, float)) else 0
            matches.append({
                "id": ids[index] if index < len(ids) else None,
                "document": document,
                "metadata": metadatas[index] if index < len(metadatas) else {},
                "distance": distance,
                "score": score,
            })

        return matches

    # =========================================================
    # COMPLIANCE METHODS
    # =========================================================

    def add_compliance_rule(
        self,
        rule_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store compliance rule or regulation text.
        """

        record_id = str(uuid.uuid4())

        embedding = self.generate_embedding(rule_text)

        metadata = metadata or {}
        metadata["created_at"] = datetime.utcnow().isoformat()

        self.compliance_collection.add(
            ids=[record_id],
            documents=[rule_text],
            embeddings=[embedding],
            metadatas=[metadata]
        )

        self.logger.info("Compliance rule stored: %s", record_id)

        return record_id

    def search_compliance_rules(
        self,
        query_text: str,
        top_k: int = 3
    ) -> Dict[str, Any]:
        """
        Retrieve relevant compliance regulations semantically.
        """

        query_embedding = self.generate_embedding(query_text)

        results = self.compliance_collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )

        return results

    # =========================================================
    # AUDIT LOG METHODS
    # =========================================================

    def add_audit_log(
        self,
        audit_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store audit reasoning chain.
        """

        record_id = str(uuid.uuid4())

        embedding = self.generate_embedding(audit_text)

        metadata = metadata or {}
        metadata["created_at"] = datetime.utcnow().isoformat()

        self.audit_collection.add(
            ids=[record_id],
            documents=[audit_text],
            embeddings=[embedding],
            metadatas=[metadata]
        )

        self.logger.info("Audit log stored: %s", record_id)

        return record_id

    def search_audit_logs(
        self,
        query_text: str,
        top_k: int = 5
    ) -> Dict[str, Any]:
        """
        Search historical audit logs semantically.
        """

        query_embedding = self.generate_embedding(query_text)

        results = self.audit_collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )

        return results

    # =========================================================
    # UTILITY METHODS
    # =========================================================

    def delete_record(
        self,
        collection_name: str,
        record_id: str
    ):
        """
        Delete a record from a collection.
        """

        collection = self.client.get_collection(collection_name)

        collection.delete(ids=[record_id])

        print(f"Deleted record {record_id} from {collection_name}")

    def collection_stats(self):
        """
        Print collection statistics.
        """

        print("\n========== COLLECTION STATS ==========")

        print(
            f"Fraud Patterns: "
            f"{self.fraud_collection.count()}"
        )

        print(
            f"Compliance Rules: "
            f"{self.compliance_collection.count()}"
        )

        print(
            f"Audit Logs: "
            f"{self.audit_collection.count()}"
        )

        print("======================================\n")


# =========================================================
# TESTING
# =========================================================

if __name__ == "__main__":

    chroma = ChromaDBClient()

    # -----------------------------------------------------
    # Add Fraud Pattern
    # -----------------------------------------------------

    fraud_case = """
    Multiple transactions from different IP addresses
    using same device fingerprint within 2 minutes.
    """

    chroma.add_fraud_pattern(
        case_text=fraud_case,
        metadata={
            "risk_level": "HIGH",
            "fraud_type": "Account Takeover"
        }
    )

    # -----------------------------------------------------
    # Search Similar Fraud Cases
    # -----------------------------------------------------

    results = chroma.search_similar_fraud_cases(
        query_text="Rapid transactions from multiple locations"
    )

    print("\nSimilar Fraud Results:")
    print(results)

    # -----------------------------------------------------
    # Add Compliance Rule
    # -----------------------------------------------------

    compliance_rule = """
    Transactions above $10,000 must trigger AML review
    according to FinCEN guidelines.
    """

    chroma.add_compliance_rule(
        rule_text=compliance_rule,
        metadata={
            "regulation": "AML",
            "jurisdiction": "US"
        }
    )

    # -----------------------------------------------------
    # Add Audit Log
    # -----------------------------------------------------

    audit_log = """
    Risk engine flagged transaction due to abnormal velocity,
    mismatched geolocation, and suspicious device history.
    """

    chroma.add_audit_log(
        audit_text=audit_log,
        metadata={
            "decision": "BLOCKED",
            "risk_score": 92
        }
    )

    # -----------------------------------------------------
    # Print Stats
    # -----------------------------------------------------

    chroma.collection_stats()


ChromaClient = ChromaDBClient
