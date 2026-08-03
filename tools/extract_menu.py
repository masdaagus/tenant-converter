from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from openai import OpenAI

MENU_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["categories"],
    "properties": {
        "categories": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "items"],
                "properties": {
                    "name": {"type": "string"},
                    "items": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["name", "price", "description"],
                            "properties": {
                                "name": {"type": "string"},
                                "price": {"type": "string"},
                                "description": {"type": "string"},
                            },
                        },
                    },
                },
            },
        }
    },
}


def require_openai_config() -> str:
    env_path = Path(__file__).parents[1] / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.strip().partition("=")
            if separator and key and not key.startswith("#"):
                os.environ.setdefault(key, value)
    missing = [name for name in ("OPENAI_API_KEY", "IMAGE_MODEL") if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"missing required environment variables: {', '.join(missing)}")
    return os.environ["IMAGE_MODEL"]


def image_data_url(image: bytes, mime_type: str) -> str:
    return f"data:{mime_type};base64,{base64.b64encode(image).decode('ascii')}"


def download_image(url: str) -> tuple[bytes, str]:
    with urlopen(Request(url, headers={"User-Agent": "tenant-converter/1.0"}), timeout=30) as response:
        mime_type = response.headers.get_content_type()
        if not mime_type.startswith("image/"):
            raise ValueError(f"URL did not return an image: {url}")
        image = response.read(20 * 1024 * 1024 + 1)
    if len(image) > 20 * 1024 * 1024:
        raise ValueError(f"image exceeds 20 MiB: {url}")
    return image, mime_type


def image_inputs(sources: list[str]) -> list[dict[str, Any]]:
    inputs = []
    for source in sources:
        parsed = urlparse(source)
        if parsed.scheme:
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError(f"image URL must use HTTPS: {source}")
            image, mime_type = download_image(source)
        else:
            path = Path(source)
            if not path.is_file():
                raise FileNotFoundError(path)
            mime_type, _ = mimetypes.guess_type(path.name)
            if not mime_type or not mime_type.startswith("image/"):
                raise ValueError(f"unsupported image file: {path}")
            image = path.read_bytes()
        inputs.append({"type": "input_image", "image_url": image_data_url(image, mime_type), "detail": "low"})
    return inputs


def normalize_menu(images: list[dict[str, Any]], client: Any | None = None) -> dict[str, Any]:
    model = require_openai_config()
    response = (client or OpenAI(base_url=os.environ.get("OPENAI_BASE_URL") or None)).responses.create(
        model=model,
        instructions=(
            "Read one or more Indonesian menu images and return an accurate, readable menu. "
            "Use only items, categories, prices, and descriptions visible in the images. "
            "Correct obvious spacing and character errors, including collapsing an immediately repeated identical price into one price, but never invent items, prices, ingredients, or descriptions. "
            "Group items under their printed category; use 'Menu' if none is visible. "
            "Keep names and prices in their original language and format. Use an empty string for missing price or description."
        ),
        input=[{"role": "user", "content": images}],
        text={"format": {"type": "json_schema", "name": "menu", "strict": True, "schema": MENU_SCHEMA}},
    )
    text = None
    if getattr(response, "output", None):
        text = response.output_text
    elif getattr(response, "choices", None):
        text = response.choices[0].message.content
    if not text:
        raise ValueError("OpenAI returned an empty menu")
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    menu = json.loads(text)
    if "categories" not in menu:
        menu = {"categories": [{"name": name, "items": [{"name": item["name"], "price": str(item.get("price", "")), "description": str(item.get("description", ""))} for item in items]} for name, items in menu.items()]}
    validate_menu(menu)
    return menu


def validate_menu(menu: dict[str, Any]) -> None:
    categories = menu.get("categories") if isinstance(menu, dict) else None
    if not isinstance(categories, list) or not categories:
        raise ValueError("menu must contain at least one category")
    for category in categories:
        if not isinstance(category, dict) or not isinstance(category.get("name"), str) or not category["name"].strip():
            raise ValueError("every menu category needs a name")
        items = category.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError("every menu category needs at least one item")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
                raise ValueError("every menu item needs a name")
            if not all(isinstance(item.get(key), str) for key in ("price", "description")):
                raise ValueError("menu item price and description must be strings")


def markdown(menu: dict[str, Any]) -> str:
    rows = ["# Menu"]
    for category in menu["categories"]:
        rows.extend(("", f"## {category['name'].strip()}", "", "| Item | Harga | Keterangan |", "| --- | --- | --- |"))
        for item in category["items"]:
            cells = (item[key].strip().replace("|", "\\|").replace("\n", " ") for key in ("name", "price", "description"))
            rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract readable Markdown menus from menu images")
    parser.add_argument("images", nargs="+", help="Menu image files or HTTPS URLs, in display order")
    parser.add_argument("--output", type=Path, default=Path("menu.md"))
    args = parser.parse_args()

    args.output.write_text(markdown(normalize_menu(image_inputs(args.images))), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
