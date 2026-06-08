import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import TEMPORAL_OUTPUT_DIR, TEMPORAL_TEMPLATE_PATH, THREAD_INSTANCES_PATH
from perception.requirements.task_network import SCENARIO_CHOICES, build_task_network, sha256_file
from perception.scenario.scenario_loader import load_json
from perception.temporal.build_thread_templates import validate_template_structure

TEMPLATE_PATH = TEMPORAL_TEMPLATE_PATH
DEFAULT_OUTPUT = THREAD_INSTANCES_PATH
SCHEMA_VERSION = "point2_thread_instances_v2"

ROLE_PRIORITY = {
    "command": ["command", "relay", "isr", "strike", "ew"],
    "isr": ["isr", "relay", "command", "ew", "strike"],
    "strike": ["strike", "command", "relay", "isr", "ew"],
    "relay": ["relay", "command", "isr", "strike", "ew"],
}


def flatten_steps(task_template: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for stage in task_template["stages"]:
        for step in stage["steps"]:
            row = dict(step)
            row["stage_name"] = stage["stage_name"]
            rows.append(row)
    return rows


def find_task_template(templates: dict[str, Any], task_query: str) -> dict[str, Any]:
    for task in templates["tasks"]:
        if task_query in (task["task_id"], task["task_name_zh"]):
            return task
    raise ValueError(f"未找到任务模板: {task_query}")


def score_node(node: dict[str, Any], sender_role: str, scenario: str) -> tuple:
    role_order = ROLE_PRIORITY.get(sender_role, [sender_role])
    try:
        role_score = role_order.index(node.get("role"))
    except ValueError:
        role_score = len(role_order) + 1
    exact_role_score = 0 if node.get("role") == sender_role else 1
    domain_score = 0 if (
        (scenario == "air_scenario" and node.get("domain") == "air")
        or (scenario == "land_scenario" and node.get("domain") == "land")
    ) else 1
    return (exact_role_score, role_score, domain_score, str(node["node_id"]))


def build_message_requirements_map(message_requirements: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {item["msg_id"]: item for item in message_requirements}


def filter_step_nodes(
    step: dict[str, Any],
    eligible_nodes: list[dict[str, Any]],
    scenario: str,
    message_requirements_by_id: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    step_requirement = message_requirements_by_id.get(step["msg_id"], {})
    link_type = step_requirement.get("link")
    source_candidates = []
    relay_candidates = []
    for node in eligible_nodes:
        if link_type and link_type not in set(node.get("links", [])):
            continue
        if step["msg_id"] in set(node.get("can_tx_messages", [])):
            source_candidates.append(node)
        if step["msg_id"] in set(node.get("can_relay_messages", [])):
            relay_candidates.append(node)

    ranked_sources = sorted(source_candidates, key=lambda node: score_node(node, step["sender_role"], scenario))
    exact_role_nodes = [node for node in ranked_sources if node.get("role") == step["sender_role"]]
    role_preferred = exact_role_nodes if exact_role_nodes else ranked_sources
    return {
        "all_sources": ranked_sources,
        "role_preferred_sources": role_preferred,
        "relays": sorted(relay_candidates, key=lambda node: score_node(node, "relay", scenario)),
    }


def select_step_senders(
    step: dict[str, Any],
    eligible_nodes: list[dict[str, Any]],
    scenario: str,
    message_requirements_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    candidates = filter_step_nodes(step, eligible_nodes, scenario, message_requirements_by_id)
    all_source_ids = [node["node_id"] for node in candidates["all_sources"]]
    role_preferred_ids = [node["node_id"] for node in candidates["role_preferred_sources"]]
    relay_capable_ids = [node["node_id"] for node in candidates["relays"]]
    relay_candidate_ids = [node_id for node_id in relay_capable_ids if node_id not in set(all_source_ids)]
    selected_node = candidates["role_preferred_sources"][0] if candidates["role_preferred_sources"] else None
    return {
        "all_source_sender_node_ids": all_source_ids,
        "role_preferred_sender_node_ids": role_preferred_ids,
        "relay_capable_node_ids": relay_capable_ids,
        "relay_candidate_node_ids": relay_candidate_ids,
        "eligible_sender_node_ids": role_preferred_ids,
        "sender_node_candidates": role_preferred_ids,
        "instantiated_sender_nodes": role_preferred_ids,
        "instantiated_sender_count": len(role_preferred_ids),
        "selected_sender_node": selected_node["node_id"] if selected_node else None,
        "selected_sender_role": selected_node["role"] if selected_node else None,
        "selected_sender_domain": selected_node["domain"] if selected_node else None,
        "sender_role_degraded": bool(selected_node and selected_node["role"] != step["sender_role"]),
        "selection_ranking": ["exact_sender_role", "role_priority", "scenario_domain", "node_id"],
    }


def canonical_sha256(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def instantiate(task_query: str, region_query: str, scenario_selection: str = "auto", allow_unbound: bool = False) -> dict[str, Any]:
    templates = load_json(TEMPLATE_PATH)
    structure_errors = validate_template_structure(templates)
    if structure_errors:
        raise ValueError(f"模板结构错误: {structure_errors}")
    task_template = find_task_template(templates, task_query)
    task_network = build_task_network(task_query, region_query, scenario_selection)
    eligible_nodes = task_network["eligible_nodes"]
    capable_nodes = task_network["capable_nodes"]
    capable_node_ids = [node["node_id"] for node in capable_nodes]
    message_requirements_by_id = build_message_requirements_map(task_network["message_requirements"])

    steps = []
    for step in flatten_steps(task_template):
        selection = select_step_senders(step, eligible_nodes, task_network["scenario"], message_requirements_by_id)
        qos = message_requirements_by_id[step["msg_id"]]
        link_type = qos["link"]
        steps.append({
            "task_id": task_template["task_id"],
            "task_name_zh": task_template["task_name_zh"],
            "thread_id": task_template["thread_id"],
            "thread_name": task_template["thread_name"],
            "region": region_query,
            "scenario": task_network["scenario"],
            "stage_id": step["stage_id"],
            "stage_name": step["stage_name"],
            "step_id": step["step_id"],
            "msg_id": step["msg_id"],
            "depends_on": step["depends_on"],
            "precedes": step["precedes"],
            "sender_role": step["sender_role"],
            "receiver_role": step["receiver_role"],
            "capable_node_ids": capable_node_ids,
            "link_type": link_type,
            "selection_basis": {
                "msg_id": step["msg_id"],
                "link_type": link_type,
                "sender_role": step["sender_role"],
                "scenario": task_network["scenario"],
                "source_capability": "can_tx_messages",
                "relay_capability": "can_relay_messages",
            },
            "flow_timing": {
                "default_relative_offset_ms": step["default_relative_offset_ms"],
                "duration_hint_ms": step["duration_hint_ms"],
                "repeat_interval_ms": step["repeat_interval_ms"],
                "valid_duration_ms": step["valid_duration_ms"],
            },
            "qos_binding": {
                "transport_mode": qos["transport_mode"],
                "nominal_baseline": qos["nominal_baseline"],
                "acceptance_thresholds": qos["acceptance_thresholds"],
                "engineering_basis": qos["engineering_basis"],
            },
            "default_relative_offset_ms": step["default_relative_offset_ms"],
            "duration_hint_ms": step["duration_hint_ms"],
            "repeat_interval_ms": step["repeat_interval_ms"],
            "valid_duration_ms": step["valid_duration_ms"],
            **selection,
        })

    unbound_step_ids = [step["step_id"] for step in steps if step["selected_sender_node"] is None]
    if unbound_step_ids and not allow_unbound:
        raise ValueError(f"以下步骤没有源发送节点: {unbound_step_ids}")
    result = {
        "metadata": {
            "schema_version": SCHEMA_VERSION,
            "template_version": templates["metadata"]["template_version"],
            "template_sha256": sha256_file(TEMPLATE_PATH),
            "point1_input_fingerprint": task_network["metadata"]["input_fingerprint"],
            "scenario_selection": {
                "mode": task_network["scenario_selection_mode"],
                "inferred_scenario": task_network["inferred_scenario"],
                "selected_scenario": task_network["selected_scenario"],
            },
            "command_args": {
                "task": task_query,
                "region": region_query,
                "scenario": scenario_selection,
                "allow_unbound": allow_unbound,
            },
        },
        "task": task_network["task"],
        "region": task_network["region"],
        "scenario": task_network["scenario"],
        "summary": task_network["summary"],
        "thread_id": task_template["thread_id"],
        "thread_name": task_template["thread_name"],
        "planner_eligible_node_count": len(eligible_nodes),
        "planner_capable_node_count": len(capable_nodes),
        "task_network_eligible_node_count": len(eligible_nodes),
        "task_network_capable_node_count": len(capable_nodes),
        "step_level_instantiation_mode": "multi_node",
        "unbound_step_ids": unbound_step_ids,
        "step_count": len(steps),
        "steps": steps,
    }
    result["metadata"]["artifact_fingerprint"] = canonical_sha256(result)
    return result


def default_named_output(result: dict[str, Any]) -> Path:
    return TEMPORAL_OUTPUT_DIR / (
        f"thread_instances_{result['task']['task_id']}_{result['region']}_{result['scenario']}.json"
    )


def main():
    parser = argparse.ArgumentParser(description="实例化任务线程")
    parser.add_argument("--task", required=True, help="任务名称或 task_id")
    parser.add_argument("--region", required=True, help="区域名称")
    parser.add_argument("--scenario", choices=SCENARIO_CHOICES, default="auto", help="场景选择，默认自动推断")
    parser.add_argument("--allow-unbound", action="store_true", help="诊断模式：允许输出没有源发送节点的步骤")
    parser.add_argument("--no-compat-mirror", action="store_true", help="不刷新 thread_instances.json 兼容镜像")
    parser.add_argument("--output", help="输出 JSON 文件路径")
    args = parser.parse_args()

    result = instantiate(args.task, args.region, args.scenario, args.allow_unbound)
    output_path = Path(args.output) if args.output else default_named_output(result)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    output_path.write_text(rendered, encoding="utf-8")
    if not args.no_compat_mirror and output_path.resolve() != DEFAULT_OUTPUT.resolve():
        DEFAULT_OUTPUT.write_text(rendered, encoding="utf-8")
    print(json.dumps({
        "output": str(output_path),
        "compat_mirror": None if args.no_compat_mirror else str(DEFAULT_OUTPUT),
        "task_id": result["task"]["task_id"],
        "region": result["region"],
        "scenario": result["scenario"],
        "step_count": result["step_count"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
