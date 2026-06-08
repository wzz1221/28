from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from perception.common.paths import POINT1_BASE_CONFIG_PATH, POINT1_SCENARIO_NODES_PATH

BASE_CONFIG_PATH = POINT1_BASE_CONFIG_PATH
SCENARIO_NODES_PATH = POINT1_SCENARIO_NODES_PATH

DOMAIN_MAX_RANGE = {
    "air": 60.0,
    "land": 30.0,
}
DEFAULT_MAX_RANGE = 40.0


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_base_config() -> dict[str, Any]:
    return load_json(BASE_CONFIG_PATH)


def load_scenario_config() -> dict[str, Any]:
    return load_json(SCENARIO_NODES_PATH)


def normalize_region(region: str) -> str:
    region = region.strip()
    return region.replace("区域", "").replace("区", "").upper()


ROLE_NAME_ZH = {
    "isr": "侦察",
    "strike": "打击",
    "ew": "电子战",
    "relay": "中继",
    "command": "指控",
}


NODE_STATUS_NAME_ZH = {
    "active": "启用",
    "inactive": "停用",
    "maintenance": "维护",
}


def allowed_range(domain: str) -> float:
    return DOMAIN_MAX_RANGE.get(domain, DEFAULT_MAX_RANGE)


def distance_to_region(position: dict[str, float], bounds: dict[str, list[float]]) -> float:
    def axis_distance(value: float, limits: list[float] | None) -> float:
        if not limits:
            return 0.0
        low, high = limits
        if value < low:
            return low - value
        if value > high:
            return value - high
        return 0.0

    dx = axis_distance(position.get("x", 0.0), bounds.get("x"))
    dy = axis_distance(position.get("y", 0.0), bounds.get("y"))
    return math.hypot(dx, dy)


def _message_payload(message_id: str, message: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": message_id,
        "code": message.get("code", ""),
        "name_zh": message.get("name_zh", message_id),
        "name_en": message.get("name_en", message_id),
    }


def _sensor_payload(sensor_id: str, sensor: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": sensor_id,
        "name_zh": sensor.get("name_zh", sensor_id),
        "name_en": sensor.get("name_en", sensor_id),
    }


def _link_payload(link_id: str, link: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": link_id,
        "name_zh": link.get("name_zh", link_id),
        "name_en": link.get("name_en", link_id),
    }


def load_tasks() -> dict[str, dict[str, Any]]:
    base_config = load_base_config()
    messages = base_config.get("messages", {})
    tasks: dict[str, dict[str, Any]] = {}
    for task_id, task in base_config.get("tasks", {}).items():
        required_messages = []
        for message_id in task.get("required_messages", []):
            message = messages[message_id]
            required_messages.append({
                "code": message.get("code", ""),
                "msg_id": message_id,
                "name_zh": message.get("name_zh", message_id),
                "name_en": message.get("name_en", message_id),
                "description": message.get("description_zh", ""),
            })
        tasks[task_id] = {
            "task_id": task_id,
            "task_name_zh": task.get("name_zh", task_id),
            "task_name_en": task.get("name_en", task_id),
            "description": task.get("description_zh", ""),
            "required_messages": required_messages,
        }
    return tasks


def find_task(task_query: str) -> dict[str, Any]:
    for task in load_tasks().values():
        if task_query in (task["task_id"], task["task_name_zh"], task["task_name_en"]):
            return task
    raise ValueError(f"未找到任务: {task_query}")


def load_regions() -> dict[str, dict[str, Any]]:
    scenario_config = load_scenario_config()
    regions: dict[str, dict[str, Any]] = {}
    for region_id, region in scenario_config.get("regions", {}).items():
        code = normalize_region(region_id)
        regions[code] = {
            "name": code,
            "name_zh": region.get("name_zh", code),
            "bounds": region.get("bounds", {}),
            "description": region.get("description_zh", ""),
        }
    return regions


def load_region_data() -> dict[str, Any]:
    return {"regions": list(load_regions().values())}


def get_region_bounds(region_data: dict[str, Any], region_name: str) -> dict[str, list[float]]:
    region_code = normalize_region(region_name)
    if isinstance(region_data.get("regions"), dict):
        region = region_data["regions"].get(region_code)
        if region:
            return region.get("bounds", {})
    for region in region_data.get("regions", []):
        region_candidates = {normalize_region(region.get("name", "")), normalize_region(region.get("name_zh", ""))}
        if region_code in region_candidates:
            return region.get("bounds", {})
    raise ValueError(f"未找到区域: {region_name}")


def _normalize_node(node: dict[str, Any], base_config: dict[str, Any]) -> dict[str, Any]:
    platform_type_id = node["platform_type_id"]
    platform_type = base_config["platform_types"][platform_type_id]
    sensors = base_config.get("sensors", {})
    links = base_config.get("links", {})
    messages = base_config.get("messages", {})
    capabilities = platform_type.get("message_capabilities", {})
    can_tx_messages = list(capabilities.get("can_tx_messages", []))
    can_rx_messages = list(capabilities.get("can_rx_messages", []))
    can_relay_messages = list(capabilities.get("can_relay_messages", []))
    message_ids = []
    for message_id in can_tx_messages + can_rx_messages + can_relay_messages:
        if message_id not in message_ids:
            message_ids.append(message_id)
    original_id = node.get("original_id")
    normalized_id = original_id if original_id is not None else node.get("node_id")
    return {
        "id": normalized_id,
        "node_id": node.get("node_id", str(normalized_id)),
        "original_id": original_id,
        "platform_type_id": platform_type_id,
        "platform_type": platform_type_id,
        "platform_type_name_zh": platform_type.get("name_zh", platform_type_id),
        "platform_type_name_en": platform_type.get("name_en", platform_type_id),
        "platform_class": node.get("platform_class", platform_type.get("platform_class", "")),
        "domain": node.get("domain", platform_type.get("domain", "")),
        "domain_zh": "空域" if node.get("domain", platform_type.get("domain", "")) == "air" else "地面",
        "role": node.get("role", platform_type.get("role", "")),
        "role_zh": ROLE_NAME_ZH.get(node.get("role", platform_type.get("role", "")), node.get("role", platform_type.get("role", ""))),
        "status": node.get("status", "active"),
        "status_zh": NODE_STATUS_NAME_ZH.get(node.get("status", "active"), node.get("status", "active")),
        "position": dict(node.get("position", {})),
        "region": normalize_region(node.get("region", "")),
        "sensors": [_sensor_payload(sensor_id, sensors[sensor_id]) for sensor_id in platform_type.get("sensors", [])],
        "links": [_link_payload(link_id, links[link_id]) for link_id in platform_type.get("links", [])],
        "messages": [_message_payload(message_id, messages[message_id]) for message_id in message_ids],
        "can_tx_messages": can_tx_messages,
        "can_rx_messages": can_rx_messages,
        "can_relay_messages": can_relay_messages,
        "supported_tasks": list(platform_type.get("supported_tasks", [])),
    }


def load_nodes() -> dict[Any, dict[str, Any]]:
    base_config = load_base_config()
    scenario_config = load_scenario_config()
    nodes = {}
    for node in scenario_config.get("nodes", []):
        normalized = _normalize_node(node, base_config)
        nodes[normalized["id"]] = normalized
    return nodes


def load_positions() -> dict[Any, dict[str, float]]:
    return {node_id: dict(node.get("position", {})) for node_id, node in load_nodes().items()}


def find_nodes_for_task(task_id: str, region_query: str | None = None) -> list[dict[str, Any]]:
    region_code = normalize_region(region_query) if region_query else None
    task = load_tasks()[task_id]
    required_message_ids = {item["msg_id"] for item in task["required_messages"]}
    matched_nodes = []
    for node in load_nodes().values():
        if region_code and node.get("region") != region_code:
            continue
        if task_id not in set(node.get("supported_tasks", [])):
            continue
        node_message_ids = set(node.get("can_tx_messages", [])) | set(node.get("can_rx_messages", [])) | set(node.get("can_relay_messages", []))
        if not node_message_ids.intersection(required_message_ids):
            continue
        matched_nodes.append(node)
    return matched_nodes
