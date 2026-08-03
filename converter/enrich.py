from __future__ import annotations

import json
import os
import time
from typing import Any

from openai import OpenAI, APIConnectionError, APITimeoutError, InternalServerError

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["brand", "categories", "products", "features", "home", "menu"],
    "properties": {
        "brand": {
            "type": "object", "additionalProperties": False,
            "required": ["tagline", "description", "primary_color", "accent_color", "meta_title", "meta_description", "contact_label"],
            "properties": {key: {"type": "string"} for key in ("tagline", "description", "primary_color", "accent_color", "meta_title", "meta_description", "contact_label")},
        },
        "categories": {"type": "array", "minItems": 3, "items": {"type": "string"}},
        "products": {
            "type": "array", "minItems": 6,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["name", "category", "price", "price_value", "description", "ingredients"],
                "properties": {
                    "name": {"type": "string"}, "category": {"type": "string"}, "price": {"type": "string"},
                    "price_value": {"type": "integer"}, "description": {"type": "string"},
                    "ingredients": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                },
            },
        },
        "features": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "object", "additionalProperties": False, "required": ["title", "text"], "properties": {"title": {"type": "string"}, "text": {"type": "string"}}}},
        "home": {
            "type": "object", "additionalProperties": False,
            "required": ["hero_eyebrow", "hero_title", "hero_description", "about_heading", "about_description", "menu_heading", "feature_heading", "gallery_heading", "reservation_eyebrow", "reservation_heading", "reservation_description", "call_label", "direction_label", "location_heading", "location_description", "reviews_eyebrow", "reviews_heading", "reviews_description", "footer_heading"],
            "properties": {key: {"type": "string"} for key in ("hero_eyebrow", "hero_title", "hero_description", "about_heading", "about_description", "menu_heading", "feature_heading", "gallery_heading", "reservation_eyebrow", "reservation_heading", "reservation_description", "call_label", "direction_label", "location_heading", "location_description", "reviews_eyebrow", "reviews_heading", "reviews_description", "footer_heading")},
        },
        "menu": {
            "type": "object", "additionalProperties": False,
            "required": ["heading", "description", "featured_cards"],
            "properties": {
                "heading": {"type": "string"}, "description": {"type": "string"},
                "featured_cards": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "object", "additionalProperties": False, "required": ["title", "description"], "properties": {"title": {"type": "string"}, "description": {"type": "string"}}}},
            },
        },
    },
}


def load_env(path: str = ".env") -> None:
    try:
        lines = open(path, encoding="utf-8")
    except FileNotFoundError:
        return
    with lines:
        for line in lines:
            key, separator, value = line.strip().partition("=")
            if separator and key and not key.startswith("#"):
                os.environ.setdefault(key, value)


def require_openai_config() -> str:
    load_env()
    missing = [name for name in ("OPENAI_API_KEY", "OPENAI_MODEL") if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"missing required environment variables: {', '.join(missing)}")
    return os.environ["OPENAI_MODEL"]


def ocr_product_names(menu: dict[str, Any] | None) -> set[str]:
    names: set[str] = set()
    if not isinstance(menu, dict):
        return names
    for category in menu.get("categories", []):
        if not isinstance(category, dict):
            continue
        for item in category.get("items", []):
            if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].strip():
                names.add(item["name"].casefold())
    return names


def enrich(facts: dict[str, Any], client: Any | None = None, menu: dict[str, Any] | None = None) -> dict[str, Any]:
    model = require_openai_config()
    context = {key: facts[key] for key in ("title", "category", "address", "city", "rating", "price_range", "price_range_raw", "facilities", "image_titles", "product_evidence")}
    if menu is not None:
        context["scraped_menu"] = menu
    if menu:
        product_rules = (
            "scraped_menu is OCR from the real menu board. Use every scraped menu item first: keep original product names and prices. "
            "Parse each OCR price into price_value (integer IDR) and Indonesian price display (e.g. Rp25.000). "
            "Map OCR categories into exactly three useful categories (merge or split if needed). "
            "If fewer than three categories or fewer than six products per category, pad with invented products grounded in scraped_menu, review evidence, image titles, and business type. "
            "Do not rename or drop OCR items. OCR item prices may fall outside price_range; keep them as printed. "
            "Invented pad products must stay within price_range when it is present. "
        )
    else:
        product_rules = (
            "Mine concrete product names from review evidence and image titles before inventing products. "
            "Create exactly three useful categories and at least six products in every category. "
            "When price_range is present every price_value must be within its inclusive bounds. "
        )
    api = client or OpenAI(base_url=os.environ.get("OPENAI_BASE_URL") or None, max_retries=0, timeout=130)
    request = dict(
        model=model,
        instructions=(
            "Create grounded tenant content for a Kofeo storefront. Preserve known facts. "
            "Write every generated human-readable value in English; keep business names, addresses, city names, authentic product names, and Google Maps reviews unchanged. "
            f"{product_rules}"
            "Never claim services or facilities absent from the context. Return concise natural copy. "
            "The brand description must contain at most 10 whitespace-separated words, and home.hero_title must contain at most four. "
            "Colors must be #RRGGBB. price_value is integer IDR and price is its Indonesian display form."
        ),
        input=json.dumps(context, ensure_ascii=False),
        text={"format": {"type": "json_schema", "name": "tenant_enrichment", "strict": True, "schema": SCHEMA}},
    )
    try:
        response = api.responses.create(**request)
    except (APIConnectionError, APITimeoutError, InternalServerError):
        time.sleep(5)
        response = api.responses.create(**request)
    if not response.output_text:
        raise ValueError("OpenAI returned empty enrichment")
    result = json.loads(response.output_text)
    validate_enrichment(result, facts.get("price_range"), ocr_product_names(menu))
    return result


def validate_enrichment(value: dict[str, Any], price_range: dict[str, int] | None, ocr_names: set[str] | None = None) -> None:
    if not isinstance(value, dict):
        raise ValueError("OpenAI enrichment must be an object")
    brand = value.get("brand")
    description = brand.get("description") if isinstance(brand, dict) else None
    if not isinstance(description, str) or not description.strip() or len(description.split()) > 10:
        raise ValueError("OpenAI brand description must contain at most 10 words")
    hero = value.get("home", {}).get("hero_title") if isinstance(value.get("home"), dict) else None
    if not isinstance(hero, str) or not hero.strip() or len(hero.split()) > 4:
        raise ValueError("OpenAI home hero title must contain at most 4 words")
    categories = value.get("categories")
    products = value.get("products")
    if not isinstance(categories, list) or len(categories) < 3 or not all(isinstance(item, str) and item.strip() for item in categories):
        raise ValueError("OpenAI enrichment requires at least three categories")
    if not isinstance(products, list) or len(products) < 6:
        raise ValueError("OpenAI enrichment requires at least six products")
    category_names = {item.casefold() for item in categories}
    product_counts = {name: 0 for name in category_names}
    locked = ocr_names or set()
    for index, product in enumerate(products):
        category = product.get("category", "").casefold() if isinstance(product, dict) else ""
        if category not in category_names:
            raise ValueError(f"OpenAI product {index} references an unknown category")
        product_counts[category] += 1
        name = product.get("name", "").casefold() if isinstance(product, dict) else ""
        if price_range and name not in locked and not price_range["min"] <= product.get("price_value", -1) <= price_range["max"]:
            raise ValueError(f"OpenAI product {index} price is outside scraper price_range")
    incomplete = [name for name, count in product_counts.items() if count < 6]
    if incomplete:
        raise ValueError(f"OpenAI enrichment requires at least six products per category: {sorted(incomplete)}")
