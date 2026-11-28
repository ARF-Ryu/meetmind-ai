from pathlib import Path
try:
    import ctranslate2
except ImportError:
    ctranslate2 = None
import torch
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "MeetMind AI"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = False

    # HuggingFace token untuk Pyannote Diarization
    HF_TOKEN: str = ""

    # WhisperX settings
    WHISPER_MODEL: str = "medium"
    WHISPER_BATCH_SIZE: int = 4
    WHISPER_DEVICE: str = ""
    WHISPER_COMPUTE_TYPE: str = ""

    # LLM OpenAI-Compatible settings (Ollama / Cloud)
    LLM_BASE_URL: str = "http://localhost:11434/v1"
    LLM_API_KEY: str = "ollama"
    LLM_MODEL: str = "qwen2.5:7b"
    LLM_MAX_RETRIES: int = 3

    # Infrastructure
    DATABASE_ASYNC_URL: str = "postgresql+asyncpg://meetmind:meetmind_secret@127.0.0.1:5433/meetmind_db"
    DATABASE_SYNC_URL: str = "postgresql+psycopg2://meetmind:meetmind_secret@127.0.0.1:5433/meetmind_db"
    REDIS_URL: str = "redis://localhost:6379/0"
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "meeting_segments"
    AUDIO_STORAGE_DIR: str = "storage/audio"

    # RAG & Embedding
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "cpu"

    # Agentic External Tools (Opsional)
    GITHUB_TOKEN: str = ""
    GITHUB_REPO: str = ""  # Format: "username/repo-name"
    NOTION_TOKEN: str = ""
    NOTION_DATABASE_ID: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def storage_path(self) -> Path:
        path = Path(self.AUDIO_STORAGE_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def resolved_device(self) -> str:
        if self.WHISPER_DEVICE:
            return self.WHISPER_DEVICE
        return "cuda" if torch.cuda.is_available() else "cpu"

    @property
    def resolved_compute_type(self) -> str:
        if self.WHISPER_COMPUTE_TYPE:
            return self.WHISPER_COMPUTE_TYPE
        if self.resolved_device == "cuda":
            supported = ctranslate2.get_supported_compute_types("cuda")
            for candidate in ("float16", "int8_float16", "int8"):
                if candidate in supported:
                    return candidate
        return "int8"


settings = Settings()