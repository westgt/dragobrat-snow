"""One-time static asset bundler for Dragobrat PWA (v8.0 Offline):
- Downloads pinned vendor JS/CSS (MapLibre GL 4.7.1, Chart.js 4.4.7)
- Downloads self-hosted Inter & Inter Tight WOFF2 fonts (Cyrillic + Latin) + generates fonts.css
- Renders crisp PNG PWA icons (180, 192, 512, 512-maskable) from the master SVG
"""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
VENDOR = STATIC / "vendor"
FONTS = STATIC / "fonts"
ICONS = STATIC / "icons"

CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

VENDOR_FILES = {
    "maplibre-gl-4.7.1.js": "https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js",
    "maplibre-gl-4.7.1.css": "https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css",
    "chart-4.4.7.umd.min.js": "https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js",
}

GOOGLE_FONTS_URL = (
    "https://fonts.googleapis.com/css2?"
    "family=Inter+Tight:wght@600;700&"
    "family=Inter:wght@400;500;600&display=swap"
)

MASTER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" rx="116" fill="#0D0E0D"/>
  <path d="M72 390 L194 186 L278 308 L344 148 L448 390 Z" fill="#2A2E2A"/>
  <path d="M194 186 L160 242 L192 228 L216 248 L230 232 Z" fill="#EDEBE5"/>
  <path d="M344 148 L308 222 L340 208 L366 228 L384 218 Z" fill="#EDEBE5"/>
</svg>
"""

MASKABLE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" fill="#0D0E0D"/>
  <g transform="translate(56, 56) scale(0.78)">
    <path d="M72 390 L194 186 L278 308 L344 148 L448 390 Z" fill="#2A2E2A"/>
    <path d="M194 186 L160 242 L192 228 L216 248 L230 232 Z" fill="#EDEBE5"/>
    <path d="M344 148 L308 222 L340 208 L366 228 L384 218 Z" fill="#EDEBE5"/>
  </g>
</svg>
"""


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": CHROME_UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def fetch_vendor() -> None:
    VENDOR.mkdir(parents=True, exist_ok=True)
    for fname, url in VENDOR_FILES.items():
        dest = VENDOR / fname
        if dest.exists() and dest.stat().st_size > 1000:
            print(f"[skip] vendor/{fname} ({dest.stat().st_size:,} bytes)")
            continue
        data = _download(url)
        dest.write_bytes(data)
        print(f"[ok]   vendor/{fname} ({len(data):,} bytes)")


def fetch_fonts() -> None:
    FONTS.mkdir(parents=True, exist_ok=True)
    css = _download(GOOGLE_FONTS_URL).decode("utf-8")

    # Keep only cyrillic and latin subsets (skip vietnamese, greek, cyrillic-ext, latin-ext to stay ultra-light)
    blocks = re.findall(r"/\*\s*([a-z0-9-]+)\s*\*/\s*(@font-face\s*\{[^}]+\})", css, re.S)
    kept_css: list[str] = []
    idx = 0
    for subset, face in blocks:
        if subset not in ("cyrillic", "latin"):
            continue
        url_m = re.search(r"url\((https://[^)]+\.woff2)\)", face)
        fam_m = re.search(r"font-family:\s*'([^']+)'", face)
        wt_m = re.search(r"font-weight:\s*(\d+)", face)
        if not url_m:
            continue
        url = url_m.group(1)
        fam = (fam_m.group(1) if fam_m else "font").lower().replace(" ", "-")
        wt = wt_m.group(1) if wt_m else str(idx)
        fname = f"{fam}-{wt}-{subset}.woff2"
        dest = FONTS / fname
        if not dest.exists():
            data = _download(url)
            dest.write_bytes(data)
            print(f"[ok]   fonts/{fname} ({len(data):,} bytes)")
        else:
            print(f"[skip] fonts/{fname} ({dest.stat().st_size:,} bytes)")
        local_face = face.replace(url, f"./{fname}")
        kept_css.append(f"/* {subset} */\n{local_face}")
        idx += 1

    (FONTS / "fonts.css").write_text("\n\n".join(kept_css) + "\n", encoding="utf-8")
    print(f"[ok]   fonts/fonts.css ({len(kept_css)} @font-face rules)")


def render_icons() -> None:
    ICONS.mkdir(parents=True, exist_ok=True)
    (STATIC / "icon.svg").write_text(MASTER_SVG.strip() + "\n", encoding="utf-8")
    from playwright.sync_api import sync_playwright

    targets = [
        ("icon-180.png", 180, MASTER_SVG),
        ("icon-192.png", 192, MASTER_SVG),
        ("icon-512.png", 512, MASTER_SVG),
        ("icon-512-maskable.png", 512, MASKABLE_SVG),
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        for fname, size, svg in targets:
            ctx = browser.new_context(viewport={"width": size, "height": size}, device_scale_factor=1)
            page = ctx.new_page()
            page.set_content(
                f'<!doctype html><html><body style="margin:0;background:transparent;overflow:hidden;">'
                f'<div style="width:{size}px;height:{size}px;">{svg}</div></body></html>'
            )
            page.screenshot(path=str(ICONS / fname), omit_background=True)
            ctx.close()
            print(f"[ok]   icons/{fname} ({(ICONS / fname).stat().st_size:,} bytes)")
        browser.close()


if __name__ == "__main__":
    fetch_vendor()
    fetch_fonts()
    render_icons()
    print("Static assets ready!")
