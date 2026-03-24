"""
Configuration — URLs, selectors, and carrier metadata for Saskatchewan cell plan scraping.
"""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class CarrierConfig:
    name: str
    short_name: str
    network: str
    scraper_type: str  # "http" or "selenium"
    plans_url: str
    devices_url: str
    # CSS selectors (to be refined during implementation)
    plan_card_selector: str = ""
    plan_name_selector: str = ""
    plan_price_selector: str = ""
    plan_byod_price_selector: str = ""
    plan_data_selector: str = ""
    plan_features_selector: str = ""
    device_card_selector: str = ""
    device_name_selector: str = ""
    device_price_selector: str = ""
    extra_config: dict = field(default_factory=dict)


CARRIERS = {
    "sasktel": CarrierConfig(
        name="SaskTel",
        short_name="sasktel",
        network="SaskTel",
        scraper_type="http",
        plans_url="https://www.sasktel.com/store/browse/Personal/Wireless/Rate-plans/_/N-2777",
        devices_url="https://www.sasktel.com/store/browse/Personal/Wireless/Phones-and-devices/_/N-26v2",
    ),
    "bell": CarrierConfig(
        name="Bell",
        short_name="bell",
        network="Bell",
        scraper_type="selenium",
        plans_url="https://www.bell.ca/Mobility/Cell_phone_plans/Unlimited-plans?prov=SK",
        devices_url="https://www.bell.ca/Mobility/Smartphones_and_mobile_internet_devices",
    ),
    "telus": CarrierConfig(
        name="Telus",
        short_name="telus",
        network="Telus",
        scraper_type="selenium",
        plans_url="https://www.telus.com/en/mobility/plans",
        devices_url="https://www.telus.com/en/mobility/phones",
    ),
    "fido": CarrierConfig(
        name="Fido",
        short_name="fido",
        network="Rogers",
        scraper_type="selenium",
        plans_url="https://www.fido.ca/plans",
        devices_url="https://www.fido.ca/phones",
    ),
    "virgin_plus": CarrierConfig(
        name="Virgin Plus",
        short_name="virgin_plus",
        network="Bell",
        scraper_type="selenium",
        plans_url="https://www.virginplus.ca/en/plans/postpaid.html",
        devices_url="https://www.virginplus.ca/en/phones.html",
    ),
}

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

REQUEST_TIMEOUT = 30  # seconds
SELENIUM_WAIT_TIMEOUT = 15  # seconds
