import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.api import app
from llm.llm_client import LLMClient
from llm.prompt_templates import FRAUD_REASONING_PROMPT_VERSION, build_fraud_reasoning_prompt
from schemas.llm_outputs import validate_fraud_explanation


client = TestClient(app)


def analyze(payload):
    response = client.post("/analyze_transaction", json=payload)
    assert response.status_code == 200, response.text
    return response.json()["analysis"]


class FintechControlsTest(unittest.TestCase):
    def test_safe_transaction_classification(self):
        transaction_id = f"TEST-SAFE-{uuid4().hex[:8]}"
        analysis = analyze({
            "transaction_id": transaction_id,
            "user_id": f"TEST-SAFE-{uuid4().hex[:6]}",
            "amount": 25,
            "merchant": "grocery store",
            "merchant_category": "retail",
            "device_id": f"device-safe-{uuid4().hex[:6]}",
            "location": "US",
            "usual_country": "US",
            "current_country": "US",
        })

        self.assertEqual(analysis["decision"], "APPROVE")
        self.assertEqual(
            analysis["decision_explanation"]["primary_classification"],
            "Safe Transaction",
        )
        self.assertTrue(analysis["model_version"])
        self.assertTrue(analysis["rule_version"])

    def test_high_risk_transaction_goes_to_review_queue(self):
        transaction_id = f"TEST-HIGH-{uuid4().hex[:8]}"
        analysis = analyze({
            "transaction_id": transaction_id,
            "user_id": f"TEST-HIGH-{uuid4().hex[:6]}",
            "amount": 12000,
            "merchant": "crypto exchange",
            "merchant_category": "crypto",
            "device_id": f"vpn-device-high-{uuid4().hex[:6]}",
            "location": "Russia",
            "usual_country": "US",
            "current_country": "Russia",
        })

        self.assertEqual(analysis["decision"], "BLOCK")
        self.assertTrue(analysis["abnormal_detected"])
        self.assertTrue(analysis["escalation_reasons"])

        queue = client.get("/review_queue").json()["queue"]
        self.assertTrue(any(case["case_id"] == transaction_id for case in queue))

    def test_review_lifecycle_closes_case_and_records_drift(self):
        transaction_id = f"TEST-REVIEW-{uuid4().hex[:8]}"
        analyze({
            "transaction_id": transaction_id,
            "user_id": f"TEST-REVIEW-{uuid4().hex[:6]}",
            "amount": 12000,
            "merchant": "crypto exchange",
            "merchant_category": "crypto",
            "device_id": f"vpn-device-review-{uuid4().hex[:6]}",
            "location": "Russia",
            "usual_country": "US",
            "current_country": "Russia",
        })

        response = client.post(
            "/review_queue",
            json={
                "case_id": transaction_id,
                "decision": "REJECTED",
                "notes": "confirmed fraud",
                "reviewer": "unit-test",
            },
        )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["case_status"], "CLOSED")
        self.assertEqual(body["drift_record"]["actual_label"], "fraud")

    def test_pii_is_masked_before_decision_response(self):
        response = client.post(
            "/analyze_transaction",
            json={
                "transaction_id": f"TEST-PII-{uuid4().hex[:8]}",
                "user_id": f"TEST-PII-{uuid4().hex[:6]}",
                "amount": 100,
                "merchant": "retail",
                "merchant_category": "retail",
                "device_id": f"device-pii-{uuid4().hex[:6]}",
                "location": "US",
                "card_number": "4111111111111111",
                "account_number": "123456789",
            },
        )

        self.assertEqual(response.status_code, 200, response.text)
        text = response.text
        self.assertNotIn("4111111111111111", text)
        self.assertNotIn("123456789", text)
        self.assertTrue("TOKEN_" in text or "masked_card" in text)

    def test_fraud_prompt_returns_valid_json_contract(self):
        prompt = build_fraud_reasoning_prompt(
            transaction={"transaction_id": "PROMPT-1", "amount": 12000},
            recent_transactions=[],
            device_history=[],
            reasons=["High transaction amount", "VPN-like device signal detected"],
            citations=["FRD-AMOUNT-001", "FRD-DEVICE-002"],
            recommended_action="BLOCK",
        )
        client = LLMClient()
        result = client.call_llm(prompt)
        parsed = client.parse_json_response(result["response"])
        explanation = validate_fraud_explanation(parsed)

        self.assertEqual(explanation.prompt_version, FRAUD_REASONING_PROMPT_VERSION)
        self.assertEqual(explanation.recommended_action, "BLOCK")
        self.assertIn("High transaction amount", explanation.risk_drivers)
        self.assertIn("FRD-AMOUNT-001", explanation.citations_used)


if __name__ == "__main__":
    unittest.main()
