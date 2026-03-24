"""
Bell scraper — Selenium + BeautifulSoup (JS-rendered plans)
"""

import re
from bs4 import BeautifulSoup

from models import Plan, Device, CarrierScrape, now_iso
from config import CARRIERS
from scrapers.base import BaseScraper


class BellScraper(BaseScraper):
    """Scrape Bell plans using Selenium (JS-rendered page)."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["bell"]

    def scrape_plans(self) -> list[Plan]:
        html = self.fetch_with_selenium(self.config.plans_url, scroll=True)
        soup = BeautifulSoup(html, "lxml")
        plans = []
        scraped_at = now_iso()

        # Bell uses 'g-card-plan' class for plan cards (JS-rendered)
        cards = soup.find_all("div", class_=re.compile(r"g-card-plan"))

        for card in cards:
            try:
                plan = self._parse_plan_card(card, scraped_at)
                if plan:
                    plans.append(plan)
            except Exception:
                continue

        return plans

    def _parse_plan_card(self, card, scraped_at: str) -> Plan | None:
        name_el = card.select_one("h3")
        if not name_el:
            return None
        plan_name = name_el.get_text(strip=True)

        # BYOD price — look for .big-price elements
        price = None
        big_prices = card.select(".big-price")
        if big_prices:
            price = self._parse_price_text(big_prices[0].get_text(strip=True))

        # Full price with streaming bundle
        full_price_el = card.select_one(".rsx-price-brs-current")
        full_price = None
        if full_price_el:
            full_price = self._parse_price_text(full_price_el.get_text(strip=True))

        # Multi-line pricing (lines 1-4)
        multi_line = {}
        for i, bp in enumerate(big_prices):
            p = self._parse_price_text(bp.get_text(strip=True))
            if p is not None and i < 4:
                multi_line[f"line_{i + 1}"] = p

        # Features
        feature_els = card.select(".g-card-plan__feature")
        features = [
            f.get_text(strip=True) for f in feature_els if f.get_text(strip=True)
        ]

        # Data amount
        data_gb = self._extract_data(features)

        return Plan(
            carrier="Bell",
            plan_name=plan_name,
            price_monthly=full_price or price or 0.0,
            byod_price_monthly=price,
            data_gb=data_gb,
            data_unlimited=data_gb is not None and data_gb >= 100,
            network="Bell",
            features=features,
            multi_line_pricing=multi_line if len(multi_line) > 1 else None,
            url=self.config.plans_url,
            scraped_at=scraped_at,
        )

    def _parse_price_text(self, text: str) -> float | None:
        match = re.search(r"\$(\d+(?:\.\d+)?)", text)
        if match:
            return float(match.group(1))
        return None

    def _extract_data(self, features: list[str]) -> float | None:
        for feat in features:
            match = re.search(r"(\d+)\s*GB", feat, re.IGNORECASE)
            if match:
                return float(match.group(1))
        return None

    def scrape(self) -> CarrierScrape:
        errors = []
        plans = []

        try:
            plans = self.scrape_plans()
        except Exception as e:
            errors.append(f"Plans scrape failed: {e}")

        return CarrierScrape(
            carrier="Bell",
            plans=plans,
            devices=[],
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
