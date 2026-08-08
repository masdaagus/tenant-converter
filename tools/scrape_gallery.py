"""Scrape Google Maps photo gallery — click hero image, collect per-tab URLs.

Strategy (works from datacenter IPs where the desktop view is limited):
  1. Open the place page with a desktop UA.
  2. Click the hero image button (aria-label='Photo of ...') — this opens the
     photo gallery with category tabs (All, Menu, Vibe, Food & drink, ...).
  3. Per tab: click → scroll the gallery panel → collect background-image URLs with dimensions.
   4. Deduplicate within each label; preserve cross-label membership for later priority selection.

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
# Updated regex to match various Google Maps image URL formats including size params
IMAGE_URL_RE = re.compile(
    r"https://lh[0-9]\.googleusercontent\.com/[^\s\"'<>]+"
)
EXTRACT_JS = """
var imageData = [];
// More flexible regex for Google Maps image URLs
var re = /https:\\/\\/lh[0-9]\\.googleusercontent\\.com\\/[a-z]+\\-[pcmsr]*\\-[cs][-s]?\\/[A-Za-z0-9_\\-\\.%]+(?:=w\\d+-h\\d+-k-no)?/g;

// Extract from background images with dimensions
document.querySelectorAll('*').forEach(function(el) {
    var bg = window.getComputedStyle(el).backgroundImage;
    if (bg && bg.indexOf('lh3') !== -1) {
        // Extract URL from CSS property: url('https://...')
        var urlMatch = bg.match(/url\\(['"]?(https:\\/\\/lh[0-9]\\.googleusercontent\\.com\\/[a-z]+\\-[pcmsr]*\\-[cs]\\-[\\w\\.]+(?:=w\\d+-h\\d+-k-no)?)['"]?\\)/);
        if (urlMatch) {
            var rect = el.getBoundingClientRect();
            imageData.push({
                url: urlMatch[1],
                width: Math.round(rect.width),
                height: Math.round(rect.height),
                source: 'background'
            });
        }
    }
});

// Extract from img tags with actual image dimensions
document.querySelectorAll('img[src*="lh3"]').forEach(function(img) {
    // Priority 1: Natural dimensions (actual image resolution)
    if (img.naturalWidth && img.naturalHeight) {
        imageData.push({
            url: img.src,
            width: img.naturalWidth,
            height: img.naturalHeight,
            source: 'img_natural'
        });
    } 
    // Priority 2: Rendered dimensions fallback
    else if (img.complete) {
        var rect = img.getBoundingClientRect();
        imageData.push({
            url: img.src,
            width: Math.round(rect.width),
            height: Math.round(rect.height),
            source: 'img_rendered'
        });
    }
});

return imageData;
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
    """Return gallery tab labels with the catch-all tab last."""
    tabs = driver.find_elements(By.CSS_SELECTOR, "button[role='tab']")
    names = [t.text.strip() for t in tabs if t.text.strip()]
    return [name for name in names if name.casefold() != "all"] + [name for name in names if name.casefold() == "all"]


def collect_tab_photos(driver: webdriver.Chrome, tab_name: str) -> list[dict[str, Any]]:
    """Click a tab, scroll the gallery, return unique photo URLs with dimensions."""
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
        
        # Expect JSON array of objects with url, width, height, source
        raw_data = driver.execute_script(EXTRACT_JS) or []
        
        # Convert any non-dict entries to safe defaults
        validated_items = []
        for item in raw_data:
            if isinstance(item, dict):
                # Ensure all required fields exist
                validated_items.append({
                    "url": str(item.get("url", "")),
                    "width": int(item.get("width") or 0),
                    "height": int(item.get("height") or 0),
                    "source": str(item.get("source") or "unknown")
                })
            elif isinstance(item, str):
                # Fallback for legacy/string items
                validated_items.append({
                    "url": item,
                    "width": 0,
                    "height": 0,
                    "source": "legacy"
                })
        
        cur = set(item["url"] for item in validated_items if item["url"])
        if len(cur) == len(prev_urls):
            no_change += 1
            if no_change >= 3:
                break
        else:
            no_change = 0
        prev_urls = cur

    raw_data = driver.execute_script(EXTRACT_JS) or []
    
    # Final validation and deduplication
    validated_items = []
    seen_urls: set[str] = set()
    for item in raw_data:
        if isinstance(item, dict):
            validated_item = {
                "url": str(item.get("url", "")),
                "width": int(item.get("width") or 0),
                "height": int(item.get("height") or 0),
                "source": str(item.get("source") or "unknown")
            }
        elif isinstance(item, str):
            validated_item = {
                "url": item,
                "width": 0,
                "height": 0,
                "source": "legacy"
            }
        else:
            continue
        
        if validated_item["url"] and validated_item["url"] not in seen_urls:
            seen_urls.add(validated_item["url"])
            validated_items.append(validated_item)
    
    return validated_items


def scrape_place(place_id: str, name: str) -> dict[str, Any]:
    """Scrape full photo gallery for a single place.

    Returns: {name, placeId, cid, mapsUrl, images: {label: [objects]}}
    where each object is {"url": str, "width": int, "height": int, "source": str}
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
        images: dict[str, list[dict[str, Any]]] = {}
        for label in labels:
            images[label] = collect_tab_photos(driver, label)
        output["images"] = images
        return output
    finally:
        driver.quit()
