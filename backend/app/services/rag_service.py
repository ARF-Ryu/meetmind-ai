import logging
import uuid
from functools import lru_cache

from openai import AsyncOpenAI
from qdrant_client.http import models as qmodels
from sentence_transformers import SentenceTransformer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Meeting, TranscriptSegmentModel
from app.db.qdrant import ensure_qdrant_collection, get_qdrant_client
from app.schemas.rag_agent import (
    CitationItem,
    RAGChatRequest,
    RAGChatResponse,
    ReindexMeetingResponse,
)

logger = logging.getLogger(__name__)

RAG_SYSTEM_PROMPT = """Anda adalah asisten analisis arsip rapat MeetMind AI.
Jawab pertanyaan pengguna HANYA berdasarkan potongan transkrip rapat yang diberikan di bawah ini.

ATURAN WAJIB:
1. Setiap fakta atau pernyataan yang Anda sebutkan WAJIB menyertakan sitasi inline dengan format persis: [Judul Rapat - MM:SS].
2. Jangan mengarang informasi yang tidak ada pada potongan transkrip. Jika konteks tidak cukup untuk menjawab, nyatakan dengan jujur bahwa informasi tersebut tidak ditemukan dalam arsip rapat.
3. Jawab dengan ringkas, terstruktur, dan gunakan bahasa yang sama dengan pertanyaan pengguna.
"""


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    logger.info(
        "Memuat model embedding '%s' pada device '%s'...",
        settings.EMBEDDING_MODEL,
        settings.EMBEDDING_DEVICE,
    )
    return SentenceTransformer(
        settings.EMBEDDING_MODEL,
        device=settings.EMBEDDING_DEVICE,
    )


def format_seconds_to_mmss(seconds: float) -> str:
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


class RAGService:
    def __init__(self) -> None:
        self.qdrant = get_qdrant_client()
        self.llm = AsyncOpenAI(
            base_url=settings.LLM_BASE_URL,
            api_key=settings.LLM_API_KEY,
        )

    @staticmethod
    def _build_speaker_chunks(
        meeting: Meeting,
        segments: list[TranscriptSegmentModel],
        target_chars: int = 550,
    ) -> list[dict]:
        """
        Mengelompokkan giliran bicara berurutan menjadi chunk semantik yang utuh
        tanpa kehilangan timestamp awal/akhir segmen sumber.
        """
        chunks: list[dict] = []
        buffer_texts: list[str] = []
        buffer_speakers: list[str] = []
        chunk_start: float | None = None
        chunk_end: float = 0.0

        def flush_buffer():
            nonlocal buffer_texts, buffer_speakers, chunk_start, chunk_end
            if not buffer_texts or chunk_start is None:
                return
            unique_speakers = list(dict.fromkeys(buffer_speakers))
            primary_speaker = (
                unique_speakers[0]
                if len(unique_speakers) == 1
                else ", ".join(unique_speakers)
            )
            combined_text = "\n".join(buffer_texts)
            chunks.append(
                {
                    "meeting_id": meeting.id,
                    "meeting_title": meeting.title,
                    "speaker": primary_speaker,
                    "speakers": unique_speakers,
                    "start": round(chunk_start, 2),
                    "end": round(chunk_end, 2),
                    "formatted_time": format_seconds_to_mmss(chunk_start),
                    "text": combined_text,
                }
            )
            buffer_texts = []
            buffer_speakers = []
            chunk_start = None

        for seg in segments:
            line = f"{seg.speaker}: {seg.text}"
            current_len = sum(len(t) for t in buffer_texts)
            if buffer_texts and (current_len + len(line) > target_chars):
                flush_buffer()

            if chunk_start is None:
                chunk_start = seg.start
            chunk_end = seg.end
            buffer_texts.append(line)
            buffer_speakers.append(seg.speaker)

        flush_buffer()
        return chunks

    def index_meeting(self, db: Session, meeting: Meeting) -> ReindexMeetingResponse:
        ensure_qdrant_collection()

        stmt = (
            select(TranscriptSegmentModel)
            .where(TranscriptSegmentModel.meeting_id == meeting.id)
            .order_by(TranscriptSegmentModel.start.asc())
        )
        segments = list(db.execute(stmt).scalars().all())
        if not segments:
            return ReindexMeetingResponse(
                meeting_id=meeting.id,
                title=meeting.title,
                chunks_indexed=0,
                collection_name=settings.QDRANT_COLLECTION,
            )

        chunks = self._build_speaker_chunks(meeting, segments)
        model = get_embedding_model()
        texts_to_embed = [
            f"Rapat: {c['meeting_title']}\n{c['text']}" for c in chunks
        ]
        vectors = model.encode(texts_to_embed, normalize_embeddings=True).tolist()

        points: list[qmodels.PointStruct] = []
        for idx, (chunk, vector) in enumerate(zip(chunks, vectors)):
            # UUID deterministik agar proses re-index menimpa point lama tanpa duplikasi
            point_id = str(
                uuid.uuid5(uuid.NAMESPACE_DNS, f"{meeting.id}:chunk:{idx}")
            )
            points.append(
                qmodels.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=chunk,
                )
            )

        self.qdrant.upsert(
            collection_name=settings.QDRANT_COLLECTION,
            points=points,
            wait=True,
        )

        meeting.is_indexed_in_qdrant = True
        db.commit()

        return ReindexMeetingResponse(
            meeting_id=meeting.id,
            title=meeting.title,
            chunks_indexed=len(points),
            collection_name=settings.QDRANT_COLLECTION,
        )

    async def chat_across_meetings(
        self, request: RAGChatRequest
    ) -> RAGChatResponse:
        ensure_qdrant_collection()
        model = get_embedding_model()
        query_vector = model.encode(
            request.question, normalize_embeddings=True
        ).tolist()

        # Susun Payload Filter Qdrant jika meeting_id atau speaker diisi
        filter_conditions: list[qmodels.FieldCondition] = []
        if request.meeting_id:
            filter_conditions.append(
                qmodels.FieldCondition(
                    key="meeting_id",
                    match=qmodels.MatchValue(value=request.meeting_id),
                )
            )
        if request.speaker:
            filter_conditions.append(
                qmodels.FieldCondition(
                    key="speaker",
                    match=qmodels.MatchValue(value=request.speaker),
                )
            )

        query_filter = (
            qmodels.Filter(must=filter_conditions) if filter_conditions else None
        )

        search_result = self.qdrant.query_points(
            collection_name=settings.QDRANT_COLLECTION,
            query=query_vector,
            query_filter=query_filter,
            limit=request.top_k,
            with_payload=True,
        )

        citations: list[CitationItem] = []
        context_blocks: list[str] = []

        for hit in search_result.points:
            payload = hit.payload or {}
            title = payload.get("meeting_title", "Untitled Meeting")
            fmt_time = payload.get("formatted_time", "00:00")
            speaker = payload.get("speaker", "UNKNOWN")
            text = payload.get("text", "")

            citations.append(
                CitationItem(
                    meeting_id=payload.get("meeting_id", ""),
                    meeting_title=title,
                    speaker=speaker,
                    timestamp_start=float(payload.get("start", 0.0)),
                    timestamp_end=float(payload.get("end", 0.0)),
                    formatted_time=fmt_time,
                    score=round(float(hit.score), 4),
                    snippet=text,
                )
            )
            context_blocks.append(
                f"--- SUMBER: [{title} - {fmt_time}] (Pembicara: {speaker}) ---\n{text}"
            )

        if not context_blocks:
            return RAGChatResponse(
                question=request.question,
                answer="Belum ada transkrip rapat yang terindeks atau cocok dengan filter pencarian Anda.",
                citations=[],
            )

        joined_context = "\n\n".join(context_blocks)
        completion = await self.llm.chat.completions.create(
            model=settings.LLM_MODEL,
            temperature=0.1,
            messages=[
                {"role": "system", "content": RAG_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"KONTEKS ARSIP RAPAT:\n{joined_context}\n\n"
                        f"PERTANYAAN PENGGUNA:\n{request.question}"
                    ),
                },
            ],
        )

        answer = completion.choices[0].message.content or ""
        return RAGChatResponse(
            question=request.question,
            answer=answer.strip(),
            citations=citations,
        )