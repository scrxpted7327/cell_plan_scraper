"""
Virgin Plus scraper — AngularJS 1.x SPA with enhanced Selenium + fallback
"""

import json
import re
import time
from bs4 import BeautifulSoup

from models import Plan, Device, CarrierScrape, now_iso
from config import CARRIERS, SELENIUM_WAIT_TIMEOUT
from scrapers.base import BaseScraper


# Virgin Plus plans from aggregator data (fallback, web search verified March 2026)
VIRGIN_PLANS_FALLBACK = [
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
        "name": "60GB Hot Offer",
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
        "name": "60GB Standard",
        "price": 55,
        "byod": 55,
        "data": 60,
        "speed": "4G",
        "features": ["Unlimited talk & text"],
    },
]


class VirginPlusScraper(BaseScraper):
    """Scrape Virgin Plus plans and devices — AngularJS 1.x SPA."""

    def __init__(self):
        super().__init__()
        self.config = CARRIERS["virgin_plus"]

    # ── AngularJS helpers ─────────────────────────────────────────────

    def _wait_for_angular(self, driver, timeout: int = 10):
        """Wait for AngularJS 1.x digest cycle to complete."""
        try:
            driver.execute_async_script("""
                var callback = arguments[arguments.length - 1];
                var el = document.querySelector('[ng-app]');
                if (el) {
                    try {
                        var $injector = angular.element(el).injector();
                        var $rootScope = $injector.get('$rootScope');
                        var $http = $injector.get('$http');
                        var check = function() {
                            if ($rootScope.$$phase === '$apply' || $rootScope.$$phase === '$digest') {
                                setTimeout(check, 100);
                            } else if ($http.pendingRequests.length > 0) {
                                setTimeout(check, 100);
                            } else {
                                callback(true);
                            }
                        };
                        check();
                    } catch(e) {
                        callback(true);
                    }
                } else {
                    callback(true);
                }
            """)
        except Exception:
            time.sleep(timeout)

    def _extract_angular_scope(self, driver) -> dict:
        """Try to extract data from AngularJS $scope."""
        try:
            data = driver.execute_script("""
                try {
                    var el = document.querySelector('[ng-app]');
                    if (!el) return null;
                    var scope = angular.element(el).scope();
                    if (!scope) return null;
                    // Try common scope properties for device/plan lists
                    var result = {};
                    for (var key in scope) {
                        if (key.startsWith('$')) continue;
                        var val = scope[key];
                        if (Array.isArray(val) && val.length > 0) {
                            result[key] = JSON.parse(JSON.stringify(val.slice(0, 50)));
                        } else if (typeof val === 'object' && val !== null && !Array.isArray(val)) {
                            // Check nested arrays
                            for (var subKey in val) {
                                if (Array.isArray(val[subKey]) && val[subKey].length > 0) {
                                    result[key + '.' + subKey] = JSON.parse(JSON.stringify(val[subKey].slice(0, 50)));
                                }
                            }
                        }
                    }
                    return result;
                } catch(e) {
                    return null;
                }
            """)
            return data or {}
        except Exception:
            return {}

    # ── Plans ─────────────────────────────────────────────────────────

    def scrape_plans(self) -> list[Plan]:
        scraped_at = now_iso()

        # Try Selenium with AngularJS scope extraction first
        try:
            plans = self._scrape_plans_live(scraped_at)
            if len(plans) >= 4:
                return plans
        except Exception:
            pass

        # Try DOM text extraction
        try:
            plans = self._scrape_plans_dom(scraped_at)
            if len(plans) >= 4:
                return plans
        except Exception:
            pass

        # Fallback to aggregator data
        return self._build_fallback_plans(scraped_at)

    def _scrape_plans_live(self, scraped_at: str) -> list[Plan]:
        """Try extracting plans from AngularJS $scope."""
        driver = self.get_driver()
        driver.get(self.config.plans_url)
        time.sleep(8)
        self._wait_for_angular(driver, timeout=8)

        scope_data = self._extract_angular_scope(driver)
        if not scope_data:
            return []

        plans = []
        # Look for plan arrays in scope
        for key, items in scope_data.items():
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                try:
                    name = item.get(
                        "name", item.get("displayName", item.get("planName", ""))
                    )
                    if not name:
                        continue

                    price = 0.0
                    byod_price = None
                    for price_key in [
                        "price",
                        "monthlyPrice",
                        "priceMonthly",
                        "amount",
                    ]:
                        if price_key in item:
                            val = item[price_key]
                            if isinstance(val, dict):
                                price = float(val.get("amount", val.get("monthly", 0)))
                            elif isinstance(val, (int, float)):
                                price = float(val)
                            break

                    data_gb = None
                    data_unlimited = False
                    for data_key in ["data", "dataAllowance", "dataGB"]:
                        if data_key in item:
                            val = item[data_key]
                            if isinstance(val, dict):
                                data_gb = val.get("amount")
                                data_unlimited = val.get("unlimited", False)
                            elif isinstance(val, (int, float)):
                                data_gb = float(val)
                            elif isinstance(val, str):
                                dm = re.search(r"(\d+)\s*GB", val)
                                if dm:
                                    data_gb = float(dm.group(1))
                            break

                    features = item.get("features", item.get("inclusions", []))
                    if not isinstance(features, list):
                        features = []

                    plans.append(
                        Plan(
                            carrier="Virgin Plus",
                            plan_name=name,
                            price_monthly=price,
                            byod_price_monthly=byod_price,
                            data_gb=data_gb,
                            data_unlimited=data_unlimited
                            or (data_gb is not None and data_gb >= 50),
                            data_speed=item.get("speed", item.get("networkType", "")),
                            network="Bell",
                            features=features,
                            url=self.config.plans_url,
                            scraped_at=scraped_at,
                        )
                    )
                except Exception:
                    continue

            if len(plans) >= 4:
                return plans

        return plans

    def _scrape_plans_dom(self, scraped_at: str) -> list[Plan]:
        """Extract plans from DOM text."""
        html = self.fetch_with_selenium(self.config.plans_url, scroll=True)
        soup = BeautifulSoup(html, "lxml")
        text = soup.get_text(" ", strip=True)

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

    def _build_fallback_plans(self, scraped_at: str) -> list[Plan]:
        """Build plans from hardcoded aggregator data."""
        plans = []
        for p in VIRGIN_PLANS_FALLBACK:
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

    # ── Devices ───────────────────────────────────────────────────────

    def scrape_devices(self) -> list[Device]:
        """Scrape Virgin Plus devices — AngularJS 1.x SPA."""
        scraped_at = now_iso()

        try:
            driver = self.get_driver()
            driver.get(self.config.devices_url)

            # Extended wait for AngularJS
            time.sleep(10)
            self._wait_for_angular(driver, timeout=10)

            # Aggressive scrolling to trigger lazy loading
            for i in range(10):
                driver.execute_script(f"window.scrollTo(0, {(i + 1) * 500});")
                time.sleep(1)
            driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(2)

            # Second AngularJS wait
            self._wait_for_angular(driver, timeout=5)

            # Try AngularJS scope extraction first
            scope_data = self._extract_angular_scope(driver)
            devices = self._parse_scope_devices(scope_data, scraped_at)
            if devices:
                return devices

            # Fallback to DOM extraction
            html = driver.page_source
            soup = BeautifulSoup(html, "lxml")
            return self._parse_dom_devices(soup, scraped_at)

        except Exception:
            return []

    def _parse_scope_devices(self, scope_data: dict, scraped_at: str) -> list[Device]:
        """Parse devices from AngularJS scope data."""
        devices = []
        for key, items in scope_data.items():
            if not isinstance(items, list):
                continue
            # Look for device-like arrays (items with name and price fields)
            device_candidates = []
            for item in items:
                if isinstance(item, dict) and any(
                    k in item for k in ["name", "displayName", "deviceName", "title"]
                ):
                    device_candidates.append(item)

            if len(device_candidates) >= 2:
                for item in device_candidates:
                    try:
                        name = item.get(
                            "name",
                            item.get(
                                "displayName",
                                item.get("deviceName", item.get("title", "")),
                            ),
                        )
                        if not name:
                            continue

                        brand = item.get("brand", item.get("manufacturer", ""))
                        if not brand:
                            brand = self._extract_brand(name)

                        price_monthly = None
                        price_total = None
                        pricing = item.get("pricing", item.get("price", {}))
                        if isinstance(pricing, dict):
                            monthly = pricing.get(
                                "monthly", pricing.get("monthlyPayment")
                            )
                            if monthly is not None:
                                price_monthly = float(monthly)
                            total = pricing.get(
                                "total",
                                pricing.get("fullPrice", pricing.get("outrightPrice")),
                            )
                            if total is not None:
                                price_total = float(total)
                        elif isinstance(pricing, (int, float)):
                            price_total = float(pricing)

                        storage = item.get("storage", item.get("capacity", ""))

                        detail_url = item.get(
                            "url", item.get("link", item.get("detailUrl", ""))
                        )
                        if detail_url and not detail_url.startswith("http"):
                            detail_url = f"https://www.virginplus.ca{detail_url}"

                        # Plan price variations
                        plan_prices = {}
                        plans_data = item.get(
                            "planPrices",
                            item.get("plans", item.get("pricingOptions", [])),
                        )
                        if isinstance(plans_data, dict):
                            for pn, pp in plans_data.items():
                                try:
                                    plan_prices[str(pn)] = float(pp)
                                except (ValueError, TypeError):
                                    pass
                        elif isinstance(plans_data, list):
                            for po in plans_data:
                                if isinstance(po, dict):
                                    pn = po.get("planName", po.get("name", ""))
                                    pp = po.get("price", po.get("monthlyPrice"))
                                    if pn and pp is not None:
                                        plan_prices[pn] = float(pp)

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

                if devices:
                    return devices

        return devices

    def _parse_dom_devices(self, soup: BeautifulSoup, scraped_at: str) -> list[Device]:
        """Parse devices from DOM."""
        devices = []

        # Try multiple selectors
        for selector in [
            "[ng-repeat*='device']",
            "[ng-repeat*='product']",
            "[ng-repeat*='item']",
            "[class*='device-card']",
            "[class*='product-card']",
            "[class*='device-tile']",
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

                        total_match = re.search(r"\$(\d{3,5}(?:\.\d{2})?)", card_text)
                        price_total = (
                            float(total_match.group(1)) if total_match else None
                        )

                        link = card.select_one(
                            "a[href*='phone-details'], a[href*='device']"
                        )
                        detail_url = ""
                        if link:
                            href = link.get("href", "")
                            if href.startswith("/"):
                                detail_url = "https://www.virginplus.ca" + href
                            elif href.startswith("http"):
                                detail_url = href

                        devices.append(
                            Device(
                                name=name,
                                brand=self._extract_brand(name),
                                price_monthly=price_monthly,
                                price_total=price_total,
                                url=detail_url,
                            )
                        )
                    except Exception:
                        continue
                break

        return devices

    def _extract_brand(self, name: str) -> str:
        brands = [
            "Samsung",
            "Apple",
            "iPhone",
            "Google",
            "Pixel",
            "Motorola",
            "TCL",
            "Ahlo",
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
            carrier="Virgin Plus",
            plans=plans,
            devices=devices,
            scraped_at=now_iso(),
            source_url=self.config.plans_url,
            errors=errors,
        )
