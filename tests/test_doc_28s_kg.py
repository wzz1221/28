from __future__ import annotations

import sys
import json
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from perception.scenario.build_doc_scenario_kg import (
    BLUE_NETWORK_KG_JSON_PATH,
    DEFAULT_DOCX_PATH,
    RED_NETWORK_KG_JSON_PATH,
    build_doc_scenario_kg,
    load_document_scenario,
)
from perception.temporal.build_doc_temporal_kg import build_doc_temporal_kg, build_events_payload

DOC_MARKDOWN_PATH = PROJECT_ROOT / "docs" / "28s-副本.md"


class Doc28sKnowledgeGraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = load_document_scenario(DEFAULT_DOCX_PATH)
        cls.temporal = build_events_payload(DEFAULT_DOCX_PATH)
        cls.unit_by_id = {unit["unit_id"]: unit for unit in cls.temporal["units"]}

    def unit_names(self, unit_ids):
        return [self.unit_by_id[unit_id]["unit_name"] for unit_id in unit_ids]

    def event(self, marker):
        return next(event for event in self.temporal["events"] if event["time_marker"] == marker)

    def test_doc_force_tables_parse_expected_unit_counts(self):
        blue_units = [unit for unit in self.scenario["units"] if unit["side"] == "blue"]
        red_units = [unit for unit in self.scenario["units"] if unit["side"] == "red"]
        self.assertEqual(12, len(blue_units))
        self.assertEqual(16, len(red_units))

    def test_markdown_document_exists_with_core_tables(self):
        self.assertTrue(DOC_MARKDOWN_PATH.exists())
        content = DOC_MARKDOWN_PATH.read_text(encoding="utf-8")
        self.assertIn("表1蓝方兵力总编成", content)
        self.assertIn("表3红方兵力总编成", content)
        self.assertIn("T+Y9", content)
        self.assertIn("封控与对峙", content)

    def test_red_and_blue_network_scenario_graphs_are_self_contained(self):
        build_doc_scenario_kg(DEFAULT_DOCX_PATH)
        for side, graph_path, expected_count in (
            ("red", RED_NETWORK_KG_JSON_PATH, 16),
            ("blue", BLUE_NETWORK_KG_JSON_PATH, 12),
        ):
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            self.assertEqual("doc_side_network_scenario_kg_v1", graph["metadata"]["schema_version"])
            self.assertEqual(side, graph["metadata"]["side"])
            self.assertEqual(expected_count, graph["metadata"]["unit_count"])
            self.assertEqual(expected_count, len(graph["units"]))
            self.assertEqual(expected_count, len(graph["table"]["rows"]))
            self.assertIn("ontology", graph)
            self.assertIn("classes", graph["ontology"])
            self.assertIn("object_properties", graph["ontology"])
            self.assertIn("data_properties", graph["ontology"])
            rendered = json.dumps(graph, ensure_ascii=False)
            for forbidden in ("Sen" + "sor", "sen" + "sor", "has_" + "sen" + "sor", "传" + "感器"):
                self.assertNotIn(forbidden, rendered)
            self.assertTrue(graph["nodes"])
            self.assertTrue(graph["links"])

    def test_doc_event_table_parses_expected_timeline(self):
        self.assertEqual(14, self.temporal["event_count"])
        self.assertEqual(("T-K1", "任务受领与初始侦察"), (self.temporal["events"][0]["time_marker"], self.temporal["events"][0]["event_name"]))
        self.assertEqual(("T+Y9", "封控与对峙"), (self.temporal["events"][-1]["time_marker"], self.temporal["events"][-1]["event_name"]))

    def test_candidate_selection_hits_required_events(self):
        initial_names = " ".join(self.unit_names(self.event("T-K1")["executor_candidate_unit_ids"]))
        self.assertTrue("卫星" in initial_names or "无人机" in initial_names)

        fire_event = self.event("T")
        fire_exec = " ".join(self.unit_names(fire_event["executor_candidate_unit_ids"]))
        fire_targets = " ".join(self.unit_names(fire_event["target_candidate_unit_ids"]))
        self.assertIn("无人值守火箭炮", fire_exec)
        self.assertIn("巡飞弹", fire_exec)
        self.assertIn("炮", fire_targets)
        self.assertTrue("高射炮" in fire_targets or "地空导弹" in fire_targets)
        self.assertIn("雷达", fire_targets)

        command_targets = " ".join(self.unit_names(self.event("T+Y4")["target_candidate_unit_ids"]))
        self.assertIn("指挥所", command_targets)

        communication_targets = " ".join(self.unit_names(self.event("T+Y5")["target_candidate_unit_ids"]))
        self.assertIn("通信节点车", communication_targets)

    def test_temporal_dependencies_are_linear_and_acyclic(self):
        events = self.temporal["events"]
        ids = [event["event_id"] for event in events]
        for index, event in enumerate(events):
            self.assertEqual([ids[index - 1]] if index else [], event["depends_on"])
            self.assertEqual([ids[index + 1]] if index < len(events) - 1 else [], event["precedes"])

    def test_generated_graphs_do_not_include_qos_relations(self):
        scenario_result = build_doc_scenario_kg(DEFAULT_DOCX_PATH)
        temporal_result = build_doc_temporal_kg(DEFAULT_DOCX_PATH)
        rows = scenario_result["triples"] + [tuple(row) for row in temporal_result["quads"][1:]]
        self.assertEqual(len(temporal_result["quads"][1:]), len({tuple(row) for row in temporal_result["quads"][1:]}))
        forbidden = ("qos", "bandwidth", "latency", "reliability", "带宽", "时延", "可靠性", "sen" + "sor", "Sen" + "sor", "has_" + "sen" + "sor", "传" + "感器")
        rendered = "\n".join("\t".join(row) for row in rows).lower()
        self.assertFalse(any(item in rendered for item in forbidden))


if __name__ == "__main__":
    unittest.main()
