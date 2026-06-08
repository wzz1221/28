import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import UNMANNED_KG_EDGES_PATH, UNMANNED_KG_JSON_PATH, UNMANNED_KG_ONTOLOGY_PATH
from perception.scenario.scenario_loader import load_base_config, load_nodes

OUTPUT_PATH = UNMANNED_KG_EDGES_PATH
JSON_OUTPUT_PATH = UNMANNED_KG_JSON_PATH
ONTOLOGY_OUTPUT_PATH = UNMANNED_KG_ONTOLOGY_PATH


def add_triple(triples: list[tuple[str, str, str]], subject: str, predicate: str, obj: str):
    triples.append((subject, predicate, obj))


def build_triples(config: dict[str, Any], nodes: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    triples: list[tuple[str, str, str]] = []

    for task_id, task in config.get("tasks", {}).items():
        task_node = f"Task:{task_id}"
        add_triple(triples, task_node, "has_name", task.get("name_zh", task_id))
        for message_id in task.get("required_messages", []):
            add_triple(triples, task_node, "requires_message", f"Message:{message_id}")

    for platform_type_id, platform_type in config.get("platform_types", {}).items():
        platform_node = f"PlatformType:{platform_type_id}"
        add_triple(triples, platform_node, "has_platform_class", f"Class:{platform_type['platform_class']}")
        add_triple(triples, platform_node, "operates_in_domain", f"Domain:{platform_type['domain']}")
        add_triple(triples, platform_node, "has_role", f"Role:{platform_type['role']}")
        for task_id in platform_type.get("supported_tasks", []):
            add_triple(triples, platform_node, "supports_task", f"Task:{task_id}")
        for sensor_id in platform_type.get("sensors", []):
            add_triple(triples, platform_node, "equipped_with_sensor", f"Sensor:{sensor_id}")
        for link_id in platform_type.get("links", []):
            add_triple(triples, platform_node, "supports_link", f"Link:{link_id}")
        capabilities = platform_type.get("message_capabilities", {})
        for message_id in capabilities.get("can_tx_messages", []):
            add_triple(triples, platform_node, "can_transmit_message", f"Message:{message_id}")
        for message_id in capabilities.get("can_rx_messages", []):
            add_triple(triples, platform_node, "can_receive_message", f"Message:{message_id}")
        for message_id in capabilities.get("can_relay_messages", []):
            add_triple(triples, platform_node, "can_relay_message", f"Message:{message_id}")

    for node in nodes:
        node_ref = f"Node:{node['node_id']}"
        add_triple(triples, node_ref, "instance_of", f"PlatformType:{node['platform_type_id']}")
        add_triple(triples, node_ref, "has_platform_class", f"Class:{node['platform_class']}")
        add_triple(triples, node_ref, "operates_in_domain", f"Domain:{node['domain']}")
        add_triple(triples, node_ref, "has_role", f"Role:{node['role']}")
        add_triple(triples, node_ref, "located_in_region", f"Region:{node['region']}")
        add_triple(triples, node_ref, "has_status", f"Status:{node['status']}")
        if node.get("original_id") is not None:
            add_triple(triples, node_ref, "has_original_id", f"OriginalID:{node['original_id']}")
        for sensor in node.get("sensors", []):
            add_triple(triples, node_ref, "has_sensor", f"Sensor:{sensor['id']}")
        for link in node.get("links", []):
            add_triple(triples, node_ref, "has_link", f"Link:{link['id']}")
        for message_id in node.get("can_tx_messages", []):
            add_triple(triples, node_ref, "can_transmit", f"Message:{message_id}")
        for message_id in node.get("can_rx_messages", []):
            add_triple(triples, node_ref, "can_receive", f"Message:{message_id}")
        for message_id in node.get("can_relay_messages", []):
            add_triple(triples, node_ref, "can_relay", f"Message:{message_id}")

    return triples


def write_tsv(triples: list[tuple[str, str, str]], path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        file.write("subject\tpredicate\tobject\n")
        for subject, predicate, obj in triples:
            file.write(f"{subject}\t{predicate}\t{obj}\n")


def entity_type(entity: str) -> str:
    return entity.split(":", 1)[0] if ":" in entity else "Literal"


def entity_label(entity: str) -> str:
    return entity.split(":", 1)[-1]


def write_json_graph(triples: list[tuple[str, str, str]], path: Path):
    entities = sorted({item for subject, _, obj in triples for item in (subject, obj) if ":" in item})
    payload = {
        "metadata": {
            "schema_version": "point1_unmanned_kg_v1",
            "triple_count": len(triples),
            "entity_count": len(entities),
            "relation_types": sorted({predicate for _, predicate, _ in triples}),
        },
        "nodes": [{"id": entity, "type": entity_type(entity), "label": entity_label(entity)} for entity in entities],
        "links": [
            {"source": subject, "predicate": predicate, "target": obj}
            for subject, predicate, obj in triples
            if ":" in subject and ":" in obj
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def iri(namespace: str, value: str) -> str:
    return f"<urn:gentkg:{namespace}:{quote(value, safe='')}>"


def write_ontology(triples: list[tuple[str, str, str]], path: Path):
    """Write a Protégé-compatible OWL ontology in Turtle syntax."""
    entity_types = sorted({entity_type(item) for subject, _, obj in triples for item in (subject, obj) if ":" in item})
    predicates = sorted({predicate for _, predicate, _ in triples})
    entities = sorted({item for subject, _, obj in triples for item in (subject, obj) if ":" in item})
    lines = [
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "",
        "<urn:gentkg:ontology:unmanned-network> a owl:Ontology ;",
        '  rdfs:label "无人协同任务网络知识图谱"@zh .',
        "",
    ]
    lines.extend(f"{iri('class', item)} a owl:Class ." for item in entity_types)
    lines.append("")
    for predicate in predicates:
        property_type = "owl:DatatypeProperty" if predicate == "has_name" else "owl:ObjectProperty"
        lines.append(f"{iri('relation', predicate)} a {property_type} .")
    lines.append("")
    for entity in entities:
        lines.append(f"{iri('entity', entity)} a {iri('class', entity_type(entity))} .")
    lines.append("")
    for subject, predicate, obj in triples:
        if predicate == "has_name":
            lines.append(f"{iri('entity', subject)} {iri('relation', predicate)} {json.dumps(obj, ensure_ascii=False)} .")
        elif ":" in obj:
            lines.append(f"{iri('entity', subject)} {iri('relation', predicate)} {iri('entity', obj)} .")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    config = load_base_config()
    nodes = list(load_nodes().values())
    triples = build_triples(config, nodes)
    write_tsv(triples, OUTPUT_PATH)
    write_json_graph(triples, JSON_OUTPUT_PATH)
    write_ontology(triples, ONTOLOGY_OUTPUT_PATH)
    print(f"生成知识图谱三元组: {len(triples)} 条")
    print(f"保存至: {OUTPUT_PATH}")
    print(f"结构化图谱: {JSON_OUTPUT_PATH}")
    print(f"Protégé 本体: {ONTOLOGY_OUTPUT_PATH}")

    predicates = sorted({predicate for _, predicate, _ in triples})
    print(f"\n关系类型数量: {len(predicates)}")
    print("关系类型列表:")
    for predicate in predicates:
        count = sum(1 for _, item_predicate, _ in triples if item_predicate == predicate)
        print(f"  {predicate}: {count}")


if __name__ == "__main__":
    main()
