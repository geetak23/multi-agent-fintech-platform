Multi-Agent Fintech Risk Intelligence Platform
==============================================

AI-assisted transaction risk platform that combines fraud detection, compliance checks, governance validation, audit logging, human review workflows, and model monitoring.

This project helps fintech teams detect risky transactions faster, explain fraud/compliance decisions, protect sensitive data, and maintain audit-ready human review workflows.

The default LLM client uses deterministic mock/routed responses so the demo and tests are reproducible without live model credentials. The `llm/` layer is structured so real OpenAI or Azure OpenAI calls can be connected later.

Why This Project Matters
------------------------

Financial platforms need to make fast risk decisions without losing explainability, auditability, or human oversight. This project demonstrates how an AI-assisted fintech workflow can combine deterministic rules, agent-style reasoning, PII protection, and analyst review into one practical risk intelligence system.

The goal is not just to classify a transaction as safe or risky. The platform also explains why a decision was made, preserves audit metadata, masks sensitive information, and routes high-risk cases to a human review queue. That makes the system closer to how real fintech risk, compliance, and governance teams operate.

Highlights
----------

- Multi-agent orchestration for fraud, compliance, and QA governance decisions.
- FastAPI backend for transaction analysis, audit logs, review queue, telemetry, and drift monitoring.
- Streamlit dashboard for transaction input, explainability, escalated cases, analyst review, and monitoring.
- Rule-based controls with LLM-style JSON output contracts for explainable decisions.
- PII masking/tokenization before decision responses.
- SQLite/Postgres-ready case management and Redis-backed memory support.
- Unit tests covering safe transactions, high-risk review routing, review lifecycle, PII masking, and fraud explanation schema validation.

Tech Stack
----------

- Python, FastAPI, Streamlit
- Pydantic, SQLAlchemy
- Redis, PostgreSQL, ChromaDB
- OpenTelemetry, Prometheus client
- LangChain/LangGraph/CrewAI-ready architecture

Key Engineering Decisions
-------------------------

- FastAPI is used for the backend so transaction analysis, review queues, audit logs, telemetry, and monitoring endpoints are exposed through a clean API layer.
- Streamlit is used for the dashboard because it allows fast iteration on analyst-facing workflows such as transaction input, decision explanation, escalated cases, and monitoring.
- The risk pipeline is split into specialized agents for fraud, compliance, and QA governance so each concern stays understandable and testable.
- Deterministic mock/routed LLM responses are used by default so demos and tests remain reproducible without live model credentials.
- PII masking and tokenization happen before sensitive values are returned to the UI, reducing the risk of leaking card numbers, account numbers, SSNs, PINs, or CVVs.
- SQLite is used as the default local case store, with Postgres-ready configuration for a more production-like setup.
- The test suite is organized by purpose: regression tests for core behavior, scenario tests for business outcomes, property tests for invariants, eval tests for AI guardrails, and e2e tests for the Streamlit workflow.

Project Architecture
--------------------

```text
Streamlit Dashboard
        |
        v
FastAPI Backend
        |
        v
Transaction Sanitization
        |
        v
Risk Orchestrator
        |
        +--> Fraud Agent --------+
        |                        |
        +--> Compliance Agent ---+--> Decision Explanation
        |                        |    Risk Score
        +--> QA Governance Agent-+    Citations / Reasoning Chain
        |
        v
Case Management + Human Review Queue
        |
        v
Audit Logs + Telemetry + Drift Monitoring
```

The platform starts with transaction input from the Streamlit dashboard or API. The backend sanitizes sensitive data, then the orchestrator coordinates fraud, compliance, and QA governance agents. Their outputs are combined into an explainable risk decision with citations, model metadata, and review-routing logic. High-risk cases are persisted for analyst review, while audit logs, telemetry, and drift metrics support governance and monitoring.

For a deeper component-level view, see [docs/architecture.md](docs/architecture.md).

AI Guardrails
-------------

The project implements AI guardrails through PII masking, policy validation, structured output checks, rule-based risk controls, human review escalation, audit logging, and drift monitoring.

- Sensitive fields such as card numbers, account numbers, SSNs, passwords, PINs, and CVVs are masked or tokenized.
- QA governance checks flag policy violations, hallucination risk, low-confidence decisions, and escalation requirements.
- Fraud and compliance agents combine deterministic rules with LLM-style decision explanations.
- Structured JSON output validation keeps fraud explanations consistent and machine-checkable.
- High-risk or abnormal transactions are routed to a human review queue.
- Audit logs preserve reasoning chains, citations, model versions, rule versions, timestamps, and decision metadata.

Project Structure
-----------------

```text
agents/             Fraud, compliance, and QA governance agents
backend/            FastAPI service
case_management/    Case persistence and analyst review lifecycle
config/             Rules and settings
core_workflows/     Orchestration and risk pipeline
llm/                LLM routing, prompts, and response validation helpers
monitoring/         Drift metrics
observability/      Audit logging, tracing, and telemetry
security/           PII masking and tokenization
tests/              Regression tests for core controls
ui_app/             Streamlit dashboard
```

How to Demo
-----------

1. Start the backend:

```powershell
uvicorn backend.api:app --reload
```

2. Start the Streamlit dashboard:

```powershell
streamlit run ui_app/main_streamlit_app.py
```

3. Open the dashboard at `http://localhost:8501`.

4. Try a safe transaction:

```text
User ID: USER-DEMO-SAFE
Amount: 35.75
Merchant: grocery store
Country: US
Device ID: device-demo-safe
Merchant Category: retail
Usual Country: US
```

Expected result: `APPROVE`, `Safe Transaction`.

5. Try a high-risk transaction:

```text
User ID: USER-DEMO-RISK
Amount: 12000
Merchant: crypto exchange
Country: Russia
Device ID: vpn-device-demo-risk
Merchant Category: crypto
Usual Country: US
```

Expected result: `BLOCK`, with fraud/compliance reasons, citations, audit metadata, and review escalation.

6. To demo PII masking, add sample values in the advanced fields:

```text
Card Number: 5555555555554444
Account Number: 9876543210
```

Expected result: raw values are not echoed; the response shows tokenized values and a masked card format such as `XXXX-XXXX-XXXX-5140`.

Quick Start
-----------

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Start the API:

```powershell
uvicorn backend.api:app --reload
```

Start the dashboard in a second terminal:

```powershell
streamlit run ui_app/main_streamlit_app.py
```

Optional local services:

```powershell
docker compose -f docker/docker-compose.yml up -d
```

Tests
-----

Existing regression tests can be run without installing the optional dev test stack:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests
```

AI-Driven Test Suite
--------------------

The project includes a staged AI-driven test suite structure for validating deterministic controls, scenario outcomes, generated transaction invariants, and AI guardrail behavior.

```text
tests/
  fixtures/      Reusable transaction payload builders
  scenarios/     Representative fintech risk outcome tests
  property/      Hypothesis-generated invariant tests
  evals/         AI explanation and guardrail quality checks
  e2e/           Playwright UI tests using Page Object Model classes
```

Install the optional dev test stack:

```powershell
pip install -r requirements-dev.txt
```

Run the expanded suite:

```powershell
pytest
pytest -m scenario
pytest -m property
pytest -m eval
```

Run Streamlit UI tests with the Page Object Model layer:

```powershell
# Terminal 1
uvicorn backend.api:app --reload

# Terminal 2
streamlit run ui_app/main_streamlit_app.py

# Terminal 3
pytest -m e2e
```

The scenario suite covers safe transactions, high-amount review, foreign-location compliance review, crypto merchant review, combined high-risk block decisions, and PII masking. Property tests generate transaction inputs to check invariants such as valid risk-score ranges, valid decisions, block escalation behavior, and raw PII never being echoed in responses.
