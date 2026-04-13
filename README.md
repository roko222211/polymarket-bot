# Car Import Profit Finder (DE → HR)

Find cheap cars on **mobile.de** (Germany) that can be imported to **Croatia** and resold at a profit after paying all taxes, transport costs, and fees.

## How It Works

```
mobile.de (Germany)                    njuskalo.hr (Croatia)
┌──────────────────┐                   ┌──────────────────┐
│  Search for VW   │                   │  Search for same │
│  Golf & T-Roc    │                   │  model/year/km   │
│  listings        │                   │  to get HR price │
└────────┬─────────┘                   └────────┬─────────┘
         │                                      │
         ▼                                      ▼
┌──────────────────────────────────────────────────────┐
│                  PROFIT ANALYZER                      │
│                                                       │
│  Total Cost = Purchase Price (DE)                     │
│             + PPMV Tax (Croatian import tax)           │
│             + Transport (DE → HR)                      │
│             + Transit plates + Insurance                │
│             + Technical inspection                     │
│             + Registration + Cleaning                  │
│                                                       │
│  Profit = Croatian Market Price − Total Cost           │
│                                                       │
│  If Profit > 1,500 EUR → ALERT!                       │
└──────────────────────────────────────────────────────┘
```

## Features

- **mobile.de integration**: Official Search API (with dealer credentials) + web scraper fallback
- **Njuskalo.hr scraper**: Finds comparable Croatian market prices
- **PPMV calculator**: Full Croatian import tax calculation (CO2 + value component, age depreciation) based on regulation NN 156/2022
- **Profit analyzer**: Weighted price estimation with confidence scores
- **Alert system**: Console output + email notifications + JSON export
- **Watch mode**: Continuous scanning at configurable intervals
- **Interactive calculator**: Standalone PPMV tax calculator

## Target Vehicles

Currently focused on:
- **VW Golf** (2017-2024)
- **VW T-Roc** (2018-2024)

Easily extensible to other models via `config.py`.

## Import Cost Breakdown

| Cost Item | Typical Amount |
|-----------|---------------|
| PPMV tax (CO2 + value, age-reduced) | 200 - 2,000 EUR |
| Transport Germany → Croatia | ~500 EUR |
| German transit plates + insurance | ~130 EUR |
| Croatian technical inspection | ~35 EUR |
| Registration fees | ~50 EUR |
| Cleaning & preparation | ~100 EUR |
| Insurance (1st year) | ~300 EUR |
| **Typical overhead** | **~1,300 - 3,100 EUR** |

## Setup

```bash
# Clone the repository
git clone https://github.com/roko222211/car-import-profit-finder.git
cd car-import-profit-finder

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your settings (mobile.de API credentials, email, etc.)
```

## Usage

```bash
# Run a single scan
python main.py

# Watch mode (scans every 30 minutes)
python main.py --watch

# Interactive PPMV tax calculator
python main.py --calc

# Use cached data (no web requests)
python main.py --dry-run

# Custom profit threshold
python main.py --min-profit 2000

# Save results to JSON
python main.py --json-output results.json
```

## Configuration

All settings are in `config.py` and can be overridden via `.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `MOBILE_DE_API_USER` | (empty) | mobile.de API username |
| `MOBILE_DE_API_PASSWORD` | (empty) | mobile.de API password |
| `MIN_PROFIT_EUR` | 1500 | Minimum profit threshold |
| `SCAN_INTERVAL_MINUTES` | 30 | Scan interval in watch mode |
| `ALERT_EMAIL_ENABLED` | false | Enable email notifications |
| `TRANSPORT_COST_BASE` | 500 | Transport cost estimate (EUR) |

## mobile.de API

The app supports the official [mobile.de Search API](https://services.mobile.de/docs/search-api.html):
- **Auth**: HTTP Basic Authentication
- **Endpoint**: `GET /search-api/search?classification=refdata/classes/Car/makes/VW/models/GOLF`
- **Format**: JSON (`Accept: application/vnd.de.mobile.api+json`)

If you don't have API credentials, the app automatically falls back to web scraping.

## PPMV Tax Formula

The Croatian special tax on motor vehicles is calculated as:

```
PP = (VN + PC) + (ON + EN)
```

Where:
- **VN + PC** = Value component (progressive % based on purchase price)
- **ON + EN** = CO2 component (EUR per g/km based on WLTP emissions)
- Result is reduced by age depreciation (up to 80% for 10+ year old cars)

Based on: *Uredba o načinu izračuna i visinama sastavnica za izračun posebnog poreza na motorna vozila (NN 156/2022)*

## Adding New Car Models

Edit `config.py` to add new search targets:

```python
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
    # Add more targets here
]
```

## Disclaimer

This tool provides **estimates only**. Always verify:
- Exact PPMV tax via the [official Croatian customs calculator](https://carina.gov.hr)
- Actual Croatian market prices before purchasing
- Vehicle condition, history, and documentation
- Current transport and insurance costs

Scraping may be against the Terms of Service of some websites. Use responsibly.

## License

MIT
