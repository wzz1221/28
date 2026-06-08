# Point2 第三轮：线程模板与步骤实例化审计

## 1. 本轮边界

本轮治理 Point2 第一段：线程模板输入和 `thread_instances` 步骤级实例化。时序事件和四元组在下一段处理。

## 2. 模板冻结

模板唯一源文件：

```text
src/research_points/point2_temporal_kg/temporal/templates/task_thread_templates.json
```

模板版本为 `point2_thread_templates_v2`。三类任务均有 7 个步骤：

| 任务 | 阶段数 | 步骤数 |
| --- | ---: | ---: |
| `coop_recon` | 4 | 7 |
| `coop_strike` | 5 | 7 |
| `coop_positioning` | 4 | 7 |

模板校验强制检查：

- `step_id` 不重复；
- 依赖和后继引用存在；
- `depends_on` 与 `precedes` 双向一致；
- 依赖图无环；
- 步骤不得早于前驱步骤结束；
- 模板消息存在于 Point1 知识表。

本轮删除了协同侦察和协同打击中绕过 Fix 阶段的旧 `precedes` 捷径。

同时修复了 3 条流程时间冲突：协同打击 1 条、协同定位 2 条。修复后所有步骤都在前驱结束后开始。

## 3. 两类时间语义

| 类型 | 作用 |
| --- | --- |
| `flow_timing` | 任务流程编排时间，用于步骤排序和计划窗口 |
| `qos_binding` | Point1 场景化名义基线、业务验收阈值和工程依据 |

保留 `default_relative_offset_ms`、`duration_hint_ms`、`repeat_interval_ms` 和 `valid_duration_ms` 扁平字段作为流程时间兼容字段。流程时间与 QoS 参数不强制相等。

视频和音频摘要的流程重复周期由旧值 `1000 ms` 修正为 `5000 ms`，与第二轮摘要节奏一致。

## 4. 源发送与中继分层

每个步骤输出：

| 字段 | 语义 |
| --- | --- |
| `all_source_sender_node_ids` | 满足消息源发送能力和链路能力的全部节点 |
| `role_preferred_sender_node_ids` | 优先匹配模板发送角色的源发送节点；无精确角色时回退到全部源发送节点 |
| `relay_capable_node_ids` | 具备消息中继能力的全部节点 |
| `relay_candidate_node_ids` | 剔除当前步骤源发送候选后的专用中继候选 |
| `selected_sender_node` | 按确定性排序选择的主发送节点 |
| `sender_role_degraded` | 是否发生角色降级 |

排序顺序固定为：

```text
exact_sender_role -> role_priority -> scenario_domain -> node_id
```

主发送节点只允许来自 `can_tx_messages`。`can_relay_messages` 单独用于中继层，不允许仅具备中继能力的节点成为业务源。

## 5. 场景选择和失败策略

实例化入口支持：

```text
--scenario auto | air_scenario | land_scenario
--allow-unbound
--no-compat-mirror
```

- `auto` 默认沿用 Point1 自动推断；
- 显式场景保留自动推断结果，同时按指定场景绑定 QoS；
- 默认任何步骤缺少源发送节点时命令失败；
- `--allow-unbound` 仅用于诊断，允许输出 `unbound_step_ids`。

## 6. 产物组织

默认生成命名验收产物：

```text
artifacts/generated/temporal_task_kg/thread_instances_<task_id>_<region>_<scenario>.json
```

同时刷新兼容镜像：

```text
artifacts/generated/temporal_task_kg/thread_instances.json
```

固定路径镜像供时序事件构建和本地前端 API 读取。使用 `--no-compat-mirror` 可关闭刷新。

产物元数据包含：

- `schema_version=point2_thread_instances_v2`；
- 模板版本和 SHA-256；
- Point1 输入指纹；
- 场景选择方式；
- 命令参数；
- 产物指纹。

## 7. 审计命令

```bash
conda run -n gtkg python scripts/audit_point2_instantiation.py
```

审计器检查模板、三类任务乘四个区域的实例化矩阵、源发送能力、中继分层、显式场景和已有 JSON 新鲜度。

## 8. 使用命令

```bash
conda run -n gtkg python \
  src/research_points/point2_temporal_kg/temporal/instantiate_threads.py \
  --task "协同打击" \
  --region "A" \
  --scenario auto
```

诊断模式：

```bash
conda run -n gtkg python \
  src/research_points/point2_temporal_kg/temporal/instantiate_threads.py \
  --task "协同打击" \
  --region "A" \
  --scenario land_scenario \
  --allow-unbound
```

## 9. 下一轮

验收本轮后，再进入 Point2 第二段：时序事件、四元组和校验报告治理。
