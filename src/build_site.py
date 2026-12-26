"""Static HTML dashboard & history builder for GitHub Pages (docs/)."""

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


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="uk">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Драгобрат — Сніг, Лід і Туман</title>
  <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🏔️</text></svg>">
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
  <style>
    :root {
      --bg: #0b1220;
      --surface: #121c2f;
      --surface-2: #18253d;
      --border: rgba(148, 163, 184, 0.16);
      --text: #e8eef8;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --good: #22c55e;
      --warn: #f59e0b;
      --bad: #ef4444;
      --ice: #60a5fa;
      --fog: #cbd5e1;
      --radius: 16px;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: radial-gradient(circle at top right, #172544 0%, var(--bg) 52%);
      color: var(--text);
      line-height: 1.48;
      min-height: 100vh;
      padding: 16px 14px 48px;
    }
    .wrap { max-width: 1120px; margin: 0 auto; display: flex; flex-direction: column; gap: 18px; }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }

    .hero {
      background: linear-gradient(135deg, rgba(30, 58, 138, 0.42), rgba(15, 23, 42, 0.92));
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .hero-top {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
    }
    .brand { display: flex; flex-direction: column; gap: 4px; }
    .brand h1 { font-size: 1.55rem; font-weight: 800; letter-spacing: -0.02em; }
    .meta { font-size: 0.85rem; color: var(--muted); display: flex; flex-wrap: wrap; gap: 10px; }
    .snow-badge {
      display: inline-flex; align-items: center; gap: 8px;
      padding: 8px 14px; border-radius: 999px;
      font-weight: 700; font-size: 0.98rem;
      background: rgba(56, 189, 248, 0.16);
      border: 1px solid rgba(56, 189, 248, 0.35);
    }
    .tips-box {
      background: rgba(15, 23, 42, 0.58);
      border-left: 3px solid var(--accent);
      border-radius: 10px;
      padding: 12px 14px;
      display: flex; flex-direction: column; gap: 6px;
      font-size: 0.94rem;
    }
    .alerts-row { display: flex; flex-direction: column; gap: 8px; }
    .alert-pill {
      padding: 10px 14px; border-radius: 12px; font-size: 0.9rem;
      display: flex; gap: 10px; align-items: flex-start;
    }
    .alert-good { background: rgba(34, 197, 94, 0.14); border: 1px solid rgba(34, 197, 94, 0.35); }
    .alert-warn { background: rgba(245, 158, 11, 0.14); border: 1px solid rgba(245, 158, 11, 0.38); }

    .grid-5 {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
      gap: 12px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px;
      display: flex; flex-direction: column; gap: 8px;
    }
    .card-title { font-size: 0.86rem; color: var(--muted); font-weight: 600; display: flex; justify-content: space-between; align-items: center; }
    .score-big { font-size: 2rem; font-weight: 800; line-height: 1.05; }
    .score-sub { font-size: 0.84rem; color: var(--muted); }
    .bar { height: 7px; border-radius: 999px; background: rgba(255,255,255,0.08); overflow: hidden; }
    .bar-fill { height: 100%; border-radius: 999px; }

    .c-good { color: var(--good); }
    .c-warn { color: var(--warn); }
    .c-bad { color: var(--bad); }
    .bg-good { background: var(--good); }
    .bg-warn { background: var(--warn); }
    .bg-bad { background: var(--bad); }

    .section-title {
      font-size: 1.08rem; font-weight: 700; margin-bottom: 10px;
      display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    }
    .alt-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 12px;
    }
    .kv-list { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 14px; font-size: 0.88rem; }
    .kv-item { display: flex; flex-direction: column; }
    .kv-label { color: var(--muted); font-size: 0.77rem; }
    .kv-val { font-weight: 700; font-size: 0.96rem; }

    .reason-list { padding-left: 18px; display: flex; flex-direction: column; gap: 4px; font-size: 0.88rem; color: #dbe5f3; }

    .days-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 10px;
    }
    .day-card {
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 13px;
      display: flex; flex-direction: column; gap: 6px;
      position: relative;
    }
    .day-card.best { border-color: rgba(34, 197, 94, 0.65); box-shadow: 0 0 0 1px rgba(34, 197, 94, 0.25); }
    .best-tag {
      display: inline-block; font-size: 0.72rem; font-weight: 700;
      padding: 2px 8px; border-radius: 999px;
      background: rgba(34, 197, 94, 0.2); color: #86efac;
    }
    .day-head { display: flex; justify-content: space-between; align-items: center; font-weight: 700; }
    .day-pills { display: flex; flex-wrap: wrap; gap: 5px; font-size: 0.78rem; margin-top: 2px; }
    .pill {
      padding: 2px 7px; border-radius: 8px;
      background: rgba(255,255,255,0.06); color: var(--text);
    }

    .tabs { display: flex; gap: 8px; flex-wrap: wrap; }
    .tab-btn {
      background: var(--surface-2); color: var(--muted);
      border: 1px solid var(--border); border-radius: 999px;
      padding: 6px 13px; font-size: 0.84rem; font-weight: 600; cursor: pointer;
    }
    .tab-btn.active { background: var(--accent); color: #061322; border-color: var(--accent); }
    .chart-box { position: relative; height: 290px; width: 100%; }

    .cams-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 12px;
    }
    .cam-card {
      background: var(--surface-2); border: 1px solid var(--border);
      border-radius: 14px; overflow: hidden; display: flex; flex-direction: column;
    }
    .cam-img-wrap { position: relative; aspect-ratio: 16 / 9; background: #070c16; cursor: pointer; overflow: hidden; }
    .cam-img-wrap img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .cam-badge {
      position: absolute; top: 8px; right: 8px;
      padding: 3px 9px; border-radius: 999px; font-size: 0.75rem; font-weight: 700;
      background: rgba(11, 18, 32, 0.82); backdrop-filter: blur(4px);
    }
    .cam-badge.milk { background: rgba(245, 158, 11, 0.9); color: #111827; }
    .cam-body { padding: 10px 12px; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 0.85rem; }

    .news-list { display: flex; flex-direction: column; gap: 9px; }
    .news-item {
      background: var(--surface-2); border: 1px solid var(--border);
      border-radius: 12px; padding: 11px 13px;
      display: flex; flex-direction: column; gap: 5px; font-size: 0.88rem;
    }
    .news-meta { display: flex; justify-content: space-between; gap: 8px; font-size: 0.78rem; color: var(--muted); flex-wrap: wrap; }
    .tag {
      display: inline-block; font-size: 0.72rem; padding: 1px 7px; border-radius: 999px;
      background: rgba(56, 189, 248, 0.16); color: #7dd3fc; margin-right: 4px;
    }

    .btn-live {
      background: rgba(56, 189, 248, 0.15); color: #7dd3fc;
      border: 1px solid rgba(56, 189, 248, 0.35); border-radius: 999px;
      padding: 5px 12px; font-size: 0.8rem; font-weight: 600; cursor: pointer;
    }
    .btn-live:hover { background: rgba(56, 189, 248, 0.28); }

    .modal {
      display: none; position: fixed; inset: 0; z-index: 999;
      background: rgba(3, 7, 18, 0.9); align-items: center; justify-content: center; padding: 16px;
    }
    .modal.open { display: flex; }
    .modal-inner { max-width: 960px; width: 100%; display: flex; flex-direction: column; gap: 10px; }
    .modal-inner img { width: 100%; border-radius: 12px; }
    .modal-cap { display: flex; justify-content: space-between; align-items: center; color: var(--text); font-weight: 600; }

    .footer { text-align: center; font-size: 0.78rem; color: var(--muted); padding-top: 8px; }

    @media (max-width: 600px) {
      .brand h1 { font-size: 1.32rem; }
      .score-big { font-size: 1.7rem; }
      .chart-box { height: 245px; }
    }
  </style>
</head>
<body>
  <div class="wrap" id="app">Завантаження даних Драгобрата…</div>

  <div class="modal" id="camModal" onclick="closeModal()">
    <div class="modal-inner" onclick="event.stopPropagation()">
      <img id="modalImg" src="" alt="Камера Драгобрата" />
      <div class="modal-cap">
        <span id="modalTitle"></span>
        <button class="btn-live" onclick="closeModal()">Закрити ✕</button>
      </div>
    </div>
  </div>

  <script>
    window.__REPORT__ = __REPORT_JSON__;
    window.__HISTORY__ = __HISTORY_JSON__;

    function scoreClass(val, invert = false) {
      if (!invert) {
        if (val >= 7.0) return 'good';
        if (val >= 4.5) return 'warn';
        return 'bad';
      } else {
        if (val >= 65) return 'bad';
        if (val >= 35) return 'warn';
        return 'good';
      }
    }

    function esc(s) {
      return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
    }

    function openModal(src, title) {
      document.getElementById('modalImg').src = src;
      document.getElementById('modalTitle').textContent = title;
      document.getElementById('camModal').classList.add('open');
    }
    function closeModal() {
      document.getElementById('camModal').classList.remove('open');
    }

    let currentChart = null;
    function renderChart(mode) {
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
      const ctx = document.getElementById('mainChart').getContext('2d');
      if (currentChart) currentChart.destroy();

      const tl = window.__REPORT__.timeline || [];
      const hist = window.__HISTORY__ || [];

      if (mode === 'weather') {
        currentChart = new Chart(ctx, {
          type: 'bar',
          data: {
            labels: tl.map(x => x.label),
            datasets: [
              {
                type: 'line', label: 'T° 1700м (Стіг/Жандарм)',
                data: tl.map(x => x.temp_top),
                borderColor: '#38bdf8', backgroundColor: '#38bdf8',
                tension: 0.3, pointRadius: 0, borderWidth: 2, yAxisID: 'yT'
              },
              {
                type: 'line', label: 'T° 1350м (Оаза/База)',
                data: tl.map(x => x.temp_base),
                borderColor: '#f59e0b', backgroundColor: '#f59e0b',
                tension: 0.3, pointRadius: 0, borderWidth: 2, yAxisID: 'yT'
              },
              {
                type: 'line', label: 'Поріг танення 0°C',
                data: tl.map(() => 0),
                borderColor: 'rgba(239,68,68,0.65)', borderDash: [5, 5],
                pointRadius: 0, borderWidth: 1.5, yAxisID: 'yT'
              },
              {
                type: 'bar', label: 'Сніг 3год (см, 1700м)',
                data: tl.map(x => x.snow_top_3h),
                backgroundColor: 'rgba(125, 211, 252, 0.55)', yAxisID: 'yP'
              },
              {
                type: 'bar', label: 'Дощ 3год (мм, 1350м)',
                data: tl.map(x => x.rain_base_3h),
                backgroundColor: 'rgba(239, 68, 68, 0.7)', yAxisID: 'yP'
              }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#cbd5e1', boxWidth: 12, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: '#94a3b8', maxTicksLimit: 10 }, grid: { color: 'rgba(148,163,184,0.08)' } },
              yT: { position: 'left', title: { display: true, text: '°C', color: '#94a3b8' }, ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.1)' } },
              yP: { position: 'right', min: 0, title: { display: true, text: 'см / мм', color: '#94a3b8' }, ticks: { color: '#94a3b8' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      } else if (mode === 'fog') {
        currentChart = new Chart(ctx, {
          type: 'line',
          data: {
            labels: tl.map(x => x.label),
            datasets: [
              {
                label: 'Видимість 1700м (км)', data: tl.map(x => x.vis_top_km),
                borderColor: '#e2e8f0', backgroundColor: 'rgba(226,232,240,0.14)',
                fill: true, tension: 0.3, pointRadius: 0, borderWidth: 2, yAxisID: 'yV'
              },
              {
                label: 'Видимість 1350м (км)', data: tl.map(x => x.vis_base_km),
                borderColor: '#38bdf8', tension: 0.3, pointRadius: 0, borderWidth: 1.8, yAxisID: 'yV'
              },
              {
                label: 'Поріг «молока» (1 км)', data: tl.map(() => 1.0),
                borderColor: 'rgba(245,158,11,0.8)', borderDash: [4, 4], pointRadius: 0, borderWidth: 1.5, yAxisID: 'yV'
              },
              {
                label: 'Пориви вітру 1700м (км/год)', data: tl.map(x => x.gust_top_kmh),
                borderColor: '#f43f5e', tension: 0.3, pointRadius: 0, borderWidth: 1.6, yAxisID: 'yW'
              }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#cbd5e1', boxWidth: 12, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: '#94a3b8', maxTicksLimit: 10 }, grid: { color: 'rgba(148,163,184,0.08)' } },
              yV: { position: 'left', min: 0, max: 15, title: { display: true, text: 'Видимість (км)', color: '#94a3b8' }, ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.1)' } },
              yW: { position: 'right', min: 0, title: { display: true, text: 'Вітер (км/год)', color: '#94a3b8' }, ticks: { color: '#94a3b8' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      } else {
        currentChart = new Chart(ctx, {
          type: 'line',
          data: {
            labels: hist.map(x => x.display_date),
            datasets: [
              { label: '🏂 Сноуборд (/10)', data: hist.map(x => x.snowboard), borderColor: '#38bdf8', tension: 0.25, borderWidth: 2, yAxisID: 'yS' },
              { label: '🎿 Лижі (/10)', data: hist.map(x => x.ski), borderColor: '#22c55e', tension: 0.25, borderWidth: 2, yAxisID: 'yS' },
              { label: '🌲 Фрірайд (/10)', data: hist.map(x => x.freeride), borderColor: '#a78bfa', tension: 0.25, borderWidth: 2, yAxisID: 'yS' },
              { label: '🧊 Ризик льоду (%)', data: hist.map(x => x.ice_score), borderColor: '#ef4444', borderDash: [4,4], tension: 0.25, borderWidth: 1.8, yAxisID: 'yI' }
            ]
          },
          options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { labels: { color: '#cbd5e1', boxWidth: 12, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.08)' } },
              yS: { position: 'left', min: 0, max: 10, title: { display: true, text: 'Оцінка /10', color: '#94a3b8' }, ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.1)' } },
              yI: { position: 'right', min: 0, max: 100, title: { display: true, text: 'Лід %', color: '#94a3b8' }, ticks: { color: '#94a3b8' }, grid: { drawOnChartArea: false } }
            }
          }
        });
      }
    }

    function refreshLiveCams() {
      const ts = Date.now();
      document.querySelectorAll('img[data-live-url]').forEach(img => {
        img.src = img.dataset.liveUrl + '?t=' + ts;
      });
    }

    function renderApp() {
      const r = window.__REPORT__;
      const c = r.current;
      const m = c.metrics;
      const sbCls = scoreClass(c.scores.snowboard_piste);
      const skiCls = scoreClass(c.scores.ski_piste);
      const frCls = scoreClass(c.scores.light_freeride);
      const iceCls = scoreClass(c.ice.score, true);
      const fogTopCls = scoreClass(c.fog.top_1700.score, true);

      const alertsHtml = (r.alerts || []).map(a => `
        <div class="alert-pill ${a.severity === 'good' ? 'alert-good' : 'alert-warn'}">
          <span>${esc(a.emoji)}</span>
          <div><strong>${esc(a.title)}</strong> — ${esc(a.text)}</div>
        </div>
      `).join('');

      const daysHtml = (r.forecast_days || []).map(d => {
        const isBest = d.date === r.best_day.date;
        const dc = scoreClass(d.scores.overall);
        return `
          <div class="day-card ${isBest ? 'best' : ''}">
            <div class="day-head">
              <span>${esc(d.weekday_ua)} ${esc(d.display_date)} ${d.is_today ? '(сьогодні)' : ''}</span>
              <span class="c-${dc}">${d.scores.overall}/10</span>
            </div>
            ${isBest ? '<div><span class="best-tag">★ Найкращий день</span></div>' : ''}
            <div style="font-size:0.86rem;font-weight:600;">${esc(d.snow_type.emoji)} ${esc(d.snow_type.label)}</div>
            <div class="day-pills">
              <span class="pill">🏂 ${d.scores.snowboard_piste}</span>
              <span class="pill">🎿 ${d.scores.ski_piste}</span>
              <span class="pill">🌲 ${d.scores.light_freeride}</span>
            </div>
            <div class="day-pills">
              <span class="pill">🧊 ${d.ice.score}%</span>
              <span class="pill">🌫️ ${d.fog.top_1700.score}%</span>
              <span class="pill">❄️ +${d.metrics.day_snow_top_cm}см</span>
            </div>
            <div class="score-sub">
              1700м: ${d.metrics.temp_day_top[0]}..${d.metrics.temp_day_top[1]}°C · вітер ${d.metrics.day_max_gust_top_kmh} км/г
            </div>
          </div>
        `;
      }).join('');

      const camsHtml = (r.webcams || []).map(cam => {
        const src = cam.local_path ? cam.local_path : cam.url;
        const isMilk = cam.visual_status === 'milk';
        return `
          <div class="cam-card">
            <div class="cam-img-wrap" onclick="openModal('${esc(cam.url)}?t=' + Date.now(), '${esc(cam.name)} (${cam.elevation_m} м)')">
              <img src="${esc(src)}" data-live-url="${esc(cam.url)}" alt="${esc(cam.name)}" loading="lazy"
                   onerror="this.src='${esc(cam.url)}?t=' + Date.now()" />
              <span class="cam-badge ${isMilk ? 'milk' : ''}">${esc(cam.visual_label || 'Камера')}</span>
            </div>
            <div class="cam-body">
              <div>
                <strong>${esc(cam.name)}</strong>
                <div class="score-sub">~${cam.elevation_m} м · ${cam.zone === 'top' ? 'Верх' : cam.zone === 'mid' ? 'Середина' : 'База/Ліс'}</div>
              </div>
              <a href="${esc(cam.page)}" target="_blank" rel="noopener">snih.info ↗</a>
            </div>
          </div>
        `;
      }).join('');

      const newsHtml = (r.news || []).length
        ? r.news.map(n => `
            <div class="news-item">
              <div class="news-meta">
                <span><strong>${esc(n.channel_title)}</strong> · ${esc(n.display_date)}</span>
                <a href="${esc(n.url)}" target="_blank" rel="noopener">Відкрити в TG ↗</a>
              </div>
              <div>${(n.tags || []).map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>
              <div style="white-space:pre-line;">${esc(n.text)}</div>
            </div>
          `).join('')
        : '<div class="score-sub">Свіжих постів з каналів поки не завантажено.</div>';

      document.getElementById('app').innerHTML = `
        <section class="hero">
          <div class="hero-top">
            <div class="brand">
              <h1>🏔️ Драгобрат — Монітор Снігу, Льоду і Туману</h1>
              <div class="meta">
                <span>Оновлено: <strong>${esc(r.updated_at_kyiv)}</strong> (Київ)</span>
                <span>•</span>
                <span>Сноуборд + Лижі + Легкий фрірайд</span>
                <span>•</span>
                <span>Найкращий день (5 дн): <strong>${esc(r.best_day.weekday_ua)} ${esc(r.best_day.display_date)} (${r.best_day.overall}/10)</strong></span>
              </div>
            </div>
            <div class="snow-badge">${esc(c.snow_type.emoji)} ${esc(c.snow_type.label)} · ${c.scores.overall}/10</div>
          </div>
          ${alertsHtml ? `<div class="alerts-row">${alertsHtml}</div>` : ''}
          <div class="tips-box">
            <strong>🎯 Тактика на сьогодні:</strong>
            ${c.tips.map(t => `<div>• ${esc(t)}</div>`).join('')}
          </div>
        </section>

        <section class="grid-5">
          <div class="card">
            <div class="card-title"><span>🏂 Траси — Сноуборд</span><span>ти</span></div>
            <div class="score-big c-${sbCls}">${c.scores.snowboard_piste}<span style="font-size:1rem;color:var(--muted)">/10</span></div>
            <div class="bar"><div class="bar-fill bg-${sbCls}" style="width:${c.scores.snowboard_piste * 10}%"></div></div>
            <div class="score-sub">Чутливий до льоду на крутяках і липкої каші</div>
          </div>

          <div class="card">
            <div class="card-title"><span>🎿 Траси — Лижі</span><span>друг</span></div>
            <div class="score-big c-${skiCls}">${c.scores.ski_piste}<span style="font-size:1rem;color:var(--muted)">/10</span></div>
            <div class="bar"><div class="bar-fill bg-${skiCls}" style="width:${c.scores.ski_piste * 10}%"></div></div>
            <div class="score-sub">Краще тримають жорстке, гірше важку кашу</div>
          </div>

          <div class="card">
            <div class="card-title"><span>🌲 Легкий фрірайд</span><span>ліс / Жандарм</span></div>
            <div class="score-big c-${frCls}">${c.scores.light_freeride}<span style="font-size:1rem;color:var(--muted)">/10</span></div>
            <div class="bar"><div class="bar-fill bg-${frCls}" style="width:${c.scores.light_freeride * 10}%"></div></div>
            <div class="score-sub">База зверху ~${m.depth_top_cm} см · 72год: +${m.snow_72h_top_cm} см</div>
          </div>

          <div class="card">
            <div class="card-title"><span>🧊 Ризик льоду</span><span>72 год</span></div>
            <div class="score-big c-${iceCls}">${c.ice.score}%</div>
            <div class="bar"><div class="bar-fill bg-${iceCls}" style="width:${c.ice.score}%"></div></div>
            <div class="score-sub"><strong>${esc(c.ice.label)}</strong></div>
          </div>

          <div class="card">
            <div class="card-title"><span>🌫️ Туман / «Молоко»</span><span>1700 м</span></div>
            <div class="score-big c-${fogTopCls}">${c.fog.top_1700.score}%</div>
            <div class="bar"><div class="bar-fill bg-${fogTopCls}" style="width:${c.fog.top_1700.score}%"></div></div>
            <div class="score-sub"><strong>${esc(c.fog.top_1700.label)}</strong> · ${esc(c.fog.cloud_base_text)}</div>
          </div>
        </section>

        <section class="alt-grid">
          <div class="card">
            <div class="section-title">⛰️ Верх — Стіг / Жандарм (1700 м)</div>
            <div class="kv-list">
              <div class="kv-item"><span class="kv-label">Температура зараз / день</span><span class="kv-val">${m.temp_now_top}°C (${m.temp_day_top[0]}..${m.temp_day_top[1]}°C)</span></div>
              <div class="kv-item"><span class="kv-label">Висота снігу (модель)</span><span class="kv-val">~${m.depth_top_cm} см</span></div>
              <div class="kv-item"><span class="kv-label">Свіжий сніг 24г / 72г / 7д</span><span class="kv-val">+${m.snow_24h_top_cm} / +${m.snow_72h_top_cm} / +${m.snow_7d_top_cm} см</span></div>
              <div class="kv-item"><span class="kv-label">Вітер / пориви вдень</span><span class="kv-val">${m.day_max_wind_top_kmh} / ${m.day_max_gust_top_kmh} км/г (${(m.day_max_gust_top_kmh/3.6).toFixed(0)} м/с)</span></div>
              <div class="kv-item"><span class="kv-label">Видимість (день)</span><span class="kv-val">${(c.fog.top_1700.vis_m/1000).toFixed(1)} км · ${esc(c.fog.top_1700.label)}</span></div>
              <div class="kv-item"><span class="kv-label">Нульова ізотерма</span><span class="kv-val">${m.freezing_level_m} м</span></div>
            </div>
          </div>

          <div class="card">
            <div class="section-title">🌲 База / Ліс — Оаза / Журавель (1350 м)</div>
            <div class="kv-list">
              <div class="kv-item"><span class="kv-label">Температура зараз / день</span><span class="kv-val">${m.temp_now_base}°C (${m.temp_day_base[0]}..${m.temp_day_base[1]}°C)</span></div>
              <div class="kv-item"><span class="kv-label">Висота снігу (модель)</span><span class="kv-val">~${m.depth_base_cm} см</span></div>
              <div class="kv-item"><span class="kv-label">Свіжий сніг 24г / 72г</span><span class="kv-val">+${m.snow_24h_base_cm} / +${m.snow_72h_base_cm} см</span></div>
              <div class="kv-item"><span class="kv-label">Дощ за 72 год / сьогодні</span><span class="kv-val">${c.ice.rain_72h_base_mm} / ${m.day_rain_base_mm} мм</span></div>
              <div class="kv-item"><span class="kv-label">Видимість (день)</span><span class="kv-val">${(c.fog.base_1350.vis_m/1000).toFixed(1)} км · ${esc(c.fog.base_1350.label)}</span></div>
              <div class="kv-item"><span class="kv-label">Маска / лінза</span><span class="kv-val" style="font-size:0.84rem;font-weight:600;">${esc(c.fog.lens_advice)}</span></div>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="section-title">🧊 Чому такий прогноз по льоду й туману</div>
          <ul class="reason-list">
            ${c.ice.reasons.map(x => `<li>${esc(x)}</li>`).join('')}
            <li><strong>Видимість:</strong> ${esc(c.fog.summary)} (${esc(c.fog.cloud_base_text)}).</li>
          </ul>
        </section>

        <section class="card">
          <div class="section-title">📅 Коли їхати — прогноз на 5 днів</div>
          <div class="days-grid">${daysHtml}</div>
        </section>

        <section class="card">
          <div class="section-title">
            <span>📈 Історія 7 днів + Прогноз 5 днів</span>
            <div class="tabs">
              <button class="tab-btn active" data-mode="weather" onclick="renderChart('weather')">Температура + Сніг/Дощ</button>
              <button class="tab-btn" data-mode="fog" onclick="renderChart('fog')">Туман + Вітер</button>
              <button class="tab-btn" data-mode="history" onclick="renderChart('history')">Історія сезону</button>
            </div>
          </div>
          <div class="chart-box"><canvas id="mainChart"></canvas></div>
        </section>

        <section class="card">
          <div class="section-title">
            <span>📷 Вебкамери Драгобрата (клік — збільшити)</span>
            <button class="btn-live" onclick="refreshLiveCams()">↻ Оновити кадри наживо</button>
          </div>
          <div class="cams-grid">${camsHtml}</div>
        </section>

        <section class="card">
          <div class="section-title">💬 Живі новини з гори (Telegram-канали)</div>
          <div class="news-list">${newsHtml}</div>
        </section>

        <footer class="footer">
          Дані: Open-Meteo (1350 м & 1700 м) · Камери: snih.info · Новини: @drahobrat_insider, @snih_official · Оновлюється автоматично через GitHub Actions
        </footer>
      `;

      renderChart('weather');
    }

    renderApp();
  </script>
</body>
</html>
"""


def build_site(docs_dir: Path, report: dict[str, Any]) -> None:
    """Write docs/data/latest.json, docs/data/history.json and docs/index.html."""
    data_dir = docs_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    latest_path = data_dir / "latest.json"
    latest_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    history = update_history(data_dir / "history.json", report)

    report_json = json.dumps(report, ensure_ascii=False).replace("</", "<\\/")
    history_json = json.dumps(history, ensure_ascii=False).replace("</", "<\\/")

    html_out = (
        HTML_TEMPLATE
        .replace("__REPORT_JSON__", report_json)
        .replace("__HISTORY_JSON__", history_json)
    )
    (docs_dir / "index.html").write_text(html_out, encoding="utf-8")
