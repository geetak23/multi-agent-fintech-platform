# Architecture

## System Flow

```text
Streamlit Dashboard / API Client
        |
        v
FastAPI Backend
        |
        v
PII Sanitization
        |
        v
Risk Orchestrator
        |
        +--> Fraud Agent
        +--> Compliance Agent
        +--> QA Governance Agent
        |
        v
Final Risk Decision
        |
        +--> Decision Explanation
        +--> Human Review Queue
        +--> Audit Logs
        +--> Telemetry
        +--> Drift Monitoring
```

## Runtime Components

- `ui_app/main_streamlit_app.py` provides the analyst-facing dashboard.
- `backend/api.py` exposes transaction analysis, audit logs, review queue, telemetry, and drift endpoints.
- `security/pii.py` masks and tokenizes sensitive transaction fields before orchestration.
- `core_workflows/orchestrator.py` coordinates fraud, compliance, and QA governance agents.
- `agents/fraud_agent.py` applies fraud rules, memory signals, vector checks, and routed LLM-style explanations.
- `agents/compliance_agent.py` evaluates AML/KYC/compliance-style rule findings.
- `agents/qa_governance_agent.py` validates governance controls such as PII handling, confidence, policy violations, and hallucination risk.
- `case_management/case_repository.py` persists high-risk cases for analyst review.
- `observability/` records audit logs, telemetry, and tracing metadata.
- `monitoring/model_drift.py` tracks reviewed outcomes and drift-style metrics.

## AI and LLM Behavior

The project uses an LLM routing layer and structured prompt/response contracts, but the default LLM client returns deterministic mock responses. This keeps tests reproducible and avoids requiring live model credentials for the core demo. The architecture is ready for OpenAI or Azure OpenAI integration through the `llm/` module.

## Guardrails

- PII masking/tokenization for card numbers, account numbers, SSNs, passwords, PINs, and CVVs.
- Structured fraud explanation validation.
- Rule-based fraud and compliance checks.
- QA governance validation for confidence, policy violations, and hallucination risk.
- Human review escalation for abnormal or high-risk outcomes.
- Audit logs with decision metadata, citations, model version, rule version, and timestamps.

## Test Architecture

```text
tests/
  fixtures/
    risk_scenarios.json
    eval_scenarios.json
    transactions.py

  scenarios/
    Data-driven transaction outcome tests

  property/
    Hypothesis-generated transaction invariant tests

  evals/
    Data-driven AI guardrail and explanation-quality checks

  e2e/
    Playwright tests using Page Object Model classes
```

The test strategy combines deterministic API regression tests, data-driven business scenarios, property-based invariant checks, AI guardrail evaluation tests, and UI automation through a Page Object Model.
