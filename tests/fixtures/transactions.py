from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from uuid import uuid4


def fresh_suffix() -> str:
    return uuid4().hex[:8].upper()


def normal_transaction(name: str = "SAFE") -> dict:
    suffix = fresh_suffix()
    return {
        "transaction_id": f"{name}-{suffix}",
        "user_id": f"USER-{name}-{suffix}",
        "amount": 35.75,
        "merchant": "grocery store",
        "merchant_category": "retail",
        "device_id": f"device-{name.lower()}-{suffix}",
        "location": "US",
        "usual_country": "US",
        "current_country": "US",
    }


def with_updates(payload: dict, **updates) -> dict:
    updated = deepcopy(payload)
    updated.update(updates)
    return updated


def _render_placeholders(value, *, case_name: str, suffix: str):
    if isinstance(value, str):
        return value.format(case=case_name, suffix=suffix)
    if isinstance(value, dict):
        return {
            key: _render_placeholders(item, case_name=case_name, suffix=suffix)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [
            _render_placeholders(item, case_name=case_name, suffix=suffix)
            for item in value
        ]
    return value


def load_risk_scenarios(path: Path | None = None) -> list[dict]:
    scenario_path = path or Path(__file__).with_name("risk_scenarios.json")
    return load_transaction_scenarios(scenario_path)


def load_eval_scenarios(path: Path | None = None) -> list[dict]:
    scenario_path = path or Path(__file__).with_name("eval_scenarios.json")
    return load_transaction_scenarios(scenario_path)


def load_transaction_scenarios(path: Path) -> list[dict]:
    raw_scenarios = json.loads(path.read_text(encoding="utf-8"))
    scenarios = []

    for raw in raw_scenarios:
        case_name = raw["name"]
        case_prefix = case_name.upper().replace("_", "-")
        suffix = fresh_suffix()
        payload = normal_transaction(case_prefix)
        updates = _render_placeholders(
            raw.get("payload", {}),
            case_name=case_name,
            suffix=suffix,
        )
        payload.update(updates)

        scenarios.append(
            {
                "name": case_name,
                "payload": payload,
                "expected": raw.get("expected", {}),
            }
        )

    return scenarios
