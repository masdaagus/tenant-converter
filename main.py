from __future__ import annotations

import argparse
import json
import logging
import shutil
from pathlib import Path
from typing import Any

from converter.assemble import assemble
from converter.enrich import enrich as generate_content
from converter.enrich_images import enrich as enrich_images
from converter.facts import extract_facts
from converter.validate import validate
from tools.extract_menu import image_inputs, normalize_menu

LOGGER = logging.getLogger("tenant-converter")


def extract_scraped_menu(facts: dict[str, Any], client: Any | None = None) -> dict[str, Any] | None:
    urls = facts.get("menu_image_urls") or []
    if not urls:
        return None
    LOGGER.info("Extracting menu from %d menu image(s)", len(urls))
    try:
        return normalize_menu(image_inputs(urls), client)
    except Exception as exc:
        LOGGER.warning("Menu OCR failed, falling back to evidence mining: %s", exc)
        return None


def convert(record: dict[str, Any], client: Any | None = None, *, enrich: bool = False) -> dict[str, Any]:
    if enrich:
        record = enrich_images(record)
    LOGGER.info("Extracting scraper facts")
    facts = extract_facts(record)
    menu = extract_scraped_menu(facts, client)
    LOGGER.info("Requesting OpenAI enrichment using configured model")
    generated = generate_content(facts, client=client, menu=menu)
    LOGGER.info("Assembling Kofeo tenant files")
    output = assemble(facts, generated)
    LOGGER.info("Validating generated tenant")
    validate(output)
    return output


def write_output(output: dict[str, Any], root: Path, overwrite: bool) -> Path:
    tenant = root / "result" / output["slug"]
    LOGGER.info("Writing tenant files to %s", tenant)
    if tenant.exists():
        if not overwrite:
            raise FileExistsError(f"output already exists: {tenant}; use --overwrite")
        shutil.rmtree(tenant)
    tenant.mkdir(parents=True, exist_ok=True)
    bundle = {
        "config": output["config"],
        "data": output["data"],
        "pages": {"home": output["home"], "menu": output["menu"]},
        "assets": output["assets"],
    }
    (tenant / "tenant.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tenant


def convert_all(records: list[dict[str, Any]], root: Path, overwrite: bool, client: Any | None = None, *, enrich: bool = False) -> list[Path]:
    paths = []
    for index, record in enumerate(records, 1):
        LOGGER.info("Converting record %d/%d: %s", index, len(records), record.get("title", "Untitled"))
        paths.append(write_output(convert(record, client, enrich=enrich), root, overwrite))
    return paths


def run(input_path: Path, root: Path, overwrite: bool, *, enrich: bool = False) -> list[Path]:
    records = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records or not all(isinstance(record, dict) for record in records):
        raise ValueError("input must be a non-empty JSON array of objects")
    paths = convert_all(records, root, overwrite, enrich=enrich)
    if enrich:
        input_path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert all Google Maps scraper records into Kofeo tenants")
    parser.add_argument("input", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--enrich", action="store_true", help="Scrape full Google Maps photo gallery before converting")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    LOGGER.info("Reading scraper input from %s", args.input)
    for path in run(args.input, Path.cwd(), args.overwrite, enrich=args.enrich):
        print(path)


if __name__ == "__main__":
    main()
