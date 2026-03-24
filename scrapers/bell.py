"""
Bell scraper — Selenium + BeautifulSoup (JS-rendered plans & devices)
"""

import re
import time
from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from models import Plan, Device, CarrierScrape, now_iso
from config import CARRIERS, SELENIUM_WAIT_TIMEOUT
from scrapers.base import BaseScraper


class BellScraper(BaseScraper):
    """Scrape Bell plans and devices using Selenium with multi-strategy selectors."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["bell"]

    # ── Plans ─────────────────────────────────────────────────────────

    def scrape_plans(self) -> list[Plan]:
        html = self.fetch_with_selenium(self.config.plans_url, scroll=True)
        soup = BeautifulSoup(html, "lxml")
        plans = []
        scraped_at = now_iso()

        # Multi-strategy plan card extraction (ordered by reliability)
        cards = self._find_plan_cards(soup)

        for card in cards:
            try:
                plan = self._parse_plan_card(card, scraped_at)
                if plan:
                    plans.append(plan)
            except Exception:
                continue

        return plans

    def _find_plan_cards(self, soup: BeautifulSoup) -> list:
        """Find plan cards using multiple selector strategies."""
        # Strategy 1: data-testid attributes
        cards = soup.select("[data-testid*='plan-card'], [data-testid*='planCard']")
        if len(cards) >= 2:
            return cards

        # Strategy 2: exact class match for g-card-plan
        cards = soup.find_all("div", class_="g-card-plan")
        if len(cards) >= 2:
            return cards

        # Strategy 3: any element with g-card-plan in class string
        cards = soup.find_all("div", class_=re.compile(r"g-card-plan"))
        if len(cards) >= 2:
            return cards

        # Strategy 4: section-based — find h3 elements that look like plan names,
        # then collect their parent containers
        plan_h3s = []
        for h3 in soup.find_all("h3"):
            text = h3.get_text(strip=True)
            # Bell plan names: "Select", "Max", "Ultra", "Essential", "Ultimate", etc.
            if re.match(
                r"^(Select|Max|Ultra|Essential|Ultimate|Plus|Basic|Pro)\b", text
            ):
                parent = h3.find_parent("div")
                if parent:
                    plan_h3s.append(parent)
        if len(plan_h3s) >= 2:
            return plan_h3s

        # Strategy 5: Look for price-containing sections
        sections = []
        for el in soup.find_all(["div", "section", "article"]):
            text = el.get_text(" ", strip=True)
            # Sections that contain both a price and a data amount
            if (
                re.search(r"\$\d+.*(?:GB|data)", text, re.IGNORECASE)
                and len(text) < 500
            ):
                # Only keep if it has a heading-like child
                heading = el.find(["h2", "h3", "h4"])
                if heading:
                    sections.append(el)
        if len(sections) >= 2:
            return sections

        return []

    def _parse_plan_card(self, card, scraped_at: str) -> Plan | None:
        # Try multiple name selectors
        name_el = (
            card.select_one("h3") or card.select_one("h2") or card.select_one("h4")
        )
        if not name_el:
            return None
        plan_name = name_el.get_text(strip=True)
        if not plan_name or len(plan_name) > 60:
            return None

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

        # Fallback: look for any price-like text in the card
        if price is None and full_price is None:
            text = card.get_text(" ", strip=True)
            price_match = re.search(r"\$(\d+(?:\.\d+)?)\s*/?\s*mo", text)
            if price_match:
                price = float(price_match.group(1))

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
        # Fallback: collect li elements
        if not features:
            features = [
                li.get_text(strip=True)
                for li in card.select("li")
                if li.get_text(strip=True)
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

    # ── Devices ───────────────────────────────────────────────────────

    def scrape_devices(self) -> list[Device]:
        """Scrape Bell devices — server-rendered HTML, most reliable of all carriers."""
        scraped_at = now_iso()
        driver = self.get_driver()
        driver.get(self.config.devices_url)

        # Wait for actual device content to render (phone names appear in h3)
        try:
            WebDriverWait(driver, SELENIUM_WAIT_TIMEOUT).until(
                lambda d: d.find_element(
                    "xpath",
                    "//h3[contains(text(),'Samsung') or contains(text(),'iPhone') or contains(text(),'Google')]",
                )
            )
        except Exception:
            pass
        time.sleep(5)

        # Scroll to load lazy content
        for i in range(8):
            driver.execute_script(f"window.scrollTo(0, {(i + 1) * 600});")
            time.sleep(0.8)
        driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(2)

        html = driver.page_source
        soup = BeautifulSoup(html, "lxml")
        devices = []

        # Multi-strategy device card extraction
        device_cards = self._find_device_cards(soup)

        for card in device_cards:
            try:
                device = self._parse_device_card(card, scraped_at)
                if device:
                    devices.append(device)
            except Exception:
                continue

        # Deduplicate by device name (page has brand sections + full listing)
        seen_names = set()
        unique_devices = []
        for d in devices:
            key = d.name.lower().strip()
            if key not in seen_names:
                seen_names.add(key)
                unique_devices.append(d)

        return unique_devices

    def _find_device_cards(self, soup: BeautifulSoup) -> list:
        """Find device cards using multiple selector strategies."""
        # Strategy 1: data-testid attributes
        cards = soup.select(
            "[data-testid*='device-card'], [data-testid*='product-card']"
        )
        if len(cards) >= 2:
            return cards

        # Strategy 2: card-container class (Bell's actual device card wrapper)
        cards = soup.select(".card-container")
        if len(cards) >= 2:
            return cards

        # Strategy 3: common Bell card class patterns
        for selector in [
            ".g-card-plan",
            ".product-card",
            ".device-card",
            "[class*='device'][class*='card']",
            "[class*='product'][class*='tile']",
            "[class*='box-shadow-round']",
        ]:
            cards = soup.select(selector)
            if len(cards) >= 2:
                return cards

        # Strategy 4: h3 headings with phone-like names, walk up to .card-container
        device_card_set = set()
        for h3 in soup.find_all("h3"):
            text = h3.get_text(strip=True)
            if re.search(
                r"(?:Samsung|iPhone|Galaxy|Google|Pixel|Motorola|TCL|OnePlus|Nokia|Apple)",
                text,
                re.IGNORECASE,
            ):
                # Walk up to find the card-container or a reasonable card wrapper
                el = h3
                for _ in range(8):
                    parent = el.find_parent("div")
                    if parent is None:
                        break
                    classes = " ".join(parent.get("class", []))
                    if "card-container" in classes or "box-shadow-round" in classes:
                        device_card_set.add(id(parent))
                        break
                    el = parent
        if device_card_set:
            # Convert back to elements — find them via the collected IDs
            cards = []
            for h3 in soup.find_all("h3"):
                text = h3.get_text(strip=True)
                if re.search(
                    r"(?:Samsung|iPhone|Galaxy|Google|Pixel|Motorola|TCL|OnePlus|Nokia|Apple)",
                    text,
                    re.IGNORECASE,
                ):
                    el = h3
                    for _ in range(8):
                        parent = el.find_parent("div")
                        if parent is None:
                            break
                        classes = " ".join(parent.get("class", []))
                        if "card-container" in classes or "box-shadow-round" in classes:
                            if id(parent) not in [id(c) for c in cards]:
                                cards.append(parent)
                            break
                        el = parent
            if len(cards) >= 2:
                return cards

        # Strategy 5: brand section headers followed by device grids
        brand_sections = []
        for h2 in soup.find_all(["h2", "h3"]):
            text = h2.get_text(strip=True)
            if re.match(
                r"^(Samsung|Apple|Google|Motorola|TCL|OnePlus|Nokia)",
                text,
                re.IGNORECASE,
            ):
                sib = h2.find_next_sibling(["div", "ul", "section"])
                if sib:
                    children = sib.find_all("div", recursive=False)
                    if children:
                        brand_sections.extend(children)
        if len(brand_sections) >= 2:
            return brand_sections

        return []

    def _parse_device_card(self, card, scraped_at: str) -> Device | None:
        """Parse a device card into a Device object."""
        # Find device name
        name_el = (
            card.select_one("h3") or card.select_one("h2") or card.select_one("h4")
        )
        if not name_el:
            return None
        name = name_el.get_text(strip=True)
        if not name or len(name) > 80:
            return None

        # Extract brand from name
        brand = self._extract_brand(name)

        # Find prices — monthly and outright (Bell uses "$ X /mo." with spaces)
        card_text = card.get_text(" ", strip=True)
        price_monthly = None
        price_total = None

        # Monthly: "From $ X /mo." or "$ X/mo" (spaces around $ are common)
        monthly_match = re.search(
            r"(?:From\s+)?\$\s*(\d+(?:\.\d+)?)\s*/?\s*mo", card_text
        )
        if monthly_match:
            price_monthly = float(monthly_match.group(1))

        # Outright: "full price: $ X,XXX.XX" or "$ XXX" or "$X,XXX.XX outright"
        outright_match = re.search(
            r"(?:full price|outright|starting at)[:\s]*\$\s*(\d{2,5}(?:,\d{3})*(?:\.\d{2})?)",
            card_text,
            re.IGNORECASE,
        )
        if outright_match:
            price_total = float(outright_match.group(1).replace(",", ""))

        # Fallback: any price in the card
        if price_monthly is None:
            price_match = re.search(r"\$(\d+(?:\.\d+)?)", card_text)
            if price_match:
                val = float(price_match.group(1))
                if val < 200:
                    price_monthly = val

        # Storage from name
        storage = None
        storage_match = re.search(r"(\d+\s*(?:GB|TB))", name, re.IGNORECASE)
        if storage_match:
            storage = storage_match.group(1).replace(" ", "")

        # Detail page URL
        detail_url = ""
        link = card.select_one(
            "a[href*='Products'], a[href*='products'], a[href*='device']"
        )
        if link:
            href = link.get("href", "")
            if href.startswith("/"):
                detail_url = "https://www.bell.ca" + href
            elif href.startswith("http"):
                detail_url = href

        # Build plan_prices from card text if visible
        plan_prices = self._extract_plan_variations(card_text)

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
            "OnePlus",
            "Nokia",
        ]
        for b in brands:
            if b.lower() in name.lower():
                return "Apple" if b == "iPhone" else b
        return ""

    def _extract_plan_variations(self, text: str) -> dict:
        """Try to extract plan-price variations from card text."""
        variations = {}
        # Look for patterns like "with [plan] $X/mo" or "[plan]: $X/mo"
        pattern = r"(Select|Max|Ultra|Essential|Ultimate|Plus|Basic|Pro)\s*(?:plan)?\s*\$(\d+(?:\.\d+)?)\s*/?\s*mo"
        for m in re.finditer(pattern, text, re.IGNORECASE):
            plan_name = m.group(1)
            price = float(m.group(2))
            variations[plan_name] = price
        return variations

    # ── Detail page device-plan pricing ───────────────────────────────

    def scrape_device_plan_prices(self, device_url: str) -> dict:
        """Navigate to a device detail page and extract pricing for different plans."""
        if not device_url:
            return {}

        try:
            driver = self.get_driver()
            driver.get(device_url)
            WebDriverWait(driver, SELENIUM_WAIT_TIMEOUT).until(
                lambda d: len(d.page_source) > 1000
            )
            time.sleep(2)

            html = driver.page_source
            soup = BeautifulSoup(html, "lxml")
            text = soup.get_text(" ", strip=True)

            variations = {}
            # Look for plan selection tabs/sections with prices
            pattern = r"(Select|Max|Ultra|Essential|Ultimate|Plus|Basic|Pro)\s*(?:plan)?\s*\$(\d+(?:\.\d+)?)\s*/?\s*mo"
            for m in re.finditer(pattern, text, re.IGNORECASE):
                variations[m.group(1)] = float(m.group(2))

            return variations
        except Exception:
            return {}

    # ── Helpers ───────────────────────────────────────────────────────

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
            carrier="Bell",
            plans=plans,
            devices=devices,
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
