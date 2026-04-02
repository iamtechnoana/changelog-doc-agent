---
name: prompt-engineer
description: >
  System prompt yaz ve optimize et. Bu skill'i kullan: prompt yazma,
  system instructions, prompt engineering, "prompt yaz", "prompt
  iyileştir", structured output, hallucination guard, JSON output,
  LLM talimatı, agent prompt, Mintlify MDX format ifadelerinde.
  Otomatik tetiklenebilir.
---

# Prompt Engineering

## System Prompt Yapısı
1. Rol tanımı: davranış temelli ("Kullanıcı dokümanı üret" gibi)
2. Görev tanımı: ne yapacak, hangi input'u alacak, adım adım
3. Output formatı: Pydantic schema referansı veya JSON schema
4. Kısıtlamalar: hallucination yasağı, tone kuralları, format kuralları
5. Örnekler: 2-3 input/output örneği (few-shot)
6. RetailGrid terminolojisi: workbook, column, template, enrichment — tutarlı kullan

## Prompt Konumları
- `src/prompts/doc-generator/v1.md` — Feature doc üretimi
- `src/prompts/doc-qa/v1.md` — Mevcut doc QA kontrolü
- `src/prompts/changelog/v1.md` — Changelog üretimi
- `src/prompts/structure-analyzer/v1.md` — Doc yapı analizi

## Structured Output
- Her agent için `src/schemas/` altında Pydantic model
- Schema'yı prompt'a JSON örneği olarak dahil et
- Çıktıyı parse et ve Pydantic model ile validate et
- Parse hatası → retry (max 2, farklı temperature)

## RAG Context Injection
- Her doc generation prompt'una RAG'den gelen "related content" ekle
- Format: `## Mevcut İlgili Dokümanlar\n{rag_results}`
- Token bütçesi: RAG context max 2000 token

## Hallucination Guard
- Linear issue'da veya code diff'te OLMAYAN bilgiyi üretme
- "Emin değilsen 'bilgi bulunamadı' de" talimatı
- Confidence score iste: düşük → human review flag'le
- Her fact claim kaynak veriye referans vermeli

## Prompt Versiyonlama
- Her değişiklikte dosya adında versiyon artır: v1.md → v2.md
- Commit mesajında: ne değişti, neden
- `tests/prompts/` altında golden input/output çiftleri (pytest)
- Regression: önceki doğru çıktılar korunmalı

## Context Window Yönetimi
- Büyük code diff → sadece değişen dosyaların özetini gönder
- Linear issue + ilgili comment'ler → gereksiz metadata'yı buda
- Token sayısını hesapla (anthropic token counting), 100K aşarsa chunk'la
