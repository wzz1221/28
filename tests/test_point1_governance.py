from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.audit_point1 import EXPECTED_LINKS, audit_artifacts
from perception.common.paths import MESSAGE_KNOWLEDGE_BASE_PATH, POINT1_BASE_CONFIG_PATH, POINT1_SCENARIO_NODES_PATH
from perception.requirements.requirements_calculator import NetworkRequirementsCalculator
from perception.requirements.task_network import build_task_network
from perception.scenario.generate_unmanned_nodes import build_scenario_document, generate_nodes
from perception.scenario.scenario_loader import load_tasks
from perception.scenario.unmanned_task_planner import plan


class Point1GovernanceTest(unittest.TestCase):
    def test_same_seed_generates_identical_document(self):
        config = json.loads(POINT1_BASE_CONFIG_PATH.read_text(encoding="utf-8"))
        first = build_scenario_document(config, generate_nodes(config, seed=42), seed=42)
        second = build_scenario_document(config, generate_nodes(config, seed=42), seed=42)
        self.assertEqual(first, second)

    def test_fixed_snapshot_has_expected_size_and_links(self):
        config = json.loads(POINT1_BASE_CONFIG_PATH.read_text(encoding="utf-8"))
        scenario = json.loads(POINT1_SCENARIO_NODES_PATH.read_text(encoding="utf-8"))
        self.assertEqual(200, len(scenario["nodes"]))
        self.assertEqual(EXPECTED_LINKS, set(config["links"]))
        self.assertEqual("legacy_snapshot", scenario["metadata"]["snapshot_type"])
        self.assertIsNone(scenario["metadata"]["seed"])

    def test_all_task_region_pairs_have_consistent_layers(self):
        for task in load_tasks().values():
            for region in "ABCD":
                result = plan(task["task_id"], region)
                strict_ids = {node["id"] for node in result["strict_region_nodes"]}
                extended_ids = {node["id"] for node in result["extended_range_nodes"]}
                eligible_ids = {node["id"] for node in result["eligible_nodes"]}
                capable_ids = {node["id"] for node in result["capable_nodes"]}
                self.assertFalse(strict_ids & extended_ids)
                self.assertEqual(strict_ids | extended_ids, eligible_ids)
                self.assertLessEqual(capable_ids, eligible_ids)

    def test_scenario_can_be_inferred_or_explicit(self):
        auto = build_task_network("协同打击", "A", "auto")
        air = build_task_network("协同打击", "A", "air_scenario")
        land = build_task_network("协同打击", "A", "land_scenario")
        self.assertEqual(("air_scenario", "air_scenario", "auto"), self._scenario_tuple(auto))
        self.assertEqual(("air_scenario", "air_scenario", "explicit"), self._scenario_tuple(air))
        self.assertEqual(("land_scenario", "air_scenario", "explicit"), self._scenario_tuple(land))

    def test_artifact_audit_detects_stale_and_accepts_fresh_json(self):
        with tempfile.TemporaryDirectory() as directory:
            stale_path = Path(directory) / "stale.json"
            fresh_path = Path(directory) / "fresh.json"
            stale_path.write_text(json.dumps({"task": "old"}), encoding="utf-8")
            fresh_path.write_text(
                json.dumps(build_task_network("协同打击", "A", "auto"), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.assertEqual("stale", audit_artifacts([stale_path])[0]["status"])
            self.assertEqual("fresh", audit_artifacts([fresh_path])[0]["status"])

    def test_qos_output_separates_nominal_threshold_and_basis(self):
        calculator = NetworkRequirementsCalculator(str(MESSAGE_KNOWLEDGE_BASE_PATH))
        requirement = calculator.calculate_all_requirements("msg_E_engagement", "air_scenario")
        self.assertEqual(requirement["network_requirements"]["bandwidth_bps"], requirement["nominal_baseline"]["effective_bandwidth_bps"])
        self.assertIn("min_effective_bandwidth_bps", requirement["acceptance_thresholds"])
        self.assertEqual("conceptual_mapping_not_protocol_certification", requirement["engineering_basis"]["standard_alignment"])

    def test_large_payload_messages_use_external_bearer_summary(self):
        calculator = NetworkRequirementsCalculator(str(MESSAGE_KNOWLEDGE_BASE_PATH))
        for msg_id in ("msg_P_image", "msg_P_video", "msg_P_audio"):
            requirement = calculator.calculate_all_requirements(msg_id, "air_scenario")
            self.assertEqual("external_bearer_with_link16_summary", requirement["transport_mode"])
            self.assertLessEqual(requirement["payload_bits"], 4096)
            self.assertIn("note_zh", requirement["engineering_basis"])

    @staticmethod
    def _scenario_tuple(result):
        return result["selected_scenario"], result["inferred_scenario"], result["scenario_selection_mode"]


if __name__ == "__main__":
    unittest.main()
