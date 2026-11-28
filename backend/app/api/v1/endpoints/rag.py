from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Meeting
from app.db.session import SyncSessionLocal, get_async_db
from app.schemas.rag_agent import (
    RAGChatRequest,
    RAGChatResponse,
    ReindexMeetingResponse,
)
from app.services.rag_service import RAGService

router = APIRouter()
rag_service = RAGService()


@router.post("/index/{meeting_id}", response_model=ReindexMeetingResponse)
def index_meeting_to_qdrant(meeting_id: str) -> ReindexMeetingResponse:
    """Mengindeks (atau mengindeks ulang) transkrip rapat ke Qdrant Vector DB."""
    db = SyncSessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if not meeting:
            raise HTTPException(status_code=404, detail="Meeting tidak ditemukan.")
        if meeting.status != "completed":
            raise HTTPException(
                status_code=400,
                detail=f"Meeting belum selesai diproses (status: {meeting.status}).",
            )
        return rag_service.index_meeting(db, meeting)
    finally:
        db.close()


@router.post("/chat", response_model=RAGChatResponse)
async def chat_with_meetings(
    payload: RAGChatRequest,
    db: AsyncSession = Depends(get_async_db),
) -> RAGChatResponse:
    """Tanya-jawab semantik lintas rapat dengan sitasi timestamp presisi."""
    return await rag_service.chat_across_meetings(payload)