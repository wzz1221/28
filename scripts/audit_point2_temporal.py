#!/usr/bin/env python3
"""Read-only audit for Point2 temporal events, quads, and validation reports."""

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

from perception.common.paths import (  # noqa: E402
    TEMPORAL_OUTPUT_DIR,
    THREAD_EVENTS_PATH,
    THREAD_QUADS_PATH,
    THREAD_REPORT_PATH,
    THREAD_VALIDATION_JSON_PATH,
    THREAD_VALIDATION_MD_PATH,
)
from perception.scenario.scenario_loader import load_tasks  # noqa: E402
from perception.temporal.build_temporal_kg import SCHEMA_VERSION, build_temporal_kg, canonical_sha256, load_json  # noqa: E402
from perception.temporal.instantiate_threads import instantiate  # noqa: E402
from perception.temporal.validate_temporal_kg import build_markdown_report, load_tsv, validate_payload  # noqa: E402

PLANNED_STARTS = ("2026-04-09T13:00:00", "2026-04-09T13:00:00+08:00")


def quads_path_for_events(path: Path) -> Path:
    if path == THREAD_EVENTS_PATH:
        return THREAD_QUADS_PATH
    return path.with_name(path.name.replace("temporal_events_", "temporal_quads_").replace(".json", ".tsv"))


def report_path_for_events(path: Path) -> Path:
    if path == THREAD_EVENTS_PATH:
        return THREAD_REPORT_PATH
    return path.with_name(path.name.replace("temporal_events_", "temporal_task_report_").replace(".json", ".txt"))


def graph_path_for_events(path: Path) -> Path:
    if path == THREAD_EVENTS_PATH:
        return path.with_name("temporal_graph.json")
    return path.with_name(path.name.replace("temporal_events_", "temporal_graph_"))


def ontology_path_for_events(path: Path) -> Path:
    if path == THREAD_EVENTS_PATH:
        return path.with_name("temporal_task_ontology.ttl")
    return path.with_name(path.name.replace("temporal_events_", "temporal_task_ontology_").replace(".json", ".ttl"))


def validation_report_paths_for_events(path: Path) -> tuple[Path, Path]:
    if path == THREAD_EVENTS_PATH:
        return THREAD_VALIDATION_JSON_PATH, THREAD_VALIDATION_MD_PATH
    json_path = path.with_name(path.name.replace("temporal_events_", "validation_report_"))
    return json_path, json_path.with_suffix(".md")


def audit_artifacts(paths: Iterable[Path] | None = None) -> list[dict[str, str]]:
    if paths is None:
        artifact_paths = list(TEMPORAL_OUTPUT_DIR.glob("temporal_events_*.json"))
        if THREAD_EVENTS_PATH.exists():
            artifact_paths.append(THREAD_EVENTS_PATH)
        artifact_paths = sorted(set(artifact_paths))
    else:
        artifact_paths = sorted(paths)
    results = []
    for events_path in artifact_paths:
        try:
            payload = load_json(events_path)
            metadata = payload.get("metadata", {})
            if metadata.get("schema_version") != SCHEMA_VERSION:
                raise ValueError("缺少当前 schema 元数据")
            instance_path = Path(metadata["input_instance"]["path"])
            instance = load_json(instance_path)
            generated = build_temporal_kg(
                payload["planned_start_time"],
                instance,
                instance_path,
                metadata.get("command_args", {}),
            )
            expected = generated["events_payload"]
            if payload != expected:
                raise ValueError("事件内容或输入摘要与当前唯一源不一致")
            quads_path = quads_path_for_events(events_path)
            quads = load_tsv(quads_path)
            graph = load_json(graph_path_for_events(events_path))
            ontology_text = ontology_path_for_events(events_path).read_text(encoding="utf-8")
            result = validate_payload(instance, payload, quads, instance_path, graph, ontology_text)
            if not result["passed"]:
                raise ValueError(f"校验失败: {result['errors']}")
            if report_path_for_events(events_path).read_text(encoding="utf-8") != generated["report_text"]:
                raise ValueError("文本报告与当前事件不一致")
            validation_json_path, validation_md_path = validation_report_paths_for_events(events_path)
            if load_json(validation_json_path) != result:
                raise ValueError("JSON 校验报告与当前事件不一致")
            if validation_md_path.read_text(encoding="utf-8") != build_markdown_report(result):
                raise ValueError("Markdown 校验报告与当前事件不一致")
            results.append({"path": str(events_path), "status": "fresh", "reason": ""})
        except (KeyError, TypeError, ValueError, json.JSONDecodeError, FileNotFoundError) as error:
            results.append({"path": str(events_path), "status": "stale", "reason": str(error)})
    return results


def audit() -> dict[str, Any]:
    errors = []
    matrix = []
    for task in load_tasks().values():
        for region in "ABCD":
            instance = instantiate(task["task_id"], region)
            for planned_start in PLANNED_STARTS:
                generated = build_temporal_kg(planned_start, instance)
                payload = generated["events_payload"]
                result = validate_payload(instance, payload, generated["quads"])
                if not result["passed"]:
                    errors.append(f"{task['task_id']} {region} {planned_start}: {result['errors']}")
                matrix.append({
                    "task": task["task_name_zh"],
                    "region": region,
                    "planned_start": planned_start,
                    "time_semantics": payload["metadata"]["time_semantics"],
                    "events": payload["event_count"],
                    "quads": len(generated["quads"]) - 1,
                    "fingerprint": canonical_sha256(generated["quads"]),
                })

    artifacts = audit_artifacts()
    for artifact in artifacts:
        if artifact["status"] == "stale":
            errors.append(f"过期产物: {artifact['path']} ({artifact['reason']})")
    if THREAD_VALIDATION_JSON_PATH.exists():
        validation_report = load_json(THREAD_VALIDATION_JSON_PATH)
        if not validation_report.get("passed"):
            errors.append("兼容校验报告未通过")
    return {"passed": not errors, "errors": errors, "matrix": matrix, "artifacts": artifacts}


def print_report(report: dict[str, Any]) -> None:
    print("Point2 时序事件、四元组与校验报告审计")
    print("- 3x4 x 2 时间语义矩阵:")
    for row in report["matrix"]:
        print(
            f"  {row['task']} {row['region']} {row['time_semantics']}: "
            f"events={row['events']} quads={row['quads']}"
        )
    print("- 已有时序事件 JSON:")
    for artifact in report["artifacts"]:
        reason = f" ({artifact['reason']})" if artifact["reason"] else ""
        print(f"  {artifact['status'].upper()} {artifact['path']}{reason}")
    print("审计结果:", "PASS" if report["passed"] else "FAIL")
    for error in report["errors"]:
        print(f"  - {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="只读审计 Point2 时序事件、四元组和报告")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = parser.parse_args()
    report = audit()
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else "", end="")
    if not args.json:
        print_report(report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
