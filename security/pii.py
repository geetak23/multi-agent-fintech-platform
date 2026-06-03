import hashlib
import re
from typing import Any, Dict, List


SENSITIVE_FIELDS = {"card_number", "account_number", "ssn", "password", "pin", "cvv"}


def tokenize(value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    return f"TOKEN_{digest[:12]}"


def mask_card_number(value: str) -> str:
    clean = re.sub(r"\D", "", value)
    if len(clean) < 4:
        return "INVALID_CARD"
    return f"XXXX-XXXX-XXXX-{clean[-4:]}"


def sanitize_transaction(payload: Dict[str, Any]) -> Dict[str, Any]:
    sanitized = payload.copy()
    masked_fields: List[str] = []

    for field in list(sanitized.keys()):
        if field not in SENSITIVE_FIELDS:
            continue

        if sanitized.get(field) in {None, ""}:
            sanitized.pop(field, None)
            continue

        raw_value = str(sanitized[field])
        sanitized[field] = tokenize(raw_value)
        masked_fields.append(field)

        if field == "card_number":
            sanitized["masked_card"] = mask_card_number(raw_value)

    sanitized["_pii_masked_fields"] = masked_fields
    return sanitized


def safe_prompt_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    return sanitize_transaction(payload)
