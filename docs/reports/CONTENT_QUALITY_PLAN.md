# İçerik Kalitesi: Teşhis, Açık Kaynak Araştırması ve Çözüm Planı

**Tarih:** 2026-11-07 · **Tetikleyici:** operatör geri bildirimi — "içerik/görüntüler anlamsız, baştan aşağı üretim kalitesi çok kötü"

> **Uygulama durumu (2026-11-07):**
> - ✅ **S2 VLM stok filtresi — TAMAMLANDI.** `app/stock_gate.py` (yeni) + `fetch_stock_clips`'e
>   `verify_fn` kancası (reddedilen klip silinir, kimliği hariç tutulur, sıradaki aday denenir;
>   sahne başına 3 RED tavanı) + `pipeline.py` stock dalına `VISUAL_VERIFIER_ENABLED`
>   (default OFF) bayrağıyla bağlandı. Fail-open: VLM erişilemez/UNCERTAIN/hata → klip kabul.
>   Mock sağlayıcı bu yolda kullanılmaz (yalnız `RemoteVLMVerifier`; transport=auto →
>   GROQ_API_KEY varsa doğrudan Groq, yoksa gateway). 9 yeni test: `tests/test_stock_gate.py`.
> - ✅ **Geçiş temizliği — TAMAMLANDI.** `XFADE_TRANSITIONS`: `circleopen`/`smoothleft`
>   çıkarıldı; `fade`/`fadeblack`/`dissolve` kaldı (`app/render.py`).
> - ✅ **S3.3 sorgu zenginleştirme — TAMAMLANDI.** Sahne sorgusu türetiminde görsel prompt
>   artık senaryo cümlesinden ÖNCE kullanılıyor (`prompt_concrete_terms` ile somut özneler);
>   soyut anlatı cümleleri ("wealthy never raise their voice") alakasız b-roll'a yol açmıyor.
>   2 yeni test (`tests/test_stock_media.py`).
> - ✅ **S3.1 Kokoro TTS — TAMAMLANDI (opt-in).** `requirements-tts.txt` (kokoro 0.7.16 +
>   soundfile 0.14.0, torch ~2 GB nedeniyle ana imaja DAHİL DEĞİL), `Dockerfile`
>   `INSTALL_TTS=1` build arg, `TTS_PROVIDER=kokoro` + `KOKORO_VOICE` config/compose/env örneği.
>   Kurulu değilse veya dil desteklenmiyorsa (TR yok) otomatik ElevenLabs/edge zincirine düşer;
>   kelime zamanlaması ses süresinden orantılı tahmin edilir. 5 yeni test (`tests/test_tts.py`).
> - ✅ **S3.2 faster-whisper altyazı zamanlaması — TAMAMLANDI (opt-in).**
>   `app/whisper_timing.py` + `requirements-whisper.txt` (1.2.1) + `INSTALL_WHISPER=1` build arg +
>   `SUBTITLE_PROVIDER=whisper` / `WHISPER_MODEL` config/compose/env. Model yüklemesi süreç içinde
>   önbelleklenir; kurulu değil / hata / boş transkript → TTS zamanlamaları korunur (fail-open).
>   7 yeni test (`tests/test_whisper_timing.py`) — model/indirme olmadan, sahte `faster_whisper`.
> - ✅ **Repo sertleştirme (bu tur bulunan gerçek açıklar):**
>   - `split_screen.py`'deki ham Pexels HD indirmesi `safe_http_download`'a bağlandı (SSRF + 80 MB).
>   - `docker-compose.yml`: `VISUAL_VERIFIER_ENABLED` ve ilgili anahtarlar eklendi — **önceden
>     kapı Docker'da hiç açılamıyordu** (config'te vardı, compose'da yoktu).
>   - `VISUAL_VERIFIER_MAX_CANDIDATES` artık red tavanını gerçekten yönetiyor (tek ayar).
>   - `.env.example`: görsel kapı, publish recovery ve Phase 3 anahtarları belgelendi.
>   - `/health`: additive `visual_gate{enabled,vlm_available}` alanı (operatör görünürlüğü).
>   - `/studio`: Tailwind CDN sürüme sabitlendi (3.4.17), ARIA (dialog/status/aria-label),
>     medya yükleme hatası durumu; XSS yüzeyi yok (x-html/innerHTML kullanılmıyor) — testle kilitli.
> - Doğrulama: **tam suite + ruff + secret_scan + remotion typecheck** (aşağıdaki sonuçlara bakın).
> - ⏳ S1 (config: `VISUAL_ENGINE=flux_kenburns` + `VIDEO_VOICE_RATE=+4%`) — operatör kararı
>   (`FAL_KEY`/kredi ve ton tercihi). **`VIDEO_VOICE_RATE` varsayılanı +12% → +4% yapıldı**
>   (config + compose + .env.example); `flux_kenburns` hâlâ operatör kararı.
> - ⏳ S3.2 faster-whisper (çalışma anında ~1.6 GB model indirmesi — imaj/davranış kararı),
>   S4 yerel T2V (GPU kararı) — bilinçli olarak uygulanmadı.

## 1. Teşhis — videolar neden "anlamsız" görünüyor

Varsayılan üretim yolu (`VISUAL_ENGINE=stock` → `app/pipeline.py` → `app/stock_media.py`) katman katman şu sorunları taşıyor:

| # | Katman | Sorun (kodda ölçülmüş/okunmuş) | Etki |
|---|---|---|---|
| 1 | **Görsel seçimi kör** | `resolve_scene_queries` senaryo cümlelerinden anahtar-kelime sorguları üretir (`enrich_stock_query`, mod-seed ekleri hash ile döner) → Pexels'ten dönen **ilk** portre video indirilir. Anlamsal skorlama yok, görüntü doğrulaması yok. "The truly wealthy never raise their voice" cümlesi → "wealthy voice luxury" sorgusu → rastgele lüks b-roll. | **En büyük sorun.** Anlatımla görüntü alakasız. |
| 2 | Senaryo | 55–65 kelimelik tek-atış motivasyon metni; olgu/öykü derinliği script_quality katmanına rağmen sınırlı. | "Boş hissi". |
| 3 | Ses | edge-tts varsayılan ses + `VIDEO_VOICE_RATE=+12%` hız. | Robotik ve aceleye getirilmiş ton. **(Düzeltildi: varsayılan +4%.)** |
| 4 | Kurgu | `XFADE_TRANSITIONS` içinde `circleopen` gibi ucuz geçişler; her şeyde Ken Burns. | Amatör kurgu hissi. |
| 5 | Doğrulama | Kalite kapısı yalnız **teknik** (ses var mı, süre > 0 — `publish_quality.py`); **semantik** doğrulama yok. | Alakasız video yayına kadar gider. |

**Kritik bulgu:** Bu repoda çözümlerin çoğu **zaten yazılmış ama bayrakla kapalı**:
- `DIRECTOR_ENABLED` — entity/relevance gate'li fetch (`app/director.py`)
- `DOCUMENTARY_ENGINE_V2` — sağlayıcılı, VLM doğrulamalı, kurtarmalı tam yeniden yazım (Stage A→G)
- `VISUAL_ENGINE=flux_kenburns|hybrid|kling` — Fal Flux **konu-anchored** still'ler + Kling T2V (görüntü senaryo prompt'undan üretildiği için DAİMA alakalı)
- `app/documentary_v2/verifier/` — **çalışır durumda VLM doğrulayıcı** (mock/remote_vlm, Groq transport, önbellek) — ama stock yoluna bağlı DEĞİL

## 2. Açık kaynak araştırması

### 2.1 MoneyPrinterTurbo — harry0703/MoneyPrinterTurbo (140k ⭐, MIT)
Bu alanın fiili referans mimarisi. Bizimle aynı yığın (Python + FFmpeg + Pexels + LLM + TTS). Öğrenilecek temel ders:
- **LLM yalnız senaryo yazmaz; malzeme arama anahtar kelimelerini de çıkarır ve son görüntüyü de o seçer** ("提炼素材搜索关键词、决定成片画面"). İçerik ne kadar iyi anlaşılırsa malzeme o kadar yerinde.
- TTS katmanı: EdgeTTS (ücretsiz varsayılan) + ElevenLabs + **Kokoro (self-host)** + Chatterbox + Fish Audio.
- **faster-whisper** (large-v3-turbo) ile altyazı zamanlaması (TTS timestamp'lerinden daha doğru).
- Stok kaynakları: Pexels + Pixabay + **Coverr**.
- T2V API entegrasyonları: MiniMax H3, Seedance, Wan, WaveSpeed.

### 2.2 ShortGPT — RayVentura/ShortGPT (8.1k ⭐, MIT)
LLM-odaklı "editing markup language" (kurguyu LLM'in anladığı JSON bloklarına döken motor), TinyDB kalıcılık, Pexels + Bing görsel kaynaklama. Daha az aktif; kurgu-dili fikri ilginç, doğrudan alınacak parça değil.

### 2.3 Kokoro-82M — hexgrad/kokoro (10k ⭐, Apache-2.0)
82M parametreli açık ağırlıklı TTS. `pip install kokoro` + espeak-ng; 24 kHz; edge-tts'ten belirgin daha doğal. Windows'ta kurulabilir; CPU'da çalışır. **edge-tts robotikliğinin açık kaynak çözümü.** (MoneyPrinterTurbo'da da self-host TTS seçeneği olarak var.)

### 2.4 LTX-Video / LTX-2.5 — Lightricks (11.3k ⭐, Apache-2.0 kod)
Açık ağırlıklı T2V/I2V. 2B **distilled** varyant düşük VRAM için: Q8 çekirdeklerle RTX 4060 (8 GB) üzerinde 720×480×121 kare < 1 dakika. Aynı model **Fal.ai'de host edilmiş** — repodaki Kling/Flux altyapısıyla aynı desen. Not: repo artık legacy; güncel olan LTX-2.5 (multi-shot + senkron ses).

### 2.5 faster-whisper / WhisperX
Kelime seviyesinde zamanlama ve hizalama — karaoke altyazı senkronunun standart çözümü. MoneyPrinterTurbo'da `large-v3-turbo` (~1.6 GB) ile kullanılıyor.

## 3. Çözüm planı (önceliklendirilmiş)

### S1 — Bugün, kod yok (config)
1. `.env` → `VISUAL_ENGINE=flux_kenburns` (veya `hybrid`): her sahnenin görüntüsü senaryonun `visual_prompt`'undan Fal Flux ile üretilir → **görüntü daima anlatımla alakalı**. Maliyet ≈ $0.003/görsel × 8–12 sahne ≈ **~$0.03/video** (`FAL_KEY` gerekir).
2. `VIDEO_VOICE_RATE=+12%` → `+4%` (aceleci tonu keser). **(Yapıldı: varsayılan değişti.)**
3. `ELEVENLABS_API_KEY` varsa aç (ses katmanını hemen yükseltir).

### S2 — Kısa vade: VLM stok filtresi (kod, 1–2 gün) — **önerilen ilk kod adımı**
Repoda **zaten yazılmış** `app/documentary_v2/verifier/` (remote_vlm + Groq transport + önbellek) stock yoluna bağlanır:
- Her stok klip adayı için önizleme karesi + sahne sorgusu → VLM "bu görüntü X'i gösteriyor mu?" → RELEVANT/IRRELEVANT.
- İlgisiz klip reddedilir, sıradaki aday denenir (Pexels `per_page=15` zaten çok aday döneriyor).
- `VISUAL_VERIFIER_PROVIDER=remote_vlm` + `GROQ_API_KEY` (ücretsiz katman yeterli) ile çalışır; bayrakla kapalı default (`VISUAL_VERIFIER_ENABLED`).
- MoneyPrinterTurbo'nun "LLM decides footage" dersinin bizim altyapımızdaki implementasyonu.
- Yanına: `XFADE_TRANSITIONS` temizliği (`circleopen` çıkar; `fade`/`dissolve` kalır).

### S3 — Orta vade (≈1 hafta)
1. **Kokoro-82M TTS sağlayıcısı** (yeni `app/tts.py` provider'ı; `pip install kokoro` + imaja `espeak-ng`; edge-tts fallback kalır, bayrakla seçilir).
2. **faster-whisper** kelime zamanlaması → karaoke altyazı senkronu (TTS timestamp yerine).
3. LLM sorgu üretimini güçlendir: her cümle için **somut görsel özne** listesi (visual_prompts zaten üretiliyor; stock query hattı bunu tam kullanmıyor).

### S4 — Uzun vade
1. **Yerel T2V** (LTX-2B-distilled / Wan2.1) — GPU'ya bağlı (8 GB VRAM sınırlı da olsa çalışır); orijinal b-roll, API maliyeti yok.
2. Documentary V2'nin tamamlanıp default yapılması (zaten Stage G'ye kadar gidilmiş; bu planın tamamının pekiştiği yol).

## 3.5 Doğrulama kanıtı (2026-11-08 gece turu)

| Kapı | Komut | Sonuç |
| --- | --- | --- |
| Test paketi | `python -m pytest tests -q -rs --no-header` (video-worker) | **952 passed, 3 skipped** (tavan 3) |
| Lint | `ruff check video-worker/app video-worker/tests scripts --isolated --select E9,F63,F7,F82` | **All checks passed** |
| Sır taraması | `python scripts/secret_scan.py .` | **Temiz — 386 dosya** |
| Remotion | `cd remotion-pipeline && npm run typecheck` | **exit 0** |
| Docker imajı | `docker compose build video-worker` | **Built** (yeni `INSTALL_TTS`/`INSTALL_WHISPER` arg'larıyla) |
| Konteyner | `docker compose up -d video-worker` | **healthy**; `/health` → `visual_gate={"enabled":false}` |
| Canlı UI | `GET http://127.0.0.1:8000/studio` | **200**, 44.8 KB; sürüm pinleri + ARIA canlı |
| Canlı `/health` | `Invoke-RestMethod /health` | `runtime={visual_engine:stock, tts_provider:auto, subtitle_provider:tts, voice_rate:+4%}` + `visual_gate={enabled:false}` |
| Stok kapısı (gerçek video) | `python -m pytest tests/test_stock_gate_video.py -q` | **3 passed** — gerçek mp4'te kare çıkarma → RED/ACCEPT kararı; bozuk dosya fail-open |
| Doküman bağları | yerel markdown bağ taraması | **27 bağ, 0 kırık** |
| Config paritesi | `config.py` ↔ `docker-compose.yml` ↔ `.env.example` | **eksik anahtar 0** (yalnız n8n/script/TZ altyapı anahtarları config dışı, kasıtlı) |
| Sözdizimi | `python -m compileall -q video-worker/app scripts` | **OK** |
| Opt-in imaj (whisper) | `docker build --build-arg INSTALL_WHISPER=1` + `import faster_whisper` | **1.2.1, import OK** (1.56 GB imaj) |
| Opt-in imaj (Kokoro) | `docker build --build-arg INSTALL_TTS=1` | **Yerelde 25 dk'da tamamlanmadı** (torch ~2+ GB indirme). Kod yolu birim testli; derleme yavaş bağlantıda uzun sürer — CI'a bilinçli olarak eklenmedi. |
| Varsayılan imaj | `docker run ... python -c "import app.main"` | **app import OK** |
| CI | `ci.yml` YAML parse | **5 iş**: test, lint, secret-scan, history-scan, **docker-build** (yeni) |

Not: Değişiklikler commit **edilmedi** — çalışma ağacında (39 dosya: 21 değişiklik + 18 yeni).
Commit için açık talep gerekir (AGENTS.md kuralı).

## 4. Önerilen sıra
```
S1 (bugün, config)  →  S2 VLM stok filtresi (ilk kod adımı)  →  S3.1 Kokoro  →  S3.2 whisper  →  S4
```

S2'yi bayrakla-kapali implement etmek güvenli: default davranış değişmez, `VISUAL_VERIFIER_ENABLED=true` + `VISUAL_VERIFIER_PROVIDER=remote_vlm` + `GROQ_API_KEY` verilince devreye girer.

## Kaynaklar
- https://github.com/harry0703/MoneyPrinterTurbo (140k ⭐, MIT) — erişim 2026-11-07
- https://github.com/RayVentura/ShortGPT (8.1k ⭐, MIT) — erişim 2026-11-07
- https://github.com/hexgrad/kokoro (10k ⭐, Apache-2.0) — erişim 2026-11-07
- https://github.com/Lightricks/LTX-Video (11.3k ⭐; LTX-2.5 güncel) — erişim 2026-11-07
