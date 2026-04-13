"""
Profit analyzer - the core algorithm for finding profitable import deals.

For each car found on mobile.de:
1. Calculate total import cost (purchase + PPMV + transport + fees)
2. Find comparable cars on njuskalo.hr to estimate Croatian selling price
3. Calculate profit = Croatian price - total import cost
4. Flag deals with profit > MIN_PROFIT_EUR
"""

import logging
import statistics
from typing import Optional

import config
from models import CarListing, Deal, ImportCostBreakdown
from njuskalo import get_croatian_market_prices
from ppmv_calculator import estimate_ppmv_for_listing

logger = logging.getLogger(__name__)


def calculate_import_costs(listing: CarListing) -> ImportCostBreakdown:
    """
    Calculate the full cost breakdown for importing a car from Germany to Croatia.

    Args:
        listing: A mobile.de car listing

    Returns:
        ImportCostBreakdown with all cost components
    """
    ppmv = estimate_ppmv_for_listing(listing)

    return ImportCostBreakdown(
        purchase_price=listing.price_eur,
        ppmv_tax=ppmv,
        transport_cost=config.TRANSPORT_COST_BASE,
        transit_plates=config.TRANSIT_PLATES_COST,
        technical_inspection=config.TECHNICAL_INSPECTION_COST,
        registration_fees=config.REGISTRATION_FEES,
        cleaning_prep=config.CLEANING_PREP_COST,
        insurance_estimate=config.INSURANCE_FIRST_YEAR,
    )


def estimate_croatian_price(
    listing: CarListing, comparables: list[CarListing]
) -> tuple[float, str]:
    """
    Estimate the selling price in Croatia based on Njuskalo comparables.

    Uses a weighted approach:
    - Exact matches (same year, similar km) get highest weight
    - Close matches get medium weight
    - Distant matches get low weight

    Returns:
        Tuple of (estimated_price, confidence)
        confidence is "high" (5+ exact matches), "medium" (3+ close), "low" (fewer)
    """
    if not comparables:
        # No comparables found - use a rough estimate
        # Croatian prices are typically 10-20% higher than German prices
        # for the same car (due to smaller market, import hassle)
        estimated = listing.price_eur * 1.15
        return estimated, "low"

    # Score and weight each comparable
    scored = []
    for comp in comparables:
        year_diff = abs(comp.year - listing.year)
        km_diff = abs(comp.mileage_km - listing.mileage_km)

        # Classification
        if year_diff == 0 and km_diff <= 20000:
            weight = 3.0  # Exact match
            category = "exact"
        elif year_diff <= 1 and km_diff <= 40000:
            weight = 2.0  # Close match
            category = "close"
        else:
            weight = 1.0  # Distant match
            category = "distant"

        # Adjust price for mileage difference
        # Rule of thumb: ~0.5 EUR per 100 km difference for this price range
        km_adjustment = (listing.mileage_km - comp.mileage_km) * 0.005
        adjusted_price = comp.price_eur + km_adjustment

        scored.append(
            {
                "price": comp.price_eur,
                "adjusted_price": adjusted_price,
                "weight": weight,
                "category": category,
                "year": comp.year,
                "km": comp.mileage_km,
            }
        )

    # Calculate weighted average price
    total_weight = sum(s["weight"] for s in scored)
    weighted_price = sum(s["adjusted_price"] * s["weight"] for s in scored) / total_weight

    # Determine confidence
    exact_count = sum(1 for s in scored if s["category"] == "exact")
    close_count = sum(1 for s in scored if s["category"] in ("exact", "close"))

    if exact_count >= 5:
        confidence = "high"
    elif close_count >= 3:
        confidence = "medium"
    else:
        confidence = "low"

    # Use median of adjusted prices as a sanity check
    adjusted_prices = [s["adjusted_price"] for s in scored]
    median_price = statistics.median(adjusted_prices)

    # If weighted average is far from median, prefer median (more robust to outliers)
    if abs(weighted_price - median_price) > median_price * 0.15:
        estimated = median_price
    else:
        estimated = weighted_price

    logger.debug(
        f"Price estimation: weighted_avg={weighted_price:.0f}, "
        f"median={median_price:.0f}, final={estimated:.0f}, "
        f"confidence={confidence} ({len(scored)} comparables, {exact_count} exact)"
    )

    return round(estimated, 2), confidence


def analyze_deal(
    listing: CarListing, comparables: list[CarListing]
) -> Optional[Deal]:
    """
    Analyze a single mobile.de listing to determine if it's a profitable import deal.

    Args:
        listing: mobile.de car listing
        comparables: Comparable listings from njuskalo.hr

    Returns:
        Deal object if analysis was possible, None otherwise
    """
    # Calculate import costs
    import_costs = calculate_import_costs(listing)

    # Estimate Croatian selling price
    estimated_hr_price, confidence = estimate_croatian_price(listing, comparables)

    # Calculate profit
    profit = estimated_hr_price - import_costs.total_cost
    margin_pct = (profit / import_costs.total_cost * 100) if import_costs.total_cost > 0 else 0

    # Find the best comparable for reference
    best_comparable = None
    if comparables:
        # Sort by similarity (same year, closest mileage)
        best_comparable = min(
            comparables,
            key=lambda c: (abs(c.year - listing.year), abs(c.mileage_km - listing.mileage_km)),
        )

    return Deal(
        source_listing=listing,
        target_listing=best_comparable,
        estimated_hr_price=round(estimated_hr_price, 2),
        import_costs=import_costs,
        profit=round(profit, 2),
        profit_margin_pct=round(margin_pct, 1),
        confidence=confidence,
    )


def find_profitable_deals(
    de_listings: list[CarListing],
    min_profit: float = 0,
    fetch_comparables: bool = True,
) -> list[Deal]:
    """
    Analyze a batch of mobile.de listings and find profitable import deals.

    Args:
        de_listings: List of mobile.de car listings
        min_profit: Minimum profit threshold in EUR
        fetch_comparables: If True, fetch comparables from njuskalo

    Returns:
        List of profitable Deal objects, sorted by profit descending
    """
    if min_profit <= 0:
        min_profit = config.MIN_PROFIT_EUR

    deals = []
    comparables_cache: dict[str, list[CarListing]] = {}

    for i, listing in enumerate(de_listings):
        logger.info(
            f"  Analyzing {i + 1}/{len(de_listings)}: "
            f"{listing.title} - {listing.price_eur:,.0f} EUR"
        )

        # Get comparables (with caching by model+year+fuel)
        comparables = []
        if fetch_comparables:
            cache_key = f"{listing.make}_{listing.model}_{listing.year}_{listing.fuel_type}"
            if cache_key not in comparables_cache:
                comparables_cache[cache_key] = get_croatian_market_prices(
                    make=listing.make,
                    model=listing.model,
                    year=listing.year,
                    mileage_km=listing.mileage_km,
                    fuel_type=listing.fuel_type,
                )
            comparables = comparables_cache[cache_key]

        deal = analyze_deal(listing, comparables)
        if deal:
            deals.append(deal)
            if deal.profit >= min_profit:
                logger.info(
                    f"    >>> PROFITABLE DEAL: {deal.profit:+,.0f} EUR "
                    f"(margin: {deal.profit_margin_pct:.1f}%)"
                )
            else:
                logger.debug(f"    Profit too low: {deal.profit:+,.0f} EUR")

    # Sort by profit, descending
    profitable = [d for d in deals if d.profit >= min_profit]
    profitable.sort(key=lambda d: d.profit, reverse=True)

    logger.info(
        f"Found {len(profitable)} profitable deals out of {len(deals)} analyzed "
        f"(min profit: {min_profit:,.0f} EUR)"
    )

    return profitable
