# AGENTS.md

## Layout

- `video-worker/` — the production app (Python 3.12 image, FastAPI). Real work happens here.
- `scripts/` — operator/one-off scripts, run from the repo root with system Python. Not a package.
- `n8n-workflows/` — JSON workflows imported by `scripts/setup_n8n.py`.
- `remotion-pipeline/` — **experimental, host-only**; not in `docker-compose.yml`, not part of the daily run.
- `docs/` — design spec in `docs/superpowers/specs/`, stage reports in `docs/reports/`, leak history in `docs/SIZINTI_TEMIZLIGI.md`.

## Commands

From `video-worker/` (this is the only place tests run; `pytest.ini` and `conftest.py` live here):

```bash
python -m pytest tests -q                 # full suite (hermetic, no .env/network needed)
python -m pytest tests/test_documentary_v2_stage_b.py -q   # single file
python -m pytest tests/test_x.py::test_name -q             # single test
```

`run_pytest.bat` just wraps `python -m pytest %*`.

CI (`.github/workflows/ci.yml`) runs on Python 3.13 with ffmpeg installed, `requirements.txt` + `requirements-verify.txt`, and five jobs:

```bash
pytest tests -q -rs --no-header   # fails if skipped > 3 (see Testing quirks)
ruff check video-worker/app video-worker/tests scripts --isolated --select E9,F63,F7,F82
python scripts/secret_scan.py .              # tracked + untracked files
python scripts/secret_scan.py --history      # needs full history (fetch-depth 0)
docker build ...                             # default image + INSTALL_WHISPER=1 variant + import smoke
```

Lint is deliberately narrow: only undefined names/syntax/comparison bugs. Do not "fix" style warnings (E501, I001, …) repo-wide; they are intentionally not gated.

## Testing quirks

- `tests/conftest.py` makes the suite hermetic: external network is blocked, HTTP retries are disabled, `refine_script` is stubbed, and `DIRECTOR_ENABLED` / `DOCUMENTARY_ENGINE_V2` are cleared for every test. Real network calls need the `live` or `live_smoke` marker **and** the relevant env flag.
- The `3 skipped` ceiling is enforced by CI. Don't add tests that `importorskip` optional packages; install the dep or skip only via the existing guards.
- `requirements-verify.txt` (cryptography/bcrypt) exists only for `verify_leak_rotation` tests and is intentionally not in the main image.
- ffmpeg/ffprobe are required by a fixed set of test files listed in `conftest.py` (`needs_ffmpeg`); they are skipped locally when missing. Add new ffmpeg-dependent files to `_REQUIRES_FFMPEG_PREFIXES`.
- `tests/test_test_suite_hygiene.py` fails on duplicate test names, docstring-only tests, or grafted blocks — keep test edits structurally clean.
- `run_pytest.bat`/PowerShell redirects can write UTF-16 on Windows; CI's skip gate already decodes both encodings. Prefer `python -m pytest` directly.

## Config / environment

- `app/config.py` loads `.env` from the **repo root** (falls back to `video-worker/.env`). Inside pytest, `override` is off, so the ambient/CI environment wins.
- Docker passes env explicitly in `docker-compose.yml`; adding a config key usually means adding it there too (and to `.env.example`). Key parity is not automatic — audit with a script when in doubt.
- Boolean env flags are enabled **only** by the exact value `true` (`.lower() == "true"`); `1`, `yes`, `on`, `TRUE ` are OFF by design.
- Feature flags default OFF: `DIRECTOR_ENABLED`, `DOCUMENTARY_ENGINE_V2`, `VISUAL_VERIFIER_ENABLED`, `STAGE_F_RUN`. Production default path is `VISUAL_ENGINE=stock` → `app/pipeline.py`.
- Opt-in heavy dependencies live in separate files and Docker build args; the default image stays small:
  - `requirements-browser.txt` → `--build-arg INSTALL_BROWSER=1` (TikTok web/Playwright)
  - `requirements-tts.txt` → `--build-arg INSTALL_TTS=1` (Kokoro; `TTS_PROVIDER=kokoro`)
  - `requirements-whisper.txt` → `--build-arg INSTALL_WHISPER=1` (subtitle timing; `SUBTITLE_PROVIDER=whisper`)
  - `requirements-verify.txt` → CI only (leak-rotation tests)
  - `requirements-studio.txt` → CI only (numpy/opencv/soundfile for experimental documentary tests)
- `MEDIA_DIR=/data/media` is the container path; host runs use a different dir. Runtime output under any `video-output/` is gitignored — never commit media, logs, `jobs.db`, or session files.
- Publishing requires either human Telegram approval (`--director`, the default in `scripts/run_daily.bat`) or `ALLOW_AUTONOMOUS_PUBLISH=true`. Turning the flag on publishes `public` to YouTube irreversibly.

## Architecture notes

- Entrypoint: `app/main.py` → `app.main:app` (`uvicorn`, port 8000). Routes: `/generate`, `/generate-image`, `/publish`, `/cleanup/{filename}`, `/media/{filename}`, `/health`, `/health/tokens`, `/analytics/weekly`, `/pending`, `/discover-ideas`, `/render-remotion`, `/studio`.
- `/studio` is a single-file operator console (`app/static/studio.html`, Tailwind/Alpine/Lucide from pinned CDNs). It talks to the same endpoints; don't add a second API surface for it.
- Daily path: `pipeline.py` → `render.py` / `split_screen.py`; stock via `stock_media.py`; TTS in `tts.py` (ElevenLabs → Kokoro opt-in → edge-tts), subtitle timing in `whisper_timing.py` (opt-in), BGM/SFX in `audio_bgm.py`/`sfx.py`.
- `app/stock_gate.py` wires the VLM verifier (`app/documentary_v2/verifier/`) into the stock path when `VISUAL_VERIFIER_ENABLED=true`: rejected clips are deleted and the next candidate is tried; it is **fail-open** (VLM unavailable/UNCERTAIN → accept) and never uses the mock provider.
- Publishers live in `app/publishers/` (one module per platform). YouTube/TikTok/Meta uploads use ~600 s request timeouts; `main.py`'s publish fan-out budget is `_PUBLISH_TIMEOUT_SECONDS = 660` and must stay above them.
- The Telegram approval listener runs **inside video-worker** (`app/telegram_bot.py`, `getUpdates` long-polling), not in n8n. n8n only triggers HTTP endpoints; n8n Telegram triggers cannot work here (no public HTTPS webhook).
- `app/documentary_v2/` (providers/director/verifier/recovery/assembly) is a staged rewrite behind flags. It is not the default path; don't wire it into `/generate` without a flag.
- `app/safe_download.py` is the SSRF-guarded downloader (scheme/DNS/private-IP checks, redirect validation, byte cap). Use it for remote media instead of raw `session.get`.
- Cloudflare tunnel fronts only `media-gateway` (Caddy) → `GET /media/*`; all other endpoints stay localhost-only (`127.0.0.1` bindings in compose).

## Guardrails

- Never commit `.env`, tokens, session profiles, `*.tar.gz`, or `*.bundle`. The repo had a real leak (TikTok session, n8n encryption key); history is already rewritten, and rotation status is tracked in `docs/SIZINTI_TEMIZLIGI.md`.
- Keep changes small and verified with the narrow CI gates above; the suite passing alone does not mean a feature is wired in (several stages are flag-gated).
- For Remotion work: `cd remotion-pipeline && npm run typecheck`; treat it as an experiment, not production.
- Any new remote HTTP media fetch in `app/` or `app/documentary_v2/` must route through `app/safe_download.py` with an explicit byte limit — do not call `session.get` for media downloads.

## Agent execution rules

- Delegate codebase search to read-only `explore` sub-agents; keep `write`/`edit`/`bash` to a single active agent per file to avoid race conditions.
- During iteration run only the targeted test file (`python -m pytest tests/test_x.py -q`). Run the full suite and `python scripts/secret_scan.py .` once before final completion.
- Never leave `TODO`, `...`, or placeholder blocks when editing files.
