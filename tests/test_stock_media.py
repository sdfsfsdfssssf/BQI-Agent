import unittest
from bqi_agent.stock_media import scene_search_query, search_pixabay_videos


class StockMediaTests(unittest.TestCase):
    def test_maps_scene_to_relevant_search_query(self):
        self.assertEqual(
            scene_search_query({"visual": "Nhóm bạn cùng nhau nấu ăn trong bếp"}),
            "friends cooking together funny",
        )

    def test_maps_common_technology_and_school_scenes(self):
        self.assertEqual(
            scene_search_query({"visual": "Một sinh viên dùng điện thoại và mạng xã hội"}),
            "person using smartphone social media",
        )
        self.assertEqual(
            scene_search_query({"visual": "Sinh viên học tập trong lớp học"}),
            "students studying classroom school",
        )

    def test_unknown_scene_does_not_fall_back_to_generic_unrelated_footage(self):
        self.assertEqual(
            scene_search_query({"visual": "Một người lạ mở chiếc hộp bí ẩn dưới tầng hầm"}),
            "",
        )

    def test_vietnamese_keyword_inside_another_word_does_not_match(self):
        self.assertEqual(
            scene_search_query({"visual": "Cô gái phát hiện bí mật trong căn phòng tối"}),
            "",
        )

    def test_requires_api_key(self):
        with self.assertRaisesRegex(RuntimeError, "PIXABAY_API_KEY"):
            search_pixabay_videos("friends laughing", api_key="")


if __name__ == "__main__":
    unittest.main()
