from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_db
from app.schemas.rag_agent import AgentExecuteRequest, AgentExecuteResponse
from app.services.agent_service import ActionAgentService

router = APIRouter()
agent_service = ActionAgentService()


@router.post("/action-items/{item_id}/execute", response_model=AgentExecuteResponse)
async def execute_action_item_agent(
    item_id: int,
    payload: AgentExecuteRequest,
    db: AsyncSession = Depends(get_async_db),
) -> AgentExecuteResponse:
    """Mengeksekusi action item yang SUDAH berstatus 'approved' via AI Agent Tool Calling."""
    return await agent_service.execute_approved_action(db, item_id, payload)