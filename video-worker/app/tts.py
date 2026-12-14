import base64
import re
import sys
import edge_tts
from pathlib import Path

from app.config import config
from app.http_client import session

DEFAULT_VOICE = "en-US-GuyNeural"
DEFAULT_ELEVEN_VOICE = "JBFqnCBsd6RMkjVDRZzb"  # George / Deep Storyteller

# Kokoro dil kodları (desteklenenler). Türkçe YOK — tr istenirse kanal atlanır
# ve ElevenLabs/edge zincirine düşülür.
_KOKORO_LANG_CODES = {
    "en": "a",       # American English
    "en-us": "a",
    "en-gb": "b",    # British English
    "es": "e",
    "fr": "f",
    "hi": "h",
    "it": "i",
    "ja": "j",
    "pt": "p",
    "zh": "z",
}
_KOKORO_ONNX_LANGS = {
    "en": "en-us",
    "en-us": "en-us",
    "en-gb": "en-gb",
    "es": "es",
    "fr": "fr-fr",
    "it": "it",
    "ja": "ja",
    "pt": "pt-br",
    "zh": "cmn",
}
_KOKORO_SAMPLE_RATE = 24000
_KOKORO_MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/kokoro-v1.0.int8.onnx"
)
_KOKORO_VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/voices-v1.0.bin"
)
_KOKORO_ONNX_CACHE: dict[str, object] = {}

_ROMAN_ORDINALS = {
    "I": "the first",
    "II": "the second",
    "III": "the third",
    "IV": "the fourth",
    "V": "the fifth",
    "VI": "the sixth",
    "VII": "the seventh",
    "VIII": "the eighth",
    "IX": "the ninth",
    "X": "the tenth",
    "XI": "the eleventh",
    "XII": "the twelfth",
    "XIII": "the thirteenth",
    "XIV": "the fourteenth",
    "XV": "the fifteenth",
    "XVI": "the sixteenth",
}
_ONES = (
    "", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
)
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def _two_digit_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return f"{_TENS[t]}-{_ONES[o]}" if o else _TENS[t]


def normalize_for_tts(text: str) -> str:
    """Belgesel anlatımı için tarih, Roma rakamı, para ve yüzde ifadelerini açar.

    Görüntülenen altyazı/kart metni değişmez; yalnız TTS motoruna giden metin
    temizlenir (ör. 'Louis XIV in 1720' -> 'Louis the fourteenth in seventeen twenty').
    """
    if not text:
        return ""
    out = text

    # Monarchs: Louis XIV -> Louis the fourteenth
    def _sub_monarch(m: re.Match) -> str:
        name, roman = m.group(1), m.group(2)
        spoken = _ROMAN_ORDINALS.get(roman)
        return f"{name} {spoken}" if spoken else m.group(0)

    out = re.sub(
        r"\b(Louis|Charles|Henry|King|Philip|George|James|Pope|William)\s+(XVI|XV|XIV|XIII|XII|XI|IX|VIII|VII|VI|IV|III|II|V|X|I)\b",
        _sub_monarch,
        out,
    )

    # Currency shorthand: $47B / £1.5M
    mag_map = {"K": "thousand", "M": "million", "B": "billion", "T": "trillion"}
    sym_map = {"$": "dollars", "£": "pounds", "€": "euros"}

    def _sub_currency_mag(m: re.Match) -> str:
        sym, num, mag = m.group(1), m.group(2).replace(",", ""), m.group(3).upper()
        unit = sym_map.get(sym, "")
        word_mag = mag_map.get(mag, "")
        return f"{num} {word_mag} {unit}".strip()

    out = re.sub(r"([$£€])\s*(\d[\d,.]*)\s*([KMBTkmbt])\b", _sub_currency_mag, out)
    out = re.sub(
        r"([$£€])\s*(\d[\d,]*)",
        lambda m: f"{m.group(2).replace(',', '')} {sym_map.get(m.group(1), '')}",
        out,
    )
    # Strip commas inside numbers: 10,000 -> 10000
    out = re.sub(r"(?<=\d),(?=\d{3}\b)", "", out)
    # Percentages: 500% -> 500 percent
    out = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", out)

    # Historical years 1500-1999 (when not preceded/followed by currency/units)
    def _sub_year(m: re.Match) -> str:
        y = int(m.group(1))
        hi, lo = divmod(y, 100)
        hi_w = _two_digit_words(hi)
        if lo == 0:
            return f"{hi_w} hundred"
        if lo < 10:
            return f"{hi_w} oh {_ONES[lo]}"
        return f"{hi_w} {_two_digit_words(lo)}"

    out = re.sub(r"\b(1[5-9]\d{2})\b(?!\s*(?:livres|shares|percent|dollars|pounds))", _sub_year, out)
    return " ".join(out.split())

_DEFAULT_VOICE_SETTINGS = {
    "stability": 0.55,
    "similarity_boost": 0.80,
    "style": 0.25,
    "use_speaker_boost": True,
}


def _rate_to_speed(rate: str | None) -> float:
    """edge-tts tarzı '+12%' / '-5%' → kokoro `speed` (1.12 / 0.95).

    Geçersiz/eksik değer 1.0. Kokoro'nun kabul aralığı ~0.5–1.5; dışına
    taşarsa kırpılır (motor çöker yerine konuşma hızı sınırlanır).
    """
    if not rate:
        return 1.0
    match = re.match(r"^([+-]?\d+(?:\.\d+)?)\s*%$", rate.strip())
    if not match:
        return 1.0
    try:
        speed = 1.0 + float(match.group(1)) / 100.0
    except ValueError:
        return 1.0
    return min(1.5, max(0.5, speed))


def _kokoro_lang_code(video_lang: str) -> str | None:
    return _KOKORO_LANG_CODES.get((video_lang or "").strip().lower())


def _estimate_word_boundaries(text: str, duration_s: float) -> list[dict]:
    """Kokoro kelime zamanı vermez — karakter uzunluğuna göre orantılı tahmin.

    Altyazı senkronu için yeterli (kelime başına ±~150 ms); boş metinde []
    döner. edge-tts/ElevenLabs'ın gerçek zamanlamaları tercih edilir; bu yol
    yalnızca yerel motorda kullanılır.
    """
    words = [w for w in (text or "").split() if w]
    if not words or duration_s <= 0:
        return []
    total_chars = sum(len(w) for w in words) or 1
    boundaries: list[dict] = []
    t = 0.0
    for word in words:
        d = max(0.06, duration_s * len(word) / total_chars)
        boundaries.append(
            {
                "offset": int(t * 10_000_000),
                "duration": int(d * 10_000_000),
                "text": word,
            }
        )
        t += d
    return boundaries


def _resolve_kokoro_onnx_engine():
    """Kokoro-ONNX model ve ses dosyalarını bulur (yoksa güvenli indirir) ve önbellekler."""
    cached = _KOKORO_ONNX_CACHE.get("engine")
    if cached is not None:
        return cached

    from kokoro_onnx import Kokoro
    from app.safe_download import safe_http_download

    candidates = [
        Path(getattr(config, "MEDIA_DIR", "video-output")) / "models" / "kokoro",
        Path(__file__).resolve().parent.parent.parent / "video-output" / "models" / "kokoro",
    ]
    model_dir = next((c for c in candidates if (c / "voices-v1.0.bin").is_file()), candidates[0])
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "kokoro-v1.0.int8.onnx"
    voices_path = model_dir / "voices-v1.0.bin"

    if not model_path.is_file() or model_path.stat().st_size < 1_000_000:
        safe_http_download(_KOKORO_MODEL_URL, dest=model_path, max_bytes=160 * 1024 * 1024, timeout=120)
    if not voices_path.is_file() or voices_path.stat().st_size < 100_000:
        safe_http_download(_KOKORO_VOICES_URL, dest=voices_path, max_bytes=60 * 1024 * 1024, timeout=120)

    engine = Kokoro(str(model_path), str(voices_path))
    _KOKORO_ONNX_CACHE["engine"] = engine
    return engine


def _synthesize_kokoro_onnx_audio(
    text: str,
    *,
    voice: str,
    speed: float,
    video_lang: str,
):
    """Kokoro-ONNX ile (samples_1d, sample_rate) üretir."""
    import numpy as np

    onnx_lang = _KOKORO_ONNX_LANGS.get((video_lang or "").strip().lower())
    if not onnx_lang:
        return None, _KOKORO_SAMPLE_RATE
    if onnx_lang.startswith("en") and voice.startswith("b"):
        onnx_lang = "en-gb"

    engine = _resolve_kokoro_onnx_engine()
    spoken = normalize_for_tts(text) if onnx_lang.startswith("en") else text
    samples, sr = engine.create(
        spoken,
        voice=voice,
        speed=speed,
        lang=onnx_lang,
        trim=True,
        sentence_pause=0.32,
        clause_pause=0.12,
    )
    arr = np.asarray(samples, dtype=np.float32).reshape(-1)
    return arr, int(sr)


def _synthesize_kokoro(
    text: str,
    output_path: str,
    *,
    voice: str | None = None,
    speed: float = 1.0,
) -> list[dict] | None:
    """Kokoro-82M ile yerel seslendirme (kokoro-onnx öncelikli, PyTorch kokoro yedekli).

    Kurulu değilse None döner ve çağıran mevcut ElevenLabs/edge zincirine
    düşer. Ses WAV olarak yazılır; dosya adı .mp3 olsa da ffmpeg içerikten
    format algıladığı için render hattı sorunsuz okur.
    """
    # Explicit unit-test sentinel: `sys.modules["kokoro"] = None`
    if "kokoro" in sys.modules and sys.modules["kokoro"] is None:
        return None

    video_lang = getattr(config, "VIDEO_LANG", "en")
    lang_code = _kokoro_lang_code(video_lang)
    if not lang_code:
        print(
            f"[tts] Kokoro VIDEO_LANG={video_lang} desteklemiyor — "
            "edge-tts zincirine düşülüyor.",
            flush=True,
        )
        return None

    chosen_voice = voice or getattr(config, "KOKORO_VOICE", "am_michael")

    # 1) Hızlı ONNX Runtime yolu (Python 3.13 + CPU/GPU uyumlu)
    try:
        import soundfile as sf

        audio, sample_rate = _synthesize_kokoro_onnx_audio(
            text, voice=chosen_voice, speed=speed, video_lang=video_lang
        )
        if audio is not None and len(audio) > 0:
            sf.write(str(output_path), audio, sample_rate, format="WAV")
            duration_s = len(audio) / float(sample_rate)
            boundaries = _estimate_word_boundaries(text, duration_s)
            if boundaries:
                print(
                    f"[tts] Kokoro-ONNX seslendirmesi üretildi ({len(boundaries)} kelime, "
                    f"{duration_s:.1f} sn, ses={chosen_voice}).",
                    flush=True,
                )
                return boundaries
    except ImportError:
        pass
    except Exception as exc:
        print(f"[tts] Kokoro-ONNX uyarısı ({exc}) — alternatif deneniyor.", flush=True)

    # 2) PyTorch `kokoro` paketi yedeği
    try:
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline
    except ImportError as exc:
        print(
            f"[tts] Kokoro kurulu değil ({exc}) — ElevenLabs/edge-tts zincirine düşülüyor. "
            "Kurmak için: pip install -r requirements-tts.txt.",
            flush=True,
        )
        return None

    try:
        pipeline = KPipeline(lang_code=lang_code)
        chunks = [
            audio
            for _, _, audio in pipeline(
                text,
                voice=chosen_voice,
                speed=speed,
            )
        ]
        if not chunks:
            return None
        arrays = [
            c.detach().cpu().numpy() if hasattr(c, "detach") else np.asarray(c)
            for c in chunks
        ]
        audio = np.concatenate(arrays) if len(arrays) > 1 else arrays[0]
        audio = np.asarray(audio).reshape(-1)
        sf.write(str(output_path), audio, _KOKORO_SAMPLE_RATE, format="WAV")
    except Exception as exc:
        print(f"[tts] Kokoro üretim hatası ({exc}) — edge-tts zincirine düşülüyor.", flush=True)
        return None

    duration_s = len(audio) / _KOKORO_SAMPLE_RATE
    boundaries = _estimate_word_boundaries(text, duration_s)
    if boundaries:
        print(
            f"[tts] Kokoro seslendirmesi üretildi ({len(boundaries)} kelime, "
            f"tahmini senkron).",
            flush=True,
        )
    return boundaries or None


def synthesize_documentary_segments(
    segments: list[dict],
    output_path: str | Path,
    *,
    voice: str = "bm_george",
    speed: float = 0.98,
    synth_fn=None,
) -> dict:
    """Belgesel sahnelerini cümle cümle seslendirir; sıfır kaymalı zaman çizelgesi üretir.

    Her segment `{"id": str, "narration": str, "pause_after": float (opsiyonel)}`
    taşır. Çıktı: birleşik WAV dosyası + sahne başı tam (start_sec, end_sec,
    duration_sec) + orijinal ekran kelimelerine hizalı `words` listesi.
    """
    import numpy as np
    import soundfile as sf

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    sr = _KOKORO_SAMPLE_RATE
    produce = synth_fn or (
        lambda txt: _synthesize_kokoro_onnx_audio(
            txt, voice=voice, speed=speed, video_lang="en-gb" if voice.startswith("b") else "en-us"
        )
    )

    master_chunks: list[np.ndarray] = []
    timed_scenes: list[dict] = []
    all_words: list[dict] = []
    cursor_samples = 0

    # Hafif 120 ms giriş nefesi (0. saniyede sert kesilme olmasın)
    lead_in = int(0.12 * sr)
    master_chunks.append(np.zeros(lead_in, dtype=np.float32))
    cursor_samples += lead_in

    for idx, seg in enumerate(segments):
        narration = " ".join(str(seg.get("narration") or "").split())
        pause_after = float(seg.get("pause_after", 0.55))
        scene_start_samples = cursor_samples

        sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+", narration)
            if s.strip()
        ] or ([narration] if narration else [])

        for s_i, sentence in enumerate(sentences):
            sent_audio, got_sr = produce(sentence)
            if got_sr and got_sr != sr:
                sr = int(got_sr)
            if sent_audio is None or len(sent_audio) == 0:
                raise RuntimeError(f"Empty audio synthesized for sentence: {sentence[:60]}")
            sent_arr = np.asarray(sent_audio, dtype=np.float32).reshape(-1)
            sent_start_sec = cursor_samples / float(sr)
            sent_dur_sec = len(sent_arr) / float(sr)

            # Map original display words proportionally within THIS exact sentence window
            disp_words = [w for w in sentence.split() if w]
            weight_total = sum(max(2, len(w)) for w in disp_words) or 1
            w_cursor = sent_start_sec
            for w in disp_words:
                w_dur = sent_dur_sec * (max(2, len(w)) / weight_total)
                all_words.append(
                    {
                        "word": w,
                        "start": round(w_cursor, 3),
                        "end": round(w_cursor + w_dur, 3),
                        "sceneIndex": idx,
                    }
                )
                w_cursor += w_dur

            master_chunks.append(sent_arr)
            cursor_samples += len(sent_arr)

            if s_i < len(sentences) - 1:
                gap = np.zeros(int(0.32 * sr), dtype=np.float32)
                master_chunks.append(gap)
                cursor_samples += len(gap)

        tail = np.zeros(int(max(0.15, pause_after) * sr), dtype=np.float32)
        master_chunks.append(tail)
        cursor_samples += len(tail)

        start_sec = scene_start_samples / float(sr)
        end_sec = cursor_samples / float(sr)
        timed_scenes.append(
            {
                **seg,
                "index": idx,
                "startSeconds": round(start_sec, 3),
                "endSeconds": round(end_sec, 3),
                "durationSeconds": round(end_sec - start_sec, 3),
            }
        )

    full_audio = np.concatenate(master_chunks) if master_chunks else np.zeros(sr, dtype=np.float32)
    peak = float(np.max(np.abs(full_audio))) if len(full_audio) else 0.0
    if peak > 0.01:
        full_audio = (full_audio / peak) * 0.92
    sf.write(str(out_file), full_audio, sr, format="WAV")

    return {
        "audio_path": str(out_file),
        "sample_rate": sr,
        "total_duration_sec": round(len(full_audio) / float(sr), 3),
        "voice": voice,
        "scenes": timed_scenes,
        "words": all_words,
    }


def _merge_eleven_settings(voice_settings: dict | None) -> dict:
    """Supported ElevenLabs voice_settings only — never invent keys like speed."""
    out = dict(_DEFAULT_VOICE_SETTINGS)
    if voice_settings:
        for key in ("stability", "similarity_boost", "style", "use_speaker_boost"):
            if key in voice_settings and voice_settings[key] is not None:
                out[key] = voice_settings[key]
    # Optional env overrides (Phase 3)
    try:
        if getattr(config, "ELEVENLABS_STABILITY", ""):
            out["stability"] = float(config.ELEVENLABS_STABILITY)
        if getattr(config, "ELEVENLABS_SIMILARITY", ""):
            out["similarity_boost"] = float(config.ELEVENLABS_SIMILARITY)
        if getattr(config, "ELEVENLABS_STYLE", ""):
            out["style"] = float(config.ELEVENLABS_STYLE)
    except (TypeError, ValueError):
        pass
    return out


def _synthesize_elevenlabs(
    text: str,
    output_path: str,
    api_key: str,
    voice_id: str | None = None,
    voice_settings: dict | None = None,
) -> list[dict] | None:
    """ElevenLabs with-timestamps API ile stüdyo seslendirmesi ve kelime hizalaması alır."""
    voice = voice_id or config.ELEVENLABS_VOICE_ID or DEFAULT_ELEVEN_VOICE
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": _merge_eleven_settings(voice_settings),
    }

    try:
        resp = session.post(url, headers=headers, json=payload, timeout=45)
        if resp.status_code != 200:
            print(f"[tts] ElevenLabs API yanıtı ({resp.status_code}): {resp.text[:100]} - edge-tts'e düşülüyor.")
            return None

        data = resp.json()
        audio_b64 = data.get("audio_base64")
        if not audio_b64:
            return None

        Path(output_path).write_bytes(base64.b64decode(audio_b64))

        # Karakter zamanlamalarından kelime sınırlarını oluştur
        alignment = data.get("alignment") or {}
        chars = alignment.get("characters", [])
        starts = alignment.get("character_start_times_seconds", [])
        ends = alignment.get("character_end_times_seconds", [])

        word_boundaries = []
        current_word = []
        w_start = 0.0
        w_end = 0.0

        for char, start_s, end_s in zip(chars, starts, ends):
            if char.isspace():
                if current_word:
                    w_text = "".join(current_word)
                    word_boundaries.append({
                        "offset": int(w_start * 10_000_000),
                        "duration": int(max(0.05, w_end - w_start) * 10_000_000),
                        "text": w_text,
                    })
                    current_word = []
            else:
                if not current_word:
                    w_start = start_s
                w_end = end_s
                current_word.append(char)

        if current_word:
            w_text = "".join(current_word)
            word_boundaries.append({
                "offset": int(w_start * 10_000_000),
                "duration": int(max(0.05, w_end - w_start) * 10_000_000),
                "text": w_text,
            })

        if word_boundaries:
            print(f"[tts] ElevenLabs stüdyo seslendirmesi başarıyla üretildi ({len(word_boundaries)} kelime senkronu).", flush=True)
            return word_boundaries
    except Exception as exc:
        print(f"[tts] ElevenLabs çağrı hatası ({exc}) - edge-tts'e geçiliyor.")

    return None


async def synthesize_speech(
    text: str,
    output_path: str,
    voice: str = DEFAULT_VOICE,
    rate: str | None = None,
    meta_out: dict | None = None,
    voice_settings: dict | None = None,
) -> list[dict]:
    """Synthesize speech; optionally fill meta_out with provider telemetry.

    meta_out keys when provided:
      - provider: "kokoro" | "elevenlabs" | "edge"
      - edge_reason: set when Edge is used (missing_key | elevenlabs_failed |
        kokoro_unavailable)
      - voice_settings: settings actually requested (Phase 3)
    """
    settings = voice_settings
    if settings is None and getattr(config, "PHASE3_AUDIO_ENABLED", False):
        # Mild documentary defaults when Phase 3 on but no profile passed.
        settings = {
            "stability": 0.48,
            "similarity_boost": 0.82,
            "style": 0.35,
            "use_speaker_boost": True,
        }

    # 0. Opt-in yerel motor (TTS_PROVIDER=kokoro). Kurulu değilse / dil
    # desteklenmiyorsa sessizce aşağıdaki zincire düşer.
    provider_pref = (getattr(config, "TTS_PROVIDER", "auto") or "auto").strip().lower()
    if provider_pref == "kokoro":
        kokoro_words = _synthesize_kokoro(
            text,
            output_path,
            speed=_rate_to_speed(rate),
        )
        if kokoro_words:
            if meta_out is not None:
                meta_out["provider"] = "kokoro"
                meta_out["voice"] = getattr(config, "KOKORO_VOICE", "")
            return kokoro_words
        print("[tts] Kokoro kullanılamadı — ElevenLabs/edge zincirine geçiliyor.", flush=True)

    # 1. ElevenLabs API anahtarı tanımlıysa öncelikle sinematik ses üretmeyi dene
    if config.ELEVENLABS_API_KEY:
        eleven_words = _synthesize_elevenlabs(
            text,
            output_path,
            config.ELEVENLABS_API_KEY,
            config.ELEVENLABS_VOICE_ID,
            voice_settings=settings,
        )
        if eleven_words:
            if meta_out is not None:
                meta_out["provider"] = "elevenlabs"
                meta_out["voice_settings"] = _merge_eleven_settings(settings)
            return eleven_words
        edge_reason = "elevenlabs_failed"
        print(
            "[tts] UYARI: ElevenLabs başarısız — Edge Neural fallback "
            "(kalite yolu için ElevenLabs gerekir).",
            flush=True,
        )
    else:
        edge_reason = "missing_key"
        print(
            "[tts] UYARI: ELEVENLABS_API_KEY yok — Edge Neural kullanılıyor "
            "(robotik / slop riski). Kalite barı için ElevenLabs ayarlayın.",
            flush=True,
        )

    # 2. edge-tts fallback (veya varsayılan ücretsiz motor)
    kwargs = {"boundary": "WordBoundary"}
    if rate:
        kwargs["rate"] = rate
    communicate = edge_tts.Communicate(text, voice, **kwargs)
    word_boundaries = []

    with open(output_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                word_boundaries.append(
                    {
                        "offset": chunk["offset"],
                        "duration": chunk["duration"],
                        "text": chunk["text"],
                    }
                )

    if not word_boundaries:
        raise RuntimeError(
            "TTS kelime sınırı döndürmedi (WordBoundary boş) — "
            "altyazısız video üretilmesine izin verilmiyor"
        )

    if meta_out is not None:
        meta_out["provider"] = "edge"
        meta_out["edge_reason"] = edge_reason
    return word_boundaries
