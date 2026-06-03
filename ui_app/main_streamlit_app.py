import streamlit as st
import requests
import time
import os
import uuid
from datetime import datetime

# =========================
# CONFIG
# =========================
API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(
    page_title="Fraud Risk Intelligence Dashboard",
    layout="wide"
)

# =========================
# SESSION STATE
# =========================
if "transaction_result" not in st.session_state:
    st.session_state.transaction_result = None

if "selected_case" not in st.session_state:
    st.session_state.selected_case = None

if "generated_transaction_id" not in st.session_state:
    st.session_state.generated_transaction_id = (
        f"TXN-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
    )


# =========================
# API HELPERS
# =========================
def analyze_transaction(payload):
    res = requests.post(f"{API_BASE}/analyze_transaction", json=payload)
    res.raise_for_status()
    data = res.json()
    analysis = data.get("analysis", {})
    risk_score = analysis.get("risk_score", 0)
    risk_level = "HIGH" if risk_score >= 70 else "MEDIUM" if risk_score >= 40 else "LOW"

    return {
        "transaction_id": data.get("transaction_id"),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "decision": analysis.get("decision", "APPROVE"),
        "signals": [reason for reason in analysis.get("reasons", []) if reason],
        "reasoning_chain": analysis.get("reasoning_chain", analysis.get("reasons", [])),
        "citations": analysis.get("citations", []),
        "model": analysis.get("model", "rules-engine"),
        "latency_ms": analysis.get("latency_ms", "N/A"),
        "orchestrator": analysis.get("orchestrator", {}),
        "decision_explanation": analysis.get("decision_explanation", {}),
        "raw_response": data,
    }


def build_decision_explanation_fallback(result):
    analysis = result.get("raw_response", {}).get("analysis", {})
    agent_results = analysis.get("agent_results", {})
    fraud = agent_results.get("fraud", {})
    compliance = agent_results.get("compliance", {})
    qa = agent_results.get("qa", {})
    qa_summary = qa.get("qa_result", {})

    risk_score = result.get("risk_score", analysis.get("risk_score", 0))
    decision = result.get("decision", analysis.get("decision", "APPROVE"))
    top_level_reasons = (
        analysis.get("reasons")
        or analysis.get("reasoning_chain")
        or result.get("signals")
        or result.get("reasoning_chain")
        or []
    )
    top_level_reasons = [
        item.get("finding") if isinstance(item, dict) else item
        for item in top_level_reasons
    ]
    top_level_reasons = [item for item in top_level_reasons if item]

    fraud_reasons = fraud.get("reasons", []) or top_level_reasons
    compliance_findings = compliance.get("findings", [])
    policy_violations = qa_summary.get("policy_violations", [])

    fraud_active = (
        bool(fraud_reasons)
        or fraud.get("decision") in {"REVIEW", "ESCALATE", "BLOCK"}
        or decision in {"REVIEW", "BLOCK"}
        or risk_score >= 50
    )
    compliance_active = bool(compliance_findings) or compliance.get("compliance_status") == "REVIEW_REQUIRED"
    governance_active = bool(policy_violations) or bool(qa_summary.get("escalation_required"))
    safe_active = not fraud_active and not compliance_active and not governance_active and decision == "APPROVE"

    if governance_active:
        primary_classification = "Governance / Policy Risk"
        summary = "Internal governance checks require attention before this transaction can be treated as safe."
    elif compliance_active:
        primary_classification = "Compliance Alert"
        summary = "Regulatory or compliance rules found reviewable risk signals."
    elif fraud_active:
        primary_classification = "Fraud Detection"
        summary = "Fraud detection signals or the final block/review decision indicate suspicious behavior."
    else:
        primary_classification = "Safe Transaction"
        summary = "No material fraud, compliance, or governance risk signals were found."

    return {
        "primary_classification": primary_classification,
        "final_decision": decision,
        "risk_score": risk_score,
        "summary": summary,
        "engines": {
            "fraud_detection": {
                "label": "Fraud Detection",
                "status": "triggered" if fraud_active else "clear",
                "score": fraud.get("risk_score", risk_score if fraud_active else 0),
                "decision": fraud.get("decision", decision if fraud_active else "N/A"),
                "why": fraud_reasons
                or (
                    [f"Final decision is {decision} with risk score {risk_score}."]
                    if fraud_active
                    else ["No unusual amount, location, device, velocity, or vector-match fraud signal was detected."]
                ),
                "example_trigger": "Unusual amount/location/device",
            },
            "compliance_alert": {
                "label": "Compliance Alert",
                "status": "triggered" if compliance_active else "clear",
                "score": compliance.get("risk_score", 0),
                "decision": compliance.get("compliance_status", "N/A"),
                "why": [
                    finding.get("finding")
                    for finding in compliance_findings
                    if finding.get("finding")
                ] or ["No AML, KYC, sanctioned geography, or high-risk merchant compliance rule was triggered."],
                "citations": [
                    finding.get("citation")
                    for finding in compliance_findings
                    if finding.get("citation")
                ],
                "example_trigger": "Sanctioned country, AML threshold",
            },
            "governance_policy_risk": {
                "label": "Governance / Policy Risk",
                "status": "triggered" if governance_active else "clear",
                "score": None,
                "decision": "ESCALATE" if governance_active else "PASS",
                "why": policy_violations
                or ([qa_summary.get("escalation_reason")] if qa_summary.get("escalation_reason") else [])
                or ["No internal policy, PII, hallucination, or confidence governance rule was triggered."],
                "example_trigger": "Blacklisted merchant, repeated attempts, low confidence, PII risk",
            },
            "safe_transaction": {
                "label": "Safe Transaction",
                "status": "selected" if safe_active else "not_selected",
                "score": 100 - risk_score,
                "decision": "APPROVE" if safe_active else "NOT_SAFE",
                "why": ["All engines cleared the transaction and the final decision is APPROVE."]
                if safe_active
                else ["Transaction is safe only when fraud, compliance, and governance engines are all clear."],
                "example_trigger": "No meaningful risk signals",
            },
        },
    }


def render_decision_explanation(result):
    explanation = result.get("decision_explanation", {}) or build_decision_explanation_fallback(result)
    if not explanation:
        st.info("No decision explanation returned yet.")
        return

    st.markdown("### AI Decision Explanation Panel")

    engines = explanation.get("engines", {})
    triggered_engines = [
        engine
        for engine in engines.values()
        if engine.get("status") in {"triggered", "selected"}
    ]
    expected_triggers = []
    for engine in triggered_engines:
        expected_triggers.extend(
            item for item in engine.get("why", []) if item
        )

    st.markdown("#### Expected Classification")
    st.success(explanation.get("primary_classification", "Unknown"))

    st.markdown("#### Expected Triggers")
    if expected_triggers:
        for trigger in expected_triggers:
            st.write(f"- {trigger}")
    else:
        st.write("- No risk triggers detected.")

    st.markdown("#### Expected Explanation")
    st.write(explanation.get("summary", "No explanation available."))

    col1, col2, col3 = st.columns(3)
    col1.metric("Classification", explanation.get("primary_classification", "Unknown"))
    col2.metric("Final Decision", explanation.get("final_decision", result.get("decision", "N/A")))
    col3.metric("Risk Score", explanation.get("risk_score", result.get("risk_score", 0)))

    tabs = st.tabs([
        "Fraud Detection",
        "Compliance Alert",
        "Governance / Policy Risk",
        "Safe Transaction",
    ])

    engine_keys = [
        "fraud_detection",
        "compliance_alert",
        "governance_policy_risk",
        "safe_transaction",
    ]

    for tab, key in zip(tabs, engine_keys):
        engine = engines.get(key, {})
        with tab:
            status = engine.get("status", "unknown")
            decision = engine.get("decision", "N/A")
            score = engine.get("score", "N/A")

            col1, col2, col3 = st.columns(3)
            col1.metric("Status", status)
            col2.metric("Decision", decision)
            col3.metric("Score", "N/A" if score is None else score)

            st.caption(f"Example trigger: {engine.get('example_trigger', 'N/A')}")

            st.markdown("Why")
            for item in engine.get("why", []):
                if item:
                    st.write(f"- {item}")

            citations = engine.get("citations", [])
            if citations:
                st.markdown("Citations")
                for citation in citations:
                    st.write(f"- {citation}")

def get_review_queue():
    res = requests.get(f"{API_BASE}/review_queue")
    res.raise_for_status()
    data = res.json()
    return data.get("queue", data if isinstance(data, list) else [])

def get_audit_logs():
    res = requests.get(f"{API_BASE}/audit_logs")
    res.raise_for_status()
    data = res.json()
    return data.get("logs", data if isinstance(data, list) else [])

def health_check():
    res = requests.get(f"{API_BASE}/health")
    res.raise_for_status()
    return res.json()

def submit_review(case_id, decision, notes):
    res = requests.post(
        f"{API_BASE}/review_queue",
        json={
            "case_id": case_id,
            "decision": decision,
            "notes": notes
        }
    )
    res.raise_for_status()
    return res.json()

def get_drift_metrics():
    res = requests.get(f"{API_BASE}/monitoring/drift")
    res.raise_for_status()
    return res.json()

def get_telemetry():
    res = requests.get(f"{API_BASE}/telemetry")
    res.raise_for_status()
    return res.json()

def seed_vector_documents():
    res = requests.post(f"{API_BASE}/vector_seed")
    res.raise_for_status()
    return res.json()


# =========================
# SIDEBAR NAVIGATION
# =========================
st.sidebar.title("Fraud AI Platform")

page = st.sidebar.radio(
    "Navigate",
    [
        "Dashboard",
        "Transaction Input",
        "AI Decision Explanation",
        "Live Risk Score",
        "Fraud Analysis",
        "Human Review Queue",
        "Escalated Cases",
        "Audit Dashboard",
        "Model Monitoring"
    ]
)

st.sidebar.markdown("---")
st.sidebar.caption("Model: GPT + Rules + Vector DB + Redis Memory")


# =========================
# DASHBOARD
# =========================
if page == "Dashboard":
    st.title("Fraud Risk Intelligence Dashboard")

    status = health_check()

    col1, col2, col3 = st.columns(3)

    col1.metric("System Status", status.get("status", "unknown"))
    col2.metric("Active Rules", status.get("rules_loaded", 0))
    col3.metric("Model Latency (ms)", status.get("avg_latency", "N/A"))

    st.markdown("---")
    st.subheader("Quick Overview")

    audit = get_audit_logs()

    st.write("Recent Audit Entries")
    st.json(audit[-5:] if isinstance(audit, list) else audit)


# =========================
# TRANSACTION INPUT
# =========================
elif page == "Transaction Input":
    st.title("Transaction Input")

    with st.form("txn_form"):
        col1, col2 = st.columns(2)

        with col1:
            txn_id = st.session_state.generated_transaction_id
            st.text_input("Transaction ID", value=txn_id, disabled=True)
            user_id = st.text_input("User ID")
            amount = st.number_input("Amount", min_value=0.0)

        with col2:
            merchant = st.text_input("Merchant")
            location = st.text_input("Country")
            device_id = st.text_input("Device ID")

        with st.expander("Advanced Risk Context"):
            merchant_category = st.text_input("Merchant Category")
            usual_country = st.text_input("Usual Country", value="US")
            card_number = st.text_input("Card Number", type="password")
            account_number = st.text_input("Account Number", type="password")

        submitted = st.form_submit_button("Analyze Transaction")

    if submitted:
        payload = {
            "transaction_id": txn_id,
            "user_id": user_id,
            "amount": amount,
            "merchant": merchant,
            "merchant_category": merchant_category or None,
            "location": location,
            "usual_country": usual_country or "US",
            "current_country": location,
            "device_id": device_id,
            "timestamp": str(datetime.utcnow())
        }
        if card_number:
            payload["card_number"] = card_number
        if account_number:
            payload["account_number"] = account_number

        with st.spinner("Analyzing risk..."):
            result = analyze_transaction(payload)
            st.session_state.transaction_result = result

        st.success("Analysis Complete")
        st.caption(f"Transaction ID: {result.get('transaction_id', txn_id)}")
        render_decision_explanation(result)
        with st.expander("Raw API Response"):
            st.json(result)

        st.session_state.generated_transaction_id = (
            f"TXN-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        )


# =========================
# AI DECISION EXPLANATION
# =========================
elif page == "AI Decision Explanation":
    st.title("AI Decision Explanation")

    result = st.session_state.transaction_result

    if result:
        render_decision_explanation(result)
    else:
        st.warning("Run a transaction analysis first.")


# =========================
# LIVE RISK SCORE
# =========================
elif page == "Live Risk Score":
    st.title("Live Risk Scoring")

    if st.session_state.transaction_result:
        result = st.session_state.transaction_result

        score = result.get("risk_score", 0)
        level = result.get("risk_level", "LOW")

        st.metric("Risk Score", score)
        st.metric("Risk Level", level)

        st.progress(min(score / 100, 1.0))

        st.markdown("### Key Signals")
        st.write(result.get("signals", []))
    else:
        st.warning("No transaction analyzed yet.")


# =========================
# FRAUD ANALYSIS
# =========================
elif page == "Fraud Analysis":
    st.title("Fraud Analysis (Explainability)")

    result = st.session_state.transaction_result

    if result:
        render_decision_explanation(result)

        st.markdown("---")
        st.subheader("Reasoning Chain")
        st.json(result.get("reasoning_chain", []))

        st.subheader("Orchestrator Trace")
        st.json(result.get("orchestrator", {}))

        st.subheader("Citations (Regulations / Rules)")
        st.json(result.get("citations", []))

        st.subheader("Model Metadata")
        col1, col2 = st.columns(2)

        col1.write("Model Used:")
        col1.code(result.get("model", "unknown"))

        col2.write("Latency (ms):")
        col2.code(result.get("latency_ms", "N/A"))

    else:
        st.warning("Run a transaction analysis first.")


# =========================
# HUMAN REVIEW QUEUE
# =========================
elif page == "Human Review Queue":
    st.title("Human Review Queue")

    queue = get_review_queue()

    if isinstance(queue, list):
        st.metric("Cases Awaiting Review", len(queue))

        for case in queue:
            case_id = case.get("case_id") or case.get("transaction_id")
            risk_score = case.get("risk_score", case.get("result", {}).get("risk_score"))
            decision = case.get("decision", case.get("result", {}).get("decision", "N/A"))
            abnormal = case.get("abnormal_detected", case.get("result", {}).get("abnormal_detected"))
            escalation_reasons = case.get(
                "escalation_reasons",
                case.get("result", {}).get("escalation_reasons", [])
            )

            with st.expander(f"Case: {case_id} | Decision: {decision} | Risk: {risk_score}"):
                col1, col2, col3 = st.columns(3)
                col1.metric("Risk Score", risk_score)
                col2.metric("Decision", decision)
                col3.metric("Abnormal", "Yes" if abnormal else "No")

                if escalation_reasons:
                    st.markdown("#### Escalation Reasons")
                    for reason in escalation_reasons:
                        st.write(f"- {reason}")

                render_decision_explanation(case.get("result", case))

                with st.expander("Raw Case JSON"):
                    st.json(case)

                notes = st.text_area(f"Analyst Notes - {case_id}")

                col1, col2 = st.columns(2)

                if col1.button(f"Approve {case_id}"):
                    submit_review(case_id, "APPROVED", notes)
                    st.success("Approved")

                if col2.button(f"Reject {case_id}"):
                    submit_review(case_id, "REJECTED", notes)
                    st.error("Rejected")
    else:
        st.info("No cases in queue.")


# =========================
# ESCALATED CASES
# =========================
elif page == "Escalated Cases":
    st.title("Escalated Cases")

    queue = get_review_queue()

    escalated = [
        c for c in queue
        if c.get("abnormal_detected", c.get("result", {}).get("abnormal_detected", False))
        or c.get("risk_score", c.get("result", {}).get("risk_score", 0)) > 80
    ] if isinstance(queue, list) else []

    if escalated:
        for case in escalated:
            st.error(f"Case ID: {case.get('case_id') or case.get('transaction_id')}")
            render_decision_explanation(case.get("result", case))
            with st.expander("Raw Case JSON"):
                st.json(case)
    else:
        st.success("No escalations at this time.")


# =========================
# AUDIT DASHBOARD
# =========================
elif page == "Audit Dashboard":
    st.title("Audit Dashboard")

    logs = get_audit_logs()

    if isinstance(logs, list):
        for log in reversed(logs[-20:]):
            with st.container():
                st.markdown("---")
                st.write("Timestamp:", log.get("timestamp"))
                st.write("Transaction:", log.get("transaction_id"))
                st.write("Model:", log.get("model", "rules-engine"))
                st.write("Latency:", log.get("latency_ms", "N/A"))

                st.write("Reasoning Chain:")
                st.json(log.get("reasoning_chain", log.get("result", {}).get("reasons", [])))

                st.write("Citations:")
                st.json(log.get("citations", []))
    else:
        st.info("No audit logs available.")


# =========================
# MODEL MONITORING
# =========================
elif page == "Model Monitoring":
    st.title("Model Monitoring")

    drift = get_drift_metrics()
    telemetry = get_telemetry()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Transactions", telemetry.get("transactions_total", 0))
    col2.metric("Avg Risk", telemetry.get("avg_risk_score", 0))
    col3.metric("Avg Latency (ms)", telemetry.get("avg_latency_ms", 0))
    col4.metric("Reviewed Records", drift.get("total_records", 0))

    st.markdown("---")

    col1, col2, col3 = st.columns(3)
    col1.metric("Fraud Accuracy", round(drift.get("fraud_detection_accuracy", 0) * 100, 2))
    col2.metric("False Positive Rate", round(drift.get("false_positive_rate", 0) * 100, 2))
    col3.metric("Escalation Rate", round(drift.get("escalation_rate", 0) * 100, 2))

    st.subheader("Decision Counts")
    st.json(telemetry.get("decisions", {}))

    if st.button("Seed Vector Knowledge"):
        result = seed_vector_documents()
        st.success("Vector knowledge seeded")
        st.json(result)

