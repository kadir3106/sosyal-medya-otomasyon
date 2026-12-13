import sys
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import asyncio
import contextlib
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from app.analytics import build_weekly_report
from app.catchup import mark_run_today, maybe_catch_up
from app.config import config
from app.daily_digest import run_digest_loop
from app.errors import (
    AllPlatformsFailedError,
    AlreadyPublishedError,
    ArtifactChangedError,
    PublishOutcomeUnknownError,
    QualityGateError,
)
from app.image_gen import generate_image_content, render_card
from app import jobs as job_store
from app.joblog import log_event
from app.pitch_gen import generate_pitches
from app.pipeline import generate_video, _generate_video_sync
from app.publish_log import append_publish_log, build_publish_entry
from app import publish_quality, publish_status
from app.publish_recovery import run_recovery_loop
from app.publishers.linkedin import upload_to_linkedin
from app.publishers.meta import upload_to_facebook, upload_to_instagram
from app.publishers.pinterest import upload_to_pinterest
from app.publishers.threads import upload_to_threads
from app.publishers.tiktok import upload_to_tiktok
from app.publishers.x import upload_to_x, upload_video_to_x
from app.publishers.youtube import upload_to_youtube
from app.telegram_bot import run_poller, send_message, send_pitches_message
from app.topics import release_topic, select_next_topic
from app.trends import fetch_trends

# Per-platform upload budget for the parallel fan-out. Must stay ABOVE the largest
# single-request timeout any publisher uses, or the budget cuts a request that was
# still inside its own limit and reports a false "unknown". youtube/tiktok/meta
# upload the video body with timeout=600, so 600 + 60s of slack for the other calls.
_PUBLISH_TIMEOUT_SECONDS = 660
_PUBLISH_WORKERS = 4


def _is_configured(val) -> bool:
    return isinstance(val, str) and bool(val.strip())


def _payload_hook(payload: dict) -> str:
    quality = payload.get("quality")
    quality_hook = quality.get("hook") if isinstance(quality, dict) else ""
    return str(payload.get("hook") or quality_hook or "").strip()


def _run_generate_sync(topic: str | None = None):
    media_dir = Path(config.MEDIA_DIR)
    # Telegram "tekrar dene" ve açılış yakalama buraya geliyor; guard'sız
    # bırakılırsa zamanlanmış bir üretimin üstüne ikinci bir üretim biner.
    job_id = job_store.claim_new_job(media_dir, kind="video", topic=topic)
    if job_id is None:
        raise RuntimeError("A generation is already in progress — refusing to start another one.")
    mark_run_today(str(media_dir / "last_video_run.txt"))
    return _generate_video_sync(job_id, topic=topic)


async def _run_catch_up() -> None:
    try:
        triggered = await maybe_catch_up(
            config.MEDIA_DIR,
            config.VIDEO_SCHEDULE_HOUR,
            config.IMAGE_SCHEDULE_HOUR,
            generate,
            generate_image,
        )
        if triggered:
            print(f"[main] Kaçan {triggered} üretimi yakalanıp tetiklendi.", flush=True)
    except Exception as exc:
        print(f"[main] Kaçan üretim yakalama hatası: {exc}", flush=True)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Etkin çalışma dizini ve eksik zorunlu anahtarlar loglanır: MEDIA_DIR host
    # ve konteynerde farklı olabiliyor, "hangi dosya nereye yazıldı" sorusu
    # ancak bu satırla cevaplanıyor. Eksik anahtar uyarıdır, çıkış değil —
    # görsel kart akışı Telegram olmadan da çalışır.
    missing = [
        name
        for name, val in (
            ("OPENROUTER_API_KEY", config.OPENROUTER_API_KEY),
            ("TELEGRAM_BOT_TOKEN", config.TELEGRAM_BOT_TOKEN),
            ("TELEGRAM_CHAT_ID", config.TELEGRAM_CHAT_ID),
            ("PEXELS_API_KEY", config.PEXELS_API_KEY),
        )
        if not _is_configured(val)
    ]
    print(
        f"[main] MEDIA_DIR={config.MEDIA_DIR} VIDEO_LANG={config.VIDEO_LANG} "
        f"missing_required={','.join(missing) or '-'}",
        flush=True,
    )

    # Stage A: explicit pipeline_mode diagnostics — no silent LEGACY_STOCK ambiguity.
    try:
        from app.documentary_v2 import (
            pipeline_mode_diagnostics,
            warn_if_legacy_stock,
        )

        diag = pipeline_mode_diagnostics()
        print(
            f"[main] pipeline_mode={diag['pipeline_mode']} "
            f"DOCUMENTARY_ENGINE_V2={diag['documentary_engine_v2']} "
            f"DIRECTOR_ENABLED={diag['director_enabled']} "
            f"VISUAL_ENGINE={diag['visual_engine']}",
            flush=True,
        )
        warn_if_legacy_stock()
    except Exception as exc:
        print(f"[main] pipeline_mode diagnostics failed: {exc}", flush=True)

    tasks = []
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        offset_path = str(Path(config.MEDIA_DIR) / "telegram_offset.json")
        tasks.append(
            asyncio.create_task(
                run_poller(
                    config.TELEGRAM_BOT_TOKEN,
                    config.TELEGRAM_CHAT_ID,
                    config.MEDIA_DIR,
                    offset_path,
                    _run_publish,
                    _run_cleanup,
                    generate_fn=_run_generate_sync,
                )
            )
        )
    else:
        print("[main] TELEGRAM_BOT_TOKEN/CHAT_ID boş — onay dinleyici başlatılmadı.", flush=True)

    tasks.append(asyncio.create_task(_run_catch_up()))

    # Günlük özet: TELEGRAM kimlikleri varsa gün sonunda (DIGEST_HOUR) bir kez
    # "bugün yayınlananlar / bekleyen onay" mesajını gönderen zamanlayıcı.
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        tasks.append(
            asyncio.create_task(
                run_digest_loop(
                    config.TELEGRAM_BOT_TOKEN,
                    config.TELEGRAM_CHAT_ID,
                    config.MEDIA_DIR,
                    config.DIGEST_HOUR,
                    str(Path(config.MEDIA_DIR) / "digest_sent.txt"),
                    interval_seconds=config.DIGEST_INTERVAL_SECONDS,
                )
            )
        )
    else:
        print("[main] TELEGRAM_BOT_TOKEN/CHAT_ID boş — günlük özet başlatılmadı.", flush=True)

    if config.PUBLISH_RECOVERY_ENABLED:
        # Telegram yoksa da kurtarma çalışır: operatöre bildirim atlanır, iş
        # durumu SQLite'ta güncellenir. requests çağrısı event loop'u bloklamasın.
        notify = None
        if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
            async def notify(message: str) -> None:
                await asyncio.to_thread(
                    send_message,
                    config.TELEGRAM_BOT_TOKEN,
                    config.TELEGRAM_CHAT_ID,
                    message,
                )

        tasks.append(asyncio.create_task(run_recovery_loop(
            config.MEDIA_DIR,
            interval_seconds=config.PUBLISH_RECOVERY_INTERVAL_SECONDS,
            max_attempts=config.PUBLISH_RECOVERY_MAX_ATTEMPTS,
            notify=notify,
        )))

    yield

    for task in tasks:
        task.cancel()
    for task in tasks:
        with contextlib.suppress(asyncio.CancelledError):
            await task


# docs/redoc/openapi kapalı: bu servis Cloudflare tüneliyle internete açık bir
# Caddy gateway'in arkasında (bkz. docker-compose.yml, caddy/Caddyfile) — gateway
# yalnızca GET /media/* geçiriyor, ama API şemasının kendisini dışarı sızdırmamak
# ek bir savunma katmanı.
app = FastAPI(
    title="video-worker",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=_lifespan,
)


class GenerateRequest(BaseModel):
    topic: str | None = None


class PublishRequest(BaseModel):
    video_path: str = ""
    video_filename: str = ""
    split_screen_path: str = ""
    split_screen_filename: str = ""
    thumbnail_path: str = ""
    title: str = ""
    description: str = ""
    tags: list[str] = []
    pinned_comment: str = ""
    kind: str = "video"
    image_path: str = ""
    image_filename: str = ""
    caption: str = ""
    topic: str = ""
    hook: str = ""
    # Onaylanan dosyanın içerik özeti (pipeline yazar). Yoksa doğrulama atlanır.
    video_sha256: str = ""


@app.get("/health")
def health():
    out = {"status": "ok"}
    try:
        from app.documentary_v2 import pipeline_mode_diagnostics

        out["pipeline"] = pipeline_mode_diagnostics()
    except Exception:
        pass
    # Görsel-alaka kapısı durumu (stock yolu). Additive alan: operatör neden
    # kapının etkisiz olduğunu (bayrak kapalı / VLM anahtarı yok) görebilsin.
    try:
        from app.stock_gate import stock_verifier_enabled

        gate: dict = {"enabled": stock_verifier_enabled()}
        if gate["enabled"]:
            from app.documentary_v2.verifier.remote_vlm import RemoteVLMVerifier

            gate["vlm_available"] = bool(
                RemoteVLMVerifier(timeout=config.VISUAL_VERIFIER_TIMEOUT).available
            )
        out["visual_gate"] = gate
    except Exception:
        pass
    # Etkin üretim ayarları — /studio Sistem görünümü bunları gösterir. Sır yok.
    out["runtime"] = {
        "visual_engine": config.VISUAL_ENGINE,
        "tts_provider": config.TTS_PROVIDER,
        "subtitle_provider": config.SUBTITLE_PROVIDER,
        "voice_rate": config.VIDEO_VOICE_RATE,
        "format": config.VIDEO_FORMAT,
    }
    return out


@app.get("/health/tokens")
def health_tokens():
    """Report which publish platforms have credentials configured (no network I/O)."""
    platforms = {
        "youtube": _is_configured(config.YOUTUBE_CLIENT_ID)
        and _is_configured(config.YOUTUBE_CLIENT_SECRET)
        and _is_configured(config.YOUTUBE_REFRESH_TOKEN),
        "tiktok": _is_configured(config.TIKTOK_CLIENT_KEY)
        and _is_configured(config.TIKTOK_CLIENT_SECRET),
        "instagram": _is_configured(config.META_IG_USER_ID)
        and _is_configured(config.META_PAGE_ACCESS_TOKEN),
        "facebook": _is_configured(config.META_PAGE_ID)
        and _is_configured(config.META_PAGE_ACCESS_TOKEN),
        "threads": _is_configured(config.THREADS_USER_ID)
        and _is_configured(config.THREADS_ACCESS_TOKEN),
        "x": _is_configured(config.X_CLIENT_ID)
        and _is_configured(config.X_CLIENT_SECRET)
        and _is_configured(config.X_REFRESH_TOKEN),
        "linkedin": _is_configured(config.LINKEDIN_CLIENT_ID)
        and _is_configured(config.LINKEDIN_CLIENT_SECRET)
        and _is_configured(config.LINKEDIN_REFRESH_TOKEN)
        and _is_configured(config.LINKEDIN_AUTHOR_URN),
        "pinterest": _is_configured(config.PINTEREST_CLIENT_ID)
        and _is_configured(config.PINTEREST_CLIENT_SECRET)
        and _is_configured(config.PINTEREST_REFRESH_TOKEN)
        and _is_configured(config.PINTEREST_BOARD_ID),
    }
    missing = [name for name, ok in platforms.items() if not ok]
    return {
        "status": "ok",
        "platforms": platforms,
        "missing": missing,
        "note": "Presence of env vars only — no live token refresh or API calls.",
    }


@app.post("/discover-ideas")
def discover_ideas():
    """Gündemdeki trendleri tarar, 3 viral kurgu konsepti üretir ve Telegram'a butonlu sunar."""
    trends = fetch_trends(geo="TR" if config.VIDEO_LANG == "tr" else "US")
    pitches = generate_pitches(trends, api_key=config.OPENROUTER_API_KEY, lang=config.VIDEO_LANG)

    media_dir = Path(config.MEDIA_DIR)
    media_dir.mkdir(parents=True, exist_ok=True)
    (media_dir / "pending_pitches.json").write_text(
        json.dumps(pitches, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        try:
            send_pitches_message(config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID, pitches)
        except Exception as exc:
            print(f"[main] Telegram fikir gönderme hatası: {exc}", flush=True)

    return {"status": "ok", "pitches": pitches}


def _conflict_detail(media_dir: Path) -> str:
    """409 gövdesini gerçek duruma göre ayırır.

    `has_blocking_job` hem `generating` hem `awaiting_approval` için True dönüyor;
    ikisine aynı "Telegram'dan çöz" mesajını vermek operatörü var olmayan bir
    onaya yönlendiriyordu.
    """
    if (media_dir / "pending.json").is_file() or job_store.get_awaiting_approval(media_dir):
        return (
            "A video is already pending approval — resolve it via "
            "Telegram before generating a new one."
        )
    return "A generation is already in progress — try again shortly."


@app.post("/generate")
async def generate(req: GenerateRequest | None = None):
    media_dir = Path(config.MEDIA_DIR)
    topic = req.topic if req else None

    # Guard + job creation must be ONE atomic step: this endpoint awaits
    # generate_video, which hands the work to a thread and frees the event loop.
    # A separate check-then-create let a second request pass the guard and start
    # a second pipeline (measured: two concurrent POSTs, both 200, pipeline ran
    # twice). claim_new_job is a single conditional INSERT, so only one wins.
    job_id = job_store.claim_new_job(media_dir, kind="video", topic=topic)
    if job_id is None:
        raise HTTPException(status_code=409, detail=_conflict_detail(media_dir))

    mark_run_today(str(media_dir / "last_video_run.txt"))
    try:
        return await generate_video(job_id, topic=topic)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


class RemotionRequest(BaseModel):
    topic: str | None = None
    mock: bool = False


@app.post("/render-remotion")
async def render_remotion_endpoint(req: RemotionRequest | None = None):
    """Experimental Remotion path — daily product uses the FFmpeg pipeline."""
    from app.remotion_runner import run_remotion_pipeline

    topic = req.topic if req and req.topic else "The Silent Architecture of Power"
    mock = req.mock if req else False
    try:
        return await asyncio.to_thread(run_remotion_pipeline, topic, mock=mock)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/generate-image")
async def generate_image():
    media_dir = Path(config.MEDIA_DIR)
    state_path = str(media_dir / "used_image_topics.json")

    # Same TOCTOU guard as /generate. This body has no real `await` today, so the
    # event loop happens to serialise it (measured: 0 concurrent invocations), but
    # the check-then-create shape is identical and must not depend on that.
    job_id = job_store.claim_new_job(media_dir, kind="image")
    if job_id is None:
        if (media_dir / "pending.json").is_file() or job_store.get_awaiting_approval(media_dir):
            detail = (
                "A job is already pending approval — resolve it via "
                "Telegram before generating a new one."
            )
        else:
            detail = "A generation is already in progress — try again shortly."
        raise HTTPException(status_code=409, detail=detail)

    mark_run_today(str(media_dir / "last_image_run.txt"))
    topic = None
    try:
        topic = select_next_topic(
            config.IMAGE_TOPICS_PATH, state_path, media_dir=str(media_dir)
        )
        job_store.update_job(media_dir, job_id, topic=topic)
        content = generate_image_content(topic, api_key=config.OPENROUTER_API_KEY)

        image_filename = f"{job_id}.png"
        image_path = str(media_dir / image_filename)
        render_card(
            content["text"],
            brand_name=config.IMAGE_BRAND_NAME,
            accent=config.IMAGE_ACCENT,
            output_path=image_path,
        )

        result = {
            "job_id": job_id,
            "kind": "image",
            "image_path": image_path,
            "image_filename": image_filename,
            "topic": topic,
            "text": content["text"],
            "caption": content["caption"],
            "hashtags": content["hashtags"],
        }
        job_store.update_job(
            media_dir,
            job_id,
            state="awaiting_approval",
            title=content.get("caption", ""),
            topic=topic,
            payload=result,
            error="",
        )
        job_store.write_pending_mirror(media_dir, result)
        return result
    except Exception as exc:
        if topic:
            release_topic(topic, state_path)
        try:
            job_store.mark_failed(media_dir, job_id, str(exc))
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/pending")
def get_pending():
    payload = job_store.read_pending_payload(config.MEDIA_DIR)
    if payload is None:
        raise HTTPException(status_code=404, detail="no pending job")
    return payload


# Director's Command Center — tek dosyalık kontrol masası. Tailwind/Alpine/Lucide
# CDN'lerinden yüklenir; yeni pip/npm bağımlılığı yok. Tünel yalnızca GET /media/*
# geçirdiği için bu sayfa internete açılmaz (docker-compose.yml, caddy/Caddyfile).
_STUDIO_PAGE = Path(__file__).resolve().parent / "static" / "studio.html"


@app.get("/studio")
def studio_page():
    if not _STUDIO_PAGE.is_file():
        raise HTTPException(status_code=500, detail="studio page missing")
    return HTMLResponse(_STUDIO_PAGE.read_text(encoding="utf-8"))


@app.get("/media/{filename}")
def get_media(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="invalid filename")

    if not (filename.endswith(".mp4") or filename.endswith(".png")):
        raise HTTPException(status_code=404, detail="not found")

    pending = job_store.read_pending_payload(config.MEDIA_DIR)
    if pending is None:
        raise HTTPException(status_code=404, detail="not found")

    allowed = {
        pending.get("video_filename"),
        pending.get("image_filename"),
        pending.get("split_screen_filename"),
    }
    if filename not in allowed:
        raise HTTPException(status_code=404, detail="not found")

    file_path = Path(config.MEDIA_DIR) / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="not found")

    media_type = "image/png" if filename.endswith(".png") else "video/mp4"
    return FileResponse(str(file_path), media_type=media_type)


def _run_upload_task(name: str, fn, *args, **kwargs) -> dict:
    """Run one publisher; normalize timeouts/exceptions into error results."""
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        return {"platform": name, "status": "error", "error": str(exc)}


def _run_parallel_uploads(tasks: list[tuple[str, object, tuple, dict]]) -> list[dict]:
    """Fan-out platform uploads. tasks: (platform, fn, args, kwargs).

    Pool shutdown is deliberately NOT used: `with ThreadPoolExecutor(...)` calls
    shutdown(wait=True) on exit, so a fut.result(timeout=...) expiry still blocks
    until the worker finishes. The upload then really happened while we reported
    "unknown", which sent operators chasing a phantom. Instead we wait a real
    deadline and read the settled result — a genuine timeout stays "unknown".
    """
    if not tasks:
        return []
    pool = ThreadPoolExecutor(max_workers=min(_PUBLISH_WORKERS, len(tasks)))
    by_name: dict[str, dict] = {}
    try:
        futures = {
            pool.submit(_run_upload_task, name, fn, *args, **kwargs): name
            for name, fn, args, kwargs in tasks
        }
        deadline = time.monotonic() + _PUBLISH_TIMEOUT_SECONDS
        for fut, name in futures.items():
            try:
                by_name[name] = fut.result(
                    timeout=max(0.0, deadline - time.monotonic())
                )
            except FutureTimeoutError:
                by_name[name] = {
                    "platform": name,
                    "status": "unknown",
                    "error": (
                        f"upload did not finish within {_PUBLISH_TIMEOUT_SECONDS}s; "
                        "outcome unknown — check the platform before retrying"
                    ),
                }
            except Exception as exc:
                by_name[name] = {"platform": name, "status": "error", "error": str(exc)}
    finally:
        # Do not block on stragglers: their outcome is already recorded as unknown.
        pool.shutdown(wait=False)
    return [
        by_name.get(name, {"platform": name, "status": "error", "error": "missing"})
        for name, _, _, _ in tasks
    ]


def _make_inflight_recorder(media_dir: Path, job_id: str, platform: str):
    """Yayıncıya verilecek `on_inflight` kancası.

    Kanca, platform kimliğini üretilir üretilmez diske yazıyor. Timeout sonrası
    durum sorgusunun tek dayanağı bu kayıt: `upload_to_*` dönmediği için kimlik
    başka hiçbir yerde yok (bkz. app/publish_status.py).
    """

    def record(identity: dict) -> None:
        publish_status.record_inflight(media_dir, job_id, platform, identity)

    return record


def _verify_approved_artifact(payload: dict) -> None:
    """Onaylanan dosyanın hâlâ aynı dosya olduğunu doğrular.

    job_id saniye çözünürlüklü olduğu için aynı ad üzerine yeni bir render
    yazılabilir. Onay payload'ında özet varsa ve dosya artık uyuşmuyorsa yayın
    reddedilir. Özet yoksa (legacy/curl akışı) yayın engellenmez.
    """
    expected = payload.get("video_sha256")
    if not expected:
        return
    path = (
        payload.get("split_screen_path")
        or payload.get("video_path")
        or payload.get("image_path")
        or ""
    )
    if not path or not Path(path).is_file():
        raise ArtifactChangedError(
            str(payload.get("job_id") or ""), "onaylanan dosya artık yok"
        )
    from app.publish_log import file_sha256

    if file_sha256(path) != expected:
        raise ArtifactChangedError(
            str(payload.get("job_id") or ""), "dosya içeriği onaydan sonra değişti"
        )


def _verify_publishable_quality(payload: dict, kind: str) -> None:
    """Yayın öncesi teknik kalite kapısı.

    Hash doğrulaması "onayladığım dosya mı?" sorusunu yanıtlar; bu kontrol
    "yayınlanabilir bir dosya mı?" sorusunu. Önceden ikincisi hiç sorulmuyordu:
    diskte süresi 0, sesi boş veya yarım yazılmış bir MP4 onaylandığı sürece
    yayınlanabiliyordu (yol haritası hedefi: sessiz/bozuk video yayını = 0).

    Görsel kartlar atlanır — onlarda ses akışı beklenmiyor.
    """
    if kind != "video":
        return

    # Onayla aynı dosya: `video_sha256` hangi dosya üzerinden hesaplandıysa o.
    path = payload.get("split_screen_path") or payload.get("video_path") or ""
    quality = payload.get("quality") or {}
    verdict = publish_quality.evaluate(
        path, bgm_silence=bool(quality.get("bgm_silence"))
    )
    if not verdict.ok:
        log_event(
            job_id=str(payload.get("job_id") or ""),
            stage="quality_gate_rejected",
            reason=verdict.reason,
            **{k: v for k, v in verdict.to_dict().items() if k != "reason"},
        )
        raise QualityGateError(str(payload.get("job_id") or ""), verdict.reason)


def _run_publish(payload: dict) -> dict:
    kind = payload.get("kind", "video")
    job_id = Path(payload.get("video_filename") or payload.get("image_filename") or "unknown").stem
    media_dir = Path(config.MEDIA_DIR)

    # Verify first: a mismatch must not consume the publish claim and strand the job.
    _verify_approved_artifact(payload)
    _verify_publishable_quality(payload, kind)

    # Claim before any upload: a duplicate /publish would post publicly twice.
    if not job_store.claim_for_publish(media_dir, job_id, kind=kind):
        raise AlreadyPublishedError(job_id, job_store.get_job(media_dir, job_id)["state"])

    try:
        return _publish_claimed(payload, kind, job_id, media_dir)
    except (PublishOutcomeUnknownError, AllPlatformsFailedError):
        raise  # Both already recorded a terminal state plus their own operator guidance.
    except Exception:
        # Unexpected crash (bug, disk error, a publisher raising outside the
        # worker pool). claim_for_publish now *creates* the row for legacy flows,
        # so leaving it in 'publishing' would make /generate 409 forever. 'failed'
        # stays claimable, so a retry still works.
        job_store.mark_failed(media_dir, job_id, "publish_crashed")
        raise


def _publish_claimed(payload: dict, kind: str, job_id: str, media_dir: Path) -> dict:
    if kind == "image":
        tasks = [
            (
                "x",
                upload_to_x,
                (
                    payload.get("image_path", ""),
                    payload.get("caption", ""),
                ),
                {
                    "client_id": config.X_CLIENT_ID,
                    "client_secret": config.X_CLIENT_SECRET,
                    "refresh_token": config.X_REFRESH_TOKEN,
                },
            ),
            (
                "linkedin",
                upload_to_linkedin,
                (
                    payload.get("image_path", ""),
                    payload.get("caption", ""),
                ),
                {
                    "client_id": config.LINKEDIN_CLIENT_ID,
                    "client_secret": config.LINKEDIN_CLIENT_SECRET,
                    "refresh_token": config.LINKEDIN_REFRESH_TOKEN,
                    "author_urn": config.LINKEDIN_AUTHOR_URN,
                },
            ),
        ]
        results = _run_parallel_uploads(tasks)
        entry_title = payload.get("caption") or "Görsel gönderi"
        cleanup_path = payload.get("image_path", "")
        cleanup_extra: list[str] = []
    else:
        cinematic_path = payload.get("video_path", "")
        split_path = payload.get("split_screen_path") or cinematic_path
        if split_path and not Path(split_path).is_file():
            split_path = cinematic_path
        split_filename = (
            payload.get("split_screen_filename")
            or (Path(split_path).name if split_path else "")
            or payload.get("video_filename", "")
        )

        tasks = [
            (
                "youtube",
                upload_to_youtube,
                (cinematic_path,),
                {
                    "title": payload.get("title", ""),
                    "description": payload.get("description", ""),
                    "tags": payload.get("tags", []),
                    "client_id": config.YOUTUBE_CLIENT_ID,
                    "client_secret": config.YOUTUBE_CLIENT_SECRET,
                    "refresh_token": config.YOUTUBE_REFRESH_TOKEN,
                    "thumbnail_path": payload.get("thumbnail_path", ""),
                    "pinned_comment": payload.get("pinned_comment", ""),
                    "on_inflight": _make_inflight_recorder(media_dir, job_id, "youtube"),
                },
            ),
            (
                "tiktok",
                upload_to_tiktok,
                (split_path,),
                {
                    "title": payload.get("title", ""),
                    "client_key": config.TIKTOK_CLIENT_KEY,
                    "client_secret": config.TIKTOK_CLIENT_SECRET,
                    "token_path": config.TIKTOK_TOKEN_PATH,
                    "audited": config.TIKTOK_AUDITED,
                    # publish_id, büyük gövde yüklenmeden önce diske yazılır:
                    # timeout tam o arada oluşuyor ve kimlik başka yerde yok.
                    "on_inflight": _make_inflight_recorder(media_dir, job_id, "tiktok"),
                },
            ),
            (
                "instagram",
                upload_to_instagram,
                (split_filename,),
                {
                    "caption": payload.get("description", ""),
                    "ig_user_id": config.META_IG_USER_ID,
                    "page_access_token": config.META_PAGE_ACCESS_TOKEN,
                    "tunnel_log_path": config.TUNNEL_LOG_PATH,
                },
            ),
            (
                "facebook",
                upload_to_facebook,
                (cinematic_path,),
                {
                    "description": payload.get("description", ""),
                    "page_id": config.META_PAGE_ID,
                    "page_access_token": config.META_PAGE_ACCESS_TOKEN,
                },
            ),
        ]
        if _is_configured(config.THREADS_USER_ID) and _is_configured(config.THREADS_ACCESS_TOKEN):
            tasks.append(
                (
                    "threads",
                    upload_to_threads,
                    (split_filename,),
                    {
                        "caption": f"{payload.get('title', '')}\n\n{payload.get('description', '')}",
                        "threads_user_id": config.THREADS_USER_ID,
                        "access_token": config.THREADS_ACCESS_TOKEN,
                        "tunnel_log_path": config.TUNNEL_LOG_PATH,
                    },
                )
            )
        if _is_configured(config.X_REFRESH_TOKEN) and _is_configured(config.X_CLIENT_ID):
            tasks.append(
                (
                    "x",
                    upload_video_to_x,
                    (cinematic_path,),
                    {
                        "text": f"{payload.get('title', '')}\n\n{' '.join('#' + t for t in payload.get('tags', [])[:3])}",
                        "client_id": config.X_CLIENT_ID,
                        "client_secret": config.X_CLIENT_SECRET,
                        "refresh_token": config.X_REFRESH_TOKEN,
                    },
                )
            )
        if _is_configured(config.PINTEREST_REFRESH_TOKEN) and _is_configured(config.PINTEREST_BOARD_ID):
            tasks.append(
                (
                    "pinterest",
                    upload_to_pinterest,
                    (cinematic_path,),
                    {
                        "title": payload.get("title", ""),
                        "description": payload.get("description", ""),
                        "client_id": config.PINTEREST_CLIENT_ID,
                        "client_secret": config.PINTEREST_CLIENT_SECRET,
                        "refresh_token": config.PINTEREST_REFRESH_TOKEN,
                        "board_id": config.PINTEREST_BOARD_ID,
                    },
                )
            )
        results = _run_parallel_uploads(tasks)
        entry_title = payload.get("title", "")
        cleanup_path = cinematic_path
        cleanup_extra = []
        if split_path and split_path != cinematic_path:
            cleanup_extra.append(split_path)

    for r in results:
        log_event(
            job_id, "publish_result",
            platform=r["platform"], status=r["status"], error=r.get("error"),
        )

    entry = build_publish_entry(
        job_id=job_id,
        title=entry_title,
        kind=kind,
        results=results,
        approved_sha256=payload.get("video_sha256", "") or "",
        topic=payload.get("topic", "") or "",
        hook=_payload_hook(payload),
    )

    any_success = any(r["status"] == "success" for r in results)
    any_unknown = any(r["status"] == "unknown" for r in results)

    if any_unknown:
        # Yükleme zaman aşımına uğradı ama thread çalışmaya devam etti:
        # platformda yayınlanmış OLABİLİR. Yol haritası kuralı: körlemesine
        # retry değil, ÖNCE DURUM SORGUSU.
        #
        # Ölçüm (eklemeden önce): sorgulanacak fonksiyon yoktu, `unknown` tek
        # savunmaydı — operatör platformu elle kontrol etmek zorundaydı.
        unknown_platforms = [r["platform"] for r in results if r["status"] == "unknown"]
        queried = publish_status.query_all(media_dir, job_id, unknown_platforms)
        for status in queried:
            log_event(
                job_id, "publish_status_query",
                platform=status.platform, state=status.state, detail=status.detail,
            )
        entry["status_query"] = [s.to_dict() for s in queried]

    # Kayıt her durumda yazılır (sorgu sonucu dahil): operatör "ne oldu?"
    # sorusunun cevabını platformda değil, bu dosyada bulmalı.
    append_publish_log(str(media_dir / "published_log.json"), entry)

    if any_unknown:
        if any(s.is_published for s in queried):
            # GERÇEKTEN YAYINLANDI: bu bir başarıdır, hata değil. Retry
            # sunmak (veya "bilinmiyor" demek) operatörü aynı videoyu ikinci
            # kez yayınlamaya iterdi.
            log_event(
                job_id, "publish_recovered_after_timeout",
                platforms=[s.platform for s in queried if s.is_published],
            )
            if cleanup_path:
                _unlink_quietly(Path(cleanup_path))
            for extra in cleanup_extra:
                _unlink_quietly(Path(extra))
            job_store.mark_done(media_dir, job_id)
            job_store.clear_pending_mirror(media_dir, job_id)
            publish_status.clear_inflight(media_dir, job_id)
            return {"results": results, "status_query": entry["status_query"]}

        # Sorgu yayınlandığını doğrulamadı (kimlik yok, hâlâ işliyor veya
        # sorgulanamıyor): belirsizlik sürüyor, retry sunmuyoruz.
        log_event(job_id, "publish_outcome_unknown", total=len(results))
        job_store.mark_failed(media_dir, job_id, "publish_outcome_unknown")
        job_store.clear_pending_mirror(media_dir, job_id)
        raise PublishOutcomeUnknownError(job_id, results)

    if any_success:
        _unlink_quietly(Path(cleanup_path))
        for extra in cleanup_extra:
            _unlink_quietly(Path(extra))
        thumbnail_path = payload.get("thumbnail_path")
        if thumbnail_path:
            _unlink_quietly(Path(thumbnail_path))
        # mark_done + clear mirror: clear_awaiting alone must cover publishing
        # (set above) so has_blocking_job does not 409 forever after success.
        job_store.mark_done(media_dir, job_id)
        job_store.clear_pending_mirror(media_dir, job_id)
        publish_status.clear_inflight(media_dir, job_id)
        success_count = sum(1 for r in results if r["status"] == "success")
        log_event(job_id, "publish_complete", success_count=success_count, total=len(results))
        return {"results": results}

    # Tüm platformlar başarısız oldu: dosyayı kaybetme. failed/ altına taşı,
    # tam payload'ı sidecar JSON olarak sakla ki Telegram'daki "Tekrar dene"
    # butonu aynı işi yeniden deneyebilsin.
    log_event(job_id, "publish_all_failed", total=len(results))
    job_store.mark_failed(media_dir, job_id, "all_platforms_failed")
    src = Path(cleanup_path) if cleanup_path else None
    if src and src.is_file():
        failed_dir = media_dir / "failed"
        failed_dir.mkdir(parents=True, exist_ok=True)
        dest = failed_dir / src.name
        if src.resolve() != dest.resolve():
            shutil.move(str(src), str(dest))
        retry_payload = dict(payload)
        if kind == "image":
            retry_payload["image_path"] = str(dest)
        else:
            retry_payload["video_path"] = str(dest)
        (failed_dir / f"{job_id}.json").write_text(
            json.dumps(retry_payload, ensure_ascii=False), encoding="utf-8"
        )
    job_store.clear_pending_mirror(media_dir, job_id)
    raise AllPlatformsFailedError(job_id, results)


def _unlink_quietly(path: Path, *, attempts: int = 5) -> None:
    """Delete `path`, tolerating a concurrent delete by another request.

    `unlink(missing_ok=True)` only swallows FileNotFoundError. On Windows the
    losing thread of two simultaneous unlinks gets PermissionError (WinError 5)
    while the winner still holds the handle, so concurrent /cleanup calls
    returned 500 for one caller (measured, 8 threads: 20/20 trials raised).

    Checking `path.exists()` after the error is not enough — it races the same
    way and still raised in 1/10 trials. So retry briefly: the winner finishes
    within microseconds and the retry then sees FileNotFoundError. A genuinely
    stuck file (locked by another process) still raises after the last attempt.
    """
    delay = 0.01
    for attempt in range(1, attempts + 1):
        try:
            path.unlink(missing_ok=True)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if attempt == attempts:
                raise
            time.sleep(delay)
            delay *= 2


def _run_cleanup(filename: str) -> None:
    media_dir = Path(config.MEDIA_DIR)
    file_path = media_dir / filename
    _unlink_quietly(file_path)
    # Also drop split-screen sibling if present.
    pending = job_store.read_pending_payload(media_dir)
    if pending:
        split_name = pending.get("split_screen_filename")
        if split_name and split_name != filename:
            _unlink_quietly(media_dir / split_name)
        job_id = pending.get("job_id")
        if job_id:
            job_store.clear_awaiting(media_dir, job_id)
            job_store.mark_done(media_dir, job_id)
    job_store.clear_pending_mirror(media_dir)


@app.post("/publish")
def publish(payload: PublishRequest):
    try:
        return _run_publish(payload.model_dump())
    except AlreadyPublishedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ArtifactChangedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except QualityGateError as exc:
        # 422: dosya var ve onaylı, ama yayınlanabilir kalitede değil. Retry
        # aynı dosyayla aynı sonucu verir — operatör yeniden üretmeli.
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PublishOutcomeUnknownError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except AllPlatformsFailedError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/analytics/weekly")
def analytics_weekly():
    report = build_weekly_report(
        str(Path(config.MEDIA_DIR) / "published_log.json"),
        youtube_creds={
            "client_id": config.YOUTUBE_CLIENT_ID,
            "client_secret": config.YOUTUBE_CLIENT_SECRET,
            "refresh_token": config.YOUTUBE_REFRESH_TOKEN,
        },
        meta_creds={"page_access_token": config.META_PAGE_ACCESS_TOKEN},
        # X, LinkedIn ve Pinterest i?in de ?l??m yap?l?yor; kimlik bilgisi
        # yoksa o platformun sat?r? metriksiz kal?r (rapor d??mez).
        x_creds={
            "client_id": config.X_CLIENT_ID,
            "client_secret": config.X_CLIENT_SECRET,
            "refresh_token": config.X_REFRESH_TOKEN,
        }
        if _is_configured(config.X_REFRESH_TOKEN)
        else None,
        linkedin_creds={
            "client_id": config.LINKEDIN_CLIENT_ID,
            "client_secret": config.LINKEDIN_CLIENT_SECRET,
            "refresh_token": config.LINKEDIN_REFRESH_TOKEN,
            "author_urn": config.LINKEDIN_AUTHOR_URN,
        }
        if _is_configured(config.LINKEDIN_REFRESH_TOKEN)
        else None,
        pinterest_creds={
            "client_id": config.PINTEREST_CLIENT_ID,
            "client_secret": config.PINTEREST_CLIENT_SECRET,
            "refresh_token": config.PINTEREST_REFRESH_TOKEN,
        }
        if _is_configured(config.PINTEREST_REFRESH_TOKEN)
        else None,
        tiktok_creds={
            "client_key": config.TIKTOK_CLIENT_KEY,
            "client_secret": config.TIKTOK_CLIENT_SECRET,
            "token_path": config.TIKTOK_TOKEN_PATH,
        }
        if _is_configured(config.TIKTOK_CLIENT_KEY)
        else None,
        # Ölçülen metrikler bu dizindeki performance_ledger.json'a yazılır;
        # verilmezse yayın kaydının yanına düşerdi ve defter ikiye bölünürdü.
        media_dir=str(config.MEDIA_DIR),
    )
    return {"report": report}


@app.delete("/cleanup/{filename}")
def cleanup(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="invalid filename")

    _run_cleanup(filename)

    return {"status": "deleted", "filename": filename}
