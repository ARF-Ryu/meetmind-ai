from fastapi import APIRouter
from app.api.v1.endpoints import agents, meetings, rag

api_router = APIRouter()
api_router.include_router(meetings.router, prefix="/meetings", tags=["Meetings"])
api_router.include_router(rag.router, prefix="/rag", tags=["Cross-Meeting RAG"])
api_router.include_router(agents.router, prefix="/agents", tags=["Agentic Actions"])