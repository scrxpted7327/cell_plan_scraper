"""
Telus scraper — Selenium + stealth (403 bypass)
"""

import re
from bs4 import BeautifulSoup

from models import Plan, CarrierScrape, now_iso
from config import CARRIERS
from scrapers.base import BaseScraper


class TelusScraper(BaseScraper):
    """Scrape Telus plans using headless Chrome with stealth."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["telus"]

    def scrape_plans(self) -> list[Plan]:
        html = self.fetch_with_selenium(self.config.plans_url, scroll=True)
        soup = BeautifulSoup(html, "lxml")
        scraped_at = now_iso()
        plans = []

        text = soup.get_text(" ", strip=True)

        # Telus 5G+ Complete plans — ordered by specificity (longest name first)
        plan_defs = [
            (
                "5G+ Complete - Unlimited",
                r"5G\+ Complete - Unlimited \$\s*(\d+)\s*\$\s*(\d+)\s*/mo\.\s*(?:Unlimited|(\d+)\s*GB)",
                True,
            ),
            (
                "5G+ Complete - Explore",
                r"5G\+ Complete - Explore \$\s*(\d+)\s*\$\s*(\d+)\s*/mo\.\s*(\d+)\s*GB",
                False,
            ),
            (
                "5G+ Complete - Canada-US",
                r"5G\+ Complete - Canada-US \$\s*(\d+)\s*\$\s*(\d+)\s*/mo\.\s*(\d+)\s*GB",
                False,
            ),
            (
                "5G+ Complete",
                r"5G\+ Complete \$\s*(\d+)\s*\$\s*(\d+)\s*/mo\.\s*(\d+)\s*GB",
                False,
            ),
        ]

        seen = set()
        for name, pattern, is_unlimited in plan_defs:
            if name in seen:
                continue
            m = re.search(pattern, text)
            if m:
                seen.add(name)
                price = float(m.group(1))
                byod_price = float(m.group(2))
                data_str = m.group(3)

                if is_unlimited or not data_str:
                    data_gb = None
                    data_unlimited = True
                else:
                    data_gb = float(data_str)
                    data_unlimited = False

                plans.append(
                    Plan(
                        carrier="Telus",
                        plan_name=name,
                        price_monthly=price,
                        byod_price_monthly=byod_price,
                        data_gb=data_gb,
                        data_unlimited=data_unlimited,
                        network="Telus",
                        features=[
                            "5-Year Rate Plan Price Lock",
                            "Easy Roam from $5/day",
                        ],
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
            carrier="Telus",
            plans=plans,
            devices=[],
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
