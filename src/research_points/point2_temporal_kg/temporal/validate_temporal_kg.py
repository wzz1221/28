import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Set

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import (
    TEMPORAL_OUTPUT_DIR,
    THREAD_EVENTS_PATH,
    THREAD_GRAPH_PATH,
    THREAD_INSTANCES_PATH,
    THREAD_ONTOLOGY_PATH,
    THREAD_QUADS_PATH,
    THREAD_VALIDATION_JSON_PATH,
    THREAD_VALIDATION_MD_PATH,
)
from perception.requirements.task_network import sha256_file
from perception.temporal.build_temporal_kg import (
    SCHEMA_VERSION,
    build_temporal_graph,
    build_quads,
    canonical_sha256,
    compact_time_marker,
    parse_planned_start,
    render_ontology,
    time_semantics,
)

INSTANCE_PATH = THREAD_INSTANCES_PATH
EVENTS_PATH = THREAD_EVENTS_PATH
QUADS_PATH = THREAD_QUADS_PATH
GRAPH_PATH = THREAD_GRAPH_PATH
ONTOLOGY_PATH = THREAD_ONTOLOGY_PATH
REPORT_MD_PATH = THREAD_VALIDATION_MD_PATH
REPORT_JSON_PATH = THREAD_VALIDATION_JSON_PATH


def load_json(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_tsv(path: Path) -> List[List[str]]:
    return [line.rstrip("\n").split("\t") for line in path.open("r", encoding="utf-8")]


def detect_cycles(step_map: Dict[str, Dict]) -> bool:
    visiting: Set[str] = set()
    visited: Set[str] = set()

    def dfs(step_id: str) -> bool:
        if step_id in visiting:
            return True
        if step_id in visited:
            return False
        visiting.add(step_id)
        for successor in step_map[step_id].get("precedes", []):
            if successor in step_map and dfs(successor):
                return True
        visiting.remove(step_id)
        visited.add(step_id)
        return False

    return any(dfs(step_id) for step_id in step_map)


def add_error(errors: List[Dict[str, str]], category: str, message: str) -> None:
    errors.append({"category": category, "message": message})


def validate_payload(
    instance: Dict,
    events_payload: Dict,
    quads: List[List[str]],
    instance_path: Path | None = None,
    graph: Dict | None = None,
    ontology_text: str | None = None,
) -> Dict:
    errors: List[Dict[str, str]] = []
    steps = instance["steps"]
    events = events_payload.get("events", [])
    step_map = {step["step_id"]: step for step in steps}
    event_map = {event["step_id"]: event for event in events}
    metadata = events_payload.get("metadata", {})

    if metadata.get("schema_version") != SCHEMA_VERSION:
        add_error(errors, "metadata", "事件 schema_version 不正确")
    if metadata.get("input_instance", {}).get("artifact_fingerprint") != instance.get("metadata", {}).get("artifact_fingerprint"):
        add_error(errors, "metadata", "事件记录的输入实例指纹不一致")
    if instance_path and metadata.get("input_instance", {}).get("sha256") != sha256_file(instance_path):
        add_error(errors, "metadata", "事件记录的输入实例 SHA-256 不一致")
    payload_for_hash = json.loads(json.dumps(events_payload))
    payload_for_hash.get("metadata", {}).pop("artifact_fingerprint", None)
    if metadata.get("artifact_fingerprint") != canonical_sha256(payload_for_hash):
        add_error(errors, "metadata", "事件产物指纹不一致")

    step_ids = [step["step_id"] for step in steps]
    event_ids = [event.get("event_id") for event in events]
    if len(events) != len(steps) or events_payload.get("event_count") != len(events):
        add_error(errors, "events", "事件数量与步骤数量不一致")
    if len(event_ids) != len(set(event_ids)):
        add_error(errors, "events", "event_id 不唯一")
    if set(event_map) != set(step_ids):
        add_error(errors, "events", "事件步骤覆盖不完整")
    if detect_cycles(step_map):
        add_error(errors, "structure", "步骤依赖存在环")

    for step in steps:
        if not step["depends_on"] and not step["precedes"] and len(steps) > 1:
            add_error(errors, "structure", f"{step['step_id']}: 孤立步骤")
        for dependency in step["depends_on"]:
            if dependency not in step_map or step["step_id"] not in step_map.get(dependency, {}).get("precedes", []):
                add_error(errors, "structure", f"{step['step_id']}: depends_on 与 precedes 不对称")
        if step.get("selected_sender_node") not in step.get("all_source_sender_node_ids", []):
            add_error(errors, "binding", f"{step['step_id']}: 主发送节点不在源发送候选中")

    planned_start = events_payload.get("planned_start_time", "")
    if metadata.get("time_semantics") != time_semantics(planned_start):
        add_error(errors, "time", "时间语义元数据不一致")
    base_time = parse_planned_start(planned_start)
    for step_id, event in event_map.items():
        step = step_map.get(step_id)
        if not step:
            continue
        expected_start = base_time + timedelta(milliseconds=step["default_relative_offset_ms"])
        expected_end = expected_start + timedelta(milliseconds=step["duration_hint_ms"])
        if event.get("planned_start_time") != expected_start.isoformat() or event.get("planned_end_time") != expected_end.isoformat():
            add_error(errors, "time", f"{step_id}: 绝对时间与流程时间不一致")
        for dependency in event.get("depends_on", []):
            dependency_event = event_map.get(dependency)
            if dependency_event and event["relative_start_ms"] < dependency_event["relative_end_ms"]:
                add_error(errors, "time", f"{step_id}: 开始时间早于前驱 {dependency} 结束时间")

    expected_quads = build_quads(events)
    if not quads or quads[0] != ["head", "relation", "tail", "timestamp"]:
        add_error(errors, "quads", "四元组 TSV 表头不正确")
    if len(quads[1:]) != len({tuple(row) for row in quads[1:]}):
        add_error(errors, "quads", "四元组存在重复行")
    if quads != expected_quads:
        add_error(errors, "quads", "四元组内容与事件展开结果不一致")
    if metadata.get("quads_fingerprint") != canonical_sha256(quads):
        add_error(errors, "quads", "四元组指纹不一致")
    expected_graph = build_temporal_graph(expected_quads)
    if metadata.get("temporal_graph_fingerprint") != canonical_sha256(expected_graph):
        add_error(errors, "graph", "结构化时序图谱指纹不一致")
    if graph is not None and graph != expected_graph:
        add_error(errors, "graph", "结构化时序图谱内容与四元组不一致")
    expected_ontology = render_ontology(expected_quads)
    if metadata.get("ontology_sha256") != hashlib.sha256(expected_ontology.encode("utf-8")).hexdigest():
        add_error(errors, "ontology", "OWL-Time 本体指纹不一致")
    if ontology_text is not None and ontology_text != expected_ontology:
        add_error(errors, "ontology", "OWL-Time 本体内容与四元组不一致")

    counts = Counter(error["category"] for error in errors)
    return {
        "passed": not errors,
        "task_name": instance["task"]["task_name_zh"],
        "region": instance["region"],
        "scenario": instance["scenario"],
        "planned_start_time": planned_start,
        "summary": {
            "step_count": len(steps),
            "event_count": len(events),
            "quad_count": max(len(quads) - 1, 0),
            "graph_entity_count": expected_graph["metadata"]["entity_count"],
            "error_count": len(errors),
            "errors_by_category": dict(sorted(counts.items())),
        },
        "errors": errors,
    }


def build_markdown_report(result: Dict) -> str:
    lines = [
        "# 时序知识图谱校验报告", "",
        f"- 结果: {'PASS' if result['passed'] else 'FAIL'}",
        f"- 任务: {result['task_name']}",
        f"- 区域: {result['region']}",
        f"- 场景: {result['scenario']}",
        f"- 计划开始时间: {result['planned_start_time']}", "",
        "## 汇总",
        f"- 步骤数: {result['summary']['step_count']}",
        f"- 事件数: {result['summary']['event_count']}",
        f"- 四元组数: {result['summary']['quad_count']}",
        f"- 图谱实体数: {result['summary']['graph_entity_count']}",
        f"- 错误数: {result['summary']['error_count']}", "",
        "## 错误明细",
    ]
    lines.extend(f"- [{error['category']}] {error['message']}" for error in result["errors"])
    if not result["errors"]:
        lines.append("- 无")
    return "\n".join(lines) + "\n"


def named_report_paths(events_payload: Dict) -> tuple[Path, Path]:
    marker = compact_time_marker(events_payload["planned_start_time"])
    stem = f"{events_payload['task']['task_id']}_{events_payload['region']}_{events_payload['scenario']}_{marker}"
    return (
        TEMPORAL_OUTPUT_DIR / f"validation_report_{stem}.json",
        TEMPORAL_OUTPUT_DIR / f"validation_report_{stem}.md",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="校验时序知识图谱输出")
    parser.add_argument("--instance", help="线程实例 JSON，默认兼容镜像")
    parser.add_argument("--events", help="时序事件 JSON，默认兼容镜像")
    parser.add_argument("--quads", help="时序四元组 TSV，默认兼容镜像")
    parser.add_argument("--graph", help="结构化时序图谱 JSON，默认兼容镜像")
    parser.add_argument("--ontology", help="OWL-Time Turtle 本体，默认兼容镜像")
    parser.add_argument("--no-compat-mirror", action="store_true", help="不刷新固定路径校验报告")
    args = parser.parse_args()

    instance_path = Path(args.instance) if args.instance else INSTANCE_PATH
    events_path = Path(args.events) if args.events else EVENTS_PATH
    quads_path = Path(args.quads) if args.quads else QUADS_PATH
    graph_path = Path(args.graph) if args.graph else GRAPH_PATH
    ontology_path = Path(args.ontology) if args.ontology else ONTOLOGY_PATH
    events_payload = load_json(events_path)
    result = validate_payload(
        load_json(instance_path),
        events_payload,
        load_tsv(quads_path),
        instance_path,
        load_json(graph_path),
        ontology_path.read_text(encoding="utf-8"),
    )
    json_path, md_path = named_report_paths(events_payload)
    TEMPORAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rendered_json = json.dumps(result, ensure_ascii=False, indent=2)
    rendered_md = build_markdown_report(result)
    json_path.write_text(rendered_json, encoding="utf-8")
    md_path.write_text(rendered_md, encoding="utf-8")
    if not args.no_compat_mirror:
        REPORT_JSON_PATH.write_text(rendered_json, encoding="utf-8")
        REPORT_MD_PATH.write_text(rendered_md, encoding="utf-8")
    print(json.dumps({"passed": result["passed"], "json_report": str(json_path), "markdown_report": str(md_path)}, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
