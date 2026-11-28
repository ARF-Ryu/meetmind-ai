from typing import Literal
from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class WordTimestamp(BaseModel):
    word: str
    start: float | None = None
    end: float | None = None
    score: float | None = None


class TranscriptSegment(BaseModel):
    speaker: str = Field(description="Label pembicara, misalnya SPEAKER_00")
    start: float = Field(description="Waktu mulai segmen dalam detik")
    end: float = Field(description="Waktu selesai segmen dalam detik")
    text: str = Field(description="Teks transkripsi pada segmen ini")
    words: list[WordTimestamp] = Field(default_factory=list)


class DecisionItem(BaseModel):
    topic: str = Field(description="Topik atau konteks pembahasan keputusan")
    decision: str = Field(description="Keputusan final yang disepakati tim")
    decided_by: str | None = Field(
        default=None,
        description="Pembicara yang menetapkan keputusan (misal SPEAKER_00) jika teridentifikasi",
    )
    source_quote: str = Field(
        description="Kutipan persis dari transkrip yang membuktikan keputusan ini"
    )
    timestamp_start: float = Field(
        description="Detik dimulainya kutipan sumber pada rekaman audio"
    )

    @field_validator("source_quote")
    @classmethod
    def quote_must_not_be_empty(cls, v: str) -> str:
        if not v or len(v.strip()) < 5:
            raise ValueError("source_quote wajib diisi kutipan valid dari transkrip.")
        return v.strip()


class ActionItem(BaseModel):
    task: str = Field(description="Deskripsi tugas yang jelas dan dapat dieksekusi")
    assignee: str = Field(
        description="Penanggung jawab tugas (nama atau label SPEAKER_XX jika nama tidak disebut)"
    )
    deadline: str | None = Field(
        default=None,
        description="Tenggat waktu yang disebut dalam rapat, atau null jika tidak disebutkan",
    )
    priority: Literal["low", "medium", "high"] = Field(
        default="medium",
        description="Tingkat urgensi tugas berdasarkan konteks percakapan",
    )
    source_quote: str = Field(
        description="Kutipan persis dari transkrip yang menjadi dasar tugas ini"
    )
    timestamp_start: float = Field(
        description="Detik dimulainya kutipan sumber pada rekaman audio"
    )
    status: Literal["pending_review", "approved", "rejected", "exported"] = Field(
        default="pending_review",
        description="Status persetujuan Human-in-the-Loop sebelum eksekusi tool calling",
    )

    @field_validator("source_quote")
    @classmethod
    def quote_must_not_be_empty(cls, v: str) -> str:
        if not v or len(v.strip()) < 5:
            raise ValueError("source_quote wajib diisi kutipan valid dari transkrip.")
        return v.strip()


class MeetingMinutesExtraction(BaseModel):
    executive_summary: str = Field(
        description="Ringkasan eksekutif rapat dalam 3-5 kalimat padat dan objektif"
    )
    key_topics: list[str] = Field(
        description="Daftar topik utama yang dibahas selama rapat"
    )
    decisions: list[DecisionItem] = Field(
        default_factory=list,
        description="Daftar keputusan konkret yang disepakati dalam rapat",
    )
    action_items: list[ActionItem] = Field(
        default_factory=list,
        description="Daftar tindak lanjut / tugas yang diberikan kepada peserta rapat",
    )



class MeetingUploadResponse(BaseModel):
    meeting_id: str
    title: str
    status: str
    stream_url: str


class ActionItemReviewRequest(BaseModel):
    status: Literal["approved", "rejected", "pending_review"]
    task: str | None = None
    assignee: str | None = None
    deadline: str | None = None
    priority: Literal["low", "medium", "high"] | None = None


class ActionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task: str
    assignee: str
    deadline: str | None
    priority: str
    source_quote: str
    timestamp_start: float
    status: str
    reviewed_at: datetime | None
    external_url: str | None


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    decision: str
    decided_by: str | None
    source_quote: str
    timestamp_start: float


class TranscriptSegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    speaker: str
    start: float
    end: float
    text: str
    words: list[WordTimestamp]


class MeetingSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    filename: str
    status: str
    progress: int
    current_step: str
    language: str | None
    duration_seconds: float | None
    processing_time_seconds: float | None
    rtf: float | None
    created_at: datetime


class MeetingDetailOut(MeetingSummaryOut):
    error_message: str | None
    executive_summary: str | None
    key_topics: list[str]
    audio_url: str
    segments: list[TranscriptSegmentOut]
    decisions: list[DecisionOut]
    action_items: list[ActionItemOut]