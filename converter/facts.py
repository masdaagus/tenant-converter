from __future__ import annotations

import re
import unicodedata
from typing import Any

IGNORED_IMAGE_TITLES = {"all", "latest", "videos", "menu", "food & drink", "vibe", "by owner", "street view & 360°"}
EXCLUDED_ASSET_TITLES = {"menu", "street view & 360°"}


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", value)) or "tenant"


def first_text(*values: Any) -> str:
    return next((str(value).strip() for value in values if value and str(value).strip()), "")


def format_address(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    return ", ".join(str(value[key]).strip() for key in ("street", "borough", "city", "state", "postal_code", "country") if value.get(key))


def whatsapp(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return "62" + digits[1:] if digits.startswith("0") else digits


def image_type(url: str) -> str:
    match = re.search(r"\.([a-zA-Z0-9]+)(?:[?#]|$)", url)
    return match.group(1).lower() if match else "jpg"


def normalize_google_image_url(url: str) -> str:
    def replace(match: re.Match[str]) -> str:
        w = int(round(int(match.group(1)) * 2.5))
        h = int(round(int(match.group(2)) * 2.5))
        return f"=w{w}-h{h}-k-no"

    return re.sub(r"=w(\d+)-h(\d+)-k-no$", replace, url)


def image_identity(url: str) -> str:
    return re.sub(r"=w\d+-h\d+(?:-k-no)?$", "", url)


def image_resolution(url: str) -> int:
    match = re.search(r"=w(\d+)-h(\d+)", url)
    return int(match.group(1)) * int(match.group(2)) if match else 0


def parse_price_range(value: Any) -> dict[str, int] | None:
    text = first_text(value).lower().replace(".", "").replace(",", "")
    numbers = re.findall(r"\d+(?:\.\d+)?", text)
    if not numbers:
        return None
    multiplier = 1000 if "k" in text else 1
    prices = [int(float(number) * multiplier) for number in numbers[:2]]
    return {"min": min(prices), "max": max(prices)} if len(prices) == 2 else {"min": prices[0], "max": prices[0]}


def parse_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def extract_facts(record: dict[str, Any]) -> dict[str, Any]:
    title = first_text(record.get("title"))
    if not title:
        raise ValueError("record.title must be a non-empty string")
    complete_address = record.get("complete_address") if isinstance(record.get("complete_address"), dict) else {}
    images: list[dict[str, str]] = []
    best_by_identity: dict[str, dict[str, str]] = {}
    excluded_identities = {
        image_identity(normalize_google_image_url(item["image"]))
        for item in record.get("images", [])
        if isinstance(item, dict) and isinstance(item.get("image"), str) and first_text(item.get("title")).casefold() in EXCLUDED_ASSET_TITLES
    }
    thumbnail_raw = first_text(record.get("thumbnail"))
    thumbnail = normalize_google_image_url(thumbnail_raw) if thumbnail_raw else ""
    candidates = [("Thumbnail", record.get("thumbnail"))]
    candidates.extend((first_text(item.get("title"), "Gallery"), item.get("image")) for item in record.get("images", []) if isinstance(item, dict) and first_text(item.get("title")).casefold() not in EXCLUDED_ASSET_TITLES)
    for name, url in candidates:
        if not isinstance(url, str) or not url.strip():
            continue
        url = normalize_google_image_url(url)
        identity = image_identity(url)
        if identity in excluded_identities:
            continue
        existing = best_by_identity.get(identity)
        if existing and image_resolution(existing["imgUrl"]) >= image_resolution(url):
            continue
        best_by_identity[identity] = {"name": name, "imgUrl": url, "type": image_type(url)}
    for index, item in enumerate(best_by_identity.values(), 1):
        images.append({"id": f"image-{index:02d}", **item})
    if not images:
        raise ValueError("record has no usable images")

    reviews = []
    product_evidence = []
    for item in record.get("user_reviews", []):
        if not isinstance(item, dict):
            continue
        text = first_text(item.get("description"), item.get("Description"), item.get("text_original"))
        name = first_text(item.get("name"), item.get("Name"), "Guest")
        if text:
            reviews.append({"name": name, "text": text, "profile_picture": first_text(item.get("profile_picture"), item.get("ProfilePicture"))})
            product_evidence.append(text)
    image_titles = []
    for item in record.get("images", []):
        name = first_text(item.get("title")) if isinstance(item, dict) else ""
        if name and name.lower() not in IGNORED_IMAGE_TITLES:
            image_titles.append(name)

    about = record.get("about") or []
    facilities = [item.strip() for item in about if isinstance(item, str) and item.strip()] or [option["name"] for group in about if isinstance(group, dict) for option in group.get("options", []) if isinstance(option, dict) and option.get("enabled") and first_text(option.get("name"))]
    menu_by_identity: dict[str, str] = {}
    for item in record.get("images", []):
        if not isinstance(item, dict) or first_text(item.get("title")).casefold() != "menu":
            continue
        raw = item.get("image")
        if not isinstance(raw, str) or not raw.strip().startswith("https://"):
            continue
        url = normalize_google_image_url(raw.strip())
        identity = image_identity(url)
        existing = menu_by_identity.get(identity)
        if existing and image_resolution(existing) >= image_resolution(url):
            continue
        menu_by_identity[identity] = url
    menu_image_urls = sorted(menu_by_identity.values(), key=image_resolution, reverse=True)[:4]
    address = first_text(record.get("address"), format_address(complete_address))
    phone = first_text(record.get("phone"))
    return {
        "slug": slugify(title),
        "title": title,
        "category": first_text(record.get("category"), "Business"),
        "address": address,
        "city": first_text(complete_address.get("city"), address),
        "phone": phone,
        "whatsapp": whatsapp(phone),
        "maps_url": first_text(record.get("link")),
        "website": first_text(record.get("website")),
        "cid": first_text(record.get("cid")),
        "place_id": first_text(record.get("place_id")),
        "thumbnail": thumbnail,
        "latitude": parse_float(record.get("latitude")),
        "longitude": parse_float(record.get("longitude")),
        "review_rating": parse_float(record.get("review_rating")),
        "rating": record.get("rating"),
        "price_range": parse_price_range(record.get("price_range")),
        "price_range_raw": first_text(record.get("price_range")),
        "facilities": facilities,
        "images": images,
        "reviews": reviews,
        "image_titles": image_titles,
        "product_evidence": product_evidence,
        "menu_image_urls": menu_image_urls,
    }
