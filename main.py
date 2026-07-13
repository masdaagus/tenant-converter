from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

IGNORED_IMAGE_TITLES = {"all", "latest", "videos", "menu", "food & drink", "vibe", "by owner", "street view & 360°"}


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", value)) or "tenant"


def whatsapp(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("0"):
        return "62" + digits[1:]
    return digits


def image_type(url: str) -> str:
    match = re.search(r"\.([a-zA-Z0-9]+)(?:[?#]|$)", url)
    return match.group(1).lower() if match else "jpg"


def first_text(*values: Any) -> str:
    return next((str(value).strip() for value in values if value and str(value).strip()), "")


def convert(record: dict[str, Any]) -> dict[str, Any]:
    title = first_text(record.get("title"), "Tenant")
    slug = slugify(title)
    category = first_text(record.get("category"), "Cafe")
    address = first_text(record.get("address"), format_address(record.get("complete_address", {})), "Indonesia")
    phone = first_text(record.get("phone"), "-")
    images = []
    seen_urls = set()
    for name, url in [("Thumbnail", record.get("thumbnail"))] + [
        (item.get("title") or "Gallery", item.get("image")) for item in record.get("images", []) if isinstance(item, dict)
    ]:
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        images.append({"id": f"image-{len(images) + 1:02d}", "name": str(name), "imgUrl": url, "type": image_type(url)})
    if not images:
        raise ValueError("record has no usable images")

    reviews = []
    for item in record.get("user_reviews", []):
        if not isinstance(item, dict):
            continue
        text = first_text(item.get("Description"), item.get("text_original"))
        name = first_text(item.get("Name"), "Guest")
        if text:
            reviews.append({"id": unique_id(slugify(name), {review["id"] for review in reviews}), "title": text[:80], "text": text, "name": name})

    product_names = []
    for item in record.get("images", []):
        name = first_text(item.get("title")) if isinstance(item, dict) else ""
        if name and name.lower() not in IGNORED_IMAGE_TITLES and slugify(name) not in {slugify(value) for value in product_names}:
            product_names.append(name)
    if not product_names:
        product_names = [category]

    categories = [{"id": "menu", "name": "Menu"}]
    products = []
    for index, name in enumerate(product_names):
        products.append({
            "id": unique_id(slugify(name), {product["id"] for product in products}),
            "categoryId": "menu",
            "name": name,
            "price": "Harga tersedia di lokasi",
            "description": f"Pilihan {name} dari {title}.",
            "ingredients": ["Dibuat segar"],
            "assetId": images[index % len(images)]["id"],
        })
    asset_ids = [asset["id"] for asset in images]
    hero_ids = repeat_to(asset_ids, 3)
    gallery_ids = repeat_to(asset_ids, 6)
    product_ids = [product["id"] for product in products]
    review_ids = [review["id"] for review in reviews]
    city = first_text(record.get("complete_address", {}).get("city") if isinstance(record.get("complete_address"), dict) else "", address)

    config = {
        "slug": slug, "template": "kofeo", "name": title, "brandName": title,
        "tagline": f"Nikmati pilihan terbaik dari {title}",
        "description": f"{title} adalah {category.lower()} di {address}.",
        "contact": {"phone": phone, "whatsapp": whatsapp(phone), "email": "-", "address": address, "mapsUrl": first_text(record.get("link"), "-")},
        "theme": {"primary": "#7A4B2A", "accent": "#D4A574"},
        "meta": {"title": f"{title} — Menu dan Informasi", "description": f"Temukan menu dan informasi {title}."},
        "nav": {"links": [{"label": "Cerita", "href": "#about"}, {"label": "Menu", "href": "#menu"}, {"label": "Galeri", "href": "#gallery"}, {"label": "Ulasan", "href": "#reviews"}, {"label": "Kontak", "href": "#contact"}], "social": [], "contactLabel": "Hubungi Kami"},
        "pages": {"products": {"slug": "menu", "label": "Menu"}},
    }
    home = {
        "hero": {"eyebrow": category, "title": title, "description": f"Temukan sajian pilihan dan suasana {title}.", "assetIds": hero_ids},
        "about": {"heading": f"Tentang {title}", "description": f"{title} menyambut Anda di {address}.", "primaryAssetId": asset_ids[0], "secondaryAssetId": asset_ids[-1]},
        "menuPreview": {"heading": "Pilihan Menu", "categoryCards": [{"eyebrow": category, "title": "Menu Pilihan", "assetId": asset_ids[0]}], "blocks": [{"title": "Menu", "assetId": asset_ids[0], "productIds": product_ids}]},
        "features": {"heading": "Yang Tersedia", "items": feature_items(record, asset_ids)},
        "gallery": {"heading": "Galeri", "assetIds": gallery_ids},
        "reservation": {"eyebrow": "Hubungi langsung", "heading": "Rencanakan kunjungan Anda", "description": "Hubungi kami untuk informasi ketersediaan.", "callLabel": "Telepon", "directionLabel": "Petunjuk arah", "assetId": asset_ids[-1]},
        "locations": {"heading": "Lokasi Kami", "description": address, "cities": [city], "assetId": asset_ids[0]},
        "reviews": {"eyebrow": "Ulasan tamu", "heading": "Kata Mereka", "description": "Pengalaman yang dibagikan oleh para tamu.", "reviewIds": review_ids},
        "footer": {"heading": f"Sampai jumpa di {title}", "copyright": f"© {title}."},
    }
    menu = {
        "hero": {"heading": "Menu", "description": f"Pilihan sajian dari {title}.", "assetIds": hero_ids, "todayPickProductId": product_ids[0]},
        "sections": [{"categoryId": "menu"}],
        "featuredCards": [{"title": "Menu Pilihan", "description": "Pilihan yang tersedia di lokasi.", "assetId": asset_ids[0]}],
    }
    output = {"slug": slug, "config": config, "assets": {"assets": images}, "data": {"categories": categories, "products": products, "reviews": reviews}, "home": home, "menu": menu}
    validate(output)
    return output


def feature_items(record: dict[str, Any], asset_ids: list[str]) -> list[dict[str, str]]:
    names = [option.get("name") for group in record.get("about", []) if isinstance(group, dict) for option in group.get("options", []) if isinstance(option, dict) and option.get("enabled") and option.get("name")]
    names = names[:3] or ["Pelayanan", "Pilihan Menu", "Tempat Nyaman"]
    return [{"title": name, "text": f"{name} tersedia untuk melengkapi kunjungan Anda.", "assetId": asset_ids[index % len(asset_ids)]} for index, name in enumerate(names)]


def format_address(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    return ", ".join(str(value[key]).strip() for key in ("street", "borough", "city", "state", "postal_code", "country") if value.get(key))


def repeat_to(values: list[str], size: int) -> list[str]:
    return [values[index % len(values)] for index in range(size)]


def unique_id(base: str, existing: set[str]) -> str:
    candidate, index = base, 2
    while candidate in existing:
        candidate, index = f"{base}-{index}", index + 1
    return candidate


def validate(output: dict[str, Any]) -> None:
    assets = {item["id"] for item in output["assets"]["assets"]}
    categories = {item["id"] for item in output["data"]["categories"]}
    products = {item["id"] for item in output["data"]["products"]}
    reviews = {item["id"] for item in output["data"]["reviews"]}
    if output["config"]["slug"] != output["slug"] or output["config"]["template"] != "kofeo":
        raise ValueError("invalid tenant config")
    for product in output["data"]["products"]:
        if product["categoryId"] not in categories or product.get("assetId") not in assets:
            raise ValueError(f"unresolved product reference: {product['id']}")
    page_text = json.dumps([output["home"], output["menu"]])
    if re.search(r"https?://", page_text):
        raise ValueError("page JSON contains a raw URL")
    referenced = collect_references(output["home"], output["menu"])
    for kind, ids, registry in (("asset", referenced["assets"], assets), ("product", referenced["products"], products), ("review", referenced["reviews"], reviews), ("category", referenced["categories"], categories)):
        missing = ids - registry
        if missing:
            raise ValueError(f"unresolved {kind} references: {sorted(missing)}")


def collect_references(home: dict[str, Any], menu: dict[str, Any]) -> dict[str, set[str]]:
    result = {"assets": set(), "products": set(), "reviews": set(), "categories": set()}
    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for child_key, child in value.items(): walk(child, child_key)
        elif isinstance(value, list):
            for child in value: walk(child, key)
        elif isinstance(value, str):
            if key in {"assetId", "assetIds"}: result["assets"].add(value)
            elif key in {"productIds", "todayPickProductId"}: result["products"].add(value)
            elif key == "reviewIds": result["reviews"].add(value)
            elif key == "categoryId": result["categories"].add(value)
    walk(home); walk(menu)
    return result


def write_output(output: dict[str, Any], root: Path, overwrite: bool) -> Path:
    tenant = root / "result" / output["slug"]
    if tenant.exists() and not overwrite:
        raise FileExistsError(f"output already exists: {tenant}; use --overwrite")
    (tenant / "pages").mkdir(parents=True, exist_ok=True)
    for path, value in (("config.json", output["config"]), ("assets.json", output["assets"]), ("data.json", output["data"]), ("pages/home.json", output["home"]), ("pages/menu.json", output["menu"])):
        (tenant / path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tenant


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert the first Google Maps scraper record into a Kofeo tenant")
    parser.add_argument("input", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    records = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records or not isinstance(records[0], dict):
        raise ValueError("input must be a non-empty JSON array of objects")
    print(write_output(convert(records[0]), Path.cwd(), args.overwrite))


if __name__ == "__main__":
    main()
