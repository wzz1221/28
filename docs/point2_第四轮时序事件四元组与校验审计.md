# Point2 第四轮：时序事件、四元组与校验报告审计

## 1. 本轮边界

本轮完成 Point2 第二段治理：将步骤实例稳定展开为事件、四元组和可阻断流水线的校验报告。

## 2. 输入优先级

`build_temporal_kg.py` 按以下优先级读取线程实例：

1. `--instance` 显式路径；
2. 按 `--task --region --scenario` 定位命名实例；
3. 回落到 `thread_instances.json` 兼容镜像。

若命名实例存在多个候选，或参数与实例元数据不一致，命令失败并要求显式指定 `--instance`。

## 3. 时间语义

计划开始时间接受 ISO 格式：

| 输入示例 | 元数据 |
| --- | --- |
| `2026-04-09T13:00:00` | `local_naive` |
| `2026-04-09T13:00:00+08:00` | `offset_aware` |

系统不自动转换 UTC。时间是任务计划锚点，事件时间字段保持 ISO 字符串，便于审计和前端展示。

命名产物使用紧凑时间标记：

```text
20260409T130000
20260409T130000_p0800
20260409T130000_m0500
```

## 4. 事件元数据

事件 schema 为 `point2_temporal_events_v2`。事件 JSON 记录：

- 输入实例路径、SHA-256 和实例指纹；
- 计划开始时间和时间语义；
- 生成命令参数；
- 四元组指纹；
- 事件产物指纹。

每个事件保留旧字段，并新增：

- `flow_timing`；
- `qos_binding`；
- `source_candidate_node_ids`；
- `relay_candidate_node_ids`。

## 5. 四元组

四元组仍使用四列 TSV：

```text
head relation tail timestamp
```

除原有消息、节点、接收角色、链路和双向依赖关系外，新增：

- 计划开始和结束时间；
- 源发送候选；
- 专用中继候选；
- 名义有效带宽、交付时延和交付可靠性；
- 最低带宽、最高时延和最低可靠性阈值。

`depends_on` 与 `precedes` 同时保留，校验器强制互为镜像。

## 6. 命名产物和兼容镜像

按需生成命名产物：

```text
temporal_events_<task_id>_<region>_<scenario>_<time>.json
temporal_quads_<task_id>_<region>_<scenario>_<time>.tsv
temporal_task_report_<task_id>_<region>_<scenario>_<time>.txt
validation_report_<task_id>_<region>_<scenario>_<time>.json
validation_report_<task_id>_<region>_<scenario>_<time>.md
```

默认刷新固定路径镜像供现有下游读取。使用 `--no-compat-mirror` 可关闭。

## 7. 校验器

`validate_temporal_kg.py` 校验：

- 实例、事件和四元组指纹；
- 事件数量、步骤覆盖和事件 ID；
- 依赖关系、环和孤立步骤；
- 主发送节点是否属于源发送候选；
- 相对时间、绝对时间和时区语义；
- 四元组表头、重复行和完整展开结果。

校验失败时仍写 JSON 和 Markdown 报告，但退出码为非零。

## 8. 使用命令

```bash
conda run -n gtkg python \
  src/research_points/point2_temporal_kg/temporal/build_temporal_kg.py \
  --task "协同打击" \
  --region "A" \
  --scenario auto \
  --planned-start "2026-04-09T13:00:00"

conda run -n gtkg python \
  src/research_points/point2_temporal_kg/temporal/validate_temporal_kg.py

conda run -n gtkg python scripts/audit_point2_temporal.py
```

## 9. 下一轮

验收后可继续扩展更多任务模板、场景快照和前端分析视图。
