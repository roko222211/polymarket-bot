"""
Njuskalo.hr scraper for Croatian car market prices.

Njuskalo has no public API, so we scrape search results to get
comparable prices for cars sold in Croatia.
"""

import json
import logging
import re
import time
from typing import Optional
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

import config
from models import CarListing

logger = logging.getLogger(__name__)


# Njuskalo URL patterns for specific car models
NJUSKALO_SEARCH_PATHS = {
    ("VOLKSWAGEN", "GOLF"): "/auti/volkswagen-golf",
    ("VOLKSWAGEN", "T-ROC"): "/auti/volkswagen-t-roc",
}


class NjuskaloScraper:
    """Scraper for njuskalo.hr car listings."""

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "hr,en-US;q=0.7,en;q=0.3",
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    def search(
        self,
        make: str,
        model: str,
        min_year: Optional[int] = None,
        max_year: Optional[int] = None,
        max_mileage: Optional[int] = None,
        max_price: Optional[int] = None,
        fuel_type: Optional[str] = None,
        page: int = 1,
    ) -> list[CarListing]:
        """
        Search njuskalo.hr for car listings.

        Args:
            make: Car make (e.g. "VOLKSWAGEN")
            model: Car model (e.g. "GOLF")
            min_year: Minimum year filter
            max_year: Maximum year filter
            max_mileage: Maximum mileage filter
            max_price: Maximum price filter
            fuel_type: Fuel type filter
            page: Page number

        Returns:
            List of CarListing objects
        """
        search_path = NJUSKALO_SEARCH_PATHS.get((make.upper(), model.upper()))
        if not search_path:
            logger.warning(f"No Njuskalo search path for {make} {model}")
            return []

        params = {}
        if min_year:
            params["yearFrom"] = min_year
        if max_year:
            params["yearTo"] = max_year
        if max_mileage:
            params["mileageFrom"] = 0
            params["mileageTo"] = max_mileage
        if max_price:
            params["priceTo"] = max_price
        if fuel_type:
            fuel_map = {
                "petrol": "benzin",
                "diesel": "dizel",
                "hybrid": "hibrid",
                "electric": "elektricni-pogon",
            }
            nj_fuel = fuel_map.get(fuel_type.lower())
            if nj_fuel:
                params["fuel"] = nj_fuel
        if page > 1:
            params["page"] = page

        url = f"{config.NJUSKALO_BASE_URL}{search_path}"
        if params:
            url += f"?{urlencode(params)}"

        try:
            resp = self.session.get(url, timeout=30)
            resp.raise_for_status()
            return self._parse_search_page(resp.text, make, model)
        except Exception as e:
            logger.error(f"Njuskalo scraper error: {e}")
            return []

    def search_comparable(
        self,
        make: str,
        model: str,
        year: int,
        mileage_km: int,
        fuel_type: str = "petrol",
    ) -> list[CarListing]:
        """
        Search for comparable cars on njuskalo to estimate Croatian market price.

        Searches with a range around the target year and mileage.
        """
        all_listings = []

        # Search with year range ±1 year
        for page in range(1, 4):  # Up to 3 pages
            listings = self.search(
                make=make,
                model=model,
                min_year=year - 1,
                max_year=year + 1,
                max_mileage=mileage_km + 30000,
                fuel_type=fuel_type,
                page=page,
            )
            if not listings:
                break
            all_listings.extend(listings)
            time.sleep(config.NJUSKALO_SCRAPE_DELAY)

        return all_listings

    def _parse_search_page(self, html: str, make: str, model: str) -> list[CarListing]:
        """Parse Njuskalo search results page."""
        soup = BeautifulSoup(html, "html.parser")
        listings = []

        # Njuskalo uses EntityList items
        result_items = soup.select(
            ".EntityList-item--Regular, "
            ".EntityList-item--VauVau, "
            'li[class*="EntityList-item"], '
            'article[class*="entity-body"]'
        )

        for item in result_items:
            try:
                listing = self._parse_listing_item(item, make, model)
                if listing:
                    listings.append(listing)
            except Exception as e:
                logger.debug(f"Failed to parse Njuskalo listing: {e}")
                continue

        # Try JSON-LD as fallback
        if not listings:
            listings = self._parse_json_ld(soup, make, model)

        return listings

    def _parse_listing_item(self, item, make: str, model: str) -> Optional[CarListing]:
        """Parse a single Njuskalo listing item."""
        # Title
        title_el = item.select_one(
            ".entity-title a, "
            'a[class*="title"], '
            "h3 a, h2 a"
        )
        title = title_el.get_text(strip=True) if title_el else f"{make} {model}"

        # URL
        url = ""
        if title_el and title_el.get("href"):
            href = title_el["href"]
            if href.startswith("/"):
                url = f"{config.NJUSKALO_BASE_URL}{href}"
            else:
                url = href

        # Price
        price = 0.0
        price_el = item.select_one(
            '.price--hrk, .price--eur, [class*="price"], '
            'strong[class*="price"], span[class*="price"]'
        )
        if price_el:
            price = self._parse_price(price_el.get_text(strip=True))

        if not price:
            return None

        # Listing details
        details_text = item.get_text(" ", strip=True)

        year = self._extract_year(details_text)
        mileage = self._extract_mileage(details_text)
        fuel_type = self._extract_fuel_type(details_text)
        power_kw = self._extract_power_kw(details_text)

        # Listing ID from URL
        listing_id = ""
        if url:
            id_match = re.search(r"-oglas-(\d+)", url)
            if id_match:
                listing_id = id_match.group(1)

        return CarListing(
            source="njuskalo",
            title=title,
            make=make.upper(),
            model=model.upper(),
            price_eur=price,
            year=year or 2020,
            mileage_km=mileage or 0,
            fuel_type=fuel_type or "petrol",
            power_kw=power_kw or 0,
            url=url,
            listing_id=listing_id,
            location="Croatia",
        )

    def _parse_json_ld(self, soup, make: str, model: str) -> list[CarListing]:
        """Try JSON-LD structured data."""
        listings = []
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                if isinstance(data, list):
                    for item in data:
                        listing = self._json_ld_to_listing(item, make, model)
                        if listing:
                            listings.append(listing)
                elif isinstance(data, dict):
                    if data.get("@type") == "ItemList":
                        for el in data.get("itemListElement", []):
                            listing = self._json_ld_to_listing(
                                el.get("item", el), make, model
                            )
                            if listing:
                                listings.append(listing)
            except (json.JSONDecodeError, TypeError):
                continue
        return listings

    def _json_ld_to_listing(self, data: dict, make: str, model: str) -> Optional[CarListing]:
        """Convert JSON-LD to CarListing."""
        if data.get("@type") not in ("Car", "Vehicle", "Product", "Offer"):
            return None
        offers = data.get("offers", data)
        price = float(offers.get("price", 0))
        if not price:
            return None
        return CarListing(
            source="njuskalo",
            title=data.get("name", f"{make} {model}"),
            make=make.upper(),
            model=model.upper(),
            price_eur=price,
            year=int(data.get("vehicleModelDate", "2020")[:4]),
            mileage_km=int(data.get("mileageFromOdometer", {}).get("value", 0)),
            fuel_type=data.get("fuelType", "petrol").lower(),
            power_kw=0,
            url=data.get("url", ""),
            location="Croatia",
        )

    @staticmethod
    def _parse_price(text: str) -> float:
        """Parse price from Njuskalo format (e.g. '14.990 €', '14.990 EUR')."""
        cleaned = re.sub(r"[^\d.,]", "", text)
        if "." in cleaned and "," in cleaned:
            cleaned = cleaned.replace(".", "").replace(",", ".")
        elif "." in cleaned:
            parts = cleaned.split(".")
            if len(parts[-1]) == 3:
                cleaned = cleaned.replace(".", "")
        elif "," in cleaned:
            cleaned = cleaned.replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    @staticmethod
    def _extract_year(text: str) -> Optional[int]:
        match = re.search(r"\b(20[12]\d)\b", text)
        return int(match.group(1)) if match else None

    @staticmethod
    def _extract_mileage(text: str) -> Optional[int]:
        match = re.search(r"([\d.]+)\s*km", text, re.IGNORECASE)
        if match:
            km_str = match.group(1).replace(".", "")
            try:
                return int(km_str)
            except ValueError:
                pass
        return None

    @staticmethod
    def _extract_fuel_type(text: str) -> Optional[str]:
        text_lower = text.lower()
        if "dizel" in text_lower or "diesel" in text_lower:
            return "diesel"
        if "benzin" in text_lower or "petrol" in text_lower:
            return "petrol"
        if any(w in text_lower for w in ("električni", "electric", "elektricni")):
            return "electric"
        if "hibrid" in text_lower or "hybrid" in text_lower:
            return "hybrid"
        return None

    @staticmethod
    def _extract_power_kw(text: str) -> Optional[int]:
        match = re.search(r"(\d+)\s*kW", text)
        if match:
            return int(match.group(1))
        match = re.search(r"(\d+)\s*KS", text)  # Croatian HP = "konjska snaga"
        if match:
            return int(int(match.group(1)) / 1.36)
        return None


def get_croatian_market_prices(
    make: str, model: str, year: int, mileage_km: int, fuel_type: str
) -> list[CarListing]:
    """
    Get comparable Croatian market prices from Njuskalo.

    Args:
        make: Car make
        model: Car model
        year: Target year
        mileage_km: Target mileage
        fuel_type: Fuel type

    Returns:
        List of comparable listings from Njuskalo
    """
    scraper = NjuskaloScraper()
    return scraper.search_comparable(
        make=make,
        model=model,
        year=year,
        mileage_km=mileage_km,
        fuel_type=fuel_type,
    )
