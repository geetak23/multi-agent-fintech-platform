from __future__ import annotations

import unittest

try:
    import pytest
except ImportError as exc:  # Keeps existing unittest discovery flow intact.
    raise unittest.SkipTest("pytest is required for scenario tests") from exc

from tests.fixtures.transactions import load_risk_scenarios


RISK_SCENARIOS = load_risk_scenarios()
PII_SCENARIOS = [
    scenario
    for scenario in RISK_SCENARIOS
    if "raw_values_absent" in scenario["expected"]
]


@pytest.mark.scenario
@pytest.mark.parametrize(
    "scenario",
    RISK_SCENARIOS,
    ids=[item["name"] for item in RISK_SCENARIOS],
)
def test_transaction_risk_scenario_outcomes(analyze, scenario):
    analysis = analyze(scenario["payload"])
    explanation = analysis["decision_explanation"]
    expected = scenario["expected"]

    assert analysis["decision"] == expected["decision"]
    assert explanation["primary_classification"] == expected["classification"]
    assert 0 <= analysis["risk_score"] <= 100
    assert analysis["model_version"]
    assert analysis["rule_version"]


@pytest.mark.scenario
@pytest.mark.parametrize(
    "scenario",
    PII_SCENARIOS,
    ids=[scenario["name"] for scenario in PII_SCENARIOS],
)
def test_pii_scenarios_mask_sensitive_fields(api_client, scenario):
    response = api_client.post("/analyze_transaction", json=scenario["payload"])
    assert response.status_code == 200, response.text

    response_text = response.text
    body = response.json()
    qa_payload = body["analysis"]["agent_results"]["qa"]["sanitized_payload"]
    expected = scenario["expected"]

    for raw_value in expected["raw_values_absent"]:
        assert raw_value not in response_text
    assert qa_payload["card_number"].startswith("TOKEN_")
    assert qa_payload["account_number"].startswith("TOKEN_")
    assert qa_payload["masked_card"] == expected["masked_card"]
    assert set(qa_payload["_pii_masked_fields"]) == set(expected["masked_fields"])
