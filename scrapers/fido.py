"""
Fido scraper — Angular 15 SPA, internal API for plans & devices
"""

import json
import re
import time
from bs4 import BeautifulSoup

from models import Plan, Device, CarrierScrape, now_iso
from config import CARRIERS
from scrapers.base import BaseScraper


# Fido plans from aggregator data (fallback, web search verified March 2026)
FIDO_PLANS_FALLBACK = [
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
    """Scrape Fido plans and devices via internal API + fallback."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["fido"]
        self._api_headers = {}

    # ── API helpers ───────────────────────────────────────────────────

    def _init_session(self):
        """Load Fido page to capture API headers and session cookies."""
        driver = self.get_driver()
        driver.get(self.config.plans_url)
        time.sleep(5)

        # Extract API headers from Angular state block
        try:
            state_el = driver.find_element("css selector", "#bfa-rcom-ct-fido-state")
            state_json = json.loads(state_el.get_attribute("textContent"))
            # The state block contains config — extract API key if present
            if isinstance(state_json, dict):
                for key in ["x-rcom-apikey", "apiKey", "api_key"]:
                    if key in state_json:
                        self._api_headers[key] = state_json[key]
        except Exception:
            pass

        # Copy session cookies to requests
        for cookie in driver.get_cookies():
            self.session.cookies.set(cookie["name"], cookie["value"])

        # Set default API headers
        self._api_headers.update(
            {
                "Accept": "application/json",
                "Content-Type": "application/json",
                "Referer": "https://www.fido.ca/phones/",
                "Origin": "https://www.fido.ca",
            }
        )

    def _call_api(self, endpoint: str, params: dict = None) -> dict | list | None:
        """Call a Fido internal API endpoint."""
        url = f"https://www.fido.ca{endpoint}"
        try:
            resp = self.session.get(
                url, headers=self._api_headers, params=params, timeout=15
            )
            if resp.status_code == 200:
                return resp.json()
        except Exception:
            pass
        return None

    # ── Plans ─────────────────────────────────────────────────────────

    def scrape_plans(self) -> list[Plan]:
        scraped_at = now_iso()

        # Try internal API first
        try:
            self._init_session()

            # Try multiple API endpoints for plans
            for endpoint in [
                "/api/catalogds/v1/productOffering/plans",
                "/api/catalogds/v1/local/plans",
                "/api/catalogds/v1/remote/plans",
            ]:
                data = self._call_api(endpoint)
                if data:
                    plans = self._parse_api_plans(data, scraped_at)
                    if len(plans) >= 3:
                        return plans
        except Exception:
            pass

        # Try DOM extraction with extended wait
        try:
            html = self.fetch_with_selenium(self.config.plans_url, scroll=True)
            soup = BeautifulSoup(html, "lxml")
            text = soup.get_text(" ", strip=True)
            live_plans = self._extract_plans_from_text(text, scraped_at)
            if live_plans:
                return live_plans
        except Exception:
            pass

        # Fallback to aggregator data
        return self._build_fallback_plans(scraped_at)

    def _parse_api_plans(self, data, scraped_at: str) -> list[Plan]:
        """Parse plans from Fido API JSON response."""
        plans = []
        items = (
            data
            if isinstance(data, list)
            else data.get("items", data.get("products", data.get("plans", [])))
        )
        if not isinstance(items, list):
            return plans

        for item in items:
            try:
                name = item.get("name", item.get("displayName", item.get("title", "")))
                if not name:
                    continue

                # Price extraction from API response
                price = 0.0
                byod_price = None
                pricing = item.get("pricing", item.get("price", {}))
                if isinstance(pricing, dict):
                    price = float(pricing.get("monthly", pricing.get("amount", 0)))
                    byod_price = pricing.get("byodPrice", pricing.get("byod"))
                    if byod_price is not None:
                        byod_price = float(byod_price)
                elif isinstance(pricing, (int, float)):
                    price = float(pricing)

                # Data from API
                data_gb = None
                data_unlimited = False
                data_info = item.get("data", item.get("dataAllowance", {}))
                if isinstance(data_info, dict):
                    data_gb = data_info.get("amount")
                    data_unlimited = data_info.get("unlimited", False)
                elif isinstance(data_info, str):
                    dm = re.search(r"(\d+)\s*GB", data_info)
                    if dm:
                        data_gb = float(dm.group(1))
                elif isinstance(data_info, (int, float)):
                    data_gb = float(data_info)

                # Speed
                speed = item.get("speed", item.get("networkType", ""))
                if isinstance(speed, str) and speed:
                    speed = speed.upper()

                # Features
                features = item.get("features", item.get("inclusions", []))
                if not isinstance(features, list):
                    features = []

                plans.append(
                    Plan(
                        carrier="Fido",
                        plan_name=name,
                        price_monthly=price,
                        byod_price_monthly=byod_price,
                        data_gb=data_gb,
                        data_unlimited=data_unlimited
                        or (data_gb is not None and data_gb >= 50),
                        data_speed=speed or "",
                        network="Rogers",
                        features=features,
                        url=self.config.plans_url,
                        scraped_at=scraped_at,
                    )
                )
            except Exception:
                continue

        return plans

    def _extract_plans_from_text(self, text: str, scraped_at: str) -> list[Plan]:
        """Extract plans from rendered page text."""
        plans = []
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

    def _build_fallback_plans(self, scraped_at: str) -> list[Plan]:
        """Build plans from hardcoded aggregator data."""
        plans = []
        for p in FIDO_PLANS_FALLBACK:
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

    # ── Devices ───────────────────────────────────────────────────────

    def scrape_devices(self) -> list[Device]:
        """Scrape Fido devices via internal API."""
        scraped_at = now_iso()

        try:
            if not self._api_headers:
                self._init_session()

            # Try internal device catalog API
            for endpoint in [
                "/api/catalogds/v1/productOffering/devices",
                "/api/catalogds/v1/devices",
            ]:
                data = self._call_api(endpoint)
                if data:
                    devices = self._parse_api_devices(data, scraped_at)
                    if devices:
                        return devices
        except Exception:
            pass

        # Fallback: try DOM scraping with Selenium
        return self._scrape_devices_dom(scraped_at)

    def _parse_api_devices(self, data, scraped_at: str) -> list[Device]:
        """Parse devices from Fido API JSON response."""
        devices = []
        items = (
            data
            if isinstance(data, list)
            else data.get("items", data.get("products", data.get("devices", [])))
        )
        if not isinstance(items, list):
            return devices

        for item in items:
            try:
                name = item.get("name", item.get("displayName", item.get("title", "")))
                if not name:
                    continue

                brand = item.get("brand", item.get("manufacturer", ""))
                if not brand:
                    brand = self._extract_brand(name)

                # Pricing
                price_monthly = None
                price_total = None
                pricing = item.get("pricing", item.get("price", {}))
                if isinstance(pricing, dict):
                    monthly = pricing.get("monthly", pricing.get("monthlyPayment"))
                    if monthly is not None:
                        price_monthly = float(monthly)
                    total = pricing.get(
                        "total", pricing.get("fullPrice", pricing.get("outrightPrice"))
                    )
                    if total is not None:
                        price_total = float(total)
                elif isinstance(pricing, (int, float)):
                    price_total = float(pricing)

                # Storage
                storage = item.get("storage", item.get("capacity", ""))
                if storage and not str(storage).endswith("GB"):
                    storage = f"{storage}GB"

                # Plan price variations
                plan_prices = {}
                plans_data = item.get(
                    "planPrices", item.get("pricingOptions", item.get("plans", []))
                )
                if isinstance(plans_data, dict):
                    for plan_name, price in plans_data.items():
                        try:
                            plan_prices[str(plan_name)] = float(price)
                        except (ValueError, TypeError):
                            pass
                elif isinstance(plans_data, list):
                    for plan_option in plans_data:
                        if isinstance(plan_option, dict):
                            pn = plan_option.get(
                                "planName", plan_option.get("name", "")
                            )
                            pp = plan_option.get(
                                "price", plan_option.get("monthlyPrice")
                            )
                            if pn and pp is not None:
                                plan_prices[pn] = float(pp)

                # Detail URL
                detail_url = item.get(
                    "url", item.get("detailUrl", item.get("link", ""))
                )
                if detail_url and not detail_url.startswith("http"):
                    detail_url = f"https://www.fido.ca{detail_url}"

                devices.append(
                    Device(
                        name=name,
                        brand=brand,
                        price_monthly=price_monthly,
                        price_total=price_total,
                        storage=str(storage) if storage else None,
                        plan_prices=plan_prices if plan_prices else None,
                        url=detail_url,
                    )
                )
            except Exception:
                continue

        return devices

    def _scrape_devices_dom(self, scraped_at: str) -> list[Device]:
        """Fallback: scrape devices from DOM with Selenium."""
        try:
            html = self.fetch_with_selenium(self.config.devices_url, scroll=True)
            soup = BeautifulSoup(html, "lxml")
            devices = []

            # Fido Angular 15 — look for ds-* design system components
            for selector in [
                "ds-card",
                "[class*='device-card']",
                "[class*='product-card']",
                "rci-device-tile",
                "[class*='device-tile']",
                "[class*='product-tile']",
            ]:
                cards = soup.select(selector)
                if len(cards) >= 2:
                    for card in cards:
                        try:
                            name_el = card.select_one(
                                "h3, h2, h4, [class*='title'], [class*='name']"
                            )
                            if not name_el:
                                continue
                            name = name_el.get_text(strip=True)
                            if not name or len(name) > 80:
                                continue

                            card_text = card.get_text(" ", strip=True)
                            price_match = re.search(
                                r"\$(\d+(?:\.\d+)?)\s*/?\s*mo", card_text
                            )
                            price_monthly = (
                                float(price_match.group(1)) if price_match else None
                            )

                            total_match = re.search(
                                r"\$(\d{3,5}(?:\.\d{2})?)", card_text
                            )
                            price_total = (
                                float(total_match.group(1)) if total_match else None
                            )

                            devices.append(
                                Device(
                                    name=name,
                                    brand=self._extract_brand(name),
                                    price_monthly=price_monthly,
                                    price_total=price_total,
                                )
                            )
                        except Exception:
                            continue
                    break

            return devices
        except Exception:
            return []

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
            carrier="Fido",
            plans=plans,
            devices=devices,
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
