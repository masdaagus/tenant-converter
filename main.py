from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from converter.assemble import assemble
from converter.enrich import enrich
from converter.facts import extract_facts
from converter.validate import validate

LOGGER = logging.getLogger("tenant-converter")


def convert(record: dict[str, Any], client: Any | None = None) -> dict[str, Any]:
    LOGGER.info("Extracting scraper facts")
    facts = extract_facts(record)
    LOGGER.info("Requesting OpenAI enrichment using configured model")
    generated = enrich(facts, client)
    LOGGER.info("Assembling Kofeo tenant files")
    output = assemble(facts, generated)
    LOGGER.info("Validating generated tenant")
    validate(output)
    return output


def write_output(output: dict[str, Any], root: Path, overwrite: bool) -> Path:
    tenant = root / "result" / output["slug"]
    LOGGER.info("Writing tenant files to %s", tenant)
    if tenant.exists() and not overwrite:
        raise FileExistsError(f"output already exists: {tenant}; use --overwrite")
    (tenant / "pages").mkdir(parents=True, exist_ok=True)
    for path, value in (("config.json", output["config"]), ("assets.json", output["assets"]), ("data.json", output["data"]), ("pages/home.json", output["home"]), ("pages/menu.json", output["menu"])):
        (tenant / path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tenant


def convert_all(records: list[dict[str, Any]], root: Path, overwrite: bool, client: Any | None = None) -> list[Path]:
    paths = []
    for index, record in enumerate(records, 1):
        LOGGER.info("Converting record %d/%d: %s", index, len(records), record.get("title", "Untitled"))
        paths.append(write_output(convert(record, client), root, overwrite))
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert all Google Maps scraper records into Kofeo tenants")
    parser.add_argument("input", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    LOGGER.info("Reading scraper input from %s", args.input)
    records = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records or not all(isinstance(record, dict) for record in records):
        raise ValueError("input must be a non-empty JSON array of objects")
    for path in convert_all(records, Path.cwd(), args.overwrite):
        print(path)


if __name__ == "__main__":
    main()
