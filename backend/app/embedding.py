import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from qdrant_client import models

from app.config import DEFAULT_MODELS_DIR, DEFAULT_STORAGE_DIR
from app.vector_store import MATERIAL_COLLECTION, VectorStore

EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
EMBEDDING_DIMENSIONS = 512
REQUIRED_CHUNK_FIELDS = {
    "space_id",
    "document_id",
    "chunk_id",
    "page_start",
    "page_end",
    "text",
    "source_sha256",
    "parser_version",
}


class FastEmbedVectorService:
    def __init__(
        self, vector_store: VectorStore, models_dir: str | Path | None = None
    ) -> None:
        self.vector_store = vector_store
        self.models_dir = Path(
            models_dir or os.getenv("MODELS_DIR", str(DEFAULT_MODELS_DIR))
        ).resolve()
        self.model_name = EMBEDDING_MODEL
        self.dimensions = EMBEDDING_DIMENSIONS
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            from fastembed import TextEmbedding

            self.models_dir.mkdir(parents=True, exist_ok=True)
            self._model = TextEmbedding(
                model_name=self.model_name,
                cache_dir=str(self.models_dir),
                threads=1,
            )
        return self._model

    @staticmethod
    def _point_id(chunk_id: str) -> str:
        try:
            UUID(chunk_id)
            return chunk_id
        except ValueError:
            return str(uuid5(NAMESPACE_URL, chunk_id))

    def embed_query(self, text: str) -> list[float]:
        """把检索问题编码成向量：FastEmbed 的 `TextEmbedding.embed` 返回生成器，
        这里收成一条并校验维度，供 `llm/tools.py` 的检索工具复用。"""
        model = self._get_model()
        vectors = list(model.embed([text], batch_size=1))
        if not vectors:
            raise ValueError("Embedding model returned no vector")
        values = [float(value) for value in vectors[0]]
        if len(values) != self.dimensions:
            raise ValueError(
                f"Embedding dimension {len(values)} does not match {self.dimensions}"
            )
        return values

    def embed_and_upsert(
        self,
        document_id: str,
        space_id: str,
        source_sha256: str,
        chunks: Iterable[dict[str, Any]],
    ) -> int:
        chunk_list = list(chunks)
        if not chunk_list:
            return 0
        for chunk in chunk_list:
            missing = REQUIRED_CHUNK_FIELDS - chunk.keys()
            if missing:
                raise ValueError(f"Chunk is missing required fields: {sorted(missing)}")
            if (
                chunk["document_id"] != document_id
                or chunk["space_id"] != space_id
                or chunk["source_sha256"] != source_sha256
            ):
                raise ValueError("Chunk isolation fields do not match the ingestion request")
            if not str(chunk["text"]).strip():
                raise ValueError("Chunk text must not be blank")

        model = self._get_model()
        vectors = model.embed(
            [str(chunk["text"]) for chunk in chunk_list], batch_size=16
        )
        points = []
        vector_count = 0
        for chunk, vector in zip(chunk_list, vectors, strict=True):
            values = [float(value) for value in vector]
            if len(values) != self.dimensions:
                raise ValueError(
                    f"Embedding dimension {len(values)} does not match {self.dimensions}"
                )
            payload = dict(chunk)
            payload.update(
                {
                    "space_id": space_id,
                    "document_id": document_id,
                    "source_sha256": source_sha256,
                    "embedding_model": self.model_name,
                    "embedding_dimensions": self.dimensions,
                }
            )
            points.append(
                models.PointStruct(
                    id=self._point_id(str(chunk["chunk_id"])),
                    vector=values,
                    payload=payload,
                )
            )
            if len(points) == 16:
                self.vector_store.client.upsert(
                    collection_name=MATERIAL_COLLECTION, points=points, wait=True
                )
                vector_count += len(points)
                points = []
        if points:
            self.vector_store.client.upsert(
                collection_name=MATERIAL_COLLECTION, points=points, wait=True
            )
            vector_count += len(points)
        return vector_count


def embed_and_upsert(
    document_id: str,
    space_id: str,
    source_sha256: str,
    chunks: Iterable[dict[str, Any]],
    *,
    qdrant_path: str | Path = DEFAULT_STORAGE_DIR / "qdrant",
    models_dir: str | Path | None = None,
) -> int:
    vector_store = VectorStore(Path(qdrant_path), EMBEDDING_DIMENSIONS)
    try:
        service = FastEmbedVectorService(vector_store, models_dir)
        return service.embed_and_upsert(
            document_id, space_id, source_sha256, chunks
        )
    finally:
        vector_store.close()
