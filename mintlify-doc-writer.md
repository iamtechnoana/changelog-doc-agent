---
name: mintlify-doc-writer
description: >
  Mintlify uyumlu dokümantasyon üret. Bu skill'i kullan: Mintlify,
  MDX yazma, doc format, "doküman üret", "user guide yaz",
  navigation yapısı, mint.json, doc structure, Mintlify component,
  callout, code block, tab, accordion ifadelerinde. Otomatik tetiklenebilir.
---

# Mintlify Doc Writer

## RetailGrid Doküman Tipleri
- User Guides: "Fiyat optimizasyonu nasıl yapılır", "CSV import rehberi"
- Feature Docs: yeni özellik açıklamaları (workbook, column, template)
- Tutorials: adım adım iş akışları (screenshot placeholder'lı)
- Changelog: user-friendly release notes
- NOT developer/API docs — hedef kitle retail ekipleri

## MDX Dosya Yapısı
```mdx
---
title: "Sayfa Başlığı"
description: "Kısa açıklama (SEO + sidebar)"
icon: "icon-name"
---

İçerik buraya...
```

## Mintlify Component'leri (prompt'lara dahil et)
- `<Note>` — bilgi notu
- `<Warning>` — uyarı
- `<Tip>` — ipucu
- `<Steps>` + `<Step>` — adım adım rehber
- `<Tabs>` + `<Tab>` — sekmeli içerik
- `<Accordion>` — açılır/kapanır bölüm
- `<Card>` + `<CardGroup>` — kart grid

## Navigation (mint.json)
Yeni sayfa eklerken mint.json'a navigation entry eklemeyi UNUTMA.

## Tone & Style Kuralları (prompt'lara dahil et)
- 2. tekil şahıs ("You" — RetailGrid İngilizce doc kullanıyor)
- Kısa cümleler, aktif yapı
- RetailGrid terminolojisi tutarlı: workbook, column, template, enrichment
- Teknik jargon → parantez içi açıklama (retail ekipleri için)
- Adım adım rehberlerde numaralı liste + screenshot placeholder
- RAG'den gelen mevcut doc tone'una uy

## Doc Yapı Analizi Kontrol Listesi
- Her modülün landing page'i var mı
- Navigation derinliği max 3 seviye mi
- Orphan sayfalar var mı (navigation'da olmayan)
- Duplicate içerik var mı
