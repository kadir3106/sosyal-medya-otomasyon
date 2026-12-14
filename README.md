# Sosyal Medya Video Otomasyon Sistemi

Kurulum ve mimari için bkz. `docs/superpowers/specs/2026-09-03-sosyal-medya-video-otomasyon-design.md`.
Uygulama planı: `docs/superpowers/plans/2026-09-03-sosyal-medya-video-otomasyon.md`.

## Render stack

- **Daily path (production):** Python + **FFmpeg** in `video-worker/` (`app/pipeline.py` → `render.py` / `split_screen.py`), scheduled by n8n → Telegram approval → `/publish`.
- **Remotion (`remotion-pipeline/`):** **experimental / host-only.** Not in `docker-compose.yml`. Use `/render-remotion` only for experiments; do not rely on it for the daily cron.

## Operatör konsolu: `/studio`

`docker compose up -d video-worker` sonrası **http://127.0.0.1:8000/studio** — onay bekleyen işi
(Screening Room), üretim tetiklemeyi (Production Deck), haftalık analizi ve platform kimlik
durumunu tek sayfada gösterir. Tek dosyadır (`video-worker/app/static/studio.html`), yeni
bağımlılık gerektirmez; yalnız yerel çalışır (tünel sadece `GET /media/*` geçirir).

İsteğe bağlı kalite katmanları (varsayılan kapalı):

| Özellik | Açmak için |
| --- | --- |
| VLM görsel-alaka kapısı (stock) | `.env`: `VISUAL_VERIFIER_ENABLED=true` + `GROQ_API_KEY` |
| Kokoro TTS | `docker compose build --build-arg INSTALL_TTS=1 video-worker` + `TTS_PROVIDER=kokoro` |
| whisper altyazı zamanlaması | `--build-arg INSTALL_WHISPER=1` + `SUBTITLE_PROVIDER=whisper` |

## Geliştirme

Testleri çalıştırmak için:
```bash
docker compose build video-worker
docker compose run --rm video-worker pytest tests/ -v
```

Or locally (from `video-worker/`):
```bash
pip install -r requirements.txt
pytest tests/ -v
```

Tüm sistemi ayağa kaldırmak için `.env` dosyasını `.env.example`'dan kopyalayıp doldurun, sonra:
```bash
docker compose up -d
```
n8n arayüzü: http://localhost:5678

## Otonom yayın: iki yetki, ikisi de bilinçli

`scripts/daily_autonomous_agent.py` günde bir video üretir ve varsayılan olarak **hiçbir platforma göndermez**. Yayın için iki bağımsız yetkiden biri gerekir:

| Yetki | Nasıl açılır | Ne zaman kullanılır |
| --- | --- | --- |
| İnsan onayı | `--director` (Telegram'da "Yayınla" butonu) | Önerilen varsayılan. `scripts/run_daily.bat` bu modu kullanır. |
| Makine onayı | `.env`: `ALLOW_AUTONOMOUS_PUBLISH=true` | Onaysız, tam otonom akış. YouTube'a `public` yükler; geri alınamaz. |

**Yalnızca tam olarak `true` sayılır.** Kod `...lower() == "true"` ile karşılaştırdığı için `1`, `yes`, `on`, `TRUE ` (sondaki boşluk) ve `True!` **kapalı** sayılır — yazım hatası kazara public yayın başlatmasın diye. Bu davranış `test_publish_gate_blocks_lookalike_values` ile kilitli.

`--director` modunda akış: video üretilir → Telegram'a önizleme + iki buton gider → "Yayınla" yayınlar, "İptal" her zaman kazanır (açık bayrağı bile ezer), 180 saniye yanıt gelmezse tur **yayınlamadan biter** (bayrak açıksa otomatik yayınlar — onay mesajı hangisinin olacağını önceden söyler).

> ⚠️ Bu bayrak daha önce yalnızca kodda vardı; `.env.example`'da tanımlı olmadığı için pratikte hiçbir kurulum onu açamıyordu ve `run_daily.bat` onay adımını atlayarak (`--now`) çalıştığı için günlük tur video üretip sessizce yayınlamadan bitiyordu.

## Sızıntı temizliği

Geçmişte commit edilmiş bir TikTok tarayıcı oturumu ve bir n8n yedek arşivi vardı. **Geçmiş yeniden yazımı tamamlandı** (2026-11-02): 5 yol tüm dallardan çıkarıldı, baseline 15 → 8. **Döndürme kısmen tamamlandı** (ölçüm 2026-11-04): sızan Telegram token'ı iptal (`401`), n8n sahip parolası değişti. Açık kalan: TikTok oturumu (mobil uygulama) ve diskteki yedek kopyaların mühürlenmesi.

Adımlar ve kanıt: [`docs/SIZINTI_TEMIZLIGI.md`](docs/SIZINTI_TEMIZLIGI.md) — Bölüm 2 (döndürme) ⚠️ kısmi, Bölüm 3 (silme) ✅ tamam. Güncel durum her zaman `python scripts/verify_leak_rotation.py` ile ölçülür.

## Security note (credential rotation)

`main` previously tracked a Playwright TikTok browser profile under `video-output/tiktok_session/` (1015 files across 2 commits). Those paths are now gitignored, untracked, **and removed from history on every branch** — but **the TikTok session/cookies that lived there are still valid credentials** until you revoke them (log out all sessions) and re-run `scripts/refresh_tiktok_session.py`.

Measured scope of the leak (2026-11-02): the tarball's contents were extracted and opened, not guessed. **`video-output/tiktok_session/`** (1015 files, 2 commits) and **`backups/otomasyon-yedek-2026-09-05.tar.gz`**, which contained a nested `n8n-data.tar` → `database.sqlite` + `database.sqlite-wal` + `config` with the **n8n `encryptionKey` (32 chars)**. A third item, **`.tiktok_pkce.json`** (a PKCE `code_verifier`), and 13 `video-output/tiktok_*.png` screenshots were also in history and were removed in the same pass. `.env` itself was never committed (covered by `.gitignore:2`). History rewrite is **done**. Rotation is **done for two of three secrets** (Telegram token, n8n password) and **still open for the TikTok session** and the local backup copies.

**The archive is decryptable.** Both the ciphertext and the key were in the same tarball, so there is no "probably" left: applying n8n's own `CipherAes256CBC` (`Salted__` + 8-byte salt, `EVP_BytesToKey` with MD5, AES-256-CBC) to the stored value yields valid JSON. Three distinct secrets are exposed, all measured:

Re-measured 2026-11-04 (`python scripts/verify_leak_rotation.py`):

| What | Evidence | Still valid? |
| --- | --- | --- |
| Telegram bot token (`Telegram - Otomasyon Bot`, `telegramApi`) | decrypts to `{"accessToken": …}` (46 chars), sha256 prefix `772d64de` → bot **`@mkadirmotivasyon_bot`** | **No — revoked.** `getMe` now returns **HTTP 401** |
| n8n owner login `admin@local.dev` | `user.password` is bcrypt; archive hash no longer matches `N8N_PASSWORD` | **No — rotated.** Archive hash is stale |
| TikTok session (`sessionid`, `sid_guard`, …) | 27 `.tiktok.com` cookies, 20 `HttpOnly` | **Yes** — `sessionid` until 2027-03-16, `sid_guard` until 2027-09-12 |

> **The leaked bot is not the production bot.** The token in `.env` has a different sha256 prefix (`e6094742`) and belongs to a **different** bot, `@kadir_shorts_studio_bot` — still live. Only the token from the archive (`772d64de`) was revoked; **do not rotate `.env`**, that would break the running bot.

**Open items:** TikTok session (mobile app → *log out of all devices*) and the two local backup copies (bundle + tarball, seal with `scripts/seal_leak_copies.py`). Both are operator decisions; the script only measures. The production bot token in `.env` remains live by design.

You do not have to take any of this on trust: `python scripts/verify_leak_rotation.py` re-derives every claim above from the archive and reports live/dead per secret (exit 0 = nothing live, 1 = still exposed, 2 = not measurable). It prints sha256 prefixes, never secret values. Body of the report is Turkish, matching the rest of `docs/`.

**None of the rotation steps can be scripted, and that was measured rather than assumed** (`docs/SIZINTI_TEMIZLIGI.md` §2.1c); they were completed by hand. Telegram: no `api_id`/`api_hash`/`phone`/session-string exists in `.env`, so there is no user session, and the Bot API has no "revoke my own token" method. n8n: it is only defined at `localhost:5678` and the Docker engine is not running here, so there is no UI to change the password in. TikTok: the session **is** live on this machine (profile copied, headless Chromium, no login wall, `sessionid` valid to 2027-03-16), but the web `/setting` page has **no** `log out` / `device` / `password` / `security` / `2fa` section at all — that panel only exists in the mobile app. The script therefore only measures; on failure it prints the panel and the `automatable: NO` verdict per open item.


Blast radius is bounded but real: the store holds **exactly one** credential, **0** workflows and **0** variables — an exhaustive scan of all **130** tables found exactly **one** `Salted__` blob, in `credentials_entity.data`. There is no Google, Meta, X or OpenRouter token in there; those in `.env` are unrelated to this archive.

> **Correction (2026-11-02):** two earlier revisions of this file were wrong in opposite directions. The first claimed decryption without showing it; the second retracted that as unreproducible. The retraction was itself the error — it derived keys with sha256/`EVP_BytesToKey` variants but treated the first 16 bytes as an IV, when n8n's format puts the 8-byte salt at bytes 8–16 and the ciphertext at 16+. Feeding the salt to `getKeyAndIv` reproduces the plaintext on the first try. The lesson is in the retraction, not the original claim: **an unverified "could not reproduce" is as misleading as an unverified "decrypted".**

> Reading `database.sqlite` alone shows **0** credentials — n8n runs `journal_mode=wal` and the row lives in `database.sqlite-wal`. The first measurement of this leak made exactly that mistake.

> The scanner now **opens** committed archives (`.zip`, `.tar.gz`, …) instead of skipping binary blobs — the tarball above was invisible to it until 2026-11-02. It also flags every archive path as a finding on its own, so an archive it cannot open is never reported as "clean".
>
> **It is now recursive** (2026-11-02, `MAX_ARCHIVE_DEPTH=3`). The tarball above wrapped `n8n-data.tar`, and the old reader skipped it as binary — so `./config`, the 56-byte file holding the n8n `encryptionKey`, produced **zero** findings. Measured before/after:

| Layer | Before | After |
| --- | --- | --- |
| `backups/*.tar.gz` → `n8n-data.tar` | inner archive never opened | opened (2 levels) |
| `./config` (`encryptionKey`, 56 B) | **0 findings** | caught by `json_secret_field` |
| `Cookies` / `Login Data` inside an archive | invisible | `browser_cookies` finding |
| archive deeper than the limit | silently skipped | `nested_archive_unopened` finding |

> A new `json_secret_field` pattern was needed because `assigned_secret` only matched Python-style `KEY = "..."` and missed the JSON form entirely. Two test files went red on the first run — both were sentinels (`SHOULD_NOT_APPEAR_IN_SCHEMA`, `should-not-be-written`), not secrets. Rather than baseline them (a baseline means *accepted real finding*), a narrow `SENTINEL_SUBSTRINGS` rule was added; the pattern itself was not weakened.
>
> `.gitignore` hides `*.tar.gz` and `*.bundle`, which is correct — but it also means **neither `--history` nor the HEAD sweep can see the secrets inside them**. A separate measurement covers that: `verify_leak_rotation.py` reports stray backup copies on disk. The 130 MB bundle still holds `video-output/tiktok_session/` (**941 objects**, incl. `Network/Cookies`) with `sessionid` valid to **2027-03-16**. Deleting it is deliberately *not* automated: the bundle is the only path back to the pre-rewrite history, so a mistimed script would destroy it irrecoverably. The script measures presence only and says so in its `CAPABILITIES` table.



## TikTok yayını: iki yol

**1) Resmi API (varsayılan, ek kurulum yok).** `TIKTOK_CLIENT_KEY` + `TIKTOK_CLIENT_SECRET` + `tiktok-token` volume'undaki token dosyası. Yalnızca `requests` kullanır, playwright gerektirmez.

> ⚠️ `TIKTOK_AUDITED=false` iken API **`SELF_ONLY`** (özel taslak) yayınlar; public yayın için uygulamanın audited olması ve bu bayrağın `true` yapılması gerekir.

**2) Web (Playwright) — opt-in.** Varsayılan imajda **kapalı** (≈400 MB ekler). Public yayın için API audited değilse bu yol gerekir.

```bash
# İmajı tarayıcı desteğiyle derle
docker compose build --build-arg INSTALL_BROWSER=1 video-worker

# Bir kez görünür tarayıcıyla giriş yap (headless olmaz)
python scripts/tiktok_browser_login.py

# Oturumu konteyner volume'una aktar ve doğrula
python scripts/refresh_tiktok_session.py --upload
python scripts/refresh_tiktok_session.py --verify

docker compose up -d video-worker
```

Açılmazsa ne olur: uygulama sorunsuz çalışır; TikTok web adımı atlanır ve Telegram özetinde **"Yayın yok (playwright imajda kurulu değil)"** satırı görünür. Sessizce yutulmaz.

## n8n Workflow Kurulumu (tek komut)

Workflow'lar `n8n-workflows/` klasöründe versiyon kontrolü altında tutulur ve API üzerinden kurulur:

```powershell
python scripts/setup_n8n.py
```

Script şunları yapar:
1. n8n owner hesabını kurar — e-posta `.env` içinden `N8N_EMAIL` ile değiştirilebilir (varsayılan: `admin@local.dev`). Şifre ilk kurulumda **rastgele üretilip `.env`'e `N8N_PASSWORD` olarak kaydedilir**; kendin belirlemek istersen `.env`'e önceden `N8N_PASSWORD=...` yaz.
2. `TELEGRAM_BOT_TOKEN` doluysa `Telegram - Otomasyon Bot` credential'ını oluşturur (sadece mesaj/video/görsel *gönderimi* için — onay butonlarını dinlemek için değil, bkz. aşağıdaki not)
3. 3 workflow'u import eder ve aktive eder:
   - **Daily Video Pipeline** — Cron (her gün 09:00) → `/generate` → Telegram'a video + onay butonları
   - **Daily Image Pipeline** — Cron (her gün 12:00) → `/generate-image` → Telegram'a görsel kart + onay butonları (X + LinkedIn yayını)
   - **Weekly Analytics Report** — Cron (Pazartesi 10:00) → `/analytics/weekly` → Telegram raporu

> **Onay butonları neden n8n'de değil:** n8n'in Telegram Trigger düğümü, callback'leri dinlemek için Telegram'a `setWebhook` ile *public* bir HTTPS adres bildirmek zorunda. Bu kurulumda n8n'e giden bir tünel yok (bilinçli — n8n'in kendisini internete açmak istemiyoruz), bu yüzden bu düğüm hiçbir zaman aktive olamıyordu. Onay/red/tekrar-dene işleyişi bunun yerine `video-worker` içinde, `app/telegram_bot.py`'de, Telegram'ın `getUpdates` long-polling API'siyle çalışıyor — public adres gerektirmiyor. `video-worker` konteyneri ayakta olduğu sürece bu dinleyici arka planda çalışır; `docker compose logs video-worker` içinde `[telegram_bot] Onay dinleyici başladı` satırını görürsün.

> Güvenlik: n8n ve video-worker portları yalnızca `127.0.0.1`'e bağlıdır (aynı ağdaki cihazlardan erişilemez). LAN'dan erişim gerekirse `docker-compose.yml` içindeki port bağlamalarını bilinçli olarak değiştir. İnternete açılan tek yüzey Cloudflare tüneli — o da doğrudan `video-worker`'a değil, önündeki `media-gateway` (Caddy) servisine bağlı ve yalnızca `GET /media/*` isteklerini geçirir (bkz. `caddy/Caddyfile`). Instagram Reels yayını bu public URL'e ihtiyaç duyduğu için tünel kapatılamıyor, ama artık `/publish`, `/generate`, `/cleanup` gibi uçlar dışarıdan hiç görünmüyor.

## Telegram Kurulumu

1. `.env` içine `TELEGRAM_BOT_TOKEN` değerini yaz (BotFather'dan)
2. Bot'a `/start` mesajı gönder
3. Chat ID'yi bul: `python scripts/get_chat_id.py`
4. `.env` içine `TELEGRAM_CHAT_ID` yaz
5. `docker compose up -d --build` (video-worker'ın onay dinleyicisi `TELEGRAM_CHAT_ID` olmadan başlamaz)
6. `python scripts/setup_n8n.py` tekrar çalıştır (credential + workflow aktivasyonu için)

## Credential Durumu

| Anahtar | Gerekli | Durum |
|---|---|---|
| OPENROUTER_API_KEY | ✅ zorunlu (script üretimi) | `.env` içine yaz |
| TELEGRAM_BOT_TOKEN / CHAT_ID | ✅ onay akışı | `.env` içine yaz |
| PEXELS_API_KEY | ✅ stok klip | `.env` içine yaz |
| YOUTUBE_API_KEY | 📊 arama/istatistik (Data API v3) | upload yapmaz |
| YOUTUBE_CLIENT_ID/SECRET/REFRESH_TOKEN | YouTube Shorts upload | OAuth |
| TIKTOK_CLIENT_KEY/SECRET | TikTok upload | audit sonrası |
| META_IG_USER_ID / META_PAGE_ID / META_PAGE_ACCESS_TOKEN | IG/FB Reels upload | |
