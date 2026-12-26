"""Telegram digest & smart alert sender using pure stdlib Bot API (fresh cams only!)."""

from __future__ import annotations

import html
import json
import os
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .config import DASHBOARD_URL_DEFAULT, TIMEZONE

KYIV_TZ = ZoneInfo(TIMEZONE)


def _tg_post_json(token: str, method: str, payload: dict[str, Any]) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _tg_send_media_group(token: str, chat_id: str, photos: list[tuple[Path, str]]) -> dict[str, Any]:
    boundary = f"----DragobratBoundary{uuid.uuid4().hex}"
    body = bytearray()

    def add_field(name: str, value: str) -> None:
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        body.extend(value.encode("utf-8"))
        body.extend(b"\r\n")

    media_items = []
    files_to_attach: list[tuple[str, Path]] = []
    for idx, (path, caption) in enumerate(photos):
        if not path.exists():
            continue
        attach_name = f"photo{idx}"
        item: dict[str, Any] = {"type": "photo", "media": f"attach://{attach_name}"}
        if idx == 0 and caption:
            item["caption"] = caption[:1020]
            item["parse_mode"] = "HTML"
        media_items.append(item)
        files_to_attach.append((attach_name, path))

    if not media_items:
        return {"ok": False, "description": "No valid local fresh webcam files"}

    add_field("chat_id", str(chat_id))
    add_field("media", json.dumps(media_items, ensure_ascii=False))

    for attach_name, path in files_to_attach:
        img_bytes = path.read_bytes()
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(
            f'Content-Disposition: form-data; name="{attach_name}"; filename="{path.name}"\r\n'
            f"Content-Type: image/jpeg\r\n\r\n".encode()
        )
        body.extend(img_bytes)
        body.extend(b"\r\n")

    body.extend(f"--{boundary}--\r\n".encode())

    url = f"https://api.telegram.org/bot{token}/sendMediaGroup"
    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_digest_html(report: dict[str, Any], dashboard_url: str, header_prefix: str = "🏔️ Драгобрат") -> str:
    c = report["current"]
    p = c["plain"]
    m = c["metrics"]
    b = report["best_day"]
    fog_t = c["fog"]["top_1700"]

    lines = [
        f"<b>{html.escape(header_prefix)} — {html.escape(p['verdict_title'])}</b>",
        f"<i>{html.escape(report['updated_at_kyiv'])} (Київ) · {html.escape(c['snow_type']['emoji'])} {html.escape(c['snow_type']['label'])}</i>",
        "",
        html.escape(p["verdict_summary"]),
        "",
        f"🏂 <b>Сноуборд:</b> {html.escape(p['sb_word'])} ({c['scores']['snowboard_piste']}/10)",
        f"🎿 <b>Лижі:</b> {html.escape(p['ski_word'])} ({c['scores']['ski_piste']}/10)",
        f"🌲 <b>Фрірайд:</b> {html.escape(p['fr_word'])} ({c['scores']['light_freeride']}/10)",
        f"🧊 <b>Лід:</b> {html.escape(c['ice']['label'])} ({c['ice']['score']}%)",
        f"🌫️ <b>Туман:</b> {html.escape(fog_t['label'])} · {html.escape(c['fog']['cloud_base_text'])}",
        "",
        f"🌡️ 1700м: <b>{m['temp_now_top']}°C</b> · 1350м: <b>{m['temp_now_base']}°C</b> · сніг 72г: <b>+{m['snow_72h_top_cm']} см</b> · вітер: <b>{m['day_max_gust_top_kmh']} км/г</b>",
        f"🕶️ <b>Маска:</b> {html.escape(c['fog']['lens_advice'])}",
        "",
        f"📅 <b>На 5 днів:</b> {html.escape(b['headline'])}",
    ]

    news = report.get("news") or []
    if news:
        top_n = news[0]
        snippet = top_n["text"].replace("\n", " ")[:140]
        lines.append("")
        lines.append(f"💬 <b>{html.escape(top_n['channel_title'])}</b> ({html.escape(top_n['display_date'])}): {html.escape(snippet)}")

    lines.append("")
    lines.append(f"🗺️ <a href=\"{html.escape(dashboard_url)}\">Інтерактивна карта схилів, графіки й живі камери ↗</a>")
    return "\n".join(lines)


def _load_state(path: Path) -> dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"last_morning_date": None, "last_evening_date": None, "sent_fingerprints": []}


def _save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    state["sent_fingerprints"] = (state.get("sent_fingerprints") or [])[-40:]
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _pick_fresh_photos(report: dict[str, Any], docs_dir: Path) -> list[tuple[Path, str]]:
    """Pick up to 2 verified fresh live webcams (preferring 1 upper/piste + 1 base/forest)."""
    fresh = [c for c in (report.get("webcams") or []) if c.get("is_fresh") and c.get("local_path")]
    if not fresh:
        return []
    top_pick = next((c for c in fresh if c.get("slug") in ("zhandarm", "dragobrat_gk", "chaika_base", "doppelmayr")), fresh[0])
    base_pick = next((c for c in fresh if c.get("slug") in ("oaza", "zhuravel") and c["slug"] != top_pick["slug"]), None)

    chosen = [top_pick] + ([base_pick] if base_pick else [])
    caption = "📷 Живі камери: " + " + ".join(f"{c['name']} ({c.get('captured_time', '')})" for c in chosen)
    out: list[tuple[Path, str]] = []
    for idx, c in enumerate(chosen):
        p = docs_dir / c["local_path"]
        if p.exists():
            out.append((p, caption if idx == 0 else ""))
    return out


def maybe_notify(
    report: dict[str, Any],
    docs_dir: Path,
    mode: str = "auto",
    dashboard_url: str | None = None,
) -> dict[str, Any]:
    """Send Telegram digest/alerts depending on mode ('auto', 'always', 'never')."""
    if mode == "never":
        return {"sent": False, "reason": "mode=never"}

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = (
        os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        or os.environ.get("TELEGRAM_ALLOWED_CHAT_ID", "").strip()
    )
    if not token or not chat_id:
        return {"sent": False, "reason": "missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID"}

    dash_url = dashboard_url or os.environ.get("DASHBOARD_URL") or DASHBOARD_URL_DEFAULT
    state_path = docs_dir / "data" / "notify_state.json"
    state = _load_state(state_path)

    now_kyiv = datetime.fromisoformat(report["updated_iso_kyiv"]).astimezone(KYIV_TZ)
    today_str = now_kyiv.strftime("%Y-%m-%d")
    hour = now_kyiv.hour

    should_send = False
    header_prefix = "🏔️ Драгобрат"
    new_fps: list[str] = []

    if mode == "always":
        should_send = True
        header_prefix = "🏔️ Драгобрат (звіт)"
    else:
        if 7 <= hour <= 10 and state.get("last_morning_date") != today_str:
            should_send = True
            header_prefix = "☀️ Драгобрат — ранковий звіт"
            state["last_morning_date"] = today_str
        elif 19 <= hour <= 21 and state.get("last_evening_date") != today_str:
            should_send = True
            header_prefix = "🌙 Драгобрат — вечірній звіт"
            state["last_evening_date"] = today_str
        else:
            seen = set(state.get("sent_fingerprints") or [])
            unseen = [a for a in (report.get("alerts") or []) if a.get("fingerprint") not in seen]
            if unseen:
                should_send = True
                header_prefix = f"{unseen[0]['emoji']} Драгобрат — алерт"
                new_fps = [a["fingerprint"] for a in unseen if a.get("fingerprint")]

    if not should_send:
        return {"sent": False, "reason": f"auto schedule skipped (Kyiv {hour:02d}h, no new alerts)"}

    text = format_digest_html(report, dashboard_url=dash_url, header_prefix=header_prefix)
    res_msg = _tg_post_json(
        token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
    )

    res_photos = None
    if mode == "always" or (7 <= hour <= 16):
        photos = _pick_fresh_photos(report, docs_dir)
        if photos:
            try:
                res_photos = _tg_send_media_group(token, chat_id, photos)
            except Exception as exc:
                res_photos = {"ok": False, "error": str(exc)}

    for a in report.get("alerts") or []:
        fp = a.get("fingerprint")
        if fp and fp not in state["sent_fingerprints"]:
            state["sent_fingerprints"].append(fp)
    for fp in new_fps:
        if fp not in state["sent_fingerprints"]:
            state["sent_fingerprints"].append(fp)

    _save_state(state_path, state)
    return {"sent": True, "message_ok": res_msg.get("ok"), "photos_ok": (res_photos or {}).get("ok")}
