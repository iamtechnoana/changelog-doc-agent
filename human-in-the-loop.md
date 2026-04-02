---
name: human-in-the-loop
description: >
  İnsan onayı ve kontrol akışı tasarla. Bu skill'i kullan: approval
  workflow, insan onayı, human review, QA checkpoint, Streamlit
  dashboard, "onay akışı", "insan kontrolü", "review adımı",
  escalation, doc approval, changelog approval ifadelerinde.
  Otomatik tetiklenebilir.
---

# Human-in-the-Loop Tasarımı

## Bu Projede İnsan Onayı Gereken Noktalar
1. Doc generation çıktısı → dashboard'da review → approve → Git PR → Mintlify
2. Changelog draft → dashboard'da review → approve → Git PR
3. Doc QA tutarsızlık raporu → dashboard'da göster → insan doğrulasın
4. Doc yapı değişikliği önerisi (mint.json) → dashboard'da review

## Approval Akışı
1. Pipeline çalışır, draft üretir, DB'ye PENDING_REVIEW olarak kaydeder
2. Streamlit dashboard'da pending review listesinde görünür
3. Reviewer dashboard'da görür: diff preview + kaynak bilgisi + confidence
4. Approve → Python servisi Mintlify repo'ya PR açar → auto-merge
5. Edit → dashboard'da inline düzenleme → tekrar approve
6. Reject → log kaydı + opsiyonel geri bildirim → pipeline öğrenir

## Streamlit Dashboard Kapsamı (MVP)
- Pending reviews listesi (en yeni üstte)
- Her review için: rendered MDX preview, side-by-side diff, kaynak (Linear/GitHub)
- AI confidence score gösterimi (yüksek/orta/düşük)
- 3 buton: Approve / Edit / Reject
- Filtre: pipeline tipine göre (doc / changelog / QA fix)
- İstatistik: bu hafta üretilen doc sayısı, onay oranı, ortalama review süresi

## Escalation Kuralları
- Review 24 saat beklediyse → Slack hatırlatma
- 48 saat sonra → team lead'e mention
- Acil doc update (security fix) → bypass flag + audit log

## Notification
- Slack: yeni review geldiğinde dashboard linki + özet
- Email: opsiyonel, haftalık pending review digest
