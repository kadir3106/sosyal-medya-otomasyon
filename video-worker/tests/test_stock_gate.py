"""Görsel alaka kapısı — stock hattına VLM doğrulama kablolaması.

İki katman ölçülür:
1. `app/stock_gate.py` karar mantığı — REJECT reddet, UNAVAILABLE/UNCERTAIN/
   exception kabul (fail-open).
2. `fetch_stock_clips`'in verify_fn kancası — reddedilen klip silinir,
   kimliği hariç tutulur, sıradaki aday denenir; tavan aşılınca doğrulama
   atlanır.

Ağa çıkmaz: VLM katmanı monkeypatch'li.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.stock_gate import (
    build_scene_verify_fn,
    max_rejects_for,
    maybe_scene_verifier,
)
from app.stock_media import fetch_stock_clips


def _fake_search_results(n: int):
    return [
        (i + 1, f"https://example.com/clip_{i + 1}.mp4", False) for i in range(n)
    ]


def _write_download(url: str, destination: Path) -> None:
    Path(destination).write_bytes(b"FAKEVIDEOBYTES")


def test_stock_gate_reject_deletes_clip_and_tries_next(tmp_path):
    calls = {"n": 0}

    def verify_fn(query: str, clip_path: Path) -> bool:
        calls["n"] += 1
        return calls["n"] > 1  # ilk klip RED, ikinci kabul

    meta = {}
    with patch(
        "app.stock_media._search_portrait_video",
        side_effect=_fake_search_results(2),
    ), patch(
        "app.stock_media._download_file", side_effect=_write_download
    ):
        result = fetch_stock_clips(
            ["rolex watch"],
            count=1,
            api_key="fake-key",
            output_dir=str(tmp_path),
            enable_mixkit=False,
            meta_out=meta,
            verify_fn=verify_fn,
        )

    assert result == [str(tmp_path / "clip_0.mp4")]
    assert (tmp_path / "clip_0.mp4").read_bytes() == b"FAKEVIDEOBYTES"
    assert meta["verify_rejects"] == 1
    assert meta["verify_skipped"] is False
    assert meta["attempts"] == 2


def test_stock_gate_verify_exception_fails_open(tmp_path):
    def verify_fn(query: str, clip_path: Path) -> bool:
        raise RuntimeError("VLM_UNAVAILABLE: down")

    meta = {}
    with patch(
        "app.stock_media._search_portrait_video",
        side_effect=_fake_search_results(1),
    ), patch(
        "app.stock_media._download_file", side_effect=_write_download
    ):
        result = fetch_stock_clips(
            ["rolex watch"],
            count=1,
            api_key="fake-key",
            output_dir=str(tmp_path),
            enable_mixkit=False,
            meta_out=meta,
            verify_fn=verify_fn,
        )

    # Kapı hata verse de üretim bloklanmaz: klip kabul edilir.
    assert result == [str(tmp_path / "clip_0.mp4")]
    assert meta["verify_rejects"] == 0


def test_stock_gate_reject_ceiling_stops_verification(tmp_path):
    meta = {}
    with patch(
        "app.stock_media._search_portrait_video",
        side_effect=_fake_search_results(5),
    ), patch(
        "app.stock_media._download_file", side_effect=_write_download
    ), patch(
        "app.stock_media._search_pixabay_video", return_value=(None, None, False)
    ):
        result = fetch_stock_clips(
            ["rolex watch"],
            count=1,
            api_key="fake-key",
            output_dir=str(tmp_path),
            enable_mixkit=False,
            meta_out=meta,
            verify_fn=lambda q, p: False,  # her klip RED
            max_rejects=2,
        )

    # 2 RED sonrası doğrulama atlanır, 3. klip doğrulanmadan kabul edilir —
    # döngü tavan yüzünden hiç klip üretemez hale gelmez.
    assert result == [str(tmp_path / "clip_0.mp4")]
    assert meta["verify_rejects"] == 2
    assert meta["verify_skipped"] is True


def test_stock_gate_disabled_by_default(monkeypatch):
    monkeypatch.delenv("VISUAL_VERIFIER_ENABLED", raising=False)
    assert maybe_scene_verifier() is None


def test_stock_gate_unavailable_vlm_fails_open(monkeypatch, tmp_path):
    monkeypatch.setenv("VISUAL_VERIFIER_ENABLED", "true")

    class _UnavailableVerifier:
        def __init__(self, *args, **kwargs):
            self.available = False

    with patch(
        "app.documentary_v2.verifier.remote_vlm.RemoteVLMVerifier",
        _UnavailableVerifier,
    ):
        verify = maybe_scene_verifier(job_id="job-1")

    assert verify is not None
    assert verify.skip_reason == "vlm_unavailable"
    # Anahtar yokken kapı her klipe evet der — üretim durmaz.
    assert verify("rolex watch", tmp_path / "x.mp4") is True


def test_stock_gate_reject_decision_rejects(monkeypatch, tmp_path):
    fake = SimpleNamespace(
        decision="REJECT", reason_codes=[], explanation_short="river, no watch"
    )
    with patch("app.documentary_v2.verifier.verify_candidate", return_value=fake):
        verify = build_scene_verify_fn(job_id="job-1")
        assert verify("Rolex watch", tmp_path / "clip.mp4") is False


def test_stock_gate_uncertain_and_unavailable_accept(monkeypatch, tmp_path):
    uncertain = SimpleNamespace(
        decision="UNCERTAIN", reason_codes=["VLM_UNAVAILABLE"], explanation_short=""
    )
    with patch("app.documentary_v2.verifier.verify_candidate", return_value=uncertain):
        verify = build_scene_verify_fn(job_id="job-1")
        assert verify("Rolex watch", tmp_path / "clip.mp4") is True

    def _raise(*args, **kwargs):
        raise RuntimeError("boom")

    with patch("app.documentary_v2.verifier.verify_candidate", side_effect=_raise):
        verify2 = build_scene_verify_fn(job_id="job-1")
        assert verify2("Rolex watch", tmp_path / "clip.mp4") is True


def test_stock_gate_reject_uses_mock_provider_end_to_end(tmp_path):
    """Gerçek verify_candidate + MockVisualVerifier ile karar yolu.

    Görsel üzerinde ffmpeg gerektirmemesi için media_kind senaryosu değil,
    sağlayıcı → karar zinciri ölçülür: fixture tag'i RED gözlemi döndürür.
    """
    from app.documentary_v2.schemas import VisualVerificationRequest
    from app.documentary_v2.verifier import verify_candidate
    from app.documentary_v2.verifier.mock import MockVisualVerifier
    from app.documentary_v2.verifier.reason_codes import DECISION_REJECT

    # verify_candidate'i çağırmak yerine karar sabitinin mock'la uyumunu doğrula:
    # reject-şekilli gözlem gerçek zincirde DECISION_REJECT üretmelidir.
    provider = MockVisualVerifier(observation={
        "visible_entities": [],
        "visible_objects": ["river", "rocks"],
        "visible_actions": ["flowing"],
        "visible_setting": "rocky river outdoors",
        "visible_location": "wilderness river",
        "visible_text_summary": "",
        "motion_description": "water motion",
        "dominant_visual_concept": "river landscape",
        "entity_alignment": "NONE",
        "concept_alignment": "NONE",
        "action_alignment": "NONE",
        "location_alignment": "NONE",
        "entity_specificity": "UNRELATED",
        "motion_value": "NATURAL_SUBJECT_MOTION",
        "visual_role": "UNRELATED",
        "authenticity_support": "STOCK_ILLUSTRATION",
        "genericness": "HIGH",
        "contradictions": ["requested watch; visible river"],
        "forbidden_concept_hits": [],
        "metadata_visual_conflict": True,
        "visual_supported_claims": [],
        "metadata_supported_claims": ["rolex watch"],
        "entity_presence_ratio": 0.0,
        "concept_presence_ratio": 0.0,
        "confidence": 0.92,
        "explanation_short": "River visible; no watch.",
    })
    img = tmp_path / "still.jpg"
    from PIL import Image

    Image.new("RGB", (64, 64), (10, 80, 160)).save(img)

    request = VisualVerificationRequest(
        verification_id="vv:gate-test",
        job_id="job-g",
        candidate_id="cand:gate:1",
        required_visual_concept="Rolex watch",
        semantic_domain="luxury_watch",
        required_entities=["Rolex"],
        strict_entity_mode=True,
    )
    result = verify_candidate(
        request,
        media_path=img,
        media_kind="image",
        provider=provider,
        use_cache=False,
    )
    assert result.decision == DECISION_REJECT


def test_stock_gate_max_rejects_scales_with_scene_count():
    from app.config import config

    original = config.VISUAL_VERIFIER_MAX_CANDIDATES
    try:
        config.VISUAL_VERIFIER_MAX_CANDIDATES = 3
        assert max_rejects_for(0) >= 1
        assert max_rejects_for(4) == 12
        assert max_rejects_for(8) == 24
        config.VISUAL_VERIFIER_MAX_CANDIDATES = 5
        assert max_rejects_for(4) == 20
    finally:
        config.VISUAL_VERIFIER_MAX_CANDIDATES = original
