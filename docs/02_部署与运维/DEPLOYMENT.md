# 部署说明书（Windows / Linux / Docker）

本文档用于在全新机器上部署当前版本系统，并对齐到最新功能与运行要求。

## 1\. 部署前核对

-   操作系统：Windows 或 Linux
-   Python：3.10+（推荐 3.12）
-   数据库：PostgreSQL 13+（推荐 16）
-   或 Docker（推荐容器部署）
-   开放应用端口（默认 16897）
-   项目目录可写：`uploads/`、`TaskLog/`

## 2\. 关键配置项

复制模板：

```bash
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

至少确认：

```env
SECRET_KEY=change-this-in-production
DATABASE_URL=postgresql://postgres:password@localhost:5432/data_detect
FLASK_HOST=0.0.0.0
FLASK_PORT=16897
FLASK_DEBUG=False
AUTO_INIT_DB=true
AUTO_APPLY_SQL_MIGRATIONS=true
```

说明：

-   `DATABASE_URL` 优先级高于 `DB_*`。
-   Docker Compose 场景下数据库容器账号由 `POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB` 控制。

## 3\. Docker 部署（推荐）

Docker 镜像已内置 **Tesseract OCR（中英文）**、**LibreOffice（旧版 .doc 转换）** 及 Python 解析依赖；`docker-compose.yml` 通过 `env_file: .env` 注入与 Windows 本地一致的配置（文件智能解析、AI 复核、标准匹配等）。

### 3.1 启动

```bash
cp .env.example .env
# 编辑 .env：SECRET_KEY、POSTGRES_PASSWORD、TABLE_TYPE_AI_* 等（见 §3.4）
docker compose up -d --build
```

### 3.2 验证

```bash
docker compose ps
docker compose logs -f app
```

访问：

-   应用：`http://<host>:16897`（或 `.env` 中 `FLASK_PORT`）
-   PostgreSQL（宿主机）：`localhost:15432`（默认，见 `POSTGRES_HOST_PORT`）

容器内 OCR 自检（可选）：

```bash
docker compose exec app tesseract --version
docker compose exec app ls /opt/tessdata/chi_sim.traineddata
```

### 3.3 首启自动化行为

容器内入口 `run_prod.py` 会在开关打开时自动执行：

1.  `app/init_db.py`（`AUTO_INIT_DB=true`）
2.  `scripts/apply_sql_migrations.py`（`AUTO_APPLY_SQL_MIGRATIONS=true`）

### 3.4 Docker 生产对齐清单（能力与 Windows 本地一致）

以下清单针对 **新服务器空库部署**（不要求迁移历史数据）。完成全部项后，文件解析 / AI 复核 / 探查 AI 等行为应与 Windows 本地 `.env` 配置一致。

#### 3.4.1 服务器前置条件

| 项 | 要求 |
| --- | --- |
| Docker Engine + Compose 插件 | 必须 |
| 宿主机 Python / Tesseract | **不需要**（已打入镜像） |
| 开放端口 | 应用 `FLASK_PORT`（默认 16897） |
| 磁盘可写 | 项目下 `uploads/`、`TaskLog/`（compose 已挂载） |

#### 3.4.2 必改 `.env`（部署前）

```bash
cp .env.example .env
```

| 配置项 | 说明 |
| --- | --- |
| `SECRET_KEY` | 生产随机强密钥 |
| `POSTGRES_PASSWORD` | 与 `DB_PASSWORD` **保持一致**（compose 内 app 连 postgres 容器） |
| `DB_PASSWORD` | 同上；`DB_URL=localhost` 会被 compose 覆盖为 `postgres`，无需手改 |
| `FLASK_DEBUG` | 建议 `False`（compose 强制 `false`） |
| `TABLE_TYPE_AI_ENABLED` | `true`（若需 AI 探查 / 问数） |
| `TABLE_TYPE_AI_API_KEY` | 有效 Key |
| `TABLE_TYPE_AI_OPENAI_URL` | LLM 兼容端点（如内网 `http://host:port/`） |
| `TABLE_TYPE_AI_MODEL` | 与现网一致（如 `deepseek-v4-pro`） |
| `TABLE_TYPE_AI_TEMPERATURE` | 与现网一致（如 `1.0`） |

**文件智能解析 / AI 复核**（`.env.example` 已含默认值，按需微调）：

```env
DOC_PARSE_OCR_ENABLED=true
DOC_TEMPLATE_MATCH_ENABLED=true
DOC_TEMPLATE_MATCH_USE_LLM=true
DOC_AI_REVIEW_OCR_MAX_CHARS=0
DOC_TABLE_LLM_EXTRACT_ENABLED=true
DOC_AI_REVIEW_TABLE_LLM_ENABLED=true
```

**不要**在 Docker 场景的 `.env` 里设置 Windows 路径：

```env
# 错误（Windows 专用，compose 会覆盖为 /opt/tessdata）
# TESSDATA_PREFIX=D:\ProgramData\tessdata
```

**不要**设置指向宿主 localhost 的 `DATABASE_URL`（compose 会清空并改用 `DB_*` 连 postgres 服务）。

#### 3.4.3 网络：LLM 须从容器内可达

app 容器需能访问 `TABLE_TYPE_AI_OPENAI_URL`。部署后在服务器执行：

```bash
docker compose exec app python -c "
import os, httpx
url = (os.environ.get('TABLE_TYPE_AI_OPENAI_URL') or '').rstrip('/')
try:
    r = httpx.get(url + '/models', timeout=10.0)
    print('LLM reachable:', r.status_code)
except Exception as e:
    print('LLM unreachable:', e)
"
```

若失败：检查防火墙、LLM 服务是否允许 Docker 网段访问、URL 是否填错。

#### 3.4.4 能力验收（空库，与现网功能对齐）

| 步骤 | 验收点 |
| --- | --- |
| 1 | 登录 `http://<host>:16897`，首页与仪表盘接口 `code=200` |
| 2 | **文件智能解析**：上传带文字层 PDF → 解析成功 |
| 3 | **扫描 PDF OCR**：上传扫描件 → OCR 文本非空（非 Tesseract 报错） |
| 4 | **标准附录数据元表**：LLM 抽取有行数据 |
| 5 | **AI 复核纠正**：单文件复核完成，`TaskLog/doc_ai_review/` 有日志 |
| 6 | **批复类模板**：字段抽取 + 复核正常 |
| 7 | （可选）旧版 `.doc`：LibreOffice 转换后可解析 |

#### 3.4.5 compose 已自动处理的对齐项

-   `env_file: .env` — 完整注入本地配置（`DOC_*`、`STANDARD_MATCH_*`、`SQLALCHEMY_*` 等）
-   `DB_URL=postgres` — 容器内连 compose 数据库
-   `TESSDATA_PREFIX=/opt/tessdata` — 覆盖 Windows 路径
-   `FLASK_DEBUG=false` — 生产模式
-   挂载 `./uploads`、`./TaskLog`

#### 3.4.6 可选增强（现网未启用可跳过）

| 能力 | 配置 |
| --- | --- |
| MinerU 复杂版式 PDF | 取消 `docker-compose.yml` 中 mineru 服务注释并设置 `MINERU_SERVICE_URL` |
| 远程连库 | `POSTGRES_HOST_BIND_IP=0.0.0.0` + 白名单 CIDR |

#### 3.4.7 一键启动命令

```bash
docker compose up -d --build
```

无需在 Linux 宿主机额外安装 Tesseract、LibreOffice 或 Python 虚拟环境。

## 4\. Windows 本地部署

### 4.1 安装依赖

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4.2 初始化数据库（首次）

```powershell
python app\init_db.py
python scripts\apply_sql_migrations.py
```

### 4.3 启动服务

-   开发模式：`start.bat` 或 `python run_app.py`
-   生产模式：`start_prod.bat` 或 `python run_prod.py`

### 4.4 Python/Conda 路径排查

```bat
where py
where python
where conda
```

如需手动指定，在 `start.bat` / `start_prod.bat` 顶部设置：

```bat
set "PYTHON_BIN_OVERRIDE=C:\Users\<你的用户名>\anaconda3\python.exe"
set "CONDA_EXE_OVERRIDE=C:\Users\<你的用户名>\anaconda3\Scripts\conda.exe"
set "CONDA_ENV_NAME=base"
```

## 5\. Linux 本地部署

### 5.1 安装依赖

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 5.2 初始化数据库（首次）

```bash
python3 app/init_db.py
python3 scripts/apply_sql_migrations.py
```

### 5.3 启动服务

```bash
chmod +x start.sh start_prod.sh
```

-   开发模式：`bash ./start.sh` 或 `python3 run_app.py`
-   生产模式：`bash ./start_prod.sh` 或 `python3 run_prod.py`

### 5.4 Linux 迁移特别说明

-   `uploads/` 与 `TaskLog/` 必须可写。
-   若数据库从 Windows 迁移到 Linux，CSV/Excel 类型数据源需重配 `file_path` 为 Linux 路径。

## 6\. AI 配置（可选）

如需启用表类型判定、生命周期标签判定、综合分析报告：

```env
TABLE_TYPE_AI_ENABLED=true
TABLE_TYPE_AI_API_KEY=your-api-key
TABLE_TYPE_AI_MODEL=deepseek-v4-pro
TABLE_TYPE_AI_OPENAI_URL=https://api.deepseek.com
TABLE_TYPE_AI_ANTHROPIC_URL=
TABLE_TYPE_AI_SENSITIVE_MIN_SCORE=40
LIFECYCLE_AI_PRIMARY_MIN_CONF=55
LIFECYCLE_REVIEW_MIN_CONF=70
```

说明：`timeout_sec/retry/max_tokens` 这类非共用参数请在 Agent/Skill 的 `runtime_config` 中维护，不再放入 `.env`。

未配置 AI Key 时，基础探查仍可运行，AI 相关能力会降级或跳过。

## 7\. 发布前检查清单

-   `FLASK_DEBUG=False`
-   `SECRET_KEY` 已替换为随机强密钥
-   数据库账号密码非默认值
-   `AUTO_APPLY_SQL_MIGRATIONS=true`（首发建议）
-   浏览器访问首页与核心页面正常
-   核心接口返回 `code=200`
-   任务日志目录按类型落盘（`TaskLog/`）

## 8\. 故障排查

### 8.1 数据库连接失败

-   检查 `.env` 数据库配置
-   检查 PostgreSQL 服务、防火墙、网络连通性

### 8.2 页面功能缺失

-   查看后端日志
-   手动执行迁移脚本：

```bash
python scripts/apply_sql_migrations.py --strict
```

### 8.3 数据库结构一致性自检（可选）

建议使用模块方式：

```bash
python -m scripts.check_schema_consistency
```

可选参数：

-   `--strict`
-   `--ignore-extra-tables`
-   `--ignore-indexes`
-   `--ignore-defaults`

### 8.4 端口冲突

修改 `.env`：

```env
FLASK_PORT=5001
```

### 8.5 AI 问数流式接口 500（Waitress / Docker）

若日志出现：

```text
AssertionError: Connection is a "hop-by-hop" header; it cannot be used by a WSGI application
```

且请求为 `POST .../ai-ask/sessions/.../messages/stream`，说明 SSE 响应不应由应用设置 `Connection` 头（Waitress 生产模式会拒绝）。当前版本已移除该头；更新代码后执行 `docker compose up -d --build` 即可。

本地 `run_app.py`（Flask 开发服务器）可能不报错，但 Docker 生产（Waitress）会立刻 500，属同一根因。

若流式 200 仍中断，再检查 Nginx 是否关闭 `proxy_buffering` 并加长 `proxy_read_timeout`（见 §3.4.3）。

## 9\. 最小发布清单（交付用）

### 9.1 必改配置（`.env`）

```env
SECRET_KEY=change-this-to-random-string
FLASK_DEBUG=False
AUTO_INIT_DB=true
AUTO_APPLY_SQL_MIGRATIONS=true
```

Docker 场景（详见 **§3.4 Docker 生产对齐清单**）：

```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=strong-password
POSTGRES_DB=data_detect
DB_PASSWORD=strong-password
# 勿设置 DATABASE_URL；compose 会注入 DB_URL=postgres
# 勿设置 Windows 版 TESSDATA_PREFIX；compose 使用 /opt/tessdata
```

AI 场景补充：

```env
TABLE_TYPE_AI_ENABLED=true
TABLE_TYPE_AI_API_KEY=your-key
TABLE_TYPE_AI_OPENAI_URL=https://your-openai-compatible-endpoint/v2
```

### 9.2 启动命令

Docker：

```bash
docker compose up -d --build
```

Windows：

```bat
start_prod.bat
```

Linux：

```bash
bash ./start_prod.sh
```

### 9.3 验收命令

```bash
docker compose ps
docker compose logs -f app
```

接口验收：

-   `http://<host>:16897/`
-   `http://<host>:16897/api/v1/dashboard/overview`

## 10\. 远程数据库白名单填写规范（Docker）

当启用远程数据库访问（`POSTGRES_REMOTE_ACCESS_ENABLED=true`）时，建议在 `.env` 中这样填写：

```env
POSTGRES_ALLOWED_CLIENT_CIDRS=111.78.65.15/32,59.53.182.0/32,220.177.253.0/24
```

注意事项：

-   使用英文逗号分隔，尽量不要前导/尾随逗号或分号。
-   错误示例：`,111.78.65.15/32,,59.53.182.0/32`
-   当前 `deploy.sh` 已支持容错：自动忽略空项、空格、重复项和 `#` 注释项。
