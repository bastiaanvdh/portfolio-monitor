"""Agent 12 — Watchlist Doorlichter (Kluis-code Screener)
Analyseert watchlist-namen professioneel: fundamentals, thesis fit, waardering,
peers, technische positie en groeitrajectorie.
Output: output/watchlist/TICKER_doorlichting.html + output/watchlist/overzicht.html

Gebruik:
  python agent12_watchlist_screener.py          → alle watchlist-namen
  python agent12_watchlist_screener.py ZETA     → één naam
"""
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import WATCHLIST, GENERIC_THESIS_CHECKS, DATA_DIR, OUTPUT_DIR, OWNER_NAME
    from agents.agent5_thesis_checker import fetch_fundamentals, score_ticker as _score
    from agents.agent8_peer_comparison import fetch_ticker_metrics, rank_metric
    from agents.agent9_valuation import fetch_valuation_inputs, model_a, model_b, _zone as mos_zone
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import WATCHLIST, GENERIC_THESIS_CHECKS, DATA_DIR, OUTPUT_DIR, OWNER_NAME
    from agents.agent5_thesis_checker import fetch_fundamentals
    from agents.agent8_peer_comparison import fetch_ticker_metrics, rank_metric
    from agents.agent9_valuation import fetch_valuation_inputs, model_a, model_b, _zone as mos_zone

WATCHLIST_EXTRA_FILE = DATA_DIR / "watchlist_extra.json"


def load_all_watchlist() -> dict:
    """Combineert config.py WATCHLIST + data/watchlist_extra.json."""
    combined = dict(WATCHLIST)
    if WATCHLIST_EXTRA_FILE.exists():
        try:
            with open(WATCHLIST_EXTRA_FILE, encoding="utf-8") as f:
                extra = json.load(f).get("entries", {})
            combined.update(extra)
        except Exception:
            pass
    return combined


def check_entry_criteria(ticker: str, cfg: dict, overall_score: int, price: float | None) -> dict:
    """
    Controleert of een naam aan zijn instap-criteria voldoet.
    Returns dict met: ready (bool), checks (list), missing (list)
    """
    entry = cfg.get("entry")
    if not entry:
        return {"has_criteria": False, "ready": None, "checks": [], "missing": []}

    checks  = []
    missing = []

    # Score check
    min_score = entry.get("min_score", 0)
    score_ok  = overall_score >= min_score
    checks.append({
        "label": f"Score >= {min_score}",
        "ok":    score_ok,
        "value": overall_score,
        "threshold": min_score,
    })
    if not score_ok:
        missing.append(f"Score {overall_score} < minimum {min_score}")

    # Prijs check
    max_price = entry.get("max_price")
    price_ok  = None
    if max_price and price:
        price_ok = price <= max_price
        checks.append({
            "label":     f"Koers <= ${max_price:.0f}",
            "ok":        price_ok,
            "value":     price,
            "threshold": max_price,
        })
        if not price_ok:
            pct_above = (price - max_price) / max_price * 100
            missing.append(f"Koers ${price:.2f} is {pct_above:.1f}% boven max ${max_price:.0f}")
    elif max_price:
        checks.append({"label": f"Koers <= ${max_price:.0f}", "ok": None, "value": None, "threshold": max_price})

    ready = all(c["ok"] for c in checks if c["ok"] is not None)
    return {
        "has_criteria":       True,
        "ready":              ready,
        "target_weight_pct":  entry.get("target_weight_pct"),
        "max_price":          max_price,
        "min_score":          min_score,
        "checks":             checks,
        "missing":            missing,
    }

logger = logging.getLogger(__name__)

WATCHLIST_DATA_DIR   = DATA_DIR   / "watchlist"
WATCHLIST_OUTPUT_DIR = OUTPUT_DIR / "watchlist"


# ── Hergebruik score_ticker met generieke checks ───────────────────────────

def score_watchlist_ticker(ticker: str, fundamentals: dict) -> dict:
    """Scoort een watchlist-naam op de generieke kluis-code checklist."""
    import operator as op_mod
    OPS = {">=": op_mod.ge, "<=": op_mod.le, ">": op_mod.gt, "<": op_mod.lt}

    checks = []
    total_weight = passed_weight = 0

    for rule in GENERIC_THESIS_CHECKS:
        metric    = rule["metric"]
        threshold = rule["threshold"]
        op_str    = rule["op"]
        value     = fundamentals.get(metric)
        weight    = rule["weight"]
        total_weight += weight

        if value is None:
            checks.append({**rule, "value": None, "status": "onbekend"})
            continue

        passed = OPS[op_str](value, threshold)
        if passed:
            passed_weight += weight
        checks.append({**rule, "value": value, "status": "groen" if passed else "rood"})

    known_weight = sum(r["weight"] for r in checks if r["status"] != "onbekend")
    score = round(passed_weight / known_weight * 100) if known_weight > 0 else 50

    if score >= 70:
        verdict, verdict_color = "Sterke fit — kluis-code groen",     "#378ADD"
    elif score >= 50:
        verdict, verdict_color = "Matige fit — nader onderzoek",      "#FAC775"
    else:
        verdict, verdict_color = "Zwakke fit — (nog) niet geschikt",  "#F7C1C1"

    return {"score": score, "checks": checks, "verdict": verdict,
            "verdict_color": verdict_color, "passed": passed_weight, "total": known_weight}


# ── Groeitrajectorie ───────────────────────────────────────────────────────

def fetch_growth_trajectory(ticker: str) -> dict:
    """Haalt laatste 4 kwartalen omzet + EPS op."""
    import yfinance as yf
    t = yf.Ticker(ticker)

    revenue_q, eps_q = [], []
    try:
        fin = t.quarterly_financials
        if fin is not None and not fin.empty and "Total Revenue" in fin.index:
            rev = fin.loc["Total Revenue"].dropna()
            revenue_q = [
                {"date": str(d)[:10], "value": round(float(v) / 1e6, 1)}
                for d, v in list(zip(rev.index, rev.values))[:4]
            ]
    except Exception:
        pass

    try:
        hist = t.quarterly_earnings
        if hist is not None and not hist.empty:
            for idx, row in hist.head(4).iterrows():
                try:
                    eps_q.append({"date": str(idx)[:10], "value": round(float(row.get("Earnings", 0)), 4)})
                except Exception:
                    pass
    except Exception:
        pass

    # Richting bepalen (stijgend / dalend / vlak)
    def trend(values: list) -> str:
        if len(values) < 2:
            return "onbekend"
        first, last = values[-1]["value"], values[0]["value"]
        if last > first * 1.05:
            return "stijgend"
        if last < first * 0.95:
            return "dalend"
        return "vlak"

    return {
        "revenue_quarters": revenue_q,
        "eps_quarters":     eps_q,
        "revenue_trend":    trend(revenue_q),
        "eps_trend":        trend(eps_q),
    }


# ── Technische positie ─────────────────────────────────────────────────────

def fetch_technical_position(ticker: str, fundamentals: dict) -> dict:
    import yfinance as yf
    info    = yf.Ticker(ticker).info or {}
    price   = info.get("currentPrice") or info.get("regularMarketPrice")
    high52  = fundamentals.get("52w_high") or info.get("fiftyTwoWeekHigh")
    low52   = fundamentals.get("52w_low")  or info.get("fiftyTwoWeekLow")

    if price and high52 and low52 and high52 != low52:
        pct_of_range = round((price - low52) / (high52 - low52) * 100, 1)
        dist_from_high = round((high52 - price) / price * 100, 1)
        dist_from_low  = round((price - low52)  / price * 100, 1)
    else:
        pct_of_range = dist_from_high = dist_from_low = None

    return {
        "price":          price,
        "52w_high":       high52,
        "52w_low":        low52,
        "pct_of_range":   pct_of_range,
        "dist_from_high": dist_from_high,
        "dist_from_low":  dist_from_low,
    }


# ── Peer vergelijking voor watchlist-naam ──────────────────────────────────

def fetch_peer_comparison(ticker: str, peers: list[str]) -> dict:
    from config import PEER_METRICS, PEER_METRIC_WEIGHTS as PMW

    all_data = {}
    for t in [ticker] + peers:
        try:
            all_data[t] = fetch_ticker_metrics(t)
        except Exception as e:
            logger.debug(f"  peer {t}: {e}")
            all_data[t] = {}

    # PEER_METRICS = {key: (yf_key, label, direction), ...}
    results = {}
    for metric_key, metric_tuple in PEER_METRICS.items():
        _yf_key, label, direction = metric_tuple
        try:
            ranking = rank_metric(ticker, metric_key, all_data, direction)
        except Exception:
            ranking = {"rank": None, "of": len(peers) + 1, "percentile": None}
        results[metric_key] = {
            "label":     label,
            "own_value": all_data.get(ticker, {}).get(metric_key),
            "peers":     {p: all_data.get(p, {}).get(metric_key) for p in peers},
            "rank":      ranking,
        }

    total_w = passed_w = 0
    for mk, r in results.items():
        w   = PMW.get(mk, 1)
        pct = r["rank"].get("percentile")
        if pct is not None:
            total_w  += w
            passed_w += w * pct   # pct is al 0-100
    peer_score = round(passed_w / total_w) if total_w > 0 else None

    return {"metrics": results, "peer_score": peer_score, "peers": peers}


# ── Waardering voor watchlist-naam ─────────────────────────────────────────

def compute_watchlist_valuation(ticker: str, price: float | None) -> dict:
    if price is None:
        return {"error": "geen koers"}
    try:
        inputs  = fetch_valuation_inputs(ticker)
        fv_a    = model_a(inputs, 25)   # generiek sector P/E 25 als fallback
        fv_b    = model_b(inputs)
        if fv_a and fv_b:
            fv = round(0.6 * fv_a + 0.4 * fv_b, 2)
        elif fv_a:
            fv = fv_a
        elif fv_b:
            fv = fv_b
        else:
            fv = None
        mos = round((fv - price) / fv * 100, 1) if fv else None
        zone_label, zone_color, zone_bg = mos_zone(mos) if mos is not None else ("Geen data", "#888", "#1e2028")
        return {"fair_value": fv, "mos_pct": mos, "zone": zone_label,
                "zone_color": zone_color, "zone_bg": zone_bg,
                "model_a": fv_a, "model_b": fv_b}
    except Exception as e:
        return {"error": str(e)}


# ── Volledig rapport voor één ticker ──────────────────────────────────────

def screen_ticker(ticker: str, cfg: dict | None = None) -> dict:
    cfg     = cfg or {"name": ticker, "sector": "Onbekend", "peers": []}
    name    = cfg.get("name", ticker)
    sector  = cfg.get("sector", "Onbekend")
    peers   = cfg.get("peers", [])

    logger.info(f"  {ticker} ({name}) — doorlichten…")

    fundamentals = fetch_fundamentals(ticker)
    scoring      = score_watchlist_ticker(ticker, fundamentals)
    growth       = fetch_growth_trajectory(ticker)
    technical    = fetch_technical_position(ticker, fundamentals)
    peer_data    = fetch_peer_comparison(ticker, peers) if peers else {"peer_score": None, "metrics": {}}
    valuation    = compute_watchlist_valuation(ticker, technical.get("price"))

    # Eindoordeel — thesis weegt 70%, peer score 30% (als beschikbaar)
    thesis_score = scoring["score"]
    ps = peer_data.get("peer_score")
    if ps is not None:
        overall = round(0.70 * thesis_score + 0.30 * ps)
    else:
        overall = thesis_score

    if overall >= 70:
        oordeel, oordeel_color = "Toelaten tot volledige analyse", "#378ADD"
    elif overall >= 50:
        oordeel, oordeel_color = "Nader onderzoeken",              "#FAC775"
    else:
        oordeel, oordeel_color = "Niet geschikt op dit moment",    "#F7C1C1"

    # Promotie-engine: entry criteria check
    entry_check = check_entry_criteria(ticker, cfg, overall, technical.get("price"))

    logger.info(f"    Score: {scoring['score']}/100 — {scoring['verdict']}")
    if entry_check["has_criteria"]:
        status = "KLAAR" if entry_check["ready"] else "nog niet"
        logger.info(f"    Instap: {status} (criteria: score>={entry_check['min_score']}, koers<=${entry_check.get('max_price','—')})")

    return {
        "ticker":       ticker,
        "name":         name,
        "sector":       sector,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall_score": overall,
        "oordeel":      oordeel,
        "oordeel_color": oordeel_color,
        "scoring":      scoring,
        "fundamentals": fundamentals,
        "growth":       growth,
        "technical":    technical,
        "peers":        peer_data,
        "valuation":    valuation,
        "entry":        entry_check,
    }


# ── HTML rapport per ticker ───────────────────────────────────────────────

REPORT_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       background: #0e0f16; color: #e0e0e0; padding: 1.5rem; font-size: 14px; }
.header { display: flex; justify-content: space-between; align-items: flex-start;
          margin-bottom: 1.5rem; flex-wrap: wrap; gap: 0.75rem; }
h1 { font-size: 1.5rem; font-weight: 800; }
.badge { display: inline-block; padding: 4px 12px; border-radius: 20px;
         font-size: 0.8rem; font-weight: 700; }
.score-big { font-size: 2.5rem; font-weight: 900; }
.section { background: #1a1b24; border-radius: 10px; padding: 1.25rem;
           margin-bottom: 1rem; }
.section-title { font-size: 0.75rem; font-weight: 700; color: #B5D4F4;
                 text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 0.75rem; }
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
.grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 0.75rem; }
.kpi { background: #12131a; border-radius: 8px; padding: 0.75rem 1rem; }
.kpi-label { font-size: 0.7rem; color: #666; text-transform: uppercase; }
.kpi-value { font-size: 1.25rem; font-weight: 700; margin: 2px 0; }
table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
th { background: #12131a; padding: 0.4rem 0.75rem; text-align: left;
     font-size: 0.75rem; color: #666; text-transform: uppercase; }
td { padding: 0.55rem 0.75rem; border-bottom: 1px solid #12131a; }
.check-row { display: flex; justify-content: space-between; padding: 3px 0;
             font-size: 0.85rem; border-bottom: 1px solid #12131a; }
.range-bar { height: 12px; background: #12131a; border-radius: 6px;
             position: relative; margin: 0.5rem 0; }
.range-fill { height: 100%; background: linear-gradient(to right, #F7C1C1, #FAC775, #378ADD);
              border-radius: 6px; }
.range-marker { position: absolute; top: -4px; width: 4px; height: 20px;
                background: #fff; border-radius: 2px; transform: translateX(-50%); }
.oordeel-box { border-radius: 10px; padding: 1rem 1.25rem; text-align: center;
               margin-bottom: 1rem; }
.oordeel-label { font-size: 1.1rem; font-weight: 800; }
@media (max-width: 700px) { .grid-2, .grid-3 { grid-template-columns: 1fr; } }
"""


def build_report_html(data: dict) -> str:
    ticker  = data["ticker"]
    name    = data["name"]
    sector  = data["sector"]
    score   = data["scoring"]["score"]
    overall = data["overall_score"]
    oordeel = data["oordeel"]
    oc      = data["oordeel_color"]
    fund    = data["fundamentals"]
    growth  = data["growth"]
    tech    = data["technical"]
    peers   = data["peers"]
    val     = data["valuation"]
    scoring = data["scoring"]
    now     = data["generated_at"][:10]

    # Score kleur
    sc_col = "#378ADD" if score >= 70 else "#FAC775" if score >= 50 else "#F7C1C1"
    sc_bg  = "#0d1f35" if score >= 70 else "#2d2208" if score >= 50 else "#2d0f0f"

    # ── Oordeel banner ────────────────────────────────────────────────────
    oordeel_html = f"""
    <div class="oordeel-box" style="background:{sc_bg};border:2px solid {oc}">
      <div class="oordeel-label" style="color:{oc}">{oordeel}</div>
      <div style="font-size:0.85rem;color:#888;margin-top:4px">
        Kluis-code score: <strong style="color:{sc_col}">{score}/100</strong>
        &nbsp;|&nbsp; Sector: {sector} &nbsp;|&nbsp; {now}
      </div>
    </div>"""

    # ── Samenvatting KPI's ────────────────────────────────────────────────
    price    = tech.get("price")
    fv       = val.get("fair_value")
    mos      = val.get("mos_pct")
    ps       = peers.get("peer_score")
    price_str = f"${price:.2f}" if price else "—"
    fv_str    = f"${fv:.2f}"   if fv    else "—"
    mos_str   = f"{mos:+.1f}%" if mos is not None else "—"
    mos_col   = "#378ADD" if (mos or 0) >= 5 else "#FAC775" if (mos or 0) >= -5 else "#F7C1C1"
    ps_str    = f"{ps}/100" if ps is not None else "—"

    kpis = f"""
    <div class="grid-3" style="margin-bottom:1rem">
      <div class="kpi"><div class="kpi-label">Koers</div>
        <div class="kpi-value">{price_str}</div></div>
      <div class="kpi"><div class="kpi-label">Fair value (model)</div>
        <div class="kpi-value" style="color:{mos_col}">{fv_str}</div>
        <div style="font-size:0.8rem;color:{mos_col}">MoS: {mos_str}</div></div>
      <div class="kpi"><div class="kpi-label">Peer score</div>
        <div class="kpi-value">{ps_str}</div></div>
    </div>"""

    # ── Thesis checks ─────────────────────────────────────────────────────
    checks_rows = ""
    for c in scoring["checks"]:
        if c["status"] == "groen":
            icon, col = "✓", "#378ADD"
        elif c["status"] == "rood":
            icon, col = "✗", "#F7C1C1"
        else:
            icon, col = "?", "#666"
        val_str = f"{c['value']:.1f}" if isinstance(c["value"], (int, float)) and c["value"] is not None else "—"
        thr_str = f"{c['threshold']}"
        checks_rows += f"""
        <div class="check-row">
          <span><span style="color:{col};margin-right:6px">{icon}</span>{c['label']}</span>
          <span style="color:{col}">{val_str} <span style="color:#444">(drempel: {thr_str})</span></span>
        </div>"""

    # ── Fundamentals tabel ────────────────────────────────────────────────
    fund_rows = ""
    fund_display = [
        ("Brutomarge",        "gross_margin_pct",   "%"),
        ("Nettomarge",        "net_margin",          "%"),
        ("Operationele marge","operating_margin",    "%"),
        ("Omzetgroei YoY",    "revenue_growth_pct",  "%"),
        ("ROE",               "return_on_equity",    "%"),
        ("ROA",               "return_on_assets",    "%"),
        ("P/E (trailing)",    "pe_ratio",            "×"),
        ("Forward P/E",       "forward_pe",          "×"),
        ("EV/EBITDA",         "ev_to_ebitda",        "×") if "ev_to_ebitda" in fund else None,
        ("Current ratio",     "current_ratio",       "×"),
        ("Schuldratio",       "debt_to_equity",      "%"),
        ("Dividendrendement", "dividend_yield",       "%"),
        ("EPS (TTM)",         "eps_ttm",             "$"),
    ]
    for row in fund_display:
        if row is None:
            continue
        label, key, unit = row
        v = fund.get(key)
        v_str = f"{v:.1f}{unit}" if isinstance(v, float) else "—"
        fund_rows += f"<tr><td style='color:#888'>{label}</td><td style='text-align:right'>{v_str}</td></tr>"

    # ── Peer tabel ────────────────────────────────────────────────────────
    peer_list  = peers.get("peers", [])
    peer_metrics = peers.get("metrics", {})
    peer_header = f"<th>{ticker}</th>" + "".join(f"<th>{p}</th>" for p in peer_list)
    peer_rows   = ""
    for mk, md in list(peer_metrics.items())[:6]:
        own = md.get("own_value")
        own_str = f"{own:.1f}" if isinstance(own, float) else "—"
        rank = md.get("rank", {}).get("rank")
        rank_col = "#378ADD" if rank == 1 else "#FAC775" if rank == 2 else "#e0e0e0"
        cells = f"<td style='color:{rank_col};font-weight:700'>{own_str}</td>"
        for p in peer_list:
            pv = md.get("peers", {}).get(p)
            pv_str = f"{pv:.1f}" if isinstance(pv, float) else "—"
            cells += f"<td style='color:#888'>{pv_str}</td>"
        peer_rows += f"<tr><td style='color:#666'>{md.get('label', mk)}</td>{cells}</tr>"

    # ── Technische positie range-balk ─────────────────────────────────────
    por = tech.get("pct_of_range")
    range_html = ""
    if por is not None:
        range_html = f"""
        <div style="font-size:0.85rem;color:#888;margin-bottom:6px">
          52-weeks range: ${tech['52w_low']:.2f} – ${tech['52w_high']:.2f}
          &nbsp;|&nbsp; Koers staat op <strong style="color:#e0e0e0">{por:.0f}%</strong> van de range
        </div>
        <div class="range-bar">
          <div class="range-fill" style="width:{por}%"></div>
          <div class="range-marker" style="left:{por}%"></div>
        </div>
        <div style="font-size:0.8rem;color:#666;display:flex;justify-content:space-between;margin-top:3px">
          <span>{tech['dist_from_low']:+.1f}% boven 52w-laag</span>
          <span>{tech['dist_from_high']:+.1f}% van 52w-high</span>
        </div>"""
    else:
        range_html = '<div style="color:#666">Geen 52-weeks data beschikbaar</div>'

    # ── Groeitrajectorie ──────────────────────────────────────────────────
    rev_q   = growth.get("revenue_quarters", [])
    rev_lbs = json.dumps([q["date"][:7]  for q in reversed(rev_q)])
    rev_dat = json.dumps([q["value"]     for q in reversed(rev_q)])
    rev_trend = {"stijgend": "↑ Stijgend", "dalend": "↓ Dalend", "vlak": "→ Vlak"}.get(growth.get("revenue_trend", ""), "—")
    rev_col   = "#378ADD" if growth.get("revenue_trend") == "stijgend" else "#F7C1C1" if growth.get("revenue_trend") == "dalend" else "#FAC775"

    growth_html = f"""
    <div style="font-size:0.85rem;margin-bottom:0.5rem">
      Omzettrend: <strong style="color:{rev_col}">{rev_trend}</strong>
    </div>
    <canvas id="chartGrowth" height="60"></canvas>"""

    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Doorlichting {ticker} — {name}</title>
  <style>{REPORT_CSS}</style>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
</head>
<body>

<div class="header">
  <div>
    <h1>{ticker} — {name}</h1>
    <div style="color:#888;font-size:0.85rem;margin-top:4px">
      Sector: {sector} &nbsp;|&nbsp; Kluis-code doorlichting &nbsp;|&nbsp; {now}
    </div>
  </div>
  <div style="text-align:right">
    <div class="score-big" style="color:{sc_col}">{overall}</div>
    <div style="font-size:0.75rem;color:#666">/ 100</div>
  </div>
</div>

{oordeel_html}
{kpis}

<div class="grid-2">

  <div>
    <div class="section">
      <div class="section-title">Kluis-code checks</div>
      {checks_rows}
    </div>

    <div class="section">
      <div class="section-title">Technische positie</div>
      {range_html}
    </div>

    <div class="section">
      <div class="section-title">Groeitrajectorie omzet (kwartalen)</div>
      {growth_html}
    </div>
  </div>

  <div>
    <div class="section">
      <div class="section-title">Fundamentals</div>
      <table><tbody>{fund_rows}</tbody></table>
    </div>

    <div class="section">
      <div class="section-title">Peer vergelijking</div>
      {"<table><thead><tr><th>Metric</th>" + peer_header + "</tr></thead><tbody>" + peer_rows + "</tbody></table>"
       if peer_rows else '<div style="color:#666">Geen peer-data beschikbaar</div>'}
    </div>

    <div class="section">
      <div class="section-title">Waardering (model)</div>
      <div class="kpi" style="background:{val.get('zone_bg','#1e2028')}">
        <div class="kpi-label">{val.get('zone','—')}</div>
        <div class="kpi-value" style="color:{val.get('zone_color','#888')}">
          MoS: {f"{val['mos_pct']:+.1f}%" if val.get('mos_pct') is not None else "—"}
        </div>
        <div style="font-size:0.8rem;color:#666;margin-top:4px">
          Fair value: {f"${val['fair_value']:.2f}" if val.get('fair_value') else "—"}
          &nbsp;|&nbsp; Koers: {f"${price:.2f}" if price else "—"}
        </div>
      </div>
    </div>
  </div>

</div>

<div style="margin-top:1rem;font-size:0.75rem;color:#333;text-align:center">
  Portfolio Monitor — Kluis-code Screener &nbsp;|&nbsp; {OWNER_NAME}
</div>

<script>
Chart.defaults.color = '#888';
Chart.defaults.borderColor = '#1e2028';
new Chart(document.getElementById('chartGrowth'), {{
  type: 'bar',
  data: {{
    labels: {rev_lbs},
    datasets: [{{
      label: 'Omzet (M)',
      data: {rev_dat},
      backgroundColor: '#378ADD88',
      borderColor: '#378ADD',
      borderWidth: 1,
    }}]
  }},
  options: {{
    responsive: true,
    plugins: {{ legend: {{ display: false }} }},
    scales: {{
      y: {{ grid: {{ color: '#1e2028' }}, ticks: {{ callback: v => '$' + v + 'M' }} }},
      x: {{ grid: {{ display: false }} }}
    }}
  }}
}});
</script>
</body>
</html>"""


# ── Overzichtspagina ──────────────────────────────────────────────────────

def build_overview_html(all_results: list[dict]) -> str:
    sorted_results = sorted(all_results, key=lambda x: x.get("overall_score", 0), reverse=True)
    now = datetime.now().strftime("%d-%m-%Y %H:%M")

    cards = ""
    for d in sorted_results:
        ticker  = d["ticker"]
        name    = d["name"]
        score   = d.get("overall_score", 0)
        oordeel = d.get("oordeel", "—")
        oc      = d.get("oordeel_color", "#888")
        sc_bg   = "#0d1f35" if score >= 70 else "#2d2208" if score >= 50 else "#2d0f0f"
        sector  = d.get("sector", "—")
        price   = d.get("technical", {}).get("price")
        mos     = d.get("valuation", {}).get("mos_pct")
        mos_str = f"{mos:+.1f}%" if mos is not None else "—"
        mos_col = "#378ADD" if (mos or 0) >= 5 else "#FAC775" if (mos or 0) >= -5 else "#F7C1C1"
        verdict = d.get("scoring", {}).get("verdict", "—")
        fname   = f"{ticker}_doorlichting.html"

        cards += f"""
        <a href="{fname}" style="text-decoration:none">
          <div style="background:{sc_bg};border:1px solid #1e2028;border-left:4px solid {oc};
                      border-radius:10px;padding:1rem;cursor:pointer;transition:opacity 0.15s"
               onmouseover="this.style.opacity=0.8" onmouseout="this.style.opacity=1">
            <div style="display:flex;justify-content:space-between;align-items:flex-start">
              <div>
                <div style="font-weight:800;font-size:1rem">{ticker}</div>
                <div style="color:#888;font-size:0.8rem">{name} · {sector}</div>
              </div>
              <div style="font-size:1.8rem;font-weight:900;color:{oc}">{score}</div>
            </div>
            <div style="margin-top:0.6rem;font-size:0.82rem;color:{oc}">{oordeel}</div>
            <div style="margin-top:0.4rem;display:flex;gap:1rem;font-size:0.8rem;color:#888">
              <span>Koers: <strong style="color:#e0e0e0">${f"{price:.2f}" if price else "—"}</strong></span>
              <span>MoS: <strong style="color:{mos_col}">{mos_str}</strong></span>
              <span style="color:#666;font-size:0.75rem">{verdict[:35]}</span>
            </div>
          </div>
        </a>"""

    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Watchlist Overzicht</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           background: #0e0f16; color: #e0e0e0; padding: 1.5rem; font-size: 14px; }}
    h1 {{ font-size: 1.4rem; font-weight: 800; margin-bottom: 0.3rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
             gap: 0.75rem; margin-top: 1.25rem; }}
  </style>
</head>
<body>
  <h1>🔍 Watchlist Doorlichting</h1>
  <div style="color:#888;font-size:0.85rem">{len(sorted_results)} namen · gesorteerd op score · {now}</div>
  <div style="color:#666;font-size:0.8rem;margin-top:4px">Klik op een kaart voor het volledige rapport</div>
  <div class="grid">{cards}</div>
  <div style="margin-top:1.5rem;font-size:0.75rem;color:#333;text-align:center">
    Portfolio Monitor — Watchlist Screener · {OWNER_NAME}
  </div>
</body>
</html>"""


# ── Opslaan ────────────────────────────────────────────────────────────────

def save_report(data: dict) -> tuple[str, str]:
    ticker = data["ticker"]
    WATCHLIST_DATA_DIR.mkdir(parents=True, exist_ok=True)
    WATCHLIST_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = WATCHLIST_DATA_DIR / f"{ticker}_report.json"
    html_path = WATCHLIST_OUTPUT_DIR / f"{ticker}_doorlichting.html"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)
    html_path.write_text(build_report_html(data), encoding="utf-8")

    return str(json_path), str(html_path)


# ── Main entry point ──────────────────────────────────────────────────────

def run(tickers: list[str] | None = None) -> list[dict]:
    """
    tickers=None  → doorlicht gehele WATCHLIST
    tickers=['ZETA'] → doorlicht alleen die naam(en)
    """
    logger.info("=== Agent 12: Watchlist Doorlichter ===")

    all_watchlist = load_all_watchlist()
    if tickers:
        targets = {t: all_watchlist.get(t, {"name": t, "sector": "Onbekend", "peers": []})
                   for t in tickers}
    else:
        targets = all_watchlist

    logger.info(f"  {len(targets)} naam/namen te doorlichten…")
    all_results = []

    for ticker, cfg in targets.items():
        try:
            data = screen_ticker(ticker, cfg)
            json_path, html_path = save_report(data)
            all_results.append(data)
            logger.info(f"    Rapport: {html_path}")
        except Exception as e:
            logger.error(f"  {ticker}: FAILED — {e}")

    # Overzichtspagina (altijd herbouwen)
    if all_results:
        overview_path = WATCHLIST_OUTPUT_DIR / "overzicht.html"
        overview_path.write_text(build_overview_html(all_results), encoding="utf-8")
        logger.info(f"Overzicht: {overview_path}")

    logger.info(f"Doorlichting klaar — {len(all_results)}/{len(targets)} geslaagd")
    return all_results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    tickers_arg = sys.argv[1:] if len(sys.argv) > 1 else None
    results = run(tickers_arg)
    print(f"\n{'Ticker':<10} {'Score':>6}  Oordeel")
    print("-" * 55)
    for r in sorted(results, key=lambda x: x.get("overall_score", 0), reverse=True):
        print(f"{r['ticker']:<10} {r.get('overall_score', 0):>5}/100  {r.get('oordeel','')}")
