# 快速启动指南（5 分钟）

## 1\. 准备环境

-   Python 3.10+（推荐 3.12）
-   PostgreSQL 13+（推荐 16）
-   或 Docker Desktop / Docker Engine

## 2\. 推荐方式：Docker 一键启动

```bash
docker compose up -d --build
```

访问：`http://localhost:16897`

常用命令：

```bash
docker compose ps
docker compose logs -f app
docker compose down
```

## 3\. 本地 Python 启动

### 3.1 复制配置

```bash
# Linux/macOS
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

### 3.2 安装依赖

```bash
pip install -r requirements.txt
```

### 3.3 初始化数据库（首次必做）

```bash
python app/init_db.py
python scripts/apply_sql_migrations.py
```

### 3.4 启动应用

```bash
# 开发模式
python run_app.py

# 生产模式
python run_prod.py
```

访问：`http://localhost:16897`

说明：`start.bat / start_prod.bat / start.sh / start_prod.sh` 支持自动探测 `.venv`、Conda、系统 Python。

## 4\. AI 功能（可选）

若启用表级 AI 判定、生命周期标签判定和综合分析报告，在 `.env` 至少配置：

```env
TABLE_TYPE_AI_ENABLED=true
TABLE_TYPE_AI_API_KEY=your-key
TABLE_TYPE_AI_MODEL=deepseek-v4-pro
TABLE_TYPE_AI_OPENAI_URL=https://api.deepseek.com
TABLE_TYPE_AI_SENSITIVE_MIN_SCORE=40
LIFECYCLE_AI_PRIMARY_MIN_CONF=55
LIFECYCLE_REVIEW_MIN_CONF=70
```

说明：`timeout_sec/retry/max_tokens` 这类非共用参数请在 Agent/Skill 的 `runtime_config` 中维护，不再放入 `.env`。

## 5\. Linux 额外注意

-   需要保证 `uploads/` 与 `TaskLog/` 目录可写。
-   若从 Windows 历史库迁移到 Linux，CSV/Excel 类型数据源路径需改为 Linux 路径。

## 6\. 常见问题

### Windows 提示 `No Python interpreter found`

在 `cmd` 执行：

```bat
where py
where python
where conda
```

可在 `start.bat` / `start_prod.bat` 顶部手动指定：

```bat
set "PYTHON_BIN_OVERRIDE=C:\Users\<你的用户名>\anaconda3\python.exe"
set "CONDA_EXE_OVERRIDE=C:\Users\<你的用户名>\anaconda3\Scripts\conda.exe"
set "CONDA_ENV_NAME=base"
```

### 启动时报数据库连接失败

-   检查 `.env` 数据库参数。
-   确认 PostgreSQL 服务可访问。

### 页面空白或数据异常

-   查看后端日志。
-   检查是否执行过 `scripts/apply_sql_migrations.py`。

### 数据库结构一致性自检（可选）

建议使用模块方式：

```bash
python -m scripts.check_schema_consistency
```

### `waitress` 缺失

```bash
pip install -r requirements.txt
```
