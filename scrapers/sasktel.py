"""
SaskTel scraper — requests + BeautifulSoup
"""

import re
from models import Plan, Device, CarrierScrape, now_iso
from config import CARRIERS
from scrapers.base import BaseScraper


class SaskTelScraper(BaseScraper):
    """Scrape SaskTel plans and devices from server-rendered HTML."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["sasktel"]

    def scrape_plans(self) -> list[Plan]:
        html = self.fetch_html(self.config.plans_url)
        soup = self.parse_html(html)
        plans = []
        scraped_at = now_iso()

        cards = soup.select(".product-tile--col")

        for card in cards:
            try:
                plan = self._parse_plan_card(card, scraped_at)
                if plan:
                    plans.append(plan)
            except Exception:
                continue

        return plans

    def _parse_price(self, card, dollars_sel: str, cents_sel: str) -> float | None:
        """Parse price from separate dollars/cents elements."""
        dollars_el = card.select_one(dollars_sel)
        cents_el = card.select_one(cents_sel)
        if not dollars_el:
            return None
        dollars = dollars_el.get_text(strip=True).replace(",", "")
        cents = cents_el.get_text(strip=True) if cents_el else ".0"
        # Clean cents (e.g., "00" -> ".00", ".0" -> ".0")
        cents = re.sub(r"[^0-9.]", "", cents)
        if not cents.startswith("."):
            cents = "." + cents if cents else ".0"
        try:
            return float(dollars + cents)
        except ValueError:
            return None

    def _parse_plan_card(self, card, scraped_at: str) -> Plan | None:
        title_el = card.select_one(".product-tile__title")
        if not title_el:
            return None

        plan_name = title_el.get_text(strip=True)

        # Two price formats:
        # 1. Duo-price: monthly + BYOD
        # 2. Single price: just one price (simple plans)

        price = self._parse_price(card, ".duo-price__dollars", ".duo-price__cents")
        byod_price = self._parse_price(
            card, ".duo-price__alt-dollars", ".duo-price__alt-cents"
        )

        if price is None:
            # Fallback to single price format
            price = self._parse_price(
                card,
                ".currency-large-fragment__dollar",
                ".currency-large-fragment__cents--with-frequency",
            )

        # Features
        feature_els = card.select("li")
        features = [
            li.get_text(strip=True) for li in feature_els if li.get_text(strip=True)
        ]

        # Data amount
        data_gb = self._extract_data(plan_name, features)
        data_unlimited = data_gb is not None and data_gb >= 50

        # Annual pricing (e.g., Safety Plan)
        is_annual = (
            "per year" in card.get_text(" ", strip=True).lower()
            or "/yr" in card.get_text(" ", strip=True).lower()
        )

        return Plan(
            carrier="SaskTel",
            plan_name=plan_name,
            price_monthly=price or 0.0,
            byod_price_monthly=byod_price,
            data_gb=data_gb,
            data_unlimited=data_unlimited,
            network="SaskTel",
            features=features,
            promo_info="annual" if is_annual else None,
            url=self.config.plans_url,
            scraped_at=scraped_at,
        )

    def _extract_data(self, plan_name: str, features: list[str]) -> float | None:
        """Extract data GB from plan name or features."""
        # Check plan name (e.g., "VIP 70" -> 70GB, "Data 15" -> 15GB)
        name_match = re.search(r"(\d+)\s*GB", plan_name, re.IGNORECASE)
        if name_match:
            return float(name_match.group(1))

        # Check for number in name that maps to GB
        name_num = re.search(
            r"(?:VIP|Total|Data|Nationwide)\s+(\d+)", plan_name, re.IGNORECASE
        )
        if name_num:
            val = float(name_num.group(1))
            # VIP 70 means 70GB, Data 15 means 15GB
            if val <= 500:
                return val

        # Check features for data amount
        for feat in features:
            data_match = re.search(r"(\d+)\s*GB", feat, re.IGNORECASE)
            if data_match:
                return float(data_match.group(1))

        return None

    def scrape_devices(self) -> list[Device]:
        """SaskTel devices page requires JS rendering — use Selenium fallback."""
        try:
            html = self.fetch_with_selenium(self.config.devices_url)
            soup = self.parse_html(html)
            devices = []

            tiles = soup.select(".product-tile--col, .product-tile, [class*='product']")
            for tile in tiles:
                name_el = tile.select_one(".product-tile__title, h3, h4")
                if name_el and name_el.get_text(strip=True):
                    devices.append(Device(name=name_el.get_text(strip=True)))

            return devices
        except Exception:
            return []

    def scrape(self) -> CarrierScrape:
        errors = []
        plans = []
        devices = []

        try:
            plans = self.scrape_plans()
        except Exception as e:
            errors.append(f"Plans scrape failed: {e}")

        try:
            devices = self.scrape_devices()
        except Exception as e:
            errors.append(f"Devices scrape failed: {e}")

        return CarrierScrape(
            carrier="SaskTel",
            plans=plans,
            devices=devices,
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
