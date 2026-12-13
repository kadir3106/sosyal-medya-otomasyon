"""GET /studio — Director's Command Center sayfası.

Sayfa tek bir HTML dosyası (app/static/studio.html) ve mevcut API sözleşmesine
dokunmamalı: bu dosya hem sayfanın servis edildiğini hem de çekirdek uçların
(/health, /pending, /media) davranışının değişmediğini ölçer.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.config import config

client = TestClient(app)

# Sayfanın çalışması için bağlanması gereken uçlar + kütüphane işaretçileri.
# Bir uç adı değişirse (veya CDN bağımlılıkları çıkar) bu test kırmızı olmalı.
_MARKERS = (
    "Director's Command Center",
    'x-data="studio"',
    "cdn.tailwindcss.com",
    "alpinejs",
    "lucide",
    "/health/tokens",
    "/pending",
    "/publish",
    "/cleanup/",
    "/discover-ideas",
    "/analytics/weekly",
    "/generate",
)


def test_studio_serves_html_page():
    resp = client.get("/studio")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    body = resp.text
    for marker in _MARKERS:
        assert marker in body, f"studio.html'te eksik isaretci: {marker}"


def test_studio_page_has_no_leftover_placeholders():
    body = client.get("/studio").text
    assert "TODO" not in body
    assert "lorem ipsum" not in body.lower()
    assert "FIXME" not in body


def test_studio_route_leaves_core_api_contract_intact(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA_DIR", str(tmp_path))

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    pending = client.get("/pending")
    assert pending.status_code == 404

    media = client.get("/media/yok.mp4")
    assert media.status_code == 404


def test_health_reports_visual_gate_state(monkeypatch):
    """Kapı durumu additive alan olarak görünür: neden etkisiz olduğu anlaşılsın."""
    monkeypatch.delenv("VISUAL_VERIFIER_ENABLED", raising=False)
    disabled = client.get("/health").json()
    assert disabled["visual_gate"] == {"enabled": False}

    monkeypatch.setenv("VISUAL_VERIFIER_ENABLED", "true")
    enabled = client.get("/health").json()
    assert enabled["visual_gate"]["enabled"] is True
    assert isinstance(enabled["visual_gate"]["vlm_available"], bool)


def test_health_reports_effective_runtime_settings():
    """/studio Sistem görünümü bu alanları gösterir; sır içermez."""
    runtime = client.get("/health").json()["runtime"]

    assert runtime["visual_engine"]
    assert runtime["tts_provider"] in {"auto", "kokoro"}
    assert runtime["subtitle_provider"] in {"tts", "whisper"}
    assert runtime["voice_rate"].endswith("%")
    assert "key" not in " ".join(runtime).lower()


def test_studio_html_pins_cdn_versions():
    body = client.get("/studio").text
    # Sürümsüz CDN = sessiz kırılma/supply-chain riski; pinli olmalı.
    assert "cdn.tailwindcss.com/3.4.17" in body
    assert "alpinejs@3.14.1" in body
    assert "lucide@0.462.0" in body
    # Arayüz güvenliği: Alpine x-html/innerHTML kullanılmaz (XSS yüzeyi).
    assert "x-html" not in body
    assert "innerHTML" not in body
