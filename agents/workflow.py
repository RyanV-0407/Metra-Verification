import os
import json
import hashlib
from datetime import datetime, timezone
from typing import TypedDict, List, Dict, Any, Optional
from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, END
from langchain_groq import ChatGroq

from db.models import VerificationSession, VerificationResult, Certificate
from db.memory import save_agent_memory, update_session_status, log_audit
from rag.vector_store import query_standards
from .tools import evaluate_test_point


class VerificationState(TypedDict):
    session_id: int
    instrument: Dict[str, Any]
    test_points: List[Dict[str, float]]
    in_service: bool
    plan: List[str]
    intake_valid: bool
    evaluations: List[Dict[str, Any]]
    rag_citations: List[Dict[str, str]]
    overall_passed: bool
    summary: str
    status: str


def _get_llm() -> Optional[ChatGroq]:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    return ChatGroq(
        model="openai/gpt-oss-120b",
        api_key=api_key,
        temperature=0.1,
        max_tokens=512,
    )


def build_verification_graph(db: Session):
    """Build the LangGraph Planner-Executor workflow."""

    def planner_node(state: VerificationState) -> VerificationState:
        plan = [
            "1. Validate instrument metadata and test load points (Intake Agent)",
            "2. Retrieve Legal Metrology / OIML R76 MPE rules via RAG (Rule Agent)",
            "3. Compute errors vs MPE for each test point and synthesize evidence",
            "4. Pause for Human-in-the-Loop (Approver) review",
        ]
        state["plan"] = plan
        save_agent_memory(
            db,
            session_id=state["session_id"],
            agent_name="planner",
            step_index=1,
            state_json={"plan": plan},
            reasoning="Generated 4-step verification execution plan.",
        )
        return state

    def intake_node(state: VerificationState) -> VerificationState:
        inst = state["instrument"]
        valid = (
            inst.get("max_capacity_kg", 0) > 0
            and inst.get("scale_interval_e_g", 0) > 0
            and len(state.get("test_points", [])) > 0
        )
        state["intake_valid"] = valid
        update_session_status(db, state["session_id"], "evaluating" if valid else "rejected")
        save_agent_memory(
            db,
            session_id=state["session_id"],
            agent_name="intake_agent",
            step_index=2,
            state_json={"instrument": inst, "intake_valid": valid},
            reasoning="Validated instrument parameters and test points.",
        )
        return state

    def verification_rule_node(state: VerificationState) -> VerificationState:
        if not state.get("intake_valid"):
            state["status"] = "rejected"
            state["summary"] = "Intake validation failed."
            return state

        inst = state["instrument"]
        cls = inst["accuracy_class"]
        e_g = inst["scale_interval_e_g"]
        in_service = state.get("in_service", False)

        # RAG lookup
        citations = query_standards(
            f"Maximum Permissible Error MPE Class {cls} initial verification", k=2
        )
        state["rag_citations"] = citations
        cited_text = "; ".join(c["source"] for c in citations) if citations else "LM Rules 2011"

        evaluations = []
        all_passed = True
        for pt in state["test_points"]:
            res = evaluate_test_point(
                accuracy_class=cls,
                load_kg=pt["load_kg"],
                observed_kg=pt["observed_kg"],
                scale_interval_e_g=e_g,
                in_service=in_service,
            )
            evaluations.append(res)
            if not res["passed"]:
                all_passed = False

            db_res = VerificationResult(
                session_id=state["session_id"],
                test_load_kg=res["test_load_kg"],
                observed_reading_kg=res["observed_reading_kg"],
                error_g=res["error_g"],
                mpe_limit_g=res["mpe_limit_g"],
                passed=res["passed"],
                cited_standard=cited_text,
            )
            db.add(db_res)
        db.commit()

        state["evaluations"] = evaluations
        state["overall_passed"] = all_passed

        # Synthesize evidence with LLM (with deterministic fallback)
        summary = (
            f"Instrument Class {cls} ({inst['make']} {inst['model']}) evaluated across "
            f"{len(evaluations)} test points. Overall result: {'PASS' if all_passed else 'FAIL'}."
        )
        llm = _get_llm()
        if llm:
            try:
                prompt = (
                    f"You are a Legal Metrology Verification Rule Agent. Summarize this verification "
                    f"concisely in 2-3 sentences with standard citations.\n"
                    f"Instrument: {inst}\nEvaluations: {evaluations}\nCitations: {cited_text}"
                )
                resp = llm.invoke(prompt)
                if resp and resp.content:
                    summary = resp.content.strip()
            except Exception:
                pass

        state["summary"] = summary
        state["status"] = "awaiting_approval"
        update_session_status(db, state["session_id"], "awaiting_approval")
        save_agent_memory(
            db,
            session_id=state["session_id"],
            agent_name="verification_rule_agent",
            step_index=3,
            state_json={
                "overall_passed": all_passed,
                "evaluations": evaluations,
                "citations": cited_text,
            },
            reasoning=summary,
            tool_calls=[{"tool": "evaluate_test_point", "count": len(evaluations)}],
        )
        return state

    graph = StateGraph(VerificationState)
    graph.add_node("planner", planner_node)
    graph.add_node("intake", intake_node)
    graph.add_node("verification_rule", verification_rule_node)

    graph.set_entry_point("planner")
    graph.add_edge("planner", "intake")
    graph.add_edge("intake", "verification_rule")
    graph.add_edge("verification_rule", END)

    return graph.compile()


def run_verification_pipeline(
    db: Session,
    session_id: int,
    instrument: Dict[str, Any],
    test_points: List[Dict[str, float]],
    in_service: bool = False,
) -> VerificationState:
    """Execute Planner -> Intake -> Rule Agent and pause for human approval."""
    app = build_verification_graph(db)
    initial_state: VerificationState = {
        "session_id": session_id,
        "instrument": instrument,
        "test_points": test_points,
        "in_service": in_service,
        "plan": [],
        "intake_valid": False,
        "evaluations": [],
        "rag_citations": [],
        "overall_passed": False,
        "summary": "",
        "status": "intake",
    }
    return app.invoke(initial_state)


def finalize_certification(
    db: Session,
    session_id: int,
    approver_username: str,
    approved: bool,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Human-in-the-Loop approval gate & Certification Agent."""
    session = db.query(VerificationSession).filter(VerificationSession.id == session_id).first()
    if not session:
        raise ValueError(f"Session {session_id} not found.")

    if not approved:
        update_session_status(db, session_id, "rejected", approved_by=approver_username, approval_notes=notes)
        log_audit(db, approver_username, "REJECT_VERIFICATION", f"session:{session_id}", notes)
        return {"session_id": session_id, "status": "rejected", "certificate": None}

    update_session_status(db, session_id, "approved", approved_by=approver_username, approval_notes=notes)

    if session.certificate:
        return {
            "session_id": session_id,
            "status": "approved",
            "certificate": {
                "certificate_number": session.certificate.certificate_number,
                "evidence_hash": session.certificate.evidence_hash,
                "details": session.certificate.certificate_json,
            },
        }

    cert_number = f"LM-2026-{session_id:06d}"
    payload = {
        "certificate_number": cert_number,
        "session_id": session_id,
        "instrument_serial": session.instrument.serial_number,
        "accuracy_class": session.instrument.accuracy_class,
        "approved_by": approver_username,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "notes": notes or "Verified per Legal Metrology (General) Rules, 2011.",
    }
    evidence_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    cert = Certificate(
        session_id=session_id,
        certificate_number=cert_number,
        evidence_hash=evidence_hash,
        certificate_json=payload,
    )
    db.add(cert)
    db.commit()
    db.refresh(cert)

    save_agent_memory(
        db,
        session_id=session_id,
        agent_name="certification_agent",
        step_index=4,
        state_json={"certificate_number": cert_number, "evidence_hash": evidence_hash},
        reasoning=f"Issued certificate {cert_number} after approval by {approver_username}.",
    )
    log_audit(db, approver_username, "ISSUE_CERTIFICATE", f"certificate:{cert_number}", evidence_hash)

    return {
        "session_id": session_id,
        "status": "approved",
        "certificate": {
            "certificate_number": cert_number,
            "evidence_hash": evidence_hash,
            "details": payload,
        },
    }
