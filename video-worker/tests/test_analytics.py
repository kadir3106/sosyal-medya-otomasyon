import json
from datetime import datetime, timezone
from unittest.mock import patch, Mock

import requests

from app.analytics import build_weekly_report


def _resp(json_data):
    resp = Mock()
    resp.raise_for_status = Mock()
    resp.json.return_value = json_data
    return resp


def test_build_weekly_report_returns_message_when_no_entries(tmp_path):
    log_path = tmp_path / "log.json"

    report = build_weekly_report(
        str(log_path),
        youtube_creds={"client_id": "c", "client_secret": "s", "refresh_token": "r"},
        meta_creds={"page_access_token": "t"},
    )

    assert report == "Son 7 günde yayınlanan video yok."


@patch("app.analytics.session.get")
@patch("app.analytics.get_youtube_access_token", return_value="yt-access-tok")
def test_build_weekly_report_includes_platform_stats(mock_token, mock_get, tmp_path):
    log_path = tmp_path / "log.json"
    log_path.write_text(
        json.dumps(
            [
                {
                    "published_at": datetime.now(timezone.utc).isoformat(),
                    "title": "Why Flamingos Stand on One Leg",
                    "platforms": {
                        "youtube": {
                            "platform": "youtube", "status": "success", "video_id": "yt1"
                        },
                        "instagram": {
                            "platform": "instagram", "status": "success", "media_id": "ig1"
                        },
                        "facebook": {
                            "platform": "facebook", "status": "success", "video_id": "fb1"
                        },
                        "tiktok": {
                            "platform": "tiktok", "status": "success",
                            "publish_id": "tt1", "privacy_level": "SELF_ONLY",
                        },
                    },
                }
            ]
        ),
        encoding="utf-8",
    )

    mock_get.side_effect = [
        _resp(
            {"items": [{"statistics": {"viewCount": "1000", "likeCount": "50", "commentCount": "5"}}]}
        ),
        _resp({"data": [{"name": "plays", "values": [{"value": 200}]}]}),
        _resp({"id": "fb1", "views": 75}),
    ]

    report = build_weekly_report(
        str(log_path),
        youtube_creds={"client_id": "c", "client_secret": "s", "refresh_token": "r"},
        meta_creds={"page_access_token": "t"},
    )

    assert "Why Flamingos Stand on One Leg" in report
    assert "1000 views" in report
    assert "200 plays" in report
    assert "TikTok" in report


@patch("app.analytics.session.get")
@patch("app.analytics.get_youtube_access_token", return_value="yt-access-tok")
def test_build_weekly_report_isolates_one_platform_failure(
    mock_token, mock_get, tmp_path
):
    log_path = tmp_path / "log.json"
    log_path.write_text(
        json.dumps(
            [
                {
                    "published_at": datetime.now(timezone.utc).isoformat(),
                    "title": "Why Flamingos Stand on One Leg",
                    "platforms": {
                        "youtube": {
                            "platform": "youtube", "status": "success", "video_id": "yt1"
                        },
                        "instagram": {
                            "platform": "instagram", "status": "success", "media_id": "ig1"
                        },
                        "facebook": {
                            "platform": "facebook", "status": "success", "video_id": "fb1"
                        },
                    },
                }
            ]
        ),
        encoding="utf-8",
    )

    def get_side_effect(url, **kwargs):
        if "youtube" in url or "googleapis" in url:
            raise requests.exceptions.HTTPError("rate limited")
        if "insights" in url:
            return _resp({"data": [{"name": "plays", "values": [{"value": 200}]}]})
        return _resp({"id": "fb1", "views": 75})

    mock_get.side_effect = get_side_effect

    report = build_weekly_report(
        str(log_path),
        youtube_creds={"client_id": "c", "client_secret": "s", "refresh_token": "r"},
        meta_creds={"page_access_token": "t"},
    )

    assert "Why Flamingos Stand on One Leg" in report
    assert "YouTube: veriler alınamadı" in report
    assert "200 plays" in report
    assert "75" in report


def _write_entry(tmp_path, platforms):
    log_path = tmp_path / "log.json"
    log_path.write_text(
        json.dumps(
            [
                {
                    "published_at": datetime.now(timezone.utc).isoformat(),
                    "title": "T",
                    "job_id": "j1",
                    "topic": "Uzay",
                    "hook": "H",
                    "platforms": platforms,
                }
            ]
        ),
        encoding="utf-8",
    )
    return str(log_path)


@patch("app.publishers.linkedin._get_access_token", return_value="li-token")
@patch("app.publishers.x._get_access_token", return_value="x-token")
@patch("app.analytics.session.get")
def test_weekly_report_collects_x_and_linkedin_metrics(
    mock_get, mock_x_token, mock_li_token, tmp_path
):
    log_path = _write_entry(
        tmp_path,
        {
            "x": {"platform": "x", "status": "success", "tweet_id": "tw1"},
            "linkedin": {
                "platform": "linkedin", "status": "success",
                "post_id": "urn:li:share:123",
            },
        },
    )

    def get_side_effect(url, **kwargs):
        if "api.x.com" in url:
            return _resp(
                {
                    "data": {
                        "public_metrics": {
                            "impression_count": 500,
                            "like_count": 12,
                            "reply_count": 3,
                            "retweet_count": 4,
                            "bookmark_count": 1,
                        }
                    }
                }
            )
        return _resp(
            {
                "elements": [
                    {
                        "totalShareStatistics": {
                            "impressionCount": 900,
                            "likeCount": 20,
                            "commentCount": 2,
                            "shareCount": 5,
                        }
                    }
                ]
            }
        )

    mock_get.side_effect = get_side_effect

    report = build_weekly_report(
        log_path,
        youtube_creds={},
        meta_creds={},
        media_dir=str(tmp_path),
        x_creds={"client_id": "c", "client_secret": "s", "refresh_token": "r"},
        linkedin_creds={
            "client_id": "c", "client_secret": "s", "refresh_token": "r",
            "author_urn": "urn:li:organization:9",
        },
    )

    assert "500 views" in report
    assert "900 impressions" in report
    from app import performance_ledger as pl

    rows = {r["platform"]: r for r in pl.load_metrics(tmp_path)}
    assert rows["x"]["metrics"]["views"] == 500
    assert rows["linkedin"]["metrics"]["likes"] == 20


def test_weekly_report_skips_x_and_linkedin_without_credentials(tmp_path):
    log_path = _write_entry(
        tmp_path,
        {
            "x": {"platform": "x", "status": "success", "tweet_id": "tw1"},
            "linkedin": {
                "platform": "linkedin", "status": "success",
                "post_id": "urn:li:share:123",
            },
        },
    )

    with patch("app.analytics.session.get") as mock_get:
        report = build_weekly_report(
            log_path, youtube_creds={}, meta_creds={}, media_dir=str(tmp_path)
        )

    assert not mock_get.called
    assert "tw1" in report
    assert "urn:li:share:123" in report

@patch("app.publishers.pinterest._get_access_token", return_value="pin-token")
@patch("app.analytics.session.get")
def test_weekly_report_collects_pinterest_metrics(mock_get, mock_token, tmp_path):
    log_path = _write_entry(
        tmp_path,
        {
            "pinterest": {
                "platform": "pinterest", "status": "success",
                "pin_id": "pin1",
            },
        },
    )
    mock_get.return_value = _resp(
        {
            "all": {
                "daily_metrics": [
                    {"date": "2026-11-01", "metrics": {"IMPRESSION": 40, "SAVE": 2, "VIDEO_MRC_VIEW": 300}},
                    {"date": "2026-11-02", "metrics": {"IMPRESSION": 60, "SAVE": 3, "VIDEO_MRC_VIEW": 200}},
                ]
            }
        }
    )

    report = build_weekly_report(
        log_path,
        youtube_creds={},
        meta_creds={},
        media_dir=str(tmp_path),
        pinterest_creds={
            "client_id": "c", "client_secret": "s", "refresh_token": "r",
        },
    )

    assert "500 views" in report
    assert "5 saves" in report
    from app import performance_ledger as pl

    row = pl.load_metrics(tmp_path)[0]
    assert row["platform"] == "pinterest"
    assert row["metrics"]["views"] == 500
    assert row["metrics"]["saved"] == 5


@patch("app.publishers.pinterest._get_access_token", return_value="pin-token")
@patch("app.analytics.session.get")
def test_pinterest_falls_back_to_summary_metrics(mock_get, mock_token, tmp_path):
    log_path = _write_entry(
        tmp_path,
        {"pinterest": {"platform": "pinterest", "status": "success", "pin_id": "pin1"}},
    )
    mock_get.return_value = _resp(
        {"all": {"daily_metrics": [], "summary_metrics": {"IMPRESSION": 70, "SAVE": 1}}}
    )

    report = build_weekly_report(
        log_path,
        youtube_creds={},
        meta_creds={},
        media_dir=str(tmp_path),
        pinterest_creds={"client_id": "c", "client_secret": "s", "refresh_token": "r"},
    )

    assert "70 views" in report


def test_weekly_report_skips_pinterest_without_credentials(tmp_path):
    log_path = _write_entry(
        tmp_path,
        {"pinterest": {"platform": "pinterest", "status": "success", "pin_id": "pin1"}},
    )

    with patch("app.analytics.session.get") as mock_get:
        report = build_weekly_report(
            log_path, youtube_creds={}, meta_creds={}, media_dir=str(tmp_path)
        )

    assert not mock_get.called
    assert "pin1" in report

@patch("app.publishers.tiktok._refresh_access_token", return_value="tt-token")
@patch("app.analytics.session.post")
def test_weekly_report_collects_tiktok_metrics(mock_post, mock_token, tmp_path):
    log_path = _write_entry(
        tmp_path,
        {"tiktok": {"platform": "tiktok", "status": "success", "publish_id": "p1"}},
    )
    mock_post.return_value = _resp(
        {
            "data": {
                "videos": [
                    {"id": "v1", "title": "T", "view_count": 400, "like_count": 7,
                     "comment_count": 2, "share_count": 1},
                ]
            }
        }
    )

    report = build_weekly_report(
        log_path,
        youtube_creds={},
        meta_creds={},
        media_dir=str(tmp_path),
        tiktok_creds={
            "client_key": "k", "client_secret": "s", "token_path": str(tmp_path / "tok.json"),
        },
    )

    assert "400 views" in report
    from app import performance_ledger as pl

    row = pl.load_metrics(tmp_path)[0]
    assert row["platform"] == "tiktok"
    assert row["metrics"]["views"] == 400


@patch("app.publishers.tiktok._refresh_access_token", return_value="tt-token")
@patch("app.analytics.session.post")
def test_tiktok_ambiguous_title_is_not_guessed(mock_post, mock_token, tmp_path):
    log_path = _write_entry(
        tmp_path,
        {"tiktok": {"platform": "tiktok", "status": "success", "publish_id": "p1"}},
    )
    mock_post.return_value = _resp(
        {
            "data": {
                "videos": [
                    {"id": "v1", "title": "T", "view_count": 10},
                    {"id": "v2", "title": "T", "view_count": 20},
                ]
            }
        }
    )

    report = build_weekly_report(
        log_path,
        youtube_creds={},
        meta_creds={},
        media_dir=str(tmp_path),
        tiktok_creds={
            "client_key": "k", "client_secret": "s", "token_path": str(tmp_path / "tok.json"),
        },
    )

    assert "Display API kapsam" in report
    from app import performance_ledger as pl

    assert pl.load_metrics(tmp_path) == []


def test_weekly_report_skips_tiktok_without_credentials(tmp_path):
    log_path = _write_entry(
        tmp_path,
        {"tiktok": {"platform": "tiktok", "status": "success", "publish_id": "p1",
                    "privacy_level": "PUBLIC_TO_EVERYONE"}},
    )

    with patch("app.analytics.session.post") as mock_post:
        report = build_weekly_report(
            log_path, youtube_creds={}, meta_creds={}, media_dir=str(tmp_path)
        )

    assert not mock_post.called
    assert "PUBLIC_TO_EVERYONE" in report
