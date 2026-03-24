from scrapers.sasktel import SaskTelScraper
from scrapers.bell import BellScraper
from scrapers.telus import TelusScraper
from scrapers.fido import FidoScraper
from scrapers.virgin_plus import VirginPlusScraper

SCRAPERS = {
    "sasktel": SaskTelScraper,
    "bell": BellScraper,
    "telus": TelusScraper,
    "fido": FidoScraper,
    "virgin_plus": VirginPlusScraper,
}
