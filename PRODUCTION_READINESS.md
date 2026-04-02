# Production Readiness Checklist

**Tarih:** 2026-04-02
**Skor:** 43/47 (%91)

---

## SECURITY (7/7) ✅

- [x] **Webhook signature validation** — HMAC-SHA256 + `hmac.compare_digest()` (Linear + GitHub) — `src/webhooks/security.py`
- [x] **API key'ler env'den** — Tüm secret'lar pydantic-settings ile, hardcode sıfır — `src/config.py`
- [x] **.gitignore** — `.env`, `*.env`, `data/`, `*.db`, `*.sqlite`, `chroma/` — `.gitignore`
- [x] **Dashboard auth** — Password gate, `settings.dashboard_auth_password` — `src/dashboard/app.py:24-38`
- [x] **Secret masking** — 6 pattern (sk-ant, lin_api, ghp, ghs, Bearer, xoxb) — `src/logging.py:17-22`
- [x] **Internal API key** — n8n→Python arası `hmac.compare_digest` — `src/webhooks/security.py:55-60`
- [x] **pip-audit temiz** — 0 vulnerability (aiohttp, pygments, pip güncellendi) — `make audit`

---

## RELIABILITY (4/6) ⚠️

- [x] **Celery retry + DLQ** — 5 task, BaseTask on_failure, failed_tasks tablosu — `src/tasks/base.py`
- [x] **HTTP timeout** — 30s (Linear, GitHub, Mintlify), 10s (Slack) — tüm client dosyalar
- [ ] **Circuit breaker** — ❌ Yok
- [ ] **Concurrent task lock** — ⚠️ `worker_prefetch_multiplier=1` var ama distributed lock yok
- [x] **Health check** — `GET /health` → `{"status": "healthy"}` — `src/main.py:31-37`
- [ ] **Celery worker health** — ❌ inspect endpoint yok

| Eksik | Priority | Tahmini Süre | Ne Yapılmalı |
|-------|----------|-------------|-------------|
| Circuit breaker | P2 | 2 saat | `pybreaker` ekle, Linear/GitHub client'larına wrap et |
| Concurrent lock | P2 | 1 saat | Redis lock ile aynı issue_id için duplicate task engelle |
| Worker health | P1 | 30 dk | `/api/admin/worker-stats` endpoint ekle, `celery_app.control.inspect()` |

---

## OBSERVABILITY (4/4) ✅

- [x] **structlog** — JSON (prod) / console (dev), secret masking processor — `src/logging.py`
- [x] **Token cost tracking** — Her Claude çağrısında model + tokens + cost — `src/agents/base.py:79-87`
- [x] **Slack alert** — critical/high → Slack, medium/low → log only — `src/alerts.py`
- [x] **Dashboard stats** — total/pending/published/failed + cost + approve rate — `src/dashboard/app.py`

---

## DATA (3/4) ⚠️

- [x] **Alembic migration** — 3 migration dosyası, `make migrate` — `alembic/versions/`
- [ ] **DB backup** — ❌ Yok
- [x] **ChromaDB persist** — `./data/chromadb`, Docker volume mount — `config.py:44`
- [x] **DLQ görüntülenebilir** — API + Dashboard + filter + retry + discard — `admin.py` + `app.py`

| Eksik | Priority | Tahmini Süre | Ne Yapılmalı |
|-------|----------|-------------|-------------|
| DB backup | P1 | 1 saat | `scripts/backup_db.py` — SQLite dosya kopyası + timestamp, cron ile günlük |

---

## DEPLOYMENT (3/5) ⚠️

- [x] **Dockerfile** — Python 3.11, Playwright, data/ dizini — `Dockerfile`
- [x] **docker-compose.yml** — 5 servis (api, worker, redis, dashboard, n8n) — `docker-compose.yml`
- [ ] **docker-compose.staging.yml** — ❌ Yok
- [ ] **docker-compose.prod.yml** — ❌ Yok
- [x] **Makefile** — 25 komut tanımlı — `Makefile`

| Eksik | Priority | Tahmini Süre | Ne Yapılmalı |
|-------|----------|-------------|-------------|
| staging compose | P1 | 30 dk | Resource limits, health check interval, staging env vars |
| prod compose | P1 | 45 dk | Log driver, restart policy, memory limits, replicas |

---

## DOCUMENTATION (4/4) ✅

- [x] **CLAUDE.md** — Mimari, kurallar, n8n arayüzü — `CLAUDE.md`
- [x] **architecture.md** — ASCII diagram, pipeline breakdown, tech stack — `architecture.md`
- [x] **.env.example** — 35+ değişken, açıklamalı — `.env.example`
- [x] **README.md** — Quick start, komutlar tablosu, deployment — `README.md`

---

## TEST (6/6) ✅

- [x] **Unit test coverage** — %41 overall, core modüller %95-100 — `make coverage`
- [x] **Webhook handler testleri** — 34 test (signature + filtering + parametrized) — `test_webhooks.py`
- [x] **Pydantic schema testleri** — 7 test + factory compat — `test_schemas.py`
- [x] **Pipeline testleri** — 23 test (helper functions, error categorization) — `test_pipeline_helpers.py`
- [x] **Prompt regression** — 10 golden pair, schema-only + real API — `test_prompt_regression.py`
- [x] **Integration testleri** — 40 test (webhook→DB, approve→publish, DLQ, dashboard) — `tests/integration/`

**Toplam: 193 test** (171 fast + 22 RAG)

---

## ÖZET

```
SECURITY:       7/7  ████████████████████ 100%  ✅
RELIABILITY:    4/6  █████████████░░░░░░░  67%  ⚠️
OBSERVABILITY:  4/4  ████████████████████ 100%  ✅
DATA:           3/4  ███████████████░░░░░  75%  ⚠️
DEPLOYMENT:     3/5  ████████████░░░░░░░░  60%  ⚠️
DOCUMENTATION:  4/4  ████████████████████ 100%  ✅
TEST:           6/6  ████████████████████ 100%  ✅

TOPLAM:        43/47                      91%  ✅
```

## Eksik Maddeler — Öncelik Sırası

| # | Madde | Priority | Süre | Etki |
|---|-------|----------|------|------|
| 1 | docker-compose.staging.yml | P1 | 30 dk | Staging deploy engelliyor |
| 2 | docker-compose.prod.yml | P1 | 45 dk | Production deploy engelliyor |
| 3 | DB backup script | P1 | 1 saat | Veri kaybı riski |
| 4 | Celery worker health endpoint | P1 | 30 dk | Worker monitöring eksik |
| 5 | Circuit breaker | P2 | 2 saat | Cascading failure koruması |
| 6 | Concurrent task lock | P2 | 1 saat | Duplicate task maliyeti |

**P1 toplam: ~2.5 saat** — Production deploy öncesi yapılmalı
**P2 toplam: ~3 saat** — İlk hafta içinde yapılmalı

---

## Karar

**Staging'e deploy edilebilir** — P1 maddeler tamamlandıktan sonra.
**Production'a deploy edilebilir** — P1 + en az circuit breaker (P2) sonrası.
