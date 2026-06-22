import uuid
from typing import Optional
from utils.config import AppConfig
from utils.logger import setup_logger

logger = setup_logger(__name__)


class ChromaDBManager:
    """Lightweight wrapper around ChromaDB for long-term knowledge base retrieval."""

    def __init__(self, collection_name: str = "autoresearch_knowledge"):
        self.collection_name = collection_name
        self._client = None
        self._collection = None
        self._embedding_fn = None
        self._available = False
        self._init_chroma()

    def _init_chroma(self):
        try:
            import chromadb
            from chromadb.config import Settings

            self._client = chromadb.Client(Settings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=AppConfig.CHROMA_PERSIST_DIR,
                anonymized_telemetry=False,
            ))
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            self._available = True
            logger.info(f"ChromaDB initialized: collection='{self.collection_name}'")
        except Exception as e:
            logger.warning(f"ChromaDB unavailable: {e}. Falling back to in-memory search.")
            self._fallback_store: list[dict] = []

    @property
    def available(self) -> bool:
        return self._available

    def _get_embedding(self, text: str) -> list[float]:
        if self._embedding_fn is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._embedding_fn = SentenceTransformer("all-MiniLM-L6-v2")
            except Exception:
                logger.warning("Could not load embedding model. Using dummy embeddings.")
                import hashlib
                def dummy(text: str) -> list[float]:
                    h = hashlib.sha256(text.encode()).digest()
                    return [float(b) / 255.0 for b in h[:384]]
                self._embedding_fn = dummy
        return self._embedding_fn(text).tolist()

    def add(self, doc_id: str, text: str, metadata: Optional[dict] = None) -> str:
        if not doc_id:
            doc_id = str(uuid.uuid4())

        if self._available:
            try:
                embedding = self._get_embedding(text)
                self._collection.add(
                    ids=[doc_id],
                    embeddings=[embedding],
                    documents=[text],
                    metadatas=[metadata or {}],
                )
                logger.debug(f"Added document {doc_id} to ChromaDB")
                return doc_id
            except Exception as e:
                logger.error(f"ChromaDB add failed: {e}")

        self._fallback_store.append({"id": doc_id, "text": text, "metadata": metadata or {}})
        return doc_id

    def query(self, query_text: str, top_k: int = 5) -> list[dict]:
        if self._available:
            try:
                embedding = self._get_embedding(query_text)
                results = self._collection.query(
                    query_embeddings=[embedding],
                    n_results=top_k,
                )
                docs = []
                if results and results["ids"] and results["ids"][0]:
                    for i, doc_id in enumerate(results["ids"][0]):
                        docs.append({
                            "id": doc_id,
                            "text": results["documents"][0][i] if results["documents"] else "",
                            "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                            "score": results["distances"][0][i] if results["distances"] else 0.0,
                        })
                return docs
            except Exception as e:
                logger.error(f"ChromaDB query failed: {e}")

        return self._fallback_search(query_text, top_k)

    def _fallback_search(self, query_text: str, top_k: int) -> list[dict]:
        if not self._fallback_store:
            return []

        query_words = set(query_text.lower().split())
        scored = []
        for doc in self._fallback_store:
            text_words = set(doc["text"].lower().split())
            overlap = len(query_words & text_words)
            if overlap > 0:
                scored.append({
                    "id": doc["id"],
                    "text": doc["text"],
                    "metadata": doc["metadata"],
                    "score": overlap / max(len(query_words), 1),
                })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def clear(self):
        if self._available:
            try:
                self._client.delete_collection(self.collection_name)
                self._collection = self._client.get_or_create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception as e:
                logger.error(f"ChromaDB clear failed: {e}")
        self._fallback_store.clear()

    def count(self) -> int:
        if self._available:
            try:
                return self._collection.count()
            except Exception:
                pass
        return len(self._fallback_store)
