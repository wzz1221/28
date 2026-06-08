import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import quote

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
    THREAD_REPORT_PATH,
)
from perception.requirements.task_network import SCENARIO_CHOICES, sha256_file
from perception.scenario.scenario_loader import normalize_region

INSTANCE_PATH = THREAD_INSTANCES_PATH
EVENTS_PATH = THREAD_EVENTS_PATH
QUADS_PATH = THREAD_QUADS_PATH
GRAPH_PATH = THREAD_GRAPH_PATH
ONTOLOGY_PATH = THREAD_ONTOLOGY_PATH
REPORT_PATH = THREAD_REPORT_PATH
DEFAULT_START_TIME = "2026-04-09T13:00:00"
SCHEMA_VERSION = "point2_temporal_events_v3"
GRAPH_SCHEMA_VERSION = "point2_temporal_graph_v1"


def load_json(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def parse_planned_start(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"计划开始时间不是有效 ISO 时间: {value}") from error


def time_semantics(value: str) -> str:
    return "offset_aware" if parse_planned_start(value).tzinfo is not None else "local_naive"


def compact_time_marker(value: str) -> str:
    timestamp = parse_planned_start(value)
    marker = timestamp.strftime("%Y%m%dT%H%M%S")
    offset = timestamp.strftime("%z")
    if offset:
        marker += f"_{'p' if offset[0] == '+' else 'm'}{offset[1:]}"
    return marker


def resolve_instance_path(
    instance_path: str | None = None,
    task_query: str | None = None,
    region_query: str | None = None,
    scenario: str = "auto",
) -> Path:
    if instance_path:
        path = Path(instance_path)
        if not path.exists():
            raise ValueError(f"线程实例不存在: {path}")
        return path
    if task_query and region_query:
        region = normalize_region(region_query)
        task_id = task_query if task_query.startswith("coop_") else None
        if task_id is None:
            from perception.scenario.scenario_loader import find_task
            task_id = find_task(task_query)["task_id"]
        scenario_pattern = "*" if scenario == "auto" else scenario
        matches = sorted(TEMPORAL_OUTPUT_DIR.glob(f"thread_instances_{task_id}_{region}_{scenario_pattern}.json"))
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(f"找到多个线程实例，请使用 --instance 显式指定: {[str(path) for path in matches]}")
    if THREAD_INSTANCES_PATH.exists():
        return THREAD_INSTANCES_PATH
    raise ValueError("未找到线程实例，请先运行 instantiate_threads.py 或使用 --instance")


def validate_instance_selection(instance: Dict, task_query: str | None, region_query: str | None, scenario: str) -> None:
    if task_query and task_query not in (instance["task"]["task_id"], instance["task"]["task_name_zh"]):
        raise ValueError(f"--task 与线程实例不一致: {task_query}")
    if region_query and normalize_region(region_query) != normalize_region(instance["region"]):
        raise ValueError(f"--region 与线程实例不一致: {region_query}")
    if scenario != "auto" and scenario != instance["scenario"]:
        raise ValueError(f"--scenario 与线程实例不一致: {scenario}")


def build_events(instance: Dict, planned_start_time: str) -> List[Dict]:
    base_time = parse_planned_start(planned_start_time)
    events = []
    for step in instance["steps"]:
        start_time = base_time + timedelta(milliseconds=step["default_relative_offset_ms"])
        end_time = start_time + timedelta(milliseconds=step["duration_hint_ms"])
        events.append({
            "event_id": f"event_{step['step_id']}",
            "task_id": step["task_id"],
            "thread_id": step["thread_id"],
            "stage_id": step["stage_id"],
            "step_id": step["step_id"],
            "msg_id": step["msg_id"],
            "scenario": step["scenario"],
            "region": step["region"],
            "selected_sender_node": step["selected_sender_node"],
            "instantiated_sender_nodes": step.get("instantiated_sender_nodes", []),
            "instantiated_sender_count": step.get("instantiated_sender_count", 0),
            "source_candidate_node_ids": step.get("all_source_sender_node_ids", []),
            "relay_candidate_node_ids": step.get("relay_candidate_node_ids", []),
            "receiver_role": step["receiver_role"],
            "link_type": step["link_type"],
            "flow_timing": step.get("flow_timing", {}),
            "qos_binding": step.get("qos_binding", {}),
            "relative_start_ms": step["default_relative_offset_ms"],
            "relative_end_ms": step["default_relative_offset_ms"] + step["duration_hint_ms"],
            "repeat_interval_ms": step["repeat_interval_ms"],
            "valid_duration_ms": step["valid_duration_ms"],
            "planned_start_time": start_time.isoformat(),
            "planned_end_time": end_time.isoformat(),
            "depends_on": step["depends_on"],
            "precedes": step["precedes"],
        })
    return events


def build_quads(events: List[Dict]) -> List[List[str]]:
    quads = [["head", "relation", "tail", "timestamp"]]
    seen = set()

    def add(head: str, relation: str, tail: str, timestamp: str) -> None:
        row = (head, relation, tail, timestamp)
        if row not in seen:
            seen.add(row)
            quads.append(list(row))

    for event in events:
        timestamp = event["planned_start_time"]
        task = f"Task:{event['task_id']}"
        thread = f"Thread:{event['thread_id']}"
        stage = f"Stage:{event['thread_id']}:{event['stage_id']}"
        step = f"Step:{event['step_id']}"
        interval = f"TimeInterval:{event['event_id']}"
        start = f"TimeInstant:{event['event_id']}:start"
        end = f"TimeInstant:{event['event_id']}:end"
        qos = f"QoSBinding:{event['event_id']}"
        add(task, "has_thread", thread, timestamp)
        add(thread, "has_stage", stage, timestamp)
        add(stage, "has_step", step, timestamp)
        add(step, "belongs_to_stage", stage, timestamp)
        add(step, "emits_message", f"Message:{event['msg_id']}", timestamp)
        add(step, "assigned_to_receiver_role", f"Role:{event['receiver_role']}", timestamp)
        add(step, "delivered_via_link", f"Link:{event['link_type']}", timestamp)
        add(step, "has_time_interval", interval, timestamp)
        add(interval, "has_beginning", start, timestamp)
        add(interval, "has_end", end, timestamp)
        add(start, "in_xsd_datetime", event["planned_start_time"], timestamp)
        add(end, "in_xsd_datetime", event["planned_end_time"], timestamp)
        add(step, "planned_start_at", event["planned_start_time"], timestamp)
        add(step, "planned_end_at", event["planned_end_time"], timestamp)
        add(step, "has_qos_binding", qos, timestamp)
        if event["selected_sender_node"] is not None:
            add(step, "assigned_to_node", f"Node:{event['selected_sender_node']}", timestamp)
        for node_id in event["source_candidate_node_ids"]:
            add(step, "has_source_candidate", f"Node:{node_id}", timestamp)
        for node_id in event["relay_candidate_node_ids"]:
            add(step, "has_relay_candidate", f"Node:{node_id}", timestamp)
        for dependency in event["depends_on"]:
            add(step, "depends_on", f"Step:{dependency}", timestamp)
        for successor in event["precedes"]:
            add(step, "precedes", f"Step:{successor}", timestamp)
        nominal = event.get("qos_binding", {}).get("nominal_baseline", {})
        thresholds = event.get("qos_binding", {}).get("acceptance_thresholds", {})
        for relation, value in (
            ("nominal_effective_bandwidth_bps", nominal.get("effective_bandwidth_bps")),
            ("nominal_delivery_latency_ms", nominal.get("delivery_latency_ms")),
            ("nominal_delivery_reliability", nominal.get("delivery_reliability")),
            ("min_effective_bandwidth_bps", thresholds.get("min_effective_bandwidth_bps")),
            ("max_delivery_latency_ms", thresholds.get("max_delivery_latency_ms")),
            ("min_delivery_reliability", thresholds.get("min_delivery_reliability")),
        ):
            if value is not None:
                add(qos, relation, str(value), timestamp)
    return quads


def entity_type(entity: str) -> str:
    return entity.split(":", 1)[0] if ":" in entity else "Literal"


def is_entity_ref(value: str) -> bool:
    return entity_type(value) in {
        "Task", "Thread", "Stage", "Step", "Message", "Role", "Link", "Node",
        "TimeInterval", "TimeInstant", "QoSBinding",
    }


def entity_label(entity: str) -> str:
    return entity.split(":", 1)[-1]


def build_temporal_graph(quads: List[List[str]]) -> Dict:
    entity_ids = sorted({
        entity
        for head, _, tail, _ in quads[1:]
        for entity in (head, tail)
        if is_entity_ref(entity)
    })
    selected_node_ids = {
        tail for head, relation, tail, _ in quads[1:]
        if relation == "assigned_to_node" and head.startswith("Step:")
    }
    candidate_node_ids = {
        tail for _, relation, tail, _ in quads[1:]
        if relation in {"has_source_candidate", "has_relay_candidate"}
    }
    links = [
        {
            "source": head,
            "target": tail,
            "relation": relation,
            "candidate": relation in {"has_source_candidate", "has_relay_candidate"},
        }
        for head, relation, tail, _ in quads[1:]
        if is_entity_ref(head) and is_entity_ref(tail)
    ]
    return {
        "metadata": {
            "schema_version": GRAPH_SCHEMA_VERSION,
            "entity_count": len(entity_ids),
            "relation_count": len(links),
            "quad_count": len(quads) - 1,
            "candidate_node_count": len(candidate_node_ids),
        },
        "nodes": [
            {
                "id": entity,
                "type": entity_type(entity),
                "label": entity_label(entity),
                "candidate": entity in candidate_node_ids,
                "selected": entity in selected_node_ids,
            }
            for entity in entity_ids
        ],
        "links": links,
    }


def iri(namespace: str, value: str) -> str:
    return f"<urn:gentkg:{namespace}:{quote(value, safe='')}>"


def render_ontology(quads: List[List[str]]) -> str:
    entities = sorted({
        entity
        for head, _, tail, _ in quads[1:]
        for entity in (head, tail)
        if is_entity_ref(entity)
    })
    relations = sorted({relation for _, relation, _, _ in quads[1:]})
    lines = [
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix time: <http://www.w3.org/2006/time#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "",
        "<urn:gentkg:ontology:temporal-task-network> a owl:Ontology ;",
        '  rdfs:label "任务线程-网络参数时序知识图谱"@zh .',
        "",
    ]
    for entity in entities:
        kind = entity_type(entity)
        if kind == "TimeInterval":
            lines.append(f"{iri('entity', entity)} a time:Interval .")
        elif kind == "TimeInstant":
            lines.append(f"{iri('entity', entity)} a time:Instant .")
        else:
            lines.append(f"{iri('entity', entity)} a {iri('class', kind)} .")
    lines.append("")
    for relation in relations:
        property_type = "owl:DatatypeProperty" if relation in {
            "in_xsd_datetime", "planned_start_at", "planned_end_at",
            "nominal_effective_bandwidth_bps", "nominal_delivery_latency_ms",
            "nominal_delivery_reliability", "min_effective_bandwidth_bps",
            "max_delivery_latency_ms", "min_delivery_reliability",
        } else "owl:ObjectProperty"
        lines.append(f"{iri('relation', relation)} a {property_type} .")
    lines.append("")
    for head, relation, tail, _ in quads[1:]:
        subject = iri("entity", head)
        if relation == "has_beginning":
            lines.append(f"{subject} time:hasBeginning {iri('entity', tail)} .")
        elif relation == "has_end":
            lines.append(f"{subject} time:hasEnd {iri('entity', tail)} .")
        elif relation == "in_xsd_datetime":
            lines.append(f'{subject} time:inXSDDateTime "{tail}"^^xsd:dateTime .')
        elif is_entity_ref(tail):
            lines.append(f"{subject} {iri('relation', relation)} {iri('entity', tail)} .")
        else:
            lines.append(f"{subject} {iri('relation', relation)} {json.dumps(tail, ensure_ascii=False)} .")
    return "\n".join(lines) + "\n"


def format_table(headers: List[str], rows: List[List[str]]) -> str:
    widths = [len(str(header)) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(str(cell)))
    format_row = lambda row: " | ".join(str(cell).ljust(widths[index]) for index, cell in enumerate(row))
    return "\n".join([format_row(headers), "-+-".join("-" * width for width in widths), *(format_row(row) for row in rows)])


def render_report(instance: Dict, events: List[Dict]) -> str:
    rows = [[event["stage_id"], event["step_id"], event["msg_id"], event["link_type"], event["selected_sender_node"] or "-",
             str(event["relative_start_ms"]), str(event["relative_end_ms"]), event["planned_start_time"]] for event in events]
    return "\n".join([
        "# 任务线程时序事件报告", "",
        f"- 任务: {instance['task']['task_name_zh']} ({instance['task']['task_id']})",
        f"- 区域: {instance['region']}",
        f"- 场景: {instance['scenario']}",
        f"- 计划开始时间: {events[0]['planned_start_time'] if events else '-'}", "",
        format_table(["阶段", "步骤", "消息", "链路", "主发送节点", "开始(ms)", "结束(ms)", "计划开始时间"], rows), "",
    ])


def build_temporal_kg(
    planned_start_time: str,
    instance: Dict | None = None,
    instance_path: Path | None = None,
    command_args: Dict | None = None,
) -> Dict:
    path = instance_path or (INSTANCE_PATH if instance is None else Path("<in-memory>"))
    instance = instance or load_json(path)
    events = build_events(instance, planned_start_time)
    quads = build_quads(events)
    graph = build_temporal_graph(quads)
    ontology_text = render_ontology(quads)
    instance_sha = sha256_file(path) if path.exists() else canonical_sha256(instance)
    metadata = {
        "schema_version": SCHEMA_VERSION,
        "input_instance": {
            "path": str(path),
            "sha256": instance_sha,
            "artifact_fingerprint": instance.get("metadata", {}).get("artifact_fingerprint"),
        },
        "planned_start_time": planned_start_time,
        "time_semantics": time_semantics(planned_start_time),
        "command_args": command_args or {},
        "quads_fingerprint": canonical_sha256(quads),
        "temporal_graph_fingerprint": canonical_sha256(graph),
        "ontology_sha256": hashlib.sha256(ontology_text.encode("utf-8")).hexdigest(),
    }
    payload = {
        "metadata": metadata,
        "task": instance["task"],
        "region": instance["region"],
        "scenario": instance["scenario"],
        "thread_id": instance["thread_id"],
        "thread_name": instance["thread_name"],
        "planned_start_time": planned_start_time,
        "event_count": len(events),
        "events": events,
    }
    payload["metadata"]["artifact_fingerprint"] = canonical_sha256(payload)
    return {
        "events_payload": payload,
        "quads": quads,
        "graph": graph,
        "ontology_text": ontology_text,
        "report_text": render_report(instance, events),
    }


def artifact_paths(payload: Dict) -> tuple[Path, Path, Path]:
    marker = compact_time_marker(payload["planned_start_time"])
    stem = f"{payload['task']['task_id']}_{payload['region']}_{payload['scenario']}_{marker}"
    return (
        TEMPORAL_OUTPUT_DIR / f"temporal_events_{stem}.json",
        TEMPORAL_OUTPUT_DIR / f"temporal_quads_{stem}.tsv",
        TEMPORAL_OUTPUT_DIR / f"temporal_task_report_{stem}.txt",
    )


def semantic_artifact_paths(payload: Dict) -> tuple[Path, Path]:
    marker = compact_time_marker(payload["planned_start_time"])
    stem = f"{payload['task']['task_id']}_{payload['region']}_{payload['scenario']}_{marker}"
    return (
        TEMPORAL_OUTPUT_DIR / f"temporal_graph_{stem}.json",
        TEMPORAL_OUTPUT_DIR / f"temporal_task_ontology_{stem}.ttl",
    )


def write_tsv(rows: List[List[str]], path: Path) -> None:
    path.write_text("\n".join("\t".join(str(cell) for cell in row) for row in rows) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成时序知识图谱输出")
    parser.add_argument("--task", help="任务名称或 task_id")
    parser.add_argument("--region", help="区域名称")
    parser.add_argument("--scenario", choices=SCENARIO_CHOICES, default="auto", help="实例场景选择")
    parser.add_argument("--instance", help="显式指定 thread_instances JSON")
    parser.add_argument("--planned-start", default=DEFAULT_START_TIME, help="计划开始时间，ISO 格式")
    parser.add_argument("--no-compat-mirror", action="store_true", help="不刷新固定路径兼容镜像")
    args = parser.parse_args()

    instance_path = resolve_instance_path(args.instance, args.task, args.region, args.scenario)
    instance = load_json(instance_path)
    validate_instance_selection(instance, args.task, args.region, args.scenario)
    command_args = vars(args)
    result = build_temporal_kg(args.planned_start, instance, instance_path, command_args)
    payload = result["events_payload"]
    events_path, quads_path, report_path = artifact_paths(payload)
    graph_path, ontology_path = semantic_artifact_paths(payload)
    TEMPORAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    rendered_graph = json.dumps(result["graph"], ensure_ascii=False, indent=2)
    events_path.write_text(rendered, encoding="utf-8")
    write_tsv(result["quads"], quads_path)
    graph_path.write_text(rendered_graph, encoding="utf-8")
    ontology_path.write_text(result["ontology_text"], encoding="utf-8")
    report_path.write_text(result["report_text"], encoding="utf-8")
    if not args.no_compat_mirror:
        EVENTS_PATH.write_text(rendered, encoding="utf-8")
        write_tsv(result["quads"], QUADS_PATH)
        GRAPH_PATH.write_text(rendered_graph, encoding="utf-8")
        ONTOLOGY_PATH.write_text(result["ontology_text"], encoding="utf-8")
        REPORT_PATH.write_text(result["report_text"], encoding="utf-8")
    print(json.dumps({
        "events_output": str(events_path),
        "quads_output": str(quads_path),
        "graph_output": str(graph_path),
        "ontology_output": str(ontology_path),
        "report_output": str(report_path),
        "compat_mirror": not args.no_compat_mirror,
        "event_count": payload["event_count"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
