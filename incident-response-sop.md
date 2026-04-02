# SOP: Incident Response

**Versiyon:** 1.0 | **Tarih:** 2026-04

## Severity Tanımları
- **P1:** Tüm pipeline'lar durmuş, webhook'lar yanıt vermiyor, dashboard erişilemez
- **P2:** Bir pipeline bozuk (ör. changelog çalışmıyor), diğerleri sağlam
- **P3:** Performans düşük, Celery queue birikiyor, gecikmeli işleme
- **P4:** Kozmetik (yanlış log formatı, eksik metric)

## Adımlar

### 1. Tespit ve sınıflandırma (5 dk)
- Sorunu doğrula: hangi pipeline/webhook/servis etkilendi
- Severity belirle (P1-P4)
- Etki alanı: kaç task etkilendi, veri kaybı var mı
**Komut:**
```bash
curl http://prod:8000/health
celery -A src.celery_app inspect active
celery -A src.celery_app inspect reserved
```

### 2. İletişim (P1-P2 için hemen)
- Slack #alerts kanalına yaz: severity + etki + kim bakıyor
- P1: ilgili kişileri mention et

### 3. Müdahale
- **Celery queue birikiyor:** Worker sayısı artır: `celery -A src.celery_app worker --concurrency=4`
- **FastAPI yanıt vermiyor:** Container restart → health check
- **Claude API hatası:** Rate limit mi kontrol → status.anthropic.com
- **Redis bağlantı koptu:** Redis service restart, Celery worker restart
- **n8n webhook forward etmiyor:** n8n dashboard'dan workflow status kontrol
- **Son deploy sonrası mı:** Evet → rollback (deployment SOP geri alma)

### 4. Düzeltme
- Branch: `hotfix/incident-[tarih]-[açıklama]`
- Düzelt → test (`make test`) → hızlı deploy (P1 için staging atlanabilir)
- Dead letter'daki başarısız task'ları kontrol: dashboard "Failed Jobs" sekmesi

### 5. Kurtarma
- Failed task'ları dashboard'dan veya `make retry-failed` ile retry
- Kaçırılan webhook event'leri: Linear/GitHub API'den son event'leri çek
- Eksik doc review'ları varsa pipeline'ı manuel tetikle

### 6. Post-mortem (48 saat içinde)
- Dosya: `docs/incidents/[tarih]-[kısa-açıklama].md`
- İçerik: zaman çizelgesi + kök neden + etki + önleme aksiyonları
- Aksiyon öğeleri Linear'da ticket'a dönüştür
