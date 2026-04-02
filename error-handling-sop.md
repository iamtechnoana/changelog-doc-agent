# SOP: Pipeline Hata Yönetimi ve Veri Kurtarma

**Versiyon:** 1.0 | **Tarih:** 2026-04

## Amaç
Pipeline hatalarında veri kaybını önlemek ve başarısız task'ları kurtarmak.

## Ön Koşullar
- [ ] Celery dead letter mekanizması yapılandırılmış (on_failure callback)
- [ ] İşlem logları DB'de tutuluyor (task ID, input, çıktı, timestamp, status)
- [ ] Streamlit dashboard'da "Failed Jobs" sekmesi çalışıyor

## Adımlar

### 1. Hasarı tespit et
**Kontrol:**
- Dashboard → Failed Jobs sekmesi → başarısız task sayısı
- Hangi pipeline'lar etkilendi (doc-generate, doc-qa, changelog)
- Hata tipi: geçici mi (Claude API timeout) yoksa kalıcı mı (Pydantic validation)
**Komut:** `celery -A src.celery_app inspect reserved` (kuyruktaki task'lar)

### 2. Kaynağı durdur (gerekirse)
- Celery worker'ı duraklat: `celery -A src.celery_app control cancel_consumer default`
- Veya spesifik pipeline queue'sunu: `celery -A src.celery_app control cancel_consumer doc-generate`
- n8n'den yeni event'ler Celery'ye ulaşamaz ama n8n kendi retry'ını yapar
- Ekibe bildir: "pipeline duraklatıldı, [X] dk içinde düzelecek"

### 3. Hata analizi
- **Geçici hatalar** (Claude API timeout, rate limit): doğrudan retry
- **Kalıcı hatalar** (Pydantic validation fail): input verisini incele, prompt veya schema düzelt
- **Kısmi işleme**: draft oluşturulmuş ama Git PR açılamamış → sadece PR adımını retry

### 4. Kurtarma
**Geçici hatalar için:**
- Dashboard → Failed Jobs → "Retry All" veya `make retry-failed`
**Beklenen:** Task'lar yeniden işlenir

**Kalıcı hatalar için:**
- Sorunu düzelt (prompt/schema/code)
- Test: `make test`
- Deploy, sonra retry

**Kaçırılan webhook event'leri için:**
- Linear: httpx ile son X saatteki completed issue'ları çek
- GitHub: PyGithub ile son X saatteki merge edilen PR'ları çek
- Manuel task oluştur: `make trigger-pipeline pipeline=doc-generate input='{"issue_id": "..."}'`

### 5. Doğrulama
- [ ] Dashboard'da Failed Jobs sayısı 0 (veya sadece gerçekten işlenemezler)
- [ ] Celery worker aktif ve yeni event'leri işliyor
- [ ] Kaçırılan doc'lar için dashboard'da pending review oluşmuş
- [ ] Spot check: 3-5 kurtarılan task'ın çıktısı doğru mu

### 6. Pipeline'ı yeniden başlat
**Komut:** `celery -A src.celery_app control add_consumer default`
- İlk 10 task'ı izle: hata tekrarlanıyor mu
- Dashboard'da yeni failed job oluşuyor mu

## Geri Alma
1. Retry başarısız → input verisini kaydet, Linear'da ticket aç
2. Büyük veri kaybı → Linear/GitHub API'den bulk import script
3. Manuel düzeltme: son çare, her düzeltmeyi `docs/incidents/` altında logla
