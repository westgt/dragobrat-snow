"""Data collector for Dragobrat: Open-Meteo, freshness-checked snih.info webcams, public TG channels."""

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
    WEBCAM_MAX_AGE_HOURS,
    WEBCAMS,
)

KYIV_TZ = ZoneInfo(TIMEZONE)
USER_AGENT = "Mozilla/5.0 (compatible; DragobratSnowTracker/3.0)"

HOURLY_FIELDS = [
    "temperature_2m",
    "apparent_temperature",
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
    "wind_direction_10m",
    "wind_gusts_10m",
    "shortwave_radiation",
    "freezing_level_height",
]


def _http_get(url: str, timeout: int = 15) -> tuple[bytes, dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.read(), headers


def _parse_http_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _human_age_ua(age_hours: float) -> str:
    if age_hours < 0.08:
        return "щойно"
    if age_hours < 1.0:
        mins = max(1, int(round(age_hours * 60)))
        return f"{mins} хв тому"
    if age_hours < 24.0:
        hrs = int(round(age_hours))
        return f"{hrs} год тому"
    days = int(round(age_hours / 24.0))
    return f"{days} дн тому"


def fetch_open_meteo(elevation_m: int) -> tuple[dict[str, Any], datetime | None]:
    """Fetch hourly + daily weather history (14d) & forecast (10d) from Open-Meteo for a given elevation."""
    params = urllib.parse.urlencode(
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "elevation": elevation_m,
            "hourly": ",".join(HOURLY_FIELDS),
            "daily": "sunrise,sunset",
            "past_days": PAST_DAYS,
            "forecast_days": FORECAST_DAYS,
            "timezone": TIMEZONE,
        }
    )
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    raw, headers = _http_get(url, timeout=20)
    data = json.loads(raw.decode("utf-8"))
    server_utc = _parse_http_dt(headers.get("date"))
    return data, server_utc


def analyze_webcam_frame(img_bytes: bytes, is_daylight: bool) -> dict[str, Any]:
    """Estimate visual fog / whiteout and daylight snow cover from webcam frame."""
    try:
        rgb = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        w, h = rgb.size
        im = rgb.convert("L")
        crop = im.crop((int(w * 0.05), int(h * 0.12), int(w * 0.95), int(h * 0.85)))
        crop = crop.resize((320, 180))

        stat = ImageStat.Stat(crop)
        mean_luma = stat.mean[0]
        std_luma = stat.stddev[0]

        edges = crop.filter(ImageFilter.FIND_EDGES)
        edge_mean = ImageStat.Stat(edges).mean[0]

        # Estimate snow pixel ratio on the lower slope portion (y 40%..90%) during daylight
        snow_cover_pct: float | None = None
        if is_daylight and mean_luma >= 45:
            slope_hsv = rgb.crop((int(w * 0.05), int(h * 0.40), int(w * 0.95), int(h * 0.90))).resize((160, 90)).convert("HSV")
            px = list(slope_hsv.getdata())
            snow_px = sum(1 for (_h, s, v) in px if v >= 125 and s <= 55)
            snow_cover_pct = round((snow_px / max(1, len(px))) * 100.0, 1)

        if not is_daylight or mean_luma < 45:
            status = "night"
            label = "Ніч"
            whiteout_likely = False
        elif mean_luma >= 120 and std_luma < 26 and edge_mean < 10:
            status = "milk"
            label = "Молоко"
            whiteout_likely = True
        elif mean_luma >= 105 and std_luma < 38 and edge_mean < 16:
            status = "haze"
            label = "Димка"
            whiteout_likely = False
        else:
            status = "clear"
            label = "Видно"
            whiteout_likely = False

        return {
            "width": w,
            "height": h,
            "mean_luma": round(mean_luma, 1),
            "std_luma": round(std_luma, 1),
            "edge_mean": round(edge_mean, 1),
            "snow_cover_pct": snow_cover_pct,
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


def fetch_webcams(cams_dir: Path, now_utc: datetime) -> list[dict[str, Any]]:
    """Download snapshots and strictly check HTTP Last-Modified freshness to filter out summer/stale cams."""
    cams_dir.mkdir(parents=True, exist_ok=True)
    now_kyiv = now_utc.astimezone(KYIV_TZ)
    is_daylight = 8 <= now_kyiv.hour <= 16
    results: list[dict[str, Any]] = []

    for cam in WEBCAMS:
        entry = dict(cam)
        local_rel = f"cams/{cam['slug']}.jpg"
        local_path = cams_dir / f"{cam['slug']}.jpg"
        try:
            img_bytes, headers = _http_get(cam["url"], timeout=12)
            if len(img_bytes) < 3000:
                raise ValueError(f"Snapshot too small ({len(img_bytes)} bytes)")

            lm_utc = _parse_http_dt(headers.get("last-modified"))
            if lm_utc is not None:
                age_hours = max(0.0, (now_utc - lm_utc).total_seconds() / 3600.0)
                lm_kyiv = lm_utc.astimezone(KYIV_TZ)
                captured_at = lm_kyiv.strftime("%d.%m %H:%M")
                captured_time = lm_kyiv.strftime("%H:%M")
                captured_date = lm_kyiv.strftime("%d.%m.%Y")
                is_fresh = age_hours <= WEBCAM_MAX_AGE_HOURS
                age_label = _human_age_ua(age_hours)
            else:
                age_hours = 999.0
                captured_at = "невідомо"
                captured_time = "?"
                captured_date = "невідомо"
                is_fresh = False
                age_label = "дата невідома"

            if is_fresh:
                local_path.write_bytes(img_bytes)
                analysis = analyze_webcam_frame(img_bytes, is_daylight=is_daylight)
                entry.update(
                    {
                        "ok": True,
                        "is_fresh": True,
                        "local_path": local_rel,
                        "size_bytes": len(img_bytes),
                        "captured_at": captured_at,
                        "captured_time": captured_time,
                        "captured_date": captured_date,
                        "age_hours": round(age_hours, 2),
                        "age_label": age_label,
                        "fetched_at": now_kyiv.isoformat(),
                        **analysis,
                    }
                )
            else:
                # Remove old stale image if left over from an earlier version
                if local_path.exists():
                    local_path.unlink(missing_ok=True)
                entry.update(
                    {
                        "ok": False,
                        "is_fresh": False,
                        "local_path": None,
                        "captured_at": captured_at,
                        "captured_time": captured_time,
                        "captured_date": captured_date,
                        "age_hours": round(age_hours, 1),
                        "age_label": age_label,
                        "visual_status": "stale",
                        "visual_label": f"Архів ({captured_date})",
                        "whiteout_likely": False,
                    }
                )
        except Exception as exc:
            entry.update(
                {
                    "ok": False,
                    "is_fresh": False,
                    "local_path": None,
                    "captured_at": "офлайн",
                    "captured_time": "—",
                    "captured_date": "офлайн",
                    "age_hours": 999.0,
                    "age_label": "офлайн",
                    "visual_status": "offline",
                    "visual_label": "Камера офлайн",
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
    """Collect weather (base + top), freshness-verified webcams, and public channel posts."""
    base_weather, server_utc_1 = fetch_open_meteo(ELEVATION_BASE_M)
    top_weather, server_utc_2 = fetch_open_meteo(ELEVATION_TOP_M)

    now_utc = server_utc_1 or server_utc_2 or datetime.now(timezone.utc)
    now_kyiv = now_utc.astimezone(KYIV_TZ)

    webcams = fetch_webcams(cams_dir=cams_dir, now_utc=now_utc)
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
