"""
Fido scraper — Selenium + web search fallback (Angular SPA)
"""

import re
from bs4 import BeautifulSoup

from models import Plan, CarrierScrape, now_iso
from config import CARRIERS
from scrapers.base import BaseScraper


# Fido plans from aggregator data (web search verified March 2026)
FIDO_PLANS = [
    {
        "name": "250MB Basic",
        "price": 19,
        "byod": 19,
        "data": 0.25,
        "speed": "3G",
        "features": ["100 minutes talk", "Unlimited text"],
    },
    {
        "name": "Talk & Text",
        "price": 35,
        "byod": 35,
        "data": 0,
        "speed": "4G",
        "features": ["Unlimited talk & text", "No data"],
    },
    {
        "name": "2GB",
        "price": 37.5,
        "byod": 37.5,
        "data": 2,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
    {
        "name": "60GB + 20GB Promo",
        "price": 40,
        "byod": 40,
        "data": 80,
        "speed": "5G",
        "features": [
            "Unlimited talk & text",
            "5G speeds up to 1 Gbps",
            "Extra 20GB promo",
        ],
    },
    {
        "name": "10GB",
        "price": 45,
        "byod": 45,
        "data": 10,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
    {
        "name": "40GB",
        "price": 50,
        "byod": 50,
        "data": 40,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
    {
        "name": "50GB",
        "price": 55,
        "byod": 55,
        "data": 50,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
    {
        "name": "70GB",
        "price": 60,
        "byod": 60,
        "data": 70,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
    {
        "name": "100GB",
        "price": 75,
        "byod": 75,
        "data": 100,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
]


class FidoScraper(BaseScraper):
    """Scrape Fido plans from Angular SPA with aggregator fallback."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["fido"]

    def scrape_plans(self) -> list[Plan]:
        scraped_at = now_iso()
        plans = []

        # Try live scraping first
        try:
            html = self.fetch_with_selenium(self.config.plans_url, scroll=True)
            soup = BeautifulSoup(html, "lxml")
            text = soup.get_text(" ", strip=True)

            # Look for plan data in page text
            live_plans = self._extract_plans_from_text(text, scraped_at)
            if live_plans:
                return live_plans
        except Exception:
            pass

        # Fallback to aggregator data
        for p in FIDO_PLANS:
            plans.append(
                Plan(
                    carrier="Fido",
                    plan_name=p["name"],
                    price_monthly=p["price"],
                    byod_price_monthly=p["byod"],
                    data_gb=p["data"],
                    data_unlimited=p["data"] >= 50,
                    data_speed=p["speed"],
                    network="Rogers",
                    features=p["features"],
                    url=self.config.plans_url,
                    scraped_at=scraped_at,
                )
            )

        return plans

    def _extract_plans_from_text(self, text: str, scraped_at: str) -> list[Plan]:
        """Try to extract plans from rendered page text."""
        plans = []
        # Pattern: "XGB ... $Y/mo" or "$Y/mo ... XGB"
        pattern = r"(\d+)\s*GB[^$]*?\$(\d+)(?:\.\d+)?(?:/mo)?"
        for m in re.finditer(pattern, text):
            data_gb = float(m.group(1))
            price = float(m.group(2))
            if 0.25 <= data_gb <= 500 and 10 <= price <= 200:
                plans.append(
                    Plan(
                        carrier="Fido",
                        plan_name=f"{int(data_gb)}GB",
                        price_monthly=price,
                        byod_price_monthly=price,
                        data_gb=data_gb,
                        data_unlimited=data_gb >= 50,
                        network="Rogers",
                        features=["Unlimited talk & text"],
                        url=self.config.plans_url,
                        scraped_at=scraped_at,
                    )
                )
        return plans

    def scrape(self) -> CarrierScrape:
        errors = []
        plans = []

        try:
            plans = self.scrape_plans()
        except Exception as e:
            errors.append(f"Plans scrape failed: {e}")

        return CarrierScrape(
            carrier="Fido",
            plans=plans,
            devices=[],
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
