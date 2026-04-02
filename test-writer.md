---
name: test-writer
description: >
  Test yaz ve test stratejisi oluştur. Bu skill'i kullan: test yazma,
  test oluşturma, coverage artırma, "test yaz", "test ekle",
  TDD, unit test, integration test, prompt test, regression test
  ifadelerinde. Otomatik tetiklenebilir.
---

# Test Yazıcı

## Test Tipleri

### Unit (tests/unit/)
- Pipeline fonksiyonları, validator'lar, Pydantic schema parse
- Mock: Claude API response (unittest.mock + pytest-mock), Linear/GitHub client
- Her agent'ın output validation'ı
- RAG retrieval sonuçlarının doğruluğu

### Integration (tests/integration/)
- Webhook → Celery task → pipeline akışı (Docker gerekir)
- Linear API → doc generation → Git PR oluşturma
- Celery task retry + dead letter davranışı
- ChromaDB embedding + retrieval doğruluğu

### Prompt Regression (tests/prompts/)
- Her prompt versiyonu için golden input/output çiftleri
- Yeni prompt versiyonu eski doğru çıktıları üretmeli
- Pydantic schema'ya uygunluk kontrolü
- Hallucination testi: kaynak veride olmayan bilgiyi üretiyor mu

## Araçlar
- pytest + pytest-asyncio + pytest-mock + pytest-cov
- Factory Boy (test data factory)
- responses veya respx (HTTP mock)

## Yapı: AAA (Arrange → Act → Assert)

## İsimlendirme
`test_[ne]_[koşul]_[beklenen]`
Örnek: `test_generate_doc_with_empty_issue_raises_validation_error`

## Kontrol Listesi
- [ ] Happy path + error path + sınır değerler test edildi
- [ ] Mock'lar doğru kuruldu ve temizlendi (fixture scope)
- [ ] Test izole çalışıyor (paralel güvenli, pytest-xdist uyumlu)
- [ ] Prompt test'lerde golden output güncel
