"""Belirsiz yayın sonuçlarını arka planda yeniden sorgular.

Neden gerekli: `main._run_publish` bir platform zaman aşımına uğradığında hemen
bir kez `publish_status.query_all()` çağırıyor. Platform o sırada videoyu hâlâ
işliyorsa (`pending`) sonuç doğrulanamıyor, iş `failed/publish_outcome_unknown`
olarak kalıyor ve **operatörün platformu elle kontrol etmesi** gerekiyordu.
Yol haritası kuralı "körlemesine yeniden yayın yerine önce durum sorgulama"
böylece yalnızca tek anlık denemeyle uygulanıyordu.

Bu modül ikinci katmanı ekler: belirsiz kalan işleri periyodik olarak yeniden
sorar. Hiçbir yerde yeniden yükleme (`upload_to_*`) çağrılmaz — sorgu salt
okunurdur ve mükerrer yayın oluşturamaz.

Güvenlik kararları:
  * Yalnızca `error='publish_outcome_unknown'` olan işler seçilir. Başka bir
    nedenle düşmüş işe dokunulmaz.
  * `failed/publish_outcome_unknown` hâlâ "Tekrar dene" ile claim edilebilir.
    Bu yüzden kayıt güncellemeleri `state='failed'` koşullu yapılır: operatör
    tam o sırada yayını başlattıysa (state='publishing') arka plan görevi onun
    sonucunu EZEMEZ.
  * Sorgu `unknown` veya `pending` dönerse iş **dokunulmadan** sonraki tura
    kalır. "Sorgulanamadı" asla "yayınlanmadı" sayılmaz.
  * Deneme sayısı `inflight/<job>.json` içindeki `_recovery` alanında tutulur;
    servis yeniden başlasa bile sayaç sıfırlanmaz.
  * Tüm platformlar `failed` ise iş `done` YAPILMAZ: onaylanan yayın başarısız
    olmuştur, sessiz başarıya çevirmek operatörü yanıltır.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app import jobs as job_store
from app import publish_status
from app.jsonstore import read_json, write_atomic

logger = logging.getLogger(__name__)

#: Kaç tur sonra operatöre devredilir. 6 tur × 300 sn ≈ 30 dakika.
DEFAULT_MAX_ATTEMPTS = 6
#: Çok eski bir kayıt sonsuza kadar sorgulanmaz (platform kimlikleri bayatlar).
DEFAULT_MAX_AGE_HOURS = 24
#: Yeni bir belirsizliği hemen sorgulamak yerine platforma işleme süresi ver.
MIN_AGE_SECONDS = 60

RECOVERY_KEY = "_recovery"


@dataclass
class RecoveryResult:
    """Bir turun özeti — testler ve loglama bunu kullanır."""

    candidates: int = 0
    resolved: int = 0
    still_unknown: int = 0
    exhausted: int = 0
    skipped: int = 0
    notifications: list[str] = field(default_factory=list)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def list_unknown_publications(media_dir: str | Path) -> list[dict[str, Any]]:
    """Yeniden sorgulanabilecek işler: belirsiz yayın + hâlâ `inflight` kaydı var.

    `inflight` dosyası yoksa sorgulanacak platform kimliği de yoktur; böyle bir
    işi listeye almak her tur boşuna token yenileme denemesi üretirdi.
    """
    rows = _list_jobs_by_error(media_dir, "publish_outcome_unknown")
    return [
        row for row in rows
        if publish_status.read_inflight(media_dir, row["id"])
    ]


def _list_jobs_by_error(media_dir: str | Path, error: str) -> list[dict[str, Any]]:
    """`state='failed'` ve verilen `error` değerine sahip işleri döndürür."""
    import sqlite3

    db_path = Path(media_dir) / "jobs.db"
    if not db_path.exists():
        return []
    try:
        with sqlite3.connect(str(db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM jobs WHERE state = 'failed' AND error = ?"
                " ORDER BY updated_at",
                (error,),
            ).fetchall()
    except sqlite3.Error:
        logger.exception("publish recovery: işler okunamadı")
        return []
    return [job_store._row_to_dict(row) for row in rows]



def _recovery_state(media_dir: str | Path, job_id: str) -> dict[str, Any]:
    payload = publish_status.read_inflight(media_dir, job_id)
    state = payload.get(RECOVERY_KEY)
    return dict(state) if isinstance(state, dict) else {}


def record_attempt(media_dir: str | Path, job_id: str) -> int:
    """Deneme sayacını kalıcı olarak artırır ve yeni değeri döndürür."""
    path = publish_status._inflight_path(media_dir, job_id)
    payload = read_json(path, {})
    if not isinstance(payload, dict):
        payload = {}
    state = payload.get(RECOVERY_KEY)
    state = dict(state) if isinstance(state, dict) else {}
    attempts = int(state.get("attempts", 0)) + 1
    state.update({"attempts": attempts, "last_attempt_at": _now().isoformat()})
    payload[RECOVERY_KEY] = state
    write_atomic(path, payload)
    return attempts


def _append_publish_log(
    media_dir: str | Path,
    job: dict[str, Any],
    statuses: list[publish_status.PublishStatus],
) -> None:
    """Kurtarma sonucunu `published_log.json`'a yazar.

    `job_store` içinde yayın kaydı tutan bir fonksiyon yok; yayın kaydı
    `publish_log` modülünde. `main._publish_claimed` ile aynı biçim
    kullanılır ki operatör tek bir yerden "ne oldu?" sorusunu yanıtlayabilsin.
    """
    from app.publish_log import append_publish_log, build_publish_entry

    try:
        entry = build_publish_entry(
            job_id=job["id"],
            title=job.get("title") or "",
            kind=job.get("kind") or "video",
            results=[
                {
                    "platform": status.platform,
                    "status": status.state,
                    "error": status.detail,
                }
                for status in statuses
            ],
        )
        append_publish_log(str(Path(media_dir) / "published_log.json"), entry)
    except Exception:
        logger.exception(
            "publish recovery: %s için yayın kaydı yazılamadı", job.get("id")
        )


def reconcile_job(
    media_dir: str | Path,
    job: dict[str, Any],
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> tuple[str, list[publish_status.PublishStatus]]:
    """Tek işi sorgular ve sonucu uygular.

    Dönüş: (`resolved` | `unknown` | `exhausted` | `skipped`, sorgu sonuçları).
    Bu fonksiyon senkron ve hataya dayanıklı; `query_all` kendi içinde istisnaları
    `unknown` durumuna çeviriyor.
    """
    media_dir = str(media_dir)
    job_id = job["id"]
    inflight = publish_status.read_inflight(media_dir, job_id)
    from app.publishers import publication_status

    platforms = [
        name for name in inflight
        if not name.startswith("_") and name in publication_status.RESOLVERS
    ]
    if not platforms:
        return "skipped", []

    record_attempt(media_dir, job_id)
    statuses = publish_status.query_all(media_dir, job_id, platforms)

    # Yayın durumu değişmediyse (operatör aynı anda retry başlattıysa) sonucu
    # yazmıyoruz. Bu kontrol sorgudan SONRA yapılır: sorgu uzun sürebilir.
    current = job_store.get_job(media_dir, job_id)
    if not current or current.get("state") != "failed":
        logger.info("publish recovery: %s durumu değişti, sonuç uygulanmadı", job_id)
        return "skipped", statuses

    published = [s for s in statuses if s.state == publish_status.PUBLISHED]
    terminal = [
        s for s in statuses
        if s.state in (publish_status.PUBLISHED, publish_status.FAILED)
    ]

    if published and len(terminal) == len(statuses):
        # Tüm platformlar karar verdi ve en az biri gerçekten yayınlandı.
        # main._run_publish ile aynı kural: kısmi başarı da başarıdır.
        _append_publish_log(media_dir, job, statuses)
        job_store.mark_done(media_dir, job_id)
        job_store.clear_pending_mirror(media_dir, job_id)
        publish_status.clear_inflight(media_dir, job_id)
        logger.info(
            "publish recovery: %s doğrulandı (%d/%d platform yayında)",
            job_id, len(published), len(statuses),
        )
        return "resolved", statuses

    if terminal and len(terminal) == len(statuses):
        # Hepsi kesin olarak başarısız: yayın gerçekleşmemiş. `done` yapmak
        # sessiz başarı olurdu — failed kalır ama neden netleşir.
        _append_publish_log(media_dir, job, statuses)
        job_store.update_job(
            media_dir, job_id, error="publish_confirmed_not_published"
        )
        publish_status.clear_inflight(media_dir, job_id)
        logger.warning("publish recovery: %s yayınlanmadığı doğrulandı", job_id)
        return "exhausted", statuses

    attempts = int(_recovery_state(media_dir, job_id).get("attempts", 0))
    if attempts >= max_attempts:
        # Hâlâ pending/unknown: otomasyon burada durur, karar operatörde.
        job_store.update_job(
            media_dir, job_id, error="publish_outcome_unknown_needs_manual_check"
        )
        logger.warning(
            "publish recovery: %s %d denemede çözülemedi, operatöre devredildi",
            job_id, attempts,
        )
        return "exhausted", statuses

    return "unknown", statuses


def recover_unknown_publications(
    media_dir: str | Path,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    max_age_hours: float = DEFAULT_MAX_AGE_HOURS,
    min_age_seconds: float = MIN_AGE_SECONDS,
) -> RecoveryResult:
    """Bir tur çalıştırır; hiçbir zaman istisna fırlatmaz (iş başına izole)."""
    result = RecoveryResult()
    now = _now()
    for job in list_unknown_publications(media_dir):
        result.candidates += 1
        updated = _parse_ts(job.get("updated_at"))
        if updated is not None:
            age = (now - updated).total_seconds()
            if age < min_age_seconds or age > max_age_hours * 3600:
                result.skipped += 1
                continue
        attempts = int(_recovery_state(media_dir, job["id"]).get("attempts", 0))
        if attempts >= max_attempts:
            result.skipped += 1
            continue
        try:
            outcome, statuses = reconcile_job(
                media_dir, job, max_attempts=max_attempts
            )
        except Exception:
            logger.exception("publish recovery: %s işlenemedi", job.get("id"))
            result.still_unknown += 1
            continue
        if outcome == "resolved":
            result.resolved += 1
            names = ", ".join(
                s.platform for s in statuses if s.state == publish_status.PUBLISHED
            )
            result.notifications.append(
                f"✅ Belirsiz yayın sonucu netleşti\n"
                f"İş: {job['id']}\nBaşlık: {job.get('title') or '-'}\n"
                f"Yayınlanan platformlar: {names}"
            )
        elif outcome == "exhausted":
            result.exhausted += 1
            result.notifications.append(
                f"⚠️ Yayın sonucu hâlâ belirsiz — manuel kontrol gerekli\n"
                f"İş: {job['id']}\nBaşlık: {job.get('title') or '-'}\n"
                f"Platformları kontrol edin; otomatik yeniden yükleme YAPILMADI."
            )
        elif outcome == "unknown":
            result.still_unknown += 1
        else:
            result.skipped += 1
    return result


async def run_recovery_loop(
    media_dir: str | Path,
    *,
    interval_seconds: int = 300,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    notify: Callable[[str], Any] | None = None,
) -> None:
    """Periyodik görev. `asyncio.CancelledError` dışarı bırakılır (lifespan kapatır).

    İlk tur hemen çalışır: servis yeniden başlatıldığında yarım kalan kurtarma
    5 dakika beklemez. Ağ çağrıları threadpool'da — event loop bloklanmaz.
    """
    while True:
        try:
            result = await asyncio.to_thread(
                recover_unknown_publications,
                media_dir,
                max_attempts=max_attempts,
            )
            if result.candidates:
                logger.info(
                    "publish recovery turu: %d aday, %d çözüldü, %d belirsiz, "
                    "%d operatöre, %d atlandı",
                    result.candidates, result.resolved, result.still_unknown,
                    result.exhausted, result.skipped,
                )
            if notify is not None:
                for message in result.notifications:
                    try:
                        maybe_awaitable = notify(message)
                        if asyncio.iscoroutine(maybe_awaitable):
                            await maybe_awaitable
                    except Exception:
                        logger.exception("publish recovery: bildirim gönderilemedi")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("publish recovery turu başarısız")
        await asyncio.sleep(max(1, interval_seconds))

