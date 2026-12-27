"""Offline landscape enrichment for src/dragobrat_geo.json (Block 5 v9.0).

Fetches OSM forest polygons (landuse=forest / natural=wood, including stitched
multipolygon relations) via Overpass API (with deterministic treeline fallback at
TREELINE_M=1480m), computes accurate `forest_share` (0..1) and `forest` boolean
per trail, fixes elevation anomalies, marks short OSM stub fragments (<160m) as
`hidden=True`, and assigns each trail to a clean landscape sector (`piste` | `forest`)
and `sector_id`.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GEO_PATH = ROOT / "src" / "dragobrat_geo.json"
TREELINE_M = 1480
OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)


def _stitch_ways(way_node_lists: list[list[int]]) -> list[list[int]]:
    """Stitch open OSM way node lists into closed rings."""
    rings: list[list[int]] = []
    remaining = [list(w) for w in way_node_lists if len(w) >= 2]
    while remaining:
        chain = remaining.pop(0)
        if chain[0] == chain[-1] and len(chain) >= 4:
            rings.append(chain)
            continue
        changed = True
        while changed and chain[0] != chain[-1]:
            changed = False
            for idx, w in enumerate(remaining):
                if w[0] == chain[-1]:
                    chain.extend(w[1:])
                    remaining.pop(idx)
                    changed = True
                    break
                if w[-1] == chain[-1]:
                    chain.extend(reversed(w[:-1]))
                    remaining.pop(idx)
                    changed = True
                    break
                if w[-1] == chain[0]:
                    chain = w[:-1] + chain
                    remaining.pop(idx)
                    changed = True
                    break
                if w[0] == chain[0]:
                    chain = list(reversed(w[1:])) + chain
                    remaining.pop(idx)
                    changed = True
                    break
        if len(chain) >= 4 and chain[0] == chain[-1]:
            rings.append(chain)
    return rings


def _fetch_overpass_forest_polygons() -> list[list[tuple[float, float]]]:
    """Fetch closed landuse=forest / natural=wood outer rings (ways + stitched relations)."""
    query = """
    [out:json][timeout:25];
    (
      way["landuse"="forest"](48.225,24.210,48.268,24.270);
      way["natural"="wood"](48.225,24.210,48.268,24.270);
      relation["landuse"="forest"](48.225,24.210,48.268,24.270);
      relation["natural"="wood"](48.225,24.210,48.268,24.270);
    );
    out body;
    >;
    out skel qt;
    """
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    for url in OVERPASS_URLS:
        try:
            req = urllib.request.Request(
                url,
                data=data,
                headers={"User-Agent": "DragobratSnowEnricher/1.1"},
            )
            with urllib.request.urlopen(req, timeout=28) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            nodes: dict[int, tuple[float, float]] = {}
            ways: dict[int, list[int]] = {}
            for el in payload.get("elements", []):
                if el.get("type") == "node":
                    nodes[el["id"]] = (float(el["lon"]), float(el["lat"]))
                elif el.get("type") == "way":
                    ways[el["id"]] = el.get("nodes", [])

            rings: list[list[tuple[float, float]]] = []
            for el in payload.get("elements", []):
                if el.get("type") == "way":
                    tags = el.get("tags", {})
                    if tags.get("landuse") == "forest" or tags.get("natural") == "wood":
                        nids = el.get("nodes", [])
                        if len(nids) >= 4 and nids[0] == nids[-1]:
                            pts = [nodes[i] for i in nids if i in nodes]
                            if len(pts) >= 4:
                                rings.append(pts)
                elif el.get("type") == "relation":
                    outer_lists = [
                        ways[m["ref"]]
                        for m in el.get("members", [])
                        if m.get("type") == "way" and m.get("role") in ("outer", "") and m.get("ref") in ways
                    ]
                    for ring_ids in _stitch_ways(outer_lists):
                        pts = [nodes[i] for i in ring_ids if i in nodes]
                        if len(pts) >= 4:
                            rings.append(pts)
            if rings:
                print(f"Loaded {len(rings)} OSM forest outer rings from {url}")
                return rings
        except Exception as exc:
            print(f"Overpass {url} failed: {exc}")
    print("WARNING: Using elevation treeline fallback (no Overpass forest polygons)")
    return []


def _point_in_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _point_in_any_ring(lon: float, lat: float, rings: list[list[tuple[float, float]]]) -> bool:
    # Check point and slight +/- 25m lateral offsets (accounts for narrow ski corridors cut inside forest)
    dlon = 0.00034  # ~25m at 48.24N
    dlat = 0.00022  # ~25m
    probes = [(lon, lat), (lon + dlon, lat), (lon - dlon, lat), (lon, lat + dlat), (lon, lat - dlat)]
    for r in rings:
        hits = sum(1 for px, py in probes if _point_in_ring(px, py, r))
        if hits >= 2:
            return True
    return False


def _sample_linestring(coords: list[list[float]], samples: int = 16) -> list[tuple[float, float]]:
    if not coords:
        return []
    if len(coords) == 1:
        return [(float(coords[0][0]), float(coords[0][1]))]
    seg_lens = []
    total = 0.0
    for i in range(len(coords) - 1):
        d = math.hypot(coords[i + 1][0] - coords[i][0], coords[i + 1][1] - coords[i][1])
        seg_lens.append(d)
        total += d
    if total <= 1e-12:
        return [(float(coords[0][0]), float(coords[0][1]))]
    out: list[tuple[float, float]] = []
    for s in range(samples):
        target = total * (s + 0.5) / samples
        acc = 0.0
        for i, d in enumerate(seg_lens):
            if acc + d >= target or i == len(seg_lens) - 1:
                t = (target - acc) / d if d > 1e-12 else 0.0
                lon = coords[i][0] + t * (coords[i + 1][0] - coords[i][0])
                lat = coords[i][1] + t * (coords[i + 1][1] - coords[i][1])
                out.append((float(lon), float(lat)))
                break
            acc += d
    return out


def _compute_forest_share(
    coords: list[list[float]],
    elev_top: int,
    elev_bot: int,
    rings: list[list[tuple[float, float]]],
) -> float:
    """Compute realistic fraction (0..1) of a trail sheltered by forest/treeline."""
    if elev_bot >= TREELINE_M + 80:
        return 0.0

    if elev_top <= TREELINE_M:
        elev_share = 1.0
    elif elev_bot >= TREELINE_M:
        elev_share = 0.0
    else:
        elev_share = (TREELINE_M - elev_bot) / float(max(1, elev_top - elev_bot))

    if not rings:
        return round(max(0.0, min(1.0, elev_share)), 2)

    pts = _sample_linestring(coords, samples=16)
    if not pts:
        return round(elev_share, 2)
    hits = 0
    for idx, (lon, lat) in enumerate(pts):
        frac = (idx + 0.5) / len(pts)
        e_pt = elev_top - frac * (elev_top - elev_bot)
        if e_pt >= TREELINE_M + 80:
            continue
        if _point_in_any_ring(lon, lat, rings):
            hits += 1
    osm_share = hits / len(pts)
    return round(max(0.0, min(1.0, osm_share)), 2)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    geo: dict[str, Any] = json.loads(GEO_PATH.read_text(encoding="utf-8"))
    rings = _fetch_overpass_forest_polygons()

    pistes = geo.get("pistes", {}).get("features", [])
    hidden_count = 0

    for feat in pistes:
        pr = feat["properties"]
        coords = feat["geometry"]["coordinates"]
        zid = pr.get("zone_id", "stih")
        e_top = int(pr.get("elev_top", 1500))
        e_bot = int(pr.get("elev_bot", 1400))
        length_m = int(pr.get("length_m", 300))
        drop_m = int(pr.get("drop_m", max(0, e_top - e_bot)))
        diff = pr.get("difficulty", "intermediate")

        # Fix Zhuravel synthesized stub elevation (zone sits at 1360-1490m, not 1270m)
        if zid == "zhuravel" and e_top < 1340:
            e_top = 1465
            e_bot = 1365
            drop_m = 100
            length_m = max(length_m, 420)
            pr["elev_top"] = e_top
            pr["elev_bot"] = e_bot
            pr["drop_m"] = drop_m
            pr["length_m"] = length_m

        f_share = _compute_forest_share(coords, e_top, e_bot, rings)

        # Named forest / freeride runs dipping into the lower spruce belt
        name_l = str(pr.get("name", "")).lower()
        if ("лісов" in name_l or zid in ("oaza", "zhuravel")) and e_bot < TREELINE_M:
            f_share = max(f_share, 0.72)
        elif diff == "freeride" and e_bot < TREELINE_M - 10 and e_top < TREELINE_M + 130:
            f_share = max(f_share, 0.62)

        # Hard alpine consistency invariant (Claude §6 test_geo_forest_consistency)
        if e_bot >= TREELINE_M + 80:
            f_share = 0.0

        is_forest = f_share >= 0.50

        if zid in ("oaza", "zhuravel"):
            sector = "forest"
            is_forest = True
            f_share = max(f_share, 0.70)
        elif zid == "zhandarm":
            sector = "piste"
            is_forest = False
            f_share = 0.0
        else:
            sector = "forest" if is_forest else "piste"

        # Mark short OSM stub fragments (<160m) as hidden from lists & sector scoring
        is_hidden = length_m < 160 or (drop_m < 20 and length_m < 220)
        if is_hidden:
            hidden_count += 1

        pr["forest_share"] = round(f_share, 2)
        pr["forest"] = bool(is_forest)
        pr["sector"] = sector
        pr["sector_id"] = f"{zid}_{sector}"
        pr["hidden"] = bool(is_hidden)

    # Ensure every visible sector has at least one trail >= 200m; otherwise fold into sibling sector
    for feat in pistes:
        pr = feat["properties"]
        if pr.get("hidden"):
            continue
        sid = pr["sector_id"]
        zid = pr["zone_id"]
        has_long = any(
            not f["properties"].get("hidden")
            and f["properties"]["sector_id"] == sid
            and int(f["properties"].get("length_m", 0)) >= 200
            for f in pistes
        )
        if not has_long:
            alt = "piste" if pr["sector"] == "forest" else "forest"
            pr["sector"] = alt
            pr["sector_id"] = f"{zid}_{alt}"

    final_sectors: dict[str, list[dict[str, Any]]] = {}
    for feat in pistes:
        pr = feat["properties"]
        if not pr.get("hidden"):
            final_sectors.setdefault(pr["sector_id"], []).append(pr)

    print(f"\nHidden OSM fragments (<160m): {hidden_count}")
    print(f"Active landscape sectors ({len(final_sectors)}):")
    for sid in sorted(final_sectors):
        items = final_sectors[sid]
        e_lo = min(int(i["elev_bot"]) for i in items)
        e_hi = max(int(i["elev_top"]) for i in items)
        print(f"  {sid:18} | {len(items):2} trails | {e_lo}-{e_hi}m")
        for i in items:
            print(f"     - {i['name']} [{i['difficulty']}] {i['length_m']}m {i['elev_top']}->{i['elev_bot']}m forest={i['forest']}({i['forest_share']})")

    GEO_PATH.write_text(json.dumps(geo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved enriched GeoJSON to {GEO_PATH}")


if __name__ == "__main__":
    main()
