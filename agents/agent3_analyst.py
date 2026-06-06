"""Agent 3 — Analyst (pure Python HTML generator)
Zet marktdata + alerts om naar een dagbriefing HTML. Geen externe API nodig.
Output: output/briefing_YYYY-MM-DD.html
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import DATA_DIR, OUTPUT_DIR, OWNER_NAME
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import DATA_DIR, OUTPUT_DIR, OWNER_NAME

logger = logging.getLogger(__name__)

# ── Kleur helpers ──────────────────────────────────────────────────────────

def pct_color(pct: float | None) -> str:
    if pct is None:
        return "#D3D1C7"
    if pct >= 1.0:
        return "#378ADD"
    if pct <= -1.0:
        return "#F7C1C1"
    return "#FAC775"


def pct_badge(pct: float | None, suffix: str = "%") -> str:
    if pct is None:
        return '<span style="color:#D3D1C7">—</span>'
    color = pct_color(pct)
    sign  = "+" if pct >= 0 else ""
    return f'<span style="color:{color};font-weight:700">{sign}{pct:.2f}{suffix}</span>'


def macro_bar(label: str, value: float | None, chg: float | None, unit: str = "") -> str:
    chg_html = pct_badge(chg)
    val_str  = f"{value:,.2f}{unit}" if value else "—"
    return f"""
    <div class="macro-item">
      <div class="macro-label">{label}</div>
      <div class="macro-value">{val_str}</div>
      <div class="macro-chg">{chg_html} vandaag</div>
    </div>"""


# ── Positie kaart ──────────────────────────────────────────────────────────

def position_row(ticker: str, p: dict) -> str:
    if "error" in p:
        return f"""
        <tr>
          <td><strong>{ticker}</strong></td>
          <td colspan="6" style="color:#F7C1C1">Data fout: {p['error']}</td>
        </tr>"""

    day_chg  = p.get("day_change_pct")
    gain_pct = p.get("gain_pct")
    price    = p.get("price", 0)
    curr     = p.get("currency", "USD")
    curr_sym = "$" if curr == "USD" else "€"
    shares   = p.get("shares", 0)
    gain_abs = p.get("gain_abs", 0)
    name     = p.get("name", ticker)

    day_html  = pct_badge(day_chg)
    gain_html = pct_badge(gain_pct)
    abs_color = "#378ADD" if gain_abs >= 0 else "#F7C1C1"
    abs_sign  = "+" if gain_abs >= 0 else ""

    return f"""
        <tr>
          <td><strong>{ticker}</strong><br><small style="color:#888">{name}</small></td>
          <td style="text-align:right">{curr_sym}{price:,.2f}</td>
          <td style="text-align:center">{day_html}</td>
          <td style="text-align:right">{shares}</td>
          <td style="text-align:center">{gain_html}</td>
          <td style="text-align:right;color:{abs_color}">{curr_sym}{abs_sign}{gain_abs:,.0f}</td>
          <td style="text-align:center">{curr}</td>
        </tr>"""


# ── Alert sectie ───────────────────────────────────────────────────────────

def alert_card(a: dict) -> str:
    urgency = a.get("urgency", "")
    if "IN ZONE" in urgency and "BIJNA" not in urgency:
        bg, border = "#3d1515", "#F7C1C1"
    elif "BIJNA" in urgency:
        bg, border = "#3d2e0a", "#FAC775"
    elif "ONDER ZONE" in urgency:
        bg, border = "#0d1f35", "#378ADD"
    else:
        bg, border = "#1e2028", "#444"

    return f"""
    <div class="alert-card" style="background:{bg};border-left:4px solid {border}">
      <div style="font-weight:700">{a['ticker']} — {a.get('name','')}</div>
      <div style="font-size:0.9em;margin-top:4px">{a.get('message','')}</div>
      <div style="font-size:0.8em;color:#888;margin-top:2px">
        Zone: ${a.get('zone_low')}–${a.get('zone_high')} &nbsp;|&nbsp; Actie: {a.get('action','')}
      </div>
    </div>"""


# ── Nieuws sectie ──────────────────────────────────────────────────────────

def news_items(ticker: str, articles: list[dict]) -> str:
    if not articles:
        return ""
    items = ""
    for art in articles[:2]:
        title = art.get("title", "")[:100]
        src   = art.get("source", "")
        url   = art.get("url", "#")
        items += f'<li><a href="{url}" target="_blank" style="color:#85B7EB">{title}</a> <small style="color:#666">— {src}</small></li>'
    return f"""
    <div class="news-block">
      <div class="news-ticker">{ticker}</div>
      <ul>{items}</ul>
    </div>"""


# ── Slotconclusie ──────────────────────────────────────────────────────────

def generate_conclusion(alerts: list[dict], snapshot: dict) -> str:
    active = [a for a in alerts if "IN ZONE" in a.get("urgency", "") and "BIJNA" not in a.get("urgency", "")]
    near   = [a for a in alerts if "BIJNA" in a.get("urgency", "")]

    macro  = snapshot.get("macro", {})
    vix    = macro.get("VIX", {}).get("value")
    vix_chg= macro.get("VIX", {}).get("day_change_pct")

    positions = snapshot.get("positions", {})
    big_movers = [
        (t, p["day_change_pct"])
        for t, p in positions.items()
        if "day_change_pct" in p and p["day_change_pct"] is not None and abs(p["day_change_pct"]) >= 3
    ]
    big_movers.sort(key=lambda x: abs(x[1]), reverse=True)

    lines = []

    if active:
        tickers = ", ".join(a["ticker"] for a in active)
        lines.append(f"⚠️ <strong>Actie vereist:</strong> {tickers} zit in de koopzone — bekijk positie.")
    elif near:
        tickers = ", ".join(a["ticker"] for a in near)
        lines.append(f"👀 <strong>Houd in de gaten:</strong> {tickers} nadert de alertzone.")
    else:
        lines.append("✅ <strong>Handen thuis vandaag</strong> — geen alerts actief.")

    if big_movers:
        mover_str = ", ".join(f"{t} {chg:+.1f}%" for t, chg in big_movers[:3])
        lines.append(f"📊 Grote bewegers: {mover_str}")

    if vix and vix >= 25:
        lines.append(f"🔴 VIX op {vix:.1f} — verhoogde volatiliteit, voorzichtig zijn.")
    elif vix and vix <= 15:
        lines.append(f"🟢 VIX op {vix:.1f} — rustige markt.")

    return " &nbsp;|&nbsp; ".join(lines)


# ── HTML template ──────────────────────────────────────────────────────────

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  background: #12131a;
  color: #e0e0e0;
  padding: 1.5rem;
  font-size: 15px;
}
h1 { font-size: 1.6rem; font-weight: 800; color: #fff; }
h2 { font-size: 1rem; font-weight: 700; color: #B5D4F4; text-transform: uppercase;
     letter-spacing: 0.08em; margin: 1.5rem 0 0.75rem; border-bottom: 1px solid #2a2b35;
     padding-bottom: 0.4rem; }
.header { display: flex; justify-content: space-between; align-items: flex-end;
          margin-bottom: 1.5rem; flex-wrap: wrap; gap: 0.5rem; }
.header-meta { font-size: 0.85rem; color: #888; }
.portfolio-value { font-size: 1.8rem; font-weight: 800; color: #fff; }
.macro-grid { display: flex; flex-wrap: wrap; gap: 0.75rem; }
.macro-item { background: #1e2028; border-radius: 8px; padding: 0.75rem 1rem;
              min-width: 130px; flex: 1; }
.macro-label { font-size: 0.75rem; color: #888; text-transform: uppercase; }
.macro-value { font-size: 1.2rem; font-weight: 700; margin: 2px 0; }
.macro-chg   { font-size: 0.8rem; }
table { width: 100%; border-collapse: collapse; }
thead th { background: #1e2028; padding: 0.5rem 0.75rem; text-align: left;
           font-size: 0.8rem; color: #888; text-transform: uppercase; }
tbody tr { border-bottom: 1px solid #1e2028; }
tbody tr:hover { background: #1a1b24; }
tbody td { padding: 0.6rem 0.75rem; font-size: 0.92rem; }
.alert-card { border-radius: 8px; padding: 0.75rem 1rem; margin-bottom: 0.5rem; }
.news-block { margin-bottom: 0.75rem; }
.news-ticker { font-size: 0.75rem; font-weight: 700; color: #B5D4F4;
               text-transform: uppercase; margin-bottom: 4px; }
ul { list-style: none; padding: 0; }
ul li { padding: 2px 0; font-size: 0.88rem; line-height: 1.4; }
.conclusion { background: #1e2028; border-radius: 10px; padding: 1rem 1.25rem;
              font-size: 0.95rem; line-height: 1.7; }
a { text-decoration: none; }
a:hover { text-decoration: underline; }
"""


def build_html(snapshot: dict, alerts: list[dict]) -> str:
    now       = datetime.now()
    date_str  = now.strftime("%A %d %B %Y, %H:%M")
    summary   = snapshot.get("summary", {})
    positions = snapshot.get("positions", {})
    macro     = snapshot.get("macro", {})
    news      = snapshot.get("news", {})

    total_val = summary.get("total_value_eur", 0)
    total_pct = summary.get("total_gain_pct", 0)
    total_abs = summary.get("total_gain_eur", 0)
    gain_color = "#378ADD" if total_pct >= 0 else "#F7C1C1"
    gain_sign  = "+" if total_pct >= 0 else ""

    # Macro blokken
    macro_html = ""
    macro_map  = {
        "EUR/USD": ("", ""), "WTI Olie": ("$", "/bbl"),
        "VIX": ("", ""),     "S&P 500":  ("", ""),
        "Nasdaq": ("", ""),  "AEX": ("", ""),
    }
    for label, (prefix, suffix) in macro_map.items():
        m = macro.get(label, {})
        if "error" not in m and "value" in m:
            macro_html += macro_bar(label, m["value"], m.get("day_change_pct"), suffix)

    # Positie tabel
    rows_html = "".join(position_row(t, p) for t, p in positions.items())

    # Alerts
    active_alerts = [a for a in alerts if a.get("urgency") != "✅ GEEN ALERT"]
    if active_alerts:
        alerts_html = "".join(alert_card(a) for a in active_alerts)
    else:
        alerts_html = '<div style="color:#888;font-style:italic">Geen actieve alerts — alle posities buiten koopzones.</div>'

    # Nieuws
    news_html = "".join(news_items(t, articles) for t, articles in news.items() if articles)
    if not news_html:
        news_html = '<div style="color:#888;font-style:italic">Geen nieuws opgehaald (stel NEWS_API_KEY in voor beter nieuws).</div>'

    conclusion = generate_conclusion(alerts, snapshot)

    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Dagbriefing {now.strftime('%d-%m-%Y')}</title>
  <style>{CSS}</style>
</head>
<body>

<div class="header">
  <div>
    <h1>📊 Dagbriefing Portefeuille</h1>
    <div class="header-meta">{date_str}</div>
  </div>
  <div style="text-align:right">
    <div class="portfolio-value">€{total_val:,.0f}</div>
    <div style="font-size:0.95rem;color:{gain_color};font-weight:700">
      {gain_sign}{total_pct:.1f}% &nbsp;(€{gain_sign}{total_abs:,.0f})
    </div>
  </div>
</div>

<h2>Macro Barometer</h2>
<div class="macro-grid">{macro_html}</div>

<h2>Posities</h2>
<table>
  <thead>
    <tr>
      <th>Naam</th><th style="text-align:right">Koers</th><th style="text-align:center">Dag</th>
      <th style="text-align:right">Aandelen</th><th style="text-align:center">Totaal rendement</th>
      <th style="text-align:right">Winst/Verlies</th><th style="text-align:center">Valuta</th>
    </tr>
  </thead>
  <tbody>{rows_html}</tbody>
</table>

<h2>Actieve Alerts</h2>
{alerts_html}

<h2>Nieuws Highlights</h2>
{news_html}

<h2>Slotconclusie</h2>
<div class="conclusion">{conclusion}</div>

<div style="margin-top:2rem;font-size:0.75rem;color:#444;text-align:center">
  Gegenereerd: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} &nbsp;|&nbsp;
  Portfolio Monitor v1 &nbsp;|&nbsp; {OWNER_NAME}
</div>

</body>
</html>"""


# ── Main entry point ──────────────────────────────────────────────────────

def run(snapshot: dict | None = None, alerts: list[dict] | None = None) -> str:
    logger.info("=== Agent 3: Analyst (HTML generator) ===")

    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if not snap_path.exists():
            raise FileNotFoundError("Voer eerst Agent 1 uit.")
        with open(snap_path, encoding="utf-8") as f:
            snapshot = json.load(f)

    if alerts is None:
        alerts_path = DATA_DIR / "alerts.json"
        if alerts_path.exists():
            with open(alerts_path, encoding="utf-8") as f:
                alerts = json.load(f).get("alerts", [])
        else:
            alerts = []

    html = build_html(snapshot, alerts)

    OUTPUT_DIR.mkdir(exist_ok=True)
    date_str = datetime.now().strftime("%Y-%m-%d")
    out_path = OUTPUT_DIR / f"briefing_{date_str}.html"
    out_path.write_text(html, encoding="utf-8")

    logger.info(f"Briefing opgeslagen → {out_path}")
    return str(out_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    path = run()
    print(f"\nBriefing gegenereerd: {path}")
