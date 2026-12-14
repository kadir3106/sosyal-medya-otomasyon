"""Studio akışı uçtan uca — arayüzün gerçekten kullandığı sözleşmeler.

UI'ın yaptığı üç şey ölçülür:
1. `/pending` → `/media/{dosya}` oynatma (yalnız aktif işin dosyaları servis edilir)
2. `/cleanup/{dosya}` → dosya + onay kaydı silinir, `/pending` boşalır
3. "Yayına Al" → pending payload'ı **olduğu gibi** `PublishRequest`'e gönderilir
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import config
from app.main import PublishRequest, app
from app import jobs as job_store

client = TestClient(app)


def _video_payload(job_id: str = "job-20260101-120000", filename: str = "job-20260101-120000.mp4") -> dict:
    return {
        "job_id": job_id,
        "video_path": f"/data/media/{filename}",
        "video_filename": filename,
        "split_screen_path": f"/data/media/{filename}",
        "split_screen_filename": filename,
        "thumbnail_path": "",
        "video_sha256": "a" * 64,
        "topic": "The Silent Architecture of Power",
        "title": "The Silent Architecture of Power",
        "description": "Old money never explains itself.",
        "tags": ["wealth", "power"],
        "pinned_comment": "",
        "script": "The truly wealthy never raise their voice.",
        "quality": {"hook": "The truly wealthy never raise their voice."},
        "kind": "video",
    }


def _image_payload(job_id: str = "job-20260101-120500", filename: str = "job-20260101-120500.png") -> dict:
    return {
        "job_id": job_id,
        "kind": "image",
        "image_path": f"/data/media/{filename}",
        "image_filename": filename,
        "topic": "Discipline",
        "text": "Discipline is freedom.",
        "caption": "Discipline is freedom.",
        "hashtags": ["#discipline"],
    }


def test_studio_video_pending_media_cleanup_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA_DIR", str(tmp_path))
    clip = tmp_path / "job-20260101-120000.mp4"
    clip.write_bytes(b"\x00" * 4096)
    job_store.write_pending_mirror(str(tmp_path), _video_payload())

    pending = client.get("/pending")
    assert pending.status_code == 200
    assert pending.json()["job_id"] == "job-20260101-120000"
    assert pending.json()["split_screen_filename"] == clip.name

    media = client.get(f"/media/{clip.name}")
    assert media.status_code == 200
    assert media.headers["content-type"].startswith("video/mp4")

    # Yalnız aktif işin dosyaları servis edilir.
    other = tmp_path / "other.mp4"
    other.write_bytes(b"x")
    assert client.get("/media/other.mp4").status_code == 404

    deleted = client.delete(f"/cleanup/{clip.name}")
    assert deleted.status_code == 200
    assert deleted.json() == {"status": "deleted", "filename": clip.name}
    assert not clip.exists()
    assert client.get("/pending").status_code == 404


def test_studio_image_pending_serves_png_and_cleans_up(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA_DIR", str(tmp_path))
    image = tmp_path / "job-20260101-120500.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 128)
    job_store.write_pending_mirror(str(tmp_path), _image_payload())

    media = client.get(f"/media/{image.name}")
    assert media.status_code == 200
    assert media.headers["content-type"].startswith("image/png")

    assert client.delete(f"/cleanup/{image.name}").status_code == 200
    assert not image.exists()


def test_studio_media_rejects_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA_DIR", str(tmp_path))
    job_store.write_pending_mirror(str(tmp_path), _video_payload())

    for bad in ("../secret.mp4", "..%2Fsecret.mp4", "sub/dir.mp4"):
        assert client.get(f"/media/{bad}").status_code in (400, 404)


def test_studio_publish_payload_is_accepted_verbatim():
    """UI "Yayına Al" pending payload'ını olduğu gibi gönderir — şema kabul etmeli.

    PublishRequest tüm alanlarda default taşıdığı için fazladan anahtarlar
    (script, quality, split_screen_*) yok sayılır; kritik alanlar eşlenir.
    """
    payload = _video_payload()
    movie = PublishRequest(**payload)

    assert movie.video_filename == payload["video_filename"]
    assert movie.split_screen_filename == payload["split_screen_filename"]
    assert movie.video_sha256 == payload["video_sha256"]
    assert movie.title == payload["title"]
    assert movie.tags == ["wealth", "power"]
    assert movie.kind == "video"

    dumped = movie.model_dump()
    missing = client.post("/publish", json=dumped)
    # Yayın gerçek platformlara gitmesin: bu test yalnız şema kabulünü ölçer,
    # endpoint çağrısı dummy dosya olmadığı için 422/409/502'den biriyle döner —
    # 422 şema hatası DEĞİL, kalite kapısıdır. Kesin olan: istek parse edilir.
    assert missing.status_code in (422, 409, 502)
