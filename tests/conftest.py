from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api import app


@pytest.fixture()
def api_client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def analyze(api_client):
    def _analyze(payload: dict) -> dict:
        response = api_client.post("/analyze_transaction", json=payload)
        assert response.status_code == 200, response.text
        return response.json()["analysis"]

    return _analyze
