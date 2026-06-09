# Docker安全远程数据库连接与部署提速指南

## 1\. 默认行为（安全）

-   默认情况下，PostgreSQL 仅绑定 `127.0.0.1:15432`，外部机器（包括你的本地电脑）无法直连。
-   这样设计是为了避免数据库端口被公网直接扫到。

## 2\. 让本地电脑可连接（安全前提下）

在服务器项目目录的 `.env` 中配置：

```env
POSTGRES_HOST_BIND_IP=0.0.0.0
POSTGRES_HOST_PORT=15432
POSTGRES_REMOTE_ACCESS_ENABLED=true
POSTGRES_ALLOWED_CLIENT_CIDRS=111.78.65.15/32,59.53.182.0/32,220.177.253.0/24
ALLOW_WIDE_OPEN_PG=false
```

CIDR 白名单填写规范（重要）：

-   建议只用英文逗号分隔，不要前导/尾随分隔符。
-   推荐写法：`111.78.65.15/32,59.53.182.0/32,220.177.253.0/24`
-   常见错误写法：`,111.78.65.15/32,,59.53.182.0/32`（前导逗号、空项）
-   目前 `deploy.sh` 已支持自动忽略空项、空格、重复项和 `#` 注释项，但仍建议保持配置整洁。

同时保证以下三项一致（避免容器反复重启或密码错误）：

```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=<同一个密码>
POSTGRES_DB=data_detect
DB_ACCOUNT=postgres
DB_PASSWORD=<同一个密码>
DB_NAME=data_detect
```

然后执行：

```bash
./deploy.sh
```

## 3\. 云防火墙（必须）

在阿里云安全组只放行 TCP `15432` 给你的固定公网IP：

-   `111.78.65.15/32`
-   `59.53.182.0/32`

说明：`59.53.182.0` 可能是网段地址表现形式，若本机仍无法连接，请先确认你当前真实公网出口IP，再更新白名单。

## 4\. DBeaver连接参数

-   Host: 你的云服务器公网IP
-   Port: `15432`
-   Database: `data_detect`
-   Username: `postgres`
-   Password: `.env` 中 `POSTGRES_PASSWORD`

## 5\. 部署提速建议

### 5.1 已完成的代码级优化

-   `Dockerfile` 已移除慢速 `apt-get install build-essential/libpq-dev`。
-   `requirements.txt` 使用 `psycopg2-binary`，不需要本地编译链。
-   Docker 构建默认走阿里云镜像：
    -   Debian: `DEBIAN_MIRROR=mirrors.aliyun.com`
    -   pip: `PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple`
    -   pip trusted host: `PIP_TRUSTED_HOST=mirrors.aliyun.com`
-   `.dockerignore` 已排除日志和大数据文件，减少构建上下文传输。

### 5.2 使用建议

-   日常无依赖变化时：
    -   `DEPLOY_FORCE_BUILD=false`
    -   `./deploy.sh`
-   依赖或 Dockerfile 改动时再全量重建：
    -   `DEPLOY_FORCE_BUILD=true`
    -   `./deploy.sh`

## 6\. 快速排查命令

```bash
docker compose ps
docker logs --tail 200 data_detection_postgres
docker logs --tail 200 data_detection_app
```

如果日志中出现 `password authentication failed for user "postgres"`，优先检查 `.env` 中 `POSTGRES_PASSWORD` 与 `DB_PASSWORD` 是否完全一致，并确认未复用旧数据卷密码。
