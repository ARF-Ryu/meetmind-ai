from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.db.qdrant import ensure_qdrant_collection
from app.db.session import Base, async_engine
from app.db import models  # noqa: F401 - memastikan seluruh model terdaftar pada Base.metadata

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Buat tabel PostgreSQL otomatis saat startup
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Inisialisasi collection Qdrant
    ensure_qdrant_collection()
    yield

app = FastAPI(
    title=settings.APP_NAME,
    version="0.2.0-milestone2",
    description="Intelligent Meeting & Action Engine — Async Worker, PostgreSQL, Qdrant & HITL",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "device": settings.resolved_device,
        "compute_type": settings.resolved_compute_type,
        "whisper_model": settings.WHISPER_MODEL,
        "llm_model": settings.LLM_MODEL,
    }

from fastapi.responses import RedirectResponse

@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/docs")

app.include_router(api_router, prefix=settings.API_V1_STR)