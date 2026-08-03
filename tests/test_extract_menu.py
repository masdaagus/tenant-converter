import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.extract_menu import normalize_menu


class Responses:
    def create(self, **_kwargs):
        content = """```json
{"COFFEE": [{"name": "Espresso", "price": 20}, {"name": "Latte", "price": "30", "description": "Milk coffee"}]}
```"""
        return SimpleNamespace(output=None, choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class ExtractMenuTest(unittest.TestCase):
    def test_normalizes_chat_completion_fallback(self):
        client = SimpleNamespace(responses=Responses())
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test", "IMAGE_MODEL": "test"}):
            menu = normalize_menu([], client)

        self.assertEqual(menu, {"categories": [{"name": "COFFEE", "items": [
            {"name": "Espresso", "price": "20", "description": ""},
            {"name": "Latte", "price": "30", "description": "Milk coffee"},
        ]}]})


if __name__ == "__main__":
    unittest.main()
