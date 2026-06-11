import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import (
    THREAD_EVENTS_PATH,
    THREAD_GRAPH_PATH,
    THREAD_ONTOLOGY_PATH,
    THREAD_QUADS_PATH,
    THREAD_REPORT_PATH,
)
from perception.scenario.build_doc_scenario_kg import (
    DEFAULT_DOCX_PATH,
    SCENARIO_ID,
    build_doc_scenario_kg,
    clean_id,
    read_docx_tables,
)

SCHEMA_VERSION = "doc_temporal_events_v1"
GRAPH_SCHEMA_VERSION = "doc_temporal_graph_v1"

EVENT_TABLE_INDEX = 8

EXECUTOR_RULES = [
    ("initial_recon", ["初始侦察", "侦察", "态势"], ["侦察", "监视", "卫星", "无人机"]),
    ("planning_command", ["方案", "任务下达", "规划", "指挥"], ["指挥控制", "通信中继", "指挥"]),
    ("maneuver_deploy", ["机动", "部署", "进入预定位置"], ["机动运输", "指挥控制", "火力打击"]),
    ("fire_strike", ["火力打击", "第一轮火力", "补充打击", "集中打击", "打击蓝方", "打击后撤", "巡飞弹", "火箭炮"], ["火力打击", "巡飞弹", "火箭炮", "无人车"]),
    ("relay_recovery", ["通信恢复", "中继", "通信链路"], ["通信中继", "指挥控制", "旋翼无人机"]),
    ("close_recon", ["抵近侦察", "前出", "毁伤评估", "持续监视"], ["侦察", "无人车", "旋翼无人机"]),
    ("pursuit_control", ["追击", "夺控", "封控", "巡逻"], ["机动运输", "火力打击", "侦察", "无人车"]),
]

TARGET_RULES = [
    ("command_post", ["指挥所", "指挥体系"], ["指挥所", "指挥车"]),
    ("communication_node", ["通信节点", "通信链路", "协同受影响"], ["通信节点", "电台"]),
    ("radar", ["雷达"], ["雷达"]),
    ("air_defense", ["防空", "高炮", "地空导弹"], ["防空", "高炮", "地空导弹"]),
    ("artillery", ["火炮", "炮兵", "迫击炮"], ["炮", "榴弹"]),
    ("ew", ["电抗", "电子", "干扰", "信息战"], ["电子", "干扰", "情报"]),
    ("retreat_vehicle", ["后撤车辆", "后撤", "撤退", "退却"], ["装甲", "输送车", "军卡", "指挥车"]),
]

ACTION_TYPE_RULES = [
    ("reconnaissance", "侦察", ["初始侦察", "前出侦察", "抵近侦察", "持续监视", "态势"]),
    ("planning", "规划", ["方案", "任务规划", "打击计划", "作战方案"]),
    ("command_and_deploy", "指挥与机动部署", ["任务下达", "机动部署", "进入预定位置"]),
    ("battle_damage_assessment", "毁伤评估", ["毁伤评估", "评估打击效果", "态势更新"]),
    ("fire_strike", "火力打击", ["火力打击", "补充打击", "集中打击", "通信节点打击", "指挥所打击", "残敌清除"]),
    ("damage_reorganization", "受损重组", ["受损", "重编组", "失控", "重新分配"]),
    ("communication_recovery", "通信恢复", ["通信恢复", "中继", "通信链路恢复"]),
    ("pursuit_control", "追击夺控", ["追击", "夺控", "后撤目标"]),
    ("border_blockade", "封控对峙", ["封控", "对峙", "巡逻监视"]),
]

STATE_CHANGE_RULES = [
    ("T-K1", "initial_situation_built", "初始战场态势形成，重点目标被标记", ["态势", "目标识别"]),
    ("T-K2", "strike_plan_generated", "打击计划、兵力编组和机动路线生成", ["指挥控制"]),
    ("T-K3", "red_units_deployed", "红方无人装备进入预定位置", ["机动运输", "指挥控制"]),
    ("T-K4", "targets_confirmed_loitering_ready", "目标进一步确认，巡飞弹进入待机状态", ["侦察", "火力打击"]),
    ("T", "blue_key_nodes_damaged", "蓝方火炮、防空、雷达等关键节点受损，红方开始承受反制", ["火力打击", "防空", "侦察"]),
    ("T+Y1", "red_force_damaged_replanned", "红方发射单元受损、通信链路受干扰、部分无人机失控，触发动态重构和任务重分配", ["通信中继", "指挥控制", "火力打击"]),
    ("T+Y2", "communication_restored_blue_recon_degraded", "旋翼无人机建立临时中继，红方通信链路恢复，蓝方侦察能力下降", ["通信中继", "侦察"]),
    ("T+Y3", "high_value_targets_precise_location_acquired", "获取蓝方反斜面指挥所、通信节点等高价值目标精确位置", ["侦察", "指挥控制"]),
    ("T+Y4", "blue_command_capability_degraded", "蓝方指挥体系受损并开始收缩防御", ["指挥控制"]),
    ("T+Y5", "blue_communication_link_damaged", "蓝方通信链路受损，阵地协同能力下降", ["通信中继", "指挥控制"]),
    ("T+Y6", "residual_targets_reassigned", "态势更新，残余信息战平台和火力点重新分配打击任务", ["侦察", "火力打击", "指挥控制"]),
    ("T+Y7", "blue_defense_turns_to_retreat", "蓝方由阵地固守转为撤退，红方开始封控要道并打击后撤车辆", ["机动运输", "火力打击"]),
    ("T+Y8", "red_positions_controlled", "红方完成阵地夺控，接敌线前推", ["机动运输", "火力打击"]),
    ("T+Y9", "border_blockade_standoff_established", "进入边境封控和持续对峙状态", ["侦察", "作战支援"]),
]


def infer_action_type(event: dict[str, Any]) -> dict[str, str]:
    event_name = event["event_name"]
    if "毁伤评估" in event_name:
        return {"action_type_id": "battle_damage_assessment", "action_type_label": "毁伤评估"}
    if "通信恢复" in event_name:
        return {"action_type_id": "communication_recovery", "action_type_label": "通信恢复"}
    event_text = " ".join([event["event_name"], event["red_action"], event["blue_action"], event["simulation_result"]])
    for action_id, label, keywords in ACTION_TYPE_RULES:
        if text_matches(event_text, keywords):
            return {"action_type_id": action_id, "action_type_label": label}
    return {"action_type_id": "operation_support", "action_type_label": "作战支援"}


def infer_state_changes(event: dict[str, Any]) -> list[dict[str, Any]]:
    for marker, state_id, description, affected_capabilities in STATE_CHANGE_RULES:
        if event["time_marker"] == marker:
            return [{
                "state_id": state_id,
                "label": description.split("，", 1)[0],
                "description": description,
                "affected_capabilities": affected_capabilities,
            }]
    return []


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def parse_event_table(rows: list[list[str]]) -> list[dict[str, Any]]:
    events = []
    current_phase = ""
    event_rows = rows[1:]
    for index, row in enumerate(event_rows, start=1):
        if len(row) < 6:
            continue
        phase, marker, event_name, red_action, blue_action, simulation = [item.strip() for item in row[:6]]
        if phase:
            current_phase = phase
        if not marker or not event_name:
            continue
        event_id = f"event_{index:02d}_{clean_id(marker)}"
        events.append({
            "event_id": event_id,
            "sequence_index": index,
            "phase": current_phase,
            "time_marker": marker,
            "event_name": event_name,
            "red_action": red_action,
            "blue_action": blue_action,
            "simulation_result": simulation,
        })
    for index, event in enumerate(events):
        event["depends_on"] = [events[index - 1]["event_id"]] if index else []
        event["precedes"] = [events[index + 1]["event_id"]] if index < len(events) - 1 else []
    return events


def load_document_events(docx_path: Path = DEFAULT_DOCX_PATH) -> list[dict[str, Any]]:
    tables = read_docx_tables(docx_path)
    if len(tables) <= EVENT_TABLE_INDEX:
        raise ValueError(f"文档缺少任务阶段表: {docx_path}")
    return parse_event_table(tables[EVENT_TABLE_INDEX])


def unit_text(unit: dict[str, Any]) -> str:
    return " ".join([
        unit.get("unit_name", ""),
        unit.get("platform", ""),
        unit.get("unit_type", ""),
        " ".join(unit.get("weapons", [])),
        " ".join(unit.get("capabilities", [])),
    ])


def text_matches(text: str, keywords: list[str]) -> bool:
    return any(keyword and keyword in text for keyword in keywords)


def select_by_rules(event_text: str, units: list[dict[str, Any]], rules: list[tuple[str, list[str], list[str]]]) -> tuple[list[str], list[str]]:
    selected: list[str] = []
    basis: list[str] = []
    for rule_name, event_keywords, unit_keywords in rules:
        if not text_matches(event_text, event_keywords):
            continue
        for unit in units:
            haystack = unit_text(unit)
            if text_matches(haystack, unit_keywords):
                if unit["unit_id"] not in selected:
                    selected.append(unit["unit_id"])
                basis.append(rule_name)
    return selected, sorted(set(basis))


def fallback_red_candidates(event_text: str, red_units: list[dict[str, Any]]) -> list[str]:
    if "打击" in event_text:
        return [unit["unit_id"] for unit in red_units if "火力打击" in unit.get("capabilities", [])]
    if "侦察" in event_text or "监视" in event_text:
        return [unit["unit_id"] for unit in red_units if "侦察" in unit.get("capabilities", [])]
    return []


def attach_candidates(events: list[dict[str, Any]], units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    red_units = [unit for unit in units if unit["side"] == "red"]
    blue_units = [unit for unit in units if unit["side"] == "blue"]
    enriched = []
    for event in events:
        event_text = " ".join([event["event_name"], event["red_action"], event["blue_action"], event["simulation_result"]])
        executors, executor_basis = select_by_rules(event_text, red_units, EXECUTOR_RULES)
        targets, target_basis = select_by_rules(event_text, blue_units, TARGET_RULES)
        if not executors:
            executors = fallback_red_candidates(event_text, red_units)
            if executors:
                executor_basis = ["fallback_action_capability"]
        row = dict(event)
        row["executor_candidate_unit_ids"] = executors
        row["target_candidate_unit_ids"] = targets
        row["selection_basis"] = {
            "executor_rules": executor_basis,
            "target_rules": target_basis,
            "source": "doc_explicit_units_and_rule_keywords",
        }
        row.update(infer_action_type(row))
        row["state_changes"] = infer_state_changes(row)
        enriched.append(row)
    return enriched


def build_events_payload(docx_path: Path = DEFAULT_DOCX_PATH) -> dict[str, Any]:
    scenario = build_doc_scenario_kg(docx_path)
    events = attach_candidates(load_document_events(docx_path), scenario["document"]["units"])
    payload = {
        "metadata": {
            "schema_version": SCHEMA_VERSION,
            "source_docx": str(docx_path),
            "source_sha256": scenario["document"]["metadata"]["source_sha256"],
            "scenario_id": SCENARIO_ID,
            "time_semantics": "relative_document_markers",
            "candidate_selection": "document_units_keyword_rules",
            "semantic_enrichment": "action_type_and_state_change_rules",
        },
        "task": {
            "task_id": "border_unmanned_operation",
            "task_name_zh": "红蓝双方边境无人作战",
            "description": "基于项目背景文档的红蓝双方无人作战场景",
        },
        "region": "DZ边境地区",
        "scenario": "project_background_unmanned_operation",
        "thread_id": "project_background_operation_timeline",
        "thread_name": "项目背景任务阶段时序",
        "planned_start_time": "202×年10月19日08时",
        "event_count": len(events),
        "state_change_count": sum(len(event.get("state_changes", [])) for event in events),
        "events": events,
        "units": scenario["document"]["units"],
        "environment_constraints": scenario["document"].get("environment_constraints", []),
    }
    payload["metadata"]["artifact_fingerprint"] = canonical_sha256(payload)
    return payload


def add_quad(quads: list[list[str]], seen: set[tuple[str, str, str, str]], head: str, relation: str, tail: str, timestamp: str) -> None:
    row = (head, relation, tail, timestamp)
    if row not in seen:
        seen.add(row)
        quads.append(list(row))


def build_quads(events_payload: dict[str, Any]) -> list[list[str]]:
    quads = [["head", "relation", "tail", "timestamp"]]
    seen: set[tuple[str, str, str, str]] = set()
    task_ref = f"Task:{events_payload['task']['task_id']}"
    thread_ref = f"Thread:{events_payload['thread_id']}"
    add_quad(quads, seen, task_ref, "has_name", "红蓝无人作战任务", events_payload["planned_start_time"])
    add_quad(quads, seen, thread_ref, "has_name", events_payload["thread_name"], events_payload["planned_start_time"])
    add_quad(quads, seen, task_ref, "has_thread", thread_ref, events_payload["planned_start_time"])
    for event in events_payload["events"]:
        timestamp = event["time_marker"]
        phase_ref = f"Phase:{clean_id(event['phase'])}"
        event_ref = f"Event:{event['event_id']}"
        time_ref = f"TimeMarker:{clean_id(event['time_marker'])}"
        red_action_ref = f"RedAction:{event['event_id']}"
        blue_action_ref = f"BlueAction:{event['event_id']}"
        result_ref = f"SimulationResult:{event['event_id']}"
        action_type_ref = f"ActionType:{event['action_type_id']}"
        add_quad(quads, seen, task_ref, "has_phase", phase_ref, timestamp)
        add_quad(quads, seen, thread_ref, "has_phase", phase_ref, timestamp)
        add_quad(quads, seen, phase_ref, "has_name", event["phase"], timestamp)
        add_quad(quads, seen, phase_ref, "has_time_marker", time_ref, timestamp)
        add_quad(quads, seen, time_ref, "has_name", event["time_marker"], timestamp)
        add_quad(quads, seen, phase_ref, "contains_event", event_ref, timestamp)
        add_quad(quads, seen, event_ref, "has_name", event["event_name"], timestamp)
        add_quad(quads, seen, event_ref, "at_time_marker", event["time_marker"], timestamp)
        add_quad(quads, seen, event_ref, "occurs_at", time_ref, timestamp)
        add_quad(quads, seen, event_ref, "has_action_type", action_type_ref, timestamp)
        add_quad(quads, seen, action_type_ref, "has_name", event["action_type_label"], timestamp)
        add_quad(quads, seen, event_ref, "has_red_action", red_action_ref, timestamp)
        add_quad(quads, seen, red_action_ref, "has_description", event["red_action"], timestamp)
        add_quad(quads, seen, event_ref, "has_blue_action", blue_action_ref, timestamp)
        add_quad(quads, seen, blue_action_ref, "has_description", event["blue_action"], timestamp)
        add_quad(quads, seen, event_ref, "has_simulation_result", result_ref, timestamp)
        add_quad(quads, seen, result_ref, "has_description", event["simulation_result"], timestamp)
        for unit_id in event["executor_candidate_unit_ids"]:
            add_quad(quads, seen, event_ref, "has_executor_candidate", f"ForceUnit:{unit_id}", timestamp)
        for unit_id in event["target_candidate_unit_ids"]:
            add_quad(quads, seen, event_ref, "has_target_candidate", f"ForceUnit:{unit_id}", timestamp)
        for dependency in event["depends_on"]:
            add_quad(quads, seen, event_ref, "depends_on", f"Event:{dependency}", timestamp)
        for successor in event["precedes"]:
            add_quad(quads, seen, event_ref, "precedes", f"Event:{successor}", timestamp)
        for state_change in event.get("state_changes", []):
            state_ref = f"State:{state_change['state_id']}"
            add_quad(quads, seen, event_ref, "causes_state_change", state_ref, timestamp)
            add_quad(quads, seen, state_ref, "has_name", state_change["label"], timestamp)
            add_quad(quads, seen, state_ref, "has_description", state_change["description"], timestamp)
            if event["action_type_id"] == "damage_reorganization":
                add_quad(quads, seen, event_ref, "triggers_replanning", state_ref, timestamp)
            if event["action_type_id"] in {"reconnaissance", "battle_damage_assessment"}:
                add_quad(quads, seen, event_ref, "updates_situation", state_ref, timestamp)
            for capability in state_change.get("affected_capabilities", []):
                add_quad(quads, seen, state_ref, "affects_capability", f"Capability:{clean_id(capability)}", timestamp)
    return quads


def entity_type(entity: str) -> str:
    return entity.split(":", 1)[0] if ":" in entity else "Literal"


def is_entity_ref(value: str) -> bool:
    return entity_type(value) in {
        "Task", "Thread", "Phase", "Event", "TimeMarker", "RedAction", "BlueAction", "SimulationResult",
        "ForceUnit", "ActionType", "State", "Capability"
    }


def entity_label(entity: str, unit_by_id: dict[str, dict[str, Any]], label_by_entity: dict[str, str] | None = None) -> str:
    if label_by_entity and entity in label_by_entity:
        return label_by_entity[entity]
    if entity.startswith("ForceUnit:"):
        unit_id = entity.split(":", 1)[1]
        return unit_by_id.get(unit_id, {}).get("unit_name", unit_id)
    if entity.startswith("Capability:"):
        return entity.split(":", 1)[1].replace("_", " ")
    return entity.split(":", 1)[-1]


def build_temporal_graph(events_payload: dict[str, Any], quads: list[list[str]]) -> dict[str, Any]:
    unit_by_id = {unit["unit_id"]: unit for unit in events_payload["units"]}
    label_by_entity = {
        head: tail
        for head, relation, tail, _ in quads[1:]
        if relation == "has_name"
    }
    label_by_entity[f"Task:{events_payload['task']['task_id']}"] = "红蓝无人作战任务"
    for event in events_payload["events"]:
        label_by_entity[f"Event:{event['event_id']}"] = event["event_id"]
        label_by_entity[f"RedAction:{event['event_id']}"] = event["red_action"]
        label_by_entity[f"BlueAction:{event['event_id']}"] = event["blue_action"]
        label_by_entity[f"SimulationResult:{event['event_id']}"] = event["simulation_result"]
    entities = sorted({
        entity
        for head, _, tail, _ in quads[1:]
        for entity in (head, tail)
        if is_entity_ref(entity)
    })
    executor_ids = {
        tail for _, relation, tail, _ in quads[1:]
        if relation == "has_executor_candidate"
    }
    target_ids = {
        tail for _, relation, tail, _ in quads[1:]
        if relation == "has_target_candidate"
    }
    links = [
        {
            "source": head,
            "target": tail,
            "relation": relation,
            "candidate": relation in {"has_executor_candidate", "has_target_candidate"},
            "candidate_role": "executor" if relation == "has_executor_candidate" else "target" if relation == "has_target_candidate" else None,
        }
        for head, relation, tail, _ in quads[1:]
        if is_entity_ref(head) and is_entity_ref(tail)
    ]
    return {
        "metadata": {
            "schema_version": GRAPH_SCHEMA_VERSION,
            "entity_count": len(entities),
            "relation_count": len(links),
            "quad_count": len(quads) - 1,
            "candidate_node_count": len(executor_ids | target_ids),
            "executor_candidate_count": len(executor_ids),
            "target_candidate_count": len(target_ids),
            "state_node_count": sum(1 for entity in entities if entity.startswith("State:")),
            "action_type_count": sum(1 for entity in entities if entity.startswith("ActionType:")),
        },
        "nodes": [
            {
                "id": entity,
                "type": entity_type(entity),
                "label": entity_label(entity, unit_by_id, label_by_entity),
                "candidate": entity in executor_ids or entity in target_ids,
                "candidate_role": "executor" if entity in executor_ids else "target" if entity in target_ids else None,
                "side": unit_by_id.get(entity.split(":", 1)[-1], {}).get("side") if entity.startswith("ForceUnit:") else None,
            }
            for entity in entities
        ],
        "links": links,
    }


def iri(namespace: str, value: str) -> str:
    return f"<urn:gentkg:{namespace}:{quote(value, safe='')}>" 


def render_ontology(quads: list[list[str]]) -> str:
    entities = sorted({
        entity
        for head, _, tail, _ in quads[1:]
        for entity in (head, tail)
        if is_entity_ref(entity)
    })
    relations = sorted({relation for _, relation, _, _ in quads[1:]})
    literal_relations = {"has_name", "at_time_marker", "has_description"}
    lines = [
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "",
        "<urn:gentkg:ontology:doc-temporal-operation> a owl:Ontology ;",
        '  rdfs:label "项目背景文档驱动作战时序知识图谱"@zh .',
        "",
    ]
    for kind in sorted({entity_type(entity) for entity in entities}):
        lines.append(f"{iri('class', kind)} a owl:Class .")
    lines.append("")
    for relation in relations:
        property_type = "owl:DatatypeProperty" if relation in literal_relations else "owl:ObjectProperty"
        lines.append(f"{iri('relation', relation)} a {property_type} .")
    lines.append("")
    for entity in entities:
        lines.append(f"{iri('entity', entity)} a {iri('class', entity_type(entity))} .")
    lines.append("")
    for head, relation, tail, _ in quads[1:]:
        if relation in literal_relations:
            lines.append(f"{iri('entity', head)} {iri('relation', relation)} {json.dumps(tail, ensure_ascii=False)} .")
        elif is_entity_ref(tail):
            lines.append(f"{iri('entity', head)} {iri('relation', relation)} {iri('entity', tail)} .")
    return "\n".join(lines) + "\n"


def write_quads(quads: list[list[str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in quads:
            handle.write("\t".join(row) + "\n")


def build_report(events_payload: dict[str, Any], graph: dict[str, Any]) -> str:
    return "\n".join([
        "项目背景文档驱动作战时序知识图谱构建报告",
        f"源文档: {events_payload['metadata']['source_docx']}",
        f"源文档SHA-256: {events_payload['metadata']['source_sha256']}",
        f"事件数: {events_payload['event_count']}",
        f"状态变化数: {events_payload.get('state_change_count', 0)}",
        f"图谱实体数: {graph['metadata']['entity_count']}",
        f"关系事实数: {graph['metadata']['relation_count']}",
        f"执行候选单位数: {graph['metadata']['executor_candidate_count']}",
        f"目标候选单位数: {graph['metadata']['target_candidate_count']}",
        f"行动类型数: {graph['metadata'].get('action_type_count', 0)}",
        f"状态节点数: {graph['metadata'].get('state_node_count', 0)}",
    ]) + "\n"


def build_doc_temporal_kg(
    docx_path: Path = DEFAULT_DOCX_PATH,
    events_path: Path = THREAD_EVENTS_PATH,
    quads_path: Path = THREAD_QUADS_PATH,
    graph_path: Path = THREAD_GRAPH_PATH,
    ontology_path: Path = THREAD_ONTOLOGY_PATH,
    report_path: Path = THREAD_REPORT_PATH,
) -> dict[str, Any]:
    events_payload = build_events_payload(docx_path)
    quads = build_quads(events_payload)
    graph = build_temporal_graph(events_payload, quads)
    ontology_text = render_ontology(quads)
    payload_for_hash = json.loads(json.dumps(events_payload, ensure_ascii=False))
    payload_for_hash["metadata"]["quads_fingerprint"] = canonical_sha256(quads)
    payload_for_hash["metadata"]["temporal_graph_fingerprint"] = canonical_sha256(graph)
    payload_for_hash["metadata"]["ontology_sha256"] = hashlib.sha256(ontology_text.encode("utf-8")).hexdigest()
    payload_for_hash["metadata"]["artifact_fingerprint"] = canonical_sha256(payload_for_hash)

    events_path.parent.mkdir(parents=True, exist_ok=True)
    events_path.write_text(json.dumps(payload_for_hash, ensure_ascii=False, indent=2), encoding="utf-8")
    write_quads(quads, quads_path)
    graph_path.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    ontology_path.write_text(ontology_text, encoding="utf-8")
    report_path.write_text(build_report(payload_for_hash, graph), encoding="utf-8")
    return {"events_payload": payload_for_hash, "quads": quads, "graph": graph, "ontology_text": ontology_text}


def main() -> None:
    parser = argparse.ArgumentParser(description="从项目背景文档构建红蓝无人作战任务阶段时序知识图谱")
    parser.add_argument("--docx", type=Path, default=DEFAULT_DOCX_PATH, help="项目背景 docx 文档路径")
    parser.add_argument("--events", type=Path, default=THREAD_EVENTS_PATH)
    parser.add_argument("--quads", type=Path, default=THREAD_QUADS_PATH)
    parser.add_argument("--graph", type=Path, default=THREAD_GRAPH_PATH)
    parser.add_argument("--ontology", type=Path, default=THREAD_ONTOLOGY_PATH)
    parser.add_argument("--report", type=Path, default=THREAD_REPORT_PATH)
    args = parser.parse_args()
    result = build_doc_temporal_kg(args.docx, args.events, args.quads, args.graph, args.ontology, args.report)
    print(json.dumps({
        "events": str(args.events),
        "quads": str(args.quads),
        "graph": str(args.graph),
        "ontology": str(args.ontology),
        "event_count": result["events_payload"]["event_count"],
        "quad_count": len(result["quads"]) - 1,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
