# V3 现状盘点与采纳决策

核对日期：2026-11-26。依据是当前仓库源码，不是面经口述。  
已确认的施工约束：新逻辑放新目录；现有文件只在后续阶段改挂载点（路由注册、默认关闭的功能开关）；业务仍调用现有 Planning / OEDA / Evaluation。

## A. 现状盘点

| 能力 | 判定 | 仓库落点 | 对 V3 的含义 |
|---|---|---|---|
| 三模块拆分 | 已有 | `interview_planning`、`agent/interview/graph.py`、`interview_evaluation` | 不新建第二套 Agent |
| OEDA 回复图 | 已有 | `graph.py`：ingest → observe → boundary → evidence → merge → decide → act/finalize；`compile()` 无 checkpointer | 每轮回复图保持独立，不把 45 分钟折进同一张长图 |
| 计划 HITL | 已有，形态是 HTTP 停泊 | `InterviewPlanningService`；`MAX_REGENERATIONS = 2`；状态 `planning / plan_ready / plan_confirmed` | 图内 `interrupt` 是新增暂停机制，次数规则沿用 |
| 激活才扣面试次数 | 已有 | `InterviewAgentService.activate_interview` | Cost Guard 是另一本账（调用量），不替换次数额度 |
| 会话回复锁 | 已有 | `reply_in_progress` + 约 300 秒对账 | 与全站 Semaphore 叠加，不互相替代 |
| 混合检索 | 已有 | `PlanningRAGService._hybrid_search`：Milvus Lite + `BM25Index` + `reciprocal_rank_fusion` + `rerank_chunks` | 不重写底座 |
| 向量失败继续走 BM25 | 接近已有 | `_hybrid_search` 的 `except` 打日志后仍做 BM25 | 缺命名熔断、缺 BM25 失败后的显式状态；外层异常退回默认考察点 |
| 题库 | 已有 | `question_bank_service.py`、`question_bank` 路由；RAG 关闭时仍可用 BM25 注入计划 | 工具白名单直接包现有函数 |
| 可选 LLM 重排 | 已有，默认关 | `RAG_RERANKER` 默认 `none`；`llm` 失败保持融合顺序 | 评测要分别记录 `none` / `llm` |
| 检索离线脚本 | 接近已有 | `scripts/eval_retrieval.py` + `app/rag/eval.py`：本地哈希向量上的 hit rate / 题库覆盖率 | 没有 LangSmith Dataset、没有 `failure_samples` |
| LangSmith | 接近已有 | `langsmith_tracing.py` 写环境变量；回复图带 runnable config | 只有 tracing，没有实验回归 |
| JWT 与用户隔离 | 已有 | 会话与简历查询带 `user_id` | 工具网关必须把 `user_id` 放进调用上下文 |
| 规则/模板降级与 FailingLLMClient | 已有 | `tests/support/llm_fake.py` 的 `FailingLLMClient` | 新路径继续用它断言降级 |
| Schema 校验 | 已有，分散 | 规划 `validator`、抽取 `extraction_schema`、评估 `validator`、Pydantic schema | 新门禁调用这些函数，不复制第二套字段规则 |
| 评估分项再组装 | 接近已有 | `derive_competencies`、`jd_match`、`question_reviews`、`practice_recommendations`，再进 `candidate_review` | 「多段子产出」不是从零做；缺的是人工驳回后再合并 |
| 消息序号 | 已有 | `messages.seq`，按会话递增 | 重连游标有底座；缺会话快照表与对外 `last_event_id` |
| 计划版本 | 已有 | `interview_plans` 按版本插入，确认后正文不改 | 报告修订版本是缺的 |
| SSE | 已有 | 前端 `consumeEventStream`；回复先算完再切片 | 保留；禁止改成只留 WebSocket |
| 难度 | 接近已有 | 配置难度进计划；`increase_difficulty` / `decrease_difficulty` 是消耗追问额度的动作 | 缺一个不调用模型、可单测的调度器 |
| `/healthz` | 接近已有 | `main.py` 只返回 `status=ok` 与应用名 | 分层探测是新增 |
| 上传类型限制 | 已有 | 简历后缀 `pdf/txt/md/docx`；JD 正文最长 8000 字 | 未见独立的上传字节上限与文件名清洗 |
| 矛盾措辞清洗 | 已有，范围窄 | `sanitize_contradiction_description` | 不是 Markdown 围栏清洗，也不是注入拦截 |
| 图内 interrupt / SQLite checkpointer | 缺失 | 回复图 `compile()` 无 saver | 最小 V3 的第一项 |
| `@tool_guard` / 工具白名单 | 缺失 | 检索与边界是普通函数调用 | 新目录里的包装层 |
| 进程内 A2A envelope | 缺失 | 阶段之间靠数据库行 | 完整 V3 才串 |
| WebSocket | 缺失 | 无 | 完整 V3；最小 V3 不做 |
| Token/成本账与 Early Stop | 缺失 | 额度是面试次数；LLM 工厂返回字符串，没有统一 token 账单 | 第一版用调用次数 + 字符估算，不假装有供应商账单 |
| 全站 `asyncio.Semaphore` | 缺失 | 回复用 `to_thread`，无全局并发帽 | 挂在新入口上，不放进 OEDA 节点 |
| Prompt injection 拦截 | 缺失 | 无 | 接到候选人回答与计划补充说明 |
| 报告人工修订 ≤3 | 缺失 | 评估成功即 `completed`，重复读取走缓存 | 新产品面；分数仍由现有规则函数产生 |
| Redis / MySQL / 独立 Worker / 真 MCP Server | 缺失，且在范围外 | — | 见路线图范围外清单 |

## B. 采纳决策矩阵

| 技术点 | 判定 | 落地方案 | 改动范围 | 风险 |
|---|---|---|---|---|
| Session 顶层图 + interrupt | 能加 | 新图只暂停在「计划待确认」「报告待确认」。恢复后调用现有服务。OEDA 仍按轮 `invoke` | 新目录；挂载阶段加一个开关路由 | 与 HTTP 状态双写；开关默认关可回滚 |
| 把 12 轮面试放进同一张可恢复大图 | 不必 | 维持每轮一张回复图 | 不改 `graph.py` | 大图会和回复锁、SSE 切片抢事务边界 |
| Supervisor-Worker | 变形，后置到完整 V3 | Supervisor 只做阶段名与失败重试；Worker 就是现有三个模块 | 新目录 envelope | 做成多考官会改产品 |
| 进程内 A2A | 能加，不进最小 V3 | `{id, from, to, type, payload, status, artifacts}` 只在进程内传递 | 新目录 | 跨进程 RPC 在范围外 |
| MCP 风格工具网关 | 能加 | `@tool_guard(allowed_workers=(...))` 包现有 RAG、题库、边界、记忆投影、额度读取 | 新目录 | 再实现一套检索就会分叉 |
| 真 MCP Server | 后置 | 工具描述先对齐概念 | 无本期代码 | 多一个进程 |
| WebSocket + SSE | 能加，不进最小 V3 | SSE 保持只读回放；WS 传进度、确认、心跳 | 新路由 + 前端新客户端 | 双通道序号不一致 |
| Barge-in | 后置 | 最小与完整 V3 都不做取消正在生成的模型调用 | 无 | 和「先算完再切片」冲突 |
| Cost Guard | 能加 | 会话累计 LLM 调用次数与估算字符；触顶走现有收官边界，返回可解释原因 | 新目录 + 回复挂载点 | 估算不等于账单；阈值要可配置 |
| Semaphore | 能加 | 限制同时进行的长任务；与 `reply_in_progress` 叠加 | 挂载点 | 阈值过小会让单人演示也排队 |
| 报告修订 ≤3 | 能加，单独开关 | 只重跑叙事与练习建议合并；`derive_competencies` 的分数不交给模型改 | 新目录 + 评估挂载点 | 状态机变长；默认关闭 |
| RAG 熔断口径 | 能加，补在已有 except 上 | 新包装记录 `vector_down` / `bm25_down` / `both_down`；双崩仍返回空上下文，规划继续走现有模板计划 | 新目录调用 `PlanningRAGService` | 不要在包装层再写一套融合 |
| 检索 LRU | 能加，不进第一刀 | 进程内 LRU，键含角色、用户、查询摘要 | 新目录 | 题库更新后要失效 |
| Redis 缓存 | 后置 | 不做 | 无 | 多一个中间件 |
| LangSmith 实验 | 能加 | 扩展现有 `eval_retrieval.py` 的指标；失败样本落本地 JSON；有 Key 时再上传 Dataset | 新脚本，不改默认检索 | 无 Key 时 CI 只跑本地断言 |
| 轻量版本链 | 能加，靠现有表 | 继续用 `messages.seq` 与 `interview_plans.version`；报告修订另记版本行 | 新表仅在报告修订阶段 | 重型事件库在范围外 |
| CoT 隔离 | 能加 | `<thinking>` 只进 tracing / 开发字段；候选人响应沿用现有 `message` | 新目录过滤 | 泄漏到 SSE 就是产品事故 |
| 注入拦截与输出自愈 | 能加 | 回答与补充说明先过拦截；JSON 失败走现有 validator 与规则降级；围栏清洗只做一层 | 新目录，挂到规划补充说明与回复入口 | 误伤正常技术讨论；拦截器要可单测 |
| 确定性难度调度器 | 能加，不进最小 V3 | 纯函数：看覆盖与轮次建议 probe 或切题；不替代 Decide 模型 | 新目录单测 | 与规则降级重复时要规定谁优先 |
| 分层 healthz | 能加，不进最小 V3 | 新路径探测 DB、LLM 配置是否有 Key、Milvus 文件是否可打开 | 新路由 | 探测本身不要发真实补全请求 |
| 日志脱敏与文件名清洗 | 能加，不进最小 V3 | 新工具函数；挂到上传与日志包装 | 挂载点小改 | 漏挂旧日志路径 |
| Spring / 双后端 / 迁 MySQL / 弃用 SSE / 多考官产品 | 不必 | 不做 | 无 | 推翻可答辩的 V2 闭环 |
