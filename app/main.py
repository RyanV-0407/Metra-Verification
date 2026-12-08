import csv
import io
import os
from pathlib import Path
from contextlib import asynccontextmanager
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST

from db.database import init_db, SessionLocal, get_db
from db.models import User, Instrument, VerificationSession, Certificate, VerificationResult, AgentMemory, AuditLog
from db.memory import get_session_memory, log_audit
from agents.workflow import run_verification_pipeline, finalize_certification
from .auth import verify_password, create_access_token, get_current_user, require_role, seed_default_users

VERIFICATION_COUNTER = Counter("verifications_started_total", "Total verification sessions started")
APPROVAL_COUNTER = Counter("verifications_approved_total", "Total verifications approved")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_default_users(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Online Weighing-Instrument Verification Agent (SIH 2026 - SIH26036)",
    version="1.0.0",
    lifespan=lifespan,
)


# Local portal uses same-origin requests; deployed frontends must be explicitly allowed.
origins = [v.strip() for v in os.getenv("FRONTEND_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",") if v.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/portal", StaticFiles(directory=str(frontend_dir), html=True), name="portal")


@app.get("/", include_in_schema=False)
def portal_home():
    return RedirectResponse("/portal/")


class TestPointInput(BaseModel):
    load_kg: float = Field(..., gt=0)
    observed_kg: float = Field(..., ge=0)


class VerificationStartRequest(BaseModel):
    serial_number: str
    make: str
    model: str
    accuracy_class: str = Field(..., pattern="^(I|II|III|IIII)$")
    max_capacity_kg: float = Field(..., gt=0)
    scale_interval_e_g: float = Field(..., gt=0)
    in_service: bool = False
    test_points: List[TestPointInput]


class ApprovalRequest(BaseModel):
    approved: bool
    notes: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "ok", "service": "weighing-verification-agent"}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_access_token({"sub": user.username, "role": user.role})
    return {"access_token": token, "token_type": "bearer", "role": user.role}


@app.post("/verify/start")
def start_verification(
    req: VerificationStartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(["inspector", "admin"])),
):
    if not req.test_points or any(pt.load_kg > req.max_capacity_kg for pt in req.test_points):
        raise HTTPException(422, "Provide test points within maximum capacity.")
    instrument = db.query(Instrument).filter(Instrument.serial_number == req.serial_number).first()
    if instrument and (
        instrument.make != req.make
        or instrument.model != req.model
        or instrument.accuracy_class != req.accuracy_class
        or instrument.max_capacity_kg != req.max_capacity_kg
        or instrument.scale_interval_e_g != req.scale_interval_e_g
    ):
        raise HTTPException(409, "Serial number already exists with different instrument details.")
    if not instrument:
        instrument = Instrument(
            serial_number=req.serial_number,
            make=req.make,
            model=req.model,
            accuracy_class=req.accuracy_class,
            max_capacity_kg=req.max_capacity_kg,
            scale_interval_e_g=req.scale_interval_e_g,
        )
        db.add(instrument)
        db.commit()
        db.refresh(instrument)

    session = VerificationSession(
        instrument_id=instrument.id,
        status="intake",
        created_by=current_user.username,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    VERIFICATION_COUNTER.inc()
    log_audit(db, current_user.username, "START_VERIFICATION", f"session:{session.id}")

    state = run_verification_pipeline(
        db=db,
        session_id=session.id,
        instrument={
            "serial_number": instrument.serial_number,
            "make": instrument.make,
            "model": instrument.model,
            "accuracy_class": instrument.accuracy_class,
            "max_capacity_kg": instrument.max_capacity_kg,
            "scale_interval_e_g": instrument.scale_interval_e_g,
        },
        test_points=[pt.model_dump() for pt in req.test_points],
        in_service=req.in_service,
    )

    return {
        "session_id": session.id,
        "status": state["status"],
        "overall_passed": state["overall_passed"],
        "summary": state["summary"],
        "evaluations": state["evaluations"],
        "rag_citations": state["rag_citations"],
    }


@app.get("/verify/{session_id}")
def get_verification(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session = db.query(VerificationSession).filter(VerificationSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Verification session not found")

    memories = get_session_memory(db, session_id)
    return {
        "session_id": session.id,
        "status": session.status,
        "created_by": session.created_by,
        "approved_by": session.approved_by,
        "memory_steps": [
            {
                "step": m.step_index,
                "agent": m.agent_name,
                "reasoning": m.reasoning,
                "state": m.state_json,
            }
            for m in memories
        ],
    }


@app.post("/verify/{session_id}/approve")
def approve_verification(
    session_id: int,
    req: ApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(["approver", "admin"])),
):
    session = db.query(VerificationSession).filter(VerificationSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Verification session not found.")
    if session.status != "awaiting_approval":
        raise HTTPException(409, "Only sessions awaiting approval may be reviewed.")
    if req.approved and (not session.results or not all(r.passed for r in session.results)):
        raise HTTPException(409, "Cannot approve a session with failed or missing test results.")
    result = finalize_certification(
        db=db,
        session_id=session_id,
        approver_username=current_user.username,
        approved=req.approved,
        notes=req.notes,
    )
    if req.approved:
        APPROVAL_COUNTER.inc()
    return result


@app.get("/certificates/{certificate_number}")
def get_certificate(
    certificate_number: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cert = db.query(Certificate).filter(Certificate.certificate_number == certificate_number).first()
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found")
    return {
        "certificate_number": cert.certificate_number,
        "evidence_hash": cert.evidence_hash,
        "issued_at": cert.issued_at,
        "data": cert.certificate_json,
    }


@app.get("/export/csv")
def export_verifications_csv(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Export all verification sessions, results, and certificates as an Excel-ready CSV."""
    sessions = db.query(VerificationSession).order_by(VerificationSession.id.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Session ID", "Serial Number", "Make", "Model", "Class",
        "Max Capacity (kg)", "e (g)", "Status", "Created By", "Approved By",
        "Certificate Number", "Created At"
    ])
    for s in sessions:
        inst = s.instrument
        cert_num = s.certificate.certificate_number if s.certificate else ""
        writer.writerow([
            s.id, inst.serial_number, inst.make, inst.model, inst.accuracy_class,
            inst.max_capacity_kg, inst.scale_interval_e_g, s.status,
            s.created_by, s.approved_by or "", cert_num, s.created_at
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=verification_report.csv"},
    )


@app.get("/records/{table_name}")
def list_records(table_name: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    models = {
        "verification_sessions": VerificationSession,
        "instruments": Instrument,
        "verification_results": VerificationResult,
        "certificates": Certificate,
        "agent_memory": AgentMemory,
        "audit_logs": AuditLog,
    }
    model = models.get(table_name)
    if model is None:
        raise HTTPException(404, "Unknown record type")
    if table_name == "audit_logs" and current_user.role != "admin":
        raise HTTPException(403, "Audit records require administrator access")
    rows = db.query(model).order_by(model.id.desc()).limit(50).all()
    return jsonable_encoder([{col.name: getattr(row, col.name) for col in model.__table__.columns} for row in rows])
