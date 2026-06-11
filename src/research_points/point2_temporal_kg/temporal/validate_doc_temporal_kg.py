from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import (
    SCENARIO_GENERATED_DIR,
    TEMPORAL_OUTPUT_DIR,
    THREAD_EVENTS_PATH,
    THREAD_GRAPH_PATH,
    THREAD_QUADS_PATH,
    THREAD_VALIDATION_JSON_PATH,
    THREAD_VALIDATION_MD_PATH,
)


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_tsv(path: Path) -> list[list[str]]:
    with path.open("r", encoding="utf-8") as handle:
        return [line.rstrip("\n").split("\t") for line in handle if line.strip()]


def add_error(errors: list[dict[str, str]], category: str, message: str) -> None:
    errors.append({"category": category, "message": message})


def referenced_entities(quads: list[list[str]]) -> set[str]:
    return {value for head, _, tail, _ in quads[1:] for value in (head, tail) if ":" in value}


def linked_entities(quads: list[list[str]]) -> set[str]:
    linked = set()
    for head, relation, tail, _ in quads[1:]:
        if ":" in head and ":" in tail and relation not in {"has_name", "has_description", "at_time_marker"}:
            linked.add(head)
            linked.add(tail)
    return linked


def validate_doc_payload(
    scenario_graph: dict[str, Any],
    events_payload: dict[str, Any],
    quads: list[list[str]],
    temporal_graph: dict[str, Any],
) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    events = events_payload.get("events", [])
    units = scenario_graph.get("units", [])
    phases = [event.get("phase", "") for event in events]
    event_ids = [event.get("event_id", "") for event in events]
    quads_body = [tuple(row) for row in quads[1:]]
    relations = {row[1] for row in quads_body}
    graph_node_ids = {node["id"] for node in temporal_graph.get("nodes", [])}

    if events_payload.get("metadata", {}).get("schema_version") != "doc_temporal_events_v1":
        add_error(errors, "metadata", "事件产物不是项目背景文档时序 schema")
    if temporal_graph.get("metadata", {}).get("schema_version") != "doc_temporal_graph_v1":
        add_error(errors, "metadata", "时序图谱不是项目背景文档图谱 schema")
    if events_payload.get("event_count") != len(events):
        add_error(errors, "events", "event_count 与事件数组长度不一致")
    if len(events) != 14:
        add_error(errors, "events", "项目背景阶段表应解析出 14 个时序事件")
    if len(event_ids) != len(set(event_ids)):
        add_error(errors, "events", "event_id 不唯一")
    if not events or events[0].get("time_marker") != "T-K1" or events[-1].get("time_marker") != "T+Y9":
        add_error(errors, "events", "事件首尾时刻不符合项目背景阶段表")

    for index, event in enumerate(events):
        required = ("phase", "time_marker", "event_name", "red_action", "blue_action", "simulation_result", "action_type_id", "state_changes")
        for field in required:
            if field not in event:
                add_error(errors, "events", f"{event.get('event_id', index)} 缺少字段 {field}")
        expected_dependency = [events[index - 1]["event_id"]] if index else []
        expected_successor = [events[index + 1]["event_id"]] if index < len(events) - 1 else []
        if event.get("depends_on") != expected_dependency:
            add_error(errors, "structure", f"{event.get('event_id')} 前置依赖不符合线性阶段表")
        if event.get("precedes") != expected_successor:
            add_error(errors, "structure", f"{event.get('event_id')} 后续关系不符合线性阶段表")

    if not quads or quads[0] != ["head", "relation", "tail", "timestamp"]:
        add_error(errors, "quads", "四元组 TSV 表头不正确")
    if len(quads_body) != len(set(quads_body)):
        add_error(errors, "quads", "四元组存在重复行")
    for relation in ("has_action_type", "causes_state_change", "has_executor_candidate", "has_target_candidate", "precedes"):
        if relation not in relations:
            add_error(errors, "relations", f"缺少关键关系 {relation}")

    red_unit_count = sum(1 for unit in units if unit.get("side") == "red")
    blue_unit_count = sum(1 for unit in units if unit.get("side") == "blue")
    if red_unit_count != 16 or blue_unit_count != 12:
        add_error(errors, "scenario", "红蓝作战单元数量与项目背景兵力表不一致")
    if scenario_graph.get("metadata", {}).get("environment_constraint_count", 0) < 5:
        add_error(errors, "scenario", "战情环境约束抽取不足")
    if scenario_graph.get("metadata", {}).get("deployment_count", 0) < 4:
        add_error(errors, "scenario", "部署关系抽取不足")

    state_change_count = sum(len(event.get("state_changes", [])) for event in events)
    if events_payload.get("state_change_count") != state_change_count:
        add_error(errors, "states", "state_change_count 与事件状态变化数量不一致")
    if state_change_count < 14:
        add_error(errors, "states", "每个项目背景事件应至少有一个状态变化描述")

    isolated_entities = sorted(referenced_entities(quads) - linked_entities(quads))
    graph_missing_entities = sorted(referenced_entities(quads) - graph_node_ids)
    if graph_missing_entities:
        add_error(errors, "graph", "图谱节点未覆盖所有四元组实体")

    counts = Counter(error["category"] for error in errors)
    summary = {
        "event_count": len(events),
        "phase_count": len(set(phases)),
        "red_unit_count": red_unit_count,
        "blue_unit_count": blue_unit_count,
        "state_change_count": state_change_count,
        "quad_count": max(len(quads) - 1, 0),
        "graph_entity_count": temporal_graph.get("metadata", {}).get("entity_count", 0),
        "isolated_node_count": len(isolated_entities),
        "environment_constraint_count": scenario_graph.get("metadata", {}).get("environment_constraint_count", 0),
        "deployment_count": scenario_graph.get("metadata", {}).get("deployment_count", 0),
        "error_count": len(errors),
        "errors_by_category": dict(sorted(counts.items())),
    }
    return {
        "passed": not errors,
        "profile": "project_background_temporal_kg",
        "source_docx": events_payload.get("metadata", {}).get("source_docx", ""),
        "scenario": events_payload.get("scenario", ""),
        "thread_id": events_payload.get("thread_id", ""),
        "planned_start_time": events_payload.get("planned_start_time", ""),
        "summary": summary,
        "isolated_nodes": isolated_entities,
        "errors": errors,
    }


def render_markdown(result: dict[str, Any]) -> str:
    summary = result["summary"]
    lines = [
        "# 项目背景时序知识图谱校验报告",
        "",
        f"- 结果: {'PASS' if result['passed'] else 'FAIL'}",
        f"- 场景: {result['scenario']}",
        f"- 线程: {result['thread_id']}",
        f"- 来源文档: `{result['source_docx']}`",
        "",
        "## 汇总",
        f"- 阶段数: {summary['phase_count']}",
        f"- 事件数: {summary['event_count']}",
        f"- 红方单元数: {summary['red_unit_count']}",
        f"- 蓝方单元数: {summary['blue_unit_count']}",
        f"- 状态变化数: {summary['state_change_count']}",
        f"- 四元组数: {summary['quad_count']}",
        f"- 图谱实体数: {summary['graph_entity_count']}",
        f"- 孤立节点数: {summary['isolated_node_count']}",
        f"- 环境约束数: {summary['environment_constraint_count']}",
        f"- 部署关系数: {summary['deployment_count']}",
        f"- 错误数: {summary['error_count']}",
        "",
        "## 错误明细",
    ]
    if result["errors"]:
        lines.extend(f"- [{item['category']}] {item['message']}" for item in result["errors"])
    else:
        lines.append("- 无")
    return "\n".join(lines) + "\n"


def write_reports(result: dict[str, Any], json_path: Path, md_path: Path) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    rendered_json = json.dumps(result, ensure_ascii=False, indent=2)
    json_path.write_text(rendered_json, encoding="utf-8")
    md_path.write_text(render_markdown(result), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="校验项目背景文档驱动的红蓝无人作战时序知识图谱")
    parser.add_argument("--scenario-graph", type=Path, default=SCENARIO_GENERATED_DIR / "unmanned_kg.json")
    parser.add_argument("--events", type=Path, default=THREAD_EVENTS_PATH)
    parser.add_argument("--quads", type=Path, default=THREAD_QUADS_PATH)
    parser.add_argument("--temporal-graph", type=Path, default=THREAD_GRAPH_PATH)
    parser.add_argument("--json-report", type=Path, default=THREAD_VALIDATION_JSON_PATH)
    parser.add_argument("--markdown-report", type=Path, default=THREAD_VALIDATION_MD_PATH)
    args = parser.parse_args()

    result = validate_doc_payload(
        load_json(args.scenario_graph),
        load_json(args.events),
        load_tsv(args.quads),
        load_json(args.temporal_graph),
    )
    write_reports(result, args.json_report, args.markdown_report)

    named_json = TEMPORAL_OUTPUT_DIR / "validation_report_project_background.json"
    named_md = TEMPORAL_OUTPUT_DIR / "validation_report_project_background.md"
    if named_json != args.json_report:
        write_reports(result, named_json, named_md)

    print(json.dumps({"passed": result["passed"], "json_report": str(args.json_report), "markdown_report": str(args.markdown_report)}, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
