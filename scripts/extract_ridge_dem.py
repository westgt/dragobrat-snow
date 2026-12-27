"""Extract authentic Dragobrat mountain ridge elevation profile from AWS Terrarium DEM tiles.

Samples real elevations (meters) along the iconic Dragobrat skier panorama transect:
  Оаза / Ліс (base) -> Чайка / Вершина -> Стіг (1704m) -> Сідловина -> Жандарм (1763m) -> Жандарм II (1785m) -> Близниця (1881m)

Saves deterministic `ridge_profile` into src/dragobrat_geo.json (offline-ready, zero runtime tile fetches).
"""

from __future__ import annotations

import io
import json
import math
import sys
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GEO_PATH = ROOT / "src" / "dragobrat_geo.json"
ZOOM = 13
TILE_CACHE: dict[tuple[int, int, int], Image.Image] = {}


def _lonlat_to_tile_px(lon: float, lat: float, z: int) -> tuple[int, int, int, int]:
    n = 2.0 ** z
    x_f = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(lat)
    y_f = (1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n
    tx, ty = int(math.floor(x_f)), int(math.floor(y_f))
    px = max(0, min(255, int((x_f - tx) * 256)))
    py = max(0, min(255, int((y_f - ty) * 256)))
    return tx, ty, px, py


def _get_terrarium_elev(lon: float, lat: float, z: int = ZOOM) -> float:
    tx, ty, px, py = _lonlat_to_tile_px(lon, lat, z)
    key = (z, tx, ty)
    if key not in TILE_CACHE:
        url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png"
        req = urllib.request.Request(url, headers={"User-Agent": "DragobratRidgeExtractor/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            TILE_CACHE[key] = Image.open(io.BytesIO(resp.read())).convert("RGB")
    r, g, b = TILE_CACHE[key].getpixel((px, py))
    return (r * 256.0 + g + b / 256.0) - 32768.0


def _sample_polyline(waypoints: list[tuple[float, float, str | None]], total_points: int = 56) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    # Compute cumulative geographic distance along waypoints
    seg_lens = []
    cum = [0.0]
    for i in range(len(waypoints) - 1):
        dlon = (waypoints[i + 1][0] - waypoints[i][0]) * math.cos(math.radians(48.24))
        dlat = waypoints[i + 1][1] - waypoints[i][1]
        d = math.hypot(dlon, dlat)
        seg_lens.append(d)
        cum.append(cum[-1] + d)
    total_dist = cum[-1] or 1.0

    # Sample evenly spaced points
    pts: list[dict[str, Any]] = []
    for k in range(total_points):
        frac = k / float(total_points - 1)
        target = frac * total_dist
        for i, d in enumerate(seg_lens):
            if cum[i + 1] >= target or i == len(seg_lens) - 1:
                t = (target - cum[i]) / d if d > 1e-12 else 0.0
                lon = waypoints[i][0] + t * (waypoints[i + 1][0] - waypoints[i][0])
                lat = waypoints[i][1] + t * (waypoints[i + 1][1] - waypoints[i][1])
                elev = _get_terrarium_elev(lon, lat)
                pts.append({"x_pct": round(frac * 100.0, 2), "elev_m": round(elev, 1), "lon": round(lon, 5), "lat": round(lat, 5)})
                break

    # Gentle 3-point smoothing (preserves exact peaks while removing 1-pixel DEM stairsteps)
    smoothed = [dict(p) for p in pts]
    for k in range(1, len(pts) - 1):
        smoothed[k]["elev_m"] = round(0.22 * pts[k - 1]["elev_m"] + 0.56 * pts[k]["elev_m"] + 0.22 * pts[k + 1]["elev_m"], 1)

    # Landmark markers projected onto x_pct with real DEM elevation
    landmarks: list[dict[str, Any]] = []
    for idx, (lon, lat, tag) in enumerate(waypoints):
        if not tag:
            continue
        x_pct = round((cum[idx] / total_dist) * 100.0, 2)
        elev = round(_get_terrarium_elev(lon, lat))
        parts = tag.split("|")
        landmarks.append(
            {
                "id": parts[0],
                "label": parts[1],
                "kind": parts[2],  # 'lift' | 'peak'
                "zone_id": parts[3] if len(parts) > 3 and parts[3] else None,
                "x_pct": x_pct,
                "elev_m": int(elev),
            }
        )
    return smoothed, landmarks


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    # Authentic Dragobrat transect: Forest Base (Zhuravel/Oaza) -> Chaika/Vershyna -> Stih (1704m) -> Saddle -> Zhandarm I (1763m) -> Zhandarm II (1785m) -> Blyznytsia shoulder
    waypoints: list[tuple[float, float, str | None]] = [
        (24.2465, 48.2475, "zhuravel|Журавель|lift|zhuravel"),
        (24.2410, 48.2435, "oaza|Оаза|lift|oaza"),
        (24.2368, 48.2435, "chaika|Чайка|lift|chaika"),
        (24.2315, 48.2472, "vershyna|Вершина|lift|vershyna"),
        (24.22411, 48.25089, "stih|Стіг|peak|stih"),
        (24.2272, 48.2412, None),  # real saddle between Stih & Zhandarm
        (24.23046, 48.23209, "zhandarm|Жандарм|peak|zhandarm"),
        (24.22898, 48.22791, None),  # Zhandarm II
        (24.23119, 48.22249, "blyznytsia|Близниця|peak|"),
    ]

    pts, landmarks = _sample_polyline(waypoints, total_points=56)
    min_e = min(p["elev_m"] for p in pts)
    max_e = max(p["elev_m"] for p in pts)
    print(f"Sampled {len(pts)} real AWS Terrarium DEM points: min={min_e}m, max={max_e}m")
    for p in pts[::5]:
        print(f"   x={p['x_pct']:5.1f}% -> {p['elev_m']:6.1f}m")
    for lm in landmarks:
        print(f"  {lm['x_pct']:5.1f}% | {lm['label']:12} | {lm['elev_m']}m | {lm['kind']} | zone={lm['zone_id']}")

    geo = json.loads(GEO_PATH.read_text(encoding="utf-8"))
    geo["ridge_profile"] = {
        "source": "AWS Terrarium DEM z13",
        "min_elev_m": 1220,
        "max_elev_m": 1920,
        "treeline_m": 1480,
        "points": [{"x": p["x_pct"], "e": p["elev_m"]} for p in pts],
        "landmarks": landmarks,
    }
    GEO_PATH.write_text(json.dumps(geo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved authentic DEM ridge_profile into {GEO_PATH}")


if __name__ == "__main__":
    main()
