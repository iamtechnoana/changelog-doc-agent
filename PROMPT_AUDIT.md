# Prompt Quality Audit Report

**Tarih:** 2026-04-02
**Kapsam:** src/prompts/ altındaki 4 system prompt dosyası

---

## Genel Değerlendirme: İYİ — 3 önemli iyileştirme önerisi

---

## PROMPT 1: doc-generator/v1.md

### Severity Tablosu

| Kontrol | Durum | Severity | Detay |
|---------|-------|----------|-------|
| Netlik | ✅ | — | Talimatlar spesifik ve ölçülebilir |
| Output format | ✅ | — | JSON schema tam, Pydantic ile eşleşiyor |
| Hallucination guard | ✅ | — | 5 maddelik koruma, confidence score var |
| Edge case: boş input | 🟡 | ORTA | `<!-- INFO NEEDED -->` var ama minimum output uzunluğu tanımsız |
| Edge case: uzun input | ❌ | ÖNEMLİ | >50K token input durumu tanımsız |
| Tone | ✅ | — | Hedef kitle, 2. tekil şahıs, component listesi tam |
| Terminoloji | ✅ | — | 5 terim + negatif örnekler var |
| Few-shot örnekler | ❌ | ÖNEMLİ | Örnek input/output yok |

**Schema uyumu:** ✅ TAM
- Prompt JSON schema ↔ `DocDraft` Pydantic model: tüm alanlar eşleşiyor
- `confidence` prompt'ta `"high | medium | low"`, Pydantic'te `ConfidenceLevel` enum — uyumlu

**Bulunan sorunlar:**

1. 🟡 **Boş input minimum output yok** — Claude'a "en az şu kadar içerik üret" denmemiş. Çok kısa input ile 2 cümlelik doc üretebilir.
   → **Öneri:** "Output must be at least 200 characters of mdx_content" ekle

2. 🔴 **Uzun input yönetimi yok** — Feature summary + code diff + RAG context toplamı 50K+ token olabilir. Prompt'ta "fazla input varsa özetle" talimatı yok.
   → **Öneri:** "If code changes exceed 5000 characters, focus on the most user-impacting changes" ekle

3. 🟡 **Few-shot örnek yok** — Prompt template var ama gerçek bir input→output örneği yok. Claude tone/format konusunda sapabilir.
   → **Öneri:** En az 1 kısa input+output örneği ekle

---

## PROMPT 2: changelog/v1.md

### Severity Tablosu

| Kontrol | Durum | Severity | Detay |
|---------|-------|----------|-------|
| Netlik | ✅ | — | Translation kuralları çok net (4 örnek) |
| Output format | ✅ | — | JSON schema tam, Pydantic ile eşleşiyor |
| Hallucination guard | ✅ | — | 3 maddelik koruma |
| Edge case: boş input | ❌ | ÖNEMLİ | Boş cycle (0 issue) durumu prompt'ta yok |
| Edge case: issue'suz description | 🟡 | ORTA | Belirsiz — "describe it generally" ama ne kadar genel? |
| Tone | ✅ | — | User language, active voice, kısa cümleler |
| Terminoloji | 🟡 | ORTA | RetailGrid termleri prompt'ta YOK |

**Schema uyumu:** ⚠️ KÜÇÜK FARK
- Prompt `"category": "New Feature | Improvement | Bug Fix | Deprecation"` (string)
- Pydantic `category: ChangeCategory` (enum) — enum değerleri: `"New Feature"`, `"Improvement"`, `"Bug Fix"`, `"Deprecation"`
- Uyumlu ama prompt'ta enum olduğu belirtilmemiş — Claude string yerine farklı varyant yazabilir (ör. `"new_feature"`)

**Bulunan sorunlar:**

1. 🔴 **Boş cycle yönetimi yok** — Pipeline'da PermanentError fırlatılıyor ama prompt'ta "0 issue varsa ne yap" yok. Claude'a hiç ulaşmaz ama defense-in-depth açısından eklenebilir.

2. 🟡 **RetailGrid terminolojisi eksik** — doc-generator'da 5 terim tanımlı, changelog'da hiç yok. Claude changelog'da "spreadsheet" diyebilir.
   → **Öneri:** Terminoloji bölümünü ekle (doc-generator'dan kopyala)

3. 🟡 **Category enum uyarısı yok** — Claude `"new feature"` (küçük harf) veya `"NEW_FEATURE"` yazabilir.
   → **Öneri:** "Use EXACT category values: 'New Feature', 'Improvement', 'Bug Fix', 'Deprecation'" ekle

---

## PROMPT 3: doc-qa/v1.md

### Severity Tablosu

| Kontrol | Durum | Severity | Detay |
|---------|-------|----------|-------|
| Netlik | ✅ | — | 3 kontrol kategorisi net tanımlı |
| Output format | ⚠️ | ORTA | Schema var ama `scan_date` ve `total_docs_scanned` Claude'dan beklenmemeli |
| Hallucination guard | ✅ | — | "Only factual inconsistencies" kuralı var |
| Edge case: UI erişilemez | ❌ | ÖNEMLİ | Prompt'ta "UI data unavailable ise ne yap" yok |
| Edge case: doc ve UI tam eşleşiyor | ✅ | — | "return an empty inconsistencies list" var |
| Tone | N/A | — | QA raporu, user-facing değil |
| Severity tanımları | ✅ | — | high/medium/low net tanımlı |

**Schema uyumu:** ⚠️ SORUNLU
- Prompt'ta `scan_date` ve `total_docs_scanned` isteniyor ama bunlar pipeline tarafından set ediliyor (doc_qa.py:128-132). Claude bunları bilmiyor — garip değerler üretebilir.
- Pipeline zaten Claude'dan `InconsistencyReport` bekliyor (doc_qa.py:97) — ama report'un `scan_date` ve `total_docs_scanned`'ı Claude tarafından doldurulmak zorunda
- **Çözüm:** Prompt'tan bu alanları kaldır VEYA pipeline'da Claude çıktısından sadece `inconsistencies` al

**Bulunan sorunlar:**

1. 🔴 **scan_date + total_docs_scanned Claude'a bırakılmamalı** — Claude tarih formatını yanlış yazabilir, docs_scanned sayısını bilmiyor.
   → **Öneri:** Prompt'tan bu alanları kaldır. Pipeline'da set et.

2. 🟡 **UI data unavailable senaryosu yok** — Playwright fail olursa `"UI capture unavailable"` string'i gönderiliyor ama prompt'ta "UI data yoksa ne yap" talimatı yok.
   → **Öneri:** "If UI data is marked as unavailable, only check terminology consistency and structural completeness — skip screenshot and UI flow comparisons" ekle

3. 🔵 **Input olarak "UI Screenshots" bahsediliyor ama Playwright text extraction gönderiyor** — Prompt "screenshots" diyor ama gerçekte text strings gönderiliyor. Misleading.
   → **Öneri:** "UI Screenshots" → "UI Text Data" olarak güncelle

---

## PROMPT 4: structure-analyzer/v1.md

### Severity Tablosu

| Kontrol | Durum | Severity | Detay |
|---------|-------|----------|-------|
| Netlik | ✅ | — | 6 kontrol maddesi net |
| Output format | ✅ | — | JSON schema Pydantic ile eşleşiyor |
| Hallucination guard | ❌ | ÖNEMLİ | Hallucination koruması YOK |
| Edge case: 0 doc dosyası | ❌ | ORTA | Pipeline'da PermanentError ama prompt'ta yok |
| Edge case: çok fazla dosya | 🟡 | ORTA | 200+ dosya listesi prompt'a inject edilir, token bütçesi tanımsız |
| Tone | N/A | — | Yapısal analiz raporu |
| Terminoloji | ✅ | — | Module listesi var |

**Schema uyumu:** ✅ TAM
- Prompt JSON ↔ `StructureReport` Pydantic: tüm alanlar eşleşiyor

**Bulunan sorunlar:**

1. 🔴 **Hallucination koruması yok** — Diğer 3 prompt'ta var, bu prompt'ta yok. Claude var olmayan sayfa önerebilir.
   → **Öneri:** Hallucination bölümü ekle: "Only suggest changes based on files and navigation items present in the input. Do not invent file paths or module names."

2. 🟡 **proposed_nav çok büyük olabilir** — Claude tam mint.json yapısını yeniden üretmeye çalışabilir. Token israfı + hata riski.
   → **Öneri:** "Set proposed_nav to null unless the navigation requires significant restructuring" ekle

---

## PROMPT'LAR ARASI TUTARLILIK

| Kontrol | Durum | Detay |
|---------|-------|-------|
| Tone kuralları | ⚠️ | doc-generator'da detaylı, changelog'da kısa, doc-qa ve structure'da yok |
| Terminoloji sözlüğü | ❌ | Sadece doc-generator'da var, diğer 3'te yok |
| Hallucination guard | ⚠️ | doc-generator ✅, changelog ✅, doc-qa ✅, structure ❌ |
| Output format tutarlılığı | ✅ | Hepsi JSON, hepsi schema'ya uyumlu |
| Çelişen talimatlar | ✅ | Çelişki yok |

### En Riskli Prompt: **structure-analyzer/v1.md**

Nedeni: Hallucination koruması yok + proposed_nav sınırsız. Diğer prompt'lar güvenli ama bu, var olmayan modüller önerebilir.

---

## ÖZET: Düzeltme Öncelikleri

| # | Prompt | Sorun | Severity | Etki |
|---|--------|-------|----------|------|
| 1 | doc-qa | scan_date/total_docs_scanned Claude'a bırakılmamalı | 🔴 | Pydantic parse hatası riski |
| 2 | structure-analyzer | Hallucination koruması yok | 🔴 | Hayali modül önerileri |
| 3 | doc-generator | Uzun input yönetimi yok | 🔴 | Token overflow |
| 4 | changelog | RetailGrid terminolojisi eksik | 🟡 | "spreadsheet" kullanabilir |
| 5 | changelog | Category enum uyarısı yok | 🟡 | Parse hatası riski |
| 6 | doc-qa | "UI Screenshots" misleading label | 🔵 | Kafa karışıklığı |
| 7 | doc-generator | Few-shot örnek yok | 🟡 | Ton/format sapması |
| 8 | structure-analyzer | proposed_nav sınırsız | 🟡 | Token israfı |
