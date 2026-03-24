"""
Telus scraper — Selenium + stealth (403 bypass) for plans & devices
"""

import re
import time
from bs4 import BeautifulSoup
from selenium.webdriver.support.ui import WebDriverWait

from models import Plan, Device, CarrierScrape, now_iso
from config import CARRIERS, SELENIUM_WAIT_TIMEOUT
from scrapers.base import BaseScraper


class TelusScraper(BaseScraper):
    """Scrape Telus plans and devices using headless Chrome with stealth."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["telus"]

    # ── Plans ─────────────────────────────────────────────────────────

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

    # ── Devices ───────────────────────────────────────────────────────

    def scrape_devices(self) -> list[Device]:
        """Scrape Telus devices — React SSR with Akamai WAF, needs stealth Selenium."""
        scraped_at = now_iso()

        try:
            driver = self.get_driver()
            driver.get(self.config.devices_url)

            WebDriverWait(driver, SELENIUM_WAIT_TIMEOUT).until(
                lambda d: len(d.page_source) > 2000
            )

            # Extended wait for React hydration
            time.sleep(5)

            # Scroll to trigger lazy loading
            for i in range(10):
                driver.execute_script(f"window.scrollTo(0, {(i + 1) * 500});")
                time.sleep(1)
            driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(2)

            html = driver.page_source
            soup = BeautifulSoup(html, "lxml")
            devices = []

            # Try multiple selector strategies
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

    def _find_device_cards(self, soup: BeautifulSoup) -> list:
        """Find device cards using multiple selector strategies."""
        # Strategy 1: TDS design system components (Telus Design System)
        for selector in [
            "[class*='tds-card']",
            "[class*='device-card']",
            "[class*='product-card']",
            "[data-testid*='device']",
            "[data-testid*='product']",
        ]:
            cards = soup.select(selector)
            if len(cards) >= 2:
                return cards

        # Strategy 2: h3/h2 headings with phone brand names
        device_cards = []
        for heading in soup.find_all(["h3", "h2"]):
            text = heading.get_text(strip=True)
            if re.search(
                r"(?:Samsung|iPhone|Galaxy|Google|Pixel|Motorola|TCL|Apple|OnePlus|Nokia)",
                text,
                re.IGNORECASE,
            ):
                parent = heading.find_parent("div")
                if parent and parent not in device_cards:
                    device_cards.append(parent)
        if len(device_cards) >= 2:
            return device_cards

        # Strategy 3: Look for links to device detail pages
        device_links = soup.select(
            "a[href*='/mobility/phones/'], a[href*='/en/mobility/devices/']"
        )
        for link in device_links:
            parent = link.find_parent("div")
            if parent and parent not in device_cards:
                card_text = parent.get_text(" ", strip=True)
                if re.search(r"\$\d+.*(?:/mo|monthly)", card_text, re.IGNORECASE):
                    device_cards.append(parent)
        if len(device_cards) >= 2:
            return device_cards

        return []

    def _parse_device_card(self, card, scraped_at: str) -> Device | None:
        """Parse a device card into a Device object."""
        # Find name
        name_el = card.select_one("h3, h2, h4, [class*='title'], [class*='name']")
        if not name_el:
            return None
        name = name_el.get_text(strip=True)
        if not name or len(name) > 80:
            return None

        # Skip CTA/nav text that looks like device names
        cta_patterns = [
            r"^upgrade\b",
            r"^compare\b",
            r"^choose\b",
            r"^find\b",
            r"^shop\b",
            r"^view all\b",
            r"^see all\b",
            r"^explore\b",
            r"^learn more\b",
            r"^browse\b",
            r"^discover\b",
        ]
        for pattern in cta_patterns:
            if re.match(pattern, name, re.IGNORECASE):
                return None

        # Name should start with a brand or look like a device name
        if not re.match(
            r"^(Samsung|iPhone|Galaxy|Google|Pixel|Motorola|TCL|Apple|OnePlus|Nokia|Galaxy)",
            name,
            re.IGNORECASE,
        ):
            # Also accept if it looks like "Galaxy S26" or "iPhone 17" pattern
            if not re.match(r"^[A-Z][a-z]+ [A-Z]?\d+", name):
                return None

        brand = self._extract_brand(name)

        card_text = card.get_text(" ", strip=True)

        # Monthly price: "$X/mo" or "$X upfront"
        price_monthly = None
        monthly_match = re.search(r"\$(\d+(?:\.\d+)?)\s*/?\s*mo", card_text)
        if monthly_match:
            price_monthly = float(monthly_match.group(1))

        # Outright price
        price_total = None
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
        link = card.select_one("a[href*='/mobility/'], a[href*='/en/mobility/']")
        if link:
            href = link.get("href", "")
            if href.startswith("/"):
                detail_url = "https://www.telus.com" + href
            elif href.startswith("http"):
                detail_url = href

        # Plan price variations
        plan_prices = {}
        pattern = r"(Easy Payment|Bring-It-Back|Monthly)\s*\$(\d+(?:\.\d+)?)"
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
        brands = [
            "Samsung",
            "Apple",
            "iPhone",
            "Google",
            "Pixel",
            "Motorola",
            "TCL",
            "OnePlus",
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
            carrier="Telus",
            plans=plans,
            devices=devices,
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
