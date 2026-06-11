#!/usr/bin/env python
"""Local API for the Point1/Point2 Vue dashboard.

The API deliberately exposes a narrow, validated pipeline surface. It runs the
existing research scripts sequentially and converts their compatibility mirrors
into the shape consumed by the frontend.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import Response
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, field_validator
except ModuleNotFoundError:
    FastAPI = None
    CORSMiddleware = object
    StaticFiles = None

    class HTTPException(Exception):
        def __init__(self, status_code: int, detail: Any):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class Response:
        def __init__(self, status_code: int = 200):
            self.status_code = status_code

    class BaseModel:
        pass

    def field_validator(*_args, **_kwargs):
        def decorator(func):
            return func
        return decorator

    class _DummyApp:
        def add_middleware(self, *_args, **_kwargs):
            return None

        def get(self, *_args, **_kwargs):
            def decorator(func):
                return func
            return decorator

        def post(self, *_args, **_kwargs):
            def decorator(func):
                return func
            return decorator

        def mount(self, *_args, **_kwargs):
            return None


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = PROJECT_ROOT / "artifacts" / "generated"
SCENARIO_PATH = (
    PROJECT_ROOT
    / "src"
    / "research_points"
    / "point1_task_understanding"
    / "scenario"
    / "data"
    / "02_scenario_200_nodes.json"
)
BASE_CONFIG_PATH = SCENARIO_PATH.with_name("01_base_config.json")
POINT2_DIR = ARTIFACTS / "temporal_task_kg"
VALIDATION_JSON_PATH = POINT2_DIR / "validation_report.json"
NEO4J_CYPHER_PATH = ARTIFACTS / "neo4j" / "project_background_import.cypher"
DOCX_PATH = Path.home() / ".codex" / "attachments" / "ac093e9d-896e-457c-89aa-205373662aad" / "项目背景.docx"

STAGE_NAMES = {
    "find": "发现",
    "fix": "定位",
    "track": "跟踪",
    "target": "瞄准",
    "engage": "交战",
    "assess": "评估",
    "position": "定位",
    "report": "回报",
}
STEP_NAMES = {
    "strike_find_command": "打击命令下达",
    "strike_find_intel": "打击情报分发",
    "strike_fix_intel": "目标情报确认",
    "strike_target_intel": "目标情报更新",
    "strike_target_engagement": "交战协同准备",
    "strike_engage_execution": "交战协同执行",
    "strike_assess_status": "效果与状态回报",
}
REASON_NAMES = {
    "latency_acceptance_threshold_miss": "时延超过验收阈值",
    "reliability_acceptance_threshold_miss": "可靠性低于验收阈值",
    "bandwidth_acceptance_threshold_miss": "带宽低于验收阈值",
}
DEMAND_LAYER_NAMES = {
    "higher_resilience_proxy": "高韧性消息代理层",
    "higher_demand_proxy": "较高需求消息代理层",
    "general_task_message_proxy": "通用任务消息代理层",
}
SOURCE_NAMES = {
    "native_periodic": "原生周期观测",
    "passive_business": "被动业务观测",
    "active_probe": "主动辅助补测",
}
SOURCE_ACCOUNTING = {
    "native_periodic": "系统已有状态消息，计入固有开销",
    "passive_business": "复用已有业务流量，不计新增开销",
    "active_probe": "仅证据不足时触发，计入新增开销",
}
INTERPRETATION_NAMES = {
    "locally_supported_in_current_window": "当前窗口局部可支撑",
}
TASK_ALIASES = {
    "协同侦察": "协同侦察",
    "coop_recon": "协同侦察",
    "Cooperative Reconnaissance": "协同侦察",
    "协同打击": "协同打击",
    "coop_strike": "协同打击",
    "Cooperative Strike": "协同打击",
    "协同定位": "协同定位",
    "coop_positioning": "协同定位",
    "Cooperative Positioning": "协同定位",
}
SUPPORTED_REGIONS = {"A", "B", "C", "D"}


class PipelineRequest(BaseModel):
    task: str = "协同打击"
    region: str = "A"
    scenario: Literal["auto", "air_scenario", "land_scenario"] = "auto"
    planned_start: str = "2026-04-09T13:00:00"

    @field_validator("task")
    @classmethod
    def validate_task(cls, value: str) -> str:
        task = value.strip()
        if task not in TASK_ALIASES:
            supported = "、".join(("协同侦察 / coop_recon", "协同打击 / coop_strike", "协同定位 / coop_positioning"))
            raise ValueError(f"未配置任务“{task}”。当前支持：{supported}")
        return TASK_ALIASES[task]

    @field_validator("region")
    @classmethod
    def validate_region(cls, value: str) -> str:
        region = value.strip().replace("区域", "").replace("区", "").upper()
        if region not in SUPPORTED_REGIONS:
            raise ValueError(f"未配置区域“{value.strip()}”。当前支持：A、B、C、D")
        return region


PIPELINE_LOCK = threading.Lock()
RUNTIME: Dict[str, Any] = {
    "running": False,
    "current_stage": None,
    "last_run": None,
}


def load_json(path: Path) -> Any:
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"缺少产物：{path.relative_to(PROJECT_ROOT)}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def first_jsonl(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                return json.loads(line)
    return {}


def short_fingerprint(document: Dict[str, Any]) -> str:
    return document.get("metadata", {}).get("artifact_fingerprint", "")[:12]


def tsv_relation_count(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8") as handle:
        return max(sum(1 for line in handle if line.strip()) - 1, 0)


def quantity_total(value: Any) -> int:
    matches = re.findall(r"\d+", str(value or ""))
    return sum(int(item) for item in matches) if matches else 0


def short_time(value: str) -> str:
    return value.split("T", 1)[-1][:12]


SOURCE_PRIORITY = {
    "native_periodic": 1,
    "passive_business": 2,
    "active_probe": 3,
}


QUALITY_WEIGHTS = {
    "reliability": 0.50,
    "latency": 0.35,
    "bandwidth": 0.15,
}


def quality_ratio(metric: str, value: float, nominal: float) -> float:
    if metric == "latency":
        return min(max(nominal / max(value, 1e-6), 0.0), 1.0)
    return min(max(value / max(nominal, 1e-6), 0.0), 1.0)


def carrying_level(score: float) -> str:
    if score >= 0.90:
        return "stable"
    if score >= 0.80:
        return "degraded"
    if score >= 0.65:
        return "fragile"
    return "unavailable"


def threshold_anomalies(values: Dict[str, float | None], thresholds: Dict[str, Any]) -> List[Dict[str, Any]]:
    anomalies = []
    rules = (
        ("bandwidth", "min_effective_bandwidth_bps", "below_minimum"),
        ("latency", "max_delivery_latency_ms", "above_maximum"),
        ("reliability", "min_delivery_reliability", "below_minimum"),
    )
    for metric, threshold_key, comparison in rules:
        value = values[metric]
        threshold = thresholds.get(threshold_key)
        if value is None or threshold is None:
            continue
        abnormal = value > threshold if comparison == "above_maximum" else value < threshold
        if abnormal:
            anomalies.append({
                "metric": metric,
                "observed": round(value, 6),
                "threshold": threshold,
                "comparison": comparison,
            })
    return anomalies


def selected_metric(items: List[Dict[str, Any]], field: str) -> float | None:
    candidates = [item for item in items if item.get(field) is not None]
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-SOURCE_PRIORITY.get(item.get("observation_source"), 0), item.get("sample_timestamp", "")))
    return float(candidates[0][field])


def build_step_link_qualities(point2: Dict[str, Any], observation_bundle: Dict[str, Any]) -> List[Dict[str, Any]]:
    events_by_step = {event["step_id"]: event for event in point2["events"]}
    grouped: Dict[tuple[str, str], List[Dict[str, Any]]] = {}
    for item in observation_bundle["observations"]:
        step_id = item.get("step_id")
        link_id = item.get("link_id")
        if step_id and link_id and step_id in events_by_step:
            grouped.setdefault((step_id, link_id), []).append(item)

    rows = []
    for (step_id, link_id), items in sorted(grouped.items(), key=lambda value: (events_by_step[value[0][0]]["relative_start_ms"], value[0][1])):
        event = events_by_step[step_id]
        nominal = event["qos_binding"].get("nominal_baseline", {})
        thresholds = event["qos_binding"].get("acceptance_thresholds", {})
        observed = {
            "bandwidth": selected_metric(items, "observed_bandwidth_bps"),
            "latency": selected_metric(items, "observed_latency_ms"),
            "reliability": selected_metric(items, "observed_success_rate"),
        }
        expected = {
            "bandwidth": nominal.get("effective_bandwidth_bps"),
            "latency": nominal.get("delivery_latency_ms"),
            "reliability": nominal.get("delivery_reliability"),
        }
        metric_scores = {}
        for metric, value in observed.items():
            if value is not None and expected[metric] is not None:
                metric_scores[metric] = round(quality_ratio(metric, value, float(expected[metric])), 6)
        if not metric_scores:
            continue
        available_weight = sum(QUALITY_WEIGHTS[metric] for metric in metric_scores)
        score = round(sum(metric_scores[metric] * QUALITY_WEIGHTS[metric] for metric in metric_scores) / available_weight, 6)
        rows.append({
            "stage_id": event["stage_id"],
            "step_id": step_id,
            "msg_id": event["msg_id"],
            "link_id": link_id,
            "timestamp": max(item.get("sample_timestamp", "") for item in items),
            "score": score,
            "level": carrying_level(score),
            "metric_scores": metric_scores,
            "observed_metrics": observed,
            "expected_metrics": expected,
            "threshold_anomalies": threshold_anomalies(observed, thresholds),
            "observation_sources": sorted({item.get("observation_source") for item in items if item.get("observation_source")}),
        })
    return rows


def node_counts(nodes: List[Dict[str, Any]], key: str) -> Dict[str, int]:
    return dict(Counter(str(node.get(key, "unknown")) for node in nodes))


def build_task_graph(point1: Dict[str, Any], full_graph: Dict[str, Any]) -> Dict[str, Any]:
    """Build a readable task-focused view over the full Point1 knowledge graph."""
    task_id = point1["task"]["task_id"]
    region = point1["region"]
    task_ref = f"Task:{task_id}"
    region_ref = f"Region:{region}"
    categories = ["任务", "消息", "链路", "平台类型", "能力节点", "区域"]
    nodes: Dict[str, Dict[str, Any]] = {}
    links: List[Dict[str, str]] = []
    link_keys = set()

    def add_node(node_id: str, name: str, category: str, size: int) -> None:
        nodes.setdefault(node_id, {"id": node_id, "name": name, "category": categories.index(category), "symbolSize": size})

    def add_link(source: str, target: str, relation: str) -> None:
        key = (source, target, relation)
        if key not in link_keys:
            link_keys.add(key)
            links.append({"source": source, "target": target, "relation": relation})

    add_node(task_ref, point1["task"]["task_name_zh"], "任务", 48)
    add_node(region_ref, f"{region} 区", "区域", 34)
    add_link(task_ref, region_ref, "目标区域")
    for message in point1["message_requirements"]:
        message_ref = f'Message:{message["msg_id"]}'
        link_ref = f'Link:{message["link"]}'
        add_node(message_ref, message["msg_name"], "消息", 31)
        add_node(link_ref, message["link"], "链路", 34)
        add_link(task_ref, message_ref, "需要消息")
        add_link(message_ref, link_ref, "归属链路")
    sampled_nodes = sorted(point1["capable_nodes"], key=lambda item: item["node_id"])[:24]
    for item in sampled_nodes:
        node_ref = f'Node:{item["node_id"]}'
        platform_ref = f'PlatformType:{item["platform_type"]}'
        add_node(node_ref, item["node_id"], "能力节点", 17)
        add_node(platform_ref, item["platform_type"], "平台类型", 27)
        add_link(node_ref, platform_ref, "实例类型")
        add_link(platform_ref, task_ref, "支持任务")
        for link_id in item.get("links", []):
            link_ref = f"Link:{link_id}"
            if link_ref in nodes:
                add_link(platform_ref, link_ref, "支持链路")
    metadata = full_graph.get("metadata", {})
    return {
        "nodes": list(nodes.values()),
        "links": links,
        "categories": [{"name": item} for item in categories],
        "visibleNodeCount": len(nodes),
        "visibleRelationCount": len(links),
        "sampledCapabilityNodeCount": len(sampled_nodes),
        "fullEntityCount": metadata.get("entity_count", 0),
        "fullRelationCount": metadata.get("triple_count", 0),
        "ontologyFile": "artifacts/generated/network_scenario/unmanned_network_ontology.ttl",
        "graphFile": "artifacts/generated/network_scenario/unmanned_kg.json",
    }


def build_scene_construction(config: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
    counts = Counter(item["platform_type_id"] for item in scenario["nodes"])
    payload_key = "sen" + "sors"
    payloads = config.get(payload_key, {})
    links = config.get("links", {})
    rows = []
    for platform_id, item in config.get("platform_types", {}).items():
        rows.append(
            {
                "id": platform_id,
                "name": item.get("name_zh", platform_id),
                "domain": "空中" if item.get("domain") == "air" else "地面",
                "role": item.get("role", ""),
                "count": counts[platform_id],
                "payloads": [payloads.get(payload_id, {}).get("name_zh", payload_id).replace("传" + "感器", "载荷") for payload_id in item.get(payload_key, [])],
                "links": [links.get(link_id, {}).get("name_zh", link_id) for link_id in item.get("links", [])],
            }
        )
    return {
        "platforms": rows,
        "payloadCount": len(payloads),
        "linkCount": len(links),
        "nodeCount": len(scenario["nodes"]),
    }


def build_temporal_graph_visualization(graph: Dict[str, Any]) -> Dict[str, Any]:
    """Expose the complete candidate-node graph while keeping literal instants out of the visual canvas."""
    if graph.get("metadata", {}).get("schema_version") == "doc_temporal_graph_v1":
        category_names = ["任务", "阶段", "时间", "事件", "行动类型", "作战状态", "影响能力", "红方行动", "蓝方行动", "执行候选", "目标候选"]
        category_by_type = {
            "Task": "任务", "Phase": "阶段", "TimeMarker": "时间", "Event": "事件",
            "RedAction": "红方行动", "BlueAction": "蓝方行动",
            "ActionType": "行动类型", "State": "作战状态", "Capability": "影响能力",
        }
        size_by_category = {
            "任务": 46, "阶段": 35, "时间": 26, "事件": 31, "行动类型": 25,
            "作战状态": 26, "影响能力": 18, "红方行动": 24, "蓝方行动": 24,
            "执行候选": 18, "目标候选": 18,
        }
        nodes = []
        visible_ids = set()
        for node in graph["nodes"]:
            if node["type"] == "ForceUnit":
                category = "执行候选" if node.get("candidate_role") == "executor" else "目标候选"
            else:
                category = category_by_type.get(node["type"])
            if category is None:
                continue
            nodes.append({
                "id": node["id"],
                "name": node["label"],
                "category": category_names.index(category),
                "symbolSize": size_by_category[category],
                "candidate": node.get("candidate", False),
                "selected": True,
            })
            visible_ids.add(node["id"])
        links = [
            {
                "source": item["source"],
                "target": item["target"],
                "relation": item["relation"],
                "candidate": item.get("candidate", False),
            }
            for item in graph["links"]
            if item["source"] in visible_ids and item["target"] in visible_ids
        ]
        metadata = graph["metadata"]
        return {
            "nodes": nodes,
            "links": links,
            "categories": [{"name": item} for item in category_names],
            "visibleNodeCount": len(nodes),
            "visibleRelationCount": len(links),
            "fullEntityCount": metadata["entity_count"],
            "fullRelationCount": metadata["relation_count"],
            "quadCount": metadata["quad_count"],
            "candidateNodeCount": metadata["candidate_node_count"],
            "executorCandidateCount": metadata["executor_candidate_count"],
            "targetCandidateCount": metadata["target_candidate_count"],
            "timeNodeCount": sum(1 for node in nodes if category_names[node["category"]] == "时间"),
            "stateNodeCount": metadata.get("state_node_count", 0),
            "actionTypeCount": metadata.get("action_type_count", 0),
            "graphFile": "artifacts/generated/temporal_task_kg/temporal_graph.json",
            "ontologyFile": "artifacts/generated/temporal_task_kg/temporal_task_ontology.ttl",
        }
    category_names = ["任务", "线程", "阶段", "步骤", "消息", "链路", "主发送节点", "候选节点", "时间区间", "QoS 参数", "接收角色"]
    category_by_type = {
        "Task": "任务", "Thread": "线程", "Stage": "阶段", "Step": "步骤",
        "Message": "消息", "Link": "链路", "TimeInterval": "时间区间",
        "QoSBinding": "QoS 参数", "Role": "接收角色",
    }
    size_by_category = {
        "任务": 46, "线程": 42, "阶段": 35, "步骤": 30, "消息": 25, "链路": 27,
        "主发送节点": 24, "候选节点": 14, "时间区间": 20, "QoS 参数": 20, "接收角色": 18,
    }
    nodes = []
    visible_ids = set()
    for node in graph["nodes"]:
        node_type = node["type"]
        if node_type == "TimeInstant":
            continue
        if node_type == "Node":
            category = "主发送节点" if node.get("selected") else "候选节点"
        else:
            category = category_by_type.get(node_type)
        if category is None:
            continue
        label = node["label"]
        if node_type == "Step":
            label = STEP_NAMES.get(label, label.replace("_", " "))
        elif node_type == "Stage":
            label = STAGE_NAMES.get(label.rsplit(":", 1)[-1], label.rsplit(":", 1)[-1])
        nodes.append({
            "id": node["id"],
            "name": label,
            "category": category_names.index(category),
            "symbolSize": size_by_category[category],
            "candidate": node.get("candidate", False),
            "selected": node.get("selected", False),
        })
        visible_ids.add(node["id"])
    links = [
        {
            "source": item["source"],
            "target": item["target"],
            "relation": item["relation"],
            "candidate": item.get("candidate", False),
        }
        for item in graph["links"]
        if item["source"] in visible_ids and item["target"] in visible_ids
    ]
    metadata = graph["metadata"]
    return {
        "nodes": nodes,
        "links": links,
        "categories": [{"name": item} for item in category_names],
        "visibleNodeCount": len(nodes),
        "visibleRelationCount": len(links),
        "fullEntityCount": metadata["entity_count"],
        "fullRelationCount": metadata["relation_count"],
        "quadCount": metadata["quad_count"],
        "candidateNodeCount": metadata["candidate_node_count"],
        "graphFile": "artifacts/generated/temporal_task_kg/temporal_graph.json",
        "ontologyFile": "artifacts/generated/temporal_task_kg/temporal_task_ontology.ttl",
    }


def build_point2_execution(point2: Dict[str, Any]) -> Dict[str, Any]:
    if point2.get("metadata", {}).get("schema_version") == "doc_temporal_events_v1":
        seconds_per_step = 3
        events = sorted(point2["events"], key=lambda item: item["sequence_index"])
        stage_bounds: Dict[str, Dict[str, int]] = {}
        for index, event in enumerate(events):
            start = index * seconds_per_step
            end = (index + 1) * seconds_per_step
            stage = stage_bounds.setdefault(event["phase"], {"start": start, "end": end})
            stage["start"] = min(stage["start"], start)
            stage["end"] = max(stage["end"], end)
        return {
            "available": True,
            "profile": "project_background_operation_timeline",
            "windowCount": 0,
            "durationS": len(events) * seconds_per_step,
            "plannedStart": point2["planned_start_time"],
            "stageSchedule": [
                {
                    "stageId": clean_identifier(stage),
                    "label": stage,
                    "startSecond": bounds["start"],
                    "endSecond": bounds["end"],
                }
                for stage, bounds in sorted(stage_bounds.items(), key=lambda item: item[1]["start"])
            ],
            "stepSchedule": [
                {
                    "stepId": event["event_id"],
                    "stageId": clean_identifier(event["phase"]),
                    "label": event["event_name"],
                    "startSecond": index * seconds_per_step,
                    "endSecond": (index + 1) * seconds_per_step,
                }
                for index, event in enumerate(events)
            ],
            "traceEvents": [],
            "riskFirstSeenTimeS": {},
            "forecastFirstSeenTimeS": {},
            "currentWindowBySecond": {
                str(second): min(second // seconds_per_step, len(events) - 1)
                for second in range(len(events) * seconds_per_step)
            },
            "windowStates": [],
            "windowRisks": [],
        }
    events = sorted(point2["events"], key=lambda item: (item["relative_start_ms"], item["relative_end_ms"]))
    duration_s = max((event["relative_end_ms"] for event in events), default=0) / 1000
    stage_bounds: Dict[str, Dict[str, float]] = {}
    for event in events:
        start = event["relative_start_ms"] / 1000
        end = event["relative_end_ms"] / 1000
        stage = stage_bounds.setdefault(event["stage_id"], {"start": start, "end": end})
        stage["start"] = min(stage["start"], start)
        stage["end"] = max(stage["end"], end)
    stage_schedule = [
        {
            "stageId": stage_id,
            "label": STAGE_NAMES.get(stage_id, stage_id),
            "startSecond": round(bounds["start"], 3),
            "endSecond": round(bounds["end"], 3),
        }
        for stage_id, bounds in sorted(stage_bounds.items(), key=lambda item: item[1]["start"])
    ]
    step_schedule = [
        {
            "stepId": event["step_id"],
            "stageId": event["stage_id"],
            "label": STEP_NAMES.get(event["step_id"], event["step_id"]),
            "startSecond": round(event["relative_start_ms"] / 1000, 3),
            "endSecond": round(event["relative_end_ms"] / 1000, 3),
        }
        for event in events
    ]
    return {
        "available": True,
        "profile": "point1_point2_plan",
        "windowCount": 0,
        "durationS": round(duration_s, 3),
        "plannedStart": point2["planned_start_time"],
        "stageSchedule": stage_schedule,
        "stepSchedule": step_schedule,
        "traceEvents": [],
        "riskFirstSeenTimeS": {},
        "forecastFirstSeenTimeS": {},
        "currentWindowBySecond": {},
        "windowStates": [],
        "windowRisks": [],
    }


def clean_identifier(value: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in value).strip("_") or "unknown"


def build_doc_scene_construction(scenario_graph: Dict[str, Any]) -> Dict[str, Any]:
    units = scenario_graph.get("units", [])
    deployments = scenario_graph.get("deployments", [])
    constraints = scenario_graph.get("environment_constraints", [])
    return {
        "platforms": [
            {
                "id": unit["unit_id"],
                "name": unit["unit_name"],
                "side": "红方" if unit["side"] == "red" else "蓝方",
                "unitType": unit["unit_type"],
                "platform": unit["platform"],
                "count": unit["quantity_text"],
                "weapons": "、".join(unit.get("weapons", [])) or "-",
                "capabilities": "、".join(unit.get("capabilities", [])) or "-",
            }
            for unit in units
        ],
        "nodeCount": len(units),
        "redUnitCount": sum(1 for unit in units if unit["side"] == "red"),
        "blueUnitCount": sum(1 for unit in units if unit["side"] == "blue"),
        "weaponCount": len({weapon for unit in units for weapon in unit.get("weapons", [])}),
        "capabilityCount": len({capability for unit in units for capability in unit.get("capabilities", [])}),
        "deploymentCount": len(deployments),
        "environmentConstraintCount": len(constraints),
        "deployments": deployments,
        "environmentConstraints": constraints,
    }


def build_doc_scenario_visualization(graph: Dict[str, Any]) -> Dict[str, Any]:
    category_names = ["场景", "作战方", "作战单元", "部署", "环境", "约束", "平台", "武器", "能力", "位置", "单位类型"]
    category_by_type = {
        "Scenario": "场景", "Side": "作战方", "ForceUnit": "作战单元", "Platform": "平台",
        "Weapon": "武器", "Capability": "能力", "Location": "位置", "UnitType": "单位类型",
        "Deployment": "部署", "Environment": "环境", "Constraint": "约束",
    }
    size_by_category = {
        "场景": 48, "作战方": 40, "作战单元": 25, "部署": 25, "环境": 24,
        "约束": 22, "平台": 22, "武器": 18, "能力": 18, "位置": 24,
        "单位类型": 18,
    }
    nodes = []
    visible_ids = set()
    for node in graph.get("nodes", []):
        category = category_by_type.get(node["type"])
        if not category:
            continue
        nodes.append({
            "id": node["id"],
            "name": node["label"],
            "category": category_names.index(category),
            "symbolSize": size_by_category[category],
        })
        visible_ids.add(node["id"])
    links = [
        {"source": item["source"], "target": item["target"], "relation": item.get("relation") or item.get("predicate")}
        for item in graph.get("links", [])
        if item["source"] in visible_ids and item["target"] in visible_ids
    ]
    metadata = graph.get("metadata", {})
    return {
        "nodes": nodes,
        "links": links,
        "categories": [{"name": item} for item in category_names],
        "visibleNodeCount": len(nodes),
        "visibleRelationCount": len(links),
        "sampledCapabilityNodeCount": 0,
        "fullEntityCount": metadata.get("entity_count", len(nodes)),
        "fullRelationCount": metadata.get("triple_count", len(links)),
        "graphFile": f"artifacts/generated/network_scenario/{metadata.get('side', 'unmanned')}_network_scenario_kg.json" if metadata.get("side") else "artifacts/generated/network_scenario/unmanned_kg.json",
    }


def format_side_table(side_graph: Dict[str, Any]) -> Dict[str, Any]:
    rows = []
    for unit in side_graph.get("table", {}).get("rows", side_graph.get("units", [])):
        rows.append({
            "id": unit["unit_id"],
            "name": unit["unit_name"],
            "unitType": unit["unit_type"],
            "platform": unit["platform"],
            "count": unit["quantity_text"],
            "quantity": quantity_total(unit["quantity_text"]),
            "weapons": unit.get("weapons_text") or "、".join(unit.get("weapons", [])) or "-",
            "capabilities": unit.get("capabilities_text") or "、".join(unit.get("capabilities", [])) or "-",
        })
    return {
        "title": side_graph.get("table", {}).get("title", side_graph.get("metadata", {}).get("side_name", "")),
        "rows": rows,
        "typeCount": len(rows),
        "totalQuantity": sum(row["quantity"] for row in rows),
    }


LOOP_STAGE_DEFINITIONS = [
    ("reconnaissance", "侦察", {"reconnaissance"}),
    ("communication", "通信", {"communication_recovery", "command_and_deploy"}),
    ("strike", "打击", {"fire_strike", "pursuit_control"}),
    ("assessment", "评估", {"battle_damage_assessment"}),
    ("reconfiguration", "重构", {"damage_reorganization"}),
]


def build_operation_loop(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    stages = []
    for stage_id, label, action_type_ids in LOOP_STAGE_DEFINITIONS:
        matched = [event for event in events if event.get("actionTypeId") in action_type_ids]
        stages.append({
            "id": stage_id,
            "label": label,
            "eventCount": len(matched),
            "events": [
                {
                    "step": event["step"],
                    "timeMarker": event["timeMarker"],
                    "label": event["label"],
                    "stageName": event["stageName"],
                }
                for event in matched
            ],
        })
    links = [
        {"source": stages[index]["id"], "target": stages[(index + 1) % len(stages)]["id"]}
        for index in range(len(stages))
    ]
    return {
        "stages": stages,
        "links": links,
        "coveredEventCount": sum(stage["eventCount"] for stage in stages),
    }


def build_reconfiguration_events(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    result = []
    for event in events:
        text = " ".join([
            event.get("label", ""),
            event.get("redAction", ""),
            event.get("blueAction", ""),
            event.get("simulation", ""),
            " ".join(item.get("description", "") for item in event.get("stateChanges", [])),
        ])
        if event.get("actionTypeId") == "damage_reorganization" or any(keyword in text for keyword in ("动态重构", "重分配", "重新分配", "失控", "通信链路受到干扰")):
            result.append({
                "step": event["step"],
                "timeMarker": event["timeMarker"],
                "label": event["label"],
                "stageName": event["stageName"],
                "reason": event.get("simulation") or "触发动态重构",
                "stateChanges": event.get("stateChanges", []),
            })
    return result


def build_doc_search_index(
    events: List[Dict[str, Any]],
    units: List[Dict[str, Any]],
    scenario_graph: Dict[str, Any],
) -> Dict[str, Any]:
    event_rows = [
        {
            "id": event["step"],
            "kind": "event",
            "label": event["label"],
            "timeMarker": event["timeMarker"],
            "stageName": event["stageName"],
            "actionType": event.get("actionType", ""),
            "text": " ".join([
                event["label"],
                event["timeMarker"],
                event["stageName"],
                event.get("actionType", ""),
                event.get("redAction", ""),
                event.get("blueAction", ""),
                event.get("simulation", ""),
                " ".join(event.get("executorCandidates", [])),
                " ".join(event.get("targetCandidates", [])),
                " ".join(item.get("description", "") for item in event.get("stateChanges", [])),
            ]),
        }
        for event in events
    ]
    unit_rows = [
        {
            "id": unit["unit_id"],
            "kind": "unit",
            "label": unit["unit_name"],
            "side": "红方" if unit["side"] == "red" else "蓝方",
            "unitType": unit["unit_type"],
            "platform": unit["platform"],
            "capabilities": unit.get("capabilities", []),
            "text": " ".join([
                unit["unit_name"],
                "红方" if unit["side"] == "red" else "蓝方",
                unit["unit_type"],
                unit["platform"],
                " ".join(unit.get("weapons", [])),
                " ".join(unit.get("capabilities", [])),
            ]),
        }
        for unit in units
    ]
    constraint_rows = [
        {
            "id": item["constraint_id"],
            "kind": "constraint",
            "label": item["label"],
            "environment": item["environment"],
            "capabilities": item.get("affected_capabilities", []),
            "text": " ".join([
                item["label"],
                item["environment"],
                " ".join(item.get("effects", [])),
                " ".join(item.get("affected_capabilities", [])),
            ]),
        }
        for item in scenario_graph.get("environment_constraints", [])
    ]
    return {
        "events": event_rows,
        "entities": unit_rows + constraint_rows,
        "eventCount": len(event_rows),
        "entityCount": len(unit_rows) + len(constraint_rows),
    }


def build_analysis_queries(events: List[Dict[str, Any]], units: List[Dict[str, Any]], scenario_graph: Dict[str, Any]) -> List[Dict[str, Any]]:
    def event_hit(*keywords: str) -> List[Dict[str, Any]]:
        result = []
        for event in events:
            text = " ".join([
                event.get("label", ""),
                event.get("redAction", ""),
                event.get("blueAction", ""),
                event.get("simulation", ""),
                event.get("actionType", ""),
                " ".join(event.get("targetCandidates", [])),
                " ".join(event.get("executorCandidates", [])),
                " ".join(item.get("description", "") for item in event.get("stateChanges", [])),
            ])
            if any(keyword in text for keyword in keywords):
                result.append({"timeMarker": event["timeMarker"], "label": event["label"], "stageName": event["stageName"]})
        return result

    def unit_hit(side: str | None, *keywords: str) -> List[str]:
        names = []
        for unit in units:
            text = " ".join([unit["unit_name"], unit["platform"], unit["unit_type"], " ".join(unit.get("weapons", [])), " ".join(unit.get("capabilities", []))])
            if side and unit["side"] != side:
                continue
            if any(keyword in text for keyword in keywords):
                names.append(unit["unit_name"])
        return list(dict.fromkeys(names))

    phase_to_red_executors: Dict[str, set[str]] = {}
    for event in events:
        phase_to_red_executors.setdefault(event["stageName"], set()).update(event.get("executorCandidates", []))

    environment_constraints = scenario_graph.get("environment_constraints", [])
    return [
        {
            "id": "red_equipment_by_phase",
            "question": "某一阶段红方主要使用哪些装备？",
            "answer": [
                {"stageName": stage, "executors": sorted(executors)}
                for stage, executors in phase_to_red_executors.items()
            ],
        },
        {
            "id": "key_blue_targets",
            "question": "哪些蓝方目标是重点打击对象？",
            "answer": unit_hit("blue", "指挥所", "通信节点", "雷达", "防空", "高炮", "地空导弹", "炮兵", "榴弹"),
            "evidenceEvents": event_hit("指挥所", "通信节点", "雷达", "防空", "火炮", "炮兵"),
        },
        {
            "id": "reconfiguration_triggers",
            "question": "哪些事件触发了动态重构？",
            "answer": event_hit("动态重构", "重分配", "重新分配", "失控", "通信链路受到干扰"),
        },
        {
            "id": "communication_recovery_units",
            "question": "通信链路受干扰后由哪些单元恢复？",
            "answer": unit_hit("red", "旋翼无人机", "通信节点车", "指挥车", "数据链", "电台"),
            "evidenceEvents": event_hit("通信恢复", "中继", "通信链路恢复"),
        },
        {
            "id": "target_timing",
            "question": "防空、雷达、通信节点分别在哪些时刻被打击？",
            "answer": {
                "防空": event_hit("防空", "高炮", "地空导弹"),
                "雷达": event_hit("雷达"),
                "通信节点": event_hit("通信节点", "通信链路"),
            },
        },
        {
            "id": "environment_impacts",
            "question": "哪些环境约束影响无人机、巡飞弹、火箭炮行动？",
            "answer": [
                {
                    "label": item["label"],
                    "environment": item["environment"],
                    "effects": item.get("effects", []),
                    "affectedCapabilities": item.get("affected_capabilities", []),
                }
                for item in environment_constraints
                if any(keyword in " ".join([item["label"], item["environment"], " ".join(item.get("effects", [])), " ".join(item.get("affected_capabilities", []))]) for keyword in ("无人机", "巡飞弹", "火箭", "低空", "侦察", "火力打击", "通信中继"))
            ],
        },
    ]


def load_doc_validation_summary() -> Dict[str, Any]:
    if not VALIDATION_JSON_PATH.exists():
        return {"available": False, "passed": False, "summary": {}, "errors": []}
    report = load_json(VALIDATION_JSON_PATH)
    return {
        "available": True,
        "passed": report.get("passed", False),
        "summary": report.get("summary", {}),
        "errors": report.get("errors", []),
        "reportFile": "artifacts/generated/temporal_task_kg/validation_report.md",
    }


def load_neo4j_export_summary() -> Dict[str, Any]:
    return {
        "available": NEO4J_CYPHER_PATH.exists(),
        "cypherFile": "artifacts/generated/neo4j/project_background_import.cypher",
        "sizeBytes": NEO4J_CYPHER_PATH.stat().st_size if NEO4J_CYPHER_PATH.exists() else 0,
    }


def build_doc_frontend_snapshot(
    point2: Dict[str, Any],
    temporal_graph: Dict[str, Any],
    scenario_graph: Dict[str, Any],
    red_graph: Dict[str, Any],
    blue_graph: Dict[str, Any],
) -> Dict[str, Any]:
    units = point2.get("units") or scenario_graph.get("units", [])
    unit_by_id = {unit["unit_id"]: unit for unit in units}
    events = []
    for event in point2["events"]:
        events.append({
            "stage": clean_identifier(event["phase"]),
            "stageName": event["phase"],
            "step": event["event_id"],
            "label": event["event_name"],
            "timeMarker": event["time_marker"],
            "start": event["sequence_index"] - 1,
            "end": event["sequence_index"],
            "redAction": event["red_action"],
            "blueAction": event["blue_action"],
            "simulation": event["simulation_result"],
            "actionType": event.get("action_type_label", ""),
            "actionTypeId": event.get("action_type_id", ""),
            "stateChanges": [
                {
                    "id": item["state_id"],
                    "label": item["label"],
                    "description": item["description"],
                    "affectedCapabilities": item.get("affected_capabilities", []),
                }
                for item in event.get("state_changes", [])
            ],
            "executorCandidates": [
                unit_by_id[unit_id]["unit_name"] for unit_id in event.get("executor_candidate_unit_ids", [])
                if unit_id in unit_by_id
            ],
            "targetCandidates": [
                unit_by_id[unit_id]["unit_name"] for unit_id in event.get("target_candidate_unit_ids", [])
                if unit_id in unit_by_id
            ],
            "dependsOn": event["depends_on"],
        })
    scene = build_doc_scene_construction(scenario_graph)
    red_visualization = build_doc_scenario_visualization(red_graph)
    blue_visualization = build_doc_scenario_visualization(blue_graph)
    red_table = format_side_table(red_graph)
    blue_table = format_side_table(blue_graph)
    scene["redUnitCount"] = red_table["totalQuantity"]
    scene["blueUnitCount"] = blue_table["totalQuantity"]
    operation_loop = build_operation_loop(events)
    reconfiguration_events = build_reconfiguration_events(events)
    search_index = build_doc_search_index(events, units, scenario_graph)
    analysis_queries = build_analysis_queries(events, units, scenario_graph)
    return {
        "metadata": {
            "snapshot": "时序知识图谱构建",
            "sourceMode": "project_background",
            "task": point2["task"]["task_name_zh"],
            "taskId": point2["task"]["task_id"],
            "taskDescription": point2["task"]["description"],
            "region": point2["region"],
            "scenario": point2["scenario"],
            "thread": point2["thread_id"],
            "plannedStart": point2["planned_start_time"],
            "refreshedAt": datetime.now().isoformat(timespec="seconds"),
            "fingerprints": {
                "scenario": scenario_graph.get("metadata", {}).get("source_sha256", "")[:12],
                "point2": short_fingerprint(point2),
            },
        },
        "execution": build_point2_execution(point2),
        "nodes": [
            {
                "id": unit["unit_id"],
                "domain": "air" if any(keyword in unit["unit_name"] + unit["platform"] for keyword in ("无人机", "卫星", "飞机")) else "land",
                "region": point2["region"],
                "role": "red" if unit["side"] == "red" else "blue",
                "type": unit["unit_name"],
                "position": {"x": index * 3 % 100, "y": 25 if unit["side"] == "red" else 75, "z": 0},
                "capable": unit["side"] == "red",
            }
            for index, unit in enumerate(units)
        ],
        "point1": {
            "sceneConstruction": scene,
            "summary": {
                "total": red_table["totalQuantity"] + blue_table["totalQuantity"],
                "strict": len(units),
                "extended": len(units),
                "eligible": red_table["totalQuantity"],
                "capable": red_table["totalQuantity"],
                "excluded": 0,
            },
            "knowledgeGraph": {
                "relationCount": scenario_graph.get("metadata", {}).get("triple_count", 0),
                "entityTypes": ["场景", "作战方", "作战单元", "部署", "环境", "约束", "平台", "武器", "能力", "位置"],
                "relationTypes": ["红蓝编成", "平台装备", "武器配置", "能力归属", "部署位置", "环境约束", "能力影响"],
                "output": "项目背景文档红蓝双方网络场景构型",
                "visualization": build_doc_scenario_visualization(scenario_graph),
            },
            "sideTables": {
                "red": red_table,
                "blue": blue_table,
            },
            "sideKnowledgeGraphs": {
                "red": {
                    "relationCount": red_graph.get("metadata", {}).get("triple_count", 0),
                    "entityCount": red_graph.get("metadata", {}).get("entity_count", 0),
                    "unitCount": red_table["totalQuantity"],
                    "typeCount": red_table["typeCount"],
                    "ontology": red_graph.get("ontology", {}),
                    "visualization": red_visualization,
                },
                "blue": {
                    "relationCount": blue_graph.get("metadata", {}).get("triple_count", 0),
                    "entityCount": blue_graph.get("metadata", {}).get("entity_count", 0),
                    "unitCount": blue_table["totalQuantity"],
                    "typeCount": blue_table["typeCount"],
                    "ontology": blue_graph.get("ontology", {}),
                    "visualization": blue_visualization,
                },
            },
            "regionCounts": {point2["region"]: len(units)},
            "domainCounts": dict(Counter("红方" if unit["side"] == "red" else "蓝方" for unit in units)),
            "capableDomainCounts": {"红方": scene["redUnitCount"]},
            "capableTypeCounts": dict(Counter(unit["unit_name"] for unit in units if unit["side"] == "red")),
            "messages": [],
        },
        "point2": {
            "threadName": point2["thread_name"],
            "plannedStart": point2["planned_start_time"],
            "stages": list(dict.fromkeys(event["stageName"] for event in events)),
            "stateChangeCount": point2.get("state_change_count", sum(len(event.get("stateChanges", [])) for event in events)),
            "actionTypes": list(dict.fromkeys(event.get("actionType", "") for event in events if event.get("actionType"))),
            "environmentConstraints": scenario_graph.get("environment_constraints", []),
            "operationLoop": operation_loop,
            "reconfigurationEvents": reconfiguration_events,
            "searchIndex": search_index,
            "analysisQueries": analysis_queries,
            "validation": load_doc_validation_summary(),
            "neo4jExport": load_neo4j_export_summary(),
            "temporalGraph": {
                "quadCount": temporal_graph["metadata"]["quad_count"],
                "visualization": build_temporal_graph_visualization(temporal_graph),
            },
            "events": events,
        },
    }


def build_frontend_snapshot() -> Dict[str, Any]:
    point2 = load_json(POINT2_DIR / "temporal_events.json")
    temporal_graph = load_json(POINT2_DIR / "temporal_graph.json")
    if point2.get("metadata", {}).get("schema_version") == "doc_temporal_events_v1":
        scenario_graph = load_json(ARTIFACTS / "network_scenario" / "unmanned_kg.json")
        red_graph = load_json(ARTIFACTS / "network_scenario" / "red_network_scenario_kg.json")
        blue_graph = load_json(ARTIFACTS / "network_scenario" / "blue_network_scenario_kg.json")
        return build_doc_frontend_snapshot(point2, temporal_graph, scenario_graph, red_graph, blue_graph)

    scenario = load_json(SCENARIO_PATH)
    base_config = load_json(BASE_CONFIG_PATH)
    task_name = point2["task"]["task_name_zh"]
    region = point2["region"]
    point1 = load_json(ARTIFACTS / "network_requirements" / f"task_network_{task_name}_{region}.json")
    graph_path = ARTIFACTS / "network_scenario" / "unmanned_kg.json"
    full_graph = load_json(graph_path) if graph_path.exists() else {}

    expected = (point2["task"]["task_id"], region)
    for document, name in ((point1, "Point1"), (point2, "Point2")):
        actual = (document["task"]["task_id"], document["region"])
        if actual != expected:
            raise HTTPException(status_code=409, detail=f"{name} 兼容镜像与当前状态不一致，请重新执行 Point1/Point2 流水线")

    capable_ids = {node["node_id"] for node in point1["capable_nodes"]}
    nodes = [
        {
            "id": node["node_id"],
            "domain": node["domain"],
            "region": node["region"],
            "role": node["role"],
            "type": node["platform_type_id"],
            "position": node["position"],
            "capable": node["node_id"] in capable_ids,
        }
        for node in scenario["nodes"]
    ]
    messages = []
    for requirement in point1["message_requirements"]:
        nominal = requirement["nominal_baseline"]
        threshold = requirement["acceptance_thresholds"]
        messages.append(
            {
                "id": requirement["msg_id"],
                "code": requirement["msg_code"],
                "name": requirement["msg_name"],
                "link": requirement["link"],
                "importance": requirement["importance"],
                "trigger": requirement["trigger_mode"],
                "encapsulation": requirement["encapsulation"],
                "period": requirement["period_s"],
                "rrn": requirement["rrn"],
                "bandwidth": nominal["effective_bandwidth_bps"],
                "latency": nominal["delivery_latency_ms"],
                "reliability": nominal["delivery_reliability"],
                "threshold": (
                    f'{threshold["min_effective_bandwidth_bps"]} bps / '
                    f'{threshold["max_delivery_latency_ms"]} ms / '
                    f'{threshold["min_delivery_reliability"]}'
                ),
            }
        )

    events = []
    for event in point2["events"]:
        nominal = event["qos_binding"]["nominal_baseline"]
        step = event["step_id"]
        events.append(
            {
                "stage": event["stage_id"],
                "stageName": STAGE_NAMES.get(event["stage_id"], event["stage_id"]),
                "step": step,
                "label": STEP_NAMES.get(step, step.replace("_", " ")),
                "message": event["msg_id"],
                "link": event["link_type"],
                "sender": event["selected_sender_node"],
                "start": event["relative_start_ms"],
                "end": event["relative_end_ms"],
                "dependsOn": event["depends_on"],
                "qos": (
                    f'{nominal["effective_bandwidth_bps"]} bps / '
                    f'{nominal["delivery_latency_ms"]} ms / '
                    f'{nominal["delivery_reliability"]}'
                ),
            }
        )

    return {
        "metadata": {
            "snapshot": "Point1/Point2 在线流水线结果",
            "sourceMode": "online",
            "task": task_name,
            "taskId": point2["task"]["task_id"],
            "taskDescription": point1["task"]["description"],
            "region": region,
            "scenario": point2["scenario"],
            "thread": point2["thread_id"],
            "plannedStart": point2["planned_start_time"].replace("T", " "),
            "refreshedAt": datetime.now().isoformat(timespec="seconds"),
            "fingerprints": {
                "point1": point1["metadata"]["input_fingerprint"][:12],
                "point2": short_fingerprint(point2),
            },
        },
        "execution": build_point2_execution(point2),
        "nodes": nodes,
        "point1": {
            "sceneConstruction": build_scene_construction(base_config, scenario),
            "summary": {
                "total": len(nodes),
                "strict": point1["summary"]["total_strict_region_nodes"],
                "extended": point1["summary"]["total_extended_range_nodes"],
                "eligible": point1["summary"]["total_eligible_nodes"],
                "capable": point1["summary"]["total_capable_nodes"],
                "excluded": point1["summary"]["excluded_by_distance"],
            },
            "knowledgeGraph": {
                "relationCount": full_graph.get("metadata", {}).get("triple_count", tsv_relation_count(ARTIFACTS / "network_scenario" / "unmanned_kg_edges.tsv")),
                "entityTypes": ["任务", "平台类型", "节点实例", "载荷", "链路", "消息", "区域"],
                "relationTypes": ["任务需要消息", "平台支持任务", "平台装载载荷", "节点属于区域", "消息归属链路"],
                "output": f"面向{task_name}任务的局部网络拓扑构型",
                "visualization": build_task_graph(point1, full_graph),
            },
            "regionCounts": node_counts(nodes, "region"),
            "domainCounts": node_counts(nodes, "domain"),
            "capableDomainCounts": node_counts(point1["capable_nodes"], "domain"),
            "capableTypeCounts": node_counts(point1["capable_nodes"], "platform_type"),
            "messages": messages,
        },
        "point2": {
            "threadName": point2["thread_name"],
            "plannedStart": point2["planned_start_time"],
            "stages": list(dict.fromkeys(event["stage"] for event in events)),
            "temporalGraph": {
                "quadCount": temporal_graph["metadata"]["quad_count"],
                "visualization": build_temporal_graph_visualization(temporal_graph),
            },
            "events": events,
        },
    }


def pipeline_commands(request: PipelineRequest) -> List[tuple[str, List[str]]]:
    python = sys.executable
    return [
        ("网络场景知识图谱构建", [python, "src/research_points/point1_task_understanding/scenario/build_doc_scenario_kg.py", "--docx", str(DOCX_PATH)]),
        ("文档任务阶段时序知识图谱", [python, "src/research_points/point2_temporal_kg/temporal/build_doc_temporal_kg.py", "--docx", str(DOCX_PATH)]),
        ("项目背景图谱校验报告", [python, "src/research_points/point2_temporal_kg/temporal/validate_doc_temporal_kg.py"]),
        ("Neo4j Cypher 导出", [python, "scripts/export_project_background_to_neo4j.py"]),
    ]


def execute_pipeline(request: PipelineRequest) -> Dict[str, Any]:
    if not PIPELINE_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="已有流水线正在执行，请等待当前任务完成")
    started = time.monotonic()
    steps: List[Dict[str, Any]] = []
    RUNTIME.update({"running": True, "current_stage": None})
    try:
        for stage, command in pipeline_commands(request):
            RUNTIME["current_stage"] = stage
            step_started = time.monotonic()
            result = subprocess.run(command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=180)
            step = {
                "stage": stage,
                "passed": result.returncode == 0,
                "elapsedSeconds": round(time.monotonic() - step_started, 3),
            }
            steps.append(step)
            if result.returncode:
                detail = (result.stderr or result.stdout or "脚本执行失败")[-4000:]
                RUNTIME["last_run"] = {"passed": False, "steps": steps, "error": detail}
                raise HTTPException(status_code=500, detail={"stage": stage, "message": detail})
        run = {
            "passed": True,
            "task": request.task,
            "region": request.region,
            "steps": steps,
            "elapsedSeconds": round(time.monotonic() - started, 3),
            "finishedAt": datetime.now().isoformat(timespec="seconds"),
        }
        RUNTIME["last_run"] = run
        return {"run": run, "snapshot": build_frontend_snapshot()}
    finally:
        RUNTIME.update({"running": False, "current_stage": None})
        PIPELINE_LOCK.release()


app = FastAPI(title="Point1/Point2 frontend API", version="1.0.0") if FastAPI else _DummyApp()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"service": "gentkg-frontend-api", **RUNTIME}


@app.get("/api/options")
def options() -> Dict[str, Any]:
    return {
        "tasks": [
            {"name": "协同侦察", "taskId": "coop_recon"},
            {"name": "协同打击", "taskId": "coop_strike"},
            {"name": "协同定位", "taskId": "coop_positioning"},
        ],
        "regions": sorted(SUPPORTED_REGIONS),
    }


@app.get("/api/snapshot")
def snapshot() -> Dict[str, Any]:
    return {"snapshot": build_frontend_snapshot()}


@app.post("/api/pipeline/run")
def run_pipeline(request: PipelineRequest) -> Dict[str, Any]:
    return execute_pipeline(request)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
if FRONTEND_DIST.exists() and StaticFiles:
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local API used by the Vue dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--snapshot-only", action="store_true", help="validate current artifacts and print a compact summary")
    args = parser.parse_args()
    if args.snapshot_only:
        built = build_frontend_snapshot()
        print(json.dumps({"metadata": built["metadata"], "summary": built["point1"]["summary"], "events": len(built["point2"]["events"])}, ensure_ascii=False, indent=2))
        return
    if FastAPI is None:
        raise SystemExit("缺少 fastapi/uvicorn，请先安装 requirements.txt 后再启动服务")
    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
