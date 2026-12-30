"""Deterministic 2D/3D Terrain Snow & Weather Simulator for Dragobrat (v12.0).

Runs a physical snowpack evolution over the real AWS Terrarium DEM + spruce forest mask
(`static/mountain/dem_256.png`) and the 6 landscape/snowpack zones of Dragobrat.

Key modeled processes per grid cell (64x64, ~85 m resolution):
- Elevation lapse rate for temperature, rain/snow phase, and cloud immersion
- Terrain slope & compass aspect from DEM finite differences
- Topographic curvature (exposed ridge vs sheltered bowl/gully)
- Windward scour vs leeward drift deposition modulated by wind direction, gusts & forest canopy
- Aspect-aware solar warming (south/SW open slopes soften by day & refreeze into crust at night)
- Liquid wetness / rain / thaw tracking -> refreeze crust/ice risk
- Per-zone physical telemetry, plain-Ukrainian insights (zero jargon), and a 64x64 RGBA GPU
  simulation texture (`sim_now.png`) for the interactive 3D WebGL mountain.
"""

from __future__ import annotations

import base64
import io
import json
import math
from pathlib import Path
from typing import Any

from PIL import Image

from .config import ELEVATION_BASE_M, ELEVATION_TOP_M, TREELINE_M

ROOT_DIR = Path(__file__).resolve().parent.parent
GEO_FILE = Path(__file__).resolve().parent / "dragobrat_geo.json"
DEM_FILE = ROOT_DIR / "static" / "mountain" / "dem_256.png"

SIM_GRID_SIZE = 64

COMPASS_UA = ["Пн", "Пн-Сх", "Сх", "Пд-Сх", "Пд", "Пд-Зх", "Зх", "Пн-Зх"]

# Physical landscape micro-zones mapped onto Dragobrat's real DEM topography.
# IDs intentionally match existing zone polygons, trails, and webcams for seamless linking.
LANDSCAPE_ZONES: dict[str, dict[str, Any]] = {
    "zhandarm": {
        "id": "zhandarm",
        "landscape_name": "Альпійський гребінь",
        "landscape_short": "Гребінь",
        "landscape_tag": "Відкритий верх · без лісу · сильний вітер",
        "lifts_hint": "Жандарм · Близниця",
        "groomed": False,
        "wind_k": 1.22,
        "shade": 1.05,
        "base_elev_m": 1680,
    },
    "stih": {
        "id": "stih",
        "landscape_name": "Крутий амфітеатр (Стіг)",
        "landscape_short": "Схил Стогу",
        "landscape_tag": "Крутий Сх/Пд-Сх · надув при Зх вітрі",
        "lifts_hint": "Стіг · ВЛ-1000 · Допельмайр",
        "groomed": True,
        "wind_k": 1.02,
        "shade": 1.02,
        "base_elev_m": 1560,
    },
    "vershyna": {
        "id": "vershyna",
        "landscape_name": "Межа лісу й перегиб",
        "landscape_short": "Межа лісу",
        "landscape_tag": "Перехід 1480 м · межа хмари й 0°C",
        "lifts_hint": "Вершина Карпат · центр",
        "groomed": True,
        "wind_k": 0.86,
        "shade": 0.94,
        "base_elev_m": 1480,
    },
    "chaika": {
        "id": "chaika",
        "landscape_name": "Тіньові просіки (Пн-Сх)",
        "landscape_short": "Пн-Сх просіки",
        "landscape_tag": "Тіньовий Пн-Сх · довше тримає холодний сніг",
        "lifts_hint": "Карпатська Чайка",
        "groomed": True,
        "wind_k": 0.78,
        "shade": 0.78,
        "base_elev_m": 1460,
    },
    "oaza": {
        "id": "oaza",
        "landscape_name": "Захищене узлісся",
        "landscape_short": "Узлісся",
        "landscape_tag": "Півтінь · 50% смерек · гасить вітер",
        "lifts_hint": "СТК «Оаза» · нижні траси",
        "groomed": True,
        "wind_k": 0.52,
        "shade": 0.68,
        "base_elev_m": 1400,
    },
    "zhuravel": {
        "id": "zhuravel",
        "landscape_name": "Нижній смерековий ліс",
        "landscape_short": "Смерековий ліс",
        "landscape_tag": "Густий ліс · без вітру · найперше ловить плюс",
        "lifts_hint": "Журавель · лісові лінії",
        "groomed": False,
        "wind_k": 0.36,
        "shade": 0.56,
        "base_elev_m": 1340,
    },
}

ZONE_ORDER = ("zhandarm", "stih", "vershyna", "chaika", "oaza", "zhuravel")

_TERRAIN_CACHE: dict[str, Any] | None = None


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _deg_to_compass(deg: float) -> str:
    return COMPASS_UA[int(((deg + 22.5) % 360.0) // 45.0)]


def _pt_in_poly(x: float, y: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _load_terrain_grid() -> dict[str, Any]:
    """Load and precompute 64x64 DEM geometry (elev, slope, aspect, curvature, forest, zones)."""
    global _TERRAIN_CACHE
    if _TERRAIN_CACHE is not None:
        return _TERRAIN_CACHE

    geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))
    m3 = geo.get("mountain_3d", {})
    bb = m3.get("bbox", {"lon_min": 24.198, "lon_max": 24.274, "lat_min": 48.212, "lat_max": 48.268})
    min_e = float(m3.get("min_elev_m", 855.0))
    max_e = float(m3.get("max_elev_m", 1873.0))
    span_e = max(1.0, max_e - min_e)

    n = SIM_GRID_SIZE
    elev = [0.0] * (n * n)
    forest = [0.0] * (n * n)

    if DEM_FILE.exists():
        im = Image.open(DEM_FILE).convert("RGB").resize((n, n), Image.Resampling.BILINEAR)
        px = im.load()
        for j in range(n):
            for i in range(n):
                r, g, b = px[i, j]
                h_norm = (r * 256 + g) / 65535.0
                idx = j * n + i
                elev[idx] = min_e + h_norm * span_e
                forest[idx] = b / 255.0
    else:
        # Synthetic fallback if DEM is absent in an isolated test environment
        for j in range(n):
            for i in range(n):
                u = i / (n - 1)
                v = j / (n - 1)
                idx = j * n + i
                elev[idx] = 1260.0 + (1.0 - u) * 520.0 + v * 60.0
                forest[idx] = _clamp((TREELINE_M - elev[idx]) / 180.0, 0.0, 0.85)

    dx_m = (bb["lon_max"] - bb["lon_min"]) * 111320.0 * math.cos(math.radians(48.24)) / max(1, n - 1)
    dy_m = (bb["lat_max"] - bb["lat_min"]) * 110540.0 / max(1, n - 1)

    slope_deg = [0.0] * (n * n)
    aspect_deg = [90.0] * (n * n)
    curv = [0.0] * (n * n)
    solar_south = [0.0] * (n * n)
    wind_base_exp = [0.5] * (n * n)

    for j in range(n):
        j_u = max(0, j - 1)
        j_d = min(n - 1, j + 1)
        for i in range(n):
            i_l = max(0, i - 1)
            i_r = min(n - 1, i + 1)
            idx = j * n + i
            e_c = elev[idx]
            e_l = elev[j * n + i_l]
            e_r = elev[j * n + i_r]
            e_u = elev[j_u * n + i]
            e_d = elev[j_d * n + i]

            dzdx = (e_r - e_l) / (2.0 * dx_m)
            dzdy = (e_d - e_u) / (2.0 * dy_m)  # +j is South
            sl_rad = math.atan(math.hypot(dzdx, dzdy))
            sl_d = math.degrees(sl_rad)
            # Downhill vector (-dzdx East, +dzdy North) -> compass bearing 0=N, 90=E, 180=S, 270=W
            asp = (math.degrees(math.atan2(-dzdx, dzdy)) + 360.0) % 360.0

            # Topographic Position Index (positive = exposed ridge/spur, negative = bowl/gully)
            nbr_avg = 0.25 * (e_l + e_r + e_u + e_d)
            c_val = _clamp((e_c - nbr_avg) / 16.0, -1.0, 1.0)

            slope_deg[idx] = sl_d
            aspect_deg[idx] = asp
            curv[idx] = c_val

            # Solar warming susceptibility: peaks on steep South/SW open slopes, low on North & forest
            south_align = max(0.0, math.cos(math.radians(asp - 190.0)))
            solar_south[idx] = _clamp(south_align * math.sin(sl_rad) * 2.4 * (1.0 - 0.65 * forest[idx]), 0.0, 1.0)

            # Intrinsic wind exposure: rises with altitude & convex ridges, damped by spruce canopy
            elev_term = _clamp((e_c - 1250.0) / 550.0, 0.0, 1.1)
            wind_base_exp[idx] = _clamp((0.40 + 0.58 * elev_term + 0.34 * c_val) * (1.0 - 0.62 * forest[idx]), 0.08, 1.35)

    # Map cells to the 6 landscape zone polygons
    zone_polys: list[tuple[str, list[list[float]]]] = []
    for feat in geo.get("zones", {}).get("features", []):
        zid = feat.get("properties", {}).get("zone_id")
        coords = feat.get("geometry", {}).get("coordinates", [])
        if zid in LANDSCAPE_ZONES and coords:
            zone_polys.append((zid, coords[0]))

    zone_cells: dict[str, list[int]] = {zid: [] for zid in ZONE_ORDER}
    cell_zone: list[str | None] = [None] * (n * n)

    for j in range(n):
        lat = bb["lat_max"] - (j / (n - 1)) * (bb["lat_max"] - bb["lat_min"])
        for i in range(n):
            lon = bb["lon_min"] + (i / (n - 1)) * (bb["lon_max"] - bb["lon_min"])
            idx = j * n + i
            for zid, poly in zone_polys:
                if _pt_in_poly(lon, lat, poly):
                    cell_zone[idx] = zid
                    zone_cells[zid].append(idx)
                    break

    # Precompute static real terrain stats per zone
    zone_static: dict[str, dict[str, Any]] = {}
    for zid in ZONE_ORDER:
        cells = zone_cells[zid]
        cfg = LANDSCAPE_ZONES[zid]
        if cells:
            es = [elev[k] for k in cells]
            fs = [forest[k] for k in cells]
            sls = [slope_deg[k] for k in cells]
            us = [(k % n) / max(1, n - 1) for k in cells]
            vs = [(k // n) / max(1, n - 1) for k in cells]
            s_sin = sum(math.sin(math.radians(aspect_deg[k])) for k in cells)
            s_cos = sum(math.cos(math.radians(aspect_deg[k])) for k in cells)
            mean_asp = (math.degrees(math.atan2(s_sin, s_cos)) + 360.0) % 360.0
            zone_static[zid] = {
                "elev_min_m": int(round(min(es))),
                "elev_max_m": int(round(max(es))),
                "elev_avg_m": int(round(sum(es) / len(es))),
                "slope_deg": round(sum(sls) / len(sls), 1),
                "aspect_deg": round(mean_asp, 0),
                "aspect_ua": _deg_to_compass(mean_asp),
                "forest_pct": int(round(100.0 * sum(fs) / len(fs))),
                "solar_idx": round(sum(solar_south[k] for k in cells) / len(cells), 2),
                "center_u": round(sum(us) / len(us), 4),
                "center_v": round(sum(vs) / len(vs), 4),
                "cell_count": len(cells),
            }
        else:
            zone_static[zid] = {
                "elev_min_m": cfg["base_elev_m"] - 60,
                "elev_max_m": cfg["base_elev_m"] + 80,
                "elev_avg_m": cfg["base_elev_m"],
                "slope_deg": 15.0,
                "aspect_deg": 90.0,
                "aspect_ua": "Сх",
                "forest_pct": 20 if cfg["wind_k"] > 0.7 else 55,
                "solar_idx": 0.35,
                "center_u": 0.5,
                "center_v": 0.5,
                "cell_count": 0,
            }

    zones_mask_b64 = _encode_zones_mask_png_b64(bb, zone_polys, size=128)

    _TERRAIN_CACHE = {
        "n": n,
        "elev": elev,
        "forest": forest,
        "slope_deg": slope_deg,
        "aspect_deg": aspect_deg,
        "curv": curv,
        "solar_south": solar_south,
        "wind_base_exp": wind_base_exp,
        "zone_cells": zone_cells,
        "cell_zone": cell_zone,
        "zone_static": zone_static,
        "zones_mask_png_b64": zones_mask_b64,
    }
    return _TERRAIN_CACHE


def _encode_zones_mask_png_b64(
    bb: dict[str, float],
    zone_polys: list[tuple[str, list[list[float]]]],
    size: int = 128,
) -> str:
    """Rasterize the 6 landscape zone polygons into a crisp 128x128 RGBA lookup texture for WebGL."""
    z_to_idx = {zid: i + 1 for i, zid in enumerate(ZONE_ORDER)}
    grid = [0] * (size * size)
    for j in range(size):
        lat = bb["lat_max"] - (j / max(1, size - 1)) * (bb["lat_max"] - bb["lat_min"])
        for i in range(size):
            lon = bb["lon_min"] + (i / max(1, size - 1)) * (bb["lon_max"] - bb["lon_min"])
            for zid, poly in zone_polys:
                if _pt_in_poly(lon, lat, poly):
                    grid[j * size + i] = z_to_idx.get(zid, 0)
                    break

    buf = bytearray(size * size * 4)
    for j in range(size):
        for i in range(size):
            z = grid[j * size + i]
            border = 0
            if z > 0:
                for dj, di in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nj, ni = j + dj, i + di
                    if nj < 0 or nj >= size or ni < 0 or ni >= size or grid[nj * size + ni] != z:
                        border = 255
                        break
                if border == 0:
                    for dj, di in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1), (-1, 1), (1, -1)):
                        nj, ni = j + dj, i + di
                        if nj < 0 or nj >= size or ni < 0 or ni >= size or grid[nj * size + ni] != z:
                            border = 125
                            break
            o = (j * size + i) * 4
            buf[o] = z * 40
            buf[o + 1] = border
            buf[o + 2] = 255 if z > 0 else 0
            buf[o + 3] = 255

    im = Image.frombytes("RGBA", (size, size), bytes(buf))
    out = io.BytesIO()
    im.save(out, format="PNG", optimize=True)
    return base64.b64encode(out.getvalue()).decode("ascii")


def compute_cloud_coverage(
    cloud_base_m: float | int | None,
    fog_top_score: float | int,
    zone_stats: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute exact 3D cloud deck geometry and which of the 6 landscape zones are inside the cloud."""
    stats = zone_stats if zone_stats is not None else _load_terrain_grid()["zone_static"]
    fog_sc = float(fog_top_score or 0.0)
    if cloud_base_m is None or fog_sc < 38.0:
        return {
            "cloud_base_m": None,
            "cloud_top_m": None,
            "cloud_density": 0.0,
            "covered_zones": [],
            "partial_zones": [],
            "clear_zones": list(ZONE_ORDER),
            "cloud_coverage_pct": 0,
            "cloud_status_ua": "Хмара вище вершин — по всій горі ясно",
        }

    cb = int(round(float(cloud_base_m)))
    thickness = int(round(260.0 + _clamp((fog_sc - 38.0) / 62.0, 0.0, 1.0) * 200.0))
    ct = min(2150, cb + thickness)
    density = round(_clamp((fog_sc - 30.0) / 60.0, 0.24, 0.96), 2)

    covered: list[str] = []
    partial: list[str] = []
    clear: list[str] = []
    for zid in ZONE_ORDER:
        st = stats.get(zid) or {}
        e_min = int(st.get("elev_min_m", LANDSCAPE_ZONES[zid]["base_elev_m"] - 60))
        e_avg = int(st.get("elev_avg_m", LANDSCAPE_ZONES[zid]["base_elev_m"]))
        e_max = int(st.get("elev_max_m", LANDSCAPE_ZONES[zid]["base_elev_m"] + 80))
        if cb <= e_min + 25 or (cb <= e_avg - 15 and fog_sc >= 55):
            covered.append(zid)
        elif cb < e_max - 15:
            partial.append(zid)
        else:
            clear.append(zid)

    cov_pct = int(round(100.0 * (len(covered) + 0.5 * len(partial)) / max(1, len(ZONE_ORDER))))
    cov_names = [LANDSCAPE_ZONES[z]["landscape_short"] for z in covered]
    part_names = [LANDSCAPE_ZONES[z]["landscape_short"] for z in partial]
    clr_names = [LANDSCAPE_ZONES[z]["landscape_short"] for z in clear]

    if len(covered) == len(ZONE_ORDER):
        status_ua = f"Хмара з {cb} м · накриває всю гору (всі 6 зон у молоці)"
    elif cov_names and clr_names:
        top_txt = ", ".join(cov_names[:3])
        status_ua = f"Хмара з {cb} м · закриває {top_txt} · нижче ясно ({', '.join(clr_names[:2])})"
    elif cov_names:
        status_ua = f"Хмара з {cb} м · у молоці {', '.join(cov_names[:3])}, нижче край хмари"
    elif part_names:
        status_ua = f"Край хмари на {cb} м · чіпляє верх ({', '.join(part_names[:2])}), нижче чисто"
    else:
        status_ua = f"Висока хмара (~{cb} м) · схили відкриті"

    return {
        "cloud_base_m": cb,
        "cloud_top_m": ct,
        "cloud_density": density,
        "covered_zones": covered,
        "partial_zones": partial,
        "clear_zones": clear,
        "cloud_coverage_pct": cov_pct,
        "cloud_status_ua": status_ua,
    }


def _surface_state_ua(
    depth_cm: float,
    fresh_cm: float,
    wind_delta_cm: float,
    ice_pct: int,
    wet_pct: int,
    forest_pct: int,
    aspect_ua: str,
) -> tuple[str, str]:
    """Return plain-Ukrainian surface condition label & detail (ZERO forbidden jargon)."""
    if depth_cm < 18.0:
        return (
            "Тонкий шар снігу",
            f"Симуляція показує ~{depth_cm:.0f} см — місцями проступає трава й каміння.",
        )
    if wet_pct >= 52:
        return (
            "Мокрий важкий сніг",
            "Плюсова температура й сонце розмочили поверхню — сніг важкий і гальмує.",
        )
    if ice_pct >= 62 and fresh_cm < 4.0:
        if wind_delta_cm <= -2.5:
            return (
                "Здуто вітром · тверда плита",
                f"Вітер зніс ~{abs(wind_delta_cm):.0f} см пухкого снігу, оголивши щільну слизьку основу.",
            )
        return (
            "Крижана скоринка",
            "Після відлиги чи дощу поверхня підмерзла — потрібні гострі канти.",
        )
    if wind_delta_cm >= 2.5 and fresh_cm >= 5.0:
        if ice_pct >= 45:
            return (
                "Надув поверх твердої основи",
                f"Вітер намів ~+{wind_delta_cm:.0f} см м'якшого снігу на щільний підклад ({aspect_ua} схил).",
            )
        return (
            "Вітровий надув · м'якше",
            f"Сюди занесло ~+{wind_delta_cm:.0f} см свіжого снігу з верхніх схилів — приємна м'яка поверхня.",
        )
    if fresh_cm >= 8.0 and ice_pct < 40:
        return (
            "Свіжий м'який сніг",
            f"Зверху ~{fresh_cm:.0f} см холодного свіжого снігу без твердої скоринки.",
        )
    if forest_pct >= 45 and ice_pct < 55:
        return (
            "Лісовий щит · рівний сніг",
            "Смереки погасили вітер і сонце — сніг тут рівніший і м'якший, ніж на відкритому верху.",
        )
    if ice_pct >= 42:
        return (
            "Щільний, місцями твердо",
            "Змерзлий робочий сніг із жорсткими ділянками — впевнено тримає кант без пухкості.",
        )
    return (
        "Щільний робочий сніг",
        "Рівна стабільна поверхня без свіжої крижаної скоринки.",
    )


def _encode_sim_texture_png_b64(
    n: int,
    depth: list[float],
    quality: list[float],
    wind_delta: list[float],
    ice_risk: list[float],
) -> str:
    """Encode 64x64 RGBA simulation map into a tiny (~4 KB) PNG base64 string for WebGL."""
    buf = bytearray(n * n * 4)
    for idx in range(n * n):
        r = int(round(_clamp(depth[idx] / 120.0, 0.0, 1.0) * 255.0))
        g = int(round(_clamp(quality[idx] / 100.0, 0.0, 1.0) * 255.0))
        b = int(round(_clamp(0.5 + wind_delta[idx] / 28.0, 0.0, 1.0) * 255.0))
        a = int(round(_clamp(ice_risk[idx] / 100.0, 0.0, 1.0) * 255.0))
        o = idx * 4
        buf[o] = r
        buf[o + 1] = g
        buf[o + 2] = b
        buf[o + 3] = a
    im = Image.frombytes("RGBA", (n, n), bytes(buf))
    bio = io.BytesIO()
    im.save(bio, format="PNG", optimize=True)
    return base64.b64encode(bio.getvalue()).decode("ascii")


def write_sim_texture_from_report(report: dict[str, Any], out_path: Path) -> bool:
    """Decode `terrain_sim.sim_tex_png_b64` from report and write `docs/mountain/sim_now.png`."""
    sim = report.get("terrain_sim")
    b64 = sim.get("sim_tex_png_b64") if isinstance(sim, dict) else None
    if not b64:
        return False
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(b64))
    return True


def write_zones_mask_from_report(report: dict[str, Any], out_path: Path) -> bool:
    """Decode `terrain_sim.zones_mask_png_b64` from report and write `docs/mountain/zones_mask.png`."""
    sim = report.get("terrain_sim")
    b64 = sim.get("zones_mask_png_b64") if isinstance(sim, dict) else None
    if not b64:
        return False
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(b64))
    return True


def run_terrain_simulation(
    base_series: list[dict[str, Any]],
    top_series: list[dict[str, Any]],
    now_idx: int,
    current_metrics: dict[str, Any],
    base_ice_score: int = 0,
) -> dict[str, Any]:
    """Run 14-day spatial snowpack & weather simulation across the 64x64 Dragobrat DEM."""
    grid = _load_terrain_grid()
    n = grid["n"]
    total_cells = n * n
    elev = grid["elev"]
    forest = grid["forest"]
    aspect_deg = grid["aspect_deg"]
    curv = grid["curv"]
    solar_south = grid["solar_south"]
    wind_base_exp = grid["wind_base_exp"]
    zone_cells = grid["zone_cells"]
    zone_static = grid["zone_static"]

    # Anchor base/top snow depth from calibrated current metrics
    depth_base_anchor = max(0.0, float(current_metrics.get("depth_base_cm", 25.0)))
    depth_top_anchor = max(0.0, float(current_metrics.get("depth_top_cm", 35.0)))

    # Aggregate past 14 days (up to 336 hours) into 6-hour physical steps (~56 steps)
    start_idx = max(0, now_idx - 335)
    step_hours = 6
    steps: list[dict[str, float]] = []
    i = start_idx
    while i <= now_idx:
        end_i = min(now_idx, i + step_hours - 1)
        cnt = max(1, end_i - i + 1)
        tb_avg = sum(base_series[k]["temp"] for k in range(i, end_i + 1)) / cnt
        tt_avg = sum(top_series[k]["temp"] for k in range(i, end_i + 1)) / cnt
        tb_max = max(base_series[k]["temp"] for k in range(i, end_i + 1))
        tt_max = max(top_series[k]["temp"] for k in range(i, end_i + 1))
        tb_min = min(base_series[k]["temp"] for k in range(i, end_i + 1))
        tt_min = min(top_series[k]["temp"] for k in range(i, end_i + 1))
        snow_b = sum(base_series[k]["snow_cm"] for k in range(i, end_i + 1))
        snow_t = sum(top_series[k]["snow_cm"] for k in range(i, end_i + 1))
        rain_b = sum(base_series[k]["rain_mm"] for k in range(i, end_i + 1))
        gust_t = max(top_series[k]["gust_kmh"] for k in range(i, end_i + 1))
        solar_max = max(base_series[k].get("solar_wm2", 0.0) for k in range(i, end_i + 1))
        # Wind direction at peak gust hour in this 6h window
        peak_k = max(range(i, end_i + 1), key=lambda k: top_series[k]["gust_kmh"])
        w_dir = float(top_series[peak_k].get("wind_dir_deg", 270.0))
        hours_ago = float(now_idx - end_i)
        steps.append(
            {
                "tb_avg": tb_avg,
                "tt_avg": tt_avg,
                "tb_max": tb_max,
                "tt_max": tt_max,
                "tb_min": tb_min,
                "tt_min": tt_min,
                "snow_b": snow_b,
                "snow_t": snow_t,
                "rain_b": rain_b,
                "gust_t": gust_t,
                "w_dir": w_dir,
                "solar_max": solar_max,
                "hours_ago": hours_ago,
            }
        )
        i = end_i + 1

    # Initialize cell state arrays
    depth = [0.0] * total_cells
    soft = [0.0] * total_cells
    wind_delta = [0.0] * total_cells
    crust = [float(base_ice_score) * 0.25] * total_cells
    wet = [0.0] * total_cells

    # Estimate baseline depth from calibrated anchor minus 14d snowfall
    sum_snow_b = sum(s["snow_b"] for s in steps)
    sum_snow_t = sum(s["snow_t"] for s in steps)
    inv_span_ref = 1.0 / float(ELEVATION_TOP_M - ELEVATION_BASE_M)

    for idx in range(total_cells):
        e_ratio = _clamp((elev[idx] - ELEVATION_BASE_M) * inv_span_ref, -0.35, 1.35)
        anchor_c = max(0.0, depth_base_anchor + (depth_top_anchor - depth_base_anchor) * _clamp(e_ratio, -0.25, 1.25))
        sn_14 = max(0.0, sum_snow_b + (sum_snow_t - sum_snow_b) * _clamp(e_ratio, 0.0, 1.15))
        depth[idx] = max(0.0, anchor_c - sn_14 * 0.72)

    # Evolve snowpack forward step by step
    for st in steps:
        tb_avg = st["tb_avg"]
        tt_avg = st["tt_avg"]
        tb_max = st["tb_max"]
        tt_max = st["tt_max"]
        tb_min = st["tb_min"]
        tt_min = st["tt_min"]
        snow_b = st["snow_b"]
        snow_t = st["snow_t"]
        rain_b = st["rain_b"]
        gust_t = st["gust_t"]
        w_dir = st["w_dir"]
        solar_max = st["solar_max"]
        recency = 1.0 if st["hours_ago"] <= 72.0 else (0.65 if st["hours_ago"] <= 168.0 else 0.35)

        wind_energy = _clamp((gust_t - 22.0) / 38.0, 0.0, 1.35)
        solar_boost_max = _clamp((solar_max - 160.0) / 420.0, 0.0, 1.0) * 2.4
        w_rad = math.radians(w_dir)
        sin_w = math.sin(w_rad)
        cos_w = math.cos(w_rad)

        for idx in range(total_cells):
            e_ratio = _clamp((elev[idx] - ELEVATION_BASE_M) * inv_span_ref, -0.35, 1.35)
            t_avg = tb_avg + (tt_avg - tb_avg) * e_ratio
            t_max = tb_max + (tt_max - tb_max) * e_ratio + solar_south[idx] * solar_boost_max
            t_min = tb_min + (tt_min - tb_min) * e_ratio
            sn = max(0.0, snow_b + (snow_t - snow_b) * _clamp(e_ratio, 0.0, 1.15))
            rn = rain_b if (rain_b > 0.2 and t_max > 0.4) else 0.0

            # 1. Snowfall deposition
            if sn > 0.05:
                depth[idx] += sn
                if t_max <= -0.3:
                    soft[idx] += sn
                    # Fresh cold snow softens surface crust risk gradually
                    crust[idx] = max(0.0, crust[idx] - sn * 3.8)
                    wet[idx] = max(0.0, wet[idx] - sn * 8.0)
                else:
                    soft[idx] += sn * 0.35
                    wet[idx] = min(100.0, wet[idx] + sn * 5.0)

            # 2. Wind scour (open alpine ridge & windward faces) vs leeward drift (sheltered bowls & forest edge)
            if wind_energy > 0.05 and t_avg < 0.8 and (depth[idx] > 4.0 or sn > 0.2):
                a_rad = math.radians(aspect_deg[idx])
                # cos(aspect - wind_dir): +1 = facing directly INTO wind (scour), -1 = leeward (drift)
                align = math.sin(a_rad) * sin_w + math.cos(a_rad) * cos_w
                w_exp = wind_base_exp[idx]
                c_val = curv[idx]
                # Open treeless alpine crest (>1560 m) always experiences Venturi ridge acceleration & scour
                ridge_crest = _clamp((elev[idx] - 1545.0) / 145.0, 0.0, 1.0) * (1.0 - forest[idx])
                # Transport index: > 0 means scour/erosion, < 0 means leeward accumulation
                scour_idx = align * 0.55 + c_val * 0.45 + ridge_crest * 0.85 - forest[idx] * 0.45
                surf_erosion = 0.72 * wind_energy * w_exp if (wind_energy > 0.45 and depth[idx] > 10.0) else 0.0
                avail = max(sn, min(soft[idx], 4.0) * 0.26 + surf_erosion)
                if avail > 0.05:
                    if scour_idx > 0.10:
                        loss = min(depth[idx] * 0.22, avail * 0.44 * wind_energy * w_exp * scour_idx)
                        depth[idx] = max(0.0, depth[idx] - loss)
                        soft[idx] = max(0.0, soft[idx] - loss * 1.25)
                        wind_delta[idx] -= loss
                        crust[idx] = min(100.0, crust[idx] + loss * 7.5 * recency + wind_energy * 3.4 * w_exp * recency)
                    elif scour_idx < -0.08:
                        # Leeward bowls & spruce forest edges catch blown dry snow
                        catch_boost = 1.0 + 0.40 * forest[idx]
                        gain = avail * 0.36 * wind_energy * (-scour_idx) * catch_boost
                        depth[idx] += gain
                        soft[idx] += gain * 0.85
                        wind_delta[idx] += gain
                        crust[idx] = max(0.0, crust[idx] - gain * 1.8)

            # 3. Rain & solar thaw -> wetness -> refreeze crust
            if rn > 0.2:
                melt = rn * 0.16
                depth[idx] = max(0.0, depth[idx] - melt)
                soft[idx] = max(0.0, soft[idx] - melt * 1.8)
                wet[idx] = min(100.0, wet[idx] + rn * 18.0)
            if t_max > 0.6:
                melt = (t_max - 0.6) * 0.18 * (1.0 - 0.45 * forest[idx])
                depth[idx] = max(0.0, depth[idx] - melt)
                soft[idx] = max(0.0, soft[idx] - melt * 1.5)
                wet[idx] = min(100.0, wet[idx] + (t_max - 0.6) * 11.0 * (1.0 - 0.40 * forest[idx]))

            if t_min <= -1.0 and wet[idx] > 8.0:
                # Liquid water refreezes into hard ice/crust horizon!
                freeze_gain = wet[idx] * 0.68 * recency
                crust[idx] = min(100.0, crust[idx] + freeze_gain)
                soft[idx] = max(0.0, soft[idx] * 0.45)
                wet[idx] = max(0.0, wet[idx] * 0.25)
            elif t_avg < -1.5:
                wet[idx] = max(0.0, wet[idx] * 0.55)

            # 4. Natural gentle settling of fresh soft snow over time
            soft[idx] *= 0.972

    # Compute final surface quality index (0..100) per cell for WebGL snow-state overlay:
    # 0..28 = wet/thin, 28..56 = hard/icy/scoured, 56..78 = packed stable, 78..100 = fresh cold soft!
    quality = [62.0] * total_cells
    for idx in range(total_cells):
        d = depth[idx]
        s = soft[idx]
        # Blend per-cell crust with synoptic base_ice_score so 3D overlay matches the headline snow state
        ic = _clamp(crust[idx] * 0.68 + float(base_ice_score) * 0.32, 0.0, 100.0)
        wt = wet[idx]
        wd = wind_delta[idx]
        if d < 14.0:
            q = 12.0 + d * 0.7
        elif wt >= 45.0:
            q = _clamp(26.0 - (wt - 45.0) * 0.35, 8.0, 27.0)
        elif (ic >= 42.0 and s < 4.5) or (wd <= -2.2 and s < 5.0):
            # Hard wind-scoured or refrozen crust surface -> clearly orange/hard on 3D overlay
            hard_pen = max(0.0, ic - 36.0) * 0.55 + max(0.0, -wd) * 2.4
            q = _clamp(53.0 - hard_pen, 29.0, 53.0)
        elif s >= 6.5 and ic < 40.0 and wd > -1.5:
            q = _clamp(79.0 + min(21.0, (s - 6.0) * 1.6) - ic * 0.10, 78.0, 100.0)
        else:
            # Packed winter snow (56..75), softened slightly by sheltered drift or hardened by crust/exposure
            q = _clamp(66.0 + min(8.0, s * 0.9) + _clamp(wd, -4.0, 4.0) * 1.4 - ic * 0.34 - wt * 0.25, 32.0, 76.0)
        quality[idx] = q

    # Aggregate physical simulation metrics per landscape zone
    zones_out: dict[str, dict[str, Any]] = {}
    for zid in ZONE_ORDER:
        cfg = LANDSCAPE_ZONES[zid]
        st_geo = zone_static[zid]
        cells = zone_cells[zid]
        if cells:
            z_depth = sum(depth[k] for k in cells) / len(cells)
            z_fresh = sum(soft[k] for k in cells) / len(cells)
            z_wdelta = sum(wind_delta[k] for k in cells) / len(cells)
            z_ice = sum(crust[k] for k in cells) / len(cells)
            z_wet = sum(wet[k] for k in cells) / len(cells)
            z_qual = sum(quality[k] for k in cells) / len(cells)
        else:
            z_depth = depth_base_anchor
            z_fresh = 0.0
            z_wdelta = 0.0
            z_ice = float(base_ice_score)
            z_wet = 0.0
            z_qual = 60.0

        # Blend simulated ice slightly with synoptic calibrated ice_score so both stay coherent
        z_ice_i = int(round(_clamp(z_ice * 0.65 + base_ice_score * 0.35, 0.0, 100.0)))
        z_wet_i = int(round(_clamp(z_wet, 0.0, 100.0)))
        z_depth_r = round(max(0.0, z_depth), 1)
        z_fresh_r = round(max(0.0, z_fresh), 1)
        z_wdelta_r = round(z_wdelta, 1)

        surf_lbl, surf_det = _surface_state_ua(
            depth_cm=z_depth_r,
            fresh_cm=z_fresh_r,
            wind_delta_cm=z_wdelta_r,
            ice_pct=z_ice_i,
            wet_pct=z_wet_i,
            forest_pct=st_geo["forest_pct"],
            aspect_ua=st_geo["aspect_ua"],
        )

        zones_out[zid] = {
            "id": zid,
            "landscape_name": cfg["landscape_name"],
            "landscape_short": cfg["landscape_short"],
            "landscape_tag": cfg["landscape_tag"],
            "lifts_hint": cfg["lifts_hint"],
            "groomed": cfg["groomed"],
            "wind_k": cfg["wind_k"],
            "shade": cfg["shade"],
            "elev_min_m": st_geo["elev_min_m"],
            "elev_max_m": st_geo["elev_max_m"],
            "elev_avg_m": st_geo["elev_avg_m"],
            "slope_deg": st_geo["slope_deg"],
            "aspect_deg": st_geo["aspect_deg"],
            "aspect_ua": st_geo["aspect_ua"],
            "forest_pct": st_geo["forest_pct"],
            "solar_idx": st_geo["solar_idx"],
            "center_u": st_geo.get("center_u", 0.5),
            "center_v": st_geo.get("center_v", 0.5),
            "sim_depth_cm": z_depth_r,
            "sim_fresh_cm": z_fresh_r,
            "sim_wind_delta_cm": z_wdelta_r,
            "sim_ice_pct": z_ice_i,
            "sim_wet_pct": z_wet_i,
            "sim_quality": int(round(z_qual)),
            "sim_surface_label": surf_lbl,
            "sim_surface_detail": surf_det,
        }

    # Derive crisp mountain-wide physical insight comparing the 6 simulated landscape zones
    best_z = max(zones_out.values(), key=lambda z: (z["sim_quality"] - z["sim_ice_pct"] * 0.25 + z["sim_fresh_cm"] * 1.4))
    worst_z = min(zones_out.values(), key=lambda z: (z["sim_quality"] - z["sim_ice_pct"] * 0.25))
    scoured_z = min(zones_out.values(), key=lambda z: z["sim_wind_delta_cm"])
    drifted_z = max(zones_out.values(), key=lambda z: z["sim_wind_delta_cm"])
    now_wdir = _deg_to_compass(float(top_series[now_idx].get("wind_dir_deg", 270.0)))

    if scoured_z["sim_wind_delta_cm"] <= -2.0 and drifted_z["sim_wind_delta_cm"] >= 1.5:
        insight = (
            f"Симуляція ({now_wdir} вітер): «{scoured_z['landscape_short']}» здуває "
            f"(\u2212{abs(scoured_z['sim_wind_delta_cm']):.0f} см), в «{drifted_z['landscape_short']}» "
            f"намітає +{drifted_z['sim_wind_delta_cm']:.0f} см."
        )
    elif best_z["sim_wet_pct"] < 30 and worst_z["sim_wet_pct"] >= 45:
        insight = (
            f"Симуляція рельєфу: внизу («{worst_z['landscape_short']}») сніг підмокає, "
            f"краще тримає суха зона «{best_z['landscape_short']}» (~{best_z['elev_avg_m']} м, {best_z['aspect_ua']})."
        )
    elif worst_z["sim_ice_pct"] - best_z["sim_ice_pct"] >= 12:
        insight = (
            f"Симуляція рельєфу: найрівніший сніг зараз у зоні «{best_z['landscape_short']}» "
            f"({best_z['sim_surface_label'].lower()}), тоді як «{worst_z['landscape_short']}» помітно твердіший."
        )
    else:
        d_lo = min(z["sim_depth_cm"] for z in zones_out.values())
        d_hi = max(z["sim_depth_cm"] for z in zones_out.values())
        insight = (
            f"Симуляція рельєфу: {d_lo:.0f}–{d_hi:.0f} см по висоті, "
            f"найкомфортніша поверхня — «{best_z['landscape_short']}» ({best_z['aspect_ua']}, {best_z['forest_pct']}% лісу)."
        )

    tex_b64 = _encode_sim_texture_png_b64(n, depth, quality, wind_delta, crust)

    return {
        "grid_size": n,
        "steps_simulated": len(steps),
        "wind_dir_ua": now_wdir,
        "best_zone_id": best_z["id"],
        "best_zone_name": best_z["landscape_name"],
        "worst_zone_id": worst_z["id"],
        "worst_zone_name": worst_z["landscape_name"],
        "max_scour_cm": scoured_z["sim_wind_delta_cm"],
        "max_drift_cm": drifted_z["sim_wind_delta_cm"],
        "insight": insight,
        "zone_order": list(ZONE_ORDER),
        "zones": zones_out,
        "sim_tex_png_b64": tex_b64,
        "zones_mask_png_b64": grid["zones_mask_png_b64"],
    }
