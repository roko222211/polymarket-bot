#!/usr/bin/env python3
"""
Car Import Profit Finder

Finds cheap cars on mobile.de (Germany) that can be imported to Croatia
and resold at a profit after all taxes, transport, and fees.

Usage:
    python main.py              # Run a single scan
    python main.py --watch      # Run continuously (every 30 min)
    python main.py --calc       # Interactive PPMV calculator
    python main.py --dry-run    # Analyze without fetching live data (use cached)
"""

import argparse
import json
import logging
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

import config
from alerter import send_alerts, save_deals_json
from mobile_de import search_mobile_de
from models import CarListing, Deal
from njuskalo import get_croatian_market_prices
from ppmv_calculator import calculate_ppmv
from profit_analyzer import find_profitable_deals

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("car-import-finder")

# Graceful shutdown
shutdown_requested = False


def signal_handler(sig, frame):
    global shutdown_requested
    print("\n\nShutdown requested. Finishing current scan...")
    shutdown_requested = True


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


BANNER = r"""
   ___           ___                       _     _____ _           _
  / __\__ _ _ __/  _\_ __ ___  _ __   ___ | |_  / ___(_)_ __   __| | ___ _ __
 / /  / _` | '__\ \| '_ ` _ \| '_ \ / _ \| __|| |   | | '_ \ / _` |/ _ \ '__|
/ /__| (_| | |  _\ \ | | | | | |_) | (_) | |  | |___| | | | | (_| |  __/ |
\____/\__,_|_|  \__/_| |_| |_| .__/ \___/|_|   \____|_|_| |_|\__,_|\___|_|
                              |_|
  DE → HR Car Import Profit Finder
  Focus: VW Golf | VW T-Roc
"""


def run_scan(fetch_live: bool = True) -> list[Deal]:
    """Run a complete scan: search DE → analyze → find deals → alert."""

    print(f"\n{'=' * 70}")
    print(f"  SCAN STARTED: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Min profit threshold: {config.MIN_PROFIT_EUR:,.0f} EUR")
    print(f"{'=' * 70}")

    all_de_listings: list[CarListing] = []

    # Step 1: Search mobile.de for each target
    for target in config.SEARCH_TARGETS:
        display = target.get("display", f"{target['make']} {target['model']}")
        print(f"\n  Searching mobile.de for {display}...")

        if fetch_live:
            listings = search_mobile_de(target)
        else:
            listings = _load_cached_listings(target)

        if listings:
            print(f"  Found {len(listings)} listings for {display}")
            # Quick stats
            prices = [l.price_eur for l in listings]
            print(
                f"  Price range: {min(prices):,.0f} - {max(prices):,.0f} EUR "
                f"(avg: {sum(prices) / len(prices):,.0f} EUR)"
            )
        else:
            print(f"  No listings found for {display}")

        all_de_listings.extend(listings)

        if shutdown_requested:
            return []

    if not all_de_listings:
        print("\n  No listings found on mobile.de. Check your configuration.")
        return []

    print(f"\n  Total mobile.de listings: {len(all_de_listings)}")

    # Cache listings for dry-run mode
    _cache_listings(all_de_listings)

    # Step 2: Analyze deals
    print(f"\n  Analyzing deals (fetching Croatian market prices)...")
    profitable_deals = find_profitable_deals(
        all_de_listings,
        min_profit=config.MIN_PROFIT_EUR,
        fetch_comparables=fetch_live,
    )

    # Step 3: Send alerts
    send_alerts(profitable_deals)

    return profitable_deals


def run_ppmv_calculator():
    """Interactive PPMV tax calculator."""
    print("\n" + "=" * 50)
    print("  PPMV Calculator (Croatian Import Tax)")
    print("=" * 50)

    while True:
        try:
            print("\nEnter vehicle details (or 'q' to quit):")
            price_str = input("  Purchase price (EUR): ").strip()
            if price_str.lower() == "q":
                break
            price = float(price_str.replace(",", "").replace(".", ""))

            co2 = int(input("  CO2 emissions (g/km): ").strip())

            age_months_str = input("  Vehicle age (months): ").strip()
            age_months = int(age_months_str)

            year_str = input("  First registration year [2021]: ").strip()
            reg_year = int(year_str) if year_str else 2021

            ppmv = calculate_ppmv(price, co2, age_months, reg_year)

            total_import = (
                price
                + ppmv
                + config.TRANSPORT_COST_BASE
                + config.TRANSIT_PLATES_COST
                + config.TECHNICAL_INSPECTION_COST
                + config.REGISTRATION_FEES
                + config.CLEANING_PREP_COST
                + config.INSURANCE_FIRST_YEAR
            )

            print(f"\n  Results:")
            print(f"  {'─' * 40}")
            print(f"  Purchase price:       {price:>10,.2f} EUR")
            print(f"  PPMV tax:             {ppmv:>10,.2f} EUR")
            print(f"  Transport:            {config.TRANSPORT_COST_BASE:>10,.2f} EUR")
            print(f"  Transit plates:       {config.TRANSIT_PLATES_COST:>10,.2f} EUR")
            print(f"  Tech inspection:      {config.TECHNICAL_INSPECTION_COST:>10,.2f} EUR")
            print(f"  Registration:         {config.REGISTRATION_FEES:>10,.2f} EUR")
            print(f"  Cleaning/prep:        {config.CLEANING_PREP_COST:>10,.2f} EUR")
            print(f"  Insurance:            {config.INSURANCE_FIRST_YEAR:>10,.2f} EUR")
            print(f"  {'─' * 40}")
            print(f"  TOTAL LANDED COST:    {total_import:>10,.2f} EUR")
            print(f"  Overhead over price:  {total_import - price:>10,.2f} EUR")

            target = total_import + config.MIN_PROFIT_EUR
            print(f"\n  To make {config.MIN_PROFIT_EUR:,.0f} EUR profit,")
            print(f"  sell in Croatia for:  {target:>10,.2f} EUR or more")

        except ValueError as e:
            print(f"  Invalid input: {e}")
        except KeyboardInterrupt:
            break

    print("\nBye!")


def _cache_listings(listings: list[CarListing]) -> None:
    """Cache listings to JSON for dry-run mode."""
    filepath = config.DATA_DIR / "cached_listings.json"
    data = []
    for l in listings:
        data.append(
            {
                "source": l.source,
                "title": l.title,
                "make": l.make,
                "model": l.model,
                "price_eur": l.price_eur,
                "year": l.year,
                "mileage_km": l.mileage_km,
                "fuel_type": l.fuel_type,
                "power_kw": l.power_kw,
                "co2_gkm": l.co2_gkm,
                "engine_cc": l.engine_cc,
                "transmission": l.transmission,
                "first_registration": str(l.first_registration) if l.first_registration else None,
                "url": l.url,
                "listing_id": l.listing_id,
                "seller_type": l.seller_type,
                "location": l.location,
            }
        )
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _load_cached_listings(target: dict) -> list[CarListing]:
    """Load cached listings for dry-run mode."""
    filepath = config.DATA_DIR / "cached_listings.json"
    if not filepath.exists():
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    listings = []
    for item in data:
        if item["make"] == target["make"] and item["model"] == target["model"]:
            listings.append(
                CarListing(
                    source=item["source"],
                    title=item["title"],
                    make=item["make"],
                    model=item["model"],
                    price_eur=item["price_eur"],
                    year=item["year"],
                    mileage_km=item["mileage_km"],
                    fuel_type=item["fuel_type"],
                    power_kw=item["power_kw"],
                    co2_gkm=item.get("co2_gkm"),
                    engine_cc=item.get("engine_cc"),
                    transmission=item.get("transmission", "manual"),
                    url=item.get("url"),
                    listing_id=item.get("listing_id"),
                    seller_type=item.get("seller_type", "dealer"),
                    location=item.get("location"),
                )
            )
    return listings


def main():
    parser = argparse.ArgumentParser(
        description="Car Import Profit Finder - DE → HR",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                  # Run single scan
  python main.py --watch          # Run continuously every 30 min
  python main.py --calc           # Interactive PPMV calculator
  python main.py --dry-run        # Use cached data (no web requests)
  python main.py --min-profit 2000  # Set custom profit threshold
        """,
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Run continuously at the configured interval",
    )
    parser.add_argument(
        "--calc",
        action="store_true",
        help="Interactive PPMV tax calculator mode",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Use cached listings instead of fetching live data",
    )
    parser.add_argument(
        "--min-profit",
        type=float,
        help=f"Minimum profit threshold in EUR (default: {config.MIN_PROFIT_EUR})",
    )
    parser.add_argument(
        "--json-output",
        type=str,
        help="Path to save results as JSON",
    )

    args = parser.parse_args()

    print(BANNER)

    if args.min_profit:
        config.MIN_PROFIT_EUR = args.min_profit

    # PPMV calculator mode
    if args.calc:
        run_ppmv_calculator()
        return

    # Single scan or watch mode
    if args.watch:
        print(f"  Watch mode: scanning every {config.SCAN_INTERVAL_MINUTES} minutes")
        print(f"  Press Ctrl+C to stop\n")

        scan_count = 0
        while not shutdown_requested:
            scan_count += 1
            print(f"\n  --- Scan #{scan_count} ---")
            deals = run_scan(fetch_live=not args.dry_run)

            if args.json_output and deals:
                save_deals_json(deals, Path(args.json_output))

            if shutdown_requested:
                break

            next_scan = datetime.now().timestamp() + config.SCAN_INTERVAL_MINUTES * 60
            while datetime.now().timestamp() < next_scan and not shutdown_requested:
                remaining = int(next_scan - datetime.now().timestamp())
                print(
                    f"\r  Next scan in {remaining // 60}m {remaining % 60}s...  ",
                    end="",
                    flush=True,
                )
                time.sleep(5)

        print("\n  Watcher stopped.")
    else:
        deals = run_scan(fetch_live=not args.dry_run)
        if args.json_output and deals:
            save_deals_json(deals, Path(args.json_output))


if __name__ == "__main__":
    main()
