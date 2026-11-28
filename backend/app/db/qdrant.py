import logging
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import settings

logger = logging.getLogger(__name__)

# Dimensi vektor BAAI/bge-m3 = 1024
EMBEDDING_DIMENSION = 1024


def get_qdrant_client() -> QdrantClient:
    return QdrantClient(url=settings.QDRANT_URL)


def ensure_qdrant_collection() -> None:
    client = get_qdrant_client()
    collections = [c.name for c in client.get_collections().collections]
    if settings.QDRANT_COLLECTION not in collections:
        client.create_collection(
            collection_name=settings.QDRANT_COLLECTION,
            vectors_config=qmodels.VectorParams(
                size=EMBEDDING_DIMENSION,
                distance=qmodels.Distance.COSINE,
            ),
        )
        # Payload index untuk filtering cepat per rapat & pembicara di Milestone 3
        client.create_payload_index(
            collection_name=settings.QDRANT_COLLECTION,
            field_name="meeting_id",
            field_schema=qmodels.PayloadSchemaType.KEYWORD,
        )
        client.create_payload_index(
            collection_name=settings.QDRANT_COLLECTION,
            field_name="speaker",
            field_schema=qmodels.PayloadSchemaType.KEYWORD,
        )
        logger.info("Qdrant collection '%s' berhasil dibuat.", settings.QDRANT_COLLECTION)