# Agent助手 — 安全与运维说明

## 功能入口

侧边栏 **AI问数专栏 → Agent助手**（`ai-cursor-agent`）。

API 前缀：`/api/v1/cursor-agent`

## 启用条件（.env）

```env
CURSOR_AGENT_ENABLED=true
CURSOR_API_KEY=cursor_...
CURSOR_AGENT_REPO_URL=https://github.com/org/02_DataDetection.git
CURSOR_AGENT_REPO_BRANCH=main
CURSOR_AGENT_MODEL=composer-2.5
```

依赖：`cursor-sdk`（见 `requirements.txt`）。

## 权限

| 编码 | 说明 |
|------|------|
| `cursor.agent.use` | 使用 Agent 助手 |
| `cursor.agent.shell` | 终端类工具（v1 展示仍受策略约束） |
| `cursor.agent.admin` | 管理端查看运行与违规 |

## 安全策略摘要

1. **文件**：禁止修改/删除已有仓库文件；仅允许在 `agent-output/{session_id}/` 下新建。
2. **密钥**：禁止读取/输出 `.env`、API Key、数据库口令等；SSE 与落库均经脱敏。
3. **数据库**：v1 不开放 DB 工具；未来仅经本产品 API，且 **禁止 DELETE**。
4. **终端**：拦截 `rm -rf`、`curl` 外传等危险命令模式。
5. **运行环境**：仅 Cursor **Cloud** 运行时，不在应用服务器执行 Local Agent。

## 运维

- 长任务需调高 Waitress `channel_timeout` 与 Nginx `proxy_read_timeout`（建议 ≥ `CURSOR_AGENT_TIMEOUT_SEC`）。
- Cursor 账号需对 `CURSOR_AGENT_REPO_URL` 仓库有访问权限。
- 默认 `CURSOR_AGENT_AUTO_CREATE_PR=false`。

## 数据表

- `cursor_agent_sessions`
- `cursor_agent_messages`
- `cursor_agent_runs`

迁移脚本：`migrations/create_cursor_agent_tables.sql`
