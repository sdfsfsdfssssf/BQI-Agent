import unittest
from bqi_agent.stock_media import scene_search_query, search_pixabay_videos


class StockMediaTests(unittest.TestCase):
    def test_maps_scene_to_relevant_search_query(self):
        self.assertEqual(
            scene_search_query({"visual": "Nhóm bạn cùng nhau nấu ăn trong bếp"}),
            "friends cooking together funny",
        )

    def test_requires_api_key(self):
        with self.assertRaisesRegex(RuntimeError, "PIXABAY_API_KEY"):
            search_pixabay_videos("friends laughing", api_key="")


if __name__ == "__main__":
    unittest.main()
