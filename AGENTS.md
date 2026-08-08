# Agent Instructions

Instructions for coding agents that implement or modify this scraper-to-tenant converter.

## Purpose

Convert every record in a Google Maps scraper JSON array into a Kofeo tenant file:

```txt
result/{tenant-slug}/
  tenant.json
```

`tenant.json` contains `config`, `data`, `pages` (`home`, then `menu`), and `assets` in that root order.

## Read first

Read these before writing converter code:

1. `README.md` in this repository.
2. `docs/templates-rules.md` and `docs/tenant-data-rules.md`.
3. Target project files:
   - `src/templates/kofeo/types/index.ts`
   - `src/templates/kofeo/lib/validate-data.ts`
   - `src/templates/kofeo/lib/resolve-data.ts`

The target project's Kofeo TypeScript contract is authoritative. Do not invent fields, sections, or alternate file shapes.

## Required output

`expected/` defines the required output coverage. Generated `tenant.json` paths `config`, `data`, `pages.home`, `pages.menu`, and `assets` must contain all fields and sections represented there, with meaningful non-empty values, unless the authoritative Kofeo contract explicitly marks a field optional.

Keep data normalized:

- Assets belong only in `assets`.
- Products, categories, and reviews belong only in `data`.
- Pages refer to source data only by IDs.
- Never place a raw image URL in `pages.home` or `pages.menu`.
- All IDs use lowercase kebab-case.

## Data rules

Use scraper facts before generated content.

Copy or straightforwardly format these fields without an LLM:

- `title` to `config.name` and `config.brandName`
- `address` or formatted `complete_address` to `config.contact.address`
- `phone` to `config.contact.phone` and normalized Indonesian WhatsApp number
- `link` to `config.contact.mapsUrl`
- `cid` to `config.cid`
- `place_id` to `config.placeId`
- `thumbnail` to `config.thumbnail` (normalized) and `assets.assets[]`
- `latitude` / `longitude` to `config.latitude` / `config.longitude` (float or null)
- `complete_address.city` to `config.city`
- `review_rating` to `config.reviewRating` (float or null)
- `website` to `config.website` (empty string when missing)
- `user_reviews[]` to `data.reviews[]`; preserve reviewer name and review text
- scraper images and thumbnail to `assets.assets[]`

Use OpenAI only to fill content that the scraper cannot supply, including page copy, product descriptions, additional products, category presentation, theme values, labels, and other required non-factual fields. Every generated value must be grounded in the scraper record and must not contradict known facts.

Do not use `open_hours`: Kofeo has no current field for it.

## Products and prices

Before generating products, mine real product names from:

- `user_reviews[].Description`
- `user_reviews[].text_original`
- meaningful `images[].title` values

Ignore non-product gallery labels such as `All`, `Latest`, `Videos`, `Menu`, `Food & drink`, `Vibe`, `By owner`, and `Street View & 360°`.

Use mined product names first. Generate additional products only when needed to complete required categories or page sections. When scraper `price_range` can be parsed, generated prices must fall within its minimum and maximum values. Exception: items OCR'd from a menu board are locked as printed and may fall outside `price_range`.

## Images

Use scraper `images[]` and `thumbnail` first. When they do not provide enough assets for required Kofeo sections, pad from the local gallery in `resource/assets.json`: home slots take its gallery images, and product images come from its category buckets (e.g. drink → coffee/non-coffe). No external image search is performed.

## OpenAI

Use the official Python `openai` SDK.

```python
from openai import OpenAI

client = OpenAI()
```

Read `OPENAI_API_KEY`, `OPENAI_MODEL`, and `IMAGE_MODEL` from environment variables. `IMAGE_MODEL` powers menu-board vision OCR (`tools/extract_menu.py`) on scraper images titled `Menu`. When OCR succeeds, products must prefer those items and only invent pads to meet quotas; when no menu images exist or OCR fails, fall back to mining reviews and image titles. Request structured JSON where supported, then validate output before writing files. Never put API keys in code, fixtures, or generated tenant output.

## Verification

A conversion is complete only when:

- `config.slug` matches its folder name and `config.template` is `kofeo`.
- All required expected/Kofeo fields are populated.
- Every asset, category, product, and review reference resolves.
- `pages.home` and `pages.menu` contain no raw image URL.
- Target-project validation succeeds after manual conversion to its current downstream five-file contract: `rtk tsc --noEmit && rtk lint`.

## Out of scope

Store Front integration and conversion to its current downstream five-file contract remain manual. Do not build cross-platform enrichment, automatic tenant registration, a CMS, or changes to Kofeo template components unless explicitly requested.
