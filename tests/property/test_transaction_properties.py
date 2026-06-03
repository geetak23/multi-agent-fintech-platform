from __future__ import annotations

import unittest
from uuid import uuid4

try:
    import pytest
    from hypothesis import HealthCheck, given, settings
    from hypothesis import strategies as st
except ImportError as exc:  # Keeps existing unittest discovery flow intact.
    raise unittest.SkipTest("pytest and hypothesis are required for property tests") from exc


def transaction_payloads():
    safe_text = st.text(
        alphabet=st.characters(whitelist_categories=("Ll", "Lu", "Nd"), whitelist_characters=" -_"),
        min_size=1,
        max_size=30,
    )
    country = st.sampled_from(["US", "USA", "United States", "Germany", "Russia", "India"])

    return st.fixed_dictionaries(
        {
            "amount": st.floats(min_value=0, max_value=50000, allow_nan=False, allow_infinity=False),
            "merchant": safe_text,
            "merchant_category": st.sampled_from(["retail", "grocery", "crypto", "gambling", "travel"]),
            "device_id": safe_text,
            "location": country,
            "usual_country": st.just("US"),
            "current_country": country,
        }
    )


@pytest.mark.property
@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(payload=transaction_payloads())
def test_generated_transactions_keep_core_invariants(api_client, payload):
    suffix = uuid4().hex[:8].upper()
    payload = {
        **payload,
        "transaction_id": f"PROP-{suffix}",
        "user_id": f"USER-PROP-{suffix}",
    }

    response = api_client.post("/analyze_transaction", json=payload)
    assert response.status_code == 200, response.text

    analysis = response.json()["analysis"]
    assert 0 <= analysis["risk_score"] <= 100
    assert analysis["decision"] in {"APPROVE", "REVIEW", "BLOCK"}

    if analysis["decision"] == "BLOCK":
        assert analysis["abnormal_detected"] is True
        assert analysis["escalation_required"] is True


@pytest.mark.property
@settings(
    max_examples=10,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    card_number=st.text(alphabet=st.characters(min_codepoint=48, max_codepoint=57), min_size=13, max_size=19),
    account_number=st.text(alphabet=st.characters(min_codepoint=48, max_codepoint=57), min_size=6, max_size=14),
)
def test_generated_pii_values_never_echo_raw_values(api_client, card_number, account_number):
    suffix = uuid4().hex[:8].upper()
    payload = {
        "transaction_id": f"PII-PROP-{suffix}",
        "user_id": f"USER-PII-PROP-{suffix}",
        "amount": 100,
        "merchant": "retail",
        "merchant_category": "retail",
        "device_id": f"device-pii-prop-{suffix}",
        "location": "US",
        "usual_country": "US",
        "current_country": "US",
        "card_number": card_number,
        "account_number": account_number,
    }

    response = api_client.post("/analyze_transaction", json=payload)
    assert response.status_code == 200, response.text

    assert card_number not in response.text
    assert account_number not in response.text
