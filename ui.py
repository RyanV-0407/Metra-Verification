import sqlite3
import pandas as pd
import httpx
import streamlit as st

API_URL = "http://localhost:8000"

st.set_page_config(
    page_title="Weighing Instrument Verification Portal",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Dark forest-green editorial theme inspired by GPA Advisor
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600;700&family=Inter:wght@400;500;600&display=swap');

    .stApp {
        background-color: #0e1c15;
        color: #e2e8f0;
        font-family: 'Inter', sans-serif;
    }
    [data-testid="stSidebar"] {
        background-color: #13251c;
        border-right: 1px solid #233e30;
    }
    h1, h2, h3 {
        font-family: 'Playfair Display', serif !important;
        color: #f8fafc !important;
        letter-spacing: -0.01em;
    }
    .hero-card {
        background: linear-gradient(135deg, #162b20 0%, #102018 100%);
        border: 1px solid #2a4a38;
        border-radius: 12px;
        padding: 1.5rem;
        margin-bottom: 1.25rem;
    }
    .metric-card {
        background: #14271d;
        border: 1px solid #264233;
        border-radius: 10px;
        padding: 1rem 1.2rem;
    }
    .badge-pass {
        background: rgba(52, 211, 153, 0.15);
        color: #34d399;
        border: 1px solid #34d399;
        padding: 4px 12px;
        border-radius: 999px;
        font-weight: 600;
        font-size: 0.8rem;
    }
    .badge-fail {
        background: rgba(248, 113, 113, 0.15);
        color: #f87171;
        border: 1px solid #f87171;
        padding: 4px 12px;
        border-radius: 999px;
        font-weight: 600;
        font-size: 0.8rem;
    }
    .step-box {
        border-left: 3px solid #34d399;
        background: #14271d;
        padding: 1rem 1.25rem;
        border-radius: 0 10px 10px 0;
        margin-bottom: 0.9rem;
        border-top: 1px solid #264233;
        border-right: 1px solid #264233;
        border-bottom: 1px solid #264233;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        border-bottom: 1px solid #264233;
    }
    .stTabs [data-baseweb="tab"] {
        background-color: transparent;
        color: #94a3b8;
        border-radius: 6px 6px 0 0;
        padding: 8px 16px;
    }
    .stTabs [aria-selected="true"] {
        background-color: #162b20 !important;
        color: #34d399 !important;
        border-bottom: 2px solid #34d399 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown("<p style='color:#34d399; font-size:0.75rem; letter-spacing:0.12em; text-transform:uppercase; margin-bottom:0;'>LEGAL METROLOGY • SIH 2026 (SIH26036)</p>", unsafe_allow_html=True)
st.title("Weighing-Instrument Verification")
st.caption("Evidence-based instrument verification, OIML R76 compliance, and certification.")

if "token" not in st.session_state:
    st.session_state.token = None
    st.session_state.role = None
    st.session_state.username = None

with st.sidebar:
    st.markdown("### Officer Sign In")
    st.caption("Single account for verification, approval & certification.")
    username = st.text_input("Username", value="admin1")
    password = st.text_input("Password", value="admin123", type="password")
    if st.button("Sign In", use_container_width=True, type="primary"):
        try:
            resp = httpx.post(f"{API_URL}/auth/login", data={"username": username, "password": password}, timeout=10.0)
            if resp.status_code == 200:
                data = resp.json()
                st.session_state.token = data["access_token"]
                st.session_state.role = data["role"]
                st.session_state.username = username
                st.success(f"Signed in as **{username}**")
            else:
                st.error("Invalid credentials.")
        except Exception:
            st.error("Backend server is not running on port 8000.")

    if st.session_state.token:
        st.divider()
        st.markdown(f"**Officer:** `{st.session_state.username}`")
        st.markdown(f"[Download Excel/CSV Report]({API_URL}/export/csv)")

if not st.session_state.token:
    st.info("Sign in from the sidebar (`admin1` / `admin123`) to begin.")
    st.stop()

headers = {"Authorization": f"Bearer {st.session_state.token}"}
tab1, tab2, tab3, tab4 = st.tabs([
    "Instrument Verification",
    "Approvals & Certificates",
    "Database Records",
    "Live Agent Workflow",
])

# ---------------- TAB 1: INSTRUMENT VERIFICATION ----------------
with tab1:
    st.subheader("Submit Instrument for Verification")
    c1, c2 = st.columns(2)
    with c1:
        serial = st.text_input("Serial Number", "MT-XPR205-001")
        make = st.text_input("Manufacturer (Make)", "Mettler Toledo")
        model = st.text_input("Model", "XPR205")
    with c2:
        acc_class = st.selectbox("Accuracy Class (OIML / LM Rules)", ["I", "II", "III", "IIII"], index=2)
        max_cap = st.number_input("Maximum Capacity (kg)", value=30.0, min_value=0.001, format="%.4f")
        e_g = st.number_input("Verification Scale Interval e (g)", value=5.0, min_value=0.0001, step=0.001, format="%.4f")

    c3, c4 = st.columns(2)
    with c3:
        load_kg = st.number_input("Test Load Applied (kg)", value=5.0, min_value=0.0001, format="%.6f")
    with c4:
        obs_kg = st.number_input("Observed Reading (kg)", value=5.003, min_value=0.0, format="%.6f")

    if st.button("Run Verification Check", type="primary"):
        with st.spinner("Validating instrument against Legal Metrology standards..."):
            payload = {
                "serial_number": serial,
                "make": make,
                "model": model,
                "accuracy_class": acc_class,
                "max_capacity_kg": max_cap,
                "scale_interval_e_g": e_g,
                "test_points": [{"load_kg": load_kg, "observed_kg": obs_kg}],
            }
            r = httpx.post(f"{API_URL}/verify/start", json=payload, headers=headers, timeout=120.0)
            if r.status_code == 200:
                res = r.json()
                ev = res["evaluations"][0]
                is_pass = res["overall_passed"]
                badge = '<span class="badge-pass">ELIGIBLE FOR APPROVAL</span>' if is_pass else '<span class="badge-fail">OUT OF TOLERANCE</span>'
                verdict = "Meets Legal Metrology accuracy standards." if is_pass else "Exceeds the permissible error limit for this accuracy class."
                st.markdown(
                    f"""
                    <div class="hero-card">
                        <h4 style="margin-top:0;">Session #{res['session_id']} — {make} {model} &nbsp; {badge}</h4>
                        <p style="color:#cbd5e1; margin-bottom:0.4rem;">{verdict}</p>
                        <p style="color:#94a3b8; font-size:0.85rem; margin-bottom:0;">
                            Test Load: <b>{ev['test_load_kg']} kg</b> &nbsp;|&nbsp;
                            Observed: <b>{ev['observed_reading_kg']} kg</b> &nbsp;|&nbsp;
                            Error: <b>{ev['error_g']} g</b> (Limit: ±{ev['mpe_limit_g']} g)
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                m1, m2, m3 = st.columns(3)
                m1.metric("Measured Error", f"{ev['error_g']} g")
                m2.metric("Permissible Limit (MPE)", f"± {ev['mpe_limit_g']} g")
                m3.metric("Compliance", "Pass" if ev["passed"] else "Fail")
            else:
                st.error(f"Verification failed ({r.status_code}): {r.text}")

# ---------------- TAB 2: APPROVALS & CERTIFICATES ----------------
with tab2:
    st.subheader("Officer Approval & Certification")
    sid = st.number_input("Verification Session ID", min_value=1, value=1, step=1)
    notes = st.text_input("Officer Remarks", "Verified in accordance with Legal Metrology (General) Rules, 2011.")

    col_a, col_b = st.columns(2)
    if col_a.button("Approve & Issue Certificate", type="primary", use_container_width=True):
        r = httpx.post(f"{API_URL}/verify/{sid}/approve", json={"approved": True, "notes": notes}, headers=headers)
        if r.status_code == 200:
            data = r.json()
            cert = data.get("certificate", {})
            cert_num = cert.get("certificate_number", f"LM-2026-{sid:06d}")
            ev_hash = cert.get("evidence_hash", "")
            details = cert.get("details", {})
            st.success(f"Certificate Issued: **{cert_num}**")
            st.info(f"Tamper-Evident SHA-256 Hash: `{ev_hash}`")

            cert_html = f"""
            <html><body style="font-family: Georgia, serif; padding: 40px; max-width: 700px; margin: auto; border: 2px solid #166534;">
            <h1 style="color: #166534; text-align: center;">LEGAL METROLOGY VERIFICATION CERTIFICATE</h1>
            <hr/>
            <p><strong>Certificate Number:</strong> {cert_num}</p>
            <p><strong>Session ID:</strong> {sid}</p>
            <p><strong>Instrument Serial:</strong> {details.get('instrument_serial', 'N/A')}</p>
            <p><strong>Accuracy Class:</strong> Class {details.get('accuracy_class', 'N/A')}</p>
            <p><strong>Approved By:</strong> {details.get('approved_by', st.session_state.username)}</p>
            <p><strong>Issued At (UTC):</strong> {details.get('issued_at', '')}</p>
            <p><strong>Remarks:</strong> {details.get('notes', notes)}</p>
            <hr/>
            <p style="font-size: 12px; color: #475569;"><strong>SHA-256 Evidence Hash:</strong> {ev_hash}</p>
            </body></html>
            """
            st.download_button(
                label="Download Verification Certificate",
                data=cert_html,
                file_name=f"{cert_num}.html",
                mime="text/html",
                use_container_width=True,
            )
        else:
            st.error(f"Error {r.status_code}: {r.text}")

    if col_b.button("Reject Verification", use_container_width=True):
        r = httpx.post(f"{API_URL}/verify/{sid}/approve", json={"approved": False, "notes": notes}, headers=headers)
        if r.status_code == 200:
            st.warning(f"Session #{sid} marked as Rejected.")
        else:
            st.error(f"Error {r.status_code}: {r.text}")

# ---------------- TAB 3: DATABASE RECORDS ----------------
with tab3:
    st.subheader("Persistent SQL Database Records")
    table = st.selectbox(
        "Select Record Table",
        ["verification_sessions", "instruments", "verification_results", "certificates", "agent_memory", "audit_logs"],
    )
    con = sqlite3.connect("verification.db")
    df = pd.read_sql_query(f"SELECT * FROM {table} ORDER BY id DESC LIMIT 50", con)
    con.close()
    st.dataframe(df, use_container_width=True)

# ---------------- TAB 4: LIVE AGENT WORKFLOW ----------------
with tab4:
    st.subheader("Live Multi-Agent Execution Trace")
    st.caption("Step-by-step view of how the Planner, Intake, Rule, and Certification agents processed a session.")
    wf_sid = st.number_input("Select Session ID to Inspect", min_value=1, value=1, step=1, key="wf_sid")
    if st.button("Load Agent Workflow", type="primary"):
        r = httpx.get(f"{API_URL}/verify/{wf_sid}", headers=headers, timeout=10.0)
        if r.status_code == 200:
            wf = r.json()
            st.markdown(f"**Session #{wf['session_id']}** • Status: `{wf['status'].upper()}` • Officer: `{wf['created_by']}`")
            for step in wf.get("memory_steps", []):
                agent_title = step["agent"].replace("_", " ").title()
                st.markdown(
                    f"""
                    <div class="step-box">
                        <strong style="color:#34d399;">Step {step['step']}: {agent_title}</strong><br/>
                        <span style="color:#e2e8f0;">{step['reasoning']}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.error("Session not found.")
