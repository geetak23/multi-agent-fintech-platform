import json
import os
import hashlib
from datetime import datetime
from uuid import uuid4
from typing import Any, Dict, List

from config.settings import settings
from utils.logger import get_logger

try:
    import psycopg2
    from psycopg2.extras import Json
except ImportError:  # pragma: no cover - exercised only when dependency is absent
    psycopg2 = None
    Json = None

LOG_FILE = settings.audit_log_file
logger = get_logger("audit_logger")

os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)


class AuditLogger:
    @staticmethod
    def _use_postgres() -> bool:
        return settings.storage_backend == "postgres"

    @staticmethod
    def _connect_postgres():
        if psycopg2 is None:
            raise RuntimeError("psycopg2-binary is required when STORAGE_BACKEND=postgres")
        return psycopg2.connect(
            settings.postgres_dsn,
            connect_timeout=settings.postgres_connect_timeout,
        )

    @staticmethod
    def _init_postgres() -> None:
        with AuditLogger._connect_postgres() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_events (
                        event_id TEXT PRIMARY KEY,
                        timestamp TIMESTAMPTZ NOT NULL,
                        agent_name TEXT,
                        event_type TEXT NOT NULL,
                        prompt JSONB,
                        response JSONB,
                        model_used TEXT,
                        model_version TEXT,
                        rule_version TEXT,
                        confidence DOUBLE PRECISION,
                        latency_ms INTEGER,
                        escalation_reason TEXT,
                        citations JSONB NOT NULL,
                        previous_hash TEXT NOT NULL,
                        event_hash TEXT NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_audit_events_timestamp
                    ON audit_events (timestamp DESC)
                    """
                )
            conn.commit()

    @staticmethod
    def _last_hash() -> str:
        if AuditLogger._use_postgres():
            AuditLogger._init_postgres()
            with AuditLogger._connect_postgres() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT event_hash
                        FROM audit_events
                        ORDER BY timestamp DESC
                        LIMIT 1
                        """
                    )
                    row = cur.fetchone()
                    return row[0] if row else "GENESIS"

        if not os.path.exists(LOG_FILE):
            return "GENESIS"

        with open(LOG_FILE, "rb") as f:
            try:
                f.seek(-2, os.SEEK_END)
                while f.read(1) != b"\n":
                    f.seek(-2, os.SEEK_CUR)
            except OSError:
                f.seek(0)

            last_line = f.readline().decode("utf-8", errors="ignore").strip()

        if not last_line:
            return "GENESIS"

        try:
            return json.loads(last_line).get("event_hash", "GENESIS")
        except json.JSONDecodeError:
            return "GENESIS"

    @staticmethod
    def _hash_event(log_entry):
        canonical = json.dumps(log_entry, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def list_events(limit: int = 100) -> List[Dict[str, Any]]:
        if AuditLogger._use_postgres():
            AuditLogger._init_postgres()
            with AuditLogger._connect_postgres() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT event_id, timestamp, agent_name, event_type, prompt, response,
                               model_used, model_version, rule_version, confidence, latency_ms,
                               escalation_reason, citations, previous_hash, event_hash
                        FROM audit_events
                        ORDER BY timestamp DESC
                        LIMIT %s
                        """,
                        (limit,),
                    )
                    columns = [desc[0] for desc in cur.description]
                    return [
                        {
                            key: str(value) if key == "timestamp" else value
                            for key, value in zip(columns, row)
                        }
                        for row in cur.fetchall()
                    ]

        if not os.path.exists(LOG_FILE):
            return []

        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()[-limit:]

        events = []
        for line in lines:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                logger.warning("Skipping invalid audit log line")
        return list(reversed(events))

    @staticmethod
    def log_event(
        prompt,
        response,
        model_used,
        confidence,
        latency,
        escalation_reason=None,
        citations=None,
        agent_name=None
    ):

        previous_hash = AuditLogger._last_hash()

        log_entry = {
            "event_id": str(uuid4()),
            "timestamp": datetime.utcnow().isoformat(),
            "agent_name": agent_name,
            "event_type": "risk_decision",
            "prompt": prompt,
            "response": response,
            "model_used": model_used,
            "model_version": response.get("model_version") if isinstance(response, dict) else None,
            "rule_version": response.get("rule_version") if isinstance(response, dict) else None,
            "confidence": confidence,
            "latency_ms": latency,
            "escalation_reason": escalation_reason,
            "citations": citations or [],
            "previous_hash": previous_hash,
        }
        log_entry["event_hash"] = AuditLogger._hash_event(log_entry)

        if AuditLogger._use_postgres():
            AuditLogger._init_postgres()
            with AuditLogger._connect_postgres() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO audit_events (
                            event_id, timestamp, agent_name, event_type, prompt, response,
                            model_used, model_version, rule_version, confidence, latency_ms,
                            escalation_reason, citations, previous_hash, event_hash
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            log_entry["event_id"],
                            log_entry["timestamp"],
                            log_entry["agent_name"],
                            log_entry["event_type"],
                            Json(log_entry["prompt"]),
                            Json(log_entry["response"]),
                            log_entry["model_used"],
                            log_entry["model_version"],
                            log_entry["rule_version"],
                            log_entry["confidence"],
                            log_entry["latency_ms"],
                            log_entry["escalation_reason"],
                            Json(log_entry["citations"]),
                            log_entry["previous_hash"],
                            log_entry["event_hash"],
                        ),
                    )
                conn.commit()
        else:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry) + "\n")

        logger.info("Audit event recorded: %s", log_entry["event_id"])
        return log_entry
