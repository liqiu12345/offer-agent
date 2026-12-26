# Offer Agent

AI 模拟面试官。上传简历，选校招/社招和岗位，可选贴 JD，生成计划确认后开面，大约 45 分钟动态追问，结束后给评估和练习建议。

前后端分离：后端 FastAPI + LangGraph + SQLite，前端 React + Vite。主链路是规划 → 面试 → 评估；默认还开着一批 V3 控制能力（确认门禁、调用护栏、报告修订、WebSocket 补消息等），在配置里关掉再重启就能退回更接近纯 V2 的行为。

## 本地运行

Python 3.11+、Node 18+。API Key 放系统环境变量或 `backend/.env`（从 `.env.example` 复制），不要把真实密钥提交进仓库。

```bash
# 后端
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env        # 至少配 LLM_PROVIDER、LLM_MODEL
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
# 前端
cd frontend
npm install
npm run dev
```

前端 http://localhost:5173 ，后端 http://127.0.0.1:8000 。开发时 `/api` 会代理到后端。健康检查：`/healthz`。

模型相关说明见 `backend/LLM_README.md`，岗位知识 RAG（默认关）见 `backend/RAG_README.md`。

## 结构

```text
backend/     API、Agent、RAG、SQLite
frontend/    页面与调用
V2/ V3/      设计与路线图笔记
```

## 测试

```bash
cd backend
pytest
```

缺 Key 时主路径会走规则/模板降级；CI 用假客户端测这条路径，不依赖真实模型。
