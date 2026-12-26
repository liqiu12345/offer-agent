# 岗位知识库

该目录用于存放出题阶段 Planning RAG 所需的岗位知识文档。

当前内置岗位：

- `backend_engineer.md`：后端开发工程师
- `frontend_engineer.md`：前端开发工程师
- `product_manager.md`：产品经理

## 索引方式

RAG 环境变量说明见 [../RAG_README.md](../RAG_README.md)。

1. 安装依赖：`pip install -r requirements.txt`
2. 构建索引：`python3 scripts/index_role_knowledge.py`
3. 设置 `RAG_ENABLED=true` 并重启后端

计划检索会把向量结果和 BM25 关键词结果做 RRF 融合。用户上传的题库存在 SQLite，重建索引时会一并写入向量库。离线评测：

```bash
python scripts/eval_retrieval.py
```

题库上传接口是 `POST /api/question-bank`（表单字段 `role=backend|frontend` 和 `file`）。同一文件内容或同一道题会跳过，新题追加并递增版本。参考题只注入计划，不进入面试和评估。

## 文档约定

- 使用 `##` 二级标题拆分可检索的知识块。
- 当前索引器支持识别以下章节：
  - `岗位JD`
  - `必备技能`
  - `常见面试题`
  - `重点考察维度`
