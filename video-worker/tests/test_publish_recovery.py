"""Belirsiz yayın sonuçlarının arka planda yeniden sorgulanması.

`publish_recovery` iki kritik güvenlik kuralını uygular:
  * Sorgu salt okunurdur — hiçbir yerde yeniden yükleme çağrılmaz.
  * Operatör aynı anda retry başlattıysa arka plan sonucu EZMEZ.

Bu testler gerçek `jobs` deposu ve `tmp_path` üzerinde çalışır; ağa çıkmaz
(`query_all` stub'lanır).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from app import jobs as job_store
from app import publish_recovery, publish_status
from app.publish_status import PublishStatus
from app.publishers import publication_status

# --- yardımcılar --------------------------------------------------------------


def _iso(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) - delta).isoformat()


def _make_job(media_dir, *, job_id="job1", state="failed",
              error="publish_outcome_unknown", age=timedelta(minutes=10)):
    """Belirsiz yayın işi oluşturur ve yaşını ayarlar."""
    import sqlite3

    job_store.create_job(media_dir, job_id, title="Test video")
    job_store.update_job(media_dir, job_id, state=state, error=error)
    # `update_job` updated_at kabul etmiyor; yaşı doğrudan yazıyoruz.
    with sqlite3.connect(str(media_dir / "jobs.db")) as conn:
        conn.execute(
            "UPDATE jobs SET updated_at = ? WHERE id = ?", (_iso(age), job_id)
        )
    return job_store.get_job(media_dir, job_id)


@pytest.fixture(autouse=True)
def _stub_query_all(monkeypatch):
    """Ağ yok: varsayılan olarak hiçbir platform sorgulanamıyor."""
    monkeypatch.setattr(
        publish_status, "query_all", lambda media_dir, job_id, platforms: []
    )
    # Hangi platformların "sorgulanabilir" sayıldığını belirleyen kayıt defteri
    # `app.publishers.publication_status` içinde tutuluyor.
    monkeypatch.setitem(
        publication_status.RESOLVERS,
        "tiktok",
        lambda *args, **kwargs: PublishStatus(
            platform="tiktok", state=publish_status.PENDING
        ),
    )


def _set_statuses(monkeypatch, mapping):
    """`query_all`'ı platform -> durum eşlemesine göre stub'lar."""

    def fake_query_all(media_dir, job_id, platforms):
        return [
            mapping[p] if isinstance(mapping[p], PublishStatus)
            else PublishStatus(platform=p, state=mapping[p])
            for p in platforms
        ]

    monkeypatch.setattr(publish_status, "query_all", fake_query_all)


# --- aday seçimi --------------------------------------------------------------


def test_only_unknown_outcome_jobs_are_listed(tmp_path):
    job_store.create_job(tmp_path, job_id="unknown", title="A")
    job_store.update_job(
        tmp_path, "unknown", state="failed", error="publish_outcome_unknown"
    )
    publish_status.record_inflight(tmp_path, "unknown", "tiktok", {"publish_id": "v1"})

    job_store.create_job(tmp_path, "b" if False else "other", title="B")
    job_store.update_job(
        tmp_path, "other", state="failed", error="render_failed"
    )
    publish_status.record_inflight(tmp_path, "other", "tiktok", {"publish_id": "v2"})

    ids = [row["id"] for row in publish_recovery.list_unknown_publications(tmp_path)]

    assert ids == ["unknown"]


def test_job_without_inflight_record_is_not_listed(tmp_path):
    """Kimlik yoksa sorgulanacak bir şey de yok — boşuna tur üretilmemeli."""
    job_store.create_job(tmp_path, job_id="job1", title="A")
    job_store.update_job(
        tmp_path, "job1", state="failed", error="publish_outcome_unknown"
    )

    assert publish_recovery.list_unknown_publications(tmp_path) == []


# --- deneme sayacı ------------------------------------------------------------


def test_record_attempt_increments_persistently(tmp_path):
    publish_status.record_inflight(tmp_path, "job1", "tiktok", {"publish_id": "v1"})

    assert publish_recovery.record_attempt(tmp_path, "job1") == 1
    assert publish_recovery.record_attempt(tmp_path, "job1") == 2

    # Diske yazıldı mı: yeni okuma aynı değeri görmeli.
    assert publish_recovery._recovery_state(tmp_path, "job1")["attempts"] == 2
    # Platform kimliği korunmuş olmalı.
    assert publish_status.read_inflight(tmp_path, "job1")["tiktok"]["publish_id"] == "v1"


def test_record_attempt_creates_file_when_missing(tmp_path):
    assert publish_recovery.record_attempt(tmp_path, "job1") == 1
    assert publish_recovery._recovery_state(tmp_path, "job1")["attempts"] == 1


def test_recovery_key_does_not_break_platform_listing(tmp_path):
    """`_recovery` alanı platform adı sanılmamalı."""
    publish_status.record_inflight(tmp_path, "job1", "tiktok", {"publish_id": "v1"})
    publish_recovery.record_attempt(tmp_path, "job1")

    # inflight var ama job yok -> aday listesi boş
    publish_recovery.list_unknown_publications(tmp_path)


# --- reconcile_job: sonuç uygulama -------------------------------------------


def _make_candidate(tmp_path, monkeypatch, mapping, *, job_id="job1"):
    """Belirsiz iş + inflight kaydı + stub'lanmış sorgu sonucu hazırlar."""
    job = _make_job(tmp_path, job_id=job_id)
    publish_status.record_inflight(tmp_path, job_id, "tiktok", {"publish_id": "v1"})
    _set_statuses(monkeypatch, mapping)
    return job


def test_published_status_marks_job_done(tmp_path, monkeypatch):
    job = _make_candidate(tmp_path, monkeypatch, {"tiktok": publish_status.PUBLISHED})

    outcome, statuses = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "resolved"
    assert job_store.get_job(tmp_path, "job1")["state"] == "done"
    # Kimlik artık gerekmiyor: inflight temizlenmiş olmalı.
    assert publish_status.read_inflight(tmp_path, "job1") == {}
    assert len(statuses) == 1


def test_partial_success_is_treated_as_success(tmp_path, monkeypatch):
    """main._run_publish ile aynı kural: en az biri yayınlandıysa iş başarılı."""
    job = _make_candidate(
        tmp_path,
        monkeypatch,
        {"tiktok": publish_status.PUBLISHED, "youtube": publish_status.FAILED},
    )

    outcome, _ = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "resolved"
    assert job_store.get_job(tmp_path, "job1")["state"] == "done"


def test_all_failed_does_not_mark_done(tmp_path, monkeypatch):
    """Sessiz başarı yasak: yayınlanmadığı doğrulanan iş `done` olmamalı."""
    job = _make_candidate(
        tmp_path,
        monkeypatch,
        {"tiktok": publish_status.FAILED, "youtube": publish_status.FAILED},
    )

    outcome, _ = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "exhausted"
    stored = job_store.get_job(tmp_path, "job1")
    assert stored["state"] == "failed"
    assert stored["error"] == "publish_confirmed_not_published"
    assert publish_status.read_inflight(tmp_path, "job1") == {}


def test_pending_keeps_job_untouched(tmp_path, monkeypatch):
    """`pending` = platform hâlâ işliyor; sonuç yazılmaz, sonraki tur beklenir."""
    job = _make_candidate(tmp_path, monkeypatch, {"tiktok": publish_status.PENDING})

    outcome, _ = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "unknown"
    stored = job_store.get_job(tmp_path, "job1")
    assert stored["state"] == "failed"
    assert stored["error"] == "publish_outcome_unknown"
    # Deneme sayacı artmış olmalı ki sonsuz döngü olmasın.
    assert publish_recovery._recovery_state(tmp_path, "job1")["attempts"] == 1


def test_unknown_status_is_never_treated_as_not_published(tmp_path, monkeypatch):
    """'Sorgulanamadı' asla 'yayınlanmadı' sayılmamalı."""
    job = _make_candidate(tmp_path, monkeypatch, {"tiktok": publish_status.UNKNOWN})

    outcome, _ = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "unknown"
    assert job_store.get_job(tmp_path, "job1")["error"] == "publish_outcome_unknown"


def test_operator_retry_wins_over_background_result(tmp_path, monkeypatch):
    """Sorgu sürerken operatör retry başlattıysa arka plan sonucu EZMEMELİ."""
    job = _make_candidate(tmp_path, monkeypatch, {"tiktok": publish_status.PUBLISHED})

    # Sorgu sırasında (yani reconcile içinde) operatör işi claim etmiş gibi yap.
    def fake_query_all(media_dir, job_id, platforms):
        job_store.update_job(media_dir, job_id, state="publishing")
        return [PublishStatus(platform="tiktok", state=publish_status.PUBLISHED)]

    monkeypatch.setattr(publish_status, "query_all", fake_query_all)

    outcome, _ = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "skipped"
    assert job_store.get_job(tmp_path, "job1")["state"] == "publishing"


def test_max_attempts_hands_job_to_operator(tmp_path, monkeypatch):
    job = _make_candidate(tmp_path, monkeypatch, {"tiktok": publish_status.PENDING})
    for _ in range(publish_recovery.DEFAULT_MAX_ATTEMPTS):
        publish_recovery.record_attempt(tmp_path, "job1")

    outcome, _ = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "exhausted"
    stored = job_store.get_job(tmp_path, "job1")
    assert stored["error"] == "publish_outcome_unknown_needs_manual_check"
    assert stored["state"] == "failed"


def test_unsupported_platform_is_skipped(tmp_path, monkeypatch):
    """Sorgulanamayan platform kurtarmayı kilitlememeli/başarıyı bloklamamalı."""
    job = _make_job(tmp_path)
    publish_status.record_inflight(tmp_path, "job1", "tiktok", {"publish_id": "v1"})
    publish_status.record_inflight(tmp_path, "job1", "mySpace", {"id": "x"})
    _set_statuses(monkeypatch, {"tiktok": publish_status.PUBLISHED})

    outcome, statuses = publish_recovery.reconcile_job(tmp_path, job)

    assert outcome == "resolved"
    assert [s.platform for s in statuses] == ["tiktok"]


# --- tur (recover_unknown_publications) --------------------------------------


def test_fresh_job_is_skipped_until_it_ages(tmp_path, monkeypatch):
    """Yeni düşen işe hemen sorgu atmak boşuna token harcar."""
    job_store.create_job(tmp_path, "job1", title="A")
    job_store.update_job(
        tmp_path, "job1", state="failed", error="publish_outcome_unknown"
    )
    publish_status.record_inflight(tmp_path, "job1", "tiktok", {"publish_id": "v1"})
    _set_statuses(monkeypatch, {"tiktok": publish_status.PUBLISHED})

    result = publish_recovery.recover_unknown_publications(tmp_path, min_age_seconds=600)

    assert result.candidates == 1
    assert result.skipped == 1
    assert result.resolved == 0
    assert job_store.get_job(tmp_path, "job1")["state"] == "failed"


def test_stale_job_outside_max_age_is_skipped(tmp_path, monkeypatch):
    job = _make_job(tmp_path, age=timedelta(hours=48))
    publish_status.record_inflight(tmp_path, "job1", "tiktok", {"publish_id": "v1"})
    _set_statuses(monkeypatch, {"tiktok": publish_status.PUBLISHED})

    result = publish_recovery.recover_unknown_publications(
        tmp_path, max_age_hours=24, min_age_seconds=0
    )

    assert job["id"] == "job1"
    assert result.skipped == 1
    assert result.resolved == 0


def test_recovery_turn_reports_notification_on_resolve(tmp_path, monkeypatch):
    _make_job(tmp_path)
    publish_status.record_inflight(tmp_path, "job1", "tiktok", {"publish_id": "v1"})
    _set_statuses(monkeypatch, {"tiktok": publish_status.PUBLISHED})

    result = publish_recovery.recover_unknown_publications(tmp_path, min_age_seconds=0)

    assert result.resolved == 1
    assert len(result.notifications) == 1
    assert "job1" in result.notifications[0]


def test_recovery_turn_isolates_failing_job(tmp_path, monkeypatch):
    """Bir işin sorgusu patlarsa diğerleri işlenmeye devam etmeli."""
    _make_job(tmp_path, job_id="bad")
    _make_job(tmp_path, job_id="good")
    publish_status.record_inflight(tmp_path, "bad", "tiktok", {"publish_id": "v1"})
    publish_status.record_inflight(tmp_path, "good", "tiktok", {"publish_id": "v2"})

    def flaky_query_all(media_dir, job_id, platforms):
        if job_id == "bad":
            raise RuntimeError("token yenileme patladı")
        return [PublishStatus(platform="tiktok", state=publish_status.PUBLISHED)]

    monkeypatch.setattr(publish_status, "query_all", flaky_query_all)

    result = publish_recovery.recover_unknown_publications(tmp_path, min_age_seconds=0)

    assert result.still_unknown == 1
    assert result.resolved == 1
    assert job_store.get_job(tmp_path, "good")["state"] == "done"


# --- run_recovery_loop --------------------------------------------------------


def test_loop_runs_a_turn_before_sleeping(tmp_path, monkeypatch):
    """Servis yeniden başladığında kurtarma 5 dakika beklememeli."""
    calls = []

    def fake_turn(media_dir, *, max_attempts):
        calls.append(media_dir)
        return publish_recovery.RecoveryResult()

    monkeypatch.setattr(publish_recovery, "recover_unknown_publications", fake_turn)

    async def scenario():
        task = asyncio.create_task(
            publish_recovery.run_recovery_loop(tmp_path, interval_seconds=3600)
        )
        while not calls:
            await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert len(calls) == 1


def test_loop_survives_turn_exception(tmp_path, monkeypatch):
    """Arka plan görevi asla ölmemeli; hata loglanıp sonraki tur denenmeli."""
    calls = []

    def boom(media_dir, *, max_attempts):
        calls.append(1)
        raise RuntimeError("tur patladı")

    monkeypatch.setattr(publish_recovery, "recover_unknown_publications", boom)

    async def scenario():
        task = asyncio.create_task(
            publish_recovery.run_recovery_loop(tmp_path, interval_seconds=1)
        )
        while len(calls) < 2:
            await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert len(calls) >= 2


def test_loop_notification_failure_does_not_kill_loop(tmp_path, monkeypatch):
    """Telegram hatası kurtarma döngüsünü durdurmamalı."""
    turns = []

    def fake_turn(media_dir, *, max_attempts):
        turns.append(1)
        result = publish_recovery.RecoveryResult()
        result.notifications.append("bildirim")
        return result

    monkeypatch.setattr(publish_recovery, "recover_unknown_publications", fake_turn)

    notified = []

    async def failing_notify(message):
        notified.append(message)
        raise RuntimeError("telegram down")

    async def scenario():
        task = asyncio.create_task(
            publish_recovery.run_recovery_loop(
                tmp_path, interval_seconds=1, notify=failing_notify
            )
        )
        while len(notified) < 2:
            await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert len(notified) >= 2


