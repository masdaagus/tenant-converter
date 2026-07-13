import json
import tempfile
import unittest
from pathlib import Path

from main import convert, write_output


class ConverterTest(unittest.TestCase):
    def test_fixture_conversion(self):
        fixture = Path(__file__).parents[1] / "resource" / "scraper-example.json"
        record = json.loads(fixture.read_text(encoding="utf-8"))[0]
        output = convert(record)

        self.assertEqual(output["config"]["template"], "kofeo")
        self.assertEqual(output["config"]["contact"]["whatsapp"], "628113066881")
        self.assertTrue(output["data"]["products"])
        self.assertEqual(len(output["data"]["reviews"]), len(record["user_reviews"]))
        self.assertNotIn("http", json.dumps([output["home"], output["menu"]]))

        with tempfile.TemporaryDirectory() as directory:
            tenant = write_output(output, Path(directory), False)
            self.assertEqual(Path(directory) / "result" / output["slug"], tenant)
            self.assertEqual({"config.json", "assets.json", "data.json", "pages"}, {path.name for path in tenant.iterdir()})
            self.assertEqual({"home.json", "menu.json"}, {path.name for path in (tenant / "pages").iterdir()})


if __name__ == "__main__":
    unittest.main()
