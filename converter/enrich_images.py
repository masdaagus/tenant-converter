#!/usr/bin/env python3
"""Enrich records with full Google Maps photo gallery before tenant conversion.

Usage:
    python converter/enrich_images.py resource/demo.json
    python converter/enrich_images.py resource/demo.json --output resource/demo_enriched.json

For each record, uses tools.scrape_gallery to get ALL photos per gallery tab,
then merges into record["images"] (dedup by identity, highest resolution wins).
Existing images (Videos, Street View, By owner) are preserved.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def image_identity(url: str) -> str:
    """Strip size suffix so two URLs of the same image compare equal."""
    return re.sub(r"=w\d+-h\d+(?:-k-no)?$", "", url)


def image_resolution(url: str) -> int:
    """w × h from =wNNN-hNNN suffix, or 0 if missing."""
    match = re.search(r"=w(\d+)-h(\d+)", url)
    return int(match.group(1)) * int(match.group(2)) if match else 0


def normalize_title(raw: str) -> str:
    """Normalize gallery tab titles: lowercase then title-case for consistency."""
    return raw.strip().title()


def enrich(record: dict) -> dict:
    """Scrape full photo gallery and merge into record['images']."""
    place_id = record.get("place_id") or record.get("placeId")
    name = record.get("title") or record.get("name")
    if not place_id or not name:
        print("  SKIP: missing placeId or name")
        return record

    print(f"  Scraping: {name}")

    from tools.scrape_gallery import scrape_place

    try:
        scraped = scrape_place(place_id, name)
    except Exception as exc:
        print(f"  FAILED: {exc}")
        return record

    label_urls = scraped.get("images", {})
    if not label_urls:
        print("  No images from scrape")
        return record

    # Transform scrape output {label: [urls]} → demo.json format [{image, title}]
    new_items = []
    for label, urls in label_urls.items():
        title = normalize_title(label)
        for url in urls:
            new_items.append({"image": url, "title": title})

    # Merge: keep existing + new, dedup by identity, highest resolution wins
    merged: dict[str, tuple[str, str, int]] = {}  # identity → (url, title, res)
    for item in record.get("images", []):
        if not isinstance(item, dict):
            continue
        url = item.get("image", "")
        if not url:
            continue
        identity = image_identity(url)
        res = image_resolution(url)
        title = normalize_title(item.get("title", ""))
        if identity not in merged or res > merged[identity][2]:
            merged[identity] = (url, title, res)

    for item in new_items:
        url = item["image"]
        identity = image_identity(url)
        res = image_resolution(url)
        if identity not in merged or res > merged[identity][2]:
            merged[identity] = (url, item["title"], res)

    record["images"] = [{"image": url, "title": title} for url, title, _ in merged.values()]

    total = len(record["images"])
    n_labels = len(label_urls)
    n_scraped = sum(len(v) for v in label_urls.values())
    print(f"  Done: {total} images ({n_scraped} from {n_labels} tabs)")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich records with full Google Maps photos")
    parser.add_argument("input", type=Path, help="JSON array of records (e.g. demo.json)")
    parser.add_argument("--output", type=Path, help="Output path (default: <input>_enriched.json)")
    args = parser.parse_args()

    records = json.loads(args.input.read_text())
    if not isinstance(records, list):
        records = [records]

    output_path = args.output or args.input.with_stem(args.input.stem + "_enriched")

    for i, record in enumerate(records):
        print(f"[{i + 1}/{len(records)}]", end=" ")
        records[i] = enrich(record)

    output_path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    print(f"\n→ {output_path}")


if __name__ == "__main__":
    main()
