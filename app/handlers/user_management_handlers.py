import json
from datetime import timedelta

from flask import g, jsonify, request
from sqlalchemy import func, or_

from app.auth_utils import (
    generate_entity_id,
    has_permission,
    hash_password,
    issue_access_token,
    parse_bearer_token,
    sha256_text,
    verify_password,
    verify_timed_token,
)
from app.models import (
    SysAuditLog,
    SysAuthSession,
    SysPermission,
    SysRole,
    SysRolePermission,
    SysUser,
    SysUserRole,
    SysUserScope,
    beijing_now,
    db,
)


class UserManagementHandler:
    DEFAULT_PERMISSION_CATALOG = [
        ('auth.self', '查看个人信息', 'auth', '允许查看当前登录账号的个人资料、角色与会话信息，用于页面鉴权与个人中心展示。'),
        ('auth.password.change', '修改个人密码', 'auth', '允许修改当前登录账号的登录密码；修改后会使历史登录会话失效，需重新登录。'),
        ('permission.read', '查看权限清单', 'system', '允许查看系统内全部权限项（编码、名称、分组、描述、状态），用于角色配置与权限审计。'),
        ('role.read', '查看角色信息', 'system', '允许查看角色列表、角色详情及角色绑定的权限集合，不包含角色新增/修改/删除操作。'),
        ('role.write', '维护角色配置', 'system', '允许新增、编辑、删除角色，以及调整角色权限；属于高风险管理权限。'),
        ('user.read', '查看用户信息', 'system', '允许查看用户列表、用户详情、用户状态与角色分配情况，不包含写入类操作。'),
        ('user.write', '维护用户账号', 'system', '允许新增、编辑、删除用户账号，重置用户属性与角色绑定；属于高风险管理权限。'),
        ('user.scope.write', '维护用户数据范围', 'system', '允许配置用户可访问的数据源/Schema/表范围等数据权限边界。'),
        ('audit.read', '查看审计日志', 'system', '允许查看系统审计日志，包括登录、权限变更、角色调整、用户管理等关键操作记录。'),
        ('doc.parse.read', '查看文件解析', 'doc_parse', '允许查看文件解析批次、解析结果与任务进度。'),
        ('doc.parse.write', '执行文件解析', 'doc_parse', '允许上传文件、创建解析批次、启动/停止/重试解析任务。'),
        ('doc.template.read', '查看解析模板', 'doc_parse', '允许查看文件类别模板与字段 Schema。'),
        ('doc.template.write', '维护解析模板', 'doc_parse', '允许新增、编辑、删除文件解析模板。'),
        ('doc.review.run', '执行AI复核', 'doc_parse', '允许创建并执行文件字段 AI 复核纠正任务。'),
        ('cursor.agent.use', '使用Agent助手', 'ai_ask', '允许使用 Cursor Cloud Agent 助手进行代码工程类任务（受安全策略约束）。'),
        ('cursor.agent.shell', 'Agent终端工具', 'ai_ask', '允许 Agent 展示/触发终端类工具（仍受命令与路径安全策略约束）。'),
        ('cursor.agent.admin', 'Agent助手管理', 'ai_ask', '查看全员 Agent 运行记录与安全违规告警。'),
    ]

    def __init__(self, generate_id_fn, app_config, app_logger):
        self._generate_id = generate_id_fn
        self._cfg = app_config
        self._logger = app_logger

    def _safe_str(self, value):
        if value is None:
            return ''
        return str(value).strip()

    def _auth_enabled(self):
        return bool(self._cfg.get('AUTH_ENABLED', True))

    def _compat_x_user_id_enabled(self):
        return bool(self._cfg.get('AUTH_COMPAT_X_USER_ID', True))

    def _secret_key(self):
        return self._cfg.get('SECRET_KEY') or ''

    def _access_expire_sec(self):
        return int(self._cfg.get('AUTH_ACCESS_TOKEN_EXPIRES_SEC', 7200))

    def _refresh_expire_sec(self):
        return int(self._cfg.get('AUTH_REFRESH_TOKEN_EXPIRES_SEC', 604800))

    def _initial_admin_username(self):
        return self._safe_str(self._cfg.get('AUTH_INIT_ADMIN_USERNAME') or 'admin')

    def _initial_admin_display_name(self):
        return self._safe_str(self._cfg.get('AUTH_INIT_ADMIN_DISPLAY_NAME') or 'System Admin')

    def _initial_admin_password(self):
        return self._safe_str(self._cfg.get('AUTH_INIT_ADMIN_PASSWORD') or 'Admin@123456')

    def _json_error(self, message, status_code=400):
        return jsonify({'code': status_code, 'message': message}), status_code

    def _client_ip(self):
        xff = self._safe_str(request.headers.get('X-Forwarded-For'))
        if xff:
            return self._safe_str(xff.split(',')[0])
        return self._safe_str(request.remote_addr)

    def _user_agent(self):
        return self._safe_str(request.headers.get('User-Agent'))

    def _query_user_roles(self, user_id):
        rows = (
            db.session.query(SysRole)
            .join(SysUserRole, SysUserRole.role_id == SysRole.role_id)
            .filter(SysUserRole.user_id == user_id)
            .filter(SysRole.status == 'ACTIVE')
            .order_by(SysRole.created_at.asc())
            .all()
        )
        return rows

    def _query_user_permissions(self, user_id):
        rows = (
            db.session.query(SysRolePermission.perm_code)
            .join(SysUserRole, SysUserRole.role_id == SysRolePermission.role_id)
            .filter(SysUserRole.user_id == user_id)
            .all()
        )
        return sorted({self._safe_str(item[0]) for item in rows if self._safe_str(item[0])})

    def _query_user_scopes(self, user_id):
        rows = (
            SysUserScope.query.filter_by(user_id=user_id)
            .order_by(SysUserScope.scope_type.asc(), SysUserScope.scope_value.asc())
            .all()
        )
        return [item.to_dict() for item in rows]

    def _user_profile(self, user, role_rows=None, permission_codes=None, scopes=None):
        role_rows = role_rows or self._query_user_roles(user.user_id)
        permission_codes = permission_codes or self._query_user_permissions(user.user_id)
        scopes = scopes if scopes is not None else self._query_user_scopes(user.user_id)
        return {
            **user.to_dict(),
            'roles': [role.to_dict() for role in role_rows],
            'role_codes': [role.role_code for role in role_rows],
            'permission_codes': permission_codes,
            'scopes': scopes,
        }

    def _build_token_pair(self, user, role_codes, permission_codes, session_id, token_version):
        base_payload = {
            'uid': user.user_id,
            'un': user.username,
            'sid': session_id,
            'ver': int(token_version or 1),
        }
        access_payload = {
            **base_payload,
            'typ': 'access',
            'roles': list(role_codes or []),
            'perms': list(permission_codes or []),
        }
        refresh_payload = {
            **base_payload,
            'typ': 'refresh',
        }
        access_token = issue_access_token(self._secret_key(), access_payload)
        refresh_token = issue_access_token(self._secret_key(), refresh_payload)
        return access_token, refresh_token

    def _write_audit_log(self, action, resource_type='', resource_id='', status_code=200, message='success', details=None):
        try:
            current_user = getattr(g, 'current_user', None)
            user_id = None
            username = None
            if current_user:
                user_id = current_user.user_id
                username = current_user.username
            else:
                user_id = self._safe_str(getattr(g, 'user_id', '')) or None
            audit = SysAuditLog(
                log_id=self._generate_id('LOG'),
                user_id=user_id,
                username=username,
                action=action,
                resource_type=resource_type or None,
                resource_id=resource_id or None,
                http_method=self._safe_str(request.method) or None,
                request_path=self._safe_str(request.path) or None,
                client_ip=self._client_ip() or None,
                status_code=int(status_code or 0),
                message=self._safe_str(message) or None,
                details_json=json.dumps(details or {}, ensure_ascii=False),
                created_at=beijing_now(),
            )
            db.session.add(audit)
        except Exception:
            self._logger.warning('Failed to write audit log', exc_info=True)

    def ensure_permission_seed(self):
        existing_rows = {row.perm_code: row for row in SysPermission.query.all()}
        changed = False
        for perm_code, perm_name, perm_group, perm_desc in self.DEFAULT_PERMISSION_CATALOG:
            row = existing_rows.get(perm_code)
            if not row:
                db.session.add(
                    SysPermission(
                        perm_code=perm_code,
                        perm_name=perm_name,
                        perm_group=perm_group,
                        perm_desc=perm_desc,
                        status='ACTIVE',
                        is_system=True,
                    )
                )
                changed = True
                continue
            if row.perm_name != perm_name:
                row.perm_name = perm_name
                changed = True
            if row.perm_group != perm_group:
                row.perm_group = perm_group
                changed = True
            if self._safe_str(row.perm_desc) != perm_desc:
                row.perm_desc = perm_desc
                changed = True
            if self._safe_str(row.status).upper() != 'ACTIVE':
                row.status = 'ACTIVE'
                changed = True
            if not bool(row.is_system):
                row.is_system = True
                changed = True
        if changed:
            db.session.commit()

    def _default_permission_meta(self, perm_code):
        code = self._safe_str(perm_code)
        for item in self.DEFAULT_PERMISSION_CATALOG:
            if item[0] == code:
                return {
                    'perm_name': item[1],
                    'perm_group': item[2],
                    'perm_desc': item[3],
                }
        return None

    def ensure_default_roles_and_admin(self):
        self.ensure_permission_seed()

        super_role = SysRole.query.filter_by(role_code='SUPER_ADMIN').first()
        if not super_role:
            super_role = SysRole(
                role_id=self._generate_id('ROLE'),
                role_code='SUPER_ADMIN',
                role_name='System Super Admin',
                role_desc='Full access to system',
                status='ACTIVE',
                is_system=True,
                created_by='system',
            )
            db.session.add(super_role)
            db.session.commit()

        permission_codes = [item[0] for item in db.session.query(SysPermission.perm_code).all()]
        role_perm_existing = {
            item.perm_code
            for item in SysRolePermission.query.filter_by(role_id=super_role.role_id).all()
        }
        for perm_code in permission_codes:
            if perm_code in role_perm_existing:
                continue
            db.session.add(
                SysRolePermission(
                    role_id=super_role.role_id,
                    perm_code=perm_code,
                    created_by='system',
                )
            )
        db.session.commit()

        admin_user = SysUser.query.filter_by(username=self._initial_admin_username()).first()
        if not admin_user:
            admin_user = SysUser(
                user_id=self._generate_id('USR'),
                username=self._initial_admin_username(),
                display_name=self._initial_admin_display_name(),
                password_hash=hash_password(self._initial_admin_password()),
                status='ACTIVE',
                is_super_admin=True,
                password_changed_at=beijing_now(),
                created_by='system',
            )
            db.session.add(admin_user)
            db.session.commit()
            self._logger.warning(
                'Created initial admin account username=%s, please change password immediately.',
                admin_user.username,
            )

        has_super_role = SysUserRole.query.filter_by(user_id=admin_user.user_id, role_id=super_role.role_id).first()
        if not has_super_role:
            db.session.add(
                SysUserRole(
                    user_id=admin_user.user_id,
                    role_id=super_role.role_id,
                    created_by='system',
                )
            )
            db.session.commit()

    def resolve_request_context(self):
        context = {
            'is_authenticated': False,
            'user': None,
            'user_id': 'anonymous',
            'username': 'anonymous',
            'role_codes': [],
            'permission_codes': [],
            'scope_items': [],
            'token_payload': None,
            'token_error': '',
            'session_id': '',
        }
        if not self._auth_enabled():
            return context

        access_token = parse_bearer_token(request.headers.get('Authorization'))
        if access_token:
            payload, token_error = verify_timed_token(
                self._secret_key(), access_token, self._access_expire_sec()
            )
            if payload and payload.get('typ') == 'access':
                user_id = self._safe_str(payload.get('uid'))
                if user_id:
                    user = SysUser.query.filter_by(user_id=user_id).first()
                    if user and user.status == 'ACTIVE':
                        role_rows = self._query_user_roles(user.user_id)
                        permission_codes = self._query_user_permissions(user.user_id)
                        if user.is_super_admin and '*' not in permission_codes:
                            permission_codes.append('*')
                        context.update({
                            'is_authenticated': True,
                            'user': user,
                            'user_id': user.user_id,
                            'username': user.username,
                            'role_codes': [r.role_code for r in role_rows],
                            'permission_codes': sorted(set(permission_codes)),
                            'scope_items': self._query_user_scopes(user.user_id),
                            'token_payload': payload,
                            'session_id': self._safe_str(payload.get('sid')),
                        })
                        return context
                context['token_error'] = 'user_not_found'
            else:
                context['token_error'] = token_error or 'invalid_token'

        if self._compat_x_user_id_enabled():
            x_user = self._safe_str(request.headers.get('X-User-Id'))
            if x_user:
                context['user_id'] = x_user
                context['username'] = x_user
        return context

    def current_user_has_permission(self, required_perm):
        current_user = getattr(g, 'current_user', None)
        if not current_user:
            return False
        if bool(getattr(current_user, 'is_super_admin', False)):
            return True
        permission_codes = getattr(g, 'user_permission_codes', []) or []
        return has_permission(permission_codes, required_perm)

    def current_user_profile(self):
        current_user = getattr(g, 'current_user', None)
        if not current_user:
            return None
        return self._user_profile(current_user)

    def login(self):
        if not self._auth_enabled():
            return self._json_error('Auth is disabled', 400)
        data = request.get_json(silent=True) or {}
        username = self._safe_str(data.get('username'))
        password = self._safe_str(data.get('password'))
        if not username or not password:
            return self._json_error('username and password are required', 400)

        user = SysUser.query.filter(func.lower(SysUser.username) == username.lower()).first()
        if not user or user.status != 'ACTIVE':
            return self._json_error('Invalid username or password', 401)
        if not verify_password(user.password_hash, password):
            return self._json_error('Invalid username or password', 401)

        role_rows = self._query_user_roles(user.user_id)
        permission_codes = self._query_user_permissions(user.user_id)
        if user.is_super_admin:
            permission_codes = sorted(set(permission_codes + ['*']))

        session_id = generate_entity_id('SESS')
        token_version = 1
        access_token, refresh_token = self._build_token_pair(
            user=user,
            role_codes=[role.role_code for role in role_rows],
            permission_codes=permission_codes,
            session_id=session_id,
            token_version=token_version,
        )
        now = beijing_now()
        db.session.add(
            SysAuthSession(
                session_id=session_id,
                user_id=user.user_id,
                refresh_token_hash=sha256_text(refresh_token),
                token_version=token_version,
                expires_at=now + timedelta(seconds=self._refresh_expire_sec()),
                login_ip=self._client_ip() or None,
                user_agent=self._user_agent() or None,
                last_used_at=now,
            )
        )

        user.last_login_at = now
        user.last_login_ip = self._client_ip() or None
        self._write_audit_log(
            action='auth.login',
            resource_type='auth',
            resource_id=user.user_id,
            status_code=200,
            details={'username': user.username, 'session_id': session_id},
        )
        db.session.commit()
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'access_token': access_token,
                'refresh_token': refresh_token,
                'token_type': 'Bearer',
                'expires_in': self._access_expire_sec(),
                'refresh_expires_in': self._refresh_expire_sec(),
                'user': self._user_profile(user, role_rows=role_rows, permission_codes=permission_codes),
            },
        })

    def refresh_token(self):
        if not self._auth_enabled():
            return self._json_error('Auth is disabled', 400)
        data = request.get_json(silent=True) or {}
        refresh_token = self._safe_str(data.get('refresh_token'))
        if not refresh_token:
            return self._json_error('refresh_token is required', 400)

        payload, token_error = verify_timed_token(
            self._secret_key(), refresh_token, self._refresh_expire_sec()
        )
        if (not payload) or payload.get('typ') != 'refresh':
            return self._json_error(token_error or 'Invalid refresh token', 401)

        user_id = self._safe_str(payload.get('uid'))
        session_id = self._safe_str(payload.get('sid'))
        token_version = int(payload.get('ver') or 1)
        session = SysAuthSession.query.filter_by(session_id=session_id, user_id=user_id).first()
        if not session:
            return self._json_error('Session not found', 401)
        if session.revoked_at is not None:
            return self._json_error('Session revoked', 401)
        if session.expires_at and session.expires_at < beijing_now():
            return self._json_error('Session expired', 401)
        if session.token_version != token_version:
            return self._json_error('Token version mismatch', 401)
        if session.refresh_token_hash != sha256_text(refresh_token):
            return self._json_error('Refresh token mismatch', 401)

        user = SysUser.query.filter_by(user_id=user_id).first()
        if not user or user.status != 'ACTIVE':
            return self._json_error('User unavailable', 401)

        role_rows = self._query_user_roles(user.user_id)
        permission_codes = self._query_user_permissions(user.user_id)
        if user.is_super_admin:
            permission_codes = sorted(set(permission_codes + ['*']))

        new_token_version = session.token_version + 1
        access_token, new_refresh_token = self._build_token_pair(
            user=user,
            role_codes=[role.role_code for role in role_rows],
            permission_codes=permission_codes,
            session_id=session.session_id,
            token_version=new_token_version,
        )
        session.token_version = new_token_version
        session.refresh_token_hash = sha256_text(new_refresh_token)
        session.last_used_at = beijing_now()
        session.expires_at = beijing_now() + timedelta(seconds=self._refresh_expire_sec())
        self._write_audit_log(
            action='auth.refresh',
            resource_type='auth',
            resource_id=user.user_id,
            status_code=200,
            details={'session_id': session.session_id},
        )
        db.session.commit()
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'access_token': access_token,
                'refresh_token': new_refresh_token,
                'token_type': 'Bearer',
                'expires_in': self._access_expire_sec(),
                'refresh_expires_in': self._refresh_expire_sec(),
                'user': self._user_profile(user, role_rows=role_rows, permission_codes=permission_codes),
            },
        })

    def logout(self):
        if not self._auth_enabled():
            return self._json_error('Auth is disabled', 400)

        data = request.get_json(silent=True) or {}
        all_devices = bool(data.get('all_devices', False))
        refresh_token = self._safe_str(data.get('refresh_token'))
        current_user = getattr(g, 'current_user', None)

        if all_devices:
            if not current_user:
                return self._json_error('Login required', 401)
            now = beijing_now()
            SysAuthSession.query.filter_by(user_id=current_user.user_id, revoked_at=None).update({
                'revoked_at': now,
                'revoke_reason': 'logout_all_devices',
            }, synchronize_session=False)
            self._write_audit_log(
                action='auth.logout_all',
                resource_type='auth',
                resource_id=current_user.user_id,
                status_code=200,
            )
            db.session.commit()
            return jsonify({'code': 200, 'message': 'success'})

        target_session = None
        if refresh_token:
            payload, _ = verify_timed_token(self._secret_key(), refresh_token, self._refresh_expire_sec())
            if payload and payload.get('typ') == 'refresh':
                sid = self._safe_str(payload.get('sid'))
                uid = self._safe_str(payload.get('uid'))
                if sid and uid:
                    target_session = SysAuthSession.query.filter_by(session_id=sid, user_id=uid).first()
                    if target_session and target_session.refresh_token_hash != sha256_text(refresh_token):
                        target_session = None
        if target_session is None and current_user:
            sid = self._safe_str(getattr(g, 'auth_session_id', ''))
            if sid:
                target_session = SysAuthSession.query.filter_by(
                    session_id=sid, user_id=current_user.user_id
                ).first()

        if target_session is not None and target_session.revoked_at is None:
            target_session.revoked_at = beijing_now()
            target_session.revoke_reason = 'logout'

        self._write_audit_log(
            action='auth.logout',
            resource_type='auth',
            resource_id=(current_user.user_id if current_user else None) or '',
            status_code=200,
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success'})

    def me(self):
        current_user = getattr(g, 'current_user', None)
        if not current_user:
            return self._json_error('Login required', 401)
        return jsonify({'code': 200, 'message': 'success', 'data': self._user_profile(current_user)})

    def change_password(self):
        current_user = getattr(g, 'current_user', None)
        if not current_user:
            return self._json_error('Login required', 401)
        data = request.get_json(silent=True) or {}
        old_password = self._safe_str(data.get('old_password'))
        new_password = self._safe_str(data.get('new_password'))
        if not old_password or not new_password:
            return self._json_error('old_password and new_password are required', 400)
        if len(new_password) < 8:
            return self._json_error('new_password must be at least 8 characters', 400)
        if not verify_password(current_user.password_hash, old_password):
            return self._json_error('old_password is incorrect', 400)

        current_user.password_hash = hash_password(new_password)
        current_user.password_changed_at = beijing_now()
        now = beijing_now()
        SysAuthSession.query.filter_by(user_id=current_user.user_id, revoked_at=None).update({
            'revoked_at': now,
            'revoke_reason': 'password_changed',
        }, synchronize_session=False)
        self._write_audit_log(
            action='auth.change_password',
            resource_type='user',
            resource_id=current_user.user_id,
            status_code=200,
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success'})

    def list_permissions(self):
        keyword = self._safe_str(request.args.get('keyword')).lower()
        query = SysPermission.query
        if keyword:
            query = query.filter(
                or_(
                    func.lower(SysPermission.perm_code).like(f'%{keyword}%'),
                    func.lower(SysPermission.perm_name).like(f'%{keyword}%'),
                    func.lower(SysPermission.perm_group).like(f'%{keyword}%'),
                )
            )
        rows = query.order_by(SysPermission.perm_group.asc(), SysPermission.perm_code.asc()).all()
        data = []
        for item in rows:
            payload = item.to_dict()
            builtin = self._default_permission_meta(payload.get('perm_code'))
            if builtin:
                payload['perm_name'] = builtin['perm_name']
                payload['perm_group'] = builtin['perm_group']
                payload['perm_desc'] = builtin['perm_desc']
            data.append(payload)
        return jsonify({'code': 200, 'message': 'success', 'data': data})

    def list_roles(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        keyword = self._safe_str(request.args.get('keyword')).lower()
        status = self._safe_str(request.args.get('status')).upper()

        query = SysRole.query
        if keyword:
            query = query.filter(
                or_(
                    func.lower(SysRole.role_code).like(f'%{keyword}%'),
                    func.lower(SysRole.role_name).like(f'%{keyword}%'),
                )
            )
        if status:
            query = query.filter(SysRole.status == status)

        pagination = query.order_by(SysRole.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        role_ids = [role.role_id for role in pagination.items]
        role_perm_map = {}
        if role_ids:
            role_perm_rows = SysRolePermission.query.filter(SysRolePermission.role_id.in_(role_ids)).all()
            for row in role_perm_rows:
                role_perm_map.setdefault(row.role_id, []).append(row.perm_code)
        data_items = []
        for role in pagination.items:
            item = role.to_dict()
            item['permission_codes'] = sorted(set(role_perm_map.get(role.role_id, [])))
            data_items.append(item)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': data_items,
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def create_role(self):
        data = request.get_json(silent=True) or {}
        role_code = self._safe_str(data.get('role_code')).upper()
        role_name = self._safe_str(data.get('role_name'))
        if not role_code or not role_name:
            return self._json_error('role_code and role_name are required', 400)
        if SysRole.query.filter(func.lower(SysRole.role_code) == role_code.lower()).first():
            return self._json_error('role_code already exists', 400)
        role = SysRole(
            role_id=self._generate_id('ROLE'),
            role_code=role_code,
            role_name=role_name,
            role_desc=self._safe_str(data.get('role_desc')) or None,
            status=self._safe_str(data.get('status')).upper() or 'ACTIVE',
            is_system=bool(data.get('is_system', False)),
            created_by=self._safe_str(getattr(g, 'user_id', '')) or None,
        )
        db.session.add(role)
        db.session.flush()

        perm_codes = data.get('permission_codes') or []
        valid_codes = {
            code
            for code, in db.session.query(SysPermission.perm_code).filter(
                SysPermission.perm_code.in_(perm_codes)
            ).all()
        } if perm_codes else set()
        for code in valid_codes:
            db.session.add(
                SysRolePermission(
                    role_id=role.role_id,
                    perm_code=code,
                    created_by=self._safe_str(getattr(g, 'user_id', '')) or None,
                )
            )
        self._write_audit_log(
            action='role.create',
            resource_type='role',
            resource_id=role.role_id,
            status_code=200,
            details={'role_code': role.role_code, 'permission_count': len(valid_codes)},
        )
        db.session.commit()
        payload = role.to_dict()
        payload['permission_codes'] = sorted(valid_codes)
        return jsonify({'code': 200, 'message': 'success', 'data': payload})

    def update_role(self, role_id):
        role = SysRole.query.filter_by(role_id=role_id).first()
        if not role:
            return self._json_error('Role not found', 404)
        data = request.get_json(silent=True) or {}
        if 'role_name' in data:
            role.role_name = self._safe_str(data.get('role_name'))
        if 'role_desc' in data:
            role.role_desc = self._safe_str(data.get('role_desc')) or None
        if 'status' in data:
            role.status = self._safe_str(data.get('status')).upper() or role.status
        if ('is_system' in data) and (not role.is_system):
            role.is_system = bool(data.get('is_system'))
        if 'permission_codes' in data:
            if role.is_system and role.role_code == 'SUPER_ADMIN':
                return self._json_error('Cannot modify SUPER_ADMIN permissions', 400)
            perm_codes = data.get('permission_codes') or []
            valid_codes = {
                code
                for code, in db.session.query(SysPermission.perm_code).filter(
                    SysPermission.perm_code.in_(perm_codes)
                ).all()
            } if perm_codes else set()
            SysRolePermission.query.filter_by(role_id=role.role_id).delete()
            for code in valid_codes:
                db.session.add(
                    SysRolePermission(
                        role_id=role.role_id,
                        perm_code=code,
                        created_by=self._safe_str(getattr(g, 'user_id', '')) or None,
                    )
                )
        self._write_audit_log(
            action='role.update',
            resource_type='role',
            resource_id=role.role_id,
            status_code=200,
        )
        db.session.commit()
        role_perm = [row.perm_code for row in SysRolePermission.query.filter_by(role_id=role.role_id).all()]
        payload = role.to_dict()
        payload['permission_codes'] = sorted(set(role_perm))
        return jsonify({'code': 200, 'message': 'success', 'data': payload})

    def delete_role(self, role_id):
        role = SysRole.query.filter_by(role_id=role_id).first()
        if not role:
            return self._json_error('Role not found', 404)
        if role.is_system:
            return self._json_error('System role cannot be deleted', 400)

        SysRolePermission.query.filter_by(role_id=role.role_id).delete()
        SysUserRole.query.filter_by(role_id=role.role_id).delete()
        db.session.delete(role)
        self._write_audit_log(
            action='role.delete',
            resource_type='role',
            resource_id=role.role_id,
            status_code=200,
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success'})

    def _apply_user_roles(self, user_id, role_ids):
        SysUserRole.query.filter_by(user_id=user_id).delete()
        for role_id in role_ids or []:
            if not role_id:
                continue
            db.session.add(
                SysUserRole(
                    user_id=user_id,
                    role_id=role_id,
                    created_by=self._safe_str(getattr(g, 'user_id', '')) or None,
                )
            )

    def list_users(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        keyword = self._safe_str(request.args.get('keyword')).lower()
        status = self._safe_str(request.args.get('status')).upper()

        query = SysUser.query
        if keyword:
            query = query.filter(
                or_(
                    func.lower(SysUser.username).like(f'%{keyword}%'),
                    func.lower(SysUser.display_name).like(f'%{keyword}%'),
                    func.lower(SysUser.email).like(f'%{keyword}%'),
                )
            )
        if status:
            query = query.filter(SysUser.status == status)

        pagination = query.order_by(SysUser.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        user_ids = [user.user_id for user in pagination.items]
        user_roles_map = {}
        if user_ids:
            rows = (
                db.session.query(SysUserRole.user_id, SysRole.role_id, SysRole.role_code, SysRole.role_name)
                .join(SysRole, SysRole.role_id == SysUserRole.role_id)
                .filter(SysUserRole.user_id.in_(user_ids))
                .all()
            )
            for uid, rid, rcode, rname in rows:
                user_roles_map.setdefault(uid, []).append({
                    'role_id': rid,
                    'role_code': rcode,
                    'role_name': rname,
                })
        data_items = []
        for user in pagination.items:
            item = user.to_dict()
            item['roles'] = user_roles_map.get(user.user_id, [])
            data_items.append(item)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': data_items,
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def get_user_detail(self, user_id):
        user = SysUser.query.filter_by(user_id=user_id).first()
        if not user:
            return self._json_error('User not found', 404)
        return jsonify({'code': 200, 'message': 'success', 'data': self._user_profile(user)})

    def create_user(self):
        data = request.get_json(silent=True) or {}
        username = self._safe_str(data.get('username'))
        password = self._safe_str(data.get('password')) or self._initial_admin_password()
        if not username:
            return self._json_error('username is required', 400)
        if SysUser.query.filter(func.lower(SysUser.username) == username.lower()).first():
            return self._json_error('username already exists', 400)
        if len(password) < 8:
            return self._json_error('password must be at least 8 characters', 400)

        user = SysUser(
            user_id=self._generate_id('USR'),
            username=username,
            display_name=self._safe_str(data.get('display_name')) or username,
            password_hash=hash_password(password),
            email=self._safe_str(data.get('email')) or None,
            mobile=self._safe_str(data.get('mobile')) or None,
            status=self._safe_str(data.get('status')).upper() or 'ACTIVE',
            is_super_admin=bool(data.get('is_super_admin', False)),
            password_changed_at=beijing_now(),
            created_by=self._safe_str(getattr(g, 'user_id', '')) or None,
            remarks=self._safe_str(data.get('remarks')) or None,
        )
        db.session.add(user)
        db.session.flush()

        role_ids = data.get('role_ids') or []
        valid_role_ids = {
            rid
            for rid, in db.session.query(SysRole.role_id).filter(SysRole.role_id.in_(role_ids)).all()
        } if role_ids else set()
        self._apply_user_roles(user.user_id, sorted(valid_role_ids))
        self._write_audit_log(
            action='user.create',
            resource_type='user',
            resource_id=user.user_id,
            status_code=200,
            details={'username': user.username, 'role_count': len(valid_role_ids)},
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': self._user_profile(user)})

    def update_user(self, user_id):
        user = SysUser.query.filter_by(user_id=user_id).first()
        if not user:
            return self._json_error('User not found', 404)
        data = request.get_json(silent=True) or {}
        if 'display_name' in data:
            user.display_name = self._safe_str(data.get('display_name')) or user.display_name
        if 'email' in data:
            user.email = self._safe_str(data.get('email')) or None
        if 'mobile' in data:
            user.mobile = self._safe_str(data.get('mobile')) or None
        if 'status' in data:
            user.status = self._safe_str(data.get('status')).upper() or user.status
        if 'remarks' in data:
            user.remarks = self._safe_str(data.get('remarks')) or None
        if 'is_super_admin' in data:
            user.is_super_admin = bool(data.get('is_super_admin'))
        if 'password' in data:
            new_password = self._safe_str(data.get('password'))
            if len(new_password) < 8:
                return self._json_error('password must be at least 8 characters', 400)
            user.password_hash = hash_password(new_password)
            user.password_changed_at = beijing_now()

        self._write_audit_log(
            action='user.update',
            resource_type='user',
            resource_id=user.user_id,
            status_code=200,
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': self._user_profile(user)})

    def delete_user(self, user_id):
        user = SysUser.query.filter_by(user_id=user_id).first()
        if not user:
            return self._json_error('User not found', 404)
        current_user = getattr(g, 'current_user', None)
        if current_user and current_user.user_id == user.user_id:
            return self._json_error('Cannot delete current login user', 400)
        if user.is_super_admin and SysUser.query.filter_by(is_super_admin=True, status='ACTIVE').count() <= 1:
            return self._json_error('At least one active super admin must remain', 400)

        SysUserRole.query.filter_by(user_id=user.user_id).delete()
        SysUserScope.query.filter_by(user_id=user.user_id).delete()
        SysAuthSession.query.filter_by(user_id=user.user_id).delete()
        db.session.delete(user)
        self._write_audit_log(
            action='user.delete',
            resource_type='user',
            resource_id=user.user_id,
            status_code=200,
            details={'username': user.username},
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success'})

    def update_user_roles(self, user_id):
        user = SysUser.query.filter_by(user_id=user_id).first()
        if not user:
            return self._json_error('User not found', 404)
        data = request.get_json(silent=True) or {}
        role_ids = data.get('role_ids') or []
        valid_role_ids = {
            rid
            for rid, in db.session.query(SysRole.role_id).filter(SysRole.role_id.in_(role_ids)).all()
        } if role_ids else set()
        self._apply_user_roles(user.user_id, sorted(valid_role_ids))
        self._write_audit_log(
            action='user.roles.update',
            resource_type='user',
            resource_id=user.user_id,
            status_code=200,
            details={'role_ids': sorted(valid_role_ids)},
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': self._user_profile(user)})

    def update_user_scopes(self, user_id):
        user = SysUser.query.filter_by(user_id=user_id).first()
        if not user:
            return self._json_error('User not found', 404)
        data = request.get_json(silent=True) or {}
        scope_items = data.get('scopes') or []
        SysUserScope.query.filter_by(user_id=user.user_id).delete()
        for item in scope_items:
            scope_type = self._safe_str((item or {}).get('scope_type')).lower()
            scope_value = self._safe_str((item or {}).get('scope_value'))
            if (not scope_type) or (not scope_value):
                continue
            db.session.add(
                SysUserScope(
                    user_id=user.user_id,
                    scope_type=scope_type,
                    scope_value=scope_value,
                    created_by=self._safe_str(getattr(g, 'user_id', '')) or None,
                )
            )
        self._write_audit_log(
            action='user.scopes.update',
            resource_type='user',
            resource_id=user.user_id,
            status_code=200,
            details={'scope_count': len(scope_items)},
        )
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': self._user_profile(user)})

    def list_audit_logs(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        keyword = self._safe_str(request.args.get('keyword')).lower()
        action = self._safe_str(request.args.get('action')).lower()
        user_id = self._safe_str(request.args.get('user_id'))

        query = SysAuditLog.query
        if user_id:
            query = query.filter(SysAuditLog.user_id == user_id)
        if action:
            query = query.filter(func.lower(SysAuditLog.action) == action)
        if keyword:
            query = query.filter(
                or_(
                    func.lower(SysAuditLog.action).like(f'%{keyword}%'),
                    func.lower(SysAuditLog.username).like(f'%{keyword}%'),
                    func.lower(SysAuditLog.message).like(f'%{keyword}%'),
                )
            )

        pagination = query.order_by(SysAuditLog.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [row.to_dict() for row in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def list_user_action_logs(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        keyword = self._safe_str(request.args.get('keyword')).lower()
        action = self._safe_str(request.args.get('action')).lower()
        user_id = self._safe_str(request.args.get('user_id'))
        resource_type = self._safe_str(request.args.get('resource_type')).lower()

        query = SysAuditLog.query.filter(
            or_(
                SysAuditLog.action.like('op.%'),
                SysAuditLog.action.like('user.%'),
                SysAuditLog.action.like('role.%'),
                SysAuditLog.action.like('auth.%'),
                SysAuditLog.action.like('permission.%'),
            )
        )

        if user_id:
            query = query.filter(SysAuditLog.user_id == user_id)
        if action:
            query = query.filter(func.lower(SysAuditLog.action).like(f'%{action}%'))
        if resource_type:
            query = query.filter(func.lower(SysAuditLog.resource_type).like(f'%{resource_type}%'))
        if keyword:
            query = query.filter(
                or_(
                    func.lower(SysAuditLog.action).like(f'%{keyword}%'),
                    func.lower(SysAuditLog.username).like(f'%{keyword}%'),
                    func.lower(SysAuditLog.message).like(f'%{keyword}%'),
                    func.lower(SysAuditLog.request_path).like(f'%{keyword}%'),
                    func.lower(SysAuditLog.resource_type).like(f'%{keyword}%'),
                )
            )

        pagination = query.order_by(SysAuditLog.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [row.to_dict() for row in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })
