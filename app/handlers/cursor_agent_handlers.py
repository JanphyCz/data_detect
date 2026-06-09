import queue
import threading

from flask import Response, current_app, g, jsonify, request, stream_with_context

from app.cursor_output_sanitizer import build_security_policy_summary
from app.cursor_sdk_bridge import CursorSdkBridge, sdk_available
from app.models import (
    CursorAgentMessage,
    CursorAgentRun,
    CursorAgentSession,
    beijing_now,
    db,
)


class CursorAgentHandler:
    def __init__(self, *, generate_id_fn, safe_str_fn, json_dumps_fn, app_logger):
        self._generate_id = generate_id_fn
        self._safe_str = safe_str_fn
        self._json_dumps = json_dumps_fn
        self._logger = app_logger
        self._bridge = None

    def _cfg(self):
        return current_app.config if current_app else {}

    def _bridge_client(self) -> CursorSdkBridge:
        if self._bridge is None:
            self._bridge = CursorSdkBridge(app_config=self._cfg(), app_logger=self._logger)
        return self._bridge

    def ensure_schema(self):
        CursorAgentSession.__table__.create(bind=db.engine, checkfirst=True)
        CursorAgentMessage.__table__.create(bind=db.engine, checkfirst=True)
        CursorAgentRun.__table__.create(bind=db.engine, checkfirst=True)

    def _current_user_id(self):
        return self._safe_str(getattr(g, 'user_id', '')) or 'anonymous'

    def _sse_event(self, event_name, data_obj):
        payload = self._json_dumps(data_obj if isinstance(data_obj, dict) else {'data': data_obj}, ensure_ascii=False)
        return f"event: {self._safe_str(event_name) or 'message'}\ndata: {payload}\n\n"

    def get_config(self):
        self.ensure_schema()
        cfg = self._cfg()
        bridge = self._bridge_client()
        enabled = bridge.is_enabled()
        repo_url = self._safe_str(cfg.get('CURSOR_AGENT_REPO_URL'))
        repo_branch = self._safe_str(cfg.get('CURSOR_AGENT_REPO_BRANCH') or 'main')
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'enabled': enabled,
                'sdk_available': sdk_available(),
                'repo_url': repo_url,
                'repo_branch': repo_branch,
                'repo_display': f'{repo_url} @ {repo_branch}' if repo_url else '',
                'model': self._safe_str(cfg.get('CURSOR_AGENT_MODEL') or 'composer-2.5'),
                'security_policy': build_security_policy_summary(),
            },
        })

    def list_sessions(self):
        self.ensure_schema()
        user_id = self._current_user_id()
        page = max(1, request.args.get('page', 1, type=int))
        per_page = max(1, min(request.args.get('per_page', 20, type=int), 100))
        q = CursorAgentSession.query.filter_by(creator=user_id).order_by(
            CursorAgentSession.updated_at.desc(),
            CursorAgentSession.id.desc(),
        )
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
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

    def create_session(self):
        self.ensure_schema()
        user_id = self._current_user_id()
        payload = request.get_json(silent=True) or {}
        name = self._safe_str(payload.get('session_name')).strip() or 'Agent 会话'
        cfg = self._cfg()
        row = CursorAgentSession(
            session_id=self._generate_id('CAS'),
            session_name=name[:200],
            repo_url=self._safe_str(cfg.get('CURSOR_AGENT_REPO_URL')),
            repo_branch=self._safe_str(cfg.get('CURSOR_AGENT_REPO_BRANCH') or 'main'),
            status='ACTIVE',
            creator=user_id,
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': row.to_dict()})

    def _get_session(self, session_id, user_id=None):
        uid = user_id or self._current_user_id()
        return CursorAgentSession.query.filter_by(session_id=session_id, creator=uid).first()

    def get_session_detail(self, session_id):
        self.ensure_schema()
        row = self._get_session(session_id)
        if not row:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404
        messages = (
            CursorAgentMessage.query.filter_by(session_id=session_id)
            .order_by(CursorAgentMessage.created_at.asc(), CursorAgentMessage.id.asc())
            .all()
        )
        runs = (
            CursorAgentRun.query.filter_by(session_id=session_id)
            .order_by(CursorAgentRun.created_at.desc(), CursorAgentRun.id.desc())
            .limit(20)
            .all()
        )
        data = row.to_dict()
        data['messages'] = [m.to_dict() for m in messages]
        data['runs'] = [r.to_dict() for r in runs]
        return jsonify({'code': 200, 'message': 'success', 'data': data})

    def rename_session(self, session_id):
        self.ensure_schema()
        row = self._get_session(session_id)
        if not row:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404
        payload = request.get_json(silent=True) or {}
        name = self._safe_str(payload.get('session_name')).strip()
        if not name:
            return jsonify({'code': 400, 'message': 'session_name is required'}), 400
        row.session_name = name[:200]
        row.updated_at = beijing_now()
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': row.to_dict()})

    def delete_session(self, session_id):
        self.ensure_schema()
        row = self._get_session(session_id)
        if not row:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404
        CursorAgentMessage.query.filter_by(session_id=session_id).delete(synchronize_session=False)
        CursorAgentRun.query.filter_by(session_id=session_id).delete(synchronize_session=False)
        db.session.delete(row)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'deleted'})

    def get_run_detail(self, run_id):
        self.ensure_schema()
        row = CursorAgentRun.query.filter_by(run_id=run_id).first()
        if not row:
            return jsonify({'code': 404, 'message': 'Run not found'}), 404
        session = self._get_session(row.session_id)
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404
        return jsonify({'code': 200, 'message': 'success', 'data': row.to_dict()})

    def cancel_run(self, run_id):
        self.ensure_schema()
        row = CursorAgentRun.query.filter_by(run_id=run_id).first()
        if not row:
            return jsonify({'code': 404, 'message': 'Run not found'}), 404
        session = self._get_session(row.session_id)
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404
        if row.status not in ('PENDING', 'RUNNING'):
            return jsonify({'code': 400, 'message': 'Run is not active'}), 400
        self._bridge_client().mark_cancel(run_id)
        row.status = 'CANCELLED'
        row.ended_at = beijing_now()
        db.session.commit()
        return jsonify({'code': 200, 'message': 'cancel requested', 'data': row.to_dict()})

    def stream_message(self, session_id):
        self.ensure_schema()
        bridge = self._bridge_client()
        if not bridge.is_enabled():
            return jsonify({'code': 503, 'message': 'Cursor Agent is not enabled or configured'}), 503

        session = self._get_session(session_id)
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        active = (
            CursorAgentRun.query.filter_by(session_id=session_id, status='RUNNING').first()
        )
        if active:
            return jsonify({'code': 409, 'message': 'Another run is in progress'}), 409

        payload = request.get_json(silent=True) or {}
        content = self._safe_str(payload.get('content')).strip()
        if not content:
            return jsonify({'code': 400, 'message': 'content is required'}), 400

        user_id = self._current_user_id()
        user_message = CursorAgentMessage(
            message_id=self._generate_id('CAM'),
            session_id=session_id,
            role='USER',
            content_text=content,
            content_json=self._json_dumps({'text': content}, ensure_ascii=False),
            status='SENT',
            creator=user_id,
        )
        run_row = CursorAgentRun(
            run_id=self._generate_id('CAR'),
            session_id=session_id,
            status='RUNNING',
            prompt_text=content,
            started_at=beijing_now(),
        )
        db.session.add(user_message)
        db.session.add(run_row)
        session.last_message_at = beijing_now()
        session.updated_at = beijing_now()
        session.last_run_status = 'RUNNING'
        db.session.commit()

        session_id_value = session_id
        run_id_value = run_row.run_id
        message_id_value = user_message.message_id
        cursor_agent_id_value = self._safe_str(session.cursor_agent_id)
        content_value = content
        stream_queue: queue.Queue = queue.Queue()

        def _worker():
            app = current_app._get_current_object()
            with app.app_context():
                def on_event(event_name, data):
                    stream_queue.put({'type': 'event', 'event': event_name, 'data': data})

                try:
                    result = bridge.execute_run(
                        session_id=session_id_value,
                        user_prompt=content_value,
                        cursor_agent_id=cursor_agent_id_value or None,
                        run_id=run_id_value,
                        on_event=on_event,
                    )
                    stream_queue.put({'type': 'result', 'payload': result})
                except Exception as err:
                    stream_queue.put({'type': 'error', 'error': self._safe_str(err)[:2000]})
                finally:
                    stream_queue.put({'type': '__end__'})

        threading.Thread(target=_worker, daemon=True).start()

        def _generate():
            yield self._sse_event('start', {
                'session_id': session_id_value,
                'message_id': message_id_value,
                'run_id': run_id_value,
            })
            final_payload = None
            while True:
                item = stream_queue.get()
                item_type = self._safe_str((item or {}).get('type'))
                if item_type == 'event':
                    yield self._sse_event(item.get('event'), item.get('data') or {})
                    continue
                if item_type == 'result':
                    final_payload = item.get('payload') if isinstance(item.get('payload'), dict) else {}
                    continue
                if item_type == 'error':
                    yield self._sse_event('error', {'message': self._safe_str(item.get('error'))})
                    continue
                if item_type == '__end__':
                    break

            status = 'ERROR'
            result_text = ''
            error_message = ''
            security = {}
            pr_url = ''
            cursor_run_id = ''
            cursor_agent_id = ''
            duration_ms = 0
            events = []

            if isinstance(final_payload, dict):
                status = self._safe_str(final_payload.get('status')).upper() or 'ERROR'
                result_text = self._safe_str(final_payload.get('result_text'))
                error_message = self._safe_str(final_payload.get('error_message'))
                security = final_payload.get('security') if isinstance(final_payload.get('security'), dict) else {}
                pr_url = self._safe_str(final_payload.get('pr_url'))
                cursor_run_id = self._safe_str(final_payload.get('cursor_run_id'))
                cursor_agent_id = self._safe_str(final_payload.get('cursor_agent_id'))
                duration_ms = int(final_payload.get('duration_ms') or 0)
                events = final_payload.get('events') if isinstance(final_payload.get('events'), list) else []

            try:
                sess = CursorAgentSession.query.filter_by(session_id=session_id_value).first()
                run_db = CursorAgentRun.query.filter_by(run_id=run_id_value).first()
                if run_db:
                    run_db.status = status if status in ('FINISHED', 'ERROR', 'CANCELLED') else 'ERROR'
                    run_db.cursor_run_id = cursor_run_id or run_db.cursor_run_id
                    run_db.cursor_agent_id = cursor_agent_id or run_db.cursor_agent_id
                    run_db.result_text = result_text
                    run_db.error_message = error_message
                    run_db.pr_url = pr_url or None
                    run_db.security_json = self._json_dumps(security, ensure_ascii=False)
                    run_db.events_json = self._json_dumps(events[-200:], ensure_ascii=False)
                    run_db.ended_at = beijing_now()
                    run_db.duration_ms = duration_ms
                if sess and cursor_agent_id:
                    sess.cursor_agent_id = cursor_agent_id
                    sess.last_run_status = status
                    sess.updated_at = beijing_now()
                assistant = CursorAgentMessage(
                    message_id=self._generate_id('CAM'),
                    session_id=session_id_value,
                    role='ASSISTANT',
                    content_text=result_text,
                    content_json=self._json_dumps({
                        'text': result_text,
                        'security': security,
                        'redaction_applied': bool((security or {}).get('redaction_count')),
                    }, ensure_ascii=False),
                    cursor_run_id=cursor_run_id or None,
                    status='DONE' if status == 'FINISHED' else status,
                    creator=user_id,
                )
                db.session.add(assistant)
                db.session.commit()
            except Exception as persist_err:
                db.session.rollback()
                self._logger.warning('cursor agent persist failed: %s', persist_err)

            yield self._sse_event('done', {
                'status': status,
                'run_id': run_id_value,
                'result_text': result_text,
                'pr_url': pr_url,
                'cursor_run_id': cursor_run_id,
                'cursor_agent_id': cursor_agent_id,
                'security': security,
                'error_message': error_message,
            })

        return Response(
            stream_with_context(_generate()),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
            },
        )
