"""Portfolio Monitor — Orchestrator
Coördineert alle agents en beheert de dagelijkse planning.

Gebruik:
  py main.py run           → dagelijkse pipeline (agents 1-4 + 7) ~10s
  py main.py full          → + thesis, earnings (agents 5-6) ~30s
  py main.py extended      → alles (agents 1-21) ~2 minuten
  py main.py schedule      → dagelijkse scheduler 08:30
  py main.py test          → alleen data + alerts (geen HTML)
  py main.py alerts-only   → snelle alertcheck
  py main.py dashboard     → dashboard herbouwen vanuit bestaande data
  py main.py thesis        → thesis thermometer (agent 5)
  py main.py earnings      → earnings kalender (agent 6)
  py main.py peers         → peer vergelijking (agent 8)
  py main.py valuation     → reele waardeschatting (agent 9)
  py main.py correlation   → macro correlaties + scenario's (agents 10+11)
  py main.py scenarios     → scenario analyse alleen (agent 11)
  py main.py benchmark     → benchmark vergelijking (agent 13)
  py main.py dividends     → dividend tracker (agent 14)
  py main.py fiscal        → fiscaal overzicht + rebalancing (agent 15)
  py main.py profile       → bedrijfsprofiel per positie (agent 20)
  py main.py performance   → TWRR portefeuillerendement (agent 21)
  py main.py note "tekst"  → journaalnotitie toevoegen
  py main.py note NVDA "tekst" → notitie met ticker-tag
  py main.py note-ticker NVDA "tekst" → per-positie notitie opslaan
  py main.py journal       → journaal tonen
  py main.py watchlist     → watchlist doorlichting (agent 12)
  py main.py screen TICKER → doorlicht één naam
"""
import argparse
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config import BRIEFING_TIME, OUTPUT_DIR, DATA_DIR

logger = logging.getLogger(__name__)


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )


# ── Pipeline ──────────────────────────────────────────────────────────────

def run_pipeline(include_thesis: bool = False, include_earnings: bool = False,
                 include_peers: bool = False, include_valuation: bool = False,
                 include_correlation: bool = False, include_scenarios: bool = False,
                 include_benchmark: bool = False, include_dividends: bool = False,
                 include_fiscal: bool = False, include_sectors: bool = False,
                 include_currency: bool = False, include_profile: bool = False,
                 include_performance: bool = False,
                 open_browser: bool = True) -> dict:
    results = {}
    start   = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Pipeline gestart: {start.strftime('%d-%m-%Y %H:%M')}")
    if include_thesis:   logger.info("  [thesis thermometer: AAN]")
    if include_earnings: logger.info("  [earnings kalender:  AAN]")
    logger.info("=" * 60)

    # ── Agent 1 — Data Collector ──────────────────────────────────────────
    try:
        from agents.agent1_data_collector import run as collect
        snapshot = collect()
        results["Agent 1 (Data)"] = "✅ OK"
    except Exception as e:
        logger.error(f"Agent 1 mislukt: {e}")
        results["Agent 1 (Data)"] = f"❌ {e}"
        return results

    # ── Agent 2 — Alert Checker ───────────────────────────────────────────
    try:
        from agents.agent2_alert_checker import run as check_alerts
        alerts = check_alerts(snapshot)
        active = sum(1 for a in alerts if "IN ZONE" in a.get("urgency", ""))
        results["Agent 2 (Alerts)"] = f"✅ OK — {active} actief / {len(alerts)} gecontroleerd"
    except Exception as e:
        logger.error(f"Agent 2 mislukt: {e}")
        results["Agent 2 (Alerts)"] = f"❌ {e}"
        alerts = []

    # ── Agent 3 — Dagbriefing HTML ────────────────────────────────────────
    briefing_path = None
    try:
        from agents.agent3_analyst import run as analyse
        briefing_path = analyse(snapshot, alerts)
        results["Agent 3 (Briefing)"] = f"✅ OK"
    except Exception as e:
        logger.error(f"Agent 3 mislukt: {e}")
        results["Agent 3 (Briefing)"] = f"❌ {e}"

    # ── Agent 5 — Thesis Thermometer (optioneel, trager) ──────────────────
    thesis_data = None
    if include_thesis:
        try:
            from agents.agent5_thesis_checker import run as check_thesis
            thesis_data = check_thesis(snapshot)
            scores = [d["scoring"]["score"] for d in thesis_data["scores"].values()
                      if "scoring" in d and d["scoring"]["score"] is not None]
            avg = round(sum(scores) / len(scores)) if scores else "—"
            results["Agent 5 (Thesis)"] = f"✅ OK — gem. score {avg}/100"
        except Exception as e:
            logger.error(f"Agent 5 mislukt: {e}")
            results["Agent 5 (Thesis)"] = f"❌ {e}"
    else:
        # Laad bestaande thesis data als die er is
        t_path = DATA_DIR / "thesis_scores.json"
        if t_path.exists():
            with open(t_path, encoding="utf-8") as f:
                thesis_data = json.load(f)

    # ── Agent 6 — Earnings Kalender (optioneel) ───────────────────────────
    earnings_data = None
    if include_earnings:
        try:
            from agents.agent6_earnings_calendar import run as fetch_earnings
            earnings_data = fetch_earnings()
            upcoming = len(earnings_data.get("upcoming_45d", []))
            results["Agent 6 (Earnings)"] = f"✅ OK — {upcoming} earnings ≤45d"
        except Exception as e:
            logger.error(f"Agent 6 mislukt: {e}")
            results["Agent 6 (Earnings)"] = f"❌ {e}"
    else:
        e_path = DATA_DIR / "earnings_calendar.json"
        if e_path.exists():
            with open(e_path, encoding="utf-8") as f:
                earnings_data = json.load(f)

    # ── Agent 8 — Peer Vergelijking (optioneel) ──────────────────────────
    peer_data = None
    if include_peers:
        try:
            from agents.agent8_peer_comparison import run as compare_peers
            peer_data = compare_peers()
            results["Agent 8 (Peers)"] = "✅ OK"
        except Exception as e:
            logger.error(f"Agent 8 mislukt: {e}")
            results["Agent 8 (Peers)"] = f"❌ {e}"
    else:
        p_path = DATA_DIR / "peer_comparison.json"
        if p_path.exists():
            with open(p_path, encoding="utf-8") as f:
                peer_data = json.load(f)

    # ── Agent 9 — Waardering (optioneel) ─────────────────────────────────
    valuation_data = None
    if include_valuation:
        try:
            from agents.agent9_valuation import run as value_positions
            valuation_data = value_positions(snapshot)
            results["Agent 9 (Waardering)"] = "✅ OK"
        except Exception as e:
            logger.error(f"Agent 9 mislukt: {e}")
            results["Agent 9 (Waardering)"] = f"❌ {e}"
    else:
        v_path = DATA_DIR / "valuation.json"
        if v_path.exists():
            with open(v_path, encoding="utf-8") as f:
                valuation_data = json.load(f)

    # ── Agent 10 — Correlatie (optioneel) ────────────────────────────────
    corr_data = None
    if include_correlation:
        try:
            from agents.agent10_macro_correlation import run as calc_correlation
            corr_data = calc_correlation(snapshot)
            results["Agent 10 (Correlatie)"] = "✅ OK"
        except Exception as e:
            logger.error(f"Agent 10 mislukt: {e}")
            results["Agent 10 (Correlatie)"] = f"❌ {e}"
    else:
        c_path = DATA_DIR / "macro_correlation.json"
        if c_path.exists():
            with open(c_path, encoding="utf-8") as f:
                corr_data = json.load(f)

    # ── Agent 11 — Scenario Analyse (optioneel) ───────────────────────────
    scenario_data = None
    if include_scenarios or include_correlation:
        try:
            from agents.agent11_scenario_analysis import run as run_scenarios
            scenario_data = run_scenarios(snapshot)
            results["Agent 11 (Scenarios)"] = "✅ OK"
        except Exception as e:
            logger.error(f"Agent 11 mislukt: {e}")
            results["Agent 11 (Scenarios)"] = f"❌ {e}"
    else:
        s_path = DATA_DIR / "scenario_analysis.json"
        if s_path.exists():
            with open(s_path, encoding="utf-8") as f:
                scenario_data = json.load(f)

    # ── Agent 13 — Benchmark Vergelijking (optioneel) ─────────────────────
    benchmark_data = None
    if include_benchmark:
        try:
            from agents.agent13_benchmark import run as run_benchmark
            benchmark_data = run_benchmark(snapshot)
            results["Agent 13 (Benchmark)"] = "OK"
        except Exception as e:
            logger.error(f"Agent 13 mislukt: {e}")
            results["Agent 13 (Benchmark)"] = f"FOUT {e}"
    else:
        b_path = DATA_DIR / "benchmark.json"
        if b_path.exists():
            with open(b_path, encoding="utf-8") as f:
                benchmark_data = json.load(f)

    # ── Agent 14 — Dividend Tracker (optioneel) ────────────────────────
    dividend_data = None
    if include_dividends:
        try:
            from agents.agent14_dividend_tracker import run as run_dividends
            dividend_data = run_dividends()
            results["Agent 14 (Dividenden)"] = "OK"
        except Exception as e:
            logger.error(f"Agent 14 mislukt: {e}")
            results["Agent 14 (Dividenden)"] = f"FOUT {e}"
    else:
        d_path = DATA_DIR / "dividends.json"
        if d_path.exists():
            with open(d_path, encoding="utf-8") as f:
                dividend_data = json.load(f)

    # ── Agent 15 — Fiscaal Overzicht (optioneel) ───────────────────────
    fiscal_data = None
    if include_fiscal:
        try:
            from agents.agent15_fiscal_overview import run as run_fiscal
            fiscal_data = run_fiscal(snapshot)
            results["Agent 15 (Fiscaal)"] = "OK"
        except Exception as e:
            logger.error(f"Agent 15 mislukt: {e}")
            results["Agent 15 (Fiscaal)"] = f"FOUT {e}"
    else:
        f_path = DATA_DIR / "fiscal.json"
        if f_path.exists():
            with open(f_path, encoding="utf-8") as f:
                fiscal_data = json.load(f)

    # ── Agent 19 — Valuta Blootstelling (optioneel) ───────────────────────
    if include_currency:
        try:
            from agents.agent19_currency import run as run_currency
            run_currency(snapshot)
            results["Agent 19 (Valuta)"] = "OK"
        except Exception as e:
            logger.error(f"Agent 19 mislukt: {e}")
            results["Agent 19 (Valuta)"] = f"FOUT {e}"

    # ── Agent 17 — Sector Analyse (optioneel) ─────────────────────────────
    sector_data = None
    if include_sectors:
        try:
            from agents.agent17_sector import run as run_sectors
            sector_data = run_sectors(snapshot)
            results["Agent 17 (Sectoren)"] = "OK"
        except Exception as e:
            logger.error(f"Agent 17 mislukt: {e}")
            results["Agent 17 (Sectoren)"] = f"FOUT {e}"
    else:
        s17_path = DATA_DIR / "sector_analysis.json"
        if s17_path.exists():
            with open(s17_path, encoding="utf-8") as f:
                sector_data = json.load(f)

    # ── Agent 20 — Bedrijfsprofiel (optioneel) ────────────────────────────
    profile_data = None
    if include_profile:
        try:
            from agents.agent20_company_profile import run as run_profile
            profile_data = run_profile()
            results["Agent 20 (Profiel)"] = "✅ OK"
        except Exception as e:
            logger.error(f"Agent 20 mislukt: {e}")
            results["Agent 20 (Profiel)"] = f"❌ {e}"
    else:
        p20_path = DATA_DIR / "company_profiles.json"
        if p20_path.exists():
            with open(p20_path, encoding="utf-8") as f:
                profile_data = json.load(f)

    # ── Agent 21 — Rendement TWRR (optioneel) ────────────────────────────
    performance_data = None
    if include_performance:
        try:
            from agents.agent21_performance import run as run_performance
            performance_data = run_performance()
            results["Agent 21 (Rendement)"] = "✅ OK"
        except Exception as e:
            logger.error(f"Agent 21 mislukt: {e}")
            results["Agent 21 (Rendement)"] = f"❌ {e}"
    else:
        p21_path = DATA_DIR / "performance.json"
        if p21_path.exists():
            with open(p21_path, encoding="utf-8") as f:
                performance_data = json.load(f)

    # ── Agent 7 — Dashboard ───────────────────────────────────────────────
    dashboard_path = None
    try:
        from agents.agent7_dashboard import run as build_dashboard
        dashboard_path = build_dashboard(
            snapshot, thesis_data, earnings_data,
            peer_data, valuation_data, corr_data, scenario_data,
            benchmark_data, dividend_data, fiscal_data, sector_data,
            profile_data, performance_data,
        )
        results["Agent 7 (Dashboard)"] = "✅ OK"
    except Exception as e:
        logger.error(f"Agent 7 mislukt: {e}")
        results["Agent 7 (Dashboard)"] = f"❌ {e}"

    # ── Agent 4 — Notifier ────────────────────────────────────────────────
    notify_path = dashboard_path or briefing_path
    if notify_path:
        try:
            from agents.agent4_notifier import run as notify
            notify(notify_path, alerts, open_browser=open_browser, send_mail=True)
            results["Agent 4 (Notifier)"] = "✅ OK"
        except Exception as e:
            logger.error(f"Agent 4 mislukt: {e}")
            results["Agent 4 (Notifier)"] = f"❌ {e}"

    elapsed = (datetime.now() - start).seconds
    logger.info(f"\nPipeline klaar in {elapsed}s")
    for agent, status in results.items():
        logger.info(f"  {agent}: {status}")

    return results


# ── Scheduler ─────────────────────────────────────────────────────────────

def run_scheduler() -> None:
    try:
        import schedule
    except ImportError:
        raise ImportError("pip install schedule")

    logger.info(f"Scheduler gestart — pipeline draait dagelijks om {BRIEFING_TIME}.")
    logger.info("Ctrl+C om te stoppen.\n")

    # Dagelijkse snelle run
    schedule.every().day.at(BRIEFING_TIME).do(run_pipeline)
    # Wekelijkse extended run op maandag (alle agents)
    schedule.every().monday.at(BRIEFING_TIME).do(
        run_pipeline,
        include_thesis=True, include_earnings=True,
        include_peers=True, include_valuation=True,
        include_correlation=True, include_scenarios=True,
        include_benchmark=True, include_dividends=True,
        include_fiscal=True, include_sectors=True,
        include_currency=True, include_profile=True,
        include_performance=True,
    )

    now = datetime.now()
    if now.hour >= 8:
        logger.info("Na 08:00 — voer pipeline direct uit…")
        run_pipeline()

    while True:
        schedule.run_pending()
        time.sleep(60)


# ── Transactie helper ─────────────────────────────────────────────────────

def _do_transaction(tx_type: str, ticker: str, shares_str: str, price_str: str, note: str = "") -> None:
    """
    Verwerkt een koop- of verkooptransactie:
    1. Herberekent shares + cost_basis in config.py
    2. Voegt toe aan data/transactions.json
    3. Drukt bevestiging af
    """
    import re
    import json as _json
    from datetime import datetime as _dt
    from config import POSITIONS as POS, DATA_DIR as DDIR, BASE_DIR

    try:
        shares_delta = int(shares_str)
        trade_price  = float(price_str)
    except ValueError:
        print(f"Fout: AANTAL moet een geheel getal zijn, PRIJS een decimaal getal.")
        sys.exit(1)

    if ticker not in POS:
        print(f"Fout: {ticker} niet gevonden in POSITIONS. Voeg eerst toe aan config.py.")
        sys.exit(1)

    old_shares = int(POS[ticker]["shares"])
    old_cost   = float(POS[ticker]["cost_basis"])
    currency   = POS[ticker]["currency"]
    realized   = None

    if tx_type == "buy":
        new_shares = old_shares + shares_delta
        if new_shares <= 0:
            print(f"Fout: kan niet meer aandelen kopen dan te verhandelen zijn.")
            sys.exit(1)
        new_cost = (old_shares * old_cost + shares_delta * trade_price) / new_shares
        print(f"KOOP {ticker}: {old_shares} + {shares_delta} = {new_shares} aandelen")
        print(f"Nieuwe gewogen gemiddelde kostprijs: {currency} {new_cost:.4f}  (was: {old_cost:.4f})")
    else:  # sell
        if shares_delta > old_shares:
            print(f"Fout: wil {shares_delta} verkopen maar je hebt maar {old_shares} aandelen.")
            sys.exit(1)
        new_shares = old_shares - shares_delta
        new_cost   = old_cost  # bij deelverkoop blijft kostprijs gelijk (FIFO/avg)
        realized   = (trade_price - old_cost) * shares_delta
        print(f"VERKOOP {ticker}: {old_shares} - {shares_delta} = {new_shares} aandelen")
        print(f"Gerealiseerde winst/verlies: {currency} {realized:+,.2f}")
        if new_shares == 0:
            print(f"Positie {ticker} volledig gesloten.")

    # ── Config.py updaten ─────────────────────────────────────────────────
    config_path = BASE_DIR / "config.py"
    text = config_path.read_text(encoding="utf-8")
    lines = text.split("\n")
    updated = False
    for i, line in enumerate(lines):
        if f'"{ticker}"' in line and '"shares"' in line and '"cost_basis"' in line:
            line = re.sub(r'"shares":\s*\d+', f'"shares": {new_shares}', line)
            line = re.sub(r'"cost_basis":\s*[\d.]+', f'"cost_basis": {new_cost:.4f}', line)
            lines[i] = line
            updated = True
            break

    if not updated:
        print(f"WAARSCHUWING: kon {ticker} niet vinden in config.py. Pas handmatig aan.")
    else:
        config_path.write_text("\n".join(lines), encoding="utf-8")
        print(f"config.py bijgewerkt.")

    # ── Transactie opslaan ────────────────────────────────────────────────
    DDIR.mkdir(exist_ok=True)
    tx_path = DDIR / "transactions.json"
    tx_data = {"entries": []}
    if tx_path.exists():
        try:
            with open(tx_path, encoding="utf-8") as f:
                tx_data = _json.load(f)
        except Exception:
            pass

    entry = {
        "datetime":      _dt.now().isoformat(timespec="seconds"),
        "type":          tx_type,
        "ticker":        ticker,
        "shares":        shares_delta,
        "price":         trade_price,
        "currency":      currency,
        "shares_old":    old_shares,
        "shares_new":    new_shares,
        "cost_basis_old": old_cost,
        "cost_basis_new": round(new_cost, 4),
        "realized_gain": round(realized, 2) if realized is not None else None,
        "note":          note.strip(),
    }
    tx_data.setdefault("entries", []).append(entry)
    with open(tx_path, "w", encoding="utf-8") as f:
        _json.dump(tx_data, f, indent=2, ensure_ascii=False)

    print(f"Transactie opgeslagen in {tx_path}")
    if note:
        print(f"Notitie: {note}")


# ── CLI ───────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Portfolio Monitor")
    parser.add_argument(
        "command",
        choices=["run", "full", "extended", "schedule", "test", "alerts-only",
                 "dashboard", "thesis", "earnings", "peers", "valuation",
                 "correlation", "scenarios", "watchlist", "screen",
                 "benchmark", "dividends", "fiscal", "sectors", "currency",
                 "profile", "performance",
                 "buy", "sell", "transactions",
                 "note", "note-ticker", "journal",
                 "report", "gains",
                 "add-watch", "remove-watch", "watchlist-ready",
                 "serve"],
        nargs="?",
        default="run",
    )
    parser.add_argument("ticker", nargs="?", default=None,
                        help="Ticker voor 'screen' commando (bijv. py main.py screen ZETA)")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--debug",      action="store_true")
    args, _unknown = parser.parse_known_args()

    setup_logging("DEBUG" if args.debug else "INFO")

    match args.command:
        case "run":
            run_pipeline(open_browser=not args.no_browser)

        case "full":
            logger.info("Volledige run — inclusief thesis thermometer & earnings kalender")
            run_pipeline(include_thesis=True, include_earnings=True,
                         open_browser=not args.no_browser)

        case "schedule":
            run_scheduler()

        case "test":
            logger.info("Test modus — alleen data ophalen en printen")
            from agents.agent1_data_collector import run as collect
            from agents.agent2_alert_checker  import run as check_alerts
            snapshot = collect()
            alerts   = check_alerts(snapshot)
            s = snapshot.get("summary", {})
            print(f"\n{'='*55}")
            print(f"Portefeuillewaarde: €{s.get('total_value_eur', 0):,.0f}")
            print(f"Totaal rendement:   {s.get('total_gain_pct', 0):+.1f}%\n")
            print(f"{'Ticker':<12} {'Valuta':<6} {'Koers':>10}  {'Dag%':>7}  {'Rendement':>10}")
            print("-" * 55)
            for ticker, p in snapshot.get("positions", {}).items():
                if "price" in p:
                    dc = p.get("day_change_pct", 0) or 0
                    gp = p.get("gain_pct", 0) or 0
                    print(f"{ticker:<12} {p['currency']:<6} {p['price']:>10.2f}  {dc:>+7.2f}%  {gp:>+9.1f}%")

        case "alerts-only":
            from agents.agent1_data_collector import run as collect
            from agents.agent2_alert_checker  import run as check_alerts
            snapshot = collect()
            alerts   = check_alerts(snapshot)
            print(f"\nAlerts ({len(alerts)} gecontroleerd):")
            for a in alerts:
                print(f"  {a['urgency']}  {a['ticker']:6s} — {a['message']}")

        case "dashboard":
            logger.info("Dashboard herbouwen vanuit bestaande data…")
            from agents.agent7_dashboard import run as build_dashboard
            path = build_dashboard()
            logger.info(f"Dashboard: {path}")
            if not args.no_browser:
                from agents.agent4_notifier import open_in_browser
                open_in_browser(path)

        case "thesis":
            logger.info("Thesis thermometer…")
            from agents.agent5_thesis_checker import run as check_thesis
            result = check_thesis()
            print(f"\n{'Ticker':<12} {'Score':>6}  {'Bar':<12}  Verdict")
            print("-" * 55)
            for ticker, data in result["scores"].items():
                if "error" in data:
                    print(f"{ticker:<12} ERROR   {data['error'][:30]}")
                    continue
                s   = data["scoring"]
                sc  = s.get("score", 0) or 0
                bar = "#" * round(sc / 10) + "." * (10 - round(sc / 10))
                print(f"{ticker:<12} {sc:>5}%  [{bar}]  {s.get('verdict','')}")

        case "earnings":
            logger.info("Earnings kalender…")
            from agents.agent6_earnings_calendar import run as fetch_earnings
            result = fetch_earnings()
            upcoming = result.get("upcoming_45d", [])
            if upcoming:
                print(f"\nAankomende earnings ({len(upcoming)}):")
                print(f"{'Ticker':<10} {'Datum':<14} {'Dagen':>6}  {'Beat%':>6}  Urgentie")
                print("-" * 55)
                for e in upcoming:
                    br = f"{e['beat_rate']}%" if e.get("beat_rate") else "—"
                    print(f"{e['ticker']:<10} {str(e['date']):<14} {e['days_until']:>6}  {br:>6}  {e['urgency']}")
            else:
                print("Geen earnings binnen 45 dagen.")

        case "extended":
            logger.info("Extended run — alle agents")
            run_pipeline(
                include_thesis=True, include_earnings=True,
                include_peers=True, include_valuation=True,
                include_correlation=True, include_scenarios=True,
                include_benchmark=True, include_dividends=True,
                include_fiscal=True, include_sectors=True,
                include_currency=True, include_profile=True,
                include_performance=True,
                open_browser=not args.no_browser,
            )

        case "serve":
            logger.info("Serve modus — pipeline draaien + dashboard server starten")
            run_pipeline(
                include_thesis=True, include_earnings=True,
                include_peers=True, include_valuation=True,
                include_correlation=True, include_scenarios=True,
                include_benchmark=True, include_dividends=True,
                include_fiscal=True, include_sectors=True,
                include_currency=True, include_profile=True,
                include_performance=True,
                open_browser=False,   # server opent browser zelf
            )
            # Bouw dashboard opnieuw (pipeline bouwt het al, maar zeker voor de zekerheid)
            from agents.agent7_dashboard import run as build_dashboard
            build_dashboard()
            # Open browser via server
            if not args.no_browser:
                from agents.dashboard_server import start_daemon, server_url
                port = start_daemon()
                import time; time.sleep(0.4)
                from agents.agent4_notifier import open_in_browser
                open_in_browser(server_url(), use_server=False)
            # Blokkeer (server blijft draaien)
            from agents.dashboard_server import run_blocking
            run_blocking()

        case "peers":
            logger.info("Peer vergelijking…")
            from agents.agent8_peer_comparison import run as compare_peers
            result = compare_peers()
            print(f"\n{'Ticker':<12} {'Score':>6}  {'Bar':<12}  Verdict")
            print("-" * 55)
            for ticker, data in result["comparisons"].items():
                s  = data["scoring"]
                sc = s.get("score") or 0
                bar = "#" * round(sc / 10) + "." * (10 - round(sc / 10))
                print(f"{ticker:<12} {sc:>5}%  [{bar}]  {s.get('verdict','')}")

        case "valuation":
            logger.info("Reële waardeschatting…")
            from agents.agent9_valuation import run as value_positions
            from config import POSITIONS as POS
            result = value_positions()
            print(f"\n{'Ticker':<12} {'Koers':>9}  {'Fair Value':>10}  {'MoS%':>7}  Zone")
            print("-" * 65)
            for t, v in result["valuations"].items():
                if "error" in v:
                    print(f"{t:<12} ERROR  {v['error']}")
                    continue
                p   = v.get("current_price", 0)
                fv  = v.get("fair_value") or 0
                mos = v.get("margin_of_safety") or 0
                cur = "$" if POS[t]["currency"] == "USD" else "e"
                print(f"{t:<12} {cur}{p:>8.2f}  {cur}{fv:>9.0f}  {mos:>+7.1f}%  {v.get('zone','')}")

        case "correlation":
            logger.info("Macro correlatie + scenario analyse…")
            from agents.agent10_macro_correlation import run as calc_correlation
            from agents.agent11_scenario_analysis import run as run_scenarios
            corr = calc_correlation()
            scen = run_scenarios()
            print(f"\nPortfolio betas:")
            for f, b in corr.get("portfolio_betas", {}).items():
                print(f"  {f:<14} beta={b['beta']}  —  {b['interpretation']}")
            print(f"\nConcentratie HHI: {corr.get('concentration_hhi')} — {corr.get('concentration_verdict')}")
            print(f"\nScenario's:")
            for name, s in scen.get("scenarios", {}).items():
                print(f"  {name:<22} {s['total_impact_pct']:>+6.1f}%  (e{s['total_impact_eur']:>+,.0f})")

        case "scenarios":
            logger.info("Scenario analyse…")
            from agents.agent11_scenario_analysis import run as run_scenarios
            result = run_scenarios()
            print(f"\n{'Scenario':<22} {'Impact e':>10}  {'Impact %':>9}  Slechtste positie")
            print("-" * 65)
            for name, s in result.get("scenarios", {}).items():
                eur  = s["total_impact_eur"]
                pct  = s["total_impact_pct"]
                worst = s.get("worst_position", "—")
                sign = "+" if eur >= 0 else ""
                print(f"{name:<22} {sign}e{abs(eur):>9,.0f}  {pct:>+8.1f}%  {worst}")

        case "benchmark":
            logger.info("Benchmark vergelijking...")
            from agents.agent13_benchmark import run as run_benchmark
            result = run_benchmark()
            port   = result.get("portfolio_returns", {})
            print(f"\n{'Periode':<10} {'Portfolio':>10}  {'S&P500':>8}  {'MSCI World':>10}  {'AEX':>8}  {'Nasdaq':>8}")
            print("-" * 65)
            for period, label in [("30d","30 dagen"), ("90d","90 dagen"), ("365d","1 jaar")]:
                pr = port.get(period)
                pr_str = f"{pr:+.1f}%" if pr is not None else "—"
                benchmarks = result.get("benchmarks", {})
                row = f"{label:<10} {pr_str:>10}"
                for bname in ["S&P 500", "MSCI World", "AEX", "Nasdaq"]:
                    br = benchmarks.get(bname, {}).get(f"return_{period}")
                    row += f"  {(f'{br:+.1f}%') if br is not None else '—':>8}"
                print(row)
            print(f"\nPerformance attributie (top bijdragers vanuit kostprijs):")
            for a in result.get("performance_attribution", [])[:5]:
                sign = "+" if a["return_pct"] >= 0 else ""
                print(f"  {a['ticker']:<12} rendement={sign}{a['return_pct']:.1f}%  bijdrage={a['contribution_pct']:+.2f}%")

        case "dividends":
            logger.info("Dividend tracker...")
            from agents.agent14_dividend_tracker import run as run_dividends
            result = run_dividends()
            eurusd = result.get("eurusd_used", 1.10)
            print(f"\n{'Ticker':<12} {'Payer':>5}  {'YoC%':>6}  {'Yield%':>6}  {'Inkomen':>10}  {'Ex-div':>12}")
            print("-" * 65)
            for ticker, d in result["dividends"].items():
                if "error" in d:
                    print(f"{ticker:<12} ERROR  {d['error'][:30]}")
                    continue
                payer   = "Ja " if d.get("is_dividend_payer") else "Nee"
                yoc_v   = d.get("yield_on_cost_pct")
                yld_v   = d.get("div_yield_pct")
                yoc     = f"{yoc_v:.2f}%" if yoc_v is not None else "—"
                yld     = f"{yld_v:.2f}%" if yld_v is not None else "—"
                inc     = d.get("annual_income_est")
                inc_str = f"EUR {inc/eurusd:,.0f}" if inc and d["currency"]=="USD" else f"EUR {inc:,.0f}" if inc else "—"
                exd     = d.get("ex_dividend_date") or "—"
                print(f"{ticker:<12} {payer:>5}  {yoc:>6}  {yld:>6}  {inc_str:>10}  {exd:>12}")
            print(f"\nTotaal jaarinkomen: EUR {result['total_annual_income_eur']:,.0f}")

        case "fiscal":
            logger.info("Fiscaal overzicht + rebalancing...")
            from agents.agent15_fiscal_overview import run as run_fiscal
            result = run_fiscal()
            totals = result["totals"]
            box3   = result["box3"]
            print(f"\n{'Ticker':<12} {'Kostprijs EUR':>13}  {'Waarde EUR':>10}  {'Winst EUR':>10}  {'W%':>6}")
            print("-" * 60)
            for t, p in result["positions"].items():
                if "error" in p:
                    continue
                g  = p["unrealized_gain_eur"]
                gs = "+" if g >= 0 else ""
                print(f"{t:<12} {p['cost_total_eur']:>13,.0f}  {p['value_total_eur']:>10,.0f}  {gs}{g:>9,.0f}  {p['unrealized_gain_pct']:>+5.1f}%")
            g  = totals["unrealized_gain_eur"]
            gs = "+" if g >= 0 else ""
            print(f"\n{'TOTAAL':<12} {totals['cost_eur']:>13,.0f}  {totals['value_eur']:>10,.0f}  {gs}{abs(g):>9,.0f}  {totals['unrealized_gain_pct']:>+5.1f}%")
            print(f"\nBox 3 schatting {box3['jaar']}: EUR {box3['geschatte_belasting_eur']:,.0f}/jaar  (effectief {box3['effectief_tarief_pct']:.2f}%)")
            reb = result.get("rebalancing", [])
            if reb:
                print(f"\nRebalancing advies ({len(reb)} trades):")
                for trade in reb:
                    sign = "+" if trade["delta_eur"] > 0 else ""
                    print(f"  {trade['action']:<10} {trade['ticker']:<10} {sign}EUR {abs(trade['delta_eur']):,.0f}  ({trade['current_weight_pct']:.1f}% -> {trade['target_weight_pct']:.1f}%)")

        case "sectors":
            logger.info("Sector concentratie analyse...")
            from agents.agent17_sector import run as run_sectors
            result = run_sectors()
            print(f"\n{'Sector':<26} {'Gewicht':>7}  {'Waarde EUR':>11}  {'Rendement':>10}  Posities")
            print("-" * 80)
            for sd in result.get("sectors", []):
                rs = "+" if sd["weighted_return_pct"] >= 0 else ""
                print(f"{sd['name']:<26} {sd['weight_pct']:>6.1f}%  {sd['value_eur']:>11,.0f}  "
                      f"{rs}{sd['weighted_return_pct']:>+9.1f}%  {', '.join(sd['tickers'])}")
            print(f"\nHHI: {result['hhi']:.3f} — {result['hhi_verdict']}")

        case "profile":
            logger.info("Bedrijfsprofiel ophalen (agent 20)…")
            from agents.agent20_company_profile import run as run_profile
            result = run_profile()
            print(f"\n{'Ticker':<12} {'Naam':<30} {'Sector':<20} {'Land':<12} {'MktCap':>10}  Omzet")
            print("-" * 95)
            for t, p in result["profiles"].items():
                if "error" in p:
                    print(f"{t:<12} FOUT — {p['error'][:40]}")
                    continue
                print(f"{t:<12} {p.get('name','')[:28]:<30} {p.get('sector','')[:18]:<20} "
                      f"{p.get('country','')[:10]:<12} {(p.get('marketcap_fmt') or '—'):>10}  {p.get('revenue_direction','—')}")

        case "performance":
            logger.info("Portfolio rendement berekenen (agent 21)…")
            from agents.agent21_performance import run as run_performance
            result = run_performance()
            total  = result.get("twrr_total", {})
            ytd    = result.get("twrr_ytd", {})
            sp500t = result.get("sp500_total")
            sp500y = result.get("sp500_ytd")
            alphat = result.get("alpha_total")
            alphay = result.get("alpha_ytd")
            def _fmt(v):  return f"{v:+.2f}%" if v is not None else "—"
            print(f"\n{'Periode':<14} {'Portfolio':>10}  {'S&P 500':>10}  {'Alpha':>8}")
            print("-" * 50)
            print(f"{'Totaal':<14} {_fmt(total.get('twrr')):>10}  {_fmt(sp500t):>10}  {_fmt(alphat):>8}")
            print(f"{'YTD':<14} {_fmt(ytd.get('twrr')):>10}  {_fmt(sp500y):>10}  {_fmt(alphay):>8}")
            if result.get("twrr_per_year"):
                print(f"\nPer jaar:")
                for yr, r in sorted(result["twrr_per_year"].items()):
                    print(f"  {yr}: {_fmt(r)}")

        case "note-ticker":
            # py main.py note-ticker TICKER "tekst"
            import json as _json
            from datetime import datetime as _dt
            extra_args = [a for a in sys.argv[2:] if not a.startswith("--")]
            if len(extra_args) < 2:
                print("Gebruik: py main.py note-ticker TICKER \"tekst\"")
                print("Voorbeeld: py main.py note-ticker NVDA \"AI shovel play, exit bij P/E >80\"")
                sys.exit(1)
            nt_ticker = extra_args[0].upper()
            nt_text   = " ".join(extra_args[1:])
            DATA_DIR.mkdir(exist_ok=True)
            notes_path = DATA_DIR / "position_notes.json"
            notes = {}
            if notes_path.exists():
                try:
                    with open(notes_path, encoding="utf-8") as f:
                        notes = _json.load(f)
                except Exception:
                    pass
            notes[nt_ticker] = {
                "text":       nt_text.strip(),
                "updated_at": _dt.now().isoformat(timespec="seconds"),
            }
            with open(notes_path, "w", encoding="utf-8") as f:
                _json.dump(notes, f, indent=2, ensure_ascii=False)
            print(f"Notitie opgeslagen voor {nt_ticker}: {nt_text}")

        case "buy":
            # py main.py buy TICKER SHARES PRICE [notitie]
            extra = [a for a in sys.argv[2:] if not a.startswith("--")]
            if len(extra) < 3:
                print("Gebruik: py main.py buy TICKER AANTAL PRIJS")
                print("Voorbeeld: py main.py buy NVDA 10 205.50")
                sys.exit(1)
            _do_transaction("buy", extra[0].upper(), extra[1], extra[2],
                            " ".join(extra[3:]) if len(extra) > 3 else "")

        case "sell":
            # py main.py sell TICKER SHARES PRICE [notitie]
            extra = [a for a in sys.argv[2:] if not a.startswith("--")]
            if len(extra) < 3:
                print("Gebruik: py main.py sell TICKER AANTAL PRIJS")
                print("Voorbeeld: py main.py sell TSM 5 420.00")
                sys.exit(1)
            _do_transaction("sell", extra[0].upper(), extra[1], extra[2],
                            " ".join(extra[3:]) if len(extra) > 3 else "")

        case "transactions":
            import json as _json
            tx_path = DATA_DIR / "transactions.json"
            if not tx_path.exists():
                print("Nog geen transacties.")
            else:
                with open(tx_path, encoding="utf-8") as f:
                    tx = _json.load(f)
                entries = sorted(tx.get("entries", []),
                                 key=lambda x: x.get("datetime", ""), reverse=True)
                print(f"\nTransactielog ({len(entries)} transacties):")
                print("-" * 70)
                for e in entries:
                    dt    = e.get("datetime", "—")[:16].replace("T", " ")
                    kind  = e.get("type", "").upper()
                    t     = e.get("ticker", "")
                    sh    = e.get("shares", 0)
                    pr    = e.get("price", 0)
                    curr  = "$" if e.get("currency","USD") == "USD" else "EUR"
                    real  = e.get("realized_gain")
                    r_str = f"  gerealiseerd: {curr}{real:+,.0f}" if real is not None else ""
                    print(f"  {dt}  {kind:<8} {t:<10} {sh}x @ {curr}{pr:.2f}{r_str}")

        case "currency":
            logger.info("EUR/USD valuta-analyse...")
            from agents.agent19_currency import run as run_currency
            result = run_currency()
            usd = result["usd_exposure"]
            eur = result["eur_exposure"]
            print(f"\nEUR/USD: {result['eurusd_current']:.4f}")
            print(f"USD: {usd['weight_pct']:.1f}%  (EUR {usd['value_eur']:,.0f})")
            print(f"EUR: {eur['weight_pct']:.1f}%  (EUR {eur['value_eur']:,.0f})")
            print(f"\n{result['exposure_verdict']}")
            print(f"\nGevoeligheid:")
            for s in result["sensitivity"]:
                sign = "+" if s["eurusd_change_pct"] > 0 else ""
                print(f"  EUR/USD {sign}{s['eurusd_change_pct']}%  ->  portfolio EUR {s['delta_pct']:+.1f}%  ({s['delta_eur']:+,.0f})")

        case "report":
            extra = [a for a in sys.argv[2:] if not a.startswith("--")]
            q_arg = extra[0] if extra else None
            logger.info(f"Kwartaalrapport genereren{' voor ' + q_arg if q_arg else ''}...")
            from agents.agent18_quarterly_report import run as make_report
            path = make_report(q_arg)
            print(f"\nRapport: {path}")
            if not args.no_browser:
                from agents.agent4_notifier import open_in_browser
                open_in_browser(path)

        case "gains":
            extra = [a for a in sys.argv[2:] if not a.startswith("--")]
            year  = int(extra[0]) if extra else datetime.now().year
            import json as _json
            tx_path = DATA_DIR / "transactions.json"
            if not tx_path.exists():
                print("Geen transacties gevonden.")
            else:
                with open(tx_path, encoding="utf-8") as f:
                    tx = _json.load(f)
                sells = [e for e in tx.get("entries", [])
                         if e.get("type") == "sell" and e.get("datetime","").startswith(str(year))]
                if not sells:
                    print(f"Geen verkooptransacties in {year}.")
                else:
                    total_gain = 0.0
                    print(f"\nGerealiseerde winst/verlies {year}:")
                    print(f"{'Datum':<12} {'Ticker':<10} {'Aandelen':>8}  {'Prijs':>10}  {'Kostprijs':>10}  {'Winst':>12}")
                    print("-" * 70)
                    for e in sorted(sells, key=lambda x: x["datetime"]):
                        g = e.get("realized_gain") or 0
                        total_gain += g
                        curr = "$" if e.get("currency","USD") == "USD" else "EUR"
                        print(f"{e['datetime'][:10]:<12} {e['ticker']:<10} {e['shares']:>8}  "
                              f"{curr}{e['price']:>9.2f}  {curr}{e.get('cost_basis_old',0):>9.2f}  {g:>+12,.2f}")
                    print(f"\nTotaal gerealiseerd {year}: {total_gain:+,.2f}")
                    if abs(total_gain) > 0:
                        print(f"\nNOTA BENE: gerealiseerde winst valt normaal in Box 3 voor particulieren.")
                        print(f"Bij actief handelen (>26x/jaar) kan de Belastingdienst Box 1 toepassen.")

        case "add-watch":
            # py main.py add-watch TICKER "Naam" Sector PEER1 PEER2
            extra = [a for a in sys.argv[2:] if not a.startswith("--")]
            if len(extra) < 3:
                print("Gebruik: py main.py add-watch TICKER \"Naam\" Sector [PEER1] [PEER2]")
                print("Voorbeeld: py main.py add-watch RXRX \"Recursion Pharma\" Biotech BMY PFE")
                sys.exit(1)
            import json as _json
            wl_extra_path = DATA_DIR / "watchlist_extra.json"
            wl_extra = {"entries": {}}
            if wl_extra_path.exists():
                try:
                    with open(wl_extra_path, encoding="utf-8") as f:
                        wl_extra = _json.load(f)
                except Exception:
                    pass
            new_ticker = extra[0].upper()
            new_entry  = {
                "name":   extra[1],
                "sector": extra[2],
                "peers":  [p.upper() for p in extra[3:5]],
            }
            wl_extra.setdefault("entries", {})[new_ticker] = new_entry
            DATA_DIR.mkdir(exist_ok=True)
            with open(wl_extra_path, "w", encoding="utf-8") as f:
                _json.dump(wl_extra, f, indent=2, ensure_ascii=False)
            print(f"'{new_ticker}' ({new_entry['name']}) toegevoegd aan watchlist.")
            print(f"Voer 'py main.py screen {new_ticker}' uit om direct te screenen.")

        case "remove-watch":
            extra = [a for a in sys.argv[2:] if not a.startswith("--")]
            if not extra:
                print("Gebruik: py main.py remove-watch TICKER")
                sys.exit(1)
            import json as _json
            ticker_rm = extra[0].upper()
            wl_extra_path = DATA_DIR / "watchlist_extra.json"
            if wl_extra_path.exists():
                with open(wl_extra_path, encoding="utf-8") as f:
                    wl_extra = _json.load(f)
                removed = wl_extra.get("entries", {}).pop(ticker_rm, None)
                with open(wl_extra_path, "w", encoding="utf-8") as f:
                    _json.dump(wl_extra, f, indent=2, ensure_ascii=False)
                if removed:
                    print(f"'{ticker_rm}' verwijderd uit watchlist_extra.")
                else:
                    print(f"'{ticker_rm}' niet gevonden in watchlist_extra. Zit het in config.py WATCHLIST? Pas dat dan handmatig aan.")
            else:
                print("Geen watchlist_extra.json gevonden.")

        case "watchlist-ready":
            logger.info("Controleer welke watchlist-namen klaar zijn voor instap...")
            from pathlib import Path as P
            wl_dir = DATA_DIR / "watchlist"
            if not wl_dir.exists():
                print("Voer eerst py main.py watchlist uit.")
            else:
                import json as _json
                ready = []
                not_ready = []
                for jf in sorted(wl_dir.glob("*_report.json")):
                    try:
                        with open(jf, encoding="utf-8") as f:
                            r = _json.load(f)
                        entry = r.get("entry", {})
                        if entry.get("has_criteria"):
                            if entry.get("ready"):
                                ready.append(r)
                            else:
                                not_ready.append((r, entry.get("missing", [])))
                    except Exception:
                        pass
                if ready:
                    print(f"\nKlaar voor instap ({len(ready)}):")
                    for r in ready:
                        ec = r["entry"]
                        print(f"  {r['ticker']:<10} {r['overall_score']:>3}/100  doel: {ec.get('target_weight_pct','—')}%  max: ${ec.get('max_price','—')}")
                else:
                    print("\nGeen namen voldoen momenteel aan alle instap-criteria.")
                if not_ready:
                    print(f"\nNog niet klaar ({len(not_ready)}):")
                    for r, missing in not_ready:
                        print(f"  {r['ticker']:<10} {r['overall_score']:>3}/100  " + " | ".join(missing[:2]))

        case "note":
            # py main.py note "tekst"          → algemene notitie
            # py main.py note NVDA "tekst"     → notitie met ticker-tag
            import json as _json
            from datetime import datetime as _dt
            DATA_DIR.mkdir(exist_ok=True)
            journal_path = DATA_DIR / "journal.json"

            # Bepaal ticker en tekst
            extra_args = [a for a in sys.argv[2:] if not a.startswith("--")]
            if len(extra_args) >= 2:
                # Eerste arg is ticker als het kort en uppercase is
                if extra_args[0].upper() == extra_args[0] and len(extra_args[0]) <= 10:
                    note_ticker = extra_args[0].upper()
                    note_text   = " ".join(extra_args[1:])
                else:
                    note_ticker = ""
                    note_text   = " ".join(extra_args)
            elif len(extra_args) == 1:
                note_ticker = ""
                note_text   = extra_args[0]
            else:
                print("Gebruik: py main.py note \"tekst\"  of  py main.py note TICKER \"tekst\"")
                sys.exit(1)

            journal = {"entries": []}
            if journal_path.exists():
                try:
                    with open(journal_path, encoding="utf-8") as f:
                        journal = _json.load(f)
                except Exception:
                    pass

            entry = {
                "datetime": _dt.now().isoformat(timespec="seconds"),
                "ticker":   note_ticker,
                "text":     note_text.strip(),
            }
            journal.setdefault("entries", []).append(entry)
            with open(journal_path, "w", encoding="utf-8") as f:
                _json.dump(journal, f, indent=2, ensure_ascii=False)

            tag = f" [{note_ticker}]" if note_ticker else ""
            print(f"Notitie opgeslagen{tag}: {note_text}")

        case "journal":
            import json as _json
            journal_path = DATA_DIR / "journal.json"
            if not journal_path.exists():
                print("Geen journaal gevonden. Voeg een notitie toe: py main.py note \"tekst\"")
            else:
                with open(journal_path, encoding="utf-8") as f:
                    journal = _json.load(f)
                entries = sorted(journal.get("entries", []),
                                 key=lambda x: x.get("datetime", ""), reverse=True)
                print(f"\nPortfolio Journaal ({len(entries)} notities):")
                print("-" * 60)
                for e in entries[:20]:
                    dt     = e.get("datetime", "—")[:16].replace("T", " ")
                    ticker = f"[{e['ticker']}] " if e.get("ticker") else ""
                    print(f"  {dt}  {ticker}{e.get('text', '')}")

        case "watchlist":
            logger.info("Watchlist doorlichting — alle namen…")
            from agents.agent12_watchlist_screener import run as screen_watchlist
            results = screen_watchlist()
            overview = OUTPUT_DIR / "watchlist" / "overzicht.html"
            print(f"\n{'Ticker':<10} {'Score':>6}  Oordeel")
            print("-" * 55)
            for r in sorted(results, key=lambda x: x.get("overall_score", 0), reverse=True):
                print(f"{r['ticker']:<10} {r.get('overall_score',0):>5}/100  {r.get('oordeel','')}")
            if not args.no_browser and overview.exists():
                from agents.agent4_notifier import open_in_browser
                open_in_browser(str(overview))

        case "screen":
            ticker_arg = args.ticker
            if not ticker_arg:
                # Probeer het als derde argument (py main.py screen ZETA)
                import sys as _sys
                ticker_arg = _sys.argv[2] if len(_sys.argv) > 2 else None
            if not ticker_arg:
                print("Gebruik: py main.py screen TICKER  (bijv. py main.py screen ZETA)")
                sys.exit(1)
            ticker_arg = ticker_arg.upper()
            logger.info(f"Doorlichting {ticker_arg}…")
            from agents.agent12_watchlist_screener import run as screen_watchlist
            results = screen_watchlist([ticker_arg])
            if results:
                r = results[0]
                html = OUTPUT_DIR / "watchlist" / f"{ticker_arg}_doorlichting.html"
                print(f"\n{ticker_arg}: {r.get('overall_score',0)}/100 — {r.get('oordeel','')}")
                print(f"Rapport: {html}")
                if not args.no_browser and html.exists():
                    from agents.agent4_notifier import open_in_browser
                    open_in_browser(str(html))


if __name__ == "__main__":
    main()
