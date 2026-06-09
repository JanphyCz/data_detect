# 用户管理与RBAC说明

## 目标

-   新增完整用户管理体系：用户、角色、权限、数据范围、登录会话、审计日志。
-   采用兼容模式接入：默认不破坏已有业务接口。

## 新增数据表

-   `sys_users`
-   `sys_roles`
-   `sys_permissions`
-   `sys_user_roles`
-   `sys_role_permissions`
-   `sys_user_scopes`
-   `sys_auth_sessions`
-   `sys_audit_logs`

## 初始化与默认账号

-   系统首次请求时会自动执行鉴权表结构确保与种子数据初始化。
-   默认会创建：

1.  系统角色：`SUPER_ADMIN`
2.  系统管理员账号（可由环境变量覆盖）

-   `AUTH_INIT_ADMIN_USERNAME`（默认 `admin`）
-   `AUTH_INIT_ADMIN_PASSWORD`（默认 `Admin@123456`）

建议上线后立即修改初始密码。

## 新增API

### 认证

-   `POST /api/v1/auth/login`
-   `POST /api/v1/auth/refresh`
-   `POST /api/v1/auth/logout`
-   `GET /api/v1/auth/me`
-   `POST /api/v1/auth/change-password`

### 系统管理

-   `GET /api/v1/system/permissions`
-   `GET /api/v1/system/roles`
-   `POST /api/v1/system/roles`
-   `PUT /api/v1/system/roles/<role_id>`
-   `DELETE /api/v1/system/roles/<role_id>`
-   `GET /api/v1/system/users`
-   `POST /api/v1/system/users`
-   `GET /api/v1/system/users/<user_id>`
-   `PUT /api/v1/system/users/<user_id>`
-   `DELETE /api/v1/system/users/<user_id>`
-   `PUT /api/v1/system/users/<user_id>/roles`
-   `PUT /api/v1/system/users/<user_id>/scopes`
-   `GET /api/v1/system/audit-logs`

## 前端入口（已补齐）

-   顶部右侧新增登录/退出按钮。
-   左侧导航新增“系统管理”分组（按权限显示菜单）：

1.  用户管理
2.  角色管理
3.  权限查看
4.  审计日志

说明：

-   未登录或权限不足时，系统管理菜单自动隐藏。
-   登录后按账号权限动态显示可访问菜单。

## 权限点（系统内置）

-   `auth.self`
-   `auth.password.change`
-   `permission.read`
-   `role.read`
-   `role.write`
-   `user.read`
-   `user.write`
-   `user.scope.write`
-   `audit.read`

## 兼容模式

-   `AUTH_COMPAT_X_USER_ID=true` 时，旧的 `X-User-Id` 头仍可用于历史链路，避免影响现有功能。
-   新增系统管理接口使用 token + 权限控制，不影响既有业务接口访问路径。

## 严格模式（当前默认）

-   `AUTH_ENFORCE_EXISTING_APIS=true` 时：

1.  所有 `/api/v1/*` 业务接口都要求已登录（`/api/v1/auth/login`、`/api/v1/auth/refresh` 除外）。
2.  前端未登录时仅显示登录入口，不展示业务菜单。
