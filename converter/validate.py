from __future__ import annotations

import json
import re
from typing import Any

from converter.facts import image_identity

KEBAB_CASE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def collect_references(home: dict[str, Any], menu: dict[str, Any]) -> dict[str, set[str]]:
    result = {"assets": set(), "products": set(), "reviews": set(), "categories": set()}

    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for child_key, child in value.items():
                walk(child, child_key)
        elif isinstance(value, list):
            for child in value:
                walk(child, key)
        elif isinstance(value, str):
            if key.endswith(("AssetId", "AssetIds")) or key in {"assetId", "assetIds"}:
                result["assets"].add(value)
            elif key in {"productIds", "todayPickProductId"}:
                result["products"].add(value)
            elif key == "reviewIds":
                result["reviews"].add(value)
            elif key == "categoryId":
                result["categories"].add(value)

    walk(home)
    walk(menu)
    return result


def collect_asset_references(page: dict[str, Any]) -> list[str]:
    references = []

    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for child_key, child in value.items():
                walk(child, child_key)
        elif isinstance(value, list):
            for child in value:
                walk(child, key)
        elif isinstance(value, str) and (key.endswith(("AssetId", "AssetIds")) or key in {"assetId", "assetIds"}):
            references.append(value)

    walk(page)
    return references


def validate(output: dict[str, Any]) -> None:
    if output["config"]["slug"] != output["slug"] or output["config"]["template"] != "kofeo":
        raise ValueError("invalid tenant config")
    description = output["config"].get("description")
    if not isinstance(description, str) or not description.strip() or len(description.split()) > 10:
        raise ValueError("config.description must contain at most 10 words")
    config = output["config"]
    for key in ("cid", "placeId", "thumbnail", "city", "website"):
        if not isinstance(config.get(key), str):
            raise ValueError(f"config.{key} must be a string")
    for key in ("latitude", "longitude", "reviewRating"):
        value = config.get(key)
        if value is not None and not isinstance(value, (int, float)):
            raise ValueError(f"config.{key} must be a number or null")
    hero_title = output.get("home", {}).get("hero", {}).get("title")
    if not isinstance(hero_title, str) or not hero_title.strip() or len(hero_title.split()) > 4:
        raise ValueError("home.hero.title must contain at most 4 words")
    for path in ("config", "assets", "data", "home", "menu"):
        if not isinstance(output.get(path), dict) or not output[path]:
            raise ValueError(f"{path} must be a non-empty object")
    registries = {
        "assets": registry(output["assets"]["assets"], "asset"),
        "categories": registry(output["data"]["categories"], "category"),
        "products": registry(output["data"]["products"], "product"),
        "reviews": registry(output["data"]["reviews"], "review", allow_empty=True),
    }
    if len(registries["categories"]) < 3 or len(registries["products"]) < 6:
        raise ValueError("tenant requires at least three categories and six products")
    for product in output["data"]["products"]:
        if product["categoryId"] not in registries["categories"] or product.get("assetId") not in registries["assets"]:
            raise ValueError(f"unresolved product reference: {product['id']}")
    for review in output["data"]["reviews"]:
        asset_id = review.get("assetId")
        if asset_id is not None and asset_id not in registries["assets"]:
            raise ValueError(f"unresolved review asset reference: {review['id']}")
    if re.search(r"https?://", json.dumps([output["home"], output["menu"]])):
        raise ValueError("page JSON contains a raw URL")
    references = collect_references(output["home"], output["menu"])
    for kind, ids, known in (("asset", references["assets"], registries["assets"]), ("product", references["products"], registries["products"]), ("review", references["reviews"], registries["reviews"]), ("category", references["categories"], registries["categories"])):
        missing = ids - known
        if missing:
            raise ValueError(f"unresolved {kind} references: {sorted(missing)}")
    asset_urls = {asset["id"]: asset["imgUrl"] for asset in output["assets"]["assets"]}
    for page_name in ("home", "menu"):
        urls = [asset_urls[asset_id] for asset_id in collect_asset_references(output[page_name])]
        identities = [image_identity(url) for url in urls]
        if len(identities) != len(set(identities)):
            raise ValueError(f"{page_name} contains duplicate image URLs")
    required_sections(output)


def registry(items: Any, label: str, allow_empty: bool = False) -> set[str]:
    if not isinstance(items, list) or (not items and not allow_empty):
        raise ValueError(f"{label} registry must be a non-empty array")
    ids = set()
    for item in items:
        item_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(item_id, str) or not KEBAB_CASE.fullmatch(item_id):
            raise ValueError(f"invalid {label} id: {item_id}")
        if item_id in ids:
            raise ValueError(f"duplicate {label} id: {item_id}")
        ids.add(item_id)
    return ids


def required_sections(output: dict[str, Any]) -> None:
    home = output["home"]
    menu = output["menu"]
    required_home = {"hero", "about", "menuPreview", "features", "gallery", "reservation", "locations", "reviews", "footer"}
    if not required_home <= home.keys():
        raise ValueError(f"missing home sections: {sorted(required_home - home.keys())}")
    if len(home["hero"].get("assetIds", [])) < 3 or len(home["gallery"].get("assetIds", [])) < 6:
        raise ValueError("home requires three hero and six gallery references")
    if len(home["menuPreview"].get("categoryCards", [])) < 3 or len(home["menuPreview"].get("blocks", [])) < 2:
        raise ValueError("home menu preview coverage is incomplete")
    if len(home["features"].get("items", [])) < 3 or len(menu.get("sections", [])) < 3 or len(menu.get("featuredCards", [])) < 3:
        raise ValueError("required repeated sections are incomplete")
