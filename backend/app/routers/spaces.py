from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.deps import get_space_service
from app.schemas import (
    AgentNameRequest,
    AgentResponse,
    PaginationQuery,
    SpaceDeleteRequest,
    SpaceList,
    SpaceNameRequest,
    SpaceResponse,
)
from app.services.space_service import SpaceService

router = APIRouter(prefix="/api/spaces", tags=["spaces"])
Pagination = Annotated[PaginationQuery, Query()]


@router.get("", response_model=SpaceList)
def list_spaces(
    pagination: Pagination, service: SpaceService = Depends(get_space_service)
):
    return service.list(pagination)


@router.post("", response_model=SpaceResponse, status_code=status.HTTP_201_CREATED)
def create_space(
    payload: SpaceNameRequest, service: SpaceService = Depends(get_space_service)
):
    return SpaceResponse.model_validate(service.create(payload.name))


@router.get("/{space_id}", response_model=SpaceResponse)
def get_space(space_id: str, service: SpaceService = Depends(get_space_service)):
    return SpaceResponse.model_validate(service.get(space_id))


@router.patch("/{space_id}", response_model=SpaceResponse)
def rename_space(
    space_id: str,
    payload: SpaceNameRequest,
    service: SpaceService = Depends(get_space_service),
):
    return SpaceResponse.model_validate(service.rename(space_id, payload.name))


@router.patch("/{space_id}/agent", response_model=AgentResponse)
def rename_agent(
    space_id: str,
    payload: AgentNameRequest,
    service: SpaceService = Depends(get_space_service),
):
    return AgentResponse.model_validate(
        service.rename_agent(space_id, payload.display_name)
    )


@router.delete("/{space_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_space(
    space_id: str,
    payload: SpaceDeleteRequest,
    service: SpaceService = Depends(get_space_service),
):
    service.delete(space_id, payload.confirm_name)
