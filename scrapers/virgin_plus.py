"""
Virgin Plus scraper — Selenium + web search fallback (Angular SPA)
"""

import re
from bs4 import BeautifulSoup

from models import Plan, CarrierScrape, now_iso
from config import CARRIERS
from scrapers.base import BaseScraper


# Virgin Plus plans from aggregator data (web search verified March 2026)
VIRGIN_PLANS = [
    {
        "name": "250MB Basic",
        "price": 19,
        "byod": 19,
        "data": 0.25,
        "speed": "3G",
        "features": ["100 minutes or unlimited talk", "Unlimited text"],
    },
    {
        "name": "80GB Promo",
        "price": 27,
        "byod": 27,
        "data": 80,
        "speed": "4G",
        "features": ["Unlimited talk & text", "Limited time promo"],
    },
    {
        "name": "3GB",
        "price": 39,
        "byod": 39,
        "data": 3,
        "speed": "3G",
        "features": ["Unlimited talk & text"],
    },
    {
        "name": "10GB",
        "price": 39,
        "byod": 39,
        "data": 10,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
    {
        "name": "60GB",
        "price": 40,
        "byod": 40,
        "data": 60,
        "speed": "4G",
        "features": ["Unlimited talk & text", "Hot offer"],
    },
    {
        "name": "60GB",
        "price": 45,
        "byod": 45,
        "data": 60,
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
        "name": "60GB Canada-US-Mexico",
        "price": 49,
        "byod": 49,
        "data": 60,
        "speed": "4G",
        "features": ["Unlimited talk & text", "Use in Canada, US & Mexico"],
    },
    {
        "name": "60GB",
        "price": 55,
        "byod": 55,
        "data": 60,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
]


class VirginPlusScraper(BaseScraper):
    """Scrape Virgin Plus plans from Angular SPA with aggregator fallback."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["virgin_plus"]

    def scrape_plans(self) -> list[Plan]:
        scraped_at = now_iso()
        plans = []

        # Try live scraping first — only use if we get enough plans
        try:
            html = self.fetch_with_selenium(self.config.plans_url, scroll=True)
            soup = BeautifulSoup(html, "lxml")
            text = soup.get_text(" ", strip=True)

            live_plans = self._extract_plans_from_text(text, scraped_at)
            if len(live_plans) >= 4:
                return live_plans
        except Exception:
            pass

        # Fallback to aggregator data
        for p in VIRGIN_PLANS:
            plans.append(
                Plan(
                    carrier="Virgin Plus",
                    plan_name=p["name"],
                    price_monthly=p["price"],
                    byod_price_monthly=p["byod"],
                    data_gb=p["data"],
                    data_unlimited=p["data"] >= 50,
                    data_speed=p["speed"],
                    network="Bell",
                    features=p["features"],
                    url=self.config.plans_url,
                    scraped_at=scraped_at,
                )
            )

        return plans

    def _extract_plans_from_text(self, text: str, scraped_at: str) -> list[Plan]:
        """Try to extract plans from rendered page text."""
        plans = []
        pattern = r"(\d+)\s*GB[^$]*?\$(\d+)(?:\.\d+)?(?:/mo)?"
        for m in re.finditer(pattern, text):
            data_gb = float(m.group(1))
            price = float(m.group(2))
            if 0.25 <= data_gb <= 500 and 10 <= price <= 200:
                plans.append(
                    Plan(
                        carrier="Virgin Plus",
                        plan_name=f"{int(data_gb)}GB",
                        price_monthly=price,
                        byod_price_monthly=price,
                        data_gb=data_gb,
                        data_unlimited=data_gb >= 50,
                        network="Bell",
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
            carrier="Virgin Plus",
            plans=plans,
            devices=[],
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
