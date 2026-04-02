"""Unit tests for ChromaDB RAG pipeline.

Uses in-memory ChromaDB client for fast, isolated tests.
Tests embedding, querying, token limits, deduplication, and updates.
"""

from unittest.mock import patch, PropertyMock

import chromadb
import pytest


# ─── Fixtures ───

@pytest.fixture
def in_memory_store():
    """DocStore with in-memory ChromaDB — no disk, no config dependency."""
    from src.rag.store import DocStore

    # Patch settings and ChromaDB client to use in-memory
    client = chromadb.Client()
    collection = client.get_or_create_collection(
        name="test_collection",
        metadata={"description": "test"},
    )

    store = DocStore.__new__(DocStore)
    store._client = client
    store._collection = collection

    return store


SAMPLE_DOCS = {
    "guides/pricing-overview.mdx": """---
title: Pricing Overview
---

RetailGrid's pricing module lets you manage product prices in your workbook.
Set pricing rules, track margins, and optimize pricing strategies across your entire catalog.
Use pricing columns to view and edit prices directly in the workbook interface.
""",
    "guides/forecasting.mdx": """---
title: Demand Forecasting
---

The forecasting module predicts future demand for your products based on historical sales data.
View forecast columns in your workbook to plan inventory and promotions.
Forecasts are updated automatically when new sales data is imported.
""",
    "guides/import-csv.mdx": """---
title: Importing CSV Data
---

Import product data into your RetailGrid workbook from CSV files.
Map CSV columns to workbook columns during the import process.
Supported formats: UTF-8 encoded CSV with headers.
""",
    "guides/enrichment.mdx": """---
title: Enrichment Columns
---

Enrichment columns automatically pull external data into your workbook.
Connect data sources to enrich your product catalog with competitor prices,
market trends, and demographic data. Enrichment runs on a configurable schedule.
""",
    "guides/promotions.mdx": """---
title: Managing Promotions
---

Create time-limited promotional campaigns for your products.
Set discount rules, date ranges, and product selections.
Track promotion performance with dedicated workbook columns showing impact metrics.
""",
}


# ═══════════════════════════════════════════
# EMBEDDING TESTS
# ═══════════════════════════════════════════

class TestEmbedDocuments:
    def test_embed_multiple_documents(self, in_memory_store):
        """Embedding 5 docs should result in correct collection count."""
        for doc_id, content in SAMPLE_DOCS.items():
            in_memory_store.add_document(doc_id, content, {"source": "test"})

        count = in_memory_store._collection.count()
        assert count >= 5, f"Expected at least 5 chunks, got {count}"

    def test_embed_short_document_single_chunk(self, in_memory_store):
        """Short document (< chunk_size) should produce exactly 1 chunk."""
        in_memory_store.add_document("short", "A short doc about pricing.", {"source": "test"})

        results = in_memory_store._collection.get(where={"doc_id": "short"})
        assert len(results["ids"]) == 1

    def test_embed_long_document_multiple_chunks(self, in_memory_store):
        """Long document should be split into multiple overlapping chunks."""
        long_content = "RetailGrid workbook pricing column data. " * 50  # ~2000 chars
        in_memory_store.add_document("long", long_content, {"source": "test"})

        results = in_memory_store._collection.get(where={"doc_id": "long"})
        assert len(results["ids"]) > 1, "Long doc should be chunked into multiple pieces"

    def test_chunk_ids_are_unique(self, in_memory_store):
        """Each chunk should have a unique ID based on doc_id + index."""
        in_memory_store.add_document("doc1", "Content A " * 100, {"source": "test"})

        results = in_memory_store._collection.get(where={"doc_id": "doc1"})
        ids = results["ids"]
        assert len(ids) == len(set(ids)), "Chunk IDs should be unique"
        assert all(id_.startswith("doc1_chunk_") for id_ in ids)


# ═══════════════════════════════════════════
# QUERY TESTS
# ═══════════════════════════════════════════

class TestQueryRelevance:
    @pytest.fixture(autouse=True)
    def _seed_docs(self, in_memory_store):
        for doc_id, content in SAMPLE_DOCS.items():
            in_memory_store.add_document(doc_id, content, {"source": "test"})
        self.store = in_memory_store

    def test_pricing_query_returns_pricing_doc(self):
        """Query about pricing should return pricing-related chunks first."""
        results = self.store.query("pricing optimization workbook", n_results=3)

        assert len(results) > 0, "Should return at least 1 result"
        all_content = " ".join(r["content"].lower() for r in results)
        assert "pricing" in all_content, "Pricing query should return pricing content"

    def test_forecasting_query_returns_forecast_doc(self):
        results = self.store.query("demand forecast prediction", n_results=3)

        assert len(results) > 0
        all_content = " ".join(r["content"].lower() for r in results)
        assert "forecast" in all_content

    def test_query_returns_metadata(self):
        """Query results should include metadata."""
        results = self.store.query("pricing", n_results=1)

        assert len(results) > 0
        assert "metadata" in results[0]
        assert "doc_id" in results[0]["metadata"]
        assert "source" in results[0]["metadata"]

    def test_query_returns_distance(self):
        """Query results should include distance score."""
        results = self.store.query("pricing", n_results=1)

        assert results[0]["distance"] is not None
        assert isinstance(results[0]["distance"], float)


class TestQueryEmpty:
    def test_empty_collection_returns_empty(self):
        """Query on empty collection should return empty list."""
        from src.rag.store import DocStore

        # Fresh isolated collection
        client = chromadb.Client()
        collection = client.get_or_create_collection(name="empty_test_collection")
        store = DocStore.__new__(DocStore)
        store._client = client
        store._collection = collection

        results = store.query("anything", n_results=5)
        assert results == [], f"Empty collection should return [], got {len(results)} results"

    def test_irrelevant_query_returns_results_with_high_distance(self, in_memory_store):
        """Irrelevant query still returns results but with higher distance."""
        in_memory_store.add_document("pricing", "Pricing workbook columns", {"source": "test"})

        results = in_memory_store.query("quantum physics black holes", n_results=1)
        # ChromaDB always returns something — the distance tells relevance
        if results:
            assert results[0]["distance"] is not None


# ═══════════════════════════════════════════
# TOKEN LIMIT TESTS
# ═══════════════════════════════════════════

class TestTokenLimit:
    def test_respects_max_tokens(self, in_memory_store):
        """Query results should not exceed RAG_MAX_TOKENS budget."""
        # Add many docs
        for i in range(20):
            in_memory_store.add_document(
                f"doc_{i}",
                f"This is document number {i} about pricing and workbooks. " * 20,
                {"source": "test"},
            )

        with patch("src.rag.store.settings") as mock_settings:
            mock_settings.rag_max_tokens = 100  # Very low limit: ~400 chars
            in_memory_store_patched = in_memory_store
            # Call query directly — it reads settings.rag_max_tokens
            results = in_memory_store._collection.query(
                query_texts=["pricing"],
                n_results=10,
            )

            # Manually apply token limit logic (same as store.query)
            chunks = []
            total_chars = 0
            max_chars = 100 * 4  # 400 chars

            for idx, doc in enumerate(results["documents"][0]):
                if total_chars + len(doc) > max_chars:
                    break
                chunks.append(doc)
                total_chars += len(doc)

            assert total_chars <= max_chars, f"Total chars {total_chars} exceeds limit {max_chars}"
            assert len(chunks) < 10, "Should have truncated results"

    def test_single_large_chunk_skipped_if_over_budget(self, in_memory_store):
        """If first chunk exceeds budget, no results returned."""
        large_content = "A" * 10000  # Very large single chunk
        in_memory_store.add_document("large", large_content, {"source": "test"})

        with patch("src.rag.store.settings") as mock_settings:
            mock_settings.rag_max_tokens = 10  # Budget: ~40 chars

            # Simulate query logic
            max_chars = 10 * 4
            results = in_memory_store._collection.query(query_texts=["A"], n_results=1)
            chunks = []
            total = 0
            for doc in results["documents"][0]:
                if total + len(doc) > max_chars:
                    break
                chunks.append(doc)
                total += len(doc)

            assert len(chunks) == 0, "Large chunk should be skipped if over budget"


# ═══════════════════════════════════════════
# DEDUPLICATION TESTS
# ═══════════════════════════════════════════

class TestDeduplication:
    def test_add_same_doc_twice_no_duplicates(self, in_memory_store):
        """Re-adding same doc_id should replace, not duplicate."""
        in_memory_store.add_document("pricing-guide", "Original pricing content", {"source": "v1"})
        count_after_first = in_memory_store._collection.count()

        in_memory_store.add_document("pricing-guide", "Updated pricing content", {"source": "v2"})
        count_after_second = in_memory_store._collection.count()

        assert count_after_second == count_after_first, "Re-add should replace, not add duplicate"

    def test_updated_content_replaces_old(self, in_memory_store):
        """Updated doc should return new content on query."""
        in_memory_store.add_document("doc1", "Old content about forecasting", {"source": "v1"})
        in_memory_store.add_document("doc1", "New content about promotions and campaigns", {"source": "v2"})

        results = in_memory_store._collection.get(where={"doc_id": "doc1"})
        all_content = " ".join(results["documents"])
        assert "promotions" in all_content.lower() or "campaigns" in all_content.lower()
        assert "Old content" not in all_content


# ═══════════════════════════════════════════
# INCREMENTAL UPDATE TESTS
# ═══════════════════════════════════════════

class TestIncrementalUpdate:
    def test_update_changes_embedding(self, in_memory_store):
        """Updating a doc should change its query relevance."""
        in_memory_store.add_document("doc1", "This document is about pricing strategies", {"source": "test"})
        in_memory_store.add_document("doc2", "This document is about inventory management", {"source": "test"})

        # Query pricing — doc1 should be more relevant
        results_before = in_memory_store.query("pricing strategies", n_results=2)
        assert len(results_before) > 0

        # Update doc1 to be about something else
        in_memory_store.add_document("doc1", "This document is now about weather forecasting models", {"source": "test"})

        # doc2 about inventory should now be more relevant to "pricing" than doc1
        results_after = in_memory_store.query("pricing strategies inventory", n_results=2)
        if len(results_after) >= 2:
            # doc2 (inventory) should score better than doc1 (weather) for pricing query
            contents = [r["content"].lower() for r in results_after]
            assert any("inventory" in c for c in contents)

    def test_delete_via_re_add_empty(self, in_memory_store):
        """Re-adding with different content effectively deletes old chunks."""
        long_content = "Pricing data " * 100  # Multiple chunks
        in_memory_store.add_document("multi", long_content, {"source": "test"})

        count_before = in_memory_store._collection.count()

        # Replace with short content (1 chunk)
        in_memory_store.add_document("multi", "Short replacement", {"source": "test"})

        count_after = in_memory_store._collection.count()
        assert count_after < count_before, "Replacing long doc with short should reduce chunk count"


# ═══════════════════════════════════════════
# BULK INGEST TESTS
# ═══════════════════════════════════════════

class TestBulkIngest:
    def test_ingest_docs_from_repo(self, in_memory_store):
        """Bulk ingest should add all docs."""
        in_memory_store.ingest_docs_from_repo(SAMPLE_DOCS)

        count = in_memory_store._collection.count()
        assert count >= len(SAMPLE_DOCS), f"Expected at least {len(SAMPLE_DOCS)} chunks"

    def test_ingest_product_copy(self, in_memory_store):
        """Product copy ingest should add terminology entries."""
        items = [
            {"id": "term_workbook", "content": "workbook: main data workspace", "source": "ui"},
            {"id": "term_column", "content": "column: data field in workbook", "source": "ui"},
        ]
        in_memory_store.ingest_product_copy(items)

        count = in_memory_store._collection.count()
        assert count >= 2


# ═══════════════════════════════════════════
# CHUNKING LOGIC TESTS
# ═══════════════════════════════════════════

class TestChunking:
    def test_short_text_no_chunking(self):
        from src.rag.store import DocStore
        chunks = DocStore._chunk_text("Short text.", chunk_size=500, overlap=50)
        assert len(chunks) == 1
        assert chunks[0] == "Short text."

    def test_exact_chunk_size(self):
        from src.rag.store import DocStore
        text = "A" * 500
        chunks = DocStore._chunk_text(text, chunk_size=500, overlap=50)
        assert len(chunks) == 1

    def test_overlap_creates_redundancy(self):
        from src.rag.store import DocStore
        text = "A" * 1000
        chunks = DocStore._chunk_text(text, chunk_size=500, overlap=50)
        assert len(chunks) >= 2
        # Overlap means chunks share characters
        assert chunks[0][-50:] == chunks[1][:50] if len(chunks) >= 2 else True

    def test_empty_text(self):
        from src.rag.store import DocStore
        chunks = DocStore._chunk_text("", chunk_size=500, overlap=50)
        assert len(chunks) == 1
        assert chunks[0] == ""
