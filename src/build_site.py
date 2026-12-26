"""Premium mobile-first static PWA dashboard & history builder for GitHub Pages (docs/)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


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
        "snow_emoji": cur["snow_type"]["emoji"],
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
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0f1f3d"/>
      <stop offset="100%" stop-color="#070d19"/>
    </linearGradient>
    <linearGradient id="pk" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#e0f2fe"/>
      <stop offset="55%" stop-color="#38bdf8"/>
      <stop offset="100%" stop-color="#1d4ed8"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" rx="112" fill="url(#bg)"/>
  <circle cx="378" cy="126" r="34" fill="#38bdf8" opacity="0.25"/>
  <path d="M56 392 L188 184 L268 292 L338 150 L456 392 Z" fill="url(#pk)"/>
  <path d="M188 184 L152 241 L182 228 L208 248 L224 233 Z" fill="#ffffff" opacity="0.92"/>
  <path d="M338 150 L298 232 L332 216 L356 238 L378 228 Z" fill="#ffffff" opacity="0.95"/>
  <rect x="70" y="388" width="372" height="14" rx="7" fill="#7dd3fc" opacity="0.35"/>
</svg>
"""

PWA_MANIFEST = {
    "name": "Драгобрат — Сніг, Лід і Туман",
    "short_name": "Драгобрат",
    "description": "Живий монітор снігу, льоду, туману («молока») та камер Драгобрата",
    "start_url": "./",
    "display": "standalone",
    "background_color": "#070d19",
    "theme_color": "#070d19",
    "icons": [
        {
            "src": "icon.svg",
            "sizes": "any",
            "type": "image/svg+xml",
            "purpose": "any maskable",
        }
    ],
}


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="uk">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#070d19" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="Драгобрат" />
  <title>Драгобрат — Сніг, Лід і Туман</title>
  <link rel="manifest" href="manifest.json" />
  <link rel="icon" type="image/svg+xml" href="icon.svg" />
  <link rel="apple-touch-icon" href="icon.svg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
  <style>
    :root {
      --bg: #070d19;
      --bg-2: #0c1527;
      --glass: rgba(15, 25, 44, 0.74);
      --glass-strong: rgba(18, 30, 52, 0.9);
      --glass-soft: rgba(255, 255, 255, 0.04);
      --border: rgba(148, 163, 184, 0.14);
      --border-hi: rgba(125, 211, 252, 0.28);
      --text: #f1f5f9;
      --text-2: #cbd5e1;
      --muted: #8da0ba;
      --accent: #38bdf8;
      --accent-2: #818cf8;
      --good: #34d399;
      --warn: #fbbf24;
      --bad: #fb7185;
      --radius: 20px;
      --radius-sm: 14px;
      --font-ui: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace;
      --safe-bottom: env(safe-area-inset-bottom, 0px);
    }

    * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
    html { scroll-behavior: smooth; width: 100%; max-width: 100%; overflow-x: clip; }
    body {
      font-family: var(--font-ui);
      background:
        radial-gradient(900px 520px at 85% -8%, rgba(56, 189, 248, 0.18), transparent 60%),
        radial-gradient(700px 440px at 10% 8%, rgba(99, 102, 241, 0.14), transparent 60%),
        linear-gradient(180deg, #091224 0%, var(--bg) 45%, #050a14 100%);
      color: var(--text);
      line-height: 1.48;
      width: 100%;
      max-width: 100%;
      min-height: 100vh;
      overflow-x: clip;
      padding-bottom: calc(84px + var(--safe-bottom));
    }

    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    .mono { font-family: var(--font-mono); }

    /* Ambient weather canvas */
    #weatherCanvas {
      position: fixed;
      inset: 0;
      width: 100%;
      height: 100%;
      pointer-events: none;
      z-index: 0;
      opacity: 0.45;
    }

    /* Sticky Top Bar */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 60;
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      background: rgba(7, 13, 25, 0.78);
      border-bottom: 1px solid var(--border);
      padding: 10px 14px;
    }
    .topbar-inner {
      max-width: 1120px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .brand-mini { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .brand-logo {
      width: 34px; height: 34px; border-radius: 10px; flex-shrink: 0;
      background: linear-gradient(135deg, #1d4ed8, #38bdf8);
      display: grid; place-items: center; font-size: 1.15rem;
      box-shadow: 0 4px 16px rgba(56, 189, 248, 0.28);
    }
    .brand-text { display: flex; flex-direction: column; min-width: 0; }
    .brand-title { font-size: 0.98rem; font-weight: 800; letter-spacing: -0.02em; white-space: nowrap; }
    .brand-sub {
      font-size: 0.72rem; color: var(--muted);
      display: flex; align-items: center; gap: 6px; white-space: nowrap;
    }
    .live-dot {
      width: 7px; height: 7px; border-radius: 50%; background: var(--good);
      box-shadow: 0 0 0 0 rgba(52, 211, 153, 0.7);
      animation: pulse 2.2s infinite;
      flex-shrink: 0;
    }
    @keyframes pulse {
      0% { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0.65); }
      70% { box-shadow: 0 0 0 8px rgba(52, 211, 153, 0); }
      100% { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0); }
    }

    .topbar-actions { display: flex; align-items: center; gap: 8px; }
    .icon-btn {
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 7px 11px; border-radius: 999px;
      font-family: var(--font-ui); font-size: 0.78rem; font-weight: 600;
      cursor: pointer; transition: 0.18s ease;
    }
    .icon-btn:hover { background: rgba(56, 189, 248, 0.16); border-color: var(--border-hi); }
    .icon-btn:active { transform: scale(0.96); }

    /* Container */
    .wrap {
      position: relative;
      z-index: 1;
      width: 100%;
      max-width: 1120px;
      margin: 0 auto;
      padding: 14px 12px 18px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      min-width: 0;
    }
    .wrap > * { min-width: 0; max-width: 100%; }

    /* Glass Card */
    .card {
      background: var(--glass);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border: 1px solid var(--border);
      border-top-color: rgba(255, 255, 255, 0.14);
      border-radius: var(--radius);
      padding: 16px;
      box-shadow: 0 12px 34px rgba(2, 6, 23, 0.42);
      min-width: 0;
      max-width: 100%;
    }

    .sec-head {
      display: flex; align-items: center; justify-content: space-between;
      gap: 10px; flex-wrap: wrap; margin-bottom: 12px;
    }
    .sec-title {
      font-size: 1.02rem; font-weight: 800; letter-spacing: -0.015em;
      display: flex; align-items: center; gap: 8px;
    }
    .sec-sub { font-size: 0.78rem; color: var(--muted); }

    /* Role Switcher */
    .role-bar {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 6px;
      background: rgba(12, 21, 39, 0.85);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 5px;
    }
    .role-btn {
      border: none;
      background: transparent;
      color: var(--muted);
      font-family: var(--font-ui);
      font-size: 0.82rem;
      font-weight: 700;
      padding: 9px 8px;
      border-radius: 12px;
      cursor: pointer;
      transition: all 0.2s ease;
      display: flex; align-items: center; justify-content: center; gap: 6px;
    }
    .role-btn.active {
      background: linear-gradient(135deg, rgba(56, 189, 248, 0.24), rgba(129, 140, 248, 0.24));
      color: #ffffff;
      box-shadow: inset 0 0 0 1px rgba(125, 211, 252, 0.4), 0 4px 14px rgba(14, 165, 233, 0.2);
    }

    /* Hero Card */
    .hero-card {
      background:
        radial-gradient(600px 300px at 100% 0%, rgba(56, 189, 248, 0.18), transparent 65%),
        linear-gradient(150deg, rgba(20, 34, 62, 0.92), rgba(10, 18, 34, 0.94));
      border: 1px solid var(--border-hi);
      border-radius: 24px;
      padding: 18px;
      display: grid;
      grid-template-columns: 1.08fr 0.92fr;
      gap: 18px;
      align-items: center;
      position: relative;
      overflow: hidden;
    }
    .hero-left { display: flex; flex-direction: column; gap: 13px; min-width: 0; }
    .hero-status-row { display: flex; align-items: center; gap: 14px; min-width: 0; }
    .big-gauge { position: relative; width: 88px; height: 88px; flex-shrink: 0; }
    .big-gauge svg { width: 88px; height: 88px; transform: rotate(-90deg); }
    .big-gauge .g-val {
      position: absolute; inset: 0;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      line-height: 1;
    }
    .big-gauge .g-num { font-family: var(--font-mono); font-size: 1.55rem; font-weight: 700; }
    .big-gauge .g-den { font-size: 0.68rem; color: var(--muted); margin-top: 2px; }

    .hero-headlines { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
    .snow-pill {
      display: inline-flex; align-items: center; gap: 6px; width: fit-content;
      padding: 4px 11px; border-radius: 999px;
      font-size: 0.78rem; font-weight: 700;
      background: rgba(56, 189, 248, 0.16);
      border: 1px solid rgba(56, 189, 248, 0.34);
      color: #bae6fd;
    }
    .hero-title { font-size: 1.38rem; font-weight: 800; letter-spacing: -0.025em; line-height: 1.18; }
    .hero-rider-tip { font-size: 0.88rem; color: var(--text-2); }

    .best-trip-chip {
      display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap;
      background: rgba(52, 211, 153, 0.12);
      border: 1px solid rgba(52, 211, 153, 0.32);
      color: #a7f3d0;
      padding: 8px 12px; border-radius: 13px;
      font-size: 0.82rem; font-weight: 600;
    }

    .alerts-stack { display: flex; flex-direction: column; gap: 7px; }
    .alert-banner {
      display: flex; align-items: flex-start; gap: 9px;
      padding: 10px 12px; border-radius: 13px; font-size: 0.83rem;
    }
    .alert-good { background: rgba(52, 211, 153, 0.13); border: 1px solid rgba(52, 211, 153, 0.34); }
    .alert-warn { background: rgba(251, 191, 36, 0.12); border: 1px solid rgba(251, 191, 36, 0.34); }

    /* Mountain Cross-Section SVG Box */
    .mtn-box {
      background: rgba(7, 13, 25, 0.62);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 12px 12px 10px;
      display: flex; flex-direction: column; gap: 6px;
      min-width: 0; max-width: 100%; overflow: hidden;
    }
    .mtn-head {
      display: flex; justify-content: space-between; align-items: center;
      font-size: 0.75rem; color: var(--muted); font-weight: 600;
    }
    .mtn-svg { width: 100%; height: auto; display: block; border-radius: 12px; overflow: hidden; }
    .fog-drift { animation: fogDrift 9s ease-in-out infinite alternate; }
    @keyframes fogDrift {
      from { transform: translateX(-8px); }
      to { transform: translateX(8px); }
    }

    /* 3 Rider Rings Row (fits 3-across even on 360px phone!) */
    .rings-3 {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
    }
    .ring-card {
      background: var(--glass);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 13px 8px;
      display: flex; flex-direction: column; align-items: center; text-align: center; gap: 7px;
      transition: transform 0.18s ease, border-color 0.2s ease;
      cursor: pointer;
    }
    .ring-card.highlighted {
      border-color: rgba(56, 189, 248, 0.58);
      background: linear-gradient(180deg, rgba(56, 189, 248, 0.14), rgba(15, 25, 44, 0.85));
      box-shadow: 0 8px 24px rgba(56, 189, 248, 0.14);
    }
    .mini-gauge { position: relative; width: 66px; height: 66px; }
    .mini-gauge svg { width: 66px; height: 66px; transform: rotate(-90deg); }
    .mini-gauge span {
      position: absolute; inset: 0; display: grid; place-items: center;
      font-family: var(--font-mono); font-size: 1.08rem; font-weight: 700;
    }
    .ring-label { font-size: 0.82rem; font-weight: 700; line-height: 1.2; }
    .ring-sub { font-size: 0.7rem; color: var(--muted); }

    /* 2 Hazard Cards (Ice + Fog) */
    .hazards-2 {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 12px;
    }
    .hazard-card {
      background: var(--glass);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 15px;
      display: flex; flex-direction: column; gap: 9px;
    }
    .hazard-top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
    .hazard-name { font-size: 0.86rem; font-weight: 700; color: var(--text-2); }
    .hazard-pct { font-family: var(--font-mono); font-size: 1.5rem; font-weight: 800; line-height: 1; }
    .meter {
      height: 8px; border-radius: 999px;
      background: rgba(255, 255, 255, 0.08);
      overflow: hidden;
    }
    .meter-fill { height: 100%; border-radius: 999px; transition: width 0.6s cubic-bezier(0.22, 1, 0.36, 1); }
    .hazard-badge { font-size: 0.85rem; font-weight: 700; }
    .split-chips { display: flex; flex-wrap: wrap; gap: 6px; font-size: 0.74rem; }
    .chip {
      padding: 4px 8px; border-radius: 9px;
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(255, 255, 255, 0.07);
      color: var(--text-2);
    }

    /* Color helpers */
    .c-good { color: var(--good); }
    .c-warn { color: var(--warn); }
    .c-bad  { color: var(--bad); }
    .bg-good { background: linear-gradient(90deg, #10b981, #34d399); }
    .bg-warn { background: linear-gradient(90deg, #f59e0b, #fbbf24); }
    .bg-bad  { background: linear-gradient(90deg, #e11d48, #fb7185); }

    /* Sectors (3 Zones) */
    .sectors-3 {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
    }
    .sector-card {
      background: rgba(255, 255, 255, 0.035);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 13px;
      display: flex; flex-direction: column; gap: 7px;
    }
    .sector-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
    .sector-name { font-size: 0.9rem; font-weight: 700; }
    .sector-elev { font-size: 0.72rem; color: var(--muted); }
    .status-pill {
      font-size: 0.71rem; font-weight: 700; padding: 3px 8px; border-radius: 999px; white-space: nowrap;
    }
    .sp-good { background: rgba(52, 211, 153, 0.16); color: #6ee7b7; border: 1px solid rgba(52, 211, 153, 0.35); }
    .sp-warn { background: rgba(251, 191, 36, 0.15); color: #fde68a; border: 1px solid rgba(251, 191, 36, 0.35); }
    .sp-bad  { background: rgba(251, 113, 133, 0.15); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.35); }
    .sector-note { font-size: 0.8rem; color: var(--text-2); line-height: 1.42; }

    /* Hourly Strip (Apple-Weather style horizontal snap) */
    .seg-tabs {
      display: inline-flex; gap: 4px;
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--border);
      border-radius: 999px; padding: 3px;
    }
    .seg-btn {
      border: none; background: transparent; color: var(--muted);
      font-family: var(--font-ui); font-size: 0.77rem; font-weight: 700;
      padding: 5px 12px; border-radius: 999px; cursor: pointer; transition: 0.16s ease;
    }
    .seg-btn.active { background: var(--accent); color: #051324; }

    .hourly-strip {
      display: flex; gap: 9px; overflow-x: auto; padding-bottom: 6px;
      scroll-snap-type: x mandatory; -webkit-overflow-scrolling: touch;
      scrollbar-width: thin; scrollbar-color: rgba(148,163,184,0.25) transparent;
    }
    .hour-col {
      scroll-snap-align: start;
      min-width: 82px;
      background: rgba(255, 255, 255, 0.035);
      border: 1px solid var(--border);
      border-radius: 15px;
      padding: 10px 8px;
      display: flex; flex-direction: column; align-items: center; gap: 5px;
      flex-shrink: 0;
    }
    .hour-col.now {
      border-color: rgba(56, 189, 248, 0.6);
      background: rgba(56, 189, 248, 0.13);
    }
    .h-time { font-family: var(--font-mono); font-size: 0.75rem; color: var(--muted); font-weight: 700; }
    .h-ico { font-size: 1.35rem; line-height: 1.1; }
    .h-temp { font-family: var(--font-mono); font-size: 0.88rem; font-weight: 700; }
    .h-temp-sub { font-family: var(--font-mono); font-size: 0.7rem; color: var(--muted); }
    .h-meta { font-size: 0.7rem; color: var(--text-2); text-align: center; }
    .h-vis-bar { width: 100%; height: 4px; border-radius: 99px; background: rgba(255,255,255,0.08); overflow: hidden; }
    .h-vis-fill { height: 100%; border-radius: 99px; }

    /* Altitude Telemetry Split */
    .alt-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
    .alt-box {
      background: rgba(255, 255, 255, 0.03);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px;
    }
    .alt-title { font-size: 0.9rem; font-weight: 800; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
    .kv-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 12px; }
    .kv { display: flex; flex-direction: column; gap: 1px; }
    .kv-k { font-size: 0.71rem; color: var(--muted); }
    .kv-v { font-family: var(--font-mono); font-size: 0.88rem; font-weight: 700; }

    /* 5-Day Interactive Trip Planner */
    .days-row {
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 9px;
    }
    .day-tile {
      background: rgba(255, 255, 255, 0.035);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 12px 10px;
      display: flex; flex-direction: column; gap: 6px;
      cursor: pointer; transition: all 0.18s ease;
    }
    .day-tile:hover { border-color: rgba(148, 163, 184, 0.35); transform: translateY(-1px); }
    .day-tile.selected {
      border-color: var(--accent);
      background: rgba(56, 189, 248, 0.13);
      box-shadow: 0 6px 20px rgba(56, 189, 248, 0.16);
    }
    .day-tile.best { box-shadow: inset 0 0 0 1px rgba(52, 211, 153, 0.45); }
    .day-top { display: flex; justify-content: space-between; align-items: center; font-weight: 800; font-size: 0.86rem; }
    .best-badge {
      display: inline-block; width: fit-content;
      font-size: 0.67rem; font-weight: 800; padding: 2px 7px; border-radius: 999px;
      background: rgba(52, 211, 153, 0.18); color: #6ee7b7;
    }
    .day-detail {
      margin-top: 12px;
      background: rgba(7, 13, 25, 0.55);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px;
      display: flex; flex-direction: column; gap: 10px;
    }
    .reason-ul { padding-left: 18px; display: flex; flex-direction: column; gap: 4px; font-size: 0.84rem; color: var(--text-2); }

    /* Charts */
    .chart-wrap { position: relative; height: 285px; width: 100%; }

    /* Webcams */
    .cams-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 12px;
    }
    .cam-tile {
      background: rgba(255, 255, 255, 0.035);
      border: 1px solid var(--border);
      border-radius: 16px;
      overflow: hidden;
      display: flex; flex-direction: column;
      transition: transform 0.18s ease, border-color 0.2s ease;
    }
    .cam-tile:hover { border-color: var(--border-hi); }
    .cam-frame { position: relative; aspect-ratio: 16 / 9; background: #040812; cursor: pointer; overflow: hidden; }
    .cam-frame img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform 0.35s ease; }
    .cam-frame:hover img { transform: scale(1.02); }
    .cam-tag-l {
      position: absolute; top: 8px; left: 8px;
      padding: 3px 8px; border-radius: 999px;
      background: rgba(7, 13, 25, 0.78); backdrop-filter: blur(6px);
      font-family: var(--font-mono); font-size: 0.7rem; font-weight: 700; color: #e2e8f0;
    }
    .cam-tag-r {
      position: absolute; top: 8px; right: 8px;
      padding: 3px 9px; border-radius: 999px;
      background: rgba(7, 13, 25, 0.82); backdrop-filter: blur(6px);
      font-size: 0.72rem; font-weight: 700;
    }
    .cam-tag-r.milk { background: rgba(251, 191, 36, 0.92); color: #0b1220; }
    .cam-info {
      padding: 10px 12px;
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
    }
    .cam-name { font-size: 0.86rem; font-weight: 700; }

    /* News */
    .news-stack { display: flex; flex-direction: column; gap: 9px; }
    .news-card {
      background: rgba(255, 255, 255, 0.035);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px 14px;
      display: flex; flex-direction: column; gap: 6px;
    }
    .news-top { display: flex; justify-content: space-between; gap: 8px; font-size: 0.75rem; color: var(--muted); flex-wrap: wrap; }
    .news-tags { display: flex; flex-wrap: wrap; gap: 5px; }
    .ntag {
      font-size: 0.7rem; font-weight: 700; padding: 2px 8px; border-radius: 999px;
      background: rgba(56, 189, 248, 0.15); color: #7dd3fc;
    }
    .news-text { font-size: 0.86rem; color: var(--text-2); white-space: pre-line; }

    /* Fullscreen Lightbox */
    .lightbox {
      display: none; position: fixed; inset: 0; z-index: 200;
      background: rgba(3, 7, 16, 0.94); backdrop-filter: blur(10px);
      align-items: center; justify-content: center; padding: 14px;
    }
    .lightbox.open { display: flex; }
    .lb-box { max-width: 980px; width: 100%; display: flex; flex-direction: column; gap: 10px; }
    .lb-img-wrap { position: relative; border-radius: 16px; overflow: hidden; background: #000; }
    .lb-img-wrap img { width: 100%; max-height: 74vh; object-fit: contain; display: block; }
    .lb-bar {
      display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
    }
    .lb-nav { display: flex; gap: 8px; }

    /* Mobile Bottom Dock */
    .bottom-dock {
      position: fixed;
      left: 10px; right: 10px;
      bottom: calc(10px + var(--safe-bottom));
      z-index: 80;
      max-width: 520px;
      margin: 0 auto;
      background: rgba(11, 20, 38, 0.88);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid rgba(148, 163, 184, 0.22);
      border-radius: 20px;
      padding: 6px;
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 4px;
      box-shadow: 0 12px 34px rgba(0, 0, 0, 0.55);
    }
    .dock-item {
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
      padding: 6px 2px; border-radius: 14px;
      color: var(--muted); font-size: 0.67rem; font-weight: 700;
      text-decoration: none !important; transition: 0.16s ease;
    }
    .dock-item span.di { font-size: 1.08rem; line-height: 1.1; }
    .dock-item.active {
      background: rgba(56, 189, 248, 0.18);
      color: #e0f2fe;
    }

    /* Toast */
    .toast {
      position: fixed; top: 64px; left: 50%; transform: translateX(-50%) translateY(-16px);
      z-index: 300; opacity: 0; pointer-events: none;
      background: rgba(15, 23, 42, 0.96); border: 1px solid var(--border-hi);
      color: var(--text); padding: 9px 16px; border-radius: 999px;
      font-size: 0.82rem; font-weight: 700; box-shadow: 0 10px 28px rgba(0,0,0,0.45);
      transition: all 0.22s ease;
    }
    .toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }

    .footer {
      text-align: center; font-size: 0.74rem; color: var(--muted);
      padding: 4px 8px 10px;
    }

    /* Responsive Breakpoints */
    @media (min-width: 900px) {
      body { padding-bottom: 32px; }
      .bottom-dock { display: none; }
    }
    @media (max-width: 860px) {
      .hero-card { grid-template-columns: 1fr; padding: 15px; }
      .hazards-2 { grid-template-columns: 1fr; }
      .sectors-3 { grid-template-columns: 1fr; }
      .alt-2 { grid-template-columns: 1fr; }
      .days-row {
        display: flex; overflow-x: auto; scroll-snap-type: x mandatory;
        padding-bottom: 6px; -webkit-overflow-scrolling: touch;
      }
      .day-tile { min-width: 146px; scroll-snap-align: start; flex-shrink: 0; }
    }
    @media (max-width: 440px) {
      .topbar { padding: 8px 10px; }
      .brand-title { font-size: 0.9rem; }
      .brand-sub { font-size: 0.68rem; }
      .wrap { padding: 10px 10px 16px; gap: 12px; }
      .card { padding: 14px 12px; border-radius: 18px; }
      .hero-card { padding: 14px 12px; border-radius: 20px; }
      .big-gauge, .big-gauge svg { width: 72px; height: 72px; }
      .big-gauge .g-num { font-size: 1.32rem; }
      .hero-title { font-size: 1.12rem; }
      .hero-rider-tip { font-size: 0.82rem; }
      .role-btn { font-size: 0.74rem; padding: 8px 4px; gap: 4px; }
      .chart-wrap { height: 235px; }
      .icon-btn { padding: 6px 9px; }
      .icon-btn span.lbl { display: none; }
      .cams-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <canvas id="weatherCanvas"></canvas>

  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand-mini">
        <div class="brand-logo">🏔️</div>
        <div class="brand-text">
          <div class="brand-title">Драгобрат · Сніг & Туман</div>
          <div class="brand-sub"><span class="live-dot"></span><span id="topUpdated">Завантаження…</span></div>
        </div>
      </div>
      <div class="topbar-actions">
        <button class="icon-btn" onclick="refreshLiveCams(true)" title="Оновити камери">↻ <span class="lbl">Камери</span></button>
        <button class="icon-btn" onclick="shareStatus()" title="Поділитись з другом">📤 <span class="lbl">Другу</span></button>
      </div>
    </div>
  </header>

  <main class="wrap" id="app"></main>

  <nav class="bottom-dock" aria-label="Навігація">
    <a class="dock-item active" href="#sec-home" data-sec="sec-home"><span class="di">🏔️</span><span>Стан</span></a>
    <a class="dock-item" href="#sec-hourly" data-sec="sec-hourly"><span class="di">⏱️</span><span>Години</span></a>
    <a class="dock-item" href="#sec-days" data-sec="sec-days"><span class="di">📅</span><span>5 днів</span></a>
    <a class="dock-item" href="#sec-cams" data-sec="sec-cams"><span class="di">📷</span><span>Камери</span></a>
    <a class="dock-item" href="#sec-news" data-sec="sec-news"><span class="di">💬</span><span>Новини</span></a>
  </nav>

  <div class="lightbox" id="lightbox" onclick="closeLightbox()">
    <div class="lb-box" onclick="event.stopPropagation()">
      <div class="lb-img-wrap">
        <img id="lbImg" src="" alt="Вебкамера Драгобрата" />
      </div>
      <div class="lb-bar">
        <div>
          <div id="lbTitle" style="font-weight:800;font-size:0.96rem;"></div>
          <div id="lbSub" style="font-size:0.76rem;color:var(--muted);"></div>
        </div>
        <div class="lb-nav">
          <button class="icon-btn" onclick="stepLightbox(-1)">←</button>
          <button class="icon-btn" onclick="reloadLightboxLive()">↻ Наживо</button>
          <button class="icon-btn" onclick="stepLightbox(1)">→</button>
          <button class="icon-btn" onclick="closeLightbox()">✕</button>
        </div>
      </div>
    </div>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    window.__REPORT__ = __REPORT_JSON__;
    window.__HISTORY__ = __HISTORY_JSON__;

    const STATE = {
      role: localStorage.getItem('drago_role') || 'both', // 'both' | 'snowboard' | 'ski'
      hourlyDay: 'today',
      selectedDayIdx: 0,
      chartMode: 'weather',
      camFilter: 'all',
      lightboxIdx: 0,
    };

    function esc(s) {
      return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
    }

    function showToast(msg) {
      const t = document.getElementById('toast');
      t.textContent = msg;
      t.classList.add('show');
      clearTimeout(window.__toastTimer);
      window.__toastTimer = setTimeout(() => t.classList.remove('show'), 2400);
    }

    function scoreCls(val, invert = false) {
      if (!invert) return val >= 7.0 ? 'good' : val >= 4.5 ? 'warn' : 'bad';
      return val >= 65 ? 'bad' : val >= 35 ? 'warn' : 'good';
    }

    function strokeColor(cls) {
      return cls === 'good' ? '#34d399' : cls === 'warn' ? '#fbbf24' : '#fb7185';
    }

    function ringSvg(score, size, strokeWidth, cls) {
      const r = (size - strokeWidth) / 2;
      const circ = 2 * Math.PI * r;
      const pct = Math.max(0.04, Math.min(1, score / 10));
      const dash = circ * (1 - pct);
      const col = strokeColor(cls);
      return `
        <svg viewBox="0 0 ${size} ${size}">
          <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="rgba(255,255,255,0.09)" stroke-width="${strokeWidth}"/>
          <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="${col}" stroke-width="${strokeWidth}"
            stroke-linecap="round" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${dash.toFixed(1)}" />
        </svg>
      `;
    }

    function buildMountainSvg(cur) {
      const m = cur.metrics;
      const fogTop = cur.fog.top_1700;
      const fogBase = cur.fog.base_1350;
      const cloudM = cur.fog.cloud_base_m;
      const freezeM = m.freezing_level_m;

      // Map elevation 1250m..1800m -> SVG y 162..22
      const elevToY = (el) => {
        const clamped = Math.max(1250, Math.min(1800, el));
        return Math.round(162 - ((clamped - 1250) / 550) * 140);
      };

      const y1700 = elevToY(1700); // ~47
      const y1520 = elevToY(1520); // ~93
      const y1350 = elevToY(1350); // ~137
      const yFreeze = elevToY(freezeM);
      const showCloud = (cloudM !== null && cloudM <= 1780) || fogTop.score >= 45;
      const yCloud = cloudM !== null ? elevToY(cloudM) : (fogTop.score >= 70 ? y1520 : y1700 + 8);
      const fogOpacity = fogTop.score >= 75 ? 0.62 : fogTop.score >= 50 ? 0.42 : 0.25;

      return `
        <svg class="mtn-svg" viewBox="0 0 380 185" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="skyGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#0f2547"/>
              <stop offset="100%" stop-color="#0a162b"/>
            </linearGradient>
            <linearGradient id="mtnFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#e0f2fe" stop-opacity="0.92"/>
              <stop offset="35%" stop-color="#38bdf8" stop-opacity="0.42"/>
              <stop offset="100%" stop-color="#0f1e38" stop-opacity="0.95"/>
            </linearGradient>
            <linearGradient id="fogBand" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#f8fafc" stop-opacity="${fogOpacity}"/>
              <stop offset="75%" stop-color="#cbd5e1" stop-opacity="${(fogOpacity * 0.72).toFixed(2)}"/>
              <stop offset="100%" stop-color="#cbd5e1" stop-opacity="0"/>
            </linearGradient>
          </defs>

          <rect width="380" height="185" fill="url(#skyGrad)"/>

          <!-- Subtle elevation grid lines -->
          <line x1="0" y1="${y1700}" x2="380" y2="${y1700}" stroke="rgba(148,163,184,0.13)" stroke-dasharray="3 4"/>
          <line x1="0" y1="${y1350}" x2="380" y2="${y1350}" stroke="rgba(148,163,184,0.13)" stroke-dasharray="3 4"/>

          <!-- Mountain silhouette: Oaza (1350m) -> Chaika (1520m) -> Stih/Zhandarm (1700m) -->
          <path d="M0 185 L0 ${y1350 + 8} Q65 ${y1350 - 6} 118 ${y1350 - 2} Q172 ${y1520 + 10} 214 ${y1520} Q262 ${y1700 + 20} 296 ${y1700} Q328 ${y1700 + 18} 380 ${y1520 + 18} L380 185 Z"
                fill="url(#mtnFill)" stroke="rgba(186,230,253,0.45)" stroke-width="1.5"/>

          <!-- Pine trees along base / treeline (1350-1460m) -->
          <g fill="#0f3b3b" opacity="0.9">
            <polygon points="24,148 30,130 36,148"/>
            <polygon points="38,146 45,126 52,146"/>
            <polygon points="56,144 63,125 70,144"/>
            <polygon points="78,142 84,124 90,142"/>
            <polygon points="100,139 106,122 112,139"/>
            <polygon points="122,135 128,119 134,135"/>
          </g>

          <!-- Dynamic Cloud / Milk Layer -->
          ${showCloud ? `
            <g class="fog-drift">
              <rect x="-15" y="0" width="410" height="${Math.max(28, yCloud)}" fill="url(#fogBand)"/>
              <line x1="0" y1="${yCloud}" x2="380" y2="${yCloud}" stroke="rgba(241,245,249,0.55)" stroke-width="1" stroke-dasharray="4 4"/>
              <rect x="8" y="${Math.max(8, yCloud - 19)}" width="128" height="17" rx="8" fill="rgba(15,23,42,0.82)"/>
              <text x="14" y="${Math.max(20, yCloud - 7)}" fill="#f8fafc" font-size="9.5" font-family="Plus Jakarta Sans, sans-serif" font-weight="700">
                🌫️ ${esc(cur.fog.cloud_base_text)}
              </text>
            </g>
          ` : ''}

          <!-- Freezing Level 0°C Line -->
          <line x1="0" y1="${yFreeze}" x2="380" y2="${yFreeze}" stroke="rgba(56,189,248,0.65)" stroke-width="1.2" stroke-dasharray="2 3"/>
          <text x="372" y="${Math.max(12, yFreeze - 4)}" text-anchor="end" fill="#7dd3fc" font-size="9" font-family="JetBrains Mono, monospace" font-weight="700">
            0°C · ${freezeM}м
          </text>

          <!-- Peak Marker: 1700m -->
          <circle cx="296" cy="${y1700}" r="4" fill="#38bdf8" stroke="#fff" stroke-width="1.5"/>
          <rect x="210" y="${Math.max(6, y1700 - 34)}" width="160" height="26" rx="8" fill="rgba(7,13,25,0.85)" stroke="rgba(56,189,248,0.45)"/>
          <text x="218" y="${Math.max(17, y1700 - 22)}" fill="#e0f2fe" font-size="9.5" font-family="Plus Jakarta Sans, sans-serif" font-weight="800">
            ⛰️ Жандарм · 1700 м
          </text>
          <text x="218" y="${Math.max(28, y1700 - 11)}" fill="#93c5fd" font-size="9" font-family="JetBrains Mono, monospace" font-weight="700">
            ${m.temp_now_top}°C · ~${m.depth_top_cm}см · ${m.day_max_gust_top_kmh}км/г
          </text>

          <!-- Base Marker: 1350m -->
          <circle cx="88" cy="${y1350}" r="4" fill="#34d399" stroke="#fff" stroke-width="1.5"/>
          <rect x="10" y="${Math.min(153, y1350 + 8)}" width="154" height="26" rx="8" fill="rgba(7,13,25,0.86)" stroke="rgba(52,211,153,0.45)"/>
          <text x="18" y="${Math.min(164, y1350 + 20)}" fill="#d1fae5" font-size="9.5" font-family="Plus Jakarta Sans, sans-serif" font-weight="800">
            🌲 Оаза / Ліс · 1350 м
          </text>
          <text x="18" y="${Math.min(175, y1350 + 31)}" fill="#6ee7b7" font-size="9" font-family="JetBrains Mono, monospace" font-weight="700">
            ${m.temp_now_base}°C · ~${m.depth_base_cm}см · ${(fogBase.vis_m/1000).toFixed(1)}км
          </text>
        </svg>
      `;
    }

    function setRole(role) {
      STATE.role = role;
      localStorage.setItem('drago_role', role);
      renderApp();
    }

    function setHourlyDay(which) {
      STATE.hourlyDay = which;
      renderHourlyStrip();
    }

    function selectDay(idx) {
      STATE.selectedDayIdx = idx;
      renderDaysSection();
    }

    function setCamFilter(zone) {
      STATE.camFilter = zone;
      renderCamsSection();
    }

    function getFilteredCams() {
      const cams = window.__REPORT__.webcams || [];
      if (STATE.camFilter === 'all') return cams;
      return cams.filter(c => c.zone === STATE.camFilter);
    }

    function openLightboxBySlug(slug) {
      const cams = window.__REPORT__.webcams || [];
      const idx = cams.findIndex(c => c.slug === slug);
      STATE.lightboxIdx = idx >= 0 ? idx : 0;
      updateLightbox();
      document.getElementById('lightbox').classList.add('open');
    }

    function updateLightbox(forceLive = true) {
      const cams = window.__REPORT__.webcams || [];
      const cam = cams[STATE.lightboxIdx];
      if (!cam) return;
      document.getElementById('lbImg').src = forceLive ? `${cam.url}?t=${Date.now()}` : (cam.local_path || cam.url);
      document.getElementById('lbTitle').textContent = `${cam.name} (~${cam.elevation_m} м)`;
      document.getElementById('lbSub').textContent = `${cam.visual_label || 'Камера'} · Натисни «Наживо» для найсвіжішого кадру`;
    }

    function stepLightbox(dir) {
      const cams = window.__REPORT__.webcams || [];
      if (!cams.length) return;
      STATE.lightboxIdx = (STATE.lightboxIdx + dir + cams.length) % cams.length;
      updateLightbox(true);
    }

    function reloadLightboxLive() {
      updateLightbox(true);
      showToast('Кадр оновлено наживо');
    }

    function closeLightbox() {
      document.getElementById('lightbox').classList.remove('open');
    }

    function refreshLiveCams(toast = false) {
      const ts = Date.now();
      document.querySelectorAll('img[data-live-url]').forEach(img => {
        img.src = img.dataset.liveUrl + '?t=' + ts;
      });
      if (toast) showToast('Усі 6 камер оновлено наживо 📷');
    }

    async function shareStatus() {
      const r = window.__REPORT__;
      const c = r.current;
      const text =
        `🏔️ Драгобрат (${r.updated_at_kyiv})\n` +
        `${c.snow_type.emoji} ${c.snow_type.label} (${c.scores.overall}/10)\n` +
        `🏂 Борд: ${c.scores.snowboard_piste}/10 · 🎿 Лижі: ${c.scores.ski_piste}/10 · 🌲 Фрірайд: ${c.scores.light_freeride}/10\n` +
        `🧊 Лід: ${c.ice.score}% · 🌫️ Туман верх: ${c.fog.top_1700.score}% (${c.fog.cloud_base_text})\n` +
        `📅 Найкращий день: ${r.best_day.weekday_ua} ${r.best_day.display_date} (${r.best_day.overall}/10)`;
      const url = window.location.href.split('#')[0];

      if (navigator.share) {
        try {
          await navigator.share({ title: 'Драгобрат — Сніг, Лід і Туман', text, url });
          return;
        } catch (e) {}
      }
      try {
        await navigator.clipboard.writeText(`${text}\n${url}`);
        showToast('Звіт скопійовано — скидай другу в Telegram! 📋');
      } catch (e) {
        showToast('Скопіюй посилання з адресного рядка');
      }
    }

    function renderHourlyStrip() {
      const r = window.__REPORT__;
      const items = STATE.hourlyDay === 'today' ? (r.hourly_today || []) : (r.hourly_tomorrow || []);
      const curH = r.current_hour_kyiv;

      document.querySelectorAll('[data-hday]').forEach(b =>
        b.classList.toggle('active', b.dataset.hday === STATE.hourlyDay)
      );

      const el = document.getElementById('hourlyStrip');
      if (!el) return;
      el.innerHTML = items.map(h => {
        const isNow = STATE.hourlyDay === 'today' && h.hour_num === curH;
        const visCls = scoreCls(h.fog_top_score, true);
        const visPct = Math.max(8, Math.min(100, Math.round((h.vis_top_km / 10) * 100)));
        return `
          <div class="hour-col ${isNow ? 'now' : ''}">
            <div class="h-time">${isNow ? 'ЗАРАЗ' : esc(h.hour)}</div>
            <div class="h-ico">${h.icon}</div>
            <div class="h-temp">${h.temp_top > 0 ? '+' : ''}${h.temp_top}°</div>
            <div class="h-temp-sub">низ ${h.temp_base > 0 ? '+' : ''}${h.temp_base}°</div>
            <div class="h-meta">${h.snow_cm > 0 ? `❄️ +${h.snow_cm}см` : h.rain_mm > 0 ? `🌧️ ${h.rain_mm}мм` : `💨 ${h.gust_top_kmh}км/г`}</div>
            <div class="h-vis-bar" title="Видимість зверху ${h.vis_top_km} км">
              <div class="h-vis-fill bg-${visCls}" style="width:${visPct}%"></div>
            </div>
            <div class="h-temp-sub">${h.vis_top_km} км ${h.fog_top_score >= 70 ? '🌫️' : ''}</div>
          </div>
        `;
      }).join('');
    }

    function renderDaysSection() {
      const r = window.__REPORT__;
      const days = r.forecast_days || [];
      const sel = days[STATE.selectedDayIdx] || days[0];

      const rowEl = document.getElementById('daysRow');
      if (rowEl) {
        rowEl.innerHTML = days.map((d, i) => {
          const isBest = d.date === r.best_day.date;
          const isSel = i === STATE.selectedDayIdx;
          const val = STATE.role === 'snowboard' ? d.scores.snowboard_piste : STATE.role === 'ski' ? d.scores.ski_piste : d.scores.overall;
          const cls = scoreCls(val);
          return `
            <div class="day-tile ${isSel ? 'selected' : ''} ${isBest ? 'best' : ''}" onclick="selectDay(${i})">
              <div class="day-top">
                <span>${esc(d.weekday_ua)} ${esc(d.display_date)}</span>
                <span class="mono c-${cls}">${val}</span>
              </div>
              ${isBest ? '<span class="best-badge">★ Топ день</span>' : `<span class="sec-sub">${d.is_today ? 'Сьогодні' : 'Прогноз'}</span>`}
              <div style="font-size:0.8rem;font-weight:700;margin-top:2px;">${d.snow_type.emoji} ${esc(d.snow_type.label)}</div>
              <div class="split-chips" style="margin-top:auto;">
                <span class="chip">🧊 ${d.ice.score}%</span>
                <span class="chip">🌫️ ${d.fog.top_1700.score}%</span>
                ${d.metrics.day_snow_top_cm > 0 ? `<span class="chip">❄️ +${d.metrics.day_snow_top_cm}см</span>` : ''}
              </div>
            </div>
          `;
        }).join('');
      }

      const detEl = document.getElementById('dayDetail');
      if (detEl && sel) {
        detEl.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:0.95rem;">${esc(sel.weekday_ua)} ${esc(sel.display_date)} — ${sel.snow_type.emoji} ${esc(sel.snow_type.label)}</strong>
            <div class="split-chips">
              <span class="chip">🏂 <strong>${sel.scores.snowboard_piste}</strong></span>
              <span class="chip">🎿 <strong>${sel.scores.ski_piste}</strong></span>
              <span class="chip">🌲 <strong>${sel.scores.light_freeride}</strong></span>
              <span class="chip">🧊 <strong>${sel.ice.score}%</strong></span>
              <span class="chip">🌫️ <strong>${sel.fog.top_1700.score}%</strong></span>
            </div>
          </div>
          <div class="sec-sub">
            1700м: <strong class="mono">${sel.metrics.temp_day_top[0]}..${sel.metrics.temp_day_top[1]}°C</strong> ·
            1350м: <strong class="mono">${sel.metrics.temp_day_base[0]}..${sel.metrics.temp_day_base[1]}°C</strong> ·
            Вітер: <strong class="mono">${sel.metrics.day_max_gust_top_kmh} км/г</strong> ·
            Сніг за день: <strong class="mono">+${sel.metrics.day_snow_top_cm} см</strong> ·
            ${esc(sel.fog.cloud_base_text)}
          </div>
          <ul class="reason-ul">
            ${(sel.ice.reasons || []).map(x => `<li>${esc(x)}</li>`).join('')}
            <li><strong>Порада:</strong> ${esc((sel.tips || [])[0] || '')}</li>
          </ul>
        `;
      }
    }

    function renderCamsSection() {
      document.querySelectorAll('[data-camf]').forEach(b =>
        b.classList.toggle('active', b.dataset.camf === STATE.camFilter)
      );
      const cams = getFilteredCams();
      const el = document.getElementById('camsGrid');
      if (!el) return;
      el.innerHTML = cams.map(cam => {
        const src = cam.local_path ? cam.local_path : cam.url;
        const isMilk = cam.visual_status === 'milk';
        return `
          <div class="cam-tile">
            <div class="cam-frame" onclick="openLightboxBySlug('${esc(cam.slug)}')">
              <img src="${esc(src)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" loading="lazy"
                   onerror="this.src='${esc(cam.url)}?t=' + Date.now()" />
              <span class="cam-tag-l">~${cam.elevation_m} м</span>
              <span class="cam-tag-r ${isMilk ? 'milk' : ''}">${esc(cam.visual_label || 'Камера')}</span>
            </div>
            <div class="cam-info">
              <div>
                <div class="cam-name">${esc(cam.name)}</div>
                <div class="sec-sub">${cam.zone === 'top' ? 'Верх · хребет' : cam.zone === 'mid' ? 'Середина · траси' : 'База · ліс'}</div>
              </div>
              <a href="${esc(cam.page)}" target="_blank" rel="noopener" style="font-size:0.78rem;font-weight:700;">snih.info ↗</a>
            </div>
          </div>
        `;
      }).join('');
    }

    let currentChart = null;
    const nowMarkerPlugin = {
      id: 'nowMarker',
      afterDatasetsDraw(chart) {
        const idx = chart.options.plugins?.nowMarker?.index;
        if (idx === undefined || idx === null) return;
        const meta = chart.getDatasetMeta(0);
        const pt = meta?.data?.[idx];
        if (!pt) return;
        const { ctx, chartArea } = chart;
        ctx.save();
        ctx.beginPath();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = 'rgba(248, 250, 252, 0.55)';
        ctx.lineWidth = 1.4;
        ctx.moveTo(pt.x, chartArea.top);
        ctx.lineTo(pt.x, chartArea.bottom);
        ctx.stroke();
        ctx.fillStyle = 'rgba(56, 189, 248, 0.92)';
        ctx.font = '700 10px Plus Jakarta Sans, sans-serif';
        ctx.fillText('ЗАРАЗ', Math.min(chartArea.right - 38, pt.x + 5), chartArea.top + 13);
        ctx.restore();
      }
    };

    function renderChart(mode) {
      STATE.chartMode = mode;
      document.querySelectorAll('[data-cmode]').forEach(b =>
        b.classList.toggle('active', b.dataset.cmode === mode)
      );
      const canvas = document.getElementById('mainChart');
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      if (currentChart) currentChart.destroy();

      const r = window.__REPORT__;
      const tl = r.timeline || [];
      const hist = window.__HISTORY__ || [];
      const nowIdx = r.now_timeline_idx;

      if (mode === 'weather') {
        currentChart = new Chart(ctx, {
          type: 'bar',
          plugins: [nowMarkerPlugin],
          data: {
            labels: tl.map(x => x.label),
            datasets: [
              {
                type: 'line', label: 'T° 1700м (верх)', data: tl.map(x => x.temp_top),
                borderColor: '#38bdf8', backgroundColor: 'rgba(56,189,248,0.1)',
                tension: 0.35, pointRadius: 0, borderWidth: 2.2, yAxisID: 'yT'
              },
              {
                type: 'line', label: 'T° 1350м (база)', data: tl.map(x => x.temp_base),
                borderColor: '#fbbf24', tension: 0.35, pointRadius: 0, borderWidth: 2, yAxisID: 'yT'
              },
              {
                type: 'line', label: '0°C (межа льоду)', data: tl.map(() => 0),
                borderColor: 'rgba(251,113,133,0.75)', borderDash: [5, 5],
                pointRadius: 0, borderWidth: 1.5, yAxisID: 'yT'
              },
              {
                type: 'bar', label: 'Сніг 3г (см)', data: tl.map(x => x.snow_top_3h),
                backgroundColor: 'rgba(125, 211, 252, 0.55)', borderRadius: 4, yAxisID: 'yP'
              },
              {
                type: 'bar', label: 'Дощ 3г (мм)', data: tl.map(x => x.rain_base_3h),
                backgroundColor: 'rgba(251, 113, 133, 0.78)', borderRadius: 4, yAxisID: 'yP'
              }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
              nowMarker: { index: nowIdx },
              legend: { labels: { color: '#cbd5e1', boxWidth: 10, font: { size: 11, family: 'Plus Jakarta Sans' } } }
            },
            scales: {
              x: { ticks: { color: '#8da0ba', maxTicksLimit: 8, font: { size: 10 } }, grid: { color: 'rgba(148,163,184,0.06)' } },
              yT: { position: 'left', ticks: { color: '#8da0ba', callback: v => v + '°' }, grid: { color: 'rgba(148,163,184,0.09)' } },
              yP: { position: 'right', min: 0, ticks: { color: '#8da0ba' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      } else if (mode === 'fog') {
        currentChart = new Chart(ctx, {
          type: 'line',
          plugins: [nowMarkerPlugin],
          data: {
            labels: tl.map(x => x.label),
            datasets: [
              {
                label: 'Видимість 1700м (км)', data: tl.map(x => x.vis_top_km),
                borderColor: '#f1f5f9', backgroundColor: 'rgba(241,245,249,0.12)',
                fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2.2, yAxisID: 'yV'
              },
              {
                label: 'Видимість 1350м (км)', data: tl.map(x => x.vis_base_km),
                borderColor: '#38bdf8', tension: 0.35, pointRadius: 0, borderWidth: 1.8, yAxisID: 'yV'
              },
              {
                label: 'Поріг «молока» (1 км)', data: tl.map(() => 1.0),
                borderColor: 'rgba(251,191,36,0.9)', backgroundColor: 'rgba(251,191,36,0.12)',
                fill: 'origin', borderDash: [4, 4], pointRadius: 0, borderWidth: 1.5, yAxisID: 'yV'
              },
              {
                label: 'Пориви вітру 1700м (км/г)', data: tl.map(x => x.gust_top_kmh),
                borderColor: '#fb7185', tension: 0.35, pointRadius: 0, borderWidth: 1.7, yAxisID: 'yW'
              }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
              nowMarker: { index: nowIdx },
              legend: { labels: { color: '#cbd5e1', boxWidth: 10, font: { size: 11, family: 'Plus Jakarta Sans' } } }
            },
            scales: {
              x: { ticks: { color: '#8da0ba', maxTicksLimit: 8, font: { size: 10 } }, grid: { color: 'rgba(148,163,184,0.06)' } },
              yV: { position: 'left', min: 0, max: 15, ticks: { color: '#8da0ba', callback: v => v + ' км' }, grid: { color: 'rgba(148,163,184,0.09)' } },
              yW: { position: 'right', min: 0, ticks: { color: '#8da0ba', callback: v => v + ' км/г' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      } else {
        currentChart = new Chart(ctx, {
          type: 'line',
          data: {
            labels: hist.map(x => x.display_date),
            datasets: [
              { label: '🏂 Сноуборд (/10)', data: hist.map(x => x.snowboard), borderColor: '#38bdf8', tension: 0.25, borderWidth: 2.2, yAxisID: 'yS' },
              { label: '🎿 Лижі (/10)', data: hist.map(x => x.ski), borderColor: '#34d399', tension: 0.25, borderWidth: 2.2, yAxisID: 'yS' },
              { label: '🌲 Фрірайд (/10)', data: hist.map(x => x.freeride), borderColor: '#a78bfa', tension: 0.25, borderWidth: 2, yAxisID: 'yS' },
              { label: '🧊 Ризик льоду (%)', data: hist.map(x => x.ice_score), borderColor: '#fb7185', borderDash: [4, 4], tension: 0.25, borderWidth: 1.8, yAxisID: 'yI' }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#cbd5e1', boxWidth: 10, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: '#8da0ba' }, grid: { color: 'rgba(148,163,184,0.06)' } },
              yS: { position: 'left', min: 0, max: 10, ticks: { color: '#8da0ba' }, grid: { color: 'rgba(148,163,184,0.09)' } },
              yI: { position: 'right', min: 0, max: 100, ticks: { color: '#8da0ba', callback: v => v + '%' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      }
    }

    function initAmbientCanvas() {
      const canvas = document.getElementById('weatherCanvas');
      const ctx = canvas.getContext('2d');
      const c = window.__REPORT__.current;
      const isSnowing = c.metrics.day_snow_top_cm >= 1 || c.snow_type.code === 'powder';
      const isFoggy = c.fog.top_1700.score >= 55;

      let w = 0, h = 0;
      const resize = () => {
        w = canvas.width = window.innerWidth;
        h = canvas.height = window.innerHeight;
      };
      resize();
      window.addEventListener('resize', resize);

      const count = isSnowing ? 55 : 26;
      const pts = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        r: isSnowing ? (1.2 + Math.random() * 2.4) : (isFoggy ? 40 + Math.random() * 65 : 1 + Math.random() * 1.5),
        vx: (Math.random() - 0.5) * (isSnowing ? 0.6 : 0.25),
        vy: isSnowing ? (0.5 + Math.random() * 1.1) : (isFoggy ? 0.04 : 0.15),
        a: isSnowing ? (0.25 + Math.random() * 0.55) : (isFoggy ? 0.035 + Math.random() * 0.04 : 0.22 + Math.random() * 0.35),
      }));

      function tick() {
        ctx.clearRect(0, 0, w, h);
        for (const p of pts) {
          p.x += p.vx; p.y += p.vy;
          if (p.y > h + p.r) { p.y = -p.r; p.x = Math.random() * w; }
          if (p.x > w + p.r) p.x = -p.r;
          if (p.x < -p.r) p.x = w + p.r;
          ctx.beginPath();
          if (isFoggy && !isSnowing) {
            const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
            g.addColorStop(0, `rgba(226,232,240,${p.a})`);
            g.addColorStop(1, 'rgba(226,232,240,0)');
            ctx.fillStyle = g;
          } else {
            ctx.fillStyle = `rgba(224,242,254,${p.a})`;
          }
          ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
          ctx.fill();
        }
        requestAnimationFrame(tick);
      }
      tick();
    }

    function initScrollSpy() {
      const links = document.querySelectorAll('.dock-item');
      const obs = new IntersectionObserver(entries => {
        entries.forEach(en => {
          if (en.isIntersecting) {
            links.forEach(l => l.classList.toggle('active', l.dataset.sec === en.target.id));
          }
        });
      }, { rootMargin: '-28% 0px -58% 0px' });
      ['sec-home', 'sec-hourly', 'sec-days', 'sec-cams', 'sec-news'].forEach(id => {
        const el = document.getElementById(id);
        if (el) obs.observe(el);
      });
    }

    function renderApp() {
      const r = window.__REPORT__;
      const c = r.current;
      const m = c.metrics;

      document.getElementById('topUpdated').textContent = `Оновлено ${r.updated_at_kyiv} (Київ)`;

      const primaryScore =
        STATE.role === 'snowboard' ? c.scores.snowboard_piste :
        STATE.role === 'ski' ? c.scores.ski_piste : c.scores.overall;
      const primaryLabel =
        STATE.role === 'snowboard' ? 'Твій сноуборд-індекс' :
        STATE.role === 'ski' ? 'Індекс для лиж (друг)' : 'Загальний індекс катання';
      const primaryTip =
        STATE.role === 'snowboard' ? (c.rider_tips?.snowboard || c.tips[0]) :
        STATE.role === 'ski' ? (c.rider_tips?.ski || c.tips[0]) : c.tips[0];

      const pCls = scoreCls(primaryScore);
      const sbCls = scoreCls(c.scores.snowboard_piste);
      const skiCls = scoreCls(c.scores.ski_piste);
      const frCls = scoreCls(c.scores.light_freeride);
      const iceCls = scoreCls(c.ice.score, true);
      const fogTopCls = scoreCls(c.fog.top_1700.score, true);

      const alertsHtml = (r.alerts || []).map(a => `
        <div class="alert-banner ${a.severity === 'good' ? 'alert-good' : 'alert-warn'}">
          <span>${esc(a.emoji)}</span>
          <div><strong>${esc(a.title)}</strong> — ${esc(a.text)}</div>
        </div>
      `).join('');

      const sectorsHtml = (c.sectors || []).map(s => `
        <div class="sector-card">
          <div class="sector-head">
            <div>
              <div class="sector-name">${esc(s.emoji)} ${esc(s.name)}</div>
              <div class="sector-elev">${esc(s.elevation)}</div>
            </div>
            <span class="status-pill sp-${esc(s.status)}">${esc(s.label)}</span>
          </div>
          <div class="sector-note">${esc(s.note)}</div>
        </div>
      `).join('');

      const newsHtml = (r.news || []).length
        ? r.news.map(n => `
            <article class="news-card">
              <div class="news-top">
                <span><strong>${esc(n.channel_title)}</strong> · ${esc(n.display_date)}</span>
                <a href="${esc(n.url)}" target="_blank" rel="noopener">Відкрити ↗</a>
              </div>
              ${(n.tags || []).length ? `<div class="news-tags">${n.tags.map(t => `<span class="ntag">${esc(t)}</span>`).join('')}</div>` : ''}
              <div class="news-text">${esc(n.text)}</div>
            </article>
          `).join('')
        : '<div class="sec-sub">Постів поки немає.</div>';

      document.getElementById('app').innerHTML = `
        <div class="role-bar" role="tablist" aria-label="Профіль катання">
          <button class="role-btn ${STATE.role === 'both' ? 'active' : ''}" onclick="setRole('both')">🤝 Разом</button>
          <button class="role-btn ${STATE.role === 'snowboard' ? 'active' : ''}" onclick="setRole('snowboard')">🏂 Я (Борд)</button>
          <button class="role-btn ${STATE.role === 'ski' ? 'active' : ''}" onclick="setRole('ski')">🎿 Друг (Лижі)</button>
        </div>

        <section id="sec-home" class="hero-card">
          <div class="hero-left">
            <div class="hero-status-row">
              <div class="big-gauge">
                ${ringSvg(primaryScore, 88, 7, pCls)}
                <div class="g-val">
                  <span class="g-num c-${pCls}">${primaryScore}</span>
                  <span class="g-den">з 10</span>
                </div>
              </div>
              <div class="hero-headlines">
                <span class="snow-pill">${esc(c.snow_type.emoji)} ${esc(c.snow_type.label)}</span>
                <h1 class="hero-title">${esc(primaryLabel)}</h1>
                <div class="hero-rider-tip">${esc(primaryTip)}</div>
              </div>
            </div>

            ${alertsHtml ? `<div class="alerts-stack">${alertsHtml}</div>` : ''}

            <div class="best-trip-chip">
              <span>📅 Найкращий день (5 дн):</span>
              <strong>${esc(r.best_day.weekday_ua)} ${esc(r.best_day.display_date)} · ${r.best_day.overall}/10 (${esc(r.best_day.snow_label)})</strong>
            </div>
          </div>

          <div class="mtn-box">
            <div class="mtn-head">
              <span>⛰️ Профіль Драгобрата зараз</span>
              <span class="mono">1350 м → 1700 м</span>
            </div>
            ${buildMountainSvg(c)}
          </div>
        </section>

        <section class="rings-3">
          <div class="ring-card ${STATE.role === 'snowboard' ? 'highlighted' : ''}" onclick="setRole('snowboard')">
            <div class="mini-gauge">
              ${ringSvg(c.scores.snowboard_piste, 66, 6, sbCls)}
              <span class="c-${sbCls}">${c.scores.snowboard_piste}</span>
            </div>
            <div class="ring-label">🏂 Сноуборд</div>
            <div class="ring-sub">траси (ти)</div>
          </div>

          <div class="ring-card ${STATE.role === 'ski' ? 'highlighted' : ''}" onclick="setRole('ski')">
            <div class="mini-gauge">
              ${ringSvg(c.scores.ski_piste, 66, 6, skiCls)}
              <span class="c-${skiCls}">${c.scores.ski_piste}</span>
            </div>
            <div class="ring-label">🎿 Лижі</div>
            <div class="ring-sub">траси (друг)</div>
          </div>

          <div class="ring-card" onclick="document.getElementById('sec-sectors').scrollIntoView({behavior:'smooth'})">
            <div class="mini-gauge">
              ${ringSvg(c.scores.light_freeride, 66, 6, frCls)}
              <span class="c-${frCls}">${c.scores.light_freeride}</span>
            </div>
            <div class="ring-label">🌲 Фрірайд</div>
            <div class="ring-sub">база ~${m.depth_top_cm} см</div>
          </div>
        </section>

        <section class="hazards-2">
          <div class="hazard-card">
            <div class="hazard-top">
              <span class="hazard-name">🧊 Ризик льоду (історія 72 год)</span>
              <span class="hazard-pct c-${iceCls}">${c.ice.score}%</span>
            </div>
            <div class="meter"><div class="meter-fill bg-${iceCls}" style="width:${c.ice.score}%"></div></div>
            <div class="hazard-badge c-${iceCls}">${esc(c.ice.label)}</div>
            <div class="sec-sub">${esc(c.ice.reasons[0])}</div>
            <div class="split-chips">
              <span class="chip">❄️ 24г: <strong>+${m.snow_24h_top_cm} см</strong></span>
              <span class="chip">❄️ 72г: <strong>+${m.snow_72h_top_cm} см</strong></span>
              <span class="chip">🌧️ Дощ 72г: <strong>${c.ice.rain_72h_base_mm} мм</strong></span>
            </div>
          </div>

          <div class="hazard-card">
            <div class="hazard-top">
              <span class="hazard-name">🌫️ Туманність / «Молоко»</span>
              <span class="hazard-pct c-${fogTopCls}">${c.fog.top_1700.score}%</span>
            </div>
            <div class="meter"><div class="meter-fill bg-${fogTopCls}" style="width:${c.fog.top_1700.score}%"></div></div>
            <div class="hazard-badge c-${fogTopCls}">${esc(c.fog.top_1700.label)} · ${esc(c.fog.cloud_base_text)}</div>
            <div class="sec-sub">🕶️ ${esc(c.fog.lens_advice)}</div>
            <div class="split-chips">
              <span class="chip">⛰️ 1700м: <strong>${(c.fog.top_1700.vis_m/1000).toFixed(1)} км</strong></span>
              <span class="chip">🌲 1350м: <strong>${(c.fog.base_1350.vis_m/1000).toFixed(1)} км</strong></span>
              <span class="chip">💧 RH: <strong>${c.fog.top_1700.rh}%</strong></span>
            </div>
          </div>
        </section>

        <section id="sec-sectors" class="card">
          <div class="sec-head">
            <div class="sec-title">🗺️ Сектори Драгобрата сьогодні</div>
            <span class="sec-sub">Де краще катати прямо зараз</span>
          </div>
          <div class="sectors-3">${sectorsHtml}</div>
        </section>

        <section id="sec-hourly" class="card">
          <div class="sec-head">
            <div class="sec-title">⏱️ По годинах (08:00–17:00)</div>
            <div class="seg-tabs">
              <button class="seg-btn active" data-hday="today" onclick="setHourlyDay('today')">Сьогодні</button>
              <button class="seg-btn" data-hday="tomorrow" onclick="setHourlyDay('tomorrow')">Завтра</button>
            </div>
          </div>
          <div class="hourly-strip" id="hourlyStrip"></div>
          <div class="sec-sub" style="margin-top:6px;">Кольорова смужка знизу — видимість на 1700 м (зелена = ясно, жовта/червона = туман/молоко).</div>
        </section>

        <section id="sec-days" class="card">
          <div class="sec-head">
            <div class="sec-title">📅 Коли їхати — 5 днів</div>
            <span class="sec-sub">Натисни на день для деталей</span>
          </div>
          <div class="days-row" id="daysRow"></div>
          <div class="day-detail" id="dayDetail"></div>
        </section>

        <section class="card">
          <div class="sec-head">
            <div class="sec-title">📈 Графіки: 7д історія → 5д прогноз</div>
            <div class="seg-tabs">
              <button class="seg-btn active" data-cmode="weather" onclick="renderChart('weather')">T° + Сніг</button>
              <button class="seg-btn" data-cmode="fog" onclick="renderChart('fog')">Туман + Вітер</button>
              <button class="seg-btn" data-cmode="history" onclick="renderChart('history')">Сезон</button>
            </div>
          </div>
          <div class="chart-wrap"><canvas id="mainChart"></canvas></div>
        </section>

        <section class="card">
          <div class="sec-head">
            <div class="sec-title">📡 Телеметрія по висотах</div>
            <span class="sec-sub">Open-Meteo 1350 м vs 1700 м</span>
          </div>
          <div class="alt-2">
            <div class="alt-box">
              <div class="alt-title"><span>⛰️ Стіг / Жандарм</span><span class="mono c-good" style="font-size:0.78rem;">1700 м</span></div>
              <div class="kv-grid">
                <div class="kv"><span class="kv-k">Температура зараз</span><span class="kv-v">${m.temp_now_top}°C</span></div>
                <div class="kv"><span class="kv-k">Діапазон вдень</span><span class="kv-v">${m.temp_day_top[0]}..${m.temp_day_top[1]}°C</span></div>
                <div class="kv"><span class="kv-k">Висота снігу</span><span class="kv-v">~${m.depth_top_cm} см</span></div>
                <div class="kv"><span class="kv-k">Сніг 24г / 72г / 7д</span><span class="kv-v">+${m.snow_24h_top_cm}/${m.snow_72h_top_cm}/${m.snow_7d_top_cm}</span></div>
                <div class="kv"><span class="kv-k">Пориви вітру вдень</span><span class="kv-v">${m.day_max_gust_top_kmh} км/г (${(m.day_max_gust_top_kmh/3.6).toFixed(0)} м/с)</span></div>
                <div class="kv"><span class="kv-k">Нульова ізотерма</span><span class="kv-v">${m.freezing_level_m} м</span></div>
              </div>
            </div>
            <div class="alt-box">
              <div class="alt-title"><span>🌲 Оаза / Журавель</span><span class="mono" style="font-size:0.78rem;color:var(--accent);">1350 м</span></div>
              <div class="kv-grid">
                <div class="kv"><span class="kv-k">Температура зараз</span><span class="kv-v">${m.temp_now_base}°C</span></div>
                <div class="kv"><span class="kv-k">Діапазон вдень</span><span class="kv-v">${m.temp_day_base[0]}..${m.temp_day_base[1]}°C</span></div>
                <div class="kv"><span class="kv-k">Висота снігу</span><span class="kv-v">~${m.depth_base_cm} см</span></div>
                <div class="kv"><span class="kv-k">Сніг 24г / 72г</span><span class="kv-v">+${m.snow_24h_base_cm} / +${m.snow_72h_base_cm} см</span></div>
                <div class="kv"><span class="kv-k">Дощ 72г / сьогодні</span><span class="kv-v">${c.ice.rain_72h_base_mm} / ${m.day_rain_base_mm} мм</span></div>
                <div class="kv"><span class="kv-k">Видимість внизу</span><span class="kv-v">${(c.fog.base_1350.vis_m/1000).toFixed(1)} км</span></div>
              </div>
            </div>
          </div>
        </section>

        <section id="sec-cams" class="card">
          <div class="sec-head">
            <div class="sec-title">📷 Вебкамери Драгобрата</div>
            <div class="seg-tabs">
              <button class="seg-btn active" data-camf="all" onclick="setCamFilter('all')">Усі</button>
              <button class="seg-btn" data-camf="top" onclick="setCamFilter('top')">Верх</button>
              <button class="seg-btn" data-camf="mid" onclick="setCamFilter('mid')">Траси</button>
              <button class="seg-btn" data-camf="base" onclick="setCamFilter('base')">База</button>
            </div>
          </div>
          <div class="cams-grid" id="camsGrid"></div>
        </section>

        <section id="sec-news" class="card">
          <div class="sec-head">
            <div class="sec-title">💬 Живі новини з гори</div>
            <span class="sec-sub">@drahobrat_insider · @snih_official</span>
          </div>
          <div class="news-stack">${newsHtml}</div>
        </section>

        <footer class="footer">
          Драгобрат Монітор · Open-Meteo (1350 м & 1700 м) · Камери snih.info · Додай на головний екран телефону як додаток 📱
        </footer>
      `;

      renderHourlyStrip();
      renderDaysSection();
      renderCamsSection();
      renderChart(STATE.chartMode);
      initScrollSpy();
    }

    document.addEventListener('keydown', (e) => {
      if (!document.getElementById('lightbox').classList.contains('open')) return;
      if (e.key === 'Escape') closeLightbox();
      if (e.key === 'ArrowRight') stepLightbox(1);
      if (e.key === 'ArrowLeft') stepLightbox(-1);
    });

    renderApp();
    initAmbientCanvas();
  </script>
</body>
</html>
"""


def build_site(docs_dir: Path, report: dict[str, Any]) -> None:
    """Write docs/data/latest.json, docs/data/history.json, PWA assets and docs/index.html."""
    data_dir = docs_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    (data_dir / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    history = update_history(data_dir / "history.json", report)

    # PWA manifest + alpine SVG app icon
    (docs_dir / "icon.svg").write_text(APP_ICON_SVG, encoding="utf-8")
    (docs_dir / "manifest.json").write_text(json.dumps(PWA_MANIFEST, ensure_ascii=False, indent=2), encoding="utf-8")

    report_json = json.dumps(report, ensure_ascii=False).replace("</", "<\\/")
    history_json = json.dumps(history, ensure_ascii=False).replace("</", "<\\/")

    html_out = (
        HTML_TEMPLATE
        .replace("__REPORT_JSON__", report_json)
        .replace("__HISTORY_JSON__", history_json)
    )
    (docs_dir / "index.html").write_text(html_out, encoding="utf-8")
