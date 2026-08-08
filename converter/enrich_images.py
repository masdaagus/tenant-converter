#!/usr/bin/env python3
"""Enrich records with full Google Maps photo gallery before tenant conversion.

Usage:
    python converter/enrich_images.py resource/demo.json
    python converter/enrich_images.py resource/demo.json --output resource/demo_enriched.json

For each record, uses tools.scrape_gallery to get ALL photos per gallery tab,
then merges into record["images"] (dedup by identity, highest resolution wins).
Specific tab labels take precedence over the catch-all All tab.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def image_identity(url: str) -> str:
    """Strip size suffix so two URLs of the same image compare equal."""
    return re.sub(r"=w\d+-h\d+(?:-k-no)?$", "", url)


def image_dimensions(item: dict) -> tuple[int, int]:
    """Extract width and height from image item, return (width, height).
    
    Priority order:
    1. Explicit width/height from scraped metadata
    2. Parse from URL parameters (=wXXX-hYYY-k-no)
    3. Missing dimensions returns (0, 0)
    """
    # Priority 1: Explicit dimensions from metadata
    if "width" in item and "height" in item:
        w = int(item.get("width") or 0)
        h = int(item.get("height") or 0)
        if w and h:
            return (w, h)
    
    # Priority 2: Extract from URL string
    url = item.get("image", "") or item.get("url", "")
    if not isinstance(url, str):
        return (0, 0)
    
    w_match = re.search(r"=w(\d+)", url)
    h_match = re.search(r"-h(\d+)", url)
    if w_match:
        w = int(w_match.group(1))
        h = int(h_match.group(1)) if h_match else w  # Square if only width given
        return (w, h)
    
    # Priority 3: Missing dimensions
    return (0, 0)


def image_resolution(item: dict) -> int:
    """Calculate resolution from image item. Returns width × height."""
    width, height = image_dimensions(item)
    return width * height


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

    new_items = []
    for label, items in label_urls.items():
        title = label.strip()
        for item in items:
            if isinstance(item, dict):
                new_items.append({"image": item.get("url", "") or "", "title": title, "width": item.get("width", 0), "height": item.get("height", 0)})
            elif isinstance(item, str):
                new_items.append({"image": item, "title": title})

    merged: dict[str, tuple[str, str, int]] = {}
    for item in [*record.get("images", []), *new_items]:
        if not isinstance(item, dict):
            continue
        url = item.get("image", "")
        if not url:
            continue
        identity = image_identity(url)
        title = str(item.get("title", "")).strip()
        res = image_resolution(item)
        existing = merged.get(identity)
        if not existing:
            merged[identity] = (url, title, res)
            continue
        best_url, best_title, best_res = existing
        if res > best_res:
            best_url, best_res = url, res
        if best_title.casefold() == "all" and title.casefold() != "all":
            best_title = title
        merged[identity] = (best_url, best_title, best_res)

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
