"""
Runner — CLI orchestrator for cell plan scraping.
Usage:
    python runner.py                        # Scrape all carriers
    python runner.py --carriers sasktel,bell # Specific carriers
    python runner.py --plans-only           # Skip devices
    python runner.py --output custom.json   # Custom output path
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from scrapers import SCRAPERS
from models import now_iso


OUTPUT_DIR = Path(__file__).parent / "scraped_plans"


def run_scrape(carriers: list[str], plans_only: bool = False) -> dict:
    """Run scrapers for specified carriers and return combined results."""
    results = {
        "scrape_date": now_iso(),
        "province": "SK",
        "carriers": [],
    }

    for name in carriers:
        if name not in SCRAPERS:
            print(f"[WARN] Unknown carrier: {name}, skipping")
            continue

        print(f"[INFO] Scraping {name}...")
        scraper_class = SCRAPERS[name]

        try:
            with scraper_class() as scraper:
                result = scraper.scrape()
                data = result.to_dict()

                if plans_only:
                    data["devices"] = []

                results["carriers"].append(data)
                print(
                    f"[OK]   {name}: {len(data['plans'])} plans, "
                    f"{len(data['devices'])} devices"
                )
                if data["errors"]:
                    for err in data["errors"]:
                        print(f"[ERR]  {err}")
        except Exception as e:
            print(f"[FAIL] {name}: {e}")
            results["carriers"].append(
                {
                    "carrier": name,
                    "plans": [],
                    "devices": [],
                    "scraped_at": now_iso(),
                    "source_url": "",
                    "errors": [str(e)],
                }
            )

        # Brief delay between scrapers to ensure driver cleanup
        time.sleep(2)

    return results


def save_results(results: dict, output_path: str = None) -> Path:
    """Save results to a JSON file."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if output_path:
        path = Path(output_path)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        path = OUTPUT_DIR / f"plans_{ts}.json"

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\n[SAVED] {path}")
    return path


def main():
    parser = argparse.ArgumentParser(description="Scrape Saskatchewan cell plans")
    parser.add_argument(
        "--carriers",
        default="all",
        help="Comma-separated carrier names (sasktel,bell,telus,fido,virgin_plus) or 'all'",
    )
    parser.add_argument(
        "--plans-only",
        action="store_true",
        help="Skip device scraping",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output JSON file path",
    )
    args = parser.parse_args()

    if args.carriers == "all":
        carrier_list = list(SCRAPERS.keys())
    else:
        carrier_list = [c.strip() for c in args.carriers.split(",")]

    print(f"Cell Plan Scraper — Saskatchewan")
    print(f"Carriers: {', '.join(carrier_list)}")
    print(f"Plans only: {args.plans_only}")
    print()

    results = run_scrape(carrier_list, plans_only=args.plans_only)
    save_results(results, args.output)

    # Print summary
    total_plans = sum(len(c["plans"]) for c in results["carriers"])
    total_devices = sum(len(c["devices"]) for c in results["carriers"])
    print(f"\nTotal: {total_plans} plans, {total_devices} devices")


if __name__ == "__main__":
    main()
