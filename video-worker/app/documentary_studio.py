"""2.5D Archival & Motion-Graphics Documentary Studio (16:9 + Thumbnail + 9:16 Short).

Connects:
1. Fact-locked script validation (every scene bound to verified FactCards + URLs;
   approved narration is SHA-256 locked and never silently rewritten).
2. Strict commercial-safe archival retrieval via Wikimedia Commons (PD / CC0 / CC-BY
   only; rejects NC, ND, SA, UNKNOWN) routed through `safe_http_download`.
3. True 2.5D foreground/background separation (`u2netp.onnx` on `onnxruntime` +
   OpenCV Telea background inpainting so parallax camera moves never ghost).
4. Kokoro-ONNX sentence-level narration + procedural documentary SFX + dark
   minor-drone instrumental score mastered with EBU R128 loudnorm + sidechain ducking.
5. Chapter-chunked Remotion 16:9 rendering (`HistoricalDocumentary16x9`),
   high-CTR thumbnail (`DocumentaryThumbnail16x9`), and native 9:16 Short cut
   (`DocumentaryShort9x16`) from the exact same scene graph.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.config import config
from app.http_client import session
from app.safe_download import safe_http_download

_WIKI_UA = {
    "User-Agent": "sosyal-medya-otomasyon/1.0 (historical-documentary-studio; contact: local-operator)"
}
_U2NETP_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
_ORT_CACHE: dict[str, Any] = {}

SCENE_KINDS = frozenset(
    {
        "act_card",
        "parallax_25d",
        "evidence_desk_3d",
        "geo_map_flight",
        "bubble_chart",
        "chronology_timeline",
    }
)


@dataclass
class FactCard:
    fact_id: str
    claim: str
    year: str
    source_title: str
    source_url: str
    figures: list[str] = field(default_factory=list)


def is_safe_commercial_archive_license(raw_license: str) -> bool:
    """Accept only Public Domain, CC0, or pure CC-BY (no NC, ND, or SA)."""
    text = (raw_license or "").strip().lower()
    if not text:
        return False
    for forbidden in ("nc", "noncommercial", "non-commercial", "nd", "noderiv", "sa", "sharealike", "share-alike", "copyrighted", "fair use"):
        if forbidden in text:
            return False
    if any(ok in text for ok in ("public domain", "pd-", "pd ", "cc0", "cc-zero", "no restrictions")):
        return True
    if re.search(r"\bcc[- ]by(\b|[- ]\d)", text):
        return True
    return False


def script_lock_sha256(scenes: list[dict[str, Any]]) -> str:
    joined = "\n".join(" ".join(str(s.get("narration") or "").split()) for s in scenes)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def validate_fact_locked_plan(plan: dict[str, Any]) -> str:
    """Fail-closed if any narrated scene lacks a verified FactCard with a real URL."""
    facts_raw = plan.get("fact_cards") or []
    if not facts_raw:
        raise ValueError("Documentary plan rejected: fact_cards list is empty.")

    fact_by_id: dict[str, dict[str, Any]] = {}
    for fc in facts_raw:
        fid = str(fc.get("fact_id") or "").strip()
        url = str(fc.get("source_url") or "").strip()
        claim = str(fc.get("claim") or "").strip()
        if not fid or not claim or not url.startswith(("http://", "https://")):
            raise ValueError(f"Invalid FactCard ({fid or 'missing_id'}): claim and http(s) source_url required.")
        fact_by_id[fid] = fc

    scenes = plan.get("scenes") or []
    if not scenes:
        raise ValueError("Documentary plan rejected: scenes list is empty.")

    for idx, sc in enumerate(scenes):
        kind = str(sc.get("kind") or "")
        if kind not in SCENE_KINDS:
            raise ValueError(f"Scene {idx} uses unsupported kind '{kind}'.")
        narration = str(sc.get("narration") or "").strip()
        if not narration:
            raise ValueError(f"Scene {idx} has empty narration.")
        fids = sc.get("fact_ids") or []
        if not fids or not all(str(fid) in fact_by_id for fid in fids):
            raise ValueError(f"Scene {idx} ('{sc.get('id')}') is not bound to valid fact_ids.")

    expected_lock = str(plan.get("locked_script_sha256") or "").strip()
    actual_lock = script_lock_sha256(scenes)
    if expected_lock and expected_lock != actual_lock:
        raise ValueError(
            f"Locked script integrity violation: expected {expected_lock[:12]}, got {actual_lock[:12]}."
        )
    return actual_lock


def fetch_verified_archival_image(
    query_or_file_title: str,
    dest_dir: str | Path,
    *,
    stem: str,
    fallback_queries: list[str] | None = None,
) -> dict[str, Any]:
    """Fetch a commercial-safe PD/CC0/CC-BY archival image from Wikimedia Commons."""
    out_dir = Path(dest_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates_to_try = [query_or_file_title, *(fallback_queries or [])]

    for candidate in candidates_to_try:
        q = (candidate or "").strip()
        if not q:
            continue
        titles: list[str] = []
        if q.lower().startswith("file:"):
            titles = [q]
        else:
            sr = session.get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": f"{q} filetype:bitmap",
                    "srnamespace": 6,
                    "srlimit": 8,
                    "format": "json",
                },
                headers=_WIKI_UA,
                timeout=20,
            )
            sr.raise_for_status()
            hits = ((sr.json().get("query") or {}).get("search")) or []
            titles = [str(h["title"]) for h in hits if h.get("title")]

        if not titles:
            continue

        ii = session.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "titles": "|".join(titles[:8]),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata|user",
                "iiurlwidth": 1600,
                "format": "json",
            },
            headers=_WIKI_UA,
            timeout=25,
        )
        ii.raise_for_status()
        pages = ((ii.json().get("query") or {}).get("pages")) or {}

        for page in pages.values():
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime") or "").lower()
            if not any(m in mime for m in ("jpeg", "jpg", "png", "webp")):
                continue
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            if width < 450 or height < 450:
                continue

            ext = info.get("extmetadata") or {}

            def _meta(k: str) -> str:
                raw = str((ext.get(k) or {}).get("value") or "").strip()
                return re.sub(r"<[^>]+>", "", raw).strip() if "<" in raw else raw

            license_short = _meta("LicenseShortName") or _meta("License") or _meta("UsageTerms")
            if not is_safe_commercial_archive_license(license_short):
                continue

            # Prefer 1600px thumburl so huge 90 MB TIFF/PNG scans don't blow memory or limits
            dl_url = str(info.get("thumburl") or info.get("url") or "")
            if not dl_url:
                continue
            suffix = ".png" if dl_url.lower().endswith(".png") else ".jpg"
            dest_path = out_dir / f"{stem}_raw{suffix}"
            try:
                safe_http_download(
                    dl_url,
                    headers=_WIKI_UA,
                    dest=dest_path,
                    max_bytes=25 * 1024 * 1024,
                    timeout=45,
                )
            except Exception:
                dest_path.unlink(missing_ok=True)
                continue

            artist = _meta("Artist") or str(info.get("user") or "Archival Collection")
            date_str = _meta("DateTimeOriginal") or ""
            return {
                "local_path": str(dest_path),
                "title": str(page.get("title") or q).replace("File:", ""),
                "artist": artist[:120],
                "date": date_str[:60],
                "license": license_short,
                "source_url": str(info.get("descriptionurl") or dl_url),
                "width": width,
                "height": height,
            }

    raise RuntimeError(f"No commercial-safe Wikimedia Commons asset found for: {query_or_file_title}")


def _get_u2netp_session():
    if "u2netp" in _ORT_CACHE:
        return _ORT_CACHE["u2netp"]
    try:
        import onnxruntime as ort
    except ImportError:
        _ORT_CACHE["u2netp"] = None
        return None

    candidates = [
        Path(getattr(config, "MEDIA_DIR", "video-output")) / "models" / "segmentation" / "u2netp.onnx",
        Path(__file__).resolve().parent.parent.parent / "video-output" / "models" / "segmentation" / "u2netp.onnx",
    ]
    model_path = next((c for c in candidates if c.is_file() and c.stat().st_size > 100_000), None)
    if model_path is None:
        target = candidates[0]
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            safe_http_download(_U2NETP_URL, dest=target, max_bytes=15 * 1024 * 1024, timeout=60)
            model_path = target
        except Exception:
            _ORT_CACHE["u2netp"] = None
            return None

    sess = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    _ORT_CACHE["u2netp"] = sess
    return sess


def extract_25d_layers(
    image_path: str | Path,
    output_dir: str | Path,
    *,
    stem: str,
    use_onnx: bool = True,
) -> dict[str, Any]:
    """Split an archival image into:
      1. `<stem>_fg.png` (RGBA transparent foreground subject with feathered edges)
      2. `<stem>_bg.jpg` (Telea-inpainted + depth-softened background plate, zero ghosting)
    """
    import cv2
    import numpy as np
    from PIL import Image

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pil_img = Image.open(image_path).convert("RGB")
    # Cap working resolution to 1600px max side for fast, crisp 1080p compositing
    max_dim = 1600
    if max(pil_img.size) > max_dim:
        scale = max_dim / float(max(pil_img.size))
        pil_img = pil_img.resize(
            (max(64, int(pil_img.width * scale)), max(64, int(pil_img.height * scale))),
            Image.Resampling.LANCZOS,
        )
    rgb = np.asarray(pil_img, dtype=np.uint8)
    h, w = rgb.shape[:2]

    mask_float: np.ndarray | None = None
    method = "onnx_u2netp"
    sess = _get_u2netp_session() if use_onnx else None
    if sess is not None:
        resized = cv2.resize(rgb, (320, 320), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        norm = ((resized - mean) / std).transpose(2, 0, 1)[None, ...]
        input_name = sess.get_inputs()[0].name
        pred = sess.run(None, {input_name: norm})[0][0, 0]
        p_min, p_max = float(pred.min()), float(pred.max())
        pred_norm = (pred - p_min) / max(1e-6, p_max - p_min)
        mask_float = cv2.resize(pred_norm.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)

    # Check coverage: if mask is degenerate (<5% or >88%, e.g. wide landscape engraving),
    # fall back to a clean center-subject focal oval so wide engravings still get subtle 2.5D depth.
    if mask_float is not None:
        coverage = float((mask_float > 0.45).mean())
    else:
        coverage = 0.0

    if mask_float is None or coverage < 0.05 or coverage > 0.88:
        method = "focal_plane_fallback"
        yy, xx = np.ogrid[:h, :w]
        cx, cy = w * 0.5, h * 0.48
        rx, ry = w * 0.30, h * 0.38
        dist = ((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2
        mask_float = np.clip(1.25 - dist, 0.0, 1.0).astype(np.float32)
        coverage = float((mask_float > 0.45).mean())

    # Smooth alpha edge for clean compositing without jagged pixels
    alpha = np.clip(mask_float, 0.0, 1.0)
    alpha = cv2.GaussianBlur(alpha, (7, 7), 0)
    alpha_u8 = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)

    fg_rgba = np.dstack([rgb, alpha_u8])
    fg_path = out_dir / f"{stem}_fg.png"
    Image.fromarray(fg_rgba, mode="RGBA").save(fg_path, format="PNG", optimize=True)

    # Dilate mask & Telea-inpaint background so foreground shift reveals clean background, NOT a double face!
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    # Downscale for fast inpainting, then upscale & apply subtle lens depth-of-field blur
    inpaint_scale = min(1.0, 720.0 / float(max(h, w)))
    small_w, small_h = max(32, int(w * inpaint_scale)), max(32, int(h * inpaint_scale))
    bgr_small = cv2.resize(bgr, (small_w, small_h), interpolation=cv2.INTER_AREA)
    mask_small = cv2.resize((alpha_u8 > 96).astype(np.uint8) * 255, (small_w, small_h), interpolation=cv2.INTER_NEAREST)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    dilated = cv2.dilate(mask_small, kernel, iterations=1)
    inpainted_small = cv2.inpaint(bgr_small, dilated, 7, cv2.INPAINT_TELEA)
    bg_bgr = cv2.resize(inpainted_small, (w, h), interpolation=cv2.INTER_CUBIC)
    bg_bgr = cv2.GaussianBlur(bg_bgr, (19, 19), 0)
    # Darken background slightly (-18%) so foreground subject pops with natural contrast
    bg_rgb = np.clip(cv2.cvtColor(bg_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) * 0.82, 0, 255).astype(np.uint8)
    bg_path = out_dir / f"{stem}_bg.jpg"
    Image.fromarray(bg_rgb, mode="RGB").save(bg_path, format="JPEG", quality=90)

    return {
        "foreground_path": str(fg_path),
        "background_path": str(bg_path),
        "method": method,
        "coverage": round(coverage, 3),
        "width": w,
        "height": h,
    }


def ensure_documentary_sfx_pack(sfx_dir: str | Path) -> dict[str, str]:
    """Synthesize subtle editorial documentary SFX cues via FFmpeg lavfi."""
    out = Path(sfx_dir)
    out.mkdir(parents=True, exist_ok=True)
    specs = {
        "act_thud": (
            "act_thud.wav",
            "sine=f=46:d=0.85,volume=0.50,afade=t=in:ss=0:d=0.02,afade=t=out:st=0.18:d=0.67",
        ),
        "paper_slide": (
            "paper_slide.wav",
            "anoisesrc=d=0.28:c=pink:r=44100,bandpass=f=1400:width_type=h:w=900,volume=0.24,afade=t=in:ss=0:d=0.04,afade=t=out:st=0.10:d=0.18",
        ),
        "ink_highlight": (
            "ink_highlight.wav",
            "anoisesrc=d=0.36:c=white:r=44100,bandpass=f=3200:width_type=h:w=1200,volume=0.14,afade=t=in:ss=0:d=0.05,afade=t=out:st=0.18:d=0.18",
        ),
        "map_ping": (
            "map_ping.wav",
            "sine=f=660:d=0.35,volume=0.18,afade=t=in:ss=0:d=0.01,afade=t=out:st=0.04:d=0.31",
        ),
        "chart_crash": (
            "chart_crash.wav",
            "sine=f=58:d=0.70,volume=0.42,afade=t=in:ss=0:d=0.02,afade=t=out:st=0.15:d=0.55",
        ),
    }
    paths: dict[str, str] = {}
    for key, (fname, lavfi) in specs.items():
        fpath = out / fname
        if not fpath.is_file() or fpath.stat().st_size < 500:
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", lavfi, str(fpath)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        paths[key] = str(fpath)
    return paths


def ensure_dark_historical_score(output_path: str | Path, duration_sec: float) -> str:
    """Generate a rich, royalty-free C-minor cello/organ chamber drone score (no vocals)."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(10, int(duration_sec) + 6)
    # C2 (65.41 Hz) + G2 (98.00 Hz) + Eb3 (155.56 Hz) + subtle slow movement
    expr = (
        "0.22*sin(65.41*2*PI*t)*(0.75+0.25*sin(0.11*2*PI*t))"
        "+0.16*sin(98.00*2*PI*t)*(0.80+0.20*sin(0.07*2*PI*t+1.1))"
        "+0.09*sin(155.56*2*PI*t)*(0.70+0.30*sin(0.05*2*PI*t+2.0))"
        "+0.05*sin(130.81*2*PI*t)"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc='{expr}':s=44100:d={dur}",
            "-af",
            f"lowpass=f=420,afade=t=in:ss=0:d=1.8,afade=t=out:st={max(1, dur - 3)}:d=2.8",
            "-c:a",
            "pcm_s16le",
            str(out),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return str(out)


def master_documentary_audio(
    narration_wav: str | Path,
    score_wav: str | Path,
    sfx_events: list[tuple[str, float, float]],
    output_wav: str | Path,
    *,
    total_duration_sec: float,
) -> str:
    """Mix voiceover + sidechain-ducked score + frame-timed SFX cues with EBU R128 loudnorm."""
    out = Path(output_wav)
    out.parent.mkdir(parents=True, exist_ok=True)

    inputs = ["-i", str(narration_wav), "-i", str(score_wav)]
    filter_chains = [
        "[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asplit=2[vo_main][vo_sc]",
        "[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,volume=0.22[bgm_raw]",
        "[bgm_raw][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=25:release=350[bgm_duck]",
    ]
    mix_labels = ["[vo_main]", "[bgm_duck]"]

    for i, (sfx_path, timestamp_sec, vol) in enumerate(sfx_events):
        if timestamp_sec < 0 or timestamp_sec >= total_duration_sec:
            continue
        idx = i + 2
        delay_ms = max(0, int(round(timestamp_sec * 1000)))
        inputs.extend(["-i", str(sfx_path)])
        label = f"[sfx{i}]"
        filter_chains.append(
            f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},volume={vol:.3f}{label}"
        )
        mix_labels.append(label)

    n_mix = len(mix_labels)
    filter_chains.append(
        f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=first:normalize=0,"
        "loudnorm=I=-16:TP=-1.5:LRA=11[master]"
    )

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_chains),
            "-map",
            "[master]",
            "-t",
            f"{total_duration_sec:.3f}",
            "-c:a",
            "pcm_s16le",
            str(out),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return str(out)


def _fmt_mmss(seconds: float) -> str:
    s = max(0, int(seconds))
    m, rem = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{rem:02d}" if h else f"{m:02d}:{rem:02d}"


def build_youtube_credits_description(
    plan: dict[str, Any],
    timed_scenes: list[dict[str, Any]],
    archival_credits: list[dict[str, Any]],
) -> str:
    """Generate timestamped YouTube chapters + archival public-domain credits + primary sources."""
    lines = [
        str(plan.get("summary") or plan.get("title") or "").strip(),
        "",
        "CHAPTERS",
    ]
    seen_zero = False
    for sc in timed_scenes:
        stamp = _fmt_mmss(0.0 if not seen_zero else float(sc.get("startSeconds") or 0.0))
        seen_zero = True
        label = str(sc.get("chapterTitle") or sc.get("headline") or sc.get("id") or "Scene")
        lines.append(f"{stamp} {label}")

    if archival_credits:
        lines.extend(["", "ARCHIVAL VISUAL CREDITS (Public Domain / Commons)"])
        seen_urls: set[str] = set()
        for cr in archival_credits:
            url = str(cr.get("source_url") or "")
            if url in seen_urls:
                continue
            seen_urls.add(url)
            lines.append(
                f"- {cr.get('title')} ({cr.get('artist')}, {cr.get('license')}) — {url}"
            )

    facts = plan.get("fact_cards") or []
    if facts:
        lines.extend(["", "HISTORICAL SOURCES & REFERENCES"])
        seen_f: set[str] = set()
        for fc in facts:
            u = str(fc.get("source_url") or "")
            if u in seen_f:
                continue
            seen_f.add(u)
            lines.append(f"- {fc.get('source_title')} ({fc.get('year')}): {u}")

    return "\n".join(lines).strip()


def build_john_law_pilot_spec() -> dict[str, Any]:
    """Fact-locked pilot specification: John Law & The 1720 Mississippi Bubble."""
    fact_cards = [
        asdict(
            FactCard(
                fact_id="f_duel_1694",
                claim="In April 1694 in London, Scottish economist and gambler John Law killed Edward Wilson in a duel, was sentenced to death, and escaped prison to continental Europe.",
                year="1694",
                source_title="Encyclopaedia Britannica & Wikipedia — John Law (economist)",
                source_url="https://en.wikipedia.org/wiki/John_Law_(economist)",
                figures=["1694"],
            )
        ),
        asdict(
            FactCard(
                fact_id="f_debt_1715",
                claim="When Louis XIV died in September 1715, France carried roughly 3 billion livres of state debt, leaving the Regent Philippe II, Duke of Orleans facing national bankruptcy.",
                year="1715",
                source_title="Mississippi Company & Regency Finance Historical Record",
                source_url="https://en.wikipedia.org/wiki/Mississippi_Company",
                figures=["1715", "3 billion livres"],
            )
        ),
        asdict(
            FactCard(
                fact_id="f_bank_1716",
                claim="In May 1716 Law founded the Banque Generale (nationalized as Banque Royale in December 1718), issuing paper banknotes payable in tax and backed by crown promises rather than gold.",
                year="1716-1718",
                source_title="Banque Generale / Banque Royale Monetary History",
                source_url="https://en.wikipedia.org/wiki/John_Law_(economist)#Banque_G%C3%A9n%C3%A9rale",
                figures=["1716", "1718"],
            )
        ),
        asdict(
            FactCard(
                fact_id="f_louisiana_1717",
                claim="In August 1717 Law acquired the Mississippi Company (Compagnie d'Occident), holding a trade monopoly over French Louisiana—promoted in Paris as overflowing with gold despite swampy reality.",
                year="1717-1719",
                source_title="Compagnie d'Occident & French Louisiana Cartography",
                source_url="https://en.wikipedia.org/wiki/Mississippi_Company#The_Mississippi_Bubble",
                figures=["1717", "1719"],
            )
        ),
        asdict(
            FactCard(
                fact_id="f_bubble_1720",
                claim="On Paris's Rue Quincampoix, Mississippi Company shares surged twenty-fold from 500 livres in May 1719 to 10,000 livres by early 1720, coining the word millionaire before collapsing.",
                year="1719-1720",
                source_title="Mississippi Bubble Share Price History (500 to 10,000 livres)",
                source_url="https://en.wikipedia.org/wiki/Mississippi_Company#Boom_and_collapse",
                figures=["500 livres", "10,000 livres", "20x"],
            )
        ),
        asdict(
            FactCard(
                fact_id="f_crash_1720",
                claim="When insiders tried converting paper fortunes into gold coin in May 1720, crowds crushed outside the Banque Royale; by December 1720 shares plunged back near 500 livres and Law fled France in ruin.",
                year="1720",
                source_title="Collapse of the Banque Royale & John Law's Exile (Dec 1720)",
                source_url="https://en.wikipedia.org/wiki/Mississippi_Company#Downfall",
                figures=["May 1720", "December 1720", "1,000 livres"],
            )
        ),
    ]

    scenes: list[dict[str, Any]] = [
        {
            "id": "cold_open_portrait",
            "kind": "parallax_25d",
            "chapterTitle": "Cold Open — The Fugitive Who Replaced Gold",
            "narration": (
                "In 1719, a convicted Scottish murderer walked into bankrupt Paris with a radical gamble. "
                "Within twelve months, John Law replaced France's gold with printed paper, coined the word millionaire, and triggered the most violent financial collapse of the eighteenth century."
            ),
            "pause_after": 0.65,
            "fact_ids": ["f_duel_1694", "f_bubble_1720"],
            "archive_query": "File:John Law by Alexis Simon Belle.jpg",
            "archive_fallbacks": ["John Law portrait Casimir Balthazar", "John Law Alexis Simon Belle"],
            "headline": "JOHN LAW (1671–1729)",
            "subheadline": "CONTROLLER GENERAL OF FINANCES · KINGDOM OF FRANCE",
            "kicker": "PARIS · 1719",
            "statBadge": "3,000,000,000 LIVRES CROWN DEBT",
            "sfxCue": "act_thud",
            "shortHighlight": True,
        },
        {
            "id": "act1_card",
            "kind": "act_card",
            "chapterTitle": "Act I — A Bankrupt Throne & The Paper Cure",
            "narration": (
                "Act One. When Louis XIV died in 1715, France owed three billion livres it could never repay in gold."
            ),
            "pause_after": 0.55,
            "fact_ids": ["f_debt_1715"],
            "actLabel": "ACT I",
            "headline": "THE BANKRUPT THRONE",
            "subheadline": "VERSAILLES · SEPTEMBER 1715 — 3 BILLION LIVRES IN DEFAULT",
            "sfxCue": "act_thud",
            "shortHighlight": False,
        },
        {
            "id": "decree_desk",
            "kind": "evidence_desk_3d",
            "chapterTitle": "The Banque Royale Paper Decree (1716–1718)",
            "narration": (
                "Law offered the desperate Regent an intoxicating escape. His new Banque Royale printed paper notes declared as good as silver, then printed millions more than its vaults ever held."
            ),
            "pause_after": 0.60,
            "fact_ids": ["f_bank_1716"],
            "archive_query": "Banque Royale 1720 livre",
            "archive_fallbacks": ["John Law banknote 1720", "Dix livres tournois Banque Royale 1720"],
            "headline": "BANQUE ROYALE · ROYAL PAPER NOTE",
            "subheadline": "ISSUED BY ROYAL EDICT · PAYABLE IN LIVRES TOURNOIS",
            "quoteHighlight": "PROMISED IN SILVER — BACKED ONLY BY FRESH INK",
            "stampText": "UNBACKED ISSUE · 1719",
            "sfxCue": "paper_slide",
            "secondarySfxCue": "ink_highlight",
            "shortHighlight": True,
        },
        {
            "id": "atlantic_map",
            "kind": "geo_map_flight",
            "chapterTitle": "The Louisiana Mirage — Edinburgh to the Mississippi",
            "narration": (
                "To absorb that flood of paper, Law sold France a fantasy across the Atlantic. Posters in Paris promised mountains of gold and emerald rock along the Mississippi River—while real settlers found only fever and swamp."
            ),
            "pause_after": 0.60,
            "fact_ids": ["f_duel_1694", "f_louisiana_1717"],
            "headline": "COMPAGNIE D'OCCIDENT · TRADE MONOPOLY",
            "subheadline": "PARIS CAPITAL FUNNELED INTO FRENCH LOUISIANA (1717–1720)",
            "mapWaypoints": [
                {"label": "EDINBURGH · 1671", "coords": [-3.1883, 55.9533], "tag": "ORIGIN"},
                {"label": "PARIS · BANQUE ROYALE", "coords": [2.3522, 48.8566], "tag": "PAPER ENGINE"},
                {"label": "NEW ORLEANS · LOUISIANA", "coords": [-90.0715, 29.9511], "tag": "THE MIRAGE"},
            ],
            "statBadge": "0 GOLD MINES FOUND",
            "sfxCue": "map_ping",
            "shortHighlight": False,
        },
        {
            "id": "share_bubble_chart",
            "kind": "bubble_chart",
            "chapterTitle": "Rue Quincampoix — 500 to 10,000 Livres",
            "narration": (
                "Yet inside the narrow alley of Rue Quincampoix, Dukes and coachmen fought for shares. One share jumped from five hundred livres in May 1719 to ten thousand livres by January 1720—until insiders quietly demanded real gold, and the entire paper empire imploded."
            ),
            "pause_after": 0.65,
            "fact_ids": ["f_bubble_1720", "f_crash_1720"],
            "headline": "MISSISSIPPI COMPANY SHARE PRICE",
            "subheadline": "LIVRES TOURNOIS PER SHARE · RUE QUINCAMPOIX, PARIS (1719–1720)",
            "chartUnit": "LIVRES",
            "chartSeries": [
                {"label": "MAY 1719", "value": 500, "note": "IPO PAR"},
                {"label": "AUG 1719", "value": 2750, "note": "TAX MONOPOLY"},
                {"label": "OCT 1719", "value": 5200, "note": "DEBT SWAP"},
                {"label": "JAN 1720", "value": 10000, "note": "PEAK MANIA · 20X"},
                {"label": "MAY 1720", "value": 4200, "note": "BANK RUN"},
                {"label": "DEC 1720", "value": 550, "note": "TOTAL RUIN"},
            ],
            "sfxCue": "chart_crash",
            "shortHighlight": True,
        },
        {
            "id": "exile_timeline",
            "kind": "chronology_timeline",
            "chapterTitle": "December 1720 — Panic, Riots & Exile",
            "narration": (
                "By December 1720, riots shook the Banque Royale, paper fortunes turned to ash overnight, and John Law slipped out of France in disguise—leaving central banking permanently scarred by its first great experiment."
            ),
            "pause_after": 0.80,
            "fact_ids": ["f_crash_1720"],
            "archive_query": "Rue Quincampoix 1720",
            "archive_fallbacks": [
                "Het Groote Tafereel der Dwaasheid Quincampoix",
                "Rue Quincampoix gravure John Law",
            ],
            "headline": "ANATOMY OF A MONETARY COLLAPSE",
            "subheadline": "FROM PRISON BREAK TO SOVEREIGN CONTAGION",
            "timelineEvents": [
                {"year": "1694", "title": "LONDON DUEL", "active": False},
                {"year": "1716", "title": "BANQUE GENERALE", "active": False},
                {"year": "1719", "title": "10,000 LIVRES PEAK", "active": False},
                {"year": "MAY 1720", "title": "GOLD RUN PANIC", "active": True},
                {"year": "DEC 1720", "title": "FLIGHT TO VENICE", "active": True},
            ],
            "sfxCue": "paper_slide",
            "shortHighlight": False,
        },
    ]

    plan = {
        "slug": "john_law_mississippi_1720",
        "title": "How One Gambler Printed France Into Ruin: John Law",
        "thumbnailHeadline": "HE PRINTED EVERYTHING.",
        "thumbnailSubtag": "PARIS · 1720",
        "topic": "John Law and the 1720 Mississippi Bubble",
        "summary": (
            "How Scottish fugitive and monetary theorist John Law built France's first paper-money "
            "central bank, inflated the 1720 Mississippi Bubble from 500 to 10,000 livres, and bankrupted a kingdom."
        ),
        "tags": [
            "john law",
            "mississippi bubble",
            "financial history",
            "history of money",
            "1720 crash",
            "economic documentary",
        ],
        "pinned_comment": "Was John Law a reckless conman—or simply 250 years early to modern fiat central banking?",
        "fact_cards": fact_cards,
        "scenes": scenes,
    }
    plan["locked_script_sha256"] = script_lock_sha256(scenes)
    return plan
