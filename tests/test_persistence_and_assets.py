import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from converter.assemble import assemble
from converter.enrich_images import enrich
from converter.facts import extract_facts


class PersistenceAndAssetsTest(unittest.TestCase):
    def test_enrich_prefers_specific_tab_and_highest_resolution(self):
        low_resolution = "https://lh3.googleusercontent.com/photo=w100-h100-k-no"
        high_resolution = "https://lh3.googleusercontent.com/photo=w800-h800-k-no"
        record = {"title": "Demo", "place_id": "place", "images": []}
        scraped = {"images": {"By Owner": [{"url": low_resolution, "width": 100, "height": 100}], "All": [{"url": high_resolution, "width": 800, "height": 800}], "Menu": [{"url": "https://lh3.googleusercontent.com/menu=w200-h200-k-no", "width": 200, "height": 200}]}}

        with patch("tools.scrape_gallery.scrape_place", return_value=scraped):
            enriched = enrich(record)

        self.assertEqual(enriched["images"], [
            {"image": high_resolution, "title": "By Owner"},
            {"image": "https://lh3.googleusercontent.com/menu=w200-h200-k-no", "title": "Menu"},
        ])
        facts = extract_facts(enriched)
        self.assertEqual([(item["name"], item["imgUrl"]) for item in facts["images"]], [
            ("By Owner", "https://lh3.googleusercontent.com/photo=w2000-h2000-k-no"),
            ("Menu", "https://lh3.googleusercontent.com/menu=w500-h500-k-no"),
        ])

    def test_enriched_records_overwrite_input_after_success(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.json"
            records = [{"title": "Demo", "images": []}]
            path.write_text(json.dumps(records), encoding="utf-8")

            def convert_all(values, *_args, **_kwargs):
                values[0]["images"] = [{"image": "enriched", "title": "All"}]
                return []

            with patch("main.convert_all", side_effect=convert_all):
                main.run(path, Path(directory), overwrite=True, enrich=True)

            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))[0]["images"], [{"image": "enriched", "title": "All"}])

    def test_assemble_keeps_unused_scraper_images_in_assets(self):
        facts = {
            "images": [{"id": f"image-{i:02d}", "name": f"Image {i}", "imgUrl": f"https://example.com/{i}.jpg", "type": "jpg"} for i in range(1, 23)],
            "reviews": [], "slug": "demo", "title": "Demo", "cid": "", "place_id": "", "thumbnail": "", "latitude": None,
            "longitude": None, "city": "City", "review_rating": None, "website": "", "phone": "", "whatsapp": "", "address": "", "maps_url": "", "price_range": None,
        }
        generated = {
            "categories": ["A", "B", "C"],
            "products": [{"name": f"{category}{i}", "category": category, "price": "Rp10", "description": "D", "ingredients": ["I"]} for category in ("A", "B", "C") for i in range(6)],
            "features": [{"title": str(i), "text": "T"} for i in range(3)],
            "brand": {"tagline": "T", "description": "D", "primary_color": "#000000", "accent_color": "#ffffff", "meta_title": "M", "meta_description": "M", "contact_label": "C"},
            "home": {key: key for key in ("hero_eyebrow", "hero_title", "hero_description", "about_heading", "about_description", "menu_heading", "feature_heading", "gallery_heading", "reservation_eyebrow", "reservation_heading", "reservation_description", "call_label", "direction_label", "location_heading", "location_description", "reviews_eyebrow", "reviews_heading", "reviews_description", "footer_heading")},
            "menu": {"heading": "M", "description": "D", "featured_cards": [{"title": str(i), "description": "D"} for i in range(3)]},
        }

        output = assemble(facts, generated)
        urls = {item["imgUrl"] for item in output["assets"]["assets"]}
        self.assertIn("https://example.com/22.jpg", urls)
        self.assertEqual(output["assets"]["assets"][0]["name"], "Image 1")
        self.assertEqual([len(block["productIds"]) for block in output["home"]["menuPreview"]["blocks"]], [5, 5])


if __name__ == "__main__":
    unittest.main()
