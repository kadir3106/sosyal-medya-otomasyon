"""SSRF korumalı indirme kablolaması — ham `session.get` kalmadığının ölçümü.

FAZ 2 sertleştirmesinin regresyon testi: stok klip, kişi arşivi portresi,
Pexels foto fallback, Pollinations, Fal Flux ve Kling indirmelerinin hepsi
`app.safe_download.safe_http_download` üzerinden geçiyor ve açık bir bayt
üst sınırı taşıyor. Bu testler ağa çıkmaz — indirme katmanı monkeypatch'li.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests

from app.safe_download import SafeDownloadError

_EIGHTY_MB = 80 * 1024 * 1024


# --- stock_media -----------------------------------------------------------


def test_stock_media_download_file_routes_through_safe_download(tmp_path):
    from app.stock_media import _download_file

    with patch("app.stock_media.safe_http_download") as mock_dl:
        _download_file("https://cdn.example.com/clip.mp4", tmp_path / "clip.mp4")

    mock_dl.assert_called_once()
    kwargs = mock_dl.call_args.kwargs
    assert kwargs["dest"] == tmp_path / "clip.mp4"
    assert 0 < kwargs["max_bytes"] <= _EIGHTY_MB


def test_stock_media_download_file_keeps_mixkit_user_agent(tmp_path):
    from app.stock_media import _MIXKIT_UA, _download_file

    with patch("app.stock_media.safe_http_download") as mock_dl:
        _download_file("https://assets.mixkit.co/videos/x.mp4", tmp_path / "x.mp4")

    assert mock_dl.call_args.kwargs["headers"] == _MIXKIT_UA


# --- director: kişi arşivi portresi ----------------------------------------


def _person_candidate() -> object:
    from app.director_gate import AssetCandidate

    return AssetCandidate(
        provider="wikipedia_pageimage",
        asset_id="wiki:test",
        download_url="https://upload.wikimedia.org/w/commons/p.jpg",
        kind="stock_photo",
    )


def _gate():
    return SimpleNamespace(
        relevance_score=0.9, entity_score=0.9, specificity_score=0.85
    )


def _run_person_archive(tmp_path, motion_side_effect=None, **dl_patches):
    from app import director

    with patch("app.ai_visuals.image_to_motion_clip") as mock_motion:
        if motion_side_effect is not None:
            mock_motion.side_effect = motion_side_effect
        dl_mock = patch(
            "app.director.safe_http_download", **dl_patches
        ).start()
        try:
            result = director._download_person_archive_clip(
                _person_candidate(),
                {},
                _gate(),
                output_dir=tmp_path,
                clip_index=0,
                clip_duration=2.0,
            )
        finally:
            patch.stopall()
    return result, mock_motion, dl_mock


def test_person_archive_download_blocked_reports_gate_reason(tmp_path):
    result, mock_motion, _ = _run_person_archive(
        tmp_path, side_effect=SafeDownloadError("blocked_ip")
    )
    path, meta = result
    assert path is None
    assert meta["gate_reason"] == "person_download_blocked:blocked_ip"
    mock_motion.assert_not_called()


def test_person_archive_download_http_error_reports_status(tmp_path):
    result, _, _ = _run_person_archive(
        tmp_path,
        side_effect=requests.HTTPError(
            response=SimpleNamespace(status_code=503)
        ),
    )
    path, meta = result
    assert path is None
    assert meta["gate_reason"] == "person_download_http_503"


def test_person_archive_download_rejects_html_payload(tmp_path):
    result, mock_motion, _ = _run_person_archive(
        tmp_path, return_value=b"<html>not an image" * 300
    )
    path, meta = result
    assert path is None
    assert meta["gate_reason"] == "person_download_too_small"
    mock_motion.assert_not_called()


def test_person_archive_download_success_writes_still_and_clip(tmp_path):
    result, _, dl_mock = _run_person_archive(
        tmp_path,
        motion_side_effect=lambda img, dest, **kw: Path(dest).write_bytes(
            b"clipdata"
        ),
        return_value=b"j" * 4096,
    )
    path, meta = result
    assert path == str(tmp_path / "clip_0.mp4")
    assert meta["gate_reason"] == "person_archive_accepted"
    assert (tmp_path / "person_archive_0.jpg").read_bytes() == b"j" * 4096
    assert (tmp_path / "clip_0.mp4").read_bytes() == b"clipdata"
    assert 0 < dl_mock.call_args.kwargs["max_bytes"] <= _EIGHTY_MB


# --- director: kapılı Pexels fotoğrafı --------------------------------------


def _run_stock_photo(tmp_path, motion_side_effect=None, **dl_patches):
    from app import director
    from app.director_gate import SceneNeed

    search_resp = MagicMock(status_code=200)
    search_resp.json.return_value = {
        "photos": [
            {
                "id": 7,
                "alt": "dark luxury macro",
                "url": "https://pexels.com/photo/7",
                "photographer": "x",
                "src": {"large2x": "https://images.pexels.com/p/7.jpg"},
            }
        ]
    }
    gate = SimpleNamespace(
        accepted=True,
        relevance_score=0.9,
        entity_score=0.9,
        specificity_score=0.85,
        reason="ok",
        forbidden_hit=False,
    )
    with patch.object(director.config, "PEXELS_API_KEY", "key"), \
         patch("app.ai_visuals.image_to_motion_clip") as mock_motion, \
         patch("app.director.evaluate_asset", return_value=gate), \
         patch("app.http_client.session.get", return_value=search_resp):
        if motion_side_effect is not None:
            mock_motion.side_effect = motion_side_effect
        dl_mock = patch(
            "app.director.safe_http_download", **dl_patches
        ).start()
        try:
            result = director._try_stock_photo_gated(
                query="dark luxury macro",
                need=SceneNeed(queries=["dark luxury macro"]),
                output_dir=tmp_path,
                clip_index=0,
                clip_duration=2.0,
                attempts=[],
            )
        finally:
            patch.stopall()
    return result, mock_motion, dl_mock


def test_stock_photo_download_blocked_reports_miss(tmp_path):
    result, mock_motion, _ = _run_stock_photo(
        tmp_path, side_effect=SafeDownloadError("blocked_ip")
    )
    path, meta = result
    assert path is None
    assert meta["gate_reason"] == "photo_download_failed"
    mock_motion.assert_not_called()


def test_stock_photo_download_success_writes_image(tmp_path):
    result, _, dl_mock = _run_stock_photo(
        tmp_path,
        motion_side_effect=lambda img, dest, **kw: Path(dest).write_bytes(
            b"clipdata"
        ),
        return_value=b"p" * 4096,
    )
    path, meta = result
    assert path == str(tmp_path / "clip_0.mp4")
    assert meta["source"] == "pexels_photo"
    assert (tmp_path / "director_photo_0.jpg").read_bytes() == b"p" * 4096
    assert 0 < dl_mock.call_args.kwargs["max_bytes"] <= _EIGHTY_MB


# --- ai_visuals: Pexels foto fallback ---------------------------------------


def test_pexels_photo_fallback_download_is_guarded(tmp_path):
    from app import ai_visuals

    search_resp = MagicMock(status_code=200)
    search_resp.json.return_value = {
        "photos": [{"src": {"large2x": "https://images.pexels.com/p.jpg"}}]
    }
    with patch("app.ai_visuals.session.get", return_value=search_resp), \
         patch(
             "app.ai_visuals.safe_http_download", return_value=b"x" * 2048
         ) as mock_dl:
        ok = ai_visuals._fetch_pexels_photo("query", "key", tmp_path / "p.jpg")

    assert ok is True
    assert (tmp_path / "p.jpg").read_bytes() == b"x" * 2048
    assert mock_dl.call_args.args[0] == "https://images.pexels.com/p.jpg"
    assert 0 < mock_dl.call_args.kwargs["max_bytes"] <= _EIGHTY_MB


# --- ai_visuals: Pollinations ------------------------------------------------


def test_pollinations_download_is_guarded(tmp_path):
    from app import ai_visuals

    with patch(
        "app.ai_visuals.safe_http_download", return_value=b"y" * 4096
    ) as mock_dl:
        out = ai_visuals._generate_pollinations_image(
            "a b c", tmp_path / "poll.jpg", 768, 1344
        )

    assert out == tmp_path / "poll.jpg"
    assert (tmp_path / "poll.jpg").read_bytes() == b"y" * 4096
    assert mock_dl.call_args.args[0].startswith(
        "https://image.pollinations.ai/prompt/"
    )
    assert 0 < mock_dl.call_args.kwargs["max_bytes"] <= _EIGHTY_MB


# --- ai_visuals: Fal Flux sonuç görseli --------------------------------------


def test_fal_flux_image_download_is_guarded(tmp_path):
    from app import ai_visuals

    submit = MagicMock(status_code=200, text="")
    submit.json.return_value = {"request_id": "r1"}
    status = MagicMock(status_code=200, text="")
    status.json.return_value = {"status": "COMPLETED"}
    result = MagicMock(status_code=200, text="")
    result.json.return_value = {
        "images": [{"url": "https://storage.fal.run/img.png"}]
    }

    with patch.object(ai_visuals, "FLUX_POLL_INTERVAL_SECONDS", 0), \
         patch("app.ai_visuals.session.post", return_value=submit), \
         patch("app.ai_visuals.session.get", side_effect=[status, result]), \
         patch(
             "app.ai_visuals.safe_http_download", return_value=b"z" * 4096
         ) as mock_dl:
        out = ai_visuals.generate_fal_flux_image(
            "prompt", tmp_path / "fal.png", "key"
        )

    assert out == tmp_path / "fal.png"
    assert mock_dl.call_args.args[0] == "https://storage.fal.run/img.png"
    assert 0 < mock_dl.call_args.kwargs["max_bytes"] <= _EIGHTY_MB


# --- ai_video_engine: Kling video gövdesi ------------------------------------


def test_kling_video_download_is_guarded(tmp_path):
    from app import ai_video_engine

    submit = MagicMock(status_code=200, text="")
    submit.json.return_value = {"request_id": "r1"}
    status = MagicMock(status_code=200, text="")
    status.json.return_value = {"status": "COMPLETED"}
    result = MagicMock(status_code=200, text="")
    result.json.return_value = {
        "video": {"url": "https://storage.fal.run/v.mp4"}
    }

    out_file = tmp_path / "kling.mp4"

    def fake_dl(url, **kwargs):
        Path(kwargs["dest"]).write_bytes(b"videodata")
        return b""

    with patch.object(ai_video_engine, "KLING_POLL_INTERVAL_SECONDS", 0), \
         patch("app.ai_video_engine.session.post", return_value=submit), \
         patch(
             "app.ai_video_engine.session.get", side_effect=[status, result]
         ), \
         patch(
             "app.ai_video_engine.safe_http_download", side_effect=fake_dl
         ) as mock_dl:
        out = ai_video_engine.generate_kling_video_clip(
            "prompt", str(out_file), "key"
        )

    assert out == str(out_file)
    assert out_file.read_bytes() == b"videodata"
    assert mock_dl.call_args.args[0] == "https://storage.fal.run/v.mp4"
    assert mock_dl.call_args.kwargs["dest"] == out_file
    assert 0 < mock_dl.call_args.kwargs["max_bytes"] <= _EIGHTY_MB


# --- split_screen: tatmin edici alt klip ------------------------------------


def test_split_screen_clip_download_is_guarded(tmp_path):
    from app import split_screen

    search_resp = MagicMock(status_code=200)
    search_resp.json.return_value = {
        "videos": [
            {
                "video_files": [
                    {"quality": "hd", "link": "https://videos.pexels.com/v.mp4"}
                ]
            }
        ]
    }
    out_file = tmp_path / "loop.mp4"
    with patch("app.split_screen.session.get", return_value=search_resp), \
         patch("app.split_screen.safe_http_download") as mock_dl:
        out = split_screen.fetch_satisfying_clip(out_file, api_key="key")

    assert out == out_file
    mock_dl.assert_called_once()
    assert mock_dl.call_args.args[0] == "https://videos.pexels.com/v.mp4"
    assert mock_dl.call_args.kwargs["dest"] == out_file
    assert 0 < mock_dl.call_args.kwargs["max_bytes"] <= _EIGHTY_MB
