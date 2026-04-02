# SOP: Prompt / Agent Deploy

**Versiyon:** 1.0 | **Tarih:** 2026-04

## Amaç
Yeni veya güncellenmiş prompt'u güvenli şekilde production'a çıkarmak.

## Ön Koşullar
- [ ] Yeni prompt dosyası: `src/prompts/[agent]/v[N].md`
- [ ] Pydantic output schema güncel (src/schemas/)
- [ ] Golden test verileri hazır (tests/prompts/)
- [ ] Mevcut prompt'un doğru çıktıları yedeklendi (regression baseline)

## Adımlar

### 1. Prompt test (lokal)
**Komut:** `make test-prompts`
- Minimum 10 farklı input ile test et
- Edge case'ler: boş input, çok uzun Linear issue, eksik code diff, Türkçe içerik
- Her çıktı Pydantic schema'ya uyuyor mu
- Hallucination: kaynak veride olmayan bilgi üretilmiş mi
- RAG context'i doğru kullanılıyor mu (mevcut terminolojiye uyum)
**Beklenen:** Tüm testler geçer
**Hata:** Prompt'u düzelt, tekrar test

### 2. Regression test
- Önceki version'ın golden çıktılarını yeni prompt ile karşılaştır
- Breaking change varsa: PR description'da açıkla
**Komut:** `make test-prompts -- -k regression`
**Beklenen:** Önceki doğru çıktılar korunuyor
**Hata:** Prompt'u revize et veya golden çıktıları güncelle (bilinçli karar)

### 3. PR oluştur
- Branch: `prompt/[agent]-v[N]-[açıklama]`
- PR description'da:
  - Ne değişti, neden
  - Before/after örnek çıktı (en az 2)
  - Token kullanım farkı (artış/azalış)
  - RAG context etkisi
- Reviewer: en az 1 kişi

### 4. Staging test
- Staging'de yeni prompt ile pipeline çalıştır
- 5 gerçek Linear issue ile test (shadow mode)
- Çıktıları Streamlit dashboard'da manuel incele
**Beklenen:** 5/5 kabul edilebilir kalitede
**Hata:** Prompt'u revize, staging'de tekrar

### 5. Production deploy
- PR merge → deployment SOP'unu takip et
- İlk 24 saat: dashboard'da üretilen tüm doc'ları manuel review et
- Hallucination oranı > %10 → önceki prompt versiyonuna geri dön

### 6. Monitoring (ilk hafta)
- Token kullanımı (structlog cost tracking)
- Pydantic parse error oranı
- Dashboard approve vs reject oranı
- Reject edilen çıktılarda ortak pattern → prompt iyileştirme fırsatı

## Geri Alma
1. `src/prompts/[agent]/` altında önceki version'ı aktif et
2. Deployment SOP ile çıkar
3. Monitoring devam
