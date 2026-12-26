"""Data collector for Dragobrat: Open-Meteo, snih.info webcams, public TG channels."""

from __future__ import annotations

import email.utils
import html
import io
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageFilter, ImageStat

from .config import (
    ELEVATION_BASE_M,
    ELEVATION_TOP_M,
    FORECAST_DAYS,
    LATITUDE,
    LONGITUDE,
    NEWS_KEYWORDS,
    PAST_DAYS,
    TELEGRAM_CHANNELS,
    TIMEZONE,
    WEBCAMS,
)

KYIV_TZ = ZoneInfo(TIMEZONE)
USER_AGENT = "Mozilla/5.0 (compatible; DragobratSnowTracker/1.0)"

HOURLY_FIELDS = [
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation",
    "rain",
    "snowfall",
    "snow_depth",
    "weather_code",
    "cloud_cover",
    "cloud_cover_low",
    "visibility",
    "wind_speed_10m",
    "wind_gusts_10m",
    "freezing_level_height",
]


def _http_get(url: str, timeout: int = 15) -> tuple[bytes, dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.read(), headers


def fetch_open_meteo(elevation_m: int) -> tuple[dict[str, Any], datetime | None]:
    """Fetch hourly weather history + forecast from Open-Meteo for a given elevation."""
    params = urllib.parse.urlencode(
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "elevation": elevation_m,
            "hourly": ",".join(HOURLY_FIELDS),
            "past_days": PAST_DAYS,
            "forecast_days": FORECAST_DAYS,
            "timezone": TIMEZONE,
        }
    )
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    raw, headers = _http_get(url, timeout=20)
    data = json.loads(raw.decode("utf-8"))

    server_utc: datetime | None = None
    if "date" in headers:
        try:
            server_utc = email.utils.parsedate_to_datetime(headers["date"])
            if server_utc.tzinfo is None:
                server_utc = server_utc.replace(tzinfo=timezone.utc)
        except Exception:
            server_utc = None

    return data, server_utc


def analyze_webcam_frame(img_bytes: bytes, is_daylight: bool) -> dict[str, Any]:
    """Estimate visual fog / whiteout from webcam frame contrast during daylight."""
    try:
        im = Image.open(io.BytesIO(img_bytes)).convert("L")
        w, h = im.size
        # Crop out top/bottom 12% (timestamps, logos, snow immediately under camera)
        crop = im.crop((int(w * 0.05), int(h * 0.12), int(w * 0.95), int(h * 0.85)))
        crop = crop.resize((320, 180))

        stat = ImageStat.Stat(crop)
        mean_luma = stat.mean[0]
        std_luma = stat.stddev[0]

        edges = crop.filter(ImageFilter.FIND_EDGES)
        edge_mean = ImageStat.Stat(edges).mean[0]

        if not is_daylight or mean_luma < 45:
            status = "night"
            label = "Ніч / темно"
            whiteout_likely = False
        elif mean_luma >= 120 and std_luma < 26 and edge_mean < 10:
            status = "milk"
            label = "Молоко (туман)"
            whiteout_likely = True
        elif mean_luma >= 105 and std_luma < 38 and edge_mean < 16:
            status = "haze"
            label = "Туман / димка"
            whiteout_likely = False
        else:
            status = "clear"
            label = "Є видимість"
            whiteout_likely = False

        return {
            "width": w,
            "height": h,
            "mean_luma": round(mean_luma, 1),
            "std_luma": round(std_luma, 1),
            "edge_mean": round(edge_mean, 1),
            "visual_status": status,
            "visual_label": label,
            "whiteout_likely": whiteout_likely,
        }
    except Exception as exc:
        return {
            "visual_status": "error",
            "visual_label": "Немає аналізу",
            "whiteout_likely": False,
            "error": str(exc),
        }


def fetch_webcams(cams_dir: Path, now_kyiv: datetime) -> list[dict[str, Any]]:
    """Download latest snapshots for configured Dragobrat webcams."""
    cams_dir.mkdir(parents=True, exist_ok=True)
    # Winter daylight window in Ukrainian Carpathians (~08:00 to 16:30 Kyiv)
    is_daylight = 8 <= now_kyiv.hour <= 16
    results: list[dict[str, Any]] = []

    for cam in WEBCAMS:
        entry = dict(cam)
        local_rel = f"cams/{cam['slug']}.jpg"
        local_path = cams_dir / f"{cam['slug']}.jpg"
        try:
            img_bytes, _ = _http_get(cam["url"], timeout=12)
            if len(img_bytes) < 3000:
                raise ValueError(f"Snapshot too small ({len(img_bytes)} bytes)")
            local_path.write_bytes(img_bytes)
            analysis = analyze_webcam_frame(img_bytes, is_daylight=is_daylight)
            entry.update(
                {
                    "ok": True,
                    "local_path": local_rel,
                    "size_bytes": len(img_bytes),
                    "fetched_at": now_kyiv.isoformat(),
                    **analysis,
                }
            )
        except Exception as exc:
            entry.update(
                {
                    "ok": False,
                    "local_path": local_rel if local_path.exists() else None,
                    "visual_status": "offline",
                    "visual_label": "Камера недоступна",
                    "whiteout_likely": False,
                    "error": str(exc),
                }
            )
        results.append(entry)
    return results


def _tag_post(text: str) -> list[str]:
    low = text.lower()
    tags: list[str] = []
    if any(k in low for k in ("витяг", "підйомник", "мультиліфт", "бугель", "крісло", "запустили", "працює")):
        tags.append("Витяги")
    if any(k in low for k in ("лід", "лед", "бетон", "кірк")):
        tags.append("Лід")
    if any(k in low for k in ("пухляк", "пух", "сніг", "снег", "замело")):
        tags.append("Сніг")
    if any(k in low for k in ("туман", "молоко", "видим")):
        tags.append("Туман")
    if "ратрак" in low:
        tags.append("Ратрак")
    if "лавин" in low:
        tags.append("Лавини")
    return tags


def fetch_telegram_news(limit: int = 10) -> list[dict[str, Any]]:
    """Scrape recent posts from public Telegram channels via t.me/s/."""
    posts: list[dict[str, Any]] = []
    post_re = re.compile(r'data-post="([^"]+)"')
    text_re = re.compile(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>', re.S)
    date_re = re.compile(r'datetime="([^"]+)"')

    for ch in TELEGRAM_CHANNELS:
        handle = ch["handle"]
        url = f"https://t.me/s/{handle}"
        try:
            raw, _ = _http_get(url, timeout=12)
            page = raw.decode("utf-8", errors="ignore")
        except Exception:
            continue

        for block in page.split('class="tgme_widget_message_wrap')[1:]:
            pm = post_re.search(block)
            tm = text_re.search(block)
            dm = date_re.search(block)
            if not pm or not tm or not dm:
                continue

            post_id = pm.group(1)
            raw_html = tm.group(1)
            dt_str = dm.group(1)

            text = re.sub(r"<br\s*/?>", "\n", raw_html)
            text = re.sub(r"<[^>]+>", " ", text)
            text = html.unescape(text)
            text = re.sub(r"[ \t]+", " ", text)
            text = re.sub(r"\n{2,}", "\n", text).strip()
            if not text or len(text) < 8:
                continue

            low = text.lower()
            # For general snih_official channel, keep only Dragobrat-related posts
            if handle != "drahobrat_insider" and "драгобрат" not in low and "стіг" not in low and "жандарм" not in low:
                continue

            try:
                dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00")).astimezone(KYIV_TZ)
                iso_kyiv = dt.isoformat()
                display_date = dt.strftime("%d.%m %H:%M")
            except Exception:
                iso_kyiv = dt_str
                display_date = dt_str[:16]

            tags = _tag_post(text)
            is_relevant = bool(tags) or any(k in low for k in NEWS_KEYWORDS)
            posts.append(
                {
                    "id": post_id,
                    "channel": handle,
                    "channel_title": ch["title"],
                    "url": f"https://t.me/{post_id}",
                    "datetime": iso_kyiv,
                    "display_date": display_date,
                    "text": text[:360] + ("…" if len(text) > 360 else ""),
                    "tags": tags,
                    "relevant": is_relevant,
                }
            )

    posts.sort(key=lambda p: p["datetime"], reverse=True)
    return posts[:limit]


def collect_all(cams_dir: Path) -> dict[str, Any]:
    """Collect weather (base + top), webcams, and public channel posts."""
    base_weather, server_utc_1 = fetch_open_meteo(ELEVATION_BASE_M)
    top_weather, server_utc_2 = fetch_open_meteo(ELEVATION_TOP_M)

    # Prefer HTTP server UTC clock so results stay accurate even on a machine with drifted system time
    now_utc = server_utc_1 or server_utc_2 or datetime.now(timezone.utc)
    now_kyiv = now_utc.astimezone(KYIV_TZ)

    webcams = fetch_webcams(cams_dir=cams_dir, now_kyiv=now_kyiv)
    news = fetch_telegram_news(limit=12)

    return {
        "collected_at_utc": now_utc.isoformat(),
        "collected_at_kyiv": now_kyiv.isoformat(),
        "weather": {
            "base_1350": base_weather,
            "top_1700": top_weather,
        },
        "webcams": webcams,
        "news": news,
    }
