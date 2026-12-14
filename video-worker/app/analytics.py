from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.http_client import session
from app.performance_ledger import record_metrics
from app.publish_log import load_recent_entries
from app.publishers.youtube import get_access_token as get_youtube_access_token

YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
GRAPH_API_BASE = "https://graph.facebook.com/v19.0"
X_TWEET_URL = "https://api.x.com/2/tweets/{tweet_id}"
LINKEDIN_SHARE_STATS_URL = (
    "https://api.linkedin.com/rest/organizationalEntityShareStatistics"
)

# Ham metrik alanları platforma göre değişiyor; hangi alanların "ölçüm" sayıldığı
# burada tutuluyor ki deftere boş satır yazılmasın.
_MEASURED_FIELDS = ("views", "plays", "likes", "comments", "shares", "saved")


def build_weekly_report(
    log_path: str,
    youtube_creds: dict,
    meta_creds: dict,
    media_dir: str | None = None,
    x_creds: dict | None = None,
    linkedin_creds: dict | None = None,
    pinterest_creds: dict | None = None,
    tiktok_creds: dict | None = None,
) -> str:
    since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    entries = load_recent_entries(log_path, since_iso=since)

    if not entries:
        return "Son 7 günde yayınlanan video yok."

    # Defter yolu: yayın kaydının yanında tutuluyor (çağıran ayrıca yol vermezse).
    ledger_dir = media_dir or str(Path(log_path).parent)

    lines = [f"📊 Haftalık Rapor ({len(entries)} video)\n"]
    for entry in entries:
        # job_id, üretim kaydıyla tek birleştirme anahtarı (bkz. app/provenance.py).
        job_id = entry.get("job_id") or "—"
        lines.append(f"🎬 {entry['title']}")
        lines.append(f"  İş: {job_id}")
        platforms = entry.get("platforms", {})
        _common = {
            "job_id": entry.get("job_id") or "",
            "topic": entry.get("topic") or "",
            "title": entry.get("title") or "",
            "hook": entry.get("hook") or "",
        }

        youtube = platforms.get("youtube")
        if youtube and youtube.get("status") == "success":
            try:
                stats = _fetch_youtube_stats(youtube["video_id"], youtube_creds)
                _persist(ledger_dir, _common, "youtube", stats)
                lines.append(
                    f"  YouTube: {stats.get('views', '?')} views, "
                    f"{stats.get('likes', '?')} likes, {stats.get('comments', '?')} comments"
                )
            except Exception:
                lines.append("  YouTube: veriler alınamadı")

        instagram = platforms.get("instagram")
        if instagram and instagram.get("status") == "success":
            try:
                stats = _fetch_instagram_stats(instagram["media_id"], meta_creds)
                _persist(ledger_dir, _common, "instagram", stats)
                lines.append(
                    f"  Instagram: {stats.get('plays', '?')} plays, "
                    f"{stats.get('likes', '?')} likes, {stats.get('comments', '?')} comments"
                )
            except Exception:
                lines.append("  Instagram: veriler alınamadı")

        facebook = platforms.get("facebook")
        if facebook and facebook.get("status") == "success":
            try:
                stats = _fetch_facebook_stats(facebook["video_id"], meta_creds)
                _persist(ledger_dir, _common, "facebook", stats)
                lines.append(f"  Facebook: {stats.get('views', '?')} views")
            except Exception:
                lines.append("  Facebook: veriler alınamadı")

        tiktok = platforms.get("tiktok")
        if tiktok and tiktok.get("status") == "success":
            # Yayın API'si yalnızca `publish_id` döndürür; video kimliği ve
            # istatistikler ayrı Display API (`video.list`, `video.list` kapsamı)
            # gerektirir. Eşleşme yalnızca başlık TEK anlamlıysa yapılır;
            # aksi halde tahmin etmek yerine satır metriksiz kalır.
            stats = _try_platform_stats(
                ledger_dir, _common, "tiktok",
                {"publish_id": tiktok.get("publish_id"), "title": entry.get("title") or ""},
                _fetch_tiktok_stats, tiktok_creds,
            )
            if stats:
                lines.append(
                    f"  TikTok: {stats.get('views', '?')} views, "
                    f"{stats.get('likes', '?')} likes, {stats.get('comments', '?')} comments"
                )
            else:
                lines.append(
                    f"  TikTok: {tiktok.get('privacy_level')} — istatistik için "
                    "TikTok uygulamasını kontrol edin (Display API kapsamı yok)"
                )

        x = platforms.get("x")
        if x and x.get("status") == "success":
            stats = _try_platform_stats(
                ledger_dir, _common, "x", x.get("tweet_id"), 
                _fetch_x_stats, x_creds,
            )
            if stats:
                lines.append(
                    f"  X: {stats.get('views', '?')} views, "
                    f"{stats.get('likes', '?')} likes, {stats.get('comments', '?')} replies"
                )
            else:
                lines.append(f"  X: {x.get('url', '?')} — {x.get('tweet_id', '?')} tweet")

        linkedin = platforms.get("linkedin")
        if linkedin and linkedin.get("status") == "success":
            stats = _try_platform_stats(
                ledger_dir, _common, "linkedin", linkedin.get("post_id"), 
                _fetch_linkedin_stats, linkedin_creds,
            )
            if stats:
                lines.append(
                    f"  LinkedIn: {stats.get('views', '?')} impressions, "
                    f"{stats.get('likes', '?')} likes, {stats.get('comments', '?')} comments"
                )
            else:
                lines.append(
                    f"  LinkedIn: {linkedin.get('post_id', '?')} — Profesyonel içerik"
                )

        pinterest = platforms.get("pinterest")
        if pinterest and pinterest.get("status") == "success":
            stats = _try_platform_stats(
                ledger_dir, _common, "pinterest", pinterest.get("pin_id"),
                _fetch_pinterest_stats, pinterest_creds,
            )
            if stats:
                lines.append(
                    f"  Pinterest: {stats.get('views', '?')} views, "
                    f"{stats.get('saved', '?')} saves"
                )
            else:
                lines.append(
                    f"  Pinterest: {pinterest.get('pin_id', '?')} ? video pin"
                )

        lines.append("")

    return "\n".join(lines)


def _persist(
    media_dir: str,
    common: dict,
    platform: str,
    stats: dict,
) -> None:
    """Ölçülen metrikleri deftere yazar; boş ölçüm yazmaz.

    Defter yazımı raporun kendisini asla düşürmemeli: okuma/yazma hatası
    yutuluyor. Rapor insan içindir, defter makine içindir — biri diğerini
    engellememeli.
    """
    if not stats or not any(stats.get(f) is not None for f in _MEASURED_FIELDS):
        return
    try:
        record_metrics(media_dir, platform=platform, metrics=stats, **common)
    except Exception:
        pass


def _try_platform_stats(
    media_dir: str,
    common: dict,
    platform: str,
    identity,
    fetcher,
    creds: dict | None,
) -> dict:
    """Kimlik + kimlik bilgisi varsa metrikleri çeker ve deftere yazar; yoksa {}.

    Raporu asla düşürmez: bir platformun analitik kapsamı yoksa (ör. LinkedIn
    kuruluş sayfası yerine kişisel profil) satır "veri yok" olarak kalır.
    """
    if not identity or not creds:
        return {}
    try:
        stats = fetcher(identity, creds)
    except Exception:
        return {}
    if stats:
        _persist(media_dir, common, platform, stats)
    return stats or {}


def _fetch_youtube_stats(video_id: str, creds: dict) -> dict:

    access_token = get_youtube_access_token(
        creds["client_id"], creds["client_secret"], creds["refresh_token"]
    )
    response = session.get(
        YOUTUBE_VIDEOS_URL,
        params={"part": "statistics", "id": video_id},
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
    )
    response.raise_for_status()
    items = response.json().get("items", [])
    if not items:
        return {}
    stats = items[0]["statistics"]
    return {
        "views": stats.get("viewCount", "0"),
        "likes": stats.get("likeCount", "0"),
        "comments": stats.get("commentCount", "0"),
    }


def _fetch_instagram_stats(media_id: str, creds: dict) -> dict:
    response = session.get(
        f"{GRAPH_API_BASE}/{media_id}/insights",
        params={
            "metric": "plays,likes,comments,shares,saved",
            "access_token": creds["page_access_token"],
        },
        timeout=30,
    )
    response.raise_for_status()
    result = {}
    for item in response.json().get("data", []):
        values = item.get("values", [])
        if values:
            result[item["name"]] = values[0].get("value", 0)
    return result


def _fetch_facebook_stats(video_id: str, creds: dict) -> dict:
    response = session.get(
        f"{GRAPH_API_BASE}/{video_id}",
        params={"fields": "views", "access_token": creds["page_access_token"]},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def _fetch_x_stats(tweet_id: str, creds: dict) -> dict:
    """X: tweet `public_metrics` (owner/app token ile impression dahil).

    Not: `impression_count` yalnızca tweet sahibinin kimliğiyle döner; farklı
    bir token 0/eksik verirse satır yine de diğer metriklerle yazılır.
    """
    from app.publishers.x import _get_access_token

    access_token = _get_access_token(
        creds["client_id"], creds["client_secret"], creds["refresh_token"]
    )
    response = session.get(
        X_TWEET_URL.format(tweet_id=tweet_id),
        params={"tweet.fields": "public_metrics"},
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
    )
    response.raise_for_status()
    metrics = (response.json().get("data") or {}).get("public_metrics") or {}
    if not metrics:
        return {}
    return {
        "views": metrics.get("impression_count", "0"),
        "likes": metrics.get("like_count", "0"),
        "comments": metrics.get("reply_count", "0"),
        "shares": metrics.get("retweet_count", "0"),
        "saved": metrics.get("bookmark_count", "0"),
    }


def _linkedin_share_urn(post_id: str) -> str:
    """Post URN'ini istatistik API'sinin beklediği share URN'ine çevirir.

    `urn:li:ugcPost:<id>` ve `urn:li:share:<id>` aynı sayısal kimliği paylaşır;
    istatistik ucu paylaşım (share) URN'i ister.
    """
    if post_id.startswith("urn:li:share:"):
        return post_id
    if post_id.startswith("urn:li:ugcPost:"):
        return f"urn:li:share:{post_id.rsplit(':', 1)[-1]}"
    return post_id


def _fetch_linkedin_stats(post_id: str, creds: dict) -> dict:
    """LinkedIn: `organizationalEntityShareStatistics` (kuruluş veya kişi URN).

    `r_organization_social` (kuruluş) veya `r_member_social` (kişi) kapsamı
    gerekir. Kapsam yoksa API 403 döner ve çağıran "veri yok" satırı yazar.
    """
    from app.publishers.linkedin import _get_access_token

    author_urn = str(creds.get("author_urn") or "")
    if not author_urn:
        return {}
    access_token = _get_access_token(
        creds["client_id"], creds["client_secret"], creds["refresh_token"]
    )
    response = session.get(
        LINKEDIN_SHARE_STATS_URL,
        params={
            "q": "organizationalEntity",
            "organizationalEntity": author_urn,
            "shares": f"List({_linkedin_share_urn(post_id)})",
        },
        headers={
            "Authorization": f"Bearer {access_token}",
            "LinkedIn-Version": "202409",
        },
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json() or {}
    elements = payload.get("elements") or []
    if not elements:
        return {}
    totals = elements[0].get("totalShareStatistics") or {}
    if not totals:
        return {}
    return {
        "views": totals.get("impressionCount", "0"),
        "likes": totals.get("likeCount", "0"),
        "comments": totals.get("commentCount", "0"),
        "shares": totals.get("shareCount", "0"),
    }


PINTEREST_PIN_ANALYTICS_URL = "https://api.pinterest.com/v5/pins/{pin_id}/analytics"
_PINTEREST_METRIC_TYPES = "IMPRESSION,SAVE,PIN_CLICK,OUTBOUND_CLICK,VIDEO_MRC_VIEW"


def _fetch_pinterest_stats(pin_id: str, creds: dict) -> dict:
    """Pinterest: pin analytics (son 7 g?n, g?nl?k metrikler toplan?r).

    `pins:read` (ve analitik) kapsam? gerekir. Video pin'lerde ger?ek izlenme
    `VIDEO_MRC_VIEW` alan?ndad?r; yoksa g?sterim (IMPRESSION) kullan?l?r.
    """
    from app.publishers.pinterest import _get_access_token

    access_token = _get_access_token(
        creds["client_id"], creds["client_secret"], creds["refresh_token"]
    )
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=7)
    response = session.get(
        PINTEREST_PIN_ANALYTICS_URL.format(pin_id=pin_id),
        params={
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "metric_types": _PINTEREST_METRIC_TYPES,
        },
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json() or {}
    bucket = payload.get("all") or {}
    daily = bucket.get("daily_metrics") or []
    totals: dict[str, int] = {}
    for day in daily:
        # API s?r?mleri aras?nda g?nl?k metrikler ya do?rudan g?n nesnesinde
        # ya da `metrics` alt?nda geliyor; ikisini de kabul et.
        metrics = (day or {}).get("metrics") if isinstance(day, dict) else None
        source = metrics if isinstance(metrics, dict) else (day or {})
        for key, value in source.items():
            if isinstance(value, (int, float)):
                totals[key] = totals.get(key, 0) + int(value)
    if not totals:
        summary = bucket.get("summary_metrics")
        if isinstance(summary, dict):
            totals = {
                k: int(v) for k, v in summary.items() if isinstance(v, (int, float))
            }
    if not totals:
        return {}
    views = totals.get("VIDEO_MRC_VIEW") or totals.get("IMPRESSION")
    return {
        "views": views if views is not None else 0,
        "saved": totals.get("SAVE", 0),
        "shares": totals.get("OUTBOUND_CLICK", 0),
        "impressions": totals.get("IMPRESSION", 0),
    }


TIKTOK_VIDEO_LIST_URL = "https://open.tiktokapis.com/v2/video/list/"
_TIKTOK_VIDEO_FIELDS = (
    "id,title,view_count,like_count,comment_count,share_count,create_time"
)


def _normalize_title(value: str) -> str:
    return " ".join((value or "").casefold().split())


def _fetch_tiktok_stats(identity: dict, creds: dict) -> dict:
    """TikTok: Display API `video.list` üzerinden başlık eşleşmesi.

    `publish_id` ile `video_id` arasında belgelenmiş bir eşleme yok. Bu yüzden
    son videolar çekilir ve yalnızca başlık TEK bir videoyla birebir eşleşirse
    metrik döndürülür. 0 veya >1 eşleşme = bilinmiyor (tahmin yok).
    """
    from app.publishers.tiktok import _refresh_access_token

    title = _normalize_title(str((identity or {}).get("title") or ""))
    if not title:
        return {}
    access_token = _refresh_access_token(
        creds["client_key"], creds["client_secret"], creds["token_path"]
    )
    response = session.post(
        TIKTOK_VIDEO_LIST_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json={"max_count": 20},
        params={"fields": _TIKTOK_VIDEO_FIELDS},
        timeout=30,
    )
    response.raise_for_status()
    videos = ((response.json() or {}).get("data") or {}).get("videos") or []
    matches = [
        v for v in videos
        if isinstance(v, dict) and _normalize_title(str(v.get("title") or "")) == title
    ]
    if len(matches) != 1:
        return {}
    video = matches[0]
    return {
        "views": video.get("view_count", "0"),
        "likes": video.get("like_count", "0"),
        "comments": video.get("comment_count", "0"),
        "shares": video.get("share_count", "0"),
    }
