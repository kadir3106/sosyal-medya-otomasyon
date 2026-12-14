"""Hermetic unit tests for YouTube niche outlier & channel quality analytics."""

from __future__ import annotations

from datetime import date, datetime, timezone
from unittest.mock import Mock, patch

import requests

from app.youtube_intel import (
    analyze_niche_outliers,
    build_ab_packaging_variants,
    check_title_originality,
    compare_niche_topics,
    fetch_channel_quality_report,
    mine_audience_gaps,
    next_high_rpm_publish_slot,
    parse_iso8601_duration,
)


def _json_resp(payload: dict, status_code: int = 200) -> Mock:
    resp = Mock()
    resp.status_code = status_code
    resp.json.return_value = payload
    if status_code >= 400:
        err = requests.HTTPError(f"HTTP {status_code}")
        err.response = resp
        resp.raise_for_status.side_effect = err
    else:
        resp.raise_for_status = Mock()
    return resp


def test_parse_iso8601_duration_handles_standard_and_edge_cases():
    assert parse_iso8601_duration("PT22M15S") == 1335
    assert parse_iso8601_duration("PT1H2M3S") == 3723
    assert parse_iso8601_duration("PT45S") == 45
    assert parse_iso8601_duration("P1DT2H") == 93600
    assert parse_iso8601_duration("") == 0
    assert parse_iso8601_duration("PT") == 0
    assert parse_iso8601_duration(None) == 0


def test_analyze_niche_outliers_requires_api_key():
    res = analyze_niche_outliers("John Law Mississippi Bubble", api_key="")
    assert res["status"] == "error"
    assert res["error"] == "missing_youtube_api_key"


@patch("app.youtube_intel.session.get")
def test_analyze_niche_outliers_detects_small_channel_breakout_and_opportunity(mock_get):
    fixed_now = datetime(2026, 12, 9, tzinfo=timezone.utc)
    mock_get.side_effect = [
        _json_resp(
            {
                "items": [
                    {"id": {"videoId": "vid_breakout"}},
                    {"id": {"videoId": "vid_lecture"}},
                    {"id": {"videoId": "vid_short"}},
                ]
            }
        ),
        _json_resp(
            {
                "items": [
                    {
                        "id": "vid_breakout",
                        "snippet": {
                            "title": "How The World's First Finance Bro Ruined A Nation",
                            "channelId": "ch_indie",
                            "channelTitle": "IndieHistory",
                            "publishedAt": "2026-10-09T00:00:00Z",
                        },
                        "contentDetails": {"duration": "PT32M10S"},
                        "statistics": {
                            "viewCount": "1850000",
                            "likeCount": "74000",
                            "commentCount": "3100",
                        },
                    },
                    {
                        "id": "vid_lecture",
                        "snippet": {
                            "title": "John Law - A History of Paper Money",
                            "channelId": "ch_prof",
                            "channelTitle": "FinanceProf",
                            "publishedAt": "2025-12-09T00:00:00Z",
                        },
                        "contentDetails": {"duration": "PT44M00S"},
                        "statistics": {
                            "viewCount": "583000",
                            "likeCount": "21000",
                            "commentCount": "1400",
                        },
                    },
                    {
                        "id": "vid_short",
                        "snippet": {
                            "title": "John Law in 40 Seconds",
                            "channelId": "ch_indie",
                            "channelTitle": "IndieHistory",
                            "publishedAt": "2026-11-09T00:00:00Z",
                        },
                        "contentDetails": {"duration": "PT40S"},
                        "statistics": {"viewCount": "12000"},
                    },
                ]
            }
        ),
        _json_resp(
            {
                "items": [
                    {"id": "ch_indie", "statistics": {"subscriberCount": "120000"}},
                    {"id": "ch_prof", "statistics": {"subscriberCount": "600000"}},
                ]
            }
        ),
    ]

    report = analyze_niche_outliers(
        "John Law Mississippi Bubble",
        api_key="fake-yt-key",
        min_duration_sec=360,
        now=fixed_now,
    )

    assert report["status"] == "ok"
    summary = report["summary"]
    assert summary["total_results"] == 2  # 40s Short filtered out by min_duration_sec=360
    assert summary["over_1m_views"] == 1
    assert summary["over_1m_and_long"] == 1
    assert summary["small_channel_outliers"] == 1
    assert summary["opportunity"] == "high_opportunity"

    top = report["top_outliers"][0]
    assert top["video_id"] == "vid_breakout"
    assert top["outlier_ratio"] == round(1_850_000 / 120_000, 2)
    assert top["is_small_channel_outlier"] is True


@patch("app.youtube_intel.analyze_niche_outliers")
def test_compare_niche_topics_ranks_high_opportunity_above_saturated(mock_analyze):
    mock_analyze.side_effect = [
        {
            "status": "ok",
            "query": "Theranos",
            "summary": {
                "opportunity": "saturated",
                "small_channel_outliers": 0,
                "max_outlier_ratio": 1.8,
            },
        },
        {
            "status": "ok",
            "query": "John Law Mississippi Bubble",
            "summary": {
                "opportunity": "high_opportunity",
                "small_channel_outliers": 1,
                "max_outlier_ratio": 15.4,
            },
        },
    ]

    ranked = compare_niche_topics(["Theranos", "John Law Mississippi Bubble"], api_key="k")
    assert [r["query"] for r in ranked] == ["John Law Mississippi Bubble", "Theranos"]


@patch("app.youtube_intel.get_access_token", return_value="oauth-tok")
@patch("app.youtube_intel.session.get")
def test_fetch_channel_quality_report_tracks_retention_and_8000h_ypp(mock_get, _mock_tok):
    mock_get.side_effect = [
        _json_resp(
            {
                "items": [
                    {
                        "id": "UC123",
                        "snippet": {"title": "Money History Lab", "customUrl": "@moneyhistorylab"},
                        "statistics": {
                            "subscriberCount": "400",
                            "viewCount": "48000",
                            "videoCount": "6",
                        },
                        "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}},
                    }
                ]
            }
        ),
        _json_resp(
            {"items": [{"snippet": {"resourceId": {"videoId": "v_john_law"}}}]}
        ),
        _json_resp(
            {
                "items": [
                    {
                        "id": "v_john_law",
                        "snippet": {
                            "title": "The Man Who Printed France Into Ruin",
                            "publishedAt": "2026-12-01T00:00:00Z",
                        },
                        "contentDetails": {"duration": "PT14M30S"},
                        "statistics": {
                            "viewCount": "22000",
                            "likeCount": "1400",
                            "commentCount": "95",
                        },
                    }
                ]
            }
        ),
        # YouTube Analytics API v2: 365-day channel summary (120,000 mins = 2,000 watch hours)
        _json_resp(
            {
                "columnHeaders": [
                    {"name": "views"},
                    {"name": "estimatedMinutesWatched"},
                    {"name": "averageViewDuration"},
                    {"name": "averageViewPercentage"},
                    {"name": "subscribersGained"},
                    {"name": "subscribersLost"},
                ],
                "rows": [[48000, 120000.0, 390.0, 44.8, 430, 30]],
            }
        ),
        # YouTube Analytics API v2: per-video quality
        _json_resp(
            {
                "columnHeaders": [
                    {"name": "video"},
                    {"name": "views"},
                    {"name": "estimatedMinutesWatched"},
                    {"name": "averageViewDuration"},
                    {"name": "averageViewPercentage"},
                    {"name": "likes"},
                    {"name": "subscribersGained"},
                ],
                "rows": [["v_john_law", 22000, 88000.0, 410.0, 47.1, 1400, 260]],
            }
        ),
    ]

    rep = fetch_channel_quality_report(
        client_id="cid",
        client_secret="csec",
        refresh_token="rtok",
        today=date(2026, 12, 9),
    )

    assert rep["status"] == "ok"
    assert rep["analytics_api_status"] == "ok"
    assert rep["ypp_2027_progress"]["current_watch_hours_365d"] == 2000.0
    assert rep["ypp_2027_progress"]["watch_hours_pct"] == 25.0
    assert rep["ypp_2027_progress"]["watch_hours_remaining"] == 6000.0
    assert rep["ypp_2027_progress"]["subscribers_pct"] == 40.0
    assert rep["videos"][0]["quality_tier"] == "strong"
    assert rep["videos"][0]["watch_hours"] == 1466.67


@patch("app.youtube_intel.get_access_token", return_value="oauth-tok")
@patch("app.youtube_intel.session.get")
def test_fetch_channel_quality_report_degrades_gracefully_when_analytics_scope_missing(
    mock_get, _mock_tok
):
    mock_get.side_effect = [
        _json_resp(
            {
                "items": [
                    {
                        "id": "UC123",
                        "snippet": {"title": "Money History Lab"},
                        "statistics": {
                            "subscriberCount": "25",
                            "viewCount": "900",
                            "videoCount": "1",
                        },
                        "contentDetails": {"relatedPlaylists": {}},
                    }
                ]
            }
        ),
        _json_resp({"error": {"code": 403, "message": "insufficientPermissions"}}, status_code=403),
    ]

    rep = fetch_channel_quality_report(
        client_id="cid", client_secret="csec", refresh_token="rtok"
    )

    assert rep["status"] == "ok"
    assert rep["analytics_api_status"] == "scope_missing_or_forbidden"
    assert "youtube_oauth_helper.py" in rep["analytics_note"]
    assert rep["channel"]["subscribers"] == 25


@patch("app.youtube_intel.session.get")
def test_mine_audience_gaps_extracts_questions_and_tolerates_disabled_comments(mock_get):
    mock_get.side_effect = [
        _json_resp(
            {
                "items": [
                    {
                        "snippet": {
                            "totalReplyCount": 14,
                            "topLevelComment": {
                                "snippet": {
                                    "textDisplay": "What about Richard Cantillon who shorted John Law right before the crash?",
                                    "likeCount": 420,
                                    "publishedAt": "2025-07-01T00:00:00Z",
                                }
                            },
                        }
                    },
                    {
                        "snippet": {
                            "totalReplyCount": 2,
                            "topLevelComment": {
                                "snippet": {
                                    "textDisplay": "Incredible pacing and visual storytelling from start to finish.",
                                    "likeCount": 85,
                                    "publishedAt": "2025-07-02T00:00:00Z",
                                }
                            },
                        }
                    },
                ]
            }
        ),
        _json_resp({"error": {"code": 403, "message": "commentsDisabled"}}, status_code=403),
    ]

    res = mine_audience_gaps(["9FXYUMNH8CQ", "vid_disabled"], api_key="fake-yt-key")
    assert res["status"] == "ok"
    assert res["videos_scanned"] == 1
    assert res["skipped_videos"] == ["vid_disabled"]
    assert len(res["audience_gaps"]) == 1
    assert "Cantillon" in res["audience_gaps"][0]["text"]
    assert len(res["praise_signals"]) == 1


def test_ab_packaging_variants_flag_cliche_clones_and_avoid_title_repetition():
    competitors = [
        "The Mississippi Bubble: How One Gambler Broke France",
        "France's Economic Collapse: John Law's Mississippi Bubble Explained",
    ]
    clone_check = check_title_originality(
        "Mississippi Bubble: How One Gambler Broke France", competitors
    )
    assert clone_check["is_cliche_clone"] is True

    variants = build_ab_packaging_variants(
        actor="John Law",
        event_or_mechanism="Banque Royale",
        stake="France",
        shock_stat="3 Billion Livres",
        competitor_titles=competitors,
    )
    assert len(variants) == 3
    for v in variants:
        assert v["thumbnail_repeats_title"] is False
        assert 2 <= v["thumbnail_word_count"] <= 4
        assert v["originality"]["is_cliche_clone"] is False


def test_next_high_rpm_publish_slot_handles_est_and_edt_for_youtube_schedule():
    # Dec 9, 2026 (Wednesday, EST = UTC-5) -> next preferred day is Thursday Dec 10 at 13:00 EST = 18:00 UTC
    winter = next_high_rpm_publish_slot(datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc))
    assert winter["publish_at_utc"] == "2026-12-10T18:00:00Z"
    assert winter["youtube_status_payload"]["privacyStatus"] == "private"
    assert winter["youtube_status_payload"]["publishAt"] == "2026-12-10T18:00:00Z"

    # Jul 1, 2026 (Wednesday, EDT = UTC-4) -> Thursday Jul 2 at 13:00 EDT = 17:00 UTC
    summer = next_high_rpm_publish_slot(datetime(2026, 7, 1, 10, 0, tzinfo=timezone.utc))
    assert summer["publish_at_utc"] == "2026-07-02T17:00:00Z"
