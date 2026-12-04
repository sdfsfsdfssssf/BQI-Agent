import unittest
from unittest.mock import patch

from bqi_agent import stock_media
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


    @patch("bqi_agent.stock_media.search_pexels_videos")
    @patch("bqi_agent.stock_media.search_pixabay_videos")
    def test_stock_search_falls_back_to_pexels_when_pixabay_fails(self, pixabay, pexels):
        pixabay.side_effect = RuntimeError("Pixabay unavailable")
        pexels.return_value = [{
            "provider": "Pexels", "provider_video_id": "42",
            "source_url": "https://www.pexels.com/video/example/",
            "download_url": "https://videos.pexels.com/video-files/example.mp4",
            "license": "Pexels License",
        }]
        results, errors = stock_media.search_stock_videos("friends cooking")
        self.assertEqual(results[0]["provider"], "Pexels")
        self.assertTrue(any("Pixabay" in error for error in errors))

    @patch("bqi_agent.stock_media.urllib.request.urlopen")
    def test_pexels_uses_current_v1_video_search_endpoint(self, urlopen):
        import json
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({"videos": []}).encode("utf-8")
        urlopen.return_value = response
        stock_media.search_pexels_videos("friends cooking", api_key="test-key")
        request = urlopen.call_args.args[0]
        self.assertIn("https://api.pexels.com/v1/videos/search?", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "test-key")

    def test_requires_api_key(self):
        with self.assertRaisesRegex(RuntimeError, "PIXABAY_API_KEY"):
            search_pixabay_videos("friends laughing", api_key="")


if __name__ == "__main__":
    unittest.main()
