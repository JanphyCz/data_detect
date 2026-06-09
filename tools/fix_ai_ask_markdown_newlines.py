#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Repair historical ai_ask_results.detail_markdown rows that were flattened to a single line.

Default mode is dry-run (read-only).
Use --apply to write fixes with backup rows.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

import psycopg2
from psycopg2.extras import RealDictCursor


def load_env_file(path: str) -> Dict[str, str]:
    data: Dict[str, str] = {}
    if not os.path.exists(path):
        return data
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data


def build_conn_args(env_data: Dict[str, str], cli: argparse.Namespace) -> Dict[str, object]:
    return {
        "host": cli.host or env_data.get("DB_URL", "localhost"),
        "port": int(cli.port or env_data.get("DB_PORT", "5432")),
        "user": cli.user or env_data.get("DB_ACCOUNT", "postgres"),
        "password": cli.password or env_data.get("DB_PASSWORD", ""),
        "dbname": cli.dbname or env_data.get("DB_NAME", "data_detect"),
    }


def looks_flat_markdown(text: str, min_len: int) -> bool:
    if not text or len(text) < min_len:
        return False
    if "\n" in text:
        return False
    signals = [
        "##",
        "###",
        "|---",
        "```",
        "---",
        "1.",
        "2.",
        "3.",
    ]
    return any(s in text for s in signals)


def repair_flat_markdown(text: str) -> str:
    s = text or ""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("<br />", "\n").replace("<br/>", "\n").replace("<br>", "\n")

    # protect mermaid relation operator before table-oriented "||" split
    s = s.replace("||--", "__AIASK_MERMAID_REL__")

    # common collapsed markdown boundaries
    s = s.replace("---##", "\n\n---\n\n##")
    s = s.replace("---###", "\n\n---\n\n###")
    s = re.sub(r"(?<![\n#])(#{2,6}\s*)", r"\n\n\1", s)

    # collapsed code fences
    s = re.sub(r"(?<!\n)```([a-zA-Z0-9_+\-#.]*)", r"\n```\\1\n", s)
    s = re.sub(r"```([ \t]*)(?=[^`\n])", "```\n", s)

    # split compressed markdown tables: "...|cell||next|..." -> "...|cell|\n|next|..."
    if "|---" in s:
        s = s.replace("||", "|\n|")
        # normalize accidentally tripled separators
        s = s.replace("|\n||", "|\n|")
        s = s.replace("||\n|", "|\n|")

    # restore mermaid relation operator
    s = s.replace("__AIASK_MERMAID_REL__", "||--")

    # list boundaries (conservative)
    s = re.sub(r"([：:。；;）)])-(?=[`*A-Za-z0-9\u4e00-\u9fff])", r"\1\n- ", s)
    s = re.sub(r"(?<!\n)(\d+\.\s+\*\*)", r"\n\1", s)
    s = re.sub(r"(?<!\n)(\d+\.\s+[A-Za-z\u4e00-\u9fff])", r"\n\1", s)

    # paragraphs around quoted notes
    s = re.sub(r"(?<!\n)>", r"\n> ", s)

    # compact blank lines
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = s.strip()

    # final fence balancing
    if s.count("```") % 2 != 0:
        s += "\n```"

    return s


def make_backup_table(cur) -> None:
    cur.execute(
        """
        create table if not exists ai_ask_results_markdown_fix_backup (
            id bigserial primary key,
            result_id varchar(32) not null,
            task_id varchar(32),
            old_detail_markdown text not null,
            new_detail_markdown text not null,
            fixed_by varchar(80) not null,
            fixed_at timestamp not null default now()
        )
        """
    )


def fetch_candidates(cur, min_len: int, limit: int, from_date: Optional[str], to_date: Optional[str]) -> List[Dict]:
    where_parts = [
        "r.detail_markdown is not null",
        "length(r.detail_markdown) >= %(min_len)s",
        "position(E'\\n' in r.detail_markdown) = 0",
    ]
    params: Dict[str, object] = {"min_len": int(min_len), "limit": int(limit)}
    if from_date:
        where_parts.append("t.created_at >= %(from_date)s")
        params["from_date"] = from_date
    if to_date:
        where_parts.append("t.created_at < %(to_date)s")
        params["to_date"] = to_date

    sql = f"""
        select
            t.task_id,
            t.session_id,
            t.analysis_type,
            t.skill_code,
            t.created_at,
            r.result_id,
            r.model_name,
            r.detail_markdown
        from ai_ask_tasks t
        join ai_ask_results r on r.result_id = t.output_result_id
        where {' and '.join(where_parts)}
        order by t.created_at desc
        limit %(limit)s
    """
    cur.execute(sql, params)
    return list(cur.fetchall() or [])


def preview_text(s: str, n: int = 180) -> str:
    return (s[:n] if s else "").replace("\n", "\\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Fix flattened ai_ask markdown rows")
    ap.add_argument("--apply", action="store_true", help="Write updates to DB")
    ap.add_argument("--limit", type=int, default=500, help="Max candidates to scan")
    ap.add_argument("--min-len", type=int, default=500, help="Min detail_markdown length")
    ap.add_argument("--from-date", type=str, default="", help="Filter task created_at >= this date")
    ap.add_argument("--to-date", type=str, default="", help="Filter task created_at < this date")
    ap.add_argument("--host", type=str, default="")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--user", type=str, default="")
    ap.add_argument("--password", type=str, default="")
    ap.add_argument("--dbname", type=str, default="")
    ap.add_argument("--env-file", type=str, default=".env")
    ap.add_argument("--fixed-by", type=str, default="codex_fix_script")
    args = ap.parse_args()

    env_data = load_env_file(args.env_file)
    conn_args = build_conn_args(env_data, args)
    conn = psycopg2.connect(**conn_args)
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        rows = fetch_candidates(cur, args.min_len, args.limit, args.from_date or None, args.to_date or None)
        print(f"SCAN candidates={len(rows)}")

        to_update: List[Tuple[str, str, str, str]] = []
        for row in rows:
            rid = str(row.get("result_id") or "")
            tid = str(row.get("task_id") or "")
            old_text = str(row.get("detail_markdown") or "")
            if not looks_flat_markdown(old_text, args.min_len):
                continue
            new_text = repair_flat_markdown(old_text)
            if not new_text or new_text == old_text:
                continue
            # ensure structure improved
            if old_text.count("\n") == 0 and new_text.count("\n") == 0:
                continue
            to_update.append((rid, tid, old_text, new_text))

        print(f"PLAN fixable={len(to_update)}")
        for rid, tid, old_text, new_text in to_update[:8]:
            print(
                f"SAMPLE task={tid} result={rid} "
                f"old_len={len(old_text)} old_nl={old_text.count(chr(10))} "
                f"new_len={len(new_text)} new_nl={new_text.count(chr(10))}"
            )
            print(f"  OLD: {preview_text(old_text)}")
            print(f"  NEW: {preview_text(new_text)}")

        if not args.apply:
            conn.rollback()
            print("MODE dry-run (no changes written)")
            return 0

        if not to_update:
            conn.rollback()
            print("MODE apply but nothing to update")
            return 0

        make_backup_table(cur)
        now = dt.datetime.now()
        for rid, tid, old_text, new_text in to_update:
            cur.execute(
                """
                insert into ai_ask_results_markdown_fix_backup
                (result_id, task_id, old_detail_markdown, new_detail_markdown, fixed_by, fixed_at)
                values (%s, %s, %s, %s, %s, %s)
                """,
                (rid, tid, old_text, new_text, args.fixed_by, now),
            )
            cur.execute(
                """
                update ai_ask_results
                set detail_markdown = %s
                where result_id = %s
                """,
                (new_text, rid),
            )
        conn.commit()
        print(f"APPLY updated={len(to_update)} backup_rows={len(to_update)}")
        return 0
    except Exception as exc:
        conn.rollback()
        print(f"ERROR: {exc}")
        return 1
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
