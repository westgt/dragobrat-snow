"""Alpine Editorial v3.0 mobile-first PWA dashboard with interactive Dragobrat slope map."""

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
      <stop offset="100%" stop-color="#060b14"/>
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
    "description": "Інтерактивна карта схилів, сніг, лід, туман («молоко») та живі камери Драгобрата",
    "start_url": "./",
    "display": "standalone",
    "background_color": "#060b14",
    "theme_color": "#060b14",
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
  <meta name="theme-color" content="#060b14" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="Драгобрат" />
  <title>Драгобрат — Сніг, Лід, Туман і Карта Схилів</title>
  <link rel="manifest" href="manifest.json" />
  <link rel="icon" type="image/svg+xml" href="icon.svg" />
  <link rel="apple-touch-icon" href="icon.svg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
  <style>
    :root {
      --bg: #060b14;
      --surface: #0e1626;
      --surface-2: #142036;
      --surface-3: #1b2a46;
      --hairline: rgba(255, 255, 255, 0.08);
      --hairline-hi: rgba(125, 211, 252, 0.28);
      --text: #f3f7fc;
      --text-2: #c6d4e6;
      --muted: #8296b0;
      --accent: #38bdf8;
      --good: #34d399;
      --ok: #60a5fa;
      --warn: #fbbf24;
      --bad: #fb7185;
      --radius: 22px;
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
        radial-gradient(920px 460px at 88% -6%, rgba(56, 189, 248, 0.13), transparent 62%),
        radial-gradient(720px 380px at 8% 4%, rgba(52, 211, 153, 0.07), transparent 60%),
        var(--bg);
      color: var(--text);
      line-height: 1.52;
      width: 100%;
      max-width: 100%;
      min-height: 100vh;
      overflow-x: clip;
      padding-bottom: calc(88px + var(--safe-bottom));
      -webkit-font-smoothing: antialiased;
    }

    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    .mono { font-family: var(--font-mono); }

    /* Sticky Topbar */
    .topbar {
      position: sticky; top: 0; z-index: 60;
      background: rgba(6, 11, 20, 0.82);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border-bottom: 1px solid var(--hairline);
      padding: 10px 14px;
    }
    .topbar-in {
      max-width: 1080px; margin: 0 auto;
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
    }
    .brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .brand-ico {
      width: 34px; height: 34px; border-radius: 11px; flex-shrink: 0;
      background: linear-gradient(145deg, #0ea5e9, #1e3a8a);
      display: grid; place-items: center; font-size: 1.1rem;
      box-shadow: 0 4px 16px rgba(14, 165, 233, 0.25);
    }
    .brand-name { font-size: 0.98rem; font-weight: 800; letter-spacing: -0.02em; }
    .brand-meta {
      font-size: 0.72rem; color: var(--muted);
      display: flex; align-items: center; gap: 6px; white-space: nowrap;
    }
    .pulse-dot {
      width: 7px; height: 7px; border-radius: 50%; background: var(--good);
      box-shadow: 0 0 0 0 rgba(52, 211, 153, 0.7);
      animation: pulse 2.2s infinite; flex-shrink: 0;
    }
    @keyframes pulse {
      0% { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0.65); }
      70% { box-shadow: 0 0 0 7px rgba(52, 211, 153, 0); }
      100% { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0); }
    }

    .top-btns { display: flex; align-items: center; gap: 7px; flex-shrink: 0; }
    .pill-btn {
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(255, 255, 255, 0.055);
      border: 1px solid var(--hairline);
      color: var(--text);
      padding: 7px 12px; border-radius: 999px;
      font-family: var(--font-ui); font-size: 0.78rem; font-weight: 700;
      cursor: pointer; transition: 0.16s ease;
    }
    .pill-btn:hover { background: rgba(56, 189, 248, 0.14); border-color: var(--hairline-hi); }
    .pill-btn:active { transform: scale(0.96); }

    /* Layout Container */
    .wrap {
      width: 100%; max-width: 1080px; margin: 0 auto;
      padding: 16px 14px 20px;
      display: flex; flex-direction: column; gap: 18px;
      min-width: 0;
    }
    .wrap > * { min-width: 0; max-width: 100%; }

    /* Refined Surface Card */
    .card {
      background: var(--surface);
      border: 1px solid var(--hairline);
      border-top-color: rgba(255, 255, 255, 0.11);
      border-radius: var(--radius);
      padding: 18px;
      box-shadow: 0 12px 32px rgba(2, 6, 18, 0.36);
      min-width: 0; max-width: 100%;
    }
    .sec-head {
      display: flex; align-items: center; justify-content: space-between;
      gap: 10px; flex-wrap: wrap; margin-bottom: 14px;
    }
    .sec-title {
      font-size: 1.05rem; font-weight: 800; letter-spacing: -0.02em;
      display: flex; align-items: center; gap: 8px;
    }
    .sec-sub { font-size: 0.8rem; color: var(--muted); }

    /* Color System */
    .c-good { color: var(--good); }
    .c-ok   { color: var(--ok); }
    .c-warn { color: var(--warn); }
    .c-bad  { color: var(--bad); }
    .bg-good { background: linear-gradient(90deg, #10b981, #34d399); }
    .bg-ok   { background: linear-gradient(90deg, #3b82f6, #60a5fa); }
    .bg-warn { background: linear-gradient(90deg, #f59e0b, #fbbf24); }
    .bg-bad  { background: linear-gradient(90deg, #e11d48, #fb7185); }

    .badge {
      display: inline-flex; align-items: center; gap: 5px;
      font-size: 0.74rem; font-weight: 700;
      padding: 4px 10px; border-radius: 999px; white-space: nowrap;
    }
    .b-good { background: rgba(52, 211, 153, 0.14); color: #6ee7b7; border: 1px solid rgba(52, 211, 153, 0.3); }
    .b-ok   { background: rgba(96, 165, 250, 0.14); color: #93c5fd; border: 1px solid rgba(96, 165, 250, 0.3); }
    .b-warn { background: rgba(251, 191, 36, 0.14); color: #fde68a; border: 1px solid rgba(251, 191, 36, 0.3); }
    .b-bad  { background: rgba(251, 113, 133, 0.14); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.3); }
    .b-mute { background: rgba(255, 255, 255, 0.06); color: var(--text-2); border: 1px solid var(--hairline); }

    /* Segmented Controls */
    .seg {
      display: inline-flex; gap: 3px;
      background: rgba(255, 255, 255, 0.045);
      border: 1px solid var(--hairline);
      border-radius: 999px; padding: 3px;
    }
    .seg-btn {
      border: none; background: transparent; color: var(--muted);
      font-family: var(--font-ui); font-size: 0.77rem; font-weight: 700;
      padding: 6px 12px; border-radius: 999px; cursor: pointer; transition: 0.16s ease;
    }
    .seg-btn.active { background: var(--text); color: #060b14; }

    /* Role Switcher */
    .role-strip {
      display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px;
      background: var(--surface);
      border: 1px solid var(--hairline);
      border-radius: 16px; padding: 4px;
    }
    .role-btn {
      border: none; background: transparent; color: var(--muted);
      font-family: var(--font-ui); font-size: 0.82rem; font-weight: 700;
      padding: 9px 6px; border-radius: 12px; cursor: pointer; transition: 0.18s ease;
      display: flex; align-items: center; justify-content: center; gap: 6px;
    }
    .role-btn.active {
      background: var(--surface-3); color: #ffffff;
      box-shadow: inset 0 0 0 1px rgba(125, 211, 252, 0.32);
    }

    /* 1. HERO VERDICT CARD (Human-First!) */
    .hero {
      background:
        radial-gradient(620px 280px at 95% 0%, rgba(56, 189, 248, 0.14), transparent 65%),
        linear-gradient(160deg, #121e33 0%, #0b1322 100%);
      border: 1px solid var(--hairline);
      border-top-color: rgba(255, 255, 255, 0.14);
      border-radius: 26px;
      padding: 20px;
      display: flex; flex-direction: column; gap: 15px;
    }
    .hero-top-meta {
      display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
    }
    .hero-verdict {
      font-size: 1.56rem; font-weight: 800; letter-spacing: -0.03em; line-height: 1.18;
    }
    .hero-explain {
      font-size: 0.94rem; color: var(--text-2); line-height: 1.55; max-width: 68ch;
    }
    .hero-rider-callout {
      background: rgba(56, 189, 248, 0.08);
      border-left: 3px solid var(--accent);
      border-radius: 0 12px 12px 0;
      padding: 10px 13px;
      font-size: 0.86rem; color: #dbeafe;
    }

    /* 3 Human Rider Pills */
    .rider-pills {
      display: grid; grid-template-columns: repeat(3, 1fr); gap: 9px;
    }
    .rp-card {
      background: rgba(255, 255, 255, 0.04);
      border: 1px solid var(--hairline);
      border-radius: 16px;
      padding: 12px 10px;
      display: flex; flex-direction: column; gap: 4px;
      cursor: pointer; transition: 0.16s ease;
    }
    .rp-card.active {
      border-color: var(--hairline-hi);
      background: rgba(56, 189, 248, 0.1);
    }
    .rp-who { font-size: 0.74rem; color: var(--muted); font-weight: 600; }
    .rp-word { font-size: 1.06rem; font-weight: 800; letter-spacing: -0.015em; }
    .rp-num { font-family: var(--font-mono); font-size: 0.75rem; color: var(--muted); }

    /* Trip Status Strip (respects min threshold!) */
    .trip-bar {
      display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
      padding: 11px 14px; border-radius: 14px; font-size: 0.85rem; font-weight: 600;
    }
    .trip-good { background: rgba(52, 211, 153, 0.12); border: 1px solid rgba(52, 211, 153, 0.32); color: #a7f3d0; }
    .trip-meh  { background: rgba(251, 191, 36, 0.1); border: 1px solid rgba(251, 191, 36, 0.28); color: #fde68a; }
    .trip-none { background: rgba(255, 255, 255, 0.045); border: 1px solid var(--hairline); color: var(--text-2); }

    /* 2. INTERACTIVE DRAGOBRAT SLOPE MAP */
    .map-shell {
      display: grid;
      grid-template-columns: 1.15fr 0.85fr;
      gap: 16px;
      align-items: stretch;
    }
    .map-canvas-wrap {
      background: #081120;
      border: 1px solid var(--hairline);
      border-radius: 18px;
      padding: 10px;
      display: flex; flex-direction: column; gap: 10px;
      min-width: 0;
    }
    .drago-map-svg {
      width: 100%; height: auto; display: block;
      border-radius: 13px; overflow: hidden;
      user-select: none;
    }
    .slope-zone { cursor: pointer; transition: opacity 0.18s ease, filter 0.18s ease; }
    .slope-zone:hover { filter: brightness(1.18); }
    .slope-pin { cursor: pointer; transition: transform 0.16s ease; }
    .fog-veil { animation: driftSlow 11s ease-in-out infinite alternate; pointer-events: none; }
    @keyframes driftSlow {
      from { transform: translateX(-10px); }
      to { transform: translateX(10px); }
    }

    .map-legend {
      display: flex; align-items: center; justify-content: space-between;
      gap: 8px; flex-wrap: wrap; font-size: 0.73rem; color: var(--muted);
      padding: 0 4px;
    }
    .leg-dots { display: flex; gap: 10px; flex-wrap: wrap; }
    .leg-dots span { display: inline-flex; align-items: center; gap: 4px; }
    .ld { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }

    /* Thumb-friendly slope tabs under map */
    .slope-chips {
      display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px;
      -webkit-overflow-scrolling: touch; scrollbar-width: none;
    }
    .slope-chips::-webkit-scrollbar { display: none; }
    .s-chip {
      flex-shrink: 0;
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(255, 255, 255, 0.045);
      border: 1px solid var(--hairline);
      color: var(--text-2);
      padding: 7px 11px; border-radius: 999px;
      font-family: var(--font-ui); font-size: 0.78rem; font-weight: 700;
      cursor: pointer; transition: 0.16s ease;
    }
    .s-chip.active {
      background: var(--surface-3); color: #fff;
      border-color: var(--accent);
      box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.25);
    }

    /* Slope Inspector Panel */
    .inspector {
      background: var(--surface-2);
      border: 1px solid var(--hairline);
      border-radius: 18px;
      padding: 16px;
      display: flex; flex-direction: column; gap: 12px;
      min-width: 0;
    }
    .insp-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
    .insp-name { font-size: 1.08rem; font-weight: 800; letter-spacing: -0.02em; line-height: 1.2; }
    .insp-meta { font-size: 0.76rem; color: var(--muted); margin-top: 3px; }
    .insp-plain {
      font-size: 0.89rem; color: var(--text); line-height: 1.5;
      background: rgba(255, 255, 255, 0.035);
      border-radius: 12px; padding: 11px 12px;
    }
    .insp-grid {
      display: grid; grid-template-columns: 1fr 1fr; gap: 8px;
    }
    .insp-kv {
      background: rgba(6, 11, 20, 0.45);
      border: 1px solid var(--hairline);
      border-radius: 12px; padding: 9px 10px;
      display: flex; flex-direction: column; gap: 2px;
    }
    .insp-k { font-size: 0.7rem; color: var(--muted); font-weight: 600; }
    .insp-v { font-size: 0.83rem; font-weight: 700; color: var(--text); }
    .insp-cam {
      position: relative; border-radius: 13px; overflow: hidden;
      aspect-ratio: 16 / 9; background: #050912; cursor: pointer;
      border: 1px solid var(--hairline);
    }
    .insp-cam img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .insp-cam-cap {
      position: absolute; left: 8px; right: 8px; bottom: 8px;
      display: flex; justify-content: space-between; align-items: center; gap: 6px;
      background: rgba(6, 11, 20, 0.82); backdrop-filter: blur(8px);
      padding: 5px 9px; border-radius: 10px; font-size: 0.72rem; font-weight: 700;
    }

    /* 3. PLAIN-LANGUAGE CONDITION CARDS (2x2) */
    .cond-4 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
    .cond-card {
      background: var(--surface);
      border: 1px solid var(--hairline);
      border-radius: 18px;
      padding: 15px;
      display: flex; flex-direction: column; gap: 8px;
    }
    .cond-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .cond-label { font-size: 0.8rem; font-weight: 700; color: var(--muted); }
    .cond-num { font-family: var(--font-mono); font-size: 0.88rem; font-weight: 700; }
    .cond-plain { font-size: 0.94rem; font-weight: 700; line-height: 1.38; color: var(--text); }
    .cond-foot { font-size: 0.78rem; color: var(--muted); line-height: 1.42; }
    .bar { height: 6px; border-radius: 99px; background: rgba(255, 255, 255, 0.08); overflow: hidden; }
    .bar-fill { height: 100%; border-radius: 99px; }

    /* 4. HOURLY STRIP */
    .hourly-strip {
      display: flex; gap: 9px; overflow-x: auto; padding-bottom: 6px;
      scroll-snap-type: x mandatory; -webkit-overflow-scrolling: touch;
      scrollbar-width: thin; scrollbar-color: rgba(148,163,184,0.25) transparent;
    }
    .h-col {
      scroll-snap-align: start; min-width: 80px; flex-shrink: 0;
      background: rgba(255, 255, 255, 0.03);
      border: 1px solid var(--hairline);
      border-radius: 15px; padding: 10px 8px;
      display: flex; flex-direction: column; align-items: center; gap: 5px;
    }
    .h-col.now { border-color: var(--accent); background: rgba(56, 189, 248, 0.11); }
    .h-time { font-family: var(--font-mono); font-size: 0.73rem; color: var(--muted); font-weight: 700; }
    .h-ico { font-size: 1.3rem; line-height: 1.1; }
    .h-t { font-family: var(--font-mono); font-size: 0.88rem; font-weight: 700; }
    .h-sub { font-size: 0.7rem; color: var(--muted); text-align: center; }
    .h-vbar { width: 100%; height: 4px; border-radius: 99px; background: rgba(255,255,255,0.08); overflow: hidden; }

    /* 5. 5-DAY PLANNER */
    .days-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 9px; }
    .day-tile {
      background: rgba(255, 255, 255, 0.03);
      border: 1px solid var(--hairline);
      border-radius: 16px; padding: 12px 10px;
      display: flex; flex-direction: column; gap: 6px;
      cursor: pointer; transition: 0.16s ease;
    }
    .day-tile:hover { border-color: rgba(255, 255, 255, 0.22); }
    .day-tile.selected {
      border-color: var(--accent); background: rgba(56, 189, 248, 0.11);
    }
    .day-tile.topday {
      border-color: rgba(52, 211, 153, 0.55);
      box-shadow: 0 0 0 1px rgba(52, 211, 153, 0.2);
    }
    .day-top { display: flex; justify-content: space-between; align-items: center; font-weight: 800; font-size: 0.86rem; }
    .day-word { font-size: 0.82rem; font-weight: 700; }
    .day-detail {
      margin-top: 12px;
      background: var(--surface-2); border: 1px solid var(--hairline);
      border-radius: 16px; padding: 14px;
      display: flex; flex-direction: column; gap: 9px;
    }
    .reason-ul { padding-left: 18px; display: flex; flex-direction: column; gap: 4px; font-size: 0.84rem; color: var(--text-2); }

    /* 6. CHARTS */
    .chart-wrap { position: relative; height: 270px; width: 100%; }

    /* 7. LIVE WEBCAMS */
    .cams-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(265px, 1fr)); gap: 12px;
    }
    .cam-card {
      background: var(--surface-2); border: 1px solid var(--hairline);
      border-radius: 16px; overflow: hidden; display: flex; flex-direction: column;
    }
    .cam-img { position: relative; aspect-ratio: 16 / 9; background: #050912; cursor: pointer; overflow: hidden; }
    .cam-img img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform 0.3s ease; }
    .cam-img:hover img { transform: scale(1.02); }
    .cam-tl {
      position: absolute; top: 8px; left: 8px;
      display: inline-flex; align-items: center; gap: 5px;
      padding: 3px 8px; border-radius: 999px;
      background: rgba(6, 11, 20, 0.82); backdrop-filter: blur(6px);
      font-family: var(--font-mono); font-size: 0.7rem; font-weight: 700; color: #e2e8f0;
    }
    .cam-tr {
      position: absolute; top: 8px; right: 8px;
      padding: 3px 9px; border-radius: 999px;
      background: rgba(6, 11, 20, 0.82); backdrop-filter: blur(6px);
      font-size: 0.72rem; font-weight: 700;
    }
    .cam-tr.milk { background: rgba(251, 191, 36, 0.92); color: #060b14; }
    .cam-foot {
      padding: 10px 12px;
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
    }
    .cam-title { font-size: 0.86rem; font-weight: 700; }

    /* Collapsible details (Progressive Disclosure!) */
    details.clean-det {
      background: rgba(255, 255, 255, 0.025);
      border: 1px solid var(--hairline);
      border-radius: 14px;
      padding: 11px 14px;
    }
    details.clean-det summary {
      cursor: pointer; font-size: 0.83rem; font-weight: 700; color: var(--text-2);
      list-style: none; display: flex; justify-content: space-between; align-items: center;
    }
    details.clean-det summary::-webkit-details-marker { display: none; }
    .det-body { margin-top: 12px; }

    .kv-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 10px; }
    .kv { background: rgba(6,11,20,0.45); border: 1px solid var(--hairline); border-radius: 11px; padding: 9px 10px; }
    .kv-k { font-size: 0.71rem; color: var(--muted); display: block; }
    .kv-v { font-family: var(--font-mono); font-size: 0.86rem; font-weight: 700; }

    /* News */
    .news-list { display: flex; flex-direction: column; gap: 9px; }
    .news-card {
      background: rgba(255, 255, 255, 0.03); border: 1px solid var(--hairline);
      border-radius: 14px; padding: 12px 14px;
      display: flex; flex-direction: column; gap: 6px;
    }
    .news-meta { display: flex; justify-content: space-between; gap: 8px; font-size: 0.75rem; color: var(--muted); flex-wrap: wrap; }
    .ntag { font-size: 0.69rem; font-weight: 700; padding: 2px 8px; border-radius: 999px; background: rgba(56,189,248,0.14); color: #7dd3fc; margin-right: 4px; }
    .news-txt { font-size: 0.86rem; color: var(--text-2); white-space: pre-line; }

    /* Lightbox */
    .lightbox {
      display: none; position: fixed; inset: 0; z-index: 200;
      background: rgba(3, 7, 16, 0.94); backdrop-filter: blur(10px);
      align-items: center; justify-content: center; padding: 14px;
    }
    .lightbox.open { display: flex; }
    .lb-box { max-width: 960px; width: 100%; display: flex; flex-direction: column; gap: 10px; }
    .lb-img { border-radius: 16px; overflow: hidden; background: #000; }
    .lb-img img { width: 100%; max-height: 74vh; object-fit: contain; display: block; }
    .lb-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }

    /* Mobile Bottom Dock */
    .dock {
      position: fixed; left: 10px; right: 10px; bottom: calc(10px + var(--safe-bottom));
      z-index: 80; max-width: 520px; margin: 0 auto;
      background: rgba(11, 18, 32, 0.9);
      backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
      border: 1px solid rgba(255, 255, 255, 0.14);
      border-radius: 20px; padding: 6px;
      display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
    }
    .dock-a {
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
      padding: 6px 2px; border-radius: 14px;
      color: var(--muted); font-size: 0.67rem; font-weight: 700; text-decoration: none !important;
    }
    .dock-a span.di { font-size: 1.06rem; line-height: 1.1; }
    .dock-a.active { background: rgba(56, 189, 248, 0.16); color: #e0f2fe; }

    /* Toast */
    .toast {
      position: fixed; top: 64px; left: 50%; transform: translateX(-50%) translateY(-14px);
      z-index: 300; opacity: 0; pointer-events: none;
      background: #101b30; border: 1px solid var(--hairline-hi);
      color: var(--text); padding: 9px 16px; border-radius: 999px;
      font-size: 0.82rem; font-weight: 700; transition: 0.2s ease;
    }
    .toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }

    .footer { text-align: center; font-size: 0.74rem; color: var(--muted); padding: 4px 8px 12px; }

    @media (min-width: 900px) {
      body { padding-bottom: 32px; }
      .dock { display: none; }
      .slope-chips { flex-wrap: wrap; overflow-x: visible; }
    }
    @media (max-width: 860px) {
      .map-shell { grid-template-columns: 1fr; }
      .cond-4 { grid-template-columns: 1fr; }
      .days-grid {
        display: flex; overflow-x: auto; scroll-snap-type: x mandatory;
        padding-bottom: 6px; -webkit-overflow-scrolling: touch;
      }
      .day-tile { min-width: 148px; scroll-snap-align: start; flex-shrink: 0; }
    }
    @media (max-width: 520px) {
      .wrap { padding: 12px 10px 18px; gap: 14px; }
      .card, .hero { padding: 15px 13px; border-radius: 20px; }
      .hero-verdict { font-size: 1.3rem; }
      .hero-explain { font-size: 0.88rem; }
      .rp-card { padding: 10px 8px; }
      .rp-word { font-size: 0.92rem; }
      .role-btn { font-size: 0.76rem; padding: 8px 4px; }
      .pill-btn span.lbl { display: none; }
      .cams-grid { grid-template-columns: 1fr; }
      .chart-wrap { height: 235px; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-in">
      <div class="brand">
        <div class="brand-ico">🏔️</div>
        <div>
          <div class="brand-name">Драгобрат</div>
          <div class="brand-meta"><span class="pulse-dot"></span><span id="topUpdated">Завантаження…</span></div>
        </div>
      </div>
      <div class="top-btns">
        <button class="pill-btn" onclick="refreshLiveCams(true)" title="Оновити камери">↻ <span class="lbl">Камери</span></button>
        <button class="pill-btn" onclick="shareStatus()" title="Скинути другу">📤 <span class="lbl">Другу</span></button>
      </div>
    </div>
  </header>

  <main class="wrap" id="app"></main>

  <nav class="dock" aria-label="Навігація">
    <a class="dock-a active" href="#sec-home" data-sec="sec-home"><span class="di">🏔️</span><span>Стан</span></a>
    <a class="dock-a" href="#sec-map" data-sec="sec-map"><span class="di">🗺️</span><span>Карта</span></a>
    <a class="dock-a" href="#sec-days" data-sec="sec-days"><span class="di">📅</span><span>5 днів</span></a>
    <a class="dock-a" href="#sec-cams" data-sec="sec-cams"><span class="di">📷</span><span>Камери</span></a>
    <a class="dock-a" href="#sec-news" data-sec="sec-news"><span class="di">💬</span><span>Новини</span></a>
  </nav>

  <div class="lightbox" id="lightbox" onclick="closeLightbox()">
    <div class="lb-box" onclick="event.stopPropagation()">
      <div class="lb-img"><img id="lbImg" src="" alt="Жива камера Драгобрата" /></div>
      <div class="lb-bar">
        <div>
          <div id="lbTitle" style="font-weight:800;font-size:0.95rem;"></div>
          <div id="lbSub" style="font-size:0.76rem;color:var(--muted);"></div>
        </div>
        <div style="display:flex;gap:7px;">
          <button class="pill-btn" onclick="stepLightbox(-1)">←</button>
          <button class="pill-btn" onclick="reloadLightboxLive()">↻ Наживо</button>
          <button class="pill-btn" onclick="stepLightbox(1)">→</button>
          <button class="pill-btn" onclick="closeLightbox()">✕</button>
        </div>
      </div>
    </div>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    window.__REPORT__ = __REPORT_JSON__;
    window.__HISTORY__ = __HISTORY_JSON__;

    const STATE = {
      role: localStorage.getItem('drago_role') || 'both',
      selectedSlope: 'stih',
      hourlyDay: 'today',
      selectedDayIdx: 0,
      chartMode: 'weather',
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
      if (!invert) return val >= 6.8 ? 'good' : val >= 5.2 ? 'ok' : val >= 3.4 ? 'warn' : 'bad';
      return val >= 65 ? 'bad' : val >= 35 ? 'warn' : 'good';
    }

    function statusHex(status) {
      if (status === 'good') return { fill: 'rgba(52, 211, 153, 0.28)', stroke: '#34d399', dot: '#34d399' };
      if (status === 'ok')   return { fill: 'rgba(96, 165, 250, 0.26)', stroke: '#60a5fa', dot: '#60a5fa' };
      if (status === 'warn') return { fill: 'rgba(251, 191, 36, 0.25)', stroke: '#fbbf24', dot: '#fbbf24' };
      return { fill: 'rgba(251, 113, 133, 0.25)', stroke: '#fb7185', dot: '#fb7185' };
    }

    function setRole(role) {
      STATE.role = role;
      localStorage.setItem('drago_role', role);
      renderApp();
    }

    function selectSlope(id) {
      STATE.selectedSlope = id;
      renderMapSection();
    }

    function setHourlyDay(which) {
      STATE.hourlyDay = which;
      renderHourlyStrip();
    }

    function selectDay(idx) {
      STATE.selectedDayIdx = idx;
      renderDaysSection();
    }

    function openLightboxBySlug(slug) {
      const cams = window.__REPORT__.webcams || [];
      const idx = cams.findIndex(c => c.slug === slug);
      STATE.lightboxIdx = idx >= 0 ? idx : 0;
      updateLightbox(true);
      document.getElementById('lightbox').classList.add('open');
    }

    function updateLightbox(forceLive = true) {
      const cams = window.__REPORT__.webcams || [];
      const cam = cams[STATE.lightboxIdx];
      if (!cam) return;
      document.getElementById('lbImg').src = forceLive ? `${cam.url}?t=${Date.now()}` : (cam.local_path || cam.url);
      document.getElementById('lbTitle').textContent = `${cam.name} (~${cam.elevation_m} м)`;
      document.getElementById('lbSub').textContent = `Кадр: ${cam.captured_at} (${cam.age_label}) · ${cam.visual_label}`;
    }

    function stepLightbox(dir) {
      const cams = window.__REPORT__.webcams || [];
      if (!cams.length) return;
      STATE.lightboxIdx = (STATE.lightboxIdx + dir + cams.length) % cams.length;
      updateLightbox(true);
    }

    function reloadLightboxLive() {
      updateLightbox(true);
      showToast('Кадр оновлено наживо 📷');
    }

    function closeLightbox() {
      document.getElementById('lightbox').classList.remove('open');
    }

    function refreshLiveCams(toast = false) {
      const ts = Date.now();
      document.querySelectorAll('img[data-live-url]').forEach(img => {
        img.src = img.dataset.liveUrl + '?t=' + ts;
      });
      if (toast) showToast('Живі камери оновлено 📷');
    }

    async function shareStatus() {
      const r = window.__REPORT__;
      const c = r.current;
      const text =
        `🏔️ Драгобрат (${r.updated_at_kyiv})\n` +
        `${c.plain.verdict_title}\n` +
        `🏂 Борд: ${c.plain.sb_word} (${c.scores.snowboard_piste}/10) · 🎿 Лижі: ${c.plain.ski_word} (${c.scores.ski_piste}/10)\n` +
        `🧊 Лід: ${c.ice.label} (${c.ice.score}%) · 🌫️ Туман: ${c.fog.top_1700.label} (${c.fog.cloud_base_text})\n` +
        `📅 ${r.best_day.headline}`;
      const url = window.location.href.split('#')[0];
      if (navigator.share) {
        try { await navigator.share({ title: 'Драгобрат — Стан схилів', text, url }); return; } catch (e) {}
      }
      try {
        await navigator.clipboard.writeText(`${text}\n${url}`);
        showToast('Скопійовано — можна скинути другу! 📋');
      } catch (e) {
        showToast('Скопіюй посилання з адресного рядка');
      }
    }

    /* Interactive 6-Zone Topographic Ski Map of Dragobrat */
    function buildDragobratMapSvg(slopes, fogTopScore, cloudBaseM) {
      const byId = Object.fromEntries(slopes.map(s => [s.id, s]));

      const zones = [
        {
          id: 'zhandarm',
          poly: '28,150 92,62 182,58 214,132 146,192 52,196',
          pinX: 118, pinY: 114,
          lift: 'M 142,192 L 122,74'
        },
        {
          id: 'stih',
          poly: '186,58 312,48 354,138 302,216 198,214 218,132',
          pinX: 274, pinY: 120,
          lift: 'M 254,214 L 274,64'
        },
        {
          id: 'chaika',
          poly: '318,74 446,90 472,186 382,232 308,214 358,138',
          pinX: 396, pinY: 152,
          lift: 'M 382,228 L 398,96'
        },
        {
          id: 'vershyna',
          poly: '452,96 592,126 606,216 498,242 474,186',
          pinX: 528, pinY: 168,
          lift: 'M 512,238 L 530,116'
        },
        {
          id: 'oaza',
          poly: '38,204 202,220 264,232 248,334 52,334',
          pinX: 146, pinY: 276,
          lift: 'M 116,324 L 166,226'
        },
        {
          id: 'zhuravel',
          poly: '274,232 496,248 592,228 596,334 260,334',
          pinX: 422, pinY: 286,
          lift: 'M 388,324 L 444,244'
        },
      ];

      const showFogVeil = fogTopScore >= 50 || (cloudBaseM !== null && cloudBaseM <= 1650);
      const veilHeight = cloudBaseM !== null && cloudBaseM <= 1450 ? 205 : 145;
      const veilOpacity = fogTopScore >= 75 ? 0.44 : 0.28;

      const zonesSvg = zones.map(z => {
        const s = byId[z.id];
        if (!s) return '';
        const col = statusHex(s.status);
        const isSel = STATE.selectedSlope === z.id;
        return `
          <g class="slope-zone" onclick="selectSlope('${z.id}')">
            <polygon points="${z.poly}"
              fill="${col.fill}"
              stroke="${isSel ? '#ffffff' : col.stroke}"
              stroke-width="${isSel ? 2.6 : 1.3}"
              stroke-linejoin="round"
              opacity="${isSel ? 1 : 0.85}" />
            <path d="${z.lift}" stroke="rgba(226,232,240,0.42)" stroke-width="1.4" stroke-dasharray="4 3" fill="none"/>
          </g>
        `;
      }).join('');

      const pinsSvg = zones.map(z => {
        const s = byId[z.id];
        if (!s) return '';
        const col = statusHex(s.status);
        const isSel = STATE.selectedSlope === z.id;
        const w = Math.max(92, s.short_name.length * 7.5 + 34);
        return `
          <g class="slope-pin" onclick="selectSlope('${z.id}')" transform="translate(${z.pinX}, ${z.pinY})">
            ${isSel ? `<rect x="${-w/2 - 3}" y="-18" width="${w + 6}" height="36" rx="18" fill="none" stroke="#38bdf8" stroke-width="1.6" opacity="0.75"/>` : ''}
            <rect x="${-w/2}" y="-15" width="${w}" height="30" rx="15"
              fill="${isSel ? '#0f1f3a' : 'rgba(6,11,20,0.88)'}"
              stroke="${isSel ? '#ffffff' : col.stroke}" stroke-width="${isSel ? 1.8 : 1.2}"/>
            <circle cx="${-w/2 + 13}" cy="0" r="4.5" fill="${col.dot}"/>
            <text x="${-w/2 + 23}" y="4" fill="#f8fafc" font-size="11.5" font-family="Plus Jakarta Sans, sans-serif" font-weight="800">
              ${esc(s.short_name)}
            </text>
          </g>
        `;
      }).join('');

      return `
        <svg class="drago-map-svg" viewBox="0 0 640 360" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Інтерактивна карта схилів Драгобрата">
          <defs>
            <linearGradient id="mapSky" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#0b172b"/>
              <stop offset="55%" stop-color="#0a1324"/>
              <stop offset="100%" stop-color="#08121f"/>
            </linearGradient>
            <linearGradient id="mistGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#f8fafc" stop-opacity="${veilOpacity}"/>
              <stop offset="75%" stop-color="#cbd5e1" stop-opacity="${(veilOpacity * 0.6).toFixed(2)}"/>
              <stop offset="100%" stop-color="#cbd5e1" stop-opacity="0"/>
            </linearGradient>
          </defs>

          <rect width="640" height="360" fill="url(#mapSky)"/>

          <!-- Subtle topographic contour rings -->
          <g fill="none" stroke="rgba(148,163,184,0.11)" stroke-width="1">
            <path d="M 10,165 Q 160,30 330,40 T 630,145"/>
            <path d="M 10,215 Q 200,115 360,125 T 630,205"/>
            <path d="M 10,268 Q 220,198 400,210 T 630,260"/>
            <path d="M 10,322 Q 250,275 450,285 T 630,318"/>
          </g>

          <!-- Ridge crest silhouette -->
          <path d="M 12,162 L 104,54 L 188,52 L 296,42 L 420,76 L 598,120"
                fill="none" stroke="rgba(186,230,253,0.3)" stroke-width="1.6"/>

          <!-- Pine trees representing the lower forest treeline (Oaza & Zhuravel) -->
          <g fill="#123a3c" opacity="0.85">
            <polygon points="62,326 70,304 78,326"/>
            <polygon points="84,328 93,302 102,328"/>
            <polygon points="196,326 204,304 212,326"/>
            <polygon points="222,328 231,303 240,328"/>
            <polygon points="300,326 308,305 316,326"/>
            <polygon points="512,326 520,304 528,326"/>
            <polygon points="540,328 549,302 558,328"/>
            <polygon points="566,326 574,305 582,326"/>
          </g>

          <!-- Interactive clickable slope polygons -->
          ${zonesSvg}

          <!-- Dynamic Fog / Milk blanket across upper slopes -->
          ${showFogVeil ? `
            <g class="fog-veil">
              <rect x="-20" y="0" width="680" height="${veilHeight}" fill="url(#mistGrad)"/>
              <line x1="0" y1="${veilHeight}" x2="640" y2="${veilHeight}" stroke="rgba(241,245,249,0.35)" stroke-dasharray="5 5"/>
            </g>
          ` : ''}

          <!-- Elevation hints -->
          <text x="16" y="24" fill="#94a3b8" font-size="10.5" font-family="JetBrains Mono, monospace" font-weight="700">⛰️ ВЕРХ · 1600–1763 м (хребет, без лісу)</text>
          <text x="16" y="349" fill="#6ee7b7" font-size="10.5" font-family="JetBrains Mono, monospace" font-weight="700">🌲 НИЗ · 1350–1490 м (лісова зона, захист від вітру й туману)</text>

          <!-- Clickable Pins -->
          ${pinsSvg}
        </svg>
      `;
    }

    function renderMapSection() {
      const r = window.__REPORT__;
      const c = r.current;
      const slopes = c.slopes || [];
      const sel = slopes.find(s => s.id === STATE.selectedSlope) || slopes[0];
      const cams = r.webcams || [];
      const cam = sel && sel.cam_slug ? cams.find(x => x.slug === sel.cam_slug) : null;

      const svgBox = document.getElementById('mapSvgHost');
      if (svgBox) svgBox.innerHTML = buildDragobratMapSvg(slopes, c.fog.top_1700.score, c.fog.cloud_base_m);

      const chipsBox = document.getElementById('slopeChips');
      if (chipsBox) {
        chipsBox.innerHTML = slopes.map(s => {
          const col = statusHex(s.status);
          return `
            <button class="s-chip ${s.id === STATE.selectedSlope ? 'active' : ''}" onclick="selectSlope('${s.id}')">
              <span class="ld" style="background:${col.dot}"></span>
              ${esc(s.short_name)}
            </button>
          `;
        }).join('');
      }

      const insp = document.getElementById('slopeInspector');
      if (insp && sel) {
        insp.innerHTML = `
          <div class="insp-head">
            <div>
              <div class="insp-name">${esc(sel.name)}</div>
              <div class="insp-meta">${esc(sel.elevation)} · ${esc(sel.lifts)}</div>
            </div>
            <span class="badge b-${esc(sel.status)}">${esc(sel.status_label)} · ${sel.score}/10</span>
          </div>

          <div class="insp-plain">${esc(sel.plain_summary)}</div>

          <div class="insp-grid">
            <div class="insp-kv">
              <span class="insp-k">🏂 Сноуборд тут</span>
              <span class="insp-v c-${scoreCls(sel.sb_score)}">${esc(sel.sb_word)} <span class="mono" style="color:var(--muted);font-size:0.74rem;">(${sel.sb_score})</span></span>
            </div>
            <div class="insp-kv">
              <span class="insp-k">🎿 Лижі тут</span>
              <span class="insp-v c-${scoreCls(sel.ski_score)}">${esc(sel.ski_word)} <span class="mono" style="color:var(--muted);font-size:0.74rem;">(${sel.ski_score})</span></span>
            </div>
            <div class="insp-kv">
              <span class="insp-k">🧊 Покриття / лід</span>
              <span class="insp-v">${esc(sel.ice_word)} <span class="mono" style="color:var(--muted);font-size:0.74rem;">(${sel.ice_score}%)</span></span>
            </div>
            <div class="insp-kv">
              <span class="insp-k">🌫️ Видимість тут</span>
              <span class="insp-v">${esc(sel.fog_word)}</span>
            </div>
            <div class="insp-kv">
              <span class="insp-k">💨 Вітер</span>
              <span class="insp-v">${esc(sel.wind_word)}</span>
            </div>
            <div class="insp-kv">
              <span class="insp-k">🌡️ Температура</span>
              <span class="insp-v mono">${sel.temp_c > 0 ? '+' : ''}${sel.temp_c}°C</span>
            </div>
          </div>

          ${cam ? `
            <div class="insp-cam" onclick="openLightboxBySlug('${esc(cam.slug)}')">
              <img src="${esc(cam.local_path || cam.url)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" />
              <div class="insp-cam-cap">
                <span>🟢 ${esc(cam.name)}</span>
                <span class="mono" style="color:#6ee7b7;">${esc(cam.captured_time)} (${esc(cam.age_label)})</span>
              </div>
            </div>
          ` : ''}
        `;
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
        const vCls = scoreCls(h.fog_top_score, true);
        const vPct = Math.max(8, Math.min(100, Math.round((h.vis_top_km / 10) * 100)));
        return `
          <div class="h-col ${isNow ? 'now' : ''}">
            <div class="h-time">${isNow ? 'ЗАРАЗ' : esc(h.hour)}</div>
            <div class="h-ico">${h.icon}</div>
            <div class="h-t">${h.temp_top > 0 ? '+' : ''}${h.temp_top}°</div>
            <div class="h-sub">низ ${h.temp_base > 0 ? '+' : ''}${h.temp_base}°</div>
            <div class="h-sub">${h.snow_cm > 0 ? `❄️ +${h.snow_cm}см` : h.rain_mm > 0 ? `🌧️ ${h.rain_mm}мм` : `💨 ${h.gust_top_kmh}`}</div>
            <div class="h-vbar"><div class="bar-fill bg-${vCls}" style="width:${vPct}%"></div></div>
            <div class="h-sub">${h.fog_top_score >= 70 ? '🌫️ молоко' : `${h.vis_top_km} км`}</div>
          </div>
        `;
      }).join('');
    }

    function renderDaysSection() {
      const r = window.__REPORT__;
      const days = r.forecast_days || [];
      const sel = days[STATE.selectedDayIdx] || days[0];
      const hasGood = r.best_day && r.best_day.has_good_day;

      const grid = document.getElementById('daysGrid');
      if (grid) {
        grid.innerHTML = days.map((d, i) => {
          const isTop = hasGood && d.date === r.best_day.date;
          const isSel = i === STATE.selectedDayIdx;
          const sc = STATE.role === 'snowboard' ? d.scores.snowboard_piste : STATE.role === 'ski' ? d.scores.ski_piste : d.scores.overall;
          const word = STATE.role === 'snowboard' ? d.plain.sb_word : STATE.role === 'ski' ? d.plain.ski_word : (sc >= 6.8 ? 'Хороший' : sc >= 5.2 ? 'Норм' : sc >= 3.4 ? 'Слабко' : 'Погано');
          const cls = scoreCls(sc);
          return `
            <div class="day-tile ${isSel ? 'selected' : ''} ${isTop ? 'topday' : ''}" onclick="selectDay(${i})">
              <div class="day-top">
                <span>${esc(d.weekday_ua)} ${esc(d.display_date)}</span>
                <span class="mono c-${cls}">${sc}</span>
              </div>
              ${isTop ? '<span class="badge b-good" style="width:fit-content;font-size:0.66rem;padding:2px 7px;">★ Топ день</span>' : `<span class="sec-sub">${d.is_today ? 'Сьогодні' : 'Прогноз'}</span>`}
              <div class="day-word c-${cls}">${esc(word)}</div>
              <div class="sec-sub" style="font-size:0.74rem;">${d.snow_type.emoji} ${esc(d.snow_type.label)}</div>
              <div class="sec-sub mono" style="font-size:0.71rem;margin-top:auto;">
                🧊${d.ice.score}% · 🌫️${d.fog.top_1700.score}%${d.metrics.day_snow_top_cm > 0 ? ` · +${d.metrics.day_snow_top_cm}см` : ''}
              </div>
            </div>
          `;
        }).join('');
      }

      const det = document.getElementById('dayDetail');
      if (det && sel) {
        det.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong>${esc(sel.weekday_ua)} ${esc(sel.display_date)} — ${esc(sel.plain.verdict_title)}</strong>
            <span class="badge b-${scoreCls(sel.scores.overall)}">🏂 ${esc(sel.plain.sb_word)} (${sel.scores.snowboard_piste}) · 🎿 ${esc(sel.plain.ski_word)} (${sel.scores.ski_piste})</span>
          </div>
          <div style="font-size:0.88rem;color:var(--text-2);">${esc(sel.plain.verdict_summary)}</div>
          <ul class="reason-ul">
            ${(sel.ice.reasons || []).map(x => `<li>${esc(x)}</li>`).join('')}
            <li><strong>Туман:</strong> ${esc(sel.plain.fog_plain)}</li>
            <li><strong>Температура:</strong> 1700м <span class="mono">${sel.metrics.temp_day_top[0]}..${sel.metrics.temp_day_top[1]}°C</span> · 1350м <span class="mono">${sel.metrics.temp_day_base[0]}..${sel.metrics.temp_day_base[1]}°C</span> · вітер <span class="mono">${sel.metrics.day_max_gust_top_kmh} км/г</span></li>
          </ul>
        `;
      }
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
        ctx.strokeStyle = 'rgba(248, 250, 252, 0.5)';
        ctx.lineWidth = 1.3;
        ctx.moveTo(pt.x, chartArea.top);
        ctx.lineTo(pt.x, chartArea.bottom);
        ctx.stroke();
        ctx.fillStyle = '#38bdf8';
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

      if (mode === 'weather') {
        currentChart = new Chart(ctx, {
          type: 'bar',
          plugins: [nowMarkerPlugin],
          data: {
            labels: tl.map(x => x.label),
            datasets: [
              { type: 'line', label: 'T° 1700м (верх)', data: tl.map(x => x.temp_top), borderColor: '#38bdf8', tension: 0.35, pointRadius: 0, borderWidth: 2.2, yAxisID: 'yT' },
              { type: 'line', label: 'T° 1350м (база)', data: tl.map(x => x.temp_base), borderColor: '#fbbf24', tension: 0.35, pointRadius: 0, borderWidth: 2, yAxisID: 'yT' },
              { type: 'line', label: '0°C (межа льоду)', data: tl.map(() => 0), borderColor: 'rgba(251,113,133,0.72)', borderDash: [5, 5], pointRadius: 0, borderWidth: 1.4, yAxisID: 'yT' },
              { type: 'bar', label: 'Сніг 3г (см)', data: tl.map(x => x.snow_top_3h), backgroundColor: 'rgba(125,211,252,0.52)', borderRadius: 4, yAxisID: 'yP' },
              { type: 'bar', label: 'Дощ 3г (мм)', data: tl.map(x => x.rain_base_3h), backgroundColor: 'rgba(251,113,133,0.78)', borderRadius: 4, yAxisID: 'yP' },
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
              nowMarker: { index: r.now_timeline_idx },
              legend: { labels: { color: '#c6d4e6', boxWidth: 10, font: { size: 11 } } }
            },
            scales: {
              x: { ticks: { color: '#8296b0', maxTicksLimit: 8, font: { size: 10 } }, grid: { color: 'rgba(255,255,255,0.04)' } },
              yT: { position: 'left', ticks: { color: '#8296b0', callback: v => v + '°' }, grid: { color: 'rgba(255,255,255,0.06)' } },
              yP: { position: 'right', min: 0, ticks: { color: '#8296b0' }, grid: { drawOnChartArea: false } }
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
              { label: 'Видимість 1700м (км)', data: tl.map(x => x.vis_top_km), borderColor: '#f1f5f9', backgroundColor: 'rgba(241,245,249,0.1)', fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2.2, yAxisID: 'yV' },
              { label: 'Видимість 1350м (км)', data: tl.map(x => x.vis_base_km), borderColor: '#38bdf8', tension: 0.35, pointRadius: 0, borderWidth: 1.8, yAxisID: 'yV' },
              { label: 'Зона «молока» (<1 км)', data: tl.map(() => 1.0), borderColor: 'rgba(251,191,36,0.9)', backgroundColor: 'rgba(251,191,36,0.12)', fill: 'origin', borderDash: [4, 4], pointRadius: 0, borderWidth: 1.4, yAxisID: 'yV' },
              { label: 'Пориви вітру 1700м (км/г)', data: tl.map(x => x.gust_top_kmh), borderColor: '#fb7185', tension: 0.35, pointRadius: 0, borderWidth: 1.6, yAxisID: 'yW' },
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
              nowMarker: { index: r.now_timeline_idx },
              legend: { labels: { color: '#c6d4e6', boxWidth: 10, font: { size: 11 } } }
            },
            scales: {
              x: { ticks: { color: '#8296b0', maxTicksLimit: 8, font: { size: 10 } }, grid: { color: 'rgba(255,255,255,0.04)' } },
              yV: { position: 'left', min: 0, max: 15, ticks: { color: '#8296b0', callback: v => v + ' км' }, grid: { color: 'rgba(255,255,255,0.06)' } },
              yW: { position: 'right', min: 0, ticks: { color: '#8296b0', callback: v => v + ' км/г' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      } else {
        currentChart = new Chart(ctx, {
          type: 'line',
          data: {
            labels: hist.map(x => x.display_date),
            datasets: [
              { label: '🏂 Борд (/10)', data: hist.map(x => x.snowboard), borderColor: '#38bdf8', tension: 0.25, borderWidth: 2.2, yAxisID: 'yS' },
              { label: '🎿 Лижі (/10)', data: hist.map(x => x.ski), borderColor: '#34d399', tension: 0.25, borderWidth: 2.2, yAxisID: 'yS' },
              { label: '🌲 Фрірайд (/10)', data: hist.map(x => x.freeride), borderColor: '#a78bfa', tension: 0.25, borderWidth: 2, yAxisID: 'yS' },
              { label: '🧊 Лід (%)', data: hist.map(x => x.ice_score), borderColor: '#fb7185', borderDash: [4, 4], tension: 0.25, borderWidth: 1.8, yAxisID: 'yI' },
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#c6d4e6', boxWidth: 10, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: '#8296b0' }, grid: { color: 'rgba(255,255,255,0.04)' } },
              yS: { position: 'left', min: 0, max: 10, ticks: { color: '#8296b0' }, grid: { color: 'rgba(255,255,255,0.06)' } },
              yI: { position: 'right', min: 0, max: 100, ticks: { color: '#8296b0', callback: v => v + '%' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      }
    }

    function initScrollSpy() {
      const links = document.querySelectorAll('.dock-a');
      const obs = new IntersectionObserver(entries => {
        entries.forEach(en => {
          if (en.isIntersecting) {
            links.forEach(l => l.classList.toggle('active', l.dataset.sec === en.target.id));
          }
        });
      }, { rootMargin: '-25% 0px -60% 0px' });
      ['sec-home', 'sec-map', 'sec-days', 'sec-cams', 'sec-news'].forEach(id => {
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

      document.getElementById('topUpdated').textContent = `Оновлено ${r.updated_at_kyiv}`;

      const riderCallout =
        STATE.role === 'snowboard' ? `🏂 Для тебе (сноуборд): ${c.rider_tips.snowboard}` :
        STATE.role === 'ski' ? `🎿 Для друга (лижі): ${c.rider_tips.ski}` : null;

      const tripCls = b.tier === 'good' ? 'trip-good' : b.tier === 'meh' ? 'trip-meh' : 'trip-none';
      const tripIcon = b.tier === 'good' ? '★' : b.tier === 'meh' ? '🤷' : '⏳';

      const freshCams = r.webcams || [];
      const staleCams = r.stale_webcams || [];

      const camsHtml = freshCams.map(cam => {
        const isMilk = cam.visual_status === 'milk';
        return `
          <div class="cam-card">
            <div class="cam-img" onclick="openLightboxBySlug('${esc(cam.slug)}')">
              <img src="${esc(cam.local_path || cam.url)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" loading="lazy"
                   onerror="this.src='${esc(cam.url)}?t=' + Date.now()" />
              <span class="cam-tl"><span class="pulse-dot" style="width:6px;height:6px;"></span> ${esc(cam.captured_time)} · ${esc(cam.age_label)}</span>
              <span class="cam-tr ${isMilk ? 'milk' : ''}">${esc(cam.visual_label)}</span>
            </div>
            <div class="cam-foot">
              <div>
                <div class="cam-title">${esc(cam.name)}</div>
                <div class="sec-sub">~${cam.elevation_m} м · кадр від ${esc(cam.captured_at)}</div>
              </div>
              <a href="${esc(cam.page)}" target="_blank" rel="noopener" style="font-size:0.78rem;font-weight:700;">snih.info ↗</a>
            </div>
          </div>
        `;
      }).join('');

      const staleNote = staleCams.length ? `
        <details class="clean-det" style="margin-top:12px;">
          <summary>
            <span>🚫 Приховано ${staleCams.length} неактуальні / літні камери на snih.info</span>
            <span class="sec-sub">Показати ▾</span>
          </summary>
          <div class="det-body sec-sub" style="display:flex;flex-direction:column;gap:4px;">
            ${staleCams.map(sc => `<div>• <strong>${esc(sc.name)}</strong> — останній кадр: ${esc(sc.captured_date)} (${esc(sc.age_label)}). Щойно snih.info увімкне її наживо, вона автоматично з'явиться вище.</div>`).join('')}
          </div>
        </details>
      ` : '';

      const newsHtml = (r.news || []).length
        ? r.news.map(n => `
            <article class="news-card">
              <div class="news-meta">
                <span><strong>${esc(n.channel_title)}</strong> · ${esc(n.display_date)}</span>
                <a href="${esc(n.url)}" target="_blank" rel="noopener">Відкрити в TG ↗</a>
              </div>
              ${(n.tags || []).length ? `<div>${n.tags.map(t => `<span class="ntag">${esc(t)}</span>`).join('')}</div>` : ''}
              <div class="news-txt">${esc(n.text)}</div>
            </article>
          `).join('')
        : '<div class="sec-sub">Постів поки немає.</div>';

      document.getElementById('app').innerHTML = `
        <div class="role-strip" role="tablist" aria-label="Профіль катання">
          <button class="role-btn ${STATE.role === 'both' ? 'active' : ''}" onclick="setRole('both')">🤝 Разом</button>
          <button class="role-btn ${STATE.role === 'snowboard' ? 'active' : ''}" onclick="setRole('snowboard')">🏂 Я (Борд)</button>
          <button class="role-btn ${STATE.role === 'ski' ? 'active' : ''}" onclick="setRole('ski')">🎿 Друг (Лижі)</button>
        </div>

        <section id="sec-home" class="hero">
          <div class="hero-top-meta">
            <span class="badge b-mute">${c.snow_type.emoji} ${esc(c.snow_type.label)}</span>
            <span class="badge b-${scoreCls(c.scores.overall)} mono">Загалом ${c.scores.overall}/10</span>
          </div>

          <h1 class="hero-verdict">${esc(p.verdict_title)}</h1>
          <p class="hero-explain">${esc(p.verdict_summary)}</p>

          ${riderCallout ? `<div class="hero-rider-callout">${esc(riderCallout)}</div>` : ''}

          <div class="rider-pills">
            <div class="rp-card ${STATE.role === 'snowboard' ? 'active' : ''}" onclick="setRole('snowboard')">
              <span class="rp-who">🏂 Сноуборд (ти)</span>
              <span class="rp-word c-${scoreCls(c.scores.snowboard_piste)}">${esc(p.sb_word)}</span>
              <span class="rp-num">${c.scores.snowboard_piste} / 10</span>
            </div>
            <div class="rp-card ${STATE.role === 'ski' ? 'active' : ''}" onclick="setRole('ski')">
              <span class="rp-who">🎿 Лижі (друг)</span>
              <span class="rp-word c-${scoreCls(c.scores.ski_piste)}">${esc(p.ski_word)}</span>
              <span class="rp-num">${c.scores.ski_piste} / 10</span>
            </div>
            <div class="rp-card" onclick="selectSlope('zhandarm'); document.getElementById('sec-map').scrollIntoView({behavior:'smooth'});">
              <span class="rp-who">🌲 Легкий фрірайд</span>
              <span class="rp-word c-${scoreCls(c.scores.light_freeride)}">${esc(p.fr_word)}</span>
              <span class="rp-num">${c.scores.light_freeride} / 10</span>
            </div>
          </div>

          <div class="trip-bar ${tripCls}">
            <span>${tripIcon} ${esc(b.headline)}</span>
            <a href="#sec-days" style="font-size:0.78rem;white-space:nowrap;">Прогноз 5 дн ↓</a>
          </div>
        </section>

        <section id="sec-map" class="card">
          <div class="sec-head">
            <div>
              <div class="sec-title">🗺️ Інтерактивна карта схилів Драгобрата</div>
              <div class="sec-sub">Натисни на будь-яку область, щоб побачити стан снігу, льоду, туману й живу камеру</div>
            </div>
          </div>

          <div class="map-shell">
            <div class="map-canvas-wrap">
              <div id="mapSvgHost"></div>
              <div class="map-legend">
                <div class="leg-dots">
                  <span><i class="ld" style="background:var(--good)"></i>Класно</span>
                  <span><i class="ld" style="background:var(--ok)"></i>Норм</span>
                  <span><i class="ld" style="background:var(--warn)"></i>З нюансами</span>
                  <span><i class="ld" style="background:var(--bad)"></i>Погано / лід / мало снігу</span>
                </div>
                <span class="mono">${esc(c.fog.cloud_base_text)}</span>
              </div>
              <div class="slope-chips" id="slopeChips"></div>
            </div>

            <div class="inspector" id="slopeInspector"></div>
          </div>
        </section>

        <section class="cond-4">
          <div class="cond-card">
            <div class="cond-top">
              <span class="cond-label">🧊 Лід і покриття (72 год)</span>
              <span class="cond-num c-${scoreCls(c.ice.score, true)}">${c.ice.score}%</span>
            </div>
            <div class="bar"><div class="bar-fill bg-${scoreCls(c.ice.score, true)}" style="width:${c.ice.score}%"></div></div>
            <div class="cond-plain">${esc(p.ice_plain)}</div>
            <div class="cond-foot">${esc(c.ice.reasons[0])}</div>
          </div>

          <div class="cond-card">
            <div class="cond-top">
              <span class="cond-label">🌫️ Туманність / «Молоко»</span>
              <span class="cond-num c-${scoreCls(c.fog.top_1700.score, true)}">${c.fog.top_1700.score}%</span>
            </div>
            <div class="bar"><div class="bar-fill bg-${scoreCls(c.fog.top_1700.score, true)}" style="width:${c.fog.top_1700.score}%"></div></div>
            <div class="cond-plain">${esc(p.fog_plain)}</div>
            <div class="cond-foot">🕶️ ${esc(c.fog.lens_advice)} · 1700м: ${(c.fog.top_1700.vis_m/1000).toFixed(1)} км, 1350м: ${(c.fog.base_1350.vis_m/1000).toFixed(1)} км</div>
          </div>

          <div class="cond-card">
            <div class="cond-top">
              <span class="cond-label">❄️ Сніг і висота бази</span>
              <span class="cond-num mono">~${m.depth_top_cm} см</span>
            </div>
            <div class="cond-plain">${esc(p.snow_plain)}</div>
            <div class="cond-foot">Свіжий сніг: 24г <strong>+${m.snow_24h_top_cm} см</strong> · 72г <strong>+${m.snow_72h_top_cm} см</strong> · 7д <strong>+${m.snow_7d_top_cm} см</strong></div>
          </div>

          <div class="cond-card">
            <div class="cond-top">
              <span class="cond-label">💨 Вітер і температура</span>
              <span class="cond-num mono">${m.temp_now_top}° / ${m.temp_now_base}°</span>
            </div>
            <div class="cond-plain">${esc(p.wind_plain)}</div>
            <div class="cond-foot">Пориви на верху: <strong>${m.day_max_gust_top_kmh} км/г</strong> (${(m.day_max_gust_top_kmh/3.6).toFixed(0)} м/с) · 0°C на <strong>${m.freezing_level_m} м</strong></div>
          </div>
        </section>

        <section class="card">
          <div class="sec-head">
            <div>
              <div class="sec-title">⏱️ Як змінюватиметься погода по годинах</div>
              <div class="sec-sub">Видно, чи розвіється туман до обіду і чи не потепліє до плюса</div>
            </div>
            <div class="seg">
              <button class="seg-btn active" data-hday="today" onclick="setHourlyDay('today')">Сьогодні</button>
              <button class="seg-btn" data-hday="tomorrow" onclick="setHourlyDay('tomorrow')">Завтра</button>
            </div>
          </div>
          <div class="hourly-strip" id="hourlyStrip"></div>
        </section>

        <section id="sec-days" class="card">
          <div class="sec-head">
            <div>
              <div class="sec-title">📅 Прогноз на 5 днів — чи варто планувати поїздку</div>
              <div class="sec-sub">«Топ день» ставиться лише якщо умови справді хороші (≥ 6.0/10 і достатньо снігу)</div>
            </div>
          </div>
          <div class="days-grid" id="daysGrid"></div>
          <div class="day-detail" id="dayDetail"></div>
        </section>

        <section class="card">
          <div class="sec-head">
            <div class="sec-title">📈 Графіки: 7д історія → 5д прогноз</div>
            <div class="seg">
              <button class="seg-btn active" data-cmode="weather" onclick="renderChart('weather')">T° + Сніг</button>
              <button class="seg-btn" data-cmode="fog" onclick="renderChart('fog')">Туман + Вітер</button>
              <button class="seg-btn" data-cmode="history" onclick="renderChart('history')">Сезон</button>
            </div>
          </div>
          <div class="chart-wrap"><canvas id="mainChart"></canvas></div>

          <details class="clean-det" style="margin-top:14px;">
            <summary>
              <span>📊 Детальна метео-телеметрія (усі цифри 1700 м vs 1350 м)</span>
              <span class="sec-sub">Розгорнути ▾</span>
            </summary>
            <div class="det-body kv-grid">
              <div class="kv"><span class="kv-k">T° 1700м зараз / день</span><span class="kv-v">${m.temp_now_top}° (${m.temp_day_top[0]}..${m.temp_day_top[1]}°)</span></div>
              <div class="kv"><span class="kv-k">T° 1350м зараз / день</span><span class="kv-v">${m.temp_now_base}° (${m.temp_day_base[0]}..${m.temp_day_base[1]}°)</span></div>
              <div class="kv"><span class="kv-k">База 1700м / 1350м</span><span class="kv-v">~${m.depth_top_cm} / ~${m.depth_base_cm} см</span></div>
              <div class="kv"><span class="kv-k">Дощ 72г / сьогодні</span><span class="kv-v">${c.ice.rain_72h_base_mm} / ${m.day_rain_base_mm} мм</span></div>
              <div class="kv"><span class="kv-k">Вологість (1700м)</span><span class="kv-v">${c.fog.top_1700.rh}%</span></div>
              <div class="kv"><span class="kv-k">Нульова ізотерма</span><span class="kv-v">${m.freezing_level_m} м</span></div>
            </div>
          </details>
        </section>

        <section id="sec-cams" class="card">
          <div class="sec-head">
            <div>
              <div class="sec-title">📷 Тільки живі вебкамери Драгобрата (${freshCams.length})</div>
              <div class="sec-sub">Старі й літні кадри автоматично відфільтровані за реальним часом оновлення</div>
            </div>
            <button class="pill-btn" onclick="refreshLiveCams(true)">↻ Оновити наживо</button>
          </div>
          <div class="cams-grid">${camsHtml}</div>
          ${staleNote}
        </section>

        <section id="sec-news" class="card">
          <div class="sec-head">
            <div class="sec-title">💬 Живі новини з гори</div>
            <span class="sec-sub">@drahobrat_insider · @snih_official</span>
          </div>
          <div class="news-list">${newsHtml}</div>
        </section>

        <footer class="footer">
          Драгобрат Монітор v3 · Open-Meteo (1350 м & 1700 м) · Перевірені живі камери snih.info · Додай на екран телефону як додаток 📱
        </footer>
      `;

      renderMapSection();
      renderHourlyStrip();
      renderDaysSection();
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
