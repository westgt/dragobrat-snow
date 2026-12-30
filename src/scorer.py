"""Deterministic snow, ice, fog ('молоко'), 6-slope Dragobrat map & plain-Ukrainian scorer v3."""

from __future__ import annotations

import json
import math
import re
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .config import (
    BEST_DAY_MIN_SCORE,
    DAYLIGHT_CACHE_TTL_HOURS,
    ELEVATION_BASE_M,
    ELEVATION_TOP_M,
    FORECAST_DAYS,
    GOOD_DAY_MIN_DEPTH_CM,
    NIGHT_DARK_LUMA_THRESHOLD,
    PIE_FOREST_GAIN_LEE_COEF,
    PIE_FOREST_GAIN_OTHER_COEF,
    PIE_GROOMER_COMPACT,
    PIE_MELT_CM_PER_DEG,
    PIE_PISTE_LOSS_COEF,
    PIE_POWDER_SETTLE_FLOOR,
    PIE_POWDER_SETTLE_PER_DAY,
    PIE_PROFILES,
    PIE_RAIN_MELT_CM_PER_MM,
    PIE_RIDGE_LOSS_COEF,
    PIE_WIND_BASE_KMH,
    PIE_WIND_SPAN_KMH,
    SNOW_CONFIRM_MIN_CAMS,
    SNOW_CONFIRM_OFF_PCT,
    SNOW_CONFIRM_ON_PCT,
    TIMEZONE,
    TREELINE_M,
    WEBCAM_FRESH_CAL_HOURS,
)
from .terrain_sim import LANDSCAPE_ZONES, ZONE_ORDER, compute_cloud_coverage, run_terrain_simulation

# Plain-Ukrainian dictionary: code -> (human title describing how it feels underfoot, 1-line explanation)
PLAIN_TERMS: dict[str, tuple[str, str]] = {
    # Snow types (Hero + Forecast)
    "low_snow": ("Мало снігу — каміння близько", "Шар тонкий, на перегинах проступає трава й каміння"),
    "slush": ("Мокрий важкий сніг", "Тепло: сніг липне, гальмує, ввечері підмерзає в горбки"),
    "powder": ("Свіжий м'який сніг", "Нещодавно насипало, дошка пливе, падати не боляче"),
    "ice": ("Лід — канти ковзають", "Сніг змерз у гладку тверду поверхню, чути скрегіт"),
    "crust": ("Твердий змерзлий сніг", "Сніг підтанув або його прибив вітер, а потім змерз: зверху тверда скоринка, дошка стукає й ковзає"),
    "good": ("Добрий укатаний сніг", "Рівно, тримає кант, без льоду"),
    # Trail snow feels
    "feel_freeride_early": ("Рано для фрірайду", "Для позатрасової лінії снігу ще замало — близько каміння й чорничник"),
    "feel_thin": ("Тонкий сніг", "Шар снігу занадто тонкий, на перегинах можливі лисини"),
    "feel_milk": ("У молоці", "Вище лінії лісу туман зливає сніг із небом, рельєф не видно"),
    "feel_ice": ("Тверде, місцями лід", "Слизька змерзла поверхня — потрібні гострі канти"),
    "feel_drift_over_crust": ("Свіжий сніг на твердій основі", "Вітер насипав м'якого поверх твердого шару, на крутому може зісковзнути пластом"),
    "feel_forest_ok": ("У лісі щільний, але м'якше", "Дерева гасять вітер і бережуть м'якший сніг"),
    "feel_hard": ("Твердий змерзлий", "Сніг збитий вітром або підмерз після відлиги — відчутно стукає під ногами"),
    "feel_drift_soft": ("Вітер намів м'якого", "Сюди знесло свіжий сніг із хребта — м'якше, ніж на відкритих схилах"),
    "feel_fresh": ("Свіжий м'який сніг", "Нещодавно насипало — приємне м'яке катання"),
    "feel_wet": ("Внизу мокро й липко", "Плюсова температура на низу — сніг важкий і гальмує"),
    "feel_packed_ok": ("Щільний, добре їдеться", "Рівний робочий сніг, впевнено тримає кант"),
    # Snow Pie stratigraphy layers
    "layer_powder": ("Свіжий м'який", "Нещодавно насипало при мінусі — легкий і пухкий шар"),
    "layer_wind": ("Здутий вітром, твердий", "Сильний вітер збив сніжинки в щільну тверду плиту"),
    "layer_packed": ("Осілий щільний", "Укатаний або осілий за кілька днів рівний робочий сніг"),
    "layer_crust": ("Крижана скоринка", "Після дощу чи відлиги змерзла плівка льоду — по ній ковзає все, що лежить зверху"),
    "layer_base": ("Стара тверда основа", "Сніг, що лежить давно й злежався біля самої землі"),
}

KYIV_TZ = ZoneInfo(TIMEZONE)
UA_WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]
COMPASS_UA = ["Пн", "Пн-Сх", "Сх", "Пд-Сх", "Пд", "Пд-Зх", "Зх", "Пн-Зх"]
ASPECT_DEG = {d: i * 45.0 for i, d in enumerate(COMPASS_UA)}


def _deg_to_compass_ua(deg: float) -> str:
    return COMPASS_UA[int(((deg + 22.5) % 360.0) // 45.0)]


def fmt_temp(v: float, decimals: int = 0, unit: str = "°C") -> str:
    """Format temperature with proper typographic minus (−, U+2212) and no negative zero."""
    val = round(float(v), decimals)
    if val == 0:
        val = 0.0
    num = f"{abs(val):.{decimals}f}"
    if val < 0:
        return f"\u2212{num}{unit}"
    if val > 0:
        return f"+{num}{unit}"
    return f"0{unit}" if decimals == 0 else f"0.{'0' * decimals}{unit}"


def _angle_diff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d
GEO_PATH = Path(__file__).resolve().parent / "dragobrat_geo.json"
_GEO_CACHE: dict[str, Any] | None = None


def _load_geo_pistes() -> list[dict[str, Any]]:
    global _GEO_CACHE
    if _GEO_CACHE is None:
        if GEO_PATH.exists():
            _GEO_CACHE = json.loads(GEO_PATH.read_text(encoding="utf-8"))
        else:
            _GEO_CACHE = {"pistes": {"features": []}}
    return _GEO_CACHE.get("pistes", {}).get("features", [])


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _safe(arr: list[Any], idx: int, default: float = 0.0) -> float:
    if not arr or idx < 0 or idx >= len(arr) or arr[idx] is None:
        return default
    return float(arr[idx])


def _score_word(val: float) -> str:
    if val >= 8.2:
        return "Вогонь"
    if val >= 6.8:
        return "Кайф"
    if val >= 5.5:
        return "Норм"
    if val >= 4.0:
        return "Так собі"
    if val >= 2.2:
        return "Погано"
    return "Не варто"


def _status_from_score(val: float) -> tuple[str, str]:
    if val >= 6.8:
        return "good", "Класно"
    if val >= 5.2:
        return "ok", "Норм"
    if val >= 3.4:
        return "warn", "З нюансами"
    return "bad", "Погано"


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
                "feels_like": _safe(h.get("apparent_temperature", []), i, _safe(h.get("temperature_2m", []), i, 0.0)),
                "rh": _safe(h.get("relative_humidity_2m", []), i, 80.0),
                "dew_point": _safe(h.get("dew_point_2m", []), i, -2.0),
                "precip_mm": _safe(h.get("precipitation", []), i, 0.0),
                "rain_mm": _safe(h.get("rain", []), i, 0.0),
                "snow_cm": _safe(h.get("snowfall", []), i, 0.0),
                "snow_depth_cm": round(_safe(h.get("snow_depth", []), i, 0.0) * 100.0, 1),
                "wmo": int(_safe(h.get("weather_code", []), i, 0)),
                "cloud": _safe(h.get("cloud_cover", []), i, 50.0),
                "cloud_low": _safe(h.get("cloud_cover_low", []), i, 0.0),
                "vis_m": _safe(h.get("visibility", []), i, 10000.0),
                "wind_kmh": _safe(h.get("wind_speed_10m", []), i, 0.0),
                "wind_dir_deg": _safe(h.get("wind_direction_10m", []), i, 270.0),
                "gust_kmh": _safe(h.get("wind_gusts_10m", []), i, 0.0),
                "solar_wm2": _safe(h.get("shortwave_radiation", []), i, 0.0),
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
    if vis_m <= 300:
        score = 95.0
    elif vis_m <= 600:
        score = 82.0
    elif vis_m <= 1200:
        score = 64.0
    elif vis_m <= 2500:
        score = 42.0
    elif vis_m <= 5000:
        score = 22.0
    else:
        score = 5.0

    if dew_spread <= 0.8 and rh >= 94 and cloud_low >= 85:
        score = max(score, 72.0)
    elif dew_spread <= 1.2 and rh >= 91 and cloud_low >= 75:
        score = max(score, 52.0)
    elif cloud_low >= 85:
        score = max(score, 32.0)

    if wmo == 48:
        score = max(score, 88.0)
    elif wmo == 45:
        score = max(score, 80.0)

    score_int = int(round(_clamp(score, 0, 100)))
    if score_int >= 75:
        code, label = "milk", "Глухе молоко"
    elif score_int >= 50:
        code, label = "fog", "Щільний туман"
    elif score_int >= 28:
        code, label = "haze", "Димка / плоске світло"
    else:
        code, label = "clear", "Ясно"

    return {
        "score": score_int,
        "code": code,
        "label": label,
        "vis_m": int(round(vis_m)),
        "rh": int(round(rh)),
        "cloud_low": int(round(cloud_low)),
        "dew_spread": round(dew_spread, 1),
        "freezing_fog": wmo == 48,
    }


def _hour_icon(row_top: dict[str, Any], fog_score: int) -> str:
    if row_top["rain_mm"] >= 0.2:
        return "🌧️"
    if row_top["snow_cm"] >= 0.3:
        return "❄️"
    if fog_score >= 70:
        return "🌫️"
    if row_top["gust_kmh"] >= 50:
        return "💨"
    if row_top["cloud"] >= 75:
        return "☁️"
    if row_top["cloud"] >= 35:
        return "⛅"
    return "☀️"


def _build_upcoming_hourly(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    start_idx: int,
    hours_count: int = 18,
) -> list[dict[str, Any]]:
    """Build upcoming hour-by-hour strip starting from the current hour (never past hours!)."""
    strip: list[dict[str, Any]] = []
    end_idx = min(len(base_series), start_idx + hours_count)
    for i in range(start_idx, end_idx):
        b = base_series[i]
        t = top_series[i]
        ft = _fog_level(t["vis_m"], t["rh"], t["temp"] - t["dew_point"], t["cloud_low"], t["wmo"])
        fb = _fog_level(b["vis_m"], b["rh"], b["temp"] - b["dew_point"], b["cloud_low"], b["wmo"])
        strip.append(
            {
                "hour": b["dt"].strftime("%H:%M"),
                "hour_num": b["dt"].hour,
                "date": b["dt"].strftime("%d.%m"),
                "is_now": i == start_idx,
                "icon": _hour_icon(t, ft["score"]),
                "temp_top": round(t["temp"], 1),
                "temp_base": round(b["temp"], 1),
                "snow_cm": round(t["snow_cm"], 1),
                "rain_mm": round(b["rain_mm"], 1),
                "gust_top_kmh": int(round(t["gust_kmh"])),
                "vis_top_km": round(min(t["vis_m"], 15000.0) / 1000.0, 1),
                "vis_base_km": round(min(b["vis_m"], 15000.0) / 1000.0, 1),
                "fog_top_score": ft["score"],
                "fog_base_score": fb["score"],
                "fog_top_code": ft["code"],
            }
        )
    return strip


def _build_hourly_strip(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    target_date: Any,
) -> list[dict[str, Any]]:
    strip: list[dict[str, Any]] = []
    for b, t in zip(base_series, top_series):
        if b["dt"].date() != target_date or not (8 <= b["dt"].hour <= 17):
            continue
        ft = _fog_level(t["vis_m"], t["rh"], t["temp"] - t["dew_point"], t["cloud_low"], t["wmo"])
        fb = _fog_level(b["vis_m"], b["rh"], b["temp"] - b["dew_point"], b["cloud_low"], b["wmo"])
        strip.append(
            {
                "hour": b["dt"].strftime("%H:%M"),
                "hour_num": b["dt"].hour,
                "icon": _hour_icon(t, ft["score"]),
                "temp_top": round(t["temp"], 1),
                "temp_base": round(b["temp"], 1),
                "snow_cm": round(t["snow_cm"], 1),
                "rain_mm": round(b["rain_mm"], 1),
                "gust_top_kmh": int(round(t["gust_kmh"])),
                "vis_top_km": round(min(t["vis_m"], 15000.0) / 1000.0, 1),
                "vis_base_km": round(min(b["vis_m"], 15000.0) / 1000.0, 1),
                "fog_top_score": ft["score"],
                "fog_base_score": fb["score"],
                "fog_top_code": ft["code"],
            }
        )
    return strip


def _build_plain_language(
    overall: float,
    sb: float,
    ski: float,
    fr: float,
    low_base: bool,
    thin_base: bool,
    snow_type_code: str,
    ice_score: int,
    fog_top: dict[str, Any],
    fog_base: dict[str, Any],
    cloud_base_text: str,
    depth_base_cm: float,
    depth_top_cm: float,
    snow_24h_top: float,
    snow_72h_top: float,
    day_max_gust_top: float,
    day_max_temp_base: float,
) -> dict[str, str]:
    """Translate raw telemetry into immediate, honest plain-Ukrainian human language."""
    if low_base:
        verdict_title = "Краще перечекати — снігу ще замало"
        verdict_summary = (
            f"На горі ще тонкий покрив (модель ~{depth_top_cm:.0f} см), тож на перегинах і верху можливі лисини та каміння. "
            + ("Плюс після відлиги/дощу все підмерзло в жорстку кірку — " if ice_score >= 60 else "")
            + "якщо дуже хочеться викататись, їдьте тільки на нижні схили біля лісу й беріть спорядження, яке не шкода."
        )
    elif overall >= 8.0:
        verdict_title = "Вогонь! Пакуйте речі й їдьте"
        verdict_summary = (
            f"Свіжий м'який сніг (+{snow_72h_top:.0f} см за 3 дні), без льоду й крижаних сюрпризів. "
            "Класно буде і тобі на борді, і другу на лижах, і для легкого фрірайду."
        )
    elif overall >= 6.5:
        verdict_title = "Хороший день — сміливо можна кататись"
        verdict_summary = (
            "Комфортне покриття без критичного льоду. "
            + ("Єдиний нюанс — на верху туман/вітер, тому перевірте камеру перед підйомом на Стіг." if fog_top["score"] >= 50 or day_max_gust_top >= 40 else "Спокійно заходять і траси, і легкі з'їзди біля лісу.")
        )
    elif overall >= 5.0:
        verdict_title = "Нормально, але з нюансами"
        if ice_score >= 55:
            verdict_summary = "Кататись можна, але місцями жорстко й слизько — другу на лижах буде простіше, а на сноуборді на крутяках треба обережно."
        elif fog_top["score"] >= 65:
            verdict_summary = f"Сніг нормальний, але верх затягнуло туманом ({cloud_base_text}) — краще триматись Оази та лісу, де є орієнтири."
        elif day_max_temp_base >= 1.5:
            verdict_summary = "Вдень на базі плюс і мокрий сніг — найкраще катання буде з самого ранку до обіду."
        else:
            verdict_summary = "Цілком робочий день без свіжого снігопаду — обирайте схили на карті нижче."
    elif overall >= 2.8:
        verdict_title = "Жорстко: мало снігу на твердій основі" if ice_score >= 52 else "Так собі — без особливого кайфу"
        if ice_score >= 52:
            verdict_summary = "Траси працюють і сніг є, але після відлиги під ним тверда змерзла основа — лижі втримаються краще, на борді на крутяках слизько."
        else:
            reasons: list[str] = []
            if fog_top["score"] >= 65:
                reasons.append("густий туман")
            if day_max_gust_top >= 45:
                reasons.append("сильний вітер")
            if ice_score >= 28 or snow_type_code in ("crust", "icy", "hard", "packed_hard"):
                reasons.append("твердий сніг")
            if not reasons:
                reasons.append("нерівне покриття")
            verdict_summary = f"Середні умови ({' + '.join(reasons)}) — кататись варто хіба якщо вже на місці."
    else:
        verdict_title = "Сиди вдома — кататись зараз погано"
        verdict_summary = "Комбінація льоду, тонкого снігу або важкої погоди — задоволення мінімум, краще дочекатись снігопаду."

    # Plain condition descriptions
    if ice_score >= 75:
        ice_plain = "Ковзанка / лід — дошка буде зриватись на крутяках, лижам потрібні гострі канти"
    elif ice_score >= 52:
        ice_plain = "Слизько й жорстко — на крутих ділянках місцями голий лід"
    elif ice_score >= 30:
        ice_plain = "Твердий змерзлий сніг із крижаною скоринкою — терпимо, але не м'який"
    else:
        ice_plain = "М'яке чіпке покриття — кантуватись легко, льоду майже немає"

    if fog_top["score"] >= 75 and fog_base["score"] >= 75:
        fog_plain = "Глухе молоко скрізь — рельєф не читається, обов'язково світла маска й ліс"
    elif fog_top["score"] >= 75:
        fog_plain = f"Верх (Стіг/Жандарм) у глухому молоці, але внизу біля Оази видно ({cloud_base_text})"
    elif fog_top["score"] >= 50:
        fog_plain = f"Щільний туман на горі — плоске світло, беріть жовту/рожеву лінзу ({cloud_base_text})"
    elif fog_top["score"] >= 28:
        fog_plain = "Хмарно й легка димка — кататись ок, краще контрастна лінза"
    else:
        fog_plain = "Видимість супер — гори чисті, рельєф читається ідеально"

    if day_max_gust_top >= 55:
        wind_plain = "Штормовий вітер зверху — бугелі на Стіг/Жандарм можуть стояти, сніг здуває"
    elif day_max_gust_top >= 40:
        wind_plain = "Сильно задуває на верху — на кріслі буде холодно, затишніше в лісі"
    elif day_max_gust_top >= 25:
        wind_plain = "Помірний гірський вітер — кататись комфортно"
    else:
        wind_plain = "Майже штиль — ідеально на підйомниках і на верху"

    if low_base:
        snow_plain = f"Снігу ще замало (модель ~{depth_top_cm:.0f} см) — є ризик каміння й трави"
    elif snow_24h_top >= 12 or snow_72h_top >= 20:
        snow_plain = f"Насипало свіжого снігу (+{snow_72h_top:.0f} см за 3 дні) — м'яко й пухнасто"
    elif thin_base:
        snow_plain = f"Траси вже покриті (~{depth_top_cm:.0f} см), але для лісу/фрірайду база ще на межі"
    elif snow_72h_top < 2:
        snow_plain = "База хороша, але давно не було свіжого снігу — схили вже добряче розкатані"
    else:
        snow_plain = f"Гарна стабільна база (~{depth_top_cm:.0f} см) із легким оновленням снігу"

    # Kinetic 1-word editorial headline for Living Cross-Section Hero (v10.0)
    if low_base:
        verdict_word = "МАЛО СНІГУ"
    elif snow_type_code == "powder" and overall >= 6.5:
        verdict_word = "СНІГОПАД"
    elif overall >= 7.8:
        verdict_word = "КАТАЙ"
    elif fog_top["score"] >= 75 and overall < 5.5:
        verdict_word = "МОЛОКО"
    elif ice_score >= 65:
        verdict_word = "ЛІД"
    elif overall >= 6.2:
        verdict_word = "ДОБРЕ"
    elif overall >= 4.5:
        verdict_word = "НОРМАЛЬНО"
    elif overall >= 2.8:
        verdict_word = "ТАК СОБІ"
    else:
        verdict_word = "КРАЩЕ ДОМА"

    return {
        "verdict_word": verdict_word,
        "verdict_title": verdict_title,
        "verdict_summary": verdict_summary,
        "sb_word": _score_word(sb),
        "ski_word": _score_word(ski),
        "fr_word": "Рано" if depth_top_cm < 35 else _score_word(fr),
        "ice_plain": ice_plain,
        "fog_plain": fog_plain,
        "wind_plain": wind_plain,
        "snow_plain": snow_plain,
    }


def _build_slopes_map(
    sb_base_score: float,
    ski_base_score: float,
    fr_base_score: float,
    depth_base_cm: float,
    depth_top_cm: float,
    ice_score: int,
    fog_base: dict[str, Any],
    fog_top: dict[str, Any],
    cloud_base_m: int | None,
    day_max_gust_top: float,
    temp_now_base: float,
    temp_now_top: float,
    day_max_temp_base: float,
    snow_72h_top: float,
    webcams: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Compute per-slope live conditions for all 6 areas of the interactive Dragobrat map."""
    fresh_cams = [c for c in (webcams or []) if c.get("is_fresh")]
    cam_by_slope: dict[str, dict[str, Any]] = {}
    for c in fresh_cams:
        sid = c.get("slope_id")
        if sid and sid not in cam_by_slope:
            cam_by_slope[sid] = c

    def _interp_temp(elev: int) -> float:
        ratio = _clamp((elev - ELEVATION_BASE_M) / float(ELEVATION_TOP_M - ELEVATION_BASE_M), 0.0, 1.0)
        return round(temp_now_base + (temp_now_top - temp_now_base) * ratio, 1)

    def _fog_at(elev: int, forest: bool) -> tuple[int, str]:
        ratio = _clamp((elev - ELEVATION_BASE_M) / float(ELEVATION_TOP_M - ELEVATION_BASE_M), 0.0, 1.0)
        sc = fog_base["score"] + (fog_top["score"] - fog_base["score"]) * ratio
        if cloud_base_m is not None:
            if elev >= cloud_base_m + 60:
                sc = max(sc, 78)
            elif elev <= cloud_base_m - 60:
                sc = min(sc, 38)
        if forest:
            sc = max(5, sc - 18)  # trees give depth contrast even in haze/fog!
        sc_i = int(round(_clamp(sc, 0, 100)))
        if sc_i >= 75:
            return sc_i, "Глухе молоко — рельєф не видно"
        if sc_i >= 50:
            return sc_i, "Щільний туман — потрібна світла маска"
        if sc_i >= 28:
            return sc_i, "Легка димка — кататись норм"
        return sc_i, "Хороша видимість"

    defs = [
        {
            "id": "zhandarm",
            "name": "Жандарм (верхній цирк)",
            "short_name": "Жандарм",
            "elevation": "1620–1763 м",
            "elev_mid": 1700,
            "lifts": "Бугель на Жандарм",
            "style": "Відкритий верх · фрірайд і панорама",
            "forest": False,
            "steep_ice_mult": 1.15,
            "wind_mult": 1.15,
            "min_depth": 45.0,
            "fallback_cam": "dragobrat_gk",
            "lon": 24.2305,
            "lat": 48.2345,
            "bearing": 195,
            "pitch": 64,
            "zoom": 14.3,
        },
        {
            "id": "stih",
            "name": "Гора Стіг · ВЛ-1000 / Допельмайр",
            "short_name": "Стіг / ВЛ-1000",
            "elevation": "1450–1704 м",
            "elev_mid": 1620,
            "lifts": "ВЛ-1000 · Допельмайр (ГК «Драгобрат»)",
            "style": "Головні круті траси Драгобрата",
            "forest": False,
            "steep_ice_mult": 1.25,
            "wind_mult": 1.0,
            "min_depth": 35.0,
            "fallback_cam": "dragobrat_gk",
            "lon": 24.2315,
            "lat": 48.2480,
            "bearing": -75,
            "pitch": 62,
            "zoom": 14.5,
        },
        {
            "id": "chaika",
            "name": "Карпатська Чайка",
            "short_name": "Чайка",
            "elevation": "1420–1620 м",
            "elev_mid": 1520,
            "lifts": "Крісельний витяг «Карпатська чайка»",
            "style": "Широкі червоні та сині траси",
            "forest": False,
            "steep_ice_mult": 1.0,
            "wind_mult": 0.85,
            "min_depth": 30.0,
            "fallback_cam": "chaika_base",
            "lon": 24.2367,
            "lat": 48.2444,
            "bearing": -115,
            "pitch": 60,
            "zoom": 14.6,
        },
        {
            "id": "vershyna",
            "name": "Вершина Карпат",
            "short_name": "Вершина",
            "elevation": "1400–1580 м",
            "elev_mid": 1490,
            "lifts": "Крісло · Бугель · Мультиліфт",
            "style": "Центральні траси середньої крутизни",
            "forest": False,
            "steep_ice_mult": 0.95,
            "wind_mult": 0.8,
            "min_depth": 28.0,
            "fallback_cam": "dragobrat_center",
            "lon": 24.2342,
            "lat": 48.2498,
            "bearing": -65,
            "pitch": 60,
            "zoom": 14.6,
        },
        {
            "id": "oaza",
            "name": "СТК «Оаза» (лісова зона)",
            "short_name": "Оаза",
            "elevation": "1350–1460 м",
            "elev_mid": 1390,
            "lifts": "Бугелі СТК «Оаза» · мультиліфт",
            "style": "Затишні траси в лісі — топ у вітер і туман",
            "forest": True,
            "steep_ice_mult": 0.82,
            "wind_mult": 0.55,
            "min_depth": 22.0,
            "fallback_cam": "oaza",
            "lon": 24.2385,
            "lat": 48.2417,
            "bearing": -100,
            "pitch": 58,
            "zoom": 14.8,
        },
        {
            "id": "zhuravel",
            "name": "Схил «Журавель» і ліс",
            "short_name": "Журавель / Ліс",
            "elevation": "1360–1490 м",
            "elev_mid": 1420,
            "lifts": "Бугель «Журавель»",
            "style": "М'який лісовий схил і легкий лісовий фрірайд",
            "forest": True,
            "steep_ice_mult": 0.85,
            "wind_mult": 0.55,
            "min_depth": 25.0,
            "fallback_cam": "zhuravel",
            "lon": 24.2478,
            "lat": 48.2485,
            "bearing": -95,
            "pitch": 56,
            "zoom": 14.8,
        },
    ]

    slopes: list[dict[str, Any]] = []
    for d in defs:
        elev = d["elev_mid"]
        temp_c = _interp_temp(elev)
        fog_sc, fog_word = _fog_at(elev, forest=d["forest"])
        local_ice = int(round(_clamp(ice_score * d["steep_ice_mult"], 0, 100)))
        local_gust = int(round(day_max_gust_top * d["wind_mult"]))
        local_depth = depth_top_cm if elev >= 1550 else depth_base_cm

        # Local slope score adjustments relative to resort baseline
        base_sc = fr_base_score if d["id"] == "zhandarm" else (sb_base_score * 0.52 + ski_base_score * 0.48)
        adj = 0.0
        if d["forest"] and (fog_top["score"] >= 60 or day_max_gust_top >= 42):
            adj += 1.0  # forest shelter bonus in bad top weather
        if not d["forest"] and fog_sc >= 75:
            adj -= 0.9
        if local_gust >= 50:
            adj -= 0.9
        if d["id"] == "stih" and ice_score >= 60:
            adj -= 0.6  # Stih steeps expose ice faster
        if d["forest"] and day_max_temp_base >= 2.0:
            adj -= 0.8  # lower base turns slushy first

        slope_score = round(_clamp(base_sc + adj, 0.5, 10.0), 1)
        if local_depth < d["min_depth"] * 0.6:
            slope_score = min(slope_score, 2.2)
        elif local_depth < d["min_depth"]:
            slope_score = min(slope_score, 4.8)

        sb_loc = round(_clamp(slope_score - (0.5 if local_ice >= 65 and d["id"] in ("stih", "zhandarm") else 0.0), 0.5, 10.0), 1)
        ski_loc = round(_clamp(slope_score + (0.5 if local_ice >= 55 and local_depth >= d["min_depth"] else 0.0), 0.5, 10.0), 1)

        status, status_label = _status_from_score(slope_score)
        if local_depth < d["min_depth"] * 0.65:
            status, status_label = "bad", "Мало снігу"
        elif fog_sc >= 78 and not d["forest"]:
            status, status_label = "bad", "У молоці"

        # Plain-Ukrainian slope commentary
        if local_depth < d["min_depth"] * 0.65:
            plain_summary = (
                f"На схилі «{d['short_name']}» ще замало снігу (~{local_depth:.0f} см по моделі) — "
                + ("відкритий хребет видуває до землі й чорничника, сюди ще рано." if not d["forest"] else "внизу місцями проступає трава, їдьте обережно й не на новому спорядженні.")
            )
        elif fog_sc >= 75 and not d["forest"]:
            plain_summary = f"Зараз тут глухе молоко (вище лінії лісу рельєф повністю зникає). Краще спуститись на Оазу чи Журавель."
        elif local_ice >= 70:
            plain_summary = (
                f"Тут високий ризик жорсткої криги ({local_ice}%). "
                + ("На крутяках Стогу сноуборд буде зриватись, лижам легше на свіжих кантах." if d["id"] == "stih" else "Покриття жорстке — перевірте схил по камері й не розганяйтесь без розвідки.")
            )
        elif d["forest"] and (fog_top["score"] >= 55 or day_max_gust_top >= 40):
            plain_summary = f"Один із найкращих варіантів на сьогодні: дерева захищають від вітру ({local_gust} км/г) і дають нормальний контраст у тумані."
        elif snow_72h_top >= 15 and local_ice < 45:
            plain_summary = f"Свіжий сніг (+{snow_72h_top:.0f} см за 3 дні) зробив цей схил дуже приємним — кайф і на дошці, і на лижах!"
        else:
            plain_summary = f"Спокійні робочі умови (~{fmt_temp(temp_c, 0)}, пориви до {local_gust} км/г). {fog_word}."

        if local_ice >= 70:
            ice_word = "Дуже слизько / лід"
        elif local_ice >= 48:
            ice_word = "Твердо / скоринка"
        elif local_ice >= 28:
            ice_word = "Щільний сніг"
        elif local_ice >= 15:
            ice_word = "Мало льоду"
        else:
            ice_word = "М'яко, без льоду"

        if local_gust >= 50:
            wind_word = f"Здуває ({local_gust} км/г)"
        elif local_gust >= 35:
            wind_word = f"Вітряно ({local_gust} км/г)"
        else:
            wind_word = f"Спокійно ({local_gust} км/г)"

        # Pick live webcam for this slope
        cam = cam_by_slope.get(d["id"])
        if cam is None:
            cam = next((c for c in fresh_cams if c.get("slug") == d["fallback_cam"]), None)
        if cam is None and fresh_cams:
            cam = fresh_cams[0]

        slopes.append(
            {
                "id": d["id"],
                "name": d["name"],
                "short_name": d["short_name"],
                "elevation": d["elevation"],
                "elev_mid": elev,
                "lifts": d["lifts"],
                "style": d["style"],
                "forest": d["forest"],
                "score": slope_score,
                "sb_score": sb_loc,
                "ski_score": ski_loc,
                "sb_word": _score_word(sb_loc),
                "ski_word": _score_word(ski_loc),
                "status": status,
                "status_label": status_label,
                "temp_c": temp_c,
                "ice_score": local_ice,
                "ice_word": ice_word,
                "fog_score": fog_sc,
                "fog_word": fog_word,
                "wind_kmh": local_gust,
                "wind_word": wind_word,
                "plain_summary": plain_summary,
                "cam_slug": cam["slug"] if cam else None,
                "lon": d["lon"],
                "lat": d["lat"],
                "bearing": d["bearing"],
                "pitch": d["pitch"],
                "zoom": d["zoom"],
            }
        )

    return slopes


def _score_trails(
    slopes: list[dict[str, Any]],
    depth_base_cm: float,
    depth_top_cm: float,
    ice_score: int,
    fog_base: dict[str, Any],
    fog_top: dict[str, Any],
    cloud_base_m: int | None,
    freezing_level_m: int,
    day_max_gust_top: float,
    wind_dir_deg: float,
    snow_72h_top: float,
    day_max_temp_base: float,
) -> list[dict[str, Any]]:
    """Score every individual real OSM trail on Dragobrat by elevation, steepness, aspect, wind vector & shelter."""
    pistes = _load_geo_pistes()
    slope_by_id = {s["id"]: s for s in slopes}
    trails: list[dict[str, Any]] = []

    def _status_color(st: str) -> str:
        return {"good": "#8DCB8F", "ok": "#8DCB8F", "warn": "#E3B15A", "bad": "#E2624B", "milk": "#BDB7A9"}.get(st, "#E3B15A")

    for feat in pistes:
        pr = feat.get("properties", {})
        tid = pr.get("trail_id")
        if not tid:
            continue
        zid = pr.get("zone_id", "stih")
        parent = slope_by_id.get(zid) or slopes[0]
        e_top = int(pr.get("elev_top", parent["elev_mid"]))
        e_bot = int(pr.get("elev_bot", parent["elev_mid"] - 80))
        e_mid = (e_top + e_bot) // 2
        steep = float(pr.get("steep_deg", 12.0))
        diff = pr.get("difficulty", "intermediate")
        diff_ua = pr.get("difficulty_ua", "Червона")
        length_m = int(pr.get("length_m", 300))
        drop_m = int(pr.get("drop_m", 60))
        aspect = pr.get("aspect", "Пн-Сх")
        forest = bool(pr.get("forest", False))
        forest_share = float(pr.get("forest_share", 1.0 if forest else 0.0))
        sector = pr.get("sector") or ("forest" if forest else "piste")
        sector_id = pr.get("sector_id") or f"{zid}_{sector}"
        hidden = bool(pr.get("hidden", False))

        # Continuous windward vs leeward landscape physics (w=+1 windward, w=-1 leeward)
        asp_deg = ASPECT_DEG.get(aspect, 45.0)
        w_cos = math.cos(math.radians(asp_deg - wind_dir_deg))
        wind_t = _clamp((day_max_gust_top - PIE_WIND_BASE_KMH) / PIE_WIND_SPAN_KMH, 0.0, 1.0)
        forest_damp = max(0.25, 1.0 - 0.6 * forest_share)
        wind_force = w_cos * wind_t * forest_damp

        if forest_share >= 0.50:
            wind_effect = "sheltered"
            wind_effect_label = "Захищено лісом"
        elif wind_force >= 0.28:
            wind_effect = "scour"
            wind_effect_label = "Вітер в лоб — здуває сніг до твердого"
        elif wind_force <= -0.25 and day_max_gust_top >= 28.0:
            if snow_72h_top >= 4.0:
                wind_effect = "drift"
                wind_effect_label = "Вітер у спину — сюди намітає"
            else:
                wind_effect = "lee_calm"
                wind_effect_label = "Підвітряний — тихіше від вітру"
        elif day_max_gust_top >= 40.0:
            wind_effect = "cross"
            wind_effect_label = "Боковий вітер"
        else:
            wind_effect = "calm"
            wind_effect_label = "Спокійний вітер"

        # 1. Local ice/crust risk based on steepness, solar thaw aspect, continuous wind & forest shelter
        ratio_mid = _clamp((e_mid - ELEVATION_BASE_M) / float(ELEVATION_TOP_M - ELEVATION_BASE_M), 0.0, 1.0)
        temp_e_max = day_max_temp_base - 2.3 * ratio_mid
        local_ice = float(ice_score)
        if steep >= 17.0 or diff == "advanced":
            local_ice += 14.0
        elif steep >= 14.0:
            local_ice += 6.0
        if forest_share >= 0.50 and steep <= 13.0:
            local_ice -= 14.0 * forest_share
        elif forest_share >= 0.35:
            local_ice -= 6.0 * forest_share
        if aspect in ("Пд", "Пд-Сх", "Пд-Зх") and temp_e_max > 0.0:
            local_ice += 6.0
        elif aspect in ("Пн", "Пн-Сх", "Пн-Зх"):
            local_ice -= 5.0
        # Continuous wind scour increases ice/crust; leeward drift softens it
        local_ice += 12.0 * wind_force
        local_ice_i = int(round(_clamp(local_ice, 5, 88)))

        # 2. Local fog / milk check across trail's actual elevation span (top vs bottom!)
        fog_sc = fog_base["score"] + (fog_top["score"] - fog_base["score"]) * ratio_mid
        if cloud_base_m is not None:
            if e_bot >= cloud_base_m + 30:
                fog_sc = max(fog_sc, 82.0)
                fog_label = "Уся траса в молоці"
            elif e_top >= cloud_base_m + 40 and e_bot <= cloud_base_m - 20:
                fog_sc = max(fog_sc, 62.0)
                fog_label = f"Верх вище {cloud_base_m} м у тумані, низ видно"
            elif e_top <= cloud_base_m - 20:
                fog_sc = min(fog_sc, 36.0)
                fog_label = "Нижче хмари — добре видно"
            else:
                fog_label = "На межі туману / плоске світло"
        else:
            fog_label = "Видимість нормальна" if fog_sc < 45 else "Легка димка"

        if forest_share >= 0.50:
            fog_sc = max(8.0, fog_sc - 18.0 * forest_share)
            if "Уся траса" in fog_label:
                fog_label = "Туман, але дерева дають контраст"
        fog_sc_i = int(round(_clamp(fog_sc, 5, 95)))

        # 3. Continuous landscape snow depth (elevation lerp + wind scour/drift)
        depth_e = depth_base_cm + (depth_top_cm - depth_base_cm) * ratio_mid
        depth_mult = 1.0 - 0.25 * max(w_cos, 0.0) * wind_t * forest_damp + 0.20 * max(-w_cos, 0.0) * wind_t * forest_damp
        local_depth = round(max(0.0, depth_e * depth_mult), 1)
        is_wet_bot = e_bot < freezing_level_m - 40 and day_max_temp_base >= 1.5
        wind_exposed = (not forest) and e_top >= 1560 and day_max_gust_top >= 42

        sc = float(parent["score"])
        if diff == "freeride":
            if local_depth < 42:
                sc = min(sc, 2.2)
            elif snow_72h_top < 8:
                sc -= 1.5
            elif snow_72h_top >= 16 and local_ice_i < 45:
                sc += 1.4
        elif diff == "easy" or forest:
            sc += 0.9 if (fog_top["score"] >= 55 or day_max_gust_top >= 40 or ice_score >= 50) else 0.3
        elif diff == "advanced" or steep >= 18.0:
            if local_ice_i >= 60:
                sc -= 0.9

        sc -= 0.85 * wind_force
        if wind_exposed and wind_force < 0.28:
            sc -= 0.35
        if is_wet_bot:
            sc -= 0.6

        sc = round(_clamp(sc, 0.5, 10.0), 1)
        sb_sc = round(_clamp(sc - (0.6 if local_ice_i >= 62 and steep >= 15 else 0.2 if local_ice_i >= 55 else 0.0), 0.5, 10.0), 1)
        ski_sc = round(_clamp(sc + (0.5 if local_ice_i >= 50 and local_depth >= 24 else 0.0), 0.5, 10.0), 1)

        # Status & concise plain-Ukrainian snow feel (zero unexplained jargon)
        if diff == "freeride" and local_depth < 42:
            status = "bad"
            feel_key = "feel_freeride_early"
            summary = f"Для позатрасової лінії снігу ще замало (~{local_depth:.0f} см) — під тонким шаром каміння й чорничник."
        elif local_depth < 18:
            status = "bad"
            feel_key = "feel_thin"
            summary = f"База ще занадто тонка (~{local_depth:.0f} см), на перегинах можливі лисини."
        elif fog_sc_i >= 78 and not forest:
            status = "bad"
            feel_key = "feel_milk"
            summary = f"{fog_label}. Вище лінії лісу рельєф не читається; {wind_effect_label.lower()}."
        elif local_ice_i >= 68:
            status = "bad" if steep >= 15 else "warn"
            feel_key = "feel_ice"
            summary = (
                f"На ухилі {steep:.0f}° тверда слизька основа ({local_ice_i}%), {wind_effect_label.lower()}. "
                + ("Лижі на кантах триматимуть, на борді слизько. " if ski_sc > sb_sc else "")
                + f"{fog_label}."
            )
        elif local_ice_i >= 45:
            status = "warn"
            feel_key = "feel_drift_over_crust" if wind_effect == "drift" else ("feel_forest_ok" if forest else "feel_hard")
            summary = (
                f"{'У лісі сніг тримається м’якше й тихо від вітру' if forest else wind_effect_label + ' — підмерзлий твердий сніг'}. "
                + f"{fog_label}."
            )
        elif snow_72h_top >= 15 and local_ice_i < 40:
            status = "good"
            feel_key = "feel_drift_soft" if wind_effect == "drift" else "feel_fresh"
            summary = f"Кайфове м'яке покриття (+{snow_72h_top:.0f} см за 3 дні), {wind_effect_label.lower()}. {fog_label}."
        elif is_wet_bot:
            status = "warn"
            feel_key = "feel_wet"
            summary = f"Верх траси ({e_top} м) ще тримає, але викат ({e_bot} м) розкисає в мокрий сніг."
        else:
            status = "good" if sc >= 6.2 else "warn"
            feel_key = "feel_packed_ok"
            summary = f"Рівний робочий сніг ({e_top} → {e_bot} м), {wind_effect_label.lower()}. {fog_label}."

        snow_feel, snow_feel_hint = PLAIN_TERMS[feel_key]
        color_snow = _status_color(status)
        color_ice = "#E2624B" if local_ice_i >= 65 else "#E3B15A" if local_ice_i >= 42 else "#8DCB8F"
        color_fog = "#BDB7A9" if fog_sc_i >= 70 else "#E3B15A" if fog_sc_i >= 48 else "#8DCB8F"

        trails.append(
            {
                "id": tid,
                "zone_id": zid,
                "sector": sector,
                "sector_id": sector_id,
                "hidden": hidden,
                "name": pr.get("name", f"Траса {tid}"),
                "difficulty": diff,
                "difficulty_ua": diff_ua,
                "elev_top": e_top,
                "elev_bot": e_bot,
                "drop_m": drop_m,
                "length_m": length_m,
                "steep_deg": steep,
                "aspect": aspect,
                "forest": forest,
                "forest_share": round(forest_share, 2),
                "local_depth_cm": local_depth,
                "mid_lon": pr.get("mid_lon", parent["lon"]),
                "mid_lat": pr.get("mid_lat", parent["lat"]),
                "score": sc,
                "sb_score": sb_sc,
                "ski_score": ski_sc,
                "sb_word": _score_word(sb_sc),
                "ski_word": _score_word(ski_sc),
                "ice_score": local_ice_i,
                "fog_score": fog_sc_i,
                "fog_label": fog_label,
                "wind_effect": wind_effect,
                "wind_effect_label": wind_effect_label,
                "status": status,
                "snow_feel": snow_feel,
                "snow_feel_hint": snow_feel_hint,
                "summary": summary,
                "color_snow": color_snow,
                "color_ice": color_ice,
                "color_fog": color_fog,
            }
        )

    return trails


def _attach_landscape_sectors(
    slopes: list[dict[str, Any]],
    trails: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Aggregate visible trails by (zone_id, sector) with length-weighted landscape scores."""
    def _st_color(st: str) -> str:
        return {"good": "#8DCB8F", "ok": "#8DCB8F", "warn": "#E3B15A", "bad": "#E2624B"}.get(st, "#E3B15A")

    subzones: list[dict[str, Any]] = []
    for s in slopes:
        zid = s["id"]
        vis_trails = [t for t in trails if t["zone_id"] == zid and not t.get("hidden")]
        if vis_trails:
            e_lo = min(t["elev_bot"] for t in vis_trails)
            e_hi = max(t["elev_top"] for t in vis_trails)
            s["elevation"] = f"{e_lo}–{e_hi} м"

        sectors_map: dict[str, dict[str, Any]] = {}
        for sec_key in ("piste", "forest"):
            grp = [t for t in vis_trails if t.get("sector") == sec_key]
            if not grp:
                continue
            w_sum = float(sum(max(100, t["length_m"]) for t in grp))
            sc = round(sum(t["score"] * max(100, t["length_m"]) for t in grp) / w_sum, 1)
            sb_sc = round(sum(t["sb_score"] * max(100, t["length_m"]) for t in grp) / w_sum, 1)
            ski_sc = round(sum(t["ski_score"] * max(100, t["length_m"]) for t in grp) / w_sum, 1)
            ice_sc = int(round(sum(t["ice_score"] * max(100, t["length_m"]) for t in grp) / w_sum))
            fog_sc = int(round(sum(t["fog_score"] * max(100, t["length_m"]) for t in grp) / w_sum))
            depth_avg = round(sum(t["local_depth_cm"] * max(100, t["length_m"]) for t in grp) / w_sum, 1)
            c_lon = round(sum(float(t["mid_lon"]) * max(100, t["length_m"]) for t in grp) / w_sum, 5)
            c_lat = round(sum(float(t["mid_lat"]) * max(100, t["length_m"]) for t in grp) / w_sum, 5)
            e_min = min(t["elev_bot"] for t in grp)
            e_max = max(t["elev_top"] for t in grp)
            best_t = max(grp, key=lambda x: x["score"])
            status, status_label = _status_from_score(sc)
            if fog_sc >= 78 and sec_key == "piste":
                status, status_label = "bad", "У молоці"
            elif all(t["status"] == "bad" for t in grp):
                status, status_label = "bad", best_t["snow_feel"]

            color_snow = _st_color(status)
            color_ice = "#E2624B" if ice_sc >= 65 else "#E3B15A" if ice_sc >= 42 else "#8DCB8F"
            color_fog = "#BDB7A9" if fog_sc >= 70 else "#E3B15A" if fog_sc >= 48 else "#8DCB8F"
            pie_prof = "forest" if sec_key == "forest" else ("ridge" if (zid == "zhandarm" or e_max >= 1620) else "piste")
            sec_title = "Ліс і поза трасою" if sec_key == "forest" else "Траси"
            short_lbl = f"{s['short_name']} · {'Ліс' if sec_key == 'forest' else 'Траси'}"
            if zid in ("oaza", "zhuravel"):
                short_lbl = s["short_name"]
            elif zid == "zhandarm":
                short_lbl = "Жандарм · гребінь"

            sec_obj = {
                "sector_id": f"{zid}_{sec_key}",
                "zone_id": zid,
                "sector": sec_key,
                "label": sec_title,
                "short_label": short_lbl,
                "elevation": f"{e_min}–{e_max} м",
                "score": sc,
                "sb_score": sb_sc,
                "ski_score": ski_sc,
                "sb_word": _score_word(sb_sc),
                "ski_word": _score_word(ski_sc),
                "ice_score": ice_sc,
                "fog_score": fog_sc,
                "depth_cm": depth_avg,
                "wind_kmh": int(round(s["wind_kmh"] * (0.55 if sec_key == "forest" else 1.0))),
                "status": status,
                "status_label": status_label,
                "snow_feel": best_t["snow_feel"],
                "snow_feel_hint": best_t["snow_feel_hint"],
                "summary": best_t["summary"],
                "color_snow": color_snow,
                "color_ice": color_ice,
                "color_fog": color_fog,
                "pie_profile": pie_prof,
                "trail_count": len(grp),
                "centroid_lon": c_lon,
                "centroid_lat": c_lat,
            }
            sectors_map[sec_key] = sec_obj
            subzones.append(sec_obj)

        s["sectors"] = sectors_map
        s["has_both_sectors"] = ("piste" in sectors_map) and ("forest" in sectors_map)
        if s["has_both_sectors"]:
            p_sc = sectors_map["piste"]["score"]
            f_sc = sectors_map["forest"]["score"]
            s["default_sector"] = "forest" if f_sc > p_sc else "piste"
            diff_val = round(abs(f_sc - p_sc), 1)
            if diff_val >= 0.4:
                s["sector_diff_note"] = (
                    f"у лісі сьогодні краще +{diff_val:.1f}"
                    if f_sc > p_sc
                    else f"на трасах сьогодні краще +{diff_val:.1f}"
                )
            else:
                s["sector_diff_note"] = ""
            # Lift pie profile defaults to its default_sector
            s["pie_profile"] = sectors_map[s["default_sector"]]["pie_profile"]
        else:
            only_key = next(iter(sectors_map.keys()), "piste")
            s["default_sector"] = only_key
            s["sector_diff_note"] = ""
            s["pie_profile"] = sectors_map[only_key]["pie_profile"] if only_key in sectors_map else "piste"

    return subzones


def _parse_iso_utc_safe(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def resolve_snow_calibration(
    webcams: list[dict[str, Any]] | None,
    daylight_cache: dict[str, Any] | None,
    top_series: list[dict[str, Any]],
    now_utc: datetime,
    is_daylight: bool,
) -> dict[str, Any]:
    """Single source of truth for slope-webcam snow calibration (median + hysteresis + Smart Night cache).

    Note: Past hourly Open-Meteo values are model reanalysis rather than an on-site weather station,
    so cache-invalidation thresholds (rain >= 3mm, >=3 consecutive hours >= +2.5C) are conservative.
    """
    now_kyiv = now_utc.astimezone(KYIV_TZ)
    cams = webcams or []

    # Step 1: Check live daylight readings from verified slope cameras only (slope_snow_cam=True)
    if is_daylight:
        valid_slope = [
            c
            for c in cams
            if c.get("is_fresh")
            and c.get("slope_snow_cam") is True
            and (c.get("age_hours") if c.get("age_hours") is not None else 0.0) <= WEBCAM_FRESH_CAL_HOURS
            and c.get("snow_cover_pct") is not None
            and (c.get("mean_luma") if c.get("mean_luma") is not None else 100.0) >= 45.0
        ]
        if len(valid_slope) >= SNOW_CONFIRM_MIN_CAMS:
            med_pct = round(statistics.median([float(c["snow_cover_pct"]) for c in valid_slope]), 1)
            prev_confirmed = bool(
                daylight_cache
                and not daylight_cache.get("invalidated")
                and daylight_cache.get("snow_confirmed")
            )
            if med_pct >= SNOW_CONFIRM_ON_PCT:
                confirmed = True
            elif med_pct < SNOW_CONFIRM_OFF_PCT:
                confirmed = False
            else:
                confirmed = prev_confirmed
            return {
                "source": "model+cam" if confirmed else "model",
                "snow_confirmed": confirmed,
                "cam_snow_cover_pct": med_pct,
                "valid_cam_count": len(valid_slope),
                "cache_valid": False,
                "captured_at_kyiv": now_kyiv.strftime("%H:%M"),
                "invalidated": None,
                "hero_path": daylight_cache.get("hero_path") if daylight_cache else None,
                "hero_slug": daylight_cache.get("hero_slug") if daylight_cache else None,
            }

    # Step 2: Night or insufficient live daylight slope cams -> check daylight cache (TTL 18h + weather invalidation)
    if daylight_cache and not daylight_cache.get("invalidated"):
        cap_utc = _parse_iso_utc_safe(daylight_cache.get("captured_at_utc"))
        if cap_utc is not None:
            age_h = (now_utc - cap_utc).total_seconds() / 3600.0
            if 0.0 <= age_h <= DAYLIGHT_CACHE_TTL_HOURS:
                rain_since = 0.0
                warm_streak = 0
                max_warm_streak = 0
                for row in top_series:
                    r_utc = row["dt"].astimezone(timezone.utc)
                    if cap_utc < r_utc <= now_utc:
                        rain_since += float(row.get("rain_mm", 0.0))
                        if float(row.get("temp", -5.0)) >= 2.5:
                            warm_streak += 1
                            max_warm_streak = max(max_warm_streak, warm_streak)
                        else:
                            warm_streak = 0

                inv_reason: str | None = None
                if rain_since >= 3.0:
                    inv_reason = "rain"
                elif max_warm_streak >= 3:
                    inv_reason = "thaw"

                if inv_reason is not None:
                    return {
                        "source": "model",
                        "snow_confirmed": False,
                        "cam_snow_cover_pct": None,
                        "valid_cam_count": 0,
                        "cache_valid": False,
                        "captured_at_kyiv": daylight_cache.get("captured_at_kyiv"),
                        "invalidated": {"reason": inv_reason, "at_utc": now_utc.isoformat()},
                        "hero_path": None,
                        "hero_slug": None,
                    }

                confirmed = bool(daylight_cache.get("snow_confirmed"))
                return {
                    "source": "model+cam_cached" if confirmed else "model",
                    "snow_confirmed": confirmed,
                    "cam_snow_cover_pct": daylight_cache.get("cam_snow_cover_pct"),
                    "valid_cam_count": len(daylight_cache.get("cam_slugs") or []),
                    "cache_valid": True,
                    "captured_at_kyiv": daylight_cache.get("captured_at_kyiv"),
                    "invalidated": None,
                    "hero_path": daylight_cache.get("hero_path"),
                    "hero_slug": daylight_cache.get("hero_slug"),
                }

    return {
        "source": "model",
        "snow_confirmed": False,
        "cam_snow_cover_pct": None,
        "valid_cam_count": 0,
        "cache_valid": False,
        "captured_at_kyiv": None,
        "invalidated": daylight_cache.get("invalidated") if daylight_cache else None,
        "hero_path": None,
        "hero_slug": None,
    }


def select_hero_state(
    fresh_cams: list[dict[str, Any]],
    daylight_cache: dict[str, Any] | None,
    calibration: dict[str, Any],
    is_daylight: bool,
) -> dict[str, Any]:
    """Choose Hero image & honest badge (Claude Block 3 §2.4 priority table)."""
    pref_order = ("dragobrat_gk", "oaza", "chaika_base", "dragobrat_center", "zhuravel")

    def _pick_preferred(pool: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not pool:
            return None
        for slug in pref_order:
            for c in pool:
                if c.get("slug") == slug:
                    return c
        return pool[0]

    if is_daylight:
        slope_day = [c for c in fresh_cams if c.get("slope_snow_cam") and not c.get("is_dark")]
        chosen = _pick_preferred(slope_day) or _pick_preferred(fresh_cams)
        return {
            "mode": "day_live",
            "slug": chosen["slug"] if chosen else None,
            "name": chosen["name"] if chosen else "Драгобрат",
            "short_name": (chosen.get("short_name") or chosen["name"]) if chosen else "Драгобрат",
            "src": (chosen.get("local_path") or chosen.get("url")) if chosen else None,
            "live_url": chosen.get("url") if chosen else None,
            "badge": None,
            "can_toggle_live": False,
            "live_fallback_src": None,
            "live_fallback_url": None,
            "live_fallback_time": None,
        }

    # Night priority #1: Fresh illuminated slope camera (mean_luma >= 35)
    lit_slope = [
        c
        for c in fresh_cams
        if c.get("slope_snow_cam")
        and (c.get("age_hours") if c.get("age_hours") is not None else 99.0) <= WEBCAM_FRESH_CAL_HOURS
        and (c.get("mean_luma") or 0.0) >= NIGHT_DARK_LUMA_THRESHOLD
    ]
    if lit_slope:
        chosen = _pick_preferred(lit_slope)
        t_str = chosen.get("captured_time") or ""
        luma = float(chosen.get("mean_luma") or 0.0)
        cap_hour = int(t_str.split(":")[0]) if ":" in t_str and t_str.split(":")[0].isdigit() else 20
        is_pre_sunset_frame = luma >= 85.0 or (8 <= cap_hour < 16)
        badge_txt = f"Камера · {t_str}".strip(" ·") if is_pre_sunset_frame else f"Ніч · live · {t_str}".strip(" ·")
        return {
            "mode": "night_lit",
            "slug": chosen["slug"],
            "name": chosen["name"],
            "short_name": chosen.get("short_name") or chosen["name"],
            "src": chosen.get("local_path") or chosen.get("url"),
            "live_url": chosen.get("url"),
            "badge": badge_txt,
            "can_toggle_live": False,
            "live_fallback_src": None,
            "live_fallback_url": None,
            "live_fallback_time": t_str,
        }

    # Night priority #2: Valid daylight cache hero snapshot + honest toggle to dark live
    dark_live = _pick_preferred([c for c in fresh_cams if c.get("slope_snow_cam")]) or _pick_preferred(fresh_cams)
    if calibration.get("cache_valid") and daylight_cache and daylight_cache.get("hero_path"):
        cap_t = daylight_cache.get("captured_at_kyiv") or ""
        return {
            "mode": "night_daylight_cache",
            "slug": daylight_cache.get("hero_slug"),
            "name": daylight_cache.get("hero_name") or "Драгобрат",
            "short_name": daylight_cache.get("hero_short_name") or daylight_cache.get("hero_name") or "Стіг",
            "src": daylight_cache["hero_path"],
            "live_url": None,
            "badge": f"Денний кадр · {cap_t}".strip(" ·"),
            "can_toggle_live": dark_live is not None,
            "live_fallback_src": (dark_live.get("local_path") or dark_live.get("url")) if dark_live else None,
            "live_fallback_url": dark_live.get("url") if dark_live else None,
            "live_fallback_time": dark_live.get("captured_time") if dark_live else None,
        }

    # Night priority #3: No lit cam & no valid daylight cache -> dark live cam with honest badge
    return {
        "mode": "night_dark",
        "slug": dark_live["slug"] if dark_live else None,
        "name": dark_live["name"] if dark_live else "Драгобрат",
        "short_name": (dark_live.get("short_name") or dark_live["name"]) if dark_live else "Драгобрат",
        "src": (dark_live.get("local_path") or dark_live.get("url")) if dark_live else None,
        "live_url": dark_live.get("url") if dark_live else None,
        "badge": "Ніч · камери не освітлені",
        "can_toggle_live": False,
        "live_fallback_src": None,
        "live_fallback_url": None,
        "live_fallback_time": dark_live.get("captured_time") if dark_live else None,
    }


def evaluate_moment(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    idx: int,
    webcams: list[dict[str, Any]] | None = None,
    window_hours_day: list[int] | None = None,
    calibration: dict[str, Any] | None = None,
    depth_offset: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Evaluate Dragobrat snow, ice, fog, 6 interactive slopes & rider profiles at index `idx`."""
    cur_base = base_series[idx]
    cur_top = top_series[idx]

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

    snow_temp_num = sum(r["temp"] * r["snow_cm"] for r in past72_top if r["snow_cm"] > 0)
    snow_temp_den = sum(r["snow_cm"] for r in past72_top if r["snow_cm"] > 0)
    avg_snow_temp_top = round(snow_temp_num / snow_temp_den, 1) if snow_temp_den > 0.5 else cur_top["temp"]

    depth_base_model_cm = cur_base["snow_depth_cm"]
    depth_top_model_cm = cur_top["snow_depth_cm"]

    # Open-Meteo 9km grid averages surrounding valleys with Dragobrat peak.
    # Single source of truth for snow calibration:
    # - Days 1-2 receive ONLY an additive offset from today's calibrated depth (never multiply forecast snowfall!).
    # - Current / Day 0 uses resolve_snow_calibration() (median of verified slope cams + hysteresis + night cache).
    # - Heuristic multipliers (x2.2 / x2.6) are explicitly labeled as camera-based estimates in the UI.
    cam_cache_time_kyiv: str | None = None
    if depth_offset is not None and (depth_offset[0] > 0 or depth_offset[1] > 0):
        cam_snow_avg = calibration.get("cam_snow_cover_pct") if calibration else None
        cam_confirms_snow = False
        depth_base_cm = round(max(0.0, depth_base_model_cm + depth_offset[0]), 1)
        depth_top_cm = round(max(0.0, depth_top_model_cm + depth_offset[1]), 1)
        depth_source = "model+cam_offset"
        cam_cache_time_kyiv = calibration.get("captured_at_kyiv") if calibration else None
    elif calibration is not None:
        cam_snow_avg = calibration.get("cam_snow_cover_pct")
        cam_confirms_snow = bool(calibration.get("snow_confirmed"))
        cam_cache_time_kyiv = calibration.get("captured_at_kyiv")
        if cam_confirms_snow and 5.0 <= depth_top_model_cm < 35.0:
            depth_base_cm = round(max(depth_base_model_cm * 2.2, 24.0), 1)
            depth_top_cm = round(max(depth_top_model_cm * 2.6, 30.0), 1)
            depth_source = calibration.get("source", "model+cam")
        else:
            depth_base_cm = depth_base_model_cm
            depth_top_cm = depth_top_model_cm
            depth_source = "model"
    else:
        # Backward-compatible path for direct evaluate_moment(webcams=...) calls
        cams = webcams or []
        has_slope_flag = any("slope_snow_cam" in c for c in cams)
        cam_snow_vals = [
            float(c["snow_cover_pct"])
            for c in cams
            if c.get("is_fresh")
            and c.get("snow_cover_pct") is not None
            and (c.get("slope_snow_cam") is True if has_slope_flag else True)
        ]
        cam_snow_avg = round(statistics.median(cam_snow_vals), 1) if cam_snow_vals else None
        cam_confirms_snow = cam_snow_avg is not None and cam_snow_avg >= SNOW_CONFIRM_ON_PCT

        if cam_confirms_snow and 5.0 <= depth_top_model_cm < 35.0:
            depth_base_cm = round(max(depth_base_model_cm * 2.2, 24.0), 1)
            depth_top_cm = round(max(depth_top_model_cm * 2.6, 30.0), 1)
            depth_source = "model+cam"
        else:
            depth_base_cm = depth_base_model_cm
            depth_top_cm = depth_top_model_cm
            depth_source = "model"

    day_base_rows = [base_series[i] for i in day_indices]
    day_top_rows = [top_series[i] for i in day_indices]

    day_max_temp_base = max(r["temp"] for r in day_base_rows)
    day_min_temp_base = min(r["temp"] for r in day_base_rows)
    day_max_temp_top = max(r["temp"] for r in day_top_rows)
    day_min_temp_top = min(r["temp"] for r in day_top_rows)
    feels_like_day_min = round(min(r.get("feels_like", r["temp"]) for r in day_top_rows), 1)
    day_rain_base = round(sum(r["rain_mm"] for r in day_base_rows), 1)
    day_snow_top = round(sum(r["snow_cm"] for r in day_top_rows), 1)

    max_gust_48h_top = round(max(r["gust_kmh"] for r in past48_top), 1)
    day_max_gust_top = round(max(r["gust_kmh"] for r in day_top_rows), 1)
    day_max_wind_top = round(max(r["wind_kmh"] for r in day_top_rows), 1)

    # 1. ICE RISK
    ice_score = 10.0
    ice_reasons: list[str] = []

    last_thaw_base_i: int | None = None
    last_rain_base_i: int | None = None
    max_t72_base = max(r["temp"] for r in past72_base)
    max_t72_top = max(r["temp"] for r in past72_top)

    for j in range(w72_start, idx + 1):
        if base_series[j]["temp"] >= 0.5:
            last_thaw_base_i = j
        if base_series[j]["rain_mm"] >= 0.2:
            last_rain_base_i = j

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
                    f"За останні 3 дні йшов дощ ({rain_72h_base} мм на базі), а потім вдарив мороз без свіжого снігу ({fresh_after_rain_base} см) — поверхня схопилась у лід"
                )
            elif fresh_after_rain_base < 12.0:
                ice_score = max(ice_score, 58.0)
                ice_reasons.append(
                    f"Після дощу присипало лише {fresh_after_rain_base} см снігу — на крутяках швидко здеруть до льоду"
                )
            else:
                ice_score = max(ice_score, 26.0)
                ice_reasons.append(
                    f"Стару дощову кірку вже добре перекрило свіжим снігом ({fresh_after_rain_base} см)"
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
                    f"Була відлига до +{max_t72_base:.1f}°C, а потім мороз без нового снігу ({fresh_after_thaw_base} см)"
                )
            elif fresh_after_thaw_base < 10.0:
                ice_score = max(ice_score, 48.0)
                ice_reasons.append(
                    f"Була відлига до +{max_t72_base:.1f}°C, зверху тонкий шар нового снігу ({fresh_after_thaw_base} см)"
                )

    if max_t72_top >= 0.5 and frozen_now_top and snow_24h_top < 5.0:
        ice_score = max(ice_score, 80.0)
        ice_reasons.append(
            f"Навіть на верху 1700 м був плюс (+{max_t72_top:.1f}°C) із подальшим заморозком"
        )

    if snow_72h_top < 2.0 and snow_7d_top < 6.0 and depth_top_cm >= 10:
        ice_score += 24.0
        ice_reasons.append(
            f"Давно не падав свіжий сніг ({snow_7d_top} см за тиждень) — схили розкатані до жорсткої підкладки"
        )
    elif snow_72h_top < 3.0 and depth_top_cm >= 10:
        ice_score += 12.0

    if max_gust_48h_top >= 55.0:
        ice_score += 22.0
        ice_reasons.append(
            f"Сильний вітер на верху ({max_gust_48h_top:.0f} км/год) здув м'який сніг у щільну кірку"
        )
    elif max_gust_48h_top >= 40.0:
        ice_score += 12.0
        ice_reasons.append(
            f"Вітер на верху до {max_gust_48h_top:.0f} км/год — на відкритих схилах місцями вітрова кірка"
        )

    if snow_24h_top >= 15.0 and avg_snow_temp_top <= -2.0:
        ice_score -= 28.0
    elif snow_24h_top >= 8.0 and avg_snow_temp_top <= -1.5:
        ice_score -= 16.0

    is_wet_day_base = day_max_temp_base >= 1.5 or day_rain_base >= 1.0
    if is_wet_day_base and cur_base["temp"] >= 1.0:
        ice_score = min(ice_score, 40.0)

    ice_score = int(round(_clamp(ice_score, 0, 88)))
    # If fresh daylight webcams clearly confirm winter snow cover on the slopes (>=45% white slope pixels),
    # avoid contradicting visual reality with "100% sheet ice" — cap at realistic hardpack/crust risk (<=64%).
    if cam_confirms_snow and ice_score > 64:
        ice_score = 62
        ice_reasons.insert(
            0,
            "На камерах є сніг і траси працюють, але після дощу/відлиги за 72 год під снігом можлива тверда змерзла скоринка й слизькі ділянки"
        )

    if ice_score >= 75:
        ice_level, ice_label = "concrete", "Високий лід"
    elif ice_score >= 52:
        ice_level, ice_label = "high", "Твердо / лід"
    elif ice_score >= 30:
        ice_level, ice_label = "medium", "Місцями жорстко"
    else:
        ice_level, ice_label = "low", "М'яко, без льоду"

    if not ice_reasons:
        ice_reasons.append("Стабільний мінус без відлиг і дощу за останні 3 дні")

    # 2. FOG / WHITEOUT
    def _day_fog(rows: list[dict[str, Any]]) -> dict[str, Any]:
        vis_sorted = sorted(r["vis_m"] for r in rows)
        rep_vis = vis_sorted[len(vis_sorted) // 4]
        rep_rh = sorted(r["rh"] for r in rows)[(3 * len(rows)) // 4]
        rep_clow = sorted(r["cloud_low"] for r in rows)[(3 * len(rows)) // 4]
        rep_spread = sorted(r["temp"] - r["dew_point"] for r in rows)[len(rows) // 4]
        fog_wmo = 48 if any(r["wmo"] == 48 for r in rows) else (45 if any(r["wmo"] == 45 for r in rows) else rows[0]["wmo"])
        return _fog_level(rep_vis, rep_rh, rep_spread, rep_clow, fog_wmo)

    fog_base = _day_fog(day_base_rows)
    fog_top = _day_fog(day_top_rows)

    rep_spread_base = max(0.0, cur_base["temp"] - cur_base["dew_point"])
    cloud_base_m = int(round(ELEVATION_BASE_M + 125.0 * rep_spread_base))
    cloud_base_active = fog_top["cloud_low"] >= 70 or fog_base["cloud_low"] >= 70

    cam_top_milk = False
    cam_base_milk = False
    if webcams:
        top_cams = [c for c in webcams if c.get("zone") == "top" and c.get("is_fresh")]
        base_cams = [c for c in webcams if c.get("zone") == "base" and c.get("is_fresh")]
        cam_top_milk = any(c.get("whiteout_likely") for c in top_cams)
        cam_base_milk = any(c.get("whiteout_likely") for c in base_cams)
        if cam_top_milk and fog_top["score"] < 75:
            fog_top["score"] = 78
            fog_top["code"] = "milk"
            fog_top["label"] = "Глухе молоко (по камері)"
        if cam_base_milk and fog_base["score"] < 75:
            fog_base["score"] = 76
            fog_base["code"] = "milk"
            fog_base["label"] = "Молоко внизу (по камері)"

    if fog_top["score"] >= 75 and fog_base["score"] >= 75:
        fog_summary = "Глухе молоко по всій горі (і низ, і верх)"
        lens_advice = "Світла / жовта / прозора маска (S0–S1) + тримайтесь лісу"
    elif fog_top["score"] >= 75:
        fog_summary = "Верх (Стіг/Жандарм) у глухому молоці, внизу біля лісу краще"
        lens_advice = "Жовта / рожева маска (S1) — на верху не видно рельєф"
    elif fog_top["score"] >= 50:
        fog_summary = "Щільний туман / місцями молоко на верху"
        lens_advice = "Контрастна жовта або рожева лінза (S1)"
    elif fog_top["score"] >= 28:
        fog_summary = "Хмарно, плоске світло / легка димка"
        lens_advice = "Універсальна або світла лінза (S1–S2)"
    else:
        fog_summary = "Хороша видимість, без туману"
        lens_advice = "Сонцезахисна або універсальна лінза (S2–S3)"

    if cloud_base_active and ELEVATION_BASE_M <= cloud_base_m <= ELEVATION_TOP_M + 100:
        cloud_base_text = f"Хмара з ~{cloud_base_m} м"
    elif cloud_base_active and cloud_base_m < ELEVATION_BASE_M:
        cloud_base_text = f"Хмара нижче бази (< {ELEVATION_BASE_M} м)"
    else:
        cloud_base_text = "Хмари вище вершин"

    # 3. SNOW TYPE
    low_base = depth_top_cm < 30.0 and depth_base_cm < 20.0
    thin_base = depth_top_cm < 50.0

    if low_base:
        snow_type_code = "low_snow"
        snow_type_emoji = "⛰️"
    elif day_rain_base >= 1.5 or (day_max_temp_base >= 2.0 and day_max_temp_top >= 0.0):
        snow_type_code = "slush"
        snow_type_emoji = "💧"
    elif (snow_24h_top >= 12.0 or snow_72h_top >= 22.0) and avg_snow_temp_top <= -2.0 and ice_score < 45:
        snow_type_code = "powder"
        snow_type_emoji = "❄️"
    elif ice_score >= 65:
        snow_type_code = "ice"
        snow_type_emoji = "🧊"
    elif ice_score >= 40 or max_gust_48h_top >= 50.0:
        snow_type_code = "crust"
        snow_type_emoji = "⚠️"
    else:
        snow_type_code = "good"
        snow_type_emoji = "🎿"
    snow_type_label, snow_type_hint = PLAIN_TERMS[snow_type_code]

    # 4. RIDER SCORES (0..10)
    sb = 7.6
    if depth_top_cm < 15:
        sb -= 4.2
    elif depth_top_cm < 25:
        sb -= 2.4
    elif depth_top_cm < 45:
        sb -= 0.9
    elif depth_top_cm >= 80:
        sb += 0.6
    sb -= (ice_score / 100.0) * 3.8
    if snow_72h_top >= 18 and avg_snow_temp_top <= -2.0:
        sb += 2.2
    elif snow_72h_top >= 8 and avg_snow_temp_top <= -1.0:
        sb += 1.3
    elif snow_24h_top >= 4 and avg_snow_temp_top <= -1.0:
        sb += 0.7
    if day_max_temp_base >= 2.5 or day_rain_base >= 1.5:
        sb -= 2.4
    elif day_max_temp_base >= 1.0:
        sb -= 1.1
    if day_max_gust_top >= 55:
        sb -= 1.0
    elif day_max_gust_top >= 40:
        sb -= 0.4
    if fog_top["score"] >= 75:
        sb -= 1.2 if fog_base["score"] >= 75 else 0.7
    elif fog_top["score"] >= 50:
        sb -= 0.4
    sb = round(_clamp(sb, 0.5, 10.0), 1)

    ski = 7.8
    if depth_top_cm < 15:
        ski -= 4.2
    elif depth_top_cm < 25:
        ski -= 2.4
    elif depth_top_cm < 45:
        ski -= 0.8
    elif depth_top_cm >= 80:
        ski += 0.5
    ski -= (ice_score / 100.0) * 2.9
    if snow_72h_top >= 15 and avg_snow_temp_top <= -2.0:
        ski += 1.8
    elif snow_72h_top >= 6 and avg_snow_temp_top <= -1.0:
        ski += 1.1
    if day_max_temp_base >= 2.5 or day_rain_base >= 1.5:
        ski -= 2.6
    elif day_max_temp_base >= 1.0:
        ski -= 1.2
    if day_max_gust_top >= 55:
        ski -= 0.9
    elif day_max_gust_top >= 40:
        ski -= 0.3
    if fog_top["score"] >= 75:
        ski -= 1.1 if fog_base["score"] >= 75 else 0.6
    elif fog_top["score"] >= 50:
        ski -= 0.3
    ski = round(_clamp(ski, 0.5, 10.0), 1)

    fr = 5.2
    if depth_top_cm < 30:
        fr -= 3.8
    elif depth_top_cm < 50:
        fr -= 2.2
    elif depth_top_cm < 70:
        fr -= 0.7
    elif depth_top_cm >= 90:
        fr += 1.2
    if snow_72h_top >= 25 and avg_snow_temp_top <= -2.5:
        fr += 3.6
    elif snow_72h_top >= 15 and avg_snow_temp_top <= -2.0:
        fr += 2.6
    elif snow_72h_top >= 8 and avg_snow_temp_top <= -1.5:
        fr += 1.4
    elif snow_7d_top < 5:
        fr -= 1.6
    fr -= (ice_score / 100.0) * 3.5
    if max_gust_48h_top >= 55:
        fr -= 1.6
    elif max_gust_48h_top >= 40:
        fr -= 0.8
    if fog_top["score"] >= 75:
        fr -= 1.4 if fog_base["score"] >= 75 else 0.7
    if day_max_temp_top >= 1.0 or day_rain_base >= 1.0:
        fr -= 2.2
    if depth_top_cm < 35:
        fr = min(fr, 3.0)
    elif depth_top_cm < 50:
        fr = min(fr, 5.5)
    fr = round(_clamp(fr, 0.5, 10.0), 1)

    overall = round((sb * 0.4 + ski * 0.35 + fr * 0.25), 1)

    # 5. TIPS, PLAIN LANGUAGE & 6 INTERACTIVE SLOPES
    tips: list[str] = []
    if low_base:
        tips.append(
            f"База снігу ще тонка (~{depth_base_cm:.0f} см внизу / ~{depth_top_cm:.0f} см зверху) — високий ризик каміння й трави, краще дочекатись снігопаду або катати обережно внизу."
        )
    elif thin_base:
        tips.append(
            f"Для легкого фрірайду в лісі база ще на межі (~{depth_top_cm:.0f} см) — обережно з пнями й гілками."
        )
    if ice_score >= 65:
        tips.append(
            "Високий ризик льоду: другу на лижах із гострими кантами буде легше, а на сноуборді на крутяках (Стіг/Чайка) можлива ковзанка."
        )
    elif snow_type_code == "powder":
        tips.append(
            f"Топові умови під свіжий м'який сніг (+{snow_72h_top:.0f} см за 3 дні при {fmt_temp(avg_snow_temp_top, 1)}) — супер і для борда, і для лісового фрірайду."
        )
    if fog_top["score"] >= 75 and fog_base["score"] < 70:
        tips.append(
            f"Верх у глухому молоці ({cloud_base_text}) — катайте на Оазі й Журавлі в лісі, де дерева дають рельєф."
        )
    elif fog_top["score"] >= 75:
        tips.append("Сильне молоко по всій горі — тримайтесь лінії лісу й беріть світлу маску.")
    if day_max_gust_top >= 45:
        tips.append(f"Сильний вітер на верху ({day_max_gust_top:.0f} км/год) — краще захищені лісові схили.")
    if not tips:
        tips.append("Збалансовані умови без критичного льоду й молока — комфортно і на сноуборді, і на лижах.")

    if low_base:
        sb_tip = "Для дошки зараз погано — снігу замало, легко зловити камінь. Краще перечекати снігопад."
        ski_tip = "Для лиж база теж ще тонка — високий ризик подряпати ковзяк."
    elif ice_score >= 65:
        sb_tip = "На борді на крутяках буде слизько — підточи канти й уникай різких закантовок на Стозі."
        ski_tip = "Лижі з гострими кантами втримаються краще за борд, але зранку зверху буде жорстко."
    elif snow_type_code == "powder":
        sb_tip = "Твій день! Свіжий м'який сніг — ідеально для дошки, лісу й під Жандармом."
        ski_tip = "Свіжий м'який сніг — на трасах кайф, а для позатрасового краще ширші лижі."
    elif snow_type_code == "slush":
        sb_tip = "Плюс на базі — сніг гальмуватиме дошку на викатах, краще катати з самого ранку."
        ski_tip = "Після обіду наб'ють важкі мокрі горби — найкращий час з 09:00 до 11:30."
    else:
        sb_tip = "Хороший чіпкий сніг для карвінгу й легких з'їздів біля трас."
        ski_tip = "Комфортні умови для лиж, можна сміливо катати по всій горі."

    plain = _build_plain_language(
        overall=overall,
        sb=sb,
        ski=ski,
        fr=fr,
        low_base=low_base,
        thin_base=thin_base,
        snow_type_code=snow_type_code,
        ice_score=ice_score,
        fog_top=fog_top,
        fog_base=fog_base,
        cloud_base_text=cloud_base_text,
        depth_base_cm=depth_base_cm,
        depth_top_cm=depth_top_cm,
        snow_24h_top=snow_24h_top,
        snow_72h_top=snow_72h_top,
        day_max_gust_top=day_max_gust_top,
        day_max_temp_base=day_max_temp_base,
    )

    slopes = _build_slopes_map(
        sb_base_score=sb,
        ski_base_score=ski,
        fr_base_score=fr,
        depth_base_cm=depth_base_cm,
        depth_top_cm=depth_top_cm,
        ice_score=ice_score,
        fog_base=fog_base,
        fog_top=fog_top,
        cloud_base_m=cloud_base_m if cloud_base_active else None,
        day_max_gust_top=day_max_gust_top,
        temp_now_base=round(cur_base["temp"], 1),
        temp_now_top=round(cur_top["temp"], 1),
        day_max_temp_base=day_max_temp_base,
        snow_72h_top=snow_72h_top,
        webcams=webcams,
    )

    wind_dir_deg = round(cur_top.get("wind_dir_deg", 270.0), 0)
    wind_dir_ua = _deg_to_compass_ua(wind_dir_deg)

    # Reconcile freezing_level_m with actual 1350m/1700m downscaled temperatures so 0C never contradicts HUD
    t_base_now = float(cur_base["temp"])
    t_top_now = float(cur_top["temp"])
    raw_freeze_m = int(round(cur_base["freezing_level_m"]))
    if t_base_now <= 0.0 and t_top_now <= 0.0:
        est_freeze = int(round(ELEVATION_BASE_M + (t_base_now / 0.0065)))
        freezing_level_m = max(400, min(raw_freeze_m, est_freeze))
    elif t_base_now > 0.0 and t_top_now < 0.0:
        frac = t_base_now / max(0.1, t_base_now - t_top_now)
        freezing_level_m = int(round(ELEVATION_BASE_M + frac * (ELEVATION_TOP_M - ELEVATION_BASE_M)))
    else:
        freezing_level_m = max(ELEVATION_TOP_M, raw_freeze_m)

    trails = _score_trails(
        slopes=slopes,
        depth_base_cm=depth_base_cm,
        depth_top_cm=depth_top_cm,
        ice_score=ice_score,
        fog_base=fog_base,
        fog_top=fog_top,
        cloud_base_m=cloud_base_m if cloud_base_active else None,
        freezing_level_m=freezing_level_m,
        day_max_gust_top=day_max_gust_top,
        wind_dir_deg=wind_dir_deg,
        snow_72h_top=snow_72h_top,
        day_max_temp_base=day_max_temp_base,
    )
    subzones = _attach_landscape_sectors(slopes, trails)

    # Backwards-compatible 3 sectors summary derived from slopes
    by_s = {s["id"]: s for s in slopes}
    sectors = [
        {"id": "forest", "emoji": "🌲", "name": "Оаза / Журавель", "elevation": "1350–1460 м · ліс",
         "status": by_s["oaza"]["status"], "label": by_s["oaza"]["status_label"], "note": by_s["oaza"]["plain_summary"]},
        {"id": "pistes", "emoji": "🎿", "name": "Чайка / Вершина", "elevation": "1400–1620 м · траси",
         "status": by_s["chaika"]["status"], "label": by_s["chaika"]["status_label"], "note": by_s["chaika"]["plain_summary"]},
        {"id": "ridge", "emoji": "⛰️", "name": "Стіг / Жандарм", "elevation": "1620–1763 м · верх",
         "status": by_s["zhandarm"]["status"], "label": by_s["zhandarm"]["status_label"], "note": by_s["zhandarm"]["plain_summary"]},
    ]

    if snow_type_code == "powder":
        mood = "powder"
    elif fog_top["score"] >= 60:
        mood = "fog"
    elif ice_score >= 65:
        mood = "ice"
    elif snow_type_code == "slush":
        mood = "slush"
    else:
        mood = "bluebird"

    return {
        "date": cur_base["dt"].strftime("%Y-%m-%d"),
        "weekday_ua": UA_WEEKDAYS[cur_base["dt"].weekday()],
        "display_date": cur_base["dt"].strftime("%d.%m"),
        "mood": mood,
        "snow_type": {
            "code": snow_type_code,
            "label": snow_type_label,
            "hint": snow_type_hint,
            "emoji": snow_type_emoji,
        },
        "scores": {
            "overall": overall,
            "snowboard_piste": sb,
            "ski_piste": ski,
            "light_freeride": fr,
        },
        "plain": plain,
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
            "depth_model_cm": depth_top_model_cm,
            "depth_source": depth_source,
            "cam_snow_cover_pct": cam_snow_avg,
            "cam_cache_time_kyiv": cam_cache_time_kyiv,
            "snow_24h_base_cm": snow_24h_base,
            "snow_24h_top_cm": snow_24h_top,
            "snow_72h_base_cm": snow_72h_base,
            "snow_72h_top_cm": snow_72h_top,
            "snow_7d_top_cm": snow_7d_top,
            "day_snow_top_cm": round(day_snow_top, 1),
            "day_rain_base_mm": day_rain_base,
            "avg_snow_temp_top": avg_snow_temp_top,
            "wind_now_top_kmh": round(cur_top["wind_kmh"], 1),
            "wind_dir_deg": int(wind_dir_deg),
            "wind_dir_ua": wind_dir_ua,
            "feels_like_top": round(cur_top.get("feels_like", cur_top["temp"]), 1),
            "feels_like_day_min": feels_like_day_min,
            "gust_now_top_kmh": round(cur_top["gust_kmh"], 1),
            "day_max_wind_top_kmh": day_max_wind_top,
            "day_max_gust_top_kmh": day_max_gust_top,
            "max_gust_48h_top_kmh": max_gust_48h_top,
            "freezing_level_m": freezing_level_m,
        },
        "slopes": slopes,
        "trails": trails,
        "subzones": subzones,
        "sectors": sectors,
        "rider_tips": {
            "snowboard": sb_tip,
            "ski": ski_tip,
        },
        "tips": tips,
    }


def _select_best_day(forecast_days: list[dict[str, Any]]) -> dict[str, Any]:
    """Pick a 'Топ день' ONLY if it passes minimum quality & snow depth thresholds."""
    candidates = [
        d for d in forecast_days
        if d["scores"]["overall"] >= BEST_DAY_MIN_SCORE
        and d["snow_type"]["code"] != "low_snow"
        and d["metrics"]["depth_top_cm"] >= GOOD_DAY_MIN_DEPTH_CM
    ]
    if candidates:
        best = max(candidates, key=lambda x: x["scores"]["overall"])
        return {
            "has_good_day": True,
            "tier": "good",
            "date": best["date"],
            "display_date": best["display_date"],
            "weekday_ua": best["weekday_ua"],
            "overall": best["scores"]["overall"],
            "snowboard": best["scores"]["snowboard_piste"],
            "ski": best["scores"]["ski_piste"],
            "freeride": best["scores"]["light_freeride"],
            "snow_label": best["snow_type"]["label"],
            "headline": f"Найкращий день: {best['weekday_ua']} {best['display_date']} — {_score_word(best['scores']['overall'])} ({best['scores']['overall']}/10, {best['snow_type']['label']})",
        }

    # No day meets the >= 6.0 "worth going" bar
    fallback = max(forecast_days, key=lambda x: x["scores"]["overall"])
    if fallback["scores"]["overall"] >= 4.5 and fallback["snow_type"]["code"] != "low_snow":
        return {
            "has_good_day": False,
            "tier": "meh",
            "date": None,
            "display_date": fallback["display_date"],
            "weekday_ua": fallback["weekday_ua"],
            "overall": fallback["scores"]["overall"],
            "snowboard": fallback["scores"]["snowboard_piste"],
            "ski": fallback["scores"]["ski_piste"],
            "freeride": fallback["scores"]["light_freeride"],
            "snow_label": fallback["snow_type"]["label"],
            "headline": f"Топ-дня поки немає — максимум {fallback['weekday_ua']} {fallback['display_date']} ({fallback['scores']['overall']}/10, терпимо)",
        }

    return {
        "has_good_day": False,
        "tier": "none",
        "date": None,
        "display_date": fallback["display_date"],
        "weekday_ua": fallback["weekday_ua"],
        "overall": fallback["scores"]["overall"],
        "snowboard": fallback["scores"]["snowboard_piste"],
        "ski": fallback["scores"]["ski_piste"],
        "freeride": fallback["scores"]["light_freeride"],
        "snow_label": fallback["snow_type"]["label"],
        "headline": "Найближчі 5 днів кататись не варто — чекаємо нормального снігу",
    }


def _compact_frame(ev: dict[str, Any], frame_id: str, label: str, sublabel: str) -> dict[str, Any]:
    """Build a lightweight 3D map time-machine snapshot from an evaluated moment."""
    m = ev["metrics"]
    trails = ev.get("trails") or []
    slopes = ev.get("slopes") or []

    def _pick_best(key: str) -> dict[str, Any] | None:
        if not trails:
            return None
        # Prefer actual visible skiable runs (>= 160m length)
        cand = [t for t in trails if not t.get("hidden") and t["length_m"] >= 160] or trails
        best = max(cand, key=lambda t: (t[key], -t["ice_score"], 1 if t["forest"] else 0))
        return {
            "trail_id": best["id"],
            "zone_id": best["zone_id"],
            "sector": best.get("sector", "piste"),
            "name": best["name"],
            "score": best[key],
            "snow_feel": best["snow_feel"],
            "reason": f"{best['name']} ({best[key]}/10 — {best['snow_feel'].lower()}, {best['wind_effect_label'].lower()})",
        }

    cloud_deck = compute_cloud_coverage(ev["fog"]["cloud_base_m"], ev["fog"]["top_1700"]["score"])
    return {
        "id": frame_id,
        "label": label,
        "sublabel": sublabel,
        "temp_top": m["temp_now_top"],
        "temp_base": m["temp_now_base"],
        "gust_top_kmh": m["day_max_gust_top_kmh"],
        "wind_dir_deg": m.get("wind_dir_deg", 270),
        "wind_dir_ua": m.get("wind_dir_ua", "Зх"),
        "cloud_base_m": cloud_deck["cloud_base_m"],
        "cloud_top_m": cloud_deck["cloud_top_m"],
        "cloud_density": cloud_deck["cloud_density"],
        "covered_zones": cloud_deck["covered_zones"],
        "partial_zones": cloud_deck["partial_zones"],
        "clear_zones": cloud_deck["clear_zones"],
        "cloud_coverage_pct": cloud_deck["cloud_coverage_pct"],
        "cloud_status_ua": cloud_deck["cloud_status_ua"],
        "cloud_base_text": ev["fog"]["cloud_base_text"],
        "fog_top_score": ev["fog"]["top_1700"]["score"],
        "vis_top_km": round(float(ev["fog"]["top_1700"].get("vis_m", 10000)) / 1000.0, 1),
        "snow_24h_top_cm": m["snow_24h_top_cm"],
        "best_for_snowboard": _pick_best("sb_score"),
        "best_for_ski": _pick_best("ski_score"),
        "subzones": ev.get("subzones") or [],
        "zones": {
            s["id"]: {
                "status": s["status"],
                "status_label": s["status_label"],
                "score": s["score"],
                "sb_score": s["sb_score"],
                "ski_score": s["ski_score"],
                "ice_score": s["ice_score"],
                "ice_word": s["ice_word"],
                "fog_score": s["fog_score"],
                "fog_word": s["fog_word"],
                "wind_kmh": s["wind_kmh"],
                "wind_word": s["wind_word"],
                "temp_c": s["temp_c"],
                "plain_summary": s["plain_summary"],
                "elevation": s["elevation"],
                "sectors": s.get("sectors") or {},
                "has_both_sectors": bool(s.get("has_both_sectors")),
                "default_sector": s.get("default_sector", "piste"),
                "sector_diff_note": s.get("sector_diff_note", ""),
                "pie_profile": s.get("pie_profile", "piste"),
            }
            for s in slopes
        },
        "trails": {
            t["id"]: {
                "score": t["score"],
                "sb_score": t["sb_score"],
                "ski_score": t["ski_score"],
                "ice_score": t["ice_score"],
                "fog_score": t["fog_score"],
                "fog_label": t["fog_label"],
                "wind_effect": t["wind_effect"],
                "wind_effect_label": t["wind_effect_label"],
                "status": t["status"],
                "snow_feel": t["snow_feel"],
                "snow_feel_hint": t.get("snow_feel_hint", ""),
                "summary": t["summary"],
                "sector": t.get("sector", "piste"),
                "sector_id": t.get("sector_id", f"{t['zone_id']}_piste"),
                "hidden": bool(t.get("hidden", False)),
                "local_depth_cm": t.get("local_depth_cm", 0.0),
                "color_snow": t["color_snow"],
                "color_ice": t["color_ice"],
                "color_fog": t["color_fog"],
            }
            for t in trails
        },
    }


def _build_map_frames(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    now_kyiv: datetime,
    current: dict[str, Any],
    forecast_days: list[dict[str, Any]],
    webcams: list[dict[str, Any]],
    calibration: dict[str, Any] | None = None,
    depth_offset_d12: tuple[float, float] | None = None,
) -> list[dict[str, Any]]:
    """Build 8 time-machine frames: Now + upcoming ski hours (09/11/13/15) + next 3 days."""
    frames: list[dict[str, Any]] = [
        _compact_frame(
            current,
            frame_id="now",
            label="Зараз",
            sublabel=f"{fmt_temp(current['metrics']['temp_now_top'], 0, '°')} · {current['metrics']['wind_dir_ua']} {current['metrics']['day_max_gust_top_kmh']:.0f} км/г",
        )
    ]

    # Pick the next upcoming ski day (today if before 14:00, else tomorrow) for 09/11/13/15 intraday slots
    slot_date = now_kyiv.date() if now_kyiv.hour < 14 else (now_kyiv.date() + timedelta(days=1))
    slot_prefix = "" if slot_date == now_kyiv.date() else "Завтра "
    for hr in (9, 11, 13, 15):
        target = datetime(slot_date.year, slot_date.month, slot_date.day, hr, 0, tzinfo=KYIV_TZ)
        if target <= now_kyiv + timedelta(minutes=25):
            continue
        s_idx = _find_index_at(base_series, target)
        # Evaluate specifically at this single hour (+ adjacent hour) so hourly fog/wind/temp changes show up!
        win = [j for j in (s_idx - 1, s_idx, s_idx + 1) if 0 <= j < len(base_series)]
        is_same_day = slot_date == now_kyiv.date()
        ev = evaluate_moment(
            base_series,
            top_series,
            s_idx,
            webcams=webcams if is_same_day else None,
            window_hours_day=win,
            calibration=calibration if is_same_day else None,
            depth_offset=None if is_same_day else depth_offset_d12,
        )
        frames.append(
            _compact_frame(
                ev,
                frame_id=f"h_{slot_date.isoformat()}_{hr:02d}",
                label=f"{slot_prefix}{hr:02d}:00",
                sublabel=f"{fmt_temp(ev['metrics']['temp_now_top'], 0, '°')} · {ev['metrics']['wind_dir_ua']} {ev['metrics']['day_max_gust_top_kmh']:.0f} км/г",
            )
        )

    # Add upcoming multi-day forecast frames (skip slot_date if already covered at 11:00)
    for d in forecast_days[1:]:
        if d["date"] == slot_date.isoformat():
            continue
        frames.append(
            _compact_frame(
                d,
                frame_id=f"d_{d['date']}",
                label=f"{d['weekday_ua']} {d['display_date']}",
                sublabel=f"{fmt_temp(d['metrics']['temp_now_top'], 0, '°')} · +{d['metrics']['day_snow_top_cm']:.0f} см",
            )
        )
        if len(frames) >= 8:
            break

    frames = frames[:8]
    for i, fr in enumerate(frames):
        fut = frames[i + 1 :]
        cb = fr.get("cloud_base_m")
        dens = float(fr.get("cloud_density") or 0.0)
        if not fut:
            fr["cloud_trend_ua"] = "Кінець таймлайну прогнозу"
            continue
        if dens > 0.05 and cb is not None:
            clearer = next(
                (
                    f for f in fut
                    if float(f.get("cloud_density") or 0.0) <= 0.12
                    or (f.get("cloud_base_m") is not None and int(f["cloud_base_m"]) >= int(cb) + 90)
                    or int(f.get("fog_top_score") or 0) <= 42
                ),
                None,
            )
            low_cbs = [int(f["cloud_base_m"]) for f in fut if f.get("cloud_base_m") is not None and float(f.get("cloud_density") or 0.0) > 0.15]
            min_cb = min(low_cbs) if low_cbs else int(cb)
            if clearer is not None:
                if min_cb < int(cb) - 35 and fut.index(clearer) > 0:
                    fr["cloud_trend_ua"] = f"Далі опускається до {min_cb} м · прояснення {clearer['label']}"
                else:
                    fr["cloud_trend_ua"] = f"Далі піднімається · прояснення {clearer['label']}"
            elif min_cb < int(cb) - 35:
                fr["cloud_trend_ua"] = f"Далі опускається до {min_cb} м · верх лишається в молоці"
            else:
                fr["cloud_trend_ua"] = "Хмара тримається на тому ж рівні найближчі слоти"
        else:
            next_c = next(
                (f for f in fut if float(f.get("cloud_density") or 0.0) > 0.2 and f.get("cloud_base_m") is not None),
                None,
            )
            if next_c is not None:
                fr["cloud_trend_ua"] = f"Ясно до {next_c['label']} · далі хмара опуститься до {next_c['cloud_base_m']} м"
            else:
                fr["cloud_trend_ua"] = "Тримається ясно — хмар на схилах не очікується"
    return frames


def _build_gear_checklist(ev: dict[str, Any]) -> dict[str, Any]:
    """Build deterministic 4-card alpine gear checklist for a single day (layers, goggles, edges/wax, pack)."""
    m = ev["metrics"]
    ice_sc = ev["ice"]["score"]
    fog_sc = ev["fog"]["top_1700"]["score"]
    gust = float(m["day_max_gust_top_kmh"])
    feels = float(m.get("feels_like_day_min", m.get("feels_like_top", m["temp_now_top"])))
    t_top_hi = float(m["temp_day_top"][1])
    t_top_lo = float(m["temp_day_top"][0])
    snow_code = ev["snow_type"]["code"]
    rain_base = float(m.get("day_rain_base_mm", 0.0))

    # 1. Layers (from apparent temperature & wind at 1700 m)
    if feels <= -15.0:
        lay_title = "3 шари + пуховик"
        lay_level = "bad"
    elif feels <= -9.0:
        lay_title = "Термо + фліс + мембрана"
        lay_level = "warn"
    elif rain_base >= 1.0 or t_top_hi >= 0.5:
        lay_title = "Легке термо + водостійка мембрана"
        lay_level = "warn"
    else:
        lay_title = "2 шари + легка мембрана"
        lay_level = "good"
    lay_why = f"відчувається {fmt_temp(feels, 0)} · пориви {gust:.0f} км/г"

    # 2. Goggles / Lens (from top fog score)
    if fog_sc >= 72:
        gog_title = "Жовта / прозора S0–S1"
        gog_hex = "#F2C94C"
        gog_level = "warn"
        gog_why = "молоко на верху — потрібен максимум контрасту"
    elif fog_sc >= 45:
        gog_title = "Рожева / жовта S1"
        gog_hex = "#E892A2"
        gog_level = "warn"
        gog_why = "туман / плоске світло на відкритих схилах"
    elif fog_sc >= 25:
        gog_title = "Універсальна S1–S2"
        gog_hex = "#D5A86E"
        gog_level = "neutral"
        gog_why = "мінлива хмарність, комфортна видимість"
    else:
        gog_title = "Дзеркальна S2–S3"
        gog_hex = "#8FB5CC"
        gog_level = "neutral"
        gog_why = "ясно й відблиски на снігу"

    # 3. Edges & Wax (role-aware text for snowboard vs ski + snow temp wax bar)
    t_snow = round((t_top_lo + t_top_hi) / 2.0, 1)
    if t_snow <= -8.0:
        wax_label = "Холодний парафін (−8…−16°)"
        wax_pos = 18
    elif t_snow <= -2.0:
        wax_label = "Універсальний (−2…−8°)"
        wax_pos = 52
    else:
        wax_label = "Теплий / вологий (0…−2°)"
        wax_pos = 84

    if ice_sc >= 60:
        ed_level = "bad"
        ed_title_both = "Гострі канти обов'язкові"
        ed_title_sb = "Підточи канти під лід"
        ed_title_ski = "Гострі канти + контроль"
        ed_why_both = f"лід {ice_sc}% · {wax_label}"
        ed_why_sb = f"на дошці крутяки слизькі ({ice_sc}%) · {wax_label}"
        ed_why_ski = f"лижі триматимуть на свіжих кантах · {wax_label}"
    elif ice_sc >= 38:
        ed_level = "warn"
        ed_title_both = "Перевір канти перед виїздом"
        ed_title_sb = "Живі канти + універс. парафін"
        ed_title_ski = "Гострі канти — сніг твердий"
        ed_why_both = f"твердий змерзлий сніг ({ice_sc}%) · {wax_label}"
        ed_why_sb = f"на Стозі змерзло · {wax_label}"
        ed_why_ski = f"впевнений тримак по трасах · {wax_label}"
    elif snow_code == "powder":
        ed_level = "good"
        ed_title_both = "Парафін на ковзання"
        ed_title_sb = "Зсунь кріпи трохи назад"
        ed_title_ski = "Ширші лижі + свіжий парафін"
        ed_why_both = f"свіжий м'який сніг · {wax_label}"
        ed_why_sb = f"м'який сніг не буде топити ніс · {wax_label}"
        ed_why_ski = f"краще спливання в м'якому · {wax_label}"
    else:
        ed_level = "good"
        ed_title_both = "Стандартна підготовка"
        ed_title_sb = "Звичайні канти й парафін"
        ed_title_ski = "Звичайні канти й парафін"
        ed_why_both = f"без критичного льоду · {wax_label}"
        ed_why_sb = f"нормальний тримак на трасі · {wax_label}"
        ed_why_ski = f"комфортне ковзання · {wax_label}"

    # 4. Protection & Pack
    if gust >= 45 or feels <= -13:
        pk_title = "Балаклава + теплі рукавиці"
        pk_level = "bad"
        pk_why = f"на хребті обвітрить ({gust:.0f} км/г) · бери термос"
    elif ice_sc >= 55 or snow_code == "low_snow":
        pk_title = "Шолом + захист куприка/колін"
        pk_level = "warn"
        pk_why = "жорстка підкладка або тонкий сніг на перегинах"
    elif snow_code == "powder" and m["depth_top_cm"] >= 50:
        pk_title = "Рюкзак + запасні рукавиці"
        pk_level = "good"
        pk_why = "можна заїжджати в ліс, тримай зв'язок з другом"
    else:
        pk_title = "Баф + теплий чай / вода"
        pk_level = "good"
        pk_why = "спокійна погода без екстриму"

    return {
        "layers": {"title": lay_title, "why": lay_why, "level": lay_level},
        "goggles": {"title": gog_title, "why": gog_why, "level": gog_level, "lens_hex": gog_hex},
        "edges_wax": {
            "title_both": ed_title_both,
            "title_snowboard": ed_title_sb,
            "title_ski": ed_title_ski,
            "why_both": ed_why_both,
            "why_snowboard": ed_why_sb,
            "why_ski": ed_why_ski,
            "level": ed_level,
            "wax_label": wax_label,
            "wax_pos": wax_pos,
            "snow_temp": t_snow,
        },
        "pack": {"title": pk_title, "why": pk_why, "level": pk_level},
    }


def _build_single_snow_profile(
    days_ordered: list[dict[str, Any]],
    cur_date: Any,
    start_date: Any,
    depth_base_cm: float,
    depth_top_cm: float,
    depth_source: str,
    cam_cache_time_kyiv: str | None,
    profile_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Reconstruct 14-day snowpack cross-section for one terrain profile (ridge / piste / forest)."""
    pid = profile_cfg["id"]
    transport_mode = profile_cfg.get("transport_mode", pid)
    elev = float(profile_cfg["elev_m"])
    wind_k = float(profile_cfg["wind_k"])
    shade = float(profile_cfg["shade"])
    groomed = bool(profile_cfg["groomed"])
    sim_wind_bias = float(profile_cfg.get("sim_wind_delta_cm", 0.0))
    ratio = _clamp((elev - ELEVATION_BASE_M) / float(ELEVATION_TOP_M - ELEVATION_BASE_M), 0.0, 1.0)

    anchor = max(1.0, depth_base_cm + (depth_top_cm - depth_base_cm) * ratio)
    net_transport = sim_wind_bias * 0.45
    groomer_loss = 0.0

    raw_layers: list[dict[str, Any]] = []  # bottom (oldest) -> top (newest)
    recent_snow_sum = 0.0

    # Pre-estimate recent snowfall for base remainder
    for d in days_ordered:
        snow_e = d["snow_base"] + (d["snow_top"] - d["snow_base"]) * ratio
        recent_snow_sum += snow_e

    base_rem = max(0.0, anchor - recent_snow_sum)
    if base_rem >= 3.0 or not days_ordered:
        base_name, base_hint = PLAIN_TERMS["layer_base"]
        raw_layers.append(
            {
                "kind": "base",
                "name": base_name,
                "hint": base_hint,
                "cm": max(round(base_rem, 1), 4.0 if anchor >= 4.0 else round(anchor, 1)),
                "date_label": f"до {start_date.strftime('%d.%m')}",
                "event": "старий злежаний сніг",
                "age_days": 14,
                "risk": False,
            }
        )

    for d in days_ordered:
        age_days = (cur_date - d["date"]).days
        d_lbl = d["date"].strftime("%d.%m")
        t_e_max = d["max_t_base"] + (d["max_t_top"] - d["max_t_base"]) * ratio
        t_e_min = d["min_t_base"] + (d["min_t_top"] - d["min_t_base"]) * ratio
        snow_e = d["snow_base"] + (d["snow_top"] - d["snow_base"]) * ratio
        snow_ridge = d["snow_base"] + (d["snow_top"] - d["snow_base"]) * _clamp((1650.0 - ELEVATION_BASE_M) / 350.0, 0.0, 1.0)

        gust_top = d["max_gust"]
        t_ridge = _clamp((gust_top - PIE_WIND_BASE_KMH) / PIE_WIND_SPAN_KMH, 0.0, 1.0)
        t_local = _clamp((gust_top * wind_k - PIE_WIND_BASE_KMH) / PIE_WIND_SPAN_KMH, 0.0, 1.0)
        wind_dir = d.get("wind_dir_deg", 270.0)
        is_west_wind = 225.0 <= (wind_dir % 360.0) <= 315.0

        # Wind transport (dry snow only: t_e_max < 0 and snowfall occurred)
        wind_packed_today = False
        if t_e_max < 0.0 and snow_ridge >= 1.0:
            if transport_mode == "ridge":
                loss = PIE_RIDGE_LOSS_COEF * t_ridge * snow_e
                snow_e = max(0.0, snow_e - loss)
                net_transport -= loss
                if t_ridge >= 0.30:
                    wind_packed_today = True
            elif transport_mode == "forest":
                coef = PIE_FOREST_GAIN_LEE_COEF if is_west_wind else PIE_FOREST_GAIN_OTHER_COEF
                gain = coef * t_ridge * snow_ridge
                snow_e += gain
                net_transport += gain
            else:  # piste / leeward slope
                if sim_wind_bias >= 2.0:
                    gain = 0.14 * t_ridge * snow_ridge
                    snow_e += gain
                    net_transport += gain
                else:
                    loss = PIE_PISTE_LOSS_COEF * t_local * snow_e
                    snow_e = max(0.0, snow_e - loss)
                    net_transport -= loss

        # Melt & rain erosion on top of existing snowpack
        melt = PIE_MELT_CM_PER_DEG * max(0.0, t_e_max) * shade
        rain_here = d["rain_base"] if (d["rain_base"] >= 0.8 and t_e_max > 0.5) else 0.0
        if rain_here > 0.0:
            melt += PIE_RAIN_MELT_CM_PER_MM * rain_here
        if melt > 0.0 and raw_layers:
            rem_melt = melt
            while rem_melt > 0.0 and raw_layers:
                if raw_layers[-1]["cm"] > rem_melt + 1.0:
                    raw_layers[-1]["cm"] = round(raw_layers[-1]["cm"] - rem_melt, 1)
                    rem_melt = 0.0
                elif len(raw_layers) > 1:
                    rem_melt -= raw_layers[-1]["cm"]
                    raw_layers.pop()
                else:
                    raw_layers[-1]["cm"] = max(1.0, round(raw_layers[-1]["cm"] - rem_melt, 1))
                    rem_melt = 0.0

        # Elevation-aware crust horizon (rain or thaw at this profile's elevation + refreeze)
        had_rain_here = rain_here >= 0.8
        thaw_thresh = 1.5 if pid == "forest" else 0.5
        had_thaw_here = t_e_max >= thaw_thresh
        if had_rain_here or (had_thaw_here and t_e_min <= -1.0):
            # Groomer grinds away crusts older than 2 days on piste
            if not (groomed and age_days > 2):
                ev_txt = f"дощ {rain_here:.1f} мм" if had_rain_here else f"відлига {fmt_temp(t_e_max, 0, '°')}"
                cr_name, cr_hint = PLAIN_TERMS["layer_crust"]
                if raw_layers and raw_layers[-1]["kind"] == "crust":
                    raw_layers[-1]["date_label"] = d_lbl
                    raw_layers[-1]["event"] = ev_txt
                    raw_layers[-1]["age_days"] = age_days
                else:
                    raw_layers.append(
                        {
                            "kind": "crust",
                            "name": cr_name,
                            "hint": cr_hint,
                            "cm": 2.5 if had_rain_here else 2.0,
                            "date_label": d_lbl,
                            "event": ev_txt,
                            "age_days": age_days,
                            "risk": False,
                        }
                    )

        # Snowfall deposition + settling + groomer compaction
        if snow_e >= 1.2:
            if wind_packed_today:
                kind = "wind"
                ev_txt = f"вітер {gust_top:.0f} км/г"
            elif age_days <= 3 and t_e_max <= -0.5 and (gust_top * wind_k) < 48.0:
                kind = "powder"
                ev_txt = "холодний снігопад"
            else:
                kind = "packed"
                ev_txt = "осілий сніг"

            eff_cm = snow_e
            if kind == "powder" and age_days >= 1:
                settle = max(PIE_POWDER_SETTLE_FLOOR, 1.0 - PIE_POWDER_SETTLE_PER_DAY * age_days)
                eff_cm *= settle
            if groomed and age_days >= 1:
                before = eff_cm
                eff_cm *= PIE_GROOMER_COMPACT
                groomer_loss += (before - eff_cm) * 0.45
                kind = "packed"
                ev_txt = "укатано ратраком"

            eff_cm = round(max(1.0, eff_cm), 1)
            l_name, l_hint = PLAIN_TERMS[f"layer_{kind}"]
            if raw_layers and raw_layers[-1]["kind"] == kind:
                raw_layers[-1]["cm"] = round(raw_layers[-1]["cm"] + eff_cm, 1)
                raw_layers[-1]["date_label"] = d_lbl
                raw_layers[-1]["age_days"] = age_days
            else:
                raw_layers.append(
                    {
                        "kind": kind,
                        "name": l_name,
                        "hint": l_hint,
                        "cm": eff_cm,
                        "date_label": d_lbl,
                        "event": ev_txt,
                        "age_days": age_days,
                        "risk": False,
                    }
                )

    if not raw_layers:
        b_name, b_hint = PLAIN_TERMS["layer_base"]
        raw_layers.append(
            {
                "kind": "base",
                "name": b_name,
                "hint": b_hint,
                "cm": max(round(anchor, 1), 1.0),
                "date_label": cur_date.strftime("%d.%m"),
                "event": "без свіжих опадів",
                "age_days": 0,
                "risk": False,
            }
        )

    # Keep at most 5 clearest layers (collapse oldest non-crust layers into base)
    while len(raw_layers) > 5:
        merged = False
        for idx_l in range(len(raw_layers) - 1):
            if raw_layers[idx_l]["kind"] != "crust" and raw_layers[idx_l + 1]["kind"] != "crust":
                raw_layers[idx_l]["cm"] = round(raw_layers[idx_l]["cm"] + raw_layers[idx_l + 1]["cm"], 1)
                raw_layers.pop(idx_l + 1)
                merged = True
                break
        if not merged:
            raw_layers[0]["cm"] = round(raw_layers[0]["cm"] + raw_layers[1]["cm"], 1)
            raw_layers.pop(1)

    total_depth = round(
        _clamp(anchor + net_transport - groomer_loss, max(1.0, 0.4 * anchor), 1.5 * anchor),
        1,
    )

    # Scale non-crust layers proportionally so total height matches realistic total_depth
    crust_sum = sum(l["cm"] for l in raw_layers if l["kind"] == "crust")
    other_sum = sum(l["cm"] for l in raw_layers if l["kind"] != "crust")
    if total_depth > 0 and other_sum > 0:
        target_other = max(1.0, total_depth - min(crust_sum, total_depth * 0.25))
        scale = target_other / other_sum
        for l in raw_layers:
            if l["kind"] != "crust":
                l["cm"] = max(1.0, round(l["cm"] * scale, 1))
            else:
                l["cm"] = round(min(l["cm"], max(1.5, total_depth * 0.12)), 1)

    for l in raw_layers:
        l.pop("age_days", None)

    layers_top_down = list(reversed(raw_layers))

    # Keep integer-rounded layer thicknesses summing exactly to total_cm (no 2+3+28=33 vs 32 drift)
    if layers_top_down:
        target_total_i = max(1, int(round(total_depth)))
        rounded_cm = [max(1, int(round(l["cm"]))) for l in layers_top_down]
        diff_i = target_total_i - sum(rounded_cm)
        if diff_i != 0:
            adj_idx = max(range(len(rounded_cm)), key=lambda k: rounded_cm[k])
            if rounded_cm[adj_idx] + diff_i >= 1:
                rounded_cm[adj_idx] += diff_i
        for l_obj, r_cm in zip(layers_top_down, rounded_cm):
            l_obj["cm"] = float(r_cm)
        total_depth = float(sum(rounded_cm))

    buried_crust: dict[str, Any] | None = None
    snow_above_crust = 0.0
    for idx_l, l in enumerate(layers_top_down):
        if l["kind"] == "crust":
            if idx_l > 0 and snow_above_crust >= 1.0:
                l["risk"] = True
                buried_crust = l
            break
        snow_above_crust += l["cm"]

    top_layer = layers_top_down[0]
    if total_depth < 20.0:
        summary = f"Загальний шар тонкий (~{total_depth:.0f} см) — під низом земля й каміння, чекаємо снігопаду."
    elif buried_crust is not None:
        above_cm_i = max(1, int(round(snow_above_crust)))
        if top_layer["kind"] == "powder":
            summary = f"~{above_cm_i} см свіжого снігу лежать на крижаній скоринці від {buried_crust['date_label']} ({buried_crust['event']}) — на крутому тримай канти."
        else:
            summary = f"~{above_cm_i} см здутого снігу лежать на крижаній скоринці від {buried_crust['date_label']} ({buried_crust['event']}) — на крутому тримай канти."
    elif top_layer["kind"] == "crust":
        summary = f"Зверху відкрита крижана скоринка від {top_layer['date_label']} ({top_layer['event']}) — буде твердо й слизько."
    elif top_layer["kind"] == "powder" and top_layer["cm"] >= 10.0:
        summary = f"Зверху ~{top_layer['cm']:.0f} см м'якого свіжого снігу без крижаної скоринки — приємне м'яке катання."
    elif top_layer["kind"] == "wind":
        summary = f"Зверху ~{top_layer['cm']:.0f} см здутого вітром твердого снігу — потрібні гострі канти."
    else:
        summary = f"Однорідний щільний сніг (~{total_depth:.0f} см) без свіжої крижаної скоринки — стабільне робоче покриття."

    return {
        "id": pid,
        "label": profile_cfg["label"],
        "elev_m": int(elev),
        "examples": profile_cfg["examples"],
        "total_cm": total_depth,
        "depth_source": depth_source,
        "cam_cache_time_kyiv": cam_cache_time_kyiv,
        "has_buried_crust": buried_crust is not None,
        "buried_crust_date": buried_crust["date_label"] if buried_crust is not None else None,
        "snow_above_crust_cm": max(1, int(round(snow_above_crust))) if buried_crust is not None else 0,
        "summary": summary,
        "layers": layers_top_down,
    }


def _build_snow_profiles(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    now_idx: int,
    current: dict[str, Any],
    terrain_sim: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Reconstruct 14-day snowpack stratigraphy across 3 classic profiles + 6 DEM landscape zones."""
    cur_date = base_series[now_idx]["dt"].date()
    start_date = cur_date - timedelta(days=13)
    depth_top_cm = round(float(current["metrics"]["depth_top_cm"]), 1)
    depth_base_cm = round(float(current["metrics"].get("depth_base_cm", depth_top_cm)), 1)
    depth_source = current["metrics"].get("depth_source", "model")
    cam_cache_time_kyiv = current["metrics"].get("cam_cache_time_kyiv")

    by_day: dict[Any, dict[str, Any]] = {}
    for i in range(0, now_idx + 1):
        b = base_series[i]
        t = top_series[i]
        d = b["dt"].date()
        if d < start_date:
            continue
        rec = by_day.setdefault(
            d,
            {
                "date": d,
                "snow_base": 0.0,
                "snow_top": 0.0,
                "rain_base": 0.0,
                "max_t_base": -99.0,
                "min_t_base": 99.0,
                "max_t_top": -99.0,
                "min_t_top": 99.0,
                "max_gust": 0.0,
                "wind_dir_deg": 270.0,
            },
        )
        rec["snow_base"] += b["snow_cm"]
        rec["snow_top"] += t["snow_cm"]
        rec["rain_base"] += b["rain_mm"]
        rec["max_t_base"] = max(rec["max_t_base"], b["temp"])
        rec["min_t_base"] = min(rec["min_t_base"], b["temp"])
        rec["max_t_top"] = max(rec["max_t_top"], t["temp"])
        rec["min_t_top"] = min(rec["min_t_top"], t["temp"])
        if t["gust_kmh"] >= rec["max_gust"]:
            rec["max_gust"] = t["gust_kmh"]
            rec["wind_dir_deg"] = float(t.get("wind_dir_deg", 270.0))

    days_ordered = [by_day[d] for d in sorted(by_day.keys())]
    profiles: dict[str, dict[str, Any]] = {}
    for p_cfg in PIE_PROFILES:
        profiles[p_cfg["id"]] = _build_single_snow_profile(
            days_ordered=days_ordered,
            cur_date=cur_date,
            start_date=start_date,
            depth_base_cm=depth_base_cm,
            depth_top_cm=depth_top_cm,
            depth_source=depth_source,
            cam_cache_time_kyiv=cam_cache_time_kyiv,
            profile_cfg=p_cfg,
        )

    # Build zone-linked 14-day stratigraphy for each of the 6 physical landscape zones (v12.0)
    sim_zones = (terrain_sim or {}).get("zones", {})
    zone_profiles: dict[str, dict[str, Any]] = {}
    for zid in ZONE_ORDER:
        z_cfg = LANDSCAPE_ZONES[zid]
        sz = sim_zones.get(zid, {})
        forest_pct = int(sz.get("forest_pct", 50 if z_cfg["wind_k"] <= 0.55 else 15))
        t_mode = "ridge" if z_cfg["wind_k"] >= 1.1 else ("forest" if forest_pct >= 45 else "piste")
        zp_cfg = {
            "id": zid,
            "transport_mode": t_mode,
            "label": z_cfg["landscape_short"],
            "elev_m": int(sz.get("elev_avg_m", z_cfg["base_elev_m"])),
            "examples": f"{z_cfg['lifts_hint']} · {z_cfg['landscape_tag']}",
            "wind_k": float(z_cfg["wind_k"]),
            "shade": float(z_cfg["shade"]),
            "groomed": bool(z_cfg["groomed"]),
            "sim_wind_delta_cm": float(sz.get("sim_wind_delta_cm", 0.0)),
        }
        zp = _build_single_snow_profile(
            days_ordered=days_ordered,
            cur_date=cur_date,
            start_date=start_date,
            depth_base_cm=depth_base_cm,
            depth_top_cm=depth_top_cm,
            depth_source=depth_source,
            cam_cache_time_kyiv=cam_cache_time_kyiv,
            profile_cfg=zp_cfg,
        )
        zp["landscape_name"] = z_cfg["landscape_name"]
        zp["landscape_short"] = z_cfg["landscape_short"]
        zp["landscape_tag"] = z_cfg["landscape_tag"]
        zp["lifts_hint"] = z_cfg["lifts_hint"]
        zp["aspect_ua"] = sz.get("aspect_ua", "Сх")
        zp["slope_deg"] = sz.get("slope_deg", 15.0)
        zp["forest_pct"] = forest_pct
        zp["sim_wind_delta_cm"] = float(sz.get("sim_wind_delta_cm", 0.0))
        zp["sim_surface_label"] = sz.get("sim_surface_label", "")
        zp["sim_ice_pct"] = int(sz.get("sim_ice_pct", current["ice"]["score"]))
        zp["sim_wet_pct"] = int(sz.get("sim_wet_pct", 0))
        zone_profiles[zid] = zp

    default_key = "piste"
    default_prof = profiles[default_key]
    # Expose top-level crust flag if either ridge or piste carries buried crust
    crust_prof = profiles["ridge"] if profiles["ridge"]["has_buried_crust"] else (
        profiles["piste"] if profiles["piste"]["has_buried_crust"] else None
    )

    # Top-level compat mirror stays internally consistent with has_buried_crust
    compat_prof = crust_prof if crust_prof is not None else default_prof

    return {
        "default": default_key,
        "default_zone": (terrain_sim or {}).get("best_zone_id", "stih"),
        "note": "Симуляція по рельєфу за 14 днів погоди (висота, експозиція, вітер, ліс) · не польовий вимір",
        "profiles": profiles,
        "zone_profiles": zone_profiles,
        # Top-level compatibility mirrors
        "total_cm": default_prof["total_cm"],
        "depth_source": depth_source,
        "cam_cache_time_kyiv": cam_cache_time_kyiv,
        "has_buried_crust": crust_prof is not None,
        "buried_crust_date": crust_prof["buried_crust_date"] if crust_prof else None,
        "buried_crust_profile": crust_prof["id"] if crust_prof else None,
        "snow_above_crust_cm": crust_prof["snow_above_crust_cm"] if crust_prof else 0,
        "summary": compat_prof["summary"],
        "layers": compat_prof["layers"],
    }


def _build_snow_stratigraphy(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    now_idx: int,
    current: dict[str, Any],
    terrain_sim: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Alias for multi-profile 14-day snow stratigraphy builder."""
    return _build_snow_profiles(base_series, top_series, now_idx, current, terrain_sim=terrain_sim)


def apply_snow_pie_to_pack_gear(gear: dict[str, Any], snow_pie: dict[str, Any] | None) -> dict[str, Any]:
    """Reconcile today's Protection/Pack gear card with buried-crust risk (checks ridge or piste)."""
    if not gear or not snow_pie:
        return gear
    profiles = snow_pie.get("profiles") if isinstance(snow_pie.get("profiles"), dict) else None
    src: dict[str, Any] | None = None
    where_lbl = ""
    if profiles:
        if profiles.get("ridge", {}).get("has_buried_crust"):
            src = profiles["ridge"]
            where_lbl = "на хребті "
        elif profiles.get("piste", {}).get("has_buried_crust"):
            src = profiles["piste"]
            where_lbl = "на трасах "
    elif snow_pie.get("has_buried_crust"):
        src = snow_pie

    if not src:
        return gear
    pack = gear.get("pack")
    if not pack:
        return gear
    crust_date = src.get("buried_crust_date") or ""
    above_cm = int(src.get("snow_above_crust_cm") or 2)
    if pack.get("level") == "good":
        pack["level"] = "warn"
        pack["title"] = "Шолом + обережно на крутяках"
        pack["why"] = (
            f"{where_lbl}під ~{above_cm} см снігу скоринка від {crust_date} — ризик зриву"
            if crust_date
            else f"{where_lbl}під ~{above_cm} см снігу крижана скоринка — ризик зриву"
        )
    else:
        note = f"{where_lbl}під снігом скоринка від {crust_date}" if crust_date else f"{where_lbl}під снігом скоринка"
        if note not in (pack.get("why") or ""):
            pack["why"] = f"{pack.get('why', '')} · {note}".strip(" ·")
    return gear


def _find_trip_window(forecast_days: list[dict[str, Any]]) -> dict[str, Any]:
    """Scan 10-day forecast for the best consecutive 2-3 day ski trip window."""
    if not forecast_days:
        return {"has_window": False, "headline": "Немає даних прогнозу", "closest_note": ""}

    best_candidate: dict[str, Any] | None = None
    best_rank = -1.0

    for win_len in (3, 2):
        for i in range(0, len(forecast_days) - win_len + 1):
            chunk = forecast_days[i : i + win_len]
            avg_sc = round(sum(d["scores"]["overall"] for d in chunk) / win_len, 1)
            min_sc = min(d["scores"]["overall"] for d in chunk)
            min_depth = min(d["metrics"]["depth_top_cm"] for d in chunk)
            has_low = any(d["snow_type"]["code"] == "low_snow" for d in chunk)
            if avg_sc < BEST_DAY_MIN_SCORE or min_sc < 4.8 or min_depth < GOOD_DAY_MIN_DEPTH_CM or has_low:
                continue
            # Slightly prefer 3-day windows and near-term confident days (days 1..7)
            uncertain_cnt = sum(1 for d in chunk if d.get("is_uncertain"))
            rank = avg_sc + (0.25 if win_len == 3 else 0.0) - (0.35 * uncertain_cnt)
            if rank > best_rank:
                best_rank = rank
                snow_sum = round(sum(d["metrics"]["day_snow_top_cm"] for d in chunk), 1)
                lbl = f"{chunk[0]['weekday_ua']}–{chunk[-1]['weekday_ua']}"
                dates_lbl = f"{chunk[0]['display_date']}–{chunk[-1]['display_date']}"
                best_candidate = {
                    "has_window": True,
                    "start_idx": i,
                    "end_idx": i + win_len - 1,
                    "length_days": win_len,
                    "label": lbl,
                    "dates_label": dates_lbl,
                    "avg_score": avg_sc,
                    "total_snow_cm": snow_sum,
                    "headline": f"Найкраще вікно · {lbl} ({dates_lbl}) · {avg_sc}/10",
                    "closest_day_idx": i,
                    "closest_note": f"+{snow_sum:.0f} см снігу за вікно" if snow_sum >= 2 else "стабільні катальні умови",
                }

    if best_candidate is not None:
        return best_candidate

    # Honest fallback: no 2-3 day window passes >= 6.0 & depth >= 30 cm
    closest_idx = max(range(len(forecast_days)), key=lambda idx_d: forecast_days[idx_d]["scores"]["overall"])
    cd = forecast_days[closest_idx]
    return {
        "has_window": False,
        "start_idx": None,
        "end_idx": None,
        "length_days": 0,
        "label": None,
        "dates_label": None,
        "avg_score": cd["scores"]["overall"],
        "total_snow_cm": round(sum(d["metrics"]["day_snow_top_cm"] for d in forecast_days), 1),
        "headline": f"{len(forecast_days)} днів без вікна ≥ {BEST_DAY_MIN_SCORE:.1f} — краще почекати",
        "closest_day_idx": closest_idx,
        "closest_note": f"найближче до порогу: {cd['weekday_ua']} {cd['display_date']}, {cd['scores']['overall']}/10",
    }


def score_all(collected: dict[str, Any]) -> dict[str, Any]:
    """Run full Dragobrat assessment: current + hourly strips + 10-day trip planner + snow stratigraphy + gear."""
    now_kyiv = datetime.fromisoformat(collected["collected_at_kyiv"]).astimezone(KYIV_TZ)
    base_series = _parse_hourly_series(collected["weather"]["base_1350"])
    top_series = _parse_hourly_series(collected["weather"]["top_1700"])
    webcams = collected.get("webcams", [])

    # Parse daily sunrise / sunset times by ISO date
    sun_by_date: dict[str, dict[str, str]] = {}
    daily_raw = collected["weather"]["base_1350"].get("daily") or {}
    d_times = daily_raw.get("time") or []
    d_sr = daily_raw.get("sunrise") or []
    d_ss = daily_raw.get("sunset") or []
    for k, d_iso in enumerate(d_times):
        sr_s = str(d_sr[k])[-5:] if k < len(d_sr) and d_sr[k] else "08:05"
        ss_s = str(d_ss[k])[-5:] if k < len(d_ss) and d_ss[k] else "16:40"
        sun_by_date[d_iso] = {"sunrise": sr_s, "sunset": ss_s}

    now_idx = _find_index_at(base_series, now_kyiv)
    now_utc = _parse_iso_utc_safe(collected.get("collected_at_utc")) or now_kyiv.astimezone(timezone.utc)
    daylight_info = collected.get("daylight") or {
        "is_daylight": 8 <= now_kyiv.hour <= 16,
        "daylight_source": "fallback",
    }
    is_daylight = bool(daylight_info.get("is_daylight", True))
    daylight_cache = collected.get("daylight_cache")

    snow_calibration = resolve_snow_calibration(
        webcams=webcams,
        daylight_cache=daylight_cache,
        top_series=top_series,
        now_utc=now_utc,
        is_daylight=is_daylight,
    )

    current = evaluate_moment(
        base_series,
        top_series,
        now_idx,
        webcams=webcams,
        calibration=snow_calibration,
    )
    current["gear"] = _build_gear_checklist(current)

    # Additive offset for Days 1-2 ONLY (never multiply future snowfall; Days 3-9 stay pure model)
    depth_offset_d12: tuple[float, float] | None = None
    if snow_calibration.get("snow_confirmed") and not snow_calibration.get("invalidated"):
        off_base = round(max(0.0, current["metrics"]["depth_base_cm"] - base_series[now_idx]["snow_depth_cm"]), 1)
        off_top = round(max(0.0, current["metrics"]["depth_top_cm"] - top_series[now_idx]["snow_depth_cm"]), 1)
        if off_top > 0.0 or off_base > 0.0:
            depth_offset_d12 = (off_base, off_top)

    today = now_kyiv.date()
    tomorrow = today + timedelta(days=1)

    forecast_days: list[dict[str, Any]] = []
    for offset in range(FORECAST_DAYS):
        d = today + timedelta(days=offset)
        if offset == 0:
            day_eval = dict(current)
            day_eval["is_today"] = True
        else:
            target = datetime(d.year, d.month, d.day, 11, 0, tzinfo=KYIV_TZ)
            d_idx = _find_index_at(base_series, target)
            day_eval = evaluate_moment(
                base_series,
                top_series,
                d_idx,
                webcams=None,
                calibration=snow_calibration if offset <= 2 else None,
                depth_offset=depth_offset_d12 if offset <= 2 else None,
            )
            day_eval["is_today"] = False
            day_eval["gear"] = _build_gear_checklist(day_eval)
        day_eval["day_idx"] = offset
        day_eval["is_weekend"] = d.weekday() >= 5
        day_eval["is_uncertain"] = offset >= 7
        sun = sun_by_date.get(day_eval["date"], {"sunrise": "08:05", "sunset": "16:40"})
        day_eval["sunrise"] = sun["sunrise"]
        day_eval["sunset"] = sun["sunset"]
        day_eval["hourly_strip"] = (
            _build_upcoming_hourly(base_series, top_series, now_idx, hours_count=12)
            if offset == 0
            else _build_hourly_strip(base_series, top_series, d)
        )
        # Drop heavy trails/slopes/subzones arrays from future days to keep latest.json lightweight & fast
        if offset > 0:
            day_eval.pop("trails", None)
            day_eval.pop("slopes", None)
            day_eval.pop("subzones", None)
        forecast_days.append(day_eval)

    best_day = _select_best_day(forecast_days)
    trip_window = _find_trip_window(forecast_days)

    # Run deterministic 14-day 2D/3D terrain snowpack & weather simulation over real DEM (v12.0)
    terrain_sim = run_terrain_simulation(
        base_series=base_series,
        top_series=top_series,
        now_idx=now_idx,
        current_metrics=current["metrics"],
        base_ice_score=int(current["ice"]["score"]),
    )
    current["plain"]["sim_insight"] = terrain_sim["insight"]

    snow_pie = _build_snow_stratigraphy(base_series, top_series, now_idx, current, terrain_sim=terrain_sim)

    # Single Source of Truth per landscape zone: unify terrain_sim, zone_profiles & slopes/sectors
    sim_zones = terrain_sim.get("zones", {})
    zone_profiles = snow_pie.get("zone_profiles", {})
    for sl in current.get("slopes", []):
        zid = sl["id"]
        sz = sim_zones.get(zid)
        zp = zone_profiles.get(zid)
        if not sz:
            continue
        has_crust = bool(zp and zp.get("has_buried_crust"))
        unified_ice = max(int(sl.get("ice_score", 0)), int(sz.get("sim_ice_pct", 0)))
        if has_crust:
            unified_ice = max(unified_ice, 46)
        unified_ice = min(95, unified_ice)
        sz["sim_ice_pct"] = unified_ice
        sl["ice_score"] = unified_ice
        if zp:
            zp["sim_ice_pct"] = unified_ice

        # Keep surface label coherent with buried crust & wind scour
        surf_lbl = sz["sim_surface_label"]
        if has_crust and float(sz.get("sim_wind_delta_cm", 0.0)) <= -1.5:
            surf_lbl = "Здуто · скоринка під снігом"
        elif has_crust and unified_ice >= 45:
            surf_lbl = "Є крижана скоринка"
        elif unified_ice >= 55:
            surf_lbl = "Твердий змерзлий сніг"
        sz["sim_surface_label"] = surf_lbl
        if zp:
            zp["sim_surface_label"] = surf_lbl

        # Sync ice_word from unified_ice & crust
        if unified_ice >= 70:
            sl["ice_word"] = "Дуже слизько / лід"
        elif has_crust:
            sl["ice_word"] = "Скоринка під снігом"
        elif unified_ice >= 48:
            sl["ice_word"] = "Твердо / скоринка"
        elif unified_ice >= 28:
            sl["ice_word"] = "Щільний сніг"
        elif unified_ice >= 15:
            sl["ice_word"] = "Мало льоду"
        else:
            sl["ice_word"] = "М'яко, без льоду"

        # Prevent contradictory "вітер у спину — сюди намітає" when DEM simulation shows ridge scour
        if float(sz.get("sim_wind_delta_cm", 0.0)) <= -1.5:
            for key_txt in ("plain_summary", "summary"):
                if isinstance(sl.get(key_txt), str) and "вітер у спину" in sl[key_txt].lower():
                    sl[key_txt] = re.sub(
                        r"вітер у спину[^.!;]*",
                        "відкритий гребінь — вітер здуває сніг до твердого",
                        sl[key_txt],
                        flags=re.IGNORECASE,
                    )
            for sec_obj in (sl.get("sectors") or {}).values():
                if isinstance(sec_obj, dict):
                    sec_obj["ice_score"] = max(int(sec_obj.get("ice_score", 0)), unified_ice)
                    sec_obj["color_ice"] = (
                        "#E2624B" if sec_obj["ice_score"] >= 65 else "#E3B15A" if sec_obj["ice_score"] >= 42 else "#8DCB8F"
                    )
                    if isinstance(sec_obj.get("summary"), str) and "вітер у спину" in sec_obj["summary"].lower():
                        sec_obj["summary"] = re.sub(
                            r"вітер у спину[^.!;]*",
                            "відкритий гребінь — вітер здуває сніг до твердого",
                            sec_obj["summary"],
                            flags=re.IGNORECASE,
                        )
        else:
            for sec_obj in (sl.get("sectors") or {}).values():
                if isinstance(sec_obj, dict):
                    sec_obj["ice_score"] = max(int(sec_obj.get("ice_score", 0)), unified_ice)
                    sec_obj["color_ice"] = (
                        "#E2624B" if sec_obj["ice_score"] >= 65 else "#E3B15A" if sec_obj["ice_score"] >= 42 else "#8DCB8F"
                    )
                    if float(sz["sim_wind_delta_cm"]) < 1.5 and isinstance(sec_obj.get("summary"), str) and "вітер у спину" in sec_obj["summary"].lower():
                        sec_obj["summary"] = re.sub(
                            r"вітер у спину[^.!;]*",
                            "вітер без значного надуву",
                            sec_obj["summary"],
                            flags=re.IGNORECASE,
                        )

        sl["landscape_name"] = sz["landscape_name"]
        sl["landscape_short"] = sz["landscape_short"]
        sl["landscape_tag"] = sz["landscape_tag"]
        sl["lifts_hint"] = sz["lifts_hint"]
        sl["sim_depth_cm"] = sz["sim_depth_cm"]
        sl["sim_fresh_cm"] = sz["sim_fresh_cm"]
        sl["sim_wind_delta_cm"] = sz["sim_wind_delta_cm"]
        sl["sim_ice_pct"] = unified_ice
        sl["sim_wet_pct"] = sz["sim_wet_pct"]
        sl["sim_aspect_ua"] = sz["aspect_ua"]
        sl["sim_slope_deg"] = sz["slope_deg"]
        sl["forest_pct"] = sz["forest_pct"]
        sl["sim_surface_label"] = surf_lbl
        sl["sim_surface_detail"] = sz["sim_surface_detail"]

    apply_snow_pie_to_pack_gear(current["gear"], snow_pie)
    if forecast_days and forecast_days[0].get("gear") is not current["gear"]:
        apply_snow_pie_to_pack_gear(forecast_days[0]["gear"], snow_pie)

    alerts: list[dict[str, Any]] = []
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
                "title": "Насувається свіжий снігопад!",
                "text": (
                    f"Прогноз бачить +{upcoming_snow:.0f} см снігу найближчими днями. "
                    f"Найкращий пік: {best_pow['weekday_ua']} {best_pow['display_date']}."
                ),
                "fingerprint": f"powder-{best_pow['date']}-{int(upcoming_snow // 5) * 5}",
            }
        )

    if current["ice"]["score"] >= 65:
        alerts.append(
            {
                "type": "ice_warning",
                "severity": "warn",
                "emoji": "🧊",
                "title": "Обережно — на схилах лід!",
                "text": current["ice"]["reasons"][0],
                "fingerprint": f"ice-{current['date']}-{current['ice']['level']}",
            }
        )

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

    timeline: list[dict[str, Any]] = []
    now_timeline_idx = 0
    for i in range(0, len(base_series), 3):
        b = base_series[i]
        t = top_series[i]
        is_past = i <= now_idx
        if is_past:
            now_timeline_idx = len(timeline)
        timeline.append(
            {
                "time": b["time"],
                "label": b["dt"].strftime("%d.%m %H:%M"),
                "short_label": b["dt"].strftime("%d.%m"),
                "is_past": is_past,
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

    # Sort fresh webcams: illuminated/daylight slope cams first, other lit cams next, dark night cams last
    def _cam_sort_key(c: dict[str, Any]) -> tuple[int, int, float]:
        is_dark = bool(c.get("is_dark"))
        is_slope = bool(c.get("slope_snow_cam"))
        return (1 if is_dark else 0, 0 if is_slope else 1, -float(c.get("elevation_m") or 0))

    fresh_cams = sorted([c for c in webcams if c.get("is_fresh")], key=_cam_sort_key)
    stale_cams = [c for c in webcams if not c.get("is_fresh")]
    hero_state = select_hero_state(
        fresh_cams=fresh_cams,
        daylight_cache=daylight_cache,
        calibration=snow_calibration,
        is_daylight=is_daylight,
    )

    # Map frames need slopes/trails on forecast_days[1..4], so build them cleanly from base/top series
    map_frame_days: list[dict[str, Any]] = [current]
    for offset in range(1, 5):
        d = today + timedelta(days=offset)
        target = datetime(d.year, d.month, d.day, 11, 0, tzinfo=KYIV_TZ)
        d_idx = _find_index_at(base_series, target)
        map_frame_days.append(
            evaluate_moment(
                base_series,
                top_series,
                d_idx,
                webcams=None,
                calibration=snow_calibration if offset <= 2 else None,
                depth_offset=depth_offset_d12 if offset <= 2 else None,
            )
        )
    map_frames = _build_map_frames(
        base_series,
        top_series,
        now_kyiv,
        current,
        map_frame_days,
        webcams,
        calibration=snow_calibration,
        depth_offset_d12=depth_offset_d12,
    )
    if map_frames:
        f0 = map_frames[0]
        current["cloud_deck"] = {
            "cloud_base_m": f0.get("cloud_base_m"),
            "cloud_top_m": f0.get("cloud_top_m"),
            "cloud_density": f0.get("cloud_density", 0.0),
            "covered_zones": f0.get("covered_zones", []),
            "partial_zones": f0.get("partial_zones", []),
            "clear_zones": f0.get("clear_zones", []),
            "cloud_coverage_pct": f0.get("cloud_coverage_pct", 0),
            "cloud_status_ua": f0.get("cloud_status_ua", ""),
            "cloud_trend_ua": f0.get("cloud_trend_ua", ""),
        }

    return {
        "updated_at_kyiv": now_kyiv.strftime("%d.%m.%Y %H:%M"),
        "updated_iso_kyiv": now_kyiv.isoformat(),
        "current_hour_kyiv": now_kyiv.hour,
        "daylight": {
            "is_daylight": is_daylight,
            "daylight_source": daylight_info.get("daylight_source", "fallback"),
            "sunrise_kyiv": daylight_info.get("sunrise_kyiv"),
            "sunset_kyiv": daylight_info.get("sunset_kyiv"),
        },
        "hero_state": hero_state,
        "snow_calibration": snow_calibration,
        "timelapse": collected.get("timelapse") or {"cams": [], "frames": {}, "sun_windows": [], "day_ticks": []},
        "current": current,
        "terrain_sim": terrain_sim,
        "snow_pie": snow_pie,
        "trip_window": trip_window,
        "sun_today": sun_by_date.get(today.isoformat(), {"sunrise": "08:05", "sunset": "16:40"}),
        "map_frames": map_frames,
        "hourly_today": _build_upcoming_hourly(base_series, top_series, now_idx, hours_count=16),
        "hourly_tomorrow": _build_hourly_strip(base_series, top_series, tomorrow),
        "forecast_days": forecast_days,
        "best_day": best_day,
        "alerts": alerts,
        "timeline": timeline,
        "now_timeline_idx": now_timeline_idx,
        "webcams": fresh_cams,
        "stale_webcams": stale_cams,
        "news": collected.get("news", []),
    }
