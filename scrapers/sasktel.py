"""
SaskTel scraper — requests + BeautifulSoup (plans) + Selenium (devices)
"""

import re
import time
from bs4 import BeautifulSoup
from selenium.webdriver.support.ui import WebDriverWait

from models import Plan, Device, CarrierScrape, now_iso
from config import CARRIERS, SELENIUM_WAIT_TIMEOUT
from scrapers.base import BaseScraper


class SaskTelScraper(BaseScraper):
    """Scrape SaskTel plans and devices — plans via HTTP, devices via Selenium."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["sasktel"]

    # ── Plans ─────────────────────────────────────────────────────────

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
        name_match = re.search(r"(\d+)\s*GB", plan_name, re.IGNORECASE)
        if name_match:
            return float(name_match.group(1))

        name_num = re.search(
            r"(?:VIP|Total|Data|Nationwide)\s+(\d+)", plan_name, re.IGNORECASE
        )
        if name_num:
            val = float(name_num.group(1))
            if val <= 500:
                return val

        for feat in features:
            data_match = re.search(r"(\d+)\s*GB", feat, re.IGNORECASE)
            if data_match:
                return float(data_match.group(1))

        return None

    # ── Devices ───────────────────────────────────────────────────────

    def scrape_devices(self) -> list[Device]:
        """Scrape SaskTel devices — AngularJS 1.x SPA, needs Selenium + AngularJS wait."""
        try:
            driver = self.get_driver()
            driver.get(self.config.devices_url)

            # Wait for page to load
            WebDriverWait(driver, SELENIUM_WAIT_TIMEOUT).until(
                lambda d: len(d.page_source) > 2000
            )

            # Wait for AngularJS digest cycle to complete
            self._wait_for_angular(driver)

            # Scroll to trigger lazy loading
            for i in range(6):
                driver.execute_script(f"window.scrollTo(0, {(i + 1) * 500});")
                time.sleep(1)
            driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(2)

            # Second AngularJS wait after scroll
            self._wait_for_angular(driver)

            html = driver.page_source
            soup = BeautifulSoup(html, "lxml")
            devices = []
            scraped_at = now_iso()

            # Multi-strategy device extraction
            device_cards = self._find_device_cards(soup)

            for card in device_cards:
                try:
                    device = self._parse_device_card(card, scraped_at)
                    if device:
                        devices.append(device)
                except Exception:
                    continue

            return devices
        except Exception:
            return []

    def _wait_for_angular(self, driver, timeout: int = 10):
        """Wait for AngularJS 1.x digest cycle to complete."""
        try:
            driver.execute_async_script("""
                var callback = arguments[arguments.length - 1];
                var el = document.querySelector('[ng-app]');
                if (el) {
                    var $injector = angular.element(el).injector();
                    var $rootScope = $injector.get('$rootScope');
                    if ($rootScope.$$phase === '$apply' || $rootScope.$$phase === '$digest') {
                        $rootScope.$evalAsync(function() { callback(true); });
                    } else {
                        callback(true);
                    }
                } else {
                    callback(true);
                }
            """)
        except Exception:
            # AngularJS not loaded or timed out — just wait
            time.sleep(timeout)

    def _find_device_cards(self, soup: BeautifulSoup) -> list:
        """Find device cards in SaskTel's AngularJS-rendered page."""
        # Strategy 1: product-tile (same component as plans)
        cards = soup.select(".product-tile--col")
        if len(cards) >= 2:
            return cards

        # Strategy 2: any product tile variant
        for selector in [
            ".product-tile",
            "[class*='product-tile']",
            ".browse-app__product",
            "[class*='browse-app'] [class*='product']",
        ]:
            cards = soup.select(selector)
            if len(cards) >= 2:
                return cards

        # Strategy 3: device cards via AngularJS data attributes
        cards = soup.select(
            "[ng-repeat*='device'], [ng-repeat*='product'], [ng-repeat*='item']"
        )
        if len(cards) >= 2:
            return cards

        # Strategy 4: h3/h4 headings with phone-like names
        device_cards = []
        for heading in soup.find_all(["h3", "h4", "h2"]):
            text = heading.get_text(strip=True)
            if re.search(
                r"(?:Samsung|iPhone|Galaxy|Google|Pixel|Motorola|TCL|Apple|Flip|iPhone)",
                text,
                re.IGNORECASE,
            ):
                parent = heading.find_parent("div")
                if parent:
                    device_cards.append(parent)
        if len(device_cards) >= 2:
            return device_cards

        return []

    def _parse_device_card(self, card, scraped_at: str) -> Device | None:
        """Parse a device card into a Device object."""
        # Find name
        name_el = card.select_one(".product-tile__title, h3, h4, h2")
        if not name_el:
            return None
        name = name_el.get_text(strip=True)
        if not name or len(name) > 80:
            return None

        brand = self._extract_brand(name)

        # Prices
        card_text = card.get_text(" ", strip=True)
        price_monthly = None
        price_total = None

        # Monthly financing
        monthly_match = re.search(r"(?:From\s+)?\$(\d+(?:\.\d+)?)\s*/?\s*mo", card_text)
        if monthly_match:
            price_monthly = float(monthly_match.group(1))

        # Outright / total price
        outright_match = re.search(
            r"(?:full price|outright|starting at)[:\s]*\$(\d{2,5}(?:\.\d{2})?)",
            card_text,
            re.IGNORECASE,
        )
        if outright_match:
            price_total = float(outright_match.group(1))

        # Storage
        storage = None
        storage_match = re.search(r"(\d+\s*(?:GB|TB))", name, re.IGNORECASE)
        if storage_match:
            storage = storage_match.group(1).replace(" ", "")

        # Detail URL
        detail_url = ""
        link = card.select_one("a[href*='product-detail'], a[href*='Phones']")
        if link:
            href = link.get("href", "")
            if href.startswith("/"):
                detail_url = "https://www.sasktel.com" + href
            elif href.startswith("http"):
                detail_url = href

        # Plan price variations from card text
        plan_prices = {}
        price_patterns = [
            r"(Plus Pricing|SmartReturn|Monthly)\s*\$(\d+(?:\.\d+)?)",
            r"(24-month|36-month)\s*\$(\d+(?:\.\d+)?)",
        ]
        for pattern in price_patterns:
            for m in re.finditer(pattern, card_text, re.IGNORECASE):
                plan_prices[m.group(1)] = float(m.group(2))

        return Device(
            name=name,
            brand=brand,
            price_monthly=price_monthly,
            price_total=price_total,
            storage=storage,
            plan_prices=plan_prices if plan_prices else None,
            url=detail_url,
        )

    def _extract_brand(self, name: str) -> str:
        """Extract brand from device name."""
        brands = [
            "Samsung",
            "Apple",
            "iPhone",
            "Google",
            "Pixel",
            "Motorola",
            "TCL",
            "Nokia",
        ]
        for b in brands:
            if b.lower() in name.lower():
                return "Apple" if b == "iPhone" else b
        return ""

    # ── Main scrape ───────────────────────────────────────────────────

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
