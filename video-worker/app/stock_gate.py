"""VLM görsel-alaka kapısı — stock yoluna anlamsal doğrulama.

Stage C altyapısını (`app/documentary_v2/verifier`) legacy stock hattına
bağlar: indirilen her stok klip, sahnenin arama sorgusuna karşı VLM'e
sorulur; açıkça REJECT dönen klip silinir ve `fetch_stock_clips` sıradaki
adayı dener.

Fail-open ilkesi: VLM erişilemez, kota biter ya da sonuç UNCERTAIN ise
klip kabul edilir — kapı, üretimi asla bloklamaz. Bu kasıtlı: doğrulama
bir kalite iyileştirmesidir, bağımlılık değil.

Bayrak: `VISUAL_VERIFIER_ENABLED=true` (default OFF) + `RemoteVLMVerifier`
kuralları (transport=auto: GROQ_API_KEY varsa doğrudan Groq, yoksa
LLM_API_URL/OPENROUTER_API_KEY gateway'i). Mock sağlayıcı BURADA kullanılmaz —
test fikstürü canlıda yanlış karar verir.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

# Her sahne için reddedilebilecek maksimum aday sayısı (cap: döngü aç kalmasın).
_MAX_REJECTS_PER_SCENE = 3


def stock_verifier_enabled() -> bool:
    from app.config import config

    return bool(getattr(config, "VISUAL_VERIFIER_ENABLED", False))


def maybe_scene_verifier(
    job_id: str = "",
    work_dir: Path | str | None = None,
) -> Callable[[str, Path], bool] | None:
    """Bayrak açıksa `fetch_stock_clips` için verify_fn üretir, kapalıysa None.

    VLM anahtarı yoksa erişilemezliği burada yakalar ve "her şeye evet"
    diyen bir fonksiyon döneriz — pipeline'a None dönmek yerine, böylece
    meta'ya 'kapı atlandı' bilgisini düşürebiliriz.
    """
    if not stock_verifier_enabled():
        return None

    from app.config import config
    from app.documentary_v2.verifier.remote_vlm import RemoteVLMVerifier

    verifier = RemoteVLMVerifier(timeout=config.VISUAL_VERIFIER_TIMEOUT)
    if not verifier.available:
        logger.warning(
            "[stock-gate] VLM doğrulayıcı erişilemez (GROQ_API_KEY / LLM_API_URL "
            "yok) — görsel alaka kapısı bu tur için atlandı (fail-open)."
        )
        return _always_accept(reason="vlm_unavailable")
    return build_scene_verify_fn(job_id=job_id, work_dir=work_dir, provider=verifier)


def build_scene_verify_fn(
    job_id: str = "",
    work_dir: Path | str | None = None,
    provider=None,
) -> Callable[[str, Path], bool]:
    """(sorgu, klip_yolu) -> bool üretir.

    True = klip kabul; False = reddet, sıradaki aday. Fail-open:
    exception / UNCERTAIN / erişilemez → kabul.
    """
    from app.documentary_v2.schemas import VisualVerificationRequest
    from app.documentary_v2.verifier import verify_candidate
    from app.documentary_v2.verifier.reason_codes import (
        DECISION_REJECT,
        VLM_UNAVAILABLE,
    )

    def verify(query: str, clip_path: Path) -> bool:
        request = VisualVerificationRequest(
            verification_id="",
            job_id=job_id,
            required_visual_concept=query,
            context_narration=query,
        )
        try:
            result = verify_candidate(
                request,
                media_path=clip_path,
                media_kind="video",
                provider=provider,
                work_dir=work_dir,
                use_cache=False,
            )
        except Exception as exc:  # noqa: BLE001 - fail-open kasıtlı
            logger.warning("[stock-gate] doğrulama hatası (%s) — kabul (fail-open).", exc)
            return True

        decision = getattr(result, "decision", "UNCERTAIN")
        if decision == DECISION_REJECT:
            logger.info(
                "[stock-gate] RED: '%s' sorgusuna alakasız klip (%s) — sıradaki aday.",
                query[:80],
                (getattr(result, "explanation_short", "") or "")[:120],
            )
            return False
        if decision == "UNCERTAIN" and VLM_UNAVAILABLE in (
            getattr(result, "reason_codes", None) or []
        ):
            logger.warning(
                "[stock-gate] VLM erişilemez/kota — kalan klipler doğrulanmadan geçiyor."
            )
        return True

    return verify


def _always_accept(reason: str) -> Callable[[str, Path], bool]:
    def verify(query: str, clip_path: Path) -> bool:
        return True

    verify.skip_reason = reason  # operatör görünürlüğü için işaretle
    return verify


def max_rejects_for(count: int) -> int:
    """`fetch_stock_clips` için toplam reddin tavanı (sahne başına cap).

    Tavan `VISUAL_VERIFIER_MAX_CANDIDATES` ile ayarlanır (default 5; testlerde
    sabit). Sahne başına en az 1 aday denenir.
    """
    from app.config import config

    try:
        per_scene = int(getattr(config, "VISUAL_VERIFIER_MAX_CANDIDATES", _MAX_REJECTS_PER_SCENE))
    except (TypeError, ValueError):
        per_scene = _MAX_REJECTS_PER_SCENE
    per_scene = max(1, per_scene)
    return max(1, count) * per_scene
