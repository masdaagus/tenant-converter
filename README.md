# UMKM Scraper-to-Tenant Converter

Convert Google Maps scraper records into Kofeo tenant data for the Store Front template.

The converter reads a scraper JSON array and, for every record, writes:

```txt
result/{tenant-slug}/
  tenant.json
```

`tenant.json` contains the root keys in this order: `config`, `data`, `pages`, and `assets`. `pages` contains `home` followed by `menu`.

Store Front currently uses a separate five-file tenant contract. Converting `tenant.json` into that source layout, copying it into `src/tenants/{tenant-slug}/`, and integrating it remain manual and out of scope.

## Menjalankan converter

Requirement: Python 3.11 atau lebih baru.

Buat virtual environment dan install dependency dari root project:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Siapkan environment variable OpenAI:

```bash
export OPENAI_API_KEY="..."
export OPENAI_MODEL="..."
export IMAGE_MODEL="..."
# Opsional untuk custom gateway:
export OPENAI_BASE_URL="..."
```

Jalankan converter dengan file input berupa JSON array yang berisi object record Google Maps:

```bash
python3 main.py <input.json> [--overwrite] [--enrich]
```

Contoh:

```bash
python3 main.py cleaners/data.json --overwrite
```

Argumen yang tersedia:

- `input` wajib diisi dengan path file JSON input.
- `--overwrite` menimpa folder tenant yang sudah ada di `result/`.
- `--enrich` mengambil galeri foto Google Maps lengkap sebelum konversi.
- `--help` menampilkan bantuan CLI.

Hasil konversi ditulis ke `result/{tenant-slug}/`.

## Google Maps Deduplication

Jalankan perintah dari root project. Script membaca semua file `*.json` dalam direktori input, menghapus record duplikat berdasarkan `cid` atau `place_id`, lalu menulis hasilnya sebagai satu JSON array.

### Menjalankan dengan path default

```bash
python3 cleaners/dedupe_gmaps.py
```

Path default:

- Input: `resource/gmaps-scraper/`
- Output: `cleaners/data.json`

### Menentukan input dan output

```bash
python3 cleaners/dedupe_gmaps.py \
  --input resource/gmaps-scraper \
  --output cleaners/data-2.json
```

- `--input` harus menunjuk ke direktori yang berisi file JSON.
- `--output` harus menunjuk ke file JSON dalam direktori yang sudah tersedia.
- Setiap file input harus berisi JSON array dengan object sebagai setiap elemennya.

### Melihat opsi CLI

```bash
python3 cleaners/dedupe_gmaps.py --help
```

## Source of truth

Before changing the converter, read these files in the target project:

- `src/templates/kofeo/types/index.ts` — exact tenant data shape
- `src/templates/kofeo/lib/validate-data.ts` — runtime validation rules
- `src/templates/kofeo/lib/resolve-data.ts` — how IDs are resolved for the UI

This repository's `docs/templates-rules.md` and `docs/tenant-data-rules.md` explain the same architecture and authoring rules. The target project's TypeScript contract wins if they differ.

`expected/` is the structural role model for the current downstream Store Front contract. Every field and section represented there must be present and non-empty in the corresponding `tenant.json` paths (`config`, `data`, `pages.home`, `pages.menu`, and `assets`), unless the target Kofeo contract explicitly makes that field optional.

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
| `thumbnail` | `config.thumbnail` (normalized), also `assets.assets[]` |
| `latitude` / `longitude` | `config.latitude` / `config.longitude` (float or null) |
| `complete_address.city` | `config.city` |
| `review_rating` | `config.reviewRating` (float or null) |
| `website` | `config.website` |
| `user_reviews[]` | `data.reviews[]` |
| `images[]`, `thumbnail` | `assets.assets[]` |
| enabled `about[].options[]` | homepage features grounded in real facilities |

Use `open_hours` nowhere: the current Kofeo contract has no destination for it.

## Products

When scraper images titled `Menu` exist, they are OCR'd first (`IMAGE_MODEL`). OCR item names and prices are locked as printed — they may fall outside `price_range` — and OpenAI only pads the remaining category/product quotas.

Without menu images, mine menu-item candidates from `user_reviews[].Description`, `user_reviews[].text_original`, and meaningful `images[].title` values. Ignore gallery labels such as `All`, `Latest`, `Videos`, `Menu`, `Vibe`, `By owner`, and `Street View & 360°`.

Use mined names first. OpenAI may create additional products only when required to fill the categories and page sections expected by the Kofeo tenant shape. If `price_range` is present and parseable, invented (non-OCR) prices must stay within it.

## Assets

Use scraper `images[]` and `thumbnail` first. Create stable kebab-case asset IDs and reference them through `assetId` or `assetIds`; never put raw image URLs in `pages.home` or `pages.menu`.

If scraper images are insufficient for the required Kofeo sections, the home slots are padded with gallery images from `resource/assets.json`, and product images are assigned from its category buckets (e.g. drink → coffee/non-coffe). No external image search is performed.

## OpenAI

Use the official Python `openai` SDK for generated content. Read credentials and model choice from environment variables:

```bash
OPENAI_API_KEY=
OPENAI_MODEL=
IMAGE_MODEL=
OPENAI_BASE_URL=   # optional: custom gateway
```

`IMAGE_MODEL` is used for vision OCR of scraper images titled `Menu`. When those images exist, products are grounded on the board first; the text model pads to the required category/product quotas. Without menu images (or when OCR fails — it is non-fatal), enrichment falls back to review/image-title mining.

Request structured JSON where possible. Validate generated values before assembling output: required strings must be non-empty, prices must obey available bounds, and every referenced ID must exist.

## Required validation

Before a conversion is complete, verify:

- `config.template` is `kofeo` and `config.slug` matches the folder name.
- All fields and sections required by the Kofeo contract and represented by `expected/` are populated.
- Every `assetId`, `assetIds[]`, `categoryId`, `productIds[]`, and `reviewIds[]` resolves to existing data.
- `pages.home` and `pages.menu` contain no raw image URLs.
- After manually converting `tenant.json` into the target project's current five-file source layout, `rtk tsc --noEmit && rtk lint` passes.

## Scope

The converter creates tenant data only. Tenant registration in `src/lib/get-tenant.ts` and deployment remain manual. Do not build external platform scraping, automatic tenant registration, or a CMS.

