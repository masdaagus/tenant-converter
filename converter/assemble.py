from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from converter.facts import image_type, slugify, image_identity, image_resolution

RESOURCE_ASSETS = Path(__file__).resolve().parent.parent / "resource" / "assets.json"
PRODUCT_ASSET_CATEGORIES = {"food", "coffee", "non-coffe", "snacks"}
HOME_ASSET_IDS = [
    "hero-1", "hero-2", "hero-3",
    "about-primary", "about-secondary",
    "menu-category-a", "menu-category-b", "menu-category-c",
    "block-1", "block-2",
    "category-a", "category-b", "category-c",
    "galery-primary-1", "galery-secondary-1", "galery-secondary-2",
    "galery-primary-2", "galery-secondary-3", "galery-secondary-4",
    "reservation", "location",
]


def unique_id(base: str, existing: set[str]) -> str:
    candidate, index = base, 2
    while candidate in existing:
        candidate, index = f"{base}-{index}", index + 1
    return candidate


def take_assets(values: list[str], size: int, offset: int) -> tuple[list[str], int]:
    selected = values[offset:offset + size]
    if len(selected) != size:
        raise ValueError(f"page requires {offset + size} unique image URLs, only {len(values)} available")
    return selected, offset + size


def load_resource_assets(path: Path = RESOURCE_ASSETS) -> list[dict[str, str]]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list):
        raise ValueError(f"{path} must contain an array")
    assets = []
    for index, item in enumerate(value):
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key] for key in ("id", "name", "category", "url")):
            raise ValueError(f"invalid resource asset at index {index}")
        assets.append({"id": item["id"], "name": item["name"], "category": item["category"], "imgUrl": item["url"], "type": image_type(item["url"])})
    return assets


def asset_categories(value: str) -> set[str]:
    tokens = set(slugify(value).split("-"))
    if tokens & {"drink", "drinks", "minuman", "beverage", "beverages", "coffee", "kopi", "tea"}:
        return {"coffee", "non-coffe"}
    if tokens & {"snack", "snacks", "camilan", "cemilan", "dessert", "pastry"}:
        return {"snacks"}
    if tokens & {"food", "foods", "makanan", "meal", "meals", "rice", "noodle"}:
        return {"food"}
    return PRODUCT_ASSET_CATEGORIES


def assemble(facts: dict[str, Any], generated: dict[str, Any]) -> dict[str, Any]:
    resource_assets = load_resource_assets()
    page_sources = []
    page_urls = set()
    for item in facts["images"] + [item for item in resource_assets if item["category"] == "galery"]:
        if item["imgUrl"] not in page_urls:
            page_sources.append(item)
            page_urls.add(item["imgUrl"])
    if len(page_sources) < len(HOME_ASSET_IDS):
        raise ValueError(f"tenant requires {len(HOME_ASSET_IDS)} unique page images")
    page_assets = [{"id": asset_id, "name": source["name"], "imgUrl": source["imgUrl"], "type": source["type"]} for asset_id, source in zip(HOME_ASSET_IDS, page_sources)]
    page_urls = {asset["imgUrl"] for asset in page_assets}
    assets = page_assets + [{key: item[key] for key in ("id", "name", "imgUrl", "type")} for item in resource_assets if item["imgUrl"] not in page_urls]
    
    # FIX: Track identities (not just URLs) for proper deduplication with resolution priority
    existing_ids = {item["id"] for item in assets}
    existing_identities = {image_identity(item["imgUrl"]) for item in assets}
    best_resolution_by_identity: dict[str, int] = {
        image_identity(asset["imgUrl"]): image_resolution(asset["imgUrl"]) 
        for asset in assets
    }
    
    for item in facts["images"]:
        curr_identity = image_identity(item["imgUrl"])
        curr_res = image_resolution(item["imgUrl"])
        
        # Skip if same identity already exists AND existing has higher/equal resolution
        if curr_identity in existing_identities:
            existing_res = best_resolution_by_identity[curr_identity]
            if existing_res >= curr_res:
                continue  # Keep existing higher-resolution version
        
        # Add as new asset (new identity OR better resolution than existing)
        asset_id = unique_id(item["id"], existing_ids)
        assets.append({
            "id": asset_id, 
            "name": item["name"], 
            "imgUrl": item["imgUrl"], 
            "type": item["type"]
        })
        existing_ids.add(asset_id)
        existing_identities.add(curr_identity)
        best_resolution_by_identity[curr_identity] = curr_res
    
    asset_ids = HOME_ASSET_IDS
    categories = []
    category_by_name = {}
    for name in generated["categories"]:
        category_id = unique_id(slugify(name), {item["id"] for item in categories})
        categories.append({"id": category_id, "name": name})
        category_by_name[name.casefold()] = category_id

    products = []
    category_asset_indexes: dict[str, int] = {}
    for item in generated["products"]:
        allowed = asset_categories(item["category"])
        product_asset_ids = [asset["id"] for asset in resource_assets if asset["category"] in allowed]
        if not product_asset_ids:
            raise ValueError(f"no resource assets for product category: {item['category']}")
        category_key = item["category"].casefold()
        asset_index = category_asset_indexes.get(category_key, 0)
        category_asset_indexes[category_key] = asset_index + 1
        products.append({
            "id": unique_id(slugify(item["name"]), {product["id"] for product in products}),
            "categoryId": category_by_name[category_key],
            "name": item["name"], "price": item["price"], "description": item["description"],
            "ingredients": item["ingredients"], "assetId": product_asset_ids[asset_index % len(product_asset_ids)],
        })

    reviews = []
    asset_by_url = {asset["imgUrl"]: asset["id"] for asset in assets}
    for item in facts["reviews"]:
        review_id = unique_id(slugify(item["name"]), {review["id"] for review in reviews})
        review = {"id": review_id, "title": item["text"][:80], "text": item["text"], "name": item["name"]}
        profile_picture = item.get("profile_picture")
        if profile_picture:
            asset_id = asset_by_url.get(profile_picture)
            if not asset_id:
                asset_id = unique_id(f"review-{review_id}", {asset["id"] for asset in assets})
                assets.append({"id": asset_id, "name": item["name"], "imgUrl": profile_picture, "type": image_type(profile_picture)})
                asset_by_url[profile_picture] = asset_id
            review["assetId"] = asset_id
        reviews.append(review)

    product_ids = [item["id"] for item in products]
    cards = generated["menu"]["featured_cards"]
    home_offset = 0
    home_hero_ids, home_offset = take_assets(asset_ids, 3, home_offset)
    about_ids, home_offset = take_assets(asset_ids, 2, home_offset)
    category_card_ids, home_offset = take_assets(asset_ids, len(categories[:3]), home_offset)
    block_ids, home_offset = take_assets(asset_ids, len(categories[:2]), home_offset)
    feature_ids, home_offset = take_assets(asset_ids, len(generated["features"]), home_offset)
    gallery_ids, home_offset = take_assets(asset_ids, 6, home_offset)
    final_home_ids, home_offset = take_assets(asset_ids, 2, home_offset)
    menu_hero_ids, menu_offset = take_assets(asset_ids, 3, 0)
    menu_card_ids, menu_offset = take_assets(asset_ids, len(cards), menu_offset)
    brand = generated["brand"]
    home_copy = generated["home"]
    config = {
        "slug": facts["slug"], "template": "kofeo", "name": facts["title"], "brandName": facts["title"],
        "tagline": brand["tagline"], "description": brand["description"],
        "cid": facts.get("cid") or "",
        "placeId": facts.get("place_id") or "",
        "thumbnail": facts.get("thumbnail") or "",
        "latitude": facts.get("latitude"),
        "longitude": facts.get("longitude"),
        "city": facts.get("city") or "",
        "reviewRating": facts.get("review_rating"),
        "website": facts.get("website") or "",
        "contact": {"phone": facts["phone"], "whatsapp": facts["whatsapp"], "email": "-", "address": facts["address"], "mapsUrl": facts["maps_url"]},
        "theme": {"primary": brand["primary_color"], "accent": brand["accent_color"]},
        "meta": {"title": brand["meta_title"], "description": brand["meta_description"]},
        "nav": {"links": [{"label": "About", "href": "#about"}, {"label": "Menu", "href": "#menu"}, {"label": "Gallery", "href": "#gallery"}, {"label": "Reviews", "href": "#reviews"}, {"label": "Contact", "href": "#contact"}], "social": social_links(facts), "contactLabel": brand["contact_label"]},
        "pages": {"products": {"slug": "menu", "label": "Menu"}},
    }
    category_cards = [{"eyebrow": category["name"], "title": cards[index]["title"], "assetId": category_card_ids[index]} for index, category in enumerate(categories[:3])]
    blocks = []
    for index, category in enumerate(categories[:2]):
        ids = [product["id"] for product in products if product["categoryId"] == category["id"]][:5]
        blocks.append({"title": category["name"], "assetId": block_ids[index], "productIds": ids})
    home = {
        "hero": {"eyebrow": home_copy["hero_eyebrow"], "title": home_copy["hero_title"], "description": home_copy["hero_description"], "assetIds": home_hero_ids},
        "about": {"heading": home_copy["about_heading"], "description": home_copy["about_description"], "primaryAssetId": about_ids[0], "secondaryAssetId": about_ids[1]},
        "menuPreview": {"heading": home_copy["menu_heading"], "categoryCards": category_cards, "blocks": blocks},
        "features": {"heading": home_copy["feature_heading"], "items": [{**item, "assetId": feature_ids[index]} for index, item in enumerate(generated["features"])]},
        "gallery": {"heading": home_copy["gallery_heading"], "assetIds": gallery_ids},
        "reservation": {"eyebrow": home_copy["reservation_eyebrow"], "heading": home_copy["reservation_heading"], "description": home_copy["reservation_description"], "callLabel": home_copy["call_label"], "directionLabel": home_copy["direction_label"], "assetId": final_home_ids[0]},
        "locations": {"heading": home_copy["location_heading"], "description": home_copy["location_description"], "cities": [facts["city"]], "assetId": final_home_ids[1]},
        "reviews": {"eyebrow": home_copy["reviews_eyebrow"], "heading": home_copy["reviews_heading"], "description": home_copy["reviews_description"], "reviewIds": [item["id"] for item in reviews]},
        "footer": {"heading": home_copy["footer_heading"], "copyright": f"© {facts['title']}."},
    }
    menu = {
        "hero": {"heading": generated["menu"]["heading"], "description": generated["menu"]["description"], "assetIds": menu_hero_ids, "todayPickProductId": product_ids[0]},
        "sections": [{"categoryId": item["id"]} for item in categories],
        "featuredCards": [{**card, "assetId": menu_card_ids[index]} for index, card in enumerate(cards)],
    }
    return {"slug": facts["slug"], "price_range": facts["price_range"], "config": config, "assets": {"assets": assets}, "data": {"categories": categories, "products": products, "reviews": reviews}, "home": home, "menu": menu}


def social_links(facts: dict[str, Any]) -> list[dict[str, str]]:
    website = facts.get("website", "")
    if "instagram.com" in website.lower():
        return [{"label": "Instagram", "href": website, "ariaLabel": "Instagram"}]
    return []
