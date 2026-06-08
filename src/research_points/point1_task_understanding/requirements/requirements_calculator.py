import json
import sys
from pathlib import Path
from typing import Dict

SRC_ROOT = Path(__file__).resolve().parents[3]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.common.paths import MESSAGE_KNOWLEDGE_BASE_PATH


class NetworkRequirementsCalculator:
    def __init__(self, knowledge_base_path: str):
        with open(knowledge_base_path, "r", encoding="utf-8") as f:
            self.kb = json.load(f)

        self.rrn_mapping = self.kb["rrn_to_interval_ms"]
        self.encap_overhead = self.kb["encapsulation_overhead_bits"]
        self.fragment_size = self.kb["fragment_size_bits"]
        self.acceptance_profiles = self.kb["acceptance_profiles"]

    def calculate_bandwidth(self, msg_id: str, scenario: str) -> float:
        msg = self.kb["message_types"][msg_id]
        scenario_params = msg[scenario]

        payload_bits = scenario_params["payload_bits"]
        encap_type = msg["encapsulation"]
        overhead_bits = self.encap_overhead[encap_type]
        retransmit_count = scenario_params["retransmit_count"]
        period_s = scenario_params["period_s"]

        if encap_type == "Fragmented":
            num_fragments = (payload_bits + self.fragment_size - 1) // self.fragment_size
            total_bits = num_fragments * (self.fragment_size + overhead_bits)
        else:
            total_bits = payload_bits + overhead_bits

        total_data_bits = total_bits * (1 + retransmit_count)
        return total_data_bits / period_s

    def calculate_latency(self, msg_id: str, scenario: str) -> float:
        msg = self.kb["message_types"][msg_id]
        scenario_params = msg[scenario]

        trigger_mode = msg["trigger_mode"]
        period_s = scenario_params["period_s"]
        rrn = scenario_params["rrn"]
        access_wait_ms = self.rrn_mapping[str(rrn)]

        if trigger_mode == "Event":
            return access_wait_ms
        if trigger_mode == "Periodic":
            return (period_s * 1000) / 2 + access_wait_ms
        if trigger_mode == "Streaming":
            return access_wait_ms
        return access_wait_ms

    def calculate_reliability(self, msg_id: str, scenario: str) -> float:
        msg = self.kb["message_types"][msg_id]
        scenario_params = msg[scenario]

        single_success_rate = scenario_params["single_success_rate"]
        retransmit_count = scenario_params["retransmit_count"]
        failure_prob = (1 - single_success_rate) ** (1 + retransmit_count)
        return 1 - failure_prob

    def calculate_acceptance_thresholds(self, msg_id: str, scenario: str) -> Dict:
        msg = self.kb["message_types"][msg_id]
        profile_id = msg["acceptance_profile"]
        profile = self.acceptance_profiles[profile_id]
        nominal_bandwidth = self.calculate_bandwidth(msg_id, scenario)
        nominal_latency = self.calculate_latency(msg_id, scenario)
        return {
            "profile_id": profile_id,
            "min_effective_bandwidth_bps": round(nominal_bandwidth * profile["min_effective_bandwidth_ratio"], 2),
            "max_delivery_latency_ms": round(nominal_latency * profile["max_delivery_latency_multiplier"], 2),
            "min_delivery_reliability": profile["min_delivery_reliability"],
        }

    def calculate_all_requirements(self, msg_id: str, scenario: str) -> Dict:
        msg = self.kb["message_types"][msg_id]
        scenario_params = msg[scenario]

        bandwidth_bps = self.calculate_bandwidth(msg_id, scenario)
        latency_ms = self.calculate_latency(msg_id, scenario)
        reliability = self.calculate_reliability(msg_id, scenario)
        nominal_baseline = {
            "effective_bandwidth_bps": round(bandwidth_bps, 2),
            "delivery_latency_ms": round(latency_ms, 2),
            "delivery_reliability": round(reliability, 6),
        }
        engineering_basis = {
            "transport_mode": msg["transport_mode"],
            "standard_alignment": "conceptual_mapping_not_protocol_certification",
            "evidence_ids": ["dla_mil_std_6016", "rand_link16_report", "project_engineering_assumption"],
            "assumption_fields": [
                "payload_bits",
                "period_s",
                "retransmit_count",
                "rrn",
                "single_success_rate",
                "encapsulation_overhead_bits",
                "acceptance_thresholds",
            ],
        }
        if msg["transport_mode"] == "external_bearer_with_link16_summary":
            engineering_basis["note_zh"] = "大载荷通过外部承载传输；当前payload_bits仅表示Link 16侧降级摘要或指示信息。"

        return {
            "msg_id": msg_id,
            "msg_code": msg["code"],
            "msg_name": msg["name_zh"],
            "task": msg["task"],
            "importance": msg["importance"],
            "scenario": scenario,
            "trigger_mode": msg["trigger_mode"],
            "encapsulation": msg["encapsulation"],
            "link": msg["link"],
            "payload_bits": scenario_params["payload_bits"],
            "period_s": scenario_params["period_s"],
            "retransmit_count": scenario_params["retransmit_count"],
            "rrn": scenario_params["rrn"],
            "single_success_rate": scenario_params["single_success_rate"],
            "external_payload_bits": scenario_params.get("external_payload_bits"),
            "external_payload_bits_per_second": scenario_params.get("external_payload_bits_per_second"),
            "transport_mode": msg["transport_mode"],
            "nominal_baseline": nominal_baseline,
            "acceptance_thresholds": self.calculate_acceptance_thresholds(msg_id, scenario),
            "engineering_basis": engineering_basis,
            "network_requirements": {
                "bandwidth_bps": round(bandwidth_bps, 2),
                "latency_ms": round(latency_ms, 2),
                "reliability": round(reliability, 6),
            },
        }


def main():
    calculator = NetworkRequirementsCalculator(str(MESSAGE_KNOWLEDGE_BASE_PATH))

    print("=" * 100)
    print("网络需求计算示例")
    print("=" * 100)

    print("\n【示例1: 协同侦察 - 命令消息】")
    print("-" * 100)

    for scenario in ["air_scenario", "land_scenario"]:
        scenario_name = "空中场景" if scenario == "air_scenario" else "地面场景"
        result = calculator.calculate_all_requirements("msg_M_command_recon", scenario)

        print(f"\n{scenario_name}:")
        print(f"  消息代号: [{result['msg_code']}] {result['msg_name']}")
        print(f"  重要程度: {result['importance']}")
        print(f"  触发方式: {result['trigger_mode']}")
        print(f"  封装方式: {result['encapsulation']}")
        print(f"  归属链路: {result['link']}")
        print(f"  净荷: {result['payload_bits']} bits")
        print(f"  周期: {result['period_s']} s")
        print(f"  重传次数: {result['retransmit_count']}")
        print(f"  RRN: {result['rrn']}")
        print(f"  单次成功率: {result['single_success_rate']}")
        print("\n  网络需求:")
        req = result["network_requirements"]
        print(f"    带宽: {req['bandwidth_bps']:.2f} bps")
        print(f"    时延: {req['latency_ms']:.2f} ms")
        print(f"    可靠性: {req['reliability']:.6f} ({req['reliability'] * 100:.4f}%)")

    print("\n\n" + "=" * 100)
    print("所有消息网络需求汇总")
    print("=" * 100)

    tasks = {
        "coop_recon": "协同侦察",
        "coop_strike": "协同打击",
        "coop_positioning": "协同定位",
    }

    for task_id, task_name in tasks.items():
        print(f"\n【{task_name}任务】")
        print("-" * 100)
        print(f"{'消息':<20} {'场景':<8} {'带宽(bps)':<12} {'时延(ms)':<12} {'可靠性(%)':<12}")
        print("-" * 100)

        task_messages = [
            msg_id
            for msg_id, msg_data in calculator.kb["message_types"].items()
            if msg_data["task"] == task_id
        ]

        for msg_id in task_messages:
            msg_name = calculator.kb["message_types"][msg_id]["name_zh"]

            for scenario in ["air_scenario", "land_scenario"]:
                scenario_name = "空中" if scenario == "air_scenario" else "地面"
                result = calculator.calculate_all_requirements(msg_id, scenario)
                req = result["network_requirements"]
                print(
                    f"{msg_name:<20} {scenario_name:<8} {req['bandwidth_bps']:<12.2f} "
                    f"{req['latency_ms']:<12.2f} {req['reliability'] * 100:<12.4f}"
                )


if __name__ == "__main__":
    main()
