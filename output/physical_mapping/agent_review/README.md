# Cursor Agent 深度复核（推荐方式）

物理模型映射 V2 的**深度语义参与**应使用 **Cursor 对话内的 Agent（LLM）**，而不是项目 `.env` 里配置的 `TABLE_TYPE_AI_*` / Kimi 等外部接口。

## 推荐流程

1. **规则流水线**（默认，不调用外部 API）：

   ```bash
   python output/physical_mapping/run_mapping.py
   ```

   等价于显式：`python output/physical_mapping/run_mapping.py --skip-llm`

2. 流水线结束后打开：`output/物理模型映射-Agent复核包.md`

3. 在本仓库 Cursor 对话中：

   > @物理模型映射-Agent复核包.md  
   > 请根据复核包与 `output/项目全生命周期-物理模型映射.xlsx` 做深度复核，输出 `物理模型映射-复核报告-Agent.md`，并对 disputed 主表给出裁定建议。

4. 若 Agent 给出可执行的字段/主表纠正，再在 Agent 模式下按需改 `scoring_weights.yaml` 或映射逻辑后重跑。

## 与 `pipeline/llm_review.py` 的区别

| 方式 | 说明 |
|------|------|
| **Cursor Agent**（本目录说明） | 可读全量 Excel、多文件、长上下文；适合争议裁定与业务解释 |
| **`--use-external-llm`** | 可选，调用 `config/llm_review.yaml` + `llm_client.py`；默认 **关闭** |

## 可选：外部 API

仅当确需在无人值守批处理中自动纠正时：

```bash
python output/physical_mapping/run_mapping.py --use-external-llm
```

需配置 `TABLE_TYPE_AI_API_KEY` 等，且 `config/llm_review.yaml` 中 `enabled: true`。
