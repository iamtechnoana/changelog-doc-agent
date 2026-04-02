# SOP: Production Deploy

**Versiyon:** 1.0 | **Tarih:** 2026-04

## Amaç
RetailGrid Doc Agent'ı güvenli şekilde production'a deploy etmek.

## Ön Koşullar
- [ ] Staging'de tüm testler geçti
- [ ] Prompt regression testleri geçti (`make test-prompts`)
- [ ] PR onaylandı ve merge edildi
- [ ] `.env` dosyasında tüm değişkenler tanımlı
- [ ] Redis erişilebilir (Celery broker)
- [ ] n8n workflow'ları güncel ve aktif

## Adımlar

### 1. Son kontroller
**Komut:** `make lint && make test && make test-prompts`
**Beklenen:** Tüm testler geçer, ruff + mypy hata yok
**Hata:** Düzelt, tekrarla. Prompt test başarısızsa → prompt'u geri al

### 2. Build
**Komut:** `docker compose build`
**Beklenen:** Python API + Celery worker + Streamlit image'ları başarılı
**Hata:** Dockerfile veya requirements incele

### 3. Staging deploy ve test
**Komut:** `docker compose -f docker-compose.staging.yml up -d`
**Test:**
- Health check: `curl -f http://staging:8000/health`
- Celery: `celery -A src.celery_app inspect active`
- Dashboard: `curl -f http://staging:8501`
- n8n'den mock webhook gönder (Linear issue complete + GitHub PR merge)
**Beklenen:** Pipeline çalışır, DB'de PENDING_REVIEW kaydı oluşur, dashboard'da görünür
**Hata:** `docker compose logs` incele, pipeline debug

### 4. Production deploy
**Komut:** `docker compose -f docker-compose.prod.yml up -d`
**Hata:** Rollback adımına geç

### 5. Health check
**Komut:**
```bash
curl -f http://prod:8000/health
celery -A src.celery_app inspect active
curl -f http://prod:8501
```
**Beklenen:** API 200, worker aktif, dashboard erişilebilir
**Hata:** Log kontrol, 2 dk bekle, tekrar. 3. denemede → rollback

### 6. Smoke test
- n8n'den production webhook'a test event gönder
- Celery task log'unda job görünmeli
- 5 dk içinde dashboard'da pending review oluşmalı
**Hata:** Rollback

## Doğrulama
- [ ] FastAPI health 200 OK
- [ ] Celery worker aktif, Redis bağlı
- [ ] Streamlit dashboard çalışıyor
- [ ] n8n webhook endpoint'leri erişilebilir
- [ ] ChromaDB collection yüklü
- [ ] Son 10 dk Slack #alerts'te yeni alert yok

## Geri Alma
1. `docker compose -f docker-compose.prod.yml down`
2. Önceki image tag: `docker compose up -d`
3. Health check tekrar
4. Slack #alerts: "Rollback yapıldı — [sebep]"
5. Incident SOP'unu başlat
