# 红蓝无人作战时序知识图谱构建平台

本项目面向边境无人作战想定，依据 `docs/项目背景.md` 和源 `项目背景.docx` 构建红蓝双方静态战场知识图谱与动态作战时序知识图谱。

当前主线是：

- Point1：解析红蓝兵力编成、平台、武器、能力、部署关系和战场环境约束，生成静态战场知识图谱。
- Point2：解析 `T-K1` 至 `T+Y9` 作战阶段表，生成事件顺序、行动类型、红蓝行动、仿真结果、候选执行单元、候选目标和状态变化四元组。

详细建设目标见 [docs/无人作战时序知识图谱平台建设方案.md](docs/无人作战时序知识图谱平台建设方案.md)。

## 目录结构

```text
28/
├── docs/
│   ├── 项目背景.md
│   └── 无人作战时序知识图谱平台建设方案.md
├── src/
│   ├── perception/                 # 稳定导入层
│   └── research_points/
│       ├── point1_task_understanding/
│       └── point2_temporal_kg/
├── scripts/
│   ├── convert_project_background_docx_to_md.py
│   └── run_frontend_api.py
├── frontend/                       # Vue 2 + webpack 3 可视化前端
├── tests/
└── artifacts/generated/            # 生成的图谱产物
```

## 推荐运行顺序

默认源文档为本次 `项目背景.docx`。如需替换输入，可在命令中传入 `--docx`。

```bash
python3 src/research_points/point1_task_understanding/scenario/build_doc_scenario_kg.py

python3 src/research_points/point2_temporal_kg/temporal/build_doc_temporal_kg.py

python3 src/research_points/point2_temporal_kg/temporal/validate_doc_temporal_kg.py

python3 scripts/export_project_background_to_neo4j.py

python3 scripts/run_frontend_api.py --snapshot-only
```

生成产物默认写入：

```text
artifacts/generated/network_scenario/
artifacts/generated/temporal_task_kg/
```

关键产物包括：

- `artifacts/generated/network_scenario/unmanned_kg.json`
- `artifacts/generated/network_scenario/unmanned_kg_edges.tsv`
- `artifacts/generated/temporal_task_kg/temporal_events.json`
- `artifacts/generated/temporal_task_kg/temporal_quads.tsv`
- `artifacts/generated/temporal_task_kg/temporal_graph.json`
- `artifacts/generated/temporal_task_kg/validation_report.md`
- `artifacts/generated/neo4j/project_background_import.cypher`

Neo4j 导入示例：

```bash
cypher-shell -f artifacts/generated/neo4j/project_background_import.cypher
```

## 前端

启动后端 API：

```bash
python3 scripts/run_frontend_api.py
```

开发模式前端另开终端：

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

## 测试

```bash
python3 -m unittest discover tests
```
