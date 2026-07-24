# UMKM Scraper-to-Tenant Converter

Convert one Google Maps scraper record into a Kofeo tenant folder for the Store Front template.

The converter reads a scraper JSON array, uses its first record, and writes:

```txt
src/tenants/{tenant-slug}/
  config.json
  assets.json
  data.json
  pages/
    home.json
    menu.json
```

## Source of truth

Before changing the converter, read these files in the target project:

- `src/templates/kofeo/types/index.ts` — exact tenant data shape
- `src/templates/kofeo/lib/validate-data.ts` — runtime validation rules
- `src/templates/kofeo/lib/resolve-data.ts` — how IDs are resolved for the UI

This repository's `resource/templates-rules.md` and `resource/tenant-data-rules.md` explain the same architecture and authoring rules. The target project's TypeScript contract wins if they differ.

`expected/` is the structural role model. Every field and section present in its `config.json`, `assets.json`, `data.json`, `pages/home.json`, and `pages/menu.json` must be present and non-empty in generated output, unless the target Kofeo contract explicitly makes that field optional.

## Data priority

1. Use scraper data directly whenever it provides the needed fact.
2. Use OpenAI only to fill content the scraper does not provide, such as marketing copy, product descriptions, generated products, themes, and labels.
3. Ground every OpenAI request in the business name, category, address, facility tags, reviews, image titles, rating, price range, and mined product names from the scraper record.
4. Do not let generated content contradict known scraper facts.

Examples of direct mappings:

| Scraper field | Output |
|---|---|
| `title` | `config.name`, `config.brandName` |
| `address` / `complete_address` | `config.contact.address` |
| `phone` | `config.contact.phone`, normalized `config.contact.whatsapp` |
| `link` | `config.contact.mapsUrl` |
| `cid` | `config.cid` |
| `place_id` | `config.placeId` |
| `thumbnail` | `config.thumbnail` (normalized), also `assets.json` |
| `latitude` / `longitude` | `config.latitude` / `config.longitude` (float or null) |
| `complete_address.city` | `config.city` |
| `review_rating` | `config.reviewRating` (float or null) |
| `website` | `config.website` |
| `user_reviews[]` | `data.json.reviews[]` |
| `images[]`, `thumbnail` | `assets.json.assets[]` |
| enabled `about[].options[]` | homepage features grounded in real facilities |

Use `open_hours` nowhere: the current Kofeo contract has no destination for it.

## Products

First mine menu-item candidates from `user_reviews[].Description`, `user_reviews[].text_original`, and meaningful `images[].title` values. Ignore gallery labels such as `All`, `Latest`, `Videos`, `Menu`, `Vibe`, `By owner`, and `Street View & 360°`.

Use mined names first. OpenAI may create additional products only when required to fill the categories and page sections expected by the Kofeo tenant shape. If `price_range` is present and parseable, generated prices must stay within it.

## Assets

Use scraper `images[]` and `thumbnail` first. Create stable kebab-case asset IDs and reference them through `assetId` or `assetIds`; never put raw image URLs in page JSON.

If scraper images are empty or insufficient for the required Kofeo sections, search Unsplash for relevant images using the business category and grounded product/context terms. Read `UNSPLASH_ACCESS_KEY` from the environment. Never hardcode API keys.

## OpenAI

Use the official Python `openai` SDK for generated content. Read credentials and model choice from environment variables:

```bash
OPENAI_API_KEY=
OPENAI_MODEL=
IMAGE_MODEL=
UNSPLASH_ACCESS_KEY=
```

`IMAGE_MODEL` is used for vision OCR of scraper images titled `Menu`. When those images exist, products are grounded on the board first; the text model pads to the required category/product quotas. Without menu images, enrichment falls back to review/image-title mining.

Request structured JSON where possible. Validate generated values before assembling output: required strings must be non-empty, prices must obey available bounds, and every referenced ID must exist.

## Required validation

Before a conversion is complete, verify:

- `config.template` is `kofeo` and `config.slug` matches the folder name.
- All fields and sections required by the Kofeo contract and represented by `expected/` are populated.
- Every `assetId`, `assetIds[]`, `categoryId`, `productIds[]`, and `reviewIds[]` resolves to existing data.
- `pages/home.json` and `pages/menu.json` contain no raw image URLs.
- After copying output into the target project, `rtk tsc --noEmit && rtk lint` passes.

## Scope

The converter creates tenant data only. Tenant registration in `src/lib/get-tenant.ts` and deployment remain manual. Do not build external platform scraping, automatic tenant registration, or a CMS.

