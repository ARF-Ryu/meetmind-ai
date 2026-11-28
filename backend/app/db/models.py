from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    audio_path: Mapped[str] = mapped_column(String(500), nullable=False)

    # Status pipeline: queued -> processing -> completed / failed
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    current_step: Mapped[str] = mapped_column(String(100), default="Menunggu antrean worker")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Metadata & metrik performa
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    processing_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    rtf: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Hasil ringkasan tingkat rapat
    executive_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_topics: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_indexed_in_qdrant: Mapped[bool] = mapped_column(default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    segments: Mapped[list["TranscriptSegmentModel"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="TranscriptSegmentModel.start",
    )
    decisions: Mapped[list["DecisionModel"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="DecisionModel.timestamp_start",
    )
    action_items: Mapped[list["ActionItemModel"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="ActionItemModel.timestamp_start",
    )


class TranscriptSegmentModel(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[str] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    speaker: Mapped[str] = mapped_column(String(64), nullable=False)
    start: Mapped[float] = mapped_column(Float, nullable=False)
    end: Mapped[float] = mapped_column(Float, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    words: Mapped[list[dict]] = mapped_column(JSON, default=list)

    meeting: Mapped["Meeting"] = relationship(back_populates="segments")


class DecisionModel(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[str] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_quote: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp_start: Mapped[float] = mapped_column(Float, nullable=False)

    meeting: Mapped["Meeting"] = relationship(back_populates="decisions")


class ActionItemModel(Base):
    __tablename__ = "action_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[str] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    task: Mapped[str] = mapped_column(Text, nullable=False)
    assignee: Mapped[str] = mapped_column(String(128), nullable=False)
    deadline: Mapped[str | None] = mapped_column(String(128), nullable=True)
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    source_quote: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp_start: Mapped[float] = mapped_column(Float, nullable=False)

    # Human-in-the-Loop state: pending_review | approved | rejected | exported
    status: Mapped[str] = mapped_column(String(32), default="pending_review", index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    meeting: Mapped["Meeting"] = relationship(back_populates="action_items")