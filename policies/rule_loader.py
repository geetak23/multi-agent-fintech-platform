import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict


ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=None)
def load_rule_config(relative_path: str) -> Dict[str, Any]:
    path = ROOT / relative_path
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_risk_rules() -> Dict[str, Any]:
    return load_rule_config("config/risk_rules.json")


def load_compliance_rules() -> Dict[str, Any]:
    return load_rule_config("config/compliance_rules.json")
