# Baştan Strateji ve Adım Adım Plan (2026-12-09)

> Bu doküman `2026-12-08-sistem-toparlama-design.md`'nin yerini alır. O doküman "elimizdeki sistemi
> toparla" diyordu; deneme Short'u (Blockbuster, 28 sn) gösterdi ki sorun düzen değil **kalite**:
> alakasız stok görüntü, hikâyesiz metin, uydurulan olgular. Bu yüzden sıra değişti:
> **önce kaliteyi kanıtla, sonra otomatikleştir.**

---

## 1. Ne yapıyoruz (strateji)

| Konu | Karar | Neden |
|---|---|---|
| Amaç | Para, uzun vade (6–12 ay) | Sahibin kararı |
| Platform | YouTube, tek kanal, İngilizce | En yüksek reklam geliri; tek yere odak |
| Niş | İş & para hikâyeleri: "X nasıl battı / yükseldi / Y neden böyle yapıyor" | Reklamverenin en çok ödediği nişlerden; konu bitmez |
| Ana ürün | 8–12 dk belgesel (16:9) | Gelir ve izlenme saati uzun videodan gelir |
| Yan ürün | Uzun videodan kesilen Shorts | Vitrin/abone; ayrı üretim yok |
| Görsel tarz | **Hareketli grafik + arşiv fotoğrafı** (harita, grafik, zaman çizelgesi, belge/manşet, logo, Ken Burns'lü fotoğraf) | Bu nişte izlenen kanalların dili; kodla, ücretsiz, tutarlı üretilebilir. Stok video yalnızca dolgu. |
| Ses | Yerel açık kaynak ses (Kokoro → gerekirse Chatterbox/Qwen3-TTS), GPU'da | Ücretsiz; ElevenLabs yalnızca kanal tutununca |
| İnsan rolü | Sahip haftada 5–10 saat: konu seçer, senaryo okur, video izler, onaylar | Kalite + YouTube "şablon içerik" politikasına karşı güvence |
| Maliyet | ~0 TL/ay başlangıç | Sahibin kararı |

**Başarı ne demek (sırayla):**
1. Sahip kendi videosunu izleyip "bunu ben de sonuna kadar izlerdim" diyor.
2. Yayınlanan videolarda 30. saniyede izleyicilerin ~%60+'ı hâlâ izliyor; ortalama izlenme oranı %30–50.
3. Düzenli ritim: 4 hafta boyunca haftada 1 uzun + 3–4 Short.
4. Kanal 1.000 abone / 4.000 saat eşiğine doğru düzenli büyüyor.

**Başarısızlık sayılanlar (çalışsa bile):** onaysız yayın; uydurma olgu; alakasız stok görüntü;
şablon hissi veren seri üretim; sahibin 10 saati aşan haftası; haber vermeden çöken hat.

---

## 2. Araştırma bulguları (özet)

- **İzlenen örnekler:** MagnatesMedia (koyu, sinematik hareketli grafik, kaydırmalı fotoğraflar,
  yükseliş-çöküş hikâyeleri), Company Man (tek şirket vaka analizi, sinematik anlatım), Modern MBA
  (8–15 dk sıkı vaka senaryosu). Ortak dil: **tek şirket, tek karar, tek ders** + grafik/harita +
  güçlü anlatım. Gelir tahminleri üçüncü taraf ve çok değişken (ör. 600 bin izlenmede ayda
  6–18 bin $ iddiası) — kesin değil.
- **İzleyici tutma:** Uzun videoda %30–50 ortalama izlenme "iyi" sayılıyor; 30. saniyede ~%60–70
  hedef. Kanca ilk 3–8 saniyede, başlık/kapakla aynı vaadi vermeli; "markalı intro" yok; sonucu
  vaat edip sona sakla (açık döngü). (Kaynaklar araç bloglarından; kesin standart değil.)
- **Yapay zekâ politikası:** Yapay zekâ sesiyle anlatım yasak değil; gerçekçi sahte görüntü/başka
  birinin sesini taklit etmek beyan gerektirir; beyan gelir kaybettirmez. Asıl risk "inauthentic
  content": şablondan seri üretim. → Her videoda gerçek araştırma, insan kontrolü, özgün kurgu.
- **Telif:** Adil kullanım (fair use) vaka bazlı; yorum katan belgesel kullanımı lehine ama garanti
  yok. → Öncelik **kamu malı + Creative Commons (Wikimedia, atıf açıklamada)**; telifli fotoğraf
  yalnızca gerekirse, kısa ve yorumlu. Logolar kısa ve bilgilendirici kullanılır. Bu hukuki tavsiye değil.
- **Yerel ses:** Kokoro-82M ~2–3 GB VRAM, Apache lisans → ticari kullanım uygun. Daha canlı ses için
  Chatterbox Turbo / Qwen3-TTS (lisansı model kartında doğrulanmalı). 6 GB'lık RTX 3050'ye uyar.
- **Hareketli grafik aracı:** Remotion (React ile kodla video) harita, grafik, zaman çizelgesi için
  belgelenmiş; kelime zaman damgalarıyla sahne senkronu yapılabiliyor. **Repoda zaten var**
  (`remotion-pipeline/`, KenBurns/LowerThird/KineticSubtitles bileşenleri). Tek kişilik kullanımda ücretsiz.

---

## 3. Nasıl yapacağız (üretim modeli)

Bir videonun yolculuğu — her istasyonun sahibi belli:

| # | İstasyon | Kim/ne yapar | Sahibin işi |
|---|---|---|---|
| 1 | Konu | LLM 5 aday önerir (neden izlenir + kaynak var mı) | Birini seçer (1 dk) |
| 2 | Araştırma | LLM + Wikipedia/kaynaklar → **olgu kartları** (her olgu + URL) | — |
| 3 | Senaryo | LLM olgu kartlarından yazar; kanca, açık döngü, 3 perde, ders; her cümle bir olguya bağlı | Okur, "sıkıcı/anlamadım" işaretler (30–60 dk) |
| 4 | Sahne planı | Her paragraf için görsel tipi: harita / grafik / zaman çizelgesi / fotoğraf / manşet / stok dolgu | — |
| 5 | Görsel toplama | Wikimedia (lisans + atıf kaydı), şirket verisi → grafik verisi | — |
| 6 | Ses | Yerel TTS, kelime zaman damgası | — |
| 7 | Kurgu | Remotion: sahne şablonları + Ken Burns + altyazı + müzik | — |
| 8 | Kontrol | Teknik kontrol (süre, senkron, siyah kare) | İzler, onaylar (15–20 dk) |
| 9 | Yayın | YouTube'a yükle, `publishAt` ile zamanla; açıklamada kaynak + bölümler | — |
| 10 | Shorts | Uzun videodan 3–4 en güçlü an → 9:16 | Toplu onay (5 dk) |
| 11 | Ölçüm | YouTube Analytics → haftalık Türkçe Telegram raporu | Okur, sonraki haftaya karar (30 dk) |

**Altın kural:** sahibin onayladığı senaryo değişmez; render ondan sonra.

---

## 4. Elimizdekiler → ihtiyaç

| Yetenek | Durum | Karar |
|---|---|---|
| `video-worker` iskeleti (FastAPI, iş durumu, Telegram onay, yayın kaydı) | Çalışıyor, hatalı noktaları var | **Kalır** (omurga) |
| Telegram onay botu | Var | **Kalır**, senaryo onayı eklenir |
| YouTube yayıncı + Analytics | Var; token ölü | **Kalır**, yeniden yetkilendirme |
| `fact_verify`, `script_claims`, `provenance` | Var (Shorts için) | **Uyarlanır** → olgu kartları |
| `documentary_v2` (beat planner, providers, assembly) | Var, 9:16 | **Parça parça alınır** (sahne planı, Wikimedia provider) |
| `remotion-pipeline` | Deneysel, host'ta | **Ana kurgu motoru olur** |
| FFmpeg `render.py` / stok yolu | Çalışıyor, kalite düşük | Shorts kesimi + teknik işler için kalır |
| ElevenLabs / Edge TTS | Ücretli / bu ağdan erişilemiyor | Yerine yerel TTS |
| `/studio` paneli | Var | İsteğe bağlı; Telegram yeterli |
| 7 diğer platform, n8n, Caddy/tünel, görsel kart hattı, AI video (Kling/Fal) | Kullanılmıyor | **Dondurulur**, sonra silinir |
| AIRouter (20128) | Kendiliğinden kapanıyor | Geliştirmede kullanılabilir; üretimde yedekli sağlayıcı zinciri |

---

## 5. Adım adım plan

Her adımın bir **çıkış kapısı** var: geçmeden sonraki adıma geçilmez. Kapıyı sahibin gözü açar.

### Adım 0 — Zemin (1–2 gün)
- Onaysız Windows görevini kapat; canlı dalı commit'le (yarım iş ayrı dala).
- LLM sağlayıcı zinciri (AIRouter + ücretsiz yedek) ve düştüğünde Telegram uyarısı.
- Deneme sırasında çıkan 4 üretim-durduran hatayı düzelt (klip indirme yeniden deneme/atla,
  proxy fake-IP aralığı ayarı, FAL 403'te stok yedeği, Edge yerine yerel TTS).
- Yerel TTS kurulumu (Kokoro), 3 ses örneği → **sahip sesi seçer.**
- **Kapı:** bir komutla uçtan uca Short hâlâ üretiliyor (kalite değil, çalışırlık).

### Adım 1 — "Altın sahne" pilotu (3–5 gün)
- Tek hikâye (öneri: Blockbuster vs Netflix), **60 saniyelik** açılış sahnesi, hedef tarzda:
  kanca → harita/grafik ("9.000 mağaza → 1") → arşiv fotoğrafı → manşet → açık döngü.
- Remotion'da 4–5 sahne şablonu: Harita, Sayı/Grafik, Zaman çizelgesi, Fotoğraf+Ken Burns, Manşet.
- Sahibin yorumuna göre en fazla 3 tur düzeltme.
- **Kapı:** sahip "bunu izlerdim" diyor. Demezse dur ve tarzı/nişi yeniden konuş — sistemi büyütme.

### Adım 2 — İlk tam video, yarı elle (1 hafta)
- Aynı hikâyenin 8–10 dk'lık tam videosu. Senaryo makine + sahip; kurgu şablonlarla, eksikler elle.
- Araştırma → olgu kartları → senaryo onayı → render akışı ilk kez uçtan uca.
- **Kapı:** sahip + 2–3 tanıdık sonuna kadar izliyor; "nerede sıkıldın?" notları toplanır.

### Adım 3 — Kanal ve ilk 3 yayın (1–2 hafta)
- YouTube kanalı: isim, logo, banner, açıklama (mevcut kanal "Peak Motivation" kullanılacak mı → karar).
- Google Cloud uygulamasını Production'a al, yeniden yetkilendir (sahip; rehberli).
- 3 video yayınla (Adım 2'deki + 2 yeni). Her biri için 30. saniye tutma ve ortalama izlenme ölç.
- **Kapı:** veriler geliyor; en az bir videoda 30. saniyede %50+ tutma.

### Adım 4 — Tekrar eden işleri otomatikleştir (2–3 hafta)
- Adım 2–3'te elle yapılan her şey sırayla makineye: konu önerisi, olgu kartları, sahne planı,
  görsel toplama, render, yükleme. Her otomasyon "sahip yine aynı kaliteyi görüyor mu" ile test.
- **Kapı:** bir video için sahibin toplam süresi ≤ 2 saat.

### Adım 5 — Shorts kesici + haftalık rapor (1 hafta)
- Uzun videodan 3–4 Short (9:16 yeniden kadraj + altyazı), toplu onay, `publishAt` takvimi.
- Pazartesi Telegram raporu: ne tuttu, ne tutmadı, öneri.
- **Kapı:** bir hafta boyunca ritim (1 uzun + 3–4 Short) sorunsuz.

### Adım 6 — Ritim ve büyüme (sürekli)
- 4 hafta istikrar → haftada 2 uzun + ~günlük Short'a çık (sahibin süresi yetiyorsa).
- Veriye göre konu/kanca/kapak ayarı. 1.000 abonede ElevenLabs'i değerlendir.
- Dondurulan kodun silinmesi, küçük temizlik turları.

**Toplam:** düzenli yayına ~6–9 hafta. Ama ilk "izlenir mi?" cevabı **Adım 1'de, ~1 hafta içinde.**

---

## 6. Sahibin vermesi gereken kararlar (soru-cevap sırası)

1. **Ses:** 3 yerel ses örneğinden hangisi? (Adım 0'da dinletilecek.)
2. **Pilot hikâye:** Blockbuster vs Netflix mi, başka bir şirket mi? (Önerim: Blockbuster — olgular net, görsel malzeme bol.)
3. **Kanal:** mevcut "Peak Motivation" kanalı mı, yeni kanal mı? (Önerim: yeni kanal — eski kanalın
   "dark wealth motivasyon" izleyicisi bu nişe uymaz ve geçmiş videolar algoritmayı karıştırır.)
4. **Tarz onayı:** Adım 1 sonunda "izlerdim / izlemezdim".
5. **İlk izleyiciler:** Adım 2'de videoyu izletecek 2–3 tanıdık.

Mühendis kararları (itiraz edilebilir): İngilizce; hareketli grafik + arşiv tarzı; Remotion ana
kurgu motoru; yerel TTS; diğer platformlar dondurulur; kalite kanıtlanmadan otomasyon büyütülmez.

---

## 7. Riskler

| Risk | Önlem |
|---|---|
| Kalite yine "slop" çıkar | Adım 1 kapısı: izlenmezse dur, büyütme |
| LLM olgu uydurur | Olgu kartı zorunlu; kaynaksız cümle senaryoya giremez |
| Telif şikâyeti | Önce kamu malı/CC; atıf açıklamada; telifli içerik kısa ve yorumlu |
| Sahibin motivasyonu düşer (sonuç geç gelir) | Haftalık görünür ilerleme; ilk kanıt 1 haftada |
| Dizüstü kapalı / ağ sorunları | `publishAt`; kaçan iş yakalama; hata Telegram'a |
| Ücretsiz LLM katmanı kısılır/değişir | Sağlayıcı zinciri; senaryo adımı en fazla birkaç çağrı |

## Kaynaklar
- https://www.overseeros.com/blog/top-faceless-business-case-study-youtube-channels
- https://faceless.my/youtube/faceless-business-documentary-channels/
- https://vidiq.com/blog/post/increase-audience-retention-youtube/
- https://uppbeat.io/blog/youtube-growth/youtube-analytics/youtube-audience-retention
- https://support.google.com/youtube/answer/14328491
- https://support.google.com/youtube/answer/9783148
- https://www.jdsupra.com/legalnews/tenth-circuit-affirms-fair-use-of-8938693/
- https://localaimaster.com/blog/best-local-tts-models
- https://pinggy.io/blog/best_open_source_self_hosted_text_to_speech_models/
- https://www.remotion.dev/
- https://support.google.com/youtube/answer/72851
