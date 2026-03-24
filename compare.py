"""
Compare — Read scraped JSON and print plan comparison tables.
Usage:
    python compare.py                       # Latest scrape
    python compare.py scraped_plans/xxx.json # Specific file
    python compare.py --cheapest            # Cheapest per data tier
"""

import argparse
import json
import sys
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "scraped_plans"


def load_latest() -> dict:
    """Load the most recent scrape JSON."""
    files = sorted(OUTPUT_DIR.glob("plans_*.json"), reverse=True)
    if not files:
        print("No scrape files found. Run runner.py first.")
        sys.exit(1)
    with open(files[0], encoding="utf-8") as f:
        return json.load(f)


def load_file(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def print_plan_table(data: dict):
    """Print all plans in a formatted table."""
    print(f"\n{'=' * 80}")
    print(f"Saskatchewan Cell Plans — Scraped {data.get('scrape_date', 'N/A')}")
    print(f"{'=' * 80}\n")

    for carrier_data in data.get("carriers", []):
        carrier = carrier_data["carrier"]
        plans = carrier_data.get("plans", [])
        devices = carrier_data.get("devices", [])

        print(f"--- {carrier} ({len(plans)} plans, {len(devices)} devices) ---")

        if not plans:
            print("  (no plans scraped)\n")
            continue

        # Table header
        print(f"  {'Plan':<40} {'Price':>8} {'BYOD':>8} {'Data':>10} {'Network':<10}")
        print(f"  {'-' * 40} {'-' * 8} {'-' * 8} {'-' * 10} {'-' * 10}")

        for plan in plans:
            name = plan.get("plan_name", "?")[:40]
            price = (
                f"${plan.get('price_monthly', 0):.0f}"
                if plan.get("price_monthly")
                else "N/A"
            )
            byod = (
                f"${plan['byod_price_monthly']:.0f}"
                if plan.get("byod_price_monthly")
                else "-"
            )
            data_str = f"{plan.get('data_gb', '?')}GB" if plan.get("data_gb") else "N/A"
            if plan.get("data_unlimited"):
                data_str += "*"
            network = plan.get("network", "?")[:10]

            print(f"  {name:<40} {price:>8} {byod:>8} {data_str:>10} {network:<10}")

        print()

        if devices:
            print(
                f"  Devices: {', '.join(d.get('name', '?')[:30] for d in devices[:5])}"
            )
            if len(devices) > 5:
                print(f"  ... and {len(devices) - 5} more")
            print()


def print_cheapest(data: dict):
    """Show cheapest plans per data tier."""
    print(f"\n{'=' * 60}")
    print("Cheapest Plans by Data Tier")
    print(f"{'=' * 60}\n")

    all_plans = []
    for carrier_data in data.get("carriers", []):
        for plan in carrier_data.get("plans", []):
            if plan.get("byod_price_monthly"):
                all_plans.append(plan)
            elif plan.get("price_monthly"):
                all_plans.append(plan)

    # Group by rough data tiers
    tiers = {}
    for plan in all_plans:
        gb = plan.get("data_gb")
        if gb is None:
            continue
        tier = (
            "Unlimited" if plan.get("data_unlimited") or gb >= 100 else f"{int(gb)}GB"
        )
        price = plan.get("byod_price_monthly") or plan.get("price_monthly", 999)
        if tier not in tiers or price < tiers[tier]["price"]:
            tiers[tier] = {"plan": plan, "price": price}

    for tier, info in sorted(tiers.items()):
        plan = info["plan"]
        print(
            f"  {tier:>12}: ${info['price']:.0f}/mo — {plan['plan_name']} ({plan['carrier']})"
        )

    print()


def main():
    parser = argparse.ArgumentParser(description="Compare scraped cell plans")
    parser.add_argument("file", nargs="?", help="Specific JSON file to compare")
    parser.add_argument(
        "--cheapest", action="store_true", help="Show cheapest per tier"
    )
    args = parser.parse_args()

    if args.file:
        data = load_file(args.file)
    else:
        data = load_latest()

    print_plan_table(data)

    if args.cheapest:
        print_cheapest(data)


if __name__ == "__main__":
    main()
