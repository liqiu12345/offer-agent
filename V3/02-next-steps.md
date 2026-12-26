# 确认路线图之后的执行顺序

当前没有 V3 业务代码。确认 `V3/ROADMAP.md` 之前不新增 Python。

## 第一刀：P1

只新增文件，并在你点头后改一处挂载：

1. `backend/app/v3/__init__.py`
2. `backend/app/v3/session_graph.py`：节点调用现有规划服务；`interrupt` 的载荷是预览摘要。
3. `backend/app/v3/checkpointer.py`：SQLite saver，路径与业务库分开，避免和 `offer_agent.db` 的迁移缠在一起。
4. `backend/tests/test_v3_session_graph.py`：暂停、`confirm` 恢复、超额 `regenerate`、`FailingLLMClient` 落到模板计划后仍能暂停。
5. 挂载（单独等你同意再改）：`backend/app/core/config.py` 增加默认 `false` 的开关；`backend/app/main.py` 或访谈路由在开关打开时多注册一个入口。开关关闭时现有测试应保持通过。

报告修订不进第一刀。它用 `V3_REPORT_HITL_ENABLED`，留到 P1 稳定之后。

## 随后的 PR 切片

| 顺序 | 内容 | 先写的测试 |
|---|---|---|
| P2 | `tool_guard` 与三个包装 | 越权调用被拒绝 |
| P3 | Semaphore 与调用次数 | 阈值 1 时第二次收官 |
| P4 | 注入样本与围栏 JSON | 恶意输入不调用模型 |
| P5 | 检索 harness 与 failure_samples | 固定语料 hit rate |
| P6 | WS 序号补差 | SSE 路径不变 |
| P7 | envelope 与阶段选择 | 评估失败不回到 active |
| P8 | 修订合并、难度纯函数、分层健康检查 | 未验证主题无分 |

每个 PR 跑 `backend` 下相关 pytest。不在同一 PR 里打开下一阶段的开关。
