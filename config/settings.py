import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    api_base_url: str = os.getenv("API_BASE_URL", "http://localhost:8000")
    audit_log_file: str = os.getenv("AUDIT_LOG_FILE", "logs/audit_logs.jsonl")
    drift_log_file: str = os.getenv("DRIFT_LOG_FILE", "logs/drift_records.jsonl")
    case_db_path: str = os.getenv("CASE_DB_PATH", "data/cases.db")
    storage_backend: str = os.getenv("STORAGE_BACKEND", "sqlite").lower()
    postgres_dsn: str = os.getenv(
        "POSTGRES_DSN",
        "postgresql://postgres:admin@localhost:5431/riskdb",
    )
    postgres_connect_timeout: int = int(os.getenv("POSTGRES_CONNECT_TIMEOUT", "3"))

    redis_host: str = os.getenv("REDIS_HOST", "127.0.0.1")
    redis_port: int = int(os.getenv("REDIS_PORT", "6379"))
    redis_db: int = int(os.getenv("REDIS_DB", "0"))
    redis_password: str | None = os.getenv("REDIS_PASSWORD")

    chroma_persist_directory: str = os.getenv("CHROMA_PERSIST_DIRECTORY", "./chroma_storage")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    vector_store_file: str = os.getenv("VECTOR_STORE_FILE", "data/vector_store.jsonl")
    use_chroma: bool = os.getenv("USE_CHROMA", "false").lower() in {"1", "true", "yes"}
    use_sentence_transformers: bool = os.getenv(
        "USE_SENTENCE_TRANSFORMERS", "false"
    ).lower() in {"1", "true", "yes"}

    langchain_project: str = os.getenv("LANGCHAIN_PROJECT", "AI_RISK_PLATFORM")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    default_model_version: str = os.getenv("MODEL_VERSION", "risk-platform-v1.0.0")


settings = Settings()
