"""
mobile.de integration - API client with web scraper fallback.

Primary: Official Search API (requires dealer credentials)
Fallback: Web scraper for public search results
"""

import json
import logging
import re
import time
from datetime import date
from typing import Optional
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

import config
from models import CarListing

logger = logging.getLogger(__name__)


class MobileDeAPI:
    """Official mobile.de Search API client."""

    BASE_URL = "https://services.mobile.de"
    SEARCH_ENDPOINT = "/search-api/search"

    # Classification paths for target models
    CLASSIFICATION = {
        ("VOLKSWAGEN", "GOLF"): "refdata/classes/Car/makes/VW/models/GOLF",
        ("VOLKSWAGEN", "T-ROC"): "refdata/classes/Car/makes/VW/models/T_ROC",
    }

    def __init__(self, username: str = "", password: str = ""):
        self.username = username or config.MOBILE_DE_API_USER
        self.password = password or config.MOBILE_DE_API_PASSWORD
        self.session = requests.Session()
        if self.username and self.password:
            self.session.auth = (self.username, self.password)
        self.session.headers.update(
            {
                "Accept": "application/vnd.de.mobile.api+json",
                "Accept-Language": "en",
            }
        )

    @property
    def has_credentials(self) -> bool:
        return bool(self.username and self.password)

    def search(self, target: dict, page: int = 1, page_size: int = 100) -> list[CarListing]:
        """
        Search mobile.de via the official API.

        Args:
            target: Search target dict from config.SEARCH_TARGETS
            page: Page number (1-based)
            page_size: Results per page (max 100)

        Returns:
            List of CarListing objects
        """
        if not self.has_credentials:
            logger.warning("No mobile.de API credentials configured, skipping API search")
            return []

        make = target["make"]
        model = target["model"]
        classification_key = (make, model)

        if classification_key not in self.CLASSIFICATION:
            logger.error(f"No classification mapping for {make} {model}")
            return []

        params = {
            "classification": self.CLASSIFICATION[classification_key],
            "condition": "USED",
            "damageUnrepaired": "false",
            "page.number": page,
            "page.size": min(page_size, 100),
        }

        if "max_price" in target:
            params["price.to"] = target["max_price"]
        if "min_year" in target:
            params["firstRegistration.from"] = target["min_year"]
        if "max_year" in target:
            params["firstRegistration.to"] = target["max_year"]
        if "max_mileage" in target:
            params["mileage.to"] = target["max_mileage"]

        url = f"{self.BASE_URL}{self.SEARCH_ENDPOINT}"
        try:
            resp = self.session.get(url, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            return self._parse_api_results(data, make, model)
        except requests.exceptions.HTTPError as e:
            logger.error(f"mobile.de API error: {e} - {e.response.text if e.response else ''}")
            return []
        except Exception as e:
            logger.error(f"mobile.de API request failed: {e}")
            return []

    def search_all_pages(self, target: dict, max_pages: int = 20) -> list[CarListing]:
        """Search all pages for a target, up to max_pages."""
        all_listings = []
        for page in range(1, max_pages + 1):
            listings = self.search(target, page=page)
            if not listings:
                break
            all_listings.extend(listings)
            logger.info(f"  API page {page}: {len(listings)} listings")
            time.sleep(0.5)  # Be nice to the API
        return all_listings

    def _parse_api_results(self, data: dict, make: str, model: str) -> list[CarListing]:
        """Parse API JSON response into CarListing objects."""
        listings = []
        ads = data.get("ads", data.get("searchResult", {}).get("ads", []))
        if isinstance(ads, dict):
            ads = ads.get("ad", [])

        for ad in ads:
            try:
                listing = self._parse_single_ad(ad, make, model)
                if listing:
                    listings.append(listing)
            except Exception as e:
                logger.debug(f"Failed to parse ad: {e}")
                continue
        return listings

    def _parse_single_ad(self, ad: dict, make: str, model: str) -> Optional[CarListing]:
        """Parse a single ad from the API response."""
        price_data = ad.get("price", {})
        price = price_data.get("consumerGrossEuro") or price_data.get("value", 0)
        if not price:
            return None

        first_reg_str = ad.get("firstRegistration", "")
        first_reg = None
        if first_reg_str:
            try:
                if len(first_reg_str) == 6:  # yyyyMM format
                    year = int(first_reg_str[:4])
                    month = int(first_reg_str[4:])
                    first_reg = date(year, month, 1)
                elif len(first_reg_str) == 4:  # yyyy format
                    year = int(first_reg_str)
                    first_reg = date(year, 1, 1)
            except (ValueError, TypeError):
                pass

        reg_year = first_reg.year if first_reg else int(ad.get("year", 0)) or 2020

        fuel_map = {
            "PETROL": "petrol",
            "DIESEL": "diesel",
            "HYBRID": "hybrid",
            "PLUGIN_HYBRID": "hybrid",
            "ELECTRIC": "electric",
            "LPG": "petrol",
            "CNG": "petrol",
        }
        fuel = fuel_map.get(ad.get("fuel", ""), "petrol")

        gearbox_map = {
            "MANUAL_GEAR": "manual",
            "AUTOMATIC_GEAR": "automatic",
            "SEMIAUTOMATIC_GEAR": "automatic",
        }
        transmission = gearbox_map.get(ad.get("gearbox", ""), "manual")

        seller_type = "dealer"
        seller = ad.get("seller", {})
        if seller.get("type", "").lower() in ("private", "fsbo"):
            seller_type = "private"

        return CarListing(
            source="mobile_de",
            title=f"{make} {model} {ad.get('modelDescription', '')}".strip(),
            make=make,
            model=model,
            price_eur=float(price),
            year=reg_year,
            mileage_km=int(ad.get("mileage", 0)),
            fuel_type=fuel,
            power_kw=int(ad.get("power", 0)),
            co2_gkm=ad.get("co2Emission") or ad.get("emissionCO2"),
            engine_cc=ad.get("cubicCapacity"),
            transmission=transmission,
            first_registration=first_reg,
            exterior_color=ad.get("exteriorColor"),
            url=ad.get("detailPageUrl", ""),
            listing_id=str(ad.get("mobileAdId", "")),
            seller_type=seller_type,
            location=seller.get("address", {}).get("city", ""),
            damage_free=not ad.get("damageUnrepaired", False),
        )


class MobileDeScraper:
    """Fallback web scraper for mobile.de public search results."""

    BASE_URL = "https://suchen.mobile.de/fahrzeuge/search.html"

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    def search(self, target: dict, page: int = 1) -> list[CarListing]:
        """
        Scrape mobile.de search results.

        Args:
            target: Search target dict from config.SEARCH_TARGETS
            page: Page number (1-based)

        Returns:
            List of CarListing objects
        """
        make = target["make"]
        model = target["model"]
        make_model_key = (make, model)

        ids = config.MOBILE_DE_MAKE_MODEL_IDS.get(make_model_key, {})
        if not ids:
            logger.error(f"No scraper IDs configured for {make} {model}")
            return []

        params = {
            "dam": "0",  # No damage
            "isSearchRequest": "true",
            "ms": ids["ms"],
            "vc": ids.get("vc", "Car"),
            "sfmr": "false",
            "pageNumber": page,
        }

        if "max_price" in target:
            params["maxPrice"] = target["max_price"]
        if "min_year" in target:
            params["minFirstRegistrationDate"] = f"{target['min_year']}-01-01"
        if "max_year" in target:
            params["maxFirstRegistrationDate"] = f"{target['max_year']}-12-31"
        if "max_mileage" in target:
            params["maxMileage"] = target["max_mileage"]

        url = f"{self.BASE_URL}?{urlencode(params)}"
        try:
            resp = self.session.get(url, timeout=30)
            resp.raise_for_status()
            return self._parse_search_page(resp.text, make, model)
        except Exception as e:
            logger.error(f"mobile.de scraper error: {e}")
            return []

    def search_all_pages(self, target: dict, max_pages: int = 5) -> list[CarListing]:
        """Scrape multiple pages of results."""
        all_listings = []
        for page in range(1, max_pages + 1):
            listings = self.search(target, page=page)
            if not listings:
                break
            all_listings.extend(listings)
            logger.info(f"  Scraper page {page}: {len(listings)} listings")
            time.sleep(config.SCRAPE_DELAY_SECONDS)
        return all_listings

    def _parse_search_page(self, html: str, make: str, model: str) -> list[CarListing]:
        """Parse HTML search results page."""
        soup = BeautifulSoup(html, "html.parser")
        listings = []

        # mobile.de uses various class patterns for listing cards
        result_items = soup.select(
            '[data-testid="result-listing"], '
            ".cBox-body--resultitem, "
            ".result-item, "
            ".listing-item"
        )

        for item in result_items:
            try:
                listing = self._parse_listing_item(item, make, model)
                if listing:
                    listings.append(listing)
            except Exception as e:
                logger.debug(f"Failed to parse listing item: {e}")
                continue

        # Also try JSON-LD structured data
        if not listings:
            listings = self._parse_json_ld(soup, make, model)

        return listings

    def _parse_listing_item(self, item, make: str, model: str) -> Optional[CarListing]:
        """Parse a single listing item from the search results HTML."""
        # Title
        title_el = item.select_one(
            'a[data-testid="result-listing-title"], '
            ".result-item__title, "
            ".headline-title, "
            "h2 a, h3 a"
        )
        title = title_el.get_text(strip=True) if title_el else f"{make} {model}"

        # URL
        url = ""
        link_el = item.select_one("a[href*='/fahrzeuge/details']")
        if link_el:
            url = link_el.get("href", "")
            if url and not url.startswith("http"):
                url = f"https://suchen.mobile.de{url}"

        # Price
        price = 0.0
        price_el = item.select_one(
            '[data-testid="price-label"], '
            ".price-block, "
            ".result-item__price, "
            'span[class*="price"]'
        )
        if price_el:
            price_text = price_el.get_text(strip=True)
            price = self._parse_price(price_text)

        if not price:
            return None

        # Details text (contains year, mileage, fuel, power, etc.)
        details_text = item.get_text(" ", strip=True)

        # Year
        year = self._extract_year(details_text)
        # Mileage
        mileage = self._extract_mileage(details_text)
        # Fuel type
        fuel_type = self._extract_fuel_type(details_text)
        # Power
        power_kw = self._extract_power_kw(details_text)

        # Listing ID from URL
        listing_id = ""
        if url:
            id_match = re.search(r"/details\.html\?id=(\d+)", url)
            if id_match:
                listing_id = id_match.group(1)

        return CarListing(
            source="mobile_de",
            title=title,
            make=make,
            model=model,
            price_eur=price,
            year=year or 2020,
            mileage_km=mileage or 0,
            fuel_type=fuel_type or "petrol",
            power_kw=power_kw or 0,
            transmission="automatic" if "automatik" in details_text.lower() else "manual",
            url=url,
            listing_id=listing_id,
            seller_type="private" if "privat" in details_text.lower() else "dealer",
            damage_free=True,
        )

    def _parse_json_ld(self, soup, make: str, model: str) -> list[CarListing]:
        """Try to parse JSON-LD structured data from the page."""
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
                        for item in data.get("itemListElement", []):
                            listing = self._json_ld_to_listing(
                                item.get("item", item), make, model
                            )
                            if listing:
                                listings.append(listing)
                    else:
                        listing = self._json_ld_to_listing(data, make, model)
                        if listing:
                            listings.append(listing)
            except (json.JSONDecodeError, TypeError):
                continue
        return listings

    def _json_ld_to_listing(self, data: dict, make: str, model: str) -> Optional[CarListing]:
        """Convert JSON-LD vehicle data to CarListing."""
        if data.get("@type") not in ("Car", "Vehicle", "Product"):
            return None

        offers = data.get("offers", {})
        price = float(offers.get("price", 0))
        if not price:
            return None

        return CarListing(
            source="mobile_de",
            title=data.get("name", f"{make} {model}"),
            make=make,
            model=model,
            price_eur=price,
            year=int(data.get("vehicleModelDate", data.get("productionDate", "2020"))[:4]),
            mileage_km=int(data.get("mileageFromOdometer", {}).get("value", 0)),
            fuel_type=data.get("fuelType", "petrol").lower(),
            power_kw=0,
            url=data.get("url", ""),
        )

    @staticmethod
    def _parse_price(text: str) -> float:
        """Extract price from text like '14.990 €' or 'EUR 14,990'."""
        cleaned = re.sub(r"[^\d.,]", "", text)
        # Handle German number format: 14.990 or 14,990
        if "." in cleaned and "," in cleaned:
            cleaned = cleaned.replace(".", "").replace(",", ".")
        elif "." in cleaned:
            # Could be 14.990 (thousands separator) or 14.99 (decimal)
            parts = cleaned.split(".")
            if len(parts[-1]) == 3:
                cleaned = cleaned.replace(".", "")
            else:
                cleaned = cleaned.replace(".", ".")
        elif "," in cleaned:
            cleaned = cleaned.replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    @staticmethod
    def _extract_year(text: str) -> Optional[int]:
        """Extract registration year from text."""
        # Look for patterns like "01/2020", "2020", "EZ 01/2020"
        match = re.search(r"(?:EZ\s*)?(\d{2})/(\d{4})", text)
        if match:
            return int(match.group(2))
        match = re.search(r"\b(20[12]\d)\b", text)
        if match:
            return int(match.group(1))
        return None

    @staticmethod
    def _extract_mileage(text: str) -> Optional[int]:
        """Extract mileage from text like '45.000 km'."""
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
        """Extract fuel type from text."""
        text_lower = text.lower()
        if "diesel" in text_lower:
            return "diesel"
        if "benzin" in text_lower or "petrol" in text_lower:
            return "petrol"
        if "elektro" in text_lower or "electric" in text_lower:
            return "electric"
        if "hybrid" in text_lower:
            return "hybrid"
        return None

    @staticmethod
    def _extract_power_kw(text: str) -> Optional[int]:
        """Extract power in kW from text like '110 kW (150 PS)'."""
        match = re.search(r"(\d+)\s*kW", text)
        if match:
            return int(match.group(1))
        # Try PS and convert
        match = re.search(r"(\d+)\s*PS", text)
        if match:
            return int(int(match.group(1)) / 1.36)
        return None


def search_mobile_de(target: dict) -> list[CarListing]:
    """
    Search mobile.de for car listings using API first, then scraper fallback.

    Args:
        target: Search target dict from config.SEARCH_TARGETS

    Returns:
        List of CarListing objects
    """
    display = target.get("display", f"{target['make']} {target['model']}")

    # Try official API first
    api = MobileDeAPI()
    if api.has_credentials:
        logger.info(f"Searching mobile.de API for {display}...")
        listings = api.search_all_pages(target)
        if listings:
            logger.info(f"Found {len(listings)} listings via API for {display}")
            return listings
        logger.warning(f"API returned no results for {display}, falling back to scraper")

    # Fallback to scraper
    logger.info(f"Searching mobile.de (scraper) for {display}...")
    scraper = MobileDeScraper()
    listings = scraper.search_all_pages(target)
    logger.info(f"Found {len(listings)} listings via scraper for {display}")
    return listings
