"""
Croatian PPMV (Posebni Porez na Motorna Vozila) Calculator.

Based on: Uredba o načinu izračuna i visinama sastavnica za izračun
posebnog poreza na motorna vozila (NN 156/2022)

Formula: PP = (VN + PC) + (ON + EN)
  VN = Value surcharge (fixed per bracket)
  PC = Price surcharge (marginal % on amount above bracket threshold)
  ON = Base CO2 surcharge (fixed per bracket)
  EN = CO2 emission surcharge (EUR per g/km above bracket threshold)

The total PP is then reduced by an age depreciation factor.
"""

from datetime import date
from typing import Optional

from models import CarListing


# ──────────────────────────────────────────────────────────────────────
# Table 1: VALUE COMPONENT for vehicles registered from 2021+ (WLTP)
# (price_threshold, VN_fixed, PC_marginal_rate)
# VN is the cumulative fixed amount for the bracket.
# PC = (price - threshold) * marginal_rate
# ──────────────────────────────────────────────────────────────────────
VALUE_BRACKETS = [
    # (up_to_eur, vn_fixed_eur, marginal_pct)
    (6_636.14, 0.00, 0.0),        # No value component below this
    (13_272.28, 0.00, 1.0),       # 1% on 6636-13272
    (19_908.42, 66.36, 2.0),      # 2% on 13272-19908
    (26_544.56, 199.08, 3.0),     # 3% on 19908-26544
    (33_180.70, 398.17, 4.0),     # 4% on 26544-33180
    (39_816.84, 663.62, 5.0),     # 5% on 33180-39816
    (46_452.98, 995.43, 6.0),     # 6% on 39816-46452
    (53_089.12, 1_393.60, 7.0),   # 7% on 46452-53089
    (66_361.40, 1_858.13, 8.0),   # 8% on 53089-66361
    (79_633.68, 2_919.91, 9.0),   # 9% on 66361-79633
    (99_542.10, 4_114.41, 10.0),  # 10% on 79633-99542
    (132_722.81, 6_105.25, 12.0), # 12% on 99542-132722
    (199_084.21, 10_086.86, 14.0),# 14% on 132722-199084
    (float("inf"), 19_377.45, 15.0),  # 15% on everything above 199084
]

# ──────────────────────────────────────────────────────────────────────
# Table 2: CO2 COMPONENT for vehicles registered from 2021+ (WLTP)
# (co2_threshold_gkm, ON_fixed_eur, EN_eur_per_gram)
# ──────────────────────────────────────────────────────────────────────
CO2_BRACKETS_WLTP = [
    # (up_to_gkm, on_fixed_eur, en_eur_per_gram)
    (85, 0.00, 0.00),            # No CO2 tax below 85 g/km
    (110, 0.00, 0.66),           # 0.66 EUR/g for 86-110
    (120, 16.56, 1.33),          # 1.33 EUR/g for 111-120
    (130, 29.86, 2.00),          # 2.00 EUR/g for 121-130
    (140, 49.86, 3.32),          # 3.32 EUR/g for 131-140
    (150, 83.06, 4.65),          # 4.65 EUR/g for 141-150
    (160, 129.56, 6.64),         # 6.64 EUR/g for 151-160
    (170, 195.96, 9.30),         # 9.30 EUR/g for 161-170
    (180, 288.96, 13.28),        # 13.28 EUR/g for 171-180
    (200, 421.76, 16.60),        # 16.60 EUR/g for 181-200
    (250, 753.76, 23.24),        # 23.24 EUR/g for 201-250
    (float("inf"), 1_915.76, 33.18),  # 33.18 EUR/g for 250+
]

# ──────────────────────────────────────────────────────────────────────
# Table 3: CO2 COMPONENT for vehicles registered before 2021 (NEDC)
# ──────────────────────────────────────────────────────────────────────
CO2_BRACKETS_NEDC = [
    (75, 0.00, 0.00),
    (90, 0.00, 0.50),
    (100, 7.50, 1.00),
    (110, 17.50, 1.50),
    (120, 32.50, 2.50),
    (130, 57.50, 3.50),
    (140, 92.50, 5.00),
    (150, 142.50, 7.00),
    (160, 212.50, 10.00),
    (170, 312.50, 14.00),
    (180, 452.50, 19.00),
    (200, 642.50, 25.00),
    (225, 1_142.50, 35.00),
    (250, 2_017.50, 50.00),
    (float("inf"), 3_267.50, 66.00),
]

# ──────────────────────────────────────────────────────────────────────
# Table 4: AGE DEPRECIATION (reduction of total PPMV)
# Based on vehicle age in months from first registration.
# ──────────────────────────────────────────────────────────────────────
AGE_DEPRECIATION = [
    # (max_months, reduction_pct)
    (1, 0.0),       # Under 1 month: no reduction
    (6, 7.0),       # 1-6 months: 7%
    (12, 14.0),     # 6-12 months: 14%
    (18, 21.0),     # 12-18 months: 21%
    (24, 27.0),     # 18-24 months: 27%
    (30, 33.0),     # 24-30 months: 33%
    (36, 38.0),     # 30-36 months: 38%
    (42, 42.0),     # 36-42 months: 42%
    (48, 46.0),     # 42-48 months: 46%
    (54, 50.0),     # 48-54 months: 50%
    (60, 53.0),     # 54-60 months: 53%
    (72, 57.0),     # 60-72 months: 57%
    (84, 62.0),     # 72-84 months: 62%
    (96, 67.0),     # 84-96 months: 67%
    (108, 71.0),    # 96-108 months: 71%
    (120, 75.0),    # 108-120 months: 75%
    (float("inf"), 80.0),  # 120+ months: 80% (maximum)
]


def _calc_value_component(price_eur: float) -> float:
    """Calculate VN + PC (value component) of PPMV."""
    if price_eur <= VALUE_BRACKETS[0][0]:
        return 0.0

    prev_threshold = VALUE_BRACKETS[0][0]
    for up_to, vn_fixed, marginal_pct in VALUE_BRACKETS[1:]:
        if price_eur <= up_to:
            pc = (price_eur - prev_threshold) * (marginal_pct / 100.0)
            return vn_fixed + pc
        prev_threshold = up_to

    # Should not reach here due to inf in last bracket
    return 0.0


def _calc_co2_component(co2_gkm: int, use_wltp: bool = True) -> float:
    """Calculate ON + EN (CO2 component) of PPMV."""
    brackets = CO2_BRACKETS_WLTP if use_wltp else CO2_BRACKETS_NEDC
    first_threshold = brackets[0][0]

    if co2_gkm <= first_threshold:
        return 0.0

    prev_threshold = first_threshold
    for up_to, on_fixed, en_per_gram in brackets[1:]:
        if co2_gkm <= up_to:
            en = (co2_gkm - prev_threshold) * en_per_gram
            return on_fixed + en
        prev_threshold = up_to

    return 0.0


def _get_age_reduction_pct(age_months: int) -> float:
    """Get the age depreciation reduction percentage."""
    for max_months, reduction in AGE_DEPRECIATION:
        if age_months <= max_months:
            return reduction
    return 80.0  # Maximum reduction


def calculate_ppmv(
    price_eur: float,
    co2_gkm: int,
    age_months: int,
    first_registration_year: Optional[int] = None,
) -> float:
    """
    Calculate the Croatian PPMV (special tax on motor vehicles).

    Args:
        price_eur: Purchase price of the vehicle in EUR
        co2_gkm: CO2 emissions in g/km
        age_months: Age of vehicle in months
        first_registration_year: Year of first registration (determines WLTP vs NEDC)

    Returns:
        PPMV tax amount in EUR
    """
    # Determine whether to use WLTP or NEDC tables
    use_wltp = True
    if first_registration_year and first_registration_year < 2021:
        use_wltp = False

    # Electric vehicles and 0 CO2 are exempt
    if co2_gkm == 0:
        return 0.0

    # Calculate components
    value_component = _calc_value_component(price_eur)
    co2_component = _calc_co2_component(co2_gkm, use_wltp)

    # Total before age reduction
    total_before_reduction = value_component + co2_component

    # Apply age depreciation
    reduction_pct = _get_age_reduction_pct(age_months)
    ppmv = total_before_reduction * (1 - reduction_pct / 100.0)

    # PPMV cannot be negative
    return max(0.0, round(ppmv, 2))


def estimate_ppmv_for_listing(listing: CarListing) -> float:
    """Estimate PPMV for a car listing, using defaults where data is missing."""
    from config import DEFAULT_CO2_EMISSIONS

    co2 = listing.co2_gkm
    if co2 is None:
        key = (listing.make.upper(), listing.model.upper(), listing.fuel_type.lower())
        co2 = DEFAULT_CO2_EMISSIONS.get(key, 135)  # Conservative default

    first_reg_year = listing.year
    if listing.first_registration:
        first_reg_year = listing.first_registration.year

    return calculate_ppmv(
        price_eur=listing.price_eur,
        co2_gkm=co2,
        age_months=listing.age_months,
        first_registration_year=first_reg_year,
    )
