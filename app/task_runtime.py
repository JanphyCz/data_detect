import json
import os
import re
import threading


class TaskRuntimeManager:
    def __init__(self, task_log_root):
        self.task_log_root = os.path.abspath(task_log_root)
        self._task_log_lock = threading.Lock()
        self._task_stop_flags = {}
        self._task_stop_lock = threading.Lock()
        os.makedirs(self.task_log_root, exist_ok=True)

    def safe_task_log_token(self, value, default_value='unknown'):
        token = str(value or '').strip()
        if not token:
            token = default_value
        return re.sub(r'[^0-9A-Za-z_.-]+', '_', token)

    def _task_type_dir(self, task_type, create=False):
        type_dir = os.path.join(self.task_log_root, self.safe_task_log_token(task_type))
        if create:
            os.makedirs(type_dir, exist_ok=True)
        return type_dir

    def _task_log_path(self, task_type, task_id, create_dir=False):
        type_dir = self._task_type_dir(task_type, create=create_dir)
        file_name = f"{self.safe_task_log_token(task_id, 'task')}.log"
        return os.path.join(type_dir, file_name)

    def task_log_file_path(self, task_type, task_id):
        return self._task_log_path(task_type, task_id, create_dir=True)

    def read_task_log_tail(self, task_type, task_id, tail_lines=300):
        safe_tail = max(1, int(tail_lines or 300))
        log_path = self._task_log_path(task_type, task_id, create_dir=False)
        if not os.path.exists(log_path):
            return {
                'exists': False,
                'path': log_path,
                'line_count': 0,
                'tail': []
            }
        with self._task_log_lock:
            with open(log_path, 'r', encoding='utf-8', errors='replace') as fp:
                lines = fp.readlines()
        return {
            'exists': True,
            'path': log_path,
            'line_count': len(lines),
            'tail': [line.rstrip('\r\n') for line in lines[-safe_tail:]]
        }

    def log_task_stage(self, task_id, task_type, stage, message='', level='INFO', now_fn=None, warning_fn=None):
        if now_fn is None:
            raise ValueError("now_fn is required")

        timestamp = now_fn().strftime('%Y-%m-%d %H:%M:%S')
        type_text = self.safe_task_log_token(task_type)
        task_text = self.safe_task_log_token(task_id, 'task')
        stage_text = self.safe_task_log_token(stage, 'STAGE')
        msg_text = str(message or '').strip()
        line = f"[{timestamp}] [{level}] [{type_text}] [{task_text}] [{stage_text}] {msg_text}"

        print(line, flush=True)
        try:
            log_path = self.task_log_file_path(type_text, task_text)
            with self._task_log_lock:
                with open(log_path, 'a', encoding='utf-8') as fp:
                    fp.write(line + '\n')
        except Exception as exc:
            if callable(warning_fn):
                warning_fn(f"Failed writing task log for {task_id}: {exc}")

    def truncate_text_for_log(self, text_value, stringify_fn, max_len=20000):
        text = stringify_fn(text_value)
        if len(text) <= int(max_len):
            return text
        return f"{text[:int(max_len)]}...(truncated, total={len(text)} chars)"

    def safe_json_for_log(self, value, json_safe_fn, stringify_fn, max_len=20000):
        try:
            text_value = json.dumps(json_safe_fn(value), ensure_ascii=False, separators=(',', ':'))
        except Exception:
            text_value = stringify_fn(value)
        return self.truncate_text_for_log(text_value, stringify_fn=stringify_fn, max_len=max_len)

    def log_task_ai_io(
        self,
        task_id,
        task_type,
        stage,
        payload=None,
        level='INFO',
        max_len=20000,
        now_fn=None,
        warning_fn=None,
        json_safe_fn=None,
        stringify_fn=None
    ):
        if json_safe_fn is None or stringify_fn is None:
            raise ValueError("json_safe_fn and stringify_fn are required")
        message = self.safe_json_for_log(
            payload,
            json_safe_fn=json_safe_fn,
            stringify_fn=stringify_fn,
            max_len=max_len
        )
        self.log_task_stage(
            task_id,
            task_type,
            stage,
            message=message,
            level=level,
            now_fn=now_fn,
            warning_fn=warning_fn
        )

    def request_task_stop(self, task_id):
        tid = self.safe_task_log_token(task_id, 'task')
        with self._task_stop_lock:
            self._task_stop_flags[tid] = True

    def clear_task_stop(self, task_id):
        tid = self.safe_task_log_token(task_id, 'task')
        with self._task_stop_lock:
            self._task_stop_flags.pop(tid, None)

    def is_task_stop_requested(self, task_id):
        tid = self.safe_task_log_token(task_id, 'task')
        with self._task_stop_lock:
            return bool(self._task_stop_flags.get(tid))
