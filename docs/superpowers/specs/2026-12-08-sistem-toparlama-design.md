# Sistem Toparlama — Tasarım (2026-12-08)

## 1. Niyet ve neden

Sahibin hedefi **uzun vadede (6–12 ay) para kazanmak**. Bugünkü sistem yetenek olarak zengin
(4 üretim motoru, 8 yayıncı, kalite kapıları, ~918 test) ama **20 gündür tek video çıkmadı** ve
gelir üretecek bir yayın ritmi hiç oluşmadı. Sahibin kendi teşhisi: "her şeyi bir anda istedim".

Bu tasarım yeni özellik eklemek için değil; elimizdekini **tek bir ana hatta toplayıp düzenli,
ölçülen yayın** çıkarmak için.

## 2. Hedefler

- YouTube'da tek İngilizce kanal: **iş & para hikâyeleri belgeseli** (şirket çöküşleri, servetlerin
  kaynağı, skandallar).
- Ritim:
  - İlk 4 hafta: **haftada 1 uzun video (8–15 dk, 16:9) + 3–4 Short** (iki günde bir).
  - 5. haftadan itibaren, sahibin onay süresi yetiyorsa: haftada 2 uzun + ~her gün Short.
- Shorts uzun videodan kesilir (ayrı üretim değil); uzun video hattı hazır olana kadar mevcut
  Shorts hattı geçici olarak kullanılır (bkz. §7 Faz 1).
- İnsan-döngüde: sahip haftada **5–10 saat** — konu seçer, senaryo okur ("burası sıkıcı"),
  videoyu izler, onaylar. Uzmanlık gerektirmez; izleyici gözü yeter.
- Maliyet **şimdilik ~0**: yerel GPU + ücretsiz katmanlar. Ücretli ses (ElevenLabs) yalnızca kanal
  tutunduğunda (öneri eşiği: 1.000 abone) açılır.
- Her yayın ölçülür: izlenme, izlenme süresi/tutma, abone. Haftalık sade Türkçe rapor.

## 3. Hedef dışı (şimdilik yok)

- TikTok, Instagram, Facebook, Threads, X, LinkedIn, Pinterest yayını (kod silinmez, devre dışı).
- Remotion hattı, n8n, Cloudflare tüneli + Caddy (Instagram için vardı; IG yok → gereksiz).
- Görsel (image) kart hattı (`/generate-image`).
- Tamamen otonom (onaysız) yayın.
- AI video üretimi (Kling/Fal video) ana hatta; en fazla nadir tek sahne yedeği.
- Yeni motor/çerçeve yazmak.

## 4. Anti-hedefler (çalışsa bile başarısızlık sayılır)

- Sahibin onayı olmadan YouTube'a `public` yükleme.
- Şablondan seri üretilmiş görünen içerik (YouTube "inauthentic content" politikası) —
  her video gerçek olgulara dayalı, kaynaklı bir hikâye olmalı.
- Sahibin haftalık işinin 10 saati aşması.
- Tek bir dış servis (yerel LLM yönlendiricisi, tek bir API anahtarı) düşünce hattın tamamen durması
  ve bunun kimseye haber verilmemesi.
- Ölçüm olmadan "kalite" iddiası: kalite kapıları izleyici verisiyle doğrulanmadan yeni kapı eklenmez.

## 5. Kısıtlar

- Donanım: dizüstü, Ryzen 7 7840HS, 16 GB RAM, **RTX 3050 6 GB**. Yerel ses (Kokoro), Whisper ve
  NVENC kodlama rahat; yerel LLM ile kaliteli uzun senaryo ve yerel video üretimi **yok**.
- Üretim bilgisayar açıkken olur; haftalık ritim için yeterli, kaçan iş yakalanmalı.
- Senaryo LLM'i: ücretsiz bulut katmanları (OpenRouter ücretsiz modeller, Gemini ücretsiz kotası),
  sırayla yedekli. **Abonelik hesaplarına (Claude Pro, ChatGPT, yerel airouter:20128) üretim
  bağımlılığı kurulmaz** — Kasım–Aralık çöküşünün ana sebebi buydu.
- Claude Pro / Antigravity = "mühendisler": sistemi kurar, tamir eder; fabrikanın parçası değil.
- YouTube Partner eşikleri (Aralık 2026): 1.000 abone + 4.000 saat (12 ay) veya 10M Shorts izlenmesi
  (90 gün); basına göre Şubat 2027'den yeni başvurana 8.000 saat / 20M. **Uzun video izlenme saati
  birincil hedef metriktir.**
- Canlı kod `cursor/hybrid-flux-architecture` dalında (main'in 92 commit önünde, 40 commit'lenmemiş
  dosya). Tüm iş bu dalın üzerinden yürür; `main` bayat.

## 6. Yaklaşımlar

| | Yaklaşım | Artı | Eksi |
|---|---|---|---|
| **A (seçildi)** | **Toparla ve daralt**: mevcut `video-worker` çekirdek kalır, belgesel yolu ana hat olur, gerisi dondurulur | Emek ve testler korunur, ilk düzenli yayına en kısa yol | Kodun bir kısmı karmaşık kalır, temizlik turlarla |
| B | Sıfırdan sade yeni proje, eski modüllerden kopya | Temiz yapı | Haftalar; "hepsini birden" hatasını tekrarlama riski |
| C | Yarı manuel: sistem paket hazırlar, kurgu CapCut/DaVinci'de | Neredeyse kodsuz | Sahip kurgu bilmiyor; 10 saati tek başına yer |

Sahip A'yı seçti: "a mantıklı".

## 7. Tasarım

### Ana hat (hedef durum)

```
Konu önerisi (LLM, 5 aday + gerekçe) ──► Telegram: sahip seçer
Araştırma (LLM + Wikipedia/kaynaklar) ──► olgu listesi + kaynak URL'leri (provenance)
Senaryo (LLM, ~1.300–2.000 kelime, bölümlü) ──► Telegram/Studio: sahip okur, işaretler ──► LLM düzeltir
Ses: Kokoro (yerel GPU)          Altyazı zamanlaması: Whisper (yerel)
Görüntü: Wikimedia arşiv + Pexels/Pixabay stok (documentary_v2 providers, provenance'lı)
Kurgu: FFmpeg 1920x1080 (+NVENC), Ken Burns, bölüm geçişleri, müzik
Kapak + başlık + açıklama + bölüm zaman damgaları
──► Telegram önizleme: sahip izler, onaylar ──► YouTube (unlisted→public sahibin onayıyla)
Kesici: uzun videodan 3–4 Short (9:16, en güçlü anlar) ──► sahip toplu onay ──► takvimli yayın
Ölçüm: YouTube Analytics → performans defteri → haftalık Türkçe rapor
```

### Çalışma ortamı
- **Host Python** (Docker değil) — GPU'ya doğrudan erişim; tek süreç `video-worker` (FastAPI +
  Telegram dinleyici). `/studio` paneli yerelde kalır.
- **Tek zamanlayıcı**: Windows Görev Zamanlayıcı yalnızca `video-worker`'ı açılışta başlatır;
  üretimi `video-worker` içindeki takvim + kaçan-iş yakalama yönetir. n8n ve eski
  `PeakMotivation*` görevleri kaldırılır.
- Tek `MEDIA_DIR`, tek konu geçmişi, tek `jobs.db`.

### Fazlar

**Faz 0 — Kanamayı durdur (1–2 gün)**
- Onaysız `PeakMotivationNoonShorts` görevini kapat.
- YouTube OAuth: refresh token ölü (`400`). Google Cloud uygulamasını "Production"a al (test modu
  7 günde token öldürür), yeniden yetkilendir.
- LLM: `LLM_API_URL` airouter'dan çıkar; ücretsiz sağlayıcı zinciri + hepsi düşerse Telegram uyarısı.
- Canlı daldaki 40 dosyayı incele-commit'le; dalı tek gerçek kaynak ilan et.

**Faz 1 — Shorts hemen başlasın (1 hafta)**
- Mevcut Shorts hattı (stok yol) niş = iş & para hikâyeleri; ses Kokoro; onay Telegram.
- İki günde bir 1 Short. Amaç: uçtan uca yayın + ölçüm döngüsünü gerçek veriyle oturtmak.
- Bilinen hatalar: Telegram onayında yayının event loop'u bloklaması, `/generate`'in senkron
  işleri, kısmi başarıda dosya silme (yalnız YouTube kalınca daha az kritik ama düzelt).

**Faz 2 — Uzun video hattı (2–3 hafta)**
- Bugün yok: tüm kod 9:16 / 55–65 kelime. Yeni: uzun senaryo üretimi (bölümlü, araştırma
  destekli), 16:9 kurgu, bölüm başlıkları. `documentary_v2` beat planner / assembly / providers
  yeniden kullanılır; boyut parametrikleşir.
- Sahip senaryo onayı **render'dan önce** (GPU/zaman israfını önler).

**Faz 3 — Kesici + ölçüm (1 hafta)**
- Uzun videodan Short kesici (senaryodaki işaretli "kanca" anları → 9:16 crop + altyazı).
- Haftalık rapor: video başına izlenme, ortalama izlenme süresi, abone kazancı; "ne tuttu".

**Faz 4 — Dondurma/temizlik (sürekli, küçük turlar)**
- Devre dışı yayıncılar, Remotion, n8n, Caddy/tünel, image hattı, kullanılmayan bayraklar:
  önce kapatılır, 4 hafta sorun çıkmazsa silinir.

### Başarı ölçütleri
- 4 hafta boyunca planlanan ritmin ≥%90'ı yayınlandı.
- Sahibin haftalık süresi ≤10 saat (kendi beyanı).
- Hiçbir hafta sessiz çöküş yok: her hata Telegram'a düştü.
- 12 haftada: uzun videolarda ortalama izlenme süresi trendi yukarı; kanal ilk 1.000 aboneye doğru.

## 8. Sahibin verdiği kararlar
- Hedef para, uzun vade. Haftada 5–10 saat. Niş fark etmez (seçim mühendise bırakıldı).
- İngilizce okur, sorun değil. Yaklaşım A. Ritim: ilk 4 hafta 1 uzun + 3–4 Short, sonra 2 + günlük.
- Maliyet şimdilik minimum; elde Antigravity, RTX 3050 dizüstü, Claude Pro var.

## 9. Mühendisin kararları (sahip düzeltebilir)
- Niş: iş & para hikâyeleri belgeseli, İngilizce.
- Uzun video ana ürün; diğer platformlar dondurulur.
- Shorts, uzun hat hazır olana kadar mevcut Shorts hattından (Faz 1) — sonra kesiciye geçer.
- Host Python, Docker yok; tek zamanlayıcı `video-worker` içinde.
- ElevenLabs açma eşiği: 1.000 abone.

### Gözden geçirme sonrası netleşenler (mühendis kararı)
- **Başlangıç noktası:** `cursor/hybrid-flux-architecture` dalı. Faz 0'da 40 commit'lenmemiş dosya
  önce testle sınıflanır (`python -m pytest tests -q`), sonra mantıklı parçalar halinde commit'lenir;
  yarım/deneysel olan ayrı bir `wip/` dalına ayrılır, ana hatta girmez.
- **Elle yapılacak OAuth adımları sahibe aittir** (Google Cloud'u Production'a alma, yeniden
  yetkilendirme; kapsamlara `yt-analytics.readonly` da eklenir → rapor için ikinci onay gerekmez).
  Mühendis adım adım rehber verir. Bu bitene kadar yayın "kuru çalışma" (yüklemeden) modunda test edilir.
- **Onay tek adımdır:** sahibin "Onayla"sı = YouTube'a yükle + `publishAt` ile takvimli yayın.
  Yayın saatine kadar Telegram'dan "İptal" mümkün (video private'a çekilir).
- **Shorts toplu onay:** tek Telegram mesajında 3–4 önizleme, her birinin kendi Onayla/Reddet düğmesi.
  Takvim YouTube'un `publishAt`'i ile — bilgisayar kapalı olsa da yayın gider.
- **Uzun video kabul ölçütleri (teknik):** süre 8–15 dk; ses-görüntü senkron; siyah/donuk kare yok;
  klip tekrar oranı mevcut eşikte; açıklamada kaynak listesi ve bölüm zaman damgaları. Mevcut 9:16
  kapılarından yalnız formattan bağımsız olanlar taşınır; yeni kalite kapısı eklenmez.
- **Doğruluk:** sahip olgu denetlemez. Senaryo bölüm bölüm, kaynaktan yazılır; mevcut
  `fact_verify.py` / `script_claims.py` her iddiayı kaynağa bağlar; kaynağa bağlanamayan iddia
  senaryodan çıkarılır. Adı geçen gerçek kişiler hakkında kaynaksız iddiaya tolerans sıfır.
- **Haftalık rapor:** Telegram'a, Pazartesi; veri YouTube Analytics API.
- **Test çıtası:** dondurulan yayıncıların testleri kod silinene kadar yeşil kalır; Faz 4'te kodla
  birlikte silinir. CI'daki "en fazla 3 skip" kuralı korunur.

### Deneme (spike) dersleri — 2026-12-09
Mevcut hatla yayınsız bir Short üretildi (Blockbuster vs Netflix, 28 sn). Faz 0'a eklenenler:
- **LLM olgu uyduruyor:** ücretsiz/yerel model "Disney Netflix'i aldı" yazdı. Kaynağa bağlı senaryo
  zorunlu; ayrıca `script_quality` aşaması onaylı senaryoyu sessizce yeniden yazdı (altyazıda
  senaryoda olmayan cümleler). Kural: **sahibin onayladığı metin render'da değişmez.**
- **Klip indirme hatası tüm işi öldürüyor:** `stock_media.fetch_stock_clips` içinde `_download_file`
  try'sız; tek ağ kopması / 80 MB üstü klip = iş biter. Klip başına yeniden deneme + atla.
- **`safe_download` bu makinede her indirmeyi engelliyor:** proxy/VPN "fake-IP" DNS'i 198.18.0.0/15
  döndürüyor, SSRF kontrolü bunu özel ağ sayıyor. Ortam ayarıyla izin verilebilir aralık gerekli.
- **`DIRECTOR_ENABLED` açıkken FAL 403 stok yedeğe düşmüyor, işi durduruyor.**
- **Edge TTS bu ağdan erişilemiyor** (7.2.8'de 403, 7.4.2'de zaman aşımı) → ücretsiz ses için Kokoro şart.
- **AIRouter (20128) kendiliğinden kapanıyor**; başlangıç kısayolu yeniden kaybolmuş olabilir.
- **Stok görüntü alakası zayıf:** arama terimleri cümle parçasından üretiliyor, Blockbuster görüntüsü
  hiç gelmedi. Uzun hatta Wikimedia arşivi + sahne başına somut arama terimi.

## 10. Builder'a bırakılanlar
- Ücretsiz LLM sağlayıcı sırası ve uzun senaryo için model seçimi.
- `documentary_v2` parçalarından hangilerinin uzun hatta doğrudan uyduğu, hangilerinin uyarlanacağı.
- Kokoro ses seçimi, Whisper model boyutu (6 GB VRAM sınırı).
- Short kesici için "en güçlü an" seçim yöntemi.
- Dondurulan kodun silinme zamanlaması.
