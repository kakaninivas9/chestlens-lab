import uuid
from io import BytesIO
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models import Submission, User, utcnow
from app.rate_limit import enforce_rate_limit
from app.schemas import SubmissionOut
from app.storage import ObjectStorage, get_storage

router = APIRouter(prefix="/api/submissions", tags=["submissions"])

ALLOWED_FORMATS = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png")}


def _validate_image_bytes(raw: bytes, filename: str) -> tuple[str, str, int, int]:
    settings = get_settings()
    if len(raw) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{filename}: File is empty.")
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"{filename}: Exceeds 10 MB limit.",
        )

    try:
        with Image.open(BytesIO(raw)) as img:
            img.verify()
        with Image.open(BytesIO(raw)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"{filename}: Only valid JPG and PNG images are supported.",
                )
            width, height = img.size
            if width <= 0 or height <= 0 or width * height > settings.max_image_pixels:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"{filename}: Image dimensions exceed allowed limits.",
                )
            content_type, ext = ALLOWED_FORMATS[fmt]
            return content_type, ext, width, height
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{filename}: Invalid or corrupted image file.",
        )


def _to_out(sub: Submission) -> SubmissionOut:
    return SubmissionOut(
        id=sub.id,
        user_id=sub.user_id,
        owner_email=sub.owner.email if sub.owner else None,
        filename=sub.filename,
        content_type=sub.content_type,
        size_bytes=sub.size_bytes,
        width=sub.width,
        height=sub.height,
        consent_given=sub.consent_given,
        consent_timestamp=sub.consent_timestamp,
        submitter_note=sub.submitter_note,
        status=sub.status,
        pneumonia_probability=sub.pneumonia_probability,
        threshold_used=sub.threshold_used,
        predicted_class=sub.predicted_class,
        model_version=sub.model_version,
        duration_ms=sub.duration_ms,
        error_message=sub.error_message,
        created_at=sub.created_at,
        analyzed_at=sub.analyzed_at,
    )


@router.post("", response_model=list[SubmissionOut], status_code=status.HTTP_201_CREATED, dependencies=[Depends(enforce_rate_limit)])
async def upload_submissions(
    files: list[UploadFile] = File(...),
    consent_given: bool = Form(...),
    submitter_note: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
):
    settings = get_settings()
    if not consent_given:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit consent is required before storing images and sharing them with the administrator.",
        )
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one image file is required.")
    if len(files) > settings.max_batch_images:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Batch limit is {settings.max_batch_images} images per upload.",
        )

    created: list[Submission] = []
    uploaded_keys: list[str] = []
    now = utcnow()
    note = submitter_note.strip()[:120]

    try:
        for upload in files:
            safe_name = Path(upload.filename or "upload.png").name[:255]
            raw = await upload.read(settings.max_upload_bytes + 1)
            content_type, ext, width, height = _validate_image_bytes(raw, safe_name)

            sub_id = str(uuid.uuid4())
            key = f"submissions/{current_user.id}/{sub_id}.{ext}"
            storage.put_bytes(key, raw, content_type)
            uploaded_keys.append(key)

            sub = Submission(
                id=sub_id,
                user_id=current_user.id,
                filename=safe_name,
                content_type=content_type,
                size_bytes=len(raw),
                width=width,
                height=height,
                storage_key=key,
                consent_given=True,
                consent_timestamp=now,
                submitter_note=note,
                status="ready",
            )
            db.add(sub)
            created.append(sub)

        db.commit()
        for sub in created:
            db.refresh(sub)
        return [_to_out(s) for s in created]
    except Exception:
        db.rollback()
        for key in uploaded_keys:
            try:
                storage.delete_object(key)
            except Exception:
                pass
        raise


@router.get("", response_model=list[SubmissionOut])
def list_my_submissions(
    q: str = Query(default="", max_length=120),
    status_filter: str = Query(default="all", alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Submission).where(Submission.user_id == current_user.id)
    if status_filter in {"ready", "done", "error"}:
        stmt = stmt.where(Submission.status == status_filter)
    if q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Submission.filename.ilike(pattern) | Submission.submitter_note.ilike(pattern))
    stmt = stmt.order_by(Submission.created_at.desc())
    rows = db.scalars(stmt).all()
    return [_to_out(s) for s in rows]


def _get_authorized_submission(submission_id: str, current_user: User, db: Session) -> Submission:
    sub = db.get(Submission, submission_id)
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")
    if sub.user_id == current_user.id:
        return sub
    if current_user.role == "admin" and sub.consent_given:
        return sub
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this submission.")


@router.get("/{submission_id}", response_model=SubmissionOut)
def get_submission(
    submission_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = _get_authorized_submission(submission_id, current_user, db)
    return _to_out(sub)


@router.get("/{submission_id}/image")
def get_submission_image(
    submission_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
):
    sub = _get_authorized_submission(submission_id, current_user, db)
    try:
        data = storage.get_bytes(sub.storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image object not found in storage.")
    return Response(
        content=data,
        media_type=sub.content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.delete("/{submission_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_submission(
    submission_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
):
    sub = _get_authorized_submission(submission_id, current_user, db)
    key = sub.storage_key
    db.delete(sub)
    db.commit()
    storage.delete_object(key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
