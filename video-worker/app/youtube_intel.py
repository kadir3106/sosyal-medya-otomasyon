"""YouTube niche/competitor outlier scanner & own-channel quality analytics.

1. Niche & Outlier Intelligence (Data API v3 via YOUTUBE_API_KEY, no OAuth):
   - Searches candidate documentary topics, batch-fetches video durations/views
     and channel subscriber counts, computes outlier ratios (views / subscribers)
     and daily velocity, and classifies saturation vs opportunity gaps.
2. Channel Quality & YPP 8,000h Tracker (Data API v3 + YouTube Analytics API v2):
   - Combines channel subscriber/upload stats with real retention/watch-time
     metrics (estimatedMinutesWatched, averageViewDuration, averageViewPercentage,
     net subscribers) and tracks progress toward the Feb 1, 2027 YPP threshold
     (8,000 watch hours + 1,000 subscribers). Degrades cleanly on HTTP 403 if
     the current OAuth token lacks `yt-analytics.readonly`.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.config import config
from app.http_client import session
from app.publishers.youtube import get_access_token

YT_DATA_BASE = "https://www.googleapis.com/youtube/v3"
YT_ANALYTICS_REPORTS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"

YPP_TARGET_SUBSCRIBERS = 1_000
YPP_TARGET_WATCH_HOURS = 8_000.0  # Feb 1, 2027 YPP long-form threshold

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


def parse_iso8601_duration(raw: str | None) -> int:
    """Convert YouTube ISO-8601 duration (e.g. 'PT22M15S') to integer seconds."""
    if not raw or not isinstance(raw, str):
        return 0
    match = _ISO_DURATION_RE.match(raw.strip().upper())
    if not match or raw.strip().upper() in ("P", "PT"):
        return 0
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def _age_days(published_at: str | None, *, now: datetime | None = None) -> float:
    if not published_at:
        return 1.0
    ref = now or datetime.now(timezone.utc)
    try:
        dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(1.0, (ref - dt).total_seconds() / 86400.0)
    except ValueError:
        return 1.0


def _classify_opportunity(
    *,
    top_views: int,
    over_1m_views: int,
    over_1m_and_long: int,
    small_channel_outliers: int,
) -> str:
    if top_views < 100_000 and small_channel_outliers == 0:
        return "low_demand"
    if over_1m_and_long >= 4 or over_1m_views >= 7:
        return "saturated"
    if (top_views >= 500_000 or small_channel_outliers >= 1) and over_1m_and_long <= 2:
        return "high_opportunity"
    return "moderate"


def analyze_niche_outliers(
    query: str,
    *,
    api_key: str | None = None,
    max_results: int = 20,
    min_duration_sec: int = 0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Scan YouTube for `query` and compute competitor outlier & saturation metrics."""
    clean_query = (query or "").strip()
    if not clean_query:
        return {"status": "error", "error": "empty_query", "query": ""}

    key = (api_key if api_key is not None else config.YOUTUBE_API_KEY or "").strip()
    if not key:
        return {
            "status": "error",
            "error": "missing_youtube_api_key",
            "query": clean_query,
        }

    limit = max(1, min(int(max_results), 50))
    search_resp = session.get(
        f"{YT_DATA_BASE}/search",
        params={
            "part": "snippet",
            "type": "video",
            "q": clean_query,
            "maxResults": limit,
            "relevanceLanguage": "en",
            "key": key,
        },
        timeout=20,
    )
    search_resp.raise_for_status()
    search_items = search_resp.json().get("items") or []

    video_ids: list[str] = []
    for item in search_items:
        vid = (item.get("id") or {}).get("videoId")
        if vid and vid not in video_ids:
            video_ids.append(vid)

    if not video_ids:
        return {
            "status": "ok",
            "query": clean_query,
            "summary": {
                "total_results": 0,
                "over_1m_views": 0,
                "long_form_20m_plus": 0,
                "over_1m_and_long": 0,
                "small_channel_outliers": 0,
                "median_duration_min": 0.0,
                "max_outlier_ratio": 0.0,
                "opportunity": "low_demand",
            },
            "videos": [],
            "top_outliers": [],
        }

    vids_resp = session.get(
        f"{YT_DATA_BASE}/videos",
        params={
            "part": "snippet,contentDetails,statistics",
            "id": ",".join(video_ids),
            "key": key,
        },
        timeout=20,
    )
    vids_resp.raise_for_status()
    raw_videos = vids_resp.json().get("items") or []

    channel_ids: list[str] = []
    for v in raw_videos:
        cid = (v.get("snippet") or {}).get("channelId")
        if cid and cid not in channel_ids:
            channel_ids.append(cid)

    channels_by_id: dict[str, dict[str, int]] = {}
    if channel_ids:
        ch_resp = session.get(
            f"{YT_DATA_BASE}/channels",
            params={
                "part": "statistics",
                "id": ",".join(channel_ids[:50]),
                "key": key,
            },
            timeout=20,
        )
        ch_resp.raise_for_status()
        for ch in ch_resp.json().get("items") or []:
            st = ch.get("statistics") or {}
            channels_by_id[ch["id"]] = {
                "subscribers": int(st.get("subscriberCount") or 0),
                "channel_views": int(st.get("viewCount") or 0),
                "channel_videos": int(st.get("videoCount") or 0),
            }

    videos: list[dict[str, Any]] = []
    for v in raw_videos:
        snippet = v.get("snippet") or {}
        stats = v.get("statistics") or {}
        details = v.get("contentDetails") or {}

        duration_sec = parse_iso8601_duration(details.get("duration"))
        if min_duration_sec > 0 and duration_sec < min_duration_sec:
            continue

        views = int(stats.get("viewCount") or 0)
        likes = int(stats.get("likeCount") or 0)
        comments = int(stats.get("commentCount") or 0)
        cid = snippet.get("channelId") or ""
        ch_meta = channels_by_id.get(cid, {})
        subs = int(ch_meta.get("subscribers") or 0)
        published_at = snippet.get("publishedAt") or ""
        days_old = _age_days(published_at, now=now)

        # ponytail: floor denominator at 100 subs so hidden/0-sub channels stay bounded
        outlier_ratio = round(views / max(subs, 100), 2)
        views_per_day = round(views / days_old, 1)
        engagement_rate = round((likes + comments) / views, 4) if views > 0 else 0.0
        is_small_outlier = subs < 250_000 and outlier_ratio >= 3.0 and views >= 50_000

        videos.append(
            {
                "video_id": v.get("id") or "",
                "title": snippet.get("title") or "",
                "channel_id": cid,
                "channel_title": snippet.get("channelTitle") or "",
                "subscribers": subs,
                "views": views,
                "likes": likes,
                "comments": comments,
                "duration_sec": duration_sec,
                "duration_min": round(duration_sec / 60.0, 1),
                "published_at": published_at,
                "outlier_ratio": outlier_ratio,
                "views_per_day": views_per_day,
                "engagement_rate": engagement_rate,
                "is_small_channel_outlier": is_small_outlier,
                "url": f"https://www.youtube.com/watch?v={v.get('id') or ''}",
            }
        )

    videos.sort(key=lambda item: item["views"], reverse=True)
    top_outliers = sorted(
        videos,
        key=lambda item: (
            item["is_small_channel_outlier"],
            item["views"] >= 10_000,
            item["outlier_ratio"],
        ),
        reverse=True,
    )[:5]

    over_1m = sum(1 for item in videos if item["views"] >= 1_000_000)
    long_20m = sum(1 for item in videos if item["duration_sec"] >= 1200)
    over_1m_long = sum(
        1 for item in videos if item["views"] >= 1_000_000 and item["duration_sec"] >= 1200
    )
    small_outliers = sum(1 for item in videos if item["is_small_channel_outlier"])
    durations_min = [item["duration_min"] for item in videos]
    median_min = round(float(statistics.median(durations_min)), 1) if durations_min else 0.0
    top_views = videos[0]["views"] if videos else 0
    max_outlier = top_outliers[0]["outlier_ratio"] if top_outliers else 0.0

    opportunity = _classify_opportunity(
        top_views=top_views,
        over_1m_views=over_1m,
        over_1m_and_long=over_1m_long,
        small_channel_outliers=small_outliers,
    )

    return {
        "status": "ok",
        "query": clean_query,
        "summary": {
            "total_results": len(videos),
            "top_views": top_views,
            "over_1m_views": over_1m,
            "long_form_20m_plus": long_20m,
            "over_1m_and_long": over_1m_long,
            "small_channel_outliers": small_outliers,
            "median_duration_min": median_min,
            "max_outlier_ratio": max_outlier,
            "opportunity": opportunity,
        },
        "videos": videos,
        "top_outliers": top_outliers,
    }


_OPPORTUNITY_RANK = {
    "high_opportunity": 3,
    "moderate": 2,
    "saturated": 1,
    "low_demand": 0,
}


def compare_niche_topics(
    topics: list[str],
    *,
    api_key: str | None = None,
    max_results: int = 15,
    min_duration_sec: int = 360,
) -> list[dict[str, Any]]:
    """Evaluate and rank multiple documentary topic candidates by gap & outlier upside."""
    reports: list[dict[str, Any]] = []
    for topic in topics:
        if not (topic or "").strip():
            continue
        rep = analyze_niche_outliers(
            topic,
            api_key=api_key,
            max_results=max_results,
            min_duration_sec=min_duration_sec,
        )
        reports.append(rep)

    def _sort_key(rep: dict[str, Any]) -> tuple[int, int, float]:
        s = rep.get("summary") or {}
        return (
            _OPPORTUNITY_RANK.get(s.get("opportunity", ""), -1),
            int(s.get("small_channel_outliers") or 0),
            float(s.get("max_outlier_ratio") or 0.0),
        )

    reports.sort(key=_sort_key, reverse=True)
    return reports


def _retention_tier(avg_view_pct: float, avg_view_sec: float) -> str:
    if avg_view_pct >= 40.0 or avg_view_sec >= 300.0:
        return "strong"
    if avg_view_pct >= 25.0 or avg_view_sec >= 120.0:
        return "average"
    return "weak_hook"


def _query_yt_analytics(access_token: str, params: dict[str, Any]) -> dict[str, Any]:
    resp = session.get(
        YT_ANALYTICS_REPORTS_URL,
        params=params,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()


def _rows_to_dicts(payload: dict[str, Any]) -> list[dict[str, Any]]:
    headers = [h.get("name", "") for h in (payload.get("columnHeaders") or [])]
    rows = payload.get("rows") or []
    return [dict(zip(headers, row)) for row in rows if len(row) == len(headers)]


def fetch_channel_quality_report(
    *,
    days: int = 28,
    client_id: str | None = None,
    client_secret: str | None = None,
    refresh_token: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Fetch own-channel views, retention quality, net subs, and 8,000h YPP progress."""
    cid = (client_id if client_id is not None else config.YOUTUBE_CLIENT_ID or "").strip()
    csec = (
        client_secret if client_secret is not None else config.YOUTUBE_CLIENT_SECRET or ""
    ).strip()
    rtok = (
        refresh_token if refresh_token is not None else config.YOUTUBE_REFRESH_TOKEN or ""
    ).strip()

    if not (cid and csec and rtok):
        return {"status": "error", "error": "missing_youtube_oauth_credentials"}

    access_token = get_access_token(cid, csec, rtok)
    auth_headers = {"Authorization": f"Bearer {access_token}"}

    # 1. Data API v3 channel overview + latest uploads
    ch_resp = session.get(
        f"{YT_DATA_BASE}/channels",
        params={"part": "snippet,statistics,contentDetails", "mine": "true"},
        headers=auth_headers,
        timeout=15,
    )
    ch_resp.raise_for_status()
    items = ch_resp.json().get("items") or []
    if not items:
        return {"status": "error", "error": "channel_not_found"}

    ch_item = items[0]
    ch_stats = ch_item.get("statistics") or {}
    ch_snippet = ch_item.get("snippet") or {}
    subscribers = int(ch_stats.get("subscriberCount") or 0)
    channel_info = {
        "channel_id": ch_item.get("id") or "",
        "title": ch_snippet.get("title") or "",
        "custom_url": ch_snippet.get("customUrl") or "",
        "subscribers": subscribers,
        "total_views": int(ch_stats.get("viewCount") or 0),
        "total_videos": int(ch_stats.get("videoCount") or 0),
    }

    title_by_id: dict[str, dict[str, Any]] = {}
    uploads_id = (
        ((ch_item.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
        or ""
    )
    if uploads_id:
        pl_resp = session.get(
            f"{YT_DATA_BASE}/playlistItems",
            params={"part": "snippet", "playlistId": uploads_id, "maxResults": 25},
            headers=auth_headers,
            timeout=15,
        )
        if pl_resp.status_code == 200:
            vids = [
                ((it.get("snippet") or {}).get("resourceId") or {}).get("videoId")
                for it in (pl_resp.json().get("items") or [])
            ]
            vids = [v for v in vids if v]
            if vids:
                v_resp = session.get(
                    f"{YT_DATA_BASE}/videos",
                    params={
                        "part": "snippet,contentDetails,statistics",
                        "id": ",".join(vids),
                    },
                    headers=auth_headers,
                    timeout=15,
                )
                if v_resp.status_code == 200:
                    for v in v_resp.json().get("items") or []:
                        sn = v.get("snippet") or {}
                        st = v.get("statistics") or {}
                        cd = v.get("contentDetails") or {}
                        title_by_id[v["id"]] = {
                            "title": sn.get("title") or "",
                            "published_at": sn.get("publishedAt") or "",
                            "duration_sec": parse_iso8601_duration(cd.get("duration")),
                            "views": int(st.get("viewCount") or 0),
                            "likes": int(st.get("likeCount") or 0),
                            "comments": int(st.get("commentCount") or 0),
                        }

    # 2. YouTube Analytics API v2 (365-day YPP watch hours + window video retention)
    end_day = today or datetime.now(timezone.utc).date()
    start_window = (end_day - timedelta(days=max(1, int(days)))).isoformat()
    start_365 = (end_day - timedelta(days=365)).isoformat()
    end_iso = end_day.isoformat()

    analytics_status = "ok"
    analytics_note = ""
    watch_hours_365 = 0.0
    window_summary: dict[str, Any] = {}
    video_quality: list[dict[str, Any]] = []

    try:
        ypp_raw = _query_yt_analytics(
            access_token,
            {
                "ids": "channel==MINE",
                "startDate": start_365,
                "endDate": end_iso,
                "metrics": (
                    "views,estimatedMinutesWatched,averageViewDuration,"
                    "averageViewPercentage,subscribersGained,subscribersLost"
                ),
            },
        )
        ypp_rows = _rows_to_dicts(ypp_raw)
        if ypp_rows:
            r0 = ypp_rows[0]
            mins_365 = float(r0.get("estimatedMinutesWatched") or 0.0)
            watch_hours_365 = round(mins_365 / 60.0, 2)
            window_summary = {
                "views_365d": int(r0.get("views") or 0),
                "watch_hours_365d": watch_hours_365,
                "avg_view_duration_sec": round(float(r0.get("averageViewDuration") or 0.0), 1),
                "avg_view_percentage": round(float(r0.get("averageViewPercentage") or 0.0), 2),
                "net_subscribers_365d": int(r0.get("subscribersGained") or 0)
                - int(r0.get("subscribersLost") or 0),
            }

        per_vid_raw = _query_yt_analytics(
            access_token,
            {
                "ids": "channel==MINE",
                "startDate": start_window,
                "endDate": end_iso,
                "dimensions": "video",
                "maxResults": 20,
                "sort": "-estimatedMinutesWatched",
                "metrics": (
                    "views,estimatedMinutesWatched,averageViewDuration,"
                    "averageViewPercentage,likes,subscribersGained"
                ),
            },
        )
        for row in _rows_to_dicts(per_vid_raw):
            vid = str(row.get("video") or "")
            meta = title_by_id.get(vid, {})
            avg_sec = round(float(row.get("averageViewDuration") or 0.0), 1)
            avg_pct = round(float(row.get("averageViewPercentage") or 0.0), 2)
            mins = float(row.get("estimatedMinutesWatched") or 0.0)
            video_quality.append(
                {
                    "video_id": vid,
                    "title": meta.get("title") or vid,
                    "duration_sec": meta.get("duration_sec") or 0,
                    "views": int(row.get("views") or 0),
                    "watch_hours": round(mins / 60.0, 2),
                    "avg_view_duration_sec": avg_sec,
                    "avg_view_percentage": avg_pct,
                    "likes": int(row.get("likes") or 0),
                    "subscribers_gained": int(row.get("subscribersGained") or 0),
                    "quality_tier": _retention_tier(avg_pct, avg_sec),
                }
            )
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        if code in (401, 403):
            analytics_status = "scope_missing_or_forbidden"
            analytics_note = (
                "OAuth token lacks yt-analytics.readonly; re-run "
                "python scripts/youtube_oauth_helper.py to enable retention & watch-hour reports."
            )
        else:
            analytics_status = "unavailable"
            analytics_note = str(exc)

        for vid, meta in title_by_id.items():
            video_quality.append(
                {
                    "video_id": vid,
                    "title": meta.get("title") or vid,
                    "duration_sec": meta.get("duration_sec") or 0,
                    "views": meta.get("views") or 0,
                    "likes": meta.get("likes") or 0,
                    "comments": meta.get("comments") or 0,
                    "quality_tier": "unmeasured",
                }
            )

    ypp_progress = {
        "target_subscribers": YPP_TARGET_SUBSCRIBERS,
        "current_subscribers": subscribers,
        "subscribers_pct": round(min(100.0, subscribers / YPP_TARGET_SUBSCRIBERS * 100.0), 2),
        "target_watch_hours_365d": YPP_TARGET_WATCH_HOURS,
        "current_watch_hours_365d": watch_hours_365,
        "watch_hours_pct": round(
            min(100.0, watch_hours_365 / YPP_TARGET_WATCH_HOURS * 100.0), 2
        ),
        "watch_hours_remaining": round(max(0.0, YPP_TARGET_WATCH_HOURS - watch_hours_365), 2),
    }

    return {
        "status": "ok",
        "analytics_api_status": analytics_status,
        "analytics_note": analytics_note,
        "window_days": max(1, int(days)),
        "channel": channel_info,
        "ypp_2027_progress": ypp_progress,
        "summary": window_summary,
        "videos": video_quality,
    }


_GAP_PATTERNS = re.compile(
    r"(\?|\bwhat about\b|\bwhy didn't\b|\bwhy did\b|\bhow did\b|\bwish you\b|"
    r"\bnext video\b|\bcover\b|\bdo a video on\b|\bpart 2\b|\bsouth sea\b|"
    r"\bcantillon\b|\btulip\b|\brothschild\b|\bcentral bank\b|\binflation\b)",
    re.IGNORECASE,
)

_STOPWORDS = frozenset(
    {
        "the", "a", "an", "of", "to", "in", "for", "and", "or", "on", "at",
        "by", "with", "from", "into", "that", "this", "it", "is", "was", "how",
        "why", "what", "who", "one", "first",
    }
)


def mine_audience_gaps(
    video_ids: list[str],
    *,
    api_key: str | None = None,
    max_comments_per_video: int = 50,
) -> dict[str, Any]:
    """Mine top-liked viewer comments on competitor videos to uncover unanswered angles."""
    clean_ids = [v.strip() for v in (video_ids or []) if (v or "").strip()]
    if not clean_ids:
        return {"status": "error", "error": "empty_video_ids"}

    key = (api_key if api_key is not None else config.YOUTUBE_API_KEY or "").strip()
    if not key:
        return {"status": "error", "error": "missing_youtube_api_key"}

    per_vid = max(1, min(int(max_comments_per_video), 100))
    questions_and_requests: list[dict[str, Any]] = []
    praise_signals: list[dict[str, Any]] = []
    skipped_videos: list[str] = []

    for vid in clean_ids[:10]:
        resp = session.get(
            f"{YT_DATA_BASE}/commentThreads",
            params={
                "part": "snippet",
                "videoId": vid,
                "maxResults": per_vid,
                "order": "relevance",
                "textFormat": "plainText",
                "key": key,
            },
            timeout=20,
        )
        if resp.status_code in (403, 404):
            # Comments disabled or video unavailable — skip without failing batch
            skipped_videos.append(vid)
            continue
        resp.raise_for_status()

        for item in resp.json().get("items") or []:
            top = (((item.get("snippet") or {}).get("topLevelComment") or {}).get("snippet")) or {}
            text = " ".join(str(top.get("textDisplay") or "").split())
            if len(text) < 15:
                continue
            likes = int(top.get("likeCount") or 0)
            replies = int((item.get("snippet") or {}).get("totalReplyCount") or 0)
            entry = {
                "video_id": vid,
                "text": text[:360],
                "likes": likes,
                "replies": replies,
                "published_at": str(top.get("publishedAt") or ""),
            }
            if _GAP_PATTERNS.search(text):
                questions_and_requests.append(entry)
            elif likes >= 10:
                praise_signals.append(entry)

    questions_and_requests.sort(key=lambda c: (c["likes"], c["replies"]), reverse=True)
    praise_signals.sort(key=lambda c: c["likes"], reverse=True)

    return {
        "status": "ok",
        "videos_scanned": len(clean_ids[:10]) - len(skipped_videos),
        "skipped_videos": skipped_videos,
        "audience_gaps": questions_and_requests[:20],
        "praise_signals": praise_signals[:10],
    }


def _content_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (title or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def check_title_originality(
    candidate_title: str,
    competitor_titles: list[str],
) -> dict[str, Any]:
    """Detect cliché overlap against existing competitor titles in the same niche."""
    cand_tokens = _content_tokens(candidate_title)
    if not cand_tokens or not competitor_titles:
        return {"max_similarity": 0.0, "closest_competitor": "", "is_cliche_clone": False}

    best_sim = 0.0
    closest = ""
    for comp in competitor_titles:
        comp_tokens = _content_tokens(comp)
        if not comp_tokens:
            continue
        union = cand_tokens | comp_tokens
        sim = len(cand_tokens & comp_tokens) / float(len(union))
        if sim > best_sim:
            best_sim = sim
            closest = comp

    return {
        "max_similarity": round(best_sim, 3),
        "closest_competitor": closest,
        "is_cliche_clone": best_sim >= 0.55,
    }


def build_ab_packaging_variants(
    *,
    actor: str,
    event_or_mechanism: str,
    stake: str,
    shock_stat: str,
    competitor_titles: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Build 3 distinct Title + Thumbnail A/B/C test variants for YouTube Test & Compare.

    Enforces research rules:
    - 3 distinct psychological angles (crime/fugitive, mechanism/paradox, scale/collapse).
    - Thumbnail text is 2-4 words of tension and does NOT repeat the title verbatim.
    - Scores originality against `competitor_titles` so dead AI-slop titles are flagged.
    """
    comp = list(competitor_titles or [])
    raw_variants = [
        {
            "variant": "A",
            "angle": "fugitive_scandal",
            "title": f"The Fugitive Who Replaced {stake}'s Gold With Ink",
            "thumbnail_text": "WANTED. THEN CROWNED.",
            "visual_brief": f"High-contrast archival portrait of {actor} + red wax fugitive seal",
        },
        {
            "variant": "B",
            "angle": "mechanism_paradox",
            "title": f"Why {stake} Let {actor} Print {shock_stat}",
            "thumbnail_text": "BACKED BY NOTHING.",
            "visual_brief": f"3D angled archival paper note + glowing {event_or_mechanism} crash line",
        },
        {
            "variant": "C",
            "angle": "catastrophic_collapse",
            "title": f"{actor}: Inside History's First Paper Money Crash",
            "thumbnail_text": "HE PRINTED EVERYTHING.",
            "visual_brief": f"Dark portrait of {actor} split against collapsing share chart",
        },
    ]

    enriched: list[dict[str, Any]] = []
    for item in raw_variants:
        orig = check_title_originality(item["title"], comp)
        thumb_words = item["thumbnail_text"].split()
        title_lower = item["title"].lower()
        repeats_title = item["thumbnail_text"].lower().rstrip(".!?") in title_lower
        enriched.append(
            {
                **item,
                "title_char_count": len(item["title"]),
                "thumbnail_word_count": len(thumb_words),
                "thumbnail_repeats_title": repeats_title,
                "originality": orig,
            }
        )

    # Rank cleanest non-clone variants first
    enriched.sort(
        key=lambda v: (
            not v["originality"]["is_cliche_clone"],
            not v["thumbnail_repeats_title"],
            -v["originality"]["max_similarity"],
        ),
        reverse=True,
    )
    return enriched


def _us_eastern_utc_offset_hours(utc_dt: datetime) -> int:
    """Pure-stdlib US Eastern offset (-4 EDT / -5 EST) — works on Windows without tzdata."""
    year = utc_dt.year
    # 2nd Sunday in March at 07:00 UTC (02:00 EST)
    march_first = date(year, 3, 1)
    first_sun_march = 1 + ((6 - march_first.weekday()) % 7)
    dst_start = datetime(year, 3, first_sun_march + 7, 7, 0, tzinfo=timezone.utc)
    # 1st Sunday in November at 06:00 UTC (02:00 EDT)
    nov_first = date(year, 11, 1)
    first_sun_nov = 1 + ((6 - nov_first.weekday()) % 7)
    dst_end = datetime(year, 11, first_sun_nov, 6, 0, tzinfo=timezone.utc)
    return -4 if dst_start <= utc_dt < dst_end else -5


def next_high_rpm_publish_slot(
    now: datetime | None = None,
    *,
    preferred_weekdays: tuple[int, ...] = (1, 3, 5, 6),  # Tue, Thu, Sat, Sun
    target_us_eastern_hour: int = 13,  # 13:00 ET = 18:00 UK = 20:00/21:00 Istanbul
    min_lead_hours: float = 2.0,
) -> dict[str, Any]:
    """Compute next US/UK overlap prime-time slot for YouTube `status.publishAt`.

    YouTube requires `privacyStatus='private'` together with ISO-8601 UTC `publishAt`
    to schedule an automatic public premiere/release.
    """
    ref = now or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    else:
        ref = ref.astimezone(timezone.utc)

    earliest = ref + timedelta(hours=max(0.5, float(min_lead_hours)))
    days_allowed = set(preferred_weekdays) or {0, 1, 2, 3, 4, 5, 6}

    for day_offset in range(0, 15):
        cand_date = (earliest + timedelta(days=day_offset)).date()
        probe_noon = datetime(cand_date.year, cand_date.month, cand_date.day, 17, 0, tzinfo=timezone.utc)
        et_offset = _us_eastern_utc_offset_hours(probe_noon)
        utc_hour = (int(target_us_eastern_hour) - et_offset) % 24
        slot_utc = datetime(
            cand_date.year, cand_date.month, cand_date.day, utc_hour, 0, 0, tzinfo=timezone.utc
        )
        if slot_utc < earliest:
            continue
        et_local = slot_utc + timedelta(hours=et_offset)
        if et_local.weekday() not in days_allowed:
            continue

        ist_local = slot_utc + timedelta(hours=3)  # Europe/Istanbul is permanent UTC+3
        publish_at_iso = slot_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "publish_at_utc": publish_at_iso,
            "us_eastern_local": et_local.strftime("%Y-%m-%d %H:%M") + (" EDT" if et_offset == -4 else " EST"),
            "istanbul_local": ist_local.strftime("%Y-%m-%d %H:%M TRT"),
            "youtube_status_payload": {
                "privacyStatus": "private",
                "publishAt": publish_at_iso,
                "selfDeclaredMadeForKids": False,
            },
        }

    fallback = (earliest + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
    iso = fallback.strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "publish_at_utc": iso,
        "youtube_status_payload": {
            "privacyStatus": "private",
            "publishAt": iso,
            "selfDeclaredMadeForKids": False,
        },
    }


def _main() -> None:
    parser = argparse.ArgumentParser(description="YouTube niche outlier & channel quality tool")
    parser.add_argument("--niche", help="Analyze a single niche/topic query")
    parser.add_argument("--compare", nargs="+", help="Compare multiple topic queries")
    parser.add_argument("--channel", action="store_true", help="Fetch own-channel quality report")
    parser.add_argument("--comments", nargs="+", help="Mine viewer gap comments from video IDs")
    parser.add_argument("--next-slot", action="store_true", help="Compute next US/UK high-RPM publishAt slot")
    parser.add_argument("--min-duration", type=int, default=360, help="Min video duration (sec)")
    args = parser.parse_args()

    out: Any
    if args.niche:
        out = analyze_niche_outliers(args.niche, min_duration_sec=args.min_duration)
    elif args.compare:
        out = compare_niche_topics(args.compare, min_duration_sec=args.min_duration)
    elif args.channel:
        out = fetch_channel_quality_report()
    elif args.comments:
        out = mine_audience_gaps(args.comments)
    elif args.next_slot:
        out = next_high_rpm_publish_slot()
    else:
        parser.error("Specify --niche, --compare, --channel, --comments, or --next-slot")
        return

    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _main()
