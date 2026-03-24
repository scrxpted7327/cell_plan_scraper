"""
Data models for plans, devices, and carrier scrapes.
"""

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import List, Optional


@dataclass
class Device:
    name: str
    brand: str = ""
    price_monthly: Optional[float] = None  # Monthly financing cost (best-case)
    price_total: Optional[float] = None  # Outright purchase price
    storage: Optional[str] = None  # "128GB", "256GB", etc.
    colors: List[str] = field(default_factory=list)
    plan_prices: Optional[dict] = None  # {plan_name: monthly_price} variations
    url: str = ""


@dataclass
class Plan:
    carrier: str
    plan_name: str
    price_monthly: float
    byod_price_monthly: Optional[float] = None
    data_gb: Optional[float] = None
    data_unlimited: bool = False  # True if throttled after cap
    data_speed: str = ""  # "5G", "4G LTE", "3G", etc.
    network: str = ""
    features: List[str] = field(default_factory=list)
    promo_info: Optional[str] = None
    multi_line_pricing: Optional[dict] = None
    url: str = ""
    scraped_at: str = ""


@dataclass
class CarrierScrape:
    carrier: str
    plans: List[Plan] = field(default_factory=list)
    devices: List[Device] = field(default_factory=list)
    scraped_at: str = ""
    source_url: str = ""
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
