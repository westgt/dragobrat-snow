"""Unit tests for Dragobrat snow, ice, fog ('молоко') and riding profile scorer."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from src.scorer import (
    _build_gear_checklist,
    _build_map_frames,
    _build_snow_stratigraphy,
    _find_trip_window,
    _select_best_day,
    evaluate_moment,
)

KYIV = ZoneInfo("Europe/Kyiv")


def _make_series(
    hours: int = 192,
    temp: float = -5.0,
    rh: float = 82.0,
    dew_spread: float = 3.0,
    rain_mm: float = 0.0,
    snow_cm: float = 0.0,
    depth_cm: float = 85.0,
    vis_m: float = 12000.0,
    cloud_low: float = 20.0,
    gust_kmh: float = 18.0,
    wind_kmh: float = 10.0,
    wind_dir_deg: float = 270.0,
    wmo: int = 1,
    overrides: dict[int, dict] | None = None,
) -> list[dict]:
    start = datetime(2026, 1, 10, 0, 0, tzinfo=KYIV)
    rows = []
    overrides = overrides or {}
    for i in range(hours):
        dt = start + timedelta(hours=i)
        row = {
            "time": dt.strftime("%Y-%m-%dT%H:%M"),
            "dt": dt,
            "temp": temp,
            "feels_like": temp - 3.0,
            "rh": rh,
            "dew_point": temp - dew_spread,
            "precip_mm": rain_mm + snow_cm,
            "rain_mm": rain_mm,
            "snow_cm": snow_cm,
            "snow_depth_cm": depth_cm,
            "wmo": wmo,
            "cloud": cloud_low,
            "cloud_low": cloud_low,
            "vis_m": vis_m,
            "wind_kmh": wind_kmh,
            "gust_kmh": gust_kmh,
            "wind_dir_deg": wind_dir_deg,
            "freezing_level_m": 1200.0 if temp < 0 else 1900.0,
        }
        if i in overrides:
            row.update(overrides[i])
        rows.append(row)
    return rows


def test_powder_day_scores_high_and_low_ice():
    idx = 180  # 12:00 on day 7
    # Add 24 cm of cold snow across the last 24h
    ov_top = {i: {"snow_cm": 1.2, "temp": -7.0} for i in range(idx - 20, idx)}
    ov_base = {i: {"snow_cm": 1.0, "temp": -4.5} for i in range(idx - 20, idx)}
    base = _make_series(temp=-4.0, depth_cm=75.0, overrides=ov_base)
    top = _make_series(temp=-7.0, depth_cm=105.0, overrides=ov_top)

    res = evaluate_moment(base, top, idx)
    assert res["snow_type"]["code"] == "powder"
    assert res["ice"]["score"] < 25
    assert res["scores"]["snowboard_piste"] >= 8.5
    assert res["scores"]["ski_piste"] >= 8.5
    assert res["scores"]["light_freeride"] >= 8.0


def test_rain_then_freeze_creates_concrete_ice_and_hurts_snowboard_more():
    idx = 180
    # 30 hours ago: warm +2.5C with rain on base, then froze to -6C with 0 fresh snow
    ov_base = {i: {"temp": 2.5, "rain_mm": 1.5} for i in range(idx - 36, idx - 28)}
    ov_top = {i: {"temp": 0.6, "rain_mm": 0.5} for i in range(idx - 36, idx - 28)}
    base = _make_series(temp=-5.0, depth_cm=70.0, overrides=ov_base)
    top = _make_series(temp=-8.0, depth_cm=90.0, overrides=ov_top)

    res = evaluate_moment(base, top, idx)
    assert res["ice"]["score"] >= 75
    assert res["snow_type"]["code"] == "ice"
    # Snowboard takes a bigger hit from ice than skis
    assert res["scores"]["snowboard_piste"] < res["scores"]["ski_piste"]


def test_fresh_cold_snow_buries_old_thaw_crust():
    idx = 180
    ov_base = {i: {"temp": 2.0, "rain_mm": 1.0} for i in range(idx - 48, idx - 42)}
    # Then 18 cm fresh snow fell after the freeze
    for i in range(idx - 18, idx):
        ov_base[i] = {"temp": -4.0, "snow_cm": 1.0}
    ov_top = {i: {"temp": -6.5, "snow_cm": 1.2} for i in range(idx - 18, idx)}

    base = _make_series(temp=-4.0, depth_cm=80.0, overrides=ov_base)
    top = _make_series(temp=-6.5, depth_cm=100.0, overrides=ov_top)

    res = evaluate_moment(base, top, idx)
    assert res["ice"]["score"] < 30
    assert res["scores"]["snowboard_piste"] >= 8.0


def test_whiteout_milk_on_top_while_base_clear_recommends_forest():
    idx = 180
    base = _make_series(temp=-3.0, depth_cm=65.0, vis_m=9000.0, cloud_low=35.0, dew_spread=2.2)
    top = _make_series(
        temp=-6.0, depth_cm=85.0, vis_m=320.0, rh=98.0, dew_spread=0.3, cloud_low=99.0, wmo=45
    )

    res = evaluate_moment(base, top, idx)
    assert res["fog"]["top_1700"]["code"] == "milk"
    assert res["fog"]["top_1700"]["score"] >= 75
    assert res["fog"]["base_1350"]["code"] == "clear"
    assert any("молоц" in tip.lower() or "ліс" in tip.lower() for tip in res["tips"])


def test_thin_snow_base_flags_low_snow_and_caps_freeride():
    idx = 180
    base = _make_series(temp=-4.0, depth_cm=12.0)
    top = _make_series(temp=-6.5, depth_cm=22.0)

    res = evaluate_moment(base, top, idx)
    assert res["snow_type"]["code"] == "low_snow"
    assert res["scores"]["light_freeride"] <= 3.0


def test_high_wind_scour_raises_crust_risk():
    idx = 180
    base = _make_series(temp=-3.5, depth_cm=70.0, gust_kmh=30.0)
    top = _make_series(temp=-6.5, depth_cm=85.0, gust_kmh=65.0, wind_kmh=42.0)

    res = evaluate_moment(base, top, idx)
    assert res["ice"]["score"] >= 40
    assert any("вітер" in tip.lower() for tip in res["tips"])


def test_sectors_and_rider_tips_generated():
    idx = 180
    base = _make_series(temp=-3.0, depth_cm=65.0, vis_m=9000.0, cloud_low=30.0)
    top = _make_series(temp=-6.0, depth_cm=85.0, vis_m=300.0, rh=98.0, dew_spread=0.3, cloud_low=99.0, wmo=45)

    res = evaluate_moment(base, top, idx)
    assert len(res["sectors"]) == 3
    assert len(res["slopes"]) == 6
    by_id = {s["id"]: s for s in res["slopes"]}
    assert by_id["oaza"]["score"] > by_id["zhandarm"]["score"]
    assert by_id["oaza"]["status"] in ("good", "ok")
    assert by_id["zhandarm"]["status"] == "bad"
    assert "snowboard" in res["rider_tips"] and "ski" in res["rider_tips"]
    assert res["plain"]["verdict_title"]


def test_best_day_rejects_bad_low_snow_days():
    idx = 180
    base = _make_series(temp=-4.0, depth_cm=11.0)
    top = _make_series(temp=-6.5, depth_cm=15.0)
    bad_day = evaluate_moment(base, top, idx)
    selected = _select_best_day([bad_day])
    assert selected["has_good_day"] is False
    assert selected["tier"] == "none"
    assert selected["date"] is None


def test_best_day_picks_good_powder_day():
    idx = 180
    ov_top = {i: {"snow_cm": 1.0, "temp": -6.0} for i in range(idx - 18, idx)}
    ov_base = {i: {"snow_cm": 0.8, "temp": -3.5} for i in range(idx - 18, idx)}
    good_day = evaluate_moment(
        _make_series(temp=-3.5, depth_cm=70.0, overrides=ov_base),
        _make_series(temp=-6.0, depth_cm=95.0, overrides=ov_top),
        idx,
    )
    selected = _select_best_day([good_day])
    assert selected["has_good_day"] is True
    assert selected["tier"] == "good"
    assert selected["date"] == good_day["date"]


def test_per_trail_scoring_differentiates_forest_vs_exposed_freeride():
    idx = 180
    base = _make_series(temp=-2.0, depth_cm=30.0, vis_m=8000.0, cloud_low=40.0)
    top = _make_series(temp=-5.0, depth_cm=32.0, vis_m=350.0, rh=97.0, dew_spread=0.4, cloud_low=98.0, gust_kmh=55.0)
    res = evaluate_moment(base, top, idx)
    trails = res["trails"]
    assert len(trails) >= 35
    forest_trails = [t for t in trails if t["zone_id"] == "oaza"]
    freeride_trails = [t for t in trails if t["difficulty"] == "freeride"]
    assert forest_trails and freeride_trails
    assert max(t["score"] for t in forest_trails) > min(t["score"] for t in freeride_trails)
    assert all(t["color_snow"].startswith("#") and t["color_ice"].startswith("#") and t["color_fog"].startswith("#") for t in trails)


def test_windward_scour_vs_leeward_drift_physics():
    idx = 180
    ov_snow = {i: {"snow_cm": 0.6} for i in range(idx - 16, idx)}
    # Strong SW wind (225 deg): open NE slopes are leeward -> snow drift
    base_sw = _make_series(temp=-3.5, depth_cm=65.0, gust_kmh=46.0, wind_dir_deg=225.0, overrides=ov_snow)
    top_sw = _make_series(temp=-6.5, depth_cm=85.0, gust_kmh=46.0, wind_dir_deg=225.0, overrides=ov_snow)
    res_sw = evaluate_moment(base_sw, top_sw, idx)

    # Strong NE wind (45 deg): same open NE slopes are windward -> scour
    base_ne = _make_series(temp=-3.5, depth_cm=65.0, gust_kmh=46.0, wind_dir_deg=45.0, overrides=ov_snow)
    top_ne = _make_series(temp=-6.5, depth_cm=85.0, gust_kmh=46.0, wind_dir_deg=45.0, overrides=ov_snow)
    res_ne = evaluate_moment(base_ne, top_ne, idx)

    ne_trails_sw = [t for t in res_sw["trails"] if not t["forest"] and t["aspect"] == "Пн-Сх"]
    ne_trails_ne = [t for t in res_ne["trails"] if not t["forest"] and t["aspect"] == "Пн-Сх"]
    assert ne_trails_sw and ne_trails_ne
    assert all(t["wind_effect"] == "drift" for t in ne_trails_sw)
    assert all(t["wind_effect"] == "scour" for t in ne_trails_ne)
    # Leeward drift slope scores higher and has less wind-scoured ice than windward scour
    assert ne_trails_sw[0]["score"] > ne_trails_ne[0]["score"]
    assert ne_trails_sw[0]["ice_score"] < ne_trails_ne[0]["ice_score"]


def test_build_map_frames_produces_time_machine_with_best_slopes():
    # 10 days (240h) starting 2026-01-10 00:00; now = day 5 at 08:00 (idx = 128)
    base = _make_series(hours=240, temp=-3.5, depth_cm=65.0, gust_kmh=34.0, wind_dir_deg=240.0)
    top = _make_series(hours=240, temp=-6.5, depth_cm=85.0, gust_kmh=38.0, wind_dir_deg=240.0)
    now_idx = 128
    now_kyiv = base[now_idx]["dt"]
    current = evaluate_moment(base, top, now_idx)

    forecast_days = [current]
    for offset in range(1, 5):
        f_idx = now_idx + offset * 24 + 3
        forecast_days.append(evaluate_moment(base, top, f_idx))

    frames = _build_map_frames(base, top, now_kyiv, current, forecast_days, webcams=[])
    assert len(frames) == 8
    assert frames[0]["id"] == "now"
    assert frames[0]["label"] == "Зараз"
    for fr in frames:
        assert fr["best_for_snowboard"] is not None
        assert fr["best_for_ski"] is not None
        assert len(fr["zones"]) == 6
        assert len(fr["trails"]) >= 35
        assert 0 <= fr["wind_dir_deg"] <= 360


def test_snow_stratigraphy_detects_buried_crust_under_fresh_snow():
    # 15 days (360h); rain/thaw 4 days ago, then 18 cm cold snow in the last 2 days
    now_idx = 348  # day 14 at 12:00
    ov_base: dict[int, dict] = {}
    ov_top: dict[int, dict] = {}
    for i in range(now_idx - 96, now_idx - 84):
        ov_base[i] = {"temp": 2.2, "rain_mm": 1.2}
        ov_top[i] = {"temp": 0.4, "rain_mm": 0.4}
    for i in range(now_idx - 24, now_idx):
        ov_base[i] = {"temp": -4.0, "snow_cm": 0.7}
        ov_top[i] = {"temp": -6.5, "snow_cm": 0.8}

    base = _make_series(hours=360, temp=-3.5, depth_cm=60.0, overrides=ov_base)
    top = _make_series(hours=360, temp=-6.0, depth_cm=80.0, overrides=ov_top)
    current = evaluate_moment(base, top, now_idx)

    pie = _build_snow_stratigraphy(base, top, now_idx, current)
    assert pie["has_buried_crust"] is True
    assert pie["layers"][0]["kind"] == "powder"
    assert any(l["kind"] == "crust" and l["risk"] is True for l in pie["layers"])
    assert "кірк" in pie["summary"].lower()


def test_trip_window_finds_best_3day_powder_and_rejects_bad_10days():
    idx = 180
    # 10 low-snow days -> honestly rejected
    bad_base = _make_series(temp=-3.0, depth_cm=10.0)
    bad_top = _make_series(temp=-5.5, depth_cm=14.0)
    bad_day = evaluate_moment(bad_base, bad_top, idx)
    bad_days = [dict(bad_day, day_idx=i, is_uncertain=i >= 7) for i in range(10)]
    res_bad = _find_trip_window(bad_days)
    assert res_bad["has_window"] is False
    assert res_bad["start_idx"] is None
    assert "10 днів без вікна" in res_bad["headline"]

    # 3 consecutive powder days in the middle (indices 3, 4, 5)
    ov_top = {i: {"snow_cm": 1.1, "temp": -6.5} for i in range(idx - 20, idx)}
    ov_base = {i: {"snow_cm": 0.9, "temp": -4.0} for i in range(idx - 20, idx)}
    good_day = evaluate_moment(
        _make_series(temp=-4.0, depth_cm=75.0, overrides=ov_base),
        _make_series(temp=-6.5, depth_cm=95.0, overrides=ov_top),
        idx,
    )
    mixed = list(bad_days)
    for k in (3, 4, 5):
        mixed[k] = dict(good_day, day_idx=k, is_uncertain=False)
    res_good = _find_trip_window(mixed)
    assert res_good["has_window"] is True
    assert res_good["start_idx"] == 3
    assert res_good["end_idx"] == 5
    assert res_good["length_days"] == 3
    assert res_good["avg_score"] >= 8.0


def test_gear_checklist_adapts_to_cold_milk_ice_and_role():
    idx = 180
    ov_base = {i: {"temp": 2.5, "rain_mm": 1.5} for i in range(idx - 36, idx - 28)}
    ov_top = {i: {"temp": 0.6, "rain_mm": 0.5} for i in range(idx - 36, idx - 28)}
    base = _make_series(temp=-6.0, depth_cm=70.0, overrides=ov_base)
    top = _make_series(
        temp=-13.0, depth_cm=90.0, vis_m=280.0, rh=98.0, dew_spread=0.3, cloud_low=99.0, gust_kmh=54.0, wmo=45, overrides=ov_top
    )
    ev = evaluate_moment(base, top, idx)
    gear = _build_gear_checklist(ev)
    assert gear["layers"]["level"] == "bad"
    assert "пуховик" in gear["layers"]["title"].lower()
    assert gear["goggles"]["lens_hex"] == "#F2C94C"
    assert gear["edges_wax"]["level"] == "bad"
    assert gear["edges_wax"]["title_snowboard"] != gear["edges_wax"]["title_ski"]
    assert gear["pack"]["level"] == "bad"


def test_slope_cam_median_ignores_building_cams_and_hysteresis_prevents_flip():
    from datetime import timezone
    from src.scorer import resolve_snow_calibration

    now_utc = datetime(2026, 12, 27, 10, 30, tzinfo=timezone.utc)
    top = _make_series(hours=48, temp=-4.0, depth_cm=10.0)
    slope_cams = [
        {"slug": "dragobrat_gk", "is_fresh": True, "age_hours": 0.2, "slope_snow_cam": True, "snow_cover_pct": 69.7, "mean_luma": 130.0},
        {"slug": "chaika_base", "is_fresh": True, "age_hours": 0.4, "slope_snow_cam": True, "snow_cover_pct": 72.2, "mean_luma": 135.0},
        {"slug": "zhuravel", "is_fresh": True, "age_hours": 0.1, "slope_snow_cam": True, "snow_cover_pct": 65.2, "mean_luma": 110.0},
        {"slug": "dragobrat_center", "is_fresh": True, "age_hours": 0.1, "slope_snow_cam": True, "snow_cover_pct": 56.9, "mean_luma": 120.0},
        {"slug": "oaza", "is_fresh": True, "age_hours": 0.1, "slope_snow_cam": True, "snow_cover_pct": 55.2, "mean_luma": 115.0},
    ]
    building_cams = [
        {"slug": "doppelmayr", "is_fresh": True, "age_hours": 0.1, "slope_snow_cam": False, "snow_cover_pct": 13.4, "mean_luma": 86.0},
        {"slug": "hotel_pik", "is_fresh": True, "age_hours": 0.1, "slope_snow_cam": False, "snow_cover_pct": 10.3, "mean_luma": 113.0},
        {"slug": "hata_magnata", "is_fresh": True, "age_hours": 0.1, "slope_snow_cam": False, "snow_cover_pct": 22.5, "mean_luma": 114.0},
    ]
    res_only_slope = resolve_snow_calibration(slope_cams, None, top, now_utc, is_daylight=True)
    res_with_bld = resolve_snow_calibration(slope_cams + building_cams, None, top, now_utc, is_daylight=True)
    assert res_only_slope["cam_snow_cover_pct"] == 65.2
    assert res_with_bld["cam_snow_cover_pct"] == 65.2
    assert res_with_bld["snow_confirmed"] is True
    assert res_with_bld["source"] == "model+cam"

    # Hysteresis: 47% with previous snow_confirmed=True stays True; 37% drops to False
    prev_cache = {"snow_confirmed": True, "invalidated": None}
    mid_cams = [dict(c, snow_cover_pct=47.0) for c in slope_cams[:3]]
    res_hyst = resolve_snow_calibration(mid_cams, prev_cache, top, now_utc, is_daylight=True)
    assert res_hyst["snow_confirmed"] is True
    assert res_hyst["source"] == "model+cam"

    low_cams = [dict(c, snow_cover_pct=37.0) for c in slope_cams[:3]]
    res_drop = resolve_snow_calibration(low_cams, prev_cache, top, now_utc, is_daylight=True)
    assert res_drop["snow_confirmed"] is False
    assert res_drop["source"] == "model"


def test_daylight_cache_invalidation_on_rain_and_consecutive_thaw():
    from datetime import timezone
    from src.scorer import KYIV_TZ, resolve_snow_calibration

    # Build a 48h series ending at 2026-01-12 00:00 Kyiv (22:00 UTC)
    start = datetime(2026, 1, 10, 0, 0, tzinfo=KYIV_TZ)
    cap_kyiv = datetime(2026, 1, 11, 14, 0, tzinfo=KYIV_TZ)
    now_kyiv = datetime(2026, 1, 11, 22, 0, tzinfo=KYIV_TZ)
    cap_utc = cap_kyiv.astimezone(timezone.utc)
    now_utc = now_kyiv.astimezone(timezone.utc)

    cache = {
        "cam_snow_cover_pct": 64.0,
        "cam_slugs": ["dragobrat_gk", "oaza", "chaika_base"],
        "snow_confirmed": True,
        "captured_at_utc": cap_utc.isoformat(),
        "captured_at_kyiv": "14:00",
        "hero_path": "cams/daylight_hero.jpg",
        "invalidated": None,
    }

    # Case 1: Clean cold night -> valid cached snow confirmation
    cold_series = _make_series(hours=48, temp=-5.0, depth_cm=10.0)
    res_ok = resolve_snow_calibration([], cache, cold_series, now_utc, is_daylight=False)
    assert res_ok["source"] == "model+cam_cached"
    assert res_ok["snow_confirmed"] is True
    assert res_ok["invalidated"] is None

    # Case 2: 3.2 mm rain after cache capture -> invalidated (rain)
    # Index 39..46 corresponds to Jan 11 15:00..22:00 Kyiv
    rain_series = _make_series(hours=48, temp=-1.0, depth_cm=10.0, overrides={40: {"rain_mm": 1.6}, 41: {"rain_mm": 1.6}})
    res_rain = resolve_snow_calibration([], cache, rain_series, now_utc, is_daylight=False)
    assert res_rain["source"] == "model"
    assert res_rain["snow_confirmed"] is False
    assert res_rain["invalidated"]["reason"] == "rain"

    # Case 3: 2 consecutive hours at +3.0C -> NOT invalidated
    warm2 = _make_series(hours=48, temp=-3.0, depth_cm=10.0, overrides={40: {"temp": 3.0}, 41: {"temp": 3.0}})
    res_w2 = resolve_snow_calibration([], cache, warm2, now_utc, is_daylight=False)
    assert res_w2["source"] == "model+cam_cached"
    assert res_w2["invalidated"] is None

    # Case 4: 3 consecutive hours at +3.0C -> invalidated (thaw)
    warm3 = _make_series(hours=48, temp=-3.0, depth_cm=10.0, overrides={40: {"temp": 3.0}, 41: {"temp": 3.0}, 42: {"temp": 3.0}})
    res_w3 = resolve_snow_calibration([], cache, warm3, now_utc, is_daylight=False)
    assert res_w3["source"] == "model"
    assert res_w3["invalidated"]["reason"] == "thaw"


def test_night_mode_syncs_current_day0_and_additive_d12_while_d3_is_pure_model():
    from datetime import timezone
    from src.scorer import KYIV_TZ, score_all

    # Construct minimal Open-Meteo raw structure over 14 days (past 3d + future 10d)
    start = datetime(2026, 1, 10, 0, 0, tzinfo=KYIV_TZ)
    total_h = 24 * 14
    times = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(total_h)]
    now_kyiv = datetime(2026, 1, 13, 21, 0, tzinfo=KYIV_TZ)
    cap_utc = datetime(2026, 1, 13, 14, 0, tzinfo=KYIV_TZ).astimezone(timezone.utc)

    def _raw_om(temp: float, depth_m: float):
        return {
            "hourly": {
                "time": times,
                "temperature_2m": [temp] * total_h,
                "apparent_temperature": [temp - 2.0] * total_h,
                "relative_humidity_2m": [75.0] * total_h,
                "dew_point_2m": [temp - 4.0] * total_h,
                "precipitation": [0.0] * total_h,
                "rain": [0.0] * total_h,
                "snowfall": [0.0] * total_h,
                "snow_depth": [depth_m] * total_h,
                "weather_code": [3] * total_h,
                "cloud_cover": [40.0] * total_h,
                "cloud_cover_low": [20.0] * total_h,
                "visibility": [12000.0] * total_h,
                "wind_speed_10m": [12.0] * total_h,
                "wind_direction_10m": [270.0] * total_h,
                "wind_gusts_10m": [18.0] * total_h,
                "shortwave_radiation": [0.0] * total_h,
                "freezing_level_height": [900.0] * total_h,
            },
            "daily": {
                "time": [(start + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(14)],
                "sunrise": [f"{(start + timedelta(days=d)).strftime('%Y-%m-%d')}T08:10" for d in range(14)],
                "sunset": [f"{(start + timedelta(days=d)).strftime('%Y-%m-%d')}T16:35" for d in range(14)],
            },
        }

    collected = {
        "collected_at_utc": now_kyiv.astimezone(timezone.utc).isoformat(),
        "collected_at_kyiv": now_kyiv.isoformat(),
        "daylight": {"is_daylight": False, "daylight_source": "sunrise_sunset"},
        "daylight_cache": {
            "cam_snow_cover_pct": 65.2,
            "cam_slugs": ["dragobrat_gk", "oaza", "chaika_base"],
            "snow_confirmed": True,
            "captured_at_utc": cap_utc.isoformat(),
            "captured_at_kyiv": "14:00",
            "hero_slug": "dragobrat_gk",
            "hero_name": "ГК «Драгобрат» (Стіг)",
            "hero_path": "cams/daylight_hero.jpg",
            "invalidated": None,
        },
        "weather": {"base_1350": _raw_om(-3.0, 0.10), "top_1700": _raw_om(-6.0, 0.10)},
        "webcams": [
            {"slug": "dragobrat_gk", "name": "ГК Драгобрат", "is_fresh": True, "age_hours": 0.2, "slope_snow_cam": True, "mean_luma": 12.0, "is_dark": True, "elevation_m": 1520, "local_path": "cams/dragobrat_gk.jpg", "url": "https://example.com/1.jpg", "captured_time": "20:50"},
        ],
        "news": [],
    }
    rep = score_all(collected)
    # Single source of truth: current == Day 0 == calibrated 30.0 cm
    assert rep["current"]["metrics"]["depth_source"] == "model+cam_cached"
    assert rep["current"]["metrics"]["depth_top_cm"] == 30.0
    assert rep["forecast_days"][0]["metrics"]["depth_top_cm"] == 30.0
    assert rep["forecast_days"][0]["scores"]["overall"] == rep["current"]["scores"]["overall"]
    # Days 1-2 receive additive offset (+20 cm -> 30 cm); Day 3 reverts to pure model (10 cm)
    assert rep["forecast_days"][1]["metrics"]["depth_source"] == "model+cam_offset"
    assert rep["forecast_days"][1]["metrics"]["depth_top_cm"] == 30.0
    assert rep["forecast_days"][2]["metrics"]["depth_source"] == "model+cam_offset"
    assert rep["forecast_days"][3]["metrics"]["depth_source"] == "model"
    assert rep["forecast_days"][3]["metrics"]["depth_top_cm"] == 10.0
    # Hero uses daylight cache with honest badge + live toggle
    assert rep["hero_state"]["mode"] == "night_daylight_cache"
    assert "14:00" in rep["hero_state"]["badge"]
    assert rep["hero_state"]["can_toggle_live"] is True


def test_timelapse_archive_prunes_73h_frames_and_saves_fresh_frame(tmp_path):
    from datetime import timezone
    from io import BytesIO
    from PIL import Image
    from src.collector import update_timelapse_archive

    docs_dir = tmp_path / "docs"
    (docs_dir / "cams").mkdir(parents=True)
    (docs_dir / "data").mkdir(parents=True)
    old_dir = docs_dir / "timelapse" / "dragobrat_gk"
    old_dir.mkdir(parents=True)

    # Create dummy JPEG for fresh cam + stale 73h-old frame
    buf = BytesIO()
    Image.new("RGB", (800, 450), color=(210, 220, 230)).save(buf, format="JPEG")
    jpg_bytes = buf.getvalue()
    (docs_dir / "cams" / "dragobrat_gk.jpg").write_bytes(jpg_bytes)
    stale_file = old_dir / "20261224T0900Z.jpg"
    stale_file.write_bytes(jpg_bytes)

    now_utc = datetime(2026, 12, 27, 10, 30, tzinfo=timezone.utc)
    stale_utc = (now_utc - timedelta(hours=73)).isoformat()
    (docs_dir / "data" / "timelapse.json").write_text(
        '{"frames": {"dragobrat_gk": [{"file": "timelapse/dragobrat_gk/20261224T0900Z.jpg", "t_utc": "' + stale_utc + '", "t_kyiv": "чт 11:00", "is_daylight": true, "mean_luma": 120}]}}',
        encoding="utf-8",
    )

    webcams = [
        {
            "slug": "dragobrat_gk",
            "is_fresh": True,
            "age_hours": 0.2,
            "local_path": "cams/dragobrat_gk.jpg",
            "captured_at_utc": now_utc.isoformat(),
            "mean_luma": 135.0,
        }
    ]
    tl = update_timelapse_archive(webcams, docs_dir, now_utc, is_daylight=True, sun_windows=[])
    assert not stale_file.exists(), "73h-old timelapse frame must be pruned from disk"
    gk_frames = tl["frames"]["dragobrat_gk"]
    assert len(gk_frames) == 1
    saved_path = docs_dir / gk_frames[0]["file"]
    assert saved_path.exists()
    with Image.open(saved_path) as im:
        assert im.size == (640, 360)

    # Re-running 30 minutes later must NOT duplicate a frame (min gap 120 min)
    tl2 = update_timelapse_archive(webcams, docs_dir, now_utc + timedelta(minutes=30), is_daylight=True, sun_windows=[])
    assert len(tl2["frames"]["dragobrat_gk"]) == 1


def test_gear_buried_crust_overrides_calm_and_keeps_bad():
    from src.scorer import apply_snow_pie_to_pack_gear

    pie = {
        "has_buried_crust": True,
        "buried_crust_date": "23.12",
        "snow_above_crust_cm": 3,
    }
    calm_gear = {"pack": {"title": "Баф + теплий чай / вода", "level": "good", "why": "спокійна погода без екстриму"}}
    apply_snow_pie_to_pack_gear(calm_gear, pie)
    assert calm_gear["pack"]["level"] == "warn"
    assert "23.12" in calm_gear["pack"]["why"]
    assert "Шолом" in calm_gear["pack"]["title"]

    bad_gear = {"pack": {"title": "Лавинний мінімум + захист", "level": "bad", "why": "пориви 55 км/г"}}
    apply_snow_pie_to_pack_gear(bad_gear, pie)
    assert bad_gear["pack"]["level"] == "bad"
    assert bad_gear["pack"]["title"] == "Лавинний мінімум + захист"
    assert "похована кірка від 23.12" in bad_gear["pack"]["why"]


def test_build_copies_static_sw_stable_no_cdn_and_no_hyphen_minus_temps(tmp_path):
    import json
    import re
    from datetime import timezone
    from PIL import Image
    from src.build_site import build_site
    from src.scorer import KYIV_TZ, score_all

    start = datetime(2026, 1, 10, 0, 0, tzinfo=KYIV_TZ)
    total_h = 24 * 14
    times = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(total_h)]
    now_kyiv = datetime(2026, 1, 13, 12, 0, tzinfo=KYIV_TZ)

    def _om(temp: float, depth_m: float):
        return {
            "hourly": {
                "time": times,
                "temperature_2m": [temp] * total_h,
                "apparent_temperature": [temp - 3.0] * total_h,
                "relative_humidity_2m": [72.0] * total_h,
                "dew_point_2m": [temp - 4.0] * total_h,
                "precipitation": [0.0] * total_h,
                "rain": [0.0] * total_h,
                "snowfall": [0.0] * total_h,
                "snow_depth": [depth_m] * total_h,
                "weather_code": [3] * total_h,
                "cloud_cover": [35.0] * total_h,
                "cloud_cover_low": [15.0] * total_h,
                "visibility": [12000.0] * total_h,
                "wind_speed_10m": [14.0] * total_h,
                "wind_direction_10m": [270.0] * total_h,
                "wind_gusts_10m": [22.0] * total_h,
                "shortwave_radiation": [200.0] * total_h,
                "freezing_level_height": [900.0] * total_h,
            },
            "daily": {
                "time": [(start + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(14)],
                "sunrise": [f"{(start + timedelta(days=d)).strftime('%Y-%m-%d')}T08:10" for d in range(14)],
                "sunset": [f"{(start + timedelta(days=d)).strftime('%Y-%m-%d')}T16:35" for d in range(14)],
            },
        }

    collected = {
        "collected_at_utc": now_kyiv.astimezone(timezone.utc).isoformat(),
        "collected_at_kyiv": now_kyiv.isoformat(),
        "daylight": {"is_daylight": True, "daylight_source": "sunrise_sunset"},
        "weather": {"base_1350": _om(-4.0, 0.50), "top_1700": _om(-7.0, 0.65)},
        "webcams": [],
        "news": [],
    }
    rep1 = score_all(collected)
    out1 = tmp_path / "docs1"
    build_site(out1, rep1)

    # Static assets copied & SW rendered cleanly
    sw1 = (out1 / "sw.js").read_text(encoding="utf-8")
    assert "__SW_VERSION__" not in sw1
    assert (out1 / "vendor" / "maplibre-gl-4.7.1.js").exists()
    assert (out1 / "vendor" / "chart-4.4.7.umd.min.js").exists()
    assert (out1 / "fonts" / "fonts.css").exists()
    with Image.open(out1 / "icons" / "icon-180.png") as im:
        assert im.size == (180, 180)
    manifest = json.loads((out1 / "manifest.json").read_text(encoding="utf-8"))
    sizes = {ic["sizes"] for ic in manifest["icons"]}
    purposes = {ic["purpose"] for ic in manifest["icons"]}
    assert "192x192" in sizes and "512x512" in sizes and "maskable" in purposes

    # Zero external CDN links in index.html
    html_txt = (out1 / "index.html").read_text(encoding="utf-8")
    for cdn in ("unpkg.com", "jsdelivr.net", "fonts.googleapis.com"):
        assert cdn not in html_txt, f"Unexpected external CDN link in index.html: {cdn}"

    # Zero hyphen-minus temperatures in latest.json and index.html
    latest_txt = (out1 / "data" / "latest.json").read_text(encoding="utf-8")
    bad_minus_re = re.compile(r"(?<![\w\u2212])-\d+(\.\d+)?\s?°")
    assert not bad_minus_re.search(latest_txt), f"Hyphen-minus temp in latest.json: {bad_minus_re.findall(latest_txt)}"
    assert not bad_minus_re.search(html_txt), f"Hyphen-minus temp in index.html: {bad_minus_re.findall(html_txt)}"

    # SW_VERSION stays identical across builds with different weather timestamps
    collected2 = dict(collected, collected_at_kyiv=(now_kyiv + timedelta(hours=3)).isoformat())
    rep2 = score_all(collected2)
    out2 = tmp_path / "docs2"
    build_site(out2, rep2)
    sw2 = (out2 / "sw.js").read_text(encoding="utf-8")
    assert sw1 == sw2, "SW_VERSION must not change when only weather data changes"







