from typing import Annotated

from fastapi import APIRouter, Header, Request

from .youtube import (
    SourceIngestionView,
    YouTubeIngestionRequest,
    enqueue_youtube,
    get_ingestion,
    list_ingestions,
    request_cancel_ingestion,
)

api = APIRouter(prefix="/api/v1")
Key = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


@api.post("/sources/youtube", status_code=202, response_model=SourceIngestionView)
def queue_youtube_source(request: Request, body: YouTubeIngestionRequest, key: Key = None):
    with request.app.state.db.write.begin() as session:
        return enqueue_youtube(session, body, key, request.app.state.storage.settings)


@api.get("/source-ingestions", response_model=list[SourceIngestionView])
def ingestions(request: Request):
    return list_ingestions(request.app.state.db)


@api.get("/source-ingestions/{ingestion_id}", response_model=SourceIngestionView)
def ingestion(request: Request, ingestion_id: str):
    with request.app.state.db.read() as session:
        return get_ingestion(session, ingestion_id)


@api.post("/source-ingestions/{ingestion_id}/cancel", status_code=202, response_model=SourceIngestionView)
def cancel_ingestion(request: Request, ingestion_id: str):
    with request.app.state.db.write.begin() as session:
        return request_cancel_ingestion(session, ingestion_id)
