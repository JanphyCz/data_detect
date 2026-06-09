#!/usr/bin/env python3

import argparse
import pathlib
import re
import sys
from typing import Iterable, List, NamedTuple, Tuple


MOJIBAKE_CODEPOINTS = (
    0x951B,  # 锛
    0x93C2,  # 鏂
    0x9359,  # 鍙
    0x935A,  # 鍚
    0x95C2,  # 闂
    0x7F02,  # 缂
    0x9286,  # 銆
)
MOJIBAKE_CHARS = tuple(chr(cp) for cp in MOJIBAKE_CODEPOINTS)
REPLACEMENT_CHAR = "\uFFFD"
SUSPICIOUS_CLOSING_TAG = re.compile(
    r"(^|[^<])/(h[1-6]|div|span|label|button|li|ul|ol|p|td|th|tr|table|section|article|header|footer)>"
)

DEFAULT_TARGETS = (
    "static/js/**/*.js",
    "templates/**/*.md",
)


class Issue(NamedTuple):
    file: pathlib.Path
    line: int
    kind: str
    rule: str
    snippet: str


def iter_files(root: pathlib.Path, patterns: Iterable[str]) -> Iterable[pathlib.Path]:
    seen = set()
    for pat in patterns:
        for p in root.glob(pat):
            if p.is_file():
                rp = p.resolve()
                if rp not in seen:
                    seen.add(rp)
                    yield p


def check_line(line: str) -> List[Tuple[str, str]]:
    matches: List[Tuple[str, str]] = []
    marker_hits = sum(1 for c in MOJIBAKE_CHARS if c in line)
    if REPLACEMENT_CHAR in line or marker_hits >= 2:
        matches.append(("MojibakeHeuristic", f"marker_hits={marker_hits}"))
    if SUSPICIOUS_CLOSING_TAG.search(line):
        matches.append(("SuspiciousToken", "broken_closing_tag"))
    return matches


def scan_file(path: pathlib.Path) -> List[Issue]:
    issues: List[Issue] = []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:
        issues.append(Issue(path, 1, "EncodingReadError", "utf8_read", str(exc)))
        return issues

    for idx, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\n\r")
        for kind, rule in check_line(line):
            issues.append(Issue(path, idx, kind, rule, line.strip()))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Guard against mojibake/suspicious text corruption in runtime UI files."
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Project root path (default: current directory).",
    )
    parser.add_argument(
        "--target",
        action="append",
        dest="targets",
        help="Glob target(s). Can be passed multiple times. Default scans static/js and templates.",
    )
    parser.add_argument(
        "--max-print",
        type=int,
        default=200,
        help="Max issue lines to print (default: 200).",
    )
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    targets = tuple(args.targets) if args.targets else DEFAULT_TARGETS

    issues: List[Issue] = []
    for f in iter_files(root, targets):
        issues.extend(scan_file(f))

    if issues:
        print("FAILED: Potential mojibake/suspicious content detected.")
        for it in issues[: args.max_print]:
            print(
                f"[{it.kind}] {it.file.as_posix()}:{it.line} | {it.rule} | {it.snippet}"
            )
        if len(issues) > args.max_print:
            print(f"... truncated, total issues: {len(issues)}")
        return 2

    print("PASS: No obvious mojibake/suspicious content found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
