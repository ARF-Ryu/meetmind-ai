import asyncio
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.db.models import ActionItemModel, Meeting
from app.db.session import get_async_db
from app.schemas.meeting import (
    ActionItemOut,
    ActionItemReviewRequest,
    MeetingDetailOut,
    MeetingSummaryOut,
    MeetingUploadResponse,
)
from app.workers.tasks import process_meeting_task

router = APIRouter()



ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".mp4", ".ogg", ".webm"}


@router.post("/upload", response_model=MeetingUploadResponse, status_code=202)
async def upload_meeting(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    min_speakers: int | None = Form(default=None, ge=1, le=20),
    max_speakers: int | None = Form(default=None, ge=1, le=20),
    db: AsyncSession = Depends(get_async_db),
) -> MeetingUploadResponse:
    original_name = file.filename or "recording.mp3"
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Format '{suffix}' tidak didukung. Gunakan: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    meeting_id = str(uuid.uuid4())
    saved_path = settings.storage_path / f"{meeting_id}{suffix}"
    with saved_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    meeting_title = title.strip() if title else Path(original_name).stem
    meeting = Meeting(
        id=meeting_id,
        title=meeting_title,
        filename=original_name,
        audio_path=str(saved_path),
        status="queued",
        progress=0,
        current_step="File diunggah, masuk ke antrean worker...",
    )
    db.add(meeting)
    await db.commit()

    # Kirim job ke Celery worker
    process_meeting_task.delay(meeting_id, min_speakers, max_speakers)

    return MeetingUploadResponse(
        meeting_id=meeting_id,
        title=meeting_title,
        status="queued",
        stream_url=f"{settings.API_V1_STR}/meetings/{meeting_id}/stream",
    )


@router.get("/{meeting_id}/stream")
async def stream_meeting_progress(
    meeting_id: str,
    db: AsyncSession = Depends(get_async_db),
):
    meeting = await db.get(Meeting, meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting tidak ditemukan.")

    async def event_generator():
        initial_state = {
            "meeting_id": meeting.id,
            "status": meeting.status,
            "progress": meeting.progress,
            "current_step": meeting.current_step,
            "error_message": meeting.error_message,
        }
        yield f"data: {json.dumps(initial_state)}\n\n"

        if meeting.status in {"completed", "failed"}:
            return

        redis_conn = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        pubsub = redis_conn.pubsub()
        channel = f"meeting_progress:{meeting_id}"
        await pubsub.subscribe(channel)

        try:
            while True:
                message = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=15.0
                )
                if message and message.get("data"):
                    raw_data = message["data"]
                    yield f"data: {raw_data}\n\n"
                    parsed = json.loads(raw_data)
                    if parsed.get("status") in {"completed", "failed"}:
                        break
                else:
                    # Keep-alive comment agar koneksi HTTP tidak diputus proxy/browser
                    yield ": heartbeat\n\n"
                await asyncio.sleep(0.2)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.close()
            await redis_conn.close()

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/", response_model=list[MeetingSummaryOut])
async def list_meetings(
    db: AsyncSession = Depends(get_async_db),
) -> list[MeetingSummaryOut]:
    stmt = select(Meeting).order_by(Meeting.created_at.desc())
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get("/{meeting_id}", response_model=MeetingDetailOut)
async def get_meeting_detail(
    meeting_id: str,
    db: AsyncSession = Depends(get_async_db),
) -> MeetingDetailOut:
    stmt = (
        select(Meeting)
        .where(Meeting.id == meeting_id)
        .options(
            selectinload(Meeting.segments),
            selectinload(Meeting.decisions),
            selectinload(Meeting.action_items),
        )
    )
    result = await db.execute(stmt)
    meeting = result.scalar_one_or_none()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting tidak ditemukan.")

    return MeetingDetailOut(
        id=meeting.id,
        title=meeting.title,
        filename=meeting.filename,
        status=meeting.status,
        progress=meeting.progress,
        current_step=meeting.current_step,
        language=meeting.language,
        duration_seconds=meeting.duration_seconds,
        processing_time_seconds=meeting.processing_time_seconds,
        rtf=meeting.rtf,
        created_at=meeting.created_at,
        error_message=meeting.error_message,
        executive_summary=meeting.executive_summary,
        key_topics=meeting.key_topics or [],
        audio_url=f"{settings.API_V1_STR}/meetings/{meeting.id}/audio",
        segments=meeting.segments,
        decisions=meeting.decisions,
        action_items=meeting.action_items,
    )


@router.get("/{meeting_id}/audio")
async def get_meeting_audio(
    meeting_id: str,
    db: AsyncSession = Depends(get_async_db),
):
    """Menyajikan file audio untuk pemutar interaktif click-to-seek di UI."""
    meeting = await db.get(Meeting, meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting tidak ditemukan.")

    audio_file = Path(meeting.audio_path)
    if not audio_file.exists():
        raise HTTPException(status_code=404, detail="File audio tidak ditemukan di storage.")

    return FileResponse(path=audio_file, filename=meeting.filename)


@router.patch("/action-items/{item_id}/review", response_model=ActionItemOut)
async def review_action_item(
    item_id: int,
    payload: ActionItemReviewRequest,
    db: AsyncSession = Depends(get_async_db),
) -> ActionItemOut:
    """Endpoint Human-in-the-Loop untuk menyetujui, menolak, atau mengoreksi action item."""
    item = await db.get(ActionItemModel, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Action item tidak ditemukan.")

    item.status = payload.status
    if payload.task is not None:
        item.task = payload.task.strip()
    if payload.assignee is not None:
        item.assignee = payload.assignee.strip()
    if payload.deadline is not None:
        item.deadline = payload.deadline.strip() or None
    if payload.priority is not None:
        item.priority = payload.priority

    item.reviewed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(item)
    return item