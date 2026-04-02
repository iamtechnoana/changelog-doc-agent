# RetailGrid Doc Agent — System Architecture

## High-Level Architecture

```
+------------------+     +------------------+     +------------------+
|     LINEAR       |     |      GITHUB      |     |    MINTLIFY      |
|  (Issue Tracker) |     |   (Codebase)     |     |   (Docs Host)    |
+--------+---------+     +--------+---------+     +--------+---------+
         |                        |                        ^
    webhook                  webhook                  Git PR (output)
         |                        |                        |
         v                        v                        |
+--------+------------------------+---------+              |
|              n8n (Event Router)           |              |
|  - Webhook alır, filtreler               |              |
|  - Cron scheduling (Doc QA daily 02:00)  |              |
|  - Python API'ye HTTP forward            |              |
+--------------------+---------------------+              |
                     |                                     |
                HTTP POST                                  |
                     |                                     |
                     v                                     |
+--------------------+---------------------+               |
|         PYTHON FASTAPI (Intelligence)    |               |
|                                          |               |
|  +-------------+  +------------------+  |               |
|  | Webhook     |  | Celery Workers   |  |               |
|  | Handlers    |  | (async pipeline) |  |               |
|  +------+------+  +--------+---------+  |               |
|         |                  |             |               |
|         v                  v             |               |
|  +------+------------------+----------+  |               |
|  |        Pipeline Layer              |  |               |
|  |  doc-generate | doc-qa | changelog |  |               |
|  +------+------------------+----------+  |               |
|         |                  |             |               |
|         v                  v             |               |
|  +------+------+  +-------+----------+  |               |
|  | Claude API  |  | RAG (ChromaDB)   |  |               |
|  | Agent SDK   |  | Mevcut docs +    |  |               |
|  | Sonnet/Haiku|  | ürün copy embed  |  |               |
|  +------+------+  +------------------+  |               |
|         |                                |               |
|         v                                |               |
|  +------+------+                         |               |
|  | Validators  | Pydantic schema check   |               |
|  | Halluc.Guard| Source cross-check      |               |
|  +------+------+                         |               |
|         |                                |               |
|         v                                |               |
|  +------+------+                         |               |
|  | Approval    | DB'ye PENDING_REVIEW    |               |
|  | Manager     | olarak kaydet          |               |
|  +------+------+                         |               |
|         |                                |               |
+---------+--------------------------------+               |
          |                                                |
          v                                                |
+---------+--------------------+                           |
|  STREAMLIT DASHBOARD         |                           |
|  (Human-in-the-Loop)        |                           |
|                              |                           |
|  Pending Reviews | Diff View |                           |
|  Approve | Edit | Reject     |                           |
|  Failed Jobs | Stats         |                           |
+---------+--------------------+                           |
          |                                                |
     Approve                                               |
          |                                                |
          v                                                |
+---------+--------------------+                           |
|  GIT PUBLISHER               +---------------------------+
|  GitPython: branch → commit  |
|  → push → PR → auto-merge   |
+------------------------------+
```

## Agent / Pipeline Breakdown

### 1. Linear Ingestion (src/pipelines/doc_generate.py)
- **Trigger:** n8n forward (Linear webhook: issue completed with `doc-required` label)
- **Input:** Linear issue data (title, description, labels, comments)
- **Processing:** Claude Sonnet → structured feature summary
- **Output:** Pydantic FeatureSummary model
- **API Client:** src/integrations/linear/ (httpx + Linear GraphQL)

### 2. Code Change Analysis (src/pipelines/doc_generate.py)
- **Trigger:** n8n forward (GitHub webhook: PR merged to main)
- **Input:** PR diff, commit messages, changed files
- **Processing:** Claude Sonnet → technical change summary + affected areas
- **Output:** Pydantic CodeChangeSummary model
- **API Client:** src/integrations/github/ (httpx + PyGithub)

### 3. Doc Generator (src/pipelines/doc_generate.py — core)
- **Trigger:** Celery task (Linear ingestion veya code analysis sonrası)
- **Input:** FeatureSummary + CodeChangeSummary + RAG context (mevcut docs)
- **Processing:** Claude Sonnet → Mintlify MDX draft
- **Output:** Pydantic DocDraft model (MDX content + metadata)
- **RAG:** ChromaDB'den ilgili mevcut doc'ları çek (tone/terminology tutarlılığı)
- **Validation:** Pydantic schema + hallucination guard (source cross-check)
- **Result:** DB'ye PENDING_REVIEW olarak kaydet

### 4. Doc QA (src/pipelines/doc_qa.py)
- **Trigger:** n8n cron (günlük 02:00 UTC)
- **Input:** Mevcut Mintlify docs + app.retailgrid.io live UI
- **Processing:**
  - Playwright ile app UI screenshot'ları al
  - Claude Haiku ile doc vs UI karşılaştır
  - Terminoloji tutarlılık kontrolü
- **Output:** Pydantic InconsistencyReport model
- **Result:** Tutarsızlık varsa → DB'ye PENDING_REVIEW

### 5. Changelog Generator (src/pipelines/changelog.py)
- **Trigger:** n8n forward (Linear webhook: cycle completed)
- **Input:** Completed issues in cycle + ilgili code changes
- **Processing:** Claude Sonnet → user-friendly changelog (teknik → retail dili)
- **Output:** Pydantic ChangelogEntry model (MDX)
- **Result:** DB'ye PENDING_REVIEW

### 6. Structure Analyzer (src/pipelines/structure_analyze.py)
- **Trigger:** Manuel (API endpoint) veya n8n schedule (haftalık)
- **Input:** Mevcut mint.json + tüm MDX dosyaları
- **Processing:** Claude Sonnet → navigation/hierarchy iyileştirme önerileri
- **Output:** Pydantic StructureReport model
- **Result:** Rapor olarak dashboard'da gösterilir

### 7. Git Publisher (src/approval/publisher.py)
- **Trigger:** Dashboard'dan approve edildiğinde
- **Input:** Onaylanan DocDraft / ChangelogEntry
- **Processing:** GitPython ile Mintlify doc repo'ya PR aç
- **Output:** GitHub PR URL
- **Auto-merge:** Approve edilen PR'lar auto-merge (GitHub Actions)

## Data Flow

### Event-Driven Pipeline (New Feature)
```
Linear Issue Completed (doc-required label)
  → n8n webhook handler → filter (label check)
  → HTTP POST → FastAPI /api/webhook/linear
  → Signature validation
  → Celery task: doc_generate
    → Linear API: issue details + comments çek
    → GitHub API: ilgili PR'ların diff'lerini çek
    → ChromaDB: mevcut ilgili doc'ları RAG ile getir
    → Claude Sonnet: MDX draft üret (structured output)
    → Pydantic validation + hallucination guard
    → DB'ye PENDING_REVIEW kaydet
  → Slack #doc-reviews: "Yeni doc review bekliyor"
  → Streamlit dashboard'da görünür
  → Human approves
  → GitPython: Mintlify repo'ya PR aç
  → Auto-merge → Mintlify deploy
```

### Scheduled Pipeline (QA Sweep)
```
n8n Cron (daily 02:00 UTC)
  → HTTP POST → FastAPI /api/trigger/doc-qa
  → Celery task: doc_qa
    → GitPython: mevcut doc'ları çek
    → Playwright: app.retailgrid.io screenshot'ları al
    → Claude Haiku: doc vs UI karşılaştır
    → Tutarsızlıkları tespit et
    → Pydantic InconsistencyReport
    → DB'ye PENDING_REVIEW
  → Dashboard'da tutarsızlık raporu görünür
  → Human reviews → approve → fix PR açılır
```

### Changelog Pipeline
```
Linear Cycle Closes
  → n8n webhook → filter (cycle complete event)
  → HTTP POST → FastAPI /api/webhook/linear-cycle
  → Celery task: changelog_generate
    → Linear API: cycle'daki completed issue'ları çek
    → GitHub API: ilgili release/tag bilgisi
    → Claude Sonnet: user-friendly changelog üret
    → Pydantic ChangelogEntry
    → DB'ye PENDING_REVIEW
  → Dashboard'da changelog draft görünür
  → Human approves → PR açılır → merge → Mintlify deploy
```

## Tech Stack

| Component | Technology | Neden |
|-----------|-----------|-------|
| **LLM** | Claude Sonnet 4.6 (primary) / Haiku 4.5 (QA) | Structured output, uzun context |
| **Agent Framework** | Python + Claude Agent SDK | Native agent tooling, Python ekosistemi |
| **API Framework** | FastAPI | Async, Pydantic entegre, hızlı |
| **Task Queue** | Celery + Redis | Retry, dead letter, scheduling |
| **Orchestration** | n8n | Görsel workflow, webhook routing, cron |
| **RAG** | ChromaDB + sentence-transformers | Lightweight, embedded, SQLite-backed |
| **UI Comparison** | Playwright (headless) | Screenshot diff, UI crawling |
| **Approval UI** | Streamlit (MVP) → Next.js (scale) | Hızlı MVP, Python ekosisteminde kalır |
| **Database** | SQLite (default) → PostgreSQL (scale) | SQLAlchemy DB-agnostic |
| **Git Operations** | GitPython | PR oluşturma, branch yönetimi |
| **Logging** | structlog | Structured JSON logs, cost tracking |
| **Type Safety** | Pydantic v2 + mypy | Schema validation, type checking |
| **Hosting** | Docker Compose | API + Worker + Dashboard + Redis + n8n |

## Integration Details

### Linear API
- GraphQL API: issue, cycle, label, comment queries
- Webhooks (n8n üzerinden): issue update, cycle complete
- Scopes: read issues, read cycles, read labels
- Signature: HMAC-SHA256 (`x-linear-signature`)

### GitHub API
- REST API: file content, compare (diff), PR create
- Webhooks (n8n üzerinden): PR merge, release
- Auth: GitHub App (installation token) veya PAT
- Signature: HMAC-SHA256 (`x-hub-signature-256`)

### Mintlify
- Docs-as-code: MDX files in GitHub repo
- mint.json: navigation structure
- Değişiklikler Git PR ile → merge → Mintlify auto-deploy
- Mintlify GitHub App kurulu olmalı

### n8n
- Webhook node'ları: Linear + GitHub event'leri alır
- HTTP Request node: Python FastAPI endpoint'lerine forward
- Schedule Trigger node: Doc QA (daily), Structure Analysis (weekly)
- Workflow JSON'ları `n8n/` altında versiyon kontrollü

## Approval Workflow

```
Pipeline Draft Üretir
  |
  v
[PENDING_REVIEW] — DB'de kayıt, Dashboard'da görünür
  |
  +-- "Approve" → [APPROVED] → Git Publisher → Mintlify PR → Auto-merge
  |
  +-- "Edit" → [EDITING] → Dashboard'da inline edit → [APPROVED] → Publish
  |
  +-- "Reject" → [REJECTED] → Log reason → Pipeline feedback
```

## Monitoring & Observability

- **structlog:** JSON formatted logs, her pipeline çalışmasında:
  - Task ID, pipeline adı, duration
  - Claude API: model, input/output tokens, maliyet ($)
  - Sonuç: success / validation_error / api_error / timeout
- **Dashboard Stats:** üretilen doc sayısı, approve/reject oranı, ortalama review süresi
- **Slack Alerts:** pipeline failure, queue backlog, elevated error rate
- **Cost Tracking:** günlük/haftalık Claude API maliyet raporu
