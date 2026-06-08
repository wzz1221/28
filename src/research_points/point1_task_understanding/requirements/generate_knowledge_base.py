import json
import sys
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import (
    AIR_SCENARIO_KB_PATH,
    LAND_SCENARIO_KB_PATH,
    MESSAGE_KNOWLEDGE_BASE_PATH,
    TASK_LEVEL_REQUIREMENTS_PATH,
)
from perception.requirements.requirements_calculator import NetworkRequirementsCalculator


def generate_knowledge_base():
    calculator = NetworkRequirementsCalculator(str(MESSAGE_KNOWLEDGE_BASE_PATH))

    with open(MESSAGE_KNOWLEDGE_BASE_PATH, "r", encoding="utf-8") as f:
        original_kb = json.load(f)

    air_kb = {
        "scenario": "air",
        "scenario_name_zh": "空中场景",
        "scenario_description": "无人机作战场景，链路条件好、机动快，周期较短",
        "messages": {},
    }

    land_kb = {
        "scenario": "land",
        "scenario_name_zh": "地面场景",
        "scenario_description": "无人车作战场景，受地形遮蔽与中继跃点影响，周期较长",
        "messages": {},
    }

    for msg_id in original_kb["message_types"].keys():
        air_kb["messages"][msg_id] = calculator.calculate_all_requirements(msg_id, "air_scenario")
        land_kb["messages"][msg_id] = calculator.calculate_all_requirements(msg_id, "land_scenario")

    with open(AIR_SCENARIO_KB_PATH, "w", encoding="utf-8") as f:
        json.dump(air_kb, f, ensure_ascii=False, indent=2)

    with open(LAND_SCENARIO_KB_PATH, "w", encoding="utf-8") as f:
        json.dump(land_kb, f, ensure_ascii=False, indent=2)

    print(f"✓ 生成空中场景知识库: {AIR_SCENARIO_KB_PATH}")
    print(f"  包含 {len(air_kb['messages'])} 种消息类型")
    print(f"\n✓ 生成地面场景知识库: {LAND_SCENARIO_KB_PATH}")
    print(f"  包含 {len(land_kb['messages'])} 种消息类型")

    return air_kb, land_kb


def print_summary_table(air_kb, land_kb):
    print("\n" + "=" * 100)
    print("网络需求汇总表")
    print("=" * 100)

    tasks = {}
    for msg_id, msg_data in air_kb["messages"].items():
        task = msg_data["task"]
        tasks.setdefault(task, []).append(msg_id)

    for task, msg_ids in sorted(tasks.items()):
        print(f"\n任务: {task}")
        print("-" * 100)
        print(f"{'消息':<25} {'场景':<8} {'带宽(bps)':<12} {'时延(ms)':<12} {'可靠性(%)':<12}")
        print("-" * 100)

        for msg_id in msg_ids:
            air_msg = air_kb["messages"][msg_id]
            land_msg = land_kb["messages"][msg_id]
            msg_name = air_msg["msg_name"][:20]

            air_req = air_msg["network_requirements"]
            print(
                f"{msg_name:<25} {'空中':<8} {air_req['bandwidth_bps']:<12.2f} "
                f"{air_req['latency_ms']:<12.2f} {air_req['reliability'] * 100:<12.4f}"
            )

            land_req = land_msg["network_requirements"]
            print(
                f"{'':<25} {'地面':<8} {land_req['bandwidth_bps']:<12.2f} "
                f"{land_req['latency_ms']:<12.2f} {land_req['reliability'] * 100:<12.4f}"
            )
            print()


def generate_task_level_requirements():
    calculator = NetworkRequirementsCalculator(str(MESSAGE_KNOWLEDGE_BASE_PATH))

    with open(MESSAGE_KNOWLEDGE_BASE_PATH, "r", encoding="utf-8") as f:
        original_kb = json.load(f)

    task_requirements = {
        "coop_recon": {"air": [], "land": []},
        "coop_strike": {"air": [], "land": []},
        "coop_positioning": {"air": [], "land": []},
    }

    for msg_id, msg_data in original_kb["message_types"].items():
        task = msg_data["task"]
        task_requirements[task]["air"].append(calculator.calculate_all_requirements(msg_id, "air_scenario"))
        task_requirements[task]["land"].append(calculator.calculate_all_requirements(msg_id, "land_scenario"))

    task_summary = {}
    for task, scenarios in task_requirements.items():
        task_summary[task] = {}
        for scenario, messages in scenarios.items():
            total_bandwidth = sum(m["network_requirements"]["bandwidth_bps"] for m in messages)
            max_latency = max(m["network_requirements"]["latency_ms"] for m in messages)
            min_reliability = min(m["network_requirements"]["reliability"] for m in messages)
            task_summary[task][scenario] = {
                "total_bandwidth_bps": round(total_bandwidth, 2),
                "max_latency_ms": round(max_latency, 2),
                "min_reliability": round(min_reliability, 6),
                "message_count": len(messages),
            }

    with open(TASK_LEVEL_REQUIREMENTS_PATH, "w", encoding="utf-8") as f:
        json.dump(task_summary, f, ensure_ascii=False, indent=2)

    print(f"\n✓ 生成任务级别需求汇总: {TASK_LEVEL_REQUIREMENTS_PATH}")

    print("\n" + "=" * 100)
    print("任务级别网络需求汇总")
    print("=" * 100)
    print(f"{'任务':<20} {'场景':<8} {'总带宽(bps)':<15} {'最大时延(ms)':<15} {'最低可靠性(%)':<15}")
    print("-" * 100)

    task_names = {
        "coop_recon": "协同侦察",
        "coop_strike": "协同打击",
        "coop_positioning": "协同定位",
    }

    for task, scenarios in task_summary.items():
        task_name = task_names.get(task, task)
        for scenario, req in scenarios.items():
            scenario_name = "空中" if scenario == "air" else "地面"
            print(
                f"{task_name:<20} {scenario_name:<8} {req['total_bandwidth_bps']:<15.2f} "
                f"{req['max_latency_ms']:<15.2f} {req['min_reliability'] * 100:<15.4f}"
            )


def main():
    print("=" * 100)
    print("领域专业知识库生成器")
    print("=" * 100)
    print()

    air_kb, land_kb = generate_knowledge_base()
    print_summary_table(air_kb, land_kb)
    generate_task_level_requirements()

    print("\n" + "=" * 100)
    print("知识库生成完成")
    print("=" * 100)


if __name__ == "__main__":
    main()
