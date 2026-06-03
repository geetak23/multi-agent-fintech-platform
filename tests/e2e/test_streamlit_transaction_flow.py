from __future__ import annotations

import os
import unittest

try:
    import pytest
except ImportError as exc:  # Keeps existing unittest discovery flow intact.
    raise unittest.SkipTest("pytest and pytest-playwright are required for e2e tests") from exc

from tests.e2e.pages.transaction_input_page import TransactionInputPage
from tests.fixtures.transactions import load_risk_scenarios


STREAMLIT_BASE_URL = os.getenv("STREAMLIT_BASE_URL", "http://127.0.0.1:8501")
UI_SCENARIOS = [
    scenario
    for scenario in load_risk_scenarios()
    if scenario["name"] in {"safe_normal_transaction", "pii_masking_transaction"}
]


@pytest.mark.e2e
@pytest.mark.parametrize("scenario", UI_SCENARIOS, ids=[item["name"] for item in UI_SCENARIOS])
def test_streamlit_transaction_input_flow(page, scenario):
    transaction_page = TransactionInputPage(page, STREAMLIT_BASE_URL)

    transaction_page.open()
    transaction_page.fill_transaction(scenario["payload"])
    transaction_page.analyze()

    transaction_page.expect_analysis_complete()
    transaction_page.expect_classification(scenario["expected"]["classification"])
    transaction_page.expect_decision(scenario["expected"]["decision"])

    raw_values = scenario["expected"].get("raw_values_absent", [])
    transaction_page.expect_raw_values_absent(raw_values)
