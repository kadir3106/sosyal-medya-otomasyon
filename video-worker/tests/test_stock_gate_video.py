"""Stok kapısı — gerçek mp4 üzerinde uçtan uca karar yolu (ffmpeg).

`test_stock_gate.py` karar mantığını görsel üzerinde ölçer; burada VLM
doğrulayıcının **video** önizleme paketiyle (kare çıkarma → gözlem → karar)
çalıştığı kanıtlanır. Sahne sorgusu → klip yolu sözleşmesi gerçek dosyayla sınanır.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.documentary_v2.verifier.mock import MockVisualVerifier
from app.stock_gate import build_scene_verify_fn

_REJECT_OBSERVATION = {
    "visible_entities": [],
    "visible_objects": ["river", "rocks", "water"],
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
}

_ACCEPT_OBSERVATION = {
    "visible_entities": ["wristwatch"],
    "visible_objects": ["luxury chronograph watch", "metal bracelet"],
    "visible_actions": ["static product display"],
    "visible_setting": "studio product shot",
    "visible_location": "",
    "visible_text_summary": "",
    "motion_description": "slight camera move",
    "dominant_visual_concept": "wristwatch product",
    "entity_alignment": "STRONG",
    "concept_alignment": "STRONG",
    "action_alignment": "PARTIAL",
    "location_alignment": "UNKNOWN",
    "entity_specificity": "RELATED_CATEGORY",
    "motion_value": "MINIMAL_CAMERA_MOTION",
    "visual_role": "ILLUSTRATION",
    "authenticity_support": "STOCK_ILLUSTRATION",
    "genericness": "LOW",
    "contradictions": [],
    "forbidden_concept_hits": [],
    "metadata_visual_conflict": False,
    "visual_supported_claims": ["wristwatch visible"],
    "metadata_supported_claims": [],
    "entity_presence_ratio": 0.95,
    "concept_presence_ratio": 0.95,
    "confidence": 0.88,
    "explanation_short": "Clear wristwatch product visible across frames.",
}


def _make_clip(path: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=10",
            "-t", "1.2", "-pix_fmt", "yuv420p", str(path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return path


@pytest.mark.parametrize(
    ("observation", "expected"),
    [
        (_REJECT_OBSERVATION, False),
        (_ACCEPT_OBSERVATION, True),
    ],
)
def test_stock_gate_decides_on_real_video_clip(tmp_path, observation, expected):
    clip = _make_clip(tmp_path / "clip_0.mp4")
    verify = build_scene_verify_fn(
        job_id="job-e2e",
        work_dir=tmp_path,
        provider=MockVisualVerifier(observation=observation),
    )

    assert verify("Rolex watch macro close-up", clip) is expected


def test_stock_gate_unusable_preview_fails_open(tmp_path):
    """Kare çıkarılamayan bozuk dosya → UNCERTAIN → kabul (fail-open)."""
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not-a-video")

    verify = build_scene_verify_fn(
        job_id="job-e2e",
        provider=MockVisualVerifier(observation=_REJECT_OBSERVATION),
    )

    assert verify("Rolex watch macro close-up", broken) is True
