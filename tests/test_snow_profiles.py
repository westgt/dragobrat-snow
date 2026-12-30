"""Unit tests for Block 5 (v9.0): plain-language terms, 3-profile snow stratigraphy,
landscape trail/sector physics, OSM geo consistency, and timelapse deduplication/cap."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

from src.collector import update_timelapse_archive
from src.config import TIMELAPSE_MAX_FRAMES, TREELINE_M
from src.scorer import (
    _build_snow_profiles,
    _load_geo_pistes,
    _score_trails,
    evaluate_moment,
    score_all,
)
from tests.test_scorer import _make_series


def _make_collected_fixture(
    ov_base: dict[int, dict],
    ov_top: dict[int, dict],
    temp_base: float = -3.0,
    temp_top: float = -5.5,
    depth_base: float = 50.0,
    depth_top: float = 65.0,
    gust_top: float = 20.0,
) -> dict:
    hours = 360
    base = _make_series(hours=hours, temp=temp_base, depth_cm=depth_base, gust_kmh=gust_top * 0.6, overrides=ov_base)
    top = _make_series(hours=hours, temp=temp_top, depth_cm=depth_top, gust_kmh=gust_top, overrides=ov_top)
    now_dt = base[348]["dt"]

    def _to_open_meteo(series: list[dict]) -> dict:
        return {
            "hourly": {
                "time": [r["time"] for r in series],
                "temperature_2m": [r["temp"] for r in series],
                "apparent_temperature": [r.get("feels_like", r["temp"] - 3.0) for r in series],
                "dew_point_2m": [r["dew_point"] for r in series],
                "relative_humidity_2m": [r["rh"] for r in series],
                "rain": [r["rain_mm"] for r in series],
                "snowfall": [r["snow_cm"] for r in series],
                "snow_depth": [r["snow_depth_cm"] / 100.0 for r in series],
                "weather_code": [r["wmo"] for r in series],
                "cloud_cover": [r.get("cloud", r.get("cloud_total", 30)) for r in series],
                "cloud_cover_low": [r["cloud_low"] for r in series],
                "visibility": [r["vis_m"] for r in series],
                "wind_speed_10m": [r["wind_kmh"] for r in series],
                "wind_gusts_10m": [r["gust_kmh"] for r in series],
                "wind_direction_10m": [r.get("wind_dir_deg", 270.0) for r in series],
                "freezing_level_height": [r["freezing_level_m"] for r in series],
            },
            "daily": {"time": [], "sunrise": [], "sunset": []},
        }

    return {
        "collected_at_kyiv": now_dt.isoformat(),
        "collected_at_utc": now_dt.astimezone(timezone.utc).isoformat(),
        "daylight": {"is_daylight": True, "daylight_source": "open_meteo"},
        "weather": {
            "base_1350": _to_open_meteo(base),
            "top_1700": _to_open_meteo(top),
        },
        "webcams": [],
        "news": [],
    }


def test_no_jargon():
    jargon_re = re.compile(r"\b(наст|насту|пухляк)\w*", re.IGNORECASE)
    fixtures = [
        # 1. Fresh cold snow
        _make_collected_fixture(
            {i: {"snow_cm": 1.2, "temp": -4.0} for i in range(324, 349)},
            {i: {"snow_cm": 1.5, "temp": -7.0} for i in range(324, 349)},
        ),
        # 2. Wind-packed crust
        _make_collected_fixture(
            {i: {"temp": 2.5, "rain_mm": 1.5} for i in range(300, 310)},
            {i: {"temp": 0.5, "gust_kmh": 60.0} for i in range(300, 310)},
            gust_top=55.0,
        ),
        # 3. Warm slush / thaw
        _make_collected_fixture(
            {i: {"temp": 3.5, "rain_mm": 1.0} for i in range(336, 349)},
            {i: {"temp": 1.0} for i in range(336, 349)},
            temp_base=3.0,
            temp_top=0.5,
        ),
    ]
    for fx in fixtures:
        rep = score_all(fx)
        blob = json.dumps(rep, ensure_ascii=False)
        m = jargon_re.search(blob)
        assert m is None, f"Found forbidden jargon '{m.group(0)}' in report JSON!"
        assert rep["current"]["snow_type"].get("hint")
        for pid, prof in rep["snow_pie"]["profiles"].items():
            for layer in prof["layers"]:
                assert layer.get("hint"), f"Layer {layer} missing hint in profile {pid}"


def test_profiles_shape():
    base = _make_series(hours=360, temp=-3.0, depth_cm=55.0)
    top = _make_series(hours=360, temp=-5.5, depth_cm=70.0)
    cur = evaluate_moment(base, top, 348)
    pie = _build_snow_profiles(base, top, 348, cur)
    assert set(pie["profiles"].keys()) == {"ridge", "piste", "forest"}
    assert pie["note"]
    for pid, prof in pie["profiles"].items():
        assert 1 <= len(prof["layers"]) <= 5
        assert prof["total_cm"] > 0
        assert prof["id"] == pid
        assert prof["label"]
        assert prof["summary"]


def test_wind_transport():
    now_idx = 348
    ov_b = {i: {"temp": -5.5, "snow_cm": 0.85, "gust_kmh": 42.0, "wind_dir_deg": 270.0} for i in range(now_idx - 24, now_idx)}
    ov_t = {i: {"temp": -8.0, "snow_cm": 0.85, "gust_kmh": 60.0, "wind_dir_deg": 270.0} for i in range(now_idx - 24, now_idx)}
    base = _make_series(hours=360, temp=-5.5, depth_cm=55.0, gust_kmh=40.0, overrides=ov_b)
    top = _make_series(hours=360, temp=-8.0, depth_cm=55.0, gust_kmh=60.0, overrides=ov_t)
    cur = evaluate_moment(base, top, now_idx)
    pie = _build_snow_profiles(base, top, now_idx, cur)
    ridge = pie["profiles"]["ridge"]
    piste = pie["profiles"]["piste"]
    forest = pie["profiles"]["forest"]
    assert forest["total_cm"] > piste["total_cm"] > ridge["total_cm"]
    assert any(l["kind"] == "wind" for l in ridge["layers"])


def test_calm_profiles_close():
    now_idx = 348
    base = _make_series(hours=360, temp=-4.0, depth_cm=60.0, gust_kmh=10.0)
    top = _make_series(hours=360, temp=-5.0, depth_cm=60.0, gust_kmh=10.0)
    cur = evaluate_moment(base, top, now_idx)
    pie = _build_snow_profiles(base, top, now_idx, cur)
    totals = [p["total_cm"] for p in pie["profiles"].values()]
    spread = (max(totals) - min(totals)) / max(totals)
    assert spread <= 0.15


def test_thaw_crust_by_elevation():
    now_idx = 348
    # Thaw +3C on base ONLY, while top stays -2C, then freezes everywhere
    ov_b = {i: {"temp": 3.0} for i in range(now_idx - 36, now_idx - 28)}
    ov_t = {i: {"temp": -2.0} for i in range(now_idx - 36, now_idx - 28)}
    base = _make_series(hours=360, temp=-3.0, depth_cm=60.0, gust_kmh=12.0, overrides=ov_b)
    top = _make_series(hours=360, temp=-5.0, depth_cm=70.0, gust_kmh=12.0, overrides=ov_t)
    cur = evaluate_moment(base, top, now_idx)
    pie = _build_snow_profiles(base, top, now_idx, cur)
    assert not any(l["kind"] == "crust" for l in pie["profiles"]["ridge"]["layers"])
    assert any(l["kind"] == "crust" for l in pie["profiles"]["piste"]["layers"])
    assert any(l["kind"] == "crust" for l in pie["profiles"]["forest"]["layers"])


def test_groomer_removes_old_crust():
    now_idx = 348
    # Thaw 5 days ago at ALL elevations (age_days=5 > 2)
    ov_b = {i: {"temp": 3.0, "rain_mm": 1.2} for i in range(now_idx - 120, now_idx - 110)}
    ov_t = {i: {"temp": 1.5, "rain_mm": 0.9} for i in range(now_idx - 120, now_idx - 110)}
    for i in range(now_idx - 24, now_idx):
        ov_b[i] = {"temp": -4.0, "snow_cm": 0.5}
        ov_t[i] = {"temp": -6.0, "snow_cm": 0.6}
    base = _make_series(hours=360, temp=-3.5, depth_cm=60.0, overrides=ov_b)
    top = _make_series(hours=360, temp=-5.5, depth_cm=75.0, overrides=ov_t)
    cur = evaluate_moment(base, top, now_idx)
    pie = _build_snow_profiles(base, top, now_idx, cur)
    assert any(l["kind"] == "crust" for l in pie["profiles"]["ridge"]["layers"])
    assert not any(l["kind"] == "crust" for l in pie["profiles"]["piste"]["layers"])


def test_sector_split():
    base = _make_series(hours=120, temp=-3.5, depth_cm=65.0)
    top = _make_series(hours=120, temp=-6.0, depth_cm=80.0)
    ev = evaluate_moment(base, top, 96)
    for t in ev["trails"]:
        assert t["sector"] in ("piste", "forest")
    subzones = ev["subzones"]
    assert 8 <= len(subzones) <= 10
    vis_by_sid: dict[str, list[dict]] = {}
    for t in ev["trails"]:
        if not t["hidden"]:
            vis_by_sid.setdefault(t["sector_id"], []).append(t)
    for sz in subzones:
        grp = vis_by_sid.get(sz["sector_id"], [])
        assert any(t["length_m"] >= 200 for t in grp), f"Subzone {sz['sector_id']} lacks trail >= 200m"


def test_geo_forest_consistency():
    pistes = _load_geo_pistes()
    for feat in pistes:
        pr = feat["properties"]
        if pr["elev_bot"] >= TREELINE_M + 80:
            assert pr["forest"] is False, f"{pr['name']} above treeline+80 marked forest=True"
        if not pr.get("hidden"):
            assert int(pr["length_m"]) >= 160, f"Visible stub <160m: {pr['name']} ({pr['length_m']}m)"


def test_timelapse_gap(tmp_path: Path):
    docs_dir = tmp_path / "docs"
    cams_dir = docs_dir / "cams"
    cams_dir.mkdir(parents=True, exist_ok=True)
    img_path = cams_dir / "dragobrat_gk.jpg"
    Image.new("RGB", (800, 450), (190, 200, 215)).save(img_path, format="JPEG")

    t0 = datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc)
    cam = {
        "slug": "dragobrat_gk",
        "is_fresh": True,
        "age_hours": 0.2,
        "local_path": "cams/dragobrat_gk.jpg",
        "captured_at_utc": t0.isoformat(),
        "mean_luma": 150.0,
    }
    m1 = update_timelapse_archive([cam], docs_dir, t0, True, [])
    assert len(m1["frames"]["dragobrat_gk"]) == 1

    # Duplicate captured_at must NOT append a second frame
    m_dup = update_timelapse_archive([cam], docs_dir, t0 + timedelta(minutes=60), True, [])
    assert len(m_dup["frames"]["dragobrat_gk"]) == 1

    # 60 min newer captured_at -> 2 frames
    cam2 = dict(cam, captured_at_utc=(t0 + timedelta(minutes=60)).isoformat())
    m2 = update_timelapse_archive([cam2], docs_dir, t0 + timedelta(minutes=65), True, [])
    assert len(m2["frames"]["dragobrat_gk"]) == 2
    assert len(m2["frames"]["dragobrat_gk"]) <= TIMELAPSE_MAX_FRAMES


def test_continuous_wind():
    base = _make_series(hours=120, temp=-4.0, depth_cm=55.0, gust_kmh=55.0)
    top = _make_series(hours=120, temp=-6.5, depth_cm=65.0, gust_kmh=58.0)
    ev_w = evaluate_moment(base, top, 96)
    # Find an exposed (non-forest) trail with aspect Сх (90 deg) vs wind from Сх (90 deg) vs wind from Зх (270 deg)
    slopes = ev_w["slopes"]
    t_windward = _score_trails(
        slopes=slopes,
        depth_base_cm=55.0,
        depth_top_cm=65.0,
        ice_score=45,
        fog_base={"score": 20},
        fog_top={"score": 20},
        cloud_base_m=None,
        freezing_level_m=1000,
        day_max_gust_top=58.0,
        wind_dir_deg=90.0,  # blows FROM East -> Сх aspect is windward!
        snow_72h_top=12.0,
        day_max_temp_base=-2.0,
    )
    t_leeward = _score_trails(
        slopes=slopes,
        depth_base_cm=55.0,
        depth_top_cm=65.0,
        ice_score=45,
        fog_base={"score": 20},
        fog_top={"score": 20},
        cloud_base_m=None,
        freezing_level_m=1000,
        day_max_gust_top=58.0,
        wind_dir_deg=270.0,  # blows FROM West -> Сх aspect is leeward!
        snow_72h_top=12.0,
        day_max_temp_base=-2.0,
    )
    by_id_w = {t["id"]: t for t in t_windward}
    by_id_l = {t["id"]: t for t in t_leeward}
    east_open = [t["id"] for t in t_windward if t["aspect"] == "Сх" and t["forest_share"] < 0.2]
    assert east_open, "Expected open East-facing trails"
    tid = east_open[0]
    assert by_id_w[tid]["ice_score"] > by_id_l[tid]["ice_score"]
    assert by_id_w[tid]["local_depth_cm"] < by_id_l[tid]["local_depth_cm"]


def test_v10_verdict_word_ridge_dem_and_site_shell(tmp_path: Path):
    from src.build_site import GEO_FILE, build_site

    # 1. Authentic AWS Terrarium DEM ridge profile exists & has realistic Dragobrat elevations
    geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))
    rp = geo.get("ridge_profile")
    assert rp is not None, "ridge_profile missing in dragobrat_geo.json"
    pts = rp.get("points", [])
    assert len(pts) >= 40
    elevs = [p["e"] for p in pts]
    assert 1250 <= min(elevs) <= 1360
    assert 1820 <= max(elevs) <= 1900
    lm_labels = {lm["label"] for lm in rp.get("landmarks", [])}
    assert {"Стіг", "Жандарм", "Близниця"}.issubset(lm_labels)

    # 2. Kinetic verdict_word across different weather states (zero jargon)
    fx = _make_collected_fixture(
        {i: {"snow_cm": 1.2, "temp": -4.0} for i in range(324, 349)},
        {i: {"snow_cm": 1.5, "temp": -7.0} for i in range(324, 349)},
    )
    rep = score_all(fx)
    vw = rep["current"]["plain"].get("verdict_word", "")
    assert vw and len(vw) <= 18
    assert not re.search(r"\b(наст|пухляк)", vw, re.IGNORECASE)

    # 3. Built HTML embeds v10.0 Living Cross-Section, Atmosphere Canvas, Slope theme, 3D flythrough & zero CDN
    docs_dir = tmp_path / "docs"
    build_site(docs_dir, rep)
    html = (docs_dir / "index.html").read_text(encoding="utf-8")
    for token in (
        "ridgeSvg",
        "heroAtmoCanvas",
        'data-theme="slope"',
        "toggleSlopeTheme",
        "initRidgeScrubber",
        "toggleTrailFlythrough",
        "initSheetSwipe",
        "ridge_profile",
    ):
        assert token in html, f"Expected '{token}' in built v10.0 index.html"
    assert "unpkg.com" not in html and "cdn.jsdelivr.net" not in html and "fonts.googleapis.com" not in html


def test_v11_3d_mountain_assets_and_hero(tmp_path: Path):
    from src.build_site import GEO_FILE, STATIC_DIR, build_site

    # 1. Baked offline 3D Dragobrat mountain DEM + Esri satellite assets exist
    dem_file = STATIC_DIR / "mountain" / "dem_256.png"
    sat_file = STATIC_DIR / "mountain" / "sat_1024.jpg"
    assert dem_file.exists() and dem_file.stat().st_size > 20_000
    assert sat_file.exists() and sat_file.stat().st_size > 50_000

    # 2. mountain_3d metadata in dragobrat_geo.json has exact landmarks & resort lights
    geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))
    m3 = geo.get("mountain_3d")
    assert m3 is not None, "mountain_3d missing in dragobrat_geo.json"
    assert 800 <= m3["min_elev_m"] <= 950
    assert 1840 <= m3["max_elev_m"] <= 1900
    lm_labels = {lm["label"] for lm in m3.get("landmarks", [])}
    assert {"Близниця", "Жандарм", "Стіг", "Вершина", "Чайка", "Оаза", "Журавель"}.issubset(lm_labels)
    assert len(m3.get("resort_lights", [])) >= 6

    # 3. Built site copies mountain assets, precaches them in sw.js, and wires WebGL 3D Hero
    fx = _make_collected_fixture(
        {i: {"snow_cm": 1.0, "temp": -4.0} for i in range(324, 349)},
        {i: {"snow_cm": 1.2, "temp": -7.0} for i in range(324, 349)},
    )
    rep = score_all(fx)
    docs_dir = tmp_path / "docs"
    build_site(docs_dir, rep)

    assert (docs_dir / "mountain" / "dem_256.png").exists()
    assert (docs_dir / "mountain" / "sat_1024.jpg").exists()

    sw = (docs_dir / "sw.js").read_text(encoding="utf-8")
    assert "./mountain/dem_256.png" in sw and "./mountain/sat_1024.jpg" in sw

    html = (docs_dir / "index.html").read_text(encoding="utf-8")
    for token in (
        "hero3dCanvas",
        "hero3dPins",
        "initHero3DMountain",
        "setHeroViewMode",
        "altElevator",
        "initAltElevator",
        "mountain/dem_256.png",
        "mountain/sat_1024.jpg",
    ):
        assert token in html, f"Expected '{token}' in built v11.0 index.html"
    assert "unpkg.com" not in html and "cdn.jsdelivr.net" not in html and "fonts.googleapis.com" not in html


def test_v12_terrain_sim_landscape_zones_and_zone_snow_pie(tmp_path: Path):
    from PIL import Image
    from src.build_site import build_site
    from src.terrain_sim import ZONE_ORDER, compute_cloud_coverage

    # Direct cloud coverage check at mid-mountain cloud deck (1460 m)
    cc_mid = compute_cloud_coverage(1460, 78)
    assert cc_mid["cloud_base_m"] == 1460
    assert cc_mid["cloud_coverage_pct"] >= 30
    assert "zhandarm" in cc_mid["covered_zones"]
    assert "zhuravel" in cc_mid["clear_zones"]
    assert "Хмара з 1460 м" in cc_mid["cloud_status_ua"]

    fx = _make_collected_fixture(
        {i: {"snow_cm": 1.0, "temp": -3.0, "wind_kmh": 35.0, "gust_kmh": 55.0, "wind_dir_deg": 270.0} for i in range(310, 349)},
        {i: {"snow_cm": 1.4, "temp": -6.5, "wind_kmh": 48.0, "gust_kmh": 72.0, "wind_dir_deg": 270.0} for i in range(310, 349)},
        gust_top=55.0,
    )
    rep = score_all(fx)

    # 1. Terrain simulation ran across all 6 real DEM landscape zones
    tsim = rep.get("terrain_sim")
    assert tsim and tsim.get("grid_size") == 64
    assert set(tsim["zones"].keys()) == set(ZONE_ORDER)
    assert tsim.get("insight") and len(tsim["insight"]) >= 20
    assert rep["current"]["plain"].get("sim_insight") == tsim["insight"]
    assert tsim.get("sim_tex_png_b64")

    # Ridge (zhandarm) vs deep forest (zhuravel) must diverge physically
    z_ridge = tsim["zones"]["zhandarm"]
    z_forest = tsim["zones"]["zhuravel"]
    assert z_ridge["forest_pct"] < z_forest["forest_pct"]
    assert z_ridge["elev_avg_m"] > z_forest["elev_avg_m"] + 300
    assert z_ridge["sim_wind_delta_cm"] < 0.0, f"Expected alpine ridge scour under 72 km/h gusts, got {z_ridge['sim_wind_delta_cm']}"
    assert z_ridge["sim_wind_delta_cm"] < z_forest["sim_wind_delta_cm"]

    # 2. Zone-linked 14-day Snow Pie exists for all 6 zones while legacy 3 profiles stay intact
    pie = rep["snow_pie"]
    assert set(pie["profiles"].keys()) == {"ridge", "piste", "forest"}
    zp = pie.get("zone_profiles")
    assert zp and set(zp.keys()) == set(ZONE_ORDER)
    assert pie.get("default_zone") in ZONE_ORDER
    for zid in ZONE_ORDER:
        prof = zp[zid]
        assert prof.get("landscape_name")
        assert 1200 <= int(prof.get("elev_m", 0)) <= 1800
        assert isinstance(prof.get("layers"), list)
        assert prof.get("sim_surface_label")
        if prof["layers"]:
            assert sum(max(1, int(round(l["cm"]))) for l in prof["layers"]) == int(round(prof["total_cm"]))

    # 3. Current slopes carry landscape identity & Single Source of Truth sync with terrain_sim & zone_profiles
    slopes = rep["current"]["slopes"]
    assert len(slopes) == len(ZONE_ORDER)
    for sl in slopes:
        zid = sl["id"]
        assert sl.get("landscape_name")
        assert sl.get("landscape_short")
        assert sl.get("sim_surface_label") == tsim["zones"][zid]["sim_surface_label"] == zp[zid]["sim_surface_label"]
        assert sl.get("sim_depth_cm") is not None
        if zp[zid].get("has_buried_crust"):
            assert sl["ice_score"] >= 46
            assert "без льоду" not in (sl.get("ice_word") or "").lower()
        if float(sl.get("sim_wind_delta_cm") or 0.0) <= -1.5:
            assert "вітер у спину" not in (sl.get("plain_summary") or "").lower()

    # 4. Zero forbidden jargon across the full report JSON
    blob = json.dumps(rep, ensure_ascii=False)
    assert not re.search(r"\b(наст|насту|пухляк)\w*", blob, re.IGNORECASE)

    # 5. Built site emits 64x64 RGBA sim_now.png, precaches it, and wires v12.0 UI
    docs_dir = tmp_path / "docs"
    build_site(docs_dir, rep)

    sim_png = docs_dir / "mountain" / "sim_now.png"
    assert sim_png.exists() and sim_png.stat().st_size > 200
    with Image.open(sim_png) as im:
        assert im.size == (64, 64)
        assert im.mode == "RGBA"

    sw = (docs_dir / "sw.js").read_text(encoding="utf-8")
    assert "./mountain/sim_now.png" in sw

    html = (docs_dir / "index.html").read_text(encoding="utf-8")
    for token in (
        'data-hsim="snow"',
        'data-hsim="wind"',
        "setHeroSimMode",
        "drago-zones",
        "zones-fill",
        "buildInlineSnowPieHtml",
        "mountain/sim_now.png",
        "zone_profiles",
    ):
        assert token in html, f"Expected '{token}' in built v12.0 index.html"
    assert "unpkg.com" not in html and "cdn.jsdelivr.net" not in html and "fonts.googleapis.com" not in html


def test_v13_unified_3d_hub_cloud_deck_and_zones_mask(tmp_path: Path):
    from PIL import Image
    from src.build_site import build_site
    from src.terrain_sim import ZONE_ORDER, compute_cloud_coverage

    # Direct cloud coverage check at mid-mountain cloud deck (1460 m)
    cc_mid = compute_cloud_coverage(1460, 78)
    assert cc_mid["cloud_base_m"] == 1460
    assert cc_mid["cloud_coverage_pct"] >= 30
    assert "zhandarm" in cc_mid["covered_zones"]
    assert "zhuravel" in cc_mid["clear_zones"]
    assert "Хмара з 1460 м" in cc_mid["cloud_status_ua"]

    fx = _make_collected_fixture(
        {i: {"snow_cm": 0.8, "temp": -2.5, "wind_kmh": 28.0, "gust_kmh": 44.0, "wind_dir_deg": 265.0} for i in range(320, 349)},
        {i: {"snow_cm": 1.1, "temp": -5.5, "wind_kmh": 38.0, "gust_kmh": 60.0, "wind_dir_deg": 265.0} for i in range(320, 349)},
        gust_top=48.0,
    )
    rep = score_all(fx)

    # 1. Zones mask PNG encoded in terrain_sim + center_u/center_v on every zone
    tsim = rep["terrain_sim"]
    assert tsim.get("zones_mask_png_b64")
    assert list(tsim.get("zone_order", [])) == list(ZONE_ORDER)
    for zid in ZONE_ORDER:
        z = tsim["zones"][zid]
        assert 0.0 <= z["center_u"] <= 1.0
        assert 0.0 <= z["center_v"] <= 1.0

    # 2. Cloud deck coverage & movement trajectory on current and all map_frames
    frames = rep.get("map_frames") or []
    assert len(frames) >= 2
    cdeck = rep["current"].get("cloud_deck")
    assert cdeck is not None
    assert 0 <= cdeck["cloud_coverage_pct"] <= 100
    assert isinstance(cdeck["covered_zones"], list)
    assert isinstance(cdeck["clear_zones"], list)
    assert cdeck["cloud_status_ua"]
    for fr in frames:
        assert 0 <= fr["cloud_coverage_pct"] <= 100
        assert isinstance(fr["covered_zones"], list)
        assert isinstance(fr["clear_zones"], list)
        assert fr.get("cloud_status_ua")
        assert fr.get("cloud_trend_ua")

    # 3. Built site emits 128x128 RGBA zones_mask.png, precaches it, and wires unified v13.0 3D Hub + Satellite Modal
    docs_dir = tmp_path / "docs"
    build_site(docs_dir, rep)

    zm_png = docs_dir / "mountain" / "zones_mask.png"
    assert zm_png.exists() and zm_png.stat().st_size > 200
    with Image.open(zm_png) as im:
        assert im.size == (128, 128)
        assert im.mode == "RGBA"

    sw = (docs_dir / "sw.js").read_text(encoding="utf-8")
    assert "./mountain/zones_mask.png" in sw

    html = (docs_dir / "index.html").read_text(encoding="utf-8")
    for token in (
        "v13-hub",
        'data-hsim="cloud"',
        "openSatMap",
        "closeSatMap",
        "selectHubZone",
        "mountain/zones_mask.png",
        "hubZoneInspector",
        "hubCloudStatus",
        "hubCloudTrend",
        "sat-modal",
    ):
        assert token in html, f"Expected '{token}' in built v13.0 index.html"
    assert "unpkg.com" not in html and "cdn.jsdelivr.net" not in html and "fonts.googleapis.com" not in html
    assert not re.search(r"\b(наст|насту|пухляк)\w*", html, re.IGNORECASE)




