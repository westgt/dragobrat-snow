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





