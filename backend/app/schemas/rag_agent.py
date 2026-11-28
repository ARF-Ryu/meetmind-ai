from typing import Any, Literal
from pydantic import BaseModel, Field


class ReindexMeetingResponse(BaseModel):
    meeting_id: str
    title: str
    chunks_indexed: int
    collection_name: str


class RAGChatRequest(BaseModel):
    question: str = Field(..., min_length=3, description="Pertanyaan lintas rapat")
    meeting_id: str | None = Field(
        default=None,
        description="Filter opsional untuk membatasi pencarian pada satu rapat tertentu",
    )
    speaker: str | None = Field(
        default=None,
        description="Filter opsional berdasarkan label pembicara (misal SPEAKER_01)",
    )
    top_k: int = Field(default=5, ge=1, le=15)


class CitationItem(BaseModel):
    meeting_id: str
    meeting_title: str
    speaker: str
    timestamp_start: float
    timestamp_end: float
    formatted_time: str
    score: float
    snippet: str


class RAGChatResponse(BaseModel):
    question: str
    answer: str
    citations: list[CitationItem]


class AgentExecuteRequest(BaseModel):
    target_tool: Literal["auto", "github", "notion", "email"] = Field(
        default="auto",
        description="Pilih 'auto' agar LLM menentukan tool paling tepat, atau paksa tool spesifik",
    )
    extra_instructions: str | None = Field(
        default=None,
        description="Instruksi tambahan opsional (misal label issue atau penerima email)",
    )


class ToolCallTrace(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    mode: Literal["live", "dry_run"]
    output: dict[str, Any]


class AgentExecuteResponse(BaseModel):
    action_item_id: int
    previous_status: str
    new_status: str
    external_url: str | None
    agent_summary: str
    tool_trace: ToolCallTrace