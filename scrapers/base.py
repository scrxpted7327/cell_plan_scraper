"""
Base scraper with HTTP session and Selenium driver management.
"""

import tempfile
import time
import uuid

import requests
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium_stealth import stealth
from webdriver_manager.chrome import ChromeDriverManager

from config import USER_AGENT, REQUEST_TIMEOUT, SELENIUM_WAIT_TIMEOUT


class BaseScraper:
    """Base class for all carrier scrapers."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-CA,en;q=0.9",
            }
        )
        self._driver = None
        self._user_data_dir = tempfile.mkdtemp(prefix="chrome_")

    # --- HTTP methods ---

    def fetch_html(self, url: str) -> str:
        """Fetch HTML content via requests."""
        resp = self.session.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return resp.text

    def parse_html(self, html: str) -> BeautifulSoup:
        return BeautifulSoup(html, "lxml")

    # --- Selenium methods ---

    def get_driver(self) -> webdriver.Chrome:
        """Create a headless Chrome driver with stealth settings."""
        if self._driver is not None:
            return self._driver

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument(f"--user-agent={USER_AGENT}")
        options.add_argument("--window-size=1920,1080")
        options.add_argument(f"--user-data-dir={self._user_data_dir}")
        options.add_argument("--disable-gpu")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        service = Service(ChromeDriverManager().install())
        self._driver = webdriver.Chrome(service=service, options=options)

        stealth(
            self._driver,
            languages=["en-CA", "en"],
            vendor="Google Inc.",
            platform="Win32",
            webgl_vendor="Intel Inc.",
            renderer="Intel Iris OpenGL Engine",
            fix_hairline=True,
        )
        return self._driver

    def fetch_with_selenium(
        self, url: str, wait_selector: str = None, scroll: bool = False
    ) -> str:
        """Fetch page content using Selenium (handles JS-rendered pages)."""
        driver = self.get_driver()
        driver.get(url)

        if wait_selector:
            WebDriverWait(driver, SELENIUM_WAIT_TIMEOUT).until(
                lambda d: d.find_element("css selector", wait_selector)
            )
        else:
            WebDriverWait(driver, SELENIUM_WAIT_TIMEOUT).until(
                lambda d: len(d.page_source) > 1000
            )

        # Extra wait for JS-heavy SPAs
        time.sleep(3)

        if scroll:
            for i in range(5):
                driver.execute_script(f"window.scrollTo(0, {(i + 1) * 800});")
                time.sleep(1)
            driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(1)

        return driver.page_source

    def close(self):
        if self._driver:
            try:
                self._driver.quit()
            except Exception:
                pass
            self._driver = None
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
