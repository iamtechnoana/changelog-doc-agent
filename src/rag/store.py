"""ChromaDB RAG store — embeds existing docs and product copy for retrieval.

Used to inject relevant context into doc generation prompts so Claude
maintains consistent tone, terminology, and doesn't hallucinate terms.
"""

import chromadb
from chromadb.config import Settings as ChromaSettings

from src.config import settings


class DocStore:
    """Vector store for documentation and product copy."""

    def __init__(self):
        self._client = chromadb.Client(
            ChromaSettings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=settings.chroma_persist_dir,
                anonymized_telemetry=False,
            )
        )
        self._collection = self._client.get_or_create_collection(
            name=settings.chroma_collection_name,
            metadata={"description": "Product docs and copy"},
        )

    def add_document(self, doc_id: str, content: str, metadata: dict | None = None):
        """Add or update a document in the vector store."""
        chunks = self._chunk_text(content)
        ids = [f"{doc_id}_chunk_{i}" for i in range(len(chunks))]

        # Remove existing chunks for this doc
        try:
            existing = self._collection.get(where={"doc_id": doc_id})
            if existing["ids"]:
                self._collection.delete(ids=existing["ids"])
        except Exception:
            pass

        self._collection.add(
            documents=chunks,
            ids=ids,
            metadatas=[{**(metadata or {}), "doc_id": doc_id, "chunk_idx": i} for i in range(len(chunks))],
        )

    def query(self, query_text: str, n_results: int = 5) -> list[dict]:
        """Retrieve relevant document chunks for a query.

        Returns chunks with content and metadata, respecting RAG_MAX_TOKENS budget.
        """
        results = self._collection.query(
            query_texts=[query_text],
            n_results=n_results,
        )

        chunks = []
        total_chars = 0
        max_chars = settings.rag_max_tokens * 4  # rough token-to-char estimate

        for i, doc in enumerate(results["documents"][0]):
            if total_chars + len(doc) > max_chars:
                break
            chunks.append({
                "content": doc,
                "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                "distance": results["distances"][0][i] if results["distances"] else None,
            })
            total_chars += len(doc)

        return chunks

    def ingest_docs_from_repo(self, docs: dict[str, str]):
        """Bulk ingest MDX docs from the Mintlify repo.

        Args:
            docs: {file_path: mdx_content} dict from MintlifyClient.get_all_docs()
        """
        for path, content in docs.items():
            self.add_document(
                doc_id=path,
                content=content,
                metadata={"source": "mintlify_repo", "path": path},
            )

    def ingest_product_copy(self, copy_items: list[dict]):
        """Ingest product copy (UI strings, marketing text) for terminology RAG.

        Args:
            copy_items: [{id, content, source}] — e.g. UI tooltips, marketing pages
        """
        for item in copy_items:
            self.add_document(
                doc_id=item["id"],
                content=item["content"],
                metadata={"source": item.get("source", "product_copy")},
            )

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
        """Split text into overlapping chunks for embedding."""
        if len(text) <= chunk_size:
            return [text]

        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            chunks.append(chunk)
            start = end - overlap

        return chunks
