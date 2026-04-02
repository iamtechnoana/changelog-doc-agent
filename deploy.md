---
name: deploy
description: >
  Deploy işlemlerini yönet. Bu skill'i kullan: deployment, yayınlama,
  release, "deploy et", "canlıya al", staging, production, CI/CD,
  pipeline, Docker, "yayınla" ifadelerinde. Otomatik tetiklenebilir.
---

# Deploy

## Ön Kontroller
1. `make lint && make test && make test-prompts` — hata varsa DURDUR
2. `.env` dosyası mevcut mu, tüm değişkenler tanımlı mı
3. Son commit mesajını göster, onay al

## Build
1. `docker compose build` — Python API + Celery worker + Streamlit dashboard

## Staging Deploy
1. `docker compose -f docker-compose.staging.yml up -d`
2. Health check: `curl -f http://localhost:8000/health`
3. n8n'den test webhook gönder (Linear + GitHub mock event)
4. Celery worker aktif mi: `celery -A src.celery_app inspect active`
5. Dashboard erişilebilir mi: `curl -f http://localhost:8501`

## Production Deploy
1. `docker compose -f docker-compose.prod.yml up -d`
2. Health check + Celery status + Dashboard check
3. Son 5 dk log: `docker compose logs --since 5m`
4. n8n workflow'ları aktif mi kontrol

## Doğrulama
- [ ] FastAPI health endpoint 200
- [ ] Celery worker aktif ve Redis'e bağlı
- [ ] n8n webhook endpoint'leri erişilebilir
- [ ] Streamlit dashboard çalışıyor
- [ ] ChromaDB collection yüklü

## Rollback
1. `docker compose -f docker-compose.prod.yml down`
2. Önceki image tag'e dön, `docker compose up -d`
3. Health check tekrar
4. Slack #alerts kanalına bildir
