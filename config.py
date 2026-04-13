"""Configuration for the car import profit finder."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


# --- mobile.de API credentials ---
MOBILE_DE_API_USER = os.getenv("MOBILE_DE_API_USER", "")
MOBILE_DE_API_PASSWORD = os.getenv("MOBILE_DE_API_PASSWORD", "")
MOBILE_DE_API_BASE = "https://services.mobile.de/search-api/search"

# --- Search targets ---
# VW make key for mobile.de
SEARCH_TARGETS = [
    {
        "make": "VOLKSWAGEN",
        "model": "GOLF",
        "display": "VW Golf",
        "min_year": 2017,
        "max_year": 2024,
        "max_price": 25000,
        "max_mileage": 200000,
    },
    {
        "make": "VOLKSWAGEN",
        "model": "T-ROC",
        "display": "VW T-Roc",
        "min_year": 2018,
        "max_year": 2024,
        "max_price": 30000,
        "max_mileage": 200000,
    },
]

# --- mobile.de scraper settings ---
MOBILE_DE_SCRAPE_BASE = "https://suchen.mobile.de/fahrzeuge/search.html"
# mobile.de make/model IDs for scraping fallback
MOBILE_DE_MAKE_MODEL_IDS = {
    ("VOLKSWAGEN", "GOLF"): {"ms": "25200;4;;", "vc": "Car"},
    ("VOLKSWAGEN", "T-ROC"): {"ms": "25200;48;;", "vc": "Car"},
}
SCRAPE_DELAY_SECONDS = 2  # Be respectful with scraping

# --- Njuskalo settings ---
NJUSKALO_BASE_URL = "https://www.njuskalo.hr"
NJUSKALO_CARS_URL = "https://www.njuskalo.hr/auti"
NJUSKALO_SCRAPE_DELAY = 3  # Seconds between requests

# --- PPMV Calculator settings ---
# Default CO2 for common models if not provided in listing (WLTP g/km)
DEFAULT_CO2_EMISSIONS = {
    ("VOLKSWAGEN", "GOLF", "petrol"): 130,
    ("VOLKSWAGEN", "GOLF", "diesel"): 120,
    ("VOLKSWAGEN", "T-ROC", "petrol"): 140,
    ("VOLKSWAGEN", "T-ROC", "diesel"): 125,
}

# --- Import cost fixed amounts (EUR) ---
TRANSPORT_COST_BASE = 500  # Average transport cost Germany → Croatia
TRANSPORT_COST_PER_KM = 0.35  # Additional per km if distance known
TRANSIT_PLATES_COST = 130  # German Kurzzeitkennzeichen + short-term insurance
TECHNICAL_INSPECTION_COST = 35  # Croatian tehnicki pregled
REGISTRATION_FEES = 50  # Croatian registration (plates + admin)
CLEANING_PREP_COST = 100  # Cleaning, minor prep for resale
INSURANCE_FIRST_YEAR = 300  # Estimated liability insurance

# --- Profit thresholds ---
MIN_PROFIT_EUR = float(os.getenv("MIN_PROFIT_EUR", "1500"))
MIN_PROFIT_MARGIN_PCT = float(os.getenv("MIN_PROFIT_MARGIN_PCT", "5.0"))

# --- Alert settings ---
ALERT_EMAIL_ENABLED = os.getenv("ALERT_EMAIL_ENABLED", "false").lower() == "true"
ALERT_EMAIL_SMTP_HOST = os.getenv("ALERT_EMAIL_SMTP_HOST", "smtp.gmail.com")
ALERT_EMAIL_SMTP_PORT = int(os.getenv("ALERT_EMAIL_SMTP_PORT", "587"))
ALERT_EMAIL_USER = os.getenv("ALERT_EMAIL_USER", "")
ALERT_EMAIL_PASSWORD = os.getenv("ALERT_EMAIL_PASSWORD", "")
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "")

# --- Scan interval ---
SCAN_INTERVAL_MINUTES = int(os.getenv("SCAN_INTERVAL_MINUTES", "30"))

# --- Data directory ---
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DATA_DIR.mkdir(exist_ok=True)
