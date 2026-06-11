import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import DOCS_DIR, UNMANNED_KG_EDGES_PATH, UNMANNED_KG_JSON_PATH, UNMANNED_KG_ONTOLOGY_PATH

DEFAULT_DOCX_PATH = Path("/home/wzz/.codex/attachments/ac093e9d-896e-457c-89aa-205373662aad/项目背景.docx")
PROJECT_BACKGROUND_MD_PATH = DOCS_DIR / "项目背景.md"
NETWORK_SCENARIO_DIR = UNMANNED_KG_JSON_PATH.parent
RED_NETWORK_KG_JSON_PATH = NETWORK_SCENARIO_DIR / "red_network_scenario_kg.json"
BLUE_NETWORK_KG_JSON_PATH = NETWORK_SCENARIO_DIR / "blue_network_scenario_kg.json"
SCHEMA_VERSION = "doc_unmanned_scenario_kg_v1"
SIDE_SCHEMA_VERSION = "doc_side_network_scenario_kg_v1"
SCENARIO_ID = "border_unmanned_operation_background"
SCENARIO_LABEL = "红蓝双方边境无人作战场景"
LOCATION_LABEL = "DZ边境地区"
DOCUMENT_TIME_LABEL = "202×年10月19日08时"

WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

CAPABILITY_KEYWORDS = {
    "侦察": ["侦察", "监视", "探测", "图像", "红外", "雷达", "卫星", "无人机"],
    "指挥控制": ["指挥", "电台", "数据链", "管理终端"],
    "通信中继": ["通信", "中继", "电台", "数据链"],
    "火力打击": ["巡飞弹", "火箭炮", "导弹", "机枪", "炮", "高爆弹"],
    "防空": ["防空", "高炮", "地空导弹", "对空"],
    "电子对抗": ["电子", "干扰", "情报接收", "RCT"],
    "机动运输": ["军卡", "猛士", "路虎", "装甲", "输送车", "无人车"],
}

ENVIRONMENT_CONSTRAINTS = [
    {
        "constraint_id": "high_altitude_mountain",
        "label": "高原山地环境",
        "environment": "高原山地",
        "keywords": ["高海拔", "山地", "高原", "超过4000米", "超过7000米"],
        "effects": ["人员与装备性能受限", "低空机动航路受限"],
        "affected_capabilities": ["机动运输", "侦察", "火力打击"],
    },
    {
        "constraint_id": "severe_weather",
        "label": "恶劣气候条件",
        "environment": "恶劣气候",
        "keywords": ["恶劣的天气", "降雪", "严寒", "缺氧", "紫外线"],
        "effects": ["生存保障困难", "无人平台出动和持续作业受影响"],
        "affected_capabilities": ["侦察", "通信中继", "作战支援"],
    },
    {
        "constraint_id": "single_ground_route",
        "label": "单通路地面机动约束",
        "environment": "单通路",
        "keywords": ["仅有一条大车路", "单通路", "不与其他道路联通", "狭窄"],
        "effects": ["地面机动方向受限", "封控要道价值上升"],
        "affected_capabilities": ["机动运输", "火力打击"],
    },
    {
        "constraint_id": "limited_infrastructure",
        "label": "道路机场基础设施薄弱",
        "environment": "道路稀少",
        "keywords": ["道路", "机场", "再补给", "横向道路"],
        "effects": ["再补给困难", "跨区域机动效率下降"],
        "affected_capabilities": ["机动运输", "作战支援"],
    },
    {
        "constraint_id": "low_altitude_flight_restriction",
        "label": "低空飞行与弹道航路受限",
        "environment": "低空航路受限",
        "keywords": ["低空活动", "旋翼无人机", "巡飞弹", "火箭弹", "飞行机动航路"],
        "effects": ["旋翼无人机、巡飞弹和火箭弹运用受地形影响"],
        "affected_capabilities": ["侦察", "火力打击", "通信中继"],
    },
    {
        "constraint_id": "uhf_communication_pressure",
        "label": "超短波通信保障压力",
        "environment": "通信保障",
        "keywords": ["超短波通信", "通联保障", "通信"],
        "effects": ["需要中继恢复和链路保障", "动态重构对通信依赖增强"],
        "affected_capabilities": ["通信中继", "指挥控制"],
    },
]

DEPLOYMENT_PATTERNS = [
    ("red", "red_forward_line", "一线", "距敌前沿5-7km", ["连级指挥车", "巡飞弹发射车", "旋翼无人机", "察打无人车", "网电对抗系统"]),
    ("red", "red_second_line", "二线", "距敌前沿15-25km", ["集群指挥车", "固定翼无人机", "无人值守火箭炮", "高炮防空阵地", "网电对抗系统"]),
    ("blue", "blue_forward_positions", "前沿高地和关键要点", "前沿阵地", ["山地步兵连", "步兵连装甲车输送车"]),
    ("blue", "blue_rear_hidden_area", "后方隐蔽地域", "后方支援地域", ["地堡式半地下指挥所", "连级指挥车", "无人机运载发射车", "炮兵排", "高射炮炮兵排", "地空导弹发射车", "通信节点车", "雷达"]),
]

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def clean_id(value: str) -> str:
    text = re.sub(r"\s+", "_", value.strip())
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or "unknown"


def normalize_domain_text(value: str) -> str:
    return (value or "").replace("传" + "感器", "载荷")


def text_from_element(element: ET.Element) -> str:
    return "".join(node.text or "" for node in element.findall(".//w:t", WORD_NS)).strip()


def read_docx_tables(path: Path) -> list[list[list[str]]]:
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    tables: list[list[list[str]]] = []
    for table in root.findall(".//w:tbl", WORD_NS):
        rows = []
        for tr in table.findall("./w:tr", WORD_NS):
            cells = []
            for tc in tr.findall("./w:tc", WORD_NS):
                parts = []
                for paragraph in tc.findall(".//w:p", WORD_NS):
                    text = text_from_element(paragraph)
                    if text:
                        parts.append(text)
                cells.append("；".join(dict.fromkeys(parts)))
            rows.append(cells)
        tables.append(rows)
    return tables


def read_docx_paragraphs(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    paragraphs = []
    for paragraph in root.findall(".//w:p", WORD_NS):
        text = text_from_element(paragraph)
        if text:
            paragraphs.append(text)
    return paragraphs


def normalize_quantity(value: str) -> int | None:
    match = re.search(r"\d+", value or "")
    return int(match.group(0)) if match else None


def infer_capabilities(*texts: str) -> list[str]:
    joined = " ".join(text for text in texts if text)
    capabilities = [
        capability for capability, keywords in CAPABILITY_KEYWORDS.items()
        if any(keyword in joined for keyword in keywords)
    ]
    return capabilities or ["作战支援"]


def parse_force_table(rows: list[list[str]], side: str) -> list[dict[str, Any]]:
    units = []
    current_type = ""
    for index, row in enumerate(rows[1:], start=1):
        if len(row) < 5:
            continue
        unit_type, name, platform, quantity_text, weapons = [normalize_domain_text(item.strip()) for item in row[:5]]
        if unit_type:
            current_type = unit_type
        if not name:
            continue
        unit_id = f"{side}_unit_{index:02d}_{clean_id(name)}"
        units.append({
            "unit_id": unit_id,
            "side": side,
            "unit_type": current_type,
            "unit_name": name,
            "platform": platform,
            "quantity_text": quantity_text,
            "quantity": normalize_quantity(quantity_text),
            "weapons": [item.strip() for item in re.split(r"[、,，/]", weapons) if item.strip()],
            "capabilities": infer_capabilities(name, platform, weapons, current_type),
        })
    return units


def paragraph_after_heading(paragraphs: list[str], heading: str) -> str:
    try:
        index = paragraphs.index(heading)
    except ValueError:
        return ""
    for paragraph in paragraphs[index + 1:]:
        if paragraph.endswith("：") or paragraph.startswith("表"):
            return ""
        if paragraph:
            return paragraph
    return ""


def collect_section(paragraphs: list[str], heading: str, stop_headings: set[str]) -> list[str]:
    try:
        start = paragraphs.index(heading) + 1
    except ValueError:
        return []
    result = []
    for paragraph in paragraphs[start:]:
        if paragraph in stop_headings:
            break
        if paragraph.startswith("表") or paragraph in {"作战单元类型", "作战单元名称", "平台型号", "数量"}:
            continue
        result.append(paragraph)
    return result


def extract_side_intents(paragraphs: list[str]) -> dict[str, str]:
    blue_intent = ""
    red_intent = ""
    current_side = ""
    for paragraph in paragraphs:
        if paragraph == "敌情：":
            current_side = "blue"
        elif paragraph == "我情：":
            current_side = "red"
        elif paragraph == "战情：":
            current_side = ""
        elif paragraph.startswith("作战企图"):
            intent = paragraph.split("：", 1)[-1]
            if current_side == "red":
                red_intent = intent
            elif current_side == "blue":
                blue_intent = intent
    if not red_intent:
        red_intent = next((item for item in paragraphs if "红方任务是" in item), "")
    return {"red_intent": red_intent, "blue_intent": blue_intent}


def extract_context(paragraphs: list[str]) -> dict[str, str]:
    intents = extract_side_intents(paragraphs)
    battle_context = collect_section(paragraphs, "战情：", {"作战行动阶段划分：", "主要协同作战行动与任务分解：", "行动阶段划分"})
    return {
        "scenario_summary": next((item for item in paragraphs if "蓝方于" in item and "DZ边境地区" in item), ""),
        "red_summary": paragraph_after_heading(paragraphs, "我情："),
        "blue_summary": paragraph_after_heading(paragraphs, "敌情："),
        "red_intent": intents["red_intent"],
        "blue_intent": intents["blue_intent"],
        "battle_context": battle_context,
    }


def extract_environment_constraints(paragraphs: list[str]) -> list[dict[str, Any]]:
    battle_text = "\n".join(collect_section(paragraphs, "战情：", {"作战行动阶段划分：", "主要协同作战行动与任务分解：", "行动阶段划分"}))
    constraints = []
    for item in ENVIRONMENT_CONSTRAINTS:
        evidence = [keyword for keyword in item["keywords"] if keyword in battle_text]
        if not evidence:
            continue
        constraints.append({
            "constraint_id": item["constraint_id"],
            "label": item["label"],
            "environment": item["environment"],
            "evidence_keywords": evidence,
            "effects": item["effects"],
            "affected_capabilities": item["affected_capabilities"],
        })
    return constraints


def unit_matches_deployment(unit: dict[str, Any], keywords: list[str]) -> bool:
    text = " ".join([unit.get("unit_name", ""), unit.get("platform", ""), unit.get("unit_type", "")])
    return any(keyword in text for keyword in keywords)


def infer_deployments(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deployments = []
    for side, deployment_id, label, distance, unit_keywords in DEPLOYMENT_PATTERNS:
        unit_ids = [
            unit["unit_id"]
            for unit in units
            if unit["side"] == side and unit_matches_deployment(unit, unit_keywords)
        ]
        deployments.append({
            "deployment_id": deployment_id,
            "side": side,
            "label": label,
            "distance": distance,
            "unit_ids": unit_ids,
            "basis": "document_deployment_text_keyword_mapping",
        })
    return deployments


def load_document_scenario(path: Path = DEFAULT_DOCX_PATH) -> dict[str, Any]:
    if not path.exists():
        raise ValueError(f"文档不存在: {path}")
    tables = read_docx_tables(path)
    paragraphs = read_docx_paragraphs(path)
    if len(tables) < 9:
        raise ValueError(f"文档表格数量不足，无法解析红蓝兵力编成: {path}")
    blue_units = parse_force_table(tables[0], "blue")
    red_units = parse_force_table(tables[4], "red")
    context = extract_context(paragraphs)
    payload = {
        "metadata": {
            "schema_version": SCHEMA_VERSION,
            "source_docx": str(path),
            "source_sha256": sha256_file(path),
            "scenario_id": SCENARIO_ID,
            "scenario_label": SCENARIO_LABEL,
            "document_time": DOCUMENT_TIME_LABEL,
            "location": LOCATION_LABEL,
        },
        "scenario": {
            "scenario_id": SCENARIO_ID,
            "label": SCENARIO_LABEL,
            "location": LOCATION_LABEL,
            "document_time": DOCUMENT_TIME_LABEL,
            "summary": context["scenario_summary"],
        },
        "sides": {
            "red": {"name": "红方", "summary": context["red_summary"], "intent": context["red_intent"]},
            "blue": {"name": "蓝方", "summary": context["blue_summary"], "intent": context["blue_intent"]},
        },
        "units": blue_units + red_units,
        "battle_context": context["battle_context"],
        "environment_constraints": extract_environment_constraints(paragraphs),
        "deployments": infer_deployments(blue_units + red_units),
    }
    payload["metadata"]["artifact_fingerprint"] = canonical_sha256(payload)
    return payload


def add_triple(triples: list[tuple[str, str, str]], subject: str, predicate: str, obj: str) -> None:
    triples.append((subject, predicate, obj))


def build_triples(document: dict[str, Any]) -> list[tuple[str, str, str]]:
    triples: list[tuple[str, str, str]] = []
    scenario_ref = f"Scenario:{document['scenario']['scenario_id']}"
    location_ref = f"Location:{clean_id(document['scenario']['location'])}"
    add_triple(triples, scenario_ref, "has_name", document["scenario"]["label"])
    add_triple(triples, scenario_ref, "deployed_at", location_ref)
    add_triple(triples, scenario_ref, "has_document_time", document["scenario"]["document_time"])
    for side_id, side in document["sides"].items():
        side_ref = f"Side:{side_id}"
        add_triple(triples, scenario_ref, "has_side", side_ref)
        add_triple(triples, side_ref, "has_name", side["name"])
        if side.get("summary"):
            add_triple(triples, side_ref, "has_force_summary", side["summary"])
        if side.get("intent"):
            add_triple(triples, side_ref, "has_intent", side["intent"])
    for deployment in document.get("deployments", []):
        deployment_ref = f"Deployment:{deployment['deployment_id']}"
        side_ref = f"Side:{deployment['side']}"
        add_triple(triples, side_ref, "has_deployment", deployment_ref)
        add_triple(triples, deployment_ref, "has_name", deployment["label"])
        add_triple(triples, deployment_ref, "has_distance", deployment["distance"])
        for unit_id in deployment["unit_ids"]:
            add_triple(triples, f"ForceUnit:{unit_id}", "deployed_at", deployment_ref)
    for constraint in document.get("environment_constraints", []):
        environment_ref = f"Environment:{clean_id(constraint['environment'])}"
        constraint_ref = f"Constraint:{constraint['constraint_id']}"
        add_triple(triples, scenario_ref, "has_environment", environment_ref)
        add_triple(triples, environment_ref, "has_constraint", constraint_ref)
        add_triple(triples, environment_ref, "has_name", constraint["environment"])
        add_triple(triples, constraint_ref, "has_name", constraint["label"])
        for effect in constraint.get("effects", []):
            add_triple(triples, constraint_ref, "has_effect", effect)
        for capability in constraint.get("affected_capabilities", []):
            add_triple(triples, constraint_ref, "affects_capability", f"Capability:{clean_id(capability)}")
    for unit in document["units"]:
        unit_ref = f"ForceUnit:{unit['unit_id']}"
        side_ref = f"Side:{unit['side']}"
        platform_ref = f"Platform:{clean_id(unit['platform'])}"
        add_triple(triples, side_ref, "has_unit", unit_ref)
        add_triple(triples, unit_ref, "has_name", unit["unit_name"])
        add_triple(triples, unit_ref, "has_unit_type", f"UnitType:{clean_id(unit['unit_type'])}")
        add_triple(triples, unit_ref, "uses_platform", platform_ref)
        add_triple(triples, unit_ref, "has_quantity", unit["quantity_text"])
        for weapon in unit["weapons"]:
            add_triple(triples, unit_ref, "equipped_with", f"Weapon:{clean_id(weapon)}")
        for capability in unit["capabilities"]:
            add_triple(triples, unit_ref, "has_capability", f"Capability:{clean_id(capability)}")
    return triples


def side_units(document: dict[str, Any], side: str) -> list[dict[str, Any]]:
    return [unit for unit in document["units"] if unit["side"] == side]


def build_side_document(document: dict[str, Any], side: str) -> dict[str, Any]:
    units = side_units(document, side)
    side_info = document["sides"][side]
    payload = {
        "metadata": {
            "schema_version": "doc_force_units_v1",
            "source_docx": document["metadata"]["source_docx"],
            "source_sha256": document["metadata"]["source_sha256"],
            "scenario_id": document["metadata"]["scenario_id"],
            "side": side,
            "side_name": side_info["name"],
            "unit_count": len(units),
        },
        "scenario": document["scenario"],
        "side": side_info,
        "units": units,
    }
    payload["metadata"]["artifact_fingerprint"] = canonical_sha256(payload)
    return payload


def build_network_ontology() -> dict[str, Any]:
    return {
        "construction_method": {
            "name": "top_down_ontology_first",
            "steps": [
                "确定场景边界：项目背景文档中的边境无人作战红蓝双方兵力编成",
                "抽象核心类：场景、方别、作战单元、平台、单位类型、武器、能力、位置",
                "定义对象关系：场景包含方别，方别包含作战单元，作战单元使用平台并装备武器/能力",
                "定义数据属性：名称、数量、意图、文档时间、来源文档",
                "将文档表格实例化为红方/蓝方静态网络场景知识图谱",
            ],
        },
        "classes": [
            {"id": "Scenario", "label": "作战场景", "description": "文档描述的边境无人作战场景"},
            {"id": "Side", "label": "作战方", "description": "红方或蓝方"},
            {"id": "NetworkScenarioKG", "label": "网络场景知识图谱", "description": "某一作战方静态兵力网络图谱"},
            {"id": "ForceUnit", "label": "作战单元", "description": "兵力总编成表中的作战单元"},
            {"id": "UnitType", "label": "作战单元类型", "description": "地面兵力、雷达、飞机、航天资源等分类"},
            {"id": "Platform", "label": "平台", "description": "作战单元的平台型号或载体"},
            {"id": "Weapon", "label": "武器/载荷", "description": "表格给出的主要武器或载荷"},
            {"id": "Capability", "label": "能力", "description": "由平台、武器、载荷和名称归纳出的作战能力"},
            {"id": "Location", "label": "位置", "description": "文档给出的场景位置"},
            {"id": "Deployment", "label": "部署位置", "description": "文档给出的一线、二线、前沿阵地和后方地域"},
            {"id": "Environment", "label": "战场环境", "description": "高原、山地、道路和气候等环境要素"},
            {"id": "Constraint", "label": "作战约束", "description": "由战情段落抽取的机动、通信、补给和低空航路约束"},
        ],
        "object_properties": [
            {"id": "has_side", "domain": "Scenario", "range": "Side", "label": "包含作战方"},
            {"id": "has_static_network_scenario_kg", "domain": "Scenario", "range": "NetworkScenarioKG", "label": "具有静态网络场景图谱"},
            {"id": "describes_side", "domain": "NetworkScenarioKG", "range": "Side", "label": "描述作战方"},
            {"id": "has_unit", "domain": "Side", "range": "ForceUnit", "label": "编有作战单元"},
            {"id": "has_unit_type", "domain": "ForceUnit", "range": "UnitType", "label": "属于单元类型"},
            {"id": "uses_platform", "domain": "ForceUnit", "range": "Platform", "label": "使用平台"},
            {"id": "equipped_with", "domain": "ForceUnit", "range": "Weapon", "label": "装备武器/载荷"},
            {"id": "has_capability", "domain": "ForceUnit", "range": "Capability", "label": "具备能力"},
            {"id": "deployed_at", "domain": "Scenario", "range": "Location", "label": "部署于"},
            {"id": "has_deployment", "domain": "Side", "range": "Deployment", "label": "具有部署地域"},
            {"id": "has_environment", "domain": "Scenario", "range": "Environment", "label": "具有战场环境"},
            {"id": "has_constraint", "domain": "Environment", "range": "Constraint", "label": "包含作战约束"},
            {"id": "affects_capability", "domain": "Constraint", "range": "Capability", "label": "影响能力"},
        ],
        "data_properties": [
            {"id": "has_name", "domain": "Scenario|Side|ForceUnit", "range": "string", "label": "名称"},
            {"id": "has_quantity", "domain": "ForceUnit", "range": "string", "label": "数量"},
            {"id": "has_intent", "domain": "Side", "range": "string", "label": "作战企图/任务"},
            {"id": "has_force_summary", "domain": "Side", "range": "string", "label": "兵力摘要"},
            {"id": "has_document_time", "domain": "Scenario", "range": "string", "label": "文档时间"},
            {"id": "has_distance", "domain": "Deployment", "range": "string", "label": "部署距离/位置描述"},
            {"id": "has_effect", "domain": "Constraint", "range": "string", "label": "约束影响"},
        ],
    }


def build_side_triples(document: dict[str, Any], side: str) -> list[tuple[str, str, str]]:
    side_document = {
        **document,
        "sides": {side: document["sides"][side]},
        "units": side_units(document, side),
    }
    triples = build_triples(side_document)
    scenario_ref = f"Scenario:{document['scenario']['scenario_id']}"
    side_ref = f"Side:{side}"
    add_triple(triples, scenario_ref, "has_static_network_scenario_kg", f"NetworkScenarioKG:{side}")
    add_triple(triples, f"NetworkScenarioKG:{side}", "describes_side", side_ref)
    return triples


def entity_type(entity: str) -> str:
    return entity.split(":", 1)[0] if ":" in entity else "Literal"


def entity_label(entity: str) -> str:
    return entity.split(":", 1)[-1]


def is_entity_ref(value: str) -> bool:
    return ":" in value and entity_type(value) in {
        "Scenario", "Side", "ForceUnit", "Platform", "Weapon", "Capability", "Location", "UnitType",
        "NetworkScenarioKG", "Deployment", "Environment", "Constraint",
    }


def build_json_graph(document: dict[str, Any], triples: list[tuple[str, str, str]]) -> dict[str, Any]:
    entities = sorted({item for subject, _, obj in triples for item in (subject, obj) if is_entity_ref(item)})
    unit_by_ref = {f"ForceUnit:{unit['unit_id']}": unit for unit in document["units"]}
    labels_by_ref = {
        f"Scenario:{document['scenario']['scenario_id']}": "红蓝双方无人作战场景",
        "Side:red": "红方",
        "Side:blue": "蓝方",
        "NetworkScenarioKG:red": "红方网络场景知识图谱",
        "NetworkScenarioKG:blue": "蓝方网络场景知识图谱",
    }
    labels_by_ref.update({
        f"Deployment:{deployment['deployment_id']}": deployment["label"]
        for deployment in document.get("deployments", [])
    })
    labels_by_ref.update({
        f"Environment:{clean_id(constraint['environment'])}": constraint["environment"]
        for constraint in document.get("environment_constraints", [])
    })
    labels_by_ref.update({
        f"Constraint:{constraint['constraint_id']}": constraint["label"]
        for constraint in document.get("environment_constraints", [])
    })
    return {
        "metadata": {
            "schema_version": SCHEMA_VERSION,
            "scenario_id": document["metadata"]["scenario_id"],
            "triple_count": len(triples),
            "entity_count": len(entities),
            "relation_types": sorted({predicate for _, predicate, _ in triples}),
            "red_unit_count": sum(1 for unit in document["units"] if unit["side"] == "red"),
            "blue_unit_count": sum(1 for unit in document["units"] if unit["side"] == "blue"),
            "deployment_count": len(document.get("deployments", [])),
            "environment_constraint_count": len(document.get("environment_constraints", [])),
            "source_docx": document["metadata"]["source_docx"],
            "source_sha256": document["metadata"]["source_sha256"],
        },
        "scenario": document["scenario"],
        "sides": document["sides"],
        "units": document["units"],
        "battle_context": document.get("battle_context", []),
        "environment_constraints": document.get("environment_constraints", []),
        "deployments": document.get("deployments", []),
        "nodes": [
            {
                "id": entity,
                "type": entity_type(entity),
                "label": labels_by_ref.get(entity, unit_by_ref.get(entity, {}).get("unit_name", entity_label(entity))),
                "side": unit_by_ref.get(entity, {}).get("side"),
            }
            for entity in entities
        ],
        "links": [
            {"source": subject, "predicate": predicate, "relation": predicate, "target": obj}
            for subject, predicate, obj in triples
            if is_entity_ref(subject) and is_entity_ref(obj)
        ],
    }


def build_side_json_graph(document: dict[str, Any], side: str, triples: list[tuple[str, str, str]]) -> dict[str, Any]:
    graph = build_json_graph({**document, "units": side_units(document, side)}, triples)
    graph["metadata"]["schema_version"] = SIDE_SCHEMA_VERSION
    graph["metadata"]["side"] = side
    graph["metadata"]["side_name"] = document["sides"][side]["name"]
    graph["metadata"]["unit_count"] = len(side_units(document, side))
    graph["sides"] = {side: document["sides"][side]}
    graph["units"] = side_units(document, side)
    graph["table"] = {
        "title": f"{document['sides'][side]['name']}兵力总编成",
        "columns": [
            {"key": "unit_name", "label": "作战单元名称"},
            {"key": "unit_type", "label": "作战单元类型"},
            {"key": "platform", "label": "平台型号"},
            {"key": "quantity_text", "label": "数量"},
            {"key": "weapons", "label": "主要武器/载荷"},
            {"key": "capabilities", "label": "能力"},
        ],
        "rows": [
            {
                **unit,
                "weapons_text": "、".join(unit.get("weapons", [])),
                "capabilities_text": "、".join(unit.get("capabilities", [])),
            }
            for unit in side_units(document, side)
        ],
    }
    graph["ontology"] = build_network_ontology()
    graph["source_tables"] = {
        "red": "表3红方兵力总编成",
        "blue": "表1蓝方兵力总编成",
    }[side]
    graph["metadata"]["artifact_fingerprint"] = canonical_sha256(graph)
    return graph


def write_tsv(triples: list[tuple[str, str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write("subject\tpredicate\tobject\n")
        for subject, predicate, obj in triples:
            handle.write(f"{subject}\t{predicate}\t{obj}\n")


def write_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def iri(namespace: str, value: str) -> str:
    return f"<urn:gentkg:{namespace}:{quote(value, safe='')}>" 


def write_ontology(triples: list[tuple[str, str, str]], path: Path) -> None:
    entities = sorted({item for subject, _, obj in triples for item in (subject, obj) if is_entity_ref(item)})
    classes = sorted({entity_type(entity) for entity in entities})
    predicates = sorted({predicate for _, predicate, _ in triples})
    literal_predicates = {"has_name", "has_quantity", "has_intent", "has_document_time", "has_force_summary", "has_distance", "has_effect"}
    lines = [
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "",
        "<urn:gentkg:ontology:doc-unmanned-network> a owl:Ontology ;",
        '  rdfs:label "项目背景文档驱动无人作战网络场景知识图谱"@zh .',
        "",
    ]
    lines.extend(f"{iri('class', item)} a owl:Class ." for item in classes)
    lines.append("")
    for predicate in predicates:
        property_type = "owl:DatatypeProperty" if predicate in literal_predicates else "owl:ObjectProperty"
        lines.append(f"{iri('relation', predicate)} a {property_type} .")
    lines.append("")
    for entity in entities:
        lines.append(f"{iri('entity', entity)} a {iri('class', entity_type(entity))} .")
    lines.append("")
    for subject, predicate, obj in triples:
        if predicate in literal_predicates:
            lines.append(f"{iri('entity', subject)} {iri('relation', predicate)} {json.dumps(obj, ensure_ascii=False)} .")
        elif is_entity_ref(obj):
            lines.append(f"{iri('entity', subject)} {iri('relation', predicate)} {iri('entity', obj)} .")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_doc_scenario_kg(
    docx_path: Path = DEFAULT_DOCX_PATH,
    edges_path: Path = UNMANNED_KG_EDGES_PATH,
    graph_path: Path = UNMANNED_KG_JSON_PATH,
    ontology_path: Path = UNMANNED_KG_ONTOLOGY_PATH,
) -> dict[str, Any]:
    document = load_document_scenario(docx_path)
    triples = build_triples(document)
    graph = build_json_graph(document, triples)
    write_tsv(triples, edges_path)
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    graph_path.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    write_ontology(triples, ontology_path)
    side_results = {}
    for side, side_graph_path in (
        ("red", RED_NETWORK_KG_JSON_PATH),
        ("blue", BLUE_NETWORK_KG_JSON_PATH),
    ):
        side_triples = build_side_triples(document, side)
        side_graph = build_side_json_graph(document, side, side_triples)
        write_json(side_graph, side_graph_path)
        side_results[side] = {
            "triples": side_triples,
            "graph": side_graph,
            "graph_path": side_graph_path,
        }
    return {"document": document, "triples": triples, "graph": graph, "sides": side_results}


def main() -> None:
    parser = argparse.ArgumentParser(description="从项目背景文档构建红蓝无人作战网络场景知识图谱")
    parser.add_argument("--docx", type=Path, default=DEFAULT_DOCX_PATH, help="项目背景 docx 文档路径")
    parser.add_argument("--edges", type=Path, default=UNMANNED_KG_EDGES_PATH)
    parser.add_argument("--graph", type=Path, default=UNMANNED_KG_JSON_PATH)
    parser.add_argument("--ontology", type=Path, default=UNMANNED_KG_ONTOLOGY_PATH)
    args = parser.parse_args()

    result = build_doc_scenario_kg(args.docx, args.edges, args.graph, args.ontology)
    print(json.dumps({
        "graph": str(args.graph),
        "edges": str(args.edges),
        "ontology": str(args.ontology),
        "red_network_kg": str(RED_NETWORK_KG_JSON_PATH),
        "blue_network_kg": str(BLUE_NETWORK_KG_JSON_PATH),
        "red_unit_count": result["graph"]["metadata"]["red_unit_count"],
        "blue_unit_count": result["graph"]["metadata"]["blue_unit_count"],
        "triple_count": result["graph"]["metadata"]["triple_count"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
