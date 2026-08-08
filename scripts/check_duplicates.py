#!/usr/bin/env python3
"""Validate assets.json files have no duplicate images (same identity).

Usage:
    python scripts/check_duplicates.py result/*/assets.json
    python scripts/check_duplicates.py my-tenants/*/assets.json
    
Per tenant analysis:
    python scripts/check_duplicates.py --per-tenant my-tenants/*/assets.json
"""
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple


class AssetStats(NamedTuple):
    total_assets: int
    unique_identities: int
    max_resolution: int
    min_resolution: int
    avg_resolution: float


def image_identity(url: str) -> str:
    """Strip size suffix so two URLs of the same image compare equal."""
    return re.sub(r"=w\d+-h\d+(?:-k-no)?$", "", url)


def image_resolution(url: str) -> int:
    """Calculate resolution from URL. Returns width × height."""
    match = re.search(r"=w(\d+)-h(\d+)", url)
    return int(match.group(1)) * int(match.group(2)) if match else 0


def validate_no_duplicates(file_path: Path) -> tuple[bool, list[str], AssetStats]:
    """Validate assets.json has no duplicate images.
    
    Returns:
        (success: bool, errors: list[str], stats: AssetStats)
    """
    try:
        content = file_path.read_text(encoding="utf-8")
        data = json.loads(content)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        return False, [f"ERROR: Cannot read or parse file: {e}"], None
    
    # Handle different JSON structures
    if isinstance(data, list):
        assets = data
    elif isinstance(data, dict):
        assets = data.get("assets", [])
        if "assets" in data and isinstance(data["assets"], dict):
            assets = data["assets"].get("assets", [])
    else:
        return False, [f"ERROR: Unexpected JSON structure"], None
    
    if not assets:
        return True, ["Warning: No assets found"], AssetStats(0, 0, 0, 0, 0)
    
    seen_identities: dict[str, tuple[int, str]] = {}  # identity → (resolution, asset_name)
    errors: list[str] = []
    
    resolutions = []
    
    for asset in assets:
        if not isinstance(asset, dict):
            continue
            
        url = asset.get("imgUrl", asset.get("url", ""))
        if not url:
            continue
        
        identity = image_identity(url)
        res = image_resolution(url)
        name = asset.get("name", asset.get("id", "unknown"))
        
        resolutions.append(res)
        
        if identity in seen_identities:
            prev_res, prev_name = seen_identities[identity]
            errors.append(
                f"DUPLICATE: '{name}' shares identity with '{prev_name}'\n"
                f"  URL1: {url} ({res:,} pixels)\n"
                f"  URL2: {seen_identities[identity]} ({prev_res:,} pixels)"
            )
        else:
            seen_identities[identity] = (res, name)
    
    stats = AssetStats(
        total_assets=len(assets),
        unique_identities=len(seen_identities),
        max_resolution=max(resolutions) if resolutions else 0,
        min_resolution=min(resolutions) if resolutions else 0,
        avg_resolution=sum(resolutions)/len(resolutions) if resolutions else 0
    )
    
    success = len(errors) == 0
    return success, errors, stats


def format_stats(stats: AssetStats) -> str:
    """Format asset statistics for display."""
    lines = [
        f"\n📊 Asset Statistics:",
        f"  Total assets:       {stats.total_assets:,}",
        f"  Unique identities:  {stats.unique_identities:,}",
        f"  Max resolution:     {stats.max_resolution:,} pixels ({stats.max_resolution//1000}K)",
        f"  Min resolution:     {stats.min_resolution:,} pixels",
        f"  Avg resolution:     {stats.avg_resolution:,.0f} pixels",
    ]
    
    if stats.total_assets > stats.unique_identities:
        duplicates_found = stats.total_assets - stats.unique_identities
        lines.append(f"  ⚠️  Potential duplicates: {duplicates_found}")
    
    return "\n".join(lines)


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Validate assets.json files for duplicate images"
    )
    parser.add_argument("files", nargs="+", help="Paths to assets.json files")
    parser.add_argument("--per-tenant", action="store_true", 
                       help="Show per-tenant breakdown for each file")
    args = parser.parse_args()
    
    file_paths = [Path(f) for f in args.files]
    
    total_success = 0
    total_failures = 0
    
    for file_path in file_paths:
        print(f"\n{'='*60}")
        print(f"Checking: {file_path.name}")
        print(f"{'='*60}")
        
        success, errors, stats = validate_no_duplicates(file_path)
        
        if success:
            total_success += 1
            print(f"✅ {file_path.name}: PASSED - No duplicates found")
            
            if stats:
                print(format_stats(stats))
        else:
            total_failures += 1
            print(f"❌ {file_path.name}: FAILED - Found {len(errors)} issue(s)")
            print("\nErrors:")
            for error in errors[:5]:  # Show first 5 errors
                print(f"  └─ {error}\n")
            
            if len(errors) > 5:
                print(f"  ... and {len(errors) - 5} more errors")
            
            if stats:
                print(format_stats(stats))
    
    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"Total files checked:      {len(file_paths)}")
    print(f"✅ Passed:               {total_success}")
    print(f"❌ Failed:               {total_failures}")
    
    if total_failures > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
