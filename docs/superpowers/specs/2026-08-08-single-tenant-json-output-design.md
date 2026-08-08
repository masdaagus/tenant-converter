# Single Tenant JSON Output Design

## Goal

Replace the five generated tenant files with one file per tenant:

```txt
result/{tenant-slug}/tenant.json
```

This change applies only to this converter. Store Front integration remains out of scope.

## Output contract

`tenant.json` contains the existing payloads in this order:

```json
{
  "config": {},
  "data": {},
  "pages": {
    "home": {},
    "menu": {}
  },
  "assets": {}
}
```

The nested payload shapes remain unchanged. Pages continue to reference products, reviews, categories, and assets by ID. Raw image URLs remain forbidden in page payloads.

## Architecture and data flow

`assemble()` continues returning the current internal structure so enrichment, assembly, and validation remain unchanged. After validation, `write_output()` maps that structure into the single-file contract and writes `tenant.json` directly under the tenant folder.

No legacy `config.json`, `data.json`, `assets.json`, or `pages/*.json` files are generated.

## Error handling

Existing overwrite behavior remains unchanged: an existing tenant directory is rejected unless `--overwrite` is supplied. JSON serialization and filesystem errors continue to propagate to the CLI.

## Verification

Add persistence coverage that verifies:

- only `tenant.json` is generated;
- root key order is `config`, `data`, `pages`, `assets`;
- `pages` contains `home` and `menu`;
- payload values match the assembler output;
- overwrite behavior remains intact.

Update converter-facing documentation to describe the new generated layout while preserving notes that Store Front integration is manual and currently separate.
