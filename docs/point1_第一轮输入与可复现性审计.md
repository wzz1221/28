# Point1 第一轮：输入与可复现性审计

## 1. 本轮边界

本轮治理 Point1 的输入、节点筛选、场景选择和产物一致性。14 类消息的 QoS 数值、公式和专家依据留到下一轮逐条确认；Point2 使用本轮输出作为后续任务线程实例化输入。

## 2. 唯一源文件

| 文件 | 作用 |
| --- | --- |
| `src/research_points/point1_task_understanding/scenario/data/01_base_config.json` | 定义任务、平台类型、消息、链路和节点能力，配置版本为 `v1` |
| `src/research_points/point1_task_understanding/scenario/data/02_scenario_200_nodes.json` | 冻结验收快照，记录节点位置、区域和平台类型 |
| `src/research_points/point1_task_understanding/requirements/data/message_knowledge_base.json` | 14 类消息 QoS 的唯一源文件 |

当前 200 节点文件是历史冻结快照，标记为 `legacy_snapshot`，其 seed 未知。后续使用生成器创建的新文件标记为 `generated_snapshot`，并记录 seed。新生成文件可复现，但不要求与历史冻结快照逐节点一致。

## 3. 固定快照统计

### 3.1 平台类型分布

| 类型 | 数量 |
| --- | ---: |
| `uav_command` | 10 |
| `uav_ew` | 20 |
| `uav_isr` | 50 |
| `uav_relay` | 15 |
| `uav_strike` | 40 |
| `ugv_command` | 5 |
| `ugv_isr` | 35 |
| `ugv_strike` | 25 |

空中节点 135 个，地面节点 65 个，总计 200 个。

### 3.2 区域分布

| 区域 | 数量 |
| --- | ---: |
| `A` | 51 |
| `B` | 51 |
| `C` | 49 |
| `D` | 49 |

## 4. 节点筛选语义

Point1 现在分层输出：

| 字段 | 语义 |
| --- | --- |
| `strict_region_nodes` | 坐标严格落在目标区域二维边界内的节点 |
| `extended_range_nodes` | 位于区域外，但到区域边界距离不超过平台作用距离的节点 |
| `eligible_nodes` | 前两层并集，保持后续流程兼容 |
| `capable_nodes` | 候选节点中支持当前任务，且具备相关消息发送、接收或中继能力的节点 |

节点记录包含 `selection_scope`、`inclusion_reason`、`distance_to_region` 和 `allowed_range`。这用于解释为什么 A 区任务可以使用区域外附近节点。当前作用距离为：空中 `60.0`，地面 `30.0`，其他类型默认 `40.0`。

## 5. 任务、消息与链路

### 5.1 三类任务与 14 类消息

| 任务 | 消息 |
| --- | --- |
| 协同侦察 `coop_recon` | `msg_M_command_recon`、`msg_Q_sigint`、`msg_P_image`、`msg_P_video`、`msg_P_audio`、`msg_C_status_recon` |
| 协同打击 `coop_strike` | `msg_N_command_strike`、`msg_T_strike_intel`、`msg_E_engagement`、`msg_C_status_strike` |
| 协同定位 `coop_positioning` | `msg_V_command_positioning`、`msg_K_surveillance_intel`、`msg_L_positioning`、`msg_C_status_positioning` |

### 5.2 三类链路

当前只保留：

- `c2_link`：指控链；
- `intel_link`：情报链；
- `weapon_link`：武协链。

不再保留第四类抽象链路。

## 6. 场景选择

任务网络入口支持：

```text
--scenario auto | air_scenario | land_scenario
```

`auto` 是默认模式：若 `capable_nodes` 中空中节点数大于等于地面节点数，则推断为 `air_scenario`，否则为 `land_scenario`；无节点时回落为 `air_scenario`。

显式指定时，QoS 使用指定场景参数，但仍记录自动推断结果。输出字段包括：

- `scenario`：最终选定场景，兼容 Point2；
- `selected_scenario`：最终选定场景；
- `inferred_scenario`：按节点数量推断的场景；
- `scenario_selection_mode`：`auto` 或 `explicit`。

## 7. 产物元数据与审计

Point1 JSON 产物包含：

- `schema_version`；
- 输入配置版本；
- 三个唯一源文件的 SHA-256；
- 场景快照类型、版本和 seed；
- 场景选择方式；
- 生成命令参数；
- 输入指纹。

只读审计命令：

```bash
conda run -n gtkg python scripts/audit_point1.py
```

审计器检查固定快照、三类链路、三类任务、三类任务乘四个区域的筛选矩阵、派生知识库一致性，以及已有任务网络 JSON 是否过期。

审计发现：已有 `task_network_协同侦察_A.json` 和 `task_network_协同打击_A.json` 不包含当前 schema 元数据，应视为过期产物并重新生成。其中协同侦察 A 区既有产物记录的候选节点数为 110、任务参与节点数为 44，与当前固定快照重新计算得到的 175 和 119 不一致。

## 8. 使用命令

```bash
conda run -n gtkg python \
  src/research_points/point1_task_understanding/scenario/generate_unmanned_nodes.py \
  --seed 42 \
  --output /tmp/scenario_nodes.json

conda run -n gtkg python \
  src/research_points/point1_task_understanding/requirements/task_network.py \
  --task "协同打击" \
  --region "A" \
  --scenario auto \
  --save
```

## 9. 下一轮确认项

下一轮逐条审查 14 类消息专家知识，重构 QoS 输出。每条消息需要同时区分：

- 正常名义基线，用于偏差评分；
- 业务验收阈值，用于异常判定；
- Link 16 推导依据和工程假设，用于解释结果。

图像、视频、音频默认按外部承载或 Link 16 降级摘要处理，不把完整大载荷直接伪装成 Link 16 标准业务。
