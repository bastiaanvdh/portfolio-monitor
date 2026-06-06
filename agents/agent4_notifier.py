"""Agent 4 — Notifier
Stuurt de briefing via email of slaat op als lokaal HTML-bestand.
Bij actieve alerts: directe notificatie ongeacht tijdstip.
"""
import logging
import smtplib
import subprocess
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from datetime import datetime

try:
    from config import (
        EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_RECIPIENT,
        SMTP_HOST, SMTP_PORT
    )
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import (
        EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_RECIPIENT,
        SMTP_HOST, SMTP_PORT
    )

logger = logging.getLogger(__name__)


# ── Email ─────────────────────────────────────────────────────────────────

def send_email(subject: str, html_path: str, alerts: list[dict] | None = None) -> bool:
    """Stuurt HTML-briefing als email. Geeft True terug bij succes."""
    if not all([EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_RECIPIENT]):
        logger.warning("Email niet geconfigureerd (EMAIL_SENDER/PASSWORD/RECIPIENT ontbreken).")
        return False

    html_content = Path(html_path).read_text(encoding="utf-8")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = EMAIL_SENDER
    msg["To"]      = EMAIL_RECIPIENT

    # Plain text fallback
    plain = f"Dagbriefing gegenereerd. Open het HTML-bestand: {html_path}"
    if alerts:
        active = [a for a in alerts if "IN ZONE" in a.get("urgency", "")]
        if active:
            plain += f"\n\n⚠️ ACTIEVE ALERTS: {', '.join(a['ticker'] for a in active)}"

    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html_content, "html"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENT, msg.as_string())
        logger.info(f"Email verstuurd naar {EMAIL_RECIPIENT}")
        return True
    except Exception as e:
        logger.error(f"Email mislukt: {e}")
        return False


# ── Browser opener (lokaal) ───────────────────────────────────────────────

def open_in_browser(html_path: str, use_server: bool = False) -> bool:
    """
    Opent het dashboard in de browser.
    use_server=True  → start lokale server op localhost:8765, open die URL
    use_server=False → open statisch bestand direct (snel, geen server)
    """
    try:
        if use_server and "dashboard" in str(html_path).lower():
            from agents.dashboard_server import start_daemon, server_url
            start_daemon()
            import time; time.sleep(0.3)   # even wachten tot server klaar is
            url = server_url()
            subprocess.Popen(["start", url], shell=True)
            logger.info(f"Dashboard geopend via server: {url}")
        else:
            subprocess.Popen(["start", html_path], shell=True)
            logger.info(f"Geopend in browser: {html_path}")
        return True
    except Exception as e:
        logger.warning(f"Browser openen mislukt: {e}")
        return False


# ── Alert notificatie ─────────────────────────────────────────────────────

def notify_alerts(alerts: list[dict]) -> None:
    """Windows toast notification bij actieve alerts."""
    active = [a for a in alerts if a.get("urgency", "") in ("🔴 IN ZONE", "🟠 BIJNA IN ZONE")]
    if not active:
        return

    tickers = ", ".join(a["ticker"] for a in active)
    message = f"Portfolio alert: {tickers}"
    logger.info(f"Alert notificatie: {message}")

    # Windows toast via PowerShell
    ps_cmd = (
        f'[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null;'
        f'$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);'
        f'$template.GetElementsByTagName("text")[0].AppendChild($template.CreateTextNode("Portfolio Alert")) | Out-Null;'
        f'$template.GetElementsByTagName("text")[1].AppendChild($template.CreateTextNode("{tickers}")) | Out-Null;'
        f'$toast = [Windows.UI.Notifications.ToastNotification]::new($template);'
        f'[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("Portfolio Monitor").Show($toast);'
    )
    try:
        subprocess.run(["powershell", "-Command", ps_cmd],
                       capture_output=True, timeout=10)
    except Exception as e:
        logger.warning(f"Toast notificatie mislukt: {e}")


# ── Main entry point ──────────────────────────────────────────────────────

def run(html_path: str, alerts: list[dict] | None = None,
        open_browser: bool = True, send_mail: bool = True) -> dict:
    logger.info("=== Agent 4: Notifier ===")

    alerts = alerts or []
    active_alerts = [a for a in alerts if a.get("urgency", "") in ("🔴 IN ZONE", "🟠 BIJNA IN ZONE")]

    date_str = datetime.now().strftime("%d-%m-%Y")
    subject  = f"📊 Dagbriefing {date_str}"
    if active_alerts:
        tickers = ", ".join(a["ticker"] for a in active_alerts)
        subject = f"⚠️ ALERT: {tickers} | Dagbriefing {date_str}"

    results = {
        "html_path":    html_path,
        "email_sent":   False,
        "browser_opened": False,
        "alerts_notified": len(active_alerts),
    }

    # Directe notificatie bij alerts
    if active_alerts:
        notify_alerts(active_alerts)

    # Email
    if send_mail:
        results["email_sent"] = send_email(subject, html_path, alerts)

    # Lokaal openen
    if open_browser:
        results["browser_opened"] = open_in_browser(html_path)

    if not results["email_sent"] and not results["browser_opened"]:
        logger.info(f"Briefing beschikbaar op: {html_path}")

    return results


if __name__ == "__main__":
    import sys
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    # Gebruik: python agent4_notifier.py <pad_naar_html>
    if len(sys.argv) < 2:
        # Zoek meest recente briefing
        output_dir = Path(__file__).parent.parent / "output"
        briefings  = sorted(output_dir.glob("briefing_*.html"))
        if not briefings:
            print("Geen briefing gevonden. Voer eerst de volledige pipeline uit.")
            sys.exit(1)
        html_path = str(briefings[-1])
    else:
        html_path = sys.argv[1]

    result = run(html_path, open_browser=True, send_mail=False)
    print(f"\nNotificatie resultaat: {result}")
