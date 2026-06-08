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
    THREAD_TEMPLATES_OUTPUT_PATH,
)

TEMPLATE_PATH = TEMPORAL_TEMPLATE_PATH
KB_PATH = MESSAGE_KNOWLEDGE_BASE_PATH
OUTPUT_PATH = THREAD_TEMPLATES_OUTPUT_PATH


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def collect_steps(task_template: Dict) -> List[Dict]:
    steps = []
    for stage in task_template["stages"]:
        for step in stage["steps"]:
            row = dict(step)
            row["stage_name"] = stage["stage_name"]
            steps.append(row)
    return steps


def validate_template_messages(templates: Dict, kb: Dict) -> List[str]:
    valid_ids = set(kb["message_types"].keys())
    missing = []
    for task in templates["tasks"]:
        for step in collect_steps(task):
            if step["msg_id"] not in valid_ids:
                missing.append(step["msg_id"])
    return sorted(set(missing))


def validate_template_structure(templates: Dict) -> List[str]:
    errors = []
    for task in templates["tasks"]:
        steps = collect_steps(task)
        step_ids = [step["step_id"] for step in steps]
        step_map = {step["step_id"]: step for step in steps}
        if len(step_ids) != len(step_map):
            errors.append(f"{task['task_id']}: 存在重复 step_id")
            continue
        for step in steps:
            for dependency in step["depends_on"]:
                if dependency not in step_map:
                    errors.append(f"{step['step_id']}: 未知依赖 {dependency}")
                elif step["step_id"] not in step_map[dependency]["precedes"]:
                    errors.append(f"{step['step_id']}: depends_on 与 {dependency} 的 precedes 不对称")
                elif step["default_relative_offset_ms"] < (
                    step_map[dependency]["default_relative_offset_ms"] + step_map[dependency]["duration_hint_ms"]
                ):
                    errors.append(f"{step['step_id']}: 开始时间早于前驱 {dependency} 的结束时间")
            for successor in step["precedes"]:
                if successor not in step_map:
                    errors.append(f"{step['step_id']}: 未知后继 {successor}")
                elif step["step_id"] not in step_map[successor]["depends_on"]:
                    errors.append(f"{step['step_id']}: precedes 与 {successor} 的 depends_on 不对称")

        visiting = set()
        visited = set()

        def has_cycle(step_id: str) -> bool:
            if step_id in visiting:
                return True
            if step_id in visited:
                return False
            visiting.add(step_id)
            for successor in step_map[step_id]["precedes"]:
                if successor in step_map and has_cycle(successor):
                    return True
            visiting.remove(step_id)
            visited.add(step_id)
            return False

        if any(has_cycle(step_id) for step_id in step_ids):
            errors.append(f"{task['task_id']}: 存在循环依赖")
    return errors


def build_templates() -> Dict:
    templates = load_json(TEMPLATE_PATH)
    kb = load_json(KB_PATH)
    missing = validate_template_messages(templates, kb)
    if missing:
        raise ValueError(f"模板中存在未知消息: {missing}")
    structure_errors = validate_template_structure(templates)
    if structure_errors:
        raise ValueError(f"模板结构错误: {structure_errors}")

    tasks = []
    for task in templates["tasks"]:
        steps = collect_steps(task)
        tasks.append({
            "task_id": task["task_id"],
            "task_name_zh": task["task_name_zh"],
            "thread_id": task["thread_id"],
            "thread_name": task["thread_name"],
            "stage_count": len(task["stages"]),
            "step_count": len(steps),
            "message_ids": [step["msg_id"] for step in steps],
            "stages": task["stages"],
        })

    return {"metadata": templates["metadata"], "task_count": len(tasks), "tasks": tasks}


def main():
    parser = argparse.ArgumentParser(description="生成任务线程模板输出")
    parser.add_argument("--output", help="输出 JSON 文件路径")
    args = parser.parse_args()

    result = build_templates()
    output_path = Path(args.output) if args.output else OUTPUT_PATH
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(output_path),
        "task_count": result["task_count"],
        "tasks": [task["task_id"] for task in result["tasks"]],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
