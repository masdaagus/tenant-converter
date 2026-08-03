import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from openai import APITimeoutError

from converter.enrich import enrich


class Responses:
    def __init__(self, output):
        self.output = output
        self.calls = 0

    def create(self, **_kwargs):
        self.calls += 1
        if self.calls == 1:
            raise APITimeoutError(request=SimpleNamespace())
        return SimpleNamespace(output_text=json.dumps(self.output))


class EnrichTest(unittest.TestCase):
    def test_retries_once_after_transient_timeout(self):
        output = {
            "brand": {"description": "Short description"},
            "home": {"hero_title": "Short title"},
            "categories": ["A", "B", "C"],
            "products": [
                {"name": f"P{i}", "category": category, "price_value": 10}
                for category in ("A", "B", "C") for i in range(6)
            ],
        }
        responses = Responses(output)
        facts = {key: None for key in ("title", "category", "address", "city", "rating", "price_range", "price_range_raw", "facilities", "image_titles", "product_evidence")}
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test", "OPENAI_MODEL": "test"}), patch("converter.enrich.time.sleep") as sleep:
            self.assertEqual(enrich(facts, SimpleNamespace(responses=responses)), output)
        self.assertEqual(responses.calls, 2)
        sleep.assert_called_once_with(5)


if __name__ == "__main__":
    unittest.main()
