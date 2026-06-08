import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import (
    MESSAGE_KNOWLEDGE_BASE_PATH,
    TEMPORAL_TEMPLATE_PATH,
    THREAD_STEP_REQUIREMENTS_PATH,
)
from perception.requirements.requirements_calculator import NetworkRequirementsCalculator
from perception.temporal.build_thread_templates import validate_template_structure

TEMPLATE_PATH = TEMPORAL_TEMPLATE_PATH
DEFAULT_OUTPUT = THREAD_STEP_REQUIREMENTS_PATH
KB_PATH = MESSAGE_KNOWLEDGE_BASE_PATH


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def flatten_steps(task_template: Dict) -> List[Dict]:
    rows = []
    for stage in task_template["stages"]:
        for step in stage["steps"]:
            row = dict(step)
            row["stage_name"] = stage["stage_name"]
            rows.append(row)
    return rows


def find_task_template(templates: Dict, task_query: str) -> Dict:
    for task in templates["tasks"]:
        if task_query in (task["task_id"], task["task_name_zh"]):
            return task
    raise ValueError(f"未找到任务模板: {task_query}")


def bind_qos(task_query: str, scene_type: str) -> Dict:
    templates = load_json(TEMPLATE_PATH)
    structure_errors = validate_template_structure(templates)
    if structure_errors:
        raise ValueError(f"模板结构错误: {structure_errors}")
    task_template = find_task_template(templates, task_query)
    calculator = NetworkRequirementsCalculator(str(KB_PATH))

    bound_steps = []
    for step in flatten_steps(task_template):
        qos = calculator.calculate_all_requirements(step["msg_id"], scene_type)
        bound_steps.append({
            "task_id": task_template["task_id"],
            "task_name_zh": task_template["task_name_zh"],
            "thread_id": task_template["thread_id"],
            "thread_name": task_template["thread_name"],
            "stage_id": step["stage_id"],
            "stage_name": step["stage_name"],
            "step_id": step["step_id"],
            "depends_on": step["depends_on"],
            "precedes": step["precedes"],
            "receiver_role": step["receiver_role"],
            "sender_role": step["sender_role"],
            "default_relative_offset_ms": step["default_relative_offset_ms"],
            "duration_hint_ms": step["duration_hint_ms"],
            "repeat_interval_ms": step["repeat_interval_ms"],
            "valid_duration_ms": step["valid_duration_ms"],
            "flow_timing": {
                "default_relative_offset_ms": step["default_relative_offset_ms"],
                "duration_hint_ms": step["duration_hint_ms"],
                "repeat_interval_ms": step["repeat_interval_ms"],
                "valid_duration_ms": step["valid_duration_ms"],
            },
            "scene_type": scene_type,
            "msg_id": qos["msg_id"],
            "msg_code": qos["msg_code"],
            "msg_name": qos["msg_name"],
            "trigger_mode": qos["trigger_mode"],
            "encapsulation": qos["encapsulation"],
            "link_type": qos["link"],
            "payload_bits": qos["payload_bits"],
            "period_s": qos["period_s"],
            "retransmit_count": qos["retransmit_count"],
            "rrn": qos["rrn"],
            "bandwidth_bps": qos["network_requirements"]["bandwidth_bps"],
            "latency_ms": qos["network_requirements"]["latency_ms"],
            "reliability": qos["network_requirements"]["reliability"],
            "nominal_baseline": qos["nominal_baseline"],
            "acceptance_thresholds": qos["acceptance_thresholds"],
            "engineering_basis": qos["engineering_basis"],
        })

    return {
        "task_id": task_template["task_id"],
        "task_name_zh": task_template["task_name_zh"],
        "thread_id": task_template["thread_id"],
        "thread_name": task_template["thread_name"],
        "scene_type": scene_type,
        "step_count": len(bound_steps),
        "steps": bound_steps,
    }


def main():
    parser = argparse.ArgumentParser(description="线程步骤 QoS 绑定")
    parser.add_argument("--task", required=True, help="任务名称或 task_id")
    parser.add_argument("--scene", required=True, choices=["air_scenario", "land_scenario"], help="场景类型")
    parser.add_argument("--output", help="输出 JSON 文件路径")
    args = parser.parse_args()

    result = bind_qos(args.task, args.scene)
    output_path = Path(args.output) if args.output else DEFAULT_OUTPUT
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(output_path),
        "task_id": result["task_id"],
        "scene_type": result["scene_type"],
        "step_count": result["step_count"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
