import asyncio
import time
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.config import get_settings
from app.database import get_db
from app.ml.model import model_service
from app.models import Submission, User, utcnow
from app.rate_limit import enforce_rate_limit
from app.schemas import ModelStatusOut, PredictRequest, SubmissionOut
from app.storage import ObjectStorage, get_storage

router = APIRouter(tags=["inference"])


@router.get("/api/model/status", response_model=ModelStatusOut)
def get_model_status(current_user: User = Depends(get_current_user)):
    if not model_service.configured:
        return ModelStatusOut(
            configured=False,
            model_version="unconfigured",
            architecture=None,
            message="Model not configured. Mount a trained PyTorch checkpoint and set MODEL_CHECKPOINT_PATH.",
        )
    return ModelStatusOut(
        configured=True,
        model_version=model_service.model_version,
        architecture=model_service.architecture,
        message="Trained PyTorch checkpoint loaded and ready.",
    )


@router.post(
    "/api/submissions/{submission_id}/predict",
    response_model=SubmissionOut,
    dependencies=[Depends(enforce_rate_limit)],
)
async def predict_submission(
    submission_id: str,
    payload: PredictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
):
    sub = db.get(Submission, submission_id)
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")
    if sub.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to analyze this submission.")

    if not model_service.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model not configured. Predictions are disabled until a trained checkpoint is loaded.",
        )

    settings = get_settings()
    start = time.perf_counter()

    try:
        image_bytes = storage.get_bytes(sub.storage_key)
        prob = await asyncio.wait_for(
            asyncio.to_thread(model_service.predict_probability, image_bytes),
            timeout=settings.inference_timeout_seconds,
        )
        duration_ms = int((time.perf_counter() - start) * 1000)
        sub.pneumonia_probability = prob
        sub.threshold_used = payload.threshold
        sub.predicted_class = "PNEUMONIA" if prob >= payload.threshold else "NORMAL"
        sub.model_version = model_service.model_version
        sub.duration_ms = duration_ms
        sub.status = "done"
        sub.error_message = None
        sub.analyzed_at = utcnow()
        db.commit()
        db.refresh(sub)
        return SubmissionOut.model_validate(sub)
    except asyncio.TimeoutError:
        sub.status = "error"
        sub.error_message = f"Inference timed out after {settings.inference_timeout_seconds} seconds."
        db.commit()
        db.refresh(sub)
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=sub.error_message)
    except Exception:
        sub.status = "error"
        sub.error_message = "Inference failed while processing this image."
        db.commit()
        db.refresh(sub)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=sub.error_message)
