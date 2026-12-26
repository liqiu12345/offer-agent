# Offer Agent V3 路线图

V3 是在已经跑通的 V2 面试闭环上补控制面：图内人工确认、工具权限、费用与并发护栏、输入输出防护、检索评测。产品仍是一场 45 分钟、有主题数和轮数边界的 AI 模拟面试。

施工约束（已确认）：

- 新逻辑放 `backend/app/v3/` 与本目录。现有 Agent、服务、前端默认路径保持原样。
- 每个阶段若要让浏览器走到新逻辑，只改挂载点：注册路由或读取默认关闭的功能开关。
- Worker 仍是现有 `PlanningAgent`、`interview_reply_graph`、`EvaluationAgent`。新代码负责编排、门禁和暂停，不复制提示词。

本文先于代码。确认本文之后才做 P1。

## 1. 先质疑的三处

1. **整场面试不要放进一张可恢复大图。** V2 的回复图按轮编译、按轮落库，回复锁和 SSE 都按这一轮切。SessionGraph 只在两个停泊点暂停：计划待确认、报告待确认。中间每一轮回答仍调用现有回复图。
2. **报告驳回修订是新产品面，单独开关。** V2 评估成功即 `completed`，分数由规则函数写出。修订最多 3 轮只允许重写叙事和练习建议的拼装，不允许模型改 `status` / `score`。开关默认关。计划重生成仍是额外 2 次。
3. **成本账第一版不读供应商账单。** 现有模型工厂返回字符串，没有统一 token 字段。触顶判断用「本场 LLM 调用次数 + 估算字符」。触顶后走现有收官，不返回 500。

## 2. 分层（进程内）

```mermaid
flowchart TB
  subgraph client [客户端层]
    UI[React 工作台]
  end
  subgraph edge [网关接入层]
    HTTP[现有 HTTP 与 SSE]
    FLAG[V3 开关路由 默认关闭]
  end
  subgraph orch [多智能体编排层]
    SG[SessionGraph 只暂停计划与报告]
    OW[现有 OEDA 回复图 按轮调用]
  end
  subgraph mcp [MCP 风格工具网关]
    GUARD["tool_guard 白名单"]
  end
  subgraph tools [工具与存储层]
    RAG[现有混合检索与题库]
    MEM[现有计划 消息 工作记忆]
    DB[(SQLite)]
  end
  subgraph ops [安全与观测层]
    DEF[注入拦截与输出清洗]
    COST[调用次数护栏与 Semaphore]
    TRACE[现有 LangSmith tracing]
  end
  UI --> HTTP
  UI --> FLAG
  FLAG --> SG
  HTTP --> OW
  SG --> GUARD
  OW --> GUARD
  GUARD --> RAG
  GUARD --> MEM
  MEM --> DB
  RAG --> DB
  SG --> DEF
  OW --> COST
  OW --> TRACE
```

白名单的第一版：

| Worker | 允许调用 |
|---|---|
| Planning | 混合检索、题库读取、计划校验 |
| Interview | 边界判断、证据抽取结果合并、记忆投影读取 |
| Evaluation | 只读已确认计划、工作记忆投影、消息 |

面试 Worker 不能改计划正文。评估 Worker 不能写 `reply_in_progress`，不能调用检索。

## 3. 三档边界

### 最小 V3（升级完成的定义）

1. SessionGraph + SQLite checkpointer：计划确认，以及默认关闭的报告确认（修订 ≤ 3）。
2. `@tool_guard` 包住规划检索、题库、边界、记忆只读投影。
3. Semaphore + 调用次数护栏；触顶 Early Stop 进入现有收官。
4. 候选人回答与计划补充说明的注入拦截；模型输出的围栏清洗与有限次 JSON 修复，失败走现有规则/模板。
5. 检索评测：本地指标断言、`failure_samples`、有 Key 时的 LangSmith Dataset 脚本。
6. 本文与范围外清单、与 V2 的兼容说明。

### 完整 V3（最小完成之后）

7. WebSocket 进度与确认；SSE 保留；用 `session_id + msg_seq` 对齐。不做 Barge-in。
8. 轻量 Supervisor + 进程内 envelope。
9. 评估叙事 / JD / 练习建议分段调用再合并，接上报告修订开关。
10. 确定性难度调度器、分层健康检查、日志脱敏与上传文件名清洗。
11. 检索 LRU 与熔断计数（向量故障、BM25 故障、双路故障）。

### 只保留为目标态

真实 MCP Server、Redis、MySQL、Barge-in、Docker 作为交付物、多考官产品线、跨进程 Worker。

## 4. 范围外清单

- Spring、Java、第二个后端进程。
- 独立 Worker 集群、跨进程 A2A、Celery、完整事件溯源库。
- 把 SQLite 换成 Redis + MySQL，或用进程内存替代会话主存。
- 代码沙箱、语音、为版本号升级前端框架、把前端打进 Jar。
- LoRA / PEFT。
- 把思维链展示给候选人。
- 去掉 SSE。
- 以 Coding / HR / FactCheck 重写面试主轴。

## 5. 与 V2 的兼容

- 开关关闭时，创建面试、重生成、确认、激活、回复、评估的函数与路径不变。
- 计划额外重生成仍是 2 次。45 分钟、12 轮回答、单主题最多 2 次追问、收尾 5 分钟仍由现有 `enforce_boundaries` 执行。
- `schema_version` 仍按现有读路径识别 V2 会话。V3 暂停点记在新表或新 JSON 键，不把旧会话翻译成工作记忆。
- 回滚：关闭开关，并不再注册 V3 路由。已写入的 V2 计划行、消息行、评估 JSON 继续可读。

## 6. 分阶段

每阶段的新代码都在 `backend/app/v3/`。挂载点只有在该阶段验收需要浏览器能点到时才改，且开关默认 `false`。

### P0 盘点与本文

- 目标：避免把已经落地的混合检索、题库、HITL、LangSmith tracing 再说成 V3 新故事。
- 目录：`V3/`。
- 验收：本文与 `00-inventory-and-decisions.md` 能指到文件。
- 回滚：删除 `V3/` 目录。

### P1 SessionGraph 与图内确认

- 痛点：V2 的确认在两次 HTTP 之间，图本身不能暂停；评估失败与「人还没点头」没有分开。
- 答辩价值：能讲清 interrupt 与 HTTP 状态机各管什么。
- 目录：`backend/app/v3/session_graph.py`、`checkpointer.py`、`hitl.py`。
- 行为：生成计划后 `interrupt` 出预览摘要；`resume` 的指令只有 `confirm` 或 `regenerate`。`regenerate` 转调现有规划服务，次数仍由 `MAX_REGENERATIONS` 拒绝。确认后本图结束暂停，激活与作答仍走现有服务。
- 报告确认放在 `V3_REPORT_HITL_ENABLED` 后面。关闭时评估成功路径与现在一致。
- 验收：无模型单测覆盖暂停、恢复、第 3 次重生成被拒绝、开关关闭时不编译这条路径。`FailingLLMClient` 下计划仍能落到现有模板计划再暂停。
- 风险：checkpointer 与 `interview_sessions` 双源。以会话行的状态为产品真相，检查点只负责图暂停。
- 回滚：开关关闭。
- 简历句：用 LangGraph interrupt 与 SQLite checkpointer 把计划确认做成可恢复暂停，45 分钟追问仍走原来的按轮回复图。
- 边界：不要说整场面试都在一张图里断点续跑。

### P2 tool_guard

- 痛点：检索、边界、记忆投影谁都能调，权限在调用方自觉。
- 目录：`backend/app/v3/tools/guard.py` 与各工具包装。
- 行为：装饰器校验 `worker` 名称，非法调用抛明确错误。包装内部调用现有函数。
- 验收：规划工具能在假语料上返回结果；面试身份调用检索包装被拒绝；评估身份写计划被拒绝。
- 回滚：不在挂载点使用包装，现有服务直连依旧。
- 简历句：做了与 MCP 工具名单同构的进程内白名单，规划能检索，评估只能读计划与证据投影。
- 边界：不要说已经接入了 MCP 主机或外部工具市场。

### P3 Semaphore 与 Cost Guard

- 痛点：回复锁只防同一会话双写，不防多会话把上游打满；次数额度不反映单场模型调用量。
- 目录：`backend/app/v3/runtime/limits.py`。
- 行为：Semaphore 包住挂载后的长任务。计数超配置则本轮不再调用 Decide/Act 模型，写入与现有收官兼容的结束原因（新增原因码放 V3 常量，旧会话看不到）。
- 验收：单测把阈值调到 1，第二次调用走收官；Semaphore 在测试里最多一个在飞任务。
- 回滚：阈值配置为 0 表示不启用。
- 简历句：会话锁防双写，全站信号量与调用次数护栏防打爆上游，触顶后平滑收官而不是 500。
- 边界：不要说已经按美元报价或精确 token 计费。

### P4 输入防御与输出自愈

- 痛点：补充说明和回答会进提示词；模型偶尔套一层 Markdown 围栏。
- 目录：`backend/app/v3/safety/input_guard.py`、`output_repair.py`。
- 行为：命中注入模式则拒绝这一条输入并记日志，不调用模型。JSON 先剥围栏，再交给现有 validator；失败次数有上限，然后再走现有降级。思维链标签从候选人可见文本里剥掉，只留在日志字段。
- 验收：固定恶意样本被拒；带围栏的 JSON 能被现有规划校验器接受；`FailingLLMClient` 仍落到模板计划或规则决策。
- 回滚：开关关闭则挂载点不经过这两道函数。
- 简历句：候选人回答与计划补充说明先过注入拦截，模型输出经围栏清洗和现有 Schema 校验，失败仍走规则降级。
- 边界：不要说能防住所有越狱，也不要说思维链会在页面上展示。

### P5 检索评测闭环

- 痛点：`scripts/eval_retrieval.py` 只在本地哈希向量上打印命中率，失败样本没有落盘，也没有实验对比。
- 目录：`backend/app/v3/eval/retrieval_harness.py`、`backend/scripts/eval_retrieval_v3.py`。不改默认检索公式。
- 行为：复用 `app/rag/eval.py` 的指标；未命中写入 `failure_samples` JSON；环境里有 LangSmith Key 时提供上传 Dataset 的可选函数，CI 默认不上传。
- 验收：`pytest` 对一份固定语料断言 hit rate；空命中样本文件非空且含 query。
- 回滚：不跑新脚本即可。
- 简历句：在已有 BM25 与 RRF 之上补了可重复的检索回归和失败样本，实验上传是可选步骤。
- 边界：不要说线上召回已经自动优化，也不要把本地哈希向量说成语义向量。

### P6 WebSocket 与 SSE

- 痛点：确认和进度只能靠刷新 HTTP；断线后只能重拉详情。
- 目录：`backend/app/v3/realtime/`；前端新客户端文件，旧 `consumeEventStream` 保留。
- 消息类型：`STREAM`、`INTERRUPT`、`RESUME`、`HEARTBEAT`、`ACK`。
- 重连：客户端提交 `session_id` 与 `last_seq`，服务端按 `messages.seq` 补差，并带一份会话快照。
- 验收：单测序号补差；SSE 回复路径在开关关闭时与现在一致。手工：断开 WS 后重连能看到已落库的句子。
- 回滚：不连接 WS。
- 简历句：SSE 继续承担回复回放，WebSocket 负责确认、心跳和按消息序号补齐。
- 边界：不要说已经是模型逐 token 流，也不要说支持打断正在生成的回答。

### P7 Supervisor 与进程内 envelope

- 痛点：阶段失败的重试政策散落在各服务。
- 目录：`backend/app/v3/supervisor.py`、`envelope.py`。
- 行为：envelope 在规划、确认、面试轮次、评估之间传递；Supervisor 只选择下一步调用哪个现有服务，以及失败时停在哪一个状态。
- 验收：非法 `to` 被拒绝；评估失败不会把会话打回 `active`。
- 回滚：挂载点不经过 Supervisor。
- 简历句：用进程内信封把规划、面试、评估串成可追踪的阶段调用，Worker 仍是原来的三个模块。
- 边界：不要说部署了多 Agent 集群或多考官。

### P8 评估合并修订、难度调度、健康检查、脱敏

- 痛点：报告想让人驳回时只能整页重算；难度升降没有纯函数；健康检查看不出数据库和向量库；日志与文件名缺少统一清洗。
- 目录：`backend/app/v3/evaluation_merge.py`、`difficulty.py`、`health.py`、`redaction.py`。
- 行为：分段调用现有能力项、JD、练习建议函数再合并；修订指令只重跑叙事。难度函数输入覆盖与轮次，输出建议动作，单测不打模型。`/healthz/detail` 在开关打开时探测数据库、是否配置了 LLM Key、Milvus 文件能否打开，不发送补全请求。
- 验收：未验证主题仍然无分；修订 3 次后第 4 次被拒；难度函数对固定输入稳定；健康检查在缺 Key 时返回 degraded 而不是抛 500。
- 回滚：各自开关关闭。
- 简历句：评估修订只改叙事，分数仍由证据规则产生；另有不依赖模型的难度建议和分层健康检查。
- 边界：不要说模型被剥夺了追问权。难度函数是建议，现有 Decide 仍是主路径，除非该阶段明确把建议写进规则降级。

## 7. 建议的开关

| 开关 | 默认 | 作用 |
|---|---|---|
| `V3_SESSION_GRAPH_ENABLED` | false | 计划确认走 interrupt |
| `V3_REPORT_HITL_ENABLED` | false | 报告确认与最多 3 轮修订 |
| `V3_COST_GUARD_ENABLED` | false | 调用次数护栏 |
| `V3_INPUT_GUARD_ENABLED` | false | 注入拦截 |
| `V3_REALTIME_WS_ENABLED` | false | WebSocket |

关闭等于 V2。
