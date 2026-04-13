"""
Alert system for profitable car import deals.

Supports:
- Console output (always on)
- Email alerts (optional, configure via .env)
- JSON export for further processing
"""

import json
import logging
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

import config
from models import Deal

logger = logging.getLogger(__name__)


def alert_console(deals: list[Deal]) -> None:
    """Print profitable deals to the console."""
    if not deals:
        print("\n  No profitable deals found in this scan.")
        return

    print(f"\n{'#' * 70}")
    print(f"  PROFITABLE DEALS FOUND: {len(deals)}")
    print(f"  Scan time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Min profit threshold: {config.MIN_PROFIT_EUR:,.0f} EUR")
    print(f"{'#' * 70}")

    for i, deal in enumerate(deals, 1):
        print(f"\n  Deal #{i}")
        print(deal.summary())

    # Summary table
    print(f"\n{'─' * 70}")
    print(f"  {'#':<4} {'Car':<30} {'Buy':>10} {'Sell':>10} {'Profit':>10} {'Conf':<8}")
    print(f"  {'─' * 4} {'─' * 30} {'─' * 10} {'─' * 10} {'─' * 10} {'─' * 8}")
    for i, deal in enumerate(deals, 1):
        car_desc = (
            f"{deal.source_listing.year} {deal.source_listing.make} "
            f"{deal.source_listing.model}"
        )
        if len(car_desc) > 30:
            car_desc = car_desc[:27] + "..."
        print(
            f"  {i:<4} {car_desc:<30} "
            f"{deal.import_costs.total_cost:>10,.0f} "
            f"{deal.estimated_hr_price:>10,.0f} "
            f"{deal.profit:>10,.0f} "
            f"{deal.confidence:<8}"
        )
    print(f"{'─' * 70}\n")


def alert_email(deals: list[Deal]) -> bool:
    """Send email alert for profitable deals."""
    if not config.ALERT_EMAIL_ENABLED:
        return False

    if not all([config.ALERT_EMAIL_USER, config.ALERT_EMAIL_PASSWORD, config.ALERT_EMAIL_TO]):
        logger.warning("Email alert enabled but credentials not configured")
        return False

    if not deals:
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = (
            f"[Car Import Alert] {len(deals)} profitable deal(s) found - "
            f"Best: {deals[0].profit:+,.0f} EUR"
        )
        msg["From"] = config.ALERT_EMAIL_USER
        msg["To"] = config.ALERT_EMAIL_TO

        # Plain text version
        text_body = _build_text_email(deals)
        msg.attach(MIMEText(text_body, "plain"))

        # HTML version
        html_body = _build_html_email(deals)
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP(config.ALERT_EMAIL_SMTP_HOST, config.ALERT_EMAIL_SMTP_PORT) as server:
            server.starttls()
            server.login(config.ALERT_EMAIL_USER, config.ALERT_EMAIL_PASSWORD)
            server.sendmail(config.ALERT_EMAIL_USER, config.ALERT_EMAIL_TO, msg.as_string())

        logger.info(f"Email alert sent to {config.ALERT_EMAIL_TO}")
        return True

    except Exception as e:
        logger.error(f"Failed to send email alert: {e}")
        return False


def save_deals_json(deals: list[Deal], filepath: Optional[Path] = None) -> Path:
    """Save deals to a JSON file for later analysis."""
    if filepath is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = config.DATA_DIR / f"deals_{timestamp}.json"

    data = {
        "scan_time": datetime.now().isoformat(),
        "min_profit_threshold": config.MIN_PROFIT_EUR,
        "deals_count": len(deals),
        "deals": [_deal_to_dict(d) for d in deals],
    }

    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)

    logger.info(f"Deals saved to {filepath}")
    return filepath


def send_alerts(deals: list[Deal]) -> None:
    """Send all configured alerts for profitable deals."""
    # Always output to console
    alert_console(deals)

    # Email if configured
    if config.ALERT_EMAIL_ENABLED:
        alert_email(deals)

    # Always save to JSON
    if deals:
        save_deals_json(deals)


def _build_text_email(deals: list[Deal]) -> str:
    """Build plain text email body."""
    lines = [
        f"Car Import Profit Alert - {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"Found {len(deals)} profitable deal(s)",
        "",
    ]
    for i, deal in enumerate(deals, 1):
        lines.append(deal.summary())
        lines.append("")
    return "\n".join(lines)


def _build_html_email(deals: list[Deal]) -> str:
    """Build HTML email body."""
    rows = ""
    for deal in deals:
        src = deal.source_listing
        link = f'<a href="{src.url}">{src.title}</a>' if src.url else src.title
        color = "#2ecc71" if deal.profit >= 2000 else "#f39c12"
        rows += f"""
        <tr>
            <td>{link}</td>
            <td>{src.year}</td>
            <td>{src.mileage_km:,} km</td>
            <td>{deal.import_costs.purchase_price:,.0f} &euro;</td>
            <td>{deal.import_costs.total_cost:,.0f} &euro;</td>
            <td>{deal.estimated_hr_price:,.0f} &euro;</td>
            <td style="color:{color};font-weight:bold">{deal.profit:+,.0f} &euro;</td>
            <td>{deal.confidence}</td>
        </tr>"""

    return f"""
    <html>
    <body style="font-family: Arial, sans-serif;">
        <h2>Car Import Profit Alert</h2>
        <p>Found <strong>{len(deals)}</strong> profitable deal(s) at
        {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
        <table border="1" cellpadding="8" cellspacing="0"
               style="border-collapse:collapse;">
            <tr style="background:#2c3e50;color:white;">
                <th>Car</th><th>Year</th><th>Mileage</th>
                <th>Buy</th><th>Total Cost</th><th>Sell HR</th>
                <th>Profit</th><th>Confidence</th>
            </tr>
            {rows}
        </table>
        <p style="color:#888;font-size:12px;">
            Prices are estimates. Always verify before purchasing.
        </p>
    </body>
    </html>
    """


def _deal_to_dict(deal: Deal) -> dict:
    """Convert a Deal to a JSON-serializable dict."""
    src = deal.source_listing
    tgt = deal.target_listing
    return {
        "source": {
            "title": src.title,
            "make": src.make,
            "model": src.model,
            "price_eur": src.price_eur,
            "year": src.year,
            "mileage_km": src.mileage_km,
            "fuel_type": src.fuel_type,
            "power_kw": src.power_kw,
            "co2_gkm": src.co2_gkm,
            "url": src.url,
            "seller_type": src.seller_type,
        },
        "target": {
            "title": tgt.title,
            "price_eur": tgt.price_eur,
            "year": tgt.year,
            "mileage_km": tgt.mileage_km,
            "url": tgt.url,
        }
        if tgt
        else None,
        "costs": {
            "purchase_price": deal.import_costs.purchase_price,
            "ppmv_tax": deal.import_costs.ppmv_tax,
            "transport": deal.import_costs.transport_cost,
            "transit_plates": deal.import_costs.transit_plates,
            "technical_inspection": deal.import_costs.technical_inspection,
            "registration": deal.import_costs.registration_fees,
            "cleaning_prep": deal.import_costs.cleaning_prep,
            "insurance": deal.import_costs.insurance_estimate,
            "total": deal.import_costs.total_cost,
        },
        "estimated_hr_price": deal.estimated_hr_price,
        "profit": deal.profit,
        "profit_margin_pct": deal.profit_margin_pct,
        "confidence": deal.confidence,
    }
