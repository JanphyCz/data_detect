# 数据安全配置指南

## 概述

系统支持通过环境变量或 `.env` 文件配置敏感信息（数据库密码、AI Key、`SECRET_KEY` 等）。 生产环境必须覆盖默认值，避免使用示例配置或弱密钥。

## 已实施的安全措施

1.  环境变量优先配置

-   支持 `DATABASE_URL` 或 `DB_*` 组合。
-   支持 `.env` 与系统环境变量。

2.  版本控制保护

-   `.gitignore` 已排除 `.env`。
-   提供 `.env.example` 配置模板。

3.  AI 配置隔离

-   AI 密钥通过 `TABLE_TYPE_AI_API_KEY` 注入。
-   未配置 AI Key 时系统可降级运行基础探查。

## 配置方法

### 方法一：使用 .env 文件（推荐）

1.  复制示例文件

```bash
cp .env.example .env
```

2.  编辑 `.env`

```env
# 应用密钥（生产必须替换）
SECRET_KEY=replace-with-random-secret

# 数据库配置（二选一）
DATABASE_URL=postgresql://postgres:password@localhost:5432/data_detect
# 或使用 DB_*：
# DB_URL=localhost
# DB_PORT=5432
# DB_ACCOUNT=postgres
# DB_PASSWORD=your-password
# DB_NAME=data_detect

# AI（可选）
TABLE_TYPE_AI_ENABLED=true
TABLE_TYPE_AI_API_KEY=your-api-key
TABLE_TYPE_AI_OPENAI_URL=https://your-openai-compatible-endpoint/v2
```

3.  启动应用

```bash
python run_app.py
```

### 方法二：使用系统环境变量

#### Windows (PowerShell)

```powershell
$env:SECRET_KEY="your-secret-key"
$env:DATABASE_URL="postgresql://postgres:your-password@localhost:5432/data_detect"
$env:TABLE_TYPE_AI_API_KEY="your-api-key"
python run_app.py
```

#### Windows (CMD)

```cmd
set SECRET_KEY=your-secret-key
set DATABASE_URL=postgresql://postgres:your-password@localhost:5432/data_detect
set TABLE_TYPE_AI_API_KEY=your-api-key
python run_app.py
```

#### Linux/Mac

```bash
export SECRET_KEY="your-secret-key"
export DATABASE_URL="postgresql://postgres:your-password@localhost:5432/data_detect"
export TABLE_TYPE_AI_API_KEY="your-api-key"
python run_app.py
```

## 关键配置项

| 配置项 | 说明 | 默认值 | 是否必需 |
| --- | --- | --- | --- |
| `SECRET_KEY` | Flask 会话加密密钥 | 代码内默认值（生产必须覆盖） | **是** |
| `DATABASE_URL` | 数据库连接串（优先） | 无 | 推荐 |
| `DB_URL` | 数据库主机地址 | localhost | DATABASE\_URL 为空时必需 |
| `DB_PORT` | 数据库端口 | 5432 | 否 |
| `DB_ACCOUNT` | 数据库用户名 | postgres | DATABASE\_URL 为空时必需 |
| `DB_PASSWORD` | 数据库密码 | 空 | DATABASE\_URL 为空时必需 |
| `DB_NAME` | 数据库名称 | data\_detect | DATABASE\_URL 为空时必需 |
| `FLASK_DEBUG` | 调试模式 | False | 否 |
| `FLASK_HOST` | 运行主机 | 0.0.0.0 | 否 |
| `FLASK_PORT` | 运行端口 | 16897 | 否 |
| `TABLE_TYPE_AI_API_KEY` | AI 接口密钥 | 空 | 否 |

## 安全最佳实践

1.  使用强密钥与强密码

-   `SECRET_KEY` 使用随机高强度字符串。
-   数据库密码至少 12 位，包含大小写、数字、特殊字符。

2.  禁用调试模式

```env
FLASK_DEBUG=False
```

3.  保护配置文件

```bash
# Linux/Mac
chmod 600 .env
```

4.  限制数据库访问

-   仅允许应用服务器访问数据库。
-   配置防火墙和最小权限账号。

5.  生产启用 HTTPS

-   在 Nginx/Apache 层启用 TLS。

## 故障排查

### 问题：应用启动失败，提示数据库连接错误

处理步骤：

1.  检查 `.env` 是否存在。
2.  验证 `DATABASE_URL` 或 `DB_*` 是否完整。
3.  确认 PostgreSQL 服务是否可访问。
4.  检查网络与防火墙策略。

### 问题：环境变量未生效

处理步骤：

1.  确认已安装依赖：

```bash
pip install -r requirements.txt
```

2.  检查 `.env` 格式是否正确（`KEY=VALUE`）。
3.  重启应用进程。

## 迁移指南（旧配置到新配置）

1.  备份旧配置。
2.  使用 `.env.example` 生成 `.env`。
3.  将旧环境参数迁移到 `.env`。
4.  明确替换默认 `SECRET_KEY`。
5.  启动并验证关键接口。

* * *

**文档版本**: v1.1  
**最后更新**: 2026-04-09
