#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GENERATED_DIR = PROJECT_ROOT / "artifacts" / "generated"
DEFAULT_SCENARIO_EDGES = GENERATED_DIR / "network_scenario" / "unmanned_kg_edges.tsv"
DEFAULT_TEMPORAL_QUADS = GENERATED_DIR / "temporal_task_kg" / "temporal_quads.tsv"
DEFAULT_OUTPUT = GENERATED_DIR / "neo4j" / "project_background_import.cypher"

LITERAL_RELATIONS = {
    "has_name",
    "has_quantity",
    "has_intent",
    "has_document_time",
    "has_force_summary",
    "has_distance",
    "has_effect",
    "at_time_marker",
    "has_description",
}


def load_tsv(path: Path) -> list[list[str]]:
    with path.open("r", encoding="utf-8") as handle:
        return [line.rstrip("\n").split("\t") for line in handle if line.strip()]


def is_entity(value: str) -> bool:
    return ":" in value and not value.startswith("http")


def entity_type(value: str) -> str:
    return value.split(":", 1)[0] if ":" in value else "Literal"


def cypher_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def relation_type(value: str) -> str:
    text = re.sub(r"[^0-9A-Za-z_]", "_", value).upper()
    text = re.sub(r"_+", "_", text).strip("_")
    return text or "RELATED_TO"


def prop_name(value: str) -> str:
    text = re.sub(r"[^0-9A-Za-z_]", "_", value)
    text = re.sub(r"_+", "_", text).strip("_")
    if not text or text[0].isdigit():
        text = f"p_{text}"
    return text


def node_merge(entity: str, labels_by_id: dict[str, set[str]]) -> str:
    label = entity_type(entity)
    labels_by_id.setdefault(entity, set()).add(label)
    return f"MERGE (n:KGEntity:{label} {{id: {cypher_string(entity)}}}) SET n.type = {cypher_string(label)};"


def render_rows(rows: Iterable[tuple[str, str, str, str | None]], labels_by_id: dict[str, set[str]]) -> list[str]:
    lines: list[str] = []
    for head, relation, tail, timestamp in rows:
        if not is_entity(head):
            continue
        lines.append(node_merge(head, labels_by_id))
        if relation in LITERAL_RELATIONS or not is_entity(tail):
            property_name = prop_name(relation)
            if timestamp is None:
                lines.append(
                    f"MATCH (n:KGEntity {{id: {cypher_string(head)}}}) "
                    f"SET n.{property_name} = {cypher_string(tail)};"
                )
            else:
                lines.append(
                    f"MATCH (n:KGEntity {{id: {cypher_string(head)}}}) "
                    f"SET n.{property_name} = {cypher_string(tail)}, n.last_timestamp = {cypher_string(timestamp)};"
                )
            continue
        lines.append(node_merge(tail, labels_by_id))
        rel = relation_type(relation)
        if timestamp is None:
            lines.append(
                f"MATCH (a:KGEntity {{id: {cypher_string(head)}}}), (b:KGEntity {{id: {cypher_string(tail)}}}) "
                f"MERGE (a)-[:{rel} {{relation: {cypher_string(relation)}}}]->(b);"
            )
        else:
            lines.append(
                f"MATCH (a:KGEntity {{id: {cypher_string(head)}}}), (b:KGEntity {{id: {cypher_string(tail)}}}) "
                f"MERGE (a)-[:{rel} {{relation: {cypher_string(relation)}, timestamp: {cypher_string(timestamp)}}}]->(b);"
            )
    return lines


def scenario_rows(path: Path) -> list[tuple[str, str, str, None]]:
    rows = load_tsv(path)
    if not rows or rows[0] != ["subject", "predicate", "object"]:
        raise ValueError(f"静态图谱 TSV 表头不正确: {path}")
    return [(subject, predicate, obj, None) for subject, predicate, obj in rows[1:]]


def temporal_rows(path: Path) -> list[tuple[str, str, str, str]]:
    rows = load_tsv(path)
    if not rows or rows[0] != ["head", "relation", "tail", "timestamp"]:
        raise ValueError(f"时序四元组 TSV 表头不正确: {path}")
    return [(head, relation, tail, timestamp) for head, relation, tail, timestamp in rows[1:]]


def build_cypher(scenario_edges: Path, temporal_quads: Path) -> str:
    labels_by_id: dict[str, set[str]] = {}
    rows = scenario_rows(scenario_edges) + temporal_rows(temporal_quads)
    lines = [
        "// Project background red-blue unmanned operation knowledge graph import.",
        "CREATE CONSTRAINT kgentity_id IF NOT EXISTS FOR (n:KGEntity) REQUIRE n.id IS UNIQUE;",
        "",
    ]
    lines.extend(render_rows(rows, labels_by_id))
    lines.append("")
    lines.append(f"// Entity count: {len(labels_by_id)}")
    lines.append(f"// Fact rows: {len(rows)}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="导出项目背景知识图谱 Neo4j Cypher 导入脚本")
    parser.add_argument("--scenario-edges", type=Path, default=DEFAULT_SCENARIO_EDGES)
    parser.add_argument("--temporal-quads", type=Path, default=DEFAULT_TEMPORAL_QUADS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    cypher = build_cypher(args.scenario_edges, args.temporal_quads)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(cypher, encoding="utf-8")
    print(json.dumps({
        "cypher": str(args.output),
        "line_count": len(cypher.splitlines()),
        "size_bytes": args.output.stat().st_size,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
