"""Dashboard Server — lokale HTTP server voor interactieve dashboard-functionaliteit.
Serveert het dashboard op http://localhost:8765 en verwerkt formulier-acties.

Ondersteunde POST-endpoints:
  /add-watch     → naam toevoegen aan data/watchlist_extra.json
  /remove-watch  → naam verwijderen uit data/watchlist_extra.json

Na elke actie: dashboard herbouwen en doorsturen naar /.

Gebruik:
  Wordt gestart door agent4_notifier.run() of py main.py serve
"""
import http.server
import json
import logging
import socket
import socketserver
import threading
import urllib.parse
from pathlib import Path

try:
    from config import DATA_DIR, OUTPUT_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import DATA_DIR, OUTPUT_DIR

logger = logging.getLogger(__name__)

DEFAULT_PORT  = 8765
_server_state = {"port": None, "server": None}   # module-level zodat andere code de poort weet


# ── Poort zoeken ──────────────────────────────────────────────────────────

def find_free_port(start: int = DEFAULT_PORT, tries: int = 10) -> int:
    for p in range(start, start + tries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("", p))
            return p
        except OSError:
            continue
    return start


def server_url() -> str:
    p = _server_state.get("port") or DEFAULT_PORT
    return f"http://localhost:{p}"


# ── HTTP Handler ──────────────────────────────────────────────────────────

class DashboardHandler(http.server.BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        pass   # stilte in terminal

    # ── Helpers ──────────────────────────────────────────────────────────

    def _html(self, content: str, status: int = 200):
        b = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _redirect(self, location: str = "/", message: str = ""):
        if message:
            # Flash message via query param
            location += f"?msg={urllib.parse.quote(message)}"
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    def _parse_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw    = self.rfile.read(length).decode("utf-8")
        parsed = urllib.parse.parse_qs(raw, keep_blank_values=False)
        return {k: v[0].strip() for k, v in parsed.items() if v}

    # ── GET ───────────────────────────────────────────────────────────────

    def do_GET(self):
        path = self.path.split("?")[0]
        query = urllib.parse.parse_qs(self.path[self.path.find("?")+1:]) if "?" in self.path else {}

        if path in ("/", "/dashboard.html"):
            html_path = OUTPUT_DIR / "dashboard.html"
            if html_path.exists():
                html = html_path.read_text(encoding="utf-8")
                # Injecteer flash message als aanwezig
                msg_list = query.get("msg", [])
                if msg_list:
                    msg = urllib.parse.unquote(msg_list[0])
                    banner = f'<div id="flash-banner" style="position:fixed;top:0;left:0;right:0;background:#0d1f35;color:#B5D4F4;text-align:center;padding:10px;font-size:0.9rem;z-index:9999;border-bottom:2px solid #378ADD">{msg} <span onclick="document.getElementById(\'flash-banner\').remove()" style="cursor:pointer;margin-left:12px;color:#888">&times;</span></div>'
                    html = html.replace("<body>", f"<body>{banner}", 1)
                self._html(html)
            else:
                self._html("<h2 style='font-family:sans-serif;color:#e0e0e0;background:#0e0f16;padding:2rem'>Dashboard nog niet gegenereerd. Voer <code>py main.py run</code> uit.</h2>", 503)

        elif path.startswith("/watchlist/") and path.endswith(".html"):
            # Serveer watchlist-rapporten uit output/watchlist/
            filename  = Path(path).name
            file_path = OUTPUT_DIR / "watchlist" / filename
            if file_path.exists():
                self._html(file_path.read_text(encoding="utf-8"))
            else:
                self._html(f"<h2 style='font-family:sans-serif;color:#e0e0e0;background:#0e0f16;padding:2rem'>Rapport niet gevonden: {filename}<br><br>Voer <code>py main.py screen {filename.replace('_doorlichting.html','').upper()}</code> uit.</h2>", 404)

        elif path.startswith("/reports/") and path.endswith(".html"):
            # Serveer kwartaalrapporten uit output/reports/
            filename  = Path(path).name
            file_path = OUTPUT_DIR / "reports" / filename
            if file_path.exists():
                self._html(file_path.read_text(encoding="utf-8"))
            else:
                self.send_error(404)

        else:
            self.send_error(404)

    # ── POST ──────────────────────────────────────────────────────────────

    def do_POST(self):
        params = self._parse_body()
        path   = self.path.split("?")[0]

        if path == "/add-watch":
            ticker    = params.get("ticker", "").upper()
            name      = params.get("name", "")
            sector    = params.get("sector", "")
            peers_raw = params.get("peers", "")
            peers     = [p.strip().upper() for p in peers_raw.split(",") if p.strip()][:2]
            max_price = params.get("max_price", "")
            min_score = params.get("min_score", "")
            target_w  = params.get("target_weight", "")

            if not ticker or not name or not sector:
                self._redirect("/", "Vul minimaal Ticker, Naam en Sector in.")
                return

            entry = {"name": name, "sector": sector, "peers": peers}

            ec = {}
            try:
                if max_price:  ec["max_price"]          = float(max_price)
                if min_score:  ec["min_score"]           = int(min_score)
                if target_w:   ec["target_weight_pct"]   = float(target_w)
            except ValueError:
                pass
            if ec:
                entry["entry"] = ec

            _update_extra(ticker, entry)
            _rebuild_dashboard()
            logger.info(f"Server: {ticker} toegevoegd aan watchlist")
            self._redirect("/", f"{ticker} ({name}) toegevoegd aan watchlist.")

        elif path == "/remove-watch":
            ticker = params.get("ticker", "").upper()
            if not ticker:
                self._redirect("/", "Geen ticker opgegeven.")
                return

            removed = _remove_extra(ticker)
            _rebuild_dashboard()
            if removed:
                logger.info(f"Server: {ticker} verwijderd uit watchlist")
                self._redirect("/", f"{ticker} verwijderd uit watchlist.")
            else:
                self._redirect("/", f"{ticker} staat in config.py WATCHLIST — verwijder die regel handmatig.")

        elif path == "/update-note":
            # Sla per-positie notitie op via formulier in Thesis-tab
            ticker    = params.get("ticker", "").upper()
            note_text = params.get("note_text", "").strip()
            if not ticker:
                self._redirect("/", "Geen ticker opgegeven.")
                return
            notes_path = DATA_DIR / "position_notes.json"
            notes = {}
            if notes_path.exists():
                try:
                    with open(notes_path, encoding="utf-8") as f:
                        notes = json.load(f)
                except Exception:
                    pass
            if note_text:
                notes[ticker] = {
                    "text":       note_text,
                    "updated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
                }
            else:
                # Lege tekst = verwijder notitie
                notes.pop(ticker, None)
            DATA_DIR.mkdir(exist_ok=True)
            with open(notes_path, "w", encoding="utf-8") as f:
                json.dump(notes, f, indent=2, ensure_ascii=False)
            _rebuild_dashboard()
            logger.info(f"Server: notitie bijgewerkt voor {ticker}")
            msg = f"Notitie opgeslagen voor {ticker}." if note_text else f"Notitie verwijderd voor {ticker}."
            self._redirect("/", msg)

        elif path == "/screen-watch":
            # Trigger directe doorlichting van een naam
            ticker = params.get("ticker", "").upper()
            if ticker:
                import threading
                def _screen():
                    try:
                        from agents.agent12_watchlist_screener import run as screen
                        screen([ticker])
                        _rebuild_dashboard()
                    except Exception as e:
                        logger.warning(f"Screen {ticker} mislukt: {e}")
                threading.Thread(target=_screen, daemon=True).start()
                self._redirect("/", f"{ticker} wordt gescreend op de achtergrond. Herlaad over ~30 seconden.")
            else:
                self._redirect("/", "Geen ticker opgegeven.")

        else:
            self.send_error(404)


# ── Hulpfuncties ──────────────────────────────────────────────────────────

def _load_extra() -> dict:
    p = DATA_DIR / "watchlist_extra.json"
    if p.exists():
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"entries": {}}


def _update_extra(ticker: str, entry: dict):
    DATA_DIR.mkdir(exist_ok=True)
    p    = DATA_DIR / "watchlist_extra.json"
    data = _load_extra()
    data.setdefault("entries", {})[ticker] = entry
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _remove_extra(ticker: str) -> bool:
    """Verwijdert ticker uit watchlist_extra.json. Retourneert True als gevonden."""
    p    = DATA_DIR / "watchlist_extra.json"
    data = _load_extra()
    removed = data.get("entries", {}).pop(ticker, None)
    if p.exists():
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    return removed is not None


def _rebuild_dashboard():
    """Herbouwt het dashboard vanuit opgeslagen JSON-bestanden."""
    try:
        from agents.agent7_dashboard import run as build_dash
        build_dash()
    except Exception as e:
        logger.warning(f"Dashboard herbouwen mislukt: {e}")


# ── Server starten ────────────────────────────────────────────────────────

def start_daemon(port: int | None = None) -> int:
    """
    Start de server als daemon-thread (sterft als Python stopt).
    Retourneert de gebruikte poort.
    """
    p = find_free_port(port or DEFAULT_PORT)
    _server_state["port"] = p

    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    srv = ReusableTCPServer(("", p), DashboardHandler)
    _server_state["server"] = srv
    t = threading.Thread(target=srv.serve_forever, daemon=True, name="dashboard-server")
    t.start()
    logger.info(f"Dashboard server (daemon) gestart op http://localhost:{p}")
    return p


def run_blocking(port: int | None = None):
    """
    Start de server blokkerend (voor 'py main.py serve').
    Ctrl+C om te stoppen.
    """
    p = find_free_port(port or DEFAULT_PORT)
    _server_state["port"] = p

    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    print(f"\n  Dashboard: http://localhost:{p}")
    print("  Ctrl+C om de server te stoppen.\n")

    with ReusableTCPServer(("", p), DashboardHandler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer gestopt.")
