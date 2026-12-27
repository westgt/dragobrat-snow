"""Data collector for Dragobrat: Open-Meteo, freshness-checked snih.info webcams,
Smart Night Mode daylight cache, 72h timelapse archiver, and public TG channels with local media."""

from __future__ import annotations

import email.utils
import html
import io
import json
import re
import statistics
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageFilter, ImageOps, ImageStat

from .config import (
    DAYLIGHT_SUN_MARGIN_MINUTES,
    ELEVATION_BASE_M,
    ELEVATION_TOP_M,
    FORECAST_DAYS,
    LATITUDE,
    LONGITUDE,
    NEWS_KEYWORDS,
    NIGHT_DARK_LUMA_THRESHOLD,
    PAST_DAYS,
    SNOW_CONFIRM_MIN_CAMS,
    SNOW_CONFIRM_OFF_PCT,
    SNOW_CONFIRM_ON_PCT,
    TELEGRAM_CHANNELS,
    TIMELAPSE_CAMS,
    TIMELAPSE_MAX_FRAMES,
    TIMELAPSE_MAX_HOURS,
    TIMELAPSE_MIN_GAP_MINUTES,
    UPDATE_INTERVAL_HOURS,
    TIMEZONE,
    WEBCAM_FRESH_CAL_HOURS,
    WEBCAM_MAX_AGE_HOURS,
    WEBCAMS,
)

KYIV_TZ = ZoneInfo(TIMEZONE)
USER_AGENT = "Mozilla/5.0 (compatible; DragobratSnowTracker/7.0)"
WEEKDAYS_SHORT_UA = ["пн", "вт", "ср", "чт", "пт", "сб", "нд"]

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


def _parse_iso_utc(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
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


def _fmt_kyiv_short(dt_utc: datetime) -> str:
    kyiv = dt_utc.astimezone(KYIV_TZ)
    wd = WEEKDAYS_SHORT_UA[kyiv.weekday()]
    return f"{wd} {kyiv.strftime('%H:%M')}"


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


def compute_daylight_info(weather_data: dict[str, Any], now_utc: datetime) -> dict[str, Any]:
    """Compute real daylight state using Open-Meteo daily sunrise/sunset (Kyiv aware datetimes)."""
    now_kyiv = now_utc.astimezone(KYIV_TZ)
    today_iso = now_kyiv.strftime("%Y-%m-%d")
    daily = (weather_data or {}).get("daily") or {}
    times = daily.get("time") or []
    sunrises = daily.get("sunrise") or []
    sunsets = daily.get("sunset") or []

    sun_windows: list[dict[str, Any]] = []
    today_sr: datetime | None = None
    today_ss: datetime | None = None

    for i, d_str in enumerate(times):
        sr_raw = sunrises[i] if i < len(sunrises) else None
        ss_raw = sunsets[i] if i < len(sunsets) else None
        if not sr_raw or not ss_raw:
            continue
        try:
            sr_kyiv = datetime.fromisoformat(sr_raw).replace(tzinfo=KYIV_TZ)
            ss_kyiv = datetime.fromisoformat(ss_raw).replace(tzinfo=KYIV_TZ)
        except Exception:
            continue
        sun_windows.append(
            {
                "date": d_str,
                "sunrise_utc": sr_kyiv.astimezone(timezone.utc).isoformat(),
                "sunset_utc": ss_kyiv.astimezone(timezone.utc).isoformat(),
                "sunrise_kyiv": sr_kyiv.strftime("%H:%M"),
                "sunset_kyiv": ss_kyiv.strftime("%H:%M"),
            }
        )
        if d_str == today_iso:
            today_sr = sr_kyiv
            today_ss = ss_kyiv

    margin = timedelta(minutes=DAYLIGHT_SUN_MARGIN_MINUTES)
    if today_sr is not None and today_ss is not None:
        is_daylight = (today_sr + margin) <= now_kyiv <= (today_ss - margin)
        daylight_source = "sunrise_sunset"
        sr_str = today_sr.strftime("%H:%M")
        ss_str = today_ss.strftime("%H:%M")
    else:
        is_daylight = 8 <= now_kyiv.hour <= 16
        daylight_source = "fallback"
        sr_str = None
        ss_str = None

    # Keep sun windows around the 72h timelapse range (past 4 days .. today)
    cutoff_date = (now_kyiv - timedelta(days=4)).strftime("%Y-%m-%d")
    recent_sun = [w for w in sun_windows if cutoff_date <= w["date"] <= today_iso]

    return {
        "is_daylight": is_daylight,
        "daylight_source": daylight_source,
        "sunrise_kyiv": sr_str,
        "sunset_kyiv": ss_str,
        "sun_windows": recent_sun,
    }


def analyze_webcam_frame(img_bytes: bytes, is_daylight: bool) -> dict[str, Any]:
    """Estimate visual fog / whiteout, night illumination, and daylight snow cover from webcam frame."""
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

        is_dark = mean_luma < NIGHT_DARK_LUMA_THRESHOLD
        is_lit_night = (not is_daylight) and (not is_dark)

        # Estimate snow pixel ratio on the lower slope portion (y 40%..90%) during daylight
        snow_cover_pct: float | None = None
        if is_daylight and mean_luma >= 45:
            slope_hsv = (
                rgb.crop((int(w * 0.05), int(h * 0.40), int(w * 0.95), int(h * 0.90)))
                .resize((160, 90))
                .convert("HSV")
            )
            px = list(slope_hsv.getdata())
            snow_px = sum(1 for (_h, s, v) in px if v >= 125 and s <= 55)
            snow_cover_pct = round((snow_px / max(1, len(px))) * 100.0, 1)

        if not is_daylight:
            if is_lit_night:
                status = "night_lit"
                label = "Ніч · live"
            else:
                status = "night"
                label = "Ніч · темно"
            whiteout_likely = False
        elif mean_luma < 45:
            status = "night"
            label = "Темно"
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
            "is_dark": is_dark,
            "is_lit_night": is_lit_night,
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
            "is_dark": False,
            "is_lit_night": False,
            "error": str(exc),
        }


def fetch_webcams(
    cams_dir: Path,
    now_utc: datetime,
    is_daylight: bool | None = None,
) -> list[dict[str, Any]]:
    """Download snapshots and strictly check HTTP Last-Modified freshness to filter out summer/stale cams."""
    cams_dir.mkdir(parents=True, exist_ok=True)
    now_kyiv = now_utc.astimezone(KYIV_TZ)
    if is_daylight is None:
        is_daylight = 8 <= now_kyiv.hour <= 16
    results: list[dict[str, Any]] = []

    for cam in WEBCAMS:
        entry = dict(cam)
        entry["slope_snow_cam"] = bool(cam.get("slope_snow_cam", False))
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
                captured_at_utc = lm_utc.isoformat()
                is_fresh = age_hours <= WEBCAM_MAX_AGE_HOURS
                age_label = _human_age_ua(age_hours)
            else:
                age_hours = 999.0
                captured_at = "невідомо"
                captured_time = "?"
                captured_date = "невідомо"
                captured_at_utc = None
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
                        "captured_at_utc": captured_at_utc,
                        "age_hours": round(age_hours, 2),
                        "age_label": age_label,
                        "is_daylight": is_daylight,
                        "fetched_at": now_kyiv.isoformat(),
                        **analysis,
                    }
                )
            else:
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
                        "captured_at_utc": captured_at_utc,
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
                    "captured_at_utc": None,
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


def _save_jpeg_resized(
    img_bytes: bytes,
    dest: Path,
    *,
    max_width: int | None = None,
    max_side: int | None = None,
    exact_size: tuple[int, int] | None = None,
    quality: int = 70,
) -> bool:
    """Save clean EXIF-stripped progressive JPEG resized/cropped to target dimensions."""
    try:
        im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        if exact_size is not None:
            im = ImageOps.fit(im, exact_size, method=Image.Resampling.LANCZOS)
        elif max_width is not None and im.width > max_width:
            ratio = max_width / float(im.width)
            im = im.resize((max_width, max(1, int(round(im.height * ratio)))), Image.Resampling.LANCZOS)
        elif max_side is not None and max(im.width, im.height) > max_side:
            im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, format="JPEG", quality=quality, optimize=True, progressive=True)
        return True
    except Exception:
        return False


def update_daylight_cam_cache(
    webcams: list[dict[str, Any]],
    docs_dir: Path,
    now_utc: datetime,
    is_daylight: bool,
) -> dict[str, Any] | None:
    """Persist median daylight snow-cover reading from verified slope cams + daylight hero snapshot.

    Uses hysteresis (>=50% ON, <38% OFF) to prevent oscillation near threshold.
    """
    cache_path = docs_dir / "data" / "daylight_cam_cache.json"
    prev_cache: dict[str, Any] | None = None
    if cache_path.exists():
        try:
            prev_cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            prev_cache = None

    if not is_daylight:
        return prev_cache

    valid_slope_cams = [
        c
        for c in webcams
        if c.get("is_fresh")
        and c.get("slope_snow_cam") is True
        and (c.get("age_hours") or 999.0) <= WEBCAM_FRESH_CAL_HOURS
        and c.get("snow_cover_pct") is not None
        and (c.get("mean_luma") or 0.0) >= 45.0
    ]

    if len(valid_slope_cams) < SNOW_CONFIRM_MIN_CAMS:
        return prev_cache

    med_pct = round(statistics.median([float(c["snow_cover_pct"]) for c in valid_slope_cams]), 1)
    prev_confirmed = bool(prev_cache.get("snow_confirmed")) if (prev_cache and not prev_cache.get("invalidated")) else False
    if med_pct >= SNOW_CONFIRM_ON_PCT:
        snow_confirmed = True
    elif med_pct < SNOW_CONFIRM_OFF_PCT:
        snow_confirmed = False
    else:
        snow_confirmed = prev_confirmed

    # Pick scenic panoramic slope cam for daylight hero fallback during night
    hero_pref = ("dragobrat_gk", "oaza", "dragobrat_center", "zhuravel", "chaika_base")
    by_slug = {c["slug"]: c for c in valid_slope_cams}
    hero_cam = next((by_slug[s] for s in hero_pref if s in by_slug), None)
    if hero_cam is None:
        hero_cam = max(valid_slope_cams, key=lambda c: float(c.get("mean_luma") or 0.0))
    hero_rel = "cams/daylight_hero.jpg"
    hero_src = docs_dir / (hero_cam.get("local_path") or "")
    hero_saved = False
    if hero_src.exists() and hero_src.is_file():
        hero_saved = _save_jpeg_resized(
            hero_src.read_bytes(),
            docs_dir / hero_rel,
            max_width=1280,
            quality=72,
        )

    now_kyiv = now_utc.astimezone(KYIV_TZ)
    cache_obj = {
        "cam_snow_cover_pct": med_pct,
        "per_cam": {c["slug"]: float(c["snow_cover_pct"]) for c in valid_slope_cams},
        "cam_slugs": [c["slug"] for c in valid_slope_cams],
        "snow_confirmed": snow_confirmed,
        "captured_at_utc": now_utc.isoformat(),
        "captured_at_kyiv": now_kyiv.strftime("%H:%M"),
        "captured_date_kyiv": now_kyiv.strftime("%d.%m"),
        "hero_slug": hero_cam["slug"],
        "hero_name": hero_cam.get("name", hero_cam["slug"]),
        "hero_short_name": hero_cam.get("short_name", hero_cam.get("name", hero_cam["slug"])),
        "hero_path": hero_rel if hero_saved else (prev_cache.get("hero_path") if prev_cache else None),
        "invalidated": None,
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return cache_obj


def update_timelapse_archive(
    webcams: list[dict[str, Any]],
    docs_dir: Path,
    now_utc: datetime,
    is_daylight: bool,
    sun_windows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Maintain rolling 72h timelapse archive (640x360 q68 JPEGs) + manifest for 3 key panoramic cams."""
    manifest_path = docs_dir / "data" / "timelapse.json"
    existing: dict[str, list[dict[str, Any]]] = {}
    if manifest_path.exists():
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                existing = raw.get("frames", raw) if isinstance(raw.get("frames"), dict) else raw
        except Exception:
            existing = {}

    cutoff_utc = now_utc - timedelta(hours=TIMELAPSE_MAX_HOURS)
    cams_by_slug = {c["slug"]: c for c in webcams}
    tl_root = docs_dir / "timelapse"
    frames_out: dict[str, list[dict[str, Any]]] = {}

    for meta in TIMELAPSE_CAMS:
        slug = meta["slug"]
        cam_dir = tl_root / slug
        cam_dir.mkdir(parents=True, exist_ok=True)

        # Prune frames older than 72h or missing on disk
        kept: list[dict[str, Any]] = []
        raw_list = existing.get(slug) if isinstance(existing.get(slug), list) else []
        for item in raw_list:
            t_dt = _parse_iso_utc(item.get("t_utc"))
            rel_file = item.get("file") or ""
            abs_file = docs_dir / rel_file
            if t_dt is None or t_dt < cutoff_utc or not abs_file.exists():
                if rel_file and abs_file.exists():
                    abs_file.unlink(missing_ok=True)
                continue
            kept.append(item)

        kept.sort(key=lambda x: x["t_utc"])

        # Append fresh frame if strictly newer and gap >= TIMELAPSE_MIN_GAP_MINUTES (or archive empty)
        cam = cams_by_slug.get(slug)
        if (
            cam
            and cam.get("is_fresh")
            and (cam.get("age_hours") or 999.0) <= WEBCAM_FRESH_CAL_HOURS
            and cam.get("local_path")
        ):
            frame_dt = _parse_iso_utc(cam.get("captured_at_utc")) or now_utc
            last_dt = _parse_iso_utc(kept[-1]["t_utc"]) if kept else None
            is_strictly_newer = last_dt is None or frame_dt > last_dt
            gap_mins = (frame_dt - last_dt).total_seconds() / 60.0 if last_dt else 9999.0
            src_file = docs_dir / cam["local_path"]
            if is_strictly_newer and gap_mins >= TIMELAPSE_MIN_GAP_MINUTES and src_file.exists():
                fname = frame_dt.strftime("%Y%m%dT%H%MZ") + ".jpg"
                rel_dest = f"timelapse/{slug}/{fname}"
                if _save_jpeg_resized(
                    src_file.read_bytes(),
                    docs_dir / rel_dest,
                    exact_size=(640, 360),
                    quality=68,
                ):
                    kept.append(
                        {
                            "file": rel_dest,
                            "t_utc": frame_dt.isoformat(),
                            "t_kyiv": _fmt_kyiv_short(frame_dt),
                            "is_daylight": is_daylight,
                            "mean_luma": cam.get("mean_luma"),
                        }
                    )

        # Cap total retained frames per camera to TIMELAPSE_MAX_FRAMES
        if len(kept) > TIMELAPSE_MAX_FRAMES:
            kept = kept[-TIMELAPSE_MAX_FRAMES:]

        # Prune any orphan JPEGs on disk not in manifest
        valid_names = {Path(x["file"]).name for x in kept}
        for jpg in cam_dir.glob("*.jpg"):
            if jpg.name not in valid_names:
                jpg.unlink(missing_ok=True)

        frames_out[slug] = kept

    now_kyiv = now_utc.astimezone(KYIV_TZ)
    next_kyiv = (now_kyiv + timedelta(hours=UPDATE_INTERVAL_HOURS)).strftime("%H:%M")

    # Build day tick labels across the 72h axis
    day_ticks: list[dict[str, Any]] = []
    start_kyiv = cutoff_utc.astimezone(KYIV_TZ)
    cur_date = start_kyiv.date()
    while cur_date <= now_kyiv.date():
        mid_kyiv = datetime(cur_date.year, cur_date.month, cur_date.day, 12, 0, tzinfo=KYIV_TZ)
        mid_utc = mid_kyiv.astimezone(timezone.utc)
        if cutoff_utc <= mid_utc <= now_utc:
            pos_pct = round(((mid_utc - cutoff_utc).total_seconds() / (TIMELAPSE_MAX_HOURS * 3600.0)) * 100.0, 1)
            day_ticks.append({"label": WEEKDAYS_SHORT_UA[cur_date.weekday()], "pos_pct": pos_pct})
        cur_date += timedelta(days=1)

    gap_label = f"~{UPDATE_INTERVAL_HOURS} год" if UPDATE_INTERVAL_HOURS >= 1 else "~1 год"
    manifest_obj = {
        "updated_at_utc": now_utc.isoformat(),
        "window_start_utc": cutoff_utc.isoformat(),
        "window_end_utc": now_utc.isoformat(),
        "max_hours": TIMELAPSE_MAX_HOURS,
        "max_frames": TIMELAPSE_MAX_FRAMES,
        "gap_label": gap_label,
        "next_frame_kyiv": next_kyiv,
        "cams": [dict(m) for m in TIMELAPSE_CAMS],
        "day_ticks": day_ticks,
        "sun_windows": sun_windows,
        "frames": frames_out,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_obj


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


def fetch_telegram_news(limit: int = 10, docs_dir: Path | None = None) -> list[dict[str, Any]]:
    """Scrape recent posts from public Telegram channels via t.me/s/ and locally cache photos/video thumbs."""
    posts: list[dict[str, Any]] = []
    post_re = re.compile(r'data-post="([^"]+)"')
    text_re = re.compile(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>', re.S)
    date_re = re.compile(r'datetime="([^"]+)"')
    photo_re = re.compile(r'tgme_widget_message_photo_wrap[^>]*style="[^"]*url\(([^)]+)\)')
    video_re = re.compile(r'tgme_widget_message_video_thumb[^>]*style="[^"]*url\(([^)]+)\)')
    dur_re = re.compile(r'<time class="message_video_duration">([^<]+)</time>')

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

            photo_urls = [u.strip("'\"") for u in photo_re.findall(block)]
            video_urls = [u.strip("'\"") for u in video_re.findall(block)]
            dur_m = dur_re.search(block)

            media_source: dict[str, Any] | None = None
            if photo_urls:
                media_source = {
                    "kind": "photo",
                    "url": photo_urls[0],
                    "count": len(photo_urls),
                }
            elif video_urls:
                media_source = {
                    "kind": "video",
                    "url": video_urls[0],
                    "duration": dur_m.group(1).strip() if dur_m else None,
                    "count": 1,
                }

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
                    "_media_src": media_source,
                    "media": None,
                }
            )

    posts.sort(key=lambda p: p["datetime"], reverse=True)
    selected = posts[:limit]

    # Download & cache media locally for the selected recent posts (never hotlink telesco.pe!)
    if docs_dir is not None:
        news_dir = docs_dir / "news"
        news_dir.mkdir(parents=True, exist_ok=True)
        keep_files: set[str] = set()

        for p in selected[:8]:
            msrc = p.get("_media_src")
            if not msrc or not msrc.get("url"):
                continue
            slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", p["id"])
            full_name = f"{slug}.jpg"
            thumb_name = f"{slug}_t.jpg"
            full_path = news_dir / full_name
            thumb_path = news_dir / thumb_name

            ok_media = full_path.exists() and thumb_path.exists()
            if not ok_media:
                try:
                    img_bytes, _ = _http_get(msrc["url"], timeout=10)
                    if len(img_bytes) >= 1500:
                        ok_full = _save_jpeg_resized(img_bytes, full_path, max_side=720, quality=70)
                        ok_thumb = _save_jpeg_resized(img_bytes, thumb_path, exact_size=(160, 160), quality=65)
                        ok_media = ok_full and ok_thumb
                except Exception:
                    ok_media = False

            if ok_media:
                keep_files.add(full_name)
                keep_files.add(thumb_name)
                media_info: dict[str, Any] = {
                    "kind": msrc["kind"],
                    "full": f"news/{full_name}",
                    "thumb": f"news/{thumb_name}",
                }
                if msrc.get("duration"):
                    media_info["duration"] = msrc["duration"]
                if (msrc.get("count") or 1) > 1:
                    media_info["count"] = int(msrc["count"])
                p["media"] = media_info

        # Prune stale cached news images not in active top 8 posts
        for jpg in news_dir.glob("*.jpg"):
            if jpg.name not in keep_files:
                jpg.unlink(missing_ok=True)

    for p in selected:
        p.pop("_media_src", None)

    return selected


def collect_all(cams_dir: Path, docs_dir: Path | None = None) -> dict[str, Any]:
    """Collect weather (base + top), freshness-verified webcams, daylight cache, 72h timelapse, and TG posts."""
    resolved_docs_dir = docs_dir if docs_dir is not None else cams_dir.parent

    base_weather, server_utc_1 = fetch_open_meteo(ELEVATION_BASE_M)
    top_weather, server_utc_2 = fetch_open_meteo(ELEVATION_TOP_M)

    now_utc = server_utc_1 or server_utc_2 or datetime.now(timezone.utc)
    now_kyiv = now_utc.astimezone(KYIV_TZ)

    daylight_info = compute_daylight_info(top_weather, now_utc)
    is_daylight = daylight_info["is_daylight"]

    webcams = fetch_webcams(cams_dir=cams_dir, now_utc=now_utc, is_daylight=is_daylight)
    daylight_cache = update_daylight_cam_cache(
        webcams=webcams,
        docs_dir=resolved_docs_dir,
        now_utc=now_utc,
        is_daylight=is_daylight,
    )
    timelapse = update_timelapse_archive(
        webcams=webcams,
        docs_dir=resolved_docs_dir,
        now_utc=now_utc,
        is_daylight=is_daylight,
        sun_windows=daylight_info["sun_windows"],
    )
    news = fetch_telegram_news(limit=12, docs_dir=resolved_docs_dir)

    return {
        "collected_at_utc": now_utc.isoformat(),
        "collected_at_kyiv": now_kyiv.isoformat(),
        "daylight": daylight_info,
        "daylight_cache": daylight_cache,
        "timelapse": timelapse,
        "weather": {
            "base_1350": base_weather,
            "top_1700": top_weather,
        },
        "webcams": webcams,
        "news": news,
    }
