"""Alpine Editorial v4.0 — Warm Stone Graphite + Live Panorama Hero + Real 3D MapLibre Dragobrat."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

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
    "background_color": "#0D0E0D",
    "theme_color": "#0D0E0D",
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
  <meta name="theme-color" content="#0D0E0D" />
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
      --bg: #0D0E0D;
      --surface: #151715;
      --surface-hi: #1D201D;
      --line: #2A2E2A;
      --line-soft: rgba(237, 235, 229, 0.10);
      --glass: rgba(13, 14, 13, 0.58);
      --glass-strong: rgba(21, 23, 21, 0.84);
      --text: #EDEBE5;
      --text-2: #A4A79F;
      --text-3: #6C706A;
      --good: #8DCB8F;
      --warn: #E3B15A;
      --bad: #E2624B;
      --fog: #BDB7A9;
      --snow: #CFE1E6;
      --mood-tint: transparent;
      --font-display: "Inter Tight", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
      --font-body: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --safe-top: env(safe-area-inset-top, 0px);
      --safe-bottom: env(safe-area-inset-bottom, 0px);
      --dock-h: 64px;
      --dock-gap: max(10px, var(--safe-bottom));
    }

    body[data-mood="fog"]      { --mood-tint: rgba(189, 183, 169, 0.08); }
    body[data-mood="ice"]      { --mood-tint: rgba(226, 98, 75, 0.07); }
    body[data-mood="powder"]   { --mood-tint: rgba(207, 225, 230, 0.09); }
    body[data-mood="bluebird"] { --mood-tint: rgba(141, 203, 143, 0.06); }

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

    /* Top + bottom warm graphite scrim (strong lower contrast for AAA legibility) */
    .hero-scrim {
      position: absolute; inset: 0; z-index: 1; pointer-events: none;
      background:
        linear-gradient(180deg, rgba(13,14,13,0.78) 0%, rgba(13,14,13,0.18) 26%, rgba(13,14,13,0.38) 44%, rgba(13,14,13,0.95) 72%, #0D0E0D 100%);
    }
    .hero-grain {
      position: absolute; inset: 0; z-index: 2; pointer-events: none;
      opacity: 0.055;
      background-image: radial-gradient(rgba(237,235,229,0.7) 0.5px, transparent 0.5px);
      background-size: 3px 3px;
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
      display: flex; flex-direction: column; gap: 16px;
      padding-top: 24px;
    }
    .hero-main-col { display: flex; flex-direction: column; gap: 10px; max-width: 580px; }
    .hero-eyebrow {
      font-size: 12px; font-weight: 500; color: var(--text-2);
      display: flex; align-items: center; gap: 8px; letter-spacing: 0.02em; text-transform: uppercase;
    }
    .hero-verdict {
      font-family: var(--font-display);
      font-weight: 700;
      font-size: 38px;
      line-height: 1.04;
      letter-spacing: -0.03em;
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
    .sheet.expanded { max-height: 54svh; }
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
    .sheet.expanded .sheet-title { white-space: normal; }
    .sheet-meta { font-size: 11.5px; color: var(--text-2); margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sheet.expanded .sheet-meta { white-space: normal; }
    .sheet-status {
      display: inline-flex; align-items: center; gap: 5px;
      font-size: 12px; font-weight: 600; white-space: nowrap; flex-shrink: 0;
    }
    .sheet-body { margin-top: 8px; display: flex; flex-direction: column; gap: 9px; }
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
    .trip-col.uncertain { opacity: 0.42; }
    .trip-col.uncertain .trip-bar-fill { filter: saturate(0.55); }
    .trip-col.uncertain.selected { opacity: 0.88; }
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
      .hero-verdict { font-size: 60px; line-height: 1.02; }
      .hero-reason { font-size: 16px; }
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
      .sheet, .sheet.expanded {
        position: absolute; left: 18px; top: 18px; bottom: auto; right: auto; z-index: 15;
        width: 380px; max-height: calc(100% - 36px);
        background: rgba(19, 21, 19, 0.92); backdrop-filter: blur(24px);
        border: 1px solid var(--line); box-shadow: 0 12px 36px rgba(0, 0, 0, 0.55);
        border-radius: 20px; padding: 16px;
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
      .hero-verdict { font-size: 34px; }
    }
  </style>
</head>
<body>
  <div id="app"></div>

  <nav class="dock" aria-label="Навігація">
    <a class="dock-a active" href="#sec-hero" data-sec="sec-hero">
      <svg class="ic" viewBox="0 0 24 24"><path d="m8 3 4 8 5-5 5 15H2L8 3z"/></svg>
      <span>Стан</span>
    </a>
    <a class="dock-a" href="#sec-map" data-sec="sec-map">
      <svg class="ic" viewBox="0 0 24 24"><polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21"/><line x1="9" x2="9" y1="3" y2="18"/><line x1="15" x2="15" y1="6" y2="21"/></svg>
      <span>3D Карта</span>
    </a>
    <a class="dock-a" href="#sec-forecast" data-sec="sec-forecast">
      <svg class="ic" viewBox="0 0 24 24"><rect width="18" height="18" x="3" y="4" rx="2"/><line x1="16" x2="16" y1="2" y2="6"/><line x1="8" x2="8" y1="2" y2="6"/><line x1="3" x2="21" y1="10" y2="10"/></svg>
      <span>Прогноз</span>
    </a>
    <a class="dock-a" href="#sec-cams" data-sec="sec-cams">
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
      sheetExpanded: false,
      mapIs3D: true,
      mapLayer: 'sat', // 'sat' | 'topo'
      mapFullscreen: false,
      hourlyDay: 'today',
      selectedDayIdx: 0,
      pieProfile: 'piste', // 'ridge' | 'piste' | 'forest'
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
    let windAnimStarted = false;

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
      if (status === 'good') return 'st-good';
      if (status === 'warn' || status === 'ok') return 'st-warn';
      return 'st-bad';
    }
    function statusDotClass(status) {
      if (status === 'good') return 'dot-good';
      if (status === 'warn' || status === 'ok') return 'dot-warn';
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

      return { lifts: rawGeo.lifts, pistes, peaks: rawGeo.peaks };
    }

    function renderLiftPinInner(s) {
      const modeProp = colorPropForMode(STATE.mapColorMode);
      if (s.has_both_sectors && s.sectors?.piste && s.sectors?.forest) {
        const pCol = s.sectors.piste[modeProp] || '#E3B15A';
        const fCol = s.sectors.forest[modeProp] || '#8DCB8F';
        return `<span class="sm-half"><span class="dot" style="background:${pCol};"></span><span>${esc(s.short_name)}</span></span><span class="sm-sep"></span><span class="sm-half"><span class="sm-tree" aria-hidden="true">🌲</span><span class="dot" style="background:${fCol};"></span></span>`;
      }
      const onlySec = s.sectors ? (s.sectors[s.default_sector] || Object.values(s.sectors)[0]) : null;
      const col = onlySec ? (onlySec[modeProp] || '#E3B15A') : (s.status === 'good' ? '#8DCB8F' : s.status === 'bad' ? '#E2624B' : '#E3B15A');
      const tree = (s.default_sector === 'forest') ? '<span class="sm-tree" aria-hidden="true">🌲</span>' : '';
      return `<span class="dot" style="background:${col};"></span>${tree}<span>${esc(s.short_name)}</span>`;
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

      const prog = document.getElementById('tmProgress');
      if (prog && frames.length > 1) {
        prog.style.width = `${((STATE.frameIdx + 1) / frames.length) * 100}%`;
      }
      updateWindCompass();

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
      const btn = document.getElementById('tmPlayBtn');
      const prog = document.getElementById('tmProgress');
      if (btn) {
        btn.classList.toggle('playing', STATE.playingTime);
        btn.innerHTML = STATE.playingTime ? ICONS.pause : ICONS.play;
      }
      if (prog) prog.classList.toggle('on', STATE.playingTime);
      if (timePlayTimer) { clearInterval(timePlayTimer); timePlayTimer = null; }
      if (STATE.playingTime) {
        timePlayTimer = setInterval(() => {
          const next = (STATE.frameIdx + 1) % frames.length;
          selectTimeFrame(next);
        }, 1500);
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
      const list = getLiveSubzones().slice().sort((a, b) => (b.score || 0) - (a.score || 0));
      list.forEach(sz => {
        const el = document.createElement('button');
        el.className = 'slope-marker subzone-pin zoom-hidden';
        el.dataset.sectorId = sz.sector_id;
        const col = sz[modeProp] || sz.color_snow || '#E3B15A';
        const tree = sz.sector === 'forest' ? '<span class="sm-tree" aria-hidden="true">🌲</span>' : '';
        el.innerHTML = `<span class="dot" style="background:${col};"></span>${tree}<span>${esc(sz.short_label)}</span><span class="num" style="opacity:0.78;">${sz.score}</span>`;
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
    }

    function jumpToSnowPie(profileId) {
      if (profileId && window.__REPORT__.snow_pie?.profiles?.[profileId]) {
        STATE.pieProfile = profileId;
        renderSnowPie();
      }
      document.getElementById('snowPieBox')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }

    function selectTrail(tid, fly = true, expandMobile = false) {
      const trails = getLiveTrails();
      const t = trails.find(x => x.id === tid);
      if (!t) return;
      STATE.selectedTrailId = tid;
      STATE.selectedSlope = t.zone_id;
      STATE.selectedSector = t.sector || 'piste';
      STATE.sheetExpanded = window.innerWidth >= 960 ? true : expandMobile;

      Object.entries(mapMarkers).forEach(([k, obj]) => obj.el.classList.toggle('active', k === t.zone_id));

      updateMapHighlights();
      renderTrailSheet(t);
      document.getElementById('slopeSheet')?.classList.toggle('expanded', STATE.sheetExpanded);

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

    function toggleSheet() {
      STATE.sheetExpanded = !STATE.sheetExpanded;
      const sh = document.getElementById('slopeSheet');
      if (sh) sh.classList.toggle('expanded', STATE.sheetExpanded);
      if (!STATE.selectedTrailId) {
        const s = getLiveSlopes().find(x => x.id === STATE.selectedSlope);
        if (s) renderSlopeSheet(s);
      }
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
      const pieTarget = sec ? sec.pie_profile : (s.pie_profile || 'piste');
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
            <div class="sheet-title">${esc(STATE.sheetExpanded || isDesk ? s.name : s.short_name)}${esc(timeTag)}</div>
            <div class="sheet-meta">${esc(dispElev)} · ${esc(s.lifts)}</div>
          </div>
          <div class="sheet-status ${statusColorClass(dispStatus)}">
            <span class="dot ${statusDotClass(dispStatus)}"></span>
            <span>${esc(dispStatusLabel)}</span>
          </div>
        </div>
        <div class="sheet-body">
          ${sectorSwitchHtml}
          <div class="sheet-plain">${esc(dispSummary)}</div>
          <button class="sheet-more-btn" onclick="toggleSheet()">Детальніше · ${zoneTrails.length} ${secNoun} і камера ⌃</button>
          <div class="sheet-extra">
            <div class="sheet-metrics">
              <div class="sm-item">
                <span class="sm-k">Сноуборд · Лижі</span>
                <span class="sm-v num">Борд ${dispSb} · Лижі ${dispSki}</span>
              </div>
              <div class="sm-item">
                <span class="sm-k">Покриття й лід</span>
                <span class="sm-v num">${esc(dispIce >= 70 ? 'Дуже слизько / лід' : dispIce >= 48 ? 'Твердо / скоринка' : dispIce >= 28 ? 'Щільний сніг' : 'М’яко, без льоду')} (${dispIce}%)</span>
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
            <button class="pie-jump-btn" onclick="jumpToSnowPie('${esc(pieTarget)}')">Пиріг снігу для цього схилу →</button>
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
      sh.innerHTML = `
        ${bannerHtml}
        <button class="back-zone-btn" onclick="selectSlope('${esc(t.zone_id)}', false)">← До зони «${esc(parent ? parent.short_name : t.zone_id)}»</button>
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
          <button class="sheet-more-btn" onclick="toggleSheet()">Оцінки, вітер і камера ⌃</button>
          <div class="sheet-extra">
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
        strip.innerHTML = days.map((d, i) => {
          const isSel = i === STATE.selectedDayIdx;
          const sc = STATE.role === 'snowboard' ? d.scores.snowboard_piste : STATE.role === 'ski' ? d.scores.ski_piste : d.scores.overall;
          const pct = Math.max(10, Math.min(100, Math.round((sc / 10) * 100)));
          const inWin = tw.has_window && i >= tw.start_idx && i <= tw.end_idx;
          const winStart = inWin && i === tw.start_idx;
          const winEnd = inWin && i === tw.end_idx;
          const dayNum = (d.display_date || '').split('.')[0];
          const sn = d.metrics.day_snow_top_cm >= 1 ? `+${Math.round(d.metrics.day_snow_top_cm)}см` : '';
          const cls = [
            'trip-col',
            d.is_weekend ? 'wknd' : '',
            d.is_uncertain ? 'uncertain' : '',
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

    function setPieProfile(pid) {
      if (!window.__REPORT__.snow_pie?.profiles?.[pid]) return;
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
      const profiles = pieRoot.profiles || { piste: pieRoot };
      const activeKey = profiles[STATE.pieProfile] ? STATE.pieProfile : (pieRoot.default || 'piste');
      STATE.pieProfile = activeKey;
      const prof = profiles[activeKey] || pieRoot;
      const layers = prof.layers || [];
      const totalCm = Math.max(1, Number(prof.total_cm || 1));
      const srcLabel = activeKey === 'ridge'
        ? 'оцінка · хребет'
        : activeKey === 'forest'
          ? 'оцінка · ліс'
          : 'оцінка · траси';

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

      const tabOrder = ['ridge', 'piste', 'forest'].filter(k => profiles[k]);
      const tabsHtml = tabOrder.length > 1 ? `
        <div class="pie-tabs-row">
          <div class="pie-seg" role="tablist" aria-label="Профіль схилу">
            ${tabOrder.map(k => `
              <button class="pie-tab ${k === activeKey ? 'active' : ''}" data-pie-prof="${esc(k)}" onclick="setPieProfile('${esc(k)}')">${esc(profiles[k].label)}</button>
            `).join('')}
          </div>
        </div>
        <div class="pie-examples">${esc(prof.examples || '')} · ~${prof.elev_m || 1500} м</div>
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

      const gridCol = 'rgba(237,235,229,0.06)';
      const tickCol = '#6C706A';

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
                borderColor: '#EDEBE5', backgroundColor: '#EDEBE5',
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
                backgroundColor: 'rgba(207, 225, 230, 0.35)', borderRadius: 4, barPercentage: 0.38, yAxisID: 'yP'
              }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#A4A79F', boxWidth: 10, font: { size: 11 } } } },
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
              { type: 'line', label: '1700 м (°C)', data: tl.map(x => x.temp_top), borderColor: '#EDEBE5', tension: 0.35, pointRadius: 0, borderWidth: 2, yAxisID: 'yT' },
              { type: 'line', label: '1350 м (°C)', data: tl.map(x => x.temp_base), borderColor: '#A4A79F', tension: 0.35, pointRadius: 0, borderWidth: 1.6, yAxisID: 'yT' },
              { type: 'line', label: '0°C', data: tl.map(() => 0), borderColor: 'rgba(226,98,75,0.6)', borderDash: [4, 4], pointRadius: 0, borderWidth: 1.2, yAxisID: 'yT' },
              { type: 'bar', label: 'Сніг 3г (см)', data: tl.map(x => x.snow_top_3h), backgroundColor: 'rgba(207,225,230,0.42)', yAxisID: 'yP' },
              { type: 'bar', label: 'Дощ 3г (мм)', data: tl.map(x => x.rain_base_3h), backgroundColor: 'rgba(226,98,75,0.65)', yAxisID: 'yP' }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#A4A79F', boxWidth: 10, font: { size: 11 } } } },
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
              { label: 'Видимість 1700м (км)', data: tl.map(x => x.vis_top_km), borderColor: '#BDB7A9', backgroundColor: 'rgba(189,183,169,0.1)', fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2, yAxisID: 'yV' },
              { label: 'Поріг «молока» (1 км)', data: tl.map(() => 1.0), borderColor: 'rgba(227,177,90,0.75)', borderDash: [4, 4], pointRadius: 0, borderWidth: 1.3, yAxisID: 'yV' },
              { label: 'Пориви вітру (км/г)', data: tl.map(x => x.gust_top_kmh), borderColor: '#E2624B', tension: 0.35, pointRadius: 0, borderWidth: 1.5, yAxisID: 'yW' }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#A4A79F', boxWidth: 10, font: { size: 11 } } } },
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

      // Honest snow cover phrasing (unified ~30 cm across Hero, Forecast, and Snow Pie!)
      const isCamCal = m.depth_source === 'model+cam' || m.depth_source === 'model+cam_cached';
      const coverMain = isCamCal ? 'Є сніг' : `~${Math.round(m.depth_top_cm)} см`;
      const coverSub = m.depth_source === 'model+cam'
        ? `~${Math.round(m.depth_top_cm)} см за камерами · модель ${Math.round(m.depth_model_cm)} см`
        : m.depth_source === 'model+cam_cached'
          ? `~${Math.round(m.depth_top_cm)} см (камера ${m.cam_cache_time_kyiv || ''}) · модель ${Math.round(m.depth_model_cm)}`.trim()
          : `за 72 год: +${m.snow_72h_top_cm} см`;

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
            ${isDaylightCachedHero ? ICONS.sun : ICONS.moon}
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

      document.getElementById('app').innerHTML = `
        <!-- SCREEN 1: FULL-BLEED CINEMATIC LIVE CAMERA HERO -->
        <section id="sec-hero" class="hero ${nightBadgeTxt ? 'has-night-row' : ''} ${fogNowOnCached ? 'fog-dim' : ''}">
          <div class="hero-bg">
            ${hs.src ? `<img id="heroBgImg" src="${esc(hs.src)}" ${hs.live_url ? `data-live-url="${esc(hs.live_url)}"` : ''} alt="${esc(hs.name)}" />` : ''}
          </div>
          <div class="hero-scrim"></div>
          <div class="hero-grain"></div>

          <div class="hero-top">
            <div class="hero-nav">
              <div class="loc-title">
                <span>Драгобрат</span>
                <span class="loc-sub num">1350–1700 м</span>
              </div>
              <div class="nav-right">
                <span class="glass-chip num" id="heroFreshnessPill">
                  <span class="dot ${heroIsVeryFresh && !isDaylightCachedHero ? 'dot-live' : 'dot-mute'}"></span>
                  ${heroCamMatched ? `дані ${esc(heroCamMatched.age_label)}` : esc(r.updated_at_kyiv)}
                </span>
                <button class="glass-chip" onclick="shareStatus()" aria-label="Поділитись з другом">
                  ${ICONS.share}
                  <span>Другу</span>
                </button>
              </div>
            </div>

            <div class="role-switch" role="tablist">
              <button class="role-btn ${STATE.role === 'both' ? 'active' : ''}" data-role="both" onclick="setRole('both')">Разом</button>
              <button class="role-btn ${STATE.role === 'snowboard' ? 'active' : ''}" data-role="snowboard" onclick="setRole('snowboard')">Я · Борд</button>
              <button class="role-btn ${STATE.role === 'ski' ? 'active' : ''}" data-role="ski" onclick="setRole('ski')">Друг · Лижі</button>
            </div>
            ${heroNightRowHtml}
            <div class="offline-bar" id="offlineBar" role="status" aria-live="polite"></div>
          </div>

          ${buildAltitudeScaleHtml(c)}

          <div class="hero-bottom">
            <div class="hero-main-col">
              <div class="hero-eyebrow">
                <span class="dot ${statusDotClass(overallStatus)}"></span>
                <span class="${statusColorClass(overallStatus)} ${c.snow_type.hint ? 'term-hint-btn' : ''}" ${c.snow_type.hint ? `title="${esc(c.snow_type.hint)}" onclick="showToast('${esc(c.snow_type.hint)}')"` : ''}>${esc(c.snow_type.label)}</span>
                <span>·</span>
                <span class="num">${esc(c.weekday_ua)}, ${esc(c.display_date)}</span>
              </div>
              <h1 class="hero-verdict" id="heroVerdict">${esc(p.verdict_title)}</h1>
              <p class="hero-reason" id="heroReason">${esc(p.verdict_summary)}</p>
              <div class="mobile-riders-inline num">
                <span>Борд <strong>${c.scores.snowboard_piste}/10</strong></span>
                <span>·</span>
                <span>Лижі <strong>${c.scores.ski_piste}/10</strong></span>
                <span>·</span>
                <span>Фрірайд <strong>${c.scores.light_freeride}/10</strong></span>
              </div>
            </div>

            <div>
              <div class="desktop-riders">
                <div class="dr-card">
                  <span class="dr-who">Сноуборд (ти)</span>
                  <div class="dr-val num">${c.scores.snowboard_piste}<span class="dr-word st-mute">${esc(p.sb_word)}</span></div>
                </div>
                <div class="dr-card">
                  <span class="dr-who">Лижі (друг)</span>
                  <div class="dr-val num">${c.scores.ski_piste}<span class="dr-word st-mute">${esc(p.ski_word)}</span></div>
                </div>
              </div>

              <div class="hud-4">
                <div class="hud-cell">
                  <div class="hud-k"><span>Покрив</span>${ICONS.snow}</div>
                  <div class="hud-v num">${esc(coverMain)}</div>
                  <div class="hud-s num">${esc(coverSub)}</div>
                </div>
                <div class="hud-cell">
                  <div class="hud-k"><span>Лід · 72 год</span><span class="dot ${iceIsPrimaryAlert ? 'dot-bad' : 'dot-mute'}"></span></div>
                  <div class="hud-v num">${c.ice.score}%</div>
                  <div class="hud-s ${iceIsPrimaryAlert ? 'st-bad' : ''}">${esc(c.ice.label)}</div>
                </div>
                <div class="hud-cell">
                  <div class="hud-k"><span>Видимість</span>${ICONS.fog}</div>
                  <div class="hud-v num">${(c.fog.top_1700.vis_m/1000).toFixed(1)} км</div>
                  <div class="hud-s">${esc(c.fog.cloud_base_text)}</div>
                </div>
                <div class="hud-cell">
                  <div class="hud-k"><span>Вітер · 1700 м</span>${ICONS.wind}</div>
                  <div class="hud-v num">${m.day_max_gust_top_kmh} км/г</div>
                  <div class="hud-s ${windIsPrimaryAlert ? 'st-bad' : ''}">${fmtTemp1(m.temp_now_top)} верх · ${fmtTemp1(m.temp_now_base)} низ</div>
                </div>
              </div>
            </div>

            <div class="hero-foot" style="grid-column:1 / -1;">
              <span class="cam-source">
                ${ICONS.cam}
                <span id="heroCamCredit">${esc(heroFootLabel)}</span>
              </span>
              <a class="scroll-cue" href="#sec-map">
                <span>3D-карта</span>
                ${ICONS.chevronDown}
              </a>
            </div>
          </div>
        </section>

        <!-- SCREEN 2: FULL-BLEED REAL 3D MAPLIBRE DRAGOBRAT MAP (TIME MACHINE + WIND) -->
        <section id="sec-map" class="map-section">
          <div id="map3d"></div>
          <canvas id="windCanvas"></canvas>

          <div class="map-hud-tl">
            <div class="map-top-row">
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
              <div class="sheet-handle-wrap" onclick="toggleSheet()"><div class="sheet-handle"></div></div>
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

      if (STATE.role !== 'both') updateHeroRoleText();
      updateMapLegend();
      renderSlopeSheet(slopes.find(x => x.id === STATE.selectedSlope) || slopes[0]);
      renderDaysSection();
      renderGearChecklist(false);
      renderHourlyStrip();
      renderSnowPie();
      renderLeadCamSlot();
      initScrollSpy();
      updateOfflineBanner(false);

      // Initialize 3D MapLibre right after first paint & support direct hash navigation (#sec-map)
      if (window.location.hash) {
        const target = document.querySelector(window.location.hash);
        if (target) target.scrollIntoView({ behavior: 'instant' });
        init3DMap();
      } else {
        setTimeout(init3DMap, 120);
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
        if (STATE.mapFullscreen) toggleMapFullscreen();
        closeLightbox();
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
    for sub in ("vendor", "fonts", "icons"):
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
    for sub in ("vendor", "fonts", "icons"):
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
