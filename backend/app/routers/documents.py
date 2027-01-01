from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse

from app.deps import get_document_service
from app.schemas import (
    DocumentList,
    DocumentNameRequest,
    DocumentResponse,
    IngestionReport,
    PaginationQuery,
)
from app.services.document_service import DocumentService

router = APIRouter(tags=["documents"])
Pagination = Annotated[PaginationQuery, Query()]


@router.get("/api/spaces/{space_id}/documents", response_model=DocumentList)
def list_documents(
    space_id: str,
    pagination: Pagination,
    service: DocumentService = Depends(get_document_service),
):
    return service.list(space_id, pagination)


@router.post(
    "/api/spaces/{space_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    space_id: str,
    file: UploadFile = File(...),
    name: str | None = Form(None),
    service: DocumentService = Depends(get_document_service),
):
    document = await service.upload(space_id, file, name)
    return DocumentResponse.model_validate(document)


@router.get("/api/documents/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str, service: DocumentService = Depends(get_document_service)
):
    return DocumentResponse.model_validate(service.get(document_id))


@router.patch("/api/documents/{document_id}", response_model=DocumentResponse)
def rename_document(
    document_id: str,
    payload: DocumentNameRequest,
    service: DocumentService = Depends(get_document_service),
):
    return DocumentResponse.model_validate(service.rename(document_id, payload.name))


@router.delete(
    "/api/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_document(
    document_id: str, service: DocumentService = Depends(get_document_service)
):
    service.delete(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/documents/{document_id}/reparse",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def reparse_document(
    document_id: str, service: DocumentService = Depends(get_document_service)
):
    return DocumentResponse.model_validate(service.reparse(document_id))


@router.get(
    "/api/documents/{document_id}/ingestion", response_model=IngestionReport
)
def get_ingestion_report(
    document_id: str, service: DocumentService = Depends(get_document_service)
):
    return service.ingestion_report(document_id)


@router.get("/api/documents/{document_id}/content")
def get_document_content(
    document_id: str, service: DocumentService = Depends(get_document_service)
):
    return FileResponse(service.content_path(document_id), media_type="application/pdf")


@router.get("/api/documents/{document_id}/review/{page_number}")
def get_review_image(
    document_id: str,
    page_number: int,
    service: DocumentService = Depends(get_document_service),
):
    return FileResponse(
        service.review_image_path(document_id, page_number), media_type="image/png"
    )
