# Template Rules

Use `src/templates/kofeo/` as reference.

## Core rule

Template owns its tenant data contract, validation, resolution, and template components. Tenant folders only supply data matching that contract.

Template structure starts from `types/index.ts`.

Do not start from JSX. Define page data contract first, then validator, resolver, and components.

## Folder contract

```txt
src/templates/{template-name}/
├── HomeTemplate.tsx
├── ProductsTemplate.tsx
├── components/
├── lib/
│   ├── resolve-data.ts
│   └── validate-data.ts
└── types/
    └── index.ts
```

## `types/index.ts`

This file is the template contract.

It must define:

- raw asset types
- raw data types
- page structure types
- root `TemplateData` type
- resolved view types for components

Example from Kofeo:

```ts
export type KofeoTemplateData = {
  assets: KofeoAssetsFile;
  data: KofeoDataFile;
  pages: {
    home: KofeoHomePage;
    menu: KofeoMenuPage;
  };
};
```

`pages` controls available pages and their sections.

Example:

```ts
export type KofeoHomePage = {
  hero?: { title?: string; description?: string; assetIds?: string[] };
  about?: { heading?: string; description?: string; primaryAssetId?: string };
  menuPreview?: { heading?: string; blocks?: { title: string; productIds?: string[] }[] };
};
```

Each page key should map to sections/components rendered by the template.

## Data relationship rule

Use IDs in raw data.

Good:

```ts
assetId?: string;
productIds?: string[];
categoryId: string;
reviewIds?: string[];
```

Avoid embedding full objects inside page content.

Resolver connects IDs to full view data.

## Resolver rule

`lib/resolve-data.ts` converts raw `TemplateData` into component-ready view data.

Raw data:

```ts
assetId?: string;
```

Resolved data:

```ts
image?: TemplateImage;
```

Components should consume resolved view types, not raw tenant schema.

## Validation rule

`lib/validate-data.ts` validates template-specific tenant data.

Validation must check:

- required root objects exist
- arrays are arrays
- required string fields exist
- referenced IDs exist
- page section data shape matches `types/index.ts`

Invalid data should fail early with a clear tenant slug and path.

## Component rule

Components must follow page structure from `types/index.ts`.

Do not add route-level tenant branching.

Good:

```tsx
<Hero data={data} />
<About data={data} />
<Menu data={data} />
```

Avoid:

```tsx
{tenant.config.slug === "client-a" ? <ClientAHero /> : <Hero />}
```

Tenant differences belong in data/config, not template code branches.

## Template entry files

`HomeTemplate.tsx` and `ProductsTemplate.tsx` should:

- receive `TenantModule`
- cast `tenant.templateData` to template data type
- call resolver
- build one page data object
- render sections in fixed template order

Example pattern:

```tsx
const templateData = tenant.templateData as KofeoTemplateData;
const { content, assets, menu } = resolveKofeoHomeData(templateData);
```

## Asset rule

Assets live in `templateData.assets`.

Page/content types should reference assets by `assetId` or `assetIds`.

Resolver should map them into images with `src` and optional `alt`.

## Registry rule

New template must be registered in `src/lib/get-template.ts` with:

- `HomeTemplate`
- `ProductsTemplate`
- `createTenant`, which validates template data and builds `TenantModule`

Add its name to `TenantTemplate` in `src/lib/types/config.ts`.

Tenant source imports belong in `src/lib/get-tenant.ts`. That loader only loads config and raw files; template-specific validation belongs to `createTenant`.

Template name must match `config.template`.

## Naming rule

Use template prefix for template-specific types and functions.

Example:

```ts
KofeoTemplateData
resolveKofeoHomeData
validateKofeoTemplateData
```

## Styling rule

Keep template styling inside template components.

Use existing project stack:

- Next.js App Router
- React
- TypeScript
- Tailwind CSS v4

Do not add dependencies unless existing project already uses them.

## Before creating a new template

1. Design `types/index.ts`.
2. Define pages and section data.
3. Define raw data and relations by ID.
4. Define resolved view types.
5. Write validator.
6. Write resolver.
7. Write page templates.
8. Register the complete template definition.
9. Run `pnpm lint`.
