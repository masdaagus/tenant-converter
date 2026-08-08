# Single Tenant JSON Output Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace five generated tenant files with `result/{tenant-slug}/tenant.json`.

**Architecture:** Keep assembly and validation unchanged. Change only persistence to bundle existing payloads under `config`, `data`, `pages`, and `assets`, preserving that insertion order; update converter documentation accordingly.

**Tech Stack:** Python 3.11+, standard-library `json`, `pathlib`, and `unittest`.

## Global Constraints

- Output is one file per tenant: `result/{tenant-slug}/tenant.json`.
- Root key order is `config`, `data`, `pages`, `assets`.
- `pages` contains `home` followed by `menu`.
- Existing nested payload shapes and ID references remain unchanged.
- Do not generate the five legacy files.
- Store Front integration remains out of scope.
- Add no dependency and no unrelated refactor.

---

## File Structure

- Modify `main.py`: bundle the validated internal output and persist one JSON file.
- Modify `tests/test_main.py`: cover the single-file layout, payloads, key order, and overwrite guard.
- Modify `README.md`: document the generated layout and updated field references.
- Modify `docs/tenant-data-rules.md`: distinguish converter output from the current Store Front file contract.

### Task 1: Single-file persistence

**Files:**
- Modify: `main.py:46-54`
- Test: `tests/test_main.py`

**Interfaces:**
- Consumes: `write_output(output: dict[str, Any], root: Path, overwrite: bool) -> Path` with assembler keys `slug`, `config`, `data`, `home`, `menu`, and `assets`.
- Produces: `result/{slug}/tenant.json` containing `{config, data, pages: {home, menu}, assets}`; return value remains the tenant directory `Path`.

- [ ] **Step 1: Write failing persistence tests**

Add imports and tests using `TemporaryDirectory`:

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory


class WriteOutputTest(unittest.TestCase):
    def test_write_output_creates_single_tenant_json_in_required_order(self):
        output = {
            "slug": "demo",
            "config": {"slug": "demo"},
            "data": {"products": []},
            "home": {"hero": {}},
            "menu": {"hero": {}},
            "assets": {"assets": []},
        }

        with TemporaryDirectory() as directory:
            tenant = main.write_output(output, Path(directory), overwrite=False)
            files = sorted(path.relative_to(tenant).as_posix() for path in tenant.rglob("*") if path.is_file())
            raw = (tenant / "tenant.json").read_text(encoding="utf-8")
            bundle = json.loads(raw)

        self.assertEqual(files, ["tenant.json"])
        self.assertEqual(list(bundle), ["config", "data", "pages", "assets"])
        self.assertEqual(list(bundle["pages"]), ["home", "menu"])
        self.assertEqual(bundle["config"], output["config"])
        self.assertEqual(bundle["data"], output["data"])
        self.assertEqual(bundle["pages"]["home"], output["home"])
        self.assertEqual(bundle["pages"]["menu"], output["menu"])
        self.assertEqual(bundle["assets"], output["assets"])
        self.assertTrue(raw.endswith("\n"))

    def test_write_output_rejects_existing_tenant_without_overwrite(self):
        output = {
            "slug": "demo",
            "config": {},
            "data": {},
            "home": {},
            "menu": {},
            "assets": {},
        }

        with TemporaryDirectory() as directory:
            root = Path(directory)
            main.write_output(output, root, overwrite=False)
            with self.assertRaisesRegex(FileExistsError, "use --overwrite"):
                main.write_output(output, root, overwrite=False)
```

- [ ] **Step 2: Run tests and verify the layout test fails**

Run:

```bash
python3 -m unittest tests.test_main.WriteOutputTest -v
```

Expected: the first test fails because `tenant.json` does not exist and legacy files are generated; overwrite test passes.

- [ ] **Step 3: Implement minimal bundling in `write_output()`**

Replace page-directory creation and the legacy write loop with:

```python
    tenant.mkdir(parents=True, exist_ok=True)
    bundle = {
        "config": output["config"],
        "data": output["data"],
        "pages": {"home": output["home"], "menu": output["menu"]},
        "assets": output["assets"],
    }
    (tenant / "tenant.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
```

Keep the existing existence check, logging, and return value.

- [ ] **Step 4: Run focused tests**

Run:

```bash
python3 -m unittest tests.test_main.WriteOutputTest -v
```

Expected: both tests pass.

- [ ] **Step 5: Run the complete test suite**

Run:

```bash
python3 -m unittest discover -s tests -v
```

Expected: all tests pass.

### Task 2: Converter documentation

**Files:**
- Modify: `README.md:3-17,95-105,114-130,143-147,164-176`
- Modify: `docs/tenant-data-rules.md:1-21,173-208`

**Interfaces:**
- Consumes: the output contract implemented in Task 1.
- Produces: documentation that names `tenant.json` and its nested paths without claiming Store Front already consumes it.

- [ ] **Step 1: Update README output and field references**

Replace the generated tree with:

```txt
result/{tenant-slug}/
  tenant.json
```

Document the root structure as `config`, `data`, `pages.home`, `pages.menu`, then `assets`. Change generated-output references such as `assets.json.assets[]`, `data.json.reviews[]`, and page filenames to `tenant.json` paths (`assets.assets[]`, `data.reviews[]`, `pages.home`, and `pages.menu`). State explicitly that Store Front integration and conversion into its current source layout remain manual.

- [ ] **Step 2: Update tenant rules without misrepresenting the target contract**

Add a converter-output section showing:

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

Keep the separate-file Store Front contract as target-project context, but label it as the current downstream format rather than converter output. Update the converter-facing reference checklist to use nested `tenant.json` paths.

- [ ] **Step 3: Scan for stale generator claims**

Run:

```bash
rg -n 'writes:|result/\{tenant-slug\}|generated output|pages/home\.json|pages/menu\.json' README.md docs AGENTS.md
```

Expected: any remaining separate-file references clearly describe expected fixtures or the downstream Store Front contract, not generated output.

### Task 3: Final verification

**Files:**
- Verify: `main.py`
- Verify: `tests/test_main.py`
- Verify: `README.md`
- Verify: `docs/tenant-data-rules.md`

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces: tested, lint-clean converter changes.

- [ ] **Step 1: Run all Python tests**

```bash
python3 -m unittest discover -s tests -v
```

Expected: all tests pass.

- [ ] **Step 2: Run required repository checks**

```bash
rtk tsc --noEmit && rtk lint
```

Expected: both checks pass. If these checks require the unavailable target Store Front project, report that limitation exactly and do not claim success.

- [ ] **Step 3: Inspect the final diff**

```bash
git diff -- main.py tests/test_main.py README.md docs/tenant-data-rules.md docs/superpowers/specs/2026-08-08-single-tenant-json-output-design.md docs/superpowers/plans/2026-08-08-single-tenant-json-output.md
```

Expected: only the approved persistence contract, its tests, and related documentation changed. Do not commit unless explicitly requested.
