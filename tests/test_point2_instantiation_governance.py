from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.audit_point2_instantiation import audit_artifacts
from perception.common.paths import TEMPORAL_TEMPLATE_PATH
from perception.requirements.task_network import build_task_network
from perception.scenario.scenario_loader import load_nodes, load_tasks
from perception.temporal.build_thread_templates import load_json, validate_template_structure
from perception.temporal.instantiate_threads import default_named_output, instantiate
import research_points.point2_temporal_kg.temporal.instantiate_threads as instantiate_module


class Point2InstantiationGovernanceTest(unittest.TestCase):
    def test_templates_are_dag_with_symmetric_dependencies(self):
        templates = load_json(TEMPORAL_TEMPLATE_PATH)
        self.assertEqual([], validate_template_structure(templates))
        self.assertEqual("point2_thread_templates_v2", templates["metadata"]["template_version"])

    def test_all_task_region_pairs_bind_source_sender(self):
        node_by_id = {node["node_id"]: node for node in load_nodes().values()}
        for task in load_tasks().values():
            for region in "ABCD":
                result = instantiate(task["task_id"], region)
                self.assertEqual([], result["unbound_step_ids"])
                for step in result["steps"]:
                    selected = node_by_id[step["selected_sender_node"]]
                    self.assertIn(step["msg_id"], selected["can_tx_messages"])
                    self.assertIn(step["link_type"], {link["id"] for link in selected["links"]})
                    self.assertFalse(set(step["all_source_sender_node_ids"]) & set(step["relay_candidate_node_ids"]))

    def test_explicit_scenario_metadata_is_preserved(self):
        result = instantiate("协同打击", "A", "land_scenario")
        self.assertEqual("land_scenario", result["scenario"])
        self.assertEqual("explicit", result["metadata"]["scenario_selection"]["mode"])
        self.assertEqual("air_scenario", result["metadata"]["scenario_selection"]["inferred_scenario"])

    def test_unbound_steps_fail_by_default_and_can_be_diagnosed(self):
        fake_task_network = build_task_network("协同打击", "A")
        fake_task_network["eligible_nodes"] = []
        fake_task_network["capable_nodes"] = []
        with patch.object(instantiate_module, "build_task_network", return_value=fake_task_network):
            with self.assertRaisesRegex(ValueError, "没有源发送节点"):
                instantiate_module.instantiate("协同打击", "A")
            result = instantiate_module.instantiate("协同打击", "A", allow_unbound=True)
        self.assertEqual(7, len(result["unbound_step_ids"]))

    def test_named_artifact_and_compat_content_can_match(self):
        result = instantiate("协同打击", "A")
        self.assertEqual(
            "thread_instances_coop_strike_A_air_scenario.json",
            default_named_output(result).name,
        )
        with tempfile.TemporaryDirectory() as directory:
            named_path = Path(directory) / default_named_output(result).name
            mirror_path = Path(directory) / "thread_instances.json"
            rendered = json.dumps(result, ensure_ascii=False, indent=2)
            named_path.write_text(rendered, encoding="utf-8")
            mirror_path.write_text(rendered, encoding="utf-8")
            self.assertEqual(named_path.read_text(encoding="utf-8"), mirror_path.read_text(encoding="utf-8"))
            self.assertEqual(["fresh", "fresh"], [item["status"] for item in audit_artifacts([mirror_path, named_path])])


if __name__ == "__main__":
    unittest.main()
