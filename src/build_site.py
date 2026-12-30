"""Alpine Editorial v4.0 — Warm Stone Graphite + Live Panorama Hero + Real 3D MapLibre Dragobrat."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from .terrain_sim import write_sim_texture_from_report, write_zones_mask_from_report

GEO_FILE = Path(__file__).resolve().parent / "dragobrat_geo.json"
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def update_history(history_path: Path, report: dict[str, Any], max_days: int = 180) -> list[dict[str, Any]]:
    """Upsert today's summary into docs/data/history.json so season trends accumulate."""
    history: list[dict[str, Any]] = []
    if history_path.exists():
        try:
            loaded = json.loads(history_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []

    cur = report["current"]
    entry = {
        "date": cur["date"],
        "display_date": cur["display_date"],
        "updated_at_kyiv": report["updated_at_kyiv"],
        "snow_type": cur["snow_type"]["label"],
        "overall": cur["scores"]["overall"],
        "snowboard": cur["scores"]["snowboard_piste"],
        "ski": cur["scores"]["ski_piste"],
        "freeride": cur["scores"]["light_freeride"],
        "ice_score": cur["ice"]["score"],
        "fog_top_score": cur["fog"]["top_1700"]["score"],
        "fog_base_score": cur["fog"]["base_1350"]["score"],
        "depth_base_cm": cur["metrics"]["depth_base_cm"],
        "depth_top_cm": cur["metrics"]["depth_top_cm"],
        "snow_24h_top_cm": cur["metrics"]["snow_24h_top_cm"],
        "temp_base_max": cur["metrics"]["temp_day_base"][1],
        "temp_top_min": cur["metrics"]["temp_day_top"][0],
    }

    by_date = {row["date"]: row for row in history if isinstance(row, dict) and "date" in row}
    by_date[entry["date"]] = entry
    merged = sorted(by_date.values(), key=lambda x: x["date"])[-max_days:]

    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return merged


APP_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" rx="112" fill="#0D0E0D"/>
  <path d="M64 388 L194 186 L272 292 L344 148 L448 388 Z" fill="#1D201D" stroke="#EDEBE5" stroke-width="14" stroke-linejoin="round"/>
  <path d="M194 186 L160 242 L192 228 L216 248 L230 232 Z" fill="#EDEBE5"/>
  <path d="M344 148 L308 222 L340 208 L366 228 L384 218 Z" fill="#EDEBE5"/>
</svg>
"""

PWA_MANIFEST = {
    "name": "Драгобрат — Сніг, Лід і Туман",
    "short_name": "Драгобрат",
    "description": "Жива панорама, 3D-карта схилів, сніг, лід і туман на Драгобраті",
    "start_url": "./",
    "display": "standalone",
    "background_color": "#0B0F14",
    "theme_color": "#0B0F14",
    "icons": [
        {
            "src": "icons/icon-192.png",
            "sizes": "192x192",
            "type": "image/png",
            "purpose": "any",
        },
        {
            "src": "icons/icon-512.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "any",
        },
        {
            "src": "icons/icon-512-maskable.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "maskable",
        },
        {
            "src": "icon.svg",
            "sizes": "any",
            "type": "image/svg+xml",
            "purpose": "any",
        },
    ],
}


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="uk">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#0B0F14" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="Драгобрат" />
  <title>Драгобрат — Сніг, Лід і 3D-карта</title>
  <link rel="manifest" href="manifest.json" />
  <link rel="icon" type="image/svg+xml" href="icon.svg" />
  <link rel="apple-touch-icon" sizes="180x180" href="icons/icon-180.png" />
  <link href="fonts/fonts.css" rel="stylesheet" />
  <link href="vendor/maplibre-gl-4.7.1.css" rel="stylesheet" />
  <script src="vendor/maplibre-gl-4.7.1.js"></script>
  <script src="vendor/chart-4.4.7.umd.min.js"></script>
  <style>
    :root {
      /* v10.0 Deep Alpine Night Palette (#0B0F14) */
      --bg: #0B0F14;
      --surface: #121820;
      --surface-hi: #1A222D;
      --line: #26313E;
      --line-soft: rgba(238, 244, 246, 0.11);
      --glass: rgba(11, 15, 20, 0.64);
      --glass-strong: rgba(18, 24, 32, 0.88);
      --text: #EEF4F6;
      --text-2: #9FB0BE;
      --text-3: #667785;
      --good: #6FD698;
      --warn: #F0B85A;
      --bad: #FF6A4D;
      --fog: #B8C4CC;
      --snow: #B8E6FF;
      --freeze: #5EC8FF;
      --forest-fill: #20372C;
      --mood-tint: transparent;
      --font-display: "Inter Tight", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
      --font-body: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --safe-top: env(safe-area-inset-top, 0px);
      --safe-bottom: env(safe-area-inset-bottom, 0px);
      --dock-h: 64px;
      --dock-gap: max(10px, var(--safe-bottom));
    }

    /* High-contrast daylight "На схилі" theme (readable in bright mountain sunlight & ski goggles) */
    body[data-theme="slope"] {
      --bg: #F2F4F5;
      --surface: #FFFFFF;
      --surface-hi: #E6ECF0;
      --line: #D2DCE3;
      --line-soft: rgba(11, 15, 20, 0.10);
      --glass: rgba(242, 244, 245, 0.84);
      --glass-strong: rgba(255, 255, 255, 0.94);
      --text: #0B0F14;
      --text-2: #43505C;
      --text-3: #6C7A86;
      --good: #1A7F44;
      --warn: #B86B00;
      --bad: #CE331B;
      --fog: #5D6A75;
      --snow: #156B94;
      --freeze: #0077C2;
      --forest-fill: #B8D4C2;
    }

    body[data-mood="fog"]      { --mood-tint: rgba(184, 196, 204, 0.10); }
    body[data-mood="ice"]      { --mood-tint: rgba(255, 106, 77, 0.08); }
    body[data-mood="powder"]   { --mood-tint: rgba(184, 230, 255, 0.11); }
    body[data-mood="bluebird"] { --mood-tint: rgba(94, 200, 255, 0.08); }
    body[data-theme="slope"]   { --mood-tint: rgba(94, 200, 255, 0.08); }

    * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
    html {
      scroll-behavior: smooth; width: 100%; max-width: 100%; overflow-x: clip; background: var(--bg);
      scroll-padding-bottom: calc(var(--dock-h) + var(--dock-gap) + 24px);
    }
    body {
      font-family: var(--font-body);
      background: radial-gradient(1200px 600px at 80% 0%, var(--mood-tint), transparent 65%), var(--bg);
      color: var(--text);
      font-size: 16px;
      line-height: 1.5;
      width: 100%; max-width: 100%; overflow-x: clip;
      -webkit-font-smoothing: antialiased;
      padding-bottom: calc(var(--dock-h) + var(--dock-gap) + 40px);
    }

    .num { font-variant-numeric: tabular-nums; }
    a { color: var(--text); text-decoration: none; }
    button { font-family: inherit; color: inherit; }
    .ic { width: 16px; height: 16px; stroke: currentColor; stroke-width: 1.7; fill: none; stroke-linecap: round; stroke-linejoin: round; flex-shrink: 0; }
    .ic-sm { width: 14px; height: 14px; }
    .ic-lg { width: 18px; height: 18px; }

    /* Status color accents (used ONLY on status dot + single status word!) */
    .st-good { color: var(--good); }
    .st-warn { color: var(--warn); }
    .st-bad  { color: var(--bad); }
    .st-fog  { color: var(--fog); }
    .st-snow { color: var(--snow); }
    .st-mute { color: var(--text-2); }

    .dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
    .dot-good { background: var(--good); }
    .dot-warn { background: var(--warn); }
    .dot-bad  { background: var(--bad); }
    .dot-fog  { background: var(--fog); }
    .dot-mute { background: var(--text-3); }
    .dot-live {
      background: var(--good);
      box-shadow: 0 0 0 0 rgba(141, 203, 143, 0.7);
      animation: livePulse 2.4s infinite;
    }
    @keyframes livePulse {
      0% { box-shadow: 0 0 0 0 rgba(141, 203, 143, 0.65); }
      70% { box-shadow: 0 0 0 7px rgba(141, 203, 143, 0); }
      100% { box-shadow: 0 0 0 0 rgba(141, 203, 143, 0); }
    }

    /* ============================================================
       SCREEN 1 — FULL-BLEED CINEMATIC LIVE CAMERA HERO (100svh)
       ============================================================ */
    .hero {
      position: relative;
      min-height: 100svh;
      width: 100%;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      padding: calc(14px + var(--safe-top)) 16px calc(86px + var(--safe-bottom));
      border-bottom: 1px solid var(--line);
    }
    .hero-bg {
      position: absolute; inset: 0; z-index: 0; overflow: hidden;
      background: #0D0E0D;
    }
    .hero-bg img {
      width: 100%; height: 100%; object-fit: cover; object-position: center 42%;
      display: block;
      transform-origin: center center;
      animation: kenBurns 22s ease-in-out infinite alternate;
      filter: brightness(0.84) contrast(1.04) saturate(0.82) blur(1px);
    }
    @keyframes kenBurns {
      from { transform: scale(1.02); }
      to   { transform: scale(1.09); }
    }
    body[data-mood="fog"] .hero-bg img { filter: brightness(0.78) contrast(0.96) saturate(0.72) blur(1.4px); }
    @media (prefers-reduced-motion: reduce) {
      .hero-bg img { animation: none; }
      .dot-live { animation: none; }
    }

    /* Top + bottom scrim (clear over 3D mountain peaks, strong at bottom for AAA text contrast) */
    .hero-scrim {
      position: absolute; inset: 0; z-index: 2; pointer-events: none;
      background:
        linear-gradient(180deg, rgba(8,14,22,0.56) 0%, rgba(8,14,22,0.04) 20%, rgba(8,14,22,0.02) 38%, rgba(11,15,20,0.82) 54%, rgba(11,15,20,0.97) 72%, #0B0F14 100%);
      transition: background 0.35s ease;
    }
    .hero.photo-mode .hero-scrim {
      background:
        linear-gradient(180deg, rgba(11,15,20,0.54) 0%, rgba(11,15,20,0.08) 24%, rgba(11,15,20,0.16) 44%, rgba(11,15,20,0.88) 68%, #0B0F14 100%);
    }
    .hero.photo-mode .hero-bg img {
      filter: brightness(0.98) contrast(1.06) saturate(0.96);
    }
    .hero-grain {
      position: absolute; inset: 0; z-index: 2; pointer-events: none;
      opacity: 0.035;
      background-image: radial-gradient(rgba(238,244,246,0.7) 0.5px, transparent 0.5px);
      background-size: 3px 3px;
    }

    /* v11.0 Full-Bleed Real 3D WebGL Dragobrat Mountain Hero */
    .hero-3d-wrap {
      position: absolute; inset: 0; z-index: 1; overflow: hidden;
      background: radial-gradient(120% 75% at 50% 18%, #18304A 0%, #0E1C2E 42%, #0B0F14 88%);
      transition: opacity 0.45s ease;
    }
    body[data-mood="fog"] .hero-3d-wrap {
      background: radial-gradient(120% 75% at 50% 20%, #2E3A44 0%, #19222B 48%, #0B0F14 90%);
    }
    body[data-theme="slope"] .hero-3d-wrap {
      background: linear-gradient(180deg, #6EA0C9 0%, #ACCDE6 34%, #DAE6F0 64%, #F2F4F5 100%);
    }
    body[data-theme="slope"][data-mood="fog"] .hero-3d-wrap {
      background: linear-gradient(180deg, #9AAAB8 0%, #C3CFD9 38%, #E1E7EC 68%, #F2F4F5 100%);
    }
    .hero.photo-mode .hero-3d-wrap { opacity: 0; pointer-events: none; }
    .hero:not(.photo-mode) .hero-bg { opacity: 0; pointer-events: none; }
    .hero:not(.photo-mode) .hero-night-row { display: none; }
    .hero.photo-mode .hero-bg { opacity: 1; }
    .hero-bg { transition: opacity 0.45s ease; }

    #hero3dCanvas {
      position: absolute; inset: 0; width: 100%; height: 100%;
      display: block; touch-action: pan-y; cursor: grab;
    }
    #hero3dCanvas.dragging { cursor: grabbing; }

    #hero3dPins {
      position: absolute; inset: 0; z-index: 3; pointer-events: none;
      overflow: hidden; transition: opacity 0.22s ease;
    }
    .hero.photo-mode #hero3dPins,
    .hero.photo-mode #altElevator { opacity: 0; pointer-events: none; }
    .hero.laser-scrubbing #hero3dPins { opacity: 0; pointer-events: none; }

    .m3d-pin {
      position: absolute; top: 0; left: 0;
      transform: translate3d(-999px, -999px, 0);
      display: flex; flex-direction: column; align-items: center;
      pointer-events: auto; cursor: pointer;
      background: none; border: none; padding: 0;
      will-change: transform;
    }
    .m3d-pin.non-click { pointer-events: none; cursor: default; }
    .m3d-pin.desk-only { display: none; }
    @media (min-width: 760px) { .m3d-pin.desk-only { display: flex; } }
    .m3d-chip {
      display: inline-flex; align-items: center; gap: 4px;
      padding: 2px 7px; border-radius: 999px;
      background: rgba(11, 15, 20, 0.72);
      backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
      border: 1px solid rgba(238, 244, 246, 0.22);
      color: #EEF4F6; font-size: 10.5px; font-weight: 600;
      white-space: nowrap; box-shadow: 0 4px 14px rgba(0, 0, 0, 0.36);
      transition: transform 0.15s ease, border-color 0.15s ease;
    }
    @media (min-width: 760px) { .m3d-chip { padding: 3px 8px; gap: 5px; font-size: 11px; } }
    .m3d-pin:hover .m3d-chip { transform: translateY(-2px); border-color: rgba(238, 244, 246, 0.55); }
    .m3d-elev { opacity: 0.72; font-weight: 500; font-size: 10px; }
    .m3d-stem {
      width: 1px; height: 9px;
      background: linear-gradient(180deg, rgba(238,244,246,0.55), rgba(238,244,246,0.08));
    }
    .m3d-dot {
      width: 7px; height: 7px; border-radius: 50%;
      border: 1.5px solid rgba(11,15,20,0.85);
      box-shadow: 0 0 8px rgba(255,255,255,0.45);
    }
    body[data-theme="slope"] .m3d-chip {
      background: rgba(255, 255, 255, 0.88);
      border-color: rgba(11, 15, 20, 0.16);
      color: #0B0F14;
      box-shadow: 0 4px 12px rgba(11, 15, 20, 0.14);
    }
    body[data-theme="slope"] .m3d-stem {
      background: linear-gradient(180deg, rgba(11,15,20,0.48), rgba(11,15,20,0.06));
    }

    /* Compact 3D / Photo Switch + Live Mountain Telemetry Bar */
    .hero-3d-bar {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      flex-wrap: nowrap; margin-top: 9px; min-width: 0;
    }
    .hero-view-seg {
      display: inline-flex; padding: 2px; border-radius: 999px; flex-shrink: 0;
      background: var(--glass); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(238, 244, 246, 0.16);
    }
    .hv-btn {
      border: none; background: transparent; color: var(--text-2);
      font-size: 11.5px; font-weight: 600; padding: 4px 10px; border-radius: 999px;
      cursor: pointer; transition: 0.15s ease; white-space: nowrap;
    }
    .hv-btn.active { background: var(--text); color: var(--bg); }
    .hero-3d-meta {
      display: inline-flex; align-items: center; gap: 6px; min-width: 0;
      padding: 4px 10px; border-radius: 999px;
      background: var(--glass); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(238, 244, 246, 0.14);
      font-size: 11px; font-weight: 600; color: var(--text);
      overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .hero-3d-meta > span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .hero-3d-meta .meta-desk { display: none; }
    @media (min-width: 760px) {
      .hero-3d-meta .meta-mob { display: none; }
      .hero-3d-meta .meta-desk { display: inline; }
    }
    .hero-3d-hint {
      font-size: 10.5px; color: var(--text-2); opacity: 0.85; flex-shrink: 0;
      transition: opacity 0.4s ease;
    }
    .hero-3d-hint.gone { display: none; }
    .hero.photo-mode .hero-3d-hint,
    .hero.photo-mode .hero-sim-seg,
    .hero.photo-mode .hero-sim-legend { display: none !important; }
    body[data-theme="slope"] .hero-view-seg,
    body[data-theme="slope"] .hero-sim-seg,
    body[data-theme="slope"] .hero-3d-meta,
    body[data-theme="slope"] .hero-sim-legend {
      background: rgba(255, 255, 255, 0.88);
      border-color: rgba(11, 15, 20, 0.14);
      color: #0B0F14;
    }

    /* 3D Mountain Simulation Layer Switcher (Реалізм / Сніг / Вітер — v12.0) */
    .hero-3d-controls {
      display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0;
    }
    .hero-sim-seg {
      display: inline-flex; padding: 2px; border-radius: 999px; flex-shrink: 0;
      background: var(--glass); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(94, 200, 255, 0.24);
    }
    .hsim-btn {
      border: none; background: transparent; color: var(--text-2);
      font-size: 11px; font-weight: 600; padding: 4px 8px; border-radius: 999px;
      cursor: pointer; transition: 0.15s ease; white-space: nowrap;
    }
    .hsim-btn.active {
      background: rgba(94, 200, 255, 0.22); color: #AEE6FF;
      box-shadow: inset 0 0 0 1px rgba(94, 200, 255, 0.48);
    }
    body[data-theme="slope"] .hsim-btn.active {
      background: #0D5E8C; color: #FFFFFF; box-shadow: none;
    }
    .hero-sim-legend {
      position: relative; z-index: 4;
      display: none; align-items: center; gap: 8px; flex-wrap: nowrap;
      margin: 0;
      padding: 4px 10px; border-radius: 999px; max-width: 100%; overflow-x: auto; scrollbar-width: none;
      background: rgba(11, 15, 20, 0.72); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
      border: 1px solid rgba(238, 244, 246, 0.15);
      font-size: 10px; font-weight: 600; color: var(--text);
    }
    .hero-sim-legend::-webkit-scrollbar { display: none; }
    .hero-sim-legend.show { display: inline-flex; }
    .hero-sim-legend span { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
    .sim-sw { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
    .sim-sw-line { width: 14px; height: 2px; border-radius: 2px; background: linear-gradient(90deg, rgba(204,247,255,0.22), #CCF7FF); display: inline-block; flex-shrink: 0; }
    body[data-theme="slope"] .sim-sw-line { background: linear-gradient(90deg, rgba(13,94,140,0.25), #0D5E8C); }

    /* Landscape Zone Physics Chips & Embedded Zone Snow Pie inside Map Sheet (v12.0) */
    .zone-phys-strip {
      display: flex; flex-wrap: wrap; gap: 5px; margin-top: 7px;
    }
    .zp-chip {
      display: inline-flex; align-items: center; gap: 4px;
      padding: 3px 8px; border-radius: 999px;
      background: rgba(237, 235, 229, 0.06);
      border: 1px solid rgba(237, 235, 229, 0.11);
      font-size: 11px; font-weight: 500; color: var(--text-2); white-space: nowrap;
    }
    .zp-chip.drift { background: rgba(64, 223, 208, 0.12); border-color: rgba(64, 223, 208, 0.30); color: #7EECE2; }
    .zp-chip.scour { background: rgba(226, 98, 75, 0.12); border-color: rgba(226, 98, 75, 0.30); color: #F0A393; }
    .zp-chip.surf  { background: rgba(141, 203, 143, 0.10); border-color: rgba(141, 203, 143, 0.25); color: var(--text); }
    .zp-chip.surf-warn { background: rgba(227, 177, 90, 0.13); border-color: rgba(227, 177, 90, 0.34); color: #F5D28A; }
    body[data-theme="slope"] .zp-chip { background: rgba(11, 15, 20, 0.05); border-color: rgba(11, 15, 20, 0.12); color: #2B3640; }
    body[data-theme="slope"] .zp-chip.surf-warn { background: rgba(194, 118, 12, 0.12); border-color: rgba(194, 118, 12, 0.34); color: #8A4F00; }
    body[data-theme="slope"] .zp-chip.drift { background: rgba(0, 128, 120, 0.12); border-color: rgba(0, 128, 120, 0.32); color: #00665E; }
    body[data-theme="slope"] .zp-chip.scour { background: rgba(196, 56, 36, 0.10); border-color: rgba(196, 56, 36, 0.28); color: #A82816; }

    .inline-pie-card {
      margin-top: 10px; padding: 10px 11px; border-radius: 12px;
      background: rgba(237, 235, 229, 0.035);
      border: 1px solid rgba(237, 235, 229, 0.10);
      display: flex; flex-direction: column; gap: 7px;
    }
    body[data-theme="slope"] .inline-pie-card {
      background: rgba(11, 15, 20, 0.035); border-color: rgba(11, 15, 20, 0.11);
    }
    .ip-head {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      font-size: 11.5px; font-weight: 600; color: var(--text);
    }
    .ip-sub { font-size: 10.5px; font-weight: 500; color: var(--text-3); }
    .ip-stack {
      display: flex; flex-direction: column; border-radius: 8px; overflow: hidden;
      border: 1px solid rgba(237, 235, 229, 0.14);
    }
    .ip-layer {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      padding: 4px 8px; font-size: 11px; line-height: 1.25;
      border-bottom: 1px solid rgba(13, 14, 13, 0.28);
    }
    .ip-layer:last-child { border-bottom: none; }
    .ip-layer.k-powder { background: rgba(215, 238, 250, 0.20); color: var(--text); }
    .ip-layer.k-wind   { background: rgba(207, 202, 192, 0.16); color: var(--text); }
    .ip-layer.k-packed { background: rgba(185, 180, 169, 0.12); color: var(--text); }
    .ip-layer.k-crust  { background: rgba(227, 177, 90, 0.22); color: #F5CE7E; font-weight: 600; }
    .ip-layer.k-base   { background: rgba(120, 116, 108, 0.16); color: var(--text-2); }
    body[data-theme="slope"] .ip-layer.k-powder { background: rgba(0, 130, 195, 0.12); }
    body[data-theme="slope"] .ip-layer.k-crust  { background: rgba(215, 128, 24, 0.18); color: #8A4A00; }
    .ip-layer-cm { font-size: 10.5px; color: var(--text-2); white-space: nowrap; }
    .ip-summary { font-size: 11.5px; color: var(--text-2); line-height: 1.38; }

    .map-sim-insight {
      margin-top: 5px; padding: 5px 9px; border-radius: 10px;
      background: rgba(11, 15, 20, 0.72); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
      border: 1px solid rgba(94, 200, 255, 0.24);
      font-size: 10.5px; line-height: 1.3; color: var(--text); max-width: 300px;
      pointer-events: auto;
    }
    body[data-theme="slope"] .map-sim-insight {
      background: rgba(255, 255, 255, 0.90); border-color: rgba(13, 94, 140, 0.24); color: #0B0F14;
    }
    @media (max-width: 720px) {
      .map-sim-insight { display: none; }
      .hero-3d-meta { display: none; }
    }
    .pie-seg.zones-seg {
      display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 4px; width: 100%; border-radius: 14px; padding: 4px;
    }
    .pie-seg.zones-seg .pie-tab {
      width: 100%; justify-content: center; text-align: center;
      padding: 6px 4px; font-size: 11px; border-radius: 10px;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    @media (min-width: 720px) {
      .pie-seg.zones-seg {
        display: inline-flex; flex-wrap: wrap; width: auto; border-radius: 999px; padding: 3px;
      }
      .pie-seg.zones-seg .pie-tab {
        width: auto; padding: 5px 11px; font-size: 12px; border-radius: 999px;
      }
    }
    .pie-zone-meta {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px;
      margin-bottom: 8px; font-size: 11.5px; color: var(--text-2);
    }
    .pie-map-link {
      border: none; background: rgba(237, 235, 229, 0.08); color: var(--text);
      padding: 4px 9px; border-radius: 999px; font-size: 11px; font-weight: 600;
      cursor: pointer; white-space: nowrap;
    }
    .pie-map-link:hover { background: rgba(237, 235, 229, 0.16); }

    /* ============================================================
       v13.0 UNIFIED 3D MOUNTAIN COMMAND CENTER + SATELLITE MODAL
       ============================================================ */
    .m3d-pin.active .m3d-chip {
      background: #EEF4F6; color: #0B0F14;
      border-color: rgba(94, 200, 255, 0.85);
      box-shadow: 0 0 0 2px rgba(94, 200, 255, 0.32), 0 6px 18px rgba(0, 0, 0, 0.55);
      font-weight: 700; transform: translateY(-2px);
    }
    .m3d-pin.active .m3d-elev { opacity: 0.78; }
    .m3d-pin.in-cloud .m3d-chip { border-color: rgba(196, 212, 226, 0.45); }
    .m3d-cloud-tag { font-size: 9.5px; opacity: 0.85; margin-left: 1px; }
    body[data-theme="slope"] .m3d-pin.active .m3d-chip {
      background: #0D5E8C; color: #FFFFFF; border-color: #0D5E8C;
    }

    .hero.v13-hub {
      min-height: auto; height: auto; overflow: visible;
      padding: 0; display: flex; flex-direction: column; justify-content: flex-start;
      background: var(--bg);
    }
    .hub-stage {
      position: relative; width: 100%; height: 56svh; min-height: 400px; max-height: 510px;
      overflow: hidden; flex-shrink: 0;
      border-bottom: 1px solid var(--line);
    }
    .hero.v13-hub .hero-top {
      position: relative; z-index: 8; padding: calc(12px + var(--safe-top)) 14px 0;
    }
    .hero.v13-hub .hero-scrim {
      background: linear-gradient(180deg, rgba(8,14,22,0.56) 0%, rgba(8,14,22,0.04) 24%, rgba(8,14,22,0.02) 72%, rgba(11,15,20,0.78) 100%);
    }
    body[data-theme="slope"] .hero.v13-hub .hero-scrim {
      background: linear-gradient(180deg, rgba(242,244,245,0.44) 0%, rgba(242,244,245,0.02) 24%, rgba(242,244,245,0.02) 76%, rgba(242,244,245,0.74) 100%);
    }
    .hub-sat-btn {
      display: inline-flex; align-items: center; gap: 5px; flex-shrink: 0;
      height: 28px; padding: 0 10px; border-radius: 999px;
      background: rgba(94, 200, 255, 0.14); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(94, 200, 255, 0.36); color: #CBEFFF;
      font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap;
      transition: 0.15s ease;
    }
    .hub-sat-btn:hover { background: rgba(94, 200, 255, 0.24); }
    @media (max-width: 559px) { .hub-sat-btn { display: none; } }
    body[data-theme="slope"] .hub-sat-btn {
      background: rgba(13, 94, 140, 0.12); border-color: rgba(13, 94, 140, 0.34); color: #0B4A6E;
    }
    .hub-stage-foot { display: none; }
    .hub-cloud-badge {
      display: inline-flex; align-items: center; gap: 6px; pointer-events: auto;
      padding: 5px 10px; border-radius: 12px; max-width: 100%;
      background: rgba(11, 15, 20, 0.78); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(196, 214, 228, 0.24);
      font-size: 11px; line-height: 1.28; color: var(--text);
    }
    body[data-theme="slope"] .hub-cloud-badge {
      background: rgba(255, 255, 255, 0.90); border-color: rgba(11, 15, 20, 0.15); color: #0B0F14;
    }

    /* Unified Time & Cloud Timeline Bar */
    .hub-time-card {
      margin: 10px 14px 0; padding: 8px 10px; border-radius: 16px;
      background: rgba(17, 22, 29, 0.92); backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
      border: 1px solid var(--line);
      display: flex; flex-direction: column; gap: 6px;
    }
    body[data-theme="slope"] .hub-time-card {
      background: rgba(255, 255, 255, 0.94); border-color: rgba(11, 15, 20, 0.14);
    }
    .hub-time-meta {
      display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
      font-size: 11px; line-height: 1.3; color: var(--text-2);
    }
    .hub-time-meta strong { color: var(--text); font-weight: 600; }
    .hub-time-trend { color: #9EDBFF; font-weight: 500; }
    body[data-theme="slope"] .hub-time-trend { color: #0D5E8C; }
    .hub-time-row {
      position: relative; display: flex; align-items: center; gap: 6px; padding-bottom: 2px;
    }

    /* Unified Command Rail (6 Zones + Snow Inspector + Verdict KPIs) */
    .hub-panel-wrap {
      padding: 10px 14px 18px; display: flex; flex-direction: column; gap: 10px;
    }
    .hub-card {
      background: var(--surface); border: 1px solid var(--line);
      border-radius: 16px; padding: 12px 13px;
      display: flex; flex-direction: column; gap: 9px;
    }
    .hub-verdict-top {
      display: flex; align-items: baseline; justify-content: space-between; gap: 8px; flex-wrap: wrap;
    }
    .hub-kword-sm {
      font-family: var(--font-display); font-weight: 700; font-size: 24px;
      letter-spacing: -0.03em; line-height: 1.05; color: var(--text);
    }
    .hub-verdict-sub { font-size: 13px; font-weight: 600; color: var(--text); line-height: 1.25; }
    .hub-verdict-why { font-size: 12px; color: var(--text-2); line-height: 1.38; }
    .hub-scores-row {
      display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
      font-size: 12px; color: var(--text-2);
    }
    .hub-scores-row strong { color: var(--text); font-weight: 700; }
    .hub-kpi-4 {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px;
    }
    .hub-kpi {
      background: var(--surface-hi); border: 1px solid var(--line);
      border-radius: 11px; padding: 8px 9px; display: flex; flex-direction: column; gap: 2px; min-width: 0;
    }
    .hub-kpi-k { display: flex; align-items: center; justify-content: space-between; font-size: 10.5px; color: var(--text-3); }
    .hub-kpi-v { font-family: var(--font-display); font-size: 16px; font-weight: 700; color: var(--text); line-height: 1.15; }
    .hub-kpi-s { font-size: 10.5px; color: var(--text-2); line-height: 1.25; }

    /* 6-Zone Tactile Selector Grid */
    .hub-zones-head {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      font-size: 11.5px; font-weight: 600; color: var(--text-2);
    }
    .hub-zones-grid {
      display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px;
    }
    .hz-btn {
      display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
      padding: 6px 7px; border-radius: 11px; text-align: left; cursor: pointer;
      background: rgba(237, 235, 229, 0.04); border: 1px solid var(--line);
      color: var(--text); transition: 0.14s ease; min-width: 0;
    }
    .hz-btn:hover { background: rgba(237, 235, 229, 0.08); }
    .hz-btn.active {
      background: rgba(94, 200, 255, 0.14); border-color: rgba(94, 200, 255, 0.55);
      box-shadow: inset 0 0 0 1px rgba(94, 200, 255, 0.22);
    }
    body[data-theme="slope"] .hz-btn { background: rgba(11, 15, 20, 0.035); }
    body[data-theme="slope"] .hz-btn.active { background: rgba(13, 94, 140, 0.12); border-color: #0D5E8C; }
    .hz-top { display: flex; align-items: center; justify-content: space-between; width: 100%; gap: 3px; }
    .hz-name { font-size: 11px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .hz-sub { font-size: 10px; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; width: 100%; }

    /* Tactile Snow Texture Visual Swatch inside Selected Zone Inspector */
    .snow-tex-bar {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      padding: 7px 10px; border-radius: 11px; border: 1px solid var(--line);
      font-size: 11.5px; line-height: 1.3;
    }
    .snow-tex-bar.tex-powder {
      background: linear-gradient(120deg, rgba(56, 224, 255, 0.16), rgba(140, 210, 255, 0.08));
      border-color: rgba(56, 224, 255, 0.34);
    }
    .snow-tex-bar.tex-crust {
      background: linear-gradient(120deg, rgba(240, 138, 60, 0.18), rgba(226, 98, 75, 0.08));
      border-color: rgba(240, 138, 60, 0.38);
    }
    .snow-tex-bar.tex-packed {
      background: linear-gradient(120deg, rgba(108, 155, 200, 0.16), rgba(141, 203, 143, 0.07));
      border-color: rgba(108, 155, 200, 0.32);
    }
    .snow-tex-bar.tex-wet {
      background: linear-gradient(120deg, rgba(158, 107, 67, 0.22), rgba(158, 107, 67, 0.08));
      border-color: rgba(158, 107, 67, 0.40);
    }
    .snow-tex-title { font-weight: 700; color: var(--text); }
    .snow-tex-feel { font-size: 11px; color: var(--text-2); margin-top: 1px; }
    .hub-sat-full-btn {
      width: 100%; display: inline-flex; align-items: center; justify-content: center; gap: 6px;
      padding: 9px 12px; border-radius: 12px; cursor: pointer;
      background: rgba(94, 200, 255, 0.12); border: 1px solid rgba(94, 200, 255, 0.32);
      color: var(--text); font-size: 12px; font-weight: 600; transition: 0.15s ease;
    }
    .hub-sat-full-btn:hover { background: rgba(94, 200, 255, 0.20); }

    /* On-Demand Satellite Map Modal (keeps MapLibre 100% functional without duplicating Screen 1!) */
    .map-section.sat-modal {
      display: none; position: fixed; inset: 0; z-index: 190;
      width: 100%; height: 100dvh; background: var(--bg);
    }
    .map-section.sat-modal.open { display: block; }
    .sat-close-btn {
      display: inline-flex; align-items: center; gap: 5px; height: 32px; padding: 0 12px;
      border-radius: 999px; border: 1px solid rgba(238, 244, 246, 0.28);
      background: rgba(11, 15, 20, 0.88); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      color: var(--text); font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap;
    }
    body[data-theme="slope"] .sat-close-btn {
      background: rgba(255, 255, 255, 0.94); border-color: rgba(11, 15, 20, 0.20); color: #0B0F14;
    }
    .hub-card .role-switch {
      height: 30px; padding: 3px; gap: 2px;
      display: inline-flex; width: auto; max-width: none;
    }
    .hub-card .role-btn {
      padding: 0 10px; font-size: 11.5px; white-space: nowrap;
      display: inline-flex; align-items: center; justify-content: center;
    }

    @media (min-width: 960px) {
      .hero.v13-hub {
        height: 100svh; min-height: 780px; max-height: 980px;
        position: relative; overflow: hidden; display: block;
        padding: 0 !important;
      }
      .hero.v13-hub .role-switch { display: inline-flex !important; }
      .hub-stage {
        position: absolute; inset: 0; height: 100%; max-height: none; border-bottom: none;
      }
      .hero.v13-hub .hero-top {
        position: absolute; top: 14px; left: 20px; right: 20px; padding: 0; pointer-events: none;
      }
      .hero.v13-hub .hero-top .hero-nav,
      .hero.v13-hub .hero-top .hero-3d-bar { pointer-events: auto; }
      .hero.v13-hub .hero-3d-bar { margin-left: 386px; margin-top: 8px; }
      .hero.v13-hub .hub-stage-foot { display: none; }
      .hero.v13-hub .alt-elev { right: 20px; top: 112px; }
      .hub-panel-wrap {
        position: absolute; left: 20px; top: 64px; bottom: 16px; width: 372px; z-index: 9;
        padding: 0; overflow-y: auto; scrollbar-width: thin;
        gap: 9px;
      }
      .hub-panel-wrap .hub-card {
        background: rgba(14, 19, 25, 0.86); backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
        box-shadow: 0 12px 34px rgba(0, 0, 0, 0.42);
      }
      body[data-theme="slope"] .hub-panel-wrap .hub-card {
        background: rgba(255, 255, 255, 0.92); box-shadow: 0 10px 28px rgba(11, 15, 20, 0.14);
      }
      .hub-time-card {
        position: absolute; left: 408px; right: 76px; bottom: 16px; z-index: 9;
        margin: 0 auto; max-width: 790px;
        box-shadow: 0 12px 32px rgba(0, 0, 0, 0.48);
      }
    }

    /* Open transparent stage in center of Hero so the 3D mountain breathes & can be orbited */
    .hero-3d-window {
      position: relative; z-index: 3; flex: 1; min-height: 215px;
      pointer-events: none;
    }
    @media (min-width: 960px) { .hero-3d-window { min-height: 290px; } }

    /* Sleek Vertical 3D Laser Altitude Elevator on right edge (pinned inside open 3D mountain stage!) */
    .alt-elev {
      position: absolute; right: 6px; top: calc(146px + var(--safe-top)); transform: none;
      z-index: 5; display: flex; align-items: center; gap: 8px;
      touch-action: none; user-select: none; cursor: ns-resize;
      padding: 6px 2px;
    }
    @media (min-width: 960px) { .alt-elev { right: 28px; top: 126px; padding: 6px 4px; transform: none; } }
    .alt-elev-track {
      position: relative; width: 6px; height: 148px; border-radius: 999px;
      background: rgba(11, 15, 20, 0.56);
      backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
      border: 1px solid rgba(238, 244, 246, 0.26);
      box-shadow: 0 4px 16px rgba(0,0,0,0.35);
    }
    @media (min-width: 960px) { .alt-elev-track { height: 210px; width: 7px; } }
    body[data-theme="slope"] .alt-elev-track {
      background: rgba(255, 255, 255, 0.78);
      border-color: rgba(11, 15, 20, 0.22);
      box-shadow: 0 4px 14px rgba(11,15,20,0.14);
    }
    .alt-elev-cloud {
      position: absolute; left: 0; right: 0; top: 0; border-radius: 999px 999px 0 0;
      background: rgba(205, 218, 228, 0.55); pointer-events: none;
    }
    .alt-elev-forest {
      position: absolute; left: 0; right: 0; bottom: 0; border-radius: 0 0 999px 999px;
      background: rgba(56, 114, 82, 0.65); pointer-events: none;
    }
    .alt-elev-tick {
      position: absolute; right: 10px; transform: translateY(-50%);
      font-size: 9px; font-weight: 600; color: var(--text);
      white-space: nowrap; pointer-events: none;
      padding: 1px 3px; border-radius: 4px;
      background: rgba(11, 15, 20, 0.54);
    }
    @media (min-width: 960px) { .alt-elev-tick { right: 12px; font-size: 9.5px; padding: 1px 4px; } }
    body[data-theme="slope"] .alt-elev-tick {
      background: rgba(255, 255, 255, 0.80); color: #16222C;
    }
    .alt-elev-thumb {
      position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
      width: 16px; height: 16px; border-radius: 50%;
      background: #EEF4F6; border: 2px solid #0B0F14;
      box-shadow: 0 0 0 3px rgba(94, 200, 255, 0.35), 0 3px 10px rgba(0,0,0,0.5);
      transition: transform 0.12s ease;
    }
    .alt-elev.active .alt-elev-thumb {
      transform: translate(-50%, -50%) scale(1.22);
      background: #5EC8FF;
    }
    .alt-elev-pill {
      position: absolute; right: 24px; top: 50%; transform: translateY(-50%);
      padding: 5px 10px; border-radius: 10px;
      background: rgba(11, 15, 20, 0.88);
      backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
      border: 1px solid rgba(94, 200, 255, 0.45);
      color: #EEF4F6; font-size: 11px; font-weight: 600;
      white-space: nowrap; pointer-events: none;
      opacity: 0; transition: opacity 0.18s ease;
      box-shadow: 0 8px 24px rgba(0,0,0,0.45);
    }
    .alt-elev.active .alt-elev-pill { opacity: 1; }
    body[data-theme="slope"] .alt-elev-pill {
      background: rgba(255, 255, 255, 0.94); color: #0B0F14;
      border-color: rgba(0, 119, 194, 0.45);
    }

    .hero-top, .hero-bottom {
      position: relative; z-index: 4;
      width: 100%; max-width: 1200px; margin: 0 auto;
    }

    /* Hero Header Bar */
    .hero-nav {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
    }
    .loc-title {
      font-family: var(--font-display); font-weight: 700; font-size: 16px;
      letter-spacing: -0.01em; color: var(--text);
      display: flex; align-items: baseline; gap: 8px; white-space: nowrap;
    }
    .loc-sub { color: var(--text-2); font-weight: 500; font-size: 12px; white-space: nowrap; }
    .nav-right { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
    .glass-chip {
      display: inline-flex; align-items: center; gap: 6px;
      height: 32px; padding: 0 11px; border-radius: 999px;
      background: var(--glass); backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
      border: 1px solid rgba(237,235,229,0.12);
      font-size: 12px; font-weight: 500; color: var(--text);
      white-space: nowrap; flex-shrink: 0;
      cursor: pointer; transition: background 0.16s ease;
    }
    .glass-chip:hover { background: rgba(29,32,29,0.78); }

    /* Mobile Role Switcher (32px height, glass) */
    .role-switch {
      margin-top: 12px;
      display: grid; grid-template-columns: repeat(3, 1fr); gap: 3px;
      height: 34px; padding: 3px; border-radius: 999px;
      background: var(--glass); backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
      border: 1px solid rgba(237,235,229,0.12);
      max-width: 360px;
    }
    .role-btn {
      border: none; background: transparent; border-radius: 999px;
      font-size: 13px; font-weight: 500; color: var(--text-2);
      cursor: pointer; transition: all 0.18s ease;
    }
    .role-btn.active {
      background: var(--text); color: #0D0E0D; font-weight: 600;
    }

    /* Elevation Altimeter Scale (Claude's WOW detail #1 — right edge of Hero!) */
    .alt-scale {
      position: absolute; right: 16px; top: 50%; transform: translateY(-54%);
      z-index: 4; height: 220px; width: 112px;
      pointer-events: none;
      display: flex; align-items: stretch; justify-content: flex-end;
    }
    .alt-track {
      position: relative; width: 2px; height: 100%;
      background: linear-gradient(180deg, rgba(237,235,229,0.55), rgba(237,235,229,0.16));
      border-radius: 2px;
    }
    .alt-end-top, .alt-end-bot {
      position: absolute; right: 8px;
      font-size: 11px; color: var(--text-2); font-variant-numeric: tabular-nums; white-space: nowrap;
    }
    .alt-end-top { top: -5px; }
    .alt-end-bot { bottom: -5px; }
    .alt-mark {
      position: absolute; right: 0; transform: translateY(-50%);
      display: flex; align-items: center; gap: 6px; white-space: nowrap;
    }
    .alt-mark-pill {
      padding: 2px 7px; border-radius: 6px;
      background: rgba(13,14,13,0.72); backdrop-filter: blur(12px);
      border: 1px solid rgba(237,235,229,0.14);
      font-size: 11px; font-weight: 500; color: var(--text);
    }
    .alt-tick { width: 10px; height: 1.5px; background: var(--text); }
    .alt-tick.fog { background: var(--fog); }
    .alt-tick.zero { background: var(--snow); }

    /* Hero Bottom Grid (Mobile stacked, Desktop 560px left + 400px right glass HUD) */
    .hero-bottom {
      display: flex; flex-direction: column; gap: 11px;
      padding-top: 8px;
    }
    .hero-main-col { display: flex; flex-direction: column; gap: 6px; max-width: 580px; }
    .hero-eyebrow {
      font-size: 12px; font-weight: 500; color: var(--text-2);
      display: flex; align-items: center; gap: 8px; letter-spacing: 0.02em; text-transform: uppercase;
      text-shadow: 0 1px 10px rgba(8, 12, 18, 0.92);
    }
    body[data-theme="slope"] .hero-eyebrow { text-shadow: none; color: rgba(11, 15, 20, 0.78); }
    .hero-verdict {
      font-family: var(--font-display);
      font-weight: 600;
      font-size: 22px;
      line-height: 1.15;
      letter-spacing: -0.02em;
      color: var(--text);
      transition: opacity 0.2s ease;
    }
    .hero-reason {
      font-size: 15px; color: var(--text-2); line-height: 1.45; max-width: 48ch;
      transition: opacity 0.2s ease;
    }

    /* Mobile inline rider score strip (hidden on desktop which has the 2-col panel) */
    .mobile-riders-inline {
      display: inline-flex; align-items: center; gap: 14px;
      font-size: 13px; color: var(--text-2); padding-top: 2px;
    }
    .mobile-riders-inline strong { color: var(--text); font-weight: 600; }

    /* Desktop dual-rider panel (hidden on mobile; mobile uses role switcher) */
    .desktop-riders { display: none; }

    /* 4-cell HUD */
    .hud-4 {
      display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px;
    }
    .hud-cell {
      background: var(--glass);
      backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
      border: 1px solid rgba(237,235,229,0.10);
      border-radius: 14px;
      padding: 12px 13px;
      display: flex; flex-direction: column; gap: 3px;
    }
    .hud-k {
      font-size: 12px; color: var(--text-2);
      display: flex; align-items: center; justify-content: space-between; gap: 6px;
    }
    .hud-v {
      font-family: var(--font-display); font-weight: 600; font-size: 20px;
      line-height: 1.15; color: var(--text); letter-spacing: -0.02em;
    }
    .hud-s { font-size: 12px; color: var(--text-3); }

    .hero-foot {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      padding-top: 2px;
    }
    .cam-source {
      font-size: 12px; color: var(--text-2);
      display: inline-flex; align-items: center; gap: 6px;
    }
    .scroll-cue {
      display: inline-flex; align-items: center; gap: 5px;
      font-size: 12px; color: var(--text-2); cursor: pointer;
    }

    /* ============================================================
       SCREEN 2 — FULL-BLEED 3D MAPLIBRE DRAGOBRAT MAP
       ============================================================ */
    .map-section {
      position: relative;
      width: 100%;
      height: 100svh;
      min-height: 580px;
      background: #0B0C0B;
      border-bottom: 1px solid var(--line);
      overflow: hidden;
    }
    .map-section.fullscreen {
      position: fixed; inset: 0; z-index: 180;
      height: 100svh; width: 100vw;
    }
    #map3d { position: absolute; inset: 0; width: 100%; height: 100%; overflow: hidden; }
    #windCanvas {
      position: absolute; inset: 0; width: 100%; height: 100%;
      pointer-events: none; z-index: 6; opacity: 0.72;
      transition: opacity 0.25s ease;
    }
    #windCanvas.off { opacity: 0; }

    /* Wind Compass Pill */
    .wind-pill {
      display: inline-flex; align-items: center; gap: 5px;
      height: 32px; padding: 0 10px; border-radius: 999px;
      background: var(--glass-strong); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid var(--line);
      font-size: 11px; font-weight: 600; color: var(--text); white-space: nowrap; flex-shrink: 0;
    }
    .wind-arrow {
      display: inline-flex; transition: transform 0.5s cubic-bezier(0.22, 1, 0.36, 1);
    }

    /* Difficulty Filter Row (Desktop inline + inside Layers Popover on Mobile) */
    .diff-chips {
      display: flex; gap: 5px; flex-wrap: wrap;
    }
    .df-chip {
      flex-shrink: 0; height: 26px; padding: 0 10px; border-radius: 999px;
      background: rgba(13, 14, 13, 0.66); backdrop-filter: blur(14px);
      border: 1px solid rgba(237,235,229,0.12);
      font-size: 11px; font-weight: 500; color: var(--text-2);
      cursor: pointer; transition: 0.14s ease; white-space: nowrap;
      display: inline-flex; align-items: center; gap: 5px;
    }
    .df-chip.active { background: rgba(237,235,229,0.16); color: var(--text); border-color: rgba(237,235,229,0.42); font-weight: 600; }
    .df-dot { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }

    /* Best Slope CTA (FAB above bottom island on mobile, pill on desktop) */
    .best-find-btn {
      display: inline-flex; align-items: center; gap: 6px;
      height: 34px; padding: 0 13px; border-radius: 999px;
      background: rgba(21, 31, 22, 0.90); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(141, 203, 143, 0.45);
      box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);
      font-size: 12px; font-weight: 600; color: var(--good);
      cursor: pointer; white-space: nowrap; transition: 0.15s ease;
    }
    .best-find-btn:hover { background: rgba(141, 203, 143, 0.22); }
    .best-fab-wrap {
      display: flex; justify-content: flex-end; pointer-events: none;
    }
    .best-fab-wrap .best-find-btn { pointer-events: auto; }
    .desktop-best-btn { display: none; }

    .map-top-row { display: flex; align-items: center; gap: 6px; flex-wrap: nowrap; }

    /* Layers Popover (positioned LEFT of right-hand controls so buttons stay clickable + explicit close btn) */
    .layers-pop {
      position: absolute; top: 56px; right: 58px; z-index: 25;
      width: min(248px, calc(100vw - 74px)); padding: 12px; border-radius: 16px;
      background: rgba(19, 21, 19, 0.96);
      backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px);
      border: 1px solid rgba(237,235,229,0.18);
      box-shadow: 0 16px 40px rgba(0, 0, 0, 0.65);
      display: none; flex-direction: column; gap: 11px;
    }
    .layers-pop.open { display: flex; }
    .lp-head {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      padding-bottom: 6px; border-bottom: 1px solid var(--line);
    }
    .lp-close {
      width: 26px; height: 26px; border-radius: 999px;
      background: rgba(255,255,255,0.08); border: 1px solid var(--line);
      color: var(--text); font-size: 14px; line-height: 1;
      display: inline-flex; align-items: center; justify-content: center;
      cursor: pointer;
    }
    .lp-close:hover { background: rgba(255,255,255,0.16); }
    .lp-sec { display: flex; flex-direction: column; gap: 6px; }
    .lp-k { font-size: 10.5px; font-weight: 600; color: var(--text-3); text-transform: uppercase; letter-spacing: 0.04em; }
    .lp-row { display: flex; gap: 6px; }
    .lp-toggle {
      flex: 1; height: 30px; padding: 0 10px; border-radius: 9px;
      background: var(--surface-hi); border: 1px solid var(--line);
      color: var(--text-2); font-size: 11.5px; font-weight: 500;
      display: inline-flex; align-items: center; justify-content: center; gap: 6px;
      cursor: pointer; transition: 0.14s ease;
    }
    .lp-toggle.active { background: rgba(237,235,229,0.14); color: var(--text); border-color: rgba(237,235,229,0.34); font-weight: 600; }
    .lp-legend { display: flex; flex-wrap: wrap; gap: 6px 10px; font-size: 11px; color: var(--text-2); }
    .lp-legend span { display: inline-flex; align-items: center; gap: 4px; }
    .ctrl-badge {
      position: absolute; top: 5px; right: 5px;
      width: 6px; height: 6px; border-radius: 50%; background: var(--good);
      display: none;
    }
    .ctrl-badge.on { display: block; }

    /* v10.0 Living Alpine Cross-Section Hero + Kinetic Verdict + Atmosphere Canvas */
    #heroAtmoCanvas {
      position: absolute; inset: 0; z-index: 2; pointer-events: none;
      width: 100%; height: 100%; opacity: 0.9;
    }
    .hero-kword {
      font-family: var(--font-display);
      font-size: clamp(38px, 11vw, 72px);
      font-weight: 800; line-height: 0.94; letter-spacing: -0.04em;
      text-transform: uppercase;
      color: var(--text);
      margin-bottom: 6px;
      animation: kwordSettle 0.55s cubic-bezier(0.22, 1, 0.36, 1) both;
    }
    @keyframes kwordSettle {
      from { opacity: 0; transform: translateY(10px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    @media (prefers-reduced-motion: reduce) {
      .hero-kword, .ridge-cloud-anim { animation: none !important; }
    }
    .ridge-card {
      position: relative; z-index: 4; overflow: hidden;
      width: 100%; max-width: 1200px; margin: 8px auto 4px;
      border-radius: 18px;
      background: rgba(11, 15, 20, 0.56);
      backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(238, 244, 246, 0.14);
      padding: 9px 12px 7px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.34);
    }
    body[data-theme="slope"] .ridge-card {
      background: rgba(255, 255, 255, 0.86);
      border-color: rgba(11, 15, 20, 0.12);
      box-shadow: 0 10px 28px rgba(11, 15, 20, 0.10);
    }
    .ridge-top {
      display: flex; align-items: center; justify-content: space-between; gap: 6px;
      flex-wrap: nowrap; margin-bottom: 5px; font-size: 11.5px; min-height: 18px;
    }
    .ridge-readout {
      flex: 1; min-width: 0;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      font-weight: 600; color: var(--text); line-height: 1.3;
    }
    .ridge-hint { font-size: 10px; color: var(--text-2); white-space: nowrap; flex-shrink: 0; }
    @media (max-width: 520px) { .ridge-hint { display: none; } }
    .ridge-stage {
      position: relative; width: 100%; height: 132px;
      touch-action: none; cursor: ns-resize; user-select: none;
      border-radius: 10px; overflow: hidden;
    }
    @media (min-width: 960px) { .ridge-stage { height: 204px; } }
    #ridgeSvg { width: 100%; height: 100%; display: block; overflow: hidden; }
    .ridge-cloud-anim {
      animation: cloudDrift 16s ease-in-out infinite alternate;
      transform-box: fill-box;
    }
    .ridge-cloud-fill { fill: url(#ridgeCloudGrad); }
    body[data-theme="slope"] .ridge-cloud-fill { fill: url(#ridgeCloudGradSlope); }
    .ridge-wind-pill {
      position: absolute; top: 6px; left: 6px; z-index: 2;
      display: inline-flex; align-items: center; gap: 4px;
      padding: 2px 7px; border-radius: 999px;
      font-size: 10px; font-weight: 600; line-height: 1.25;
      background: rgba(11, 15, 20, 0.72); border: 1px solid rgba(238, 244, 246, 0.16);
      color: var(--text-2); pointer-events: none;
    }
    body[data-theme="slope"] .ridge-wind-pill {
      background: rgba(255, 255, 255, 0.88); border-color: rgba(11, 15, 20, 0.14); color: var(--text);
    }
    @keyframes cloudDrift {
      from { transform: translateX(-8px); opacity: 0.86; }
      to   { transform: translateX(8px); opacity: 0.98; }
    }
    .ridge-overlay {
      position: absolute; inset: 0; pointer-events: none;
    }
    .ridge-lm {
      position: absolute; transform: translate(-50%, -50%);
      background: none; border: none; padding: 4px;
      display: flex; flex-direction: column; align-items: center;
      pointer-events: auto; cursor: pointer; z-index: 2;
    }
    .ridge-lm.non-click { pointer-events: none; cursor: default; }
    .ridge-lm-dot {
      width: 9px; height: 9px; border-radius: 50%;
      border: 1.5px solid var(--bg);
      box-shadow: 0 0 0 1px rgba(255,255,255,0.32), 0 2px 6px rgba(0,0,0,0.45);
      transition: transform 0.14s ease;
      flex-shrink: 0;
    }
    .ridge-lm:hover .ridge-lm-dot { transform: scale(1.35); }
    .ridge-lm-lbl {
      position: absolute; white-space: nowrap;
      font-size: 10px; font-weight: 600; line-height: 1.15;
      color: var(--text);
      background: rgba(11, 15, 20, 0.66);
      padding: 1px 4px; border-radius: 4px;
      pointer-events: none;
    }
    .ridge-lm-lbl.above { bottom: 13px; }
    .ridge-lm-lbl.below { top: 12px; color: var(--text-2); }
    .ridge-lm-lbl.align-l { left: 0px; transform: none; }
    .ridge-lm-lbl.align-r { right: 0px; transform: none; }
    .ridge-lm-lbl.desk-only { display: none; }
    @media (min-width: 760px) {
      .ridge-lm-lbl.desk-only { display: block; }
      .ridge-lm-lbl { font-size: 11px; }
    }
    .ridge-pill {
      position: absolute; right: 6px; transform: translateY(-50%);
      padding: 2px 7px; border-radius: 999px;
      font-size: 10px; font-weight: 600; line-height: 1.25;
      white-space: nowrap; pointer-events: none; z-index: 2;
      background: rgba(11, 15, 20, 0.80);
      border: 1px solid rgba(238, 244, 246, 0.20);
      color: var(--text);
    }
    .ridge-pill.freeze {
      left: 6px; right: auto;
      border-color: rgba(94, 200, 255, 0.48);
      color: var(--freeze);
    }
    .ridge-pill.cloud {
      transform: translateY(-100%);
      margin-top: -4px;
      background: rgba(18, 24, 32, 0.86);
      border-color: rgba(205, 218, 228, 0.48);
      color: #EEF4F6;
    }
    .ridge-pill.tree {
      left: 46%; right: auto; transform: translate(-50%, -50%);
      background: rgba(32, 55, 44, 0.86);
      border-color: rgba(111, 214, 152, 0.30);
      color: var(--text-2);
      font-size: 9.5px;
    }
    body[data-theme="slope"] .ridge-lm-lbl {
      background: rgba(255, 255, 255, 0.82);
      color: var(--text);
    }
    body[data-theme="slope"] .ridge-pill {
      background: rgba(255, 255, 255, 0.92);
      border-color: rgba(11, 15, 20, 0.16);
      color: var(--text);
    }
    body[data-theme="slope"] .ridge-pill.cloud {
      background: rgba(255, 255, 255, 0.94);
      border-color: rgba(93, 106, 117, 0.42);
      color: #1F2A33;
    }
    body[data-theme="slope"] .ridge-pill.freeze { color: var(--freeze); border-color: rgba(0, 119, 194, 0.42); }
    body[data-theme="slope"] .ridge-pill.tree { background: rgba(184, 212, 194, 0.90); color: #193827; }
    .ridge-scrub-badge {
      position: absolute; left: 6px; transform: translateY(-50%);
      padding: 2px 8px; border-radius: 999px;
      background: var(--text); color: var(--bg);
      font-size: 10.5px; font-weight: 700; pointer-events: none;
      opacity: 0; transition: opacity 0.15s ease;
      box-shadow: 0 2px 10px rgba(0,0,0,0.4);
      z-index: 3;
    }
    .ridge-stage.scrubbing .ridge-scrub-badge { opacity: 1; }
    .ridge-lm-btn { cursor: pointer; }
    .ridge-lm-btn:hover circle { r: 6; }

    /* Sun-glare "На схилі" overrides for dark-baked panels */
    body[data-theme="slope"] .hero-bg { background: #E3ECF2; }
    body[data-theme="slope"] .hero-bg img { filter: brightness(1.06) contrast(0.95) saturate(0.85) blur(1.5px); opacity: 0.34; }
    body[data-theme="slope"] .hero-scrim {
      background: linear-gradient(180deg, rgba(242,244,245,0.44) 0%, rgba(242,244,245,0.02) 19%, rgba(242,244,245,0.02) 35%, rgba(242,244,245,0.88) 49%, rgba(242,244,245,0.98) 68%, #F2F4F5 100%);
    }
    @media (min-width: 960px) {
      .hero-scrim {
        background: linear-gradient(180deg, rgba(8,14,22,0.52) 0%, rgba(8,14,22,0.03) 18%, rgba(8,14,22,0.02) 50%, rgba(11,15,20,0.72) 72%, rgba(11,15,20,0.96) 90%, #0B0F14 100%);
      }
      body[data-theme="slope"] .hero-scrim {
        background: linear-gradient(180deg, rgba(242,244,245,0.40) 0%, rgba(242,244,245,0.02) 18%, rgba(242,244,245,0.02) 50%, rgba(242,244,245,0.78) 70%, rgba(242,244,245,0.97) 88%, #F2F4F5 100%);
      }
    }
    body[data-theme="slope"] .hero.photo-mode .hero-scrim {
      background: linear-gradient(180deg, rgba(242,244,245,0.82) 0%, rgba(242,244,245,0.48) 45%, rgba(242,244,245,0.96) 100%);
    }
    body[data-theme="slope"] .hero-grain { opacity: 0.015; }
    body[data-theme="slope"] .dock {
      background: rgba(255, 255, 255, 0.92);
      box-shadow: 0 8px 26px rgba(11, 15, 20, 0.14);
    }
    body[data-theme="slope"] .sheet-island,
    body[data-theme="slope"] .layers-pop,
    body[data-theme="slope"] .toast,
    body[data-theme="slope"] .time-bar,
    body[data-theme="slope"] .sheet,
    body[data-theme="slope"] .sheet.expanded {
      background: rgba(255, 255, 255, 0.95);
      color: var(--text);
      box-shadow: 0 10px 30px rgba(11, 15, 20, 0.15);
    }
    body[data-theme="slope"] .glass-chip,
    body[data-theme="slope"] .role-switch,
    body[data-theme="slope"] .hud-cell,
    body[data-theme="slope"] .dr-card,
    body[data-theme="slope"] .map-ctrl-btn,
    body[data-theme="slope"] .wind-pill,
    body[data-theme="slope"] .df-chip,
    body[data-theme="slope"] .best-find-btn {
      background: rgba(255, 255, 255, 0.88);
      border-color: rgba(11, 15, 20, 0.14);
      color: var(--text);
    }
    body[data-theme="slope"] .best-find-btn { color: var(--good); border-color: rgba(26, 127, 68, 0.35); }
    body[data-theme="slope"] .role-btn.active,
    body[data-theme="slope"] .mm-btn.active,
    body[data-theme="slope"] .tm-btn.active,
    body[data-theme="slope"] .pie-tab.active,
    body[data-theme="slope"] .sector-btn.active,
    body[data-theme="slope"] .seg-b.active,
    body[data-theme="slope"] .rm-b.active {
      background: #0B0F14; color: #F2F4F5;
    }
    body[data-theme="slope"] .slope-marker {
      background: rgba(255, 255, 255, 0.92); color: #0B0F14;
      border-color: rgba(11, 15, 20, 0.18); text-shadow: none;
    }
    body[data-theme="slope"] .slope-marker.active {
      background: #0B0F14; color: #F2F4F5; border-color: #0B0F14;
    }
    body[data-theme="slope"] .map-offline-pill,
    body[data-theme="slope"] .map-legend-pill {
      background: rgba(255, 255, 255, 0.92); color: var(--text-2);
    }
    body[data-theme="slope"] .trip-col.wknd { background: rgba(11, 15, 20, 0.04); }
    body[data-theme="slope"] .trip-col.selected {
      background: var(--surface-hi);
      box-shadow: inset 0 0 0 1.5px rgba(11, 15, 20, 0.45);
    }
    body[data-theme="slope"] .trip-bar-track { background: rgba(11, 15, 20, 0.08); }
    body[data-theme="slope"] .trip-wd,
    body[data-theme="slope"] .trip-dt,
    body[data-theme="slope"] .day-expand-p,
    body[data-theme="slope"] .day-facts,
    body[data-theme="slope"] .gear-why,
    body[data-theme="slope"] .pie-meta { color: var(--text-2); }
    body[data-theme="slope"] .gear-k,
    body[data-theme="slope"] .trip-banner-sub,
    body[data-theme="slope"] .news-meta { color: var(--text-3); }
    body[data-theme="slope"] .sheet-handle { background: rgba(11, 15, 20, 0.24); }
    body[data-theme="slope"] .sheet-cam-cap,
    body[data-theme="slope"] .cam-age { background: rgba(11, 15, 20, 0.78); color: #EEF4F6; }
    body[data-theme="slope"] .cam-name { color: #EEF4F6; }
    body[data-theme="slope"] .cam-elev { color: #C2D0DA; }
    body[data-theme="slope"] .trail-row:hover { background: #DCE4EA; }
    body[data-theme="slope"] .offline-bar,
    body[data-theme="slope"] .hero-night-pill {
      background: rgba(255, 255, 255, 0.88);
      border-color: rgba(11, 15, 20, 0.14);
      color: var(--text);
    }
    body[data-theme="slope"] .hero-night-pill.is-daylight {
      background: rgba(255, 245, 224, 0.94);
      border-color: rgba(184, 107, 0, 0.35);
      color: #8A4F00;
    }
    body[data-theme="slope"] .hero-live-toggle {
      background: rgba(11, 15, 20, 0.08);
      border-color: rgba(11, 15, 20, 0.18);
      color: var(--text);
    }
    body[data-theme="slope"] .df-chip[data-df="advanced"] .df-dot {
      background: #1A222D !important;
    }

    /* Apple Maps 3-stop Sheet: collapsed state (82% map visible!) + 3D Trail Flythrough button */
    .sheet.collapsed .sheet-body { display: none; }
    .sheet.collapsed { padding-bottom: 8px; }
    .sheet-handle-wrap { touch-action: none; }
    .fly-trail-btn {
      margin-top: 8px; display: inline-flex; align-items: center; gap: 6px;
      padding: 6px 13px; border-radius: 999px; cursor: pointer;
      background: rgba(94, 200, 255, 0.14); border: 1px solid rgba(94, 200, 255, 0.36);
      color: var(--text); font-size: 12px; font-weight: 600;
      transition: 0.15s ease;
    }
    .fly-trail-btn.flying {
      background: rgba(255, 106, 77, 0.18); border-color: rgba(255, 106, 77, 0.45);
    }
    .fly-trail-btn:hover { filter: brightness(1.1); }
    .theme-btn {
      width: 32px; height: 32px; padding: 0; justify-content: center;
    }

    /* Mobile Single Bottom Island: FAB above + unified Sheet Island (cleared cleanly above .dock) */
    .map-dock-stack {
      position: absolute; left: 12px; right: 12px; bottom: calc(var(--dock-h) + var(--dock-gap) + 18px);
      z-index: 15; display: flex; flex-direction: column; gap: 8px;
      pointer-events: none;
    }
    .map-dock-stack > * { pointer-events: auto; }
    .sheet-island {
      background: rgba(19, 21, 19, 0.92);
      backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px);
      border: 1px solid var(--line);
      border-radius: 20px;
      box-shadow: 0 12px 36px rgba(0, 0, 0, 0.55);
      overflow: hidden;
    }

    .time-bar {
      position: relative;
      display: flex; align-items: center; gap: 6px;
      padding: 6px 10px 7px;
      border-bottom: 1px solid rgba(237,235,229,0.08);
      max-width: 100%;
    }
    .tm-progress {
      position: absolute; left: 0; bottom: 0; height: 2px; width: 0%;
      background: var(--text); opacity: 0; transition: width 0.35s ease, opacity 0.2s ease;
    }
    .tm-progress.on { opacity: 0.7; }
    .tm-play {
      width: 26px; height: 26px; border-radius: 50%; flex-shrink: 0;
      border: 1px solid rgba(237,235,229,0.2); background: var(--surface-hi);
      color: var(--text); display: grid; place-items: center; cursor: pointer;
    }
    .tm-play.playing { background: rgba(237,235,229,0.18); color: var(--text); border-color: rgba(237,235,229,0.45); }
    .tm-slots {
      display: flex; gap: 3px; overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch;
      flex: 1; min-width: 0; padding-right: 18px;
      -webkit-mask-image: linear-gradient(90deg, #000 86%, transparent 100%);
      mask-image: linear-gradient(90deg, #000 86%, transparent 100%);
    }
    .tm-slots::-webkit-scrollbar { display: none; }
    .tm-btn {
      flex-shrink: 0; height: 26px; padding: 0 9px; border-radius: 999px;
      border: none; background: transparent; color: var(--text-2);
      font-size: 11px; font-weight: 500; cursor: pointer; white-space: nowrap;
      transition: 0.14s ease;
    }
    .tm-btn.active { background: var(--text); color: #0D0E0D; font-weight: 600; }

    /* Honest best-slope inline banner inside sheet */
    .best-inline-banner {
      display: flex; align-items: center; gap: 7px;
      padding: 7px 10px; border-radius: 10px; margin-bottom: 8px;
      background: rgba(237,235,229,0.06); border: 1px solid rgba(237,235,229,0.12);
      font-size: 11.5px; line-height: 1.35; color: var(--text-2);
    }
    .best-inline-banner.good {
      background: rgba(141, 203, 143, 0.12); border-color: rgba(141, 203, 143, 0.30); color: var(--good);
    }

    /* MapLibre attribution subtle dark styling */
    .maplibregl-ctrl-attrib {
      background: rgba(13,14,13,0.68) !important;
      color: var(--text-3) !important;
      font-size: 10px !important;
      border-radius: 6px 0 0 0 !important;
    }
    .maplibregl-ctrl-attrib a { color: var(--text-2) !important; }
    .maplibregl-cooperative-gesture-screen {
      background: rgba(13,14,13,0.62) !important;
      font-family: var(--font-body) !important;
    }

    /* Top-left Map Controls: Layer Mode (Snow/Ice/Fog) + Zone Chips */
    .map-hud-tl {
      position: absolute; top: 14px; left: 14px; z-index: 12;
      display: flex; flex-direction: column; gap: 7px;
      max-width: calc(100% - 74px);
    }
    .map-mode-bar {
      display: inline-flex; gap: 2px; padding: 3px; border-radius: 999px; width: fit-content;
      background: var(--glass-strong); backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
      border: 1px solid var(--line);
    }
    .mm-btn {
      border: none; background: transparent; color: var(--text-2);
      font-size: 11.5px; font-weight: 500; padding: 5px 11px; border-radius: 999px;
      cursor: pointer; transition: 0.15s ease; white-space: nowrap;
    }
    .mm-btn.active { background: var(--text); color: #0D0E0D; font-weight: 600; }

    .map-legend-pill {
      position: absolute; right: 14px; bottom: 26px; z-index: 12;
      display: none; align-items: center; gap: 10px;
      padding: 6px 11px; border-radius: 999px;
      background: var(--glass-strong); backdrop-filter: blur(18px);
      border: 1px solid var(--line);
      font-size: 11px; color: var(--text-2);
    }
    .map-legend-pill span { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }

    /* Trail list inside Zone Sheet & Trail Back button */
    .trails-head {
      display: flex; align-items: center; justify-content: space-between;
      font-size: 12px; color: var(--text-2); font-weight: 600; padding-top: 2px;
    }
    .trails-list {
      display: flex; flex-direction: column; gap: 5px;
      max-height: 210px; overflow-y: auto; padding-right: 2px;
    }
    .trail-row {
      width: 100%; text-align: left;
      background: var(--surface-hi); border: 1px solid var(--line);
      border-radius: 11px; padding: 8px 10px;
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      cursor: pointer; transition: border-color 0.14s ease, background 0.14s ease;
    }
    .trail-row:hover { border-color: rgba(237,235,229,0.28); background: #232723; }
    .trail-row-l { display: flex; align-items: center; gap: 8px; min-width: 0; }
    .trail-row-name { font-size: 13px; font-weight: 600; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .trail-row-sub { font-size: 11px; color: var(--text-3); }
    .trail-row-r { font-size: 11px; font-weight: 600; color: var(--text-2); white-space: nowrap; text-align: right; }
    .back-zone-btn {
      display: inline-flex; align-items: center; gap: 5px; width: fit-content;
      background: none; border: none; padding: 0 0 6px;
      font-size: 12px; font-weight: 500; color: var(--text-2); cursor: pointer;
    }
    .back-zone-btn:hover { color: var(--text); }
    .map-zone-chips {
      display: flex; gap: 6px; overflow-x: auto; padding-right: 28px;
      scrollbar-width: none; -webkit-overflow-scrolling: touch;
      -webkit-mask-image: linear-gradient(90deg, #000 84%, transparent 100%);
      mask-image: linear-gradient(90deg, #000 84%, transparent 100%);
    }
    .map-zone-chips::-webkit-scrollbar { display: none; }
    .mz-chip {
      flex-shrink: 0;
      height: 32px; padding: 0 12px; border-radius: 999px;
      background: var(--glass-strong); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(237,235,229,0.14);
      font-size: 12px; font-weight: 500; color: var(--text-2);
      display: inline-flex; align-items: center; gap: 6px;
      cursor: pointer; transition: 0.15s ease;
    }
    .mz-chip.active { background: var(--text); color: #0D0E0D; font-weight: 600; border-color: var(--text); }

    /* Top-right Vertical Stack of 3 Quiet Glass Map Controls (3D, Layers, Compass) */
    .map-hud-tr {
      position: absolute; top: 14px; right: 14px; z-index: 16;
      display: flex; flex-direction: column; gap: 7px;
    }
    .map-ctrl-btn {
      position: relative;
      width: 38px; height: 38px; border-radius: 12px;
      background: var(--glass-strong); backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
      border: 1px solid var(--line);
      color: var(--text-2);
      display: grid; place-items: center;
      font-size: 11px; font-weight: 700; letter-spacing: -0.02em;
      cursor: pointer; transition: 0.15s ease;
    }
    .map-ctrl-btn:hover { background: var(--surface-hi); color: var(--text); border-color: rgba(237,235,229,0.28); }
    .map-ctrl-btn.active {
      background: rgba(237, 235, 229, 0.14);
      color: var(--text);
      border-color: rgba(237, 235, 229, 0.32);
    }

    /* Clean Zone Map Labels (lightweight text+dot for inactive, crisp light pill ONLY for active) */
    .slope-marker {
      display: inline-flex; align-items: center; gap: 5px;
      padding: 3px 9px; border-radius: 999px;
      background: rgba(13, 14, 13, 0.78);
      border: 1px solid rgba(237, 235, 229, 0.22);
      color: var(--text); font-family: var(--font-display);
      font-size: 12px; font-weight: 600; white-space: nowrap;
      text-shadow: 0 1px 4px rgba(0,0,0,0.95), 0 0 8px rgba(0,0,0,0.85);
      cursor: pointer;
      transition: opacity 0.16s ease, transform 0.16s ease, background 0.16s ease;
    }
    .slope-marker:hover { background: rgba(13, 14, 13, 0.78); border-color: rgba(237,235,229,0.28); }
    .slope-marker.active {
      padding: 4px 10px;
      background: #EDEBE5; color: #0D0E0D;
      border-color: rgba(255,255,255,0.65);
      text-shadow: none; font-weight: 700;
      box-shadow: 0 4px 14px rgba(0,0,0,0.55);
      z-index: 4;
    }
    .slope-marker.collided,
    .slope-marker.zoom-hidden { opacity: 0 !important; visibility: hidden !important; pointer-events: none !important; }
    .slope-marker.split-pin { padding: 3px 8px; gap: 6px; }
    .sm-half { display: inline-flex; align-items: center; gap: 4px; }
    .sm-sep { width: 1px; height: 11px; background: rgba(237,235,229,0.24); }
    .slope-marker.active .sm-sep { background: rgba(13,14,13,0.24); }
    .sm-tree { font-size: 10px; line-height: 1; opacity: 0.88; }

    /* Lift Sector Switch (Траси | Ліс 🌲) inside Map Inspector */
    .sector-bar {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      flex-wrap: wrap; margin: 7px 0 4px;
    }
    .sector-seg {
      display: inline-flex; padding: 2px; border-radius: 999px;
      background: rgba(255,255,255,0.06); border: 1px solid var(--line);
    }
    .sector-btn {
      border: none; background: transparent; color: var(--text-2);
      font-size: 11.5px; font-weight: 600; padding: 4px 10px; border-radius: 999px;
      cursor: pointer; display: inline-flex; align-items: center; gap: 5px;
      transition: 0.15s ease; white-space: nowrap;
    }
    .sector-btn.active { background: var(--text); color: #0D0E0D; }
    .sector-diff-note { font-size: 11px; font-weight: 600; color: var(--good); white-space: nowrap; }
    .sector-compare-grid {
      display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 8px 0 4px;
    }
    .sector-cmp-card {
      padding: 8px 10px; border-radius: 12px; cursor: pointer; text-align: left;
      background: rgba(255,255,255,0.03); border: 1px solid var(--line);
      transition: border-color 0.15s ease, background 0.15s ease;
    }
    .sector-cmp-card.active {
      background: rgba(237,235,229,0.08); border-color: rgba(237,235,229,0.34);
    }
    .sector-cmp-top { display: flex; align-items: center; justify-content: space-between; gap: 4px; font-size: 11.5px; font-weight: 600; color: var(--text); }
    .sector-cmp-sub { font-size: 11px; color: var(--text-2); margin-top: 2px; line-height: 1.25; }
    .pie-jump-btn {
      margin-top: 6px; display: inline-flex; align-items: center; gap: 5px;
      font-size: 11.5px; font-weight: 600; color: var(--text-2);
      background: transparent; border: 1px solid var(--line);
      border-radius: 999px; padding: 4px 10px; cursor: pointer;
    }
    .pie-jump-btn:hover { color: var(--text); border-color: rgba(237,235,229,0.28); }
    .term-hint-btn {
      display: inline-flex; align-items: center; gap: 4px; cursor: pointer;
      border-bottom: 1px dotted rgba(237,235,229,0.35);
    }

    /* Bottom Sheet (embedded inside .sheet-island on mobile, floating left sidebar on desktop) */
    .sheet {
      position: relative; width: 100%;
      padding: 6px 14px 12px;
      max-height: 46svh;
      overflow-y: auto;
      transition: all 0.25s cubic-bezier(0.22, 1, 0.36, 1);
    }
    .sheet.expanded { max-height: 58svh; }
    .sheet-extra { display: none; margin-top: 10px; flex-direction: column; gap: 10px; }
    .sheet.expanded .sheet-extra { display: flex; }
    .sheet-more-btn {
      margin-top: 6px; display: inline-flex; align-items: center; gap: 5px;
      font-size: 12px; font-weight: 600; color: var(--text);
      background: rgba(237,235,229,0.08); border: 1px solid rgba(237,235,229,0.12);
      border-radius: 999px; padding: 5px 11px; cursor: pointer; width: fit-content;
    }
    .sheet.expanded .sheet-more-btn { display: none; }
    .sheet-handle-wrap {
      display: flex; justify-content: center; padding: 5px 0 3px; cursor: pointer;
    }
    .sheet-handle { width: 34px; height: 3.5px; border-radius: 99px; background: rgba(237,235,229,0.28); }
    .sheet-head {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      cursor: pointer;
    }
    .sheet-title-wrap { min-width: 0; flex: 1; }
    .sheet-title {
      font-family: var(--font-display); font-size: 18px; font-weight: 700;
      letter-spacing: -0.02em; line-height: 1.2;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .sheet.expanded .sheet-title,
    .sheet.is-trail .sheet-title { white-space: normal; }
    .sheet-meta { font-size: 11.5px; color: var(--text-2); margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sheet.expanded .sheet-meta,
    .sheet.is-trail .sheet-meta { white-space: normal; }
    .sheet.is-trail .sheet-head { flex-direction: column; align-items: flex-start; gap: 5px; }
    .sheet-status {
      display: inline-flex; align-items: center; gap: 5px;
      font-size: 12px; font-weight: 600; white-space: nowrap; flex-shrink: 0;
    }
    .sheet-body { margin-top: 8px; padding-bottom: 18px; display: flex; flex-direction: column; gap: 9px; }
    .sheet-plain {
      font-size: 13px; color: var(--text-2); line-height: 1.42;
      display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
    }
    .sheet.expanded .sheet-plain { -webkit-line-clamp: unset; display: block; }
    .sheet-metrics {
      display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px;
    }
    .sm-item {
      background: var(--surface-hi); border: 1px solid var(--line);
      border-radius: 12px; padding: 9px 11px;
      display: flex; flex-direction: column; gap: 2px;
    }
    .sm-k { font-size: 11px; color: var(--text-3); }
    .sm-v { font-size: 14px; font-weight: 600; color: var(--text); }
    .sheet-cam {
      position: relative; border-radius: 12px; overflow: hidden;
      aspect-ratio: 16 / 9; background: #0B0C0B; cursor: pointer;
      border: 1px solid var(--line);
    }
    .sheet-cam img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .sheet-cam-cap {
      position: absolute; left: 8px; right: 8px; bottom: 8px;
      display: flex; justify-content: space-between; align-items: center;
      padding: 4px 9px; border-radius: 8px;
      background: rgba(13,14,13,0.80); backdrop-filter: blur(10px);
      font-size: 11px; color: var(--text);
    }

    /* ============================================================
       CONTENT WRAPPER FOR SCREENS 3 & 4
       ============================================================ */
    .container {
      width: 100%; max-width: 1200px; margin: 0 auto;
      padding: 36px 16px 24px;
      display: flex; flex-direction: column; gap: 44px;
    }
    .sec-head {
      display: flex; align-items: flex-end; justify-content: space-between;
      gap: 12px; flex-wrap: wrap; margin-bottom: 16px;
    }
    .sec-h {
      font-family: var(--font-display); font-weight: 700; font-size: 24px;
      letter-spacing: -0.025em; line-height: 1.15;
    }
    .sec-sub { font-size: 13px; color: var(--text-2); margin-top: 3px; }

    .seg {
      display: inline-flex; gap: 2px; padding: 3px; border-radius: 999px;
      background: var(--surface); border: 1px solid var(--line);
    }
    .seg-b {
      border: none; background: transparent; color: var(--text-2);
      font-size: 12px; font-weight: 500; padding: 5px 12px; border-radius: 999px;
      cursor: pointer; transition: 0.15s ease;
    }
    .seg-b.active { background: var(--text); color: #0D0E0D; font-weight: 600; }

    /* ============================================================
       SCREEN 3 — FORECAST BENTO (v6.0: Decision -> Details)
       ============================================================ */
    .panel {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 16px;
      min-width: 0;
      max-width: 100%;
    }
    .forecast-bento {
      display: grid;
      grid-template-columns: minmax(0, 1fr);
      gap: 18px;
      align-items: start;
      min-width: 0;
    }
    .forecast-bento > * { min-width: 0; max-width: 100%; }
    .fb-trip { order: 1; }
    .fb-gear { order: 2; display: flex; flex-direction: column; }
    .fb-hourly { order: 3; display: flex; flex-direction: column; }
    .fb-pie { order: 4; display: flex; flex-direction: column; }
    .fb-chart { order: 5; }

    .sec-head-compact {
      display: flex; align-items: flex-end; justify-content: space-between;
      gap: 8px 10px; flex-wrap: wrap; margin-bottom: 12px;
    }
    .sec-h-sm {
      font-family: var(--font-display); font-weight: 700; font-size: 20px;
      letter-spacing: -0.02em; line-height: 1.15;
    }

    /* 10-Day Trip Window Strip (no scroll even on 390px!) */
    .trip-banner {
      display: flex; align-items: baseline; justify-content: space-between; gap: 6px 10px; flex-wrap: wrap;
      margin-bottom: 11px; font-size: 13px; color: var(--text-2);
    }
    .trip-banner-main { display: inline-flex; align-items: center; gap: 7px; font-weight: 600; color: var(--text); }
    .trip-banner-sub { font-size: 12px; color: #9CA09A; }
    .trip-strip-wrap { position: relative; padding-top: 2px; min-width: 0; }
    .trip-strip {
      display: grid;
      grid-template-columns: repeat(10, minmax(0, 1fr));
      gap: 2px;
      position: relative;
      width: 100%;
    }
    .trip-col {
      position: relative; min-width: 0;
      display: flex; flex-direction: column; align-items: center; gap: 5px;
      padding: 7px 1px 6px; border-radius: 9px;
      border: none; background: transparent;
      cursor: pointer; transition: background 0.14s ease, box-shadow 0.14s ease;
      color: var(--text);
    }
    .trip-col.wknd { background: rgba(29, 32, 29, 0.85); }
    .trip-col.uncertain { opacity: 0.68; }
    body[data-theme="slope"] .trip-col.uncertain { opacity: 0.78; }
    .trip-col.uncertain .trip-bar-fill { filter: saturate(0.75); }
    .trip-col.uncertain.selected { opacity: 0.96; }
    .trip-col:hover { background: var(--surface-hi); }
    .trip-col.selected {
      background: #232723;
      box-shadow: inset 0 0 0 1.5px rgba(237, 235, 229, 0.55);
    }
    .trip-col.in-win {
      box-shadow: inset 0 1.5px 0 #EDEBE5, inset 0 -1.5px 0 #EDEBE5;
      border-radius: 0;
    }
    .trip-col.win-start { box-shadow: inset 1.5px 1.5px 0 #EDEBE5, inset 0 -1.5px 0 #EDEBE5; border-top-left-radius: 10px; border-bottom-left-radius: 10px; }
    .trip-col.win-end { box-shadow: inset -1.5px 1.5px 0 #EDEBE5, inset 0 -1.5px 0 #EDEBE5; border-top-right-radius: 10px; border-bottom-right-radius: 10px; }
    .trip-wd { font-size: 10.5px; font-weight: 600; color: #B4B8B1; line-height: 1; }
    .trip-dt { font-size: 10.5px; color: #9CA09A; line-height: 1; }
    .trip-bar-track {
      width: 9px; height: 40px; border-radius: 99px;
      background: rgba(237,235,229,0.07);
      display: flex; align-items: flex-end; overflow: hidden;
    }
    .trip-bar-fill { width: 100%; border-radius: 99px; transition: height 0.25s ease; }
    .trip-sc { font-family: var(--font-display); font-size: 12px; font-weight: 700; line-height: 1; }
    .trip-snow { font-size: 10px; color: var(--snow); line-height: 1; min-height: 11px; }
    .trip-uncertain-note {
      display: flex; justify-content: flex-end; align-items: center; gap: 6px;
      margin-top: 7px; font-size: 11.5px; color: #9CA09A;
    }

    /* Selected Day Detail Strip below 10-day bar */
    .day-expand {
      margin-top: 10px;
      background: var(--surface-hi); border: 1px solid var(--line);
      border-radius: 14px; padding: 12px 13px;
      display: flex; flex-direction: column; gap: 7px;
    }
    .day-expand-top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
    .day-expand-h { font-family: var(--font-display); font-size: 15px; font-weight: 700; color: var(--text); }
    .day-expand-sun { font-size: 12px; color: #9CA09A; display: inline-flex; align-items: center; gap: 5px; }
    .day-expand-p { font-size: 12.5px; color: #C2C5BE; line-height: 1.42; }
    .day-facts { display: flex; flex-wrap: wrap; gap: 5px 12px; font-size: 12px; color: #B4B8B1; }
    .day-facts strong { color: var(--text); font-weight: 600; }

    /* Gear Checklist 2x2 Grid */
    .gear-grid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px;
      width: 100%;
    }
    .gear-card {
      position: relative; overflow: hidden; min-width: 0;
      background: var(--surface-hi); border: 1px solid var(--line);
      border-radius: 12px; padding: 11px 11px 11px 14px;
      display: flex; flex-direction: column; gap: 5px;
    }
    .gear-card::before {
      content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px; border-radius: 0 3px 3px 0;
      background: var(--good);
    }
    .gear-card.lvl-neutral::before { background: rgba(237, 235, 229, 0.24); }
    .gear-card.lvl-warn::before { background: var(--warn); }
    .gear-card.lvl-bad::before { background: var(--bad); }
    .gear-k {
      display: flex; align-items: center; gap: 5px;
      font-size: 10.5px; font-weight: 600; letter-spacing: 0.03em; text-transform: uppercase;
      color: #9CA09A;
    }
    .gear-v {
      font-family: var(--font-display); font-size: 15px; font-weight: 700; line-height: 1.2; color: var(--text);
      display: flex; align-items: center; gap: 6px;
      transition: opacity 0.15s ease;
    }
    .gear-v.fade { opacity: 0.3; }
    .gear-why { font-size: 12px; color: #B0B4AD; line-height: 1.35; }
    .lens-dot {
      width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0;
      border: 1px solid rgba(255,255,255,0.35);
      box-shadow: 0 0 8px rgba(255,255,255,0.18);
    }
    .wax-bar {
      position: relative; height: 4px; border-radius: 99px; margin: 2px 0;
      background: linear-gradient(90deg, #74A8D8 0%, #BDB7A9 55%, #E3B15A 100%);
      opacity: 0.85;
    }
    .wax-pin {
      position: absolute; top: 50%; transform: translate(-50%, -50%);
      width: 8px; height: 8px; border-radius: 50%;
      background: #EDEBE5; border: 1.5px solid #0D0E0D;
    }
    .role-mini {
      display: inline-flex; gap: 2px; padding: 2px; border-radius: 999px;
      background: var(--surface-hi); border: 1px solid var(--line);
    }
    .rm-b {
      border: none; background: transparent; color: #B4B8B1;
      font-size: 11.5px; font-weight: 500; padding: 4px 9px; border-radius: 999px; cursor: pointer;
    }
    .rm-b.active { background: var(--text); color: #0D0E0D; font-weight: 600; }

    /* Snowpack Stratigraphy ("Пиріг снігу" — solid seamless geological cross-section) */
    .pie-head {
      display: flex; justify-content: space-between; align-items: flex-start; gap: 10px;
      margin-bottom: 12px;
    }
    .pie-total { text-align: right; flex-shrink: 0; }
    .pie-total-v { font-family: var(--font-display); font-size: 24px; font-weight: 700; line-height: 1; color: var(--text); }
    .pie-total-s { font-size: 11.5px; color: #9CA09A; margin-top: 2px; }
    .pie-body { display: flex; flex-direction: column; gap: 0; }
    /* Realistic SVG Snow Pie Cross-Section (v9.0: 3 terrain profiles + geological textures) */
    .pie-tabs-row {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      flex-wrap: wrap; margin: 10px 0 4px;
    }
    .pie-seg {
      display: inline-flex; padding: 3px; border-radius: 999px;
      background: rgba(255,255,255,0.05); border: 1px solid var(--line);
    }
    .pie-tab {
      border: none; background: transparent; color: var(--text-2);
      font-size: 12px; font-weight: 600; padding: 5px 12px; border-radius: 999px;
      cursor: pointer; transition: 0.16s ease; white-space: nowrap;
    }
    .pie-tab.active { background: var(--text); color: #0D0E0D; }
    .pie-examples { font-size: 11.5px; color: var(--text-2); margin-bottom: 8px; }
    .pie-stage {
      position: relative; width: 100%; aspect-ratio: 340 / 268;
      min-height: 248px; margin: 2px 0 8px;
    }
    .pie-svg { width: 100%; height: 100%; display: block; overflow: visible; }
    .pie-svg path, .pie-svg rect { transition: all 0.26s ease; }
    @media (prefers-reduced-motion: reduce) { .pie-svg path, .pie-svg rect { transition: none; } }
    .pie-labels-overlay {
      position: absolute; top: 0; right: 0; bottom: 0; left: 57%;
      pointer-events: auto;
    }
    .pie-lbl-item {
      position: absolute; left: 0; right: 0; transform: translateY(-50%);
      cursor: pointer; padding: 1px 0;
    }
    .pie-name {
      font-family: var(--font-display); font-size: 11.5px; font-weight: 600; color: var(--text);
      display: flex; align-items: center; gap: 4px; flex-wrap: wrap; line-height: 1.15;
    }
    .pie-risk-tag {
      font-family: var(--font-body); font-size: 9px; font-weight: 600;
      padding: 0.5px 5px; border-radius: 999px;
      background: rgba(227, 177, 90, 0.16); color: #E8C074;
      border: 1px solid rgba(227, 177, 90, 0.38);
    }
    .pie-meta { font-size: 10px; color: #9DA29A; line-height: 1.22; margin-top: 1px; }
    .pie-summary {
      margin-top: auto; padding-top: 10px; border-top: 1px solid var(--line);
      font-size: 12.5px; font-weight: 600; color: var(--text); line-height: 1.42; white-space: normal;
    }
    .pie-honest-note {
      margin-top: 6px; font-size: 11px; color: var(--text-3); line-height: 1.3;
    }

    /* Timelapse 1-frame badge, preload spinner & night overlay */
    .tl-wait-badge {
      display: inline-flex; align-items: center; gap: 5px;
      padding: 4px 9px; border-radius: 999px; flex-shrink: 0;
      background: rgba(255,255,255,0.06); border: 1px solid var(--line);
      color: var(--text-2); font-size: 11px; font-weight: 600;
      white-space: nowrap; user-select: none;
    }
    .tl-spin {
      width: 14px; height: 14px; border-radius: 50%;
      border: 2px solid rgba(237,235,229,0.25); border-top-color: var(--text);
      animation: tlSpin 0.7s linear infinite; display: inline-block;
    }
    @keyframes tlSpin { to { transform: rotate(360deg); } }
    .tl-night-badge {
      position: absolute; top: 10px; left: 10px; z-index: 5;
      padding: 3px 9px; border-radius: 999px;
      background: rgba(13,14,13,0.78); border: 1px solid rgba(237,235,229,0.16);
      color: var(--text-2); font-size: 11px; font-weight: 500;
      display: none; pointer-events: none;
    }
    .tl-night-badge.show { display: inline-flex; align-items: center; gap: 5px; }

    /* Hourly Strip */
    .hourly-row {
      display: flex; gap: 8px; overflow-x: auto; padding-bottom: 6px;
      scroll-snap-type: x mandatory; -webkit-overflow-scrolling: touch;
      scrollbar-width: thin; scrollbar-color: var(--line) transparent;
      min-width: 0; width: 100%;
    }
    .h-cell {
      scroll-snap-align: start; min-width: 78px; flex-shrink: 0;
      padding: 10px 7px; border-radius: 14px;
      background: transparent; border: 1px solid transparent;
      display: flex; flex-direction: column; align-items: center; gap: 5px;
    }
    .h-cell.now { background: var(--surface-hi); border-color: var(--line); }
    .h-icon { color: var(--text-2); display: inline-flex; align-items: center; justify-content: center; }
    .h-icon svg { width: 20px; height: 20px; display: block; }
    .h-time { font-size: 11.5px; color: var(--text-2); font-weight: 500; }
    .h-temp { font-family: var(--font-display); font-size: 17px; font-weight: 600; color: var(--text); }
    .h-sub { font-size: 10.5px; color: var(--text-3); }
    .vis-bar { width: 40px; height: 3px; border-radius: 99px; background: var(--line); overflow: hidden; }
    .vis-fill { height: 100%; border-radius: 99px; background: var(--text-2); }
    .vis-fill.milk { background: var(--fog); }

    /* Collapsed 24-day Chart Drawer */
    .chart-toggle-btn {
      width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 10px;
      background: var(--surface); border: 1px solid var(--line);
      border-radius: 14px; padding: 12px 16px;
      color: var(--text-2); font-size: 13px; font-weight: 600;
      cursor: pointer; transition: border-color 0.15s ease, color 0.15s ease;
    }
    .chart-toggle-btn:hover { border-color: rgba(237,235,229,0.26); color: var(--text); }
    .chart-drawer { display: none; margin-top: 10px; }
    .chart-drawer.open { display: block; }
    .day-expand-h { font-family: var(--font-display); font-size: 18px; font-weight: 700; }
    .day-expand-p { font-size: 14px; color: var(--text-2); }

    /* Chart */
    .chart-box { position: relative; height: 240px; width: 100%; margin-top: 12px; }

    /* ============================================================
       SCREEN 4 — EDITORIAL CAMERAS, 72H TIMELAPSE & DISPATCHES (8 / 4)
       ============================================================ */
    .media-grid {
      display: grid; grid-template-columns: 8fr 4fr; gap: 24px; align-items: start;
    }
    .media-grid > * { min-width: 0; }
    .cams-head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .cams-lead-wrap { margin-bottom: 10px; }
    .cams-subgrid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
    }
    .cam-tile {
      position: relative; border-radius: 16px; overflow: hidden;
      aspect-ratio: 16 / 10; background: var(--surface); cursor: pointer;
    }
    .cam-tile.lead { aspect-ratio: 16 / 9; }
    .cam-tile img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform 0.4s ease, opacity 0.25s ease; }
    .cam-tile.is-dark img { opacity: 0.55; }
    .cam-tile:hover img { transform: scale(1.025); }
    .cam-scrim {
      position: absolute; inset: 0; pointer-events: none;
      background: linear-gradient(180deg, transparent 34%, rgba(13,14,13,0.88) 100%);
    }
    .cam-cap {
      position: absolute; left: 12px; right: 12px; bottom: 10px;
      display: flex; justify-content: space-between; align-items: flex-end; gap: 8px;
    }
    .cam-cap > div { min-width: 0; flex: 1; }
    .cam-name { font-size: 14px; font-weight: 600; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .cam-elev { font-size: 11px; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .cam-age {
      font-size: 11px; font-weight: 500; color: var(--text);
      padding: 3px 8px; border-radius: 999px;
      background: rgba(13,14,13,0.68); backdrop-filter: blur(12px);
      display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; flex-shrink: 0;
    }

    /* Hero Smart Night Mode Badge & Toggle */
    .hero.fog-dim .hero-bg img { filter: brightness(0.68) saturate(0.84); }
    .hero-night-row {
      display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
      margin-top: 8px;
    }
    .hero-night-pill {
      display: inline-flex; align-items: center; gap: 6px;
      padding: 5px 11px; border-radius: 999px;
      background: rgba(21, 23, 21, 0.78);
      backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
      border: 1px solid rgba(237, 235, 229, 0.16);
      font-size: 11.5px; font-weight: 500; color: var(--text);
    }
    .hero-night-pill.is-daylight {
      background: rgba(36, 29, 16, 0.82);
      border-color: rgba(227, 177, 90, 0.45);
      color: #F2CE84;
    }
    .hero-live-toggle {
      padding: 5px 11px; border-radius: 999px;
      background: rgba(237, 235, 229, 0.08);
      border: 1px solid rgba(237, 235, 229, 0.2);
      color: var(--text); font-size: 11.5px; font-weight: 600;
      cursor: pointer; transition: 0.15s ease;
    }
    .hero-live-toggle:hover { background: rgba(237, 235, 229, 0.16); }

    /* Trip Strip Model Boundary (between Day 2 and Day 3) */
    .trip-col.model-boundary {
      border-left: 1px dashed rgba(237, 235, 229, 0.24);
      border-top-left-radius: 0; border-bottom-left-radius: 0;
    }
    .trip-foot-row {
      display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
      margin-top: 6px; font-size: 11px; color: #9CA09A;
    }

    /* Hero Offline / Stale Data Banner (32px, neutral glass, never red/yellow) */
    .offline-bar {
      display: none; align-items: center; justify-content: space-between; gap: 10px;
      min-height: 32px; margin-top: 8px; padding: 4px 12px; border-radius: 10px;
      background: rgba(255, 255, 255, 0.06);
      backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
      border: 1px solid rgba(237, 235, 229, 0.12);
      color: var(--text-2); font-size: 12px; font-weight: 500;
    }
    .offline-bar.show { display: flex; }
    .offline-bar-msg { display: inline-flex; align-items: center; gap: 7px; min-width: 0; }
    .offline-bar-btn {
      background: rgba(237, 235, 229, 0.10); border: 1px solid rgba(237, 235, 229, 0.18);
      border-radius: 999px; padding: 3px 10px; color: var(--text);
      font-size: 11.5px; font-weight: 600; cursor: pointer; flex-shrink: 0;
    }
    .offline-bar-btn:hover { background: rgba(237, 235, 229, 0.18); }

    /* Offline Map Pill (stacked inside .map-hud-tl so never hidden behind mobile bottom sheet) */
    .map-offline-pill {
      display: none; width: fit-content; max-width: 100%;
      padding: 5px 10px; border-radius: 8px;
      background: rgba(13, 14, 13, 0.84); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
      border: 1px solid rgba(237, 235, 229, 0.14);
      color: var(--text-2); font-size: 11px; font-weight: 500;
      line-height: 1.3; pointer-events: none;
    }
    .map-offline-pill.show { display: inline-flex; align-items: center; gap: 6px; }
    .map-offline-fallback {
      position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
      background: #1B1C1A; color: var(--text-2); font-size: 14px; font-weight: 500;
    }

    /* 72h Timelapse Player (embedded inside Lead slot) */
    .tl-box {
      background: var(--surface); border: 1px solid var(--line);
      border-radius: 16px; overflow: hidden; isolation: isolate; outline: none;
    }
    .tl-box:focus-visible { border-color: rgba(237, 235, 229, 0.35); }
    .tl-tabs {
      display: flex; align-items: center; justify-content: space-between; gap: 6px;
      padding: 8px 12px; border-bottom: 1px solid var(--line);
    }
    .tl-tab-list { display: flex; gap: 4px; flex-wrap: wrap; }
    .tl-tab {
      background: transparent; border: none; border-radius: 999px;
      padding: 4px 10px; font-size: 12px; font-weight: 600; color: var(--text-2);
      cursor: pointer; transition: 0.15s ease;
    }
    .tl-tab.active { background: var(--surface-hi); color: var(--text); }
    .tl-count { font-size: 11px; color: #9CA09A; }
    .tl-stage {
      position: relative; aspect-ratio: 16 / 9; background: #0A0B0A; cursor: pointer;
      overflow: hidden; isolation: isolate;
    }
    .tl-stage img {
      width: 100%; height: 100%; object-fit: cover; display: block;
      transform: scale(1.025);
    }
    .tl-stage-cap {
      position: absolute; left: 12px; right: 12px; bottom: 10px;
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
      pointer-events: none;
    }
    .tl-controls {
      padding: 10px 12px 12px;
      display: flex; flex-direction: column; gap: 8px;
      border-top: 1px solid var(--line);
      background: var(--surface);
    }
    .tl-bar-row { display: flex; align-items: center; gap: 10px; }
    .tl-play-btn {
      width: 34px; height: 34px; flex-shrink: 0; border-radius: 999px;
      background: var(--surface-hi); border: 1px solid var(--line);
      color: var(--text); display: inline-flex; align-items: center; justify-content: center;
      cursor: pointer; transition: 0.15s ease;
    }
    .tl-play-btn:hover:not(:disabled) { border-color: rgba(237, 235, 229, 0.32); }
    .tl-play-btn:disabled { opacity: 0.35; cursor: not-allowed; }
    .tl-play-btn.playing { background: #EDEBE5; color: #0D0E0D; border-color: #EDEBE5; }
    .tl-track-wrap { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
    .tl-track {
      position: relative; height: 18px; border-radius: 999px;
      background: #111311; border: 1px solid rgba(237, 235, 229, 0.10);
      overflow: hidden; cursor: pointer;
    }
    .tl-day-band {
      position: absolute; top: 0; bottom: 0;
      background: rgba(237, 235, 229, 0.13); pointer-events: none;
    }
    .tl-empty-span {
      position: absolute; top: 0; bottom: 0; left: 0;
      background: repeating-linear-gradient(90deg, transparent 0 4px, rgba(237,235,229,0.04) 4px 8px);
      border-right: 1px dashed rgba(237, 235, 229, 0.18);
      pointer-events: none;
    }
    .tl-dot {
      position: absolute; top: 50%; transform: translate(-50%, -50%);
      width: 7px; height: 7px; border-radius: 999px;
      background: rgba(237, 235, 229, 0.52); border: none; padding: 0;
      cursor: pointer; transition: transform 0.12s ease, background 0.12s ease;
      z-index: 2;
    }
    .tl-dot:hover { transform: translate(-50%, -50%) scale(1.35); background: #EDEBE5; }
    .tl-dot.active {
      width: 10px; height: 10px; background: #EDEBE5;
      box-shadow: 0 0 0 2px rgba(13, 14, 13, 0.85); z-index: 3;
    }
    .tl-ticks {
      position: relative; height: 13px; font-size: 10px; color: #9CA09A;
    }
    .tl-tick {
      position: absolute; transform: translateX(-50%); white-space: nowrap;
    }
    .tl-tick.dim { opacity: 0.36; }
    .tl-cur-time {
      font-size: 12px; font-weight: 600; color: var(--text); white-space: nowrap; min-width: 58px; text-align: right;
    }
    .tl-accum {
      font-size: 11.5px; color: #A6AAA3; line-height: 1.35;
    }

    /* Editorial News List (hairlines, unified meta row above body + optional right thumbnail) */
    .news-col { display: flex; flex-direction: column; }
    .news-row {
      padding: 14px 0;
      border-top: 1px solid var(--line);
      display: flex; flex-direction: column; gap: 6px;
    }
    .news-main { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
    .news-row.has-media .news-main {
      display: grid; grid-template-columns: minmax(0, 1fr) 64px; gap: 12px; align-items: start;
    }
    .news-body { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
    .news-row:first-child { border-top: none; padding-top: 0; }
    .news-row.mobile-hidden { display: flex; }
    .news-meta { font-size: 12px; color: #9CA09A; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .news-text { font-size: 13.5px; color: var(--text-2); line-height: 1.46; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
    .news-link { font-size: 12px; color: var(--text); opacity: 0.78; margin-top: 2px; width: fit-content; }
    .news-link:hover { opacity: 1; text-decoration: underline; }
    .news-thumb {
      position: relative; width: 64px; height: 64px; border-radius: 6px; overflow: hidden;
      background: var(--surface-hi); cursor: pointer; flex-shrink: 0;
      border: 1px solid rgba(237, 235, 229, 0.08);
    }
    .news-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; opacity: 0.9; transition: opacity 0.15s ease, transform 0.25s ease; }
    .news-thumb:hover img { opacity: 1; transform: scale(1.04); }
    .news-play-circle {
      position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
      width: 24px; height: 24px; border-radius: 999px;
      background: rgba(13, 14, 13, 0.68); backdrop-filter: blur(8px);
      border: 1px solid rgba(237, 235, 229, 0.35);
      display: flex; align-items: center; justify-content: center; color: #EDEBE5;
      pointer-events: none;
    }
    .news-play-circle svg { width: 12px; height: 12px; margin-left: 1px; }
    .news-dur {
      position: absolute; right: 3px; bottom: 3px;
      padding: 1px 4px; border-radius: 4px;
      background: rgba(13, 14, 13, 0.8); color: #EDEBE5;
      font-size: 9.5px; font-weight: 600; line-height: 1.2;
    }
    .news-count {
      position: absolute; right: 3px; top: 3px;
      padding: 1px 4px; border-radius: 4px;
      background: rgba(13, 14, 13, 0.8); color: #EDEBE5;
      font-size: 9.5px; font-weight: 600; line-height: 1.2;
    }
    .news-more-btn {
      display: none; margin-top: 8px; padding: 6px 0; background: none; border: none;
      color: var(--text-2); font-size: 12.5px; font-weight: 600; cursor: pointer; text-align: left;
    }
    .news-more-btn:hover { color: var(--text); }

    details.stale-det {
      margin-top: 14px;
      font-size: 13px; color: var(--text-3);
    }
    details.stale-det summary { cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 6px; }
    details.stale-det summary::-webkit-details-marker { display: none; }
    .stale-list { margin-top: 8px; padding-left: 14px; display: flex; flex-direction: column; gap: 4px; color: var(--text-2); font-size: 12px; }

    /* Mobile Bottom Navigation (4 clean items; iOS 26 Safari floating bar clearance) */
    .dock {
      position: fixed; left: 12px; right: 12px; bottom: calc(var(--dock-gap) + 8px);
      z-index: 90; max-width: 440px; margin: 0 auto;
      background: rgba(21, 23, 21, 0.88);
      backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
      border: 1px solid var(--line);
      border-radius: 999px; padding: 5px;
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
      transform: translateZ(0);
    }
    .dock-a {
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px;
      padding: 6px 4px; border-radius: 999px;
      color: var(--text-2); font-size: 11px; font-weight: 500;
      transition: 0.15s ease;
    }
    .dock-a.active { background: var(--surface-hi); color: var(--text); font-weight: 600; }

    /* Lightbox */
    .lightbox {
      display: none; position: fixed; inset: 0; z-index: 220;
      background: rgba(8, 9, 8, 0.96); backdrop-filter: blur(12px);
      align-items: center; justify-content: center; padding: 16px;
    }
    @supports (height: 100dvh) {
      .map-section.fullscreen, .lightbox { height: 100dvh; }
    }
    .lightbox.open { display: flex; }
    .lb-in { max-width: 980px; width: 100%; display: flex; flex-direction: column; gap: 12px; }
    .lb-in img { width: 100%; max-height: 76vh; object-fit: contain; border-radius: 14px; background: #000; }
    .lb-foot { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }

    .toast {
      position: fixed; bottom: calc(var(--dock-h) + var(--dock-gap) + 20px); left: 50%; transform: translateX(-50%) translateY(12px);
      z-index: 300; opacity: 0; pointer-events: none;
      max-width: calc(100vw - 32px); text-align: center;
      background: rgba(25, 28, 25, 0.94); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(237,235,229,0.2); box-shadow: 0 10px 28px rgba(0,0,0,0.55);
      color: var(--text); padding: 9px 15px; border-radius: 999px;
      font-size: 12.5px; font-weight: 500; transition: 0.2s ease;
    }
    .toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }

    .footer {
      max-width: 1200px; margin: 0 auto;
      padding: 18px 16px 28px;
      border-top: 1px solid var(--line);
      display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap;
      font-size: 12px; color: var(--text-3);
    }

    /* ============================================================
       DESKTOP 960px+ (Claude Spec: 560px Hero Left + 400px Right HUD,
       380px Left Map Panel, 5-col Forecast, 8/4 Media Grid)
       ============================================================ */
    @media (min-width: 960px) {
      body { padding-bottom: 0; }
      .dock { display: none; }
      .role-switch { display: none; }
      .mobile-riders-inline { display: none; }
      .hero { padding: 24px 36px 32px; }
      .hero-bottom {
        display: grid; grid-template-columns: minmax(0, 580px) 410px;
        justify-content: space-between; align-items: end; gap: 32px;
      }
      .hero-verdict { font-size: 28px; line-height: 1.12; }
      .hero-reason { font-size: 15px; }
      .hud-v { font-size: 26px; }
      .desktop-riders {
        display: grid; grid-template-columns: 1fr 1fr; gap: 8px;
        margin-bottom: 8px;
      }
      .dr-card {
        background: var(--glass); backdrop-filter: blur(20px);
        border: 1px solid rgba(237,235,229,0.12);
        border-radius: 14px; padding: 13px 14px;
        display: flex; flex-direction: column; gap: 3px;
      }
      .dr-who { font-size: 12px; color: var(--text-2); }
      .dr-val { font-family: var(--font-display); font-size: 26px; font-weight: 700; color: var(--text); display: flex; align-items: baseline; gap: 8px; }
      .dr-word { font-size: 13px; font-weight: 600; }

      .alt-scale { right: 36px; top: 88px; transform: none; height: 190px; }

      .map-section { height: 86vh; }
      .map-hud-tl { left: 416px; max-width: calc(100% - 490px); }
      .desktop-best-btn { display: inline-flex; height: 32px; padding: 0 12px; box-shadow: none; }
      .best-fab-wrap { display: none; }
      .map-legend-pill { display: inline-flex; bottom: 78px; }
      .map-dock-stack { position: static; pointer-events: auto; }
      .sheet-island { display: contents; }
      .time-bar {
        position: absolute; left: 416px; right: auto; bottom: 26px; z-index: 14;
        width: fit-content; max-width: calc(100% - 440px);
        padding: 5px 8px; border-radius: 999px;
        background: rgba(19, 21, 19, 0.90); backdrop-filter: blur(22px);
        border: 1px solid var(--line); box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
      }
      .tm-slots { -webkit-mask-image: none; mask-image: none; padding-right: 0; }
      .toast { top: auto; bottom: 24px; right: 24px; left: auto; transform: translateY(12px); }
      .toast.show { transform: translateY(0); }
      .sheet, .sheet.expanded, .sheet.collapsed {
        position: absolute; left: 18px; top: 18px; bottom: auto; right: auto; z-index: 15;
        width: 380px; max-height: calc(100% - 36px);
        background: rgba(19, 21, 19, 0.92); backdrop-filter: blur(24px);
        border: 1px solid var(--line); box-shadow: 0 12px 36px rgba(0, 0, 0, 0.55);
        border-radius: 20px; padding: 16px;
      }
      .sheet.collapsed .sheet-body { display: flex; }
      body[data-theme="slope"] .sheet,
      body[data-theme="slope"] .sheet.expanded,
      body[data-theme="slope"] .sheet.collapsed {
        background: rgba(255, 255, 255, 0.95);
        box-shadow: 0 12px 36px rgba(11, 15, 20, 0.16);
      }
      .sheet-cam { aspect-ratio: 16 / 8.2; }
      .sheet-title { font-size: 20px; white-space: normal; }
      .sheet-meta { white-space: normal; }
      .sheet-plain { -webkit-line-clamp: unset; display: block; font-size: 13.5px; }
      .sheet-extra { display: flex !important; }
      .sheet-more-btn { display: none !important; }
      .sheet-handle-wrap { display: none; }
      .container { padding: 52px 36px 32px; gap: 56px; }
      .forecast-bento {
        grid-template-columns: repeat(12, minmax(0, 1fr));
        gap: 20px;
        align-items: stretch;
      }
      .fb-trip { grid-column: span 7; order: 1; display: flex; flex-direction: column; }
      .fb-gear { grid-column: span 5; order: 2; }
      .fb-gear .gear-grid { flex: 1; grid-auto-rows: 1fr; }
      .fb-pie { grid-column: span 5; order: 3; }
      .fb-hourly { grid-column: span 7; order: 4; }
      .fb-hourly .hourly-row { flex: 1; align-items: stretch; }
      .fb-hourly .h-cell {
        flex: 1; min-width: 70px; justify-content: center; gap: 7px; padding: 14px 6px;
        background: rgba(255,255,255,0.015); border-color: rgba(255,255,255,0.045);
      }
      .fb-hourly .h-cell.now { background: var(--surface-hi); border-color: rgba(237,235,229,0.22); }
      .fb-chart { grid-column: span 12; order: 5; }
      .trip-bar-track { width: 12px; height: 48px; }
      .trip-col { padding: 10px 3px 8px; }
    }

    @media (max-width: 959px) {
      .media-grid { grid-template-columns: 1fr; gap: 28px; }
      .cams-subgrid {
        display: flex; overflow-x: auto; gap: 10px; padding-bottom: 6px; padding-right: 18px;
        scroll-snap-type: x mandatory; -webkit-overflow-scrolling: touch;
        scrollbar-width: none;
        -webkit-mask-image: linear-gradient(to right, #000 88%, transparent 100%);
        mask-image: linear-gradient(to right, #000 88%, transparent 100%);
      }
      .cams-subgrid::-webkit-scrollbar { display: none; }
      .cams-subgrid .cam-tile { flex: 0 0 72%; aspect-ratio: 4 / 3; scroll-snap-align: start; }
      .news-row.has-media .news-main { grid-template-columns: minmax(0, 1fr) 56px; gap: 10px; }
      .news-thumb { width: 56px; height: 56px; }
      .news-col:not(.expanded) .news-row.mobile-hidden { display: none; }
      .news-col:not(.expanded) .news-more-btn { display: inline-block; }
      .hourly-row {
        -webkit-mask-image: linear-gradient(to right, #000 86%, transparent 100%);
        mask-image: linear-gradient(to right, #000 86%, transparent 100%);
        padding-right: 20px;
      }
      .days-grid {
        display: flex; overflow-x: auto; scroll-snap-type: x mandatory;
        padding-bottom: 6px; -webkit-overflow-scrolling: touch;
      }
      .day-card { min-width: 158px; scroll-snap-align: start; flex-shrink: 0; }
      .alt-scale { height: 135px; top: 122px; transform: none; right: 14px; }
      .hero.has-night-row .alt-scale { top: 162px; }
      .hero.has-offline-bar .alt-scale { top: 166px; }
      .hero.has-night-row.has-offline-bar .alt-scale { top: 204px; }
      .hero-kword { font-size: clamp(34px, 9.6vw, 42px); margin-bottom: 1px; }
      .hero-reason { font-size: 13.5px; line-height: 1.35; }
      .hud-cell { padding: 9px 11px; }
      .hud-v { font-size: 18px; }
      .hud-s { font-size: 11px; }
      .map-hud-tl { gap: 5px; max-width: calc(100% - 68px); }
      .desktop-diff-row { display: none; }
      .map-hud-tr { gap: 6px; }
      .map-ctrl-btn { width: 36px; height: 36px; border-radius: 11px; font-size: 11px; }
      .mm-btn { padding: 5px 9px; font-size: 11px; }
      .wind-pill { height: 30px; padding: 0 8px; font-size: 10.5px; }
    }
    @media (max-width: 520px) {
      .loc-title { flex-direction: column; gap: 0; align-items: flex-start; line-height: 1.15; }
      .loc-sub { font-size: 11px; }
      .hero-verdict { font-size: 20px; }
    }
  </style>
</head>
<body>
  <div id="app"></div>

  <nav class="dock" aria-label="Навігація">
    <a class="dock-a active" href="#sec-hero" data-sec="sec-hero" onclick="closeSatMap()">
      <svg class="ic" viewBox="0 0 24 24"><path d="m8 3 4 8 5-5 5 15H2L8 3z"/></svg>
      <span>3D Гора</span>
    </a>
    <a class="dock-a" href="#sec-map" data-sec="sec-map" onclick="openSatMap(); return false;">
      <svg class="ic" viewBox="0 0 24 24"><polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21"/><line x1="9" x2="9" y1="3" y2="18"/><line x1="15" x2="15" y1="6" y2="21"/></svg>
      <span>Супутник</span>
    </a>
    <a class="dock-a" href="#sec-forecast" data-sec="sec-forecast" onclick="closeSatMap()">
      <svg class="ic" viewBox="0 0 24 24"><rect width="18" height="18" x="3" y="4" rx="2"/><line x1="16" x2="16" y1="2" y2="6"/><line x1="8" x2="8" y1="2" y2="6"/><line x1="3" x2="21" y1="10" y2="10"/></svg>
      <span>Прогноз</span>
    </a>
    <a class="dock-a" href="#sec-cams" data-sec="sec-cams" onclick="closeSatMap()">
      <svg class="ic" viewBox="0 0 24 24"><path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/></svg>
      <span>Камери</span>
    </a>
  </nav>

  <div class="lightbox" id="lightbox" onclick="closeLightbox()">
    <div class="lb-in" onclick="event.stopPropagation()">
      <img id="lbImg" src="" alt="Кадр Драгобрата" />
      <div class="lb-foot">
        <div style="min-width:0;flex:1;">
          <div id="lbTitle" style="font-weight:600;font-size:15px;"></div>
          <div id="lbSub" style="font-size:12px;color:var(--text-2);margin-top:2px;"></div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <button class="glass-chip" id="lbPrevBtn" onclick="stepLightbox(-1)">Назад</button>
          <button class="glass-chip" id="lbRefreshBtn" onclick="reloadLightboxLive()">Оновити</button>
          <a class="glass-chip" id="lbExtLink" href="#" target="_blank" rel="noopener" style="display:none;">Читати в Telegram ↗</a>
          <button class="glass-chip" id="lbNextBtn" onclick="stepLightbox(1)">Далі</button>
          <button class="glass-chip" onclick="closeLightbox()">Закрити</button>
        </div>
      </div>
    </div>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    window.__REPORT__ = __REPORT_JSON__;
    window.__HISTORY__ = __HISTORY_JSON__;
    window.__GEO__ = __GEO_JSON__;

    const ICONS = {
      share: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" x2="12" y1="2" y2="15"/></svg>',
      snow: '<svg class="ic ic-sm" viewBox="0 0 24 24"><line x1="2" x2="22" y1="12" y2="12"/><line x1="12" x2="12" y1="2" y2="22"/><path d="m20 16-4-4 4-4"/><path d="m4 8 4 4-4 4"/><path d="m16 4-4 4-4-4"/><path d="m8 20 4-4 4 4"/></svg>',
      fog: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/><path d="M16 17H7"/><path d="M17 21H9"/></svg>',
      wind: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2"/><path d="M9.6 4.6A2 2 0 1 1 11 8H2"/><path d="M12.6 19.4A2 2 0 1 0 14 16H2"/></svg>',
      sun: '<svg class="ic ic-sm" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>',
      cloud: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/></svg>',
      rain: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/><path d="M16 14v6"/><path d="M8 14v6"/><path d="M12 16v6"/></svg>',
      chevronDown: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg>',
      chevronUp: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="m18 15-6-6-6 6"/></svg>',
      expand: '<svg class="ic" viewBox="0 0 24 24"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" x2="14" y1="3" y2="10"/><line x1="3" x2="10" y1="21" y2="14"/></svg>',
      compass: '<svg class="ic" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>',
      layers: '<svg class="ic" viewBox="0 0 24 24"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
      cam: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/></svg>',
      refresh: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/></svg>',
      play: '<svg class="ic ic-sm" viewBox="0 0 24 24"><polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none"/></svg>',
      pause: '<svg class="ic ic-sm" viewBox="0 0 24 24"><rect x="6" y="4" width="4" height="16" fill="currentColor" stroke="none"/><rect x="14" y="4" width="4" height="16" fill="currentColor" stroke="none"/></svg>',
      playOutline: '<svg class="ic ic-sm" viewBox="0 0 24 24" style="stroke-width:1.5;"><polygon points="7 4 20 12 7 20 7 4"/></svg>',
      pauseOutline: '<svg class="ic ic-sm" viewBox="0 0 24 24" style="stroke-width:1.5;"><line x1="9" y1="5" x2="9" y2="19"/><line x1="15" y1="5" x2="15" y2="19"/></svg>',
      moon: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>',
      cloudOff: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="m2 2 20 20"/><path d="M5.782 5.782A7 7 0 0 0 9 19h8.5a4.5 4.5 0 0 0 1.307-.193"/><path d="M21.532 16.5A4.5 4.5 0 0 0 17.5 10h-1.79A7.008 7.008 0 0 0 10 5.07"/></svg>',
      arrowUp: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="m12 5 6 7h-4v7h-4v-7H6l6-7z" fill="currentColor" stroke="none"/></svg>',
      spark: '<svg class="ic ic-sm" viewBox="0 0 24 24"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
      jacket: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M20.38 3.46 16 2a4 4 0 0 1-8 0L3.62 3.46a2 2 0 0 0-1.34 2.23l.58 3.47a1 1 0 0 0 .99.84H6v10c0 1.1.9 2 2 2h8a2 2 0 0 0 2-2V10h2.15a1 1 0 0 0 .99-.84l.58-3.47a2 2 0 0 0-1.34-2.23z"/></svg>',
      goggles: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M2 10a4 4 0 0 1 4-4h12a4 4 0 0 1 4 4v2a5 5 0 0 1-5 5h-1.6a2 2 0 0 1-1.7-.94l-.8-1.26a1 1 0 0 0-1.8 0l-.8 1.26a2 2 0 0 1-1.7.94H7a5 5 0 0 1-5-5v-2z"/></svg>',
      wax: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>',
      pack: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M4 10a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2Z"/><path d="M9 6V4a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2"/><path d="M8 21v-5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v5"/></svg>',
      sunUp: '<svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M12 2v4"/><path d="m4.93 10.93 1.41 1.41"/><path d="M2 18h2"/><path d="M20 18h2"/><path d="m19.07 10.93-1.41 1.41"/><path d="M22 22H2"/><path d="M16 18a4 4 0 0 0-8 0"/></svg>',
    };

    const STATE = {
      theme: localStorage.getItem('drago_theme') || 'night', // 'night' | 'slope'
      heroViewMode: '3d', // '3d' | 'photo'
      heroSimMode: 'realism', // 'realism' | 'snow' | 'cloud' | 'wind'
      satMapOpen: false,
      role: localStorage.getItem('drago_role') || 'both',
      selectedSlope: 'stih',
      selectedSector: null, // 'piste' | 'forest'
      selectedTrailId: null,
      bestBanner: null,     // { isGood: boolean, text: string } | null
      layersOpen: false,
      mapColorMode: 'snow', // 'snow' | 'ice' | 'fog'
      diffFilter: 'all',    // 'all' | 'easy' | 'intermediate' | 'advanced' | 'freeride'
      frameIdx: 0,
      playingTime: false,
      windOn: true,
      sheetMode: 'peek',    // 'collapsed' | 'peek' | 'expanded'
      sheetExpanded: false,
      flyingTrailId: null,
      mapIs3D: true,
      mapLayer: 'sat', // 'sat' | 'topo'
      mapFullscreen: false,
      hourlyDay: 'today',
      selectedDayIdx: 0,
      pieProfile: 'piste', // 'ridge' | 'piste' | 'forest'
      pieZone: null,       // landscape zone id ('zhandarm' | 'stih' | 'vershyna' | 'chaika' | 'oaza' | 'zhuravel')
      chartOpen: false,
      chartMode: 'score', // 'score' | 'weather' | 'fog'
      lightboxIdx: 0,
      lightboxItems: [],
      heroShowLiveNight: false,
      camMode: 'live',     // 'live' | 'timelapse'
      tlCamSlug: null,
      tlFrameIdx: 0,
      tlPlaying: false,
      tlPreloading: false,
      newsExpanded: false,
    };

    let mapInstance = null;
    let mapMarkers = {};
    let subzoneMarkers = [];
    let currentChart = null;
    let timePlayTimer = null;
    let tlPlayTimer = null;
    let flyTimer = null;
    let windAnimStarted = false;
    let heroAtmoCleanup = null;
    let hero3dApi = null;

    function esc(s) {
      return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
    }

    function showToast(msg) {
      const t = document.getElementById('toast');
      t.textContent = msg;
      t.classList.add('show');
      clearTimeout(window.__toastT);
      window.__toastT = setTimeout(() => t.classList.remove('show'), 2300);
    }

    function statusColorClass(status) {
      if (status === 'good' || status === 'ok') return 'st-good';
      if (status === 'warn') return 'st-warn';
      if (status === 'milk') return 'st-fog';
      return 'st-bad';
    }
    function statusDotClass(status) {
      if (status === 'good' || status === 'ok') return 'dot-good';
      if (status === 'warn') return 'dot-warn';
      if (status === 'milk') return 'dot-fog';
      return 'dot-bad';
    }
    function scoreStatus(sc) {
      if (sc >= 6.5) return 'good';
      if (sc >= 4.2) return 'warn';
      return 'bad';
    }

    function weatherSvgIcon(h) {
      if (h.rain_mm >= 0.2) return ICONS.rain;
      if (h.snow_cm >= 0.3) return ICONS.snow;
      if (h.fog_top_score >= 65) return ICONS.fog;
      if (h.gust_top_kmh >= 48) return ICONS.wind;
      if (h.vis_top_km < 5) return ICONS.cloud;
      return ICONS.sun;
    }

    function pickHeroCam() {
      const cams = window.__REPORT__.webcams || [];
      // Prefer wide alpine panorama (Хата Магната -> ГК Драгобрат -> Оаза -> any fresh)
      return cams.find(c => c.slug === 'hata_magnata')
          || cams.find(c => c.slug === 'dragobrat_gk')
          || cams.find(c => c.slug === 'oaza')
          || cams[0] || null;
    }

    function setRole(role) {
      STATE.role = role;
      localStorage.setItem('drago_role', role);
      document.querySelectorAll('.role-btn, .rm-b').forEach(b => b.classList.toggle('active', b.dataset.role === role));
      updateHeroRoleText();
      renderDaysSection();
      renderGearChecklist(true);
    }

    function updateHeroRoleText() {
      const c = window.__REPORT__.current;
      const vEl = document.getElementById('heroVerdict');
      const rEl = document.getElementById('heroReason');
      if (!vEl || !rEl) return;

      let title = c.plain.verdict_title;
      let reason = c.plain.verdict_summary;
      if (STATE.role === 'snowboard') {
        title = `${c.plain.sb_word} для сноуборда (${c.scores.snowboard_piste}/10)`;
        reason = c.rider_tips.snowboard;
      } else if (STATE.role === 'ski') {
        title = `${c.plain.ski_word} для лиж (${c.scores.ski_piste}/10)`;
        reason = c.rider_tips.ski;
      }
      vEl.style.opacity = '0.2';
      rEl.style.opacity = '0.2';
      setTimeout(() => {
        vEl.textContent = title;
        rEl.textContent = reason;
        vEl.style.opacity = '1';
        rEl.style.opacity = '1';
      }, 110);
    }

    function setHeroViewMode(mode) {
      STATE.heroViewMode = mode === 'photo' ? 'photo' : '3d';
      const sec = document.getElementById('sec-hero');
      if (sec) sec.classList.toggle('photo-mode', STATE.heroViewMode === 'photo');
      document.querySelectorAll('.hv-btn').forEach(b => b.classList.toggle('active', b.dataset.hview === STATE.heroViewMode));
      const credit = document.getElementById('heroCamCredit');
      if (credit && credit.dataset.label3d && credit.dataset.labelPhoto) {
        credit.textContent = STATE.heroViewMode === 'photo' ? credit.dataset.labelPhoto : credit.dataset.label3d;
      }
      if (hero3dApi) hero3dApi.setPaused(STATE.heroViewMode === 'photo');
    }

    function setHeroSimMode(mode) {
      const m = (mode === 'snow' || mode === 'wind' || mode === 'cloud') ? mode : 'realism';
      STATE.heroSimMode = m;
      document.querySelectorAll('.hsim-btn').forEach(b => b.classList.toggle('active', b.dataset.hsim === m));
      if (hero3dApi && hero3dApi.setSimMode) hero3dApi.setSimMode(m);
      const leg = document.getElementById('heroSimLegend');
      if (leg) {
        if (m === 'snow') {
          leg.innerHTML = '<span><i class="sim-sw" style="background:#38E0FF"></i>М’який</span><span><i class="sim-sw" style="background:#6C9BC8"></i>Щільний</span><span><i class="sim-sw" style="background:#F08A3C"></i>Твердий</span><span><i class="sim-sw" style="background:#9E6B43"></i>Мокрий</span>';
          leg.classList.add('show');
        } else if (m === 'wind') {
          const fr = getActiveFrame();
          const wUa = fr?.wind_dir_ua || window.__REPORT__.terrain_sim?.wind_dir_ua || window.__REPORT__.current?.metrics?.wind_dir_ua || 'Зх';
          leg.innerHTML = `<span><i class="sim-sw" style="background:#3CE0D0"></i>Надув</span><span><i class="sim-sw" style="background:#EB6F49"></i>Здуто</span><span><i class="sim-sw-line"></i>Потік ${esc(wUa)}</span>`;
          leg.classList.add('show');
        } else if (m === 'cloud') {
          const fr = getActiveFrame();
          const cb = fr?.cloud_base_m;
          leg.innerHTML = cb
            ? `<span><i class="sim-sw" style="background:#DCE7F2"></i>Хмара вище ${cb} м</span><span><i class="sim-sw" style="background:#8DCB8F"></i>Ясно нижче</span>`
            : '<span><i class="sim-sw" style="background:#8DCB8F"></i>Хмар на схилах немає</span>';
          leg.classList.add('show');
        } else {
          leg.classList.remove('show');
        }
      }
    }

    function buildAltElevatorHtml(cur) {
      const m3 = window.__GEO__?.mountain_3d;
      if (!m3) return '';
      const minE = 1280, maxE = 1865;
      const pct = (e) => Math.max(2, Math.min(98, ((maxE - e) / (maxE - minE)) * 100));
      const fr = getActiveFrame();
      const cloudM = fr?.cloud_base_m ?? cur.fog?.cloud_base_m;
      const fogTop = fr?.fog_top_score ?? (cur.fog?.top_1700?.score || 0);
      const hasCloud = Boolean(cloudM && fogTop >= 35 && cloudM <= maxE);
      const cloudH = hasCloud ? pct(Math.max(minE, cloudM)) : 0;
      const forestH = 100 - pct(m3.treeline_m || 1480);
      const freezeM = cur.metrics?.freezing_level_m;
      const hasFreeze = freezeM >= minE && freezeM <= maxE;
      return `
        <div class="alt-elev" id="altElevator" role="slider" aria-label="Лазерний зріз висоти по 3D-горі" aria-valuemin="${minE}" aria-valuemax="${maxE}" aria-valuenow="1550">
          <div class="alt-elev-pill num" id="altElevPill">1550 м</div>
          <div class="alt-elev-track" id="altElevTrack">
            <div class="alt-elev-cloud" id="altElevCloudFill" style="height:${hasCloud ? cloudH.toFixed(1) : 0}%;${hasCloud ? '' : 'display:none;'}"></div>
            <div class="alt-elev-forest" style="height:${forestH.toFixed(1)}%;"></div>
            <span class="alt-elev-tick num" style="top:2%;">1865 м</span>
            <span class="alt-elev-tick num" id="altElevCloudTick" style="top:${cloudH.toFixed(1)}%;color:var(--fog);${hasCloud ? '' : 'display:none;'}">${hasCloud ? `☁ ${cloudM}` : ''}</span>
            ${hasFreeze ? `<span class="alt-elev-tick num" style="top:${pct(freezeM).toFixed(1)}%;color:var(--freeze);">0°C</span>` : ''}
            <span class="alt-elev-tick num" style="top:98%;">1280 м</span>
            <div class="alt-elev-thumb" id="altElevThumb" style="top:52%;"></div>
          </div>
        </div>
      `;
    }

    function updateAltElevatorCloud(fr) {
      const fill = document.getElementById('altElevCloudFill');
      const tick = document.getElementById('altElevCloudTick');
      if (!fill || !tick) return;
      const minE = 1280, maxE = 1865;
      const pct = (e) => Math.max(2, Math.min(98, ((maxE - e) / (maxE - minE)) * 100));
      const cloudM = fr?.cloud_base_m;
      const fogTop = Number(fr?.fog_top_score || 0);
      const hasCloud = Boolean(cloudM && fogTop >= 35 && cloudM <= maxE);
      if (hasCloud) {
        const h = pct(Math.max(minE, cloudM)).toFixed(1);
        fill.style.display = '';
        fill.style.height = `${h}%`;
        tick.style.display = '';
        tick.style.top = `${h}%`;
        tick.textContent = `☁ ${cloudM}`;
      } else {
        fill.style.display = 'none';
        tick.style.display = 'none';
      }
    }

    function initAltElevator() {
      const wrap = document.getElementById('altElevator');
      const track = document.getElementById('altElevTrack');
      const thumb = document.getElementById('altElevThumb');
      const pill = document.getElementById('altElevPill');
      const heroSec = document.getElementById('sec-hero');
      const m3 = window.__GEO__?.mountain_3d;
      if (!wrap || !track || !thumb || !pill || !m3) return;

      const cur = window.__REPORT__.current;
      const m = cur.metrics || {};
      const minE = 1280, maxE = 1865;
      const demMin = Number(m3.min_elev_m || 855);
      const demSpan = Math.max(1, Number(m3.max_elev_m || 1873) - demMin);
      const treeM = Number(m3.treeline_m || 1480);
      const tempBase = Number(m.temp_now_base ?? 0);
      const tempTop = Number(m.temp_now_top ?? -2);
      const landmarks = m3.landmarks || [];
      let dragging = false;
      let hideTimer = null;

      function applyAtY(clientY) {
        const rect = track.getBoundingClientRect();
        if (rect.height <= 0) return;
        const fr = getActiveFrame();
        const cloudM = fr?.cloud_base_m ?? cur.fog?.cloud_base_m;
        const fogTop = Number(fr?.fog_top_score ?? (cur.fog?.top_1700?.score || 0));
        const gustTop = Number(fr?.gust_top_kmh ?? m.day_max_gust_top_kmh ?? 20);
        const gustBase = Math.max(5, gustTop * 0.56);
        const frac = Math.max(0.02, Math.min(0.98, (clientY - rect.top) / rect.height));
        const elev = Math.round(maxE - frac * (maxE - minE));
        const ratio = (elev - 1350) / 350;
        const tempC = tempBase + ratio * (tempTop - tempBase);
        const windKmh = Math.max(4, Math.round(gustBase + ratio * (gustTop - gustBase)));
        let cond = 'Видно';
        if (cloudM && fogTop >= 35 && elev >= cloudM) cond = 'У хмарі';
        else if (elev < treeM) cond = 'У лісі';

        let nearest = landmarks[0];
        let bestD = Infinity;
        for (const lm of landmarks) {
          const d = Math.abs(lm.elev_m - elev);
          if (d < bestD) { bestD = d; nearest = lm; }
        }
        thumb.style.top = `${(frac * 100).toFixed(1)}%`;
        pill.style.top = `${(frac * 100).toFixed(1)}%`;
        pill.textContent = `${elev} м · ${fmtTemp1(tempC)} · ${windKmh} км/г · ${cond}${nearest ? ' · ' + nearest.label : ''}`;
        wrap.setAttribute('aria-valuenow', String(elev));
        if (hero3dApi) hero3dApi.setScrubNorm((elev - demMin) / demSpan);
      }

      wrap.addEventListener('pointerdown', (ev) => {
        dragging = true;
        clearTimeout(hideTimer);
        wrap.classList.add('active');
        if (heroSec) heroSec.classList.add('laser-scrubbing');
        try { wrap.setPointerCapture(ev.pointerId); } catch (_) {}
        applyAtY(ev.clientY);
      });
      wrap.addEventListener('pointermove', (ev) => {
        if (!dragging) return;
        applyAtY(ev.clientY);
      });
      const finish = (ev) => {
        if (!dragging) return;
        dragging = false;
        try { wrap.releasePointerCapture(ev.pointerId); } catch (_) {}
        clearTimeout(hideTimer);
        hideTimer = setTimeout(() => {
          wrap.classList.remove('active');
          if (heroSec) heroSec.classList.remove('laser-scrubbing');
          if (hero3dApi) hero3dApi.setScrubNorm(-1.0);
        }, 3200);
      };
      wrap.addEventListener('pointerup', finish);
      wrap.addEventListener('pointercancel', finish);
    }

    function _m4Perspective(fovy, aspect, near, far) {
      const f = 1.0 / Math.tan(fovy * 0.5);
      const nf = 1.0 / (near - far);
      return new Float32Array([
        f / aspect, 0, 0, 0,
        0, f, 0, 0,
        0, 0, (far + near) * nf, -1,
        0, 0, 2 * far * near * nf, 0
      ]);
    }

    function _m4LookAt(eye, target, up) {
      let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
      let zl = Math.hypot(zx, zy, zz) || 1;
      zx /= zl; zy /= zl; zz /= zl;
      let xx = up[1] * zz - up[2] * zy;
      let xy = up[2] * zx - up[0] * zz;
      let xz = up[0] * zy - up[1] * zx;
      let xl = Math.hypot(xx, xy, xz) || 1;
      xx /= xl; xy /= xl; xz /= xl;
      const yx = zy * xz - zz * xy;
      const yy = zz * xx - zx * xz;
      const yz = zx * xy - zy * xx;
      return new Float32Array([
        xx, yx, zx, 0,
        xy, yy, zy, 0,
        xz, yz, zz, 0,
        -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
        -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
        -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
        1
      ]);
    }

    function _m4Mul(a, b) {
      const o = new Float32Array(16);
      for (let c = 0; c < 4; c++) {
        for (let r = 0; r < 4; r++) {
          o[c * 4 + r] =
            a[0 * 4 + r] * b[c * 4 + 0] +
            a[1 * 4 + r] * b[c * 4 + 1] +
            a[2 * 4 + r] * b[c * 4 + 2] +
            a[3 * 4 + r] * b[c * 4 + 3];
        }
      }
      return o;
    }

    function _m4Invert(m) {
      const inv = new Float32Array(16);
      inv[0] = m[5]*m[10]*m[15] - m[5]*m[11]*m[14] - m[9]*m[6]*m[15] + m[9]*m[7]*m[14] + m[13]*m[6]*m[11] - m[13]*m[7]*m[10];
      inv[4] = -m[4]*m[10]*m[15] + m[4]*m[11]*m[14] + m[8]*m[6]*m[15] - m[8]*m[7]*m[14] - m[12]*m[6]*m[11] + m[12]*m[7]*m[10];
      inv[8] = m[4]*m[9]*m[15] - m[4]*m[11]*m[13] - m[8]*m[5]*m[15] + m[8]*m[7]*m[13] + m[12]*m[5]*m[11] - m[12]*m[7]*m[9];
      inv[12] = -m[4]*m[9]*m[14] + m[4]*m[10]*m[13] + m[8]*m[5]*m[14] - m[8]*m[6]*m[13] - m[12]*m[5]*m[10] + m[12]*m[6]*m[9];
      inv[1] = -m[1]*m[10]*m[15] + m[1]*m[11]*m[14] + m[9]*m[2]*m[15] - m[9]*m[3]*m[14] - m[13]*m[2]*m[11] + m[13]*m[3]*m[10];
      inv[5] = m[0]*m[10]*m[15] - m[0]*m[11]*m[14] - m[8]*m[2]*m[15] + m[8]*m[3]*m[14] + m[12]*m[2]*m[11] - m[12]*m[3]*m[10];
      inv[9] = -m[0]*m[9]*m[15] + m[0]*m[11]*m[13] + m[8]*m[1]*m[15] - m[8]*m[3]*m[13] - m[12]*m[1]*m[11] + m[12]*m[3]*m[9];
      inv[13] = m[0]*m[9]*m[14] - m[0]*m[10]*m[13] - m[8]*m[1]*m[14] + m[8]*m[2]*m[13] + m[12]*m[1]*m[10] - m[12]*m[2]*m[9];
      inv[2] = m[1]*m[6]*m[15] - m[1]*m[7]*m[14] - m[5]*m[2]*m[15] + m[5]*m[3]*m[14] + m[13]*m[2]*m[7] - m[13]*m[3]*m[6];
      inv[6] = -m[0]*m[6]*m[15] + m[0]*m[7]*m[14] + m[4]*m[2]*m[15] - m[4]*m[3]*m[14] - m[12]*m[2]*m[7] + m[12]*m[3]*m[6];
      inv[10] = m[0]*m[5]*m[15] - m[0]*m[7]*m[13] - m[4]*m[1]*m[15] + m[4]*m[3]*m[13] + m[12]*m[1]*m[7] - m[12]*m[3]*m[5];
      inv[14] = -m[0]*m[5]*m[14] + m[0]*m[6]*m[13] + m[4]*m[1]*m[14] - m[4]*m[2]*m[13] - m[12]*m[1]*m[6] + m[12]*m[2]*m[5];
      inv[3] = -m[1]*m[6]*m[11] + m[1]*m[7]*m[10] + m[5]*m[2]*m[11] - m[5]*m[3]*m[10] - m[9]*m[2]*m[7] + m[9]*m[3]*m[6];
      inv[7] = m[0]*m[6]*m[11] - m[0]*m[7]*m[10] - m[4]*m[2]*m[11] + m[4]*m[3]*m[10] + m[8]*m[2]*m[7] - m[8]*m[3]*m[6];
      inv[11] = -m[0]*m[5]*m[11] + m[0]*m[7]*m[9] + m[4]*m[1]*m[11] - m[4]*m[3]*m[9] - m[8]*m[1]*m[7] + m[8]*m[3]*m[5];
      inv[15] = m[0]*m[5]*m[10] - m[0]*m[6]*m[9] - m[4]*m[1]*m[10] + m[4]*m[2]*m[9] + m[8]*m[1]*m[6] - m[8]*m[2]*m[5];
      const det = m[0]*inv[0] + m[1]*inv[4] + m[2]*inv[8] + m[3]*inv[12];
      if (!det || Math.abs(det) < 1e-12) return null;
      const invDet = 1.0 / det;
      for (let i = 0; i < 16; i++) inv[i] *= invDet;
      return inv;
    }

    const HUB_ZONE_ORDER = ['zhandarm', 'stih', 'vershyna', 'chaika', 'oaza', 'zhuravel'];
    function _zoneIndexOf(zid) {
      const idx = HUB_ZONE_ORDER.indexOf(zid);
      return idx >= 0 ? (idx + 1) : 0;
    }
    function _hexToRgb01(hex) {
      const s = String(hex || '#E3B15A').replace('#', '');
      const n = parseInt(s.length === 3 ? s.split('').map(c => c + c).join('') : s, 16);
      if (!Number.isFinite(n)) return [0.9, 0.7, 0.35];
      return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
    }

    function initHero3DMountain() {
      if (hero3dApi) { hero3dApi.destroy(); hero3dApi = null; }
      const canvas = document.getElementById('hero3dCanvas');
      const pinsHost = document.getElementById('hero3dPins');
      const heroSec = document.getElementById('sec-hero');
      const stageEl = document.getElementById('hubStage') || heroSec;
      const m3 = window.__GEO__?.mountain_3d;
      if (!canvas || !heroSec || !stageEl || !m3) {
        setHeroViewMode('photo');
        return;
      }

      const gl = canvas.getContext('webgl', { alpha: true, antialias: true, powerPreference: 'high-performance' })
              || canvas.getContext('experimental-webgl', { alpha: true, antialias: true });
      if (!gl) {
        setHeroViewMode('photo');
        return;
      }

      const cur = window.__REPORT__.current;
      const m = cur.metrics || {};
      const bb = m3.bbox || { lon_min: 24.198, lon_max: 24.274, lat_min: 48.212, lat_max: 48.268 };
      const minE = Number(m3.min_elev_m || 855);
      const maxE = Number(m3.max_elev_m || 1873);
      const spanE = Math.max(1, maxE - minE);
      const WORLD_W = 4.4, WORLD_D = 4.4, WORLD_H = 1.18;

      function compile(type, src) {
        const sh = gl.createShader(type);
        gl.shaderSource(sh, src);
        gl.compileShader(sh);
        if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
          console.error('WebGL shader error:', gl.getShaderInfoLog(sh));
          return null;
        }
        return sh;
      }
      function linkProg(vsSrc, fsSrc) {
        const vs = compile(gl.VERTEX_SHADER, vsSrc);
        const fs = compile(gl.FRAGMENT_SHADER, fsSrc);
        if (!vs || !fs) return null;
        const p = gl.createProgram();
        gl.attachShader(p, vs);
        gl.attachShader(p, fs);
        gl.linkProgram(p);
        if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
          console.error('WebGL link error:', gl.getProgramInfoLog(p));
          return null;
        }
        return p;
      }

      /* ---- PASS 1: 3D TERRAIN + LIVING SNOW MICRO-TEXTURES + 6 LANDSCAPE ZONES ---- */
      const VS = `
        attribute vec3 aPos;
        attribute vec3 aNorm;
        attribute vec2 aUv;
        attribute vec2 aMeta;
        uniform mat4 uMvp;
        varying vec3 vPos;
        varying vec3 vNorm;
        varying vec2 vUv;
        varying float vH;
        varying float vForest;
        void main() {
          vPos = aPos;
          vNorm = aNorm;
          vUv = aUv;
          vH = aMeta.x;
          vForest = aMeta.y;
          gl_Position = uMvp * vec4(aPos, 1.0);
        }
      `;

      const FS = `
        precision highp float;
        uniform sampler2D uSat;
        uniform sampler2D uSimTex;
        uniform sampler2D uZoneTex;
        uniform float uSimReady;
        uniform float uZoneReady;
        uniform float uSelectedZone;
        uniform float uSimMode;
        uniform float uTime;
        uniform float uThemeSlope;
        uniform float uDepthNorm;
        uniform float uIceNorm;
        uniform float uCloudBase;
        uniform float uCloudTop;
        uniform float uCloudDensity;
        uniform float uWindSpeed;
        uniform float uFreezeNorm;
        uniform float uScrubNorm;
        uniform vec2 uWindDir;
        uniform vec3 uCamPos;
        uniform vec2 uLights[8];

        varying vec3 vPos;
        varying vec3 vNorm;
        varying vec2 vUv;
        varying float vH;
        varying float vForest;

        float hash21(vec2 p) {
          p = fract(p * vec2(123.34, 456.21));
          p += dot(p, p + 45.32);
          return fract(p.x * p.y);
        }
        float vnoise(vec2 p) {
          vec2 i = floor(p);
          vec2 f = fract(p);
          vec2 u = f * f * (3.0 - 2.0 * f);
          return mix(
            mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
            mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
            u.y
          );
        }
        float fbm(vec2 p) {
          float v = 0.0;
          float a = 0.5;
          mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
          for (int i = 0; i < 4; i++) {
            v += a * vnoise(p);
            p = rot * p * 2.03;
            a *= 0.5;
          }
          return v;
        }

        void main() {
          vec3 sat = texture2D(uSat, vUv).rgb;
          float satLuma = dot(sat, vec3(0.299, 0.587, 0.114));

          vec4 sim = uSimReady > 0.5 ? texture2D(uSimTex, vUv) : vec4(uDepthNorm, 0.65, 0.5, uIceNorm);
          float simDepth = sim.r;
          float simQual = sim.g;
          float simWind = (sim.b - 0.5) * 2.0; // -1 = scour, +1 = drift
          float simIce = sim.a;

          // Micro-relief normal perturbation from satellite + physical snow sastrugi grooves!
          float px = 1.0 / 1024.0;
          float lx = dot(texture2D(uSat, vUv + vec2(px, 0.0)).rgb, vec3(0.3, 0.59, 0.11)) - satLuma;
          float ly = dot(texture2D(uSat, vUv + vec2(0.0, px)).rgb, vec3(0.3, 0.59, 0.11)) - satLuma;
          vec3 N = normalize(vNorm + vec3(-lx * 2.2, 0.0, -ly * 2.2));
          float steep = clamp(1.0 - N.y, 0.0, 1.0);

          // Wind-sculpted sastrugi ripples on scoured high slopes
          vec2 wd = normalize(uWindDir + vec2(0.0001));
          vec2 wPerp = vec2(-wd.y, wd.x);
          float scourStrength = smoothstep(-0.04, -0.32, simWind) * smoothstep(0.30, 0.65, vH) * (1.0 - vForest * 0.8);
          float sasPhase = dot(vPos.xz, wPerp) * 34.0 + fbm(vPos.xz * 7.5) * 3.8;
          float sasWave = sin(sasPhase);
          N = normalize(N + vec3(wPerp.x, 0.0, wPerp.y) * sasWave * scourStrength * 0.22);

          // Natural alpine materials: Carpathian rock, spruce forest, living snow pack
          float driftNoise = fbm(vUv * 18.0 + vec2(2.3, 1.1));
          float localDepth = mix(uDepthNorm, simDepth, uSimReady * 0.45);
          float elevSnow = smoothstep(0.14, 0.50, vH + (localDepth - 0.5) * 0.22 + (driftNoise - 0.5) * 0.14);
          float slopeSnow = smoothstep(0.46, 0.11, steep + (driftNoise - 0.5) * 0.08);
          float snowMask = clamp(elevSnow * slopeSnow * (0.60 + 0.40 * localDepth), 0.0, 1.0);

          vec3 rockCol = mix(sat * 0.58, vec3(0.17, 0.20, 0.24), 0.55);
          vec3 forestBase = mix(sat * 0.62, vec3(0.08, 0.17, 0.14), 0.62);
          float treeNoise = vnoise(vUv * 140.0);
          vec3 forestCol = mix(forestBase, vec3(0.76, 0.84, 0.90), smoothstep(0.62, 0.92, treeNoise) * snowMask * 0.58);

          // Living physical snow tint per zone: powdery bright cyan-white, wind-scoured cool blue-slate, icy glass, wet warm-grey
          vec3 snowSoft = vec3(0.95, 0.985, 1.00);
          vec3 snowPack = vec3(0.84, 0.90, 0.95);
          vec3 snowCrust = vec3(0.74, 0.85, 0.94);
          vec3 snowWet = vec3(0.72, 0.75, 0.77);
          vec3 snowCol = mix(snowPack, snowSoft, smoothstep(0.55, 0.88, simQual) * 0.8 + 0.2 * driftNoise);
          snowCol = mix(snowCol, snowCrust, smoothstep(0.40, 0.78, simIce) * 0.55);
          snowCol = mix(snowCol, snowWet, smoothstep(0.32, 0.12, simQual) * 0.58);
          // Subtle shadow troughs inside sastrugi grooves
          snowCol *= (1.0 - scourStrength * (0.5 - 0.5 * sasWave) * 0.14);

          vec3 albedo = mix(rockCol, snowCol, snowMask);
          albedo = mix(albedo, forestCol, clamp(vForest * (1.0 - steep * 0.8), 0.0, 0.92));
          albedo *= (0.86 + 0.24 * satLuma);

          // Dual Alpine Lighting: Deep Alpine Night/Twilight vs Sun-Glare Daylight
          vec3 sunDir = normalize(mix(vec3(0.55, 0.48, 0.66), vec3(0.68, 0.56, 0.46), uThemeSlope));
          float ndl = max(dot(N, sunDir), 0.0);
          float hemi = 0.5 + 0.5 * N.y;

          vec3 dayLight = mix(vec3(0.42, 0.56, 0.74), vec3(1.02, 0.99, 0.95), ndl * 0.86 + hemi * 0.14);
          vec3 nightLight = mix(vec3(0.11, 0.17, 0.27), vec3(0.72, 0.85, 1.0), ndl * 0.80 + hemi * 0.20);
          float alpenglow = smoothstep(0.58, 0.98, vH) * max(dot(N, normalize(vec3(-0.65, 0.35, 0.55))), 0.0);
          nightLight += vec3(0.32, 0.20, 0.22) * alpenglow;

          vec3 col = albedo * mix(nightLight, dayLight, uThemeSlope);

          // Crystalline ice crust specular sheen + diamond-dust powder sparkle!
          vec3 V = normalize(uCamPos - vPos);
          vec3 Hvec = normalize(sunDir + V);
          float effIce = mix(uIceNorm, simIce, uSimReady * 0.65);
          float specPow = mix(20.0, 76.0, effIce);
          float spec = pow(max(dot(N, Hvec), 0.0), specPow) * snowMask * (0.14 + 0.46 * effIce);
          col += mix(vec3(0.74, 0.90, 1.0), vec3(0.84, 0.95, 1.0), effIce) * spec * mix(0.80, 1.05, uThemeSlope);

          // View-dependent snow crystal sparkle on soft / drifted snow
          float softCrystal = clamp(smoothstep(0.62, 0.90, simQual) + smoothstep(0.05, 0.32, simWind) * 0.65, 0.0, 1.0);
          vec2 sparkCell = floor(vUv * 410.0 + vec2(dot(V.xz, vec2(1.7, -1.3)) * 1.4));
          float sparkRnd = hash21(sparkCell);
          float sparkle = step(0.986, sparkRnd) * softCrystal * snowMask * (1.0 - vForest * 0.7) * (0.45 + 0.55 * ndl);
          col += vec3(0.78, 0.96, 1.0) * sparkle * mix(0.72, 0.95, uThemeSlope);

          // Mode 1: Real-time 3D Snow Condition Heatmap overlay (with snow crystal & crust texture intact)
          if (uSimReady > 0.5 && uSimMode > 0.5 && uSimMode < 1.5) {
            vec3 cWet   = vec3(0.62, 0.42, 0.26);
            vec3 cIce   = vec3(0.89, 0.36, 0.24);
            vec3 cHard  = vec3(0.94, 0.54, 0.24);
            vec3 cPack  = vec3(0.42, 0.61, 0.78);
            vec3 cSoft  = vec3(0.22, 0.88, 1.00);
            vec3 heat;
            if (simQual < 0.27) {
              heat = mix(cWet, cIce, smoothstep(0.12, 0.27, simQual));
            } else if (simQual < 0.55) {
              heat = mix(cIce, cHard, smoothstep(0.27, 0.55, simQual));
            } else if (simQual < 0.79) {
              heat = mix(cHard, cPack, smoothstep(0.55, 0.79, simQual));
            } else {
              heat = mix(cPack, cSoft, smoothstep(0.79, 0.94, simQual));
            }
            float shadeMul = 0.56 + 0.44 * clamp(dot(N, sunDir) * 0.5 + 0.5, 0.0, 1.0);
            col = mix(col, heat * shadeMul * mix(0.94, 1.08, uThemeSlope), 0.62);
            col += vec3(0.82, 0.98, 1.0) * sparkle * 0.65;
          }

          // Mode 2: Real-time 3D Wind Scour vs Leeward Drift + animated wind streamlines!
          if (uSimReady > 0.5 && uSimMode > 1.5 && uSimMode < 2.5) {
            float driftAmt = smoothstep(0.03, 0.36, simWind);
            float scourAmt = smoothstep(0.03, 0.36, -simWind);
            vec3 driftCol = vec3(0.24, 0.88, 0.82);
            vec3 scourCol = vec3(0.92, 0.43, 0.28);
            col = mix(col, driftCol * (0.65 + 0.35 * dot(N, sunDir)), driftAmt * 0.64);
            col = mix(col, scourCol * (0.65 + 0.35 * dot(N, sunDir)), scourAmt * 0.64);

            float flowSpd = 0.9 + uWindSpeed * 0.025;
            float along = dot(vPos.xz, wd) * 2.6 - uTime * flowSpd;
            float across = dot(vPos.xz, wPerp) * 7.4;
            float lane = sin(across + fbm(vPos.xz * 1.2) * 1.8);
            float dash = smoothstep(0.18, 0.92, sin(along + sin(across * 0.5) * 1.4));
            float stream = smoothstep(0.62, 0.94, lane) * dash * smoothstep(0.20, 0.66, vH);
            col = mix(col, vec3(0.84, 0.98, 1.0), stream * 0.80);
          }

          // Mode 3: Cloud Ceiling & Clear-Zone Visibility Focus ("Хмара")
          if (uSimMode >= 2.5) {
            float clearZone = 1.0 - smoothstep(uCloudBase - 0.02, uCloudBase + 0.025, vH);
            if (uCloudDensity > 0.03 && uCloudBase < 1.15) {
              col = mix(col, col * vec3(0.86, 1.10, 0.92) + vec3(0.02, 0.09, 0.05), clearZone * 0.34);
              float deckRing = 1.0 - smoothstep(0.0, 0.011, abs(vH - uCloudBase));
              float deckHalo = 1.0 - smoothstep(0.0, 0.038, abs(vH - uCloudBase));
              col = mix(col, vec3(0.65, 0.88, 1.0), deckHalo * 0.30 * uCloudDensity);
              col = mix(col, vec3(0.95, 0.99, 1.0), deckRing * 0.92 * uCloudDensity);
            } else {
              col = mix(col, col * vec3(0.88, 1.08, 0.92), 0.20);
            }
          }

          float rim = pow(1.0 - max(dot(N, V), 0.0), 2.8) * smoothstep(0.40, 0.95, vH);
          col += mix(vec3(0.30, 0.52, 0.76), vec3(0.68, 0.84, 0.98), uThemeSlope) * rim * 0.34;

          // Warm golden alpine resort village lights glowing in Dragobrat valley (Night mode!)
          float nightFactor = 1.0 - uThemeSlope;
          if (nightFactor > 0.02) {
            float glow = 0.0;
            for (int i = 0; i < 8; i++) {
              float d = length(vUv - uLights[i]);
              glow += exp(-d * 48.0) * 0.42 + exp(-d * 180.0) * 0.85;
            }
            col += vec3(1.0, 0.68, 0.28) * glow * nightFactor * (1.0 - uCloudDensity * 0.35);
          }

          // Subtle 100m topographic contour lines
          float elevM = 855.0 + vH * 1018.0;
          float c100 = abs(fract(elevM / 100.0 + 0.5) - 0.5);
          float contour = 1.0 - smoothstep(0.0, 0.032, c100);
          col = mix(col, mix(vec3(0.82, 0.92, 1.0), vec3(0.15, 0.24, 0.34), uThemeSlope), contour * 0.068);

          // Subtle active zone tint on 3D DEM (crisp vector borders are drawn smoothly in Pass 2!)
          if (uZoneReady > 0.5) {
            vec4 zm = texture2D(uZoneTex, vUv);
            float zIdx = floor(zm.r * 255.0 / 40.0 + 0.5);
            float isSel = step(0.5, zIdx) * (1.0 - step(0.35, abs(zIdx - uSelectedZone)));
            vec3 selTint = mix(vec3(0.38, 0.84, 1.0), vec3(0.06, 0.44, 0.76), uThemeSlope);
            col = mix(col, selTint, isSel * 0.09);
          }

          // Surface cloud contact mist + subtle cloud-base altitude horizon line!
          if (uCloudDensity > 0.01 && uCloudBase < 1.15) {
            vec2 flow = uWindDir * uTime * (0.042 + uWindSpeed * 0.0014);
            float n1 = fbm(vPos.xz * 1.15 + flow);
            float n2 = fbm(vPos.xz * 2.4 - flow * 0.65 + vec2(4.2, 1.7));
            float cloudWave = (n1 * 0.65 + n2 * 0.35 - 0.5) * 0.075;
            float inCloud = smoothstep(uCloudBase - 0.032, uCloudBase + 0.095, vH + cloudWave);
            float belowTop = 1.0 - smoothstep(uCloudTop - 0.05, uCloudTop + 0.12, vH);
            float wisps = smoothstep(0.24, 0.78, n1 * 0.68 + n2 * 0.32);
            float cAlpha = clamp(inCloud * belowTop * uCloudDensity * (0.42 + 0.34 * wisps), 0.0, 0.78);
            vec3 cloudColNight = mix(vec3(0.50, 0.58, 0.68), vec3(0.84, 0.89, 0.94), clamp(n1 + vH * 0.35, 0.0, 1.0));
            vec3 cloudColDay = mix(vec3(0.78, 0.84, 0.90), vec3(0.98, 0.99, 1.0), clamp(n1 + 0.25, 0.0, 1.0));
            col = mix(col, mix(cloudColNight, cloudColDay, uThemeSlope), cAlpha);

            // Subtle luminous boundary ribbon right at real cloud_base_m
            float baseRibbon = 1.0 - smoothstep(0.0, 0.0075, abs(vH - uCloudBase));
            col = mix(col, vec3(0.82, 0.94, 1.0), baseRibbon * uCloudDensity * (uSimMode >= 2.5 ? 0.65 : 0.24));
          }

          // Glowing 0°C freezing isotherm directly on 3D terrain
          if (uFreezeNorm > 0.35 && uFreezeNorm < 0.99) {
            float fLine = 1.0 - smoothstep(0.0, 0.0085, abs(vH - uFreezeNorm));
            col = mix(col, vec3(0.37, 0.78, 1.0), fLine * 0.82);
          }

          // Interactive Laser Altitude Slice Ring when scrubbing the right-hand elevator
          if (uScrubNorm >= 0.0) {
            float distH = abs(vH - uScrubNorm);
            float ring = 1.0 - smoothstep(0.0, 0.009, distH);
            float halo = 1.0 - smoothstep(0.0, 0.036, distH);
            col = mix(col, vec3(0.48, 0.86, 1.0), halo * 0.28);
            col = mix(col, vec3(0.95, 0.99, 1.0), ring * 0.95);
          }

          // Seamless circular atmospheric distance fade into Hero sky
          float rad = length((vUv - 0.5) * 2.0);
          float edgeFade = 1.0 - smoothstep(0.68, 0.98, rad);
          vec3 skyMist = mix(vec3(0.06, 0.11, 0.18), vec3(0.84, 0.89, 0.93), uThemeSlope);
          float distMist = smoothstep(0.55, 0.96, rad);
          col = mix(col, skyMist, distMist * 0.75);

          gl_FragColor = vec4(col, edgeFade);
        }
      `;

      /* ---- PASS 2: 41 DRAPED 3D SKI TRAILS + 14 LIFTS ---- */
      const TRAIL_VS = `
        attribute vec3 aPos;
        attribute vec3 aCol;
        attribute float aZone;
        uniform mat4 uMvp;
        varying vec3 vCol;
        varying float vZone;
        varying float vH;
        void main() {
          vCol = aCol;
          vZone = aZone;
          vH = aPos.y / 1.18;
          gl_Position = uMvp * vec4(aPos, 1.0);
        }
      `;
      const TRAIL_FS = `
        precision mediump float;
        uniform float uSelectedZone;
        uniform float uCloudBase;
        uniform float uCloudDensity;
        varying vec3 vCol;
        varying float vZone;
        varying float vH;
        void main() {
          float isBorder = step(9.5, vZone);
          float rawZ = isBorder > 0.5 ? (vZone - 10.0) : vZone;
          float isLift = (1.0 - isBorder) * (1.0 - step(0.5, rawZ));
          float isSel = step(0.5, rawZ) * (1.0 - step(0.35, abs(rawZ - uSelectedZone)));
          float baseAlpha = isBorder > 0.5
            ? (isSel > 0.5 ? 0.88 : 0.14)
            : (isLift > 0.5 ? 0.32 : (isSel > 0.5 ? 0.94 : 0.28));
          float inCloud = smoothstep(uCloudBase - 0.02, uCloudBase + 0.08, vH) * uCloudDensity;
          float alpha = baseAlpha * (1.0 - inCloud * (isBorder > 0.5 ? 0.30 : 0.55));
          vec3 c = isSel > 0.5 ? mix(vCol, vec3(1.0), isBorder > 0.5 ? 0.10 : 0.18) : vCol;
          gl_FragColor = vec4(c, alpha);
        }
      `;

      /* ---- PASS 3: LITERAL VOLUMETRIC 3D CLOUD / FOG DECK FLOATING AT REAL cloud_base_m ---- */
      const CLOUD_VS = `
        attribute vec2 aPos;
        uniform mat4 uMvp;
        uniform float uSliceY;
        varying vec2 vUv;
        varying vec3 vWorld;
        void main() {
          vUv = aPos * 0.5 + 0.5;
          vec3 wp = vec3(aPos.x * 2.2, uSliceY, aPos.y * 2.2);
          vWorld = wp;
          gl_Position = uMvp * vec4(wp, 1.0);
        }
      `;
      const CLOUD_FS = `
        precision highp float;
        uniform sampler2D uDemTex;
        uniform float uSliceH;
        uniform float uSliceFrac;
        uniform float uCloudDensity;
        uniform float uTime;
        uniform float uWindSpeed;
        uniform float uThemeSlope;
        uniform float uSimMode;
        uniform vec2 uWindDir;
        varying vec2 vUv;
        varying vec3 vWorld;

        float hash21(vec2 p) {
          p = fract(p * vec2(123.34, 456.21));
          p += dot(p, p + 45.32);
          return fract(p.x * p.y);
        }
        float vnoise(vec2 p) {
          vec2 i = floor(p);
          vec2 f = fract(p);
          vec2 u = f * f * (3.0 - 2.0 * f);
          return mix(
            mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
            mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
            u.y
          );
        }
        float fbm(vec2 p) {
          float v = 0.0;
          float a = 0.5;
          mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
          for (int i = 0; i < 4; i++) {
            v += a * vnoise(p);
            p = rot * p * 2.02;
            a *= 0.5;
          }
          return v;
        }

        void main() {
          vec4 dem = texture2D(uDemTex, vUv);
          float terrainH = (dem.r * 255.0 * 256.0 + dem.g * 255.0) / 65535.0;

          // Soft volumetric wrap around ridges & peaks (disappears cleanly inside solid rock)
          float aboveTerrain = smoothstep(terrainH - 0.038, terrainH + 0.048, uSliceH);
          // Denser orographic cloud billowing right where moist air hits the Carpathian ridge!
          float orographic = 1.0 + 0.48 * exp(-abs(uSliceH - terrainH) * 8.0);

          vec2 flow = uWindDir * uTime * (0.060 + uWindSpeed * 0.0022);
          vec2 p1 = vWorld.xz * 0.88 + flow + vec2(uSliceFrac * 0.65, -uSliceFrac * 0.38);
          vec2 p2 = vWorld.xz * 1.95 - flow * 0.52 + vec2(3.7 + uSliceFrac * 1.35, 1.9);
          float n1 = fbm(p1);
          float n2 = fbm(p2);
          float billow = smoothstep(0.24, 0.74, n1 * 0.66 + n2 * 0.34);

          // Vertical cloud profile: fuller dense belly near cloud_base, fluffy wispy crown
          float vertEnv = sin(clamp(uSliceFrac, 0.06, 0.94) * 3.14159);
          vertEnv = mix(0.48, 1.0, vertEnv);

          // Radial fade so cloud deck melts organically into sky horizon
          float rad = length((vUv - 0.5) * 2.0);
          float edgeFade = 1.0 - smoothstep(0.54, 0.96, rad);

          float modeBoost = uSimMode >= 2.5 ? 1.42 : 1.08;
          float alpha = clamp(aboveTerrain * billow * vertEnv * edgeFade * uCloudDensity * orographic * 0.27 * modeBoost, 0.0, 0.58);
          if (alpha < 0.006) discard;

          // Rich 3D volumetric shading: cool blue-slate cloud underside -> luminous snow-white top puffs
          float lightMix = clamp(uSliceFrac * 0.62 + n1 * 0.38, 0.0, 1.0);
          vec3 cNight = mix(vec3(0.42, 0.52, 0.64), vec3(0.90, 0.94, 0.98), lightMix);
          vec3 cDay = mix(vec3(0.70, 0.78, 0.86), vec3(1.0, 1.0, 1.0), lightMix);
          vec3 col = mix(cNight, cDay, uThemeSlope);
          gl_FragColor = vec4(col, alpha);
        }
      `;

      const prog = linkProg(VS, FS);
      const trailProg = linkProg(TRAIL_VS, TRAIL_FS);
      const cloudProg = linkProg(CLOUD_VS, CLOUD_FS);
      if (!prog) { setHeroViewMode('photo'); return; }

      const locPos = gl.getAttribLocation(prog, 'aPos');
      const locNorm = gl.getAttribLocation(prog, 'aNorm');
      const locUv = gl.getAttribLocation(prog, 'aUv');
      const locMeta = gl.getAttribLocation(prog, 'aMeta');
      const uMvp = gl.getUniformLocation(prog, 'uMvp');
      const uSat = gl.getUniformLocation(prog, 'uSat');
      const uSimTex = gl.getUniformLocation(prog, 'uSimTex');
      const uZoneTex = gl.getUniformLocation(prog, 'uZoneTex');
      const uSimReady = gl.getUniformLocation(prog, 'uSimReady');
      const uZoneReady = gl.getUniformLocation(prog, 'uZoneReady');
      const uSelectedZone = gl.getUniformLocation(prog, 'uSelectedZone');
      const uSimMode = gl.getUniformLocation(prog, 'uSimMode');
      const uTime = gl.getUniformLocation(prog, 'uTime');
      const uThemeSlope = gl.getUniformLocation(prog, 'uThemeSlope');
      const uDepthNorm = gl.getUniformLocation(prog, 'uDepthNorm');
      const uIceNorm = gl.getUniformLocation(prog, 'uIceNorm');
      const uCloudBase = gl.getUniformLocation(prog, 'uCloudBase');
      const uCloudTop = gl.getUniformLocation(prog, 'uCloudTop');
      const uCloudDensity = gl.getUniformLocation(prog, 'uCloudDensity');
      const uWindSpeed = gl.getUniformLocation(prog, 'uWindSpeed');
      const uFreezeNorm = gl.getUniformLocation(prog, 'uFreezeNorm');
      const uScrubNorm = gl.getUniformLocation(prog, 'uScrubNorm');
      const uWindDir = gl.getUniformLocation(prog, 'uWindDir');
      const uCamPos = gl.getUniformLocation(prog, 'uCamPos');
      const uLights = gl.getUniformLocation(prog, 'uLights[0]');

      const tLocPos = trailProg ? gl.getAttribLocation(trailProg, 'aPos') : -1;
      const tLocCol = trailProg ? gl.getAttribLocation(trailProg, 'aCol') : -1;
      const tLocZone = trailProg ? gl.getAttribLocation(trailProg, 'aZone') : -1;
      const tuMvp = trailProg ? gl.getUniformLocation(trailProg, 'uMvp') : null;
      const tuSelZone = trailProg ? gl.getUniformLocation(trailProg, 'uSelectedZone') : null;
      const tuCloudBase = trailProg ? gl.getUniformLocation(trailProg, 'uCloudBase') : null;
      const tuCloudDensity = trailProg ? gl.getUniformLocation(trailProg, 'uCloudDensity') : null;

      const cLocPos = cloudProg ? gl.getAttribLocation(cloudProg, 'aPos') : -1;
      const cuMvp = cloudProg ? gl.getUniformLocation(cloudProg, 'uMvp') : null;
      const cuSliceY = cloudProg ? gl.getUniformLocation(cloudProg, 'uSliceY') : null;
      const cuDemTex = cloudProg ? gl.getUniformLocation(cloudProg, 'uDemTex') : null;
      const cuSliceH = cloudProg ? gl.getUniformLocation(cloudProg, 'uSliceH') : null;
      const cuSliceFrac = cloudProg ? gl.getUniformLocation(cloudProg, 'uSliceFrac') : null;
      const cuCloudDensity = cloudProg ? gl.getUniformLocation(cloudProg, 'uCloudDensity') : null;
      const cuTime = cloudProg ? gl.getUniformLocation(cloudProg, 'uTime') : null;
      const cuWindSpeed = cloudProg ? gl.getUniformLocation(cloudProg, 'uWindSpeed') : null;
      const cuThemeSlope = cloudProg ? gl.getUniformLocation(cloudProg, 'uThemeSlope') : null;
      const cuSimMode = cloudProg ? gl.getUniformLocation(cloudProg, 'uSimMode') : null;
      const cuWindDir = cloudProg ? gl.getUniformLocation(cloudProg, 'uWindDir') : null;

      gl.useProgram(prog);
      const lightArr = new Float32Array(16);
      (m3.resort_lights || []).slice(0, 8).forEach((lt, i) => {
        lightArr[i * 2] = lt.u;
        lightArr[i * 2 + 1] = lt.v;
      });
      gl.uniform2fv(uLights, lightArr);

      const depthNorm = Math.max(0.15, Math.min(1.0, Number(m.depth_top_cm || 30) / 55.0));
      const iceNorm = Math.max(0.0, Math.min(1.0, Number(cur.ice?.score || 0) / 100.0));
      const freezeM = Number(m.freezing_level_m ?? 0);
      const freezeNorm = (freezeM - minE) / spanE;
      gl.uniform1f(uDepthNorm, depthNorm);
      gl.uniform1f(uIceNorm, iceNorm);
      gl.uniform1f(uFreezeNorm, freezeNorm);

      // Animated weather targets (smoothly lerped whenever Time-Machine frame changes!)
      function frameCloudParams(fr) {
        const fogScore = Number(fr?.fog_top_score ?? cur.fog?.top_1700?.score ?? 0);
        const cbM = fr?.cloud_base_m ?? cur.fog?.cloud_base_m ?? null;
        const ctM = fr?.cloud_top_m ?? (cbM ? Math.min(2200, cbM + 360) : null);
        const dens = typeof fr?.cloud_density === 'number'
          ? fr.cloud_density
          : (fogScore >= 35 ? Math.max(0.24, Math.min(0.95, (fogScore - 26) / 62.0)) : 0.0);
        const has = Boolean(cbM && dens > 0.03 && cbM <= maxE + 90);
        const wDeg = Number(fr?.wind_dir_deg ?? m.wind_dir_deg ?? 270);
        const wRad = ((wDeg + 180) * Math.PI) / 180;
        const wSpd = Number(fr?.gust_top_kmh ?? m.day_max_gust_top_kmh ?? 18);
        return {
          baseNorm: has ? (cbM - minE) / spanE : 1.35,
          topNorm: has ? ((ctM || (cbM + 360)) - minE) / spanE : 1.65,
          density: has ? dens : 0.0,
          baseM: has ? cbM : null,
          wx: Math.sin(wRad),
          wz: -Math.cos(wRad),
          wSpd,
        };
      }
      const initW = frameCloudParams(getActiveFrame());
      let curCloudBase = initW.baseNorm, tgtCloudBase = initW.baseNorm;
      let curCloudTop = initW.topNorm, tgtCloudTop = initW.topNorm;
      let curCloudDensity = initW.density, tgtCloudDensity = initW.density;
      let curCloudBaseM = initW.baseM;
      let curWindX = initW.wx, tgtWindX = initW.wx;
      let curWindZ = initW.wz, tgtWindZ = initW.wz;
      let curWindSpd = initW.wSpd, tgtWindSpd = initW.wSpd;

      // Create interactive 3D-projected zone pins (click -> selects zone right inside 3D Hub!)
      const statusCol = (st) => st === 'good' ? 'var(--good)' : st === 'bad' ? 'var(--bad)' : st === 'milk' ? 'var(--fog)' : 'var(--warn)';
      const pinPriority = { blyznytsia: 1, zhandarm: 2, stih: 3, vershyna: 4, chaika: 5, oaza: 6, zhuravel: 7 };
      const zoneYawPresets = {
        zhandarm: 0.40,
        stih: 0.14,
        vershyna: 0.08,
        chaika: -0.02,
        oaza: -0.10,
        zhuravel: -0.18,
      };
      const pinNodes = [];
      function refreshPinBadges() {
        const slopeMap = Object.fromEntries(getLiveSlopes().map(s => [s.id, s]));
        for (const pn of pinNodes) {
          const sl = pn.zoneId ? slopeMap[pn.zoneId] : null;
          const dotCol = sl ? statusCol(sl.status) : 'var(--text)';
          const isAct = Boolean(pn.zoneId && pn.zoneId === STATE.selectedSlope);
          const inCloud = Boolean(curCloudBaseM && tgtCloudDensity > 0.14 && pn.elevM >= curCloudBaseM);
          pn.el.classList.toggle('active', isAct);
          pn.el.classList.toggle('in-cloud', inCloud);
          const dot1 = pn.el.querySelector('.m3d-chip .dot');
          const dot2 = pn.el.querySelector('.m3d-dot');
          const cld = pn.el.querySelector('.m3d-cloud-tag');
          if (dot1) dot1.style.background = dotCol;
          if (dot2) dot2.style.background = dotCol;
          if (cld) cld.style.display = inCloud ? '' : 'none';
          const w = pn.el.offsetWidth;
          const h = pn.el.offsetHeight;
          if (w > 0) pn.pw = w;
          if (h > 0) pn.ph = h;
        }
      }
      if (pinsHost) {
        pinsHost.innerHTML = '';
        const slopeMap = Object.fromEntries(getLiveSlopes().map(s => [s.id, s]));
        (m3.landmarks || []).forEach(lm => {
          const sl = lm.zone_id ? slopeMap[lm.zone_id] : null;
          const dotCol = sl ? statusCol(sl.status) : 'var(--text)';
          const labelTxt = sl ? (sl.landscape_short || lm.label) : lm.label;
          const btn = document.createElement(lm.zone_id ? 'button' : 'div');
          btn.className = `m3d-pin ${lm.zone_id ? '' : 'non-click'}`;
          if (lm.zone_id) {
            btn.type = 'button';
            btn.title = `${labelTxt} (${lm.elev_m} м)${sl ? ' · ' + sl.status_label : ''}`;
            btn.addEventListener('click', (ev) => { ev.stopPropagation(); selectHubZone(lm.zone_id, true); });
          }
          btn.innerHTML = `
            <span class="m3d-chip">
              <span class="dot" style="background:${dotCol};width:6px;height:6px;"></span>
              <span>${esc(labelTxt)}</span>
              <span class="m3d-elev num">${lm.elev_m}м</span>
              <span class="m3d-cloud-tag" style="display:none;" aria-hidden="true">☁</span>
            </span>
            <span class="m3d-stem"></span>
            <span class="m3d-dot" style="background:${dotCol};"></span>
          `;
          pinsHost.appendChild(btn);
          const wx = (lm.u - 0.5) * WORLD_W;
          const wz = (lm.v - 0.5) * WORLD_D;
          const wy = ((lm.elev_m - minE) / spanE) * WORLD_H;
          pinNodes.push({
            el: btn, id: lm.id, zoneId: lm.zone_id || null, elevM: lm.elev_m,
            prio: pinPriority[lm.id] ?? 99,
            wx, wy, wz, pw: btn.offsetWidth || 0, ph: btn.offsetHeight || 0
          });
        });
        refreshPinBadges();
      }

      let vbo = null, ibo = null, idxCount = 0;
      let trailVbo = null, trailVertCount = 0;
      let cloudVbo = null;
      let satTex = null, simTex = null, zoneTex = null, demTex = null;
      let simReady = 0.0, zoneReady = 0.0;
      let hGrid = null, hGridN = 0;
      let zoneMaskRaw = null, zoneMaskW = 0, zoneMaskH = 0;
      let selectedZoneIdx = _zoneIndexOf(STATE.selectedSlope);
      let simModeVal = STATE.heroSimMode === 'snow' ? 1.0 : STATE.heroSimMode === 'wind' ? 2.0 : STATE.heroSimMode === 'cloud' ? 3.0 : 0.0;
      let ready = false, paused = false, destroyed = false, rafId = null;
      let cssW = 1, cssH = 1, safeTopY = 104, safeBotY = 440;
      let lastMvp = null;
      const initYaw = (window.innerWidth < 960) ? 0.28 : 0.14;
      let yaw = initYaw, targetYaw = initYaw;
      let pitch = 0.30, targetPitch = 0.30;
      let themeBlend = STATE.theme === 'slope' ? 1.0 : 0.0;
      let scrubNorm = -1.0;
      const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const startTime = performance.now();

      function sampleDEM(u, v) {
        if (!hGrid || hGridN < 2) return 0.5;
        const cu = Math.max(0, Math.min(1, u)) * (hGridN - 1);
        const cv = Math.max(0, Math.min(1, v)) * (hGridN - 1);
        const x0 = Math.floor(cu), y0 = Math.floor(cv);
        const x1 = Math.min(hGridN - 1, x0 + 1), y1 = Math.min(hGridN - 1, y0 + 1);
        const fx = cu - x0, fy = cv - y0;
        const h00 = hGrid[y0 * hGridN + x0];
        const h10 = hGrid[y0 * hGridN + x1];
        const h01 = hGrid[y1 * hGridN + x0];
        const h11 = hGrid[y1 * hGridN + x1];
        return (h00 * (1 - fx) + h10 * fx) * (1 - fy) + (h01 * (1 - fx) + h11 * fx) * fy;
      }

      function rebuildTrailBuffer() {
        if (!trailProg || !hGrid) return;
        const rawGeo = window.__GEO__ || {};
        const trailMap = Object.fromEntries(getLiveTrails().map(t => [t.id, t]));
        const lonSpan = Math.max(1e-6, bb.lon_max - bb.lon_min);
        const latSpan = Math.max(1e-6, bb.lat_max - bb.lat_min);
        const pts = [];

        const pushLine = (coords, rgb, zIdx, yOff) => {
          if (!Array.isArray(coords) || coords.length < 2) return;
          for (let i = 0; i < coords.length - 1; i++) {
            const c0 = coords[i], c1 = coords[i + 1];
            const u0 = (c0[0] - bb.lon_min) / lonSpan;
            const v0 = (bb.lat_max - c0[1]) / latSpan;
            const u1 = (c1[0] - bb.lon_min) / lonSpan;
            const v1 = (bb.lat_max - c1[1]) / latSpan;
            if (u0 < 0 || u0 > 1 || v0 < 0 || v0 > 1 || u1 < 0 || u1 > 1 || v1 < 0 || v1 > 1) continue;
            const x0 = (u0 - 0.5) * WORLD_W, z0 = (v0 - 0.5) * WORLD_D, y0 = sampleDEM(u0, v0) * WORLD_H + yOff;
            const x1 = (u1 - 0.5) * WORLD_W, z1 = (v1 - 0.5) * WORLD_D, y1 = sampleDEM(u1, v1) * WORLD_H + yOff;
            pts.push(x0, y0, z0, rgb[0], rgb[1], rgb[2], zIdx);
            pts.push(x1, y1, z1, rgb[0], rgb[1], rgb[2], zIdx);
          }
        };

        (rawGeo.pistes?.features || []).forEach(f => {
          const tid = f.properties?.trail_id;
          const tr = trailMap[tid];
          const zid = tr?.zone_id || f.properties?.zone_id || 'stih';
          const zIdx = _zoneIndexOf(zid);
          const hex = tr?.color_snow || '#E3B15A';
          const rgb = _hexToRgb01(hex);
          const geom = f.geometry;
          if (!geom) return;
          if (geom.type === 'LineString') pushLine(geom.coordinates, rgb, zIdx, 0.013);
          else if (geom.type === 'MultiLineString') (geom.coordinates || []).forEach(part => pushLine(part, rgb, zIdx, 0.013));
        });

        (rawGeo.lifts?.features || []).forEach(f => {
          const geom = f.geometry;
          if (!geom) return;
          const rgb = [0.92, 0.94, 0.96];
          if (geom.type === 'LineString') pushLine(geom.coordinates, rgb, 0.0, 0.018);
          else if (geom.type === 'MultiLineString') (geom.coordinates || []).forEach(part => pushLine(part, rgb, 0.0, 0.018));
        });

        // Smooth 3D draped vector boundaries for the 6 landscape zones (zero jagged pixel edges!)
        (rawGeo.zones?.features || []).forEach(f => {
          const zid = f.properties?.zone_id;
          const zIdx = _zoneIndexOf(zid);
          if (!zIdx) return;
          const ring = f.geometry?.coordinates?.[0];
          if (!Array.isArray(ring) || ring.length < 3) return;
          const dense = [];
          for (let i = 0; i < ring.length - 1; i++) {
            const a = ring[i], b = ring[i + 1];
            const sub = 6;
            for (let s = 0; s < sub; s++) {
              const frac = s / sub;
              dense.push([a[0] + (b[0] - a[0]) * frac, a[1] + (b[1] - a[1]) * frac]);
            }
          }
          dense.push(ring[ring.length - 1]);
          pushLine(dense, [0.45, 0.90, 1.0], 10.0 + zIdx, 0.015);
        });

        if (!trailVbo) trailVbo = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, trailVbo);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pts), gl.DYNAMIC_DRAW);
        trailVertCount = pts.length / 7;
      }

      function pickZoneAtClient(clientX, clientY) {
        if (!lastMvp || !hGrid || !zoneMaskRaw) return null;
        const rect = canvas.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return null;
        const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
        const ndcY = 1 - ((clientY - rect.top) / rect.height) * 2;
        const inv = _m4Invert(lastMvp);
        if (!inv) return null;
        const unproj = (z) => {
          const x = inv[0]*ndcX + inv[4]*ndcY + inv[8]*z + inv[12];
          const y = inv[1]*ndcX + inv[5]*ndcY + inv[9]*z + inv[13];
          const zz = inv[2]*ndcX + inv[6]*ndcY + inv[10]*z + inv[14];
          const w = inv[3]*ndcX + inv[7]*ndcY + inv[11]*z + inv[15];
          return w ? [x/w, y/w, zz/w] : null;
        };
        const pNear = unproj(-1), pFar = unproj(1);
        if (!pNear || !pFar) return null;
        const dx = pFar[0] - pNear[0], dy = pFar[1] - pNear[1], dz = pFar[2] - pNear[2];
        const steps = 72;
        let prevT = 0;
        let hitU = -1, hitV = -1;
        for (let i = 1; i <= steps; i++) {
          const t = i / steps;
          const px = pNear[0] + dx * t;
          const py = pNear[1] + dy * t;
          const pz = pNear[2] + dz * t;
          const u = px / WORLD_W + 0.5;
          const v = pz / WORLD_D + 0.5;
          if (u >= 0.02 && u <= 0.98 && v >= 0.02 && v <= 0.98) {
            const th = sampleDEM(u, v) * WORLD_H;
            if (py <= th) {
              // Binary refine intersection
              let lo = prevT, hi = t;
              for (let k = 0; k < 6; k++) {
                const mid = (lo + hi) * 0.5;
                const mx = pNear[0] + dx * mid, my = pNear[1] + dy * mid, mz = pNear[2] + dz * mid;
                const mu = mx / WORLD_W + 0.5, mv = mz / WORLD_D + 0.5;
                if (my <= sampleDEM(mu, mv) * WORLD_H) hi = mid;
                else lo = mid;
              }
              const fx = pNear[0] + dx * hi, fz = pNear[2] + dz * hi;
              hitU = fx / WORLD_W + 0.5;
              hitV = fz / WORLD_D + 0.5;
              break;
            }
          }
          prevT = t;
        }
        if (hitU < 0 || hitV < 0) return null;
        const zx = Math.max(0, Math.min(zoneMaskW - 1, Math.round(hitU * (zoneMaskW - 1))));
        const zy = Math.max(0, Math.min(zoneMaskH - 1, Math.round(hitV * (zoneMaskH - 1))));
        const rVal = zoneMaskRaw[(zy * zoneMaskW + zx) * 4];
        const zIdx = Math.round(rVal / 40);
        if (zIdx >= 1 && zIdx <= HUB_ZONE_ORDER.length) return HUB_ZONE_ORDER[zIdx - 1];
        return null;
      }

      function resize() {
        const rect = stageEl.getBoundingClientRect();
        const dpr = Math.min(window.devicePixelRatio || 1, 1.75);
        cssW = Math.max(1, rect.width);
        cssH = Math.max(1, rect.height);
        canvas.width = Math.round(cssW * dpr);
        canvas.height = Math.round(cssH * dpr);
        gl.viewport(0, 0, canvas.width, canvas.height);
        const topEl = stageEl.querySelector('.hero-top');
        const isDesk = window.innerWidth >= 960;
        if (topEl) safeTopY = Math.round(topEl.getBoundingClientRect().bottom - rect.top) + 4;
        safeBotY = isDesk ? Math.round(cssH - 112) : Math.round(cssH - 46);
        for (const pn of pinNodes) {
          const w = pn.el.offsetWidth;
          const h = pn.el.offsetHeight;
          if (w > 0) pn.pw = w;
          if (h > 0) pn.ph = h;
        }
      }
      resize();
      window.addEventListener('resize', resize);

      // Orbit drag + click-on-mountain zone picking
      let dragActive = false, lastX = 0, lastY = 0, downX = 0, downY = 0, movedDist = 0;
      canvas.addEventListener('pointerdown', (ev) => {
        if (STATE.heroViewMode !== '3d') return;
        dragActive = true;
        downX = lastX = ev.clientX;
        downY = lastY = ev.clientY;
        movedDist = 0;
        canvas.classList.add('dragging');
        document.getElementById('hero3dHint')?.classList.add('gone');
      });
      window.addEventListener('pointermove', (ev) => {
        if (!dragActive) return;
        const dx = ev.clientX - lastX;
        const dy = ev.clientY - lastY;
        movedDist += Math.hypot(dx, dy);
        lastX = ev.clientX;
        lastY = ev.clientY;
        targetYaw = Math.max(-0.55, Math.min(0.88, targetYaw - dx * 0.0045));
        targetPitch = Math.max(0.20, Math.min(0.56, targetPitch + dy * 0.0022));
      });
      const stopDrag = (ev) => {
        if (!dragActive) return;
        dragActive = false;
        canvas.classList.remove('dragging');
        if (ev && ev.type === 'pointerup' && movedDist < 7) {
          const picked = pickZoneAtClient(ev.clientX, ev.clientY);
          if (picked) selectHubZone(picked, true);
        }
      };
      window.addEventListener('pointerup', stopDrag);
      window.addEventListener('pointercancel', stopDrag);

      function renderFrame(now) {
        if (destroyed || paused || !ready) { rafId = null; return; }
        const t = (now - startTime) * 0.001;
        const idleSway = reducedMotion ? 0 : Math.sin(t * 0.24) * 0.032;
        yaw += (targetYaw + idleSway - yaw) * 0.08;
        pitch += (targetPitch - pitch) * 0.08;
        const goalTheme = STATE.theme === 'slope' ? 1.0 : 0.0;
        themeBlend += (goalTheme - themeBlend) * 0.14;

        // Smooth animated transitions for 3D cloud deck & wind when scrubbing Time-Machine!
        curCloudBase += (tgtCloudBase - curCloudBase) * 0.09;
        curCloudTop += (tgtCloudTop - curCloudTop) * 0.09;
        curCloudDensity += (tgtCloudDensity - curCloudDensity) * 0.09;
        curWindX += (tgtWindX - curWindX) * 0.08;
        curWindZ += (tgtWindZ - curWindZ) * 0.08;
        curWindSpd += (tgtWindSpd - curWindSpd) * 0.08;

        const aspect = cssW / Math.max(1, cssH);
        const isDesk = window.innerWidth >= 960;
        const fovy = (isDesk ? 38 : (aspect < 0.95 ? 46 : 41)) * Math.PI / 180;
        const dist = isDesk ? 4.55 : (aspect < 0.95 ? 5.10 : 4.65);
        const target = [-0.14, isDesk ? 0.27 : 0.30, 0.02];
        const eye = [
          target[0] + Math.cos(yaw) * Math.cos(pitch) * dist,
          target[1] + Math.sin(pitch) * dist + 0.12,
          target[2] - Math.sin(yaw) * Math.cos(pitch) * dist,
        ];

        const proj = _m4Perspective(fovy, aspect, 0.1, 30.0);
        if (isDesk) {
          // Shift mountain elegantly to the right of the 372px left Command Rail!
          proj[8] -= 0.21;
          proj[9] += 0.03;
        } else {
          proj[9] += 0.04;
        }
        const view = _m4LookAt(eye, target, [0, 1, 0]);
        const mvp = _m4Mul(proj, view);
        lastMvp = mvp;

        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.enable(gl.DEPTH_TEST);
        gl.depthMask(true);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

        /* ---- DRAW PASS 1: 3D TERRAIN ---- */
        gl.useProgram(prog);
        gl.uniformMatrix4fv(uMvp, false, mvp);
        gl.uniform1f(uTime, reducedMotion ? 0 : t);
        gl.uniform1f(uThemeSlope, themeBlend);
        gl.uniform1f(uScrubNorm, scrubNorm);
        gl.uniform3f(uCamPos, eye[0], eye[1], eye[2]);
        gl.uniform1f(uCloudBase, curCloudBase);
        gl.uniform1f(uCloudTop, curCloudTop);
        gl.uniform1f(uCloudDensity, curCloudDensity);
        gl.uniform1f(uWindSpeed, curWindSpd);
        gl.uniform2f(uWindDir, curWindX, curWindZ);
        gl.uniform1f(uSimReady, simReady);
        gl.uniform1f(uZoneReady, zoneReady);
        gl.uniform1f(uSelectedZone, selectedZoneIdx);
        gl.uniform1f(uSimMode, simModeVal);

        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, satTex);
        gl.uniform1i(uSat, 0);
        if (simTex) {
          gl.activeTexture(gl.TEXTURE1);
          gl.bindTexture(gl.TEXTURE_2D, simTex);
          gl.uniform1i(uSimTex, 1);
        }
        if (zoneTex) {
          gl.activeTexture(gl.TEXTURE2);
          gl.bindTexture(gl.TEXTURE_2D, zoneTex);
          gl.uniform1i(uZoneTex, 2);
        }

        gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
        const stride = 10 * 4;
        gl.enableVertexAttribArray(locPos);
        gl.vertexAttribPointer(locPos, 3, gl.FLOAT, false, stride, 0);
        gl.enableVertexAttribArray(locNorm);
        gl.vertexAttribPointer(locNorm, 3, gl.FLOAT, false, stride, 12);
        gl.enableVertexAttribArray(locUv);
        gl.vertexAttribPointer(locUv, 2, gl.FLOAT, false, stride, 24);
        gl.enableVertexAttribArray(locMeta);
        gl.vertexAttribPointer(locMeta, 2, gl.FLOAT, false, stride, 32);

        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
        gl.drawElements(gl.TRIANGLES, idxCount, gl.UNSIGNED_SHORT, 0);

        gl.disableVertexAttribArray(locPos);
        gl.disableVertexAttribArray(locNorm);
        gl.disableVertexAttribArray(locUv);
        gl.disableVertexAttribArray(locMeta);

        /* ---- DRAW PASS 2: 3D SKI TRAILS & LIFTS ---- */
        if (trailProg && trailVbo && trailVertCount > 0) {
          gl.useProgram(trailProg);
          gl.uniformMatrix4fv(tuMvp, false, mvp);
          gl.uniform1f(tuSelZone, selectedZoneIdx);
          gl.uniform1f(tuCloudBase, curCloudBase);
          gl.uniform1f(tuCloudDensity, curCloudDensity);
          gl.bindBuffer(gl.ARRAY_BUFFER, trailVbo);
          const tStride = 7 * 4;
          gl.enableVertexAttribArray(tLocPos);
          gl.vertexAttribPointer(tLocPos, 3, gl.FLOAT, false, tStride, 0);
          gl.enableVertexAttribArray(tLocCol);
          gl.vertexAttribPointer(tLocCol, 3, gl.FLOAT, false, tStride, 12);
          gl.enableVertexAttribArray(tLocZone);
          gl.vertexAttribPointer(tLocZone, 1, gl.FLOAT, false, tStride, 24);
          gl.drawArrays(gl.LINES, 0, trailVertCount);
          gl.disableVertexAttribArray(tLocPos);
          gl.disableVertexAttribArray(tLocCol);
          gl.disableVertexAttribArray(tLocZone);
        }

        /* ---- DRAW PASS 3: VOLUMETRIC 7-SLICE 3D CLOUD / FOG DECK ---- */
        if (cloudProg && cloudVbo && demTex && curCloudDensity > 0.02 && curCloudBase < 1.18) {
          gl.useProgram(cloudProg);
          gl.depthMask(false);
          gl.uniformMatrix4fv(cuMvp, false, mvp);
          gl.uniform1f(cuCloudDensity, curCloudDensity);
          gl.uniform1f(cuTime, reducedMotion ? 0 : t);
          gl.uniform1f(cuWindSpeed, curWindSpd);
          gl.uniform1f(cuThemeSlope, themeBlend);
          gl.uniform1f(cuSimMode, simModeVal);
          gl.uniform2f(cuWindDir, curWindX, curWindZ);
          gl.activeTexture(gl.TEXTURE3);
          gl.bindTexture(gl.TEXTURE_2D, demTex);
          gl.uniform1i(cuDemTex, 3);

          gl.bindBuffer(gl.ARRAY_BUFFER, cloudVbo);
          gl.enableVertexAttribArray(cLocPos);
          gl.vertexAttribPointer(cLocPos, 2, gl.FLOAT, false, 0, 0);

          const SLICES = 11;
          const loH = Math.max(0.18, curCloudBase);
          const hiH = Math.max(loH + 0.16, Math.min(1.24, curCloudTop));
          for (let s = 0; s < SLICES; s++) {
            const frac = SLICES > 1 ? s / (SLICES - 1) : 0.5;
            const sh = loH + (hiH - loH) * frac;
            gl.uniform1f(cuSliceH, sh);
            gl.uniform1f(cuSliceY, sh * WORLD_H);
            gl.uniform1f(cuSliceFrac, frac);
            gl.drawArrays(gl.TRIANGLES, 0, 6);
          }
          gl.disableVertexAttribArray(cLocPos);
          gl.depthMask(true);
        }

        /* ---- PROJECT 3D LANDMARK / ZONE PINS (selected zone always has top priority!) ---- */
        const marginL = isDesk ? 404 : 10;
        const marginR = isDesk ? 78 : 56;
        const placed = [];
        const rectsHit = (a, b, padX, padY) =>
          !(a[1] + padX < b[0] || b[1] + padX < a[0] || a[3] + padY < b[2] || b[3] + padY < a[2]);
        const orderedPins = pinNodes.slice().sort((a, b) => {
          const pa = (a.zoneId && a.zoneId === STATE.selectedSlope) ? 0 : a.prio;
          const pb = (b.zoneId && b.zoneId === STATE.selectedSlope) ? 0 : b.prio;
          return pa - pb;
        });
        for (const pn of orderedPins) {
          const cx = mvp[0] * pn.wx + mvp[4] * pn.wy + mvp[8] * pn.wz + mvp[12];
          const cy = mvp[1] * pn.wx + mvp[5] * pn.wy + mvp[9] * pn.wz + mvp[13];
          const cw = mvp[3] * pn.wx + mvp[7] * pn.wy + mvp[11] * pn.wz + mvp[15];
          if (cw > 0.1) {
            const sx = ((cx / cw) * 0.5 + 0.5) * cssW;
            const sy = (0.5 - (cy / cw) * 0.5) * cssH;
            const pw = pn.pw || pn.el.offsetWidth || 96;
            const ph = pn.ph || pn.el.offsetHeight || 34;
            const halfW = pw * 0.5;
            let visible = (sx - halfW) >= marginL
              && (sx + halfW) <= (cssW - marginR)
              && (sy - ph) >= safeTopY
              && sy <= safeBotY;
            if (visible) {
              const chipBox = [sx - halfW, sx + halfW, sy - ph, sy - 14];
              const stemBox = [sx - 7, sx + 7, sy - 14, sy + 2];
              for (const p of placed) {
                if (
                  rectsHit(chipBox, p.chip, 5, 3) ||
                  rectsHit(chipBox, p.stem, 3, 2) ||
                  rectsHit(stemBox, p.chip, 3, 2)
                ) {
                  visible = false;
                  break;
                }
              }
              if (visible) placed.push({ chip: chipBox, stem: stemBox });
            }
            pn.el.style.opacity = visible ? '1' : '0';
            pn.el.style.pointerEvents = visible ? '' : 'none';
            pn.el.style.transform = `translate3d(${sx.toFixed(1)}px, ${sy.toFixed(1)}px, 0) translate(-50%, -100%)`;
          } else {
            pn.el.style.opacity = '0';
            pn.el.style.pointerEvents = 'none';
          }
        }

        rafId = requestAnimationFrame(renderFrame);
      }

      const loadImg = (url) => new Promise((res, rej) => {
        const im = new Image();
        im.onload = () => res(im);
        im.onerror = rej;
        im.src = url;
      });

      Promise.all([loadImg(m3.dem_url), loadImg(m3.sat_url)]).then(([demImg, satImg]) => {
        if (destroyed) return;
        const dw = demImg.width, dh = demImg.height;
        const tmp = document.createElement('canvas');
        tmp.width = dw; tmp.height = dh;
        const tctx = tmp.getContext('2d');
        tctx.drawImage(demImg, 0, 0);
        const raw = tctx.getImageData(0, 0, dw, dh).data;

        const GRID = 176;
        hGridN = GRID;
        hGrid = new Float32Array(GRID * GRID);
        const fGrid = new Float32Array(GRID * GRID);
        for (let j = 0; j < GRID; j++) {
          const sy = Math.min(dh - 1, Math.round((j / (GRID - 1)) * (dh - 1)));
          for (let i = 0; i < GRID; i++) {
            const sx = Math.min(dw - 1, Math.round((i / (GRID - 1)) * (dw - 1)));
            const o = (sy * dw + sx) * 4;
            hGrid[j * GRID + i] = (raw[o] * 256 + raw[o + 1]) / 65535.0;
            fGrid[j * GRID + i] = raw[o + 2] / 255.0;
          }
        }

        const verts = new Float32Array(GRID * GRID * 10);
        const dxW = WORLD_W / (GRID - 1);
        const dzW = WORLD_D / (GRID - 1);
        for (let j = 0; j < GRID; j++) {
          const v = j / (GRID - 1);
          for (let i = 0; i < GRID; i++) {
            const u = i / (GRID - 1);
            const idx = j * GRID + i;
            const h = hGrid[idx];
            const hL = hGrid[j * GRID + Math.max(0, i - 1)] * WORLD_H;
            const hR = hGrid[j * GRID + Math.min(GRID - 1, i + 1)] * WORLD_H;
            const hU = hGrid[Math.max(0, j - 1) * GRID + i] * WORLD_H;
            const hD = hGrid[Math.min(GRID - 1, j + 1) * GRID + i] * WORLD_H;
            let nx = (hL - hR) / (2 * dxW);
            let ny = 1.0;
            let nz = (hU - hD) / (2 * dzW);
            const nl = Math.hypot(nx, ny, nz) || 1;
            nx /= nl; ny /= nl; nz /= nl;

            const o = idx * 10;
            verts[o + 0] = (u - 0.5) * WORLD_W;
            verts[o + 1] = h * WORLD_H;
            verts[o + 2] = (v - 0.5) * WORLD_D;
            verts[o + 3] = nx;
            verts[o + 4] = ny;
            verts[o + 5] = nz;
            verts[o + 6] = u;
            verts[o + 7] = v;
            verts[o + 8] = h;
            verts[o + 9] = fGrid[idx];
          }
        }

        const indices = new Uint16Array((GRID - 1) * (GRID - 1) * 6);
        let p = 0;
        for (let j = 0; j < GRID - 1; j++) {
          for (let i = 0; i < GRID - 1; i++) {
            const a = j * GRID + i;
            const b = a + 1;
            const c = a + GRID;
            const d = c + 1;
            indices[p++] = a; indices[p++] = c; indices[p++] = b;
            indices[p++] = b; indices[p++] = c; indices[p++] = d;
          }
        }
        idxCount = indices.length;

        vbo = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
        gl.bufferData(gl.ARRAY_BUFFER, verts, gl.STATIC_DRAW);

        ibo = gl.createBuffer();
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);

        // Cloud quad buffer (-1..1 in XZ)
        if (cloudProg) {
          cloudVbo = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, cloudVbo);
          gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([
            -1, -1,  1, -1,  -1, 1,
             1, -1,  1,  1,  -1, 1,
          ]), gl.STATIC_DRAW);
        }

        // Upload DEM texture with NEAREST so 16-bit R*256+G height never interpolates byte wrap!
        demTex = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, demTex);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, demImg);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);

        satTex = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, satTex);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, satImg);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.generateMipmap(gl.TEXTURE_2D);

        // Build 3D draped ski trails + lifts right on top of hGrid!
        rebuildTrailBuffer();

        // Load terrain simulation RGBA texture
        loadImg('./mountain/sim_now.png').then(simImg => {
          if (destroyed) return;
          simTex = gl.createTexture();
          gl.bindTexture(gl.TEXTURE_2D, simTex);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, simImg);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
          simReady = 1.0;
        }).catch(() => { simReady = 0.0; });

        // Load 6-zone lookup + outline mask (NEAREST for crisp zone IDs + CPU raycast picking)
        loadImg('./mountain/zones_mask.png').then(zImg => {
          if (destroyed) return;
          zoneTex = gl.createTexture();
          gl.bindTexture(gl.TEXTURE_2D, zoneTex);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, zImg);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
          zoneReady = 1.0;
          try {
            const zc = document.createElement('canvas');
            zc.width = zImg.width; zc.height = zImg.height;
            const zctx = zc.getContext('2d');
            zctx.drawImage(zImg, 0, 0);
            zoneMaskRaw = zctx.getImageData(0, 0, zc.width, zc.height).data;
            zoneMaskW = zc.width;
            zoneMaskH = zc.height;
          } catch (_) {}
        }).catch(() => { zoneReady = 0.0; });

        ready = true;
        if (!paused) rafId = requestAnimationFrame(renderFrame);
      }).catch(() => {
        setHeroViewMode('photo');
      });

      const obs = new IntersectionObserver(entries => {
        const vis = Boolean(entries[0]?.isIntersecting) && !document.hidden && STATE.heroViewMode === '3d' && !STATE.satMapOpen;
        paused = !vis;
        if (!paused && ready && !rafId) rafId = requestAnimationFrame(renderFrame);
      }, { threshold: 0.04 });
      obs.observe(stageEl);

      const onVis = () => {
        paused = document.hidden || STATE.heroViewMode !== '3d' || STATE.satMapOpen;
        if (!paused && ready && !rafId) rafId = requestAnimationFrame(renderFrame);
      };
      document.addEventListener('visibilitychange', onVis);

      hero3dApi = {
        setPaused(pVal) {
          paused = Boolean(pVal) || document.hidden || STATE.satMapOpen;
          if (!paused && ready && !rafId) rafId = requestAnimationFrame(renderFrame);
        },
        setScrubNorm(v) { scrubNorm = v; },
        setSimMode(mode) {
          simModeVal = mode === 'snow' ? 1.0 : mode === 'wind' ? 2.0 : mode === 'cloud' ? 3.0 : 0.0;
        },
        setSelectedZone(zoneId, flyTo = true) {
          selectedZoneIdx = _zoneIndexOf(zoneId);
          if (flyTo && typeof zoneYawPresets[zoneId] === 'number') {
            targetYaw = zoneYawPresets[zoneId];
          }
          refreshPinBadges();
        },
        setTimeFrame(fr) {
          const wp = frameCloudParams(fr);
          tgtCloudBase = wp.baseNorm;
          tgtCloudTop = wp.topNorm;
          tgtCloudDensity = wp.density;
          curCloudBaseM = wp.baseM;
          tgtWindX = wp.wx;
          tgtWindZ = wp.wz;
          tgtWindSpd = wp.wSpd;
          rebuildTrailBuffer();
          refreshPinBadges();
        },
        orbitBy(dyaw) { targetYaw = Math.max(-0.55, Math.min(0.88, targetYaw + dyaw)); },
        destroy() {
          destroyed = true;
          if (rafId) cancelAnimationFrame(rafId);
          obs.disconnect();
          window.removeEventListener('resize', resize);
          document.removeEventListener('visibilitychange', onVis);
        }
      };
    }

    function applyTheme() {
      const isSlope = STATE.theme === 'slope';
      document.body.dataset.theme = isSlope ? 'slope' : 'night';
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta) meta.setAttribute('content', isSlope ? '#F2F4F5' : '#0B0F14');
      const btn = document.getElementById('themeToggleBtn');
      if (btn) {
        btn.innerHTML = isSlope ? ICONS.moon : ICONS.sun;
        const lbl = isSlope ? 'Нічна альпійська тема' : 'Режим «На схилі» (високий контраст на сонці)';
        btn.setAttribute('title', lbl);
        btn.setAttribute('aria-label', lbl);
      }
      // Update SVG ridge mountain fill gradient colors cleanly via data-theme CSS
      if (STATE.chartOpen) renderChart(STATE.chartMode);
    }

    function toggleSlopeTheme() {
      STATE.theme = STATE.theme === 'slope' ? 'night' : 'slope';
      localStorage.setItem('drago_theme', STATE.theme);
      applyTheme();
      showToast(STATE.theme === 'slope' ? 'Режим «На схилі» · контраст для сонця' : 'Нічна альпійська тема');
    }

    function jumpToMapSlope(zoneId) {
      if (!zoneId) return;
      selectHubZone(zoneId, true);
      document.getElementById('sec-hero')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    function openSatMap(zoneId = null, trailId = null) {
      const sec = document.getElementById('sec-map');
      if (!sec) return;
      STATE.satMapOpen = true;
      sec.classList.add('open');
      document.body.style.overflow = 'hidden';
      if (hero3dApi) hero3dApi.setPaused(true);
      if (zoneId) STATE.selectedSlope = zoneId;
      if (!mapInstance) {
        requestAnimationFrame(() => {
          init3DMap();
          setTimeout(() => {
            if (trailId) selectTrail(trailId, true, window.innerWidth >= 960);
            else selectSlope(zoneId || STATE.selectedSlope, true);
            if (mapInstance) { try { mapInstance.resize(); } catch (_) {} }
          }, 180);
        });
      } else {
        requestAnimationFrame(() => {
          try { mapInstance.resize(); } catch (_) {}
          if (trailId) selectTrail(trailId, true, window.innerWidth >= 960);
          else selectSlope(zoneId || STATE.selectedSlope, true);
        });
      }
    }

    function closeSatMap() {
      const sec = document.getElementById('sec-map');
      if (!sec || !STATE.satMapOpen) return;
      stopTrailFlythrough();
      closeLayersPop();
      STATE.satMapOpen = false;
      sec.classList.remove('open');
      document.body.style.overflow = '';
      if (hero3dApi && STATE.heroViewMode === '3d') hero3dApi.setPaused(false);
    }

    function selectHubZone(zoneId, fly = true, forcedSector = null) {
      if (!zoneId) return;
      selectSlope(zoneId, Boolean(mapInstance && STATE.satMapOpen), forcedSector);
      if (hero3dApi && hero3dApi.setSelectedZone) hero3dApi.setSelectedZone(zoneId, fly);
      renderHubZonesGrid();
      renderHubZoneInspector();
    }

    function _zoneCloudState(fr, elevM) {
      const cb = fr?.cloud_base_m;
      const dens = Number(fr?.cloud_density ?? 0);
      if (!cb || dens < 0.14) return 'clear';
      if (elevM >= cb + 35) return 'covered';
      if (elevM >= cb - 55) return 'partial';
      return 'clear';
    }

    function updateHubCloudReadout(fr) {
      const activeFr = fr || getActiveFrame() || window.__REPORT__.current?.cloud_deck || {};
      const statusTxt = activeFr.cloud_status_ua
        || (activeFr.cloud_base_m ? `Хмара від ${activeFr.cloud_base_m} м` : 'Хребет відкритий · хмар на схилах немає');
      const trendTxt = activeFr.cloud_trend_ua || '';
      const timeLbl = activeFr.label ? `${activeFr.label} · ` : '';

      const stEl = document.getElementById('hubCloudStatus');
      const trEl = document.getElementById('hubCloudTrend');
      const stageBadge = document.getElementById('hubStageCloudBadge');
      if (stEl) stEl.textContent = `${timeLbl}${statusTxt}`;
      if (trEl) trEl.textContent = trendTxt;
      if (stageBadge) {
        const pct = Number(activeFr.cloud_coverage_pct || 0);
        const icon = pct >= 15 ? '☁' : '☀';
        stageBadge.innerHTML = `<span>${icon}</span><span>${esc(statusTxt)}</span>`;
      }
      updateAltElevatorCloud(activeFr);
    }

    function renderHubZonesGrid() {
      const host = document.getElementById('hubZonesGrid');
      if (!host) return;
      const slopeMap = Object.fromEntries(getLiveSlopes().map(s => [s.id, s]));
      const pieZones = window.__REPORT__.snow_pie?.zone_profiles || {};
      const simZones = window.__REPORT__.terrain_sim?.zones || {};
      const fr = getActiveFrame();
      const statusDot = (st) => st === 'good' || st === 'ok' ? 'dot-good' : st === 'bad' ? 'dot-bad' : st === 'milk' ? 'dot-fog' : 'dot-warn';

      host.innerHTML = HUB_ZONE_ORDER.map(zid => {
        const s = slopeMap[zid];
        if (!s) return '';
        const zp = pieZones[zid];
        const sz = simZones[zid];
        const elev = Number(zp?.elev_m || sz?.elev_m || 1500);
        const depth = Math.round(Number(zp?.total_cm || sz?.sim_depth_cm || 30));
        const cld = _zoneCloudState(fr, elev);
        const cldIcon = cld === 'covered' ? '☁' : cld === 'partial' ? '⛅' : '';
        const isAct = zid === STATE.selectedSlope;
        const shortLbl = s.landscape_short || s.short_name || zid;
        return `
          <button type="button" class="hz-btn ${isAct ? 'active' : ''}" data-hzone="${esc(zid)}" onclick="selectHubZone('${esc(zid)}', true)">
            <div class="hz-top">
              <span style="display:inline-flex;align-items:center;gap:4px;min-width:0;">
                <span class="dot ${statusDot(s.status)}" style="width:6px;height:6px;flex-shrink:0;"></span>
                <span class="hz-name">${esc(shortLbl)}</span>
              </span>
              ${cldIcon ? `<span style="font-size:10px;opacity:0.88;">${cldIcon}</span>` : ''}
            </div>
            <div class="hz-sub num">~${depth} см · ${elev}м</div>
          </button>
        `;
      }).join('');
    }

    function _snowTextureSpec(sz, zp, dispIce) {
      const lbl = String(sz?.sim_surface_label || 'Щільний сніг');
      const wd = Number(sz?.sim_wind_delta_cm || 0);
      const hasCrust = Boolean(zp?.has_buried_crust);
      if (/мокр|каш|важк/i.test(lbl)) {
        return {
          cls: 'tex-wet',
          badge: '💧 Мокрий',
          title: lbl,
          feel: 'Вологий, повільніше котить — краще тримати швидкість на пологих ділянках',
        };
      }
      if (dispIce >= 52 || /скорин|лід|тверд|здут/i.test(lbl)) {
        return {
          cls: 'tex-crust',
          badge: wd <= -2 ? '〰 Заструги' : '◈ Твердо',
          title: lbl,
          feel: wd <= -2
            ? 'Вітер вибив хвилі й оголив тверду підкладку — потрібні гострі канти'
            : (hasCrust ? 'Зверху тонкий шар, під ним жорстка скоринка — кант має тримати' : 'Жорстка поверхня, високий ризик прослизання на крутяках'),
        };
      }
      if (wd >= 2 || /м’як|свіж|пух|надув/i.test(lbl)) {
        return {
          cls: 'tex-powder',
          badge: wd >= 2 ? '✦ Надув' : '✦ М’яко',
          title: lbl,
          feel: wd >= 2
            ? `Вітер наніс +${wd.toFixed(0)} см свіжого снігу — м’який хід і комфортний кант`
            : 'Приємний м’який верхній шар із живим зчепленням під кантом',
        };
      }
      return {
        cls: 'tex-packed',
        badge: '▤ Щільний',
        title: lbl,
        feel: hasCrust
          ? 'Рівний щільний сніг зверху, але глибше є давня скоринка'
          : 'Передбачуваний рівний сніг — стабільно тримає дугу на будь-якій швидкості',
      };
    }

    function renderHubZoneInspector() {
      const host = document.getElementById('hubZoneInspector');
      if (!host) return;
      const slopes = getLiveSlopes();
      const s = slopes.find(x => x.id === STATE.selectedSlope) || slopes[0];
      if (!s) return;

      const fr = getActiveFrame();
      const timeTag = fr && STATE.frameIdx > 0 ? ` · ${fr.label}` : '';
      const sectors = s.sectors || {};
      const activeSecKey = (STATE.selectedSector && sectors[STATE.selectedSector])
        ? STATE.selectedSector
        : (s.default_sector && sectors[s.default_sector] ? s.default_sector : Object.keys(sectors)[0] || 'piste');
      STATE.selectedSector = activeSecKey;
      const sec = sectors[activeSecKey] || null;

      const dispStatus = sec ? sec.status : s.status;
      const dispStatusLabel = sec ? sec.status_label : s.status_label;
      const dispSummary = sec ? sec.summary : s.plain_summary;
      const dispSb = sec ? sec.sb_score : s.sb_score;
      const dispSki = sec ? sec.ski_score : s.ski_score;
      const dispIce = Number(sec ? sec.ice_score : s.ice_score);
      const dispWind = sec ? sec.wind_kmh : s.wind_kmh;
      const dispElev = sec ? sec.elevation : s.elevation;

      const sz = (window.__REPORT__.terrain_sim?.zones || {})[s.id] || null;
      const zp = window.__REPORT__.snow_pie?.zone_profiles?.[s.id] || null;
      const elevMid = Number(zp?.elev_m || sz?.elev_m || 1500);
      const cldState = _zoneCloudState(fr, elevMid);
      const cldLabel = cldState === 'covered'
        ? 'У хмарі ☁'
        : cldState === 'partial'
          ? 'На межі хмари ⛅'
          : 'Ясно · рельєф видно';

      const tex = _snowTextureSpec(sz, zp, dispIce);
      const hasCrust = Boolean(zp?.has_buried_crust);
      const physStripHtml = sz ? (() => {
        const wd = Number(sz.sim_wind_delta_cm || 0);
        const wdChip = wd >= 1.5
          ? `<span class="zp-chip drift num">надув +${wd.toFixed(0)} см</span>`
          : wd <= -1.5
            ? `<span class="zp-chip scour num">здуто −${Math.abs(wd).toFixed(0)} см</span>`
            : `<span class="zp-chip num">вітер рівно</span>`;
        return `
          <div class="zone-phys-strip">
            <span class="zp-chip num">схил ${esc(sz.aspect_ua)} · ${Math.round(sz.slope_deg)}°</span>
            <span class="zp-chip num">${sz.forest_pct}% лісу</span>
            ${wdChip}
            <span class="zp-chip ${cldState === 'covered' ? 'surf-warn' : ''}">${esc(cldLabel)}</span>
          </div>
        `;
      })() : '';

      let sectorSwitchHtml = '';
      if (s.has_both_sectors && sectors.piste && sectors.forest) {
        const sp = sectors.piste;
        const sf = sectors.forest;
        sectorSwitchHtml = `
          <div class="sector-bar" style="margin-bottom:2px;">
            <div class="sector-seg" role="tablist" aria-label="Сектор зони">
              <button type="button" class="sector-btn ${activeSecKey === 'piste' ? 'active' : ''}" data-sec="piste" onclick="selectLiftSector('piste')">
                <span class="dot" style="background:${sp.color_snow};width:6px;height:6px;"></span>Траси <span class="num">${sp.score}</span>
              </button>
              <button type="button" class="sector-btn ${activeSecKey === 'forest' ? 'active' : ''}" data-sec="forest" onclick="selectLiftSector('forest')">
                <span class="dot" style="background:${sf.color_snow};width:6px;height:6px;"></span>Ліс 🌲 <span class="num">${sf.score}</span>
              </button>
            </div>
          </div>
        `;
      }

      const zoneTrails = getLiveTrails()
        .filter(t => t.zone_id === s.id && !t.hidden && (!sec || t.sector === activeSecKey))
        .sort((a, b) => b.length_m - a.length_m)
        .slice(0, 4);
      const cams = window.__REPORT__.webcams || [];
      const cam = s.cam_slug ? cams.find(x => x.slug === s.cam_slug) : cams[0];

      host.innerHTML = `
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;">
          <div style="min-width:0;">
            <div style="font-weight:700;font-size:14.5px;line-height:1.2;color:var(--text);">${esc(s.landscape_name || s.name)}${esc(timeTag)}</div>
            <div style="font-size:11px;color:var(--text-3);margin-top:2px;" class="num">${esc(dispElev)} · ${esc(s.lifts_hint || s.lifts)}</div>
          </div>
          <div class="sheet-status ${statusColorClass(dispStatus)}" style="flex-shrink:0;">
            <span class="dot ${statusDotClass(dispStatus)}"></span>
            <span>${esc(dispStatusLabel)}</span>
          </div>
        </div>

        <div class="snow-tex-bar ${tex.cls}">
          <div style="min-width:0;">
            <div class="snow-tex-title">${esc(tex.title)}</div>
            <div class="snow-tex-feel">${esc(tex.feel)}</div>
          </div>
          <span class="zp-chip" style="flex-shrink:0;font-weight:600;">${esc(tex.badge)}</span>
        </div>

        ${sectorSwitchHtml}
        <div style="font-size:12px;color:var(--text-2);line-height:1.38;">${esc(dispSummary)}</div>
        ${physStripHtml}

        <div class="sheet-metrics" style="margin-top:2px;">
          <div class="sm-item">
            <span class="sm-k">Борд · Лижі</span>
            <span class="sm-v num">${dispSb} · ${dispSki} /10</span>
          </div>
          <div class="sm-item">
            <span class="sm-k">Ризик льоду</span>
            <span class="sm-v num">${dispIce}%${hasCrust ? ' · скоринка' : ''}</span>
          </div>
          <div class="sm-item">
            <span class="sm-k">Видимість тут</span>
            <span class="sm-v">${esc(cldLabel)}</span>
          </div>
          <div class="sm-item">
            <span class="sm-k">T° і вітер</span>
            <span class="sm-v num">${fmtTemp(s.temp_c)} · ${dispWind} км/г</span>
          </div>
        </div>

        ${buildInlineSnowPieHtml(s.id, null)}

        ${zoneTrails.length ? `
          <div class="trails-list" style="gap:4px;">
            ${zoneTrails.map(t => `
              <button type="button" class="trail-row" onclick="openSatMap('${esc(s.id)}', '${esc(t.id)}')">
                <div class="trail-row-l">
                  <span class="dot" style="background:${t.color_snow};"></span>
                  <div style="min-width:0;">
                    <div class="trail-row-name">${esc(t.name)}</div>
                    <div class="trail-row-sub num">${esc(t.difficulty_ua)} · ${t.length_m} м</div>
                  </div>
                </div>
                <div class="trail-row-r">${esc(t.snow_feel)} ↗</div>
              </button>
            `).join('')}
          </div>
        ` : ''}

        ${cam ? `
          <div class="sheet-cam" style="height:84px;" onclick="openLightboxBySlug('${esc(cam.slug)}')">
            <img src="${esc(cam.local_path || cam.url)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" />
            <div class="sheet-cam-cap">
              <span>${esc(cam.short_name || cam.name)}</span>
              <span class="num">${esc(cam.captured_time)}</span>
            </div>
          </div>
        ` : ''}

        <button type="button" class="hub-sat-full-btn" onclick="openSatMap('${esc(s.id)}')">
          <span>🗺 Супутникова карта трас і 3D-проліт</span>
        </button>
      `;
    }

    function _ridgeDefaultReadout(cur) {
      const m = cur.metrics;
      const cloudM = cur.fog?.cloud_base_m;
      const fogTop = cur.fog?.top_1700?.score || 0;
      const freezeM = m.freezing_level_m;
      const parts = [];
      if (cloudM && fogTop >= 45) {
        parts.push(`Хмара від ${cloudM} м`);
      } else {
        parts.push('Хребет відкритий');
      }
      if (freezeM >= 1220 && freezeM <= 1920) {
        parts.push(`0°C на ${freezeM} м`);
      } else if (freezeM < 1220) {
        const tLo = Math.min(Number(m.temp_now_base), Number(m.temp_now_top));
        const tHi = Math.max(Number(m.temp_now_base), Number(m.temp_now_top));
        parts.push(`Мороз всюди (${fmtTemp1(tLo)}…${fmtTemp1(tHi)})`);
      } else {
        parts.push(`Плюс на всій горі (${fmtTemp1(m.temp_now_top)} верх)`);
      }
      return parts.join(' · ');
    }

    function buildRidgeCrossSectionHtml(cur) {
      const rp = window.__GEO__?.ridge_profile;
      if (!rp || !Array.isArray(rp.points) || rp.points.length < 4) {
        return buildAltitudeScaleHtml(cur);
      }
      const minE = Number(rp.min_elev_m || 1220);
      const maxE = Number(rp.max_elev_m || 1920);
      const treeM = Number(rp.treeline_m || 1480);
      const W = 600, H = 160, padT = 18, padB = 12;
      const plotH = H - padT - padB;
      const elevToY = (el) => {
        const clamped = Math.max(minE, Math.min(maxE, el));
        return +(padT + ((maxE - clamped) / (maxE - minE)) * plotH).toFixed(1);
      };
      const elevToPct = (el) => +((elevToY(el) / H) * 100).toFixed(2);

      const pts = rp.points.map(p => [+(p.x * (W / 100)).toFixed(1), elevToY(p.e)]);
      const linePath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p[0]} ${p[1]}`).join(' ');
      const areaPath = `${linePath} L ${W} ${H} L 0 ${H} Z`;

      const yTree = elevToY(treeM);
      const freezeM = cur.metrics?.freezing_level_m;
      const hasFreezeInRange = freezeM >= minE + 20 && freezeM <= maxE - 20;
      const yFreeze = hasFreezeInRange ? elevToY(freezeM) : null;

      const cloudM = cur.fog?.cloud_base_m;
      const fogTop = cur.fog?.top_1700?.score || 0;
      const hasCloud = Boolean(cloudM && fogTop >= 42 && cloudM <= maxE);
      const yCloud = hasCloud ? elevToY(Math.max(minE + 30, cloudM)) : null;

      // Subtle spruce silhouettes along the forested slope below treeline (x_pct < 26%)
      const spruceXs = [18, 36, 54, 74, 96, 118, 142];
      const sprucesSvg = spruceXs.map(sx => {
        // Interpolate terrain Y at sx
        const pct = (sx / W) * 100;
        let eAt = 1350;
        for (let i = 1; i < rp.points.length; i++) {
          if (rp.points[i].x >= pct) {
            const p0 = rp.points[i - 1], p1 = rp.points[i];
            const t = (pct - p0.x) / Math.max(0.001, p1.x - p0.x);
            eAt = p0.e + t * (p1.e - p0.e);
            break;
          }
        }
        if (eAt > treeM + 20) return '';
        const ty = elevToY(eAt);
        return `<path d="M ${sx} ${ty - 9} L ${sx - 4} ${ty + 1} L ${sx + 4} ${ty + 1} Z" fill="var(--forest-fill)" stroke="rgba(111,214,152,0.28)" stroke-width="0.6"/>`;
      }).join('');

      const slopeMap = Object.fromEntries((cur.slopes || []).map(s => [s.id, s]));
      const statusDotHex = (st) => st === 'good' ? 'var(--good)' : st === 'bad' ? 'var(--bad)' : st === 'milk' ? 'var(--fog)' : 'var(--warn)';

      // Landmark positioning with guaranteed zero dot/ridge overlap
      const mobileVisibleIds = new Set(['zhuravel', 'stih', 'zhandarm', 'blyznytsia']);
      const belowIds = new Set(['zhuravel', 'chaika']);
      const landmarksHtml = (rp.landmarks || []).map(lm => {
        const sl = lm.zone_id ? slopeMap[lm.zone_id] : null;
        const dotCol = sl ? statusDotHex(sl.status) : 'var(--text)';
        const leftPct = Math.max(2, Math.min(98, lm.x_pct));
        const topPct = elevToPct(lm.elev_m);
        const alignCls = lm.x_pct <= 4 ? 'align-l' : lm.x_pct >= 96 ? 'align-r' : '';
        const posCls = belowIds.has(lm.id) ? 'below' : 'above';
        const visCls = mobileVisibleIds.has(lm.id) ? '' : 'desk-only';
        const titleTxt = sl ? `${lm.label} (${lm.elev_m} м) · ${sl.status_label}` : `${lm.label} (${lm.elev_m} м)`;
        if (lm.zone_id) {
          return `
            <button type="button" class="ridge-lm" style="left:${leftPct}%;top:${topPct}%;"
                    onclick="event.stopPropagation();jumpToMapSlope('${esc(lm.zone_id)}')"
                    title="${esc(titleTxt)}" aria-label="${esc(titleTxt)}">
              <span class="ridge-lm-dot" style="background:${dotCol};"></span>
              <span class="ridge-lm-lbl ${posCls} ${alignCls} ${visCls}">${esc(lm.label)}</span>
            </button>
          `;
        }
        return `
          <div class="ridge-lm non-click" style="left:${leftPct}%;top:${topPct}%;">
            <span class="ridge-lm-dot" style="background:${dotCol};width:7px;height:7px;"></span>
            <span class="ridge-lm-lbl ${posCls} ${alignCls} ${visCls}">${esc(lm.label)}</span>
          </div>
        `;
      }).join('');

      // Deconflict altitude pills cleanly
      const cPct = hasCloud ? Math.max(20, Math.min(82, elevToPct(cloudM))) : null;
      let fPct = hasFreezeInRange ? Math.max(24, Math.min(84, elevToPct(freezeM))) : null;
      const tPct = Math.max(18, Math.min(88, elevToPct(treeM)));
      if (fPct !== null && Math.abs(fPct - tPct) < 16) {
        fPct = fPct < tPct ? Math.max(22, tPct - 18) : Math.min(88, tPct + 18);
      }

      const windGust = Math.round(Number(cur.metrics?.day_max_gust_top_kmh || 0));
      const windDirUa = cur.metrics?.wind_dir_ua || 'Зх';
      const windDeg = Number(cur.metrics?.wind_dir_deg || 270);
      const windRot = Math.round((windDeg + 180) % 360);
      const freezeOffRangeChip = !hasFreezeInRange
        ? `<span class="ridge-pill freeze num" style="top:6px;left:auto;right:auto;transform:none;position:static;">${freezeM < minE + 20 ? '❄ 0°C нижче бази' : '0°C вище 1900 м'}</span>`
        : '';

      return `
        <div class="ridge-card" id="ridgeCard">
          <div class="ridge-top">
            <div class="ridge-readout num" id="ridgeReadout" data-default="${esc(_ridgeDefaultReadout(cur))}">${esc(_ridgeDefaultReadout(cur))}</div>
            <div class="ridge-hint">↕ висота · клік → карта</div>
          </div>
          <div class="ridge-stage" id="ridgeStage" role="slider" aria-label="Висота на хребті Драгобрата" aria-valuemin="1280" aria-valuemax="1866" aria-valuenow="1550">
            <svg id="ridgeSvg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <clipPath id="ridgeAreaClip">
                  <path d="${areaPath}" />
                </clipPath>
                <linearGradient id="ridgeMtnGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="var(--surface-hi)" stop-opacity="0.94" />
                  <stop offset="100%" stop-color="var(--bg)" stop-opacity="0.98" />
                </linearGradient>
                <linearGradient id="ridgeCloudGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#D2DCE4" stop-opacity="0.60" />
                  <stop offset="68%" stop-color="#C6D2DC" stop-opacity="0.46" />
                  <stop offset="92%" stop-color="#B8C6D0" stop-opacity="0.22" />
                  <stop offset="100%" stop-color="#B8C6D0" stop-opacity="0.02" />
                </linearGradient>
                <linearGradient id="ridgeCloudGradSlope" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#6E7F8E" stop-opacity="0.42" />
                  <stop offset="68%" stop-color="#7B8D9C" stop-opacity="0.30" />
                  <stop offset="92%" stop-color="#8B9CA9" stop-opacity="0.14" />
                  <stop offset="100%" stop-color="#8B9CA9" stop-opacity="0.02" />
                </linearGradient>
              </defs>

              <line x1="0" y1="${yTree}" x2="${W}" y2="${yTree}" stroke="var(--good)" stroke-opacity="0.24" stroke-width="1" stroke-dasharray="2,4" vector-effect="non-scaling-stroke" />

              ${sprucesSvg}

              <path d="${areaPath}" fill="url(#ridgeMtnGrad)" />
              <rect x="0" y="${yTree}" width="${W}" height="${H - yTree}" fill="var(--forest-fill)" fill-opacity="0.58" clip-path="url(#ridgeAreaClip)" />
              <path d="${linePath}" fill="none" stroke="var(--text)" stroke-opacity="0.78" stroke-width="1.9" vector-effect="non-scaling-stroke" />

              ${hasCloud ? `
                <g class="ridge-cloud-anim">
                  <path class="ridge-cloud-fill" d="M -24 0 L ${W + 24} 0 L ${W + 24} ${yCloud} Q 520 ${yCloud + 6} 440 ${yCloud - 5} T 280 ${yCloud + 4} T 120 ${yCloud - 6} T -24 ${yCloud} Z" />
                  <path d="M -24 ${yCloud - 16} Q 65 ${yCloud - 30} 150 ${yCloud - 14} T 320 ${yCloud - 22} T 490 ${yCloud - 12} T ${W + 24} ${yCloud - 18} L ${W + 24} ${yCloud} L -24 ${yCloud} Z"
                        fill="var(--fog)" fill-opacity="0.16" />
                </g>
                <line x1="0" y1="${yCloud}" x2="${W}" y2="${yCloud}" stroke="var(--fog)" stroke-opacity="0.88" stroke-width="1.5" stroke-dasharray="5,4" vector-effect="non-scaling-stroke" />
              ` : ''}

              ${hasFreezeInRange ? `
                <line x1="0" y1="${yFreeze}" x2="${W}" y2="${yFreeze}" stroke="var(--freeze)" stroke-opacity="0.86" stroke-width="1.4" stroke-dasharray="5,4" vector-effect="non-scaling-stroke" />
              ` : ''}

              <line id="ridgeScrubLine" x1="0" y1="-20" x2="${W}" y2="-20" stroke="var(--text)" stroke-opacity="0.90" stroke-width="1.5" stroke-dasharray="3,3" vector-effect="non-scaling-stroke" style="display:none;" />
            </svg>

            <div class="ridge-overlay">
              <div style="position:absolute;top:6px;left:6px;display:flex;align-items:center;gap:5px;flex-wrap:wrap;z-index:2;pointer-events:none;">
                <span class="ridge-wind-pill num" style="position:static;">
                  <span style="display:inline-flex;transform:rotate(${windRot}deg);">${ICONS.arrowUp}</span>
                  <span>${esc(windDirUa)} · ${windGust} км/г</span>
                </span>
                ${freezeOffRangeChip}
              </div>
              ${hasCloud ? `<span class="ridge-pill cloud num" style="top:${cPct}%;">☁ Хмара ${cloudM} м</span>` : ''}
              ${hasFreezeInRange ? `<span class="ridge-pill freeze num" style="top:${fPct}%;">0°C · ${freezeM} м</span>` : ''}
              <span class="ridge-pill tree num" style="top:${tPct}%;">🌲 ліс ${treeM} м</span>
              ${landmarksHtml}
            </div>
            <div class="ridge-scrub-badge num" id="ridgeScrubBadge">1550 м</div>
          </div>
        </div>
      `;
    }

    function initRidgeScrubber() {
      const stage = document.getElementById('ridgeStage');
      const readout = document.getElementById('ridgeReadout');
      const scrubLine = document.getElementById('ridgeScrubLine');
      const scrubBadge = document.getElementById('ridgeScrubBadge');
      const rp = window.__GEO__?.ridge_profile;
      if (!stage || !readout || !scrubLine || !scrubBadge || !rp) return;

      const cur = window.__REPORT__.current;
      const m = cur.metrics;
      const minE = Number(rp.min_elev_m || 1220);
      const maxE = Number(rp.max_elev_m || 1920);
      const treeM = Number(rp.treeline_m || 1480);
      const cloudM = cur.fog?.cloud_base_m;
      const fogTop = cur.fog?.top_1700?.score || 0;
      const tempBase = Number(m.temp_now_base ?? 0);
      const tempTop = Number(m.temp_now_top ?? -2);
      const gustTop = Number(m.day_max_gust_top_kmh ?? 25);
      const gustBase = Math.max(5, gustTop * 0.56);
      const landmarks = rp.landmarks || [];
      let dragging = false;
      let resetTimer = null;

      function updateAtClientY(clientY) {
        const rect = stage.getBoundingClientRect();
        if (rect.height <= 0) return;
        const fracY = Math.max(0.06, Math.min(0.92, (clientY - rect.top) / rect.height));
        const H = 160, padT = 18, padB = 12, plotH = H - padT - padB;
        const svgY = fracY * H;
        const elev = Math.round(Math.max(1260, Math.min(1870, maxE - ((svgY - padT) / plotH) * (maxE - minE))));

        const ratio = (elev - 1350) / 350;
        const tempC = tempBase + ratio * (tempTop - tempBase);
        const windKmh = Math.max(4, Math.round(gustBase + ratio * (gustTop - gustBase)));

        let cond = 'Видно';
        if (cloudM && fogTop >= 42 && elev >= cloudM) {
          cond = 'У хмарі';
        } else if (elev < treeM) {
          cond = 'У лісі';
        }

        let nearest = landmarks[0];
        let bestDist = Infinity;
        for (const lm of landmarks) {
          const d = Math.abs(lm.elev_m - elev);
          if (d < bestDist) { bestDist = d; nearest = lm; }
        }
        const nearTxt = nearest ? ` · ${nearest.label}` : '';

        scrubLine.style.display = '';
        scrubLine.setAttribute('y1', svgY.toFixed(1));
        scrubLine.setAttribute('y2', svgY.toFixed(1));
        scrubBadge.style.top = `${(fracY * 100).toFixed(1)}%`;
        scrubBadge.textContent = `${elev} м`;
        stage.setAttribute('aria-valuenow', String(elev));
        readout.textContent = `${elev} м · ${fmtTemp1(tempC)} · ${windKmh} км/г · ${cond}${nearTxt}`;
      }

      stage.addEventListener('pointerdown', (ev) => {
        if (ev.target && ev.target.closest('.ridge-lm')) return;
        dragging = true;
        clearTimeout(resetTimer);
        stage.classList.add('scrubbing');
        try { stage.setPointerCapture(ev.pointerId); } catch (_) {}
        updateAtClientY(ev.clientY);
      });
      stage.addEventListener('pointermove', (ev) => {
        if (!dragging) return;
        updateAtClientY(ev.clientY);
      });
      const finish = (ev) => {
        if (!dragging) return;
        dragging = false;
        try { stage.releasePointerCapture(ev.pointerId); } catch (_) {}
        clearTimeout(resetTimer);
        resetTimer = setTimeout(() => {
          stage.classList.remove('scrubbing');
          scrubLine.style.display = 'none';
          if (readout.dataset.default) readout.textContent = readout.dataset.default;
        }, 3200);
      };
      stage.addEventListener('pointerup', finish);
      stage.addEventListener('pointercancel', finish);
    }

    function initHeroAtmoCanvas() {
      if (heroAtmoCleanup) { heroAtmoCleanup(); heroAtmoCleanup = null; }
      const canvas = document.getElementById('heroAtmoCanvas');
      const hero = document.getElementById('hubStage') || document.getElementById('sec-hero');
      if (!canvas || !hero) return;
      if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

      const cur = window.__REPORT__.current;
      const m = cur.metrics || {};
      const nowHr = (window.__REPORT__.hourly_today || []).find(h => h.is_now);
      const isSnowing = (nowHr && Number(nowHr.snow_cm || 0) >= 0.1) || Number(m.snow_24h_top_cm || 0) >= 2.0;
      const isFoggy = !isSnowing && Number(cur.fog?.top_1700?.score || 0) >= 55;
      if (!isSnowing && !isFoggy) return;

      const ctx = canvas.getContext('2d');
      let w = 0, h = 0, rafId = null, running = true;
      const resize = () => {
        const rect = hero.getBoundingClientRect();
        const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
        w = Math.max(1, Math.round(rect.width));
        h = Math.max(1, Math.round(rect.height));
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      };
      resize();
      window.addEventListener('resize', resize);

      const gust = Number(m.day_max_gust_top_kmh || 20);
      const windDeg = Number(m.wind_dir_deg || 270);
      const driftSign = Math.sin((windDeg + 180) * Math.PI / 180) >= 0 ? 1 : -1;
      const windPush = driftSign * Math.min(2.4, Math.max(0.35, gust / 24));

      const flakes = isSnowing ? Array.from({ length: Math.min(88, Math.max(30, Math.round(28 + (m.snow_24h_top_cm || 2) * 3))) }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        r: 1.0 + Math.random() * 2.1,
        vy: 0.55 + Math.random() * 1.15,
        phase: Math.random() * Math.PI * 2,
        a: 0.22 + Math.random() * 0.44,
      })) : [];

      const mists = isFoggy ? Array.from({ length: 6 }, (_, i) => ({
        x: (i / 6) * w,
        y: h * (0.14 + Math.random() * 0.42),
        rx: 160 + Math.random() * 170,
        ry: 48 + Math.random() * 44,
        vx: (0.16 + Math.random() * 0.24) * driftSign,
        a: 0.055 + Math.random() * 0.045,
      })) : [];

      const tick = () => {
        if (!running) { rafId = null; return; }
        ctx.clearRect(0, 0, w, h);
        const isSlope = STATE.theme === 'slope';
        if (isSnowing) {
          const rgb = isSlope ? '48, 92, 122' : '238, 244, 246';
          for (const f of flakes) {
            f.phase += 0.02;
            f.x += windPush * (0.6 + f.r * 0.22) + Math.sin(f.phase) * 0.35;
            f.y += f.vy;
            if (f.y > h + 6) { f.y = -6; f.x = Math.random() * w; }
            if (f.x > w + 6) f.x = -6;
            if (f.x < -6) f.x = w + 6;
            ctx.fillStyle = `rgba(${rgb}, ${f.a.toFixed(2)})`;
            ctx.beginPath();
            ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
            ctx.fill();
          }
        } else if (isFoggy) {
          const rgb = isSlope ? '120, 140, 154' : '196, 208, 216';
          for (const b of mists) {
            b.x += b.vx;
            if (b.x - b.rx > w) b.x = -b.rx;
            if (b.x + b.rx < 0) b.x = w + b.rx;
            const g = ctx.createRadialGradient(b.x, b.y, 4, b.x, b.y, b.rx);
            g.addColorStop(0, `rgba(${rgb}, ${b.a.toFixed(3)})`);
            g.addColorStop(1, `rgba(${rgb}, 0)`);
            ctx.fillStyle = g;
            ctx.beginPath();
            ctx.ellipse(b.x, b.y, b.rx, b.ry, 0, 0, Math.PI * 2);
            ctx.fill();
          }
        }
        rafId = requestAnimationFrame(tick);
      };

      const start = () => { if (!running) { running = true; if (!rafId) rafId = requestAnimationFrame(tick); } };
      const pause = () => { running = false; if (rafId) { cancelAnimationFrame(rafId); rafId = null; } };

      const obs = new IntersectionObserver(entries => {
        if (entries[0]?.isIntersecting && !document.hidden) start();
        else pause();
      }, { threshold: 0.05 });
      obs.observe(hero);

      const onVis = () => { if (document.hidden) pause(); else start(); };
      document.addEventListener('visibilitychange', onVis);

      rafId = requestAnimationFrame(tick);
      heroAtmoCleanup = () => {
        pause();
        obs.disconnect();
        window.removeEventListener('resize', resize);
        document.removeEventListener('visibilitychange', onVis);
      };
    }

    function buildAltitudeScaleHtml(cur) {
      const minE = 1200, maxE = 1750;
      const pct = (el) => {
        const clamped = Math.max(minE, Math.min(maxE, el));
        return Math.round(((maxE - clamped) / (maxE - minE)) * 100);
      };
      const freezeM = cur.metrics.freezing_level_m;
      const cloudM = cur.fog.cloud_base_m;
      const marks = [];
      let fPct = (freezeM >= 1150 && freezeM <= 1800) ? pct(freezeM) : null;
      let cPct = (cloudM && cloudM >= 1200 && cloudM <= 1760) ? pct(cloudM) : null;
      // Avoid vertical collision between the two pills
      if (fPct !== null && cPct !== null && Math.abs(fPct - cPct) < 18) {
        fPct = Math.min(92, cPct + 20);
      }
      if (cPct !== null) {
        marks.push(`
          <div class="alt-mark" style="top:${cPct}%">
            <span class="alt-mark-pill">Туман ${cloudM} м</span>
            <span class="alt-tick fog"></span>
          </div>
        `);
      }
      if (fPct !== null) {
        marks.push(`
          <div class="alt-mark" style="top:${fPct}%">
            <span class="alt-mark-pill">0°C · ${freezeM} м</span>
            <span class="alt-tick zero"></span>
          </div>
        `);
      }
      const hideTop = (fPct !== null && fPct < 16) || (cPct !== null && cPct < 16);
      const hideBot = (fPct !== null && fPct > 84) || (cPct !== null && cPct > 84);
      return `
        <div class="alt-scale" aria-hidden="true">
          <div class="alt-track">
            ${hideTop ? '' : '<span class="alt-end-top">1750 м</span>'}
            ${hideBot ? '' : '<span class="alt-end-bot">1200 м</span>'}
            ${marks.join('')}
          </div>
        </div>
      `;
    }

    /* ============================================================
       REAL 3D MAPLIBRE GL JS MAP (Time Machine + Wind Physics + 41 Trails)
       ============================================================ */
    function getActiveFrame() {
      const frames = window.__REPORT__.map_frames || [];
      return frames[STATE.frameIdx] || frames[0] || null;
    }

    function getLiveSlopes() {
      const base = window.__REPORT__.current.slopes || [];
      const fr = getActiveFrame();
      if (!fr || !fr.zones) return base;
      return base.map(s => {
        const z = fr.zones[s.id];
        return z ? { ...s, ...z } : s;
      });
    }

    function getLiveTrails() {
      const base = window.__REPORT__.current.trails || [];
      const fr = getActiveFrame();
      if (!fr || !fr.trails) return base;
      return base.map(t => {
        const ft = fr.trails[t.id];
        return ft ? { ...t, ...ft } : t;
      });
    }

    function getLiveSubzones() {
      const fr = getActiveFrame();
      if (fr && fr.subzones && fr.subzones.length) return fr.subzones;
      return window.__REPORT__.current.subzones || [];
    }

    function buildEnrichedGeo() {
      const rawGeo = window.__GEO__ || { lifts: { type: 'FeatureCollection', features: [] }, pistes: { type: 'FeatureCollection', features: [] }, peaks: { type: 'FeatureCollection', features: [] } };
      const trailMap = Object.fromEntries(getLiveTrails().map(t => [t.id, t]));

      const diffCol = (d) => d === 'easy' || d === 'novice' ? '#5B9BFF' : d === 'intermediate' ? '#E65A5A' : d === 'advanced' ? '#EDEBE5' : '#D4A75A';
      const statusHalo = (st) => st === 'good' || st === 'ok' ? '#8DCB8F' : st === 'warn' ? '#E3B15A' : st === 'milk' ? '#BDB7A9' : '#E2624B';

      const pistes = {
        type: 'FeatureCollection',
        features: (rawGeo.pistes.features || []).map(f => {
          const tid = f.properties?.trail_id;
          const tr = trailMap[tid];
          const diff = f.properties?.difficulty || (tr ? tr.difficulty : 'intermediate');
          const st = tr ? tr.status : 'warn';
          const sec = (tr && tr.sector) || f.properties?.sector || (f.properties?.forest ? 'forest' : 'piste');
          const zid = (tr && tr.zone_id) || f.properties?.zone_id || 'stih';
          const sid = (tr && tr.sector_id) || f.properties?.sector_id || `${zid}_${sec}`;
          const isForestStyle = sec === 'forest' || diff === 'freeride';
          return {
            ...f,
            properties: {
              ...f.properties,
              difficulty: diff,
              sector: sec,
              sector_id: sid,
              is_forest_line: isForestStyle,
              color_diff: diffCol(diff),
              color_snow: statusHalo(st),
              color_ice:  tr ? (tr.ice_score >= 65 ? '#E2624B' : tr.ice_score >= 42 ? '#E3B15A' : '#8DCB8F') : '#E3B15A',
              color_fog:  tr ? tr.color_fog : '#BDB7A9',
              status:     st,
              snow_feel:  tr ? tr.snow_feel : '',
              score:      tr ? tr.score     : 5.0
            }
          };
        })
      };

      const slopeMap = Object.fromEntries(getLiveSlopes().map(s => [s.id, s]));
      const simZones = window.__REPORT__.terrain_sim?.zones || {};
      const zones = {
        type: 'FeatureCollection',
        features: (rawGeo.zones?.features || []).map(f => {
          const zid = f.properties?.zone_id || 'stih';
          const sl = slopeMap[zid] || {};
          const sz = simZones[zid] || {};
          const st = sl.status || 'warn';
          const defSec = sl.sectors ? (sl.sectors[sl.default_sector] || Object.values(sl.sectors)[0]) : null;
          const icePct = Number(defSec?.ice_score ?? sz.sim_ice_pct ?? sl.ice_score ?? 40);
          const fogPct = Number(sl.fog_score ?? 35);
          return {
            ...f,
            properties: {
              ...f.properties,
              zone_id: zid,
              landscape_short: sz.landscape_short || sl.landscape_short || sl.short_name || zid,
              color_snow: defSec?.color_snow || statusHalo(st),
              color_ice: defSec?.color_ice || (icePct >= 62 ? '#E2624B' : icePct >= 42 ? '#E3B15A' : '#8DCB8F'),
              color_fog: defSec?.color_fog || (fogPct >= 70 ? '#BDB7A9' : fogPct >= 45 ? '#E3B15A' : '#8DCB8F'),
            }
          };
        })
      };

      return { lifts: rawGeo.lifts, pistes, peaks: rawGeo.peaks, zones };
    }

    function renderLiftPinInner(s) {
      const modeProp = colorPropForMode(STATE.mapColorMode);
      const label = s.landscape_short || s.short_name;
      if (s.has_both_sectors && s.sectors?.piste && s.sectors?.forest) {
        const pCol = s.sectors.piste[modeProp] || '#E3B15A';
        const fCol = s.sectors.forest[modeProp] || '#8DCB8F';
        return `<span class="sm-half"><span class="dot" style="background:${pCol};"></span><span>${esc(label)}</span></span><span class="sm-sep"></span><span class="sm-half"><span class="sm-tree" aria-hidden="true">🌲</span><span class="dot" style="background:${fCol};"></span></span>`;
      }
      const onlySec = s.sectors ? (s.sectors[s.default_sector] || Object.values(s.sectors)[0]) : null;
      const col = onlySec ? (onlySec[modeProp] || '#E3B15A') : (s.status === 'good' ? '#8DCB8F' : s.status === 'bad' ? '#E2624B' : '#E3B15A');
      const tree = (s.default_sector === 'forest' || Number(s.forest_pct || 0) >= 45) ? '<span class="sm-tree" aria-hidden="true">🌲</span>' : '';
      return `<span class="dot" style="background:${col};"></span>${tree}<span>${esc(label)}</span>`;
    }

    function initWindStreamlines() {
      if (windAnimStarted) return;
      const canvas = document.getElementById('windCanvas');
      if (!canvas) return;
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        canvas.classList.add('off');
        return;
      }
      windAnimStarted = true;
      const ctx = canvas.getContext('2d');
      let w = 0, h = 0;
      const resize = () => {
        const rect = canvas.parentElement.getBoundingClientRect();
        w = canvas.width = Math.max(1, Math.round(rect.width));
        h = canvas.height = Math.max(1, Math.round(rect.height));
      };
      resize();
      window.addEventListener('resize', resize);

      const streaks = Array.from({ length: 34 }, () => ({
        x: (0.15 + Math.random() * 0.7) * (w || 800),
        y: (0.15 + Math.random() * 0.65) * (h || 600),
        len: 28 + Math.random() * 34,
        curve: (Math.random() - 0.5) * 18,
        life: Math.random(),
        spd: 0.72 + Math.random() * 0.55,
      }));

      function frame() {
        if (STATE.windOn && w > 0 && h > 0) {
          ctx.clearRect(0, 0, w, h);
          const fr = getActiveFrame();
          const gust = fr ? fr.gust_top_kmh : (window.__REPORT__.current.metrics.day_max_gust_top_kmh || 20);
          const windFromDeg = fr ? fr.wind_dir_deg : (window.__REPORT__.current.metrics.wind_dir_deg || 270);
          const mapBearing = mapInstance ? mapInstance.getBearing() : -68;
          // Wind blows TO (windFromDeg + 180), adjusted by current 3D map bearing
          const blowDeg = (windFromDeg + 180 - mapBearing) % 360;
          const rad = (blowDeg - 90) * Math.PI / 180;
          const perpRad = rad + Math.PI / 2;
          const baseSpeed = Math.max(0.55, Math.min(3.2, gust / 18));
          const dx = Math.cos(rad) * baseSpeed;
          const dy = Math.sin(rad) * baseSpeed;
          const cx = w * 0.52;
          const cy = h * 0.46;
          const maxR = Math.min(w, h) * 0.46;

          ctx.lineCap = 'round';
          for (const s of streaks) {
            s.x += dx * s.spd;
            s.y += dy * s.spd;
            s.life += 0.015;
            const dist = Math.hypot(s.x - cx, s.y - cy);
            if (s.life > 1 || dist > maxR * 1.15) {
              const ang = Math.random() * Math.PI * 2;
              const r = Math.sqrt(Math.random()) * maxR * 0.88;
              s.x = cx + Math.cos(ang) * r;
              s.y = cy + Math.sin(ang) * r;
              s.life = 0;
            }
            const edgeFade = Math.max(0, 1 - (dist / (maxR * 1.05)));
            const alpha = Math.sin(s.life * Math.PI) * edgeFade * (gust >= 35 ? 0.44 : 0.30);
            if (alpha < 0.01) continue;
            const seg = s.len * (gust >= 35 ? 1.1 : 0.8);
            const tailX = s.x - Math.cos(rad) * seg;
            const tailY = s.y - Math.sin(rad) * seg;
            const midX = (tailX + s.x) * 0.5 + Math.cos(perpRad) * s.curve * 0.4;
            const midY = (tailY + s.y) * 0.5 + Math.sin(perpRad) * s.curve * 0.4;
            const grad = ctx.createLinearGradient(tailX, tailY, s.x, s.y);
            grad.addColorStop(0, 'rgba(232, 230, 227, 0)');
            grad.addColorStop(0.55, `rgba(232, 230, 227, ${(alpha * 0.65).toFixed(3)})`);
            grad.addColorStop(1, `rgba(232, 230, 227, ${alpha.toFixed(3)})`);
            ctx.strokeStyle = grad;
            ctx.lineWidth = gust >= 40 ? 1.45 : 1.15;
            ctx.beginPath();
            ctx.moveTo(tailX, tailY);
            ctx.quadraticCurveTo(midX, midY, s.x, s.y);
            ctx.stroke();
          }
        }
        requestAnimationFrame(frame);
      }
      requestAnimationFrame(frame);
    }

    function toggleWindOverlay() {
      STATE.windOn = !STATE.windOn;
      document.getElementById('lpWind')?.classList.toggle('active', STATE.windOn);
      document.getElementById('windCanvas')?.classList.toggle('off', !STATE.windOn);
    }

    function closeLayersPop() {
      if (!STATE.layersOpen) return;
      STATE.layersOpen = false;
      document.getElementById('layersPop')?.classList.remove('open');
      document.getElementById('btnLayersPop')?.classList.remove('active');
    }

    function toggleLayersPop(ev) {
      if (ev) ev.stopPropagation();
      STATE.layersOpen = !STATE.layersOpen;
      document.getElementById('layersPop')?.classList.toggle('open', STATE.layersOpen);
      document.getElementById('btnLayersPop')?.classList.toggle('active', STATE.layersOpen);
    }

    document.addEventListener('click', (ev) => {
      if (!STATE.layersOpen) return;
      const pop = document.getElementById('layersPop');
      const btn = document.getElementById('btnLayersPop');
      if (pop && !pop.contains(ev.target) && btn && !btn.contains(ev.target)) {
        closeLayersPop();
      }
    });

    function updateWindCompass() {
      const fr = getActiveFrame();
      const gust = fr ? fr.gust_top_kmh : window.__REPORT__.current.metrics.day_max_gust_top_kmh;
      const deg = fr ? fr.wind_dir_deg : (window.__REPORT__.current.metrics.wind_dir_deg || 270);
      const dirUa = fr ? fr.wind_dir_ua : (window.__REPORT__.current.metrics.wind_dir_ua || 'Зх');
      const bearing = mapInstance ? mapInstance.getBearing() : -68;
      const rot = Math.round((deg + 180 - bearing) % 360);
      const txt = document.getElementById('windPillText');
      const arr = document.getElementById('windArrow');
      const isMob = window.innerWidth < 960;
      if (txt) txt.textContent = isMob ? `з ${dirUa} · ${Math.round(gust)}` : `Вітер з ${dirUa} · ${Math.round(gust)} км/г`;
      if (arr) arr.style.transform = `rotate(${rot}deg)`;
    }

    function setDiffFilter(diff) {
      STATE.diffFilter = diff;
      document.querySelectorAll('.df-chip').forEach(b => b.classList.toggle('active', b.dataset.df === diff));
      document.getElementById('layersBadge')?.classList.toggle('on', diff !== 'all');
      if (mapInstance && mapInstance.getLayer('pistes-core')) {
        const flt = diff === 'all' ? null : ['==', ['get', 'difficulty'], diff];
        const matchCore = diff === 'all'
          ? ['==', ['get', 'is_forest_line'], false]
          : ['all', ['==', ['get', 'is_forest_line'], false], ['==', ['get', 'difficulty'], diff]];
        const matchForest = diff === 'all'
          ? ['==', ['get', 'is_forest_line'], true]
          : ['all', ['==', ['get', 'is_forest_line'], true], ['==', ['get', 'difficulty'], diff]];
        if (mapInstance.getLayer('pistes-core')) mapInstance.setFilter('pistes-core', matchCore);
        if (mapInstance.getLayer('pistes-core-forest')) mapInstance.setFilter('pistes-core-forest', matchForest);
        ['pistes-casing', 'pistes-diff-edge', 'pistes-hit'].forEach(l => {
          if (mapInstance.getLayer(l)) mapInstance.setFilter(l, flt);
        });
      }
      if (!STATE.selectedTrailId) {
        const s = getLiveSlopes().find(x => x.id === STATE.selectedSlope);
        if (s) renderSlopeSheet(s);
      }
    }

    function selectTimeFrame(idx) {
      const frames = window.__REPORT__.map_frames || [];
      if (!frames.length) return;
      STATE.frameIdx = Math.max(0, Math.min(frames.length - 1, idx));
      document.querySelectorAll('.tm-btn').forEach(b => b.classList.toggle('active', Number(b.dataset.fidx) === STATE.frameIdx));

      const fr = getActiveFrame();
      const geo = buildEnrichedGeo();
      if (mapInstance && mapInstance.getSource('drago-pistes')) {
        mapInstance.getSource('drago-pistes')?.setData(geo.pistes);
        mapInstance.getSource('drago-zones')?.setData(geo.zones);
        if (fr && mapInstance.setSky) {
          const foggy = fr.fog_top_score >= 60;
          mapInstance.setSky({
            'sky-color': foggy ? '#4B4E4A' : '#18212B',
            'horizon-color': foggy ? '#9E9B92' : '#2E3430',
            'fog-color': foggy ? '#B7B3A8' : '#151715',
            'fog-ground-blend': foggy ? 0.55 : 0.2
          });
        }
      }

      // Update dual-half lift pins & subzone zoom labels
      const liveSlopes = getLiveSlopes();
      liveSlopes.forEach(s => {
        const mk = mapMarkers[s.id];
        if (mk) {
          mk.el.classList.toggle('split-pin', !!s.has_both_sectors);
          mk.el.innerHTML = renderLiftPinInner(s);
        }
      });
      refreshSubzoneMarkers();

      const progPct = frames.length > 1 ? `${((STATE.frameIdx + 1) / frames.length) * 100}%` : '100%';
      ['tmProgress', 'hubTmProgress'].forEach(pid => {
        const el = document.getElementById(pid);
        if (el) el.style.width = progPct;
      });
      updateWindCompass();

      // Animate 3D Mountain volumetric cloud deck, wind direction & zone cards!
      if (hero3dApi && hero3dApi.setTimeFrame) hero3dApi.setTimeFrame(fr);
      updateHubCloudReadout(fr);
      renderHubZonesGrid();
      renderHubZoneInspector();
      if (STATE.heroSimMode === 'cloud' || STATE.heroSimMode === 'wind') {
        setHeroSimMode(STATE.heroSimMode);
      }

      if (STATE.selectedTrailId) {
        const tr = getLiveTrails().find(x => x.id === STATE.selectedTrailId);
        if (tr) renderTrailSheet(tr);
      } else {
        const sl = liveSlopes.find(x => x.id === STATE.selectedSlope) || liveSlopes[0];
        if (sl) renderSlopeSheet(sl);
      }
    }

    function togglePlayTime() {
      const frames = window.__REPORT__.map_frames || [];
      if (frames.length < 2) return;
      STATE.playingTime = !STATE.playingTime;
      ['tmPlayBtn', 'hubTmPlayBtn'].forEach(bid => {
        const btn = document.getElementById(bid);
        if (btn) {
          btn.classList.toggle('playing', STATE.playingTime);
          btn.innerHTML = STATE.playingTime ? ICONS.pause : ICONS.play;
        }
      });
      ['tmProgress', 'hubTmProgress'].forEach(pid => {
        const prog = document.getElementById(pid);
        if (prog) prog.classList.toggle('on', STATE.playingTime);
      });
      if (timePlayTimer) { clearInterval(timePlayTimer); timePlayTimer = null; }
      if (STATE.playingTime) {
        timePlayTimer = setInterval(() => {
          const next = (STATE.frameIdx + 1) % frames.length;
          selectTimeFrame(next);
        }, 1600);
      }
    }

    function mapFlyPadding() {
      if (window.innerWidth >= 960) {
        return { top: 90, bottom: 88, left: 420, right: 48 };
      }
      const shH = Math.min(270, document.querySelector('.sheet-island')?.getBoundingClientRect().height || 235);
      const fabH = document.querySelector('.best-fab-wrap')?.getBoundingClientRect().height || 36;
      return { top: 68, bottom: Math.round(shH + fabH + 104), left: 20, right: 20 };
    }

    function flyToBestSlope() {
      const fr = getActiveFrame();
      if (!fr) return;
      const pick = STATE.role === 'ski' ? fr.best_for_ski : fr.best_for_snowboard;
      if (!pick) return;
      if (STATE.diffFilter !== 'all') setDiffFilter('all');
      const who = STATE.role === 'ski' ? 'для лиж' : 'для борду';
      const tr = getLiveTrails().find(x => x.id === pick.trail_id);
      const why = tr && tr.wind_effect_label ? ` · ${tr.wind_effect_label.toLowerCase()}` : '';
      if (pick.score >= 5.0) {
        STATE.bestBanner = { isGood: true, text: `Найкраще ${who} (${fr.label}): ${pick.name} · ${pick.score}/10${why}` };
      } else {
        STATE.bestBanner = { isGood: false, text: `Хорошого схилу зараз немає — найменш погано ${who}: ${pick.name} (${pick.score}/10${why})` };
      }
      // On mobile keep sheet in compact peek so the illuminated trail stays clearly visible!
      selectTrail(pick.trail_id, true, false);
    }

    function colorPropForMode(mode) {
      return mode === 'ice' ? 'color_ice' : mode === 'fog' ? 'color_fog' : 'color_snow';
    }

    function setMapColorMode(mode) {
      STATE.mapColorMode = mode;
      document.querySelectorAll('.mm-btn').forEach(b => b.classList.toggle('active', b.dataset.mm === mode));
      updateMapLegend();
      if (!mapInstance) return;
      const prop = colorPropForMode(mode);
      ['pistes-core', 'pistes-core-forest', 'pistes-glow'].forEach(lyr => {
        if (mapInstance.getLayer(lyr)) {
          mapInstance.setPaintProperty(lyr, 'line-color', ['get', prop]);
        }
      });
      if (mapInstance.getLayer('zones-fill')) {
        mapInstance.setPaintProperty('zones-fill', 'fill-color', ['get', prop]);
      }
      if (mapInstance.getLayer('zones-outline')) {
        mapInstance.setPaintProperty('zones-outline', 'line-color', ['get', prop]);
      }
      getLiveSlopes().forEach(s => {
        const mk = mapMarkers[s.id];
        if (mk) mk.el.innerHTML = renderLiftPinInner(s);
      });
      refreshSubzoneMarkers();
    }

    function updateMapLegend() {
      const html = STATE.mapColorMode === 'ice'
        ? '<span><i class="dot dot-good"></i>М’яко</span><span><i class="dot dot-warn"></i>Твердо</span><span><i class="dot dot-bad"></i>Лід</span>'
        : STATE.mapColorMode === 'fog'
        ? '<span><i class="dot dot-good"></i>Видно</span><span><i class="dot dot-warn"></i>Димка</span><span><i class="dot dot-fog"></i>Молоко</span>'
        : '<span><i class="dot dot-good"></i>Добре</span><span><i class="dot dot-warn"></i>Твердо</span><span><i class="dot dot-bad"></i>Лід/тонко</span><span style="opacity:0.75;">· ━ траса · ┅ ліс · кант = складність</span>';
      const el = document.getElementById('mapLegend');
      const popLeg = document.getElementById('popLegend');
      if (el) el.innerHTML = html;
      if (popLeg) popLeg.innerHTML = html;
    }

    function shortReportDateTime(r) {
      // Convert "27.12.2026 13:23" -> "27.12 13:23"
      const raw = String(r?.updated_at_kyiv || '');
      const m = raw.match(/(\d{2}\.\d{2})\.\d{4}\s+(\d{2}:\d{2})/);
      return m ? `${m[1]} ${m[2]}` : raw;
    }

    function applyMapOfflineState(isOffline) {
      const badge = document.getElementById('mapOfflineBadge');
      if (badge) badge.classList.toggle('show', !!isOffline);
      if (!mapInstance) return;
      try {
        mapInstance.setPaintProperty('sat-layer', 'raster-opacity', isOffline ? 0.16 : 1);
        mapInstance.setPaintProperty('topo-layer', 'raster-opacity', isOffline ? 0.16 : 1);
        if (mapInstance.getLayer('hillshade')) {
          mapInstance.setLayoutProperty('hillshade', 'visibility', isOffline ? 'none' : 'visible');
        }
      } catch (_) {}
      if (isOffline) {
        try {
          mapInstance.setTerrain(null);
          mapInstance.easeTo({ pitch: 0, duration: 300 });
        } catch (_) {}
      } else {
        try {
          if (STATE.mapIs3D) {
            mapInstance.setTerrain({ source: 'terrarium-dem', exaggeration: 1.35 });
            mapInstance.easeTo({ pitch: 56, duration: 350 });
          }
        } catch (_) {}
      }
    }

    function refreshSubzoneMarkers() {
      if (!mapInstance) return;
      subzoneMarkers.forEach(item => item.marker.remove());
      subzoneMarkers = [];
      const modeProp = colorPropForMode(STATE.mapColorMode);
      const slopeMap = Object.fromEntries(getLiveSlopes().map(s => [s.id, s]));
      const list = getLiveSubzones().slice().sort((a, b) => (b.score || 0) - (a.score || 0));
      list.forEach(sz => {
        const el = document.createElement('button');
        el.className = 'slope-marker subzone-pin zoom-hidden';
        el.dataset.sectorId = sz.sector_id;
        const col = sz[modeProp] || sz.color_snow || '#E3B15A';
        const sl = slopeMap[sz.zone_id];
        const baseName = sl?.landscape_short || sz.short_label;
        const pinLabel = sl?.has_both_sectors
          ? `${baseName} · ${sz.sector === 'forest' ? 'ліс' : 'траси'}`
          : baseName;
        const tree = (sz.sector === 'forest' || Number(sl?.forest_pct || 0) >= 45) ? '<span class="sm-tree" aria-hidden="true">🌲</span>' : '';
        el.innerHTML = `<span class="dot" style="background:${col};"></span>${tree}<span>${esc(pinLabel)}</span><span class="num" style="opacity:0.78;">${sz.score}</span>`;
        el.addEventListener('click', (ev) => {
          ev.stopPropagation();
          selectSlope(sz.zone_id, true, sz.sector);
        });
        const marker = new maplibregl.Marker({ element: el, anchor: 'center' })
          .setLngLat([sz.centroid_lon, sz.centroid_lat])
          .addTo(mapInstance);
        subzoneMarkers.push({ marker, el, sz });
      });
      deconflictZoneLabels();
    }

    function init3DMap() {
      const host = document.getElementById('map3d');
      if (!host || mapInstance) return;
      if (typeof maplibregl === 'undefined') {
        host.innerHTML = '<div class="map-offline-fallback">Мапа недоступна офлайн</div>';
        return;
      }

      const r = window.__REPORT__;
      const c = r.current;
      const slopes = getLiveSlopes();
      const geo = buildEnrichedGeo();
      const startOffline = !navigator.onLine;
      const initSlope = slopes.find(x => x.id === STATE.selectedSlope) || slopes[0];
      if (initSlope && !STATE.selectedSector) {
        STATE.selectedSector = initSlope.default_sector || 'piste';
      }
      const initSectorId = `${STATE.selectedSlope}_${STATE.selectedSector || 'piste'}`;

      const style = {
        version: 8,
        sources: {
          'esri-sat': {
            type: 'raster',
            tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
            tileSize: 256,
            maxzoom: 18,
            attribution: '© Esri, Maxar, Earthstar Geographics'
          },
          'osm-topo': {
            type: 'raster',
            tiles: ['https://a.tile.opentopomap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            maxzoom: 17,
            attribution: '© OpenTopoMap, © OpenStreetMap contributors'
          },
          'terrarium-dem': {
            type: 'raster-dem',
            tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],
            tileSize: 256,
            encoding: 'terrarium',
            maxzoom: 15
          },
          'terrarium-hs': {
            type: 'raster-dem',
            tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],
            tileSize: 256,
            encoding: 'terrarium',
            maxzoom: 15
          },
          'drago-zones':  { type: 'geojson', data: geo.zones },
          'drago-pistes': { type: 'geojson', data: geo.pistes },
          'drago-lifts':  { type: 'geojson', data: geo.lifts },
          'drago-peaks':  { type: 'geojson', data: geo.peaks }
        },
        layers: [
          {
            id: 'bg-graphite',
            type: 'background',
            paint: { 'background-color': '#1B1C1A' }
          },
          {
            id: 'sat-layer',
            type: 'raster',
            source: 'esri-sat',
            paint: {
              'raster-opacity': startOffline ? 0.16 : 1,
              'raster-saturation': -0.78,
              'raster-brightness-max': 0.62,
              'raster-contrast': 0.18
            }
          },
          {
            id: 'topo-layer',
            type: 'raster',
            source: 'osm-topo',
            layout: { visibility: 'none' },
            paint: { 'raster-opacity': startOffline ? 0.16 : 1, 'raster-brightness-max': 0.85, 'raster-saturation': -0.2 }
          },
          {
            id: 'hillshade',
            type: 'hillshade',
            source: 'terrarium-hs',
            layout: { visibility: startOffline ? 'none' : 'visible' },
            paint: {
              'hillshade-exaggeration': 0.45,
              'hillshade-illumination-direction': 315,
              'hillshade-shadow-color': '#0D0E0D',
              'hillshade-highlight-color': 'rgba(237,235,229,0.35)',
              'hillshade-accent-color': '#2A2C29'
            }
          },
          {
            id: 'zones-fill',
            type: 'fill',
            source: 'drago-zones',
            paint: {
              'fill-color': ['get', 'color_snow'],
              'fill-opacity': ['case', ['==', ['get', 'zone_id'], STATE.selectedSlope], 0.24, 0.11]
            }
          },
          {
            id: 'zones-outline',
            type: 'line',
            source: 'drago-zones',
            paint: {
              'line-color': ['get', 'color_snow'],
              'line-width': ['case', ['==', ['get', 'zone_id'], STATE.selectedSlope], 2.4, 1.1],
              'line-dasharray': [3, 2],
              'line-opacity': ['case', ['==', ['get', 'zone_id'], STATE.selectedSlope], 0.92, 0.44]
            }
          },
          {
            id: 'pistes-glow',
            type: 'line',
            source: 'drago-pistes',
            filter: ['==', ['get', 'sector_id'], initSectorId],
            layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: {
              'line-color': ['get', 'color_snow'],
              'line-width': ['interpolate', ['linear'], ['zoom'], 12, 7, 15, 13],
              'line-opacity': 0.36,
              'line-blur': 4
            }
          },
          {
            id: 'pistes-casing',
            type: 'line',
            source: 'drago-pistes',
            layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: {
              'line-color': '#0D0E0D',
              'line-width': ['interpolate', ['linear'], ['zoom'], 12, 4.0, 15, 5.6],
              'line-opacity': 0.80
            }
          },
          {
            id: 'pistes-core',
            type: 'line',
            source: 'drago-pistes',
            filter: ['==', ['get', 'is_forest_line'], false],
            layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: {
              'line-color': ['get', 'color_snow'],
              'line-width': ['interpolate', ['linear'], ['zoom'], 12, 2.0, 15, 3.6],
              'line-opacity': 0.96
            }
          },
          {
            id: 'pistes-core-forest',
            type: 'line',
            source: 'drago-pistes',
            filter: ['==', ['get', 'is_forest_line'], true],
            layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: {
              'line-color': ['get', 'color_snow'],
              'line-width': ['interpolate', ['linear'], ['zoom'], 12, 2.0, 15, 3.4],
              'line-dasharray': [1.6, 1.2],
              'line-opacity': 0.94
            }
          },
          {
            id: 'pistes-diff-edge',
            type: 'line',
            source: 'drago-pistes',
            layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: {
              'line-color': ['get', 'color_diff'],
              'line-width': 0.9,
              'line-offset': 1.7,
              'line-opacity': 0.85
            }
          },
          {
            id: 'piste-selected-glow',
            type: 'line',
            source: 'drago-pistes',
            filter: ['==', ['get', 'trail_id'], '__none__'],
            layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: {
              'line-color': '#FFFFFF',
              'line-width': ['interpolate', ['linear'], ['zoom'], 12, 10, 15, 16],
              'line-blur': 6,
              'line-opacity': 0.58
            }
          },
          {
            id: 'piste-selected',
            type: 'line',
            source: 'drago-pistes',
            filter: ['==', ['get', 'trail_id'], '__none__'],
            layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: {
              'line-color': '#FFFFFF',
              'line-width': ['interpolate', ['linear'], ['zoom'], 12, 3.8, 15, 5.2],
              'line-opacity': 1
            }
          },
          {
            id: 'pistes-hit',
            type: 'line',
            source: 'drago-pistes',
            paint: { 'line-color': '#ffffff', 'line-width': 22, 'line-opacity': 0.01 }
          },
          {
            id: 'lifts-line',
            type: 'line',
            source: 'drago-lifts',
            paint: {
              'line-color': '#EDEBE5',
              'line-width': 1.4,
              'line-dasharray': [2.5, 2.5],
              'line-opacity': 0.65
            }
          }
        ],
        terrain: startOffline ? undefined : { source: 'terrarium-dem', exaggeration: 1.35 },
        sky: {
          'sky-color': c.fog.top_1700.score >= 60 ? '#4B4E4A' : '#18212B',
          'horizon-color': c.fog.top_1700.score >= 60 ? '#9E9B92' : '#2E3430',
          'fog-color': c.fog.top_1700.score >= 60 ? '#B7B3A8' : '#151715',
          'fog-ground-blend': c.fog.top_1700.score >= 60 ? 0.55 : 0.2
        }
      };

      const initZoom = window.innerWidth < 700 ? 12.55 : 13.25;
      mapInstance = new maplibregl.Map({
        container: 'map3d',
        style,
        center: [24.2360, 48.2428],
        zoom: initZoom,
        pitch: startOffline ? 0 : 56,
        bearing: -68,
        maxPitch: 75,
        cooperativeGestures: true,
        attributionControl: true
      });
      if (startOffline) {
        const badge = document.getElementById('mapOfflineBadge');
        if (badge) badge.classList.add('show');
      }
      mapInstance.on('error', (ev) => {
        if (!navigator.onLine || (ev && ev.sourceId === 'esri-sat')) {
          applyMapOfflineState(true);
        }
      });

      // Attach lift pins & subzone markers immediately (don't wait for slow DEM/sat tiles!)
      slopes.forEach(s => {
        const el = document.createElement('button');
        el.className = `slope-marker lift-pin ${s.has_both_sectors ? 'split-pin' : ''} ${s.id === STATE.selectedSlope ? 'active' : ''}`;
        el.innerHTML = renderLiftPinInner(s);
        el.addEventListener('click', (ev) => {
          ev.stopPropagation();
          selectSlope(s.id, true);
        });
        const marker = new maplibregl.Marker({ element: el, anchor: 'bottom' })
          .setLngLat([s.lon, s.lat])
          .addTo(mapInstance);
        mapMarkers[s.id] = { marker, el };
      });
      refreshSubzoneMarkers();

      // Subtle mountain peak labels (skip Zhandarm peaks since interactive Zhandarm pin sits there)
      (geo.peaks.features || []).forEach(pk => {
        const pname = pk.properties.name || '';
        if (pname.includes('Жандарм')) return;
        const el = document.createElement('div');
        el.style.cssText = 'font-size:10.5px;font-weight:500;color:rgba(237,235,229,0.68);text-shadow:0 1px 5px #000;pointer-events:none;white-space:nowrap;letter-spacing:0.01em;';
        el.textContent = `${pname}${pk.properties.ele ? ' · ' + pk.properties.ele + ' м' : ''}`;
        new maplibregl.Marker({ element: el, anchor: 'bottom' })
          .setLngLat(pk.geometry.coordinates)
          .addTo(mapInstance);
      });

      mapInstance.on('load', () => {
        mapInstance.on('click', () => closeLayersPop());
        mapInstance.on('click', 'zones-fill', (e) => {
          const hitPistes = mapInstance.queryRenderedFeatures(e.point, { layers: ['pistes-hit'] });
          if (hitPistes && hitPistes.length) return;
          const f = e.features && e.features[0];
          const zid = f?.properties?.zone_id;
          if (zid) selectSlope(zid, true);
        });
        mapInstance.on('click', 'pistes-hit', (e) => {
          const f = e.features && e.features[0];
          if (!f) return;
          const tid = f.properties.trail_id;
          STATE.bestBanner = null;
          if (tid) selectTrail(tid, true, window.innerWidth >= 960);
        });

        mapInstance.on('mouseenter', 'pistes-hit', () => { mapInstance.getCanvas().style.cursor = 'pointer'; });
        mapInstance.on('mouseleave', 'pistes-hit', () => { mapInstance.getCanvas().style.cursor = ''; });

        mapInstance.on('rotate', updateWindCompass);
        mapInstance.on('moveend', () => requestAnimationFrame(deconflictZoneLabels));
        mapInstance.on('zoom', () => requestAnimationFrame(deconflictZoneLabels));
        mapInstance.on('zoomend', () => requestAnimationFrame(deconflictZoneLabels));
        mapInstance.on('idle', () => requestAnimationFrame(deconflictZoneLabels));
        initWindStreamlines();
        updateWindCompass();
        setTimeout(deconflictZoneLabels, 350);
      });
    }

    function deconflictZoneLabels() {
      const zoom = mapInstance ? mapInstance.getZoom() : 13;
      const showSubzones = zoom >= 14.2;

      const placed = [];
      ['.map-hud-tl', '.map-hud-tr', '.best-fab-wrap'].forEach(sel => {
        const node = document.querySelector(sel);
        if (!node) return;
        const rc = node.getBoundingClientRect();
        if (rc.width > 0 && rc.height > 0) placed.push(rc);
      });

      // Zoom < 14.2 -> 6 dual-half lift pins; Zoom >= 14.2 -> lift pins hide, subzone labels appear!
      const priority = [STATE.selectedSlope, 'stih', 'zhandarm', 'oaza', 'zhuravel', 'chaika', 'vershyna'];
      const seen = new Set();
      const order = priority.filter(id => {
        if (!id || seen.has(id) || !mapMarkers[id]) return false;
        seen.add(id);
        return true;
      });
      for (const id of order) {
        const el = mapMarkers[id].el;
        el.classList.toggle('zoom-hidden', showSubzones);
        el.classList.remove('collided');
        if (showSubzones) continue;
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        const pad = 6;
        const overlaps = placed.some(p => !(r.right + pad < p.left || r.left - pad > p.right || r.bottom + pad < p.top || r.top - pad > p.bottom));
        if (overlaps && id !== STATE.selectedSlope) {
          el.classList.add('collided');
        } else {
          placed.push(r);
        }
      }

      const activeSecId = `${STATE.selectedSlope}_${STATE.selectedSector || 'piste'}`;
      subzoneMarkers.forEach(({ el, sz }) => {
        el.classList.toggle('zoom-hidden', !showSubzones);
        el.classList.toggle('active', sz.sector_id === activeSecId);
        el.classList.remove('collided');
        if (!showSubzones) return;
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) return;
        const pad = 6;
        const overlaps = placed.some(p => !(r.right + pad < p.left || r.left - pad > p.right || r.bottom + pad < p.top || r.top - pad > p.bottom));
        if (overlaps && sz.sector_id !== activeSecId) {
          el.classList.add('collided');
        } else {
          placed.push(r);
        }
      });
    }

    function updateMapHighlights() {
      if (!mapInstance || !mapInstance.getLayer('piste-selected')) return;
      const hasTrail = Boolean(STATE.selectedTrailId);
      const secId = `${STATE.selectedSlope}_${STATE.selectedSector || 'piste'}`;
      mapInstance.setFilter('piste-selected', ['==', ['get', 'trail_id'], STATE.selectedTrailId || '__none__']);
      mapInstance.setFilter('piste-selected-glow', ['==', ['get', 'trail_id'], STATE.selectedTrailId || '__none__']);
      if (mapInstance.getLayer('zones-fill')) {
        mapInstance.setPaintProperty('zones-fill', 'fill-opacity', ['case', ['==', ['get', 'zone_id'], STATE.selectedSlope], 0.25, 0.11]);
      }
      if (mapInstance.getLayer('zones-outline')) {
        mapInstance.setPaintProperty('zones-outline', 'line-width', ['case', ['==', ['get', 'zone_id'], STATE.selectedSlope], 2.5, 1.1]);
        mapInstance.setPaintProperty('zones-outline', 'line-opacity', ['case', ['==', ['get', 'zone_id'], STATE.selectedSlope], 0.94, 0.44]);
      }
      if (mapInstance.getLayer('pistes-glow')) {
        mapInstance.setFilter('pistes-glow', ['==', ['get', 'sector_id'], secId]);
        mapInstance.setPaintProperty('pistes-glow', 'line-opacity', hasTrail ? 0.08 : 0.36);
      }
      if (mapInstance.getLayer('pistes-core')) {
        mapInstance.setPaintProperty('pistes-core', 'line-opacity', hasTrail ? 0.28 : 0.96);
        mapInstance.setPaintProperty('pistes-core-forest', 'line-opacity', hasTrail ? 0.25 : 0.94);
        mapInstance.setPaintProperty('pistes-casing', 'line-opacity', hasTrail ? 0.35 : 0.80);
        mapInstance.setPaintProperty('pistes-diff-edge', 'line-opacity', hasTrail ? 0.22 : 0.85);
      }
      deconflictZoneLabels();
    }

    function selectSlope(id, fly = true, forcedSector = null) {
      stopTrailFlythrough();
      STATE.selectedSlope = id;
      STATE.selectedTrailId = null;
      STATE.bestBanner = null;
      const slopes = getLiveSlopes();
      const s = slopes.find(x => x.id === id) || slopes[0];
      if (!s) return;
      if (forcedSector && s.sectors && s.sectors[forcedSector]) {
        STATE.selectedSector = forcedSector;
      } else {
        STATE.selectedSector = s.default_sector || (s.sectors?.piste ? 'piste' : 'forest');
      }

      Object.entries(mapMarkers).forEach(([k, obj]) => obj.el.classList.toggle('active', k === id));

      updateMapHighlights();
      renderSlopeSheet(s);
      renderHubZonesGrid();
      renderHubZoneInspector();
      if (hero3dApi && hero3dApi.setSelectedZone && STATE.satMapOpen) {
        hero3dApi.setSelectedZone(id, false);
      }
      if (window.__REPORT__.snow_pie?.zone_profiles?.[id]) {
        STATE.pieZone = id;
        renderSnowPie();
      }

      if (fly && mapInstance) {
        const sec = s.sectors && s.sectors[STATE.selectedSector];
        const targetLng = (forcedSector && sec) ? sec.centroid_lon : s.lon;
        const targetLat = (forcedSector && sec) ? sec.centroid_lat : s.lat;
        mapInstance.flyTo({
          center: [targetLng, targetLat],
          zoom: Math.min(s.zoom || 14.2, 14.4),
          pitch: STATE.mapIs3D ? (s.pitch || 58) : 0,
          bearing: STATE.mapIs3D ? (s.bearing || -72) : 0,
          padding: mapFlyPadding(),
          duration: 950,
          essential: true
        });
      }
    }

    function selectLiftSector(sectorKey) {
      const s = getLiveSlopes().find(x => x.id === STATE.selectedSlope);
      if (!s || !s.sectors || !s.sectors[sectorKey]) return;
      STATE.selectedSector = sectorKey;
      STATE.selectedTrailId = null;
      updateMapHighlights();
      renderSlopeSheet(s);
      renderHubZonesGrid();
      renderHubZoneInspector();
      if (window.__REPORT__.snow_pie?.zone_profiles?.[s.id]) {
        STATE.pieZone = s.id;
        renderSnowPie();
      }
    }

    function jumpToSnowPie(profileOrZoneId) {
      const sp = window.__REPORT__.snow_pie;
      if (profileOrZoneId && sp?.zone_profiles?.[profileOrZoneId]) {
        STATE.pieZone = profileOrZoneId;
        renderSnowPie();
      } else if (profileOrZoneId && sp?.profiles?.[profileOrZoneId]) {
        STATE.pieProfile = profileOrZoneId;
        renderSnowPie();
      }
      document.getElementById('snowPieBox')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }

    function selectTrail(tid, fly = true, expandMobile = false) {
      stopTrailFlythrough();
      const trails = getLiveTrails();
      const t = trails.find(x => x.id === tid);
      if (!t) return;
      STATE.selectedTrailId = tid;
      STATE.selectedSlope = t.zone_id;
      STATE.selectedSector = t.sector || 'piste';
      STATE.sheetMode = window.innerWidth >= 960 ? 'expanded' : (expandMobile ? 'expanded' : 'peek');
      STATE.sheetExpanded = STATE.sheetMode === 'expanded';

      Object.entries(mapMarkers).forEach(([k, obj]) => obj.el.classList.toggle('active', k === t.zone_id));

      updateMapHighlights();
      renderTrailSheet(t);
      if (window.__REPORT__.snow_pie?.zone_profiles?.[t.zone_id]) {
        STATE.pieZone = t.zone_id;
        renderSnowPie();
      }
      const sh = document.getElementById('slopeSheet');
      if (sh) {
        sh.classList.toggle('expanded', STATE.sheetMode === 'expanded');
        sh.classList.toggle('collapsed', STATE.sheetMode === 'collapsed');
      }

      if (fly && mapInstance) {
        mapInstance.flyTo({
          center: [t.mid_lon, t.mid_lat],
          zoom: window.innerWidth < 960 ? 14.25 : 14.65,
          pitch: STATE.mapIs3D ? 58 : 0,
          padding: mapFlyPadding(),
          duration: 950,
          essential: true
        });
      }
    }

    function setSheetMode(mode) {
      if (window.innerWidth >= 960) return;
      const valid = ['collapsed', 'peek', 'expanded'];
      STATE.sheetMode = valid.includes(mode) ? mode : 'peek';
      STATE.sheetExpanded = STATE.sheetMode === 'expanded';
      const sh = document.getElementById('slopeSheet');
      if (sh) {
        sh.classList.toggle('collapsed', STATE.sheetMode === 'collapsed');
        sh.classList.toggle('expanded', STATE.sheetMode === 'expanded');
      }
      if (!STATE.selectedTrailId) {
        const s = getLiveSlopes().find(x => x.id === STATE.selectedSlope);
        if (s) renderSlopeSheet(s);
      }
    }

    function toggleSheet() {
      if (STATE.sheetMode === 'collapsed') setSheetMode('peek');
      else if (STATE.sheetMode === 'peek') setSheetMode('expanded');
      else setSheetMode('peek');
    }

    function initSheetSwipe() {
      const handle = document.getElementById('sheetHandleWrap');
      if (!handle || handle.dataset.swipeReady) return;
      handle.dataset.swipeReady = '1';
      let startY = 0, active = false;
      handle.addEventListener('pointerdown', (ev) => {
        startY = ev.clientY;
        active = true;
        try { handle.setPointerCapture(ev.pointerId); } catch (_) {}
      });
      const done = (ev) => {
        if (!active) return;
        active = false;
        try { handle.releasePointerCapture(ev.pointerId); } catch (_) {}
        const dy = ev.clientY - startY;
        if (Math.abs(dy) <= 10) {
          toggleSheet();
        } else if (dy < -24) {
          setSheetMode(STATE.sheetMode === 'collapsed' ? 'peek' : 'expanded');
        } else if (dy > 24) {
          setSheetMode(STATE.sheetMode === 'expanded' ? 'peek' : 'collapsed');
        }
      };
      handle.addEventListener('pointerup', done);
      handle.addEventListener('pointercancel', done);
    }

    function _trailBearingDeg(a, b) {
      const toRad = Math.PI / 180;
      const lon1 = a[0] * toRad, lat1 = a[1] * toRad;
      const lon2 = b[0] * toRad, lat2 = b[1] * toRad;
      const y = Math.sin(lon2 - lon1) * Math.cos(lat2);
      const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(lon2 - lon1);
      return ((Math.atan2(y, x) * 180 / Math.PI) + 360) % 360;
    }

    function _getTrailCoords(tid) {
      const feats = window.__GEO__?.pistes?.features || [];
      const f = feats.find(ft => ft.properties?.trail_id === tid);
      if (!f || !f.geometry) return [];
      if (f.geometry.type === 'LineString') return f.geometry.coordinates || [];
      if (f.geometry.type === 'MultiLineString') {
        const parts = f.geometry.coordinates || [];
        return parts.slice().sort((a, b) => b.length - a.length)[0] || [];
      }
      return [];
    }

    function stopTrailFlythrough() {
      if (flyTimer) { clearTimeout(flyTimer); flyTimer = null; }
      const wasFlying = STATE.flyingTrailId;
      STATE.flyingTrailId = null;
      const btn = document.getElementById('btnTrailFly');
      if (btn) {
        btn.classList.remove('flying');
        btn.textContent = '▶ Пролетіти трасу в 3D';
      }
      return Boolean(wasFlying);
    }

    function toggleTrailFlythrough(tid) {
      if (STATE.flyingTrailId === tid) {
        stopTrailFlythrough();
        return;
      }
      stopTrailFlythrough();
      if (!mapInstance || !navigator.onLine) {
        showToast('3D-проліт потребує інтернету для рельєфу');
        return;
      }
      const rawCoords = _getTrailCoords(tid);
      if (rawCoords.length < 2) {
        showToast('Немає точок маршруту для прольоту');
        return;
      }
      let coords = rawCoords.slice();
      // Ensure downhill direction (top -> bottom) using terrain elevation or SW->NE Dragobrat slope gradient
      try {
        const e0 = mapInstance.queryTerrainElevation ? mapInstance.queryTerrainElevation(coords[0]) : null;
        const e1 = mapInstance.queryTerrainElevation ? mapInstance.queryTerrainElevation(coords[coords.length - 1]) : null;
        if (typeof e0 === 'number' && typeof e1 === 'number' && e0 < e1) {
          coords.reverse();
        } else if ((e0 === null || e1 === null) && coords[0][0] > coords[coords.length - 1][0]) {
          // Higher ridge (Stih/Zhandarm) is further West (smaller lon) on Dragobrat
          coords.reverse();
        }
      } catch (_) {}

      // Resample to 10 smooth waypoints along the trail
      const steps = 10;
      const pts = [];
      for (let i = 0; i < steps; i++) {
        const fIdx = (i / (steps - 1)) * (coords.length - 1);
        const i0 = Math.floor(fIdx);
        const i1 = Math.min(coords.length - 1, i0 + 1);
        const t = fIdx - i0;
        pts.push([
          coords[i0][0] + (coords[i1][0] - coords[i0][0]) * t,
          coords[i0][1] + (coords[i1][1] - coords[i0][1]) * t,
        ]);
      }

      if (!STATE.mapIs3D) toggleMap3D();
      if (window.innerWidth < 960) setSheetMode('collapsed');
      STATE.flyingTrailId = tid;
      const btn = document.getElementById('btnTrailFly');
      if (btn) {
        btn.classList.add('flying');
        btn.textContent = '■ Зупинити проліт';
      }

      const cancelOnTouch = () => stopTrailFlythrough();
      mapInstance.once('dragstart', cancelOnTouch);
      mapInstance.once('touchstart', cancelOnTouch);

      let idx = 0;
      const stepFly = () => {
        if (STATE.flyingTrailId !== tid || !mapInstance) return;
        if (idx >= pts.length) {
          stopTrailFlythrough();
          mapInstance.easeTo({ zoom: 14.3, pitch: 56, duration: 700 });
          return;
        }
        const curPt = pts[idx];
        const nextPt = pts[Math.min(pts.length - 1, idx + 1)];
        const prevPt = pts[Math.max(0, idx - 1)];
        const bearing = idx < pts.length - 1 ? _trailBearingDeg(curPt, nextPt) : _trailBearingDeg(prevPt, curPt);
        mapInstance.easeTo({
          center: curPt,
          bearing,
          pitch: 66,
          zoom: 15.25,
          duration: idx === 0 ? 750 : 620,
          easing: t => t,
        });
        idx++;
        flyTimer = setTimeout(stepFly, idx === 1 ? 760 : 610);
      };
      stepFly();
    }

    function toggleMap3D() {
      STATE.mapIs3D = !STATE.mapIs3D;
      document.getElementById('btn3D')?.classList.toggle('active', STATE.mapIs3D);
      if (!mapInstance) return;
      if (STATE.mapIs3D) {
        mapInstance.setTerrain({ source: 'terrarium-dem', exaggeration: 1.35 });
        mapInstance.easeTo({ pitch: 60, bearing: -78, duration: 700 });
      } else {
        mapInstance.setTerrain(null);
        mapInstance.easeTo({ pitch: 0, bearing: 0, duration: 700 });
      }
    }

    function toggleMapLayer(target) {
      STATE.mapLayer = target ? target : (STATE.mapLayer === 'sat' ? 'topo' : 'sat');
      document.getElementById('lpSat')?.classList.toggle('active', STATE.mapLayer === 'sat');
      document.getElementById('lpTopo')?.classList.toggle('active', STATE.mapLayer === 'topo');
      if (!mapInstance) return;
      mapInstance.setLayoutProperty('sat-layer', 'visibility', STATE.mapLayer === 'sat' ? 'visible' : 'none');
      mapInstance.setLayoutProperty('topo-layer', 'visibility', STATE.mapLayer === 'topo' ? 'visible' : 'none');
    }

    function resetMapNorth() {
      stopTrailFlythrough();
      if (!mapInstance) return;
      mapInstance.flyTo({
        center: [24.2360, 48.2428],
        zoom: window.innerWidth < 700 ? 12.55 : 13.25,
        pitch: STATE.mapIs3D ? 56 : 0,
        bearing: STATE.mapIs3D ? -68 : 0,
        duration: 900
      });
    }

    function toggleMapFullscreen() {
      STATE.mapFullscreen = !STATE.mapFullscreen;
      document.getElementById('sec-map')?.classList.toggle('fullscreen', STATE.mapFullscreen);
      document.getElementById('btnFS')?.classList.toggle('active', STATE.mapFullscreen);
      setTimeout(() => { if (mapInstance) mapInstance.resize(); }, 80);
    }

    function fmtTemp(v) {
      const n = Math.round(Number(v));
      return n < 0 ? `−${Math.abs(n)}°` : `${n}°`;
    }
    function fmtTemp1(v) {
      const n = Number(v);
      const rounded = Math.round(n * 10) / 10;
      if (Object.is(rounded, -0) || rounded === 0) return '0°C';
      return rounded < 0 ? `−${Math.abs(rounded).toFixed(1)}°C` : `${rounded.toFixed(1)}°C`;
    }
    function fmtRange(lo, hi) {
      const a = Math.round(Number(lo));
      const b = Math.round(Number(hi));
      return a === b ? fmtTemp(a) : `${fmtTemp(a)}…${fmtTemp(b)}`;
    }

    function renderSlopeSheet(s) {
      const sh = document.getElementById('slopeSheet');
      if (!sh || !s) return;
      sh.classList.remove('is-trail');
      const fr = getActiveFrame();
      const timeTag = fr && STATE.frameIdx > 0 ? ` · ${fr.label}` : '';
      const cams = window.__REPORT__.webcams || [];
      const cam = s.cam_slug ? cams.find(x => x.slug === s.cam_slug) : cams[0];
      const sectors = s.sectors || {};
      const activeSecKey = (STATE.selectedSector && sectors[STATE.selectedSector])
        ? STATE.selectedSector
        : (s.default_sector && sectors[s.default_sector] ? s.default_sector : Object.keys(sectors)[0] || 'piste');
      STATE.selectedSector = activeSecKey;
      const sec = sectors[activeSecKey] || null;
      const isDesk = window.innerWidth >= 960;

      const zoneTrails = getLiveTrails()
        .filter(t => t.zone_id === s.id && !t.hidden && (!sec || t.sector === activeSecKey) && (STATE.diffFilter === 'all' || t.difficulty === STATE.diffFilter))
        .sort((a, b) => b.length_m - a.length_m);

      let sectorSwitchHtml = '';
      if (s.has_both_sectors && sectors.piste && sectors.forest) {
        const sp = sectors.piste;
        const sf = sectors.forest;
        if (isDesk) {
          sectorSwitchHtml = `
            <div class="sector-compare-grid">
              <button class="sector-cmp-card ${activeSecKey === 'piste' ? 'active' : ''}" onclick="selectLiftSector('piste')">
                <div class="sector-cmp-top">
                  <span><span class="dot" style="background:${sp.color_snow};margin-right:5px;"></span>Траси</span>
                  <span class="num">${sp.score}/10</span>
                </div>
                <div class="sector-cmp-sub">${esc(sp.snow_feel)} · ${sp.trail_count} трас</div>
              </button>
              <button class="sector-cmp-card ${activeSecKey === 'forest' ? 'active' : ''}" onclick="selectLiftSector('forest')">
                <div class="sector-cmp-top">
                  <span><span class="dot" style="background:${sf.color_snow};margin-right:5px;"></span>Ліс 🌲</span>
                  <span class="num">${sf.score}/10</span>
                </div>
                <div class="sector-cmp-sub">${esc(sf.snow_feel)} · ${sf.trail_count} лін.</div>
              </button>
            </div>
            ${s.sector_diff_note ? `<div class="sector-diff-note">${esc(s.sector_diff_note)}</div>` : ''}
          `;
        } else {
          sectorSwitchHtml = `
            <div class="sector-bar">
              <div class="sector-seg" role="tablist" aria-label="Сектор витягу">
                <button class="sector-btn ${activeSecKey === 'piste' ? 'active' : ''}" data-sec="piste" onclick="selectLiftSector('piste')">
                  <span class="dot" style="background:${sp.color_snow};width:6px;height:6px;"></span>Траси <span class="num">${sp.score}</span>
                </button>
                <button class="sector-btn ${activeSecKey === 'forest' ? 'active' : ''}" data-sec="forest" onclick="selectLiftSector('forest')">
                  <span class="dot" style="background:${sf.color_snow};width:6px;height:6px;"></span>Ліс 🌲 <span class="num">${sf.score}</span>
                </button>
              </div>
              ${s.sector_diff_note ? `<span class="sector-diff-note">${esc(s.sector_diff_note)}</span>` : ''}
            </div>
          `;
        }
      }

      const dispStatus = sec ? sec.status : s.status;
      const dispStatusLabel = sec ? sec.status_label : s.status_label;
      const dispSummary = sec ? sec.summary : s.plain_summary;
      const dispSb = sec ? sec.sb_score : s.sb_score;
      const dispSki = sec ? sec.ski_score : s.ski_score;
      const dispIce = sec ? sec.ice_score : s.ice_score;
      const dispWind = sec ? sec.wind_kmh : s.wind_kmh;
      const dispElev = sec ? sec.elevation : s.elevation;
      const zoneTitle = (STATE.sheetExpanded || isDesk)
        ? (s.landscape_name || s.name)
        : (s.landscape_short || s.short_name);
      const zoneSub = `${dispElev} · ${s.lifts_hint || s.lifts}`;
      const simZones = window.__REPORT__.terrain_sim?.zones || {};
      const sz = simZones[s.id] || null;
      const zp = window.__REPORT__.snow_pie?.zone_profiles?.[s.id] || null;
      const hasCrust = Boolean(zp?.has_buried_crust);
      const iceLabel = dispIce >= 70
        ? 'Дуже слизько / лід'
        : hasCrust
          ? 'Скоринка під снігом'
          : dispIce >= 48
            ? 'Твердо / скоринка'
            : dispIce >= 28
              ? 'Щільний сніг'
              : dispIce >= 15
                ? 'Мало льоду'
                : 'М’яко, без льоду';
      const physStripHtml = sz ? (() => {
        const wd = Number(sz.sim_wind_delta_cm || 0);
        const wdChip = wd >= 1.5
          ? `<span class="zp-chip drift num">вітер +${wd.toFixed(0)} см</span>`
          : wd <= -1.5
            ? `<span class="zp-chip scour num">вітер −${Math.abs(wd).toFixed(0)} см</span>`
            : `<span class="zp-chip num">вітер рівно</span>`;
        const surfWarn = hasCrust || /скорин|здуто|тверд|мокр/i.test(String(sz.sim_surface_label || ''));
        return `
          <div class="zone-phys-strip">
            <span class="zp-chip ${surfWarn ? 'surf-warn' : 'surf'}">${esc(sz.sim_surface_label)}</span>
            <span class="zp-chip num">схил ${esc(sz.aspect_ua)} · ${Math.round(sz.slope_deg)}°</span>
            <span class="zp-chip num">${sz.forest_pct}% лісу</span>
            ${wdChip}
          </div>
        `;
      })() : '';
      const inlinePieHtml = buildInlineSnowPieHtml(s.id, null);
      const pluralUa = (n, one, few, many) => {
        const m10 = n % 10, m100 = n % 100;
        if (m10 === 1 && m100 !== 11) return one;
        if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
        return many;
      };
      const secNoun = activeSecKey === 'forest'
        ? pluralUa(zoneTrails.length, 'лісова лінія', 'лісові лінії', 'лісових ліній')
        : pluralUa(zoneTrails.length, 'траса', 'траси', 'трас');

      const trailsHtml = zoneTrails.length ? `
        <div class="trails-head">
          <span>${activeSecKey === 'forest' ? 'Ліс / поза трасою' : 'Траси витягу'} (${zoneTrails.length})</span>
          <span style="font-weight:400;color:var(--text-3);">тап — підсвітити</span>
        </div>
        <div class="trails-list">
          ${zoneTrails.map(t => `
            <button class="trail-row" onclick="selectTrail('${esc(t.id)}', true)">
              <div class="trail-row-l">
                <span class="dot" style="background:${t.color_snow};"></span>
                <div style="min-width:0;">
                  <div class="trail-row-name">${esc(t.name)}</div>
                  <div class="trail-row-sub num">${esc(t.difficulty_ua)} · ${t.length_m} м · ${t.elev_top}→${t.elev_bot} м</div>
                </div>
              </div>
              <div class="trail-row-r">${esc(t.snow_feel)}</div>
            </button>
          `).join('')}
        </div>
      ` : '';

      sh.innerHTML = `
        <div class="sheet-head" onclick="toggleSheet()">
          <div class="sheet-title-wrap">
            <div class="sheet-title">${esc(zoneTitle)}${esc(timeTag)}</div>
            <div class="sheet-meta">${esc(zoneSub)}</div>
          </div>
          <div class="sheet-status ${statusColorClass(dispStatus)}">
            <span class="dot ${statusDotClass(dispStatus)}"></span>
            <span>${esc(dispStatusLabel)}</span>
          </div>
        </div>
        <div class="sheet-body">
          ${sectorSwitchHtml}
          <div class="sheet-plain">${esc(dispSummary)}</div>
          ${physStripHtml}
          <button class="sheet-more-btn" onclick="toggleSheet()">Пиріг снігу зони · ${zoneTrails.length} ${secNoun} і камера ${ICONS.chevronUp}</button>
          <div class="sheet-extra">
            ${inlinePieHtml}
            <div class="sheet-metrics">
              <div class="sm-item">
                <span class="sm-k">Сноуборд · Лижі</span>
                <span class="sm-v num">Борд ${dispSb} · Лижі ${dispSki}</span>
              </div>
              <div class="sm-item">
                <span class="sm-k">Покриття й лід</span>
                <span class="sm-v num">${esc(iceLabel)} (${dispIce}%)</span>
              </div>
              <div class="sm-item">
                <span class="sm-k">Видимість тут</span>
                <span class="sm-v">${esc(s.fog_word)}</span>
              </div>
              <div class="sm-item">
                <span class="sm-k">Температура й вітер</span>
                <span class="sm-v num">${fmtTemp(s.temp_c)} · ${dispWind} км/г</span>
              </div>
            </div>
            ${cam ? `
              <div class="sheet-cam" onclick="openLightboxBySlug('${esc(cam.slug)}')">
                <img src="${esc(cam.local_path || cam.url)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" />
                <div class="sheet-cam-cap">
                  <span>${esc(cam.name)}</span>
                  <span class="num">${esc(cam.captured_time)} · ${esc(cam.age_label)}</span>
                </div>
              </div>
            ` : ''}
            ${trailsHtml}
          </div>
        </div>
      `;
    }

    function renderTrailSheet(t) {
      const sh = document.getElementById('slopeSheet');
      if (!sh || !t) return;
      sh.classList.add('is-trail');
      const fr = getActiveFrame();
      const timeTag = fr && STATE.frameIdx > 0 ? ` · ${fr.label}` : '';
      const parent = getLiveSlopes().find(s => s.id === t.zone_id);
      const cams = window.__REPORT__.webcams || [];
      const cam = parent && parent.cam_slug ? cams.find(x => x.slug === parent.cam_slug) : cams[0];
      const bannerHtml = STATE.bestBanner ? `
        <div class="best-inline-banner ${STATE.bestBanner.isGood ? 'good' : ''}">
          ${ICONS.spark}
          <span>${esc(STATE.bestBanner.text)}</span>
        </div>
      ` : '';
      const canFly3D = navigator.onLine && Number(t.fog_score || 0) < 78 && _getTrailCoords(t.id).length >= 2;
      const flyBtnHtml = canFly3D ? `
        <button id="btnTrailFly" class="fly-trail-btn ${STATE.flyingTrailId === t.id ? 'flying' : ''}" onclick="toggleTrailFlythrough('${esc(t.id)}')">
          ${STATE.flyingTrailId === t.id ? '■ Зупинити проліт' : '▶ Пролетіти трасу в 3D'}
        </button>
      ` : '';
      sh.innerHTML = `
        ${bannerHtml}
        <button class="back-zone-btn" onclick="selectSlope('${esc(t.zone_id)}', false)">← До зони «${esc(parent ? (parent.landscape_short || parent.short_name) : t.zone_id)}»</button>
        <div class="sheet-head" onclick="toggleSheet()">
          <div class="sheet-title-wrap">
            <div class="sheet-title">${esc(t.name)}${esc(timeTag)}</div>
            <div class="sheet-meta num">${esc(t.difficulty_ua)} · ${t.length_m} м · ${t.elev_top}→${t.elev_bot} м · ${t.steep_deg}° · ${esc(t.aspect)}</div>
          </div>
          <div class="sheet-status ${statusColorClass(t.status)}">
            <span class="dot" style="background:${t.color_snow};"></span>
            <span>${esc(t.snow_feel)}</span>
          </div>
        </div>
        <div class="sheet-body">
          <div class="sheet-plain">${esc(t.summary)}</div>
          ${flyBtnHtml}
          <button class="sheet-more-btn" onclick="toggleSheet()">Пиріг снігу зони, вітер і камера ${ICONS.chevronUp}</button>
          <div class="sheet-extra">
            ${buildInlineSnowPieHtml(t.zone_id, t)}
            <div class="sheet-metrics">
              <div class="sm-item">
                <span class="sm-k">Сноуборд · Лижі</span>
                <span class="sm-v num">Борд ${t.sb_score} · Лижі ${t.ski_score}</span>
              </div>
              <div class="sm-item">
                <span class="sm-k">Ризик льоду тут</span>
                <span class="sm-v num">${t.ice_score}%</span>
              </div>
              <div class="sm-item">
                <span class="sm-k">Туман на трасі</span>
                <span class="sm-v">${esc(t.fog_label)}</span>
              </div>
              <div class="sm-item">
                <span class="sm-k">Вітер на схилі</span>
                <span class="sm-v">${esc(t.wind_effect_label || (t.forest ? 'Захищено лісом' : 'Відкритий схил'))}</span>
              </div>
            </div>
            ${cam ? `
              <div class="sheet-cam" onclick="openLightboxBySlug('${esc(cam.slug)}')">
                <img src="${esc(cam.local_path || cam.url)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" />
                <div class="sheet-cam-cap">
                  <span>Найближча камера: ${esc(cam.name)}</span>
                  <span class="num">${esc(cam.captured_time)}</span>
                </div>
              </div>
            ` : ''}
          </div>
        </div>
      `;
    }

    function renderHourlyStrip() {
      const r = window.__REPORT__;
      const days = r.forecast_days || [];
      const sel = days[STATE.selectedDayIdx] || days[0];
      const items = (sel && sel.hourly_strip && sel.hourly_strip.length)
        ? sel.hourly_strip
        : (STATE.selectedDayIdx === 0 ? (r.hourly_today || []) : (r.hourly_tomorrow || []));
      const sub = document.getElementById('hourlySub');
      if (sub && sel) {
        sub.textContent = `на ${sel.weekday_ua}, ${sel.display_date} · 1700 м · видимість і сніг`;
      }
      const el = document.getElementById('hourlyRow');
      if (!el) return;
      el.innerHTML = items.map(h => {
        const isNow = STATE.selectedDayIdx === 0 && !!h.is_now;
        const visPct = Math.max(10, Math.min(100, Math.round((h.vis_top_km / 10) * 100)));
        return `
          <div class="h-cell ${isNow ? 'now' : ''}">
            <div class="h-time num">${isNow ? 'Зараз' : esc(h.hour)}</div>
            <div class="h-icon">${weatherSvgIcon(h)}</div>
            <div class="h-temp num">${fmtTemp(h.temp_top)}</div>
            <div class="h-sub num">${h.snow_cm > 0 ? `+${h.snow_cm} см` : `${h.gust_top_kmh} км/г`}</div>
            <div class="vis-bar" title="Видимість ${h.vis_top_km} км">
              <div class="vis-fill ${h.fog_top_score >= 65 ? 'milk' : ''}" style="width:${visPct}%"></div>
            </div>
            <div class="h-sub num">${h.fog_top_score >= 70 ? 'молоко' : `${h.vis_top_km} км`}</div>
          </div>
        `;
      }).join('');
    }

    function selectDay(idx) {
      STATE.selectedDayIdx = idx;
      renderDaysSection();
      renderGearChecklist(false);
      renderHourlyStrip();
    }

    function scoreBarColor(sc) {
      if (sc >= 6.0) return '#8DCB8F';
      if (sc >= 4.2) return '#E3B15A';
      return '#D97059';
    }

    function renderDaysSection() {
      const r = window.__REPORT__;
      const days = r.forecast_days || [];
      const sel = days[STATE.selectedDayIdx] || days[0];
      const tw = r.trip_window || { has_window: false, headline: r.best_day?.headline || '' };

      const ban = document.getElementById('tripBanner');
      if (ban) {
        ban.innerHTML = `
          <span class="trip-banner-main">
            <span class="dot ${tw.has_window ? 'dot-good' : 'dot-mute'}"></span>
            <span class="${tw.has_window ? 'st-good' : ''}">${esc(tw.headline)}</span>
          </span>
          ${tw.closest_note ? `<span class="trip-banner-sub num">${esc(tw.closest_note)}</span>` : ''}
        `;
      }

      const hasCamOffset = days.length > 3 && days[1]?.metrics?.depth_source === 'model+cam_offset';
      const footEl = document.getElementById('tripFootRow');
      if (footEl) {
        footEl.innerHTML = hasCamOffset
          ? `<span>Дні 1–2: поправка від сьогоднішньої камери · з Дня 3 — модель 9 км</span><span>Дні 8–10 приглушені</span>`
          : `<span></span><span>Дні 8–10 приглушені — точність нижча</span>`;
      }

      const strip = document.getElementById('tripStrip');
      if (strip) {
        let bestCandIdx = -1;
        let bestCandSc = -1;
        days.forEach((d, idx) => {
          const s = STATE.role === 'snowboard' ? d.scores.snowboard_piste : STATE.role === 'ski' ? d.scores.ski_piste : d.scores.overall;
          if (s > bestCandSc) { bestCandSc = s; bestCandIdx = idx; }
        });
        strip.innerHTML = days.map((d, i) => {
          const isSel = i === STATE.selectedDayIdx;
          const sc = STATE.role === 'snowboard' ? d.scores.snowboard_piste : STATE.role === 'ski' ? d.scores.ski_piste : d.scores.overall;
          const pct = Math.max(10, Math.min(100, Math.round((sc / 10) * 100)));
          const inWin = tw.has_window && i >= tw.start_idx && i <= tw.end_idx;
          const winStart = inWin && i === tw.start_idx;
          const winEnd = inWin && i === tw.end_idx;
          const dayNum = (d.display_date || '').split('.')[0];
          const sn = d.metrics.day_snow_top_cm >= 1 ? `+${Math.round(d.metrics.day_snow_top_cm)}см` : '';
          const dimUncertain = d.is_uncertain && !inWin && i !== bestCandIdx;
          const cls = [
            'trip-col',
            d.is_weekend ? 'wknd' : '',
            dimUncertain ? 'uncertain' : '',
            isSel ? 'selected' : '',
            inWin ? 'in-win' : '',
            winStart ? 'win-start' : '',
            winEnd ? 'win-end' : '',
            hasCamOffset && i === 3 ? 'model-boundary' : '',
          ].filter(Boolean).join(' ');
          return `
            <button class="${cls}" onclick="selectDay(${i})" title="${esc(d.weekday_ua)}, ${esc(d.display_date)}: ${sc}/10">
              <span class="trip-wd">${esc(d.weekday_ua)}</span>
              <span class="trip-dt num">${esc(dayNum)}</span>
              <span class="trip-bar-track">
                <span class="trip-bar-fill" style="height:${pct}%;background:${scoreBarColor(sc)};"></span>
              </span>
              <span class="trip-sc num">${sc.toFixed(1)}</span>
              <span class="trip-snow num">${sn}</span>
            </button>
          `;
        }).join('');
      }

      const exp = document.getElementById('dayExpand');
      if (exp && sel) {
        const m = sel.metrics;
        const feels = m.feels_like_day_min !== undefined ? m.feels_like_day_min : m.temp_day_top[0];
        const sunTxt = sel.sunrise && sel.sunset ? `${sel.sunrise} – ${sel.sunset}` : '';
        const srcBadge = m.depth_source === 'model+cam'
          ? 'оцінка за камерами'
          : m.depth_source === 'model+cam_cached'
            ? `по денній камері ${m.cam_cache_time_kyiv || ''}`.trim()
            : m.depth_source === 'model+cam_offset'
              ? 'від сьогоднішньої камери'
              : 'модель 9 км';
        exp.innerHTML = `
          <div class="day-expand-top">
            <div class="day-expand-h">${esc(sel.weekday_ua)}, ${esc(sel.display_date)} · <span class="${sel.snow_type.hint ? 'term-hint-btn' : ''}" ${sel.snow_type.hint ? `title="${esc(sel.snow_type.hint)}" onclick="showToast('${esc(sel.snow_type.hint)}')"` : ''}>${esc(sel.snow_type.label)}</span>${sel.is_uncertain ? ' · орієнтовно' : ''}</div>
            ${sunTxt ? `<div class="day-expand-sun num">${ICONS.sunUp}<span>${esc(sunTxt)}</span></div>` : ''}
          </div>
          <div class="day-expand-p">${esc(sel.ice.reasons[0])}.</div>
          <div class="day-facts num">
            <span><strong>Борд:</strong> ${sel.scores.snowboard_piste}/10</span>
            <span><strong>Лижі:</strong> ${sel.scores.ski_piste}/10</span>
            <span><strong>Фрірайд:</strong> ${sel.scores.light_freeride}/10</span>
            <span><strong>1700 м:</strong> ${fmtRange(m.temp_day_top[0], m.temp_day_top[1])} (відч. ${fmtTemp(feels)})</span>
            <span><strong>Сніг:</strong> ${m.day_snow_top_cm > 0 ? '+' + m.day_snow_top_cm + ' см' : '0 см'} · база ~${Math.round(m.depth_top_cm)} см (${esc(srcBadge)})</span>
            <span><strong>Лід:</strong> ${sel.ice.score}%</span>
            <span><strong>Вітер:</strong> до ${m.day_max_gust_top_kmh} км/г</span>
          </div>
        `;
      }
    }

    function renderGearChecklist(animateRole = false) {
      const r = window.__REPORT__;
      const days = r.forecast_days || [];
      const sel = days[STATE.selectedDayIdx] || days[0];
      const g = (sel && sel.gear) || r.current.gear;
      const sub = document.getElementById('gearSub');
      if (sub && sel) {
        sub.textContent = `на ${sel.weekday_ua}, ${sel.display_date} · 1700 м`;
      }
      const grid = document.getElementById('gearGrid');
      if (!grid || !g) return;

      const ew = g.edges_wax;
      const ewTitle = STATE.role === 'snowboard' ? ew.title_snowboard : STATE.role === 'ski' ? ew.title_ski : ew.title_both;
      const ewWhy = STATE.role === 'snowboard' ? ew.why_snowboard : STATE.role === 'ski' ? ew.why_ski : ew.why_both;

      if (animateRole) {
        const edgeVal = document.getElementById('gearEdgeVal');
        const edgeWhy = document.getElementById('gearEdgeWhy');
        if (edgeVal && edgeWhy) {
          edgeVal.classList.add('fade');
          setTimeout(() => {
            edgeVal.textContent = ewTitle;
            edgeWhy.textContent = ewWhy;
            edgeVal.classList.remove('fade');
          }, 120);
          return;
        }
      }

      grid.innerHTML = `
        <div class="gear-card lvl-${esc(g.layers.level)}">
          <div class="gear-k">${ICONS.jacket}<span>Шар одягу</span></div>
          <div class="gear-v">${esc(g.layers.title)}</div>
          <div class="gear-why num">${esc(g.layers.why)}</div>
        </div>
        <div class="gear-card lvl-${esc(g.goggles.level)}">
          <div class="gear-k">${ICONS.goggles}<span>Маска / лінза</span></div>
          <div class="gear-v"><span class="lens-dot" style="background:${esc(g.goggles.lens_hex)};"></span><span>${esc(g.goggles.title)}</span></div>
          <div class="gear-why">${esc(g.goggles.why)}</div>
        </div>
        <div class="gear-card lvl-${esc(ew.level)}">
          <div class="gear-k">${ICONS.wax}<span>Канти й парафін</span></div>
          <div class="gear-v" id="gearEdgeVal">${esc(ewTitle)}</div>
          <div class="wax-bar" title="Температура снігу ~${fmtTemp(ew.snow_temp)}C">
            <span class="wax-pin" style="left:${ew.wax_pos}%;"></span>
          </div>
          <div class="gear-why num" id="gearEdgeWhy">${esc(ewWhy)}</div>
        </div>
        <div class="gear-card lvl-${esc(g.pack.level)}">
          <div class="gear-k">${ICONS.pack}<span>Захист / рюкзак</span></div>
          <div class="gear-v">${esc(g.pack.title)}</div>
          <div class="gear-why num">${esc(g.pack.why)}</div>
        </div>
      `;
    }

    function buildInlineSnowPieHtml(zoneId, trailOpt) {
      const sp = window.__REPORT__.snow_pie;
      if (!sp) return '';
      const prof = sp.zone_profiles?.[zoneId] || sp.profiles?.piste || sp;
      const layers = prof.layers || [];
      if (!layers.length) return '';
      const totalCm = Math.max(1, Math.round(Number(prof.total_cm || 1)));
      const titleArea = trailOpt
        ? `Пиріг снігу · ${prof.landscape_short || prof.label} (${trailOpt.aspect})`
        : `Пиріг снігу зони · ${prof.landscape_short || prof.label}`;
      const rowsHtml = layers.map(l => {
        const tag = l.risk ? ' ⚠ ризик зриву' : (l.kind === 'crust' ? ' · слизько' : '');
        return `
          <div class="ip-layer k-${esc(l.kind)}">
            <span>${esc(l.name)}${esc(tag)}</span>
            <span class="ip-layer-cm num">~${Math.max(1, Math.round(l.cm))} см · ${esc(l.date_label)}</span>
          </div>
        `;
      }).join('');
      return `
        <div class="inline-pie-card">
          <div class="ip-head">
            <span>${esc(titleArea)}</span>
            <span class="ip-sub num">~${totalCm} см · ${prof.elev_m || 1500} м</span>
          </div>
          <div class="ip-stack">${rowsHtml}</div>
          <div class="ip-summary">${esc(prof.summary)}</div>
          <button class="pie-jump-btn" onclick="jumpToSnowPie('${esc(zoneId)}')">Повний 14-денний розріз і порівняння зон →</button>
        </div>
      `;
    }

    function setPieProfile(pid) {
      const sp = window.__REPORT__.snow_pie;
      if (sp?.zone_profiles?.[pid]) {
        STATE.pieZone = pid;
        renderSnowPie();
        return;
      }
      if (!sp?.profiles?.[pid]) return;
      STATE.pieProfile = pid;
      renderSnowPie();
    }

    function _pieSeedRand(str) {
      let h = 2166136261;
      for (let i = 0; i < str.length; i++) {
        h ^= str.charCodeAt(i);
        h = Math.imul(h, 16777619);
      }
      return () => {
        h ^= h << 13; h ^= h >>> 17; h ^= h << 5;
        return ((h >>> 0) % 1000) / 1000;
      };
    }

    function renderSnowPie() {
      const pieRoot = window.__REPORT__.snow_pie;
      const el = document.getElementById('snowPieBox');
      if (!el || !pieRoot) return;
      const hasZoneProfs = Boolean(pieRoot.zone_profiles && Object.keys(pieRoot.zone_profiles).length > 0);
      const profiles = hasZoneProfs ? pieRoot.zone_profiles : (pieRoot.profiles || { piste: pieRoot });
      const defaultKey = hasZoneProfs
        ? (STATE.selectedSlope && profiles[STATE.selectedSlope] ? STATE.selectedSlope : (pieRoot.default_zone || 'stih'))
        : (pieRoot.default || 'piste');
      const wantedKey = hasZoneProfs ? (STATE.pieZone || defaultKey) : STATE.pieProfile;
      const activeKey = profiles[wantedKey] ? wantedKey : defaultKey;
      if (hasZoneProfs) STATE.pieZone = activeKey;
      else STATE.pieProfile = activeKey;

      const prof = profiles[activeKey] || pieRoot;
      const layers = prof.layers || [];
      const totalCm = Math.max(1, Number(prof.total_cm || 1));
      const srcLabel = hasZoneProfs
        ? `зона · ${prof.landscape_short || prof.label}`
        : (activeKey === 'ridge' ? 'оцінка · хребет' : activeKey === 'forest' ? 'оцінка · ліс' : 'оцінка · траси');

      // SVG geometry: viewBox="0 0 340 268", ruler x=0..30, snow column x=36..178, soil y=242..256
      const svgH = 268;
      const colX = 36, colW = 142, topBaseY = 20, snowAreaH = 222;
      const soilY = topBaseY + snowAreaH; // 242
      const sumCm = Math.max(1, layers.reduce((acc, l) => acc + Math.max(0.5, Number(l.cm || 1)), 0));

      // Compute pixel heights with guaranteed readability (crust >= 7px, others >= 15px)
      const rawH = layers.map(l => Math.max(l.kind === 'crust' ? 7 : 15, (Math.max(0.5, l.cm || 1) / sumCm) * snowAreaH));
      const rawSum = rawH.reduce((a, b) => a + b, 0) || snowAreaH;
      const normH = rawH.map(h => (h / rawSum) * snowAreaH);

      // Deterministic wavy top edge (ridge=6px rugged, forest=4px pillows, piste=1.5px groomed)
      const amp = activeKey === 'ridge' ? 6.0 : activeKey === 'forest' ? 4.0 : 1.5;
      const rng = _pieSeedRand(`${activeKey}:${window.__REPORT__.current?.date || ''}`);
      const ptsN = 7;
      const topPts = [];
      for (let i = 0; i <= ptsN; i++) {
        const x = colX + (colW * i) / ptsN;
        const dy = (i === 0 || i === ptsN) ? (rng() - 0.5) * amp * 0.6 : (rng() - 0.5) * amp * 2.0;
        topPts.push([x, +(topBaseY + dy).toFixed(1)]);
      }
      let topCurve = `M ${topPts[0][0]} ${topPts[0][1]}`;
      for (let i = 1; i < topPts.length; i++) {
        const prev = topPts[i - 1], cur = topPts[i];
        const mx = +((prev[0] + cur[0]) / 2).toFixed(1);
        const my = +((prev[1] + cur[1]) / 2).toFixed(1);
        topCurve += ` Q ${prev[0]} ${prev[1]}, ${mx} ${my}`;
      }
      const lastPt = topPts[topPts.length - 1];
      topCurve += ` T ${lastPt[0]} ${lastPt[1]}`;

      // Build layer bands & guaranteed non-overlapping right label Y positions
      let curY = topBaseY;
      const bands = layers.map((l, idx) => {
        const h = normH[idx];
        const y0 = curY;
        const y1 = idx === layers.length - 1 ? soilY : curY + h;
        curY = y1;
        return { layer: l, idx, y0, y1, midY: (y0 + y1) / 2 };
      });

      const halfNeeds = bands.map(b => (b.layer.risk || b.layer.kind === 'crust') ? 27 : 21);
      const lblYs = bands.map((b, i) => Math.max(halfNeeds[i] + 2, Math.min(svgH - 18, b.midY)));
      for (let i = 1; i < lblYs.length; i++) {
        const reqGap = halfNeeds[i - 1] + halfNeeds[i] + 5;
        if (lblYs[i] - lblYs[i - 1] < reqGap) lblYs[i] = lblYs[i - 1] + reqGap;
      }
      if (lblYs.length && lblYs[lblYs.length - 1] > svgH - 16) {
        lblYs[lblYs.length - 1] = svgH - 16;
        for (let i = lblYs.length - 2; i >= 0; i--) {
          const reqGap = halfNeeds[i] + halfNeeds[i + 1] + 5;
          if (lblYs[i + 1] - lblYs[i] < reqGap) lblYs[i] = lblYs[i + 1] - reqGap;
        }
      }

      // Depth ruler ticks (every 10/20/25/50 cm -> 4..6 clean ticks)
      const stepCm = totalCm <= 35 ? 10 : totalCm <= 75 ? 20 : totalCm <= 130 ? 25 : 50;
      const ticks = [0];
      for (let v = stepCm; v < totalCm - stepCm * 0.25; v += stepCm) ticks.push(v);
      ticks.push(Math.round(totalCm));
      const rulerSvg = ticks.map(v => {
        const y = +(topBaseY + (v / totalCm) * snowAreaH).toFixed(1);
        return `
          <line x1="29" y1="${y}" x2="34" y2="${y}" stroke="rgba(237,235,229,0.28)" stroke-width="1"/>
          <text x="26" y="${y + 3}" text-anchor="end" fill="#8E928B" font-size="9.5" font-family="Inter,sans-serif">${v}</text>
        `;
      }).join('');

      const fillMap = {
        powder: 'url(#pat-powder)',
        wind:   'url(#pat-wind)',
        packed: 'url(#pat-packed)',
        crust:  'url(#pat-crust)',
        base:   'url(#pat-base)',
      };

      const bandsSvg = bands.map((b, i) => {
        const l = b.layer;
        const fill = fillMap[l.kind] || fillMap.packed;
        const shape = i === 0
          ? `<path d="${topCurve} L ${colX + colW} ${b.y1.toFixed(1)} L ${colX} ${b.y1.toFixed(1)} Z" fill="${fill}" />`
          : `<rect x="${colX}" y="${b.y0.toFixed(1)}" width="${colW}" height="${Math.max(2, b.y1 - b.y0).toFixed(1)}" fill="${fill}" />`;
        const crustDetail = l.kind === 'crust' ? `
          <line x1="${colX}" y1="${b.y0.toFixed(1)}" x2="${colX + colW}" y2="${b.y0.toFixed(1)}" stroke="rgba(255,255,255,0.88)" stroke-width="0.9"/>
          <path d="M ${colX + 26} ${(b.y0 + 1).toFixed(1)} l 8 3 l 5 -2 M ${colX + 92} ${(b.y0 + 1.5).toFixed(1)} l 11 2.5 l -4 2 M ${colX + 132} ${(b.y0 + 1).toFixed(1)} l 7 3" stroke="rgba(255,255,255,0.65)" stroke-width="0.7" fill="none"/>
          ${l.risk ? `<rect x="${colX + 0.5}" y="${b.y0.toFixed(1)}" width="${colW - 1}" height="${Math.max(4, b.y1 - b.y0).toFixed(1)}" fill="none" stroke="#E3B15A" stroke-width="1.3"/>` : ''}
        ` : '';
        const sepLine = i > 0 ? `<line x1="${colX}" y1="${b.y0.toFixed(1)}" x2="${colX + colW}" y2="${b.y0.toFixed(1)}" stroke="rgba(13,14,13,0.45)" stroke-width="0.8"/>` : '';
        const ly = lblYs[i];
        const leaderStroke = l.risk ? '#E3B15A' : 'rgba(237,235,229,0.24)';
        const leader = `<path d="M ${colX + colW + 1} ${b.midY.toFixed(1)} L ${colX + colW + 8} ${ly.toFixed(1)} L 190 ${ly.toFixed(1)}" stroke="${leaderStroke}" stroke-width="${l.risk ? 1.1 : 0.8}" stroke-dasharray="${l.risk ? '2,2' : 'none'}" fill="none"/>`;
        return shape + sepLine + crustDetail + leader;
      }).join('');

      const tabOrder = hasZoneProfs
        ? ['zhandarm', 'stih', 'vershyna', 'chaika', 'oaza', 'zhuravel'].filter(k => profiles[k])
        : ['ridge', 'piste', 'forest'].filter(k => profiles[k]);
      const wdVal = Number(prof.sim_wind_delta_cm || 0);
      const wdTxt = wdVal >= 1.5
        ? ` · надув +${wdVal.toFixed(0)} см`
        : wdVal <= -1.5
          ? ` · здуто −${Math.abs(wdVal).toFixed(0)} см`
          : '';
      const tabsHtml = tabOrder.length > 1 ? `
        <div class="pie-tabs-row">
          <div class="pie-seg ${hasZoneProfs ? 'zones-seg' : ''}" role="tablist" aria-label="Ландшафтна зона">
            ${tabOrder.map(k => `
              <button class="pie-tab ${k === activeKey ? 'active' : ''}" data-pie-prof="${esc(k)}" onclick="setPieProfile('${esc(k)}')">${esc(profiles[k].landscape_short || profiles[k].label)}</button>
            `).join('')}
          </div>
        </div>
        ${hasZoneProfs ? `
          <div class="pie-zone-meta">
            <span class="num"><strong>${esc(prof.landscape_name || prof.label)}</strong> · ~${prof.elev_m || 1500} м · ${esc(prof.aspect_ua || 'Сх')} · ${prof.forest_pct ?? 0}% лісу${esc(wdTxt)}</span>
            <button class="pie-map-link" onclick="jumpToMapSlope('${esc(activeKey)}')">На карті ↗</button>
          </div>
        ` : `<div class="pie-examples">${esc(prof.examples || '')} · ~${prof.elev_m || 1500} м</div>`}
      ` : '';

      el.innerHTML = `
        <div class="pie-head">
          <div>
            <h2 class="sec-h-sm">Пиріг снігу · 14 днів</h2>
            <div class="sec-sub">Верх = найновіше · низ = найстаріший сніг</div>
          </div>
          <div class="pie-total">
            <div class="pie-total-v num" id="pieTotalVal">~${Math.round(totalCm)} см</div>
            <div class="pie-total-s">${esc(srcLabel)}</div>
          </div>
        </div>
        ${tabsHtml}
        <div class="pie-stage">
          <svg id="snowPieSvg" class="pie-svg" viewBox="0 0 340 ${svgH}" role="img" aria-label="Розріз шарів снігу">
            <defs>
              <pattern id="pat-powder" width="12" height="12" patternUnits="userSpaceOnUse">
                <rect width="12" height="12" fill="#E9E6DE"/>
                <circle cx="3" cy="3" r="1.2" fill="rgba(13,14,13,0.18)"/>
                <circle cx="9" cy="7" r="0.9" fill="rgba(13,14,13,0.15)"/>
                <circle cx="5" cy="10" r="1.3" fill="rgba(255,255,255,0.55)"/>
              </pattern>
              <pattern id="pat-wind" width="18" height="8" patternUnits="userSpaceOnUse">
                <rect width="18" height="8" fill="#CFCAC0"/>
                <path d="M 0 4 Q 4.5 1.5 9 4 T 18 4" stroke="rgba(13,14,13,0.22)" stroke-width="0.9" fill="none"/>
              </pattern>
              <pattern id="pat-packed" width="12" height="6" patternUnits="userSpaceOnUse">
                <rect width="12" height="6" fill="#B9B4A9"/>
                <line x1="0" y1="3" x2="12" y2="3" stroke="rgba(13,14,13,0.14)" stroke-width="0.8"/>
              </pattern>
              <pattern id="pat-crust" width="14" height="10" patternUnits="userSpaceOnUse">
                <rect width="14" height="10" fill="rgba(191,211,218,0.62)"/>
                <path d="M -2 10 L 8 0 M 6 10 L 16 0" stroke="rgba(255,255,255,0.45)" stroke-width="1.1"/>
              </pattern>
              <pattern id="pat-base" width="8" height="8" patternUnits="userSpaceOnUse">
                <rect width="8" height="8" fill="#8F8A80"/>
                <circle cx="2" cy="2" r="0.9" fill="rgba(13,14,13,0.34)"/>
                <circle cx="6" cy="5.5" r="1.0" fill="rgba(13,14,13,0.30)"/>
              </pattern>
            </defs>
            <text x="16" y="11" text-anchor="middle" fill="#6C706A" font-size="8.5" font-family="Inter,sans-serif">см</text>
            <line x1="32" y1="${topBaseY}" x2="32" y2="${soilY}" stroke="rgba(237,235,229,0.16)" stroke-width="1"/>
            ${rulerSvg}
            ${bandsSvg}
            <rect x="${colX}" y="${soilY}" width="${colW}" height="12" rx="3" fill="#3A332B"/>
            <ellipse cx="${colX + 24}" cy="${soilY + 6.5}" rx="7" ry="2.6" fill="#524A40"/>
            <ellipse cx="${colX + 74}" cy="${soilY + 7}" rx="9" ry="2.8" fill="#4B4339"/>
            <ellipse cx="${colX + 120}" cy="${soilY + 6}" rx="6" ry="2.2" fill="#585046"/>
            <path d="M ${colX + 44} ${soilY} l -3 -4 m 3 4 l 2 -4 M ${colX + 100} ${soilY} l -2 -4 m 2 4 l 3 -3" stroke="rgba(91,102,80,0.65)" stroke-width="1.2" stroke-linecap="round"/>
          </svg>
          <div class="pie-labels-overlay">
            ${bands.map((b, i) => {
              const l = b.layer;
              const topPct = ((lblYs[i] / svgH) * 100).toFixed(2);
              const riskTag = l.risk
                ? '<span class="pie-risk-tag">ризик зриву</span>'
                : (l.kind === 'crust' ? '<span class="pie-risk-tag">слизько</span>' : '');
              const hintAttr = l.hint ? `onclick="showToast('${esc(l.hint)}')" title="${esc(l.hint)}"` : '';
              return `
                <div class="pie-lbl-item" style="top:${topPct}%;" ${hintAttr}>
                  <div class="pie-name">
                    <span>${esc(l.name)}</span>
                    ${riskTag}
                  </div>
                  <div class="pie-meta num">~${Math.max(1, Math.round(l.cm))} см · ${esc(l.date_label)} · ${esc(l.event)}</div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
        <div class="pie-summary">${esc(prof.summary)}</div>
        ${pieRoot.note ? `<div class="pie-honest-note">${esc(pieRoot.note)}</div>` : ''}
      `;
    }

    function toggleChartDrawer() {
      STATE.chartOpen = !STATE.chartOpen;
      const dr = document.getElementById('chartDrawer');
      const lb = document.getElementById('chartToggleLbl');
      if (dr) dr.classList.toggle('open', STATE.chartOpen);
      if (lb) lb.textContent = STATE.chartOpen ? 'Сховати графік 24 дні' : 'Показати графік 24 дні (історія + прогноз)';
      if (STATE.chartOpen) renderChart(STATE.chartMode);
    }

    function renderChart(mode) {
      STATE.chartMode = mode;
      document.querySelectorAll('[data-cmode]').forEach(b => b.classList.toggle('active', b.dataset.cmode === mode));
      const canvas = document.getElementById('forecastChart');
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      if (currentChart) currentChart.destroy();

      const r = window.__REPORT__;
      const days = r.forecast_days || [];
      const tl = r.timeline || [];

      const isSlope = STATE.theme === 'slope';
      const gridCol = isSlope ? 'rgba(11,15,20,0.08)' : 'rgba(238,244,246,0.06)';
      const tickCol = isSlope ? '#43505C' : '#667785';
      const legCol = isSlope ? '#0B0F14' : '#9FB0BE';
      const mainLineCol = isSlope ? '#0B0F14' : '#EEF4F6';

      if (mode === 'score') {
        const maxSnow = Math.max(10, Math.ceil(Math.max(...days.map(d => d.metrics.day_snow_top_cm || 0), 1) / 5) * 5);
        currentChart = new Chart(ctx, {
          type: 'bar',
          data: {
            labels: days.map(d => `${d.weekday_ua} ${d.display_date}`),
            datasets: [
              {
                type: 'line', label: 'Оцінка катання (/10)',
                data: days.map(d => d.scores.overall),
                borderColor: mainLineCol, backgroundColor: mainLineCol,
                tension: 0.3, borderWidth: 2.2, pointRadius: 4, yAxisID: 'yS'
              },
              {
                type: 'line', label: 'Поріг «Топ дня» (6.0)',
                data: days.map(() => 6.0),
                borderColor: 'rgba(141, 203, 143, 0.55)', borderDash: [5, 5],
                pointRadius: 0, borderWidth: 1.4, yAxisID: 'yS'
              },
              {
                type: 'bar', label: 'Снігопад (см)',
                data: days.map(d => d.metrics.day_snow_top_cm),
                backgroundColor: isSlope ? 'rgba(21, 107, 148, 0.28)' : 'rgba(184, 230, 255, 0.35)', borderRadius: 4, barPercentage: 0.38, yAxisID: 'yP'
              }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: legCol, boxWidth: 10, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: tickCol }, grid: { color: gridCol } },
              yS: { position: 'left', min: 0, max: 10, ticks: { stepSize: 2, color: tickCol }, grid: { color: gridCol } },
              yP: { position: 'right', min: 0, max: maxSnow, ticks: { stepSize: maxSnow / 5, color: tickCol, callback: v => v + ' см' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      } else if (mode === 'weather') {
        currentChart = new Chart(ctx, {
          type: 'bar',
          data: {
            labels: tl.map(x => x.label),
            datasets: [
              { type: 'line', label: '1700 м (°C)', data: tl.map(x => x.temp_top), borderColor: mainLineCol, tension: 0.35, pointRadius: 0, borderWidth: 2, yAxisID: 'yT' },
              { type: 'line', label: '1350 м (°C)', data: tl.map(x => x.temp_base), borderColor: '#667785', tension: 0.35, pointRadius: 0, borderWidth: 1.6, yAxisID: 'yT' },
              { type: 'line', label: '0°C', data: tl.map(() => 0), borderColor: 'rgba(94,200,255,0.75)', borderDash: [4, 4], pointRadius: 0, borderWidth: 1.2, yAxisID: 'yT' },
              { type: 'bar', label: 'Сніг 3г (см)', data: tl.map(x => x.snow_top_3h), backgroundColor: isSlope ? 'rgba(21,107,148,0.34)' : 'rgba(184,230,255,0.42)', yAxisID: 'yP' },
              { type: 'bar', label: 'Дощ 3г (мм)', data: tl.map(x => x.rain_base_3h), backgroundColor: 'rgba(226,98,75,0.65)', yAxisID: 'yP' }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: legCol, boxWidth: 10, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: tickCol, maxTicksLimit: 7, font: { size: 10 } }, grid: { color: gridCol } },
              yT: { position: 'left', ticks: { color: tickCol, callback: v => v + '°' }, grid: { color: gridCol } },
              yP: { position: 'right', min: 0, ticks: { color: tickCol }, grid: { drawOnChartArea: false } }
            }
          }
        });
      } else {
        currentChart = new Chart(ctx, {
          type: 'line',
          data: {
            labels: tl.map(x => x.label),
            datasets: [
              { label: 'Видимість 1700м (км)', data: tl.map(x => x.vis_top_km), borderColor: '#8CA0AE', backgroundColor: 'rgba(140,160,174,0.12)', fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2, yAxisID: 'yV' },
              { label: 'Поріг «молока» (1 км)', data: tl.map(() => 1.0), borderColor: 'rgba(227,177,90,0.75)', borderDash: [4, 4], pointRadius: 0, borderWidth: 1.3, yAxisID: 'yV' },
              { label: 'Пориви вітру (км/г)', data: tl.map(x => x.gust_top_kmh), borderColor: '#E2624B', tension: 0.35, pointRadius: 0, borderWidth: 1.5, yAxisID: 'yW' }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: legCol, boxWidth: 10, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: tickCol, maxTicksLimit: 7, font: { size: 10 } }, grid: { color: gridCol } },
              yV: { position: 'left', min: 0, max: 15, ticks: { color: tickCol, callback: v => v + ' км' }, grid: { color: gridCol } },
              yW: { position: 'right', min: 0, ticks: { color: tickCol, callback: v => v + ' км/г' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      }
    }

    function openLightbox(items, idx) {
      if (!items || !items.length) return;
      STATE.lightboxItems = items;
      STATE.lightboxIdx = Math.max(0, Math.min(idx || 0, items.length - 1));
      updateLightbox(true);
      document.getElementById('lightbox').classList.add('open');
    }

    function openLightboxBySlug(slug) {
      const cams = window.__REPORT__.webcams || [];
      const items = cams.map(c => ({
        kind: 'cam',
        src: c.local_path || c.url,
        liveUrl: c.url,
        title: `${c.name} · ~${c.elevation_m} м`,
        meta: `Кадр: ${c.captured_at} (${c.age_label}) · ${c.visual_label}`,
      }));
      const idx = cams.findIndex(c => c.slug === slug);
      openLightbox(items, idx >= 0 ? idx : 0);
    }

    function openNewsLightbox(postId) {
      const newsWithMedia = (window.__REPORT__.news || []).filter(n => n.media && n.media.full);
      const items = newsWithMedia.map(n => ({
        kind: n.media.kind || 'photo',
        src: n.media.full,
        title: `${n.channel_title} · ${n.display_date}`,
        meta: n.text,
        href: n.url,
      }));
      const idx = newsWithMedia.findIndex(n => n.id === postId);
      openLightbox(items, idx >= 0 ? idx : 0);
    }

    function openTimelapseLightbox() {
      const tl = window.__REPORT__.timelapse || {};
      const slug = STATE.tlCamSlug;
      const frames = (tl.frames && tl.frames[slug]) || [];
      if (!frames.length) return;
      const camInfo = (tl.cams || []).find(c => c.slug === slug);
      const items = frames.map(f => ({
        kind: 'timelapse',
        src: f.file,
        title: `${camInfo ? camInfo.short : slug} · Таймлапс 72 год`,
        meta: `${f.t_kyiv}${f.is_daylight ? ' · день' : ' · ніч'}`,
      }));
      openLightbox(items, STATE.tlFrameIdx);
    }

    function updateLightbox(forceLive = true) {
      const items = STATE.lightboxItems || [];
      const item = items[STATE.lightboxIdx];
      if (!item) return;
      const img = document.getElementById('lbImg');
      if (item.kind === 'cam' && forceLive && item.liveUrl) {
        img.src = `${item.liveUrl}?t=${Date.now()}`;
      } else {
        img.src = item.src;
      }
      img.alt = item.title || 'Кадр Драгобрата';
      document.getElementById('lbTitle').textContent = item.title || '';
      document.getElementById('lbSub').textContent = item.meta || '';

      const refBtn = document.getElementById('lbRefreshBtn');
      const extLink = document.getElementById('lbExtLink');
      const prevBtn = document.getElementById('lbPrevBtn');
      const nextBtn = document.getElementById('lbNextBtn');
      if (refBtn) refBtn.style.display = item.kind === 'cam' ? '' : 'none';
      if (extLink) {
        if (item.href) {
          extLink.href = item.href;
          extLink.textContent = item.kind === 'video' ? 'Дивитись у Telegram ↗' : 'Читати в Telegram ↗';
          extLink.style.display = '';
        } else {
          extLink.style.display = 'none';
        }
      }
      const multi = items.length > 1;
      if (prevBtn) prevBtn.style.display = multi ? '' : 'none';
      if (nextBtn) nextBtn.style.display = multi ? '' : 'none';
    }

    function stepLightbox(dir) {
      const items = STATE.lightboxItems || [];
      if (items.length <= 1) return;
      STATE.lightboxIdx = (STATE.lightboxIdx + dir + items.length) % items.length;
      updateLightbox(true);
    }
    function reloadLightboxLive() { updateLightbox(true); showToast('Кадр оновлено'); }
    function closeLightbox() { document.getElementById('lightbox').classList.remove('open'); }

    function toggleHeroNightLive() {
      const hs = window.__REPORT__.hero_state;
      if (!hs || !hs.can_toggle_live) return;
      STATE.heroShowLiveNight = !STATE.heroShowLiveNight;
      const img = document.getElementById('heroBgImg');
      const badge = document.getElementById('heroNightBadge');
      const btn = document.getElementById('heroNightToggle');
      if (STATE.heroShowLiveNight) {
        if (img && hs.live_fallback_src) img.src = hs.live_fallback_src;
        if (badge) badge.textContent = `Ніч · live · ${hs.live_fallback_time || 'зараз'}`;
        if (btn) btn.textContent = 'Денний кадр';
      } else {
        if (img && hs.src) img.src = hs.src;
        if (badge) badge.textContent = hs.badge || 'Денний кадр';
        if (btn) btn.textContent = 'Зараз ↗';
      }
    }

    function hasAnyTimelapseFrames() {
      const tl = window.__REPORT__.timelapse || {};
      const frames = tl.frames || {};
      return Object.values(frames).some(arr => Array.isArray(arr) && arr.length > 0);
    }

    function pickInitialTlCam() {
      const tl = window.__REPORT__.timelapse || {};
      const cams = tl.cams || [];
      const frames = tl.frames || {};
      const heroSlug = window.__REPORT__.hero_state?.slug;
      if (heroSlug && Array.isArray(frames[heroSlug]) && frames[heroSlug].length) return heroSlug;
      for (const c of cams) {
        if (Array.isArray(frames[c.slug]) && frames[c.slug].length) return c.slug;
      }
      return cams[0]?.slug || null;
    }

    function stopTlPlayback() {
      STATE.tlPlaying = false;
      if (tlPlayTimer) { clearInterval(tlPlayTimer); tlPlayTimer = null; }
      const btn = document.getElementById('tlPlayBtn');
      if (btn) {
        btn.classList.remove('playing');
        btn.innerHTML = ICONS.playOutline;
      }
    }

    function setCamMode(mode) {
      if (mode === 'timelapse' && !hasAnyTimelapseFrames()) return;
      stopTlPlayback();
      STATE.camMode = mode;
      if (mode === 'timelapse') {
        if (!STATE.tlCamSlug) STATE.tlCamSlug = pickInitialTlCam();
        const frames = (window.__REPORT__.timelapse?.frames || {})[STATE.tlCamSlug] || [];
        STATE.tlFrameIdx = Math.max(0, frames.length - 1);
      }
      document.querySelectorAll('[data-cammode]').forEach(b => b.classList.toggle('active', b.dataset.cammode === mode));
      const refBtn = document.getElementById('liveCamsRefreshBtn');
      if (refBtn) refBtn.style.display = mode === 'live' ? '' : 'none';
      const sub = document.getElementById('camsSub');
      const gapLbl = window.__REPORT__.timelapse?.gap_label || '~1 год';
      if (sub) {
        sub.textContent = mode === 'timelapse'
          ? `Кадр кожні ${gapLbl} за 72 год · клік — на весь екран`
          : 'Тільки актуальні кадри за останні 12 год · клік — на весь екран';
      }
      renderLeadCamSlot();
    }

    function selectTlCam(slug) {
      stopTlPlayback();
      STATE.tlCamSlug = slug;
      const frames = (window.__REPORT__.timelapse?.frames || {})[slug] || [];
      STATE.tlFrameIdx = Math.max(0, frames.length - 1);
      renderLeadCamSlot();
    }

    function tlInterval(frameCount) {
      return frameCount <= 5 ? 650 : 280;
    }

    function setTlFrame(idx) {
      const frames = (window.__REPORT__.timelapse?.frames || {})[STATE.tlCamSlug] || [];
      if (!frames.length) return;
      STATE.tlFrameIdx = Math.max(0, Math.min(idx, frames.length - 1));
      const f = frames[STATE.tlFrameIdx];
      const img = document.getElementById('tlStageImg');
      const timeEl = document.getElementById('tlCurTime');
      const nightEl = document.getElementById('tlNightBadge');
      if (img) img.src = f.file;
      if (timeEl) timeEl.textContent = f.t_kyiv;
      if (nightEl) {
        const isDark = !f.is_daylight && (f.mean_luma || 0) < 35;
        nightEl.classList.toggle('show', isDark);
      }
      document.querySelectorAll('.tl-dot').forEach((d, i) => d.classList.toggle('active', i === STATE.tlFrameIdx));
    }

    function stepTlFrame(dir, skipDarkNight = false) {
      const frames = (window.__REPORT__.timelapse?.frames || {})[STATE.tlCamSlug] || [];
      if (frames.length <= 1) return;
      const litFrames = frames.filter(f => f.is_daylight || (f.mean_luma || 0) >= 35);
      const hasEnoughLit = skipDarkNight && litFrames.length >= 2;
      let next = STATE.tlFrameIdx;
      for (let step = 0; step < frames.length; step++) {
        next = (next + dir + frames.length) % frames.length;
        const cand = frames[next];
        if (!hasEnoughLit || cand.is_daylight || (cand.mean_luma || 0) >= 35) break;
      }
      setTlFrame(next);
    }

    function scrubTlTrack(ev) {
      const frames = (window.__REPORT__.timelapse?.frames || {})[STATE.tlCamSlug] || [];
      const tl = window.__REPORT__.timelapse || {};
      if (!frames.length) return;
      const rect = ev.currentTarget.getBoundingClientRect();
      const pct = Math.max(0, Math.min(1, (ev.clientX - rect.left) / Math.max(1, rect.width)));
      const tStart = Date.parse(tl.window_start_utc);
      const tEnd = Date.parse(tl.window_end_utc);
      const targetMs = tStart + pct * (tEnd - tStart);
      let bestIdx = 0;
      let bestDiff = Infinity;
      frames.forEach((f, i) => {
        const diff = Math.abs(Date.parse(f.t_utc) - targetMs);
        if (diff < bestDiff) { bestDiff = diff; bestIdx = i; }
      });
      setTlFrame(bestIdx);
    }

    function toggleTlPlay() {
      const frames = (window.__REPORT__.timelapse?.frames || {})[STATE.tlCamSlug] || [];
      if (frames.length < 2) return;
      if (STATE.tlPlaying) { stopTlPlayback(); return; }
      if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        stepTlFrame(1);
        return;
      }
      const btn = document.getElementById('tlPlayBtn');
      if (STATE.tlPreloading) return;
      STATE.tlPreloading = true;
      if (btn) btn.innerHTML = '<span class="tl-spin" aria-hidden="true"></span>';
      const loaders = frames.map(f => new Promise(res => {
        const im = new Image();
        im.onload = im.onerror = () => res();
        im.src = f.file;
      }));
      const timeoutP = new Promise(res => setTimeout(res, 6000));
      Promise.race([Promise.all(loaders), timeoutP]).then(() => {
        STATE.tlPreloading = false;
        if (STATE.camMode !== 'timelapse') {
          if (btn) btn.innerHTML = ICONS.playOutline;
          return;
        }
        STATE.tlPlaying = true;
        if (btn) {
          btn.classList.add('playing');
          btn.innerHTML = ICONS.pauseOutline;
        }
        const delayMs = tlInterval(frames.length);
        stepTlFrame(1, true);
        tlPlayTimer = setInterval(() => stepTlFrame(1, true), delayMs);
      });
    }

    function renderLeadCamSlot() {
      const wrap = document.getElementById('leadCamSlot');
      if (!wrap) return;
      const r = window.__REPORT__;
      const freshCams = r.webcams || [];

      if (STATE.camMode === 'live' || !hasAnyTimelapseFrames()) {
        const lead = freshCams[0];
        if (!lead) {
          wrap.innerHTML = '<div class="sec-sub">Свіжих камер (молодше 12 год) зараз немає.</div>';
          return;
        }
        wrap.innerHTML = `
          <div class="cam-tile lead ${lead.is_dark ? 'is-dark' : ''}" onclick="openLightboxBySlug('${esc(lead.slug)}')">
            <img src="${esc(lead.local_path || lead.url)}" data-live-url="${esc(lead.url)}" alt="${esc(lead.name)}" loading="lazy"
                 onerror="if(!this.dataset.r&&navigator.onLine){this.dataset.r='1';this.src='${esc(lead.url)}?t='+Date.now();}else{this.style.visibility='hidden';}" />
            <div class="cam-scrim"></div>
            <div class="cam-cap">
              <div>
                <div class="cam-name">${esc(lead.short_name || lead.name)}</div>
                <div class="cam-elev num">~${lead.elevation_m} м · ${esc(lead.visual_label)}</div>
              </div>
              <span class="cam-age num">
                <span class="dot ${lead.age_hours <= 0.6 ? 'dot-live' : 'dot-mute'}" style="width:6px;height:6px;"></span>
                ${esc(lead.age_label)}
              </span>
            </div>
          </div>
        `;
        return;
      }

      const tl = r.timelapse || {};
      const tlCams = tl.cams || [];
      if (!STATE.tlCamSlug) STATE.tlCamSlug = pickInitialTlCam();
      const frames = (tl.frames && tl.frames[STATE.tlCamSlug]) || [];
      if (!frames.length) {
        STATE.camMode = 'live';
        renderLeadCamSlot();
        return;
      }
      STATE.tlFrameIdx = Math.max(0, Math.min(STATE.tlFrameIdx, frames.length - 1));
      const cur = frames[STATE.tlFrameIdx];
      const tStart = Date.parse(tl.window_start_utc);
      const tEnd = Date.parse(tl.window_end_utc);
      const span = Math.max(1, tEnd - tStart);

      // Compute HIGH-CONTRAST daylight bands (night is base #111311)
      const sunWins = (tl.sun_windows || []).slice().sort((a, b) => Date.parse(a.sunrise_utc) - Date.parse(b.sunrise_utc));
      const bandsHtml = sunWins.map(w => {
        const a = Math.max(tStart, Date.parse(w.sunrise_utc));
        const b = Math.min(tEnd, Date.parse(w.sunset_utc));
        if (b <= a) return '';
        const left = ((a - tStart) / span) * 100;
        const width = ((b - a) / span) * 100;
        return `<div class="tl-day-band" style="left:${left.toFixed(2)}%;width:${width.toFixed(2)}%;"></div>`;
      }).join('');

      // Visually mark unrecorded history before earliest captured frame
      const firstMs = Date.parse(frames[0].t_utc);
      const emptyPct = Math.max(0, Math.min(96, ((firstMs - tStart) / span) * 100));
      const emptySpanHtml = emptyPct > 4
        ? `<div class="tl-empty-span" style="width:${emptyPct.toFixed(1)}%;"></div>`
        : '';

      const dotsHtml = frames.map((f, i) => {
        const pos = Math.max(2, Math.min(98, ((Date.parse(f.t_utc) - tStart) / span) * 100));
        return `<button class="tl-dot ${i === STATE.tlFrameIdx ? 'active' : ''}" style="left:${pos.toFixed(2)}%;" onclick="event.stopPropagation();setTlFrame(${i})" title="${esc(f.t_kyiv)}" aria-label="${esc(f.t_kyiv)}"></button>`;
      }).join('');

      const frameDaysSet = new Set(frames.map(f => (f.t_kyiv || '').split(' ')[0]));
      const ticksHtml = (tl.day_ticks || []).map(tk => {
        const hasDay = frameDaysSet.has(tk.label);
        return `<span class="tl-tick num ${hasDay ? '' : 'dim'}" style="left:${tk.pos_pct}%;">${esc(tk.label)}</span>`;
      }).join('');

      const maxFrames = Number(tl.max_frames || 72);
      const gapLbl = tl.gap_label || '~1 год';
      const canPlay = frames.length >= 2;
      const waitMsg = `Архів збирається: 1 кадр · відео запрацює з 2-го кадру ≈ ${tl.next_frame_kyiv || '—'}`;
      const accumHtml = !canPlay
        ? `<div class="tl-accum num">${esc(waitMsg)}</div>`
        : (frames.length < 6
          ? `<div class="tl-accum num">Накопичується: ${frames.length} з ${maxFrames} · новий кадр кожні ${esc(gapLbl)}</div>`
          : '');

      const camShort = (tlCams.find(c => c.slug === STATE.tlCamSlug) || {}).short || STATE.tlCamSlug;
      const isCurDark = !cur.is_daylight && (cur.mean_luma || 0) < 35;

      const playControlHtml = canPlay
        ? `<button class="tl-play-btn ${STATE.tlPlaying ? 'playing' : ''}" id="tlPlayBtn" onclick="toggleTlPlay()" aria-label="Відтворити таймлапс">${STATE.tlPlaying ? ICONS.pauseOutline : ICONS.playOutline}</button>`
        : `<span class="tl-wait-badge num" onclick="showToast('${esc(waitMsg)}')">⏳ 1 кадр</span>`;

      wrap.innerHTML = `
        <div class="tl-box" id="tlPlayerBox" tabindex="0" aria-label="Таймлапс 72 години">
          <div class="tl-tabs">
            <div class="tl-tab-list">
              ${tlCams.map(c => {
                const cnt = ((tl.frames || {})[c.slug] || []).length;
                if (!cnt) return '';
                return `<button class="tl-tab ${c.slug === STATE.tlCamSlug ? 'active' : ''}" onclick="selectTlCam('${esc(c.slug)}')">${esc(c.short)}</button>`;
              }).join('')}
            </div>
            <span class="tl-count num">${frames.length} з ${maxFrames}</span>
          </div>
          <div class="tl-stage" onclick="openTimelapseLightbox()">
            <img id="tlStageImg" src="${esc(cur.file)}" alt="${esc(camShort)} таймлапс" />
            <div class="tl-night-badge ${isCurDark ? 'show' : ''}" id="tlNightBadge">ніч · камера без світла</div>
            <div class="cam-scrim"></div>
            <div class="tl-stage-cap">
              <span class="cam-name">${esc(camShort)}</span>
            </div>
          </div>
          <div class="tl-controls">
            <div class="tl-bar-row">
              ${playControlHtml}
              <div class="tl-track-wrap">
                <div class="tl-track" onclick="scrubTlTrack(event)">
                  ${bandsHtml}
                  ${emptySpanHtml}
                  ${dotsHtml}
                </div>
                <div class="tl-ticks">${ticksHtml}</div>
              </div>
              <span class="tl-cur-time num" id="tlCurTime">${esc(cur.t_kyiv)}</span>
            </div>
            ${accumHtml}
          </div>
        </div>
      `;
    }

    function expandAllNews() {
      STATE.newsExpanded = true;
      const col = document.getElementById('newsCol');
      if (col) col.classList.add('expanded');
    }

    function refreshLiveCams() {
      const ts = Date.now();
      document.querySelectorAll('img[data-live-url]').forEach(img => { img.src = img.dataset.liveUrl + '?t=' + ts; });
      showToast('Живі камери оновлено');
    }

    async function shareStatus() {
      const r = window.__REPORT__;
      const c = r.current;
      const text = `Драгобрат (${r.updated_at_kyiv}) — ${c.plain.verdict_title}\nБорд: ${c.plain.sb_word} (${c.scores.snowboard_piste}/10) · Лижі: ${c.plain.ski_word} (${c.scores.ski_piste}/10)\nЛід: ${c.ice.label} (${c.ice.score}%) · Туман: ${c.fog.top_1700.label}\n${r.best_day.headline}`;
      const url = window.location.href.split('#')[0];
      if (navigator.share) {
        try { await navigator.share({ title: 'Драгобрат — Сніг, Лід і 3D-карта', text, url }); return; } catch (e) {}
      }
      try { await navigator.clipboard.writeText(`${text}\n${url}`); showToast('Скопійовано — скидай другу'); }
      catch (e) { showToast('Скопіюй посилання з адресного рядка'); }
    }

    function initScrollSpy() {
      const links = document.querySelectorAll('.dock-a');
      const obs = new IntersectionObserver(entries => {
        entries.forEach(en => {
          if (en.isIntersecting) links.forEach(l => l.classList.toggle('active', l.dataset.sec === en.target.id));
        });
      }, { rootMargin: '-25% 0px -60% 0px' });
      ['sec-hero', 'sec-map', 'sec-forecast', 'sec-cams'].forEach(id => {
        const el = document.getElementById(id);
        if (el) obs.observe(el);
      });
    }

    function renderApp() {
      const r = window.__REPORT__;
      const c = r.current;
      const p = c.plain;
      const m = c.metrics;
      const b = r.best_day;
      const slopes = c.slopes || [];
      const freshCams = r.webcams || [];
      const staleCams = r.stale_webcams || [];
      const heroCam = pickHeroCam();
      const hs = r.hero_state || {
        mode: 'day_live',
        slug: heroCam?.slug || null,
        name: heroCam?.name || 'Драгобрат',
        src: heroCam ? (heroCam.local_path || heroCam.url) : null,
        live_url: heroCam?.url || null,
        badge: null,
        can_toggle_live: false,
      };
      STATE.heroShowLiveNight = false;

      document.body.dataset.mood = c.mood || 'bluebird';

      const heroIsVeryFresh = heroCam && heroCam.age_hours <= 0.6;
      const overallStatus = scoreStatus(c.scores.overall);

      // Unified snow depth range from 6-zone simulation (matches Map & Snow Pie!)
      const isCamCal = m.depth_source === 'model+cam' || m.depth_source === 'model+cam_cached';
      const simZList = Object.values(r.snow_pie?.zone_profiles || {});
      const zDepths = simZList.map(z => Math.round(Number(z.total_cm || 0))).filter(v => v > 0);
      const zMin = zDepths.length ? Math.min(...zDepths) : Math.round(m.depth_top_cm);
      const zMax = zDepths.length ? Math.max(...zDepths) : Math.round(m.depth_top_cm);
      const zoneRangeTxt = zMin < zMax ? `${zMin}–${zMax} см` : `~${zMax} см`;
      const coverMain = isCamCal ? zoneRangeTxt : `~${Math.round(m.depth_top_cm)} см`;
      const coverSub = m.depth_source === 'model+cam'
        ? `по зонах · камери ~${Math.round(m.depth_top_cm)} см`
        : m.depth_source === 'model+cam_cached'
          ? `по зонах · камера ${m.cam_cache_time_kyiv || ''}`.trim()
          : `за 72 год: +${m.snow_72h_top_cm} см`;

      const maxIceSlope = slopes.length
        ? slopes.reduce((a, b) => ((b.ice_score || 0) > (a.ice_score || 0) ? b : a), slopes[0])
        : null;
      const heroIceSub = (maxIceSlope && (maxIceSlope.ice_score || 0) >= c.ice.score + 12)
        ? `${c.ice.label} · ${maxIceSlope.landscape_short || maxIceSlope.short_name}\u00A0${maxIceSlope.ice_score}%`
        : c.ice.label;

      // Only ONE red accent at a time (Claude anti-alarm-fatigue rule!)
      const iceIsPrimaryAlert = c.ice.score >= 65;
      const windIsPrimaryAlert = !iceIsPrimaryAlert && m.day_max_gust_top_kmh >= 50;

      const subCamsHtml = freshCams.length > 1
        ? freshCams.slice(1, 7).map(cam => `
            <div class="cam-tile ${cam.is_dark ? 'is-dark' : ''}" onclick="openLightboxBySlug('${esc(cam.slug)}')">
              <img src="${esc(cam.local_path || cam.url)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" loading="lazy"
                   onerror="if(!this.dataset.r&&navigator.onLine){this.dataset.r='1';this.src='${esc(cam.url)}?t='+Date.now();}else{this.style.visibility='hidden';}" />
              <div class="cam-scrim"></div>
              <div class="cam-cap">
                <div>
                  <div class="cam-name">${esc(cam.short_name || cam.name)}</div>
                  <div class="cam-elev num">~${cam.elevation_m} м · ${esc(cam.visual_label)}</div>
                </div>
                <span class="cam-age num">
                  <span class="dot ${cam.age_hours <= 0.6 && !cam.is_dark ? 'dot-live' : 'dot-mute'}" style="width:6px;height:6px;"></span>
                  ${esc(cam.age_label)}
                </span>
              </div>
            </div>
          `).join('')
        : '';

      const newsSlice = (r.news || []).slice(0, 5);
      const newsHtml = newsSlice.map((n, idx) => {
        const med = n.media;
        const hasMed = !!(med && med.thumb);
        const hiddenCls = idx >= 3 ? 'mobile-hidden' : '';
        const altTxt = (n.text || '').slice(0, 80);
        const thumbHtml = hasMed ? `
          <div class="news-thumb" onclick="openNewsLightbox('${esc(n.id)}')" role="button" tabindex="0" aria-label="Відкрити фото">
            <img src="${esc(med.thumb)}" alt="" loading="lazy" onerror="this.parentElement.style.display='none'" />
            ${med.kind === 'video' ? `<span class="news-play-circle">${ICONS.playOutline}</span>` : ''}
            ${med.duration ? `<span class="news-dur num">${esc(med.duration)}</span>` : ''}
            ${med.count && med.count > 1 ? `<span class="news-count num">+${med.count - 1}</span>` : ''}
          </div>
        ` : '';
        return `
          <article class="news-row ${hasMed ? 'has-media' : ''} ${hiddenCls}">
            <div class="news-meta">
              <span>${esc(n.channel_title)}</span>
              <span>·</span>
              <span class="num">${esc(n.display_date)}</span>
            </div>
            <div class="news-main">
              <div class="news-body">
                <div class="news-text">${esc(n.text)}</div>
                <a class="news-link" href="${esc(n.url)}" target="_blank" rel="noopener">${hasMed && med.kind === 'video' ? 'Відео в Telegram ↗' : 'Читати в Telegram ↗'}</a>
              </div>
              ${thumbHtml}
            </div>
          </article>
        `;
      }).join('');
      const hiddenNewsCount = Math.max(0, newsSlice.length - 3);
      const tlAvailable = hasAnyTimelapseFrames();

      const isDaylightCachedHero = hs.mode === 'night_daylight_cache';
      const fogNowOnCached = isDaylightCachedHero && (c.fog.top_1700.vis_km < 1.0 || c.fog.top_1700.score >= 70);
      const nightBadgeTxt = hs.badge
        ? (fogNowOnCached ? `${hs.badge} · зараз туман` : hs.badge)
        : null;
      const heroNightRowHtml = nightBadgeTxt ? `
        <div class="hero-night-row">
          <span class="hero-night-pill ${isDaylightCachedHero ? 'is-daylight' : ''} num">
            ${isDaylightCachedHero ? ICONS.sun : (String(nightBadgeTxt).startsWith('Камера') ? ICONS.cam : ICONS.moon)}
            <span id="heroNightBadge">${esc(nightBadgeTxt)}</span>
          </span>
          ${hs.can_toggle_live ? `<button class="hero-live-toggle" id="heroNightToggle" onclick="toggleHeroNightLive()">Зараз ↗</button>` : ''}
        </div>
      ` : '';

      const heroCamMatched = (hs.slug ? freshCams.find(c => c.slug === hs.slug) : null) || heroCam;
      const heroShort = hs.short_name || heroCamMatched?.short_name || hs.name || 'Стіг';
      const heroFootLabel = isDaylightCachedHero
        ? `${heroShort} · денний ${m.cam_cache_time_kyiv || ''}`.trim()
        : heroCamMatched
          ? `${heroShort} · ${heroCamMatched.captured_time}`
          : 'Камера недоступна';

      const hero3dFootLabel = `3D-гора Драгобрат · ${heroShort}`;
      const heroMetaFull = _ridgeDefaultReadout(c);
      const heroMetaMob = (c.fog?.cloud_base_m && (c.fog?.top_1700?.score || 0) >= 45)
        ? `Хмара з ${c.fog.cloud_base_m} м`
        : (m.freezing_level_m >= 1220 && m.freezing_level_m <= 1920 ? `0°C · ${m.freezing_level_m} м` : 'Хребет відкритий');

      const initFrame = (r.map_frames || [])[STATE.frameIdx] || (r.map_frames || [])[0] || c.cloud_deck || {};
      const initCloudStatus = initFrame.cloud_status_ua || c.fog?.cloud_base_text || 'Хребет відкритий';
      const initCloudTrend = initFrame.cloud_trend_ua || '';

      document.getElementById('app').innerHTML = `
        <!-- SCREEN 1: UNIFIED 3D DRAGOBRAT MOUNTAIN COMMAND CENTER (v13.0) -->
        <section id="sec-hero" class="hero v13-hub ${STATE.heroViewMode === 'photo' ? 'photo-mode' : ''} ${nightBadgeTxt ? 'has-night-row' : ''} ${fogNowOnCached ? 'fog-dim' : ''}">
          <div class="hub-stage" id="hubStage">
            <div class="hero-bg">
              ${hs.src ? `<img id="heroBgImg" src="${esc(hs.src)}" ${hs.live_url ? `data-live-url="${esc(hs.live_url)}"` : ''} alt="${esc(hs.name)}" />` : ''}
            </div>
            <div class="hero-3d-wrap" id="hero3dWrap">
              <canvas id="hero3dCanvas" aria-label="Інтерактивна 3D-гора Драгобрат з об'ємною хмарою, трасами і снігом"></canvas>
            </div>
            <div class="hero-scrim"></div>
            <canvas id="heroAtmoCanvas" aria-hidden="true"></canvas>
            <div class="hero-grain"></div>
            <div id="hero3dPins"></div>

            <div class="hero-top">
              <div class="hero-nav">
                <div class="loc-title">
                  <span>Драгобрат</span>
                  <span class="loc-sub num">1280–1865 м</span>
                </div>
                <div class="nav-right">
                  <span class="glass-chip num" id="heroFreshnessPill">
                    <span class="dot ${heroIsVeryFresh && !isDaylightCachedHero ? 'dot-live' : 'dot-mute'}"></span>
                    ${heroCamMatched ? `дані ${esc(heroCamMatched.age_label)}` : esc(r.updated_at_kyiv)}
                  </span>
                  <button id="themeToggleBtn" class="glass-chip theme-btn" onclick="toggleSlopeTheme()" aria-label="Режим На схилі"></button>
                  <button class="glass-chip" onclick="shareStatus()" aria-label="Поділитись з другом">
                    ${ICONS.share}
                    <span>Другу</span>
                  </button>
                </div>
              </div>

              <div class="hero-3d-bar">
                <div class="hero-3d-controls">
                  <div class="hero-view-seg" role="tablist" aria-label="Режим фону гори">
                    <button class="hv-btn ${STATE.heroViewMode !== 'photo' ? 'active' : ''}" data-hview="3d" onclick="setHeroViewMode('3d')">3D Гора</button>
                    <button class="hv-btn ${STATE.heroViewMode === 'photo' ? 'active' : ''}" data-hview="photo" onclick="setHeroViewMode('photo')">Фото</button>
                  </div>
                  <div class="hero-sim-seg" role="tablist" aria-label="Шар 3D-гори">
                    <button class="hsim-btn ${STATE.heroSimMode === 'realism' ? 'active' : ''}" data-hsim="realism" onclick="setHeroSimMode('realism')">Реалізм</button>
                    <button class="hsim-btn ${STATE.heroSimMode === 'snow' ? 'active' : ''}" data-hsim="snow" onclick="setHeroSimMode('snow')">Сніг</button>
                    <button class="hsim-btn ${STATE.heroSimMode === 'cloud' ? 'active' : ''}" data-hsim="cloud" onclick="setHeroSimMode('cloud')">Хмара</button>
                    <button class="hsim-btn ${STATE.heroSimMode === 'wind' ? 'active' : ''}" data-hsim="wind" onclick="setHeroSimMode('wind')">Вітер</button>
                  </div>
                  <button type="button" class="hub-sat-btn" onclick="openSatMap()" title="Відкрити супутникову карту трас">🗺 Супутник</button>
                  <div id="heroSimLegend" class="hero-sim-legend"></div>
                </div>
                <div class="hero-3d-meta num">
                  <span id="hero3dHint" class="hero-3d-hint">↔ крути · тап по схилу</span>
                </div>
              </div>
              ${heroNightRowHtml}
              <div class="offline-bar" id="offlineBar" role="status" aria-live="polite"></div>
            </div>

            ${buildAltElevatorHtml(c)}

            <div class="hub-stage-foot">
              <div class="hub-cloud-badge" id="hubStageCloudBadge">
                <span>${(initFrame.cloud_coverage_pct || 0) >= 15 ? '☁' : '☀'}</span>
                <span>${esc(initCloudStatus)}</span>
              </div>
            </div>
          </div>

          <!-- UNIFIED CLOUD & TIME-MACHINE TIMELINE BAR (animates 3D cloud deck & zones!) -->
          <div class="hub-time-card" aria-label="Рух хмари і зміна погоди на 3D-горі">
            <div class="hub-time-meta">
              <strong id="hubCloudStatus">${esc(initFrame.label ? `${initFrame.label} · ` : '')}${esc(initCloudStatus)}</strong>
              <span id="hubCloudTrend" class="hub-time-trend">${esc(initCloudTrend)}</span>
            </div>
            <div class="hub-time-row">
              <button id="hubTmPlayBtn" class="tm-play" onclick="togglePlayTime()" title="Анімувати рух хмари і погоди">${ICONS.play}</button>
              <div class="tm-slots">
                ${(r.map_frames || []).map((f, idx) => `
                  <button class="tm-btn ${idx === STATE.frameIdx ? 'active' : ''}" data-fidx="${idx}" onclick="selectTimeFrame(${idx})" title="${esc(f.sublabel)}">${esc(f.label)}</button>
                `).join('')}
              </div>
              <div id="hubTmProgress" class="tm-progress"></div>
            </div>
          </div>

          <!-- LEFT COMMAND RAIL (Desktop floating over 3D / Mobile stacked directly below 3D) -->
          <div class="hub-panel-wrap">
            <!-- CARD 1: VERDICT + ROLE + 4 UNIFIED KPIs -->
            <div class="hub-card">
              <div class="hub-verdict-top">
                <div class="hero-eyebrow" style="margin:0;">
                  <span class="dot ${statusDotClass(overallStatus)}"></span>
                  <span class="${statusColorClass(overallStatus)} ${c.snow_type.hint ? 'term-hint-btn' : ''}" ${c.snow_type.hint ? `title="${esc(c.snow_type.hint)}" onclick="showToast('${esc(c.snow_type.hint)}')"` : ''}>${esc(c.snow_type.label)}</span>
                  <span>·</span>
                  <span class="num">${esc(c.weekday_ua)}, ${esc(c.display_date)}</span>
                </div>
                <div class="role-switch" role="tablist" style="margin:0;">
                  <button class="role-btn ${STATE.role === 'both' ? 'active' : ''}" data-role="both" onclick="setRole('both')">Разом</button>
                  <button class="role-btn ${STATE.role === 'snowboard' ? 'active' : ''}" data-role="snowboard" onclick="setRole('snowboard')">Борд</button>
                  <button class="role-btn ${STATE.role === 'ski' ? 'active' : ''}" data-role="ski" onclick="setRole('ski')">Лижі</button>
                </div>
              </div>

              <div style="display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;">
                ${p.verdict_word ? `<div class="hub-kword-sm" id="heroKword">${esc(p.verdict_word)}</div>` : ''}
                <h1 class="hub-verdict-sub" id="heroVerdict" style="margin:0;">${esc(p.verdict_title)}</h1>
              </div>
              <p class="hub-verdict-why" id="heroReason" style="margin:0;">${esc(p.verdict_summary)}</p>

              <div class="hub-scores-row num">
                <span>Борд <strong>${c.scores.snowboard_piste}/10</strong></span>
                <span>·</span>
                <span>Лижі <strong>${c.scores.ski_piste}/10</strong></span>
                <span>·</span>
                <span>Фрірайд <strong>${c.scores.light_freeride}/10</strong></span>
              </div>

              <div class="hub-kpi-4">
                <div class="hub-kpi">
                  <div class="hub-kpi-k"><span>Покрив</span>${ICONS.snow}</div>
                  <div class="hub-kpi-v num">${esc(coverMain)}</div>
                  <div class="hub-kpi-s num">${esc(coverSub)}</div>
                </div>
                <div class="hub-kpi">
                  <div class="hub-kpi-k"><span>Лід · курорт</span><span class="dot ${iceIsPrimaryAlert ? 'dot-bad' : 'dot-mute'}"></span></div>
                  <div class="hub-kpi-v num">${c.ice.score}%</div>
                  <div class="hub-kpi-s ${iceIsPrimaryAlert ? 'st-bad' : ''}">${esc(heroIceSub)}</div>
                </div>
                <div class="hub-kpi">
                  <div class="hub-kpi-k"><span>Видимість · 1700 м</span>${ICONS.fog}</div>
                  <div class="hub-kpi-v num">${(c.fog.top_1700.vis_m/1000).toFixed(1)} км</div>
                  <div class="hub-kpi-s">${esc(c.fog.cloud_base_text)}</div>
                </div>
                <div class="hub-kpi">
                  <div class="hub-kpi-k"><span>Вітер · 1700 м</span>${ICONS.wind}</div>
                  <div class="hub-kpi-v num">${m.day_max_gust_top_kmh} км/г</div>
                  <div class="hub-kpi-s ${windIsPrimaryAlert ? 'st-bad' : ''}">${fmtTemp1(m.temp_now_top)} верх · ${fmtTemp1(m.temp_now_base)} низ</div>
                </div>
              </div>
              <span id="heroCamCredit" style="display:none;" data-label-3d="${esc(hero3dFootLabel)}" data-label-photo="${esc(heroFootLabel)}">${esc(STATE.heroViewMode === 'photo' ? heroFootLabel : hero3dFootLabel)}</span>
            </div>

            <!-- CARD 2: UNIFIED 6-ZONE SNOW INSPECTOR (synced directly with 3D Mountain!) -->
            <div class="hub-card">
              <div class="hub-zones-head">
                <span>Сніг і хмара по 6 зонах</span>
                <span style="font-weight:400;color:var(--text-3);">тап на горі або тут</span>
              </div>
              <div class="hub-zones-grid" id="hubZonesGrid"></div>
              <div id="hubZoneInspector" style="display:flex;flex-direction:column;gap:8px;padding-top:4px;border-top:1px solid var(--line);"></div>
            </div>
          </div>
        </section>

        <!-- ON-DEMAND SATELLITE MAP MODAL (MapLibre 3D + 41 Trails + 3D Flythrough) -->
        <section id="sec-map" class="map-section sat-modal" role="dialog" aria-label="Супутникова карта трас Драгобрата">
          <div id="map3d"></div>
          <canvas id="windCanvas"></canvas>

          <div class="map-hud-tl">
            <div class="map-top-row">
              <button type="button" class="sat-close-btn" onclick="closeSatMap()">← До 3D-гори</button>
              <div class="map-mode-bar" role="tablist" aria-label="Шар карти">
                <button class="mm-btn active" data-mm="snow" onclick="setMapColorMode('snow')">Сніг</button>
                <button class="mm-btn" data-mm="ice" onclick="setMapColorMode('ice')">Лід</button>
                <button class="mm-btn" data-mm="fog" onclick="setMapColorMode('fog')">Туман</button>
              </div>
              <button class="best-find-btn desktop-best-btn" onclick="flyToBestSlope()" title="Показати найкращий схил зараз">
                ${ICONS.spark}<span>Топ схил</span>
              </button>
              <span class="wind-pill num" title="Напрямок і пориви вітру на 1700 м">
                <span id="windArrow" class="wind-arrow">${ICONS.arrowUp}</span>
                <span id="windPillText">з ${esc(m.wind_dir_ua || 'Зх')} · ${Math.round(m.day_max_gust_top_kmh)}</span>
              </span>
            </div>

            <div class="diff-chips desktop-diff-row">
              <button class="df-chip active" data-df="all" onclick="setDiffFilter('all')">Усі траси</button>
              <button class="df-chip" data-df="easy" onclick="setDiffFilter('easy')"><i class="df-dot" style="background:#5B9BFF"></i>Сині</button>
              <button class="df-chip" data-df="intermediate" onclick="setDiffFilter('intermediate')"><i class="df-dot" style="background:#E65A5A"></i>Червоні</button>
              <button class="df-chip" data-df="advanced" onclick="setDiffFilter('advanced')"><i class="df-dot" style="background:#EDEBE5"></i>Чорні</button>
              <button class="df-chip" data-df="freeride" onclick="setDiffFilter('freeride')"><i class="df-dot" style="background:#D4A75A"></i>Фрірайд</button>
            </div>

            <div class="map-offline-pill num" id="mapOfflineBadge">${ICONS.cloudOff}<span>Офлайн · підкладка з кешу · траси й оцінки від ${esc(shortReportDateTime(r))}</span></div>
            ${c.plain?.sim_insight ? `<div class="map-sim-insight">${esc(c.plain.sim_insight)}</div>` : ''}
          </div>

          <div id="mapLegend" class="map-legend-pill"></div>

          <div class="map-hud-tr">
            <button id="btn3D" class="map-ctrl-btn active" onclick="toggleMap3D()" title="Перемкнути 3D / 2D">3D</button>
            <button id="btnLayersPop" class="map-ctrl-btn" onclick="toggleLayersPop(event)" title="Шари, вітер і фільтр трас">
              ${ICONS.layers}<span id="layersBadge" class="ctrl-badge"></span>
            </button>
            <button class="map-ctrl-btn" onclick="resetMapNorth()" title="Скинути ракурс">${ICONS.compass}</button>
          </div>

          <div id="layersPop" class="layers-pop" aria-label="Налаштування карти" onclick="event.stopPropagation()">
            <div class="lp-head">
              <div class="lp-k">Шари й фільтри</div>
              <button class="lp-close" onclick="closeLayersPop()" aria-label="Закрити налаштування">✕</button>
            </div>
            <div class="lp-sec">
              <div class="lp-k">Підкладка й вітер</div>
              <div class="lp-row">
                <button id="lpSat" class="lp-toggle active" onclick="toggleMapLayer('sat')">Супутник</button>
                <button id="lpTopo" class="lp-toggle" onclick="toggleMapLayer('topo')">Топо</button>
              </div>
              <div class="lp-row">
                <button id="lpWind" class="lp-toggle active" onclick="toggleWindOverlay()">${ICONS.wind}<span>Потоки вітру</span></button>
              </div>
            </div>
            <div class="lp-sec">
              <div class="lp-k">Фільтр трас</div>
              <div class="diff-chips">
                <button class="df-chip active" data-df="all" onclick="setDiffFilter('all')">Усі</button>
                <button class="df-chip" data-df="easy" onclick="setDiffFilter('easy')"><i class="df-dot" style="background:#5B9BFF"></i>Сині</button>
                <button class="df-chip" data-df="intermediate" onclick="setDiffFilter('intermediate')"><i class="df-dot" style="background:#E65A5A"></i>Червоні</button>
                <button class="df-chip" data-df="advanced" onclick="setDiffFilter('advanced')"><i class="df-dot" style="background:#EDEBE5"></i>Чорні</button>
                <button class="df-chip" data-df="freeride" onclick="setDiffFilter('freeride')"><i class="df-dot" style="background:#D4A75A"></i>Фрірайд</button>
              </div>
            </div>
            <div class="lp-sec">
              <div class="lp-k">Легенда стану</div>
              <div id="popLegend" class="lp-legend"></div>
            </div>
          </div>

          <div class="map-dock-stack">
            <div class="best-fab-wrap">
              <button class="best-find-btn" onclick="flyToBestSlope()" title="Показати найкращий схил зараз">
                ${ICONS.spark}<span>Топ схил</span>
              </button>
            </div>

            <div class="sheet-island">
              <div class="sheet-handle-wrap" id="sheetHandleWrap" role="button" aria-label="Потягни картку вгору або вниз"><div class="sheet-handle"></div></div>
              <div class="time-bar" aria-label="Машина часу 3D-карти">
                <button id="tmPlayBtn" class="tm-play" onclick="togglePlayTime()" title="Анімувати зміну погоди">${ICONS.play}</button>
                <div class="tm-slots">
                  ${(r.map_frames || []).map((f, idx) => `
                    <button class="tm-btn ${idx === STATE.frameIdx ? 'active' : ''}" data-fidx="${idx}" onclick="selectTimeFrame(${idx})" title="${esc(f.sublabel)}">${esc(f.label)}</button>
                  `).join('')}
                </div>
                <div id="tmProgress" class="tm-progress"></div>
              </div>
              <aside id="slopeSheet" class="sheet"></aside>
            </div>
          </div>
        </section>

        <!-- SCREENS 3 & 4 -->
        <div class="container">
          <!-- SCREEN 3: FORECAST BENTO (Decision -> Details: Trip Window, Gear, Snow Pie, Hourly, Chart) -->
          <section id="sec-forecast">
            <div class="forecast-bento">
              <!-- (1) 10-DAY TRIP WINDOW HUNTER -->
              <div class="panel fb-trip">
                <div class="sec-head-compact">
                  <div>
                    <h2 class="sec-h">Коли брати квитки</h2>
                    <div class="sec-sub">10 днів вперед · клік по дню оновлює чеклист і погодинний прогноз</div>
                  </div>
                </div>
                <div id="tripBanner" class="trip-banner"></div>
                <div class="trip-strip-wrap">
                  <div class="trip-strip" id="tripStrip"></div>
                </div>
                <div class="trip-foot-row" id="tripFootRow">
                  <span></span><span>Дні 8–10 приглушені — точність нижча</span>
                </div>
                <div class="day-expand" id="dayExpand"></div>
              </div>

              <!-- (2) SMART ALPINE GEAR CHECKLIST (2x2) -->
              <div class="panel fb-gear">
                <div class="sec-head-compact">
                  <div>
                    <h2 class="sec-h-sm">Що брати на гору</h2>
                    <div class="sec-sub" id="gearSub">на сьогодні · 1700 м</div>
                  </div>
                  <div class="role-mini" role="tablist" aria-label="Снаряга під роль">
                    <button class="rm-b ${STATE.role === 'both' ? 'active' : ''}" data-role="both" onclick="setRole('both')">Разом</button>
                    <button class="rm-b ${STATE.role === 'snowboard' ? 'active' : ''}" data-role="snowboard" onclick="setRole('snowboard')">Борд</button>
                    <button class="rm-b ${STATE.role === 'ski' ? 'active' : ''}" data-role="ski" onclick="setRole('ski')">Лижі</button>
                  </div>
                </div>
                <div class="gear-grid" id="gearGrid"></div>
              </div>

              <!-- (3) HOURLY STRIP (synced with selected day) -->
              <div class="panel fb-hourly">
                <div class="sec-head-compact">
                  <div>
                    <h2 class="sec-h-sm">Погодинно</h2>
                    <div class="sec-sub" id="hourlySub">Температура на 1700 м, сніг і видимість</div>
                  </div>
                </div>
                <div class="hourly-row" id="hourlyRow"></div>
              </div>

              <!-- (4) 14-DAY SNOWPACK STRATIGRAPHY ("Пиріг снігу") -->
              <div class="panel fb-pie" id="snowPieBox"></div>

              <!-- (5) COLLAPSED 24-DAY CHART DRAWER -->
              <div class="fb-chart">
                <button class="chart-toggle-btn" onclick="toggleChartDrawer()">
                  <span id="chartToggleLbl">Показати графік 24 дні (історія + прогноз)</span>
                  ${ICONS.chevronDown}
                </button>
                <div class="chart-drawer" id="chartDrawer">
                  <div class="panel">
                    <div class="sec-head" style="margin-bottom:4px;">
                      <div style="font-weight:600;font-size:15px;">Динаміка</div>
                      <div class="seg">
                        <button class="seg-b active" data-cmode="score" onclick="renderChart('score')">10 днів</button>
                        <button class="seg-b" data-cmode="weather" onclick="renderChart('weather')">T° і сніг</button>
                        <button class="seg-b" data-cmode="fog" onclick="renderChart('fog')">Туман і вітер</button>
                      </div>
                    </div>
                    <div class="chart-box"><canvas id="forecastChart"></canvas></div>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <!-- SCREEN 4: EDITORIAL LIVE CAMERAS, 72H TIMELAPSE & MOUNTAIN DISPATCHES -->
          <section id="sec-cams">
            <div class="media-grid">
              <div>
                <div class="sec-head">
                  <div>
                    <h2 class="sec-h">Живі камери</h2>
                    <div class="sec-sub" id="camsSub">Тільки актуальні кадри за останні 12 год · клік — на весь екран</div>
                  </div>
                  <div class="cams-head-actions">
                    ${tlAvailable ? `
                      <div class="seg" role="tablist" aria-label="Режим камер">
                        <button class="seg-b ${STATE.camMode === 'live' ? 'active' : ''}" data-cammode="live" onclick="setCamMode('live')">Live</button>
                        <button class="seg-b ${STATE.camMode === 'timelapse' ? 'active' : ''}" data-cammode="timelapse" onclick="setCamMode('timelapse')">72 год</button>
                      </div>
                    ` : ''}
                    <button class="glass-chip" id="liveCamsRefreshBtn" onclick="refreshLiveCams()" style="${STATE.camMode === 'live' ? '' : 'display:none;'}">${ICONS.refresh}<span>Оновити</span></button>
                  </div>
                </div>
                <div class="cams-lead-wrap" id="leadCamSlot"></div>
                ${subCamsHtml ? `<div class="cams-subgrid">${subCamsHtml}</div>` : ''}
                ${staleCams.length ? `
                  <details class="stale-det">
                    <summary>Приховано ${staleCams.length} неактуальні камери на snih.info ▾</summary>
                    <div class="stale-list">
                      ${staleCams.map(sc => `<div>${esc(sc.name)} — останній кадр ${esc(sc.captured_date)} (${esc(sc.age_label)})</div>`).join('')}
                    </div>
                  </details>
                ` : ''}
              </div>

              <div>
                <div class="sec-head">
                  <div>
                    <h2 class="sec-h">З гори</h2>
                    <div class="sec-sub">@drahobrat_insider · @snih_official</div>
                  </div>
                </div>
                <div class="news-col ${STATE.newsExpanded ? 'expanded' : ''}" id="newsCol">
                  ${newsHtml || '<div class="sec-sub">Новин поки немає.</div>'}
                  ${hiddenNewsCount > 0 ? `<button class="news-more-btn" onclick="expandAllNews()">Ще ${hiddenNewsCount} ▾</button>` : ''}
                </div>
              </div>
            </div>
          </section>
        </div>

        <footer class="footer">
          <span>Драгобрат · Open-Meteo (1350 м / 1700 м) · Камери snih.info</span>
          <span>3D-рельєф: AWS Terrarium · Супутник: Esri · Траси: OpenStreetMap</span>
        </footer>
      `;

      applyTheme();
      initHero3DMountain();
      initAltElevator();
      initHeroAtmoCanvas();
      initSheetSwipe();
      if (STATE.role !== 'both') updateHeroRoleText();
      updateMapLegend();
      updateHubCloudReadout(getActiveFrame());
      renderHubZonesGrid();
      renderHubZoneInspector();
      renderSlopeSheet(slopes.find(x => x.id === STATE.selectedSlope) || slopes[0]);
      renderDaysSection();
      renderGearChecklist(false);
      renderHourlyStrip();
      renderSnowPie();
      renderLeadCamSlot();
      initScrollSpy();
      updateOfflineBanner(false);

      // Lazy-load MapLibre satellite modal only when explicitly opened or linked via #sec-map
      if (window.location.hash === '#sec-map') {
        openSatMap();
      } else if (window.location.hash) {
        const target = document.querySelector(window.location.hash);
        if (target) target.scrollIntoView({ behavior: 'instant' });
      }
    }

    let wasOfflineThisSession = !navigator.onLine;
    function updateOfflineBanner(reconnectedEvent = false) {
      const bar = document.getElementById('offlineBar');
      if (!bar) return;
      const pill = document.getElementById('heroFreshnessPill');
      if (pill && !pill.dataset.onlineHtml) {
        pill.dataset.onlineHtml = pill.innerHTML;
      }
      const r = window.__REPORT__ || {};
      const dtShort = shortReportDateTime(r);
      const timeMatch = dtShort.match(/\d{2}:\d{2}/);
      const timeOnly = timeMatch ? timeMatch[0] : dtShort;
      const updatedMs = r.updated_iso_kyiv ? Date.parse(r.updated_iso_kyiv) : NaN;
      const ageHours = Number.isFinite(updatedMs) ? (Date.now() - updatedMs) / 3600000 : 0;

      if (!navigator.onLine) {
        wasOfflineThisSession = true;
        bar.innerHTML = `<span class="offline-bar-msg num">${ICONS.cloudOff}<span>Офлайн · дані від ${esc(dtShort)}</span></span>`;
        bar.classList.add('show');
        if (pill) pill.innerHTML = `<span class="dot dot-mute"></span><span>офлайн · ${esc(timeOnly)}</span>`;
        applyMapOfflineState(true);
      } else if (reconnectedEvent || wasOfflineThisSession) {
        bar.innerHTML = `
          <span class="offline-bar-msg"><span>Зв'язок є</span></span>
          <button class="offline-bar-btn" onclick="location.reload()">Оновити</button>
        `;
        bar.classList.add('show');
        if (pill && pill.dataset.onlineHtml) pill.innerHTML = pill.dataset.onlineHtml;
        applyMapOfflineState(false);
      } else if (ageHours > 4.0) {
        bar.innerHTML = `
          <span class="offline-bar-msg num">${ICONS.cloudOff}<span>Дані від ${esc(dtShort)}</span></span>
          <button class="offline-bar-btn" onclick="location.reload()">Оновити</button>
        `;
        bar.classList.add('show');
        if (pill && pill.dataset.onlineHtml) pill.innerHTML = pill.dataset.onlineHtml;
      } else {
        bar.classList.remove('show');
        if (pill && pill.dataset.onlineHtml) pill.innerHTML = pill.dataset.onlineHtml;
      }
      const heroSec = document.getElementById('sec-hero');
      if (heroSec) heroSec.classList.toggle('has-offline-bar', bar.classList.contains('show'));
    }

    window.addEventListener('offline', () => updateOfflineBanner(false));
    window.addEventListener('online', () => updateOfflineBanner(true));

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        if (STATE.layersOpen) { closeLayersPop(); return; }
        if (document.getElementById('lightbox').classList.contains('open')) { closeLightbox(); return; }
        if (STATE.satMapOpen) { closeSatMap(); return; }
        if (STATE.mapFullscreen) toggleMapFullscreen();
        return;
      }
      if (document.getElementById('lightbox').classList.contains('open')) {
        if (e.key === 'ArrowRight') stepLightbox(1);
        if (e.key === 'ArrowLeft') stepLightbox(-1);
        return;
      }
      const tlBox = document.getElementById('tlPlayerBox');
      if (tlBox && e.target && (e.target === tlBox || tlBox.contains(e.target))) {
        if (e.key === ' ' || e.code === 'Space') { e.preventDefault(); toggleTlPlay(); }
        if (e.key === 'ArrowRight') { e.preventDefault(); stepTlFrame(1); }
        if (e.key === 'ArrowLeft') { e.preventDefault(); stepTlFrame(-1); }
      }
    });

    renderApp();

    if ('serviceWorker' in navigator) {
      window.addEventListener('load', () => {
        navigator.serviceWorker.register('./sw.js').catch(() => {});
        if (navigator.storage && navigator.storage.persist) {
          navigator.storage.persist().catch(() => {});
        }
      });
    }
  </script>
</body>
</html>
"""


def _compute_sw_version(static_dir: Path) -> str:
    """Stable hash of SW template + static vendor/font/icon manifest (never depends on weather data timestamp)."""
    h = hashlib.sha1()
    sw_src = static_dir / "sw.js"
    if sw_src.exists():
        h.update(sw_src.read_bytes())
    for sub in ("vendor", "fonts", "icons", "mountain"):
        d = static_dir / sub
        if d.exists():
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    h.update(str(p.relative_to(static_dir)).encode("utf-8"))
                    h.update(str(p.stat().st_size).encode("utf-8"))
    return h.hexdigest()[:8]


def _copy_static_assets(docs_dir: Path, static_dir: Path = STATIC_DIR) -> None:
    """Copy self-hosted vendor JS/CSS, fonts, PNG icons, SVG icon and rendered sw.js into docs/."""
    if not static_dir.exists():
        return
    for sub in ("vendor", "fonts", "icons", "mountain"):
        src_sub = static_dir / sub
        if src_sub.exists():
            shutil.copytree(src_sub, docs_dir / sub, dirs_exist_ok=True)
    svg_src = static_dir / "icon.svg"
    if svg_src.exists():
        shutil.copy2(svg_src, docs_dir / "icon.svg")
    else:
        (docs_dir / "icon.svg").write_text(APP_ICON_SVG, encoding="utf-8")

    sw_src = static_dir / "sw.js"
    if sw_src.exists():
        sw_version = _compute_sw_version(static_dir)
        sw_rendered = sw_src.read_text(encoding="utf-8").replace("__SW_VERSION__", sw_version)
        (docs_dir / "sw.js").write_text(sw_rendered, encoding="utf-8")


def build_site(docs_dir: Path, report: dict[str, Any]) -> None:
    """Write docs/data/latest.json, docs/data/history.json, static PWA assets, sw.js and docs/index.html."""
    data_dir = docs_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    (data_dir / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    history = update_history(data_dir / "history.json", report)

    _copy_static_assets(docs_dir=docs_dir)
    write_sim_texture_from_report(report, docs_dir / "mountain" / "sim_now.png")
    write_zones_mask_from_report(report, docs_dir / "mountain" / "zones_mask.png")
    (docs_dir / "manifest.json").write_text(json.dumps(PWA_MANIFEST, ensure_ascii=False, indent=2), encoding="utf-8")

    geo_data = json.loads(GEO_FILE.read_text(encoding="utf-8")) if GEO_FILE.exists() else {"lifts": {"type": "FeatureCollection", "features": []}, "pistes": {"type": "FeatureCollection", "features": []}, "peaks": {"type": "FeatureCollection", "features": []}}

    report_json = json.dumps(report, ensure_ascii=False).replace("</", "<\\/")
    history_json = json.dumps(history, ensure_ascii=False).replace("</", "<\\/")
    geo_json = json.dumps(geo_data, ensure_ascii=False).replace("</", "<\\/")

    html_out = (
        HTML_TEMPLATE
        .replace("__REPORT_JSON__", report_json)
        .replace("__HISTORY_JSON__", history_json)
        .replace("__GEO_JSON__", geo_json)
    )
    (docs_dir / "index.html").write_text(html_out, encoding="utf-8")
