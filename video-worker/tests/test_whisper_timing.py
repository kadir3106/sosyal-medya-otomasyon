"""faster-whisper altyazı zamanlaması — opt-in sağlayıcı, fail-open.

Gerçek model/indirme YOK: `faster_whisper` modülü sahte ile değiştirilir.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import whisper_timing


@pytest.fixture(autouse=True)
def _clear_model_cache():
    whisper_timing._MODEL_CACHE.clear()
    yield
    whisper_timing._MODEL_CACHE.clear()


def _fake_faster_whisper(monkeypatch, *, words=None, error=None):
    """faster_whisper.WhisperModel'i taklit eden sahte modül kurar."""
    words = words if words is not None else []
    calls = {"init": 0, "transcribe": 0}

    class _FakeModel:
        def __init__(self, model_size, **kwargs):
            calls["init"] += 1
            self.model_size = model_size

        def transcribe(self, path, **kwargs):
            calls["transcribe"] += 1
            if error is not None:
                raise error
            segments = [
                SimpleNamespace(
                    words=[
                        SimpleNamespace(word=w, start=s, end=e) for w, s, e in words
                    ]
                )
            ]
            return segments, SimpleNamespace(language="en")

    module = types.ModuleType("faster_whisper")
    module.WhisperModel = _FakeModel
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    return calls


def _audio(tmp_path: Path) -> Path:
    path = tmp_path / "speech.mp3"
    path.write_bytes(b"RIFF")
    return path


def test_transcribe_returns_edge_compatible_ticks(tmp_path, monkeypatch):
    calls = _fake_faster_whisper(
        monkeypatch,
        words=[("Hello", 0.0, 0.5), ("world", 0.6, 1.2)],
    )

    result = whisper_timing.transcribe_word_timings(
        _audio(tmp_path), language="en", model_size="tiny"
    )

    assert result == [
        {"offset": 0, "duration": 5_000_000, "text": "Hello"},
        {"offset": 6_000_000, "duration": 6_000_000, "text": "world"},
    ]
    assert calls["init"] == 1


def test_model_is_cached_across_calls(tmp_path, monkeypatch):
    calls = _fake_faster_whisper(monkeypatch, words=[("Hi", 0.0, 0.2)])
    audio = _audio(tmp_path)

    whisper_timing.transcribe_word_timings(audio, model_size="tiny")
    whisper_timing.transcribe_word_timings(audio, model_size="tiny")

    assert calls["init"] == 1
    assert calls["transcribe"] == 2


def test_missing_dependency_returns_none(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)

    assert whisper_timing.transcribe_word_timings(_audio(tmp_path)) is None


def test_transcriber_error_fails_open(tmp_path, monkeypatch):
    _fake_faster_whisper(monkeypatch, error=RuntimeError("model bozuk"))

    assert whisper_timing.transcribe_word_timings(_audio(tmp_path)) is None


def test_empty_transcription_returns_none(tmp_path, monkeypatch):
    _fake_faster_whisper(monkeypatch, words=[])

    assert whisper_timing.transcribe_word_timings(_audio(tmp_path)) is None


def test_missing_audio_file_returns_none(tmp_path):
    assert (
        whisper_timing.transcribe_word_timings(tmp_path / "yok.mp3") is None
    )


def test_whitespace_words_are_skipped(tmp_path, monkeypatch):
    _fake_faster_whisper(monkeypatch, words=[("  ", 0.0, 0.1), ("ok", 0.2, 0.4)])

    result = whisper_timing.transcribe_word_timings(_audio(tmp_path))

    assert [w["text"] for w in result] == ["ok"]
