from fastapi import APIRouter, Depends

from app.deps import get_agent_service
from app.schemas import AgentAskRequest, AgentAskResponse
from app.services.agent_service import AgentService

router = APIRouter(tags=["agent"])


@router.post("/api/spaces/{space_id}/agent/ask", response_model=AgentAskResponse)
def ask_agent(
    space_id: str,
    payload: AgentAskRequest,
    service: AgentService = Depends(get_agent_service),
):
    return service.ask(space_id, payload)
