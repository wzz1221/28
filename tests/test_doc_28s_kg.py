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
from research_points.point2_temporal_kg.temporal.validate_doc_temporal_kg import (
    load_json,
    load_tsv,
    validate_doc_payload,
    write_reports,
)
from scripts.run_frontend_api import build_frontend_snapshot
from scripts.export_project_background_to_neo4j import (
    DEFAULT_SCENARIO_EDGES,
    DEFAULT_TEMPORAL_QUADS,
    DEFAULT_OUTPUT as NEO4J_CYPHER_PATH,
    build_cypher,
)

DOC_MARKDOWN_PATH = PROJECT_ROOT / "docs" / "项目背景.md"
ARTIFACTS = PROJECT_ROOT / "artifacts" / "generated"


def write_validation_report():
    result = validate_doc_payload(
        load_json(ARTIFACTS / "network_scenario" / "unmanned_kg.json"),
        load_json(ARTIFACTS / "temporal_task_kg" / "temporal_events.json"),
        load_tsv(ARTIFACTS / "temporal_task_kg" / "temporal_quads.tsv"),
        load_json(ARTIFACTS / "temporal_task_kg" / "temporal_graph.json"),
    )
    write_reports(
        result,
        ARTIFACTS / "temporal_task_kg" / "validation_report.json",
        ARTIFACTS / "temporal_task_kg" / "validation_report.md",
    )
    return result


class ProjectBackgroundKnowledgeGraphTest(unittest.TestCase):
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
        self.assertIn("战情", content)
        self.assertIn("高原多山单通路地形", content)
        self.assertIn("T+Y9", content)
        self.assertIn("封控与对峙", content)

    def test_scenario_graph_includes_environment_constraints_and_deployments(self):
        self.assertGreaterEqual(len(self.scenario["environment_constraints"]), 5)
        self.assertEqual(4, len(self.scenario["deployments"]))
        constraint_labels = {item["label"] for item in self.scenario["environment_constraints"]}
        self.assertIn("单通路地面机动约束", constraint_labels)
        self.assertIn("低空飞行与弹道航路受限", constraint_labels)
        red_deployments = [item for item in self.scenario["deployments"] if item["side"] == "red"]
        self.assertTrue(any(item["label"] == "一线" and item["unit_ids"] for item in red_deployments))
        self.assertTrue(any(item["label"] == "二线" and item["unit_ids"] for item in red_deployments))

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
            self.assertGreaterEqual(graph["metadata"].get("environment_constraint_count", 0), 5)
            rendered = json.dumps(graph, ensure_ascii=False)
            for forbidden in ("Sen" + "sor", "sen" + "sor", "has_" + "sen" + "sor", "传" + "感器"):
                self.assertNotIn(forbidden, rendered)
            self.assertTrue(graph["nodes"])
            self.assertTrue(graph["links"])

    def test_doc_event_table_parses_expected_timeline(self):
        self.assertEqual(14, self.temporal["event_count"])
        self.assertEqual(("T-K1", "任务受领与初始侦察"), (self.temporal["events"][0]["time_marker"], self.temporal["events"][0]["event_name"]))
        self.assertEqual(("T+Y9", "封控与对峙"), (self.temporal["events"][-1]["time_marker"], self.temporal["events"][-1]["event_name"]))
        self.assertEqual(14, self.temporal["state_change_count"])
        self.assertIn("action_type_label", self.temporal["events"][0])
        self.assertIn("state_changes", self.temporal["events"][0])

    def test_temporal_semantics_include_action_types_and_state_changes(self):
        fire_event = self.event("T")
        self.assertEqual("火力打击", fire_event["action_type_label"])
        state_descriptions = " ".join(item["description"] for item in fire_event["state_changes"])
        self.assertIn("蓝方火炮、防空、雷达", state_descriptions)

        regroup_event = self.event("T+Y1")
        self.assertEqual("受损重组", regroup_event["action_type_label"])
        regroup_descriptions = " ".join(item["description"] for item in regroup_event["state_changes"])
        self.assertIn("动态重构", regroup_descriptions)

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
        relations = {row[1] for row in temporal_result["quads"][1:]}
        self.assertIn("has_action_type", relations)
        self.assertIn("causes_state_change", relations)
        self.assertIn("affects_capability", relations)
        self.assertIn("has_environment", {row[1] for row in scenario_result["triples"]})
        forbidden = ("qos", "bandwidth", "latency", "reliability", "带宽", "时延", "可靠性", "sen" + "sor", "Sen" + "sor", "has_" + "sen" + "sor", "传" + "感器")
        rendered = "\n".join("\t".join(row) for row in rows).lower()
        self.assertFalse(any(item in rendered for item in forbidden))

    def test_frontend_snapshot_exposes_loop_reconfiguration_and_search(self):
        build_doc_temporal_kg(DEFAULT_DOCX_PATH)
        write_validation_report()
        snapshot = build_frontend_snapshot()
        point2 = snapshot["point2"]

        loop = point2["operationLoop"]
        self.assertEqual(["侦察", "通信", "打击", "评估", "重构"], [item["label"] for item in loop["stages"]])
        self.assertGreaterEqual(loop["coveredEventCount"], 10)

        reconfiguration = point2["reconfigurationEvents"]
        self.assertTrue(any(item["timeMarker"] == "T+Y1" for item in reconfiguration))

        search_index = point2["searchIndex"]
        self.assertEqual(14, search_index["eventCount"])
        self.assertGreaterEqual(search_index["entityCount"], 34)
        rendered_events = json.dumps(search_index["events"], ensure_ascii=False)
        rendered_entities = json.dumps(search_index["entities"], ensure_ascii=False)
        self.assertIn("动态重构", rendered_events)
        self.assertIn("单通路", rendered_entities)

    def test_frontend_snapshot_exposes_validation_and_rule_queries(self):
        build_doc_temporal_kg(DEFAULT_DOCX_PATH)
        write_validation_report()
        point2 = build_frontend_snapshot()["point2"]

        validation = point2["validation"]
        self.assertTrue(validation["available"])
        self.assertTrue(validation["passed"])
        self.assertEqual(14, validation["summary"]["event_count"])
        self.assertEqual(0, validation["summary"]["error_count"])

        queries = {item["id"]: item for item in point2["analysisQueries"]}
        self.assertIn("key_blue_targets", queries)
        self.assertIn("communication_recovery_units", queries)
        self.assertIn("environment_impacts", queries)
        self.assertTrue(any("通信" in item for item in queries["communication_recovery_units"]["answer"]))
        self.assertTrue(queries["environment_impacts"]["answer"])

    def test_neo4j_cypher_export_is_available(self):
        build_doc_temporal_kg(DEFAULT_DOCX_PATH)
        NEO4J_CYPHER_PATH.parent.mkdir(parents=True, exist_ok=True)
        NEO4J_CYPHER_PATH.write_text(build_cypher(DEFAULT_SCENARIO_EDGES, DEFAULT_TEMPORAL_QUADS), encoding="utf-8")
        self.assertTrue(NEO4J_CYPHER_PATH.exists())
        content = NEO4J_CYPHER_PATH.read_text(encoding="utf-8")
        self.assertIn("CREATE CONSTRAINT kgentity_id", content)
        self.assertIn("MERGE (n:KGEntity:Scenario", content)
        self.assertIn("HAS_EXECUTOR_CANDIDATE", content)
        self.assertIn("CAUSES_STATE_CHANGE", content)

        neo4j_export = build_frontend_snapshot()["point2"]["neo4jExport"]
        self.assertTrue(neo4j_export["available"])
        self.assertGreater(neo4j_export["sizeBytes"], 0)


if __name__ == "__main__":
    unittest.main()
