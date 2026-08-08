# Tenant generation rules

Use these rules to generate tenant data for the `kofeo` template.

The source of truth is `src/templates/kofeo/types/index.ts`. Runtime validation is owned by `src/templates/kofeo/lib/validate-data.ts` and selected through `config.template`. This document explains how to author matching tenant data; it does not define a separate schema.

General template architecture is documented in `src/templates/templates-rules.md`.

## Converter output

The converter writes one file per tenant:

```txt
result/{tenant-slug}/
  tenant.json
```

Its ordered root structure is:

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

## Current downstream Store Front contract

Store Front currently uses a separate five-file source layout:

```txt
src/tenants/<tenant-slug>/
  config.json
  assets.json
  data.json
  pages/
    home.json
    menu.json
```

Converting `tenant.json` into this layout, copying it into Store Front, and registering the tenant are manual and out of scope for the converter.

## Downstream file roles

### `config.json`

Global tenant identity and routing.

Use for:
- `slug`
- `template`
- brand name
- contact info
- theme tokens
- meta title/description
- nav links
- page slugs

Do not put page section content here.

### `assets.json`

Media registry only.

Shape:

```json
{
  "assets": [
    {
      "id": "hero-01",
      "name": "Hero image 01",
      "imgUrl": "image.webp",
      "type": "webp"
    }
  ]
}
```

Rules:
- Every image/icon must have stable `id`.
- `imgUrl` can be full URL, root-relative path, or legacy Webflow filename.
- Pages and data should reference assets by `assetId`, not raw image URL.
- Keep `name` human-readable.
- `type` is file extension without dot, e.g. `webp`, `png`, `jpg`, `svg`.

### `data.json`

Reusable business data.

Use for:
- categories
- products
- reviews

Rules:
- Product lives here once.
- Review lives here once.
- Pages reference products/reviews by ID.
- Product image uses `assetId`.

Shape:

```json
{
  "categories": [
    { "id": "food", "name": "Food" }
  ],
  "products": [
    {
      "id": "paneer-butter-masala",
      "categoryId": "food",
      "name": "Paneer Butter Masala",
      "price": "Rp.52.000",
      "description": "Paneer lembut dalam saus tomat butter yang creamy.",
      "ingredients": ["Paneer", "tomato puree", "butter", "cream"],
      "assetId": "product-paneer"
    }
  ],
  "reviews": [
    {
      "id": "savannah-nguyen",
      "title": "Every dish was bursting with flavor",
      "text": "Review text here.",
      "name": "Savannah Nguyen",
      "assetId": "review-savannah"
    }
  ]
}
```

### `pages/home.json`

Homepage content and layout references.

Use for:
- hero copy and hero asset IDs
- about section copy and image asset IDs
- menu preview cards and blocks
- features
- gallery asset IDs
- reservation CTA
- locations
- review IDs
- footer copy

Rules:
- Do not duplicate product objects here.
- `menuPreview.blocks[].productIds` must reference `data.json.products[].id`.
- `reviews.reviewIds` must reference `data.json.reviews[].id`.
- Use `assetId` or `assetIds`; do not put raw image URLs here.
- Menu preview image position is automatic by block index: even index image left, odd index image right.

### `pages/menu.json`

Menu page content and layout references.

Use for:
- menu page hero copy
- hero asset IDs
- today pick product ID
- category section order
- featured cards

Rules:
- `sections[].categoryId` must reference `data.json.categories[].id`.
- Products are shown by filtering `data.json.products` by category.
- Section theme alternates automatically by index.
- `hero.todayPickProductId` must reference `data.json.products[].id`.
- `featuredCards[].assetId` must reference `assets.json.assets[].id`.

## ID conventions

Use lowercase kebab-case.

Good:

```txt
hero-01
menu-category-seasonal
product-paneer
paneer-butter-masala
savannah-nguyen
```

Avoid:

```txt
Hero Image 1
IMG_001
product1
menuItemA
```

## Reference checklist

Before finishing new tenant, verify:

- Every `assetId` exists in `tenant.json` at `assets.assets[].id`.
- Every `assetIds[]` value exists in `tenant.json` at `assets.assets[].id`.
- Every `categoryId` exists in `tenant.json` at `data.categories[].id`.
- Every `productIds[]` value exists in `tenant.json` at `data.products[].id`.
- Every `reviewIds[]` value exists in `tenant.json` at `data.reviews[].id`.
- `config.template` is `kofeo`.
- `config.slug` matches tenant folder name.
- `config.pages.products.slug` matches intended menu route.

## Do not

- Do not put page content in `config`.
- Do not duplicate products inside `pages.home` or `pages.menu`.
- Do not duplicate reviews inside `pages.home` or `pages.menu`.
- Do not put raw image URLs in `pages.home` or `pages.menu`.
- Do not use array tuples for products, reviews, or menu cards.
- Do not use offset/limit for homepage menu preview.
- Do not invent IDs without adding matching source data.

## Manual downstream integration steps

These Store Front integration steps operate on its current five-file contract and are not performed by the converter.

1. Copy `src/tenants/example/` to `src/tenants/<tenant-slug>/`.
2. Update `config.json` first.
3. Replace `assets.json` media registry.
4. Replace `data.json` categories, products, and reviews.
5. Update `pages/home.json` with page copy and ID references.
6. Update `pages/menu.json` with menu page copy and category order.
7. Register tenant in `src/lib/get-tenant.ts`.
8. Run:

```bash
rtk tsc --noEmit && rtk lint
```
