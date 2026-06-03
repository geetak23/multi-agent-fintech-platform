import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from config.settings import settings
from vectordb.embedding_service import EmbeddingService


class VectorStore:
    """
    High-level vector store facade.

    Uses a safe local JSON store by default. Set USE_CHROMA=true to route
    through ChromaDB in environments where the Chroma/Torch stack is healthy.
    """

    def __init__(self, client: Optional[Any] = None):
        self.client = client
        self.embedding_service = EmbeddingService()
        self.path = settings.vector_store_file
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

        if settings.use_chroma and self.client is None:
            from vectordb.chroma_client import ChromaDBClient

            self.client = ChromaDBClient()

    def search_fraud_patterns(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if self.client:
            return self.client.search("fraud_patterns", query, top_k)
        return self._search_local("fraud_patterns", query, top_k)

    def search_compliance_rules(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if self.client:
            return self.client.search("compliance_rules", query, top_k)
        return self._search_local("compliance_rules", query, top_k)

    def add_fraud_pattern(self, text: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        if self.client:
            return self.client.add_fraud_pattern(text, metadata)
        return self._add_local("fraud_patterns", text, metadata)

    def add_compliance_rule(self, text: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        if self.client:
            return self.client.add_compliance_rule(text, metadata)
        return self._add_local("compliance_rules", text, metadata)

    def add_audit_log(self, text: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        if self.client:
            return self.client.add_audit_log(text, metadata)
        return self._add_local("audit_logs", text, metadata)

    def stats(self) -> Dict[str, int]:
        rows = self._load_local()
        return {
            "fraud_patterns": sum(1 for row in rows if row["collection"] == "fraud_patterns"),
            "compliance_rules": sum(1 for row in rows if row["collection"] == "compliance_rules"),
            "audit_logs": sum(1 for row in rows if row["collection"] == "audit_logs"),
        }

    def _add_local(
        self,
        collection: str,
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        record_id = str(uuid.uuid4())
        record = {
            "id": record_id,
            "collection": collection,
            "document": text,
            "metadata": metadata or {},
            "embedding": self.embedding_service.embed(text),
            "created_at": datetime.utcnow().isoformat(),
        }

        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        return record_id

    def _search_local(self, collection: str, query: str, top_k: int) -> List[Dict[str, Any]]:
        query_terms = set(query.lower().split())
        matches = []

        for row in self._load_local():
            if row["collection"] != collection:
                continue

            document_terms = set(row["document"].lower().split())
            overlap = len(query_terms & document_terms)
            score = overlap / max(len(query_terms), 1)

            if score > 0:
                matches.append({
                    "id": row["id"],
                    "document": row["document"],
                    "metadata": row["metadata"],
                    "distance": None,
                    "score": score,
                })

        return sorted(matches, key=lambda item: item["score"], reverse=True)[:top_k]

    def _load_local(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.path):
            return []

        rows = []
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rows.append(json.loads(line))
        return rows
