import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from config.settings import settings

try:
    import psycopg2
    from psycopg2.extras import Json, RealDictCursor
except ImportError:  # pragma: no cover - exercised only when dependency is absent
    psycopg2 = None
    Json = None
    RealDictCursor = None


class CaseRepository:
    """
    Case store for analyst review lifecycle.

    Defaults to SQLite for simple local testing. Set STORAGE_BACKEND=postgres to
    persist cases in PostgreSQL using POSTGRES_DSN.
    """

    def __init__(self, db_path: str | None = None, backend: str | None = None):
        self.backend = (backend or settings.storage_backend).lower()
        self.db_path = db_path or settings.case_db_path
        if self.backend == "sqlite":
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _connect(self):
        if self.backend == "postgres":
            if psycopg2 is None:
                raise RuntimeError(
                    "psycopg2-binary is required when STORAGE_BACKEND=postgres"
                )
            return psycopg2.connect(
                settings.postgres_dsn,
                connect_timeout=settings.postgres_connect_timeout,
            )
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            if self.backend == "postgres":
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS review_cases (
                            case_id TEXT PRIMARY KEY,
                            transaction_id TEXT NOT NULL,
                            user_id TEXT NOT NULL,
                            status TEXT NOT NULL,
                            decision TEXT NOT NULL,
                            risk_score INTEGER NOT NULL,
                            abnormal_detected BOOLEAN NOT NULL,
                            escalation_required BOOLEAN NOT NULL,
                            escalation_reasons JSONB NOT NULL,
                            result_json JSONB NOT NULL,
                            review_json JSONB,
                            created_at TIMESTAMPTZ NOT NULL,
                            updated_at TIMESTAMPTZ NOT NULL
                        )
                        """
                    )
                    cur.execute(
                        """
                        CREATE INDEX IF NOT EXISTS idx_review_cases_status_created
                        ON review_cases (status, created_at DESC)
                        """
                    )
            else:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS review_cases (
                        case_id TEXT PRIMARY KEY,
                        transaction_id TEXT NOT NULL,
                        user_id TEXT NOT NULL,
                        status TEXT NOT NULL,
                        decision TEXT NOT NULL,
                        risk_score INTEGER NOT NULL,
                        abnormal_detected INTEGER NOT NULL,
                        escalation_required INTEGER NOT NULL,
                        escalation_reasons TEXT NOT NULL,
                        result_json TEXT NOT NULL,
                        review_json TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
            conn.commit()

    def upsert_case(self, case: Dict[str, Any]) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        case_id = case["case_id"]
        existing = self.get_case(case_id)
        created_at = existing["created_at"] if existing else now

        stored = {
            **case,
            "status": existing.get("status", "OPEN") if existing else case.get("status", "OPEN"),
            "created_at": created_at,
            "updated_at": now,
        }

        if self.backend == "postgres":
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO review_cases (
                            case_id, transaction_id, user_id, status, decision, risk_score,
                            abnormal_detected, escalation_required, escalation_reasons,
                            result_json, review_json, created_at, updated_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (case_id) DO UPDATE SET
                            user_id = EXCLUDED.user_id,
                            status = EXCLUDED.status,
                            decision = EXCLUDED.decision,
                            risk_score = EXCLUDED.risk_score,
                            abnormal_detected = EXCLUDED.abnormal_detected,
                            escalation_required = EXCLUDED.escalation_required,
                            escalation_reasons = EXCLUDED.escalation_reasons,
                            result_json = EXCLUDED.result_json,
                            review_json = EXCLUDED.review_json,
                            updated_at = EXCLUDED.updated_at
                        """,
                        (
                            stored["case_id"],
                            stored["transaction_id"],
                            stored["user_id"],
                            stored["status"],
                            stored["decision"],
                            int(stored["risk_score"]),
                            bool(stored.get("abnormal_detected")),
                            bool(stored.get("escalation_required")),
                            Json(stored.get("escalation_reasons", [])),
                            Json(stored.get("result", {})),
                            Json(stored.get("review")) if stored.get("review") else None,
                            stored["created_at"],
                            stored["updated_at"],
                        ),
                    )
                conn.commit()
            return stored

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO review_cases (
                    case_id, transaction_id, user_id, status, decision, risk_score,
                    abnormal_detected, escalation_required, escalation_reasons,
                    result_json, review_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    stored["case_id"],
                    stored["transaction_id"],
                    stored["user_id"],
                    stored["status"],
                    stored["decision"],
                    int(stored["risk_score"]),
                    int(bool(stored.get("abnormal_detected"))),
                    int(bool(stored.get("escalation_required"))),
                    json.dumps(stored.get("escalation_reasons", [])),
                    json.dumps(stored.get("result", {})),
                    json.dumps(stored.get("review")) if stored.get("review") else None,
                    stored["created_at"],
                    stored["updated_at"],
                ),
            )
            conn.commit()

        return stored

    def list_cases(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM review_cases"
        params: tuple[Any, ...] = ()
        if status:
            query += " WHERE status = %s" if self.backend == "postgres" else " WHERE status = ?"
            params = (status,)
        query += " ORDER BY created_at DESC"

        with self._connect() as conn:
            if self.backend == "postgres":
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, params)
                    return [self._row_to_case(row) for row in cur.fetchall()]

            conn.row_factory = sqlite3.Row
            return [self._row_to_case(row) for row in conn.execute(query, params).fetchall()]

    def get_case(self, case_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            if self.backend == "postgres":
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        "SELECT * FROM review_cases WHERE case_id = %s",
                        (case_id,),
                    )
                    row = cur.fetchone()
                    return self._row_to_case(row) if row else None

            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM review_cases WHERE case_id = ?",
                (case_id,),
            ).fetchone()
            return self._row_to_case(row) if row else None

    def submit_review(
        self,
        case_id: str,
        review: Dict[str, Any],
        status: str = "CLOSED",
    ) -> Dict[str, Any]:
        existing = self.get_case(case_id)
        if not existing:
            raise KeyError(case_id)

        now = datetime.now(timezone.utc).isoformat()
        existing["status"] = status
        existing["review"] = review
        existing["updated_at"] = now

        with self._connect() as conn:
            if self.backend == "postgres":
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE review_cases
                        SET status = %s, review_json = %s, updated_at = %s
                        WHERE case_id = %s
                        """,
                        (status, Json(review), now, case_id),
                    )
                conn.commit()
                return existing

            conn.execute(
                """
                UPDATE review_cases
                SET status = ?, review_json = ?, updated_at = ?
                WHERE case_id = ?
                """,
                (status, json.dumps(review), now, case_id),
            )
            conn.commit()

        return existing

    def _row_to_case(self, row) -> Dict[str, Any]:
        escalation_reasons = row["escalation_reasons"]
        result = row["result_json"]
        review = row["review_json"]

        if isinstance(escalation_reasons, str):
            escalation_reasons = json.loads(escalation_reasons)
        if isinstance(result, str):
            result = json.loads(result)
        if isinstance(review, str):
            review = json.loads(review) if review else None

        return {
            "case_id": row["case_id"],
            "transaction_id": row["transaction_id"],
            "user_id": row["user_id"],
            "status": row["status"],
            "decision": row["decision"],
            "risk_score": row["risk_score"],
            "abnormal_detected": bool(row["abnormal_detected"]),
            "escalation_required": bool(row["escalation_required"]),
            "escalation_reasons": escalation_reasons,
            "result": result,
            "review": review,
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }
