import sys
from collections import Counter
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import UNMANNED_KG_EDGES_PATH
from perception.scenario.scenario_loader import load_nodes

KG_PATH = UNMANNED_KG_EDGES_PATH


def load_kg():
    triples = []
    with KG_PATH.open("r", encoding="utf-8") as file:
        next(file)
        for line in file:
            parts = line.strip().split("\t")
            if len(parts) == 3:
                triples.append(tuple(parts))
    return triples


def analyze_kg(triples):
    print("=" * 80)
    print("知识图谱统计分析")
    print("=" * 80)

    print(f"\n总三元组数: {len(triples)}")

    predicates = Counter(predicate for _, predicate, _ in triples)
    print(f"\n关系类型数: {len(predicates)}")
    print("\n关系类型分布:")
    for predicate, count in predicates.most_common():
        print(f"  {predicate:<35} {count:>5}")

    entities = set()
    entity_types = Counter()
    for subject, _, obj in triples:
        entities.add(subject)
        entities.add(obj)
        entity_types[subject.split(":")[0]] += 1
        entity_types[obj.split(":")[0]] += 1

    print(f"\n实体总数: {len(entities)}")
    print("\n实体类型分布:")
    for entity_type, count in entity_types.most_common():
        print(f"  {entity_type:<20} {count:>5}")

    out_degree = Counter(subject for subject, _, _ in triples)
    in_degree = Counter(obj for _, _, obj in triples)

    print("\n出度最高的实体 (Top 10):")
    for entity, degree in out_degree.most_common(10):
        print(f"  {entity:<40} {degree:>3}")

    print("\n入度最高的实体 (Top 10):")
    for entity, degree in in_degree.most_common(10):
        print(f"  {entity:<40} {degree:>3}")


def analyze_nodes(nodes):
    print("\n" + "=" * 80)
    print("节点分布统计")
    print("=" * 80)

    platform_types = Counter(node["platform_type_id"] for node in nodes)
    print("\n平台类型分布:")
    for platform_type, count in sorted(platform_types.items()):
        print(f"  {platform_type:<20} {count:>3}")

    domains = Counter(node["domain"] for node in nodes)
    print("\n域分布:")
    for domain, count in domains.items():
        domain_name = "空域" if domain == "air" else "地面"
        print(f"  {domain_name} ({domain}): {count}")

    roles = Counter(node["role"] for node in nodes)
    print("\n角色分布:")
    role_map = {
        "isr": "侦察",
        "strike": "打击",
        "ew": "电子战",
        "relay": "中继",
        "command": "指控",
    }
    for role, count in roles.items():
        print(f"  {role_map.get(role, role)} ({role}): {count}")

    regions = Counter(node["region"] for node in nodes)
    print("\n区域分布:")
    for region, count in sorted(regions.items()):
        print(f"  {region}: {count}")

    link_counts = Counter()
    for node in nodes:
        for link in node.get("links", []):
            link_counts[link["id"]] += 1

    print("\n链路配备统计:")
    for link, count in sorted(link_counts.items()):
        print(f"  {link:<20} {count:>3} 个节点")

    tx_message_counts = Counter()
    for node in nodes:
        for message_id in node.get("can_tx_messages", []):
            tx_message_counts[message_id] += 1

    print("\n发送消息能力统计 (Top 10):")
    for message_id, count in tx_message_counts.most_common(10):
        print(f"  {message_id:<30} {count:>3} 个节点")


def query_examples(triples):
    print("\n" + "=" * 80)
    print("知识图谱查询示例")
    print("=" * 80)

    print("\n查询1: 所有侦察角色的节点")
    isr_nodes = [subject for subject, predicate, obj in triples if predicate == "has_role" and obj == "Role:isr" and subject.startswith("Node:")]
    print(f"  找到 {len(isr_nodes)} 个侦察节点")
    print(f"  示例: {isr_nodes[:5]}")

    print("\n查询2: 支持情报链的节点")
    intel_nodes = [subject for subject, predicate, obj in triples if predicate == "has_link" and obj == "Link:intel_link"]
    print(f"  找到 {len(intel_nodes)} 个节点")

    print("\n查询3: 可以发送打击情报的节点")
    intel_tx_nodes = [subject for subject, predicate, obj in triples if predicate == "can_transmit" and obj == "Message:msg_T_strike_intel"]
    print(f"  找到 {len(intel_tx_nodes)} 个节点")

    print("\n查询4: UAV类型的节点")
    uav_nodes = [subject for subject, predicate, obj in triples if predicate == "has_platform_class" and obj == "Class:UAV" and subject.startswith("Node:")]
    print(f"  找到 {len(uav_nodes)} 个UAV节点")


def main():
    triples = load_kg()
    nodes = list(load_nodes().values())
    analyze_kg(triples)
    analyze_nodes(nodes)
    query_examples(triples)

    print("\n" + "=" * 80)
    print("分析完成")
    print("=" * 80)


if __name__ == "__main__":
    main()
