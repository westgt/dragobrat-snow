"""Bake real 3D Dragobrat mountain assets (AWS Terrarium DEM + Esri Satellite + OSM forest/piste mask)
for the 100% offline WebGL Living 3D Mountain Hero (v11.0).

Outputs:
  - static/mountain/dem_256.png   (RGB: R=elev_hi, G=elev_lo, B=forest_mask; 256x256 lossless PNG)
  - static/mountain/sat_1024.jpg  (1024x1024 real Esri World Imagery cropped to exact same bbox)
  - updates src/dragobrat_geo.json -> mountain_3d metadata (bbox, elev range, landmarks, resort lights)
"""
from __future__ import annotations

import io
import json
import math
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
GEO_FILE = ROOT / "src" / "dragobrat_geo.json"
OUT_DIR = ROOT / "static" / "mountain"

# Dragobrat basin + full Svydovets ridge: Zhuravel/Oaza valley -> Stih (1704m) -> Zhandarm (1763m) -> Blyznytsia (1881m)
BBOX = {
    "lon_min": 24.198,
    "lon_max": 24.274,
    "lat_min": 48.212,
    "lat_max": 48.268,
}
DEM_ZOOM = 13
SAT_ZOOM = 14
TREELINE_M = 1480.0


def latlon_to_tile_f(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = 2.0 ** z
    tx = (lon + 180.0) / 360.0 * n
    lat_rad = math.radians(lat)
    ty = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n
    return tx, ty


def fetch_tile(url: str) -> Image.Image:
    req = urllib.request.Request(url, headers={"User-Agent": "DragobratSnowTracker/11.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return Image.open(io.BytesIO(resp.read())).convert("RGB")


def stitch_bbox(url_tpl: str, z: int) -> tuple[Image.Image, tuple[float, float, float, float]]:
    x0f, y0f = latlon_to_tile_f(BBOX["lat_max"], BBOX["lon_min"], z)
    x1f, y1f = latlon_to_tile_f(BBOX["lat_min"], BBOX["lon_max"], z)
    tx0, tx1 = int(math.floor(x0f)), int(math.floor(x1f))
    ty0, ty1 = int(math.floor(y0f)), int(math.floor(y1f))

    cols = tx1 - tx0 + 1
    rows = ty1 - ty0 + 1
    mosaic = Image.new("RGB", (cols * 256, rows * 256))
    print(f"Fetching {cols * rows} tiles at z={z} ({tx0}..{tx1}, {ty0}..{ty1})...")
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            url = url_tpl.format(z=z, x=tx, y=ty)
            tile = fetch_tile(url)
            mosaic.paste(tile, ((tx - tx0) * 256, (ty - ty0) * 256))

    px0 = (x0f - tx0) * 256.0
    py0 = (y0f - ty0) * 256.0
    px1 = (x1f - tx0) * 256.0
    py1 = (y1f - ty0) * 256.0
    cropped = mosaic.crop((px0, py0, px1, py1))
    return cropped, (px0, py0, px1, py1)


def decode_terrarium_grid(img: Image.Image, size: int) -> list[list[float]]:
    # Decode BEFORE resizing? Better: decode at native mosaic crop resolution, then bilinear sample to size x size!
    w, h = img.size
    px = img.load()
    native = [[0.0] * w for _ in range(h)]
    for y in range(h):
        row = native[y]
        for x in range(w):
            r, g, b = px[x, y]
            row[x] = (r * 256.0 + g + b / 256.0) - 32768.0

    grid = [[0.0] * size for _ in range(size)]
    for j in range(size):
        fy = (j / (size - 1)) * (h - 1)
        y0 = int(math.floor(fy))
        y1 = min(h - 1, y0 + 1)
        ty = fy - y0
        for i in range(size):
            fx = (i / (size - 1)) * (w - 1)
            x0 = int(math.floor(fx))
            x1 = min(w - 1, x0 + 1)
            tx = fx - x0
            v00 = native[y0][x0]
            v10 = native[y0][x1]
            v01 = native[y1][x0]
            v11 = native[y1][x1]
            grid[j][i] = (
                v00 * (1 - tx) * (1 - ty)
                + v10 * tx * (1 - ty)
                + v01 * (1 - tx) * ty
                + v11 * tx * ty
            )
    return grid


def lonlat_to_uv(lon: float, lat: float) -> tuple[float, float]:
    u = (lon - BBOX["lon_min"]) / (BBOX["lon_max"] - BBOX["lon_min"])
    v = (BBOX["lat_max"] - lat) / (BBOX["lat_max"] - BBOX["lat_min"])
    return u, v


def sample_grid(grid: list[list[float]], u: float, v: float) -> float:
    n = len(grid)
    fx = max(0.0, min(1.0, u)) * (n - 1)
    fy = max(0.0, min(1.0, v)) * (n - 1)
    x0, y0 = int(math.floor(fx)), int(math.floor(fy))
    x1, y1 = min(n - 1, x0 + 1), min(n - 1, y0 + 1)
    tx, ty = fx - x0, fy - y0
    return (
        grid[y0][x0] * (1 - tx) * (1 - ty)
        + grid[y0][x1] * tx * (1 - ty)
        + grid[y1][x0] * (1 - tx) * ty
        + grid[y1][x1] * tx * ty
    )


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))

    # 1. Fetch & decode real AWS Terrarium DEM
    dem_crop, _ = stitch_bbox(
        "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png",
        DEM_ZOOM,
    )
    N = 256
    elev_grid = decode_terrarium_grid(dem_crop, N)

    flat = [v for row in elev_grid for v in row]
    min_e = math.floor(min(flat) - 5.0)
    max_e = math.ceil(max(flat) + 5.0)
    span_e = max(1.0, max_e - min_e)
    print(f"DEM elevation range: {min_e:.1f} m .. {max_e:.1f} m")

    # 2. Fetch real Esri World Imagery satellite texture
    sat_crop, _ = stitch_bbox(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        SAT_ZOOM,
    )
    sat_1024 = sat_crop.resize((1024, 1024), Image.Resampling.LANCZOS)
    sat_path = OUT_DIR / "sat_1024.jpg"
    sat_1024.save(sat_path, format="JPEG", quality=78, optimize=True)
    print(f"Saved {sat_path} ({sat_path.stat().st_size / 1024:.1f} KB)")

    # 3. Build OSM piste clearing mask (so real cleared ski runs carve cleanly through the forest!)
    clear_img = Image.new("L", (N, N), 0)
    draw = ImageDraw.Draw(clear_img)
    for feat in geo.get("pistes", {}).get("features", []):
        props = feat.get("properties", {})
        if props.get("forest") or props.get("difficulty") == "freeride":
            continue
        geom = feat.get("geometry", {})
        lines = [geom["coordinates"]] if geom.get("type") == "LineString" else (geom.get("coordinates") or [])
        for line in lines:
            pts = []
            for lon, lat in line:
                u, v = lonlat_to_uv(lon, lat)
                pts.append((u * (N - 1), v * (N - 1)))
            if len(pts) >= 2:
                draw.line(pts, fill=255, width=3)
    clear_img = clear_img.filter(ImageFilter.GaussianBlur(radius=1.0))
    clear_px = clear_img.load()

    # Also sample satellite green/dark foliage cue at 256x256 to refine natural alpine meadows vs spruce forests!
    sat_256 = sat_1024.resize((N, N), Image.Resampling.BILINEAR).load()

    # 4. Pack 16-bit elevation (R, G) + natural spruce forest mask (B) into dem_256.png
    dem_img = Image.new("RGB", (N, N))
    dem_px = dem_img.load()
    for j in range(N):
        for i in range(N):
            e = elev_grid[j][i]
            q = int(round(max(0.0, min(1.0, (e - min_e) / span_e)) * 65535.0))
            r_hi = (q >> 8) & 255
            g_lo = q & 255

            # Slope estimate in meters/pixel (~22m per px)
            e_l = elev_grid[j][max(0, i - 1)]
            e_r = elev_grid[j][min(N - 1, i + 1)]
            e_u = elev_grid[max(0, j - 1)][i]
            e_d = elev_grid[min(N - 1, j + 1)][i]
            slope_rad = math.atan(math.hypot(e_r - e_l, e_d - e_u) / 44.0)
            slope_deg = math.degrees(slope_rad)

            # Natural Carpathian spruce treeline (~1480m), darker foliage in Esri imagery, minus cleared pistes
            sr, sg, sb = sat_256[i, j]
            luma = (sr * 0.299 + sg * 0.587 + sb * 0.114) / 255.0
            sat_dark_forest = max(0.0, min(1.0, (0.44 - luma) / 0.24))
            elev_factor = max(0.0, min(1.0, (TREELINE_M + 45.0 - e) / 110.0))
            slope_factor = max(0.0, min(1.0, (44.0 - slope_deg) / 14.0))
            piste_clear = clear_px[i, j] / 255.0

            forest = elev_factor * slope_factor * (0.45 + 0.55 * sat_dark_forest) * (1.0 - 0.88 * piste_clear)
            b_forest = int(round(max(0.0, min(1.0, forest)) * 255.0))
            dem_px[i, j] = (r_hi, g_lo, b_forest)

    dem_path = OUT_DIR / "dem_256.png"
    dem_img.save(dem_path, format="PNG", optimize=True)
    print(f"Saved {dem_path} ({dem_path.stat().st_size / 1024:.1f} KB)")

    # 5. Compute exact 3D landmarks & resort valley light clusters (real OSM summit & lift coordinates)
    raw_landmarks = [
        {"id": "blyznytsia", "label": "Близниця", "kind": "peak", "zone_id": None, "lon": 24.23119, "lat": 48.22249},
        {"id": "zhandarm", "label": "Жандарм", "kind": "peak", "zone_id": "zhandarm", "lon": 24.23046, "lat": 48.23209},
        {"id": "stih", "label": "Стіг", "kind": "peak", "zone_id": "stih", "lon": 24.22411, "lat": 48.25089},
        {"id": "vershyna", "label": "Вершина", "kind": "lift", "zone_id": "vershyna", "lon": 24.2326, "lat": 48.2452},
        {"id": "chaika", "label": "Чайка", "kind": "lift", "zone_id": "chaika", "lon": 24.2370, "lat": 48.2448},
        {"id": "oaza", "label": "Оаза", "kind": "lift", "zone_id": "oaza", "lon": 24.2422, "lat": 48.2462},
        {"id": "zhuravel", "label": "Журавель", "kind": "lift", "zone_id": "zhuravel", "lon": 24.2485, "lat": 48.2422},
    ]
    landmarks_3d = []
    for lm in raw_landmarks:
        u, v = lonlat_to_uv(lm["lon"], lm["lat"])
        e = round(sample_grid(elev_grid, u, v), 1)
        landmarks_3d.append({
            "id": lm["id"],
            "label": lm["label"],
            "kind": lm["kind"],
            "zone_id": lm["zone_id"],
            "u": round(u, 4),
            "v": round(v, 4),
            "elev_m": round(e),
        })

    # Resort base village warm night lights (real hotel cluster around Dragobrat base 1320-1430m)
    resort_lights_ll = [
        (24.2438, 48.2462), (24.2412, 48.2474), (24.2455, 48.2448),
        (24.2392, 48.2485), (24.2468, 48.2475), (24.2420, 48.2438),
        (24.2375, 48.2462), (24.2482, 48.2430),
    ]
    lights_3d = []
    for lon, lat in resort_lights_ll:
        u, v = lonlat_to_uv(lon, lat)
        lights_3d.append({"u": round(u, 4), "v": round(v, 4), "elev_m": round(sample_grid(elev_grid, u, v), 1)})

    geo["mountain_3d"] = {
        "source": "AWS Terrarium DEM z13 + Esri World Imagery z14",
        "dem_url": "mountain/dem_256.png",
        "sat_url": "mountain/sat_1024.jpg",
        "grid_size": N,
        "bbox": BBOX,
        "min_elev_m": min_e,
        "max_elev_m": max_e,
        "treeline_m": int(TREELINE_M),
        "landmarks": landmarks_3d,
        "resort_lights": lights_3d,
    }
    GEO_FILE.write_text(json.dumps(geo, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Updated src/dragobrat_geo.json with mountain_3d landmarks:")
    for lm in landmarks_3d:
        print(" ", lm)


if __name__ == "__main__":
    main()
