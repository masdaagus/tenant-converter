# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Python tool that converts Google Maps scraper records into Kofeo tenant folders for the Store Front template. Each input record becomes a `result/{slug}/` folder with `config.json`, `assets.json`, `data.json`, `pages/home.json`, and `pages/menu.json`.

The generated output is authored against a contract that lives in a **separate target project** (the Store Front repo). When in doubt about the output shape, that project's TypeScript wins over anything in this repo:
- `src/templates/kofeo/types/index.ts` — the tenant data contract
- `src/templates/kofeo/lib/validate-data.ts` — runtime validation
- `src/templates/kofeo/lib/resolve-data.ts` — how IDs resolve for the UI

`expected/` is the structural role model: every field/section present there must be present and non-empty in generated output unless the Kofeo contract marks it optional. `AGENTS.md` and `README.md` hold the full authoring rules; `docs/` mirrors them.

## Commands

```bash
python main.py <scraper.json>              # convert every record in the array to result/{slug}/
python main.py <scraper.json> --overwrite  # replace existing result folders

python -m tools.extract_menu <img...> --output menu.md   # OCR menu images to Markdown (standalone)
python -m cleaners.dedupe_gmaps            # dedupe resource/gmaps-scraper/*.json into cleaners/data.json by cid/place_id
```

Input must be a **non-empty JSON array of objects**. `main.py` processes all records (not just the first, despite older doc phrasing). Sample inputs live in `resource/` (`demo.json`, `nesc.json`, `verte-cafe.json`) and `resource/gmaps-scraper/`. Beware `resource/gmaps-data/`: raw scraper dumps up to ~40 MB per file, referenced by no code — don't read them into context.

There is no test suite yet (`tests/` is empty) and no lint config in this repo. The `rtk tsc --noEmit && rtk lint` validation referenced in the docs runs in the **target Store Front project** after copying output there, not here. Prefix shell commands with `rtk` per the global RTK convention.

## Environment

Config is read from `.env` (or the process env) via a minimal `load_env`/`os.environ.setdefault` loader — not python-dotenv. Required:
- `OPENAI_API_KEY`, `OPENAI_MODEL` — text enrichment (`converter/enrich.py`)
- `IMAGE_MODEL` — vision OCR of menu-board images (`tools/extract_menu.py`)
- `OPENAI_BASE_URL` — optional; points the OpenAI SDK at a custom gateway

Unsplash is no longer used — image padding comes from the local `resource/assets.json` gallery (the only Unsplash code lives in `.archive/`).

The only runtime dependency is `openai>=1` (`pyproject.toml`; requires Python ≥3.11). The OpenAI **Responses API** with strict `json_schema` output is used throughout — not chat completions.

`.archive/` holds obsolete standalone generators that predate the current pipeline — reference only, not imported anywhere.

## Pipeline architecture

`main.py:convert()` runs a fixed four-stage pipeline per record. The stages are strictly ordered because each consumes the previous stage's output:

1. **`converter/facts.py:extract_facts`** — pure, no LLM. Turns one raw scraper record into a normalized `facts` dict. This is where all Google-Maps-specific knowledge lives: image URL normalization/dedup by identity (`normalize_google_image_url`, `image_identity`, `image_resolution` — upscales Google's `=w..-h..` URLs 2.5× and keeps the highest-res per identity), phone→Indonesian WhatsApp, price-range parsing, review/image-title mining into `product_evidence`, facility extraction from `about[]`, and selection of `menu_image_urls` (images titled "Menu"). Raises if there's no title or no usable images.

2. **`tools/extract_menu.py:normalize_menu`** — vision OCR, only if `facts["menu_image_urls"]` is non-empty. Downloads/encodes images and asks `IMAGE_MODEL` for a strict-schema menu. **OCR failure is non-fatal** — `main.py:extract_scraped_menu` catches and falls back to `None` (evidence mining).

3. **`converter/enrich.py:enrich`** — the text LLM call. Feeds a grounded subset of `facts` (+ `scraped_menu` if OCR succeeded) to `OPENAI_MODEL` under `SCHEMA`, then re-validates with `validate_enrichment`. Product rules branch on whether OCR menu data exists: with a menu, OCR item names/prices are *locked* and may fall outside `price_range`; without one, products are mined from evidence and every price must sit inside `price_range`. Hard invariants enforced here: brand description ≤10 words, hero title ≤4 words, ≥3 categories, ≥6 products **per category**.

4. **`converter/assemble.py:assemble`** — pure, no LLM. Combines `facts` + `generated` into the five output files. Key responsibilities: allocates the fixed `HOME_ASSET_IDS` slots from scraper images padded with `resource/assets.json` gallery images; assigns product images by mapping each product category to resource-asset buckets (`asset_categories`, e.g. drink→coffee/non-coffe); builds `config`, `home`, `menu` by slicing asset IDs through `take_assets` offsets. Pages reference data **only by ID** — never raw URLs.

5. **`converter/validate.py:validate`** — final gate. Walks `home`/`menu` collecting every `assetId`/`productIds`/`reviewIds`/`categoryId` reference and asserts each resolves against the registries; rejects any raw `http(s)://` URL in page JSON; rejects duplicate image identities within a page; re-checks the word-count and required-section invariants.

### Invariants to preserve when editing

- **Normalization boundaries**: assets only in `assets.json`; products/categories/reviews only in `data.json`; pages carry IDs only. `validate.py` will reject a raw URL leaking into a page.
- **All IDs are lowercase kebab-case** (`facts.slugify`, enforced by `validate.registry`'s `KEBAB_CASE`).
- The word-count and quota limits (10-word description, 4-word hero, 3 categories, 6 products/category, 3 features, 3 featured cards) are asserted in **both** `enrich.py` and `validate.py` — change both together.
- Scraper facts always take priority over LLM content; the LLM only fills non-factual copy and pads product quotas. Don't let generated values contradict known facts, and never use `open_hours` (Kofeo has no field for it).
- `HOME_ASSET_IDS` in `assemble.py` and the section slicing in `home`/`menu` are tightly coupled to the `expected/` structure and the Kofeo contract; changing one usually means changing the target project too.

## Scope

This tool produces tenant data only. Tenant registration (`src/lib/get-tenant.ts` in the target project) and deployment stay manual. Do not add cross-platform scraping, automatic registration, a CMS, or Kofeo component changes unless explicitly asked.
