"""Agent 18 — Kwartaalrapportage Generator
Genereert een zelfstandig HTML-kwartaalrapport als investeerder-samenvatting.

Inhoud:
  - Portfolio performance vs benchmark (kwartaal + YTD)
  - Best/worst performers
  - Thesis check samenvatting
  - Transacties gedurende het kwartaal
  - Journaalnotities van het kwartaal
  - Upcoming earnings volgend kwartaal

Gebruik:
  py main.py report              → huidig kwartaal
  py main.py report Q2-2026     → specifiek kwartaal
Output: output/reports/Q2-2026_rapport.html
"""
import json
import logging
from datetime import datetime, date, timedelta
from pathlib import Path

try:
    from config import POSITIONS, PRICE_TARGETS, DATA_DIR, OUTPUT_DIR, OWNER_NAME
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, PRICE_TARGETS, DATA_DIR, OUTPUT_DIR, OWNER_NAME

logger = logging.getLogger(__name__)

REPORTS_DIR = OUTPUT_DIR / "reports"

TICKER_COLORS = {
    "NVDA": "#378ADD", "TSM": "#FAC775", "MU": "#85B7EB", "ISRG": "#F7A35C",
    "APH": "#B5D4F4", "V": "#FCBB69", "ASRNL.AS": "#8FBCDD", "CW": "#D3A97A",
}

QUARTER_MONTHS = {
    "Q1": (1, 3), "Q2": (4, 6), "Q3": (7, 9), "Q4": (10, 12)
}


def _load(path: Path) -> dict | None:
    if path and path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def current_quarter(d: date | None = None) -> tuple[str, int]:
    """Retourneert (label, jaar) bijv. ('Q2', 2026)."""
    d = d or date.today()
    q = (d.month - 1) // 3 + 1
    return f"Q{q}", d.year


def quarter_date_range(q_label: str, year: int) -> tuple[date, date]:
    """Retourneert (start, einde) van een kwartaal."""
    q = int(q_label[1])
    start_month = (q - 1) * 3 + 1
    end_month   = q * 3
    start = date(year, start_month, 1)
    # Laatste dag van de maand
    if end_month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, end_month + 1, 1) - timedelta(days=1)
    return start, end


def parse_quarter_arg(arg: str | None) -> tuple[str, int]:
    """Parse 'Q2-2026' of 'Q2' → ('Q2', 2026)."""
    if not arg:
        return current_quarter()
    parts = arg.upper().replace(" ", "").split("-")
    q_label = parts[0]  # 'Q2'
    year    = int(parts[1]) if len(parts) > 1 else date.today().year
    return q_label, year


# ── Data verzamelen ──────────────────────────────────────────────────────

def collect_report_data(q_label: str, year: int) -> dict:
    q_start, q_end = quarter_date_range(q_label, year)

    # Portfolio historie
    history   = _load(DATA_DIR / "portfolio_history.json") or {"entries": []}
    entries   = history.get("entries", [])
    q_entries = [e for e in entries if q_start.isoformat() <= e.get("date","") <= q_end.isoformat()]

    # Performance kwartaal
    port_q_ret = None
    port_ytd   = None
    if q_entries:
        first_v = q_entries[0].get("total_eur")
        last_v  = q_entries[-1].get("total_eur")
        if first_v and last_v and first_v > 0:
            port_q_ret = round((last_v / first_v - 1) * 100, 2)

    # YTD: vind 1 jan entry
    jan1 = date(year, 1, 1).isoformat()
    ytd_entries = [e for e in entries if e.get("date", "") >= jan1]
    if ytd_entries and ytd_entries[-1].get("total_eur") and ytd_entries[0].get("total_eur"):
        first_v = ytd_entries[0]["total_eur"]
        last_v  = ytd_entries[-1]["total_eur"]
        if first_v > 0:
            port_ytd = round((last_v / first_v - 1) * 100, 2)

    # Huidige posities
    snapshot = _load(DATA_DIR / "market_snapshot.json") or {}
    positions = snapshot.get("positions", {})
    macro     = snapshot.get("macro", {})
    eurusd    = float((macro.get("EUR/USD") or {}).get("value") or 1.10)

    # Rendement per positie t.o.v. kostprijs
    pos_returns = {}
    for ticker, p in positions.items():
        if "price" not in p:
            continue
        cost = float(POSITIONS.get(ticker, {}).get("cost_basis") or 0)
        if cost > 0:
            ret = (p["price"] - cost) / cost * 100
            pos_returns[ticker] = round(float(ret), 2)

    # Benchmark kwartaal performance
    bench_data = _load(DATA_DIR / "benchmark.json") or {}
    bench_q = {}
    for name, bdata in bench_data.get("benchmarks", {}).items():
        # 30d als proxy voor kwartaal als 90d niet beschikbaar
        ret_90 = bdata.get("return_90d")
        ret_30 = bdata.get("return_30d")
        bench_q[name] = ret_90 if ret_90 is not None else ret_30

    # Thesis scores
    thesis = _load(DATA_DIR / "thesis_scores.json") or {}
    thesis_summary = {}
    for ticker, tdata in thesis.get("scores", {}).items():
        s = tdata.get("scoring", {})
        if s.get("score") is not None:
            thesis_summary[ticker] = {
                "score":   s["score"],
                "verdict": s.get("verdict", ""),
                "checks":  s.get("checks", []),
            }

    # Transacties kwartaal
    tx_data = _load(DATA_DIR / "transactions.json") or {"entries": []}
    q_txs = [
        e for e in tx_data.get("entries", [])
        if q_start.isoformat() <= e.get("datetime", "")[:10] <= q_end.isoformat()
    ]

    # Journaal kwartaal
    journal = _load(DATA_DIR / "journal.json") or {"entries": []}
    q_notes = [
        e for e in journal.get("entries", [])
        if q_start.isoformat() <= e.get("datetime", "")[:10] <= q_end.isoformat()
    ]

    # Earnings komend kwartaal
    next_q_num  = (int(q_label[1]) % 4) + 1
    next_q_year = year + (1 if next_q_num == 1 else 0)
    next_q_start, next_q_end = quarter_date_range(f"Q{next_q_num}", next_q_year)
    earnings_data = _load(DATA_DIR / "earnings_calendar.json") or {}
    next_q_earnings = [
        e for e in earnings_data.get("upcoming_45d", [])
        if e.get("date") and next_q_start.isoformat() <= str(e["date"]) <= next_q_end.isoformat()
    ]
    # Voeg ook alle calendar-entries toe die in het volgende kwartaal vallen
    for ticker, cal in earnings_data.get("calendar", {}).items():
        ed = cal.get("next_earnings_date")
        if ed and next_q_start.isoformat() <= ed <= next_q_end.isoformat():
            if not any(x.get("ticker") == ticker for x in next_q_earnings):
                next_q_earnings.append({
                    "ticker": ticker, "name": cal.get("name", ticker),
                    "date": ed, "days_until": cal.get("days_until")
                })

    # Fiscal data
    fiscal = _load(DATA_DIR / "fiscal.json") or {}

    # Gerealiseerde winst dit kwartaal
    realized_q = sum(
        e.get("realized_gain") or 0
        for e in q_txs if e.get("type") == "sell"
    )

    return {
        "quarter":          f"{q_label}-{year}",
        "q_label":          q_label,
        "year":             year,
        "q_start":          str(q_start),
        "q_end":            str(q_end),
        "generated_at":     datetime.now().isoformat(timespec="seconds"),
        # Performance
        "portfolio_q_ret":  port_q_ret,
        "portfolio_ytd":    port_ytd,
        "portfolio_entries": len(q_entries),
        "benchmark_q":      bench_q,
        "pos_returns":      pos_returns,
        # Posities
        "snapshot":         snapshot,
        "eurusd":           eurusd,
        # Analyse
        "thesis_summary":   thesis_summary,
        "fiscal":           fiscal,
        # Activiteit
        "transactions_q":   q_txs,
        "journal_notes_q":  q_notes,
        "realized_gain_q":  realized_q,
        # Vooruitblik
        "next_quarter":     f"Q{next_q_num}-{next_q_year}",
        "next_q_earnings":  next_q_earnings,
    }


# ── HTML bouwen ───────────────────────────────────────────────────────────

REPORT_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       background: #0e0f16; color: #e0e0e0; font-size: 14px; max-width: 960px;
       margin: 0 auto; padding: 2rem 1.5rem; }
h1  { font-size: 1.8rem; font-weight: 900; color: #fff; margin-bottom: 0.25rem; }
h2  { font-size: 1.1rem; font-weight: 700; color: #B5D4F4; margin: 2rem 0 0.75rem;
      padding-bottom: 0.4rem; border-bottom: 1px solid #1e2028; text-transform: uppercase;
      letter-spacing: 0.05em; }
h3  { font-size: 0.9rem; color: #888; margin: 1rem 0 0.4rem; }
p   { color: #aaa; font-size: 0.9rem; line-height: 1.6; margin-bottom: 0.5rem; }
.meta    { color: #555; font-size: 0.82rem; margin-bottom: 2rem; }
.kpi-row { display: flex; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 1.5rem; }
.kpi     { background: #1a1b24; border-radius: 10px; padding: 1rem 1.25rem; flex: 1; min-width: 140px; }
.kpi-label { font-size: 0.7rem; color: #555; text-transform: uppercase; }
.kpi-value { font-size: 1.5rem; font-weight: 800; margin: 4px 0 2px; }
.kpi-sub   { font-size: 0.78rem; color: #666; }
table { width: 100%; border-collapse: collapse; font-size: 0.88rem; margin-bottom: 1rem; }
th { background: #1a1b24; padding: 0.4rem 0.75rem; text-align: left;
     font-size: 0.72rem; color: #555; text-transform: uppercase; }
td { padding: 0.55rem 0.75rem; border-bottom: 1px solid #12131a; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.78rem; font-weight: 600; }
.note-block { background: #1a1b24; border-radius: 8px; padding: 0.65rem 1rem; margin-bottom: 0.4rem; }
.note-date  { font-size: 0.7rem; color: #555; }
.note-text  { font-size: 0.88rem; margin-top: 2px; }
.footer { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #1e2028;
          font-size: 0.78rem; color: #444; }
"""


def build_report_html(data: dict) -> str:
    q        = data["quarter"]
    gen_at   = data["generated_at"][:16].replace("T", " ")
    pos_rets = data["pos_returns"]
    bench_q  = data["benchmark_q"]
    port_q   = data["portfolio_q_ret"]
    port_ytd = data["portfolio_ytd"]
    thesis   = data["thesis_summary"]
    txs      = data["transactions_q"]
    notes    = data["journal_notes_q"]
    fiscal   = data["fiscal"]
    totals   = fiscal.get("totals", {})
    snap_pos = data["snapshot"].get("positions", {})

    # ── KPI blokken ────────────────────────────────────────────────────────
    def kpi_card(label, value, sub="", color="#e0e0e0"):
        return f'<div class="kpi"><div class="kpi-label">{label}</div><div class="kpi-value" style="color:{color}">{value}</div><div class="kpi-sub">{sub}</div></div>'

    def pct_col(v):
        return "#378ADD" if (v or 0) >= 0 else "#F7C1C1"

    def fmt_pct(v):
        if v is None: return "—"
        s = "+" if v >= 0 else ""
        return f"{s}{v:.1f}%"

    q_kpis = kpi_card("Kwartaal rendement", fmt_pct(port_q), f"{data['portfolio_entries']} datapunten", pct_col(port_q))
    q_kpis += kpi_card("YTD rendement", fmt_pct(port_ytd), f"{data['year']}", pct_col(port_ytd))
    q_kpis += kpi_card("Portefeuillewaarde", f"&#8364;{totals.get('value_eur',0):,.0f}", "huidig", "#e0e0e0")
    q_kpis += kpi_card("Ongerealiseerd", f"&#8364;{totals.get('unrealized_gain_eur',0):+,.0f}",
                        f"{totals.get('unrealized_gain_pct',0):+.1f}%", pct_col(totals.get('unrealized_gain_eur',0)))
    if txs:
        q_kpis += kpi_card("Gerealiseerd", f"&#8364;{data['realized_gain_q']:+,.0f}", f"{len(txs)} transacties", pct_col(data['realized_gain_q']))

    # ── Benchmark vergelijking ─────────────────────────────────────────────
    bench_rows = ""
    if bench_q and port_q is not None:
        for name, br in bench_q.items():
            alpha = round(port_q - br, 2) if br is not None else None
            ac    = pct_col(alpha)
            bench_rows += f"""<tr>
              <td>{name}</td>
              <td style="text-align:right">{fmt_pct(br)}</td>
              <td style="text-align:right;color:{ac};font-weight:{'700' if alpha else 'normal'}">{fmt_pct(alpha)}</td>
            </tr>"""
    bench_table = f"""<table>
      <thead><tr><th>Benchmark</th><th style="text-align:right">Rendement</th><th style="text-align:right">Alpha</th></tr></thead>
      <tbody>{bench_rows or "<tr><td colspan='3' style='color:#555'>Benchmark data niet beschikbaar</td></tr>"}</tbody>
    </table>""" if port_q is not None else "<p>Portfolio-histarie te kort voor kwartaalvergelijking. Draai meer dagelijkse runs.</p>"

    # ── Best/worst performers ──────────────────────────────────────────────
    if pos_rets:
        sorted_pos = sorted(pos_rets.items(), key=lambda x: x[1], reverse=True)
        best  = sorted_pos[:3]
        worst = sorted_pos[-3:][::-1]

        def pos_row(ticker, ret):
            col = TICKER_COLORS.get(ticker, "#888")
            rc  = pct_col(ret)
            name = POSITIONS.get(ticker, {}).get("name", ticker)
            return f'<tr><td><strong style="color:{col}">{ticker}</strong> <span style="color:#555">{name}</span></td><td style="text-align:right;color:{rc};font-weight:700">{ret:+.1f}%</td></tr>'

        performers_html = f"""
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem">
          <div>
            <h3 style="color:#378ADD">Beste performers (t.o.v. kostprijs)</h3>
            <table><tbody>{"".join(pos_row(t,r) for t,r in best)}</tbody></table>
          </div>
          <div>
            <h3 style="color:#F7C1C1">Zwakste performers</h3>
            <table><tbody>{"".join(pos_row(t,r) for t,r in worst)}</tbody></table>
          </div>
        </div>"""
    else:
        performers_html = "<p>Geen positiedata beschikbaar.</p>"

    # ── Thesis samenvatting ────────────────────────────────────────────────
    thesis_rows = ""
    for ticker, ts in sorted(thesis.items(), key=lambda x: x[1]["score"], reverse=True):
        col   = TICKER_COLORS.get(ticker, "#888")
        score = ts["score"]
        sc    = "#378ADD" if score >= 75 else "#FAC775" if score >= 50 else "#F7C1C1"
        passed = sum(1 for c in ts["checks"] if c.get("status") == "groen")
        total  = sum(1 for c in ts["checks"] if c.get("status") != "onbekend")
        thesis_rows += f"""<tr>
          <td><strong style="color:{col}">{ticker}</strong></td>
          <td style="text-align:center"><span style="color:{sc};font-weight:800">{score}</span>/100</td>
          <td style="text-align:center;color:#555">{passed}/{total} checks</td>
          <td style="color:{sc};font-size:0.82rem">{ts['verdict']}</td>
        </tr>"""
    thesis_html = f"""<table>
      <thead><tr><th>Positie</th><th style="text-align:center">Score</th><th style="text-align:center">Checks</th><th>Verdict</th></tr></thead>
      <tbody>{thesis_rows or "<tr><td colspan='4' style='color:#555'>Draai py main.py thesis voor thesis scores</td></tr>"}</tbody>
    </table>"""

    # ── Transacties ────────────────────────────────────────────────────────
    tx_html = ""
    if txs:
        tx_rows = ""
        for e in txs:
            kind  = e.get("type","").upper()
            col   = "#378ADD" if kind == "BUY" else "#FAC775"
            tc    = TICKER_COLORS.get(e.get("ticker",""), "#888")
            curr  = "$" if e.get("currency","USD") == "USD" else "&#8364;"
            real  = e.get("realized_gain")
            r_str = f' → gerealiseerd: {curr}{real:+,.0f}' if real is not None else ""
            tx_rows += f"""<tr>
              <td>{e.get('datetime','')[:10]}</td>
              <td><span class="badge" style="background:{col}22;color:{col}">{kind}</span></td>
              <td><strong style="color:{tc}">{e.get('ticker','')}</strong></td>
              <td>{e.get('shares',0)} aandelen @ {curr}{e.get('price',0):.2f}{r_str}</td>
              <td style="color:#555;font-size:0.8rem">{e.get('note','')}</td>
            </tr>"""
        tx_html = f"""<table>
          <thead><tr><th>Datum</th><th>Type</th><th>Ticker</th><th>Details</th><th>Notitie</th></tr></thead>
          <tbody>{tx_rows}</tbody>
        </table>"""
    else:
        tx_html = f"<p>Geen transacties in {q}.</p>"

    # ── Journaalnotities ──────────────────────────────────────────────────
    notes_html = ""
    if notes:
        for n in sorted(notes, key=lambda x: x.get("datetime",""), reverse=True):
            dt     = n.get("datetime","")[:16].replace("T"," ")
            ticker = n.get("ticker","")
            tc     = TICKER_COLORS.get(ticker, "#555")
            tag    = f'<span style="color:{tc};font-weight:700;margin-right:6px">[{ticker}]</span>' if ticker else ""
            notes_html += f'<div class="note-block"><div class="note-date">{dt}</div><div class="note-text">{tag}{n.get("text","")}</div></div>'
    else:
        notes_html = f"<p>Geen journaalnotities in {q}.</p>"

    # ── Volgende kwartaal ─────────────────────────────────────────────────
    next_q = data["next_quarter"]
    upcoming_html = ""
    for e in sorted(data["next_q_earnings"], key=lambda x: x.get("date",""))[:8]:
        tc  = TICKER_COLORS.get(e.get("ticker",""), "#888")
        upcoming_html += f'<div style="display:flex;justify-content:space-between;padding:0.3rem 0;font-size:0.88rem"><span style="color:{tc};font-weight:700">{e.get("ticker","")}</span><span style="color:#555">{e.get("date","")}</span></div>'
    if not upcoming_html:
        upcoming_html = f"<p>Geen earnings data voor {next_q} gevonden.</p>"

    # Data note
    data_note = ""
    if data["portfolio_entries"] < 5:
        data_note = f'<div style="background:#2d2208;border-radius:8px;padding:0.6rem 1rem;margin-bottom:1rem;font-size:0.82rem;color:#FAC775">Portfolio-histarie bevat slechts {data["portfolio_entries"]} datapunten voor {q}. Rendementscijfers zijn dan ook indicatief. Na meer dagelijkse runs wordt dit rapport nauwkeuriger.</div>'

    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Kwartaalrapport {q} — {OWNER_NAME}</title>
  <style>{REPORT_CSS}</style>
</head>
<body>
  <h1>Kwartaalrapport {q}</h1>
  <div class="meta">{OWNER_NAME} &nbsp;|&nbsp; Gegenereerd op {gen_at} &nbsp;|&nbsp; Periode: {data['q_start']} t/m {data['q_end']}</div>

  {data_note}

  <div class="kpi-row">{q_kpis}</div>

  <h2>Performance vs Benchmark</h2>
  {bench_table}

  <h2>Posities — Best & Worst (t.o.v. kostprijs)</h2>
  {performers_html}

  <h2>Thesis Thermometer</h2>
  <p>Fundamentele kwaliteitsscore per positie op datum van rapport.</p>
  {thesis_html}

  <h2>Transacties in {q}</h2>
  {tx_html}

  <h2>Journaalnotities in {q}</h2>
  {notes_html}

  <h2>Vooruitblik: earnings {next_q}</h2>
  {upcoming_html}

  <div class="footer">
    Portfolio Monitor &nbsp;|&nbsp; {gen_at} &nbsp;|&nbsp;
    Volgende rapport: <code>py main.py report {next_q}</code>
  </div>
</body>
</html>"""


# ── Main ──────────────────────────────────────────────────────────────────

def run(quarter_arg: str | None = None) -> str:
    q_label, year = parse_quarter_arg(quarter_arg)
    quarter = f"{q_label}-{year}"
    logger.info(f"=== Agent 18: Kwartaalrapport {quarter} ===")

    data = collect_report_data(q_label, year)
    html = build_report_html(data)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = REPORTS_DIR / f"{quarter}_rapport.html"
    out_path.write_text(html, encoding="utf-8")
    logger.info(f"Rapport opgeslagen => {out_path}")

    # Samenvatting in terminal
    pq = data.get("portfolio_q_ret")
    py = data.get("portfolio_ytd")
    logger.info(f"  Kwartaal rendement: {pq:+.1f}%" if pq else "  Kwartaal rendement: onvoldoende data")
    logger.info(f"  YTD rendement:      {py:+.1f}%" if py else "  YTD rendement: onvoldoende data")
    logger.info(f"  Transacties in {quarter}: {len(data['transactions_q'])}")
    logger.info(f"  Journaalnotities:   {len(data['journal_notes_q'])}")

    return str(out_path)


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    path = run(arg)
    print(f"\nRapport: {path}")
