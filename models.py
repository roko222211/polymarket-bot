"""Data models for the car import profit finder."""

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass
class CarListing:
    """A car listing from any source (mobile.de or njuskalo)."""

    source: str  # "mobile_de" or "njuskalo"
    title: str
    make: str
    model: str
    price_eur: float
    year: int
    mileage_km: int
    fuel_type: str  # "petrol", "diesel", "hybrid", "electric"
    power_kw: int
    co2_gkm: Optional[int] = None  # CO2 emissions in g/km (WLTP)
    engine_cc: Optional[int] = None  # Engine displacement in cc
    transmission: str = "manual"  # "manual" or "automatic"
    first_registration: Optional[date] = None
    exterior_color: Optional[str] = None
    url: Optional[str] = None
    listing_id: Optional[str] = None
    seller_type: str = "private"  # "private" or "dealer"
    location: Optional[str] = None
    damage_free: bool = True
    features: list[str] = field(default_factory=list)

    @property
    def age_years(self) -> float:
        """Calculate vehicle age in years from first registration or model year."""
        ref_date = self.first_registration or date(self.year, 6, 1)
        delta = date.today() - ref_date
        return delta.days / 365.25

    @property
    def age_months(self) -> int:
        """Calculate vehicle age in full months."""
        ref_date = self.first_registration or date(self.year, 6, 1)
        today = date.today()
        return (today.year - ref_date.year) * 12 + (today.month - ref_date.month)


@dataclass
class ImportCostBreakdown:
    """Detailed breakdown of all costs to import a car to Croatia."""

    purchase_price: float
    ppmv_tax: float  # Croatian special tax on motor vehicles
    transport_cost: float  # Germany → Croatia transport
    transit_plates: float  # German Kurzzeitkennzeichen + insurance
    technical_inspection: float  # Croatian tehnicki pregled
    registration_fees: float  # Croatian registration
    cleaning_prep: float  # Cleaning and preparation for resale
    insurance_estimate: float  # First year liability insurance

    @property
    def total_cost(self) -> float:
        return (
            self.purchase_price
            + self.ppmv_tax
            + self.transport_cost
            + self.transit_plates
            + self.technical_inspection
            + self.registration_fees
            + self.cleaning_prep
            + self.insurance_estimate
        )

    @property
    def overhead(self) -> float:
        """Total costs above the purchase price."""
        return self.total_cost - self.purchase_price


@dataclass
class Deal:
    """A potential profitable deal: buy in DE, sell in HR."""

    source_listing: CarListing  # The mobile.de listing (buy)
    target_listing: Optional[CarListing]  # The njuskalo comparable (sell reference)
    estimated_hr_price: float  # Estimated selling price in Croatia
    import_costs: ImportCostBreakdown
    profit: float  # estimated_hr_price - import_costs.total_cost
    profit_margin_pct: float  # profit / import_costs.total_cost * 100
    confidence: str  # "high", "medium", "low" - based on price data quality

    @property
    def is_profitable(self) -> bool:
        return self.profit > 0

    def summary(self) -> str:
        lines = [
            f"{'=' * 70}",
            f"DEAL: {self.source_listing.title}",
            f"{'=' * 70}",
            f"  Source:        mobile.de - {self.source_listing.url or 'N/A'}",
            f"  Year:          {self.source_listing.year}",
            f"  Mileage:       {self.source_listing.mileage_km:,} km",
            f"  Fuel:          {self.source_listing.fuel_type}",
            f"  Power:         {self.source_listing.power_kw} kW ({int(self.source_listing.power_kw * 1.36)} HP)",
            f"  CO2:           {self.source_listing.co2_gkm or 'N/A'} g/km",
            f"  Seller:        {self.source_listing.seller_type}",
            f"",
            f"  COST BREAKDOWN:",
            f"    Purchase price:       {self.import_costs.purchase_price:>10,.2f} EUR",
            f"    PPMV tax:             {self.import_costs.ppmv_tax:>10,.2f} EUR",
            f"    Transport DE→HR:      {self.import_costs.transport_cost:>10,.2f} EUR",
            f"    Transit plates:       {self.import_costs.transit_plates:>10,.2f} EUR",
            f"    Technical inspection: {self.import_costs.technical_inspection:>10,.2f} EUR",
            f"    Registration:         {self.import_costs.registration_fees:>10,.2f} EUR",
            f"    Cleaning/prep:        {self.import_costs.cleaning_prep:>10,.2f} EUR",
            f"    Insurance:            {self.import_costs.insurance_estimate:>10,.2f} EUR",
            f"    {'─' * 42}",
            f"    TOTAL LANDED COST:    {self.import_costs.total_cost:>10,.2f} EUR",
            f"",
            f"  ESTIMATED HR PRICE:     {self.estimated_hr_price:>10,.2f} EUR",
            f"  PROFIT:                 {self.profit:>10,.2f} EUR",
            f"  MARGIN:                 {self.profit_margin_pct:>9.1f}%",
            f"  CONFIDENCE:             {self.confidence}",
        ]
        if self.target_listing:
            lines.append(f"  HR Reference:           {self.target_listing.url or 'N/A'}")
        lines.append(f"{'=' * 70}")
        return "\n".join(lines)
