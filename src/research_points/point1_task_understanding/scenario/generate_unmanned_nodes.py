import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import POINT1_BASE_CONFIG_PATH, POINT1_SCENARIO_NODES_PATH

BASE_CONFIG_PATH = POINT1_BASE_CONFIG_PATH
OUTPUT_PATH = POINT1_SCENARIO_NODES_PATH

REGIONS = {
    "A": {
        "name_zh": "A区",
        "bounds": {"x": [0, 50], "y": [0, 50], "z": [0, 100]},
        "description_zh": "西南区域",
    },
    "B": {
        "name_zh": "B区",
        "bounds": {"x": [50, 100], "y": [0, 50], "z": [0, 100]},
        "description_zh": "东南区域",
    },
    "C": {
        "name_zh": "C区",
        "bounds": {"x": [0, 50], "y": [50, 100], "z": [0, 100]},
        "description_zh": "西北区域",
    },
    "D": {
        "name_zh": "D区",
        "bounds": {"x": [50, 100], "y": [50, 100], "z": [0, 100]},
        "description_zh": "东北区域",
    },
}

DISTRIBUTION = [
    ("uav_isr", 50),
    ("uav_strike", 40),
    ("uav_ew", 20),
    ("uav_relay", 15),
    ("uav_command", 10),
    ("ugv_isr", 35),
    ("ugv_strike", 25),
    ("ugv_command", 5),
]


def load_base_config():
    with BASE_CONFIG_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def region_for_position(x: float, y: float) -> str:
    if x < 50 and y < 50:
        return "A"
    if x >= 50 and y < 50:
        return "B"
    if x < 50 and y >= 50:
        return "C"
    return "D"


def build_position(platform_class: str, rng: random.Random) -> dict[str, float]:
    z = rng.uniform(10, 30) if platform_class == "UAV" else 0.0
    return {
        "x": round(rng.uniform(0, 100), 2),
        "y": round(rng.uniform(0, 100), 2),
        "z": round(z, 2),
    }


def generate_nodes(config: dict, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    nodes: list[dict] = []
    next_original_id = 0
    for platform_type_id, count in DISTRIBUTION:
        platform_type = config["platform_types"][platform_type_id]
        for _ in range(count):
            position = build_position(platform_type["platform_class"], rng)
            nodes.append({
                "node_id": f"N{next_original_id:03d}",
                "original_id": next_original_id,
                "platform_type_id": platform_type_id,
                "role": platform_type["role"],
                "platform_class": platform_type["platform_class"],
                "domain": platform_type["domain"],
                "position": position,
                "region": region_for_position(position["x"], position["y"]),
                "status": "active",
            })
            next_original_id += 1
    return nodes


def build_scenario_document(config: dict, nodes: list[dict], seed: int) -> dict:
    return {
        "metadata": {
            "scenario_name": "cross_domain_unmanned_network_200_nodes",
            "snapshot_type": "generated_snapshot",
            "snapshot_version": "v1",
            "seed": seed,
            "description_zh": "200个无人节点实例配置。节点实例只保留类型引用、位置、区域和状态；传感器、链路和消息能力不在节点中重复展开",
            "coordinate_system": "local_3d_meter_grid",
            "node_count": len(nodes),
        },
        "regions": REGIONS,
        "nodes": nodes,
    }


def main():
    parser = argparse.ArgumentParser(description="生成可复现的200节点合成场景")
    parser.add_argument("--seed", type=int, default=42, help="随机种子，默认 42")
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH, help="输出 JSON 文件路径")
    args = parser.parse_args()

    config = load_base_config()
    nodes = generate_nodes(config, args.seed)
    document = build_scenario_document(config, nodes, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Generated {len(nodes)} nodes with seed={args.seed} -> {args.output}")
    print("\n节点分布统计：")
    type_count = Counter(node["platform_type_id"] for node in nodes)
    for platform_type_id, count in sorted(type_count.items()):
        print(f"  {platform_type_id}: {count}")

    print("\n区域分布统计：")
    region_count = Counter(node["region"] for node in nodes)
    for region, count in sorted(region_count.items()):
        print(f"  {region}: {count}")


if __name__ == "__main__":
    main()
