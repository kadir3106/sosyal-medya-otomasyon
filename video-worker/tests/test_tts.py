import pytest
from unittest.mock import patch

from app.tts import synthesize_speech


@pytest.fixture(autouse=True)
def _isolate_edge_tts():
    with patch("app.tts.config.ELEVENLABS_API_KEY", None):
        yield


class _FakeCommunicate:
    def __init__(self, text, voice, **kwargs):
        self.text = text
        self.voice = voice
        self.kwargs = kwargs

    async def stream(self):
        yield {"type": "audio", "data": b"AUDIOBYTES1"}
        yield {"type": "WordBoundary", "offset": 0, "duration": 5000000, "text": "Hello"}
        yield {"type": "audio", "data": b"AUDIOBYTES2"}
        yield {"type": "WordBoundary", "offset": 5000000, "duration": 4000000, "text": "world"}


@patch("app.tts.edge_tts.Communicate", _FakeCommunicate)
async def test_synthesize_speech_writes_audio_and_returns_word_boundaries(tmp_path):
    output_path = tmp_path / "speech.mp3"

    boundaries = await synthesize_speech("Hello world", str(output_path))

    assert output_path.read_bytes() == b"AUDIOBYTES1AUDIOBYTES2"
    assert boundaries == [
        {"offset": 0, "duration": 5000000, "text": "Hello"},
        {"offset": 5000000, "duration": 4000000, "text": "world"},
    ]


@patch("app.tts.edge_tts.Communicate", _FakeCommunicate)
async def test_synthesize_speech_uses_requested_voice(tmp_path):
    output_path = tmp_path / "speech.mp3"
    captured = {}

    class _CapturingCommunicate(_FakeCommunicate):
        def __init__(self, text, voice, **kwargs):
            super().__init__(text, voice, **kwargs)
            captured["voice"] = voice

    with patch("app.tts.edge_tts.Communicate", _CapturingCommunicate):
        await synthesize_speech("Hi", str(output_path), voice="en-GB-RyanNeural")

    assert captured["voice"] == "en-GB-RyanNeural"


@patch("app.tts.edge_tts.Communicate", _FakeCommunicate)
async def test_synthesize_speech_requests_word_boundaries(tmp_path):
    output_path = tmp_path / "speech.mp3"
    captured = {}

    class _CapturingCommunicate(_FakeCommunicate):
        def __init__(self, text, voice, **kwargs):
            super().__init__(text, voice, **kwargs)
            captured["kwargs"] = kwargs

    with patch("app.tts.edge_tts.Communicate", _CapturingCommunicate):
        await synthesize_speech("Hi", str(output_path))

    # edge-tts >= 7 varsayılanı SentenceBoundary — altyazılar için bu şart
    assert captured["kwargs"] == {"boundary": "WordBoundary"}


@patch("app.tts.edge_tts.Communicate", _FakeCommunicate)
async def test_synthesize_speech_passes_rate_when_specified(tmp_path):
    output_path = tmp_path / "speech.mp3"
    captured = {}

    class _CapturingCommunicate(_FakeCommunicate):
        def __init__(self, text, voice, **kwargs):
            super().__init__(text, voice, **kwargs)
            captured["kwargs"] = kwargs

    with patch("app.tts.edge_tts.Communicate", _CapturingCommunicate):
        await synthesize_speech("Hi", str(output_path), rate="+15%")

    assert captured["kwargs"] == {"boundary": "WordBoundary", "rate": "+15%"}



class _NoBoundaryCommunicate:
    def __init__(self, text, voice, **kwargs):
        pass

    async def stream(self):
        yield {"type": "audio", "data": b"AUDIO"}
        # SentenceBoundary varsayılan davranışını simüle et
        yield {"type": "SentenceBoundary", "offset": 0, "duration": 100, "text": "x"}


@patch("app.tts.edge_tts.Communicate", _NoBoundaryCommunicate)
async def test_synthesize_speech_raises_when_no_word_boundaries(tmp_path):
    output_path = tmp_path / "speech.mp3"

    with pytest.raises(RuntimeError, match="WordBoundary"):
        await synthesize_speech("Hello", str(output_path))


async def test_synthesize_speech_uses_elevenlabs_when_configured(tmp_path):
    output_path = tmp_path / "speech.mp3"
    fake_words = [{"offset": 0, "duration": 5000000, "text": "Hello"}]
    meta: dict = {}

    with patch("app.tts.config.ELEVENLABS_API_KEY", "fake-key"), \
         patch("app.tts._synthesize_elevenlabs", return_value=fake_words) as mock_eleven:
        res = await synthesize_speech("Hello", str(output_path), meta_out=meta)
        assert res == fake_words
        mock_eleven.assert_called_once()
    assert meta["provider"] == "elevenlabs"


@patch("app.tts.edge_tts.Communicate", _FakeCommunicate)
async def test_synthesize_speech_meta_out_reports_edge_when_no_key(tmp_path):
    output_path = tmp_path / "speech.mp3"
    meta: dict = {}
    with patch("app.tts.config.ELEVENLABS_API_KEY", ""):
        await synthesize_speech("Hello world", str(output_path), meta_out=meta)
    assert meta["provider"] == "edge"
    assert meta["edge_reason"] == "missing_key"


# --- Kokoro (opt-in yerel TTS) ---------------------------------------------


def test_rate_to_speed_converts_edge_rate():
    from app.tts import _rate_to_speed

    assert _rate_to_speed("+12%") == 1.12
    assert _rate_to_speed("-5%") == 0.95
    assert _rate_to_speed(None) == 1.0
    assert _rate_to_speed("") == 1.0
    assert _rate_to_speed("hizli") == 1.0
    # Kokoro kabul aralığı dışına taşmaz.
    assert _rate_to_speed("+120%") == 1.5
    assert _rate_to_speed("-90%") == 0.5


def test_estimate_word_boundaries_covers_all_words():
    from app.tts import _estimate_word_boundaries

    boundaries = _estimate_word_boundaries("one two three", 3.0)

    assert [b["text"] for b in boundaries] == ["one", "two", "three"]
    assert boundaries[0]["offset"] == 0
    # Başlangıçlar artan, toplam süre ~3 sn (10M tick/sn).
    offsets = [b["offset"] for b in boundaries]
    assert offsets == sorted(offsets)
    total = sum(b["duration"] for b in boundaries)
    assert 25_000_000 <= total <= 35_000_000
    assert _estimate_word_boundaries("", 3.0) == []


def test_kokoro_missing_dependency_returns_none(tmp_path):
    import sys

    from app.tts import _synthesize_kokoro

    saved = sys.modules.get("kokoro")
    sys.modules["kokoro"] = None  # `import kokoro` -> ImportError
    try:
        assert _synthesize_kokoro("Hello", str(tmp_path / "a.mp3")) is None
    finally:
        if saved is None:
            sys.modules.pop("kokoro", None)
        else:
            sys.modules["kokoro"] = saved


@patch("app.tts.edge_tts.Communicate", _FakeCommunicate)
async def test_kokoro_preference_falls_back_to_edge_when_unavailable(tmp_path):
    output_path = tmp_path / "speech.mp3"
    meta: dict = {}
    with patch("app.tts.config.TTS_PROVIDER", "kokoro"), \
         patch("app.tts._synthesize_kokoro", return_value=None):
        await synthesize_speech(
            "Hello world", str(output_path), meta_out=meta, rate="+12%"
        )
    assert meta["provider"] == "edge"


async def test_kokoro_preference_returns_kokoro_result_when_available(tmp_path):
    output_path = tmp_path / "speech.mp3"
    meta: dict = {}
    fake_words = [{"offset": 0, "duration": 5000000, "text": "Hello"}]
    with patch("app.tts.config.TTS_PROVIDER", "kokoro"), \
         patch("app.tts._synthesize_kokoro", return_value=fake_words) as mock_kokoro:
        res = await synthesize_speech(
            "Hello", str(output_path), meta_out=meta, rate="+12%"
        )
    assert res == fake_words
    assert meta["provider"] == "kokoro"
    assert mock_kokoro.call_args.kwargs["speed"] == 1.12


def test_normalize_for_tts_expands_years_monarchs_and_currency():
    from app.tts import normalize_for_tts

    spoken = normalize_for_tts("In 1720, Louis XIV owed $47B and shares rose 500% to 10,000 livres.")
    assert "seventeen twenty" in spoken
    assert "Louis the fourteenth" in spoken
    assert "47 billion dollars" in spoken
    assert "500 percent" in spoken
    assert "10000 livres" in spoken


def test_synthesize_documentary_segments_produces_drift_free_timeline(tmp_path):
    import numpy as np
    from app.tts import synthesize_documentary_segments

    def fake_synth(sentence: str):
        # Deterministic 0.5s audio per sentence at 24 kHz
        t = np.linspace(0, 0.5, 12000, endpoint=False, dtype=np.float32)
        return (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), 24000

    res = synthesize_documentary_segments(
        [
            {"id": "s0", "narration": "In 1720 Paris went mad. Paper conquered gold.", "pause_after": 0.5},
            {"id": "s1", "narration": "Then the bubble burst.", "pause_after": 0.4},
        ],
        tmp_path / "doc.wav",
        synth_fn=fake_synth,
    )
    assert (tmp_path / "doc.wav").is_file()
    assert len(res["scenes"]) == 2
    assert res["scenes"][0]["endSeconds"] == res["scenes"][1]["startSeconds"]
    # Original display tokens ("1720") preserved in word timestamps
    assert res["words"][1]["word"] == "1720"
    assert res["total_duration_sec"] > 2.0
