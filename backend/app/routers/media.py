from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..celery_app import create_job_record, update_job_status
from ..db import db_session, row_to_dict
from ..security import enforce_dataset_ownership, require_roles, write_audit_log
from ..services.media_enhancer import enhance_audio, enhance_image, enhance_video

router = APIRouter(prefix="/api/media", tags=["Multimedia Enhancement"])


class ImageEnhanceRequest(BaseModel):
    denoise: bool = True
    sharpen: bool = True
    upscale_factor: int = 1
    enhance_contrast: bool = True


class AudioEnhanceRequest(BaseModel):
    denoise: bool = True
    hum_removal: bool = True
    normalize: bool = True
    output_format: str = "wav"


class VideoEnhanceRequest(BaseModel):
    denoise: bool = True
    target_resolution: str = "original"
    target_fps: str = "original"
    brightness_boost: float = 0.04
    audio_denoise: bool = True
    preserve_aspect_ratio: bool = True


@router.post("/image/{dataset_id}/enhance")
def run_image_enhancement(
    dataset_id: str,
    body: ImageEnhanceRequest,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    if ds["file_category"] != "IMAGE":
        raise HTTPException(status_code=400, detail="Selected dataset is not an image.")
    job = create_job_record(dataset_id, user["id"], "ENHANCE")
    update_job_status(job["id"], status="Repairing", progress_percent=35, current_step="Enhancing image", started=True)
    try:
        res = enhance_image(
            dataset_id,
            ds["owner_id"],
            denoise=body.denoise,
            sharpen=body.sharpen,
            upscale_factor=body.upscale_factor,
            enhance_contrast=body.enhance_contrast,
            job_id=job["id"],
        )
        update_job_status(job["id"], status="Completed", progress_percent=100, current_step="Image enhanced & verified", completed=True)
        write_audit_log(user["id"], user["email"], "ENHANCE_IMAGE", "dataset", dataset_id, body.model_dump(), request)
        return res
    except Exception as exc:
        update_job_status(job["id"], status="Failed", progress_percent=100, error_message=str(exc), completed=True)
        raise HTTPException(status_code=400, detail=f"Image enhancement failed: {exc}")


@router.post("/audio/{dataset_id}/enhance")
def run_audio_enhancement(
    dataset_id: str,
    body: AudioEnhanceRequest,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    if ds["file_category"] != "AUDIO":
        raise HTTPException(status_code=400, detail="Selected dataset is not an audio file.")
    job = create_job_record(dataset_id, user["id"], "ENHANCE")
    update_job_status(job["id"], status="Repairing", progress_percent=35, current_step="Enhancing audio", started=True)
    try:
        res = enhance_audio(
            dataset_id,
            ds["owner_id"],
            denoise=body.denoise,
            hum_removal=body.hum_removal,
            normalize=body.normalize,
            output_format=body.output_format,
            job_id=job["id"],
        )
        update_job_status(job["id"], status="Completed", progress_percent=100, current_step="Audio enhanced & verified", completed=True)
        write_audit_log(user["id"], user["email"], "ENHANCE_AUDIO", "dataset", dataset_id, body.model_dump(), request)
        return res
    except Exception as exc:
        update_job_status(job["id"], status="Failed", progress_percent=100, error_message=str(exc), completed=True)
        raise HTTPException(status_code=400, detail=f"Audio enhancement failed: {exc}")


@router.post("/video/{dataset_id}/enhance")
def run_video_enhancement(
    dataset_id: str,
    body: VideoEnhanceRequest,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    if ds["file_category"] != "VIDEO":
        raise HTTPException(status_code=400, detail="Selected dataset is not a video file.")
    job = create_job_record(dataset_id, user["id"], "ENHANCE")
    update_job_status(job["id"], status="Repairing", progress_percent=35, current_step="Enhancing video", started=True)
    try:
        res = enhance_video(
            dataset_id,
            ds["owner_id"],
            denoise=body.denoise,
            target_resolution=body.target_resolution,
            target_fps=body.target_fps,
            brightness_boost=body.brightness_boost,
            audio_denoise=body.audio_denoise,
            preserve_aspect_ratio=body.preserve_aspect_ratio,
            job_id=job["id"],
        )
        update_job_status(job["id"], status="Completed", progress_percent=100, current_step="Video enhanced & verified", completed=True)
        write_audit_log(user["id"], user["email"], "ENHANCE_VIDEO", "dataset", dataset_id, body.model_dump(), request)
        return res
    except Exception as exc:
        update_job_status(job["id"], status="Failed", progress_percent=100, error_message=str(exc), completed=True)
        raise HTTPException(status_code=400, detail=f"Video enhancement failed: {exc}")
