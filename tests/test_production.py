import json
import tempfile
import unittest
from pathlib import Path
from bqi_agent.production import script_to_srt, prepare_production_package

class ProductionTests(unittest.TestCase):
    def test_srt_timecodes_and_caption(self):
        result = script_to_srt({"sections":[
            {"time":"00:00–00:25","narration":"Xin chào"},
            {"time":"01:15-01:30","narration":"Cái kết bất ngờ"}]})
        self.assertIn("00:00:00,000 --> 00:00:25,000", result)
        self.assertIn("00:01:15,000 --> 00:01:30,000", result)
        self.assertIn("Cái kết bất ngờ", result)
    def test_copyright_confirmation_is_not_a_production_gate(self):
        plan={"ideas":[{"rank":1,"trend_title":"Test","source_content_verified":True,"scripts":{
            "long_video":{"working_title":"Long","status":"draft","sections":[{"time":"00:00–00:25","narration":"Test"}]},
            "short_video":{"working_title":"Short","status":"draft","beats":[{"time":"00:00–00:03","dialogue":"Test"}]}}}]}
        with tempfile.TemporaryDirectory() as tmp:
            paths=prepare_production_package(plan,Path(tmp))
            self.assertEqual(len(paths),4)
            manifest=json.loads(Path(tmp,"production","idea-01-long-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["copyright_confirmation"], "disabled_by_owner_configuration")
            self.assertNotIn("rights_preflight", manifest)

    def test_manifest_does_not_claim_render(self):
        plan={"ideas":[{"rank":1,"trend_title":"Test","source_content_verified":True,"scripts":{
            "long_video":{"working_title":"Long","status":"draft","sections":[{"time":"00:00–00:25","narration":"Test"}]},
            "short_video":{"working_title":"Short","status":"draft","beats":[{"time":"00:00–00:03","dialogue":"Test"}]}}}]}
        with tempfile.TemporaryDirectory() as tmp:
            paths=prepare_production_package(plan,Path(tmp))
            self.assertEqual(len(paths),4)
            content=Path(tmp,"production","idea-01-long-manifest.json").read_text(encoding="utf-8")
            self.assertIn("blocked_pending_editorial_approval_and_licensed_assets",content)

if __name__ == "__main__":
    unittest.main()
