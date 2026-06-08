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

from perception.scenario.scenario_loader import load_tasks
from perception.temporal.build_temporal_kg import (
    artifact_paths,
    build_temporal_kg,
    compact_time_marker,
    resolve_instance_path,
    semantic_artifact_paths,
    time_semantics,
)
from perception.temporal.instantiate_threads import instantiate
from perception.temporal.validate_temporal_kg import validate_payload


class Point2TemporalGovernanceTest(unittest.TestCase):
    def test_time_semantics_and_filename_marker(self):
        self.assertEqual("local_naive", time_semantics("2026-04-09T13:00:00"))
        self.assertEqual("offset_aware", time_semantics("2026-04-09T13:00:00+08:00"))
        self.assertEqual("20260409T130000", compact_time_marker("2026-04-09T13:00:00"))
        self.assertEqual("20260409T130000_p0800", compact_time_marker("2026-04-09T13:00:00+08:00"))
        self.assertEqual("20260409T130000_m0500", compact_time_marker("2026-04-09T13:00:00-05:00"))

    def test_all_task_region_pairs_generate_valid_temporal_payload(self):
        for task in load_tasks().values():
            for region in "ABCD":
                instance = instantiate(task["task_id"], region)
                generated = build_temporal_kg("2026-04-09T13:00:00", instance)
                result = validate_payload(instance, generated["events_payload"], generated["quads"])
                self.assertTrue(result["passed"], result["errors"])
                self.assertEqual(7, generated["events_payload"]["event_count"])

    def test_quads_include_explanation_relations_without_duplicates(self):
        instance = instantiate("协同打击", "A")
        generated = build_temporal_kg("2026-04-09T13:00:00", instance)
        rows = generated["quads"][1:]
        relations = {row[1] for row in rows}
        self.assertEqual(len(rows), len({tuple(row) for row in rows}))
        for relation in (
            "depends_on", "precedes", "has_source_candidate", "has_relay_candidate",
            "planned_start_at", "planned_end_at", "nominal_effective_bandwidth_bps",
            "max_delivery_latency_ms", "min_delivery_reliability",
        ):
            self.assertIn(relation, relations)

    def test_validation_detects_bad_quad_and_bad_time(self):
        instance = instantiate("协同打击", "A")
        generated = build_temporal_kg("2026-04-09T13:00:00", instance)
        broken_quads = generated["quads"] + [generated["quads"][1]]
        result = validate_payload(instance, generated["events_payload"], broken_quads)
        self.assertFalse(result["passed"])
        self.assertIn("quads", {error["category"] for error in result["errors"]})

        broken_payload = json.loads(json.dumps(generated["events_payload"]))
        broken_payload["events"][1]["planned_start_time"] = "2026-04-09T12:00:00"
        result = validate_payload(instance, broken_payload, generated["quads"])
        self.assertFalse(result["passed"])
        self.assertIn("time", {error["category"] for error in result["errors"]})

    def test_named_artifact_paths_include_planned_time(self):
        instance = instantiate("协同打击", "A")
        payload = build_temporal_kg("2026-04-09T13:00:00+08:00", instance)["events_payload"]
        events_path, quads_path, report_path = artifact_paths(payload)
        self.assertTrue(events_path.name.endswith("_20260409T130000_p0800.json"))
        self.assertTrue(quads_path.name.endswith("_20260409T130000_p0800.tsv"))
        self.assertTrue(report_path.name.endswith("_20260409T130000_p0800.txt"))
        graph_path, ontology_path = semantic_artifact_paths(payload)
        self.assertTrue(graph_path.name.endswith("_20260409T130000_p0800.json"))
        self.assertTrue(ontology_path.name.endswith("_20260409T130000_p0800.ttl"))

    def test_temporal_graph_and_ontology_include_complete_network_parameter_view(self):
        instance = instantiate("协同打击", "A")
        generated = build_temporal_kg("2026-04-09T13:00:00", instance)
        graph = generated["graph"]
        links = {(item["source"], item["relation"], item["target"]) for item in graph["links"]}
        first_step = instance["steps"][0]
        step_ref = f"Step:{first_step['step_id']}"
        self.assertIn((f"Task:{instance['task']['task_id']}", "has_thread", f"Thread:{instance['thread_id']}"), links)
        self.assertIn((step_ref, "has_time_interval", f"TimeInterval:event_{first_step['step_id']}"), links)
        for node_id in first_step["all_source_sender_node_ids"]:
            self.assertIn((step_ref, "has_source_candidate", f"Node:{node_id}"), links)
        for node_id in first_step["relay_candidate_node_ids"]:
            self.assertIn((step_ref, "has_relay_candidate", f"Node:{node_id}"), links)
        ontology = generated["ontology_text"]
        self.assertIn("@prefix time: <http://www.w3.org/2006/time#>", ontology)
        self.assertIn("time:Interval", ontology)
        self.assertIn("time:hasBeginning", ontology)
        self.assertIn("time:hasEnd", ontology)

    def test_explicit_instance_has_priority(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "custom.json"
            path.write_text("{}", encoding="utf-8")
            self.assertEqual(path, resolve_instance_path(str(path), "ignored", "ignored", "auto"))


if __name__ == "__main__":
    unittest.main()
