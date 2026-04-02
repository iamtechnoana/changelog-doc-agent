---
name: error-handler
description: >
  Hata yönetimi ve failure recovery tasarla. Bu skill'i kullan: error
  handling, hata yönetimi, retry logic, failure alert, "hata yakala",
  "hata durumu", circuit breaker, dead letter, fallback,
  Celery retry, pipeline failure ifadelerinde.
---

# Hata Yönetimi

## Error Kategorileri
- Geçici (retryable): Claude API timeout, 5xx, rate limit 429 → retry et
- Kalıcı (non-retryable): Pydantic validation fail, 4xx, malformed webhook → logla, bildir
- Kritik: DB connection lost, Redis down, auth failure → hemen alert, circuit break

## Pipeline-Spesifik Hatalar

### Doc Generation Pipeline
- Linear issue boş/eksik → skip + log "insufficient data"
- Code diff çok büyük (>100K token) → chunk + summarize
- Claude API parse error → retry farklı temperature (max 2)
- Git PR açma hatası → dead letter + alert

### Doc QA Pipeline
- app.retailgrid.io erişilemez (Playwright) → skip + "app unreachable" log
- Mevcut doc parse hatası → skip file + log
- Çok fazla tutarsızlık (>20) → batch, ilk 10'u raporla

### Changelog Pipeline
- Linear cycle boş → skip + "empty cycle" log
- Release notes parse hatası → ham veriyi logla + alert

## Celery Retry Konfigürasyonu
```python
@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=1,
    retry_backoff=True,        # exponential
    retry_backoff_max=30,
    retry_jitter=True,         # ±20%
    acks_late=True,
)
```

## Alert Stratejisi
- Kritik (DB/Redis down): anında Slack #alerts + email
- Yüksek (pipeline 3x fail): Slack #alerts
- Orta (tek pipeline fail): günlük özet
- Düşük (validation skip): haftalık rapor

## Dead Letter
- Celery task max_retries aşınca → on_failure callback
- DB'ye kaydet: task ID, pipeline adı, input data, exception, timestamp, retry sayısı
- Streamlit dashboard'da "Failed Jobs" sekmesi
- Toplu retry: dashboard'dan veya `make retry-failed`
