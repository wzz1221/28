#!/usr/bin/env python3
"""Read-only audit for the Point1 synthetic baseline and generated artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import (  # noqa: E402
    AIR_SCENARIO_KB_PATH,
    LAND_SCENARIO_KB_PATH,
    MESSAGE_KNOWLEDGE_BASE_PATH,
    POINT1_BASE_CONFIG_PATH,
    POINT1_SCENARIO_NODES_PATH,
    REQUIREMENTS_OUTPUT_DIR,
    TASK_LEVEL_REQUIREMENTS_PATH,
)
from perception.requirements.requirements_calculator import NetworkRequirementsCalculator  # noqa: E402
from perception.requirements.task_network import SCHEMA_VERSION, build_task_network  # noqa: E402
from perception.scenario.scenario_loader import load_tasks  # noqa: E402
from perception.scenario.unmanned_task_planner import plan  # noqa: E402

EXPECTED_NODE_TYPES = {
    "uav_command": 10,
    "uav_ew": 20,
    "uav_isr": 50,
    "uav_relay": 15,
    "uav_strike": 40,
    "ugv_command": 5,
    "ugv_isr": 35,
    "ugv_strike": 25,
}
EXPECTED_REGIONS = {"A": 51, "B": 51, "C": 49, "D": 49}
EXPECTED_LINKS = {"c2_link", "intel_link", "weapon_link"}
EXPECTED_TASKS = {"coop_recon", "coop_strike", "coop_positioning"}
EXPECTED_MESSAGE_COUNT = 14
EXTERNAL_BEARER_MESSAGES = {"msg_P_image", "msg_P_video", "msg_P_audio"}


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def build_expected_scenario_kb(calculator: NetworkRequirementsCalculator, scenario: str) -> dict[str, Any]:
    if scenario == "air_scenario":
        result = {
            "scenario": "air",
            "scenario_name_zh": "空中场景",
            "scenario_description": "无人机作战场景，链路条件好、机动快，周期较短",
            "messages": {},
        }
    else:
        result = {
            "scenario": "land",
            "scenario_name_zh": "地面场景",
            "scenario_description": "无人车作战场景，受地形遮蔽与中继跃点影响，周期较长",
            "messages": {},
        }
    for msg_id in calculator.kb["message_types"]:
        result["messages"][msg_id] = calculator.calculate_all_requirements(msg_id, scenario)
    return result


def build_expected_task_summary(calculator: NetworkRequirementsCalculator) -> dict[str, Any]:
    grouped = {task_id: {"air": [], "land": []} for task_id in EXPECTED_TASKS}
    for msg_id, msg_data in calculator.kb["message_types"].items():
        task_id = msg_data["task"]
        grouped[task_id]["air"].append(calculator.calculate_all_requirements(msg_id, "air_scenario"))
        grouped[task_id]["land"].append(calculator.calculate_all_requirements(msg_id, "land_scenario"))

    summary: dict[str, Any] = {}
    for task_id, scenarios in grouped.items():
        summary[task_id] = {}
        for scenario, messages in scenarios.items():
            summary[task_id][scenario] = {
                "total_bandwidth_bps": round(sum(item["network_requirements"]["bandwidth_bps"] for item in messages), 2),
                "max_latency_ms": round(max(item["network_requirements"]["latency_ms"] for item in messages), 2),
                "min_reliability": round(min(item["network_requirements"]["reliability"] for item in messages), 6),
                "message_count": len(messages),
            }
    return summary


def audit_artifacts(paths: Iterable[Path] | None = None) -> list[dict[str, str]]:
    artifact_paths = sorted(paths if paths is not None else REQUIREMENTS_OUTPUT_DIR.glob("task_network_*.json"))
    results = []
    for path in artifact_paths:
        try:
            artifact = load_json(path)
            metadata = artifact.get("metadata", {})
            args = metadata.get("command_args", {})
            if metadata.get("schema_version") != SCHEMA_VERSION or not args:
                raise ValueError("缺少当前 schema 元数据")
            expected = build_task_network(args["task"], args["region"], args.get("scenario", "auto"))
            if artifact != expected:
                raise ValueError("内容或输入摘要与当前唯一源不一致")
            results.append({"path": str(path), "status": "fresh", "reason": ""})
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            results.append({"path": str(path), "status": "stale", "reason": str(error)})
    return results


def audit() -> dict[str, Any]:
    base_config = load_json(POINT1_BASE_CONFIG_PATH)
    scenario = load_json(POINT1_SCENARIO_NODES_PATH)
    nodes = scenario.get("nodes", [])
    errors = []

    node_types = Counter(node["platform_type_id"] for node in nodes)
    regions = Counter(node["region"] for node in nodes)
    links = set(base_config.get("links", {}))
    tasks = set(base_config.get("tasks", {}))
    if len(nodes) != 200:
        errors.append(f"节点总数应为 200，实际为 {len(nodes)}")
    if dict(node_types) != EXPECTED_NODE_TYPES:
        errors.append("固定快照平台类型分布发生变化")
    if dict(regions) != EXPECTED_REGIONS:
        errors.append("固定快照区域分布发生变化")
    if links != EXPECTED_LINKS:
        errors.append(f"链路集合不一致: {sorted(links)}")
    if tasks != EXPECTED_TASKS:
        errors.append(f"任务集合不一致: {sorted(tasks)}")

    matrix = []
    for task in load_tasks().values():
        for region in sorted(EXPECTED_REGIONS):
            result = plan(task["task_id"], region)
            strict_ids = {node["id"] for node in result["strict_region_nodes"]}
            extended_ids = {node["id"] for node in result["extended_range_nodes"]}
            eligible_ids = {node["id"] for node in result["eligible_nodes"]}
            capable_ids = {node["id"] for node in result["capable_nodes"]}
            if strict_ids & extended_ids or strict_ids | extended_ids != eligible_ids:
                errors.append(f"{task['task_id']} {region}: 候选节点分层关系不成立")
            if not capable_ids <= eligible_ids:
                errors.append(f"{task['task_id']} {region}: 任务参与节点不是候选节点子集")
            matrix.append({
                "task": task["task_name_zh"],
                "region": region,
                "strict": len(strict_ids),
                "extended": len(extended_ids),
                "eligible": len(eligible_ids),
                "capable": len(capable_ids),
                "excluded": result["summary"]["excluded_by_distance"],
            })

    calculator = NetworkRequirementsCalculator(str(MESSAGE_KNOWLEDGE_BASE_PATH))
    message_types = calculator.kb.get("message_types", {})
    acceptance_profiles = calculator.kb.get("acceptance_profiles", {})
    if len(message_types) != EXPECTED_MESSAGE_COUNT:
        errors.append(f"消息类型总数应为 {EXPECTED_MESSAGE_COUNT}，实际为 {len(message_types)}")
    for msg_id, message in message_types.items():
        profile_id = message.get("acceptance_profile")
        if profile_id not in acceptance_profiles:
            errors.append(f"{msg_id}: 验收策略不存在: {profile_id}")
        transport_mode = message.get("transport_mode")
        if msg_id in EXTERNAL_BEARER_MESSAGES and transport_mode != "external_bearer_with_link16_summary":
            errors.append(f"{msg_id}: 大载荷消息必须使用外部承载和Link 16摘要")
        for scenario_id in ("air_scenario", "land_scenario"):
            requirement = calculator.calculate_all_requirements(msg_id, scenario_id)
            if requirement["network_requirements"]["bandwidth_bps"] != requirement["nominal_baseline"]["effective_bandwidth_bps"]:
                errors.append(f"{msg_id} {scenario_id}: 兼容带宽字段与名义基线不一致")
            if requirement["network_requirements"]["latency_ms"] != requirement["nominal_baseline"]["delivery_latency_ms"]:
                errors.append(f"{msg_id} {scenario_id}: 兼容时延字段与名义基线不一致")
            if requirement["network_requirements"]["reliability"] != requirement["nominal_baseline"]["delivery_reliability"]:
                errors.append(f"{msg_id} {scenario_id}: 兼容可靠性字段与名义基线不一致")
            if transport_mode == "external_bearer_with_link16_summary" and requirement["payload_bits"] > 4096:
                errors.append(f"{msg_id} {scenario_id}: Link 16摘要净荷过大")
    derived_checks = {
        str(AIR_SCENARIO_KB_PATH): load_json(AIR_SCENARIO_KB_PATH) == build_expected_scenario_kb(calculator, "air_scenario"),
        str(LAND_SCENARIO_KB_PATH): load_json(LAND_SCENARIO_KB_PATH) == build_expected_scenario_kb(calculator, "land_scenario"),
        str(TASK_LEVEL_REQUIREMENTS_PATH): load_json(TASK_LEVEL_REQUIREMENTS_PATH) == build_expected_task_summary(calculator),
    }
    for path, consistent in derived_checks.items():
        if not consistent:
            errors.append(f"派生知识库与唯一源不一致: {path}")

    artifacts = audit_artifacts()
    for artifact in artifacts:
        if artifact["status"] == "stale":
            errors.append(f"过期产物: {artifact['path']} ({artifact['reason']})")

    return {
        "passed": not errors,
        "errors": errors,
        "snapshot": {
            "snapshot_type": scenario.get("metadata", {}).get("snapshot_type"),
            "seed": scenario.get("metadata", {}).get("seed"),
            "node_count": len(nodes),
            "node_types": dict(sorted(node_types.items())),
            "regions": dict(sorted(regions.items())),
            "links": sorted(links),
            "tasks": sorted(tasks),
        },
        "matrix": matrix,
        "derived_knowledge_bases": derived_checks,
        "qos_knowledge_base": {
            "message_count": len(message_types),
            "acceptance_profiles": sorted(acceptance_profiles),
            "external_bearer_messages": sorted(EXTERNAL_BEARER_MESSAGES),
        },
        "artifacts": artifacts,
    }


def print_report(report: dict[str, Any]) -> None:
    snapshot = report["snapshot"]
    print("Point1 输入与产物审计")
    print(f"- 固定快照: {snapshot['snapshot_type']} seed={snapshot['seed']} nodes={snapshot['node_count']}")
    print(f"- 链路集合: {', '.join(snapshot['links'])}")
    print("- 筛选矩阵:")
    for row in report["matrix"]:
        print(
            f"  {row['task']} {row['region']}: strict={row['strict']} extended={row['extended']} "
            f"eligible={row['eligible']} capable={row['capable']} excluded={row['excluded']}"
        )
    print("- 派生知识库:")
    for path, consistent in report["derived_knowledge_bases"].items():
        print(f"  {'OK' if consistent else 'STALE'} {path}")
    qos = report["qos_knowledge_base"]
    print(f"- QoS知识表: messages={qos['message_count']} profiles={len(qos['acceptance_profiles'])}")
    print(f"  外部承载+摘要: {', '.join(qos['external_bearer_messages'])}")
    print("- 已有任务网络 JSON:")
    if report["artifacts"]:
        for artifact in report["artifacts"]:
            reason = f" ({artifact['reason']})" if artifact["reason"] else ""
            print(f"  {artifact['status'].upper()} {artifact['path']}{reason}")
    else:
        print("  无已有 JSON 产物")
    print("审计结果:", "PASS" if report["passed"] else "FAIL")
    for error in report["errors"]:
        print(f"  - {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="只读审计 Point1 固定输入、筛选矩阵和已有产物")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = parser.parse_args()
    report = audit()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_report(report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
