"""Deterministic snow, ice, fog ("молоко") and riding quality scorer for Dragobrat."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .config import ELEVATION_BASE_M, ELEVATION_TOP_M, TIMEZONE

KYIV_TZ = ZoneInfo(TIMEZONE)

WMO_FOG_CODES = {45, 48}
WMO_SNOW_CODES = {71, 73, 75, 77, 85, 86}
WMO_RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}

UA_WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _safe(arr: list[Any], idx: int, default: float = 0.0) -> float:
    if not arr or idx < 0 or idx >= len(arr) or arr[idx] is None:
        return default
    return float(arr[idx])


def _parse_hourly_series(weather_obj: dict[str, Any]) -> list[dict[str, Any]]:
    h = weather_obj["hourly"]
    times = h["time"]
    out: list[dict[str, Any]] = []
    for i, t_str in enumerate(times):
        dt = datetime.fromisoformat(t_str).replace(tzinfo=KYIV_TZ)
        out.append(
            {
                "time": t_str,
                "dt": dt,
                "temp": _safe(h.get("temperature_2m", []), i, 0.0),
                "rh": _safe(h.get("relative_humidity_2m", []), i, 80.0),
                "dew_point": _safe(h.get("dew_point_2m", []), i, -2.0),
                "precip_mm": _safe(h.get("precipitation", []), i, 0.0),
                "rain_mm": _safe(h.get("rain", []), i, 0.0),
                "snow_cm": _safe(h.get("snowfall", []), i, 0.0),
                # Open-Meteo snow_depth is in meters -> convert to cm
                "snow_depth_cm": round(_safe(h.get("snow_depth", []), i, 0.0) * 100.0, 1),
                "wmo": int(_safe(h.get("weather_code", []), i, 0)),
                "cloud": _safe(h.get("cloud_cover", []), i, 50.0),
                "cloud_low": _safe(h.get("cloud_cover_low", []), i, 0.0),
                "vis_m": _safe(h.get("visibility", []), i, 10000.0),
                "wind_kmh": _safe(h.get("wind_speed_10m", []), i, 0.0),
                "gust_kmh": _safe(h.get("wind_gusts_10m", []), i, 0.0),
                "freezing_level_m": _safe(h.get("freezing_level_height", []), i, 1500.0),
            }
        )
    return out


def _find_index_at(series: list[dict[str, Any]], target_dt: datetime) -> int:
    best_idx = 0
    best_diff = float("inf")
    for i, row in enumerate(series):
        diff = abs((row["dt"] - target_dt).total_seconds())
        if diff < best_diff:
            best_diff = diff
            best_idx = i
    return best_idx


def _fog_level(vis_m: float, rh: float, dew_spread: float, cloud_low: float, wmo: int) -> dict[str, Any]:
    """Compute fog / whiteout ('молоко') risk 0..100 for a single elevation band."""
    score = 0.0
    if vis_m <= 300:
        score = 95
    elif vis_m <= 600:
        score = 82
    elif vis_m <= 1200:
        score = 64
    elif vis_m <= 2500:
        score = 42
    elif vis_m <= 5000:
        score = 22
    else:
        score = 5

    # Mountain-in-cloud physics: near saturation + thick low cloud deck = flat light / milk
    if dew_spread <= 0.8 and rh >= 94 and cloud_low >= 85:
        score = max(score, 72)
    elif dew_spread <= 1.2 and rh >= 91 and cloud_low >= 75:
        score = max(score, 52)
    elif cloud_low >= 85:
        score = max(score, 32)

    if wmo == 48:
        score = max(score, 88)
    elif wmo == 45:
        score = max(score, 80)

    score = int(round(_clamp(score, 0, 100)))
    if score >= 75:
        code, label = "milk", "Глухе молоко"
    elif score >= 50:
        code, label = "fog", "Щільний туман"
    elif score >= 28:
        code, label = "haze", "Димка / плоске світло"
    else:
        code, label = "clear", "Ясно / хороша видимість"

    return {
        "score": score,
        "code": code,
        "label": label,
        "vis_m": int(round(vis_m)),
        "rh": int(round(rh)),
        "cloud_low": int(round(cloud_low)),
        "dew_spread": round(dew_spread, 1),
        "freezing_fog": wmo == 48,
    }


def evaluate_moment(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    idx: int,
    webcams: list[dict[str, Any]] | None = None,
    window_hours_day: list[int] | None = None,
) -> dict[str, Any]:
    """Evaluate Dragobrat snow, ice, fog and 3 rider profiles at index `idx`."""
    cur_base = base_series[idx]
    cur_top = top_series[idx]

    # Ski-day indices for daytime conditions (09:00..16:00 on that date)
    if window_hours_day is None:
        day_date = cur_base["dt"].date()
        day_indices = [
            i for i, r in enumerate(base_series)
            if r["dt"].date() == day_date and 9 <= r["dt"].hour <= 16
        ]
        if not day_indices:
            day_indices = [idx]
    else:
        day_indices = window_hours_day

    # --- Past windows (ending at idx) ---
    w24_start = max(0, idx - 24)
    w48_start = max(0, idx - 48)
    w72_start = max(0, idx - 72)
    w168_start = max(0, idx - 168)

    past24_base = base_series[w24_start : idx + 1]
    past24_top = top_series[w24_start : idx + 1]
    past48_top = top_series[w48_start : idx + 1]
    past72_base = base_series[w72_start : idx + 1]
    past72_top = top_series[w72_start : idx + 1]
    past7d_top = top_series[w168_start : idx + 1]

    snow_24h_base = round(sum(r["snow_cm"] for r in past24_base), 1)
    snow_24h_top = round(sum(r["snow_cm"] for r in past24_top), 1)
    snow_72h_base = round(sum(r["snow_cm"] for r in past72_base), 1)
    snow_72h_top = round(sum(r["snow_cm"] for r in past72_top), 1)
    snow_7d_top = round(sum(r["snow_cm"] for r in past7d_top), 1)

    rain_72h_base = round(sum(r["rain_mm"] for r in past72_base), 1)
    rain_72h_top = round(sum(r["rain_mm"] for r in past72_top), 1)

    # Temperature during snowfall in last 72h (weighted average at 1700m)
    snow_temp_num = sum(r["temp"] * r["snow_cm"] for r in past72_top if r["snow_cm"] > 0)
    snow_temp_den = sum(r["snow_cm"] for r in past72_top if r["snow_cm"] > 0)
    avg_snow_temp_top = round(snow_temp_num / snow_temp_den, 1) if snow_temp_den > 0.5 else cur_top["temp"]

    # Snow depth (cm)
    depth_base_cm = cur_base["snow_depth_cm"]
    depth_top_cm = cur_top["snow_depth_cm"]

    # Daytime temperature / wind / rain summary for that ski day
    day_base_rows = [base_series[i] for i in day_indices]
    day_top_rows = [top_series[i] for i in day_indices]

    day_max_temp_base = max(r["temp"] for r in day_base_rows)
    day_min_temp_base = min(r["temp"] for r in day_base_rows)
    day_max_temp_top = max(r["temp"] for r in day_top_rows)
    day_min_temp_top = min(r["temp"] for r in day_top_rows)
    day_rain_base = round(sum(r["rain_mm"] for r in day_base_rows), 1)
    day_snow_top = round(sum(r["snow_cm"] for r in day_top_rows), 1)

    max_gust_48h_top = round(max(r["gust_kmh"] for r in past48_top), 1)
    day_max_gust_top = round(max(r["gust_kmh"] for r in day_top_rows), 1)
    day_max_wind_top = round(max(r["wind_kmh"] for r in day_top_rows), 1)

    # ==========================================================
    # 1. ICE / FREEZE-THAW RISK (0..100)
    # ==========================================================
    ice_score = 10.0
    ice_reasons: list[str] = []

    # Find the most recent thaw (> +0.5C) or rain (> 0.2mm) hour in last 72h at base & top
    last_thaw_base_i: int | None = None
    last_rain_base_i: int | None = None
    max_t72_base = max(r["temp"] for r in past72_base)
    max_t72_top = max(r["temp"] for r in past72_top)

    for j in range(w72_start, idx + 1):
        if base_series[j]["temp"] >= 0.5:
            last_thaw_base_i = j
        if base_series[j]["rain_mm"] >= 0.2:
            last_rain_base_i = j

    # Check if there was a freeze AFTER thaw/rain
    frozen_now_base = cur_base["temp"] <= -1.0 or day_min_temp_base <= -1.5
    frozen_now_top = cur_top["temp"] <= -1.5 or day_min_temp_top <= -2.0

    fresh_after_rain_base = 0.0
    if last_rain_base_i is not None:
        fresh_after_rain_base = round(
            sum(base_series[j]["snow_cm"] for j in range(last_rain_base_i + 1, idx + 1)), 1
        )
        if frozen_now_base and rain_72h_base >= 0.8:
            if fresh_after_rain_base < 4.0:
                ice_score = max(ice_score, 88.0)
                ice_reasons.append(
                    f"За 72 год був дощ ({rain_72h_base} мм на 1350 м), потім мороз без свіжого снігу ({fresh_after_rain_base} см) → високий ризик бетону/льоду"
                )
            elif fresh_after_rain_base < 12.0:
                ice_score = max(ice_score, 58.0)
                ice_reasons.append(
                    f"Після дощу випало лише {fresh_after_rain_base} см снігу — на крутяках швидко здеруть до крижаної підкладки"
                )
            else:
                ice_score = max(ice_score, 26.0)
                ice_reasons.append(
                    f"Дощова кірка перекрита свіжим снігом ({fresh_after_rain_base} см)"
                )

    fresh_after_thaw_base = 0.0
    if last_thaw_base_i is not None:
        fresh_after_thaw_base = round(
            sum(base_series[j]["snow_cm"] for j in range(last_thaw_base_i + 1, idx + 1)), 1
        )
        thaw_hours = sum(1 for r in past72_base if r["temp"] >= 0.5)
        if frozen_now_base and thaw_hours >= 3 and max_t72_base >= 0.8:
            if fresh_after_thaw_base < 4.0:
                ice_score = max(ice_score, 74.0)
                ice_reasons.append(
                    f"Цикл відлига → мороз (до +{max_t72_base:.1f}°C на 1350 м, потім мінус; свіжого снігу {fresh_after_thaw_base} см)"
                )
            elif fresh_after_thaw_base < 10.0:
                ice_score = max(ice_score, 48.0)
                ice_reasons.append(
                    f"Була відлига до +{max_t72_base:.1f}°C, зверху тонкий шар нового снігу ({fresh_after_thaw_base} см)"
                )

    # Check thaw at top 1700m too (even worse if entire mountain thawed!)
    if max_t72_top >= 0.5 and frozen_now_top and snow_24h_top < 5.0:
        ice_score = max(ice_score, 80.0)
        ice_reasons.append(
            f"Навіть на верху 1700 м була плюсова температура (+{max_t72_top:.1f}°C) із замерзанням"
        )

    # Snow drought compaction (old skied-out hardpack / ice patches on Dragobrat steeps)
    if snow_72h_top < 2.0 and snow_7d_top < 6.0 and depth_top_cm >= 10:
        ice_score += 24.0
        ice_reasons.append(
            f"Давно без свіжих опадів ({snow_7d_top} см за 7 днів) — популярні траси викатані до жорсткої підкладки"
        )
    elif snow_72h_top < 3.0 and depth_top_cm >= 10:
        ice_score += 12.0

    # Wind scour on Stih / Zhandarmy ridge
    if max_gust_48h_top >= 55.0:
        ice_score += 22.0
        ice_reasons.append(
            f"Сильні пориви вітру на 1700 м ({max_gust_48h_top:.0f} км/год / {max_gust_48h_top/3.6:.0f} м/с) — хребти видуті до кірки/льоду"
        )
    elif max_gust_48h_top >= 40.0:
        ice_score += 12.0
        ice_reasons.append(
            f"Вітер на верху до {max_gust_48h_top:.0f} км/год — на відкритих схилах місцями вітрова кірка"
        )

    # Fresh cold snow softens surface
    if snow_24h_top >= 15.0 and avg_snow_temp_top <= -2.0:
        ice_score -= 28.0
    elif snow_24h_top >= 8.0 and avg_snow_temp_top <= -1.5:
        ice_score -= 16.0

    # Currently wet slush is NOT ice (it's wet/slushy during day, freezes at night)
    is_wet_day_base = day_max_temp_base >= 1.5 or day_rain_base >= 1.0
    if is_wet_day_base and cur_base["temp"] >= 1.0:
        ice_score = min(ice_score, 40.0)

    ice_score = int(round(_clamp(ice_score, 0, 100)))
    if ice_score >= 75:
        ice_level, ice_label = "concrete", "Бетон / високий лід"
    elif ice_score >= 52:
        ice_level, ice_label = "high", "Високий ризик льоду"
    elif ice_score >= 30:
        ice_level, ice_label = "medium", "Місцями жорстко / кірка"
    else:
        ice_level, ice_label = "low", "Низький ризик льоду"

    if not ice_reasons:
        ice_reasons.append("Стабільний мінус без відлиг і дощу за останні 72 год")

    # ==========================================================
    # 2. FOG / WHITEOUT ("МОЛОКО") — Base 1350m vs Top 1700m
    # ==========================================================
    # Evaluate daytime worst/typical visibility (25th percentile / median of ski hours)
    def _day_fog(rows: list[dict[str, Any]]) -> dict[str, Any]:
        # Use lower-quartile visibility & upper-quartile cloud_low so short clearings don't hide milk
        vis_sorted = sorted(r["vis_m"] for r in rows)
        rep_vis = vis_sorted[len(vis_sorted) // 4]
        rep_rh = sorted(r["rh"] for r in rows)[(3 * len(rows)) // 4]
        rep_clow = sorted(r["cloud_low"] for r in rows)[(3 * len(rows)) // 4]
        rep_spread = sorted(r["temp"] - r["dew_point"] for r in rows)[len(rows) // 4]
        fog_wmo = 48 if any(r["wmo"] == 48 for r in rows) else (45 if any(r["wmo"] == 45 for r in rows) else rows[0]["wmo"])
        return _fog_level(rep_vis, rep_rh, rep_spread, rep_clow, fog_wmo)

    fog_base = _day_fog(day_base_rows)
    fog_top = _day_fog(day_top_rows)

    # Approximate cloud base height (Espy LCL formula from 1350m)
    rep_spread_base = max(0.0, cur_base["temp"] - cur_base["dew_point"])
    cloud_base_m = int(round(ELEVATION_BASE_M + 125.0 * rep_spread_base))
    cloud_base_active = fog_top["cloud_low"] >= 70 or fog_base["cloud_low"] >= 70

    # Cross-check with live daylight webcam contrast if available (only for current moment)
    cam_top_milk = False
    cam_base_milk = False
    if webcams:
        top_cams = [c for c in webcams if c.get("zone") == "top" and c.get("ok")]
        base_cams = [c for c in webcams if c.get("zone") == "base" and c.get("ok")]
        cam_top_milk = any(c.get("whiteout_likely") for c in top_cams)
        cam_base_milk = any(c.get("whiteout_likely") for c in base_cams)
        if cam_top_milk and fog_top["score"] < 75:
            fog_top["score"] = 78
            fog_top["code"] = "milk"
            fog_top["label"] = "Глухе молоко (підтв. камерою)"
        if cam_base_milk and fog_base["score"] < 75:
            fog_base["score"] = 76
            fog_base["code"] = "milk"
            fog_base["label"] = "Молоко внизу (підтв. камерою)"

    if fog_top["score"] >= 75 and fog_base["score"] >= 75:
        fog_summary = "Глухе молоко по всій горі (і низ, і верх)"
        lens_advice = "Обов'язково світла/жовта/прозора лінза + катайте вздовж лісу для орієнтирів"
    elif fog_top["score"] >= 75:
        fog_summary = f"Верх (Стіг/Жандарм 1700 м) у молоці, низ (~1350 м) краще"
        lens_advice = "Світла/рожева лінза; на верху зникає рельєф — краще траси нижче лінії лісу"
    elif fog_top["score"] >= 50:
        fog_summary = "Щільний туман / місцями молоко на верху"
        lens_advice = "Контрастна жовта/рожева лінза (S1)"
    elif fog_top["score"] >= 28:
        fog_summary = "Хмарно, плоске світло / легка димка"
        lens_advice = "Універсальна або світла лінза (S1–S2)"
    else:
        fog_summary = "Хороша видимість, без молока"
        lens_advice = "Можна сонцезахисну або універсальну лінзу (S2–S3)"

    if cloud_base_active and ELEVATION_BASE_M <= cloud_base_m <= ELEVATION_TOP_M + 100:
        cloud_base_text = f"Межа хмари ≈ {cloud_base_m} м"
    elif cloud_base_active and cloud_base_m < ELEVATION_BASE_M:
        cloud_base_text = f"Хмара нижче бази (< {ELEVATION_BASE_M} м)"
    else:
        cloud_base_text = "Хмари вище вершин"

    # ==========================================================
    # 3. SNOW TYPE CLASSIFICATION
    # ==========================================================
    low_base = depth_top_cm < 30.0 and depth_base_cm < 20.0
    thin_base = depth_top_cm < 50.0

    if low_base:
        snow_type_code = "low_snow"
        snow_type_label = "Мало снігу (тонка база)"
        snow_type_emoji = "🪨"
    elif day_rain_base >= 1.5 or (day_max_temp_base >= 2.0 and day_max_temp_top >= 0.0):
        snow_type_code = "slush"
        snow_type_label = "Мокрий сніг / каша"
        snow_type_emoji = "💧"
    elif (snow_24h_top >= 12.0 or snow_72h_top >= 22.0) and avg_snow_temp_top <= -2.0 and ice_score < 45:
        snow_type_code = "powder"
        snow_type_label = "Свіжий пухляк"
        snow_type_emoji = "❄️"
    elif ice_score >= 65:
        snow_type_code = "ice"
        snow_type_label = "Лід / бетон"
        snow_type_emoji = "🧊"
    elif ice_score >= 40 or max_gust_48h_top >= 50.0:
        snow_type_code = "crust"
        snow_type_label = "Жорсткий / вітрова кірка"
        snow_type_emoji = "⚠️"
    else:
        snow_type_code = "good"
        snow_type_label = "М'який катальний"
        snow_type_emoji = "🎿"

    # ==========================================================
    # 4. THREE RIDER PROFILE SCORES (0..10)
    # ==========================================================
    # --- A) Snowboard Piste (user) ---
    sb = 7.4
    # Base depth penalty (Dragobrat natural snow = rocks/heather when thin)
    if depth_top_cm < 20:
        sb -= 4.2
    elif depth_top_cm < 35:
        sb -= 2.4
    elif depth_top_cm < 50:
        sb -= 1.0
    elif depth_top_cm >= 80:
        sb += 0.6

    # Ice hurts snowboarders significantly on steeps
    sb -= (ice_score / 100.0) * 4.8

    # Fresh cold snow bonus
    if snow_72h_top >= 18 and avg_snow_temp_top <= -2.0:
        sb += 2.2
    elif snow_72h_top >= 8 and avg_snow_temp_top <= -1.0:
        sb += 1.3
    elif snow_24h_top >= 4 and avg_snow_temp_top <= -1.0:
        sb += 0.7

    # Sticky wet slush on runouts hurts snowboarders
    if day_max_temp_base >= 2.5 or day_rain_base >= 1.5:
        sb -= 2.4
    elif day_max_temp_base >= 1.0:
        sb -= 1.1

    # Wind & whiteout penalties
    if day_max_gust_top >= 55:
        sb -= 1.2
    elif day_max_gust_top >= 40:
        sb -= 0.5
    if fog_top["score"] >= 75:
        sb -= 1.5 if fog_base["score"] >= 75 else 0.9
    elif fog_top["score"] >= 50:
        sb -= 0.5

    sb = round(_clamp(sb, 0.5, 10.0), 1)

    # --- B) Ski Piste (friend) ---
    ski = 7.6
    if depth_top_cm < 20:
        ski -= 4.2
    elif depth_top_cm < 35:
        ski -= 2.4
    elif depth_top_cm < 50:
        ski -= 0.9
    elif depth_top_cm >= 80:
        ski += 0.5

    # Skis hold firm snow slightly better than snowboard, but sheer concrete ice still hurts
    ski -= (ice_score / 100.0) * 3.8

    if snow_72h_top >= 15 and avg_snow_temp_top <= -2.0:
        ski += 1.8
    elif snow_72h_top >= 6 and avg_snow_temp_top <= -1.0:
        ski += 1.1

    # Heavy chopped wet snow hurts skis
    if day_max_temp_base >= 2.5 or day_rain_base >= 1.5:
        ski -= 2.6
    elif day_max_temp_base >= 1.0:
        ski -= 1.2

    if day_max_gust_top >= 55:
        ski -= 1.1
    elif day_max_gust_top >= 40:
        ski -= 0.4
    if fog_top["score"] >= 75:
        ski -= 1.4 if fog_base["score"] >= 75 else 0.8
    elif fog_top["score"] >= 50:
        ski -= 0.4

    ski = round(_clamp(ski, 0.5, 10.0), 1)

    # --- C) Light Freeride (forest / under Zhandarmy) ---
    fr = 5.2
    if depth_top_cm < 30:
        fr -= 3.8
    elif depth_top_cm < 50:
        fr -= 2.2
    elif depth_top_cm < 70:
        fr -= 0.7
    elif depth_top_cm >= 90:
        fr += 1.2

    # Fresh cold powder is king for freeride
    if snow_72h_top >= 25 and avg_snow_temp_top <= -2.5:
        fr += 3.6
    elif snow_72h_top >= 15 and avg_snow_temp_top <= -2.0:
        fr += 2.6
    elif snow_72h_top >= 8 and avg_snow_temp_top <= -1.5:
        fr += 1.4
    elif snow_7d_top < 5:
        fr -= 1.6  # all tracked out

    # Crust / ice breaks freeride fun
    fr -= (ice_score / 100.0) * 3.5

    # Wind creates wind slab / scours open bowls (forest stays better)
    if max_gust_48h_top >= 55:
        fr -= 1.6
    elif max_gust_48h_top >= 40:
        fr -= 0.8

    # Whiteout is dangerous/unfun on open Zhandarmy
    if fog_top["score"] >= 75:
        fr -= 1.4 if fog_base["score"] >= 75 else 0.7

    if day_max_temp_top >= 1.0 or day_rain_base >= 1.0:
        fr -= 2.2

    # Hard cap if snow base is too thin for off-piste (rocks/heather/stumps)
    if depth_top_cm < 35:
        fr = min(fr, 3.0)
    elif depth_top_cm < 50:
        fr = min(fr, 5.5)

    fr = round(_clamp(fr, 0.5, 10.0), 1)

    overall = round((sb * 0.4 + ski * 0.35 + fr * 0.25), 1)

    # ==========================================================
    # 5. TACTICAL ADVICE FOR YOU + FRIEND
    # ==========================================================
    tips: list[str] = []
    if low_base:
        tips.append(
            f"База снігу ще тонка (~{depth_base_cm:.0f} см внизу / ~{depth_top_cm:.0f} см зверху) — високий ризик каміння й чорничника, беріть «не шкода» спорядження і тримайтесь основних трас."
        )
    elif thin_base:
        tips.append(
            f"Для легкого фрірайду в лісі база ще на межі (~{depth_top_cm:.0f} см) — обережно з пнями й гілками."
        )

    if ice_score >= 65:
        tips.append(
            "Високий ризик льоду: другу на лижах із гострими кантами буде легше, а на сноуборді на крутяках (Стіг/Чайка) можливий бетон — чекайте легкого відпускання ближче до 11:00 або перевіряйте ратрак."
        )
    elif snow_type_code == "powder":
        tips.append(
            f"Топові умови під пухляк (+{snow_72h_top:.0f} см за 72 год при {avg_snow_temp_top:.1f}°C) — ідеально для сноуборду й легкого фрірайду під Жандармом та в лісі."
        )

    if fog_top["score"] >= 75 and fog_base["score"] < 70:
        tips.append(
            f"Верх (1700 м) у глухому молоці ({cloud_base_text}) — катайте в лісі та нижче 1500 м (Оаза / Журавель / нижня Чайка), де є контраст по деревах."
        )
    elif fog_top["score"] >= 75:
        tips.append(
            "Сильне молоко по всій горі — тримайтеся вішок/лінії лісу, обов'язково світлу маску."
        )

    if day_max_gust_top >= 45:
        tips.append(
            f"Сильний вітер на верху ({day_max_gust_top:.0f} км/год) — бугель на Жандарм/Стіг може стояти або здувати, краще захищені лісові схили."
        )

    if not tips:
        tips.append(
            "Збалансовані умови без критичного льоду й молока — комфортно і на сноуборді, і на лижах."
        )

    return {
        "date": cur_base["dt"].strftime("%Y-%m-%d"),
        "weekday_ua": UA_WEEKDAYS[cur_base["dt"].weekday()],
        "display_date": cur_base["dt"].strftime("%d.%m"),
        "snow_type": {
            "code": snow_type_code,
            "label": snow_type_label,
            "emoji": snow_type_emoji,
        },
        "scores": {
            "overall": overall,
            "snowboard_piste": sb,
            "ski_piste": ski,
            "light_freeride": fr,
        },
        "ice": {
            "score": ice_score,
            "level": ice_level,
            "label": ice_label,
            "reasons": ice_reasons,
            "fresh_after_thaw_cm": fresh_after_thaw_base if last_thaw_base_i is not None else None,
            "rain_72h_base_mm": rain_72h_base,
            "rain_72h_top_mm": rain_72h_top,
        },
        "fog": {
            "base_1350": fog_base,
            "top_1700": fog_top,
            "cloud_base_m": cloud_base_m if cloud_base_active else None,
            "cloud_base_text": cloud_base_text,
            "summary": fog_summary,
            "lens_advice": lens_advice,
            "cam_top_milk": cam_top_milk,
            "cam_base_milk": cam_base_milk,
        },
        "metrics": {
            "temp_now_base": round(cur_base["temp"], 1),
            "temp_now_top": round(cur_top["temp"], 1),
            "temp_day_base": [round(day_min_temp_base, 1), round(day_max_temp_base, 1)],
            "temp_day_top": [round(day_min_temp_top, 1), round(day_max_temp_top, 1)],
            "depth_base_cm": depth_base_cm,
            "depth_top_cm": depth_top_cm,
            "snow_24h_base_cm": snow_24h_base,
            "snow_24h_top_cm": snow_24h_top,
            "snow_72h_base_cm": snow_72h_base,
            "snow_72h_top_cm": snow_72h_top,
            "snow_7d_top_cm": snow_7d_top,
            "day_snow_top_cm": round(day_snow_top, 1),
            "day_rain_base_mm": day_rain_base,
            "avg_snow_temp_top": avg_snow_temp_top,
            "wind_now_top_kmh": round(cur_top["wind_kmh"], 1),
            "gust_now_top_kmh": round(cur_top["gust_kmh"], 1),
            "day_max_wind_top_kmh": day_max_wind_top,
            "day_max_gust_top_kmh": day_max_gust_top,
            "max_gust_48h_top_kmh": max_gust_48h_top,
            "freezing_level_m": int(round(cur_base["freezing_level_m"])),
        },
        "tips": tips,
    }


def score_all(collected: dict[str, Any]) -> dict[str, Any]:
    """Run full Dragobrat assessment: current moment + 5-day planner + hourly chart + alerts."""
    now_kyiv = datetime.fromisoformat(collected["collected_at_kyiv"]).astimezone(KYIV_TZ)
    base_series = _parse_hourly_series(collected["weather"]["base_1350"])
    top_series = _parse_hourly_series(collected["weather"]["top_1700"])

    now_idx = _find_index_at(base_series, now_kyiv)
    current = evaluate_moment(
        base_series,
        top_series,
        now_idx,
        webcams=collected.get("webcams", []),
    )

    # 5-day planner: today + next 4 days evaluated at 11:00 Kyiv (prime ski hour)
    today = now_kyiv.date()
    forecast_days: list[dict[str, Any]] = []
    for offset in range(5):
        d = today + timedelta(days=offset)
        if offset == 0:
            day_eval = dict(current)
            day_eval["is_today"] = True
        else:
            target = datetime(d.year, d.month, d.day, 11, 0, tzinfo=KYIV_TZ)
            d_idx = _find_index_at(base_series, target)
            day_eval = evaluate_moment(base_series, top_series, d_idx, webcams=None)
            day_eval["is_today"] = False
        forecast_days.append(day_eval)

    best_day = max(forecast_days, key=lambda x: x["scores"]["overall"])

    # Smart alerts (actionable, non-spammy)
    alerts: list[dict[str, Any]] = []

    # 1. Powder Hunter: >= 15 cm cold snow in next 1..4 days
    upcoming_snow = sum(d["metrics"]["day_snow_top_cm"] for d in forecast_days[1:])
    powder_days = [
        d for d in forecast_days[1:]
        if d["metrics"]["snow_72h_top_cm"] >= 18.0 and d["metrics"]["temp_day_top"][1] <= -1.0
    ]
    if powder_days or upcoming_snow >= 18.0:
        best_pow = max(forecast_days[1:], key=lambda x: x["metrics"]["snow_72h_top_cm"])
        alerts.append(
            {
                "type": "powder_window",
                "severity": "good",
                "emoji": "❄️",
                "title": "Ловіть пухляк на підході!",
                "text": (
                    f"Прогноз бачить +{upcoming_snow:.0f} см снігу найближчими днями. "
                    f"Найкращий пік: {best_pow['weekday_ua']} {best_pow['display_date']} "
                    f"(Сноуборд {best_pow['scores']['snowboard_piste']}/10, Лижі {best_pow['scores']['ski_piste']}/10)."
                ),
                "fingerprint": f"powder-{best_pow['date']}-{int(upcoming_snow // 5) * 5}",
            }
        )

    # 2. High Ice Warning today or tomorrow
    if current["ice"]["score"] >= 65:
        alerts.append(
            {
                "type": "ice_warning",
                "severity": "warn",
                "emoji": "🧊",
                "title": "Обережно — високий ризик льоду!",
                "text": current["ice"]["reasons"][0],
                "fingerprint": f"ice-{current['date']}-{current['ice']['level']}",
            }
        )

    # 3. Severe Whiteout ("молоко") today
    if current["fog"]["top_1700"]["score"] >= 75:
        alerts.append(
            {
                "type": "whiteout_top",
                "severity": "warn",
                "emoji": "🌫️",
                "title": "На верху глухе молоко",
                "text": f"{current['fog']['summary']} ({current['fog']['cloud_base_text']}).",
                "fingerprint": f"fog-{current['date']}",
            }
        )

    # Compact hourly timeline for interactive dashboard charts (every 3h for past 7d + next 5d)
    timeline: list[dict[str, Any]] = []
    for i in range(0, len(base_series), 3):
        b = base_series[i]
        t = top_series[i]
        timeline.append(
            {
                "time": b["time"],
                "label": b["dt"].strftime("%d.%m %H:%M"),
                "is_past": i <= now_idx,
                "temp_base": round(b["temp"], 1),
                "temp_top": round(t["temp"], 1),
                "snow_top_3h": round(sum(r["snow_cm"] for r in top_series[max(0, i - 2) : i + 1]), 1),
                "rain_base_3h": round(sum(r["rain_mm"] for r in base_series[max(0, i - 2) : i + 1]), 1),
                "depth_top_cm": t["snow_depth_cm"],
                "gust_top_kmh": round(t["gust_kmh"], 1),
                "vis_top_km": round(min(t["vis_m"], 15000.0) / 1000.0, 2),
                "vis_base_km": round(min(b["vis_m"], 15000.0) / 1000.0, 2),
            }
        )

    return {
        "updated_at_kyiv": now_kyiv.strftime("%d.%m.%Y %H:%M"),
        "updated_iso_kyiv": now_kyiv.isoformat(),
        "current": current,
        "forecast_days": forecast_days,
        "best_day": {
            "date": best_day["date"],
            "display_date": best_day["display_date"],
            "weekday_ua": best_day["weekday_ua"],
            "overall": best_day["scores"]["overall"],
            "snowboard": best_day["scores"]["snowboard_piste"],
            "ski": best_day["scores"]["ski_piste"],
            "freeride": best_day["scores"]["light_freeride"],
            "snow_label": best_day["snow_type"]["label"],
        },
        "alerts": alerts,
        "timeline": timeline,
        "webcams": collected.get("webcams", []),
        "news": collected.get("news", []),
    }
