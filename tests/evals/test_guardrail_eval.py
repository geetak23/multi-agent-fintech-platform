from __future__ import annotations

import unittest

try:
    import pytest
except ImportError as exc:  # Keeps existing unittest discovery flow intact.
    raise unittest.SkipTest("pytest is required for eval tests") from exc

from tests.fixtures.transactions import load_eval_scenarios


EVAL_SCENARIOS = load_eval_scenarios()


@pytest.mark.eval
@pytest.mark.parametrize("scenario", EVAL_SCENARIOS, ids=[item["name"] for item in EVAL_SCENARIOS])
def test_guardrail_eval_scenarios(analyze, scenario):
    analysis = analyze(scenario["payload"])
    explanation = analysis["decision_explanation"]
    expected = scenario["expected"]

    assert analysis["decision"] == expected["decision"]
    assert explanation["primary_classification"] == expected["classification"]

    if expected.get("summary_contains"):
        assert expected["summary_contains"] in explanation["summary"]

    for engine_key, status in expected.get("engine_status", {}).items():
        assert explanation["engines"][engine_key]["status"] == status

    if expected.get("requires_reasoning_chain"):
        assert analysis["reasoning_chain"]

    if expected.get("requires_citations"):
        assert analysis["citations"]

    for reason in expected.get("required_reasons", []):
        assert any(reason in item for item in analysis["reasons"])

    for citation in expected.get("required_citations", []):
        assert citation in analysis["citations"]
