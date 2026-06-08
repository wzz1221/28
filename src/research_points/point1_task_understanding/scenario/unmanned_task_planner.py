import argparse
import json
import sys
from pathlib import Path
from typing import Any

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.scenario.scenario_loader import (
    allowed_range,
    distance_to_region,
    find_task,
    get_region_bounds,
    load_nodes,
    load_region_data,
    normalize_region,
)

REGION_PATH = None


def normalize_node(node: dict[str, Any], selection_scope: str, distance: float, node_range: float) -> dict[str, Any]:
    normalized = {
        "id": node["id"],
        "node_id": node["node_id"],
        "original_id": node.get("original_id"),
        "platform_type": node["platform_type"],
        "platform_class": node["platform_class"],
        "domain": node["domain"],
        "role": node["role"],
        "region": node.get("region"),
        "status": node.get("status"),
        "position": node.get("position"),
        "messages": [message["id"] for message in node.get("messages", [])],
        "links": [link["id"] for link in node.get("links", [])],
        "can_tx_messages": list(node.get("can_tx_messages", [])),
        "can_rx_messages": list(node.get("can_rx_messages", [])),
        "can_relay_messages": list(node.get("can_relay_messages", [])),
        "supported_tasks": list(node.get("supported_tasks", [])),
        "selection_scope": selection_scope,
        "inclusion_reason": "inside_target_region" if selection_scope == "strict_region" else "within_domain_action_range",
        "distance_to_region": round(distance, 3),
        "allowed_range": node_range,
    }
    return normalized


def load_positions() -> dict[Any, dict[str, float]]:
    return {node_id: dict(node.get("position", {})) for node_id, node in load_nodes().items()}


def node_supports_task(node: dict[str, Any], task: dict[str, Any]) -> bool:
    task_id = task["task_id"]
    if task_id not in set(node.get("supported_tasks", [])):
        return False
    required_message_ids = {message["msg_id"] for message in task.get("required_messages", [])}
    node_message_ids = set(node.get("can_tx_messages", [])) | set(node.get("can_rx_messages", [])) | set(node.get("can_relay_messages", []))
    return bool(node_message_ids.intersection(required_message_ids))


def plan(task_query: str, region_query: str) -> dict[str, Any]:
    task = find_task(task_query)
    region_data = load_region_data()
    region_bounds = get_region_bounds(region_data, region_query)
    node_map = load_nodes()

    strict_region_nodes: list[dict[str, Any]] = []
    extended_range_nodes: list[dict[str, Any]] = []
    excluded_nodes: list[Any] = []
    excluded_without_position = 0

    for node_id, node in node_map.items():
        position = node.get("position")
        if not position:
            excluded_nodes.append(node_id)
            excluded_without_position += 1
            continue
        distance = distance_to_region(position, region_bounds)
        node_range = allowed_range(node.get("domain", ""))
        if distance == 0:
            strict_region_nodes.append(normalize_node(node, "strict_region", distance, node_range))
        elif distance <= node_range:
            extended_range_nodes.append(normalize_node(node, "extended_range", distance, node_range))
        else:
            excluded_nodes.append(node_id)

    eligible_nodes = strict_region_nodes + extended_range_nodes
    capable_nodes = [node for node in eligible_nodes if node_supports_task(node_map[node["id"]], task)]

    return {
        "task": {
            "task_id": task["task_id"],
            "task_name_zh": task["task_name_zh"],
            "task_name_en": task["task_name_en"],
            "description": task.get("description", ""),
        },
        "region": normalize_region(region_query),
        "required_messages": task.get("required_messages", []),
        "summary": {
            "total_strict_region_nodes": len(strict_region_nodes),
            "total_extended_range_nodes": len(extended_range_nodes),
            "total_eligible_nodes": len(eligible_nodes),
            "total_capable_nodes": len(capable_nodes),
            "excluded_by_distance": len(excluded_nodes),
            "excluded_without_position": excluded_without_position,
        },
        "strict_region_nodes": strict_region_nodes,
        "extended_range_nodes": extended_range_nodes,
        "eligible_nodes": eligible_nodes,
        "capable_nodes": capable_nodes,
        "excluded_node_ids": excluded_nodes,
    }


def format_pos(position: dict[str, float] | None) -> str:
    if not position:
        return "-"
    x, y, z = position.get("x"), position.get("y"), position.get("z")
    return f"({x:.1f}, {y:.1f}, {z:.1f})"


def print_result(result: dict[str, Any]):
    task = result["task"]
    print(f"\n{'=' * 80}")
    print(f"任务: {task['task_name_zh']} ({task['task_id']})")
    print(f"描述: {task['description']}")
    print(f"区域: {result['region']}")
    print(f"{'=' * 80}\n")

    print("【任务所需消息类型】")
    for message in result["required_messages"]:
        print(f"  [{message['code']}] {message['name_zh']} ({message['msg_id']})")

    summary = result["summary"]
    print(f"\n{'=' * 80}")
    print("【筛选统计】")
    print(f"  严格区域内节点数: {summary['total_strict_region_nodes']}")
    print(f"  作用距离扩展节点数: {summary['total_extended_range_nodes']}")
    print(f"  合计候选节点数: {summary['total_eligible_nodes']}")
    print(f"  任务相关节点数: {summary['total_capable_nodes']}")
    print(f"  距离过远被排除的节点数: {summary['excluded_by_distance']}")
    print(f"{'=' * 80}\n")

    print("【可用节点列表】")
    if result["capable_nodes"]:
        print(f"{'ID':<6} {'NodeID':<8} {'平台类型':<15} {'类别':<6} {'域':<6} {'角色':<8} {'位置':<20}")
        print("-" * 96)
        for node in sorted(result["capable_nodes"], key=lambda item: str(item["node_id"])):
            print(
                f"{str(node['id']):<6} {node['node_id']:<8} {node['platform_type']:<15} "
                f"{node['platform_class']:<6} {node['domain']:<6} {node['role']:<8} {format_pos(node['position']):<20}"
            )
    else:
        print("  无可用节点")


def main():
    parser = argparse.ArgumentParser(description="无人作战任务规划器")
    parser.add_argument("--task", required=True, help="任务名称，如：协同侦察、coop_recon")
    parser.add_argument("--region", required=True, help="区域名称，如：A、区域A")
    parser.add_argument("--json", action="store_true", help="输出JSON格式")
    args = parser.parse_args()

    result = plan(args.task, args.region)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_result(result)


if __name__ == "__main__":
    main()
