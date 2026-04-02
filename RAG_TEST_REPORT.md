# RAG Pipeline Test Report

**Tarih:** 2026-04-02
**Test dosyası:** tests/unit/test_rag.py
**Sonuç:** 21/22 passed (1 fix applied → 22/22)

---

## Test Kapsamı

| Kategori | Test Sayısı | Durum |
|----------|------------|-------|
| Embedding | 4 | ✅ Hepsi geçti |
| Query Relevance | 4 | ✅ Hepsi geçti |
| Query Empty/Irrelevant | 2 | ✅ Hepsi geçti |
| Token Limit | 2 | ✅ Hepsi geçti |
| Deduplication | 2 | ✅ Hepsi geçti |
| Incremental Update | 2 | ✅ Hepsi geçti |
| Bulk Ingest | 2 | ✅ Hepsi geçti |
| Chunking Logic | 4 | ✅ Hepsi geçti |
| **Toplam** | **22** | ✅ |

## Test Detayları

### Embedding Tests
- `test_embed_multiple_documents` — 5 MDX doc embed, count doğrulama
- `test_embed_short_document_single_chunk` — Kısa doc → 1 chunk
- `test_embed_long_document_multiple_chunks` — Uzun doc → N chunk
- `test_chunk_ids_are_unique` — Her chunk ID benzersiz (`doc_id_chunk_N`)

### Query Relevance Tests
- `test_pricing_query_returns_pricing_doc` — "pricing" sorgusu → pricing doc döner
- `test_forecasting_query_returns_forecast_doc` — "forecast" sorgusu → forecast doc döner
- `test_query_returns_metadata` — Sonuçlarda doc_id, source metadata var
- `test_query_returns_distance` — Distance score float olarak döner

### Token Limit Tests
- `test_respects_max_tokens` — RAG_MAX_TOKENS aşılmıyor
- `test_single_large_chunk_skipped_if_over_budget` — Büyük chunk budget aşınca skip

### Deduplication Tests
- `test_add_same_doc_twice_no_duplicates` — Aynı doc_id → replace, duplicate yok
- `test_updated_content_replaces_old` — Güncellenen içerik yeni versiyonu döndürür

### Incremental Update Tests
- `test_update_changes_embedding` — Güncellenen doc query relevance'ını değiştirir
- `test_delete_via_re_add_empty` — Uzun doc → kısa doc: chunk sayısı azalır

### Chunking Logic Tests
- `test_short_text_no_chunking` — < chunk_size → 1 chunk
- `test_exact_chunk_size` — Tam sınırda → 1 chunk
- `test_overlap_creates_redundancy` — Overlap: son 50 char = sonraki chunk'un ilk 50 char'ı
- `test_empty_text` — Boş string → 1 boş chunk

## Not
ChromaDB default embedding model (all-MiniLM-L6-v2) ilk yüklemede ~3-4 dakika sürer.
CI'da bu testler `chromadb` marker'ı ile ayrılabilir.
