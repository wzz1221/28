# Point1 第二轮：QoS 专家知识审计

## 1. 本轮目标

本轮重构 14 类消息的 QoS 输出，明确区分：

- `nominal_baseline`：正常名义基线，用于偏差评分；
- `acceptance_thresholds`：业务验收阈值，用于异常判定；
- `engineering_basis`：公开依据、承载模式和工程假设；
- `network_requirements`：稳定输出字段，与名义基线同值，供任务线程实例化和时序图谱构建读取。

本轮保持 Point2 执行逻辑稳定，只更新其可读取的 QoS 需求数据。

## 2. 公开资料与边界

### 2.1 可公开确认

1. [DLA ASSIST: MIL-STD-6016](https://quicksearch.dla.mil/qsDocDetails.aspx?ident_number=123964)
   - MIL-STD-6016 是 Tactical Data Link 16 Message Standard；
   - 公开目录显示当前 Revision H 的文档日期为 2024-04-26。
2. [RAND: The Role of Standards in Fostering Capability Evolution](https://www.rand.org/content/dam/rand/pubs/research_reports/RRA1500/RRA1576-1/RAND_RRA1576-1.pdf)
   - Link 16 使用 TDMA；
   - 消息为固定字或可变消息格式；
   - 通常受视距通信限制，中继会消耗额外时隙；
   - 公开报告讨论了武器协同、数字语音、UAS 影像和跨承载扩展。

### 2.2 必须标记为工程假设

公开资料不足以直接确认本项目使用的：

- 净荷 `payload_bits`；
- 周期 `period_s`；
- 重传次数 `retransmit_count`；
- `rrn_to_interval_ms`；
- 单次成功率 `single_success_rate`；
- 封装开销和分片大小；
- 业务验收阈值。

因此，本项目只做“面向 Link 16 概念的工程建模”，不声称完成协议实现或协议认证。

## 3. 三个核心指标

| 指标 | 名义字段 | 验收阈值字段 |
| --- | --- | --- |
| 有效带宽 | `effective_bandwidth_bps` | `min_effective_bandwidth_bps` |
| 交付时延 | `delivery_latency_ms` | `max_delivery_latency_ms` |
| 交付可靠性 | `delivery_reliability` | `min_delivery_reliability` |

名义值继续由可复现计算器计算。验收阈值由消息绑定的 `acceptance_profile` 生成，策略表保存在唯一源文件 `message_knowledge_base.json` 中。

## 4. 大载荷治理

| 消息 | Link 16 侧摘要净荷 | 外部承载说明 |
| --- | ---: | --- |
| `msg_P_image` | 2048 bits | 完整图像保留为 `external_payload_bits=409600` |
| `msg_P_video` | 1024 bits / 5s | 完整视频速率保留为 `external_payload_bits_per_second` |
| `msg_P_audio` | 512 bits / 5s | 完整音频速率保留为 `external_payload_bits_per_second` |

三类消息统一使用 `external_bearer_with_link16_summary`。Point1 计算的是摘要或指示信息开销，不是完整媒体流占用。

## 5. 14 类消息审查表

| 消息 | 链路 | 承载模式 | 验收策略 |
| --- | --- | --- | --- |
| `msg_M_command_recon` | `c2_link` | Link 16 概念建模 | `high_event` |
| `msg_Q_sigint` | `intel_link` | Link 16 概念建模 | `medium_periodic` |
| `msg_P_image` | `intel_link` | 外部承载 + 摘要 | `summary_event` |
| `msg_P_video` | `intel_link` | 外部承载 + 摘要 | `summary_streaming` |
| `msg_P_audio` | `intel_link` | 外部承载 + 摘要 | `summary_streaming` |
| `msg_C_status_recon` | `c2_link` | Link 16 概念建模 | `medium_periodic` |
| `msg_N_command_strike` | `c2_link` | Link 16 概念建模 | `critical_event` |
| `msg_T_strike_intel` | `intel_link` | Link 16 概念建模 | `high_event` |
| `msg_E_engagement` | `weapon_link` | Link 16 概念建模 | `critical_event` |
| `msg_C_status_strike` | `c2_link` | Link 16 概念建模 | `medium_periodic` |
| `msg_V_command_positioning` | `c2_link` | Link 16 概念建模 | `high_event` |
| `msg_K_surveillance_intel` | `intel_link` | Link 16 概念建模 | `medium_periodic` |
| `msg_L_positioning` | `intel_link` | Link 16 概念建模 | `high_periodic` |
| `msg_C_status_positioning` | `c2_link` | Link 16 概念建模 | `medium_periodic` |

## 6. 验收策略

| 策略 | 最低带宽 / 名义带宽 | 最高时延 / 名义时延 | 最低可靠性 |
| --- | ---: | ---: | ---: |
| `critical_event` | 0.80 | 1.50 | 0.995 |
| `high_event` | 0.75 | 1.75 | 0.980 |
| `medium_periodic` | 0.70 | 1.50 | 0.950 |
| `high_periodic` | 0.80 | 1.40 | 0.980 |
| `summary_event` | 0.60 | 2.00 | 0.900 |
| `summary_streaming` | 0.60 | 2.00 | 0.850 |

上述阈值是业务验收假设，不是 MIL-STD-6016 参数。

## 7. 关键结果变化

协同侦察空中场景的汇总名义带宽由约 `633394.4 bps` 降为 `1292.0 bps`。变化来自大载荷治理：

- 前序口径直接计算完整图像、视频和音频净荷；
- 当前口径只计算 Link 16 侧摘要或指示信息；
- 完整媒体流明确归入外部承载。

协同打击和协同定位的消息净荷未调整，名义结果保持原有计算口径。

## 8. 验收命令

```bash
conda run -n gtkg python \
  src/research_points/point1_task_understanding/requirements/generate_knowledge_base.py

conda run -n gtkg python scripts/audit_point1.py

conda run -n gtkg python -m unittest discover -s tests -v
```
