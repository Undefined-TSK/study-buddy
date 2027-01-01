from pathlib import Path

from qdrant_client import QdrantClient, models

MATERIAL_COLLECTION = "material_vectors"
SPACE_PROFILE_COLLECTION = "space_profile_vectors"
COLLECTIONS = (MATERIAL_COLLECTION, SPACE_PROFILE_COLLECTION)


class VectorStore:
    def __init__(self, path: Path, dimensions: int) -> None:
        path.mkdir(parents=True, exist_ok=True)
        self.client = QdrantClient(path=str(path))
        try:
            self._initialize(dimensions)
        except Exception:
            self.client.close()
            raise

    def _initialize(self, dimensions: int) -> None:
        existing = {
            collection.name for collection in self.client.get_collections().collections
        }
        for name in COLLECTIONS:
            if name in existing:
                self._ensure_dimensions(name, dimensions)
            else:
                self._create_collection(name, dimensions)

        self.client.create_payload_index(
            collection_name=MATERIAL_COLLECTION,
            field_name="space_id",
            field_schema=models.PayloadSchemaType.KEYWORD,
            wait=True,
        )
        self.client.create_payload_index(
            collection_name=MATERIAL_COLLECTION,
            field_name="document_id",
            field_schema=models.PayloadSchemaType.KEYWORD,
            wait=True,
        )

    def _create_collection(self, name: str, dimensions: int) -> None:
        self.client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(
                size=dimensions, distance=models.Distance.COSINE
            ),
        )

    def _ensure_dimensions(self, name: str, dimensions: int) -> None:
        info = self.client.get_collection(collection_name=name)
        vectors = info.config.params.vectors
        if not isinstance(vectors, models.VectorParams):
            raise ValueError(
                f"Collection {name!r} does not use the expected unnamed vector configuration"
            )
        if vectors.size == dimensions:
            return

        point_count = self.client.count(collection_name=name, exact=True).count
        if point_count:
            raise ValueError(
                f"Collection {name!r} contains {point_count} points with vector "
                f"dimension {vectors.size}, expected {dimensions}; refusing to "
                "delete or rebuild a non-empty collection"
            )
        self.client.delete_collection(collection_name=name)
        self._create_collection(name, dimensions)

    def delete_space_points(self, space_id: str) -> None:
        points_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="space_id", match=models.MatchValue(value=space_id)
                )
            ]
        )
        for collection_name in COLLECTIONS:
            self.client.delete(
                collection_name=collection_name,
                points_selector=points_filter,
                wait=True,
            )

    def delete_document_points(self, space_id: str, document_id: str) -> None:
        self.client.delete(
            collection_name=MATERIAL_COLLECTION,
            points_selector=models.Filter(
                must=[
                    models.FieldCondition(
                        key="space_id", match=models.MatchValue(value=space_id)
                    ),
                    models.FieldCondition(
                        key="document_id", match=models.MatchValue(value=document_id)
                    ),
                ]
            ),
            wait=True,
        )

    def close(self) -> None:
        self.client.close()
