"""Agent 7 — Interactief Portfolio Dashboard
Bouwt een volledig interactief HTML-dashboard met Chart.js grafieken.
Tabs: Overzicht | Grafieken | Thesis | Earnings | Peers | Waardering |
      Correlaties | Scenario's | Benchmark | Dividenden | Fiscaal | Journaal | Nieuws
Output: output/dashboard.html
"""
import json
import logging
from datetime import datetime, timezone, date
from pathlib import Path

try:
    from config import POSITIONS, PRICE_TARGETS, SECTOR_MAP, DATA_DIR, OUTPUT_DIR, OWNER_NAME
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, PRICE_TARGETS, SECTOR_MAP, DATA_DIR, OUTPUT_DIR, OWNER_NAME

logger = logging.getLogger(__name__)

HISTORY_FILE = DATA_DIR / "portfolio_history.json"
JOURNAL_FILE = DATA_DIR / "journal.json"

# Protanopia-veilig kleurenpalet per ticker
TICKER_COLORS = {
    "NVDA":     "#378ADD",
    "TSM":      "#FAC775",
    "MU":       "#85B7EB",
    "ISRG":     "#F7A35C",
    "APH":      "#B5D4F4",
    "V":        "#FCBB69",
    "ASRNL.AS": "#8FBCDD",
    "CW":       "#D3A97A",
}


# ── Helpers ───────────────────────────────────────────────────────────────

def _load_json(path: Path) -> dict | None:
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


# ── Geschiedenis bijwerken ────────────────────────────────────────────────

def update_history(snapshot: dict) -> dict:
    if HISTORY_FILE.exists():
        with open(HISTORY_FILE, encoding="utf-8") as f:
            history = json.load(f)
    else:
        history = {"entries": []}

    today   = date.today().isoformat()
    entries = history.get("entries", [])
    entries = [e for e in entries if e.get("date") != today]

    positions = snapshot.get("positions", {})
    macro     = snapshot.get("macro", {})
    summary   = snapshot.get("summary", {})
    eurusd    = macro.get("EUR/USD", {}).get("value", 1.10)

    entry = {
        "date":      today,
        "total_eur": summary.get("total_value_eur"),
        "gain_pct":  summary.get("total_gain_pct"),
        "eurusd":    eurusd,
        "vix":       macro.get("VIX", {}).get("value"),
        "sp500":     macro.get("S&P 500", {}).get("value"),
        "positions": {
            t: {
                "price":      p.get("price"),
                "day_change": p.get("day_change_pct"),
                "gain_pct":   p.get("gain_pct"),
            }
            for t, p in positions.items() if "price" in p
        },
    }

    entries.append(entry)
    entries = sorted(entries, key=lambda x: x["date"])[-90:]
    history["entries"] = entries

    DATA_DIR.mkdir(exist_ok=True)
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)

    logger.info(f"Geschiedenis bijgewerkt — {len(entries)} datapunten")
    return history


# ── Chart.js helpers ──────────────────────────────────────────────────────

def build_portfolio_chart_data(entries: list) -> dict:
    labels    = [e["date"] for e in entries]
    values    = [e.get("total_eur") for e in entries]
    gain_pcts = [e.get("gain_pct") for e in entries]
    return {"labels": labels, "values": values, "gain_pcts": gain_pcts}


def build_position_chart_data(entries: list, ticker: str) -> dict:
    labels = [e["date"] for e in entries]
    gains  = [e.get("positions", {}).get(ticker, {}).get("gain_pct") for e in entries]
    return {"labels": labels, "gains": gains}


# ── CSS ───────────────────────────────────────────────────────────────────

DASHBOARD_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       background: #0e0f16; color: #e0e0e0; font-size: 14px; }
.topbar { background: #12131a; border-bottom: 1px solid #1e2028;
          padding: 0.85rem 1.5rem; display: flex; justify-content: space-between;
          align-items: center; position: sticky; top: 0; z-index: 100; }
.topbar h1 { font-size: 1.2rem; font-weight: 800; color: #fff; }
.topbar-meta { font-size: 0.78rem; color: #666; }
.tabs { display: flex; gap: 0; background: #12131a; overflow-x: auto;
        border-bottom: 1px solid #1e2028; padding: 0 1.5rem;
        scrollbar-width: none; white-space: nowrap; }
.tabs::-webkit-scrollbar { display: none; }
.tab { padding: 0.6rem 1rem; cursor: pointer; border-bottom: 3px solid transparent;
       font-size: 0.82rem; color: #888; transition: all 0.15s; flex-shrink: 0; }
.tab:hover { color: #ccc; }
.tab.active { color: #B5D4F4; border-bottom-color: #378ADD; font-weight: 600; }
.content { padding: 1.5rem; max-width: 1400px; margin: 0 auto; }
.panel { display: none; }
.panel.active { display: block; }
.kpi-grid { display: flex; flex-wrap: wrap; gap: 0.75rem; margin-bottom: 1.5rem; }
.kpi { background: #1a1b24; border-radius: 10px; padding: 1rem 1.25rem; flex: 1; min-width: 140px; }
.kpi-label { font-size: 0.7rem; color: #666; text-transform: uppercase; letter-spacing: 0.06em; }
.kpi-value { font-size: 1.4rem; font-weight: 800; margin: 4px 0 2px; }
.kpi-sub   { font-size: 0.78rem; color: #888; }
.charts-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1.5rem; }
.chart-card { background: #1a1b24; border-radius: 10px; padding: 1.25rem; }
.chart-title { font-size: 0.78rem; color: #888; text-transform: uppercase;
               letter-spacing: 0.06em; margin-bottom: 0.75rem; }
canvas { width: 100% !important; }
.positions-table { width: 100%; border-collapse: collapse; }
.positions-table thead th { background: #1a1b24; padding: 0.5rem 0.75rem;
  font-size: 0.72rem; color: #666; text-transform: uppercase; text-align: left; }
.positions-table tbody tr { border-bottom: 1px solid #1a1b24; }
.positions-table tbody tr:hover { background: #1a1b24; }
.positions-table tbody td { padding: 0.6rem 0.75rem; }
.thesis-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 0.75rem; }
.thesis-card { border-radius: 10px; padding: 1rem; }
.thesis-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 0.4rem; }
.thesis-ticker { font-weight: 800; font-size: 1.05rem; }
.thesis-name   { color: #888; font-size: 0.8rem; margin-left: 6px; }
.thesis-score  { font-size: 1.8rem; font-weight: 800; }
.thesis-verdict { font-size: 0.8rem; margin-bottom: 0.75rem; }
.checks-container { border-top: 1px solid rgba(255,255,255,0.05); padding-top: 0.5rem; }
.check-row { font-size: 0.82rem; padding: 2px 0; display: flex; justify-content: space-between; }
.upside-row { margin-top: 0.6rem; display: flex; gap: 6px; flex-wrap: wrap; }
.upside-badge { font-size: 0.78rem; background: rgba(255,255,255,0.06);
                padding: 2px 7px; border-radius: 4px; font-weight: 600; }
.earnings-timeline { display: flex; flex-direction: column; gap: 0.5rem; margin-bottom: 1rem; }
.earnings-item { border-radius: 8px; padding: 0.75rem 1rem; }
.earnings-meta { display: flex; gap: 1.5rem; font-size: 0.82rem; color: #aaa; margin-top: 0.4rem; }
.beat-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
.beat-table th { background: #1a1b24; padding: 0.4rem 0.75rem; text-align: left;
                 font-size: 0.72rem; color: #666; text-transform: uppercase; }
.beat-table td { padding: 0.5rem 0.75rem; border-bottom: 1px solid #1a1b24; }
.section-title { font-size: 0.9rem; font-weight: 700; color: #B5D4F4;
                 text-transform: uppercase; letter-spacing: 0.06em;
                 margin: 1.5rem 0 0.75rem; border-bottom: 1px solid #1e2028; padding-bottom: 0.4rem; }
.section-title:first-child { margin-top: 0; }
.banner { border-radius: 8px; padding: 0.65rem 1rem; margin-bottom: 1rem; font-size: 0.85rem; }
.banner-warn { background: #2d1a08; border-left: 4px solid #FAC775; color: #FAC775; }
.banner-info { background: #0d1f35; border-left: 4px solid #378ADD; color: #B5D4F4; }
.banner-alert { background: #2d0f0f; border-left: 4px solid #F7C1C1; color: #F7C1C1; }
/* Benchmark tab */
.alpha-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 0.75rem; margin-bottom: 1rem; }
.alpha-card { background: #1a1b24; border-radius: 10px; padding: 0.75rem 1rem; }
/* Attribution */
.attr-bar-wrap { background: #12131a; border-radius: 4px; height: 18px; overflow: hidden; position: relative; }
.attr-bar { height: 100%; border-radius: 4px; transition: width 0.3s; }
/* Dividend */
.div-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 0.75rem; }
.div-card { background: #1a1b24; border-radius: 10px; padding: 1rem; }
/* Fiscaal */
.tax-card { background: #1a1b24; border-radius: 10px; padding: 1.25rem; margin-bottom: 1rem; }
.rebalance-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
.rebalance-table th { background: #1a1b24; padding: 0.4rem 0.75rem; font-size: 0.72rem;
                      color: #666; text-transform: uppercase; text-align: left; }
.rebalance-table td { padding: 0.55rem 0.75rem; border-bottom: 1px solid #12131a; }
/* Journaal */
.journal-entry { background: #1a1b24; border-radius: 8px; padding: 0.75rem 1rem; margin-bottom: 0.5rem; }
.journal-date { font-size: 0.72rem; color: #666; }
.journal-text { margin-top: 0.25rem; font-size: 0.88rem; color: #e0e0e0; }
/* Nieuws */
.news-ticker-block { margin-bottom: 1.25rem; }
.news-ticker-label { font-size: 0.78rem; color: #666; text-transform: uppercase;
                     letter-spacing: 0.06em; margin-bottom: 0.4rem; }
.news-item { background: #1a1b24; border-radius: 6px; padding: 0.6rem 0.85rem;
             margin-bottom: 0.3rem; }
.news-title { font-size: 0.85rem; color: #e0e0e0; }
.news-meta  { font-size: 0.75rem; color: #555; margin-top: 2px; }
/* Tab groepen */
.tab-groups { display: flex; gap: 0; background: #12131a;
              border-bottom: 1px solid #2a2b38; padding: 0 1.5rem; }
.tab-group { padding: 0.45rem 1.1rem; cursor: pointer; font-size: 0.75rem;
             color: #555; text-transform: uppercase; letter-spacing: 0.08em;
             border-bottom: 2px solid transparent; transition: all 0.15s;
             font-weight: 600; }
.tab-group:hover { color: #888; }
.tab-group.active { color: #85B7EB; border-bottom-color: #85B7EB; }
/* Freshness balk */
.freshness-bar { padding: 5px 1.5rem; font-size: 0.75rem; font-weight: 500; }
.freshness-ok   { background: #0a1a0a; color: #4a8; border-bottom: 1px solid #152315; }
.freshness-warn { background: #1e1a08; color: #FAC775; border-bottom: 1px solid #2d2308; }
.freshness-err  { background: #1e0808; color: #F7C1C1; border-bottom: 1px solid #2d1010; }
/* Positie-notitie kaartjes */
.note-card { background: #1a1a0e; border: 1px solid #2a2a14; border-radius: 8px;
             padding: 0.85rem; }
.note-ticker { font-weight: 700; font-size: 0.85rem; color: #FAC775; margin-bottom: 0.3rem; }
.note-text { font-size: 0.82rem; color: #ccc; line-height: 1.5; }
.note-updated { font-size: 0.7rem; color: #444; margin-top: 0.4rem; }
/* Card */
.card { background: #1a1b24; border-radius: 10px; }
@media (max-width: 800px) {
  .charts-grid { grid-template-columns: 1fr; }
  .thesis-grid { grid-template-columns: 1fr; }
  .alpha-grid  { grid-template-columns: 1fr 1fr; }
  .div-grid    { grid-template-columns: 1fr; }
}
"""


# ── Tab: Thesis Thermometer ───────────────────────────────────────────────

def thesis_section_html(thesis_data: dict | None) -> str:
    if not thesis_data:
        return '<div class="banner banner-info">Thesis data niet beschikbaar. Voer <code>py main.py thesis</code> uit.</div>'

    cards = ""
    for ticker, data in thesis_data.get("scores", {}).items():
        if "error" in data:
            continue
        s     = data.get("scoring", {})
        score = s.get("score", 0)
        name  = data.get("name", ticker)
        if score is None:
            continue

        if score >= 75:   score_color, bg = "#378ADD", "#0d1f35"
        elif score >= 50: score_color, bg = "#FAC775", "#2d2208"
        else:             score_color, bg = "#F7C1C1", "#2d0f0f"

        checks_html = ""
        for c in s.get("checks", []):
            if c["status"] == "groen":   icon, col = "&#10003;", "#378ADD"
            elif c["status"] == "rood":  icon, col = "&#10007;", "#F7C1C1"
            else:                        icon, col = "?", "#888"
            val = f"{c['value']:.1f}" if isinstance(c["value"], float) else str(c["value"] or "—")
            checks_html += f'<div class="check-row"><span style="color:{col}">{icon}</span> {c["label"]} <span style="color:#888;float:right">{val}</span></div>'

        upside_html = ""
        for sc, u in data.get("upside", {}).items():
            up  = u["upside_pct"]
            col = "#378ADD" if up >= 0 else "#F7C1C1"
            upside_html += f'<span class="upside-badge" style="color:{col}">{sc}: {up:+.0f}%</span>'

        cards += f"""
        <div class="thesis-card" style="background:{bg}">
          <div class="thesis-header">
            <div><span class="thesis-ticker">{ticker}</span><span class="thesis-name">{name}</span></div>
            <div class="thesis-score" style="color:{score_color}">{score}<span style="font-size:0.7em">/100</span></div>
          </div>
          <div class="thesis-verdict" style="color:{score_color}">{s.get('verdict','')}</div>
          <div class="checks-container">{checks_html}</div>
          <div class="upside-row">{upside_html}</div>
        </div>"""

    return f'<div class="thesis-grid">{cards}</div>'


# ── Tab: Earnings Kalender ────────────────────────────────────────────────

def earnings_section_html(earnings_data: dict | None, show_banner: bool = False) -> str:
    if not earnings_data:
        return '<div class="banner banner-info">Earnings data niet beschikbaar. Voer <code>py main.py earnings</code> uit.</div>'

    upcoming = earnings_data.get("upcoming_45d", [])
    calendar = earnings_data.get("calendar", {})

    timeline = ""
    if upcoming:
        for e in upcoming:
            days = e["days_until"]
            if days <= 7:    urgency_col, bg = "#F7C1C1", "#2d0f0f"
            elif days <= 21: urgency_col, bg = "#FAC775", "#2d2208"
            else:            urgency_col, bg = "#B5D4F4", "#0d1f35"
            br  = f"{e['beat_rate']}%" if e.get("beat_rate") else "—"
            avg = f"{e['avg_surprise']:+.1f}%" if e.get("avg_surprise") else "—"
            est = f"${e['eps_estimate']:.2f}" if e.get("eps_estimate") else "—"
            timeline += f"""
            <div class="earnings-item" style="border-left:4px solid {urgency_col};background:{bg}">
              <div style="display:flex;justify-content:space-between;align-items:center">
                <div><strong style="color:{urgency_col}">{e['ticker']}</strong>
                  <span style="color:#888;margin-left:8px">{e['name']}</span></div>
                <div style="text-align:right">
                  <div style="font-weight:700">{e['date']}</div>
                  <div style="color:#888;font-size:0.8em">over {days} dagen</div>
                </div>
              </div>
              <div class="earnings-meta">
                <span>Beat rate: <strong>{br}</strong></span>
                <span>Gem. verrassing: <strong>{avg}</strong></span>
                <span>EPS est: <strong>{est}</strong></span>
              </div>
            </div>"""
    else:
        timeline = '<div style="color:#888;font-style:italic">Geen earnings verwacht de komende 45 dagen.</div>'

    beat_table = '<table class="beat-table"><thead><tr><th>Ticker</th><th>Datum</th><th>EPS Est.</th><th>EPS Act.</th><th>Verrassing</th><th>Resultaat</th></tr></thead><tbody>'
    for ticker, data in calendar.items():
        for q in data.get("last_4_quarters", []):
            beat    = q.get("beat")
            surp    = q.get("surprise_pct", 0)
            col     = "#378ADD" if beat else "#F7C1C1"
            res_str = "&#10003; Beat" if beat else "&#10007; Miss"
            sign    = "+" if surp >= 0 else ""
            beat_table += f"""<tr>
              <td><strong>{ticker}</strong></td><td>{q['date']}</td>
              <td>${q['eps_estimate']:.2f}</td><td>${q['eps_actual']:.2f}</td>
              <td style="color:{col}">{sign}{surp:.1f}%</td>
              <td style="color:{col}">{res_str}</td></tr>"""
    beat_table += "</tbody></table>"

    return f"""
    <h3 style="color:#B5D4F4;margin:0 0 0.5rem;font-size:0.85rem;text-transform:uppercase">Aankomende earnings (45 dagen)</h3>
    <div class="earnings-timeline">{timeline}</div>
    <h3 style="color:#B5D4F4;margin:1.5rem 0 0.5rem;font-size:0.85rem;text-transform:uppercase">Historische beat-analyse</h3>
    {beat_table}"""


# ── Tab: Peer Vergelijking ────────────────────────────────────────────────

def peer_tab_html(peer_data: dict | None) -> str:
    if not peer_data:
        return '<div class="banner banner-info">Peer-data niet beschikbaar. Voer <code>py main.py peers</code> uit.</div>'

    cards = ""
    for ticker, comp in peer_data.get("comparisons", {}).items():
        scoring = comp.get("scoring", {})
        score   = scoring.get("score", 0) or 0
        peers   = comp.get("peers", [])
        checks  = scoring.get("checks", [])
        name    = comp.get("name", ticker)
        color   = TICKER_COLORS.get(ticker, "#888")

        if score >= 70:   bg = "#0d1f35"
        elif score >= 40: bg = "#1e2028"
        else:             bg = "#2d0f0f"

        all_tickers = [ticker] + peers
        header = "".join(f'<th style="text-align:right;{"color:"+color if t==ticker else ""}">{t}</th>' for t in all_tickers)
        rows   = ""
        for c in checks:
            if c["status"] == "onbekend":
                continue
            stat_icon = {"beter": "&#10003;", "vergelijkbaar": "~", "slechter": "&#10007;"}.get(c["status"], "?")
            stat_col  = {"beter": "#378ADD",  "vergelijkbaar": "#FAC775", "slechter": "#F7C1C1"}.get(c["status"], "#888")
            own_val   = c.get("own_value")
            own_str   = f"{own_val:.1f}" if isinstance(own_val, float) else str(own_val or "—")
            peer_cells = ""
            for p in peers:
                pv = c.get("peer_values", {}).get(p)
                peer_cells += f'<td style="text-align:right;color:#888">{f"{pv:.1f}" if isinstance(pv, float) else "—"}</td>'
            rows += f"""<tr>
              <td style="color:#aaa;font-size:0.8rem">{c['label']}</td>
              <td style="text-align:right;font-weight:700;color:{color}">{own_str}
                <span style="color:{stat_col};margin-left:3px">{stat_icon}</span></td>
              {peer_cells}</tr>"""

        cards += f"""
        <div style="background:{bg};border-radius:10px;padding:1rem;border-top:3px solid {color}">
          <div style="display:flex;justify-content:space-between;margin-bottom:0.5rem">
            <div><strong style="color:{color}">{ticker}</strong>
              <span style="color:#888;font-size:0.8rem;margin-left:6px">{name}</span></div>
            <div style="font-size:1.6rem;font-weight:800;color:{color}">{score}<span style="font-size:0.7em">/100</span></div>
          </div>
          <div style="font-size:0.8rem;color:#aaa;margin-bottom:0.75rem">{scoring.get('verdict','')}</div>
          <table style="width:100%;font-size:0.8rem;border-collapse:collapse">
            <thead><tr><th style="text-align:left;color:#666">Metric</th>{header}</tr></thead>
            <tbody>{rows}</tbody>
          </table>
        </div>"""

    return f'<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:0.75rem">{cards}</div>'


# ── Tab: Waardering ───────────────────────────────────────────────────────

def valuation_tab_html(valuation_data: dict | None) -> str:
    if not valuation_data:
        return '<div class="banner banner-info">Waarderingsdata niet beschikbaar. Voer <code>py main.py valuation</code> uit.</div>'

    cards = ""
    for ticker, v in valuation_data.get("valuations", {}).items():
        if "error" in v:
            continue
        price = v.get("current_price", 0)
        fv    = v.get("fair_value")
        mos   = v.get("margin_of_safety")
        zone  = v.get("zone", "—")
        bg    = v.get("zone_bg", "#1e2028")
        col   = v.get("zone_color", "#888")
        name  = POSITIONS.get(ticker, {}).get("name", ticker)
        curr  = "$" if POSITIONS.get(ticker, {}).get("currency") == "USD" else "€"
        sign  = "+" if (mos or 0) >= 0 else ""
        bar_pct = min(max(price / fv * 100, 0), 200) if fv and price else 50
        model_a = v.get("model_a")
        model_b = v.get("model_b")
        models_str = ""
        if model_a: models_str += f'<span style="color:#555;font-size:0.75rem">Model A: {curr}{model_a:,.0f}</span>&nbsp; '
        if model_b: models_str += f'<span style="color:#555;font-size:0.75rem">PEG: {curr}{model_b:,.0f}</span>'

        cards += f"""
        <div style="background:{bg};border-radius:10px;padding:1rem;border-left:4px solid {col}">
          <div style="display:flex;justify-content:space-between;margin-bottom:0.5rem">
            <div><strong style="color:{TICKER_COLORS.get(ticker,'#e0e0e0')}">{ticker}</strong>
              <span style="color:#888;font-size:0.8rem;margin-left:6px">{name}</span></div>
            <div style="text-align:right">
              <div style="font-size:0.72rem;color:#666">Huidige koers</div>
              <div style="font-weight:700">{curr}{price:,.2f}</div>
            </div>
          </div>
          <div style="display:flex;justify-content:space-between;margin:0.5rem 0">
            <div>
              <div style="font-size:0.72rem;color:#666">Fair value</div>
              <div style="font-size:1.25rem;font-weight:800;color:{col}">{curr}{f"{fv:,.0f}" if fv else "—"}</div>
            </div>
            <div style="text-align:right">
              <div style="font-size:0.72rem;color:#666">Margin of safety</div>
              <div style="font-size:1.25rem;font-weight:800;color:{col}">{sign}{f"{mos:.1f}" if mos else "—"}%</div>
            </div>
          </div>
          <div style="background:#0e0f16;border-radius:4px;height:7px;margin:0.4rem 0;overflow:hidden">
            <div style="width:{min(bar_pct,100):.0f}%;background:{col};height:100%"></div>
          </div>
          <div style="font-size:0.78rem;color:{col};font-weight:600">{zone}</div>
          <div style="margin-top:4px">{models_str}</div>
          {f'<div style="margin-top:6px;padding-top:6px;border-top:1px solid rgba(255,255,255,0.05);font-size:0.75rem;color:#666">{v["implied_growth_label"]}</div>' if v.get("implied_growth_label") else ""}
        </div>"""

    return f'<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:0.75rem">{cards}</div>'


# ── Tab: Correlaties ──────────────────────────────────────────────────────

def correlation_tab_html(corr_data: dict | None) -> str:
    if not corr_data:
        return '<div class="banner banner-info">Correlatiedata niet beschikbaar. Voer <code>py main.py correlation</code> uit.</div>'

    tickers = corr_data.get("tickers_analyzed", [])
    factors = corr_data.get("factors_analyzed", [])
    pos_fac = corr_data.get("pos_factor_corr", {})
    betas   = corr_data.get("portfolio_betas", {})
    hhi     = corr_data.get("concentration_hhi", 0)
    hhi_v   = corr_data.get("concentration_verdict", "")
    obs     = corr_data.get("observations", 0)

    def r_color(r):
        a = abs(r or 0)
        if a >= 0.6: return "#F7C1C1" if (r or 0) < 0 else "#378ADD"
        if a >= 0.3: return "#F7C1C1" if (r or 0) < 0 else "#85B7EB"
        return "#D3D1C7"

    header = "".join(f"<th style='text-align:center;font-size:0.72rem;color:#666'>{f}</th>" for f in factors)
    rows   = ""
    for ticker in tickers:
        color = TICKER_COLORS.get(ticker, "#888")
        cells = ""
        for factor in factors:
            r   = pos_fac.get(ticker, {}).get(factor, {}).get("r")
            rc  = r_color(r)
            tip = pos_fac.get(ticker, {}).get(factor, {}).get("interpretation", "")
            cells += f'<td style="text-align:center;color:{rc};font-weight:600" title="{tip}">{f"{r:.2f}" if r is not None else "—"}</td>'
        rows += f'<tr><td style="color:{color};font-weight:700;padding:0.4rem 0.6rem">{ticker}</td>{cells}</tr>'

    heatmap = f'<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:0.85rem"><thead><tr><th style="text-align:left;padding:0.4rem 0.6rem;font-size:0.72rem;color:#666">Positie</th>{header}</tr></thead><tbody>{rows}</tbody></table></div>'

    beta_cards = ""
    for factor, data in betas.items():
        b   = data.get("beta")
        txt = data.get("interpretation", "")
        col = "#378ADD" if (b or 0) > 0 else "#F7C1C1"
        beta_cards += f"""
        <div style="background:#1a1b24;border-radius:8px;padding:0.65rem 1rem;display:flex;justify-content:space-between;align-items:center">
          <div>
            <div style="font-size:0.72rem;color:#666;text-transform:uppercase">{factor}</div>
            <div style="font-size:0.82rem;color:#aaa;margin-top:2px">{txt}</div>
          </div>
          <div style="font-size:1.3rem;font-weight:800;color:{col}">{f"{b:.2f}" if b is not None else "—"}</div>
        </div>"""

    hhi_col = "#F7C1C1" if hhi > 0.4 else "#FAC775" if hhi > 0.2 else "#378ADD"

    return f"""
    <div style="display:flex;gap:0.75rem;margin-bottom:1rem;flex-wrap:wrap">
      <div style="background:#1a1b24;border-radius:8px;padding:0.75rem 1rem;flex:1;min-width:180px">
        <div style="font-size:0.72rem;color:#666">Concentratie HHI</div>
        <div style="font-size:1.5rem;font-weight:800;color:{hhi_col}">{hhi:.3f}</div>
        <div style="font-size:0.8rem;color:#aaa">{hhi_v}</div>
      </div>
      <div style="background:#1a1b24;border-radius:8px;padding:0.75rem 1rem;flex:1;min-width:180px">
        <div style="font-size:0.72rem;color:#666">Datapunten</div>
        <div style="font-size:1.5rem;font-weight:800">{obs}</div>
        <div style="font-size:0.8rem;color:#aaa">handelsdagen (~3 maanden)</div>
      </div>
    </div>
    <div class="section-title">Correlatie posities x macro-factoren</div>
    {heatmap}
    <div class="section-title">Portfolio beta per factor</div>
    <div style="display:flex;flex-direction:column;gap:0.5rem">{beta_cards}</div>"""


# ── Tab: Scenario Analyse ─────────────────────────────────────────────────

def scenario_tab_html(scenario_data: dict | None) -> str:
    if not scenario_data:
        return '<div class="banner banner-info">Scenario-data niet beschikbaar. Voer <code>py main.py scenarios</code> uit.</div>'

    is_fallback = scenario_data.get("used_fallback", True)
    cards = ""

    for name, s in scenario_data.get("scenarios", {}).items():
        impact_pct = s.get("total_impact_pct", 0)
        impact_eur = s.get("total_impact_eur", 0)
        emoji      = s.get("emoji", "")

        if impact_pct <= -10:  bg, col = "#2d0f0f", "#F7C1C1"
        elif impact_pct <= -3: bg, col = "#2d1a08", "#FAC775"
        elif impact_pct >= 3:  bg, col = "#0d1f35", "#378ADD"
        else:                  bg, col = "#1e2028", "#D3D1C7"

        sign = "+" if impact_eur >= 0 else ""
        shocks_str = " &nbsp;|&nbsp; ".join(
            f'{k}: <strong>{v:+.0f}%</strong>'
            for k, v in s.get("shocks", {}).items() if isinstance(v, (int, float))
        )

        pos_impacts = s.get("position_impacts", {})
        sorted_pos  = sorted(pos_impacts.items(), key=lambda x: x[1]["impact_eur"])
        worst_3     = sorted_pos[:3]
        best_3      = sorted_pos[-3:][::-1]

        def pos_bar(ticker, data):
            pct = data.get("total_return_pct", 0)
            eur = data.get("impact_eur", 0)
            c   = "#378ADD" if pct >= 0 else "#F7C1C1"
            s_  = "+" if eur >= 0 else ""
            return f'<div style="display:flex;justify-content:space-between;font-size:0.8rem;padding:2px 0"><span style="color:{TICKER_COLORS.get(ticker,"#888")}">{ticker}</span><span style="color:{c}">{pct:+.1f}% ({s_}&#8364;{abs(eur):,.0f})</span></div>'

        worst_html = "".join(pos_bar(t, d) for t, d in worst_3)
        best_html  = "".join(pos_bar(t, d) for t, d in best_3)

        cards += f"""
        <div style="background:{bg};border-radius:10px;padding:1rem;border-left:4px solid {col}">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.4rem">
            <div style="font-size:1rem;font-weight:700">{emoji} {name}</div>
            <div style="text-align:right">
              <div style="font-size:1.3rem;font-weight:800;color:{col}">{sign}{impact_pct:.1f}%</div>
              <div style="font-size:0.82rem;color:{col}">{sign}&#8364;{abs(impact_eur):,.0f}</div>
            </div>
          </div>
          <div style="font-size:0.72rem;color:#555;margin-bottom:0.75rem">{shocks_str}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.5rem">
            <div><div style="font-size:0.68rem;color:#555;text-transform:uppercase;margin-bottom:2px">Grootste verliezers</div>{worst_html}</div>
            <div><div style="font-size:0.68rem;color:#555;text-transform:uppercase;margin-bottom:2px">Beste bescherming</div>{best_html}</div>
          </div>
        </div>"""

    fallback_warning = ""
    if is_fallback:
        fallback_warning = '<div class="banner banner-warn">Gebaseerd op conservatieve sector-betas. Draai <code>py main.py correlation</code> voor nauwkeurigere schattingen.</div>'

    return f"""{fallback_warning}
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:0.75rem">{cards}</div>"""


# ── Tab: Benchmark Vergelijking ───────────────────────────────────────────

def benchmark_tab_html(benchmark_data: dict | None) -> str:
    if not benchmark_data:
        return '<div class="banner banner-info">Benchmark-data niet beschikbaar. Voer <code>py main.py benchmark</code> uit.</div>'

    history_days = benchmark_data.get("history_days", 0)
    note         = benchmark_data.get("note_history", "")
    port_rets    = benchmark_data.get("portfolio_returns", {})
    bench_all    = benchmark_data.get("benchmarks", {})
    alphas       = benchmark_data.get("alphas", {})
    attribution  = benchmark_data.get("performance_attribution", [])
    cost_rets    = benchmark_data.get("cost_basis_returns", {})

    note_html = ""
    if note and history_days < 30:
        note_html = f'<div class="banner banner-warn">{note} Nu {history_days} dag(en) beschikbaar.</div>'

    # Periode-vergelijking tabel
    periods = ["30d", "90d", "365d"]
    period_labels = {"30d": "30 dagen", "90d": "90 dagen", "365d": "1 jaar"}

    # Benchmark KPIs (alpha kaartjes)
    alpha_cards = ""
    for bench_name, alpha_data in alphas.items():
        best_period = "30d"
        best_alpha  = alpha_data.get("30d")
        if best_alpha is None:
            best_alpha = alpha_data.get("90d")
            best_period = "90d"

        if best_alpha is None:
            col = "#666"
            alpha_str = "—"
        else:
            col = "#378ADD" if best_alpha >= 0 else "#F7C1C1"
            sign = "+" if best_alpha >= 0 else ""
            alpha_str = f"{sign}{best_alpha:.1f}%"

        alpha_cards += f"""
        <div class="alpha-card">
          <div style="font-size:0.72rem;color:#666;text-transform:uppercase">Alpha vs {bench_name}</div>
          <div style="font-size:1.3rem;font-weight:800;color:{col};margin:4px 0">{alpha_str}</div>
          <div style="font-size:0.75rem;color:#555">over {period_labels.get(best_period, best_period)}</div>
        </div>"""

    # Periode-tabel
    period_rows = ""
    all_names = ["Portfolio"] + list(bench_all.keys())
    for period in periods:
        period_rows += f'<tr><td style="color:#888;font-size:0.82rem">{period_labels[period]}</td>'
        # Portfolio
        pr = port_rets.get(period)
        pr_col = "#378ADD" if (pr or 0) >= 0 else "#F7C1C1"
        pr_str = f"<strong style='color:{pr_col}'>{pr:+.1f}%</strong>" if pr is not None else "<span style='color:#555'>—</span>"
        period_rows += f'<td style="text-align:right">{pr_str}</td>'
        # Benchmarks
        for bench_name in bench_all:
            br = bench_all[bench_name].get(f"return_{period}")
            bc = "#378ADD" if (br or 0) >= 0 else "#F7C1C1"
            bs = f"<span style='color:{bc}'>{br:+.1f}%</span>" if br is not None else "<span style='color:#555'>—</span>"
            # Alpha in haakjes
            a = alphas.get(bench_name, {}).get(period)
            if a is not None and pr is not None:
                ac = "#378ADD" if a >= 0 else "#F7C1C1"
                bs += f"<br><span style='font-size:0.7rem;color:{ac}'>alpha: {a:+.1f}%</span>"
            period_rows += f'<td style="text-align:right">{bs}</td>'
        period_rows += "</tr>"

    header_bench = "".join(f'<th style="text-align:right">{n}</th>' for n in bench_all)
    period_table = f"""
    <table style="width:100%;border-collapse:collapse;font-size:0.88rem;margin-bottom:1rem">
      <thead><tr>
        <th style="text-align:left;font-size:0.72rem;color:#666;padding:0.4rem 0.6rem">Periode</th>
        <th style="text-align:right;color:#B5D4F4">Portfolio</th>
        {header_bench}
      </tr></thead>
      <tbody>{period_rows}</tbody>
    </table>"""

    # Performance attributie
    attr_html = ""
    if attribution:
        max_contrib = max((abs(a["contribution_pct"]) for a in attribution), default=1)
        for a in attribution:
            ticker   = a["ticker"]
            color    = TICKER_COLORS.get(ticker, "#888")
            ret_col  = "#378ADD" if a["return_pct"] >= 0 else "#F7C1C1"
            cont_col = "#378ADD" if a["contribution_pct"] >= 0 else "#F7C1C1"
            bar_w    = abs(a["contribution_pct"]) / max_contrib * 100 if max_contrib else 0
            sign     = "+" if a["return_pct"] >= 0 else ""
            csign    = "+" if a["contribution_pct"] >= 0 else ""
            attr_html += f"""
            <div style="margin-bottom:0.6rem">
              <div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:3px">
                <span><strong style="color:{color}">{ticker}</strong>
                  <span style="color:#666;margin-left:6px">{a['name']}</span>
                  <span style="color:#555;margin-left:8px">{a['weight_pct']:.1f}% portfolio</span>
                </span>
                <span>
                  <span style="color:{ret_col}">{sign}{a['return_pct']:.1f}%</span>
                  <span style="color:#555;margin:0 4px">|</span>
                  <span style="color:{cont_col};font-weight:700">{csign}{a['contribution_pct']:.2f}% bijdrage</span>
                </span>
              </div>
              <div class="attr-bar-wrap">
                <div class="attr-bar" style="width:{bar_w:.0f}%;background:{cont_col};opacity:0.7"></div>
              </div>
            </div>"""
    else:
        attr_html = '<div style="color:#555;font-size:0.85rem">Performance attributie vereist marktdata. Voer eerst <code>py main.py run</code> uit.</div>'

    # Totaal rendement vanuit kostprijs (altijd beschikbaar)
    cost_html = ""
    if cost_rets:
        items = sorted(cost_rets.items(), key=lambda x: x[1], reverse=True)
        for ticker, ret in items:
            color = TICKER_COLORS.get(ticker, "#888")
            col   = "#378ADD" if ret >= 0 else "#F7C1C1"
            sign  = "+" if ret >= 0 else ""
            cost_html += f'<div style="display:flex;justify-content:space-between;padding:0.3rem 0;font-size:0.85rem"><span style="color:{color}">{ticker}</span><span style="color:{col};font-weight:700">{sign}{ret:.1f}%</span></div>'

    return f"""
    {note_html}
    <div class="alpha-grid">{alpha_cards}</div>

    <div class="section-title">Periode-rendement vergelijking</div>
    {period_table}

    <div class="section-title">Performance attributie (vanuit kostprijs)</div>
    <p style="color:#666;font-size:0.8rem;margin-bottom:0.75rem">
      Bijdrage = positie-gewicht × rendement t.o.v. kostprijs. Toont welke posities het totaalrendement drijven.
    </p>
    {attr_html}

    <div class="section-title">Totaal rendement per positie t.o.v. kostprijs</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:0.5rem">
      {cost_html}
    </div>

    <div style="margin-top:1.5rem">
      <canvas id="chartBenchmark" height="60"></canvas>
    </div>"""


# ── Tab: Dividenden ───────────────────────────────────────────────────────

def dividend_tab_html(dividend_data: dict | None) -> str:
    if not dividend_data:
        return '<div class="banner banner-info">Dividenddata niet beschikbaar. Voer <code>py main.py dividends</code> uit.</div>'

    total_income = dividend_data.get("total_annual_income_eur", 0)
    upcoming     = dividend_data.get("upcoming_ex_dividends", [])
    divs         = dividend_data.get("dividends", {})

    # Upcoming ex-div banner
    upcoming_html = ""
    if upcoming:
        items = " &nbsp;|&nbsp; ".join(
            f'<strong style="color:{"#F7C1C1" if u["days_until"] <= 7 else "#FAC775"}">{u["ticker"]}</strong> ex-div {u["ex_div_date"]} (over {u["days_until"]} dagen)'
            for u in upcoming
        )
        upcoming_html = f'<div class="banner banner-warn">Komende ex-dividend datums: {items}</div>'

    # KPI
    kpi_html = f"""
    <div style="background:#0d1f35;border-radius:10px;padding:1rem 1.25rem;display:inline-block;margin-bottom:1rem">
      <div style="font-size:0.72rem;color:#666;text-transform:uppercase">Geschat jaarinkomen</div>
      <div style="font-size:1.8rem;font-weight:800;color:#378ADD">&#8364;{total_income:,.0f}</div>
      <div style="font-size:0.8rem;color:#888">alle posities gecombineerd (EUR)</div>
    </div>"""

    # Cards per positie
    cards = ""
    for ticker, d in divs.items():
        if "error" in d:
            continue
        color   = TICKER_COLORS.get(ticker, "#888")
        is_pay  = d.get("is_dividend_payer", False)
        bg      = "#0d1f35" if is_pay else "#1a1b24"
        yoc     = d.get("yield_on_cost_pct")
        yield_v = d.get("div_yield_pct")
        income  = d.get("annual_income_est")
        ex_date = d.get("ex_dividend_date", "—")
        pay_rat = d.get("payout_ratio_pct")
        recent  = d.get("recent_payments", [])

        # Recent payment history
        pay_hist = ""
        for pay in recent[:4]:
            pay_hist += f'<div style="display:flex;justify-content:space-between;font-size:0.78rem;padding:1px 0"><span style="color:#555">{pay["date"]}</span><span style="color:#aaa">{d["currency"]} {pay["amount"]:.4f}</span></div>'

        if not pay_hist:
            pay_hist = '<div style="font-size:0.78rem;color:#444;font-style:italic">Geen recente uitkeringen</div>'

        if not is_pay:
            cards += f"""
            <div class="div-card" style="opacity:0.6">
              <div style="display:flex;justify-content:space-between;margin-bottom:0.5rem">
                <strong style="color:{color}">{ticker}</strong>
                <span style="font-size:0.78rem;color:#555">Geen dividend</span>
              </div>
              <div style="font-size:0.82rem;color:#555">{d.get('name','')}</div>
            </div>"""
            continue

        yoc_col = "#378ADD" if (yoc or 0) >= 4 else "#FAC775" if (yoc or 0) >= 2 else "#888"

        cards += f"""
        <div class="div-card" style="background:{bg};border-top:3px solid {color}">
          <div style="display:flex;justify-content:space-between;margin-bottom:0.4rem">
            <strong style="color:{color}">{ticker}</strong>
            <div style="text-align:right">
              <div style="font-size:1.2rem;font-weight:800;color:{yoc_col}">{f"{yoc:.2f}%" if yoc else "—"}</div>
              <div style="font-size:0.68rem;color:#555">yield on cost</div>
            </div>
          </div>
          <div style="font-size:0.8rem;color:#888;margin-bottom:0.5rem">{d.get('name','')}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;font-size:0.78rem;margin-bottom:0.6rem">
            <div><div style="color:#555">Huidig yield</div><div>{f"{yield_v:.2f}%" if yield_v else "—"}</div></div>
            <div><div style="color:#555">Jaarinkomen</div><div>{f"{d['currency']} {income:,.0f}" if income else "—"}</div></div>
            <div><div style="color:#555">Ex-dividend</div><div style="color:{'#FAC775' if d.get('days_until_ex_div',999) <= 30 else '#aaa'}">{ex_date}</div></div>
            <div><div style="color:#555">Payout ratio</div><div>{f"{pay_rat:.0f}%" if pay_rat else "—"}</div></div>
          </div>
          <div style="border-top:1px solid rgba(255,255,255,0.05);padding-top:0.4rem">
            <div style="font-size:0.68rem;color:#555;text-transform:uppercase;margin-bottom:2px">Recente uitkeringen</div>
            {pay_hist}
          </div>
        </div>"""

    return f"""
    {upcoming_html}
    {kpi_html}
    <div class="section-title">Dividend per positie</div>
    <div class="div-grid">{cards}</div>"""


# ── Tab: Fiscaal Overzicht ────────────────────────────────────────────────

def fiscal_tab_html(fiscal_data: dict | None) -> str:
    if not fiscal_data:
        return '<div class="banner banner-info">Fiscale data niet beschikbaar. Voer <code>py main.py fiscal</code> uit.</div>'

    totals     = fiscal_data.get("totals", {})
    box3       = fiscal_data.get("box3", {})
    rebalance  = fiscal_data.get("rebalancing", [])
    pos_data   = fiscal_data.get("positions", {})
    weights    = fiscal_data.get("weights", {})
    eurusd     = fiscal_data.get("eurusd_used", 1.10)

    total_val  = totals.get("value_eur", 0)
    total_cost = totals.get("cost_eur", 0)
    total_gain = totals.get("unrealized_gain_eur", 0)
    total_pct  = totals.get("unrealized_gain_pct", 0)
    gain_col   = "#378ADD" if total_gain >= 0 else "#F7C1C1"
    gain_sign  = "+" if total_gain >= 0 else ""

    # Posities tabel
    pos_rows = ""
    for ticker, p in pos_data.items():
        if "error" in p:
            pos_rows += f'<tr><td><strong>{ticker}</strong></td><td colspan="5" style="color:#555">Data niet beschikbaar</td></tr>'
            continue
        g   = p.get("unrealized_gain_eur", 0)
        gp  = p.get("unrealized_gain_pct", 0)
        gc  = "#378ADD" if g >= 0 else "#F7C1C1"
        gs  = "+" if g >= 0 else ""
        cur = p.get("currency", "USD")
        cw  = weights.get(ticker, {})
        cur_w  = cw.get("current_pct", 0)
        tgt_w  = cw.get("target_pct", 0)
        w_col  = "#888"
        if abs(cur_w - tgt_w) > 3: w_col = "#FAC775"
        if abs(cur_w - tgt_w) > 6: w_col = "#F7C1C1"

        pos_rows += f"""<tr>
          <td><strong>{ticker}</strong><br><small style="color:#555">{p.get('name','')}</small></td>
          <td style="text-align:right;color:#888">{p['shares']} x {cur}{p.get('cost_basis',0):.2f}</td>
          <td style="text-align:right">&#8364;{p.get('cost_total_eur',0):,.0f}</td>
          <td style="text-align:right">&#8364;{p.get('value_total_eur',0):,.0f}</td>
          <td style="text-align:right;color:{gc}">{gs}&#8364;{abs(g):,.0f}<br><small>{gs}{gp:.1f}%</small></td>
          <td style="text-align:right;color:{w_col}">{cur_w:.1f}%<br><small style="color:#555">doel: {tgt_w:.1f}%</small></td>
        </tr>"""

    kostprijs_table = f"""
    <table class="positions-table" style="margin-bottom:1.5rem">
      <thead><tr>
        <th>Positie</th>
        <th style="text-align:right">Kostprijs</th>
        <th style="text-align:right">Kostprijs (EUR)</th>
        <th style="text-align:right">Marktwaarde (EUR)</th>
        <th style="text-align:right">Winst/Verlies</th>
        <th style="text-align:right">Gewicht</th>
      </tr></thead>
      <tbody>{pos_rows}</tbody>
      <tfoot><tr style="border-top:2px solid #1e2028;font-weight:700">
        <td colspan="2">Totaal</td>
        <td style="text-align:right">&#8364;{total_cost:,.0f}</td>
        <td style="text-align:right">&#8364;{total_val:,.0f}</td>
        <td style="text-align:right;color:{gain_col}">{gain_sign}&#8364;{abs(total_gain):,.0f} ({gain_sign}{total_pct:.1f}%)</td>
        <td></td>
      </tr></tfoot>
    </table>"""

    # Box 3 kaart
    box3_col = "#FAC775"
    tax_eur  = box3.get("geschatte_belasting_eur", 0)
    eff_rate = box3.get("effectief_tarief_pct", 0)
    box3_html = f"""
    <div class="tax-card">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:0.75rem">
        <div>
          <div style="font-size:0.85rem;font-weight:700;color:#B5D4F4">Box 3 schatting {box3.get('year', 2025)}</div>
          <div style="font-size:0.78rem;color:#555;margin-top:2px">Peildatum: 1 januari — fictief rendement methode</div>
        </div>
        <div style="text-align:right">
          <div style="font-size:1.6rem;font-weight:800;color:{box3_col}">&#8364;{tax_eur:,.0f}</div>
          <div style="font-size:0.75rem;color:#555">per jaar (schatting)</div>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:0.75rem;margin-bottom:0.75rem">
        <div><div style="font-size:0.68rem;color:#555">Belast vermogen</div><div style="font-weight:600">&#8364;{box3.get('belast_vermogen_eur',0):,.0f}</div></div>
        <div><div style="font-size:0.68rem;color:#555">Fictief rendement</div><div style="font-weight:600">{box3.get('fictief_rendement_pct',0):.2f}% = &#8364;{box3.get('fictief_rendement_eur',0):,.0f}</div></div>
        <div><div style="font-size:0.68rem;color:#555">Effectief tarief</div><div style="font-weight:600">{eff_rate:.2f}% op portefeuillewaarde</div></div>
      </div>
      <div class="banner banner-warn" style="margin:0;font-size:0.78rem">{box3.get('disclaimer','')}</div>
    </div>"""

    # Rebalancing tabel
    if rebalance:
        reb_rows = ""
        for t in rebalance:
            action_col = "#378ADD" if t["action"] == "Bijkopen" else "#FAC775"
            delta_col  = "#378ADD" if t["delta_eur"] > 0 else "#FAC775"
            sign       = "+" if t["delta_eur"] > 0 else ""
            reb_rows += f"""<tr>
              <td><strong style="color:{TICKER_COLORS.get(t['ticker'],'#888')}">{t['ticker']}</strong></td>
              <td style="color:{action_col};font-weight:600">{t['action']}</td>
              <td style="text-align:right">{t['current_weight_pct']:.1f}%</td>
              <td style="text-align:right">{t['target_weight_pct']:.1f}%</td>
              <td style="text-align:right;color:{delta_col}">{t['delta_weight_pct']:+.1f}%</td>
              <td style="text-align:right;color:{delta_col};font-weight:700">{sign}&#8364;{abs(t['delta_eur']):,.0f}</td>
            </tr>"""
        reb_table = f"""
        <table class="rebalance-table">
          <thead><tr>
            <th>Ticker</th><th>Actie</th>
            <th style="text-align:right">Huidig %</th>
            <th style="text-align:right">Doel %</th>
            <th style="text-align:right">Afwijking</th>
            <th style="text-align:right">Bedrag</th>
          </tr></thead>
          <tbody>{reb_rows}</tbody>
        </table>
        <p style="font-size:0.75rem;color:#444;margin-top:0.5rem">
          Doelgewichten zijn instelbaar via TARGET_WEIGHTS in config.py. Minimum afwijking: &euro;250.
          Dit is uitsluitend een indicatie — geen beleggingsadvies.
        </p>"""
    else:
        reb_table = '<div style="color:#555;font-style:italic;font-size:0.85rem">Alle posities zitten binnen de doelgewichten. Geen rebalancing nodig.</div>'

    return f"""
    <div class="section-title">Kostprijs & Waardering (EUR)</div>
    <p style="font-size:0.78rem;color:#555;margin-bottom:0.75rem">EUR/USD gebruikt: {eurusd:.4f}</p>
    {kostprijs_table}
    <div class="section-title">Box 3 Belastingschatting</div>
    {box3_html}
    <div class="section-title">Rebalancing Advies</div>
    {reb_table}"""


# ── Tab: Journaal ─────────────────────────────────────────────────────────

def journal_tab_html() -> str:
    journal = _load_json(JOURNAL_FILE)
    if not journal or not journal.get("entries"):
        return """
        <div class="banner banner-info">Nog geen journaalnotities. Voeg er een toe via:</div>
        <div style="background:#1a1b24;border-radius:8px;padding:0.75rem 1rem;font-family:monospace;font-size:0.85rem;color:#B5D4F4;margin-top:0.5rem">
          py main.py note "Bijgekocht NVDA op dip na earnings"
        </div>"""

    entries = sorted(journal["entries"], key=lambda x: x.get("datetime", ""), reverse=True)
    entries_html = ""
    for e in entries[:50]:  # max 50 tonen
        dt      = e.get("datetime", "—")[:16].replace("T", " ")
        ticker  = e.get("ticker", "")
        text    = e.get("text", "")
        tag_col = TICKER_COLORS.get(ticker, "#666")
        tag_html = f'<span style="background:{tag_col}22;color:{tag_col};padding:1px 6px;border-radius:3px;font-size:0.72rem;margin-right:6px">{ticker}</span>' if ticker else ""

        entries_html += f"""
        <div class="journal-entry">
          <div class="journal-date">{dt}</div>
          <div class="journal-text">{tag_html}{text}</div>
        </div>"""

    total = len(journal["entries"])
    return f"""
    <p style="color:#555;font-size:0.8rem;margin-bottom:1rem">
      {total} {"notitie" if total == 1 else "notities"} &nbsp;|&nbsp;
      Toevoegen: <code style="background:#1a1b24;padding:1px 6px;border-radius:3px">py main.py note "tekst"</code> &nbsp;
      of: <code style="background:#1a1b24;padding:1px 6px;border-radius:3px">py main.py note NVDA "tekst"</code> voor een ticker-tag
    </p>
    {entries_html}"""


# ── Tab: Valuta (EUR/USD blootstelling) ──────────────────────────────────

def currency_tab_html(currency_data: dict | None) -> str:
    if not currency_data:
        return '<div class="banner banner-info">Valuta-data niet beschikbaar. Voer <code>py main.py currency</code> uit.</div>'

    eurusd    = currency_data.get("eurusd_current", 1.10)
    usd_exp   = currency_data.get("usd_exposure", {})
    eur_exp   = currency_data.get("eur_exposure", {})
    verdict   = currency_data.get("exposure_verdict", "")
    corr_lbl  = currency_data.get("correlation_label", "")
    corr_val  = currency_data.get("correlation_eurusd_portfolio")
    sens      = currency_data.get("sensitivity", [])
    pos_br    = currency_data.get("position_breakdown", {})
    total     = currency_data.get("total_portfolio_eur", 0)

    usd_w = usd_exp.get("weight_pct", 0)
    eur_w = eur_exp.get("weight_pct", 0)
    usd_col = "#FAC775" if usd_w >= 80 else "#85B7EB" if usd_w >= 60 else "#378ADD"

    # KPI blokken
    kpis = f"""
    <div class="kpi-grid" style="margin-bottom:1rem">
      <div class="kpi" style="border-top:3px solid {usd_col}">
        <div class="kpi-label">USD blootstelling</div>
        <div class="kpi-value" style="color:{usd_col}">{usd_w:.1f}%</div>
        <div class="kpi-sub">&#8364;{usd_exp.get('value_eur',0):,.0f} van totaal</div>
      </div>
      <div class="kpi" style="border-top:3px solid #378ADD">
        <div class="kpi-label">EUR blootstelling</div>
        <div class="kpi-value" style="color:#378ADD">{eur_w:.1f}%</div>
        <div class="kpi-sub">&#8364;{eur_exp.get('value_eur',0):,.0f} (ASRNL.AS)</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">EUR/USD nu</div>
        <div class="kpi-value">{eurusd:.4f}</div>
        <div class="kpi-sub">wisselkoers</div>
      </div>
      {"<div class='kpi'><div class='kpi-label'>Correlatie fx/portfolio</div><div class='kpi-value'>" + str(corr_val) + "</div><div class='kpi-sub'>Pearson r</div></div>" if corr_val is not None else ""}
    </div>"""

    # Banners
    verdict_col = "#FAC775" if usd_w >= 60 else "#378ADD"
    banners = f'<div class="banner" style="background:#2d2208;border-left:4px solid {verdict_col};color:{verdict_col};margin-bottom:0.75rem">{verdict}</div>'
    if corr_lbl:
        banners += f'<div class="banner banner-info" style="margin-bottom:1rem">{corr_lbl}</div>'

    # Gevoeligheidstabel
    sens_rows = ""
    for s in sens:
        step = s["eurusd_change_pct"]
        dp   = s["delta_pct"]
        de   = s["delta_eur"]
        dc   = "#378ADD" if dp >= 0 else "#F7C1C1"
        sens_rows += f"""<tr>
          <td style="color:{'#378ADD' if step > 0 else '#F7C1C1'}">{'+' if step > 0 else ''}{step}% EUR/USD</td>
          <td style="text-align:right">{s['new_eurusd']:.4f}</td>
          <td style="text-align:right">&#8364;{s['portfolio_eur']:,.0f}</td>
          <td style="text-align:right;color:{dc};font-weight:700">{'+' if de >= 0 else ''}&#8364;{abs(de):,.0f}</td>
          <td style="text-align:right;color:{dc}">{dp:+.1f}%</td>
        </tr>"""

    sens_table = f"""
    <table style="width:100%;border-collapse:collapse;font-size:0.88rem">
      <thead><tr>
        <th>EUR/USD beweging</th>
        <th style="text-align:right">Nieuwe koers</th>
        <th style="text-align:right">Portfolio EUR</th>
        <th style="text-align:right">Delta EUR</th>
        <th style="text-align:right">Delta %</th>
      </tr></thead>
      <tbody>{sens_rows}</tbody>
    </table>"""

    # Positie-overzicht per valuta
    usd_pos = [(t, d) for t, d in pos_br.items() if d["currency"] == "USD"]
    eur_pos = [(t, d) for t, d in pos_br.items() if d["currency"] == "EUR"]

    def pos_row(t, d):
        col = TICKER_COLORS.get(t, "#888")
        w   = d["value_eur"] / total * 100 if total > 0 else 0
        return f'<div style="display:flex;justify-content:space-between;padding:0.3rem 0;font-size:0.82rem;border-bottom:1px solid #12131a"><span style="color:{col};font-weight:700">{t}</span><span style="color:#aaa">&#8364;{d["value_eur"]:,.0f} &nbsp;<span style="color:#555">({w:.1f}%)</span></span></div>'

    pos_html = f"""
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin-top:0.75rem">
      <div>
        <div style="font-size:0.72rem;color:#FAC775;text-transform:uppercase;margin-bottom:0.4rem">USD posities ({len(usd_pos)})</div>
        {"".join(pos_row(t,d) for t,d in usd_pos)}
      </div>
      <div>
        <div style="font-size:0.72rem;color:#378ADD;text-transform:uppercase;margin-bottom:0.4rem">EUR posities ({len(eur_pos)})</div>
        {"".join(pos_row(t,d) for t,d in eur_pos) or "<div style='color:#555;font-size:0.82rem'>—</div>"}
      </div>
    </div>"""

    return f"""
    {kpis}
    {banners}
    <div class="section-title">Gevoeligheidstabel koopkracht</div>
    <p style="color:#555;font-size:0.78rem;margin-bottom:0.5rem">
      Effect van EUR/USD-beweging op totale portefeuillewaarde in euro. Alleen USD-posities worden beinvloed.
    </p>
    {sens_table}
    <div class="section-title">Posities per valuta</div>
    {pos_html}"""


# ── Tab: Watchlist (geintegreerd) ─────────────────────────────────────────

def watchlist_tab_html() -> str:
    """Laadt de meest recente watchlist-rapportages en toont een overzicht."""
    wl_data_dir = DATA_DIR / "watchlist"
    if not wl_data_dir.exists():
        return '<div class="banner banner-info">Watchlist nog niet gescreend. Voer <code>py main.py watchlist</code> uit.</div>'

    json_files = sorted(wl_data_dir.glob("*_report.json"), key=lambda x: x.stat().st_mtime, reverse=True)
    if not json_files:
        return '<div class="banner banner-info">Geen watchlist-rapporten gevonden. Voer <code>py main.py watchlist</code> uit.</div>'

    results = []
    for jf in json_files:
        try:
            with open(jf, encoding="utf-8") as f:
                results.append(json.load(f))
        except Exception:
            pass

    results.sort(key=lambda x: x.get("overall_score", 0), reverse=True)

    # Promotie-klare namen
    ready_names = [r for r in results if r.get("entry", {}).get("ready") is True]

    # KPI blokken
    avg_score = round(sum(r.get("overall_score", 0) for r in results) / len(results)) if results else 0
    toelaten  = sum(1 for r in results if r.get("overall_score", 0) >= 70)
    kpis = f"""
    <div class="kpi-grid" style="margin-bottom:1rem">
      <div class="kpi"><div class="kpi-label">Gescreend</div>
        <div class="kpi-value">{len(results)}</div><div class="kpi-sub">watchlist namen</div></div>
      <div class="kpi"><div class="kpi-label">Gem. score</div>
        <div class="kpi-value">{avg_score}</div><div class="kpi-sub">/100</div></div>
      <div class="kpi"><div class="kpi-label">Klaar voor analyse</div>
        <div class="kpi-value" style="color:#378ADD">{toelaten}</div><div class="kpi-sub">score &ge; 70</div></div>
      <div class="kpi"><div class="kpi-label">Instap-criteria OK</div>
        <div class="kpi-value" style="color:#FAC775">{len(ready_names)}</div><div class="kpi-sub">klaar voor instap</div></div>
    </div>"""

    # Banner voor namen die klaar zijn
    ready_banner = ""
    if ready_names:
        items = " &nbsp;|&nbsp; ".join(
            f'<strong style="color:#378ADD">{r["ticker"]}</strong> ({r["overall_score"]}/100)'
            for r in ready_names
        )
        ready_banner = f'<div class="banner banner-info" style="margin-bottom:1rem">Instap-criteria voldaan: {items}</div>'

    # Grid van namen
    cards = ""
    for r in results:
        ticker  = r.get("ticker", "")
        name    = r.get("name", "")
        score   = r.get("overall_score", 0)
        oordeel = r.get("oordeel", "")
        oc      = r.get("oordeel_color", "#888")
        sc_bg   = "#0d1f35" if score >= 70 else "#2d2208" if score >= 50 else "#2d0f0f"
        sector  = r.get("sector", "—")
        price   = r.get("technical", {}).get("price")
        entry   = r.get("entry", {})
        gen_at  = r.get("generated_at", "")[:10]

        entry_html = ""
        if entry.get("has_criteria"):
            if entry.get("ready"):
                entry_html = '<div style="font-size:0.72rem;color:#378ADD;margin-top:4px;font-weight:700">INSTAP-CRITERIA VOLDAAN</div>'
            else:
                missing = entry.get("missing", [])
                miss_str = " · ".join(missing[:2]) if missing else "criteria niet gehaald"
                entry_html = f'<div style="font-size:0.7rem;color:#555;margin-top:3px">{miss_str}</div>'

        # /watchlist/ werkt via HTTP-server; ../watchlist/ werkt als statisch bestand
        report_link = f"/watchlist/{ticker}_doorlichting.html"
        cards += f"""
        <a href="{report_link}" target="_blank" style="text-decoration:none">
          <div style="background:{sc_bg};border-left:4px solid {oc};border-radius:10px;
                      padding:0.85rem;cursor:pointer" onmouseover="this.style.opacity=0.8" onmouseout="this.style.opacity=1">
            <div style="display:flex;justify-content:space-between;align-items:flex-start">
              <div>
                <div style="font-weight:800;color:#e0e0e0">{ticker}</div>
                <div style="color:#555;font-size:0.75rem">{name} · {sector}</div>
              </div>
              <div style="font-size:1.5rem;font-weight:800;color:{oc}">{score}</div>
            </div>
            <div style="font-size:0.78rem;color:{oc};margin-top:3px">{oordeel}</div>
            {entry_html}
            <div style="font-size:0.7rem;color:#333;margin-top:4px">
              {"$"+f"{price:.2f}" if price else "—"} &nbsp;|&nbsp; gescreend {gen_at}
            </div>
          </div>
        </a>"""

    # Verwijderbare namen (alleen watchlist_extra.json)
    extra_tickers = []
    wl_extra_path = DATA_DIR / "watchlist_extra.json"
    if wl_extra_path.exists():
        try:
            with open(wl_extra_path, encoding="utf-8") as f:
                extra_tickers = list(json.load(f).get("entries", {}).keys())
        except Exception:
            pass

    remove_options = "".join(f'<option value="{t}">{t}</option>' for t in extra_tickers)
    if extra_tickers:
        _remove_form_inner = (
            '<form action="http://localhost:8765/remove-watch" method="POST" id="remove-watch-form"'
            ' style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap">'
            '<select name="ticker" style="background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;'
            'border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">'
            + remove_options +
            '</select>'
            '<button type="submit" style="background:#2d0f0f;color:#F7C1C1;border:1px solid #F7C1C1;'
            'border-radius:6px;padding:0.4rem 0.9rem;cursor:pointer;font-size:0.85rem">Verwijderen</button>'
            '</form>'
        )
    else:
        _remove_form_inner = "<p style='color:#555;font-size:0.82rem'>Geen dynamisch toegevoegde namen.</p>"

    remove_section = f"""
    <div class="section-title">Naam verwijderen</div>
    <div id="remove-form-wrap" style="background:#1a1b24;border-radius:10px;padding:1rem 1.25rem;margin-bottom:1rem">
      <p style="color:#555;font-size:0.78rem;margin-bottom:0.6rem">
        Alleen namen die via "Naam toevoegen" zijn toegevoegd kunnen hier worden verwijderd.
        Namen uit config.py pas je handmatig aan in <code>WATCHLIST</code>.
      </p>
      {_remove_form_inner}
    </div>"""

    # Doorlicht-direct knop
    screen_section = f"""
    <div class="section-title">Direct doorlichten</div>
    <div style="background:#1a1b24;border-radius:10px;padding:1rem 1.25rem;margin-bottom:1rem">
      <p style="color:#555;font-size:0.78rem;margin-bottom:0.6rem">
        Licht een naam direct door op de achtergrond (~30 sec). Dashboard herlaadt automatisch.
      </p>
      <form action="http://localhost:8765/screen-watch" method="POST" id="screen-form" style="display:flex;gap:0.5rem;flex-wrap:wrap">
        <input name="ticker" placeholder="TICKER (bijv. RXRX)" maxlength="12"
               style="background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem;width:160px">
        <button type="submit" style="background:#0d1f35;color:#B5D4F4;border:1px solid #378ADD;border-radius:6px;padding:0.4rem 0.9rem;cursor:pointer;font-size:0.85rem">
          Doorlichten
        </button>
      </form>
    </div>"""

    # Naam toevoegen formulier
    add_section = f"""
    <div class="section-title">Naam toevoegen</div>
    <div style="background:#1a1b24;border-radius:10px;padding:1rem 1.25rem;margin-bottom:1rem">
      <form action="http://localhost:8765/add-watch" method="POST" id="add-watch-form">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.5rem;margin-bottom:0.5rem">
          <div>
            <label style="font-size:0.72rem;color:#666;display:block;margin-bottom:2px">TICKER *</label>
            <input name="ticker" placeholder="RXRX" maxlength="12" required
                   style="width:100%;background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">
          </div>
          <div>
            <label style="font-size:0.72rem;color:#666;display:block;margin-bottom:2px">NAAM *</label>
            <input name="name" placeholder="Recursion Pharma" required
                   style="width:100%;background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">
          </div>
          <div>
            <label style="font-size:0.72rem;color:#666;display:block;margin-bottom:2px">SECTOR *</label>
            <input name="sector" placeholder="Biotech" required
                   style="width:100%;background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">
          </div>
          <div>
            <label style="font-size:0.72rem;color:#666;display:block;margin-bottom:2px">PEERS (komma-gescheiden)</label>
            <input name="peers" placeholder="BMY, PFE"
                   style="width:100%;background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">
          </div>
        </div>
        <details style="margin-bottom:0.75rem">
          <summary style="font-size:0.78rem;color:#555;cursor:pointer">Instap-criteria instellen (optioneel)</summary>
          <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:0.5rem;margin-top:0.5rem">
            <div>
              <label style="font-size:0.72rem;color:#666;display:block;margin-bottom:2px">MAX KOERS ($)</label>
              <input name="max_price" type="number" step="0.01" placeholder="16.00"
                     style="width:100%;background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">
            </div>
            <div>
              <label style="font-size:0.72rem;color:#666;display:block;margin-bottom:2px">MIN SCORE</label>
              <input name="min_score" type="number" min="0" max="100" placeholder="65"
                     style="width:100%;background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">
            </div>
            <div>
              <label style="font-size:0.72rem;color:#666;display:block;margin-bottom:2px">DOELGEWICHT (%)</label>
              <input name="target_weight" type="number" step="0.5" min="0.5" max="20" placeholder="3.0"
                     style="width:100%;background:#12131a;color:#e0e0e0;border:1px solid #2a2b35;border-radius:6px;padding:0.4rem 0.6rem;font-size:0.85rem">
            </div>
          </div>
        </details>
        <button type="submit" style="background:#0d1f35;color:#B5D4F4;border:1px solid #378ADD;border-radius:6px;padding:0.5rem 1.2rem;cursor:pointer;font-size:0.88rem;font-weight:600">
          + Toevoegen aan watchlist
        </button>
      </form>
    </div>
    <div id="server-offline-msg" style="display:none;background:#2d2208;border-radius:8px;padding:0.6rem 1rem;font-size:0.82rem;color:#FAC775;margin-top:0.5rem">
      Formulieren werken alleen als het dashboard via de server is geopend.
      Gebruik <strong>Volledig Dashboard.bat</strong> of <code>py main.py serve</code>.
    </div>
    <script>
    // Detecteer of we via server (http://) of als bestand (file://) zijn geopend
    (function() {{
      const isFile = window.location.protocol === 'file:';
      if (isFile) {{
        document.querySelectorAll('#add-watch-form, #remove-watch-form, #screen-form, #remove-form-wrap form').forEach(function(f) {{
          f.onsubmit = function(e) {{
            e.preventDefault();
            document.getElementById('server-offline-msg').style.display = 'block';
          }};
        }});
        document.getElementById('server-offline-msg').style.display = 'block';
      }}
    }})();
    </script>"""

    return f"""
    {kpis}
    {ready_banner}
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:0.65rem;margin-bottom:1.5rem">
      {cards}
    </div>
    {add_section}
    {screen_section}
    {remove_section}"""


# ── Tab: Nieuws ───────────────────────────────────────────────────────────

def news_tab_html(snapshot: dict | None) -> str:
    if not snapshot:
        return '<div class="banner banner-info">Nieuwsdata niet beschikbaar. Voer <code>py main.py run</code> uit.</div>'

    news = snapshot.get("news", {})
    if not news:
        return '<div class="banner banner-info">Geen nieuwsdata in snapshot. Voer <code>py main.py run</code> opnieuw uit.</div>'

    content = ""
    for ticker, articles in news.items():
        if not articles:
            continue
        color = TICKER_COLORS.get(ticker, "#666")
        name  = POSITIONS.get(ticker, {}).get("name", ticker)
        items_html = ""
        for a in articles:
            title = a.get("title", "").strip()
            src   = a.get("source", "")
            url   = a.get("url", "#")
            pub   = a.get("published_at", "")[:16].replace("T", " ") if a.get("published_at") else ""
            if not title:
                continue
            sentiment = a.get("sentiment", "neutraal")
            sent_col  = {"positief": "#378ADD", "negatief": "#F7C1C1"}.get(sentiment, "#555")
            sent_dot  = {"positief": "&#9650;", "negatief": "&#9660;"}.get(sentiment, "&#9472;")
            items_html += f"""
            <div class="news-item">
              <div class="news-title">
                <span style="color:{sent_col};margin-right:5px;font-size:0.7rem">{sent_dot}</span>
                <a href="{url}" target="_blank" style="color:#e0e0e0;text-decoration:none">{title}</a>
              </div>
              <div class="news-meta">{src} &nbsp;|&nbsp; {pub} &nbsp;|&nbsp;
                <span style="color:{sent_col}">{sentiment}</span></div>
            </div>"""

        if not items_html:
            continue

        content += f"""
        <div class="news-ticker-block">
          <div class="news-ticker-label" style="color:{color}">{ticker} — {name}</div>
          {items_html}
        </div>"""

    if not content:
        content = '<div style="color:#555;font-style:italic">Geen nieuwsartikelen beschikbaar.</div>'

    gen_at = snapshot.get("generated_at", "")[:16].replace("T", " ")
    return f"""
    <p style="color:#555;font-size:0.78rem;margin-bottom:1rem">Opgehaald: {gen_at} &nbsp;|&nbsp;
    Nieuws wordt automatisch bijgewerkt bij elke <code>run</code>.</p>
    {content}"""


# ── Koersdoelen progress bars (voor Overzicht tab) ───────────────────────

def target_progress_html(snapshot: dict | None) -> str:
    """Toont voor elke positie een visuele progressiebalk richting 2029-koersdoelen."""
    if not snapshot:
        return ""

    positions = snapshot.get("positions", {})
    rows = ""

    for ticker, targets in PRICE_TARGETS.items():
        p = positions.get(ticker, {})
        if "price" not in p:
            continue

        price    = float(p.get("price") or 0)
        cost     = float(POSITIONS.get(ticker, {}).get("cost_basis") or price)
        bear_t   = targets.get("bear", cost)
        base_t   = targets.get("base")
        bull_t   = targets.get("bull")
        curr_sym = "$" if p.get("currency", "USD") == "USD" else "&#8364;"
        color    = TICKER_COLORS.get(ticker, "#888")

        if not base_t or not bull_t:
            continue

        # Schaal: cost_basis = 0%, bull = 100%
        span = bull_t - cost
        if span <= 0:
            continue

        def pct_pos(val):
            return max(0.0, min(100.0, (val - cost) / span * 100.0))

        bear_pos    = pct_pos(bear_t)
        base_pos    = pct_pos(base_t)
        curr_pos    = pct_pos(price)

        # Kleur van de balk op basis van positie
        if price >= bull_t:
            bar_col = "#378ADD"
            status  = "BULL BEREIKT"
            st_col  = "#378ADD"
        elif price >= base_t:
            bar_col = "#85B7EB"
            status  = "BASE BEREIKT"
            st_col  = "#85B7EB"
        elif price >= base_t * 0.90:
            bar_col = "#FAC775"
            status  = "Nadert base"
            st_col  = "#FAC775"
        elif price >= cost:
            bar_col = "#378ADD"
            status  = f"+{(price-cost)/cost*100:.0f}% t.o.v. kostprijs"
            st_col  = "#378ADD"
        else:
            bar_col = "#F7C1C1"
            status  = f"{(price-cost)/cost*100:.0f}% onder kostprijs"
            st_col  = "#F7C1C1"

        rows += f"""
        <div style="margin-bottom:0.9rem">
          <div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:4px">
            <span><strong style="color:{color}">{ticker}</strong>
              <span style="color:#555;margin-left:6px">{p.get('name','')}</span></span>
            <span style="color:{st_col};font-weight:600;font-size:0.78rem">{status}</span>
          </div>
          <!-- Balk -->
          <div style="position:relative;height:22px;background:#12131a;border-radius:4px;overflow:visible">
            <!-- Voortgangsbalk -->
            <div style="position:absolute;left:0;top:0;width:{min(curr_pos,100):.1f}%;height:100%;
                        background:{bar_col};opacity:0.35;border-radius:4px"></div>
            <!-- Bear-markering -->
            <div style="position:absolute;left:{bear_pos:.1f}%;top:-2px;width:2px;height:26px;
                        background:#FAC775;opacity:0.7" title="Bear: {curr_sym}{bear_t}"></div>
            <!-- Base-markering -->
            <div style="position:absolute;left:{base_pos:.1f}%;top:-2px;width:2px;height:26px;
                        background:#85B7EB" title="Base: {curr_sym}{base_t}"></div>
            <!-- Huidige koers (druppel) -->
            <div style="position:absolute;left:calc({min(curr_pos,100):.1f}% - 5px);top:3px;
                        width:10px;height:16px;background:{bar_col};border-radius:3px;
                        border:2px solid #0e0f16" title="Nu: {curr_sym}{price:.2f}"></div>
          </div>
          <!-- Labels -->
          <div style="display:flex;justify-content:space-between;font-size:0.68rem;color:#444;margin-top:2px">
            <span>Kostprijs {curr_sym}{cost:.0f}</span>
            <span style="color:#FAC775">Bear {curr_sym}{bear_t}</span>
            <span style="color:#85B7EB">Base {curr_sym}{base_t}</span>
            <span>Bull {curr_sym}{bull_t}</span>
          </div>
        </div>"""

    if not rows:
        return ""

    return f"""
    <div class="section-title">Koersdoelen 2029</div>
    <p style="color:#555;font-size:0.78rem;margin-bottom:0.75rem">
      Progressiebalk van kostprijs naar bull-target. Oranje = bear, blauw = base. Aanpasbaar via PRICE_TARGETS in config.py.
    </p>
    <div>{rows}</div>"""


# ── Sector tab ────────────────────────────────────────────────────────────

def sector_tab_html(sector_data: dict | None) -> str:
    if not sector_data:
        return '<div class="banner banner-info">Sector-data niet beschikbaar. Voer <code>py main.py sectors</code> uit.</div>'

    sectors  = sector_data.get("sectors", [])
    hhi      = sector_data.get("hhi", 0)
    hhi_v    = sector_data.get("hhi_verdict", "")
    total    = sector_data.get("total_value_eur", 0)
    pos_det  = sector_data.get("position_details", {})

    hhi_col = "#F7C1C1" if hhi > 0.5 else "#FAC775" if hhi > 0.25 else "#378ADD"

    # Sector rijen
    sector_rows = ""
    for sd in sectors:
        col  = sd.get("color", "#888")
        r    = sd.get("weighted_return_pct", 0)
        rc   = "#378ADD" if r >= 0 else "#F7C1C1"
        rs   = "+" if r >= 0 else ""
        w    = sd.get("weight_pct", 0)
        # Position tags
        ticker_tags = " ".join(
            f'<span style="background:{TICKER_COLORS.get(t,"#444")}22;color:{TICKER_COLORS.get(t,"#888")};padding:1px 5px;border-radius:3px;font-size:0.7rem">{t}</span>'
            for t in sd.get("tickers", [])
        )
        sector_rows += f"""<tr>
          <td><span style="display:inline-block;width:10px;height:10px;background:{col};border-radius:2px;margin-right:6px"></span>
              <strong>{sd['name']}</strong></td>
          <td style="text-align:right;font-weight:700">{w:.1f}%</td>
          <td style="text-align:right">&#8364;{sd.get('value_eur',0):,.0f}</td>
          <td style="text-align:right;color:{rc}">{rs}{r:.1f}%</td>
          <td>{ticker_tags}</td>
        </tr>"""

    # Posities kleur-gecodeerd per sector (voor de donut legenda)
    pos_grid = ""
    for t, pd in pos_det.items():
        sec   = pd.get("sector", "Overig")
        sec_col = next((s["color"] for s in sectors if s["name"] == sec), "#666")
        tc    = TICKER_COLORS.get(t, "#888")
        r     = pd.get("ret_pct", 0)
        rc    = "#378ADD" if r >= 0 else "#F7C1C1"
        w     = pd.get("weight_pct", 0)
        pos_grid += f"""
        <div style="background:#1a1b24;border-radius:8px;padding:0.6rem 0.85rem;
                    border-left:3px solid {sec_col}">
          <div style="display:flex;justify-content:space-between">
            <strong style="color:{tc}">{t}</strong>
            <span style="color:{rc};font-weight:700">{r:+.1f}%</span>
          </div>
          <div style="font-size:0.72rem;color:#555;margin-top:2px">{sec} &nbsp;|&nbsp; {w:.1f}% portfolio</div>
        </div>"""

    return f"""
    <div style="display:flex;gap:0.75rem;margin-bottom:1rem;flex-wrap:wrap">
      <div style="background:#1a1b24;border-radius:8px;padding:0.75rem 1rem;flex:1;min-width:180px">
        <div style="font-size:0.72rem;color:#666">Sector HHI</div>
        <div style="font-size:1.5rem;font-weight:800;color:{hhi_col}">{hhi:.3f}</div>
        <div style="font-size:0.8rem;color:#aaa">{hhi_v}</div>
      </div>
      <div style="background:#1a1b24;border-radius:8px;padding:0.75rem 1rem;flex:1;min-width:180px">
        <div style="font-size:0.72rem;color:#666">Sectoren</div>
        <div style="font-size:1.5rem;font-weight:800">{len(sectors)}</div>
        <div style="font-size:0.8rem;color:#aaa">over {sum(len(s['tickers']) for s in sectors)} posities</div>
      </div>
    </div>

    <div style="display:grid;grid-template-columns:1fr 2fr;gap:1rem;margin-bottom:1.5rem">
      <div style="background:#1a1b24;border-radius:10px;padding:1rem">
        <div class="chart-title">Sector gewichten</div>
        <canvas id="chartSector" height="200"></canvas>
      </div>
      <div>
        <table style="width:100%;border-collapse:collapse;font-size:0.85rem">
          <thead><tr>
            <th style="text-align:left;font-size:0.72rem;color:#666;padding:0.3rem 0.5rem">Sector</th>
            <th style="text-align:right;font-size:0.72rem;color:#666">Gewicht</th>
            <th style="text-align:right;font-size:0.72rem;color:#666">Waarde EUR</th>
            <th style="text-align:right;font-size:0.72rem;color:#666">Rendement</th>
            <th style="font-size:0.72rem;color:#666">Posities</th>
          </tr></thead>
          <tbody>{sector_rows}</tbody>
        </table>
      </div>
    </div>

    <div class="section-title">Posities per sector</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:0.5rem">
      {pos_grid}
    </div>"""


# ── Transacties sectie (voor Journaal tab) ────────────────────────────────

def transactions_section_html() -> str:
    tx_path = DATA_DIR / "transactions.json"
    if not tx_path.exists():
        return """
        <div class="banner banner-info">Nog geen transacties vastgelegd. Gebruik:</div>
        <div style="background:#1a1b24;border-radius:8px;padding:0.75rem 1rem;font-family:monospace;font-size:0.82rem;color:#B5D4F4;margin-top:0.4rem">
          py main.py buy NVDA 10 205.50<br>
          py main.py sell TSM 5 420.00
        </div>"""

    try:
        with open(tx_path, encoding="utf-8") as f:
            tx_data = json.load(f)
    except Exception:
        return '<div class="banner banner-warn">Fout bij laden transacties.</div>'

    entries = sorted(tx_data.get("entries", []),
                     key=lambda x: x.get("datetime", ""), reverse=True)
    if not entries:
        return '<div style="color:#555;font-style:italic">Geen transacties gevonden.</div>'

    # Samenvatting
    buys  = sum(1 for e in entries if e.get("type") == "buy")
    sells = sum(1 for e in entries if e.get("type") == "sell")

    rows = ""
    for e in entries[:30]:
        dt      = e.get("datetime", "—")[:16].replace("T", " ")
        tx_type = e.get("type", "")
        ticker  = e.get("ticker", "")
        shares  = e.get("shares", 0)
        price   = e.get("price", 0)
        curr    = e.get("currency", "USD")
        sym     = "$" if curr == "USD" else "&#8364;"
        tc      = TICKER_COLORS.get(ticker, "#888")

        if tx_type == "buy":
            type_col  = "#378ADD"
            type_label = "KOOP"
        else:
            type_col  = "#FAC775"
            type_label = "VERKOOP"

        new_cb  = e.get("cost_basis_new")
        new_sh  = e.get("shares_new")
        realized = e.get("realized_gain")

        extra = ""
        if new_cb:
            extra += f'<span style="color:#555;margin-left:8px">Nieuwe kostprijs: {sym}{new_cb:.2f}</span>'
        if new_sh is not None:
            extra += f'<span style="color:#555;margin-left:8px">Totaal: {new_sh} aandelen</span>'
        if realized is not None:
            rc = "#378ADD" if realized >= 0 else "#F7C1C1"
            extra += f'<span style="color:{rc};margin-left:8px;font-weight:600">Gerealiseerd: {sym}{realized:+,.0f}</span>'

        note = e.get("note", "")

        rows += f"""
        <div style="background:#1a1b24;border-radius:8px;padding:0.65rem 1rem;margin-bottom:0.35rem">
          <div style="display:flex;align-items:center;gap:0.75rem;flex-wrap:wrap">
            <span style="font-size:0.7rem;color:#555">{dt}</span>
            <span style="color:{type_col};font-weight:700;font-size:0.78rem">{type_label}</span>
            <span style="color:{tc};font-weight:700">{ticker}</span>
            <span style="color:#aaa">{shares} aandelen @ {sym}{price:.2f}</span>
            {extra}
          </div>
          {"<div style='font-size:0.78rem;color:#555;margin-top:3px'>"+note+"</div>" if note else ""}
        </div>"""

    return f"""
    <div style="display:flex;gap:0.75rem;margin-bottom:0.75rem;flex-wrap:wrap">
      <div style="background:#1a1b24;border-radius:8px;padding:0.5rem 1rem;font-size:0.82rem">
        <span style="color:#666">Totaal: </span><strong>{len(entries)}</strong>
        &nbsp;|&nbsp; <span style="color:#378ADD">Kopen: {buys}</span>
        &nbsp;|&nbsp; <span style="color:#FAC775">Verkopen: {sells}</span>
      </div>
    </div>
    {rows}"""


# ── Pre-earnings banner (voor Overzicht tab) ──────────────────────────────

def pre_earnings_banner(earnings_data: dict | None) -> str:
    """Toont een banner als er earnings binnen 7 dagen zijn."""
    if not earnings_data:
        return ""
    upcoming = earnings_data.get("upcoming_45d", [])
    urgent   = [e for e in upcoming if e.get("days_until", 999) <= 7]
    if not urgent:
        return ""
    names = ", ".join(f'<strong style="color:#F7C1C1">{e["ticker"]}</strong> ({e["date"]}, over {e["days_until"]} dag{"en" if e["days_until"] != 1 else ""})' for e in urgent)
    return f'<div class="banner banner-alert">&#9888; Earnings deze week: {names}</div>'


# ── Volledig dashboard HTML bouwen ────────────────────────────────────────

# ── Notities grid helper ─────────────────────────────────────────────────

def _build_notes_grid(notes: dict) -> str:
    """Bouwt het notities-grid voor de Thesis-tab."""
    from config import POSITIONS as _POS
    cards = ""
    for ticker in _POS:
        note = notes.get(ticker, {})
        text = note.get("text", "") if isinstance(note, dict) else ""
        updated = note.get("updated_at", "")[:10] if isinstance(note, dict) else ""
        placeholder = "Nog geen notitie. Voeg toe via terminal of formulier."
        text_disp = text if text else f'<span style="color:#333">{placeholder}</span>'
        updated_str = f'Bijgewerkt: {updated}' if updated else ""
        name = _POS.get(ticker, {}).get("name", ticker)
        cards += f"""<div class="note-card">
  <div class="note-ticker">{ticker} <span style="color:#555;font-weight:400;font-size:0.78rem">{name}</span></div>
  <div class="note-text">{text_disp}</div>
  <div class="note-updated">{updated_str}</div>
</div>"""
    if not cards:
        return '<p style="color:#555">Geen posities geconfigureerd.</p>'
    return cards


# ── Analist grid helper ───────────────────────────────────────────────────

def _build_analyst_grid(analyst_blocks: dict) -> str:
    """Bouwt grid van analist-consensus blokken."""
    if not analyst_blocks:
        return '<p style="color:#555">Voer <code>py main.py valuation</code> uit om analist-data op te halen.</p>'
    items = ""
    for ticker, block in analyst_blocks.items():
        items += f"""<div style="background:#1a1b24;border-radius:10px;padding:1rem">
  <div style="font-weight:700;color:#e0e0e0;margin-bottom:0.3rem">{ticker}</div>
  {block}
</div>"""
    return items


# ── Bedrijfsprofiel tab ───────────────────────────────────────────────────

def profile_tab_html(profile_data: dict | None) -> str:
    if not profile_data:
        return '<p style="color:#555">Nog geen profiel-data. Voer <code>py main.py profile</code> uit.</p>'

    profiles = profile_data.get("profiles", {})
    if not profiles:
        return '<p style="color:#555">Geen profielen beschikbaar.</p>'

    cards = ""
    for ticker, p in profiles.items():
        if "error" in p:
            cards += f'<div class="card" style="padding:1rem"><strong>{ticker}</strong><br><span style="color:#F7C1C1">Fout: {p["error"][:60]}</span></div>'
            continue

        sector   = p.get("sector", "—")
        industry = p.get("industry", "—")
        country  = p.get("country", "—")
        mktcap   = p.get("marketcap_fmt") or "—"
        emp      = p.get("employees_fmt") or "—"
        website  = p.get("website", "")
        rev_dir  = p.get("revenue_direction", "—")
        rev_color = "#378ADD" if rev_dir == "↑" else "#F7C1C1" if rev_dir == "↓" else "#888"
        summary  = p.get("short_summary", "")
        name     = p.get("name", ticker)
        full_sum = p.get("summary", "")

        web_link = f'<a href="{website}" target="_blank" style="color:#378ADD;font-size:0.8rem">{website.replace("https://","").replace("http://","")}</a>' if website else ""

        # Collapsible omschrijving
        toggle_id = f"prof-{ticker}"
        if len(full_sum) > len(summary):
            expand_btn = f'<span onclick="toggleEl(\'{toggle_id}\')" style="color:#378ADD;cursor:pointer;font-size:0.78rem"> [meer]</span>'
            full_block = f'<div id="{toggle_id}" style="display:none;margin-top:0.5rem;color:#aaa;font-size:0.82rem;line-height:1.5">{full_sum}</div>'
        else:
            expand_btn = ""
            full_block = ""

        cards += f"""<div class="card" style="padding:1.25rem">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:0.75rem">
    <div>
      <strong style="font-size:1.05rem;color:#e0e0e0">{ticker}</strong>
      <span style="background:#1a2535;color:#85B7EB;padding:2px 8px;border-radius:4px;font-size:0.75rem;margin-left:8px">{sector}</span>
    </div>
    <span style="color:{rev_color};font-size:1.2rem;font-weight:600" title="Omzetrichting">{rev_dir}</span>
  </div>
  <div style="color:#bbb;font-size:0.85rem;margin-bottom:0.75rem">{name}</div>
  <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:0.5rem;margin-bottom:0.75rem">
    <div style="background:#0e0f16;padding:6px 10px;border-radius:4px;font-size:0.78rem">
      <div style="color:#555;font-size:0.7rem">LAND</div>
      <div style="color:#ccc">{country}</div>
    </div>
    <div style="background:#0e0f16;padding:6px 10px;border-radius:4px;font-size:0.78rem">
      <div style="color:#555;font-size:0.7rem">MEDEWERKERS</div>
      <div style="color:#ccc">{emp}</div>
    </div>
    <div style="background:#0e0f16;padding:6px 10px;border-radius:4px;font-size:0.78rem">
      <div style="color:#555;font-size:0.7rem">MKTCAP</div>
      <div style="color:#ccc">{mktcap}</div>
    </div>
  </div>
  <div style="color:#555;font-size:0.75rem;margin-bottom:0.4rem">{industry}</div>
  <div style="color:#aaa;font-size:0.82rem;line-height:1.5">{summary}{expand_btn}</div>
  {full_block}
  <div style="margin-top:0.75rem">{web_link}</div>
</div>"""

    gen = profile_data.get("generated_at", "")[:16].replace("T", " ")
    return f"""
<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:1rem;margin-bottom:1.5rem">
{cards}
</div>
<p style="color:#333;font-size:0.75rem">Laatste update: {gen} &nbsp;|&nbsp; <code>py main.py profile</code> om te vernieuwen</p>"""


# ── Rendement tab (TWRR) ─────────────────────────────────────────────────

def performance_tab_html(performance_data: dict | None) -> str:
    if not performance_data or "error" in performance_data:
        err = (performance_data or {}).get("error", "")
        return f'<p style="color:#555">Nog geen rendement-data. Voer <code>py main.py performance</code> uit.{(" — " + err) if err else ""}</p>'

    def _fmt(v):
        if v is None: return "—"
        col = "#378ADD" if v >= 0 else "#F7C1C1"
        sign = "+" if v >= 0 else ""
        return f'<span style="color:{col}">{sign}{v:.2f}%</span>'

    total      = performance_data.get("twrr_total", {})
    ytd        = performance_data.get("twrr_ytd", {})
    per_year   = performance_data.get("twrr_per_year", {})
    sp500_tot  = performance_data.get("sp500_total")
    sp500_ytd  = performance_data.get("sp500_ytd")
    alpha_tot  = performance_data.get("alpha_total")
    alpha_ytd  = performance_data.get("alpha_ytd")
    n_points   = performance_data.get("data_points", 0)
    n_tx       = performance_data.get("transactions_used", 0)

    twrr_t = total.get("twrr")
    twrr_y = ytd.get("twrr")
    start  = total.get("start_date", "—")
    end    = total.get("end_date", "—")

    kpi_html = ""
    for label, val in [
        ("TWRR Totaal", twrr_t),
        ("TWRR YTD", twrr_y),
        ("S&P 500 Totaal", sp500_tot),
        ("S&P 500 YTD", sp500_ytd),
        ("Alpha Totaal", alpha_tot),
        ("Alpha YTD", alpha_ytd),
    ]:
        kpi_html += f'<div class="kpi"><div class="kpi-label">{label}</div><div class="kpi-value">{_fmt(val)}</div></div>'

    # Per-jaar tabel
    jaar_rows = ""
    for yr, r in sorted(per_year.items()):
        jaar_rows += f'<tr><td>{yr}</td><td style="text-align:right">{_fmt(r)}</td></tr>'

    jaar_tabel = f"""
<div class="section-title" style="margin-top:1.5rem">TWRR per jaar</div>
<table class="positions-table" style="max-width:300px">
  <thead><tr><th>Jaar</th><th style="text-align:right">Rendement</th></tr></thead>
  <tbody>{jaar_rows}</tbody>
</table>""" if jaar_rows else ""

    gen = performance_data.get("generated_at", "")[:16].replace("T", " ")
    alpha_verdict = ""
    if alpha_tot is not None:
        if alpha_tot > 2:
            alpha_verdict = '<span style="color:#378ADD">&#10003; Je portfolio versloeg de S&amp;P 500</span>'
        elif alpha_tot < -2:
            alpha_verdict = '<span style="color:#F7C1C1">&#10007; S&amp;P 500 presteerde beter dan je portfolio</span>'
        else:
            alpha_verdict = '<span style="color:#888">~ Portfolio in lijn met S&amp;P 500</span>'

    return f"""
<div class="kpi-grid">{kpi_html}</div>
<p style="color:#888;font-size:0.82rem;margin:0.75rem 0">{alpha_verdict}</p>
<p style="color:#555;font-size:0.78rem">Meetperiode: {start} t/m {end} &nbsp;|&nbsp; {n_points} datapunten &nbsp;|&nbsp; {n_tx} transacties verwerkt</p>
{jaar_tabel}
<p style="color:#333;font-size:0.75rem;margin-top:1.5rem">TWRR = Time-Weighted Rate of Return — gecorrigeerd voor aankopen/verkopen. Laatste update: {gen}</p>"""


# ── Freshness statusbalk ──────────────────────────────────────────────────

def freshness_bar_html(snapshot: dict) -> str:
    """Dunne statusbalk boven de tabs: data-tijdstip + ok/failed tellers."""
    dq = snapshot.get("data_quality", {})
    if not dq:
        # Geen kwaliteitsdata (oude snapshot) — probeer uit generated_at te lezen
        gen = snapshot.get("generated_at", "")[:16].replace("T", " ")
        return f'<div class="freshness-bar freshness-ok">&#9679; Data {gen}</div>'

    fetched   = dq.get("fetched_at", snapshot.get("generated_at", "")[:16].replace("T", " "))
    total     = dq.get("total", 0)
    ok        = dq.get("ok", total)
    failed    = dq.get("failed_tickers", [])
    all_ok    = dq.get("all_ok", True)

    if all_ok:
        return f'<div class="freshness-bar freshness-ok">&#9679; Data {fetched} &nbsp;&#8212;&nbsp; {total}/{total} posities &#10003;</div>'
    else:
        failed_str = ", ".join(failed)
        cls = "freshness-warn" if len(failed) / max(total, 1) <= 0.3 else "freshness-err"
        return f'<div class="freshness-bar {cls}">&#9888; Data {fetched} &nbsp;&#8212;&nbsp; {ok}/{total} posities &nbsp;|&nbsp; Mislukt: {failed_str}</div>'


# ── Notities blok voor Thesis-tab ────────────────────────────────────────

def _load_position_notes() -> dict:
    """Laadt data/position_notes.json. Retourneert {} als niet gevonden."""
    notes_path = DATA_DIR / "position_notes.json"
    if notes_path.exists():
        try:
            with open(notes_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def note_form_html(ticker: str, current_note: str, server_mode: bool = False) -> str:
    """Formulier voor het opslaan van een per-positie notitie. Alleen zichtbaar in server-modus."""
    if not server_mode:
        return ""
    esc = current_note.replace('"', '&quot;').replace('<', '&lt;')
    return f"""<form action="http://localhost:8765/update-note" method="POST" style="margin-top:0.5rem">
  <input type="hidden" name="ticker" value="{ticker}">
  <textarea name="note_text" rows="2" placeholder="Noteer je investeringsthesis, exit-criteria..." style="width:100%;background:#0e0f16;color:#ccc;border:1px solid #1e2028;border-radius:4px;padding:6px;font-size:0.8rem;resize:vertical">{esc}</textarea>
  <button type="submit" style="margin-top:4px;background:#1a2535;color:#85B7EB;border:none;padding:4px 12px;border-radius:4px;cursor:pointer;font-size:0.78rem">Opslaan</button>
</form>"""


# ── Analist-blok voor Waardering-tab (uitbreiding) ───────────────────────

def _analyst_block(v: dict) -> str:
    """Geeft een analist-consensus blokje terug voor één positie."""
    rec   = v.get("analyst_recommendation") or ""
    color = v.get("analyst_rec_color") or "#888"
    count = v.get("analyst_count")
    mean  = v.get("analyst_target_mean")
    high  = v.get("analyst_target_high")
    low   = v.get("analyst_target_low")
    curr  = v.get("current_price", 0) or 0

    if not rec and mean is None:
        return '<div style="color:#333;font-size:0.78rem">Geen analist-data beschikbaar</div>'

    count_str = f"({count} analisten)" if count else ""
    target_str = ""
    if mean is not None:
        upside = round((mean - curr) / curr * 100, 1) if curr else None
        up_col = "#378ADD" if (upside or 0) >= 0 else "#F7C1C1"
        up_str = f'<span style="color:{up_col}"> ({upside:+.1f}%)</span>' if upside is not None else ""
        low_s  = f"${low:.0f}" if low else "—"
        high_s = f"${high:.0f}" if high else "—"
        target_str = f'Target: <strong style="color:#e0e0e0">${mean:.0f}</strong>{up_str} &nbsp; bandbreedte: {low_s} – {high_s}'

    return f"""<div style="background:#0e0f16;border-left:3px solid {color};padding:8px 12px;border-radius:0 4px 4px 0;margin-top:0.5rem;font-size:0.82rem">
  <span style="color:{color};font-weight:600">&#9679; {rec}</span> <span style="color:#555">{count_str}</span>
  <br><span style="color:#888">{target_str}</span>
</div>"""


def build_dashboard(history: dict, snapshot: dict,
                    thesis_data: dict | None      = None,
                    earnings_data: dict | None    = None,
                    peer_data: dict | None        = None,
                    valuation_data: dict | None   = None,
                    corr_data: dict | None        = None,
                    scenario_data: dict | None    = None,
                    benchmark_data: dict | None   = None,
                    dividend_data: dict | None    = None,
                    fiscal_data: dict | None      = None,
                    sector_data: dict | None      = None,
                    profile_data: dict | None     = None,
                    performance_data: dict | None = None) -> str:

    entries   = history.get("entries", [])
    positions = snapshot.get("positions", {})
    summary   = snapshot.get("summary", {})
    macro     = snapshot.get("macro", {})
    now       = datetime.now()

    total_val = summary.get("total_value_eur", 0)
    gain_pct  = summary.get("total_gain_pct", 0)
    gain_abs  = summary.get("total_gain_eur", 0)
    gain_col  = "#378ADD" if gain_pct >= 0 else "#F7C1C1"
    gain_sign = "+" if gain_pct >= 0 else ""

    vix    = macro.get("VIX", {}).get("value", "—")
    eurusd = macro.get("EUR/USD", {}).get("value", "—")
    sp500  = macro.get("S&P 500", {}).get("value", "—")
    wti    = macro.get("WTI Olie", {}).get("value", "—")
    aex    = macro.get("AEX", {}).get("value", "—")

    def kpi(label, value, sub="", color="#e0e0e0"):
        return f'<div class="kpi"><div class="kpi-label">{label}</div><div class="kpi-value" style="color:{color}">{value}</div><div class="kpi-sub">{sub}</div></div>'

    kpi_html = (
        kpi("Portefeuillewaarde", f"&#8364;{total_val:,.0f}", f"{gain_sign}{gain_pct:.1f}% totaal", gain_col) +
        kpi("Totaal rendement", f"&#8364;{gain_sign}{gain_abs:,.0f}", "ongerealiseerd") +
        kpi("VIX", f"{vix:.1f}" if isinstance(vix, float) else str(vix), "volatiliteitsindex") +
        kpi("EUR/USD", f"{eurusd:.4f}" if isinstance(eurusd, float) else str(eurusd), "wisselkoers") +
        kpi("S&P 500", f"{sp500:,.0f}" if isinstance(sp500, float) else str(sp500), "index") +
        kpi("WTI Olie", f"${wti:.2f}" if isinstance(wti, float) else str(wti), "per vat") +
        kpi("AEX", f"{aex:,.0f}" if isinstance(aex, float) else str(aex), "index")
    )

    # ── Pre-earnings banner ────────────────────────────────────────────────
    earnings_banner = pre_earnings_banner(earnings_data)

    # ── Chart data ─────────────────────────────────────────────────────────
    port_chart = build_portfolio_chart_data(entries)
    entries_30 = entries[-30:]
    labels_30  = [e["date"] for e in entries_30]

    ticker_datasets = []
    for ticker in POSITIONS:
        color = TICKER_COLORS.get(ticker, "#888")
        gains = [e.get("positions", {}).get(ticker, {}).get("gain_pct") for e in entries_30]
        ticker_datasets.append({
            "label":           ticker,
            "data":            gains,
            "borderColor":     color,
            "backgroundColor": color + "22",
            "tension":         0.3,
            "pointRadius":     2,
            "fill":            False,
        })

    # ── Benchmark chart data ───────────────────────────────────────────────
    bench_chart_data = {}
    bench_chart_labels = []
    if benchmark_data:
        cd = benchmark_data.get("chart_data", {})
        bench_chart_labels = cd.get("labels", [])
        bench_chart_data = {k: v for k, v in cd.items() if k != "labels"}

    # ── Positietabel ───────────────────────────────────────────────────────
    pos_rows = ""
    for ticker, p in positions.items():
        if "price" not in p:
            continue
        curr    = "$" if p["currency"] == "USD" else "&#8364;"
        day_chg = p.get("day_change_pct", 0) or 0
        gain_p  = p.get("gain_pct", 0) or 0
        gain_a  = p.get("gain_abs", 0) or 0
        dc_col  = "#378ADD" if day_chg >= 0 else "#F7C1C1"
        gp_col  = "#378ADD" if gain_p  >= 0 else "#F7C1C1"
        targets = PRICE_TARGETS.get(ticker, {})
        base_tgt = targets.get("base")
        upside   = round((base_tgt - p["price"]) / p["price"] * 100, 1) if base_tgt else None
        up_str   = f"{upside:+.1f}%" if upside is not None else "—"
        up_col   = "#378ADD" if (upside or 0) >= 0 else "#F7C1C1"

        pos_rows += f"""<tr>
          <td><strong>{ticker}</strong><br><small style="color:#555">{p.get('name','')}</small></td>
          <td style="text-align:right">{curr}{p['price']:,.2f}</td>
          <td style="text-align:center;color:{dc_col}">{day_chg:+.2f}%</td>
          <td style="text-align:right">{p.get('shares',0)}</td>
          <td style="text-align:right">{curr}{p.get('value',0):,.0f}</td>
          <td style="text-align:center;color:{gp_col}">{gain_p:+.1f}%</td>
          <td style="text-align:right;color:{gp_col}">{curr}{gain_a:+,.0f}</td>
          <td style="text-align:center;color:{up_col}">{up_str}</td>
          <td style="text-align:center;color:#555">{p['currency']}</td>
        </tr>"""

    # ── Koersdoelen progress bars + target alerts ──────────────────────────
    target_html   = target_progress_html(snapshot)

    # Target alerts ophalen uit alerts.json
    target_alerts_banner = ""
    alerts_json = _load_json(DATA_DIR / "alerts.json")
    if alerts_json:
        t_alerts = alerts_json.get("target_alerts", [])
        if t_alerts:
            items = " &nbsp;|&nbsp; ".join(
                f'<strong style="color:#85B7EB">{a["ticker"]}</strong>: {a["message"]}'
                for a in t_alerts
            )
            target_alerts_banner = f'<div class="banner banner-info" style="margin-bottom:0.75rem">&#127919; Koersdoel-signalen: {items}</div>'

    # ── Tab content ────────────────────────────────────────────────────────
    thesis_html     = thesis_section_html(thesis_data)
    earnings_html   = earnings_section_html(earnings_data)
    peers_html      = peer_tab_html(peer_data)
    valuation_html  = valuation_tab_html(valuation_data)
    corr_html       = correlation_tab_html(corr_data)
    scenario_html   = scenario_tab_html(scenario_data)
    benchmark_html  = benchmark_tab_html(benchmark_data)
    dividend_html   = dividend_tab_html(dividend_data)
    fiscal_html     = fiscal_tab_html(fiscal_data)
    sector_html     = sector_tab_html(sector_data)
    currency_html   = currency_tab_html(_load_json(DATA_DIR / "currency.json"))
    watchlist_html  = watchlist_tab_html()
    journal_html    = journal_tab_html()
    transactions_html = transactions_section_html()
    news_html       = news_tab_html(snapshot)
    profile_html    = profile_tab_html(profile_data)
    performance_html = performance_tab_html(performance_data)
    freshness_html  = freshness_bar_html(snapshot)

    # ── Analist consensus uitbreiden in Waardering-tab ─────────────────────
    # Voeg analist-blokken toe aan valuation_html via post-processing of inline
    # We berekenen dit apart en hangen het in de Waardering-tab
    analyst_blocks = {}
    if valuation_data:
        for t, v in valuation_data.get("valuations", {}).items():
            if "error" not in v:
                analyst_blocks[t] = _analyst_block(v)

    # ── Per-positie notities (voor Thesis-tab) ────────────────────────────
    position_notes = _load_position_notes()

    # Bepaal of we in server-modus zijn (position_notes.json schrijfbaar)
    _server_mode = True  # In dashboard altijd true; JS detecteert file:// voor formulier

    # Benchmark chart datasets
    bench_colors = {"S&P 500": "#FAC775", "MSCI World": "#85B7EB", "AEX": "#B5D4F4", "Nasdaq": "#F7A35C"}
    bench_datasets_js = []
    for name, series in bench_chart_data.items():
        if name == "portfolio":
            bench_datasets_js.append({
                "label": "Portfolio",
                "data": series,
                "borderColor": "#378ADD",
                "backgroundColor": "#378ADD22",
                "tension": 0.3,
                "pointRadius": 1,
                "fill": False,
                "borderWidth": 2,
            })
        else:
            col = bench_colors.get(name, "#888")
            bench_datasets_js.append({
                "label": name,
                "data": series,
                "borderColor": col,
                "borderDash": [4, 3],
                "tension": 0.3,
                "pointRadius": 0,
                "fill": False,
                "borderWidth": 1.5,
            })

    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Portfolio Dashboard — {OWNER_NAME}</title>
  <style>{DASHBOARD_CSS}</style>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
</head>
<body>

{freshness_html}

<div class="topbar">
  <h1>&#128202; Portfolio Dashboard</h1>
  <div class="topbar-meta">{OWNER_NAME} &nbsp;|&nbsp; {now.strftime('%d-%m-%Y %H:%M')}</div>
</div>

<!-- Tab groepen -->
<div class="tab-groups" id="tab-groups">
  <div class="tab-group active" data-group="analyse"   onclick="showGroup('analyse',this)">Analyse</div>
  <div class="tab-group"        data-group="kansen"    onclick="showGroup('kansen',this)">Kansen</div>
  <div class="tab-group"        data-group="risico"    onclick="showGroup('risico',this)">Risico</div>
  <div class="tab-group"        data-group="beheer"    onclick="showGroup('beheer',this)">Beheer</div>
</div>

<div class="tabs" id="tab-bar">
  <div class="tab active"  data-group="analyse" onclick="showTab('overzicht',this)">Overzicht</div>
  <div class="tab"         data-group="analyse" onclick="showTab('grafieken',this)">Grafieken</div>
  <div class="tab"         data-group="analyse" onclick="showTab('thesis',this)">Thesis</div>
  <div class="tab"         data-group="analyse" onclick="showTab('profiel',this)">Profiel</div>
  <div class="tab"         data-group="analyse" onclick="showTab('rendement',this)">Rendement</div>
  <div class="tab"         data-group="kansen"  onclick="showTab('watchlist',this)" style="display:none">Watchlist</div>
  <div class="tab"         data-group="kansen"  onclick="showTab('waardering',this)" style="display:none">Waardering</div>
  <div class="tab"         data-group="kansen"  onclick="showTab('earnings',this)" style="display:none">Earnings</div>
  <div class="tab"         data-group="kansen"  onclick="showTab('benchmark',this)" style="display:none">Benchmark</div>
  <div class="tab"         data-group="kansen"  onclick="showTab('peers',this)" style="display:none">Peers</div>
  <div class="tab"         data-group="risico"  onclick="showTab('correlaties',this)" style="display:none">Correlaties</div>
  <div class="tab"         data-group="risico"  onclick="showTab('scenarios',this)" style="display:none">Scenario's</div>
  <div class="tab"         data-group="risico"  onclick="showTab('sectoren',this)" style="display:none">Sectoren</div>
  <div class="tab"         data-group="risico"  onclick="showTab('valuta',this)" style="display:none">Valuta</div>
  <div class="tab"         data-group="beheer"  onclick="showTab('dividenden',this)" style="display:none">Dividenden</div>
  <div class="tab"         data-group="beheer"  onclick="showTab('fiscaal',this)" style="display:none">Fiscaal</div>
  <div class="tab"         data-group="beheer"  onclick="showTab('journaal',this)" style="display:none">Journaal</div>
  <div class="tab"         data-group="beheer"  onclick="showTab('nieuws',this)" style="display:none">Nieuws</div>
</div>

<!-- TAB: Overzicht -->
<div id="tab-overzicht" class="panel active content">
  {earnings_banner}
  {target_alerts_banner}
  <div class="kpi-grid">{kpi_html}</div>
  <div class="section-title">Posities</div>
  <table class="positions-table">
    <thead><tr>
      <th>Naam</th><th style="text-align:right">Koers</th><th style="text-align:center">Dag %</th>
      <th style="text-align:right">Aandelen</th><th style="text-align:right">Waarde</th>
      <th style="text-align:center">Rendement %</th><th style="text-align:right">Winst/Verlies</th>
      <th style="text-align:center">Upside (base)</th><th>Valuta</th>
    </tr></thead>
    <tbody>{pos_rows}</tbody>
  </table>
  {target_html}
</div>

<!-- TAB: Grafieken -->
<div id="tab-grafieken" class="panel content">
  <div class="charts-grid">
    <div class="chart-card" style="grid-column:1/-1">
      <div class="chart-title">Portefeuillewaarde (EUR) — afgelopen {len(entries)} dagen</div>
      <canvas id="chartPortfolio" height="80"></canvas>
    </div>
    <div class="chart-card" style="grid-column:1/-1">
      <div class="chart-title">Totaal rendement per positie (%) — afgelopen 30 dagen</div>
      <canvas id="chartPositions" height="80"></canvas>
    </div>
  </div>
</div>

<!-- TAB: Thesis -->
<div id="tab-thesis" class="panel content">
  <div class="section-title">Thesis Thermometer</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Score = gewogen % van geslaagde thesis-checks (yfinance fundamentals).</p>
  {thesis_html}
  <div class="section-title" style="margin-top:2rem">Per-positie Notities</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Sla je investeringsthesis, exit-criteria of reminders op per positie. Via terminal: <code>py main.py note-ticker NVDA "tekst"</code></p>
  <div id="notities-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:0.75rem">
    {_build_notes_grid(position_notes)}
  </div>
</div>

<!-- TAB: Earnings -->
<div id="tab-earnings" class="panel content">
  <div class="section-title">Earnings Kalender</div>
  {earnings_html}
</div>

<!-- TAB: Profiel -->
<div id="tab-profiel" class="panel content">
  <div class="section-title">Bedrijfsprofiel</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Wat doet elk bedrijf in je portfolio? Omschrijving, sector, marktkapitalisatie en omzetrichting. Vernieuwen: <code>py main.py profile</code></p>
  {profile_html}
</div>

<!-- TAB: Rendement -->
<div id="tab-rendement" class="panel content">
  <div class="section-title">Portfolio Rendement (TWRR)</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Time-Weighted Rate of Return — gecorrigeerd voor bij-/verkopen. Alpha = jouw rendement minus S&amp;P 500.</p>
  {performance_html}
</div>

<!-- TAB: Peers -->
<div id="tab-peers" class="panel content">
  <div class="section-title">Peer Vergelijking</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Portfolio-aandeel vs 2–3 sectorgenoten op 7 metrics. &#10003; = beter, ~ = vergelijkbaar, &#10007; = slechter.</p>
  {peers_html}
</div>

<!-- TAB: Waardering -->
<div id="tab-waardering" class="panel content">
  <div class="section-title">Reele Waardeschatting</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Model A (forward EPS x sector P/E, 60%) + PEG-1 (40%). Margin of safety = (fair value - koers) / fair value.</p>
  {valuation_html}
  <div class="section-title" style="margin-top:2rem">Analist Consensus</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Gemiddeld analistentarget, bandbreedte en buy/hold/sell consensus. Kalibreer je eigen waardering tegen marktconsensus.</p>
  <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:0.75rem">
    {_build_analyst_grid(analyst_blocks)}
  </div>
</div>

<!-- TAB: Correlaties -->
<div id="tab-correlaties" class="panel content">
  <div class="section-title">Macro Correlatie Analyse</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Pearson correlatie posities x macro-factoren (90 dagen dagelijkse returns). Beta via OLS-regressie.</p>
  {corr_html}
</div>

<!-- TAB: Scenario's -->
<div id="tab-scenarios" class="panel content">
  <div class="section-title">Scenario Analyse</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Portfolio-impact (EUR en %) onder 5 macro-shockscenarios. Gebaseerd op historische betas + EUR/USD-translatie.</p>
  {scenario_html}
</div>

<!-- TAB: Benchmark -->
<div id="tab-benchmark" class="panel content">
  <div class="section-title">Benchmark Vergelijking</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Portfolio rendement vs S&P 500, MSCI World (IWDA.AS in EUR), AEX en Nasdaq. Alpha = portfolio - benchmark.</p>
  {benchmark_html}
</div>

<!-- TAB: Dividenden -->
<div id="tab-dividenden" class="panel content">
  <div class="section-title">Dividend Tracker</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Dividendinkomen, yield on cost en ex-dividend datums per positie.</p>
  {dividend_html}
</div>

<!-- TAB: Fiscaal -->
<div id="tab-fiscaal" class="panel content">
  <div class="section-title">Fiscaal Overzicht</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">Kostprijs, ongerealiseerde winst, Box 3 schatting en rebalancing advies op basis van doelgewichten.</p>
  {fiscal_html}
</div>

<!-- TAB: Sectoren -->
<div id="tab-sectoren" class="panel content">
  <div class="section-title">Sector Concentratie</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">
    Gewichten, rendementen en concentratie per sector. HHI &gt; 0.5 = hoog geconcentreerd.
  </p>
  {sector_html}
</div>

<!-- TAB: Valuta -->
<div id="tab-valuta" class="panel content">
  <div class="section-title">EUR/USD Valutablootstelling</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">
    Als Nederlander met overwegend USD-portfolio is valutarisico de verborgen risicofactor.
    Dit tabblad toont je exacte blootstelling en wat EUR/USD-bewegingen met je koopkracht doen.
  </p>
  {currency_html}
</div>

<!-- TAB: Watchlist -->
<div id="tab-watchlist" class="panel content">
  <div class="section-title">Watchlist Doorlichting</div>
  <p style="color:#555;font-size:0.82rem;margin-bottom:1rem">
    Kluis-code scores voor alle watchlist-namen. Groen = Toelaten, Oranje = Nader onderzoeken.
    Klik op een kaart voor het volledige rapport. Voer <code>py main.py watchlist</code> uit om te vernieuwen.
  </p>
  {watchlist_html}
</div>

<!-- TAB: Journaal -->
<div id="tab-journaal" class="panel content">
  <div class="section-title">Portfolio Journaal</div>
  {journal_html}
  <div class="section-title">Transactielog</div>
  {transactions_html}
</div>

<!-- TAB: Nieuws -->
<div id="tab-nieuws" class="panel content">
  <div class="section-title">Nieuws per Positie</div>
  {news_html}
</div>

<script>
// ── Tab groepen ──────────────────────────────────────────────────────────
function showGroup(groupName, el) {{
  // Update groep-knoppen
  document.querySelectorAll('.tab-group').forEach(g => g.classList.remove('active'));
  if (el) el.classList.add('active');

  // Toon/verberg tabs op basis van groep
  const allTabs = document.querySelectorAll('#tab-bar .tab');
  allTabs.forEach(t => {{
    t.style.display = t.dataset.group === groupName ? '' : 'none';
  }});

  // Klik automatisch op eerste zichtbare tab
  const firstVisible = document.querySelector('#tab-bar .tab[data-group="' + groupName + '"]');
  if (firstVisible) firstVisible.click();

  // Sla actieve groep op
  try {{ localStorage.setItem('portfolio-active-group', groupName); }} catch(e) {{}}
}}

// ── Tab switching ───────────────────────────────────────────────────────
function showTab(name, el) {{
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  const panel = document.getElementById('tab-' + name);
  if (panel) panel.classList.add('active');
  if (el) el.classList.add('active');
}}

// ── toggleEl helper voor collapsible omschrijvingen ─────────────────────
function toggleEl(id) {{
  const el = document.getElementById(id);
  if (el) el.style.display = el.style.display === 'none' ? 'block' : 'none';
}}

// ── Herstel laatste actieve groep uit localStorage ──────────────────────
(function() {{
  try {{
    const saved = localStorage.getItem('portfolio-active-group') || 'analyse';
    const grpEl = document.querySelector('.tab-group[data-group="' + saved + '"]');
    if (grpEl) showGroup(saved, grpEl);
  }} catch(e) {{
    showGroup('analyse', document.querySelector('.tab-group[data-group="analyse"]'));
  }}
}})();

// ── Chart defaults ──────────────────────────────────────────────────────
Chart.defaults.color = '#666';
Chart.defaults.borderColor = '#1e2028';
Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";

const portLabels   = {json.dumps(port_chart['labels'])};
const portValues   = {json.dumps(port_chart['values'])};
const labels30     = {json.dumps(labels_30)};
const tickerData   = {json.dumps(ticker_datasets)};
const benchLabels  = {json.dumps(bench_chart_labels)};
const benchDatasets = {json.dumps(bench_datasets_js)};

// ── Portfolio waarde grafiek ────────────────────────────────────────────
new Chart(document.getElementById('chartPortfolio'), {{
  type: 'line',
  data: {{
    labels: portLabels,
    datasets: [{{
      label: 'Portefeuillewaarde (EUR)',
      data: portValues,
      borderColor: '#378ADD',
      backgroundColor: '#378ADD22',
      tension: 0.3, fill: true,
      pointRadius: portValues.length <= 30 ? 3 : 1,
    }}]
  }},
  options: {{
    responsive: true,
    interaction: {{ mode: 'index', intersect: false }},
    plugins: {{
      legend: {{ display: false }},
      tooltip: {{ callbacks: {{ label: ctx => 'EUR ' + ctx.parsed.y.toLocaleString('nl-NL', {{maximumFractionDigits:0}}) }} }}
    }},
    scales: {{
      y: {{ grid: {{ color: '#1e2028' }}, ticks: {{ callback: v => 'EUR ' + v.toLocaleString('nl-NL', {{maximumFractionDigits:0}}) }} }},
      x: {{ grid: {{ display: false }}, ticks: {{ maxTicksLimit: 10 }} }}
    }}
  }}
}});

// ── Positie rendement grafiek ───────────────────────────────────────────
new Chart(document.getElementById('chartPositions'), {{
  type: 'line',
  data: {{
    labels: labels30,
    datasets: tickerData.map(d => ({{ ...d, data: d.data.slice(-30) }}))
  }},
  options: {{
    responsive: true,
    interaction: {{ mode: 'index', intersect: false }},
    plugins: {{ legend: {{ position: 'bottom' }} }},
    scales: {{
      y: {{ grid: {{ color: '#1e2028' }}, ticks: {{ callback: v => v + '%' }} }},
      x: {{ grid: {{ display: false }}, ticks: {{ maxTicksLimit: 10 }} }}
    }}
  }}
}});

// ── Benchmark vergelijkingsgrafiek (lazy: alleen renderen als tab actief) ──
let benchChartCreated = false;
function maybeBenchChart() {{
  if (benchChartCreated || !benchLabels.length || !benchDatasets.length) return;
  const el = document.getElementById('chartBenchmark');
  if (!el) return;
  benchChartCreated = true;
  new Chart(el, {{
    type: 'line',
    data: {{ labels: benchLabels, datasets: benchDatasets }},
    options: {{
      responsive: true,
      spanGaps: true,
      interaction: {{ mode: 'index', intersect: false }},
      plugins: {{
        legend: {{ position: 'bottom' }},
        tooltip: {{ callbacks: {{ label: ctx => ctx.dataset.label + ': ' + (ctx.parsed.y != null ? ctx.parsed.y.toFixed(2) + '%' : '—') }} }}
      }},
      scales: {{
        y: {{ grid: {{ color: '#1e2028' }}, ticks: {{ callback: v => v.toFixed(1) + '%' }} }},
        x: {{ grid: {{ display: false }}, ticks: {{ maxTicksLimit: 10 }} }}
      }}
    }}
  }});
}}

// ── Sector donut grafiek (lazy) ─────────────────────────────────────────
const sectorChartData = {json.dumps(sector_data.get("chart_data", {}) if sector_data else {})};
let sectorChartCreated = false;
function maybeSectorChart() {{
  if (sectorChartCreated || !sectorChartData.labels || !sectorChartData.labels.length) return;
  const el = document.getElementById('chartSector');
  if (!el) return;
  sectorChartCreated = true;
  new Chart(el, {{
    type: 'doughnut',
    data: {{
      labels: sectorChartData.labels,
      datasets: [{{
        data: sectorChartData.weights,
        backgroundColor: sectorChartData.colors || [],
        borderColor: '#0e0f16',
        borderWidth: 2,
      }}]
    }},
    options: {{
      responsive: true,
      cutout: '60%',
      plugins: {{
        legend: {{ position: 'bottom', labels: {{ color: '#888', font: {{ size: 11 }} }} }},
        tooltip: {{ callbacks: {{ label: ctx => ctx.label + ': ' + ctx.parsed.toFixed(1) + '%' }} }}
      }}
    }}
  }});
}}

// Controleer bij tab switch (lazy charts)
const _origShowTab = showTab;
window.showTab = function(name, el) {{
  _origShowTab(name, el);
  if (name === 'benchmark') {{ setTimeout(maybeBenchChart, 50); }}
  if (name === 'sectoren')  {{ setTimeout(maybeSectorChart, 50); }}
}};
</script>
</body>
</html>"""


# ── Main ──────────────────────────────────────────────────────────────────

def run(snapshot: dict | None         = None,
        thesis_data: dict | None      = None,
        earnings_data: dict | None    = None,
        peer_data: dict | None        = None,
        valuation_data: dict | None   = None,
        corr_data: dict | None        = None,
        scenario_data: dict | None    = None,
        benchmark_data: dict | None   = None,
        dividend_data: dict | None    = None,
        fiscal_data: dict | None      = None,
        sector_data: dict | None      = None,
        profile_data: dict | None     = None,
        performance_data: dict | None = None) -> str:
    logger.info("=== Agent 7: Dashboard ===")

    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if not snap_path.exists():
            raise FileNotFoundError("Voer eerst Agent 1 uit (py main.py run).")
        snapshot = _load_json(snap_path)

    # Laad alle beschikbare data-bestanden als niet doorgegeven
    if thesis_data      is None: thesis_data      = _load_json(DATA_DIR / "thesis_scores.json")
    if earnings_data    is None: earnings_data    = _load_json(DATA_DIR / "earnings_calendar.json")
    if peer_data        is None: peer_data        = _load_json(DATA_DIR / "peer_comparison.json")
    if valuation_data   is None: valuation_data   = _load_json(DATA_DIR / "valuation.json")
    if corr_data        is None: corr_data        = _load_json(DATA_DIR / "macro_correlation.json")
    if scenario_data    is None: scenario_data    = _load_json(DATA_DIR / "scenario_analysis.json")
    if benchmark_data   is None: benchmark_data   = _load_json(DATA_DIR / "benchmark.json")
    if dividend_data    is None: dividend_data    = _load_json(DATA_DIR / "dividends.json")
    if fiscal_data      is None: fiscal_data      = _load_json(DATA_DIR / "fiscal.json")
    if sector_data      is None: sector_data      = _load_json(DATA_DIR / "sector_analysis.json")
    if profile_data     is None: profile_data     = _load_json(DATA_DIR / "company_profiles.json")
    if performance_data is None: performance_data = _load_json(DATA_DIR / "performance.json")

    history = update_history(snapshot)
    html    = build_dashboard(
        history, snapshot, thesis_data, earnings_data,
        peer_data, valuation_data, corr_data, scenario_data,
        benchmark_data, dividend_data, fiscal_data, sector_data,
        profile_data, performance_data,
    )

    OUTPUT_DIR.mkdir(exist_ok=True)
    out_path = OUTPUT_DIR / "dashboard.html"
    out_path.write_text(html, encoding="utf-8")
    logger.info(f"Dashboard opgeslagen => {out_path}")
    return str(out_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    path = run()
    print(f"\nDashboard: {path}")
