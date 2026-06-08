#!/usr/bin/env python3
"""Read-only audit for Point2 templates and step-level instantiation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import TEMPORAL_OUTPUT_DIR, TEMPORAL_TEMPLATE_PATH, THREAD_INSTANCES_PATH  # noqa: E402
from perception.scenario.scenario_loader import load_nodes, load_tasks  # noqa: E402
from perception.temporal.build_thread_templates import (  # noqa: E402
    collect_steps,
    load_json,
    validate_template_messages,
    validate_template_structure,
)
from perception.temporal.instantiate_threads import SCHEMA_VERSION, instantiate  # noqa: E402
from perception.common.paths import MESSAGE_KNOWLEDGE_BASE_PATH  # noqa: E402


def audit_artifacts(paths: Iterable[Path] | None = None) -> list[dict[str, str]]:
    if paths is None:
        artifact_paths = list(TEMPORAL_OUTPUT_DIR.glob("thread_instances_*.json"))
        if THREAD_INSTANCES_PATH.exists():
            artifact_paths.append(THREAD_INSTANCES_PATH)
        artifact_paths = sorted(set(artifact_paths))
    else:
        artifact_paths = sorted(paths)
    results = []
    for path in artifact_paths:
        try:
            artifact = load_json(path)
            metadata = artifact.get("metadata", {})
            args = metadata.get("command_args", {})
            if metadata.get("schema_version") != SCHEMA_VERSION or not args:
                raise ValueError("缺少当前 schema 元数据")
            expected = instantiate(
                args["task"],
                args["region"],
                args.get("scenario", "auto"),
                args.get("allow_unbound", False),
            )
            if artifact != expected:
                raise ValueError("内容或输入摘要与当前唯一源不一致")
            results.append({"path": str(path), "status": "fresh", "reason": ""})
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            results.append({"path": str(path), "status": "stale", "reason": str(error)})
    return results


def audit() -> dict[str, Any]:
    templates = load_json(TEMPORAL_TEMPLATE_PATH)
    kb = load_json(MESSAGE_KNOWLEDGE_BASE_PATH)
    nodes = load_nodes()
    node_by_id = {node["node_id"]: node for node in nodes.values()}
    errors = validate_template_structure(templates)
    missing_messages = validate_template_messages(templates, kb)
    if missing_messages:
        errors.append(f"模板中存在未知消息: {missing_messages}")

    task_rows = []
    for task in templates["tasks"]:
        step_count = len(collect_steps(task))
        if step_count != 7:
            errors.append(f"{task['task_id']}: 步骤数应为 7，实际为 {step_count}")
        task_rows.append({"task": task["task_id"], "stage_count": len(task["stages"]), "step_count": step_count})

    matrix = []
    for task in load_tasks().values():
        for region in "ABCD":
            result = instantiate(task["task_id"], region)
            for step in result["steps"]:
                selected_id = step["selected_sender_node"]
                if selected_id is None:
                    errors.append(f"{task['task_id']} {region} {step['step_id']}: 未绑定源发送节点")
                    continue
                selected = node_by_id[selected_id]
                if step["msg_id"] not in selected.get("can_tx_messages", []):
                    errors.append(f"{task['task_id']} {region} {step['step_id']}: 主发送节点没有源发送能力")
                if step["link_type"] not in {link["id"] for link in selected.get("links", [])}:
                    errors.append(f"{task['task_id']} {region} {step['step_id']}: 主发送节点不支持链路")
                if set(step["all_source_sender_node_ids"]) & set(step["relay_candidate_node_ids"]):
                    errors.append(f"{task['task_id']} {region} {step['step_id']}: 源发送和中继候选未严格分层")
            matrix.append({
                "task": task["task_name_zh"],
                "region": region,
                "scenario": result["scenario"],
                "step_count": result["step_count"],
                "unbound_step_count": len(result["unbound_step_ids"]),
                "source_candidate_counts": {
                    step["step_id"]: len(step["all_source_sender_node_ids"]) for step in result["steps"]
                },
                "relay_candidate_counts": {
                    step["step_id"]: len(step["relay_candidate_node_ids"]) for step in result["steps"]
                },
            })

    explicit = instantiate("协同打击", "A", "land_scenario")
    if explicit["metadata"]["scenario_selection"] != {
        "mode": "explicit",
        "inferred_scenario": "air_scenario",
        "selected_scenario": "land_scenario",
    }:
        errors.append("显式场景选择元数据不正确")

    artifacts = audit_artifacts()
    for artifact in artifacts:
        if artifact["status"] == "stale":
            errors.append(f"过期产物: {artifact['path']} ({artifact['reason']})")

    return {
        "passed": not errors,
        "errors": errors,
        "template": {
            "version": templates.get("metadata", {}).get("template_version"),
            "tasks": task_rows,
        },
        "matrix": matrix,
        "artifacts": artifacts,
    }


def print_report(report: dict[str, Any]) -> None:
    print("Point2 线程模板与步骤实例化审计")
    print(f"- 模板版本: {report['template']['version']}")
    for task in report["template"]["tasks"]:
        print(f"  {task['task']}: stages={task['stage_count']} steps={task['step_count']}")
    print("- 3x4 实例化矩阵:")
    for row in report["matrix"]:
        print(
            f"  {row['task']} {row['region']}: scenario={row['scenario']} "
            f"steps={row['step_count']} unbound={row['unbound_step_count']}"
        )
    print("- 已有命名实例化 JSON:")
    if report["artifacts"]:
        for artifact in report["artifacts"]:
            reason = f" ({artifact['reason']})" if artifact["reason"] else ""
            print(f"  {artifact['status'].upper()} {artifact['path']}{reason}")
    else:
        print("  无已有命名 JSON 产物")
    print("审计结果:", "PASS" if report["passed"] else "FAIL")
    for error in report["errors"]:
        print(f"  - {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="只读审计 Point2 模板与步骤级实例化")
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
