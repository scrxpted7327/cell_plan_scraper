"""
Compare — Read scraped JSON and print plan comparison tables.
Usage:
    python compare.py                       # Latest scrape
    python compare.py scraped_plans/xxx.json # Specific file
    python compare.py --cheapest            # Cheapest per data tier
    python compare.py --devices             # Show devices too
"""

import argparse
import json
import sys
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "scraped_plans"

# Data tier boundaries (GB) for grouping similar plans
DATA_TIERS = [
    (0, 1, "<=1GB"),
    (1, 5, "1-5GB"),
    (5, 15, "5-15GB"),
    (15, 30, "15-30GB"),
    (30, 60, "30-60GB"),
    (60, 100, "60-100GB"),
    (100, 200, "100-200GB"),
    (200, float("inf"), "200GB+"),
]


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


def get_data_tier(data_gb: float | None, data_unlimited: bool) -> str:
    """Map a data amount to a tier label."""
    if data_unlimited or (data_gb is not None and data_gb >= 200):
        return "Unlimited"
    if data_gb is None:
        return "No data"
    for low, high, label in DATA_TIERS:
        if low <= data_gb < high:
            return label
    return "200GB+"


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
            print(f"  Devices ({len(devices)}):")
            for d in devices[:5]:
                name = d.get("name", "?")[:35]
                price = (
                    f"${d['price_monthly']:.0f}/mo" if d.get("price_monthly") else ""
                )
                total = f"${d['price_total']:.0f}" if d.get("price_total") else ""
                parts = [name]
                if price:
                    parts.append(price)
                if total:
                    parts.append(f"({total} outright)")
                print(f"    {' '.join(parts)}")
            if len(devices) > 5:
                print(f"    ... and {len(devices) - 5} more")
            print()


def print_cheapest(data: dict):
    """Show cheapest plans per data tier — all plans in tier sorted by price."""
    print(f"\n{'=' * 70}")
    print("Cheapest Plans by Data Tier")
    print(f"{'=' * 70}\n")

    all_plans = []
    for carrier_data in data.get("carriers", []):
        for plan in carrier_data.get("plans", []):
            price = plan.get("byod_price_monthly") or plan.get("price_monthly")
            if not price or price <= 0:
                continue
            all_plans.append(plan)

    # Group by data tier
    tiers: dict[str, list[dict]] = {}
    for plan in all_plans:
        gb = plan.get("data_gb")
        if gb is None:
            continue
        tier = get_data_tier(gb, plan.get("data_unlimited", False))
        if tier not in tiers:
            tiers[tier] = []
        tiers[tier].append(plan)

    # Define tier order for display
    tier_order = [
        "<=1GB",
        "1-5GB",
        "5-15GB",
        "15-30GB",
        "30-60GB",
        "60-100GB",
        "100-200GB",
        "200GB+",
        "Unlimited",
        "No data",
    ]

    for tier in tier_order:
        plans = tiers.get(tier)
        if not plans:
            continue

        # Sort by cheapest price
        plans.sort(
            key=lambda p: p.get("byod_price_monthly") or p.get("price_monthly", 999)
        )

        print(f"  {tier}:")
        for i, plan in enumerate(plans):
            price = plan.get("byod_price_monthly") or plan.get("price_monthly", 0)
            name = plan.get("plan_name", "?")[:30]
            carrier = plan.get("carrier", "?")
            gb = plan.get("data_gb", "?")
            marker = " <" if i == 0 else ""
            data_label = f"{gb}GB" if gb != "?" else ""
            if plan.get("data_unlimited"):
                data_label += "*"
            print(
                f"    ${price:>6.0f}/mo  {name:<30} {carrier:<15} {data_label:>8}{marker}"
            )

        print()


def print_devices(data: dict):
    """Print all scraped devices across carriers."""
    print(f"\n{'=' * 80}")
    print("Scraped Devices")
    print(f"{'=' * 80}\n")

    for carrier_data in data.get("carriers", []):
        carrier = carrier_data["carrier"]
        devices = carrier_data.get("devices", [])

        if not devices:
            continue

        print(f"--- {carrier} ({len(devices)} devices) ---")
        print(f"  {'Device':<40} {'Monthly':>10} {'Outright':>10} {'Storage':>8}")
        print(f"  {'-' * 40} {'-' * 10} {'-' * 10} {'-' * 8}")

        for d in devices:
            name = d.get("name", "?")[:40]
            monthly = f"${d['price_monthly']:.0f}/mo" if d.get("price_monthly") else "—"
            total = f"${d['price_total']:.0f}" if d.get("price_total") else "—"
            storage = d.get("storage") or "—"
            print(f"  {name:<40} {monthly:>10} {total:>10} {storage:>8}")

            # Show plan price variations if available
            plan_prices = d.get("plan_prices")
            if plan_prices and isinstance(plan_prices, dict):
                for plan_name, price in plan_prices.items():
                    print(f"    └─ {plan_name}: ${price:.0f}/mo")

        print()


def main():
    parser = argparse.ArgumentParser(description="Compare scraped cell plans")
    parser.add_argument("file", nargs="?", help="Specific JSON file to compare")
    parser.add_argument(
        "--cheapest", action="store_true", help="Show cheapest per tier"
    )
    parser.add_argument("--devices", action="store_true", help="Show scraped devices")
    args = parser.parse_args()

    if args.file:
        data = load_file(args.file)
    else:
        data = load_latest()

    print_plan_table(data)

    if args.cheapest:
        print_cheapest(data)

    if args.devices:
        print_devices(data)


if __name__ == "__main__":
    main()
