from __future__ import annotations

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


def main() -> None:
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for source in sorted(INPUT_DIRECTORY.glob("*.json")):
        data = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"{source} must contain a JSON array")
        for index, record in enumerate(data):
            if not isinstance(record, dict):
                raise ValueError(f"{source}[{index}] must be an object")
            key = dedupe_key(record, source, index)
            if key not in seen:
                seen.add(key)
                records.append(record)
    OUTPUT_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(records)} unique records written to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
