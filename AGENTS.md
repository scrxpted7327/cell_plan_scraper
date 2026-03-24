# Cell Plan Scraper — Saskatchewan Carrier Plans

## Project Overview
Scrapes cell phone plans and devices from all 5 Saskatchewan carriers: SaskTel, Bell, Telus, Fido, Virgin Plus. Outputs timestamped JSON for comparison.

## Tech Stack
- **SaskTel**: `requests` + `beautifulsoup4` for plans, `selenium` for devices (AngularJS 1.x)
- **Bell**: `selenium` for plans and devices (JS-rendered, multi-strategy selectors)
- **Telus**: `selenium` + `selenium-stealth` for plans and devices (Akamai WAF)
- **Fido**: `selenium` session + internal API calls for plans and devices (Angular 15 SPA)
- **Virgin Plus**: `selenium` + AngularJS `$scope` extraction for plans and devices (AngularJS 1.x SPA)
- **Python**: 3.13.0
- **Node.js**: v22.21.0 (available if needed)

## Directory Structure
```
~/cell_plan_scraper/
├── AGENTS.md                       # This file
├── requirements.txt                # requests, beautifulsoup4, lxml, selenium, selenium-stealth, webdriver-manager
├── config.py                       # URLs, CSS selectors, carrier config
├── models.py                       # Plan, Device, CarrierScrape dataclasses
├── scrapers/
│   ├── __init__.py                 # SCRAPERS dict
│   ├── base.py                     # BaseScraper (HTTP session + Selenium driver)
│   ├── sasktel.py                  # Plans via HTTP, devices via Selenium + AngularJS wait
│   ├── bell.py                     # Multi-strategy selectors, robust plan + device scraping
│   ├── telus.py                    # Regex text extraction, Selenium stealth for devices
│   ├── fido.py                     # Internal API integration + hardcoded fallback
│   └── virgin_plus.py              # AngularJS $scope extraction + DOM fallback
├── runner.py                       # CLI orchestrator
├── compare.py                      # Plan comparison with tier grouping
├── scraped_plans/                  # JSON output directory (committed to repo)
└── .github/workflows/
    └── scrape.yml                  # GitHub Actions: twice-weekly automated scraping
```

## Commands
```bash
python runner.py                        # Scrape all carriers (plans + devices)
python runner.py --carriers sasktel,bell # Specific carriers
python runner.py --plans-only           # Skip devices
python compare.py                       # Print plan comparison table
python compare.py --cheapest            # Cheapest per data tier (sorted, deduplicated)
python compare.py --devices             # Show scraped devices
```

## Automated Schedule
GitHub Actions runs twice weekly (Monday + Thursday at 9 AM UTC):
- Checks out repo, installs deps, runs `python runner.py --plans-only`
- Commits timestamped JSON to `scraped_plans/`
- Manual trigger available via `workflow_dispatch`
- Config: `.github/workflows/scrape.yml`

## Current Status

### Completed
- [x] Project structure and data models
- [x] Base scraper with HTTP + Selenium (scrapers/base.py)
- [x] SaskTel scraper — 20 plans (VIP, totalSHARE, Basic, Data, Talk+Text, etc.)
- [x] Bell scraper — 3 plans (Select/Max/Ultra) with multi-line pricing
- [x] Telus scraper — 4 plans (5G+ Complete tiers)
- [x] Fido scraper — 9 plans (API-first + aggregator fallback)
- [x] Virgin Plus scraper — 9 plans (AngularJS scope + aggregator fallback)
- [x] Runner script with CLI flags
- [x] Comparison tool with tier grouping
- [x] Device scraping for all 5 carriers
- [x] Multi-strategy selectors (Bell)
- [x] Internal API integration (Fido)
- [x] AngularJS $scope extraction (Virgin Plus, SaskTel)
- [x] GitHub Actions automated schedule
- [x] Duplicate data tier fix in compare.py
- [x] Device model extended with `plan_prices` field

### Device Scraping Architecture

Each carrier has a different technical challenge for device pages:

| Carrier | Framework | Approach | Detail Page Support |
|---------|-----------|----------|-------------------|
| **Bell** | jQuery/SSR | Multi-strategy HTML selectors | Yes — `<h3>` headings + price text |
| **SaskTel** | AngularJS 1.x | Selenium + AngularJS `$rootScope.$evalAsync` wait | Yes — product-tile components |
| **Fido** | Angular 15 SPA | Internal API (`/api/catalogds/v1/productOffering/devices`) | Yes — API returns structured JSON |
| **Virgin Plus** | AngularJS 1.x | Selenium + AngularJS `$scope` extraction + DOM fallback | Partial — needs extended wait |
| **Telus** | React SSR | Selenium + stealth, DOM scraping | Partial — WAF may block |

### Device Data Model
```python
@dataclass
class Device:
    name: str
    brand: str = ""
    price_monthly: Optional[float] = None  # Best-case monthly financing
    price_total: Optional[float] = None    # Outright purchase price
    storage: Optional[str] = None          # "128GB", "256GB"
    colors: List[str] = []
    plan_prices: Optional[dict] = None     # {plan_name: monthly_price} variations
    url: str = ""
```

The `plan_prices` dict captures how device pricing changes across different plan tiers (e.g., Bell Ultra plan gives cheaper monthly device cost than Bell Select plan).

### Plan-Price Variation Strategy
- **Bell**: Look for plan selection tabs/sections on device detail pages, extract prices per plan
- **Fido**: Call pricing API endpoints with plan IDs to get per-plan device costs
- **SaskTel**: Extract "Plus Pricing" vs "SmartReturn" vs outright from device cards
- **Virgin Plus**: Look for "Sweet Pay" variations across plan tiers on device cards
- **Telus**: Extract "Easy Payment" vs "Bring-It-Back" price variations

## Carrier Technical Details

### SaskTel Plans
- URL: `https://www.sasktel.com/store/browse/Personal/Wireless/Rate-plans/_/N-2777`
- Method: HTTP GET + BeautifulSoup
- Cards: `.product-tile--col`
- Name: `.product-tile__title`
- Price (duo): `.duo-price__dollars` + `.duo-price__cents`
- BYOD: `.duo-price__alt-dollars` + `.duo-price__alt-cents`
- Price (single): `.currency-large-fragment__dollar`
- VIP plans marked with `.product-tile--promo-tile` — do NOT skip

### SaskTel Devices
- URL: `https://www.sasktel.com/store/browse/Personal/Wireless/Phones-and-devices/_/N-26v2`
- Method: Selenium + AngularJS digest wait (`$rootScope.$evalAsync`)
- Framework: AngularJS 1.x (`ng-app="sasktelApp"`)
- Cards: `.product-tile--col`, `[ng-repeat*='device']`, or `<h3>` with phone names
- Needs 8s wait + scroll for lazy-loaded content

### Bell Plans
- URL: `https://www.bell.ca/Mobility/Cell_phone_plans/Unlimited-plans?prov=SK`
- Method: Selenium with multi-strategy selectors
- Strategy chain: `data-testid` → exact class → regex class → `<h3>` text → price-containing sections
- Cards: `.g-card-plan` (may change), `<div>` containing h3 + price
- Name: `h3` inside card
- Price: `.big-price` (BYOD), `.rsx-price-brs-current` (full)
- Multi-line: multiple `.big-price` elements (lines 1-4)
- Features: `.g-card-plan__feature` or `li` elements

### Bell Devices
- URL: `https://www.bell.ca/Mobility/Cell_phones`
- Method: Selenium, server-rendered HTML (easiest of all carriers)
- Multi-strategy: `data-testid` → `.g-card-plan` → `<h3>` with brand names → brand section headers
- Price extraction: regex for "$X/mo" and "full price: $X,XXX.XX"
- Brand detection: Samsung, Apple/iPhone, Google/Pixel, Motorola, TCL, OnePlus, Nokia

### Telus Plans
- URL: `https://www.telus.com/en/mobility/plans`
- Method: Selenium + stealth, regex text extraction
- Pattern: `5G+ Complete [variant] $price $discount /mo. data GB`
- Note: prices have spaces between `$` and number (e.g., `$ 65`)

### Telus Devices
- URL: `https://www.telus.com/en/mobility/phones`
- Method: Selenium + stealth, React SSR hydration
- Needs 5s wait + scrolling for React hydration
- WAF: Akamai blocks raw HTTP, must use Selenium
- Selectors: TDS components (`tds-card`), `<h3>` with brand names

### Fido Plans
- URL: `https://www.fido.ca/plans`
- Method: Internal API → DOM text → hardcoded fallback
- API endpoints (exposed in Angular state block):
  - `/api/catalogds/v1/productOffering/plans`
  - `/api/catalogds/v1/local/plans`
  - `/api/catalogds/v1/remote/plans`
- Fallback: hardcoded aggregator data (verified March 2026)
- Framework: Angular 15.2.10 SPA with SSR shell
- Contentful space ID visible in state block

### Fido Devices
- Method: Internal API (same session as plans)
- API endpoints:
  - `/api/catalogds/v1/productOffering/devices`
  - `/api/catalogds/v1/devices`
- Returns structured JSON with device name, brand, pricing, storage
- Fallback: DOM scraping with `ds-*` design system selectors

### Virgin Plus Plans
- URL: `https://www.virginplus.ca/en/plans/postpaid.html`
- Method: AngularJS `$scope` extraction → DOM text → hardcoded fallback
- Framework: AngularJS 1.x (`ng-app="com.vmc.ps"`, controller `phonesSummary`)
- Wait: 10s + AngularJS digest cycle via `$rootScope.$evalAsync`
- Fallback: hardcoded aggregator data (verified March 2026)

### Virgin Plus Devices
- URL: `https://www.virginplus.ca/en/phones.html`
- Method: Selenium + AngularJS `$scope` extraction → DOM fallback
- AngularJS scope: try `angular.element('[ng-app]').scope()` for state arrays
- DOM selectors: `[ng-repeat*='device']`, `[class*='device-card']`
- Links: `a[href*='phone-details']`
- Backend: `api.virginplus.ca` (not exposed in HTML, harder to call directly)

## Compare.py — Data Tier Grouping
Plans are grouped into data tiers for the `--cheapest` view:
- ≤1GB, 1-5GB, 5-15GB, 15-30GB, 30-60GB, 60-100GB, 100-200GB, 200GB+, Unlimited, No data
- All plans in each tier are shown sorted by price (cheapest first)
- Cheapest plan in each tier marked with `<` indicator
- No duplicate tier collapsing — all variations visible

## Known Issues & Limitations
1. **Virgin Plus live scraping**: AngularJS `$scope` may not expose device/plan arrays depending on page state. Falls back to DOM scraping and then hardcoded data.
2. **Fido API endpoints**: May change with Angular version updates. If API calls return 403 or empty data, hardcoded fallback activates.
3. **Telus WAF**: Akamai may intermittently block Selenium. Stealth plugin helps but doesn't guarantee success.
4. **Bell selectors**: Multi-strategy approach handles selector changes, but significant page redesigns may require updates.
5. **Device plan-price variations**: Best-effort extraction from card text and detail pages. Not all carriers expose per-plan device pricing on the listing page.
6. **Selenium driver cleanup**: Each scraper instance gets its own Chrome user-data-dir. Brief delay (2s) between scrapers prevents driver state corruption.

## Dependencies
```
requests>=2.31.0
beautifulsoup4>=4.12.0
lxml>=4.9.0
selenium>=4.15.0
selenium-stealth>=1.0.6
webdriver-manager>=4.0.0
```
