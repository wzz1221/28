# 28

本项目面向无人集群任务网络计划建模，提供从任务理解、节点能力筛选、网络需求计算到任务线程实例化和计划型时序知识图谱构建的完整流程。

- Point1：任务理解、区域节点筛选、任务网络需求和 QoS 计算。
- Point2：任务线程模板、步骤实例化、计划型时序事件和四元组构建。

## 目录结构

```text
28/
├── README.md
├── requirements.txt
├── src/
│   ├── perception/                 # 兼容导入层和路径定义
│   └── research_points/
│       ├── point1_task_understanding/
│       └── point2_temporal_kg/
├── scripts/
│   ├── audit_point1.py
│   ├── audit_point2_instantiation.py
│   ├── audit_point2_temporal.py
│   └── run_frontend_api.py
├── frontend/                       # Vue 2 + webpack 3 可视化前端
├── docs/                           # point1/point2 相关文档
├── tests/                          # point1/point2 治理测试
└── research_points -> src/research_points
```

## 环境

推荐在 Conda 环境 `gtkg` 下运行：

```bash
conda activate gtkg
```

核心建模与审计代码主要使用 Python 标准库。`requirements.txt` 包含测试和前端 API 所需依赖，其中前端 API 使用 `fastapi` 和 `uvicorn`。

## 推荐运行顺序

以“协同打击、A 区”为例：

```bash
python src/research_points/point1_task_understanding/requirements/task_network.py \
  --task "协同打击" \
  --region "A" \
  --scenario auto \
  --save

python scripts/audit_point1.py

python src/research_points/point2_temporal_kg/temporal/instantiate_threads.py \
  --task "协同打击" \
  --region "A" \
  --scenario auto

python scripts/audit_point2_instantiation.py

python src/research_points/point2_temporal_kg/temporal/build_temporal_kg.py \
  --task "协同打击" \
  --region "A" \
  --scenario auto \
  --planned-start "2026-04-09T13:00:00"

python src/research_points/point2_temporal_kg/temporal/validate_temporal_kg.py

python scripts/audit_point2_temporal.py
```

`validate_temporal_kg.py` 默认读取 `artifacts/generated/temporal_task_kg/` 下的兼容镜像；也可以显式传入 `--instance/--events/--quads`。

生成产物默认写入：

```text
artifacts/generated/network_requirements/
artifacts/generated/network_scenario/
artifacts/generated/temporal_task_kg/
```

## 测试

```bash
python -m unittest discover tests
```

## 前端

后端 API：

```bash
conda activate gtkg
python scripts/run_frontend_api.py
```

开发模式前端另开一个终端：

```bash
cd frontend
npm install
npm run dev
```

通常访问：

```text
http://localhost:8080
```

如果已执行 `cd frontend && npm run build` 生成 `frontend/dist/`，也可以只启动 API 后访问：

```text
http://127.0.0.1:8000
```

## 说明

- `src/research_points/` 是真实业务实现。
- `src/perception/` 是稳定导入层，供脚本、测试和本地 API 统一复用业务实现。
- `src/research_points/point1_task_understanding/scenario/data/02_scenario_200_nodes.json` 是冻结验收快照，不应直接用生成器覆盖。
