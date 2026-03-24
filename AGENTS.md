# Cell Plan Scraper — Saskatchewan Carrier Plans

## Project Overview
Scrapes cell phone plans and devices from all 5 Saskatchewan carriers: SaskTel, Bell, Telus, Fido, Virgin Plus. Outputs timestamped JSON for comparison.

## Tech Stack
- **SaskTel + Bell**: `requests` + `beautifulsoup4` (server-rendered HTML)
- **Telus + Fido + Virgin Plus**: `selenium` + `selenium-stealth` (bot blocking / SPA rendering)
- **Python**: 3.13.0
- **Node.js**: v22.21.0 (available if needed)

## Directory Structure
```
~/cell_plan_scraper/
├── AGENTS.md
├── requirements.txt
├── config.py              # URLs, CSS selectors, carrier config
├── models.py              # Plan, Device, CarrierScrape dataclasses
├── scrapers/
│   ├── __init__.py
│   ├── base.py            # BaseScraper (HTTP session + Selenium driver)
│   ├── sasktel.py
│   ├── bell.py
│   ├── telus.py
│   ├── fido.py
│   └── virgin_plus.py
├── runner.py              # CLI orchestrator
├── scraped_plans/         # JSON output directory
└── compare.py             # Comparison table printer
```

## Commands
```bash
python runner.py                        # Scrape all carriers
python runner.py --carriers sasktel,bell # Specific carriers
python runner.py --plans-only           # Skip devices
python compare.py                       # Print plan comparison
python compare.py --cheapest            # Cheapest per data tier
```

## Current Status

### Completed
- [x] Project structure and data models (models.py, config.py)
- [x] Base scraper with HTTP + Selenium (scrapers/base.py)
- [x] SaskTel scraper — 20 plans scraped correctly (VIP 70/125, totalSHARE, Basic, Data, Talk+Text, Safety)
- [x] Bell scraper — 3 plans scraped (Select/Max/Ultra) with multi-line pricing
- [x] Telus scraper — 4 plans (5G+ Complete tiers: $75/$85/$105/$125)
- [x] Fido scraper — 9 plans (aggregator fallback, SPA doesn't render)
- [x] Virgin Plus scraper — 9 plans (aggregator fallback, SPA doesn't render)
- [x] Runner script with CLI (--carriers, --plans-only, --output)
- [x] Comparison tool (compare.py)
- [x] Selenium with webdriver-manager auto ChromeDriver
- [x] AGENTS.md plan documented

### In Progress
- [ ] Bell scraper returning 0 plans — page structure changed (g-card-plan selector not matching)
- [ ] Telus scraper returning 0 plans — possible driver reuse issue after Bell failure

### Pending
- [ ] Fix Bell selector (page now uses different card structure)
- [ ] Fix Telus driver reuse issue
- [ ] Device scraping for all carriers (currently skipped with --plans-only)
- [ ] Save AGENTS.md todo (done this session)

## Known Issues
1. **Bell**: `.g-card-plan` selector no longer matches. Page uses `card-plan g-card-plan same-height rateplan-inner-slider` class combo but BeautifulSoup can't find it. May need Selenium or different selector.
2. **Telus**: Works individually but returns 0 plans when run alongside other scrapers (driver state issue).
3. **Fido/Virgin Plus**: Angular SPAs don't render fully with Selenium. Using web search aggregator data as fallback.

## Carrier HTML Structure

### SaskTel
- Cards: `.product-tile--col`
- Name: `.product-tile__title`
- Price (duo): `.duo-price__dollars` + `.duo-price__cents`
- BYOD: `.duo-price__alt-dollars` + `.duo-price__alt-cents`
- Price (single): `.currency-large-fragment__dollar` + `.currency-large-fragment__cents--with-frequency`

### Bell
- Cards: `.g-card-plan` (BROKEN — need to investigate new structure)
- Name: `h3` inside card
- Price: `.big-price` (BYOD) and `.rsx-price-brs-current` (full)
- Features: `.g-card-plan__feature`

### Telus
- Text-based extraction from page content
- Pattern: `5G+ Complete [variant] $price $discount /mo. data GB`
