import asyncio
import json
import logging
import time
from pathlib import Path
import redis

from app.services.rag_service import RAGService
from app.core.celery_app import celery_app
from app.core.config import settings
from app.db.models import (
    ActionItemModel,
    DecisionModel,
    Meeting,
    TranscriptSegmentModel,
)
from app.db.session import SyncSessionLocal
from app.services.audio_processor import AudioProcessorService
from app.services.llm_extractor import StructuredMinutesExtractor

logger = logging.getLogger(__name__)
redis_publisher = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


def _publish_progress(
    db,
    meeting: Meeting,
    *,
    status: str,
    progress: int,
    step: str,
    error: str | None = None,
) -> None:
    meeting.status = status
    meeting.progress = progress
    meeting.current_step = step
    if error:
        meeting.error_message = error
    db.commit()

    payload = json.dumps(
        {
            "meeting_id": meeting.id,
            "status": status,
            "progress": progress,
            "current_step": step,
            "error_message": error,
        }
    )
    redis_publisher.publish(f"meeting_progress:{meeting.id}", payload)


@celery_app.task(name="process_meeting_task", bind=True)
def process_meeting_task(
    self,
    meeting_id: str,
    min_speakers: int | None = None,
    max_speakers: int | None = None,
) -> dict:
    db = SyncSessionLocal()
    start_time = time.perf_counter()

    try:
        meeting = db.get(Meeting, meeting_id)
        if not meeting:
            logger.error("Meeting %s tidak ditemukan di database.", meeting_id)
            return {"status": "not_found"}

        audio_path = Path(meeting.audio_path)

        # Tahap 1: Transkripsi, Alignment & Diarization
        _publish_progress(
            db,
            meeting,
            status="processing",
            progress=15,
            step="Menjalankan transkripsi WhisperX & speaker diarization...",
        )
        audio_service = AudioProcessorService()
        language, duration_seconds, segments = audio_service.transcribe_and_diarize(
            input_media_path=audio_path,
            min_speakers=min_speakers,
            max_speakers=max_speakers,
        )

        # Simpan segmen transkrip ke PostgreSQL
        _publish_progress(
            db,
            meeting,
            status="processing",
            progress=70,
            step="Menyimpan transkrip berlabel pembicara & mengekstrak notulensi...",
        )
        for seg in segments:
            db.add(
                TranscriptSegmentModel(
                    meeting_id=meeting.id,
                    speaker=seg.speaker,
                    start=seg.start,
                    end=seg.end,
                    text=seg.text,
                    words=[w.model_dump() for w in seg.words],
                )
            )
        db.commit()

        # Tahap 2: Structured Extraction via Instructor + Pydantic
        extractor = StructuredMinutesExtractor()
        minutes = asyncio.run(extractor.extract_minutes(segments))

        # Simpan hasil ringkasan, decisions, & action items (default: pending_review)
        processing_time = round(time.perf_counter() - start_time, 2)
        rtf = (
            round(processing_time / duration_seconds, 4)
            if duration_seconds > 0
            else 0.0
        )

        meeting.language = language
        meeting.duration_seconds = round(duration_seconds, 2)
        meeting.processing_time_seconds = processing_time
        meeting.rtf = rtf
        meeting.executive_summary = minutes.executive_summary
        meeting.key_topics = minutes.key_topics

        for d in minutes.decisions:
            db.add(
                DecisionModel(
                    meeting_id=meeting.id,
                    topic=d.topic,
                    decision=d.decision,
                    decided_by=d.decided_by,
                    source_quote=d.source_quote,
                    timestamp_start=d.timestamp_start,
                )
            )

        for a in minutes.action_items:
            db.add(
                ActionItemModel(
                    meeting_id=meeting.id,
                    task=a.task,
                    assignee=a.assignee,
                    deadline=a.deadline,
                    priority=a.priority,
                    source_quote=a.source_quote,
                    timestamp_start=a.timestamp_start,
                    status="pending_review",
                )
            )

        _publish_progress(
            db,
            meeting,
            status="processing",
            progress=88,
            step="Mengindeks segmen transkrip ke Qdrant Vector DB (BAAI/bge-m3)...",
        )
        try:
            rag_service = RAGService()
            rag_service.index_meeting(db, meeting)
        except Exception as rag_exc:
            logger.warning("Indexing Qdrant dilewati karena error: %s", rag_exc)

        _publish_progress(
            db,
            meeting,
            status="completed",
            progress=100,
            step="Pemrosesan selesai & terindeks di Qdrant. Silakan tinjau action items.",
        )
        return {"meeting_id": meeting.id, "status": "completed", "rtf": rtf}

    except Exception as exc:
        logger.exception("Gagal memproses meeting %s", meeting_id)
        meeting = db.get(Meeting, meeting_id)
        if meeting:
            _publish_progress(
                db,
                meeting,
                status="failed",
                progress=0,
                step="Pemrosesan gagal.",
                error=str(exc),
            )
        raise
    finally:
        db.close()