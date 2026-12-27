"""Main entrypoint: collect -> score -> build static dashboard -> optional Telegram notify."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build_site import build_site
from .collector import collect_all
from .config import DASHBOARD_URL_DEFAULT
from .notify_tg import maybe_notify
from .scorer import score_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dragobrat Snow, Ice & Fog Tracker")
    parser.add_argument("--docs-dir", type=Path, default=Path("docs"), help="Output directory for GitHub Pages")
    parser.add_argument(
        "--notify",
        choices=["auto", "always", "never"],
        default="auto",
        help="Telegram notification policy",
    )
    parser.add_argument("--dashboard-url", default=DASHBOARD_URL_DEFAULT, help="Public URL for Telegram link")
    args = parser.parse_args(argv)

    docs_dir: Path = args.docs_dir
    cams_dir = docs_dir / "cams"

    collected = collect_all(cams_dir=cams_dir, docs_dir=docs_dir)
    report = score_all(collected)

    # Persist cache invalidation (rain/thaw) so an invalidated daylight cache never resurrects
    inv = (report.get("snow_calibration") or {}).get("invalidated")
    cache_path = docs_dir / "data" / "daylight_cam_cache.json"
    if inv and cache_path.exists():
        try:
            cache_obj = json.loads(cache_path.read_text(encoding="utf-8"))
            if not cache_obj.get("invalidated"):
                cache_obj["invalidated"] = inv
                cache_path.write_text(json.dumps(cache_obj, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    build_site(docs_dir=docs_dir, report=report)
    tg_res = maybe_notify(report=report, docs_dir=docs_dir, mode=args.notify, dashboard_url=args.dashboard_url)

    summary = {
        "updated_at_kyiv": report["updated_at_kyiv"],
        "verdict": report["current"]["plain"]["verdict_title"],
        "snow_type": report["current"]["snow_type"]["label"],
        "scores": report["current"]["scores"],
        "ice": {"score": report["current"]["ice"]["score"], "label": report["current"]["ice"]["label"]},
        "fog_top": report["current"]["fog"]["top_1700"]["label"],
        "best_day_has_good": report["best_day"]["has_good_day"],
        "best_day_headline": report["best_day"]["headline"],
        "webcams_fresh": len(report.get("webcams", [])),
        "webcams_stale": len(report.get("stale_webcams", [])),
        "news_count": len(report["news"]),
        "telegram": tg_res,
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
