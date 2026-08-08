from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIRECTORY = ROOT / "resource" / "gmaps-scraper"
OUTPUT_PATH = Path(__file__).with_name("data.json")


def dedupe_key(record: dict[str, Any], source: Path, index: int) -> tuple[str, str]:
    cid = str(record.get("cid") or "").strip()
    place_id = str(record.get("place_id") or "").strip()
    if cid:
        return "cid", cid
    if place_id:
        return "place_id", place_id
    return "source", f"{source.name}:{index}"


def compact_record(record: dict[str, Any]) -> dict[str, Any]:
    result = {key: value for key, value in record.items() if key != "popular_times"}
    result["about"] = [
        name.strip()
        for group in record.get("about") or []
        if isinstance(group, dict)
        for option in group.get("options") or []
        if isinstance(option, dict) and isinstance(name := option.get("name"), str) and name.strip()
    ]
    result["open_hours"] = [
        {str(day).lower(): "" if not hours or hours == ["Closed"] else ", ".join(map(str, hours))}
        for day, hours in (record.get("open_hours") or {}).items()
    ]
    result["user_reviews"] = [
        {
            "name": review.get("Name") or "",
            "description": review.get("Description") or "",
            "text_original": review.get("text_original") or "",
            "profile_picture": review.get("ProfilePicture") or "",
            "images": review.get("Images") or [],
        }
        for review in record.get("user_reviews") or []
        if isinstance(review, dict)
    ]
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=INPUT_DIRECTORY)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()
    input_directory = args.input.resolve()
    output_path = args.output.resolve()
    if not input_directory.is_dir():
        parser.error(f"input directory does not exist: {input_directory}")
    if not output_path.parent.is_dir():
        parser.error(f"output directory does not exist: {output_path.parent}")

    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for source in sorted(input_directory.glob("*.json")):
        data = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"{source} must contain a JSON array")
        for index, record in enumerate(data):
            if not isinstance(record, dict):
                raise ValueError(f"{source}[{index}] must be an object")
            key = dedupe_key(record, source, index)
            if key not in seen:
                seen.add(key)
                records.append(compact_record(record))
    output_path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(records)} unique records written to {output_path}")


if __name__ == "__main__":
    main()
