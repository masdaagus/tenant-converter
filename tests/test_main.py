import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import main


class ConvertTest(unittest.TestCase):
    def test_convert_calls_content_enrichment(self):
        record = {"title": "Demo", "thumbnail": "https://example.com/demo.jpg"}
        generated = {"generated": True}
        output = {"slug": "demo"}

        with (
            patch("main.extract_scraped_menu", return_value=None),
            patch("main.generate_content", return_value=generated) as generate_content,
            patch("main.assemble", return_value=output) as assemble,
            patch("main.validate") as validate,
        ):
            self.assertEqual(main.convert(record), output)

        generate_content.assert_called_once()
        assemble.assert_called_once()
        validate.assert_called_once_with(output)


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

    def test_write_output_overwrites_entire_tenant_directory(self):
        output = {
            "slug": "demo",
            "config": {"name": "Before"},
            "data": {},
            "home": {},
            "menu": {},
            "assets": {},
        }

        with TemporaryDirectory() as directory:
            root = Path(directory)
            tenant = main.write_output(output, root, overwrite=False)
            (tenant / "config.json").write_text("stale", encoding="utf-8")
            output["config"]["name"] = "After"
            result = main.write_output(output, root, overwrite=True)
            files = sorted(path.relative_to(tenant).as_posix() for path in tenant.rglob("*") if path.is_file())
            bundle = json.loads((tenant / "tenant.json").read_text(encoding="utf-8"))

        self.assertEqual(result, tenant)
        self.assertEqual(files, ["tenant.json"])
        self.assertEqual(bundle["config"], {"name": "After"})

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


if __name__ == "__main__":
    unittest.main()
