# Integration Test Report

**Tarih:** 2026-04-02
**Test dosyaları:** tests/integration/test_webhook_to_db.py + test_full_pipeline_flow.py
**Sonuç:** Tüm integration testler geçti

---

## Test Dosyaları

| Dosya | Test Sayısı | Kapsam |
|-------|------------|--------|
| test_webhook_to_db.py | 15 | Webhook filtering, admin CRUD, DLQ basic |
| test_full_pipeline_flow.py | 12 | Full lifecycle, publish flow, error recovery |
| **Toplam** | **27** | |

---

## Senaryo Kapsamı

### Senaryo 1: Webhook → Task Dispatch → DB
| Test | Ne doğruluyor |
|------|-------------|
| `test_linear_webhook_dispatches_and_returns_task_id` | Celery .delay() çağrılıyor, task_id dönüyor |
| `test_db_record_created_on_pending_review` | PENDING_REVIEW kaydı target_path, doc_title, confidence, token_usage ile |

### Senaryo 2: Approval → Git PR
| Test | Ne doğruluyor |
|------|-------------|
| `test_approve_triggers_publisher_mock` | DocPublisher.publish() çağrılıyor, PUBLISHED status, pr_url kaydediliyor |
| `test_approve_uses_stored_target_path` | Claude'un önerdiği target_path kullanılıyor (hardcode değil) |
| `test_approve_fallback_target_path_when_none` | target_path None ise `generated/{id}.mdx` fallback |

### Senaryo 3: Reject → Log
| Test | Ne doğruluyor |
|------|-------------|
| `test_reject_stores_reason_and_timestamp` | REJECTED status, reviewer_notes, reviewed_at |
| `test_reject_does_not_trigger_publisher` | DocPublisher hiç çağrılmıyor |

### Senaryo 4: Dead Letter Queue
| Test | Ne doğruluyor |
|------|-------------|
| `test_failed_task_appears_in_dlq` | Failed task DLQ endpoint'te görünür |
| `test_dlq_filter_by_pipeline` | Pipeline bazlı filtreleme çalışıyor |
| `test_discard_removes_from_active_dlq` | Discard sonrası failed listesinde yok |
| `test_publish_failure_reverts_to_pending` | Publish fail → PENDING_REVIEW'a rollback, error log |

### Full Lifecycle
| Test | Ne doğruluyor |
|------|-------------|
| `test_create_approve_publish_lifecycle` | Create → pending reviews'da görün → approve → publish → published'da → stats güncellendi |

---

## Toplam Test Sayısı (Proje Geneli)

```
180 passed, 0 failed, 10 deselected (slow) — 31.6s
```

| Kategori | Sayı |
|----------|------|
| Unit: schemas, validators, exceptions | 22 |
| Unit: webhook security + handlers | 38 |
| Unit: logging + alerts | 15 |
| Unit: pipeline helpers | 23 |
| Unit: RAG pipeline | 22 |
| Prompt: schema-only + golden format | 26 |
| Integration: webhook filtering + admin | 15 |
| Integration: full pipeline flow | 12 |
| Prompt: regression (slow, deselected) | 10 |
| **Toplam (active)** | **180** |
