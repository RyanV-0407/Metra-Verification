from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from .models import AgentMemory, AuditLog, VerificationSession


def save_agent_memory(
    db: Session,
    session_id: int,
    agent_name: str,
    step_index: int,
    state_json: Dict[str, Any],
    reasoning: Optional[str] = None,
    tool_calls: Optional[List[Dict[str, Any]]] = None,
) -> AgentMemory:
    """Persist an agent's reasoning, tool calls, and state snapshot to SQL."""
    entry = AgentMemory(
        session_id=session_id,
        agent_name=agent_name,
        step_index=step_index,
        state_json=state_json,
        reasoning=reasoning,
        tool_calls=tool_calls or [],
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def get_session_memory(db: Session, session_id: int) -> List[AgentMemory]:
    """Retrieve ordered memory checkpoints for a verification session."""
    return (
        db.query(AgentMemory)
        .filter(AgentMemory.session_id == session_id)
        .order_by(AgentMemory.step_index.asc(), AgentMemory.id.asc())
        .all()
    )


def log_audit(
    db: Session,
    username: str,
    action: str,
    resource: str,
    details: Optional[str] = None,
) -> AuditLog:
    """Record an immutable audit trail entry."""
    entry = AuditLog(
        username=username,
        action=action,
        resource=resource,
        details=details,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def update_session_status(
    db: Session,
    session_id: int,
    status: str,
    approved_by: Optional[str] = None,
    approval_notes: Optional[str] = None,
) -> Optional[VerificationSession]:
    """Update the persistent verification session status."""
    session = db.query(VerificationSession).filter(VerificationSession.id == session_id).first()
    if not session:
        return None
    session.status = status
    if approved_by is not None:
        session.approved_by = approved_by
    if approval_notes is not None:
        session.approval_notes = approval_notes
    db.commit()
    db.refresh(session)
    return session
