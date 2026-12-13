"""faster-whisper tabanlı kelime zamanlaması — OPT-IN altyazı senkronu.

Neden: edge-tts WordBoundary ve ElevenLabs karakter hizalaması zaten iyi
zamanlama verir; ancak TTS motoru değiştiğinde (ör. Kokoro) veya zamanlama
şüpheli olduğunda sesin kendisinden yeniden transkripsiyon en doğru kaynaktır.
MoneyPrinterTurbo'nun `subtitle_provider=whisper` yaklaşımının aynısı.

Bayrak: `SUBTITLE_PROVIDER=whisper` (default `tts` = mevcut davranış).
Bağımlılık: `requirements-whisper.txt` (faster-whisper; torch GEREKTİRMEZ) ve
ilk kullanımda model indirmesi (~1.6 GB `large-v3-turbo`). Kurulu değilse
sessizce None döner; çağıran TTS zamanlamalarıyla devam eder.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# edge-tts ile aynı birim: 100 ns tick.
_TICKS_PER_SECOND = 10_000_000

# Model yüklemesi saniyeler sürer ve model diskte önbelleklenir; süreç ömrü
# boyunca tek örnek yeterli.
_MODEL_CACHE: dict[str, object] = {}


def _load_model(model_size: str):
    cached = _MODEL_CACHE.get(model_size)
    if cached is not None:
        return cached
    from faster_whisper import WhisperModel

    # CPU + int8: GPU'suz kurulumlarda çalışır; kalite kelime zamanı için yeterli.
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    _MODEL_CACHE[model_size] = model
    return model


def transcribe_word_timings(
    audio_path: Path | str,
    *,
    language: str = "",
    model_size: str = "",
) -> list[dict] | None:
    """Sesi transkribe edip edge-tts uyumlu kelime sınırları döndürür.

    Dönüş: [{"offset": ticks, "duration": ticks, "text": str}, ...] veya
    kullanılamadığında/hata durumunda None (fail-open).
    """
    path = Path(audio_path)
    if not path.is_file():
        logger.warning("[whisper] ses dosyası yok: %s", path)
        return None

    if not model_size:
        from app.config import config

        model_size = str(getattr(config, "WHISPER_MODEL", "large-v3-turbo") or "large-v3-turbo")

    try:
        model = _load_model(model_size)
        segments, _info = model.transcribe(
            str(path),
            language=(language or None),
            word_timestamps=True,
            vad_filter=True,
        )
        words: list[dict] = []
        for segment in segments:
            for word in getattr(segment, "words", None) or []:
                text = str(getattr(word, "word", "") or "").strip()
                if not text:
                    continue
                start = max(0.0, float(getattr(word, "start", 0.0) or 0.0))
                end = float(getattr(word, "end", start) or start)
                words.append(
                    {
                        "offset": int(start * _TICKS_PER_SECOND),
                        "duration": int(max(0.01, end - start) * _TICKS_PER_SECOND),
                        "text": text,
                    }
                )
    except ImportError:
        logger.warning(
            "[whisper] faster-whisper kurulu değil — TTS zamanlamaları kullanılıyor. "
            "Kurmak için: build --build-arg INSTALL_WHISPER=1."
        )
        return None
    except Exception as exc:  # noqa: BLE001 — fail-open kasıtlı
        logger.warning("[whisper] transkripsiyon hatası (%s) — TTS zamanlamaları kullanılıyor.", exc)
        return None

    if not words:
        logger.warning("[whisper] transkripsiyon boş döndü — TTS zamanlamaları kullanılıyor.")
        return None
    return words
