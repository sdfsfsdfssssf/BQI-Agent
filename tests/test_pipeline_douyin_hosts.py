import unittest

from bqi_agent.pipeline import _is_official_douyin_host


class PipelineDouyinHostTests(unittest.TestCase):
    def test_accepts_apex_and_official_subdomains(self):
        for host in ("douyin.com", "www.douyin.com", "v.douyin.com",
                     "m.douyin.com", "jingxuan.douyin.com"):
            with self.subTest(host=host):
                self.assertTrue(_is_official_douyin_host(host))

    def test_rejects_lookalike_hosts(self):
        for host in ("douyin.com.attacker.example", "notdouyin.com",
                     "evil-douyin.com", "douyin.example"):
            with self.subTest(host=host):
                self.assertFalse(_is_official_douyin_host(host))

    def test_normalizes_case_and_trailing_dot(self):
        self.assertTrue(_is_official_douyin_host("M.DOUYIN.COM."))
        self.assertFalse(_is_official_douyin_host("DOUYIN.COM.ATTACKER.EXAMPLE"))


if __name__ == "__main__":
    unittest.main()
