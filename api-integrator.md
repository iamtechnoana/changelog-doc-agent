---
name: api-integrator
description: >
  3rd party API entegrasyonu oluştur. Bu skill'i kullan: API
  entegrasyonu, webhook handler, Linear API, GitHub API, Mintlify,
  n8n bağlantısı, "servis bağla", "API client yaz", "webhook yaz",
  integration, connector, OAuth, signature validation, rate limit
  ifadelerinde. Otomatik tetiklenebilir.
---

# API Entegrasyon

## Bu Projedeki Entegrasyonlar

### Linear (src/integrations/linear/)
- Auth: API key (header `Authorization: Bearer`)
- Webhook: n8n üzerinden alınır → Python API'ye forward
- Signature validation: `x-linear-signature` HMAC-SHA256 (Python tarafında)
- Rate limit: 1500 req/hour
- Client: httpx async client + Pydantic response models
- Önemli: issues, cycles, labels, comments (GraphQL API)

### GitHub (src/integrations/github/)
- Auth: GitHub App (installation token) veya PAT
- Webhook: n8n üzerinden alınır → Python API'ye forward
- Signature validation: `x-hub-signature-256` HMAC-SHA256 (Python tarafında)
- Rate limit: 5000 req/hour (authenticated)
- Client: httpx + PyGithub (PR oluşturma, file content)
- Önemli: code diff (compare API), PR oluşturma, branch yönetimi

### Mintlify (src/integrations/mintlify/)
- Git-based: GitPython ile doc repo'ya PR açarak güncelleme
- MDX format: frontmatter + Mintlify component'leri
- Navigation: mint.json dosyasında yapı tanımı

### n8n (n8n/ + FastAPI endpoints)
- n8n → Python: HTTP POST ile webhook payload forward
- Python → n8n: gerek yok (Python kendi işini bitirir)
- Workflow JSON'ları `n8n/` altında versiyon kontrollü

## Client Yapısı (her entegrasyon için)
1. Base client: httpx.AsyncClient, auth header, base URL, timeout (30s)
2. Type-safe method'lar: Pydantic request/response modelleri
3. Error mapping: dış hata kodu → iç exception sınıfı
4. Response validation: Pydantic ile gelen veriyi doğrula
5. Mock client: pytest fixture ile sahte yanıt

## Webhook Handler Pattern (FastAPI)
1. Signature validation (ilk adım, başarısızsa HTTPException 401)
2. Payload validation (Pydantic model)
3. Celery task'a gönder (async processing)
4. Hemen 200 dön (webhook timeout'u önle)

## Retry Stratejisi (Celery task level)
- Max 3 deneme, exponential backoff (1s → 5s → 30s)
- Retry: 5xx, timeout, rate limit (429)
- Retry etme: 4xx (client error)
- Auth error (401) → token yenile, 1 kez retry
- Son deneme başarısızsa → Celery dead letter

## Logging
- structlog ile her request: timestamp, method, URL, status, duration
- Hassas veriyi maskele (API key, token)
- Hata durumunda response body logla
