import unittest

from bqi_agent import control_tower


class ControlTowerTests(unittest.TestCase):
    def setUp(self):
        self.original_state = dict(control_tower._STATE)
        self.original_events = list(control_tower._EVENTS)
        self.original_agents = [dict(agent) for agent in control_tower._AGENTS]

    def tearDown(self):
        with control_tower._LOCK:
            control_tower._STATE.clear()
            control_tower._STATE.update(self.original_state)
            control_tower._EVENTS[:] = self.original_events
            control_tower._AGENTS[:] = self.original_agents

    def test_dashboard_discloses_that_it_does_not_upload(self):
        self.assertIn("It does not upload to YouTube", control_tower._PAGE)
        self.assertIn("publishing", control_tower._PAGE)

    def test_observed_stage_updates_progress_only_during_run(self):
        with control_tower._LOCK:
            control_tower._STATE.update(status="running", progress=1)
        control_tower._observe("render: started")
        snapshot = control_tower._snapshot()
        self.assertEqual(snapshot["progress"], 70)
        self.assertEqual(snapshot["phase"], "Video editing and render")
        engineer = next(a for a in snapshot["agents"] if a["name"] == "VIDEO ENGINEER")
        self.assertEqual(engineer["state"], "active")

    def test_stage_output_does_not_change_idle_progress(self):
        with control_tower._LOCK:
            control_tower._STATE.update(status="idle", progress=0, phase="Standby")
        control_tower._observe("upload: started")
        snapshot = control_tower._snapshot()
        self.assertEqual(snapshot["progress"], 0)
        self.assertEqual(snapshot["phase"], "Standby")

    def test_snapshot_has_eight_department_lanes(self):
        self.assertEqual(len(control_tower._snapshot()["agents"]), 8)


if __name__ == "__main__":
    unittest.main()
