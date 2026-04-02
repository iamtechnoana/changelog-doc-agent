# Pipeline Data Flow Audit

**Tarih:** 2026-04-02
**Kapsam:** 5 pipeline uçtan uca veri akışı + approval flow

---

## Kritik Bulgular Özeti

| # | Sorun | Severity | Pipeline | Durum |
|---|-------|----------|----------|-------|
| #1 | target_path veri kaybı — Claude'un önerisi DB'ye kaydedilmiyor | 🔴 KRİTİK | doc-generate → approval | DÜZELTİLDİ |
| #5 | Admin API approve edince publish tetiklenmiyor | 🔴 KRİTİK | approval | DÜZELTİLDİ |
| #6 | Dashboard'da target_path hardcode | 🔴 KRİTİK | approval | DÜZELTİLDİ |
| #7 | Publish fail olunca status APPROVED kalıyor | 🟡 YÜKSEK | approval | DÜZELTİLDİ |
| #8 | Edit-then-approve publish tetiklemiyor | 🟡 YÜKSEK | dashboard | DÜZELTİLDİ |
| #4 | changelog + structure_analyze'da eksik error kategorileri | 🟡 ORTA | changelog, structure | DÜZELTİLDİ |

---

## Pipeline Akış Tabloları

### PIPELINE 1: doc-generate

| Adım | Dosya:Fonksiyon | Status | Not |
|------|----------------|--------|-----|
| Webhook alımı | webhooks/handlers.py:handle_linear_webhook | ✅ | Signature + label + state filtresi |
| Celery dispatch | handlers.py:55 | ✅ | .delay(issue_id, issue_data) |
| Linear issue fetch | doc_generate.py:_fetch_linear_issue | ✅ | httpx error kategorileri (404→Permanent, 429→Retryable) |
| Empty description check | doc_generate.py:75-76 | ✅ | PermanentError |
| Feature summary extraction | doc_generate.py:79-89 | ✅ | Claude + FeatureSummary schema |
| RAG context | doc_generate.py:_get_rag_context | ✅ | Graceful degrade — hata olursa boş string |
| MDX generation | doc_generate.py:102-108 | ✅ | Claude + DocDraft schema |
| Hallucination guard | doc_generate.py:111-121 | ✅ | Source cross-check |
| DB kayıt | doc_generate.py:131-143 | ✅ | PENDING_REVIEW + target_path kaydı |

### PIPELINE 2: doc-qa

| Adım | Dosya:Fonksiyon | Status | Not |
|------|----------------|--------|-----|
| Cron trigger | handlers.py:trigger_doc_qa | ✅ | Internal API key |
| Fetch docs | doc_qa.py:61-68 | ✅ | MintlifyClient.get_all_docs() |
| UI capture | doc_qa.py:_capture_ui_screenshots | ✅ | Playwright graceful degrade |
| Per-doc comparison | doc_qa.py:81-106 | ✅ | Claude Haiku, skip broken docs |
| >20 inconsistency batch | doc_qa.py:109-122 | ✅ | Top 10 + alert |
| DB kayıt | doc_qa.py:135-144 | ✅ | 0 bulgu → auto-approve, >0 → PENDING_REVIEW |

### PIPELINE 3: changelog

| Adım | Dosya:Fonksiyon | Status | Not |
|------|----------------|--------|-----|
| Cycle webhook | handlers.py:handle_linear_cycle_webhook | ✅ | Signature + completedAt filtresi |
| Fetch issues | changelog.py:64-66 | ✅ | Linear API error kategorileri |
| Empty cycle check | changelog.py:80-81 | ✅ | PermanentError |
| Missing descriptions | changelog.py:84-89 | ✅ | Log + reviewer note |
| Changelog generation | changelog.py:110-116 | ✅ | Claude + ChangelogEntry schema |
| DB kayıt | changelog.py:124-129 | ✅ | PENDING_REVIEW |

### PIPELINE 4: structure-analyze

| Adım | Dosya:Fonksiyon | Status | Not |
|------|----------------|--------|-----|
| Weekly trigger | handlers.py:trigger_structure_analysis | ✅ | Internal API key |
| mint.json fetch | structure_analyze.py:60-62 | ✅ | Missing → PermanentError |
| MDX file listing | structure_analyze.py:65-68 | ✅ | Fail → RetryableError |
| Structure analysis | structure_analyze.py:111-115 | ✅ | Claude + StructureReport |
| DB kayıt | structure_analyze.py:122-125 | ✅ | PENDING_REVIEW |

### PIPELINE 5: approval → publish

| Adım | Dosya:Fonksiyon | Status | Not |
|------|----------------|--------|-----|
| Admin API approve | admin.py:approve_job | ✅ | Status → APPROVED + publish task dispatch |
| Dashboard approve | dashboard/app.py:approve button | ✅ | Status → APPROVED + publish inline |
| Branch oluştur | publisher.py:40-50 | ✅ | Collision → suffix ekleme |
| MDX commit | publisher.py:54-69 | ✅ | 409 → PermanentError |
| PR oluştur | publisher.py:74-84 | ✅ | 401/403 → CriticalError |
| Status güncelle | admin.py / app.py | ✅ | PUBLISHED veya rollback |
