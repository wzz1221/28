import argparse
import hashlib
import io
import json
import sys
from pathlib import Path
from typing import Dict, List

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import (
    MESSAGE_KNOWLEDGE_BASE_PATH,
    POINT1_BASE_CONFIG_PATH,
    POINT1_SCENARIO_NODES_PATH,
    PROJECT_ROOT,
    REQUIREMENTS_OUTPUT_DIR,
)
from perception.requirements.requirements_calculator import NetworkRequirementsCalculator
from perception.scenario.unmanned_task_planner import plan

KB_PATH = MESSAGE_KNOWLEDGE_BASE_PATH
OUTPUT_DIR = REQUIREMENTS_OUTPUT_DIR
SCENARIO_CHOICES = ("auto", "air_scenario", "land_scenario")
SCHEMA_VERSION = "point1_task_network_v3"


def load_json(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def project_relative_path(path: Path) -> str:
    return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()


def input_file_metadata(path: Path) -> Dict:
    return {"path": project_relative_path(path), "sha256": sha256_file(path)}


def infer_scenario_from_nodes(nodes: List[Dict]) -> str:
    if not nodes:
        return "air_scenario"
    air_count = sum(1 for node in nodes if node.get("domain") == "air")
    land_count = sum(1 for node in nodes if node.get("domain") == "land")
    return "air_scenario" if air_count >= land_count else "land_scenario"


def collect_message_requirements(calculator: NetworkRequirementsCalculator, required_messages: List[Dict], scenario: str) -> List[Dict]:
    rows = []
    for msg in required_messages:
        rows.append(calculator.calculate_all_requirements(msg["msg_id"], scenario))
    return rows


def summarize_nodes(nodes: List[Dict]) -> Dict:
    by_type = {}
    by_domain = {"air": 0, "land": 0}
    for node in nodes:
        by_type[node["platform_type"]] = by_type.get(node["platform_type"], 0) + 1
        if node["domain"] in by_domain:
            by_domain[node["domain"]] += 1
    return {"by_type": by_type, "by_domain": by_domain}


def build_metadata(task_query: str, region_query: str, scenario_selection: str, inferred_scenario: str, selected_scenario: str) -> Dict:
    base_config = load_json(POINT1_BASE_CONFIG_PATH)
    scenario_snapshot = load_json(POINT1_SCENARIO_NODES_PATH)
    snapshot_metadata = scenario_snapshot.get("metadata", {})
    input_files = {
        "base_config": input_file_metadata(POINT1_BASE_CONFIG_PATH),
        "scenario_snapshot": input_file_metadata(POINT1_SCENARIO_NODES_PATH),
        "message_knowledge_base": input_file_metadata(MESSAGE_KNOWLEDGE_BASE_PATH),
    }
    command_args = {"task": task_query, "region": region_query, "scenario": scenario_selection}
    fingerprint_payload = {"input_files": input_files, "command_args": command_args}
    fingerprint = hashlib.sha256(
        json.dumps(fingerprint_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": SCHEMA_VERSION,
        "input_config_version": base_config.get("metadata", {}).get("config_version", "unknown"),
        "input_files": input_files,
        "scenario_snapshot": {
            "snapshot_type": snapshot_metadata.get("snapshot_type", "unknown"),
            "snapshot_version": snapshot_metadata.get("snapshot_version", "unknown"),
            "seed": snapshot_metadata.get("seed"),
        },
        "scenario_selection": {
            "mode": "auto" if scenario_selection == "auto" else "explicit",
            "inferred_scenario": inferred_scenario,
            "selected_scenario": selected_scenario,
        },
        "command_args": command_args,
        "input_fingerprint": fingerprint,
    }


def build_task_network(task_query: str, region_query: str, scenario_selection: str = "auto") -> Dict:
    if scenario_selection not in SCENARIO_CHOICES:
        raise ValueError(f"不支持的场景选择: {scenario_selection}")
    planner_result = plan(task_query, region_query)
    required_messages = planner_result["required_messages"]
    capable_nodes = planner_result["capable_nodes"]

    inferred_scenario = infer_scenario_from_nodes(capable_nodes)
    scenario = inferred_scenario if scenario_selection == "auto" else scenario_selection
    calculator = NetworkRequirementsCalculator(str(KB_PATH))
    message_requirements = collect_message_requirements(calculator, required_messages, scenario)

    return {
        "metadata": build_metadata(task_query, region_query, scenario_selection, inferred_scenario, scenario),
        "task": planner_result["task"],
        "region": planner_result["region"],
        "scenario": scenario,
        "selected_scenario": scenario,
        "inferred_scenario": inferred_scenario,
        "scenario_selection_mode": "auto" if scenario_selection == "auto" else "explicit",
        "summary": planner_result["summary"],
        "required_messages": required_messages,
        "message_requirements": message_requirements,
        "strict_region_nodes": planner_result.get("strict_region_nodes", []),
        "extended_range_nodes": planner_result.get("extended_range_nodes", []),
        "eligible_nodes": planner_result.get("eligible_nodes", []),
        "capable_nodes": capable_nodes,
        "node_summary": summarize_nodes(capable_nodes),
    }


def format_table(headers: List[str], rows: List[List[str]]) -> str:
    if not rows:
        return "无数据"
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))

    def fmt(row):
        return " | ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(row))

    lines = [fmt(headers), "-+-".join("-" * w for w in widths)]
    for row in rows:
        lines.append(fmt(row))
    return "\n".join(lines)


def print_table(headers: List[str], rows: List[List[str]]):
    print(format_table(headers, rows))


def render_result(result: Dict) -> str:
    task = result["task"]
    scenario_name = "空中场景" if result["scenario"] == "air_scenario" else "地面场景"
    out = io.StringIO()

    out.write("\n")
    out.write("#" * 108 + "\n")
    out.write("# 任务-消息-节点-网络需求汇总\n")
    out.write("#" * 108 + "\n\n")
    out.write(f"任务名称      : {task['task_name_zh']} ({task['task_id']})\n")
    out.write(f"任务区域      : {result['region']}\n")
    inferred_name = "空中场景" if result["inferred_scenario"] == "air_scenario" else "地面场景"
    out.write(f"选定场景      : {scenario_name}\n")
    out.write(f"推断场景      : {inferred_name}\n")
    out.write(f"场景选择方式  : {result['scenario_selection_mode']}\n")
    out.write(f"任务描述      : {task['description']}\n\n")

    summary = result["summary"]
    out.write("-" * 108 + "\n")
    out.write("一、总体统计\n")
    out.write("-" * 108 + "\n")
    out.write(f"严格区域内节点数        : {summary['total_strict_region_nodes']}\n")
    out.write(f"作用距离扩展节点数      : {summary['total_extended_range_nodes']}\n")
    out.write(f"合计候选节点数          : {summary['total_eligible_nodes']}\n")
    out.write(f"满足任务消息要求的节点数: {summary['total_capable_nodes']}\n")
    out.write(f"距离排除节点数          : {summary['excluded_by_distance']}\n")
    out.write(f"空中节点数              : {result['node_summary']['by_domain']['air']}\n")
    out.write(f"地面节点数              : {result['node_summary']['by_domain']['land']}\n")

    out.write("\n" + "-" * 108 + "\n")
    out.write("二、任务消息与网络需求\n")
    out.write("-" * 108 + "\n")
    msg_rows = []
    for msg in result["message_requirements"]:
        req = msg["network_requirements"]
        thresholds = msg["acceptance_thresholds"]
        msg_rows.append([
            f"[{msg['msg_code']}] {msg['msg_name']}",
            msg["link"],
            msg["trigger_mode"],
            msg["encapsulation"],
            str(msg["payload_bits"]),
            str(msg["period_s"]),
            str(msg["retransmit_count"]),
            str(msg["rrn"]),
            f"{req['bandwidth_bps']:.2f}",
            f"{req['latency_ms']:.2f}",
            f"{req['reliability']:.6f}",
            f"{thresholds['min_effective_bandwidth_bps']:.2f}",
            f"{thresholds['max_delivery_latency_ms']:.2f}",
            f"{thresholds['min_delivery_reliability']:.6f}",
            msg["transport_mode"],
        ])
    out.write(format_table([
        "消息", "链路", "触发", "封装", "净荷(bits)", "周期(s)", "重传", "RRN",
        "名义带宽", "名义时延", "名义可靠性", "最低带宽", "最高时延", "最低可靠性", "承载模式"
    ], msg_rows))

    out.write("\n\n" + "-" * 108 + "\n")
    out.write("三、可用节点汇总\n")
    out.write("-" * 108 + "\n")
    node_summary_rows = [[k, str(v)] for k, v in sorted(result["node_summary"]["by_type"].items())]
    out.write(format_table(["平台类型", "节点数"], node_summary_rows))

    out.write("\n\n" + "-" * 108 + "\n")
    out.write("四、可用节点明细\n")
    out.write("-" * 108 + "\n")
    node_rows = []
    for node in sorted(result["capable_nodes"], key=lambda x: x["id"]):
        pos = node.get("position") or {}
        node_rows.append([
            str(node["id"]),
            node["platform_type"],
            node["platform_class"],
            node["domain"],
            node["role"],
            f"({pos.get('x', '-')}, {pos.get('y', '-')}, {pos.get('z', '-')})",
        ])
    out.write(format_table(["ID", "平台类型", "类别", "域", "角色", "位置"], node_rows))
    out.write("\n")
    return out.getvalue()


def print_result(result: Dict):
    print(render_result(result), end="")


def default_output_base(task_name: str, region_name: str) -> Path:
    safe_task = task_name.replace(" ", "_")
    safe_region = region_name.replace("区域", "").replace(" ", "_")
    return OUTPUT_DIR / f"task_network_{safe_task}_{safe_region}"


def main():
    parser = argparse.ArgumentParser(description="任务-网络需求汇总")
    parser.add_argument("--task", required=True, help="任务名称，如 协同侦察")
    parser.add_argument("--region", required=True, help="区域名称，如 A 或 区域A")
    parser.add_argument("--scenario", choices=SCENARIO_CHOICES, default="auto", help="场景选择，默认自动推断")
    parser.add_argument("--json", action="store_true", help="输出 JSON 到终端")
    parser.add_argument("--save", action="store_true", help="保存 txt 和 json 文件")
    parser.add_argument("--output", help="输出文件前缀路径，不带扩展名")
    args = parser.parse_args()

    result = build_task_network(args.task, args.region, args.scenario)
    rendered = render_result(result)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(rendered, end="")

    if args.save:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_base = Path(args.output) if args.output else default_output_base(args.task, args.region)
        output_base.parent.mkdir(parents=True, exist_ok=True)
        txt_path = output_base.with_suffix(".txt")
        json_path = output_base.with_suffix(".json")
        txt_path.write_text(rendered, encoding="utf-8")
        json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已保存：\n- {txt_path}\n- {json_path}")


if __name__ == "__main__":
    main()
