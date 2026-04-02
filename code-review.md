---
name: code-review
description: >
  Kod inceleme ve kalite kontrolü yap. Bu skill'i kullan: PR inceleme,
  code review, bug arama, kalite kontrolü, merge öncesi kontrol,
  "kodu incele", "kontrol et", "review" ifadelerinde. Otomatik tetiklenebilir.
allowed-tools: Read, Grep, Glob
---

# Kod İnceleme

## Kontrol Listesi

### Kritik
1. Webhook signature validation eksikliği (Linear, GitHub HMAC-SHA256)
2. API key/secret hardcode — env'den okunmalı
3. LLM çıktısı validation'sız kullanılmış mı (Pydantic schema kontrolü)
4. SQL injection (SQLAlchemy raw query kullanımı)
5. Hata yönetimi eksiklikleri (try/except'siz async, bare except)

### Önemli
1. Pydantic output schema tanımlı mı (src/schemas/ altında)
2. Celery task retry logic geçici/kalıcı hata ayrımı yapıyor mu
3. RAG context injection — gereksiz token harcaması var mı
4. Type hint eksiklikleri (mypy strict mode uyumu)
5. Edge case'ler: boş Linear issue, eksik code diff, Mintlify push hatası
6. Race condition: aynı doc için paralel Celery task çalışması

### İyileştirme
1. Kod tekrarı (integration client'larda ortak pattern)
2. Prompt'larda gereksiz context (token israfı)
3. Test coverage eksiklikleri (pytest-cov)
4. İsimlendirme netliği (PEP 8 uyumu)

## Çıktı Formatı
🔴 Kritik | 🟡 Önemli | 🔵 İyileştirme
Her bulgu: dosya yolu + satır + sorun + somut düzeltme
