from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "daily.yml"


class DailyWorkflowConfigurationTests(unittest.TestCase):
    def test_source_evidence_output_uses_real_newline(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            'output.write("valid=" + ("true" if valid else "false") + "\\n")',
            workflow,
        )
        self.assertNotIn(
            'output.write("valid=" + ("true" if valid else "false") + "\\\\n")',
            workflow,
        )

    def test_upload_ledger_is_restored_and_persisted(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Restore persistent cross-run upload ledger", workflow)
        self.assertIn("gh run download", workflow)
        self.assertIn("name: bqi-upload-ledger", workflow)
        self.assertIn("BQI_UPLOAD_LEDGER_PATH: input/upload-ledger.json", workflow)
        self.assertIn("retention-days: 90", workflow)
        production_step = workflow.split("Research daily trends and prepare review drafts or produce authorized videos", 1)[1]
        self.assertIn("BQI_UPLOAD_LEDGER_PATH: input/upload-ledger.json", production_step)

    def test_upload_ledger_restore_is_scoped_to_current_branch(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(".head_branch == \\\"${GITHUB_REF_NAME}\\\"", workflow)

    def test_manual_source_evidence_precedes_feed_fallback_and_fails_closed(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Refresh daily authorized source evidence feed", workflow)
        self.assertIn("BQI_SOURCE_EVIDENCE_FEED_URL", workflow)
        self.assertLess(
            workflow.index("Refresh daily authorized source evidence feed"),
            workflow.index("Check source evidence (invalid input blocks production)"),
        )
        self.assertIn("BQI_SOURCE_EVIDENCE_INPUT_JSON", workflow)
        self.assertIn("BQI_SOURCE_EVIDENCE_SECRET_JSON", workflow)
        self.assertIn(
            "# Explicit one-off input remains authoritative; never silently replace it.",
            workflow,
        )
        self.assertLess(
            workflow.index('candidates.append(("manual workflow input", manual))'),
            workflow.index('candidates.append(("fresh source feed", fallback.read_text'),
        )
        self.assertIn("if manual:", workflow)
        self.assertIn("if fallback.is_file():", workflow)
        self.assertIn('candidates.append(("repository secret fallback", secret))', workflow)

    def test_production_filters_sources_using_restored_upload_ledger(self):
        pipeline = (ROOT / "bqi_agent" / "pipeline.py").read_text(encoding="utf-8")
        self.assertIn("filter_reusable_source_ideas", pipeline)
        self.assertIn("BQI_UPLOAD_LEDGER_PATH", pipeline)
        self.assertIn("production_source_dedupe", pipeline)

    def test_public_upload_requires_release_gates(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("steps.deliverables.outputs.ready == 'true'", workflow)
        self.assertIn("steps.release_audit.outputs.public_ready == 'true'", workflow)
        self.assertIn("github.event_name == 'workflow_dispatch'", workflow)
        self.assertIn("inputs.publish == true", workflow)
        self.assertIn("default: false", workflow)
        self.assertNotIn("github.event_name == 'schedule' && inputs.publish == true", workflow)


if __name__ == "__main__":
    unittest.main()
