"""Telegram digest & smart alert sender using pure stdlib Bot API."""

from __future__ import annotations

import html
import json
import os
import urllib.parse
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
    """Send 1..4 local JPEG files as a Telegram media group via multipart/form-data."""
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
        return {"ok": False, "description": "No valid local webcam files"}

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
    m = c["metrics"]
    b = report["best_day"]
    fog_t = c["fog"]["top_1700"]
    fog_b = c["fog"]["base_1350"]

    lines = [
        f"<b>{html.escape(header_prefix)} — {html.escape(c['snow_type']['emoji'])} {html.escape(c['snow_type']['label'])} ({c['scores']['overall']}/10)</b>",
        f"<i>Оновлено: {html.escape(report['updated_at_kyiv'])} (Київ)</i>",
        "",
        f"🏂 <b>Сноуборд (траси):</b> {c['scores']['snowboard_piste']}/10",
        f"🎿 <b>Лижі (траси):</b> {c['scores']['ski_piste']}/10",
        f"🌲 <b>Легкий фрірайд:</b> {c['scores']['light_freeride']}/10",
        f"🧊 <b>Ризик льоду:</b> {c['ice']['score']}% ({html.escape(c['ice']['label'])})",
        f"🌫️ <b>Туман / молоко:</b> верх {fog_t['score']}% ({html.escape(fog_t['label'])}), низ {fog_b['score']}%",
        "",
        "<b>⛰️ 1700 м (Стіг/Жандарм) vs 🌲 1350 м (Оаза):</b>",
        f"• T° зараз: <b>{m['temp_now_top']}°C</b> / <b>{m['temp_now_base']}°C</b>",
        f"• База снігу: ~<b>{m['depth_top_cm']} см</b> / ~<b>{m['depth_base_cm']} см</b>",
        f"• Свіжий сніг (24г / 72г): <b>+{m['snow_24h_top_cm']} см</b> / <b>+{m['snow_72h_top_cm']} см</b>",
        f"• Вітер зверху: пориви до <b>{m['day_max_gust_top_kmh']} км/г</b> ({m['day_max_gust_top_kmh']/3.6:.0f} м/с)",
        f"• Видимість: верх <b>{fog_t['vis_m']/1000:.1f} км</b>, низ <b>{fog_b['vis_m']/1000:.1f} км</b> ({html.escape(c['fog']['cloud_base_text'])})",
        "",
        f"🎯 <b>Порада:</b> {html.escape(c['tips'][0])}",
        f"🕶️ <b>Маска:</b> {html.escape(c['fog']['lens_advice'])}",
        "",
        f"📅 <b>Найкращий день (5 дн):</b> {html.escape(b['weekday_ua'])} {html.escape(b['display_date'])} — {b['overall']}/10 ({html.escape(b['snow_label'])})",
    ]

    if report.get("alerts"):
        lines.append("")
        for a in report["alerts"][:2]:
            lines.append(f"{html.escape(a['emoji'])} <b>{html.escape(a['title'])}</b> — {html.escape(a['text'])}")

    news = report.get("news") or []
    if news:
        top_n = news[0]
        snippet = top_n["text"].replace("\n", " ")[:140]
        lines.append("")
        lines.append(f"💬 <b>{html.escape(top_n['channel_title'])}</b> ({html.escape(top_n['display_date'])}): {html.escape(snippet)}")

    lines.append("")
    lines.append(f"📊 <a href=\"{html.escape(dashboard_url)}\">Відкрити дашборд, графіки й усі 6 камер ↗</a>")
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
    # Keep only last 40 alert fingerprints
    state["sent_fingerprints"] = (state.get("sent_fingerprints") or [])[-40:]
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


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
        # Scheduled morning digest (07:30..10:59 Kyiv) & evening preview (19:00..21:59 Kyiv)
        if 7 <= hour <= 10 and state.get("last_morning_date") != today_str:
            should_send = True
            header_prefix = "☀️ Драгобрат — ранковий звіт"
            state["last_morning_date"] = today_str
        elif 19 <= hour <= 21 and state.get("last_evening_date") != today_str:
            should_send = True
            header_prefix = "🌙 Драгобрат — вечірній звіт"
            state["last_evening_date"] = today_str
        else:
            # Urgent new alert (e.g., powder window or severe ice) not yet sent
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

    # Also send 2 fresh webcam photos (top Zhandarm + base Oaza) during daylight or always on forced/morning
    res_photos = None
    if mode == "always" or (7 <= hour <= 16):
        zhandarm_p = docs_dir / "cams" / "zhandarm.jpg"
        oaza_p = docs_dir / "cams" / "oaza.jpg"
        photos: list[tuple[Path, str]] = []
        if zhandarm_p.exists():
            photos.append((zhandarm_p, "📷 Верх (Жандарм ~1680 м) та База (Оаза ~1360 м)"))
        if oaza_p.exists():
            photos.append((oaza_p, ""))
        if photos:
            try:
                res_photos = _tg_send_media_group(token, chat_id, photos)
            except Exception as exc:
                res_photos = {"ok": False, "error": str(exc)}

    # Mark all current alert fingerprints as seen so we don't repeat them right after a digest
    for a in report.get("alerts") or []:
        fp = a.get("fingerprint")
        if fp and fp not in state["sent_fingerprints"]:
            state["sent_fingerprints"].append(fp)
    for fp in new_fps:
        if fp not in state["sent_fingerprints"]:
            state["sent_fingerprints"].append(fp)

    _save_state(state_path, state)
    return {"sent": True, "message_ok": res_msg.get("ok"), "photos_ok": (res_photos or {}).get("ok")}
