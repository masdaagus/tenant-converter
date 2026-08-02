"""Scrape Google Maps photo gallery — click hero image, collect per-tab URLs.

Strategy (works from datacenter IPs where the desktop view is limited):
  1. Open the place page with a desktop UA.
  2. Click the hero image button (aria-label='Photo of ...') — this opens the
     photo gallery with category tabs (All, Menu, Vibe, Food & drink, ...).
  3. Per tab: click → scroll the gallery panel → collect background-image URLs.
  4. Deduplicate within each label and across labels.
"""
from __future__ import annotations

import re
import time
from typing import Any

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

DESKTOP_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
IMAGE_URL_RE = re.compile(
    r"https://lh[0-9]\.googleusercontent\.com/[a-z]+\-cs-s/[A-Za-z0-9_\-]+"
)
SKIP_TABS = {"Videos", "Street View & 360°"}

EXTRACT_JS = """
var urls = [];
var re = /https:\\/\\/lh[0-9]\\.googleusercontent\\.com\\/[a-z]+\\-cs-s\\/[A-Za-z0-9_\\-]+/g;
document.querySelectorAll('*').forEach(function(el) {
    var bg = window.getComputedStyle(el).backgroundImage;
    if (bg && bg.indexOf('lh3') !== -1) {
        var m;
        while ((m = re.exec(bg)) !== null) urls.push(m[0]);
    }
});
document.querySelectorAll('img[src*="lh3"]').forEach(function(img) {
    var m = re.exec(img.src);
    if (m) urls.push(m[0]);
});
return urls;
""".strip()


def chrome() -> webdriver.Chrome:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--lang=en-US")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(f"--user-agent={DESKTOP_UA}")
    return webdriver.Chrome(options=options)


def open_gallery(driver: webdriver.Chrome, place_name: str) -> bool:
    """Click the hero image to open the photo gallery with category tabs."""
    try:
        hero = driver.find_element(
            By.XPATH, f"//button[@aria-label='Photo of {place_name}']"
        )
    except Exception:
        hero = driver.find_element(
            By.XPATH, "//button[contains(@aria-label,'Photo of')]"
        )
    driver.execute_script("arguments[0].click()", hero)
    time.sleep(5)
    tabs = driver.find_elements(By.CSS_SELECTOR, "button[role='tab']")
    return len(tabs) > 0


def tab_names(driver: webdriver.Chrome) -> list[str]:
    """Return gallery tab labels, skipping video/streetview."""
    tabs = driver.find_elements(By.CSS_SELECTOR, "button[role='tab']")
    names = [t.text.strip() for t in tabs if t.text.strip()]
    return [n for n in names if n not in SKIP_TABS]


def collect_tab_photos(driver: webdriver.Chrome, tab_name: str) -> list[str]:
    """Click a tab, scroll the gallery, return unique photo URLs."""
    tab_btn = None
    for t in driver.find_elements(By.CSS_SELECTOR, "button[role='tab']"):
        if t.text.strip() == tab_name:
            tab_btn = t
            break
    if not tab_btn:
        return []
    driver.execute_script("arguments[0].click()", tab_btn)
    time.sleep(2)

    no_change = 0
    prev_urls: set[str] = set()
    for _ in range(30):
        driver.execute_script(
            "document.querySelectorAll('div.m6QErb').forEach(function(el){"
            "if(el.scrollHeight>el.clientHeight+50)"
            "el.scrollBy(0,el.clientHeight*0.9);});"
        )
        time.sleep(0.6)
        raw = driver.execute_script(EXTRACT_JS) or []
        cur = set(raw)
        if len(cur) == len(prev_urls):
            no_change += 1
            if no_change >= 3:
                break
        else:
            no_change = 0
        prev_urls = cur

    raw = driver.execute_script(EXTRACT_JS) or []
    return list(dict.fromkeys(raw))


def scrape_place(place_id: str, name: str) -> dict[str, Any]:
    """Scrape full photo gallery for a single place.

    Returns: {name, placeId, cid, mapsUrl, images: {label: [urls]}}
    """
    output: dict[str, Any] = {"name": name, "placeId": place_id}
    driver = chrome()
    try:
        driver.get(f"https://www.google.com/maps/place/?q=place_id:{place_id}&hl=en")
        time.sleep(8)
        if not open_gallery(driver, name):
            output["images"] = {}
            return output
        labels = tab_names(driver)
        images: dict[str, list[str]] = {}
        seen: set[str] = set()
        for label in labels:
            urls = collect_tab_photos(driver, label)
            unique = [u for u in urls if u not in seen]
            seen.update(unique)
            images[label.lower()] = unique
        output["images"] = images
        return output
    finally:
        driver.quit()
