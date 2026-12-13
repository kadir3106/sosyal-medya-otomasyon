"""Unit tests for 2.5D Archival & Fact-Locked Documentary Studio."""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from app.documentary_studio import (
    build_john_law_pilot_spec,
    build_youtube_credits_description,
    extract_25d_layers,
    is_safe_commercial_archive_license,
    script_lock_sha256,
    validate_fact_locked_plan,
)


def test_commercial_archive_license_filter_accepts_pd_cc0_ccby_and_rejects_nc_sa_nd():
    assert is_safe_commercial_archive_license("Public domain") is True
    assert is_safe_commercial_archive_license("PD-old-100") is True
    assert is_safe_commercial_archive_license("CC0 1.0") is True
    assert is_safe_commercial_archive_license("CC BY 4.0") is True

    assert is_safe_commercial_archive_license("CC BY-NC 4.0") is False
    assert is_safe_commercial_archive_license("CC BY-SA 4.0") is False
    assert is_safe_commercial_archive_license("CC BY-ND 3.0") is False
    assert is_safe_commercial_archive_license("") is False
    assert is_safe_commercial_archive_license("Fair use") is False


def test_fact_locked_plan_validates_john_law_pilot_and_catches_tampering():
    plan = build_john_law_pilot_spec()
    digest = validate_fact_locked_plan(plan)
    assert digest == plan["locked_script_sha256"]

    # Tampering with approved narration after lock MUST raise ValueError
    tampered = dict(plan)
    tampered["scenes"] = [dict(s) for s in plan["scenes"]]
    tampered["scenes"][0]["narration"] = "Unapproved hallucinated rewrite."
    with pytest.raises(ValueError, match="Locked script integrity"):
        validate_fact_locked_plan(tampered)

    # Scene without fact_ids MUST raise ValueError
    ungrounded = dict(plan)
    ungrounded["scenes"] = [dict(s) for s in plan["scenes"]]
    ungrounded["scenes"][1]["fact_ids"] = []
    ungrounded["locked_script_sha256"] = script_lock_sha256(ungrounded["scenes"])
    with pytest.raises(ValueError, match="fact_ids"):
        validate_fact_locked_plan(ungrounded)


def test_extract_25d_layers_produces_rgba_cutout_and_inpainted_background(tmp_path):
    # Synthetic portrait-like image: dark room + bright central portrait rectangle
    arr = np.full((360, 480, 3), 35, dtype=np.uint8)
    arr[70:300, 170:310] = [215, 185, 150]
    src = tmp_path / "portrait.jpg"
    Image.fromarray(arr, mode="RGB").save(src)

    res = extract_25d_layers(src, tmp_path / "layers", stem="law", use_onnx=False)
    fg = Image.open(res["foreground_path"])
    bg = Image.open(res["background_path"])

    assert fg.mode == "RGBA"
    assert bg.mode == "RGB"
    assert fg.size == (480, 360)
    assert bg.size == (480, 360)
    # Center pixel of RGBA foreground is opaque, corner is transparent
    alpha = np.asarray(fg)[:, :, 3]
    assert alpha[180, 240] > 200
    assert alpha[5, 5] < 30


def test_youtube_credits_description_includes_chapters_and_attributions():
    plan = build_john_law_pilot_spec()
    timed = [
        {**plan["scenes"][0], "startSeconds": 0.0},
        {**plan["scenes"][1], "startSeconds": 14.2},
    ]
    credits = [
        {
            "title": "John Law Portrait",
            "artist": "Alexis Simon Belle",
            "license": "Public domain",
            "source_url": "https://commons.wikimedia.org/wiki/File:John_Law.jpg",
        }
    ]
    desc = build_youtube_credits_description(plan, timed, credits)
    assert "00:00 Cold Open" in desc
    assert "00:14 Act I" in desc
    assert "Alexis Simon Belle" in desc
    assert "HISTORICAL SOURCES & REFERENCES" in desc
