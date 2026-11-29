from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from app.auth import require_admin
from app.database import get_db
from app.models import Submission, User
from app.routers.submissions import _to_out
from app.schemas import SubmissionOut

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/submissions", response_model=list[SubmissionOut])
def admin_list_consented_submissions(
    q: str = Query(default="", max_length=120),
    status_filter: str = Query(default="all", alias="status"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Submission)
        .options(joinedload(Submission.owner))
        .where(Submission.consent_given.is_(True))
    )
    if status_filter in {"ready", "done", "error"}:
        stmt = stmt.where(Submission.status == status_filter)
    if q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Submission.filename.ilike(pattern) | Submission.submitter_note.ilike(pattern))
    stmt = stmt.order_by(Submission.created_at.desc())
    rows = db.scalars(stmt).all()
    return [_to_out(s) for s in rows]
