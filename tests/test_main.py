import unittest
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


if __name__ == "__main__":
    unittest.main()
