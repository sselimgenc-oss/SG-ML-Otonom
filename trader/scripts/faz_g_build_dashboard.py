#!/usr/bin/env python3
# trader/scripts/faz_g_build_dashboard.py
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_REPORT_PATH = Path("trader/docs/devir/FAZ_E1_CRYPTO_PILOT_REPORT.json")
DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_OUT_PATH = Path("trader/var/dashboard.html")


def _sanitize_json(value: Any) -> Any:
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, dict):
        return {str(k): _sanitize_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_json(v) for v in value]
    return value


def _safe_json_for_script(payload: Any) -> str:
    dumped = json.dumps(_sanitize_json(payload), ensure_ascii=False, separators=(",", ":"))
    return dumped.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def load_universe_summary(universe_path: Path) -> dict[str, Any]:
    counts = {
        "total": 0,
        "bist_equity": 0,
        "us_equity": 0,
        "crypto": 0,
        "commodity": 0,
        "other": 0,
        "source": str(universe_path),
    }
    if not universe_path.exists():
        return counts

    raw = json.loads(universe_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        items = raw.get("instruments", [])
        if isinstance(items, dict):
            items = list(items.values())
    elif isinstance(raw, list):
        items = raw
    else:
        items = []

    for item in items:
        if not isinstance(item, dict):
            continue
        counts["total"] += 1
        inst_type = str(item.get("instrument_type", "")).lower()
        asset_class = str(item.get("asset_class", "")).lower()
        if inst_type == "bist_equity":
            counts["bist_equity"] += 1
        elif inst_type == "us_equity":
            counts["us_equity"] += 1
        elif asset_class == "crypto" or "crypto" in inst_type:
            counts["crypto"] += 1
        elif asset_class == "commodity" or "commodity" in inst_type:
            counts["commodity"] += 1
        else:
            counts["other"] += 1

    return counts


def load_reports(primary_report_path: Path) -> list[dict[str, Any]]:
    if not primary_report_path.exists():
        raise SystemExit(f"FAIL-CLOSED: Report file not found: {primary_report_path}")

    primary_data = json.loads(primary_report_path.read_text(encoding="utf-8"))
    reports: list[dict[str, Any]] = [
        {
            "id": primary_report_path.stem,
            "filename": primary_report_path.name,
            "path": str(primary_report_path),
            "data": primary_data,
        }
    ]

    report_dir = primary_report_path.parent
    if report_dir.exists():
        for candidate in sorted(report_dir.glob("*.json")):
            if candidate.resolve() == primary_report_path.resolve():
                continue
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(data, dict) and isinstance(data.get("summaries_by_delay_minutes"), dict):
                reports.append(
                    {
                        "id": candidate.stem,
                        "filename": candidate.name,
                        "path": str(candidate),
                        "data": data,
                    }
                )

    return reports


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SG-ML-Otonom · Faz G Backtest Dashboard (Read-Only)</title>
<style>
  :root {
    --bg: #0b101b;
    --bg-elev: #121928;
    --bg-card: #161f32;
    --bg-card-hover: #1c2740;
    --border: #25324d;
    --text: #e6edf7;
    --muted: #8fa1be;
    --accent: #38bdf8;
    --accent-soft: rgba(56, 189, 248, 0.14);
    --green: #22c55e;
    --green-soft: rgba(34, 197, 94, 0.16);
    --red: #ef4444;
    --red-soft: rgba(239, 68, 68, 0.16);
    --amber: #f59e0b;
    --amber-soft: rgba(245, 158, 11, 0.16);
    --purple: #a78bfa;
    --radius: 12px;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    font-size: 14px;
    line-height: 1.45;
    -webkit-font-smoothing: antialiased;
  }
  .safety-banner {
    background: linear-gradient(90deg, #450a0a, #7f1d1d 50%, #450a0a);
    border-bottom: 1px solid #dc2626;
    color: #fecaca;
    padding: 10px 20px;
    text-align: center;
    font-weight: 700;
    font-family: var(--mono);
    font-size: 12.5px;
    letter-spacing: 0.04em;
    position: sticky;
    top: 0;
    z-index: 50;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
  }
  .safety-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #ef4444;
    box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.3);
    display: inline-block;
  }
  .container {
    max-width: 1440px;
    margin: 0 auto;
    padding: 20px 22px 48px;
  }
  .topbar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    margin-bottom: 20px;
  }
  .title-block h1 {
    margin: 0;
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }
  .subtitle {
    margin-top: 4px;
    color: var(--muted);
    font-size: 12.5px;
    font-family: var(--mono);
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
  }
  .controls-right {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  .pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 12px;
    font-family: var(--mono);
    color: var(--muted);
  }
  .pill strong { color: var(--text); }
  .pill.lock {
    border-color: rgba(245, 158, 11, 0.45);
    background: var(--amber-soft);
    color: #fde68a;
  }
  select.report-select {
    background: var(--bg-card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 10px;
    font-family: var(--mono);
    font-size: 12px;
    cursor: pointer;
  }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(5, minmax(190px, 1fr));
    gap: 14px;
    margin-bottom: 18px;
  }
  @media (max-width: 1180px) {
    .kpi-grid { grid-template-columns: repeat(3, minmax(180px, 1fr)); }
  }
  @media (max-width: 720px) {
    .kpi-grid { grid-template-columns: 1fr; }
  }
  .card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 15px 16px;
  }
  .kpi-label {
    font-size: 11.5px;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--muted);
    font-weight: 600;
  }
  .kpi-value {
    margin-top: 6px;
    font-size: 22px;
    font-weight: 700;
    font-family: var(--mono);
    letter-spacing: -0.02em;
  }
  .kpi-sub {
    margin-top: 6px;
    font-size: 12px;
    color: var(--muted);
    font-family: var(--mono);
  }
  .pos { color: var(--green); }
  .neg { color: var(--red); }
  .warn { color: var(--amber); }
  .accent { color: var(--accent); }
  .section {
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 18px;
    margin-bottom: 18px;
  }
  .section-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 14px;
  }
  .section-title {
    margin: 0;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }
  .section-note {
    font-size: 12px;
    color: var(--muted);
  }
  .delay-group {
    display: inline-flex;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 3px;
    gap: 4px;
  }
  .delay-btn {
    background: transparent;
    color: var(--muted);
    border: 0;
    border-radius: 7px;
    padding: 7px 14px;
    font-family: var(--mono);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.15s, color 0.15s;
  }
  .delay-btn:hover { color: var(--text); background: rgba(255, 255, 255, 0.04); }
  .delay-btn.active {
    background: var(--accent);
    color: #06131f;
  }
  .accept-layout {
    display: grid;
    grid-template-columns: 1.5fr 1fr;
    gap: 16px;
    align-items: center;
  }
  @media (max-width: 960px) {
    .accept-layout { grid-template-columns: 1fr; }
  }
  .stacked-bar {
    height: 22px;
    border-radius: 8px;
    overflow: hidden;
    display: flex;
    background: var(--bg);
    border: 1px solid var(--border);
  }
  .seg-acc { background: var(--green); }
  .seg-late { background: var(--amber); }
  .seg-inv { background: var(--red); }
  .accept-legend {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
    margin-top: 12px;
  }
  .legend-box {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 10px 12px;
  }
  .legend-head {
    display: flex;
    align-items: center;
    gap: 7px;
    font-size: 11.5px;
    color: var(--muted);
    font-family: var(--mono);
  }
  .swatch {
    width: 10px;
    height: 10px;
    border-radius: 3px;
    display: inline-block;
  }
  .legend-val {
    margin-top: 4px;
    font-family: var(--mono);
    font-size: 16px;
    font-weight: 700;
  }
  .mini-delays {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .mini-delay-row {
    display: grid;
    grid-template-columns: 56px 1fr 62px;
    align-items: center;
    gap: 10px;
    font-family: var(--mono);
    font-size: 12px;
    padding: 4px 8px;
    border-radius: 7px;
    cursor: pointer;
  }
  .mini-delay-row.active {
    background: var(--accent-soft);
    border: 1px solid rgba(56, 189, 248, 0.35);
  }
  .mini-bar {
    height: 10px;
    border-radius: 5px;
    overflow: hidden;
    display: flex;
    background: var(--bg);
  }
  .heatmap-wrap {
    overflow-x: auto;
  }
  table.heatmap {
    width: 100%;
    border-collapse: separate;
    border-spacing: 5px;
    min-width: 760px;
    font-family: var(--mono);
  }
  table.heatmap th {
    font-size: 12px;
    color: var(--muted);
    font-weight: 600;
    padding: 6px 8px;
    text-align: center;
  }
  table.heatmap th.row-head {
    text-align: left;
    color: var(--text);
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 8px 10px;
    white-space: nowrap;
  }
  table.heatmap td.hm-cell {
    border-radius: 8px;
    padding: 9px 6px;
    text-align: center;
    cursor: pointer;
    border: 1px solid rgba(255, 255, 255, 0.06);
    transition: transform 0.1s ease, border-color 0.15s ease;
    min-width: 92px;
  }
  table.heatmap td.hm-cell:hover {
    transform: translateY(-1px);
    border-color: var(--accent);
  }
  .hm-exp {
    font-size: 13px;
    font-weight: 700;
    display: block;
  }
  .hm-n {
    font-size: 11px;
    opacity: 0.85;
    display: block;
    margin-top: 2px;
  }
  .hm-empty {
    background: rgba(148, 163, 184, 0.06);
    color: var(--muted);
    cursor: default;
  }
  .filter-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
    margin-bottom: 12px;
  }
  .input {
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 7px 11px;
    font-size: 13px;
    font-family: var(--mono);
  }
  .input:focus {
    outline: none;
    border-color: var(--accent);
  }
  .input-search { width: 240px; }
  .input-num { width: 92px; }
  .btn-chip {
    background: var(--bg-card);
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 10px;
    font-family: var(--mono);
    font-size: 12px;
    cursor: pointer;
  }
  .btn-chip:hover, .btn-chip.active {
    color: var(--text);
    border-color: var(--accent);
    background: var(--accent-soft);
  }
  .table-wrap {
    overflow-x: auto;
    border: 1px solid var(--border);
    border-radius: 10px;
  }
  table.data-table {
    width: 100%;
    border-collapse: collapse;
    font-family: var(--mono);
    font-size: 12.5px;
    min-width: 860px;
  }
  table.data-table thead th {
    background: var(--bg-card);
    color: var(--muted);
    font-weight: 600;
    text-align: right;
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    cursor: pointer;
    user-select: none;
    white-space: nowrap;
  }
  table.data-table thead th:first-child { text-align: left; }
  table.data-table thead th:hover { color: var(--text); }
  table.data-table thead th.sorted { color: var(--accent); }
  table.data-table tbody td {
    padding: 9px 12px;
    border-bottom: 1px solid rgba(37, 50, 77, 0.6);
    text-align: right;
    white-space: nowrap;
  }
  table.data-table tbody td:first-child {
    text-align: left;
    font-weight: 600;
    color: var(--text);
  }
  table.data-table tbody tr:hover { background: rgba(56, 189, 248, 0.05); }
  .pair-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .pair-chip {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 10px;
    font-family: var(--mono);
    font-size: 12px;
    display: inline-flex;
    gap: 8px;
    align-items: center;
  }
  .pair-chip span.cnt {
    color: var(--accent);
    font-weight: 700;
  }
  .cost-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 18px;
  }
  .footer {
    margin-top: 24px;
    text-align: center;
    color: var(--muted);
    font-size: 12px;
    font-family: var(--mono);
  }
</style>
</head>
<body>
<div class="safety-banner">
  <span class="safety-dot"></span>
  <span>READ-ONLY / LIVE EXECUTION DISABLED (LiveExecutionDisabledError)</span>
</div>

<div class="container">
  <div class="topbar">
    <div class="title-block">
      <h1 id="dashTitle">SG-ML-Otonom · Backtest Dashboard</h1>
      <div class="subtitle" id="dashMeta"></div>
    </div>
    <div class="controls-right">
      <span class="pill lock" id="holdoutPill">Holdout Lock: &lt; 2026-05-01</span>
      <select id="reportSelect" class="report-select" style="display:none;" aria-label="Rapor Seçici"></select>
    </div>
  </div>

  <div class="cost-strip" id="costStrip"></div>

  <div class="kpi-grid" id="kpiGrid"></div>

  <div class="section">
    <div class="section-head">
      <div>
        <h2 class="section-title">Gecikme Seçici &amp; Sinyal Kabul Oranları</h2>
        <div class="section-note">Seçilen giriş gecikmesine göre kabul/ret dağılımı, ısı haritası ve detay tablosu anlık güncellenir.</div>
      </div>
      <div class="delay-group" id="delayButtons"></div>
    </div>
    <div class="accept-layout">
      <div>
        <div class="stacked-bar" id="stackedBar"></div>
        <div class="accept-legend" id="acceptLegend"></div>
      </div>
      <div class="mini-delays" id="miniDelays"></div>
    </div>
  </div>

  <div class="section">
    <div class="section-head">
      <div>
        <h2 class="section-title">Strateji &times; Çıkış Isı Haritası (Expectancy Net-R)</h2>
        <div class="section-note">Yeşil: pozitif net beklenti &middot; Kırmızı: negatif net beklenti &middot; Hücreye tıklayarak tabloyu filtreleyin.</div>
      </div>
      <span class="pill" id="heatmapDelayTag">Gecikme: -</span>
    </div>
    <div class="heatmap-wrap" id="heatmapWrap"></div>
  </div>

  <div class="section">
    <div class="section-head">
      <div>
        <h2 class="section-title">Strateji &amp; Çıkış Detay Tablosu</h2>
        <div class="section-note" id="tableCountNote">0 satır</div>
      </div>
      <button type="button" class="btn-chip" id="resetFiltersBtn">Filtreleri Sıfırla</button>
    </div>
    <div class="filter-bar">
      <input type="text" id="searchInput" class="input input-search" placeholder="Strateji veya çıkış ara (ör. S01A, EX-C)...">
      <label class="pill" for="minTradesInput">
        Min İşlem:
        <input type="number" id="minTradesInput" class="input input-num" min="0" step="1" value="0">
      </label>
      <button type="button" class="btn-chip" data-min="0">Tümü</button>
      <button type="button" class="btn-chip" data-min="20">&gt;= 20</button>
      <button type="button" class="btn-chip" data-min="50">&gt;= 50</button>
      <button type="button" class="btn-chip" data-min="100">&gt;= 100</button>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th data-col="pair">Strateji | Çıkış</th>
            <th data-col="n_closed">İşlem</th>
            <th data-col="win_rate">Win Rate</th>
            <th data-col="gross_r_sum">Gross R</th>
            <th data-col="cost_drag_r">Cost Drag R</th>
            <th data-col="net_r_sum">Net R</th>
            <th data-col="expectancy_net_r">Expectancy</th>
            <th data-col="profit_factor_net">PF</th>
            <th data-col="max_drawdown_r">Max DD R</th>
          </tr>
        </thead>
        <tbody id="detailTableBody"></tbody>
      </table>
    </div>
  </div>

  <div class="section">
    <div class="section-head">
      <h2 class="section-title">ENTRY_READY Sinyal Dağılımı (Strateji | Zaman Dilimi)</h2>
      <span class="section-note" id="signalTotalNote"></span>
    </div>
    <div class="pair-chips" id="signalPairs"></div>
  </div>

  <div class="footer" id="footerInfo"></div>
</div>

<script>
(function() {
  const PAYLOAD = __DASHBOARD_PAYLOAD__;
  const state = {
    reportIdx: 0,
    delay: null,
    search: "",
    minTrades: 0,
    sortCol: "net_r_sum",
    sortDir: "desc"
  };

  const els = {
    dashTitle: document.getElementById("dashTitle"),
    dashMeta: document.getElementById("dashMeta"),
    holdoutPill: document.getElementById("holdoutPill"),
    reportSelect: document.getElementById("reportSelect"),
    costStrip: document.getElementById("costStrip"),
    kpiGrid: document.getElementById("kpiGrid"),
    delayButtons: document.getElementById("delayButtons"),
    stackedBar: document.getElementById("stackedBar"),
    acceptLegend: document.getElementById("acceptLegend"),
    miniDelays: document.getElementById("miniDelays"),
    heatmapDelayTag: document.getElementById("heatmapDelayTag"),
    heatmapWrap: document.getElementById("heatmapWrap"),
    tableCountNote: document.getElementById("tableCountNote"),
    searchInput: document.getElementById("searchInput"),
    minTradesInput: document.getElementById("minTradesInput"),
    resetFiltersBtn: document.getElementById("resetFiltersBtn"),
    detailTableBody: document.getElementById("detailTableBody"),
    signalPairs: document.getElementById("signalPairs"),
    signalTotalNote: document.getElementById("signalTotalNote"),
    footerInfo: document.getElementById("footerInfo")
  };

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtInt(n) {
    if (n == null || !isFinite(n)) return "-";
    return Math.round(n).toLocaleString("tr-TR");
  }

  function fmtNum(n, digits) {
    if (n == null || !isFinite(n)) return "-";
    return Number(n).toFixed(digits);
  }

  function fmtSignedR(n, digits) {
    if (n == null || !isFinite(n)) return "-";
    const num = Number(n);
    const sign = num > 0 ? "+" : "";
    return sign + num.toFixed(digits) + "R";
  }

  function fmtPct(ratio, digits) {
    if (ratio == null || !isFinite(ratio)) return "-";
    const val = ratio <= 1 ? ratio * 100 : ratio;
    return val.toFixed(digits) + "%";
  }

  function currentReportObj() {
    return PAYLOAD.reports[state.reportIdx] || PAYLOAD.reports[0];
  }

  function getDelays(report) {
    const s1 = Object.keys(report.summaries_by_delay_minutes || {});
    const s2 = Object.keys(report.delay_acceptance_stats || {});
    const merged = Array.from(new Set(s1.concat(s2)));
    merged.sort((a, b) => Number(a) - Number(b));
    return merged;
  }

  function getRowsForDelay(report, delay) {
    const bucket = (report.summaries_by_delay_minutes || {})[delay] || {};
    return Object.keys(bucket).map((pair) => {
      const m = bucket[pair] || {};
      const parts = pair.split("|");
      return {
        pair: pair,
        strategy: parts[0] || pair,
        exit: parts[1] || "-",
        n_closed: Number(m.n_closed || 0),
        win_rate: m.win_rate == null ? null : Number(m.win_rate),
        gross_r_sum: m.gross_r_sum == null ? null : Number(m.gross_r_sum),
        cost_drag_r: m.cost_drag_r == null ? null : Number(m.cost_drag_r),
        net_r_sum: m.net_r_sum == null ? null : Number(m.net_r_sum),
        expectancy_net_r: m.expectancy_net_r == null ? null : Number(m.expectancy_net_r),
        profit_factor_net: m.profit_factor_net == null ? null : Number(m.profit_factor_net),
        max_drawdown_r: m.max_drawdown_r == null ? null : Number(m.max_drawdown_r)
      };
    });
  }

  function heatColor(exp, maxAbs) {
    if (exp == null || !isFinite(exp)) return "rgba(148,163,184,0.08)";
    const scale = Math.min(1, Math.abs(exp) / Math.max(maxAbs, 0.15));
    const alpha = 0.14 + scale * 0.56;
    if (exp > 0) return "rgba(34, 197, 94, " + alpha.toFixed(3) + ")";
    if (exp < 0) return "rgba(239, 68, 68, " + alpha.toFixed(3) + ")";
    return "rgba(148, 163, 184, 0.12)";
  }

  function renderReportSelector() {
    if (PAYLOAD.reports.length <= 1) {
      els.reportSelect.style.display = "none";
      return;
    }
    els.reportSelect.style.display = "inline-block";
    els.reportSelect.innerHTML = PAYLOAD.reports.map((r, idx) => (
      '<option value="' + idx + '"' + (idx === state.reportIdx ? " selected" : "") + '>' + esc(r.filename) + '</option>'
    )).join("");
  }

  function renderHeaderAndCost(report, reportObj) {
    const phase = report.phase || reportObj.id;
    els.dashTitle.textContent = "SG-ML-Otonom · " + phase;
    els.dashMeta.innerHTML = [
      "<span>Rapor: <strong>" + esc(reportObj.filename) + "</strong></span>",
      "<span>Üretim UTC: " + esc(report.generated_at_utc || "-") + "</span>",
      "<span>Süre: " + fmtNum(report.elapsed_seconds, 2) + " sn</span>",
      "<span>İşlenen Enstrüman: " + fmtInt(report.coins_processed) + "</span>"
    ].join("");

    const cutoff = report.holdout_lock_cutoff_utc || "2026-05-01T00:00:00Z";
    els.holdoutPill.textContent = "Holdout Lock: < " + cutoff.slice(0, 10);

    const cp = report.cost_profile || {};
    els.costStrip.innerHTML = [
      '<span class="pill">Fee/Side: <strong>' + fmtNum(cp.fee_bps_per_side, 2) + ' bps</strong></span>',
      '<span class="pill">Entry Slip: <strong>' + fmtNum(cp.entry_slip_bps, 2) + ' bps</strong></span>',
      '<span class="pill">Exit Slip: <strong>' + fmtNum(cp.exit_slip_bps, 2) + ' bps</strong></span>',
      '<span class="pill">Stop Slip: <strong>' + fmtNum(cp.stop_slip_bps, 2) + ' bps</strong></span>'
    ].join("");
  }

  function renderKpis(report, rows) {
    const cutoff = (report.holdout_lock_cutoff_utc || "2026-05-01").slice(0, 10);
    const dir = report.direction_counts || {};
    const nLong = Number(dir.long || 0);
    const nShort = Number(dir.short || 0);
    const pairCounts = Object.values(report.signal_counts_by_pair || {});
    const totalSignals = pairCounts.length
      ? pairCounts.reduce((acc, v) => acc + Number(v || 0), 0)
      : (nLong + nShort);
    const dirTotal = nLong + nShort;
    const longPct = dirTotal > 0 ? ((nLong / dirTotal) * 100).toFixed(1) : "0.0";
    const shortPct = dirTotal > 0 ? ((nShort / dirTotal) * 100).toFixed(1) : "0.0";

    const validRows = rows.filter((r) => r.net_r_sum != null && r.n_closed > 0);
    validRows.sort((a, b) => b.net_r_sum - a.net_r_sum);
    const best = validRows[0] || null;

    const u = PAYLOAD.universe || {};
    const uTotal = u.total || 0;
    const uBreakdown = "BIST " + (u.bist_equity || 0) + " / ABD " + (u.us_equity || 0) +
      " / Kripto " + (u.crypto || 0) + " / Emtia " + (u.commodity || 0);

    els.kpiGrid.innerHTML = [
      '<div class="card">' +
        '<div class="kpi-label">Holdout Kilidi</div>' +
        '<div class="kpi-value warn">&lt; ' + esc(cutoff) + '</div>' +
        '<div class="kpi-sub">Cutoff: ' + esc(report.holdout_lock_cutoff_utc || "-") + '</div>' +
      '</div>',
      '<div class="card">' +
        '<div class="kpi-label">Toplam Taranan Bar</div>' +
        '<div class="kpi-value accent">' + fmtInt(report.total_bars_scanned) + '</div>' +
        '<div class="kpi-sub">Enstrüman: ' + fmtInt(report.coins_processed) + ' &middot; ' + fmtNum(report.elapsed_seconds, 1) + ' sn</div>' +
      '</div>',
      '<div class="card">' +
        '<div class="kpi-label">Toplam ENTRY_READY Sinyali</div>' +
        '<div class="kpi-value">' + fmtInt(totalSignals) + '</div>' +
        '<div class="kpi-sub">Long ' + fmtInt(nLong) + ' (' + longPct + '%) &middot; Short ' + fmtInt(nShort) + ' (' + shortPct + '%)</div>' +
      '</div>',
      '<div class="card">' +
        '<div class="kpi-label">En Yüksek Net-R (' + esc(state.delay) + ' dk)</div>' +
        '<div class="kpi-value ' + (best && best.net_r_sum >= 0 ? "pos" : "neg") + '">' +
          (best ? fmtSignedR(best.net_r_sum, 2) : "-") +
        '</div>' +
        '<div class="kpi-sub">' +
          (best ? esc(best.pair) + ' &middot; Exp ' + fmtSignedR(best.expectancy_net_r, 3) + ' &middot; n=' + fmtInt(best.n_closed) : "Veri yok") +
        '</div>' +
      '</div>',
      '<div class="card">' +
        '<div class="kpi-label">Evren Dağılımı (' + fmtInt(uTotal) + ' Enstrüman)</div>' +
        '<div class="kpi-value">' + fmtInt(uTotal) + '</div>' +
        '<div class="kpi-sub">' + esc(uBreakdown) + '</div>' +
      '</div>'
    ].join("");
  }

  function renderDelayAndAcceptance(report, delays) {
    els.delayButtons.innerHTML = delays.map((d) => (
      '<button type="button" class="delay-btn' + (d === state.delay ? " active" : "") + '" data-delay="' + esc(d) + '">' + esc(d) + ' dk</button>'
    )).join("");

    const statsMap = report.delay_acceptance_stats || {};
    const cur = statsMap[state.delay] || {};
    const acc = Number(cur.ACCEPTED || 0);
    const late = Number(cur.LATE_ENTRY_REJECTED || 0);
    const inv = Number(cur.INVALIDATED_STOP_BROKEN || 0);
    const tot = acc + late + inv;
    const pAcc = tot > 0 ? (acc / tot) * 100 : 0;
    const pLate = tot > 0 ? (late / tot) * 100 : 0;
    const pInv = tot > 0 ? (inv / tot) * 100 : 0;

    els.stackedBar.innerHTML =
      '<div class="seg-acc" style="width:' + pAcc.toFixed(2) + '%" title="ACCEPTED: ' + pAcc.toFixed(1) + '%"></div>' +
      '<div class="seg-late" style="width:' + pLate.toFixed(2) + '%" title="LATE_ENTRY_REJECTED: ' + pLate.toFixed(1) + '%"></div>' +
      '<div class="seg-inv" style="width:' + pInv.toFixed(2) + '%" title="INVALIDATED_STOP_BROKEN: ' + pInv.toFixed(1) + '%"></div>';

    els.acceptLegend.innerHTML = [
      '<div class="legend-box"><div class="legend-head"><span class="swatch seg-acc"></span>ACCEPTED</div><div class="legend-val pos">' + fmtInt(acc) + ' <span style="font-size:12px;color:var(--muted)">(' + pAcc.toFixed(1) + '%)</span></div></div>',
      '<div class="legend-box"><div class="legend-head"><span class="swatch seg-late"></span>LATE_ENTRY_REJECTED</div><div class="legend-val warn">' + fmtInt(late) + ' <span style="font-size:12px;color:var(--muted)">(' + pLate.toFixed(1) + '%)</span></div></div>',
      '<div class="legend-box"><div class="legend-head"><span class="swatch seg-inv"></span>INVALIDATED_STOP_BROKEN</div><div class="legend-val neg">' + fmtInt(inv) + ' <span style="font-size:12px;color:var(--muted)">(' + pInv.toFixed(1) + '%)</span></div></div>'
    ].join("");

    els.miniDelays.innerHTML = delays.map((d) => {
      const s = statsMap[d] || {};
      const a = Number(s.ACCEPTED || 0);
      const l = Number(s.LATE_ENTRY_REJECTED || 0);
      const iv = Number(s.INVALIDATED_STOP_BROKEN || 0);
      const t = a + l + iv;
      const pa = t > 0 ? (a / t) * 100 : 0;
      const pl = t > 0 ? (l / t) * 100 : 0;
      const pi = t > 0 ? (iv / t) * 100 : 0;
      return (
        '<div class="mini-delay-row' + (d === state.delay ? " active" : "") + '" data-delay="' + esc(d) + '">' +
          '<span>' + esc(d) + ' dk</span>' +
          '<div class="mini-bar">' +
            '<div class="seg-acc" style="width:' + pa.toFixed(2) + '%"></div>' +
            '<div class="seg-late" style="width:' + pl.toFixed(2) + '%"></div>' +
            '<div class="seg-inv" style="width:' + pi.toFixed(2) + '%"></div>' +
          '</div>' +
          '<span style="text-align:right;color:var(--green)">' + pa.toFixed(1) + '%</span>' +
        '</div>'
      );
    }).join("");
  }

  function renderHeatmap(rows) {
    els.heatmapDelayTag.textContent = "Gecikme: " + state.delay + " dk";
    const strategies = Array.from(new Set(rows.map((r) => r.strategy))).sort();
    const exits = Array.from(new Set(rows.map((r) => r.exit))).sort();
    const lookup = {};
    let maxAbs = 0.05;
    rows.forEach((r) => {
      lookup[r.strategy + "|" + r.exit] = r;
      if (r.expectancy_net_r != null && isFinite(r.expectancy_net_r)) {
        maxAbs = Math.max(maxAbs, Math.abs(r.expectancy_net_r));
      }
    });

    if (!strategies.length || !exits.length) {
      els.heatmapWrap.innerHTML = '<div class="section-note">Bu gecikme için özet veri bulunamadı.</div>';
      return;
    }

    let html = '<table class="heatmap"><thead><tr><th>Strateji \\ Çıkış</th>';
    exits.forEach((ex) => { html += '<th>' + esc(ex) + '</th>'; });
    html += '</tr></thead><tbody>';

    strategies.forEach((st) => {
      html += '<tr><th class="row-head">' + esc(st) + '</th>';
      exits.forEach((ex) => {
        const key = st + "|" + ex;
        const r = lookup[key];
        if (!r) {
          html += '<td class="hm-cell hm-empty"><span class="hm-exp">-</span><span class="hm-n">n=0</span></td>';
          return;
        }
        const bg = heatColor(r.expectancy_net_r, maxAbs);
        const tip = key +
          " | Net R: " + fmtSignedR(r.net_r_sum, 2) +
          " | Exp: " + fmtSignedR(r.expectancy_net_r, 3) +
          " | PF: " + fmtNum(r.profit_factor_net, 2) +
          " | Win: " + fmtPct(r.win_rate, 1) +
          " | MaxDD: " + fmtNum(r.max_drawdown_r, 2) + "R" +
          " | n=" + fmtInt(r.n_closed);
        html += '<td class="hm-cell" style="background:' + bg + '" data-pair="' + esc(key) + '" title="' + esc(tip) + '">' +
          '<span class="hm-exp">' + fmtSignedR(r.expectancy_net_r, 3) + '</span>' +
          '<span class="hm-n">n=' + fmtInt(r.n_closed) + '</span>' +
        '</td>';
      });
      html += '</tr>';
    });

    html += '</tbody></table>';
    els.heatmapWrap.innerHTML = html;
  }

  function renderTable(rows) {
    const q = state.search.trim().toLowerCase();
    const minT = Math.max(0, Number(state.minTrades || 0));

    let filtered = rows.filter((r) => {
      if (r.n_closed < minT) return false;
      if (q && r.pair.toLowerCase().indexOf(q) === -1) return false;
      return true;
    });

    const col = state.sortCol;
    const mult = state.sortDir === "asc" ? 1 : -1;
    filtered.sort((a, b) => {
      const va = a[col];
      const vb = b[col];
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      if (typeof va === "string") return va.localeCompare(vb) * mult;
      return (va - vb) * mult;
    });

    document.querySelectorAll("table.data-table thead th").forEach((th) => {
      const c = th.getAttribute("data-col");
      th.classList.toggle("sorted", c === col);
      const base = th.getAttribute("data-label") || th.textContent.replace(/[▲▼]/g, "").trim();
      th.setAttribute("data-label", base);
      th.textContent = c === col ? base + (state.sortDir === "asc" ? " ▲" : " ▼") : base;
    });

    els.tableCountNote.textContent = filtered.length + " / " + rows.length + " çift gösteriliyor (" + state.delay + " dk gecikme)";

    if (!filtered.length) {
      els.detailTableBody.innerHTML = '<tr><td colspan="9" style="text-align:center;color:var(--muted);padding:18px;">Filtreye uyan kayıt bulunamadı.</td></tr>';
      return;
    }

    els.detailTableBody.innerHTML = filtered.map((r) => {
      const netCls = r.net_r_sum != null && r.net_r_sum >= 0 ? "pos" : "neg";
      const expCls = r.expectancy_net_r != null && r.expectancy_net_r >= 0 ? "pos" : "neg";
      const pfCls = r.profit_factor_net != null && r.profit_factor_net >= 1 ? "pos" : "neg";
      return (
        '<tr>' +
          '<td>' + esc(r.pair) + '</td>' +
          '<td>' + fmtInt(r.n_closed) + '</td>' +
          '<td>' + fmtPct(r.win_rate, 1) + '</td>' +
          '<td>' + fmtSignedR(r.gross_r_sum, 2) + '</td>' +
          '<td class="warn">' + fmtNum(r.cost_drag_r, 2) + 'R</td>' +
          '<td class="' + netCls + '">' + fmtSignedR(r.net_r_sum, 2) + '</td>' +
          '<td class="' + expCls + '">' + fmtSignedR(r.expectancy_net_r, 3) + '</td>' +
          '<td class="' + pfCls + '">' + fmtNum(r.profit_factor_net, 2) + '</td>' +
          '<td class="neg">' + fmtNum(r.max_drawdown_r, 2) + 'R</td>' +
        '</tr>'
      );
    }).join("");
  }

  function renderSignalPairs(report) {
    const map = report.signal_counts_by_pair || {};
    const keys = Object.keys(map).sort();
    const total = keys.reduce((acc, k) => acc + Number(map[k] || 0), 0);
    els.signalTotalNote.textContent = "Toplam: " + fmtInt(total) + " sinyal";
    els.signalPairs.innerHTML = keys.map((k) => (
      '<div class="pair-chip"><span>' + esc(k) + '</span><span class="cnt">' + fmtInt(map[k]) + '</span></div>'
    )).join("");
  }

  function renderAll() {
    const reportObj = currentReportObj();
    const report = reportObj.data || {};
    const delays = getDelays(report);
    if (!state.delay || delays.indexOf(state.delay) === -1) {
      state.delay = delays[0] || "5";
    }
    const rows = getRowsForDelay(report, state.delay);

    renderReportSelector();
    renderHeaderAndCost(report, reportObj);
    renderKpis(report, rows);
    renderDelayAndAcceptance(report, delays);
    renderHeatmap(rows);
    renderTable(rows);
    renderSignalPairs(report);

    document.querySelectorAll("[data-min]").forEach((btn) => {
      btn.classList.toggle("active", Number(btn.getAttribute("data-min")) === Number(state.minTrades));
    });

    els.footerInfo.textContent = "SG-ML-Otonom · Offline Read-Only Dashboard · Built " + PAYLOAD.built_at_utc;
  }

  els.reportSelect.addEventListener("change", (e) => {
    state.reportIdx = Number(e.target.value) || 0;
    state.delay = null;
    renderAll();
  });

  els.delayButtons.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-delay]");
    if (!btn) return;
    state.delay = btn.getAttribute("data-delay");
    renderAll();
  });

  els.miniDelays.addEventListener("click", (e) => {
    const row = e.target.closest("[data-delay]");
    if (!row) return;
    state.delay = row.getAttribute("data-delay");
    renderAll();
  });

  els.heatmapWrap.addEventListener("click", (e) => {
    const cell = e.target.closest("td.hm-cell[data-pair]");
    if (!cell) return;
    const pair = cell.getAttribute("data-pair");
    state.search = state.search === pair ? "" : pair;
    els.searchInput.value = state.search;
    renderAll();
  });

  els.searchInput.addEventListener("input", (e) => {
    state.search = e.target.value || "";
    renderAll();
  });

  els.minTradesInput.addEventListener("input", (e) => {
    state.minTrades = Math.max(0, Number(e.target.value || 0));
    renderAll();
  });

  document.querySelectorAll("[data-min]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.minTrades = Number(btn.getAttribute("data-min")) || 0;
      els.minTradesInput.value = String(state.minTrades);
      renderAll();
    });
  });

  els.resetFiltersBtn.addEventListener("click", () => {
    state.search = "";
    state.minTrades = 0;
    els.searchInput.value = "";
    els.minTradesInput.value = "0";
    renderAll();
  });

  document.querySelectorAll("table.data-table thead th[data-col]").forEach((th) => {
    th.addEventListener("click", () => {
      const col = th.getAttribute("data-col");
      if (state.sortCol === col) {
        state.sortDir = state.sortDir === "desc" ? "asc" : "desc";
      } else {
        state.sortCol = col;
        state.sortDir = col === "pair" ? "asc" : "desc";
      }
      renderAll();
    });
  });

  renderAll();
})();
</script>
</body>
</html>
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build offline single-file read-only HTML dashboard for Faz G."
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    reports = load_reports(args.report)
    universe_summary = load_universe_summary(args.universe)

    payload = {
        "built_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "universe": universe_summary,
        "reports": reports,
    }

    html_output = HTML_TEMPLATE.replace("__DASHBOARD_PAYLOAD__", _safe_json_for_script(payload))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_output, encoding="utf-8")
    print(f"Dashboard written to {args.out} ({len(reports)} report(s), {universe_summary['total']} instruments)")


if __name__ == "__main__":
    main()
