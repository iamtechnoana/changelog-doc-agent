---
name: doc-generator
description: >
  Dökümantasyon oluştur. Bu skill'i kullan: README yazma, API docs,
  ADR oluşturma, changelog, "doküman yaz", "dokümante et",
  architecture doc, teknik doküman ifadelerinde.
---

# Doküman Oluşturucu

## Doküman Tipleri

### README.md
- Proje açıklaması, kurulum, komutlar, mimari özet, katkı rehberi

### API Docs
- Her webhook endpoint: method + path + payload schema + örnek curl
- Her Celery task: input schema + output schema + retry davranışı
- n8n ↔ Python API arayüz dokümantasyonu

### ADR (Architecture Decision Record)
- Dosya: `docs/decisions/NNN-başlık.md`
- Yapı: bağlam → değerlendirilen seçenekler → karar → sonuçlar

### Changelog
- Added / Changed / Removed / Fixed / Security
- User-friendly dil (teknik jargon minimumda)

### Pipeline Docs
- Her pipeline için: trigger (n8n) → adımlar (Python) → output → error handling
- Mermaid diyagram ile akış görseli
