# 28 Frontend

Vue 2 + webpack 3 前端，用于展示任务网络计划建模流程：

- `/#/`：全局总览
- `/#/point1`：任务理解与网络需求映射
- `/#/point2`：任务线程与计划型时序知识图谱

本前端依赖本地 API：

```bash
conda activate gtkg
python scripts/run_frontend_api.py
```

开发模式另开一个终端：

```bash
cd frontend
npm install
npm run dev
```

然后访问 webpack dev server 输出的地址，通常是：

```text
http://localhost:8080
```

如果已经执行 `npm run build` 生成 `frontend/dist/`，也可以只启动本地 API 后直接访问：

```text
http://127.0.0.1:8000
```
