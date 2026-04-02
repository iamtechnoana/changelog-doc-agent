# Configuration Cross-Check Report

**Tarih:** 2026-04-02
**Kapsam:** .env.example ↔ config.py ↔ Celery ↔ Alembic ↔ n8n ↔ Docker

---

## Bulunan Tutarsızlıklar (5) — Hepsi Düzeltildi

| # | Kaynak A | Kaynak B | Değer A | Değer B | Sorun | Durum |
|---|----------|----------|---------|---------|-------|-------|
| 1 | .env.example:24 | config.py:26 | `claude-sonnet-4-20250514` | `claude-sonnet-4-6-20250514` | Model version yanlış | ✅ DÜZELTİLDİ |
| 2 | config.py:46 | .env.example | `rag_max_tokens=2000` | *(eksik)* | RAG_MAX_TOKENS .env'de yok | ✅ DÜZELTİLDİ |
| 3 | .env.example:45 | config.py | `MINTLIFY_DOCS_PATH` | *(yok)* | Kodda hiç okunmuyor | ✅ KALDIRILDI |
| 4 | handlers.py:123 | n8n/ | `/api/trigger/structure-analysis` | *(workflow yok)* | Endpoint var, n8n yok | ✅ WORKFLOW EKLENDİ |
| 5 | docker-compose.yml:50 | .env.example | `N8N_PASSWORD` | *(eksik)* | .env'de yok | ✅ DÜZELTİLDİ |

---

## Detaylı Kontrol Sonuçları

### 1. ENV Variables (.env.example ↔ config.py ↔ src/)

| Değişken | .env.example | config.py | Kodda Kullanım | Durum |
|----------|-------------|-----------|----------------|-------|
| APP_NAME | ✅ | ✅ | main.py | ✅ |
| APP_ENV | ✅ | ✅ | config.py:debug property | ✅ |
| APP_PORT | ✅ | ✅ | config.py | ✅ |
| APP_LOG_LEVEL | ✅ | ✅ | main.py:setup_logging | ✅ |
| APP_SECRET_KEY | ✅ | ✅ | config.py | ✅ |
| INTERNAL_API_KEY | ✅ | ✅ | webhooks/security.py | ✅ |
| DATABASE_URL | ✅ | ✅ | db/database.py, alembic/env.py | ✅ |
| REDIS_URL | ✅ | ✅ | celery_app.py (via property) | ✅ |
| ANTHROPIC_API_KEY | ✅ | ✅ | agents/base.py | ✅ |
| ANTHROPIC_MODEL_PRIMARY | ✅ | ✅ | agents/base.py | ✅ |
| ANTHROPIC_MODEL_QA | ✅ | ✅ | pipelines/doc_qa.py | ✅ |
| ANTHROPIC_MAX_TOKENS | ✅ | ✅ | config.py | ✅ |
| LINEAR_API_KEY | ✅ | ✅ | integrations/linear/client.py | ✅ |
| LINEAR_WEBHOOK_SECRET | ✅ | ✅ | webhooks/security.py | ✅ |
| LINEAR_DOC_LABEL | ✅ | ✅ | webhooks/handlers.py | ✅ |
| GITHUB_APP_ID | ✅ | ✅ | config.py | ✅ |
| GITHUB_APP_PRIVATE_KEY_PATH | ✅ | ✅ | config.py | ✅ |
| GITHUB_TOKEN | ✅ | ✅ | integrations/github/client.py | ✅ |
| GITHUB_WEBHOOK_SECRET | ✅ | ✅ | webhooks/security.py | ✅ |
| GITHUB_DOCS_REPO | ✅ | ✅ | integrations/github/client.py | ✅ |
| GITHUB_DOCS_REPO_BRANCH | ✅ | ✅ | integrations/github/client.py | ✅ |
| CHROMA_PERSIST_DIR | ✅ | ✅ | rag/store.py | ✅ |
| CHROMA_COLLECTION_NAME | ✅ | ✅ | rag/store.py | ✅ |
| RAG_MAX_TOKENS | ✅ | ✅ | rag/store.py | ✅ |
| DASHBOARD_PORT | ✅ | ✅ | config.py | ✅ |
| DASHBOARD_AUTH_PASSWORD | ✅ | ✅ | dashboard/app.py | ✅ |
| SLACK_WEBHOOK_URL | ✅ | ✅ | alerts.py | ✅ |
| SLACK_CHANNEL_ALERTS | ✅ | ✅ | alerts.py | ✅ |
| SLACK_CHANNEL_REVIEWS | ✅ | ✅ | config.py | ✅ |
| N8N_BASE_URL | ✅ | ✅ | config.py | ✅ |
| N8N_PASSWORD | ✅ | N/A | docker-compose.yml | ✅ |
| RETAILGRID_APP_URL | ✅ | ✅ | pipelines/doc_qa.py | ✅ |
| PLAYWRIGHT_HEADLESS | ✅ | ✅ | pipelines/doc_qa.py | ✅ |
| COST_TRACKING_ENABLED | ✅ | ✅ | config.py | ✅ |

### 2. Celery Konfigürasyonu

| Parametre | Değer | Kaynak | Durum |
|-----------|-------|--------|-------|
| broker_url | `settings.redis_url` | config.py:celery_broker_url property | ✅ |
| result_backend | `redis_url` /0→/1 | config.py:celery_result_backend property | ✅ |
| task_serializer | `json` | celery_app.py:12 | ✅ Güvenli |
| accept_content | `["json"]` | celery_app.py:13 | ✅ pickle reddediliyor |
| task_routes | 3 queue | doc-generate, doc-qa, changelog | ✅ |
| worker_prefetch_multiplier | 1 | celery_app.py:19 | ✅ |

### 3. Alembic Konfigürasyonu

| Kontrol | Durum |
|---------|-------|
| alembic.ini sqlalchemy.url = boş (kasıtlı) | ✅ |
| alembic/env.py settings.database_url kullanır | ✅ |
| Aynı DATABASE_URL .env → config.py → alembic | ✅ |
| 3 migration dosyası mevcut | ✅ |

### 4. n8n Workflow ↔ FastAPI Endpoint Eşleşmesi

| n8n Workflow | URL | FastAPI Endpoint | Durum |
|--------------|-----|-----------------|-------|
| linear-doc-generate.json | `http://api:8000/api/webhook/linear` | handlers.py:28 | ✅ |
| github-pr-merged.json | `http://api:8000/api/webhook/github` | handlers.py:90 | ✅ |
| cycle-changelog.json | `http://api:8000/api/webhook/linear-cycle` | handlers.py:65 | ✅ |
| daily-doc-qa.json | `http://api:8000/api/trigger/doc-qa` | handlers.py:113 | ✅ |
| weekly-structure-analysis.json | `http://api:8000/api/trigger/structure-analysis` | handlers.py:123 | ✅ |

### 5. Docker Port/Volume Tutarlılığı

| Servis | docker-compose Port | Varsayılan | Durum |
|--------|-------------------|------------|-------|
| api | 8000:8000 | APP_PORT=8000 | ✅ |
| dashboard | 8501:8501 | DASHBOARD_PORT=8501 | ✅ |
| redis | 6379:6379 | REDIS_URL port | ✅ |
| n8n | 5678:5678 | N8N_BASE_URL port | ✅ |

| Volume | docker-compose | config.py Default | Durum |
|--------|---------------|-------------------|-------|
| data/ | `./data:/app/data` | `sqlite:///./data/docagent.db` | ✅ |
| chromadb | `./data:/app/data` | `./data/chromadb` | ✅ |
| redis | `redis-data:/data` | N/A | ✅ |
| n8n | `n8n-data:/home/node/.n8n` | N/A | ✅ |

---

## Sonuç

Tüm konfigürasyon noktaları tutarlı. 5 tutarsızlık bulundu ve düzeltildi.
