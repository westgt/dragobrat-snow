"""Enrich Dragobrat OSM pistes/lifts with exact Open-Meteo elevations, steepness, aspect & 6 mountain zones."""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

GEO_PATH = Path(__file__).resolve().parent.parent / "src" / "dragobrat_geo.json"


def haversine_m(c1: list[float], c2: list[float]) -> float:
    lon1, lat1 = c1
    lon2, lat2 = c2
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bearing_deg(c1: list[float], c2: list[float]) -> float:
    lon1, lat1 = map(math.radians, c1)
    lon2, lat2 = map(math.radians, c2)
    dl = lon2 - lon1
    y = math.sin(dl) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def aspect_ua(deg: float) -> str:
    dirs = ["Пн", "Пн-Сх", "Сх", "Пд-Сх", "Пд", "Пд-Зх", "Зх", "Пн-Зх"]
    return dirs[int(((deg + 22.5) % 360) // 45)]


ZONE_CENTERS = {
    "zhandarm": (24.2305, 48.2350),
    "stih": (24.2305, 48.2478),
    "chaika": (24.2365, 48.2442),
    "vershyna": (24.2345, 48.2500),
    "oaza": (24.2385, 48.2414),
    "zhuravel": (24.2478, 48.2485),
}

ZONE_LABELS = {
    "zhandarm": "Жандарм",
    "stih": "Стіг / ВЛ-1000",
    "chaika": "Чайка",
    "vershyna": "Вершина Карпат",
    "oaza": "Оаза",
    "zhuravel": "Журавель",
}

DIFF_UA = {
    "novice": "Навчальна",
    "easy": "Синя",
    "intermediate": "Червона",
    "advanced": "Чорна",
    "freeride": "Фрірайд",
}


def main() -> None:
    geo = json.loads(GEO_PATH.read_text(encoding="utf-8"))

    # Keep only original OSM pistes (drop previously synthesized ones if re-run)
    pistes = [f for f in geo["pistes"]["features"] if not f.get("properties", {}).get("synthesized")]

    # Add real slope runs alongside Oaza & Zhuravel OSM lifts (since OSM only mapped their lifts)
    for lf in geo["lifts"]["features"]:
        lname = (lf["properties"].get("name") or "").lower()
        coords = lf["geometry"]["coordinates"]
        if len(coords) < 2:
            continue
        if "оаза" in lname and "мультиліфт" not in lname:
            # Offset ~25m north of lift line for the groomed forest piste
            shifted = [[round(c[0], 5), round(c[1] + 0.00025, 5)] for c in reversed(coords)]
            pistes.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": shifted},
                    "properties": {
                        "name": "Оаза · лісова траса" if "1" not in lname else "Оаза · верхній схил",
                        "difficulty": "easy" if "1" not in lname else "intermediate",
                        "piste_type": "downhill",
                        "synthesized": True,
                        "forced_zone": "oaza",
                    },
                }
            )
        elif "журавель" in lname:
            shifted = [[round(c[0], 5), round(c[1] + 0.00022, 5)] for c in reversed(coords)]
            pistes.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": shifted},
                    "properties": {
                        "name": "Журавель · лісова траса",
                        "difficulty": "easy",
                        "piste_type": "downhill",
                        "synthesized": True,
                        "forced_zone": "zhuravel",
                    },
                }
            )

    # Batch Open-Meteo Elevation call for start, mid & end of every trail (handles closed OSM loops too!)
    pts_lat, pts_lon = [], []
    for f in pistes:
        coords = f["geometry"]["coordinates"]
        mid_c = coords[len(coords) // 2]
        pts_lon.extend([coords[0][0], mid_c[0], coords[-1][0]])
        pts_lat.extend([coords[0][1], mid_c[1], coords[-1][1]])

    # Open-Meteo elevation accepts up to 100 coords per request -> chunk in batches of 90
    elevs: list[float] = []
    for start in range(0, len(pts_lat), 90):
        sl_lat = pts_lat[start : start + 90]
        sl_lon = pts_lon[start : start + 90]
        url = (
            "https://api.open-meteo.com/v1/elevation"
            f"?latitude={','.join(str(x) for x in sl_lat)}"
            f"&longitude={','.join(str(x) for x in sl_lon)}"
        )
        elevs.extend(json.loads(urllib.request.urlopen(url, timeout=20).read().decode("utf-8"))["elevation"])

    zone_counts: dict[str, int] = {}
    for idx, f in enumerate(pistes):
        coords = f["geometry"]["coordinates"]
        mid = coords[len(coords) // 2]
        trip = [(round(elevs[idx * 3]), coords[0]), (round(elevs[idx * 3 + 1]), mid), (round(elevs[idx * 3 + 2]), coords[-1])]
        e_top, top_c = max(trip, key=lambda x: x[0])
        e_bot, bot_c = min(trip, key=lambda x: x[0])

        is_loop = coords[0] == coords[-1]
        raw_len = round(sum(haversine_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1)))
        length_m = round(raw_len / 2.2) if is_loop else raw_len
        drop_m = max(10, e_top - e_bot)
        steep_deg = round(math.degrees(math.atan2(drop_m, max(length_m, 30))), 1)
        asp = aspect_ua(bearing_deg(top_c, bot_c))

        forced = f["properties"].get("forced_zone")
        if forced:
            zid = forced
        elif mid[1] < 48.2395 and mid[0] < 24.234:
            zid = "zhandarm"
        elif mid[0] > 24.244:
            zid = "zhuravel"
        elif mid[1] < 48.2432 and mid[0] >= 24.234:
            zid = "oaza"
        else:
            zid = min(["stih", "chaika", "vershyna"], key=lambda k: haversine_m(mid, ZONE_CENTERS[k]))

        diff = f["properties"].get("difficulty") or "intermediate"
        if diff not in DIFF_UA:
            diff = "intermediate"

        zone_counts[zid] = zone_counts.get(zid, 0) + 1
        orig_name = (f["properties"].get("name") or "").strip()
        if orig_name and "?" not in orig_name and f["properties"].get("synthesized"):
            label = orig_name
        elif diff == "freeride":
            label = f"Фрірайд «{ZONE_LABELS[zid]}» #{zone_counts[zid]}"
        elif diff == "advanced":
            label = f"{ZONE_LABELS[zid]} · чорна #{zone_counts[zid]}"
        elif diff == "easy":
            label = f"{ZONE_LABELS[zid]} · синя #{zone_counts[zid]}"
        elif e_top >= 1620 and zid == "stih":
            label = f"Стіг верх · траса #{zone_counts[zid]}"
        else:
            label = f"{ZONE_LABELS[zid]} · траса #{zone_counts[zid]}"

        f["properties"] = {
            "trail_id": f"t{idx + 1}",
            "zone_id": zid,
            "name": label,
            "difficulty": diff,
            "difficulty_ua": DIFF_UA[diff],
            "elev_top": e_top,
            "elev_bot": e_bot,
            "drop_m": drop_m,
            "length_m": length_m,
            "steep_deg": steep_deg,
            "aspect": asp,
            "mid_lon": round(mid[0], 5),
            "mid_lat": round(mid[1], 5),
            "forest": (e_top + e_bot) / 2 < 1490 or zid in ("oaza", "zhuravel"),
            "synthesized": bool(f["properties"].get("synthesized")),
        }

    geo["pistes"]["features"] = pistes
    geo["zones"] = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"zone_id": "zhandarm", "name": "Жандарм"},
                "geometry": {"type": "Polygon", "coordinates": [[[24.2255, 48.2395], [24.2338, 48.2395], [24.2345, 48.2315], [24.2255, 48.2315], [24.2255, 48.2395]]]},
            },
            {
                "type": "Feature",
                "properties": {"zone_id": "stih", "name": "Стіг / ВЛ-1000"},
                "geometry": {"type": "Polygon", "coordinates": [[[24.2238, 48.2505], [24.2335, 48.2492], [24.2378, 48.2465], [24.2355, 48.2448], [24.2255, 48.2455], [24.2238, 48.2505]]]},
            },
            {
                "type": "Feature",
                "properties": {"zone_id": "vershyna", "name": "Вершина Карпат"},
                "geometry": {"type": "Polygon", "coordinates": [[[24.2242, 48.2525], [24.2398, 48.2506], [24.2400, 48.2478], [24.2335, 48.2492], [24.2242, 48.2506], [24.2242, 48.2525]]]},
            },
            {
                "type": "Feature",
                "properties": {"zone_id": "chaika", "name": "Карпатська Чайка"},
                "geometry": {"type": "Polygon", "coordinates": [[[24.2295, 48.2455], [24.2365, 48.2458], [24.2438, 48.2476], [24.2438, 48.2430], [24.2335, 48.2412], [24.2295, 48.2415], [24.2295, 48.2455]]]},
            },
            {
                "type": "Feature",
                "properties": {"zone_id": "oaza", "name": "Оаза"},
                "geometry": {"type": "Polygon", "coordinates": [[[24.2310, 48.2415], [24.2435, 48.2430], [24.2438, 48.2395], [24.2315, 48.2385], [24.2310, 48.2415]]]},
            },
            {
                "type": "Feature",
                "properties": {"zone_id": "zhuravel", "name": "Журавель / Ліс"},
                "geometry": {"type": "Polygon", "coordinates": [[[24.2435, 48.2505], [24.2505, 48.2505], [24.2505, 48.2465], [24.2435, 48.2465], [24.2435, 48.2505]]]},
            },
        ],
    }

    GEO_PATH.write_text(json.dumps(geo, ensure_ascii=False), encoding="utf-8")
    print(f"Total enriched trails: {len(pistes)}, by zone: {zone_counts}")


if __name__ == "__main__":
    main()
