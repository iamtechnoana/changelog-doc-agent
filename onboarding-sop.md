# SOP: Yeni Geliştirici Onboarding

**Versiyon:** 1.0 | **Tarih:** 2026-04

## Adımlar

### 1. Repo kurulumu
**Komut:**
```bash
git clone [REPO_URL] && cd retailgrid-doc-agent
cp .env.example .env
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```
**Hata:** Python 3.11+ kurulu mu kontrol et

### 2. Ortam ayarları
- `.env` dosyasını düzenle (her değişkenin açıklaması .env.example'da)
- Redis bağlantısı test: `redis-cli ping`
- Claude API key: console.anthropic.com
- Linear API key: Linear Settings → API → Personal API Key
- GitHub App/PAT: GitHub Settings → Developer Settings
**Hata:** Bağlantı hatası → .env'deki host/port kontrol et

### 3. DB kurulumu
**Komut:** `make migrate && make seed`
**Beklenen:** Alembic migration'lar çalışır, test verisi yüklenir
**Hata:** SQLite dosya izinlerini kontrol et

### 4. ChromaDB kurulumu
**Komut:** `make rag-init`
**Beklenen:** Mevcut doc'lar embed edilip ChromaDB collection'a yüklenir

### 5. İlk çalıştırma
**Komut:** `make dev` (terminal 1) + `make worker` (terminal 2) + `make dashboard` (terminal 3)
**Beklenen:** FastAPI port 8000, Celery worker "ready", Streamlit port 8501
**Hata:** CLAUDE.md ve .env kontrol et

### 6. Testler
**Komut:** `make test && make test-prompts`
**Beklenen:** Tüm testler geçer
**Hata:** Mock konfigürasyonu veya fixture kontrol et

### 7. Mimariyi tanı (önerilen sıra)
1. `CLAUDE.md` — proje özeti ve kurallar
2. `docs/architecture.md` — mimari genel bakış + diyagramlar
3. `.claude/skills/` — özellikle api-integrator ve prompt-engineer
4. `src/prompts/` — agent prompt'larını incele
5. `src/pipelines/` — pipeline akışlarını izle
6. `n8n/` — workflow JSON'larını n8n'e import edip görsel olarak incele
7. İlk görev: mevcut bir prompt'a küçük iyileştirme + regression test

### 8. n8n Kurulumu (opsiyonel, lokal test için)
**Komut:** `docker compose up n8n`
- n8n UI: http://localhost:5678
- `n8n/` altındaki workflow JSON'larını import et
- Test webhook gönder → Python API'nin aldığını doğrula
