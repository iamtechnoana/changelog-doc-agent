# RetailGrid Doc Agent

AI-powered documentation automation for RetailGrid (retailgrid.io).
Linear + GitHub event'lerinden Mintlify user docs üretir, QA yapar, changelog oluşturur.
n8n event routing + Python agent intelligence. Human-in-the-loop approval dashboard.

## Komutlar
- `make dev` — FastAPI dev server (port 8000)
- `make test` — pytest
- `make test-prompts` — Prompt regression testleri
- `make lint` — ruff + mypy
- `make worker` — Celery worker başlat
- `make beat` — Celery beat (cron scheduler)
- `make migrate` — Alembic migration
- `make seed` — Test verisi yükle
- `make dashboard` — Streamlit approval dashboard (port 8501)

## Mimari
- `/src/webhooks` — FastAPI webhook handler'ları (Linear + GitHub)
- `/src/pipelines` — Doc generation, QA, changelog pipeline'ları
- `/src/agents` — Claude Agent SDK orchestration + validation
- `/src/prompts` — Versiyon kontrollü system prompt'lar
- `/src/schemas` — Pydantic output şemaları (her agent için)
- `/src/integrations` — Linear, GitHub, Mintlify Git client'ları
- `/src/rag` — ChromaDB embedding + retrieval
- `/src/approval` — PR oluşturma, Slack notification, diff builder
- `/src/validators` — LLM çıktı doğrulama + hallucination guard
- `/src/dashboard` — Streamlit approval UI
- `/alembic` — DB migration'lar
- `/n8n` — n8n workflow JSON export'ları (versiyon kontrollü)

## Kurallar
- Her LLM çağrısı structured output döndürmeli (Pydantic schema ile validate)
- LLM çıktısı Mintlify'a gitmeden MUTLAKA human approval (dashboard → Git PR)
- Prompt değişikliği = regression test zorunlu (`make test-prompts`)
- Webhook handler'larda signature validation zorunlu (Linear + GitHub)
- Linear issue'dan doc üretmek için `doc-required` label'ı aranır
- API key'ler sadece env'den — hardcode YASAK
- Hallucination guard: her fact claim Linear issue veya code diff ile cross-check
- RAG: her doc generation'da mevcut docs + ürün copy'si context olarak inject
- Fallback: Claude API timeout → retry 3x exponential → dead letter (Celery)
- Token maliyetini logla: her pipeline çalışmasında model + token + maliyet

## n8n ↔ Python Arayüzü
- n8n webhook alır → filtreler → Python FastAPI endpoint'ini HTTP ile çağırır
- Python tüm LLM logic, RAG, validation işini yapar
- n8n'de agent logic YAZILMAZ — sadece routing ve scheduling

## İş Akışı
- Branch: `feat/DOC-123-kısa-açıklama`
- PR öncesi: `make lint && make test`
- Prompt değişikliği PR'ında before/after örnek çıktı göster
