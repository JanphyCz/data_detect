#!/usr/bin/env bash
set -Eeuo pipefail

# =====================================================
# 手动修改区（执行前必须检查）
# =====================================================
PROJECT_DIR="/home/02_DataDetection"
ZIP_PATH="/opt/uploads/02_DataDetection_V0416.1.zip"
TMP_DIR="/home/new_release"
RSYNC_DELETE=false
# =====================================================

log() {
  printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$*"
}

fatal() {
  printf '[%s] ERROR: %s\n' "$(date '+%H:%M:%S')" "$*" >&2
  exit 1
}

command -v unzip >/dev/null 2>&1 || fatal "unzip 未安装"
command -v rsync >/dev/null 2>&1 || fatal "rsync 未安装"
command -v docker >/dev/null 2>&1 || fatal "docker 未安装"

if [[ ! -f "$ZIP_PATH" ]]; then
  fatal "未找到更新包: $ZIP_PATH"
fi

if [[ ! -d "$PROJECT_DIR" ]]; then
  fatal "未找到项目目录: $PROJECT_DIR"
fi

log "项目目录: $PROJECT_DIR"
log "更新包: $ZIP_PATH"
log "临时目录: $TMP_DIR"

rm -rf "$TMP_DIR"
mkdir -p "$TMP_DIR"
unzip -oq "$ZIP_PATH" -d "$TMP_DIR"

SRC_DIR=""
if [[ -f "$TMP_DIR/docker-compose.yml" && -d "$TMP_DIR/app" && -d "$TMP_DIR/static" ]]; then
  SRC_DIR="$TMP_DIR"
elif [[ -f "$TMP_DIR/02_DataDetection/docker-compose.yml" && -d "$TMP_DIR/02_DataDetection/app" && -d "$TMP_DIR/02_DataDetection/static" ]]; then
  SRC_DIR="$TMP_DIR/02_DataDetection"
else
  log "未自动识别到项目根目录，当前可见的 docker-compose.yml："
  find "$TMP_DIR" -maxdepth 4 -type f -name docker-compose.yml || true
  fatal "请检查 zip 解压目录层级"
fi

log "识别到源码目录: $SRC_DIR"

# 覆盖代码，保留线上配置和运行数据目录
# NOTE:
# - Many upgrade zips are incremental and may not include all project files.
# - Keep delete OFF by default to avoid accidental file loss.
RSYNC_ARGS=(-av)
if [[ "${RSYNC_DELETE,,}" == "true" || "${RSYNC_DELETE}" == "1" ]]; then
  RSYNC_ARGS+=(--delete)
  log "RSYNC delete mode: ON"
else
  log "RSYNC delete mode: OFF (safe default for incremental zip)"
fi

rsync "${RSYNC_ARGS[@]}" \
  --exclude ".env" \
  --exclude "uploads/" \
  --exclude "TaskLog/" \
  --exclude "upgrade_from_zip.sh" \
  --exclude "tools/check_mojibake_guard.py" \
  "$SRC_DIR"/ "$PROJECT_DIR"/

cd "$PROJECT_DIR"

# Some release zips do not include deployment-maintenance scripts.
# Recreate the text guard locally so deploy.sh can keep using it.
ensure_text_guard_script() {
  if [[ -f tools/check_mojibake_guard.py ]]; then
    return 0
  fi

  mkdir -p tools
  cat > tools/check_mojibake_guard.py <<'PY'
#!/usr/bin/env python3

import argparse
import pathlib
import re
import sys


MOJIBAKE_CODEPOINTS = (
    0x951B,
    0x93C2,
    0x9359,
    0x935A,
    0x95C2,
    0x7F02,
    0x9286,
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


def iter_files(root, patterns):
    seen = set()
    for pat in patterns:
        for p in root.glob(pat):
            if p.is_file():
                rp = p.resolve()
                if rp not in seen:
                    seen.add(rp)
                    yield p


def check_line(line):
    matches = []
    marker_hits = sum(1 for c in MOJIBAKE_CHARS if c in line)
    if REPLACEMENT_CHAR in line or marker_hits >= 2:
        matches.append(("MojibakeHeuristic", "marker_hits={}".format(marker_hits)))
    if SUSPICIOUS_CLOSING_TAG.search(line):
        matches.append(("SuspiciousToken", "broken_closing_tag"))
    return matches


def scan_file(path):
    issues = []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:
        issues.append((path, 1, "EncodingReadError", "utf8_read", str(exc)))
        return issues

    for idx, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\n\r")
        for kind, rule in check_line(line):
            issues.append((path, idx, kind, rule, line.strip()))
    return issues


def main():
    parser = argparse.ArgumentParser(
        description="Guard against mojibake/suspicious text corruption in runtime UI files."
    )
    parser.add_argument("--root", default=".", help="Project root path.")
    parser.add_argument(
        "--target",
        action="append",
        dest="targets",
        help="Glob target(s). Can be passed multiple times.",
    )
    parser.add_argument(
        "--max-print",
        type=int,
        default=200,
        help="Max issue lines to print.",
    )
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    targets = tuple(args.targets) if args.targets else DEFAULT_TARGETS

    issues = []
    for f in iter_files(root, targets):
        issues.extend(scan_file(f))

    if issues:
        print("FAILED: Potential mojibake/suspicious content detected.")
        for it in issues[: args.max_print]:
            print("[{}] {}:{} | {} | {}".format(
                it[2], it[0].as_posix(), it[1], it[3], it[4]
            ))
        if len(issues) > args.max_print:
            print("... truncated, total issues: {}".format(len(issues)))
        return 2

    print("PASS: No obvious mojibake/suspicious content found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
PY
  chmod +x tools/check_mojibake_guard.py
}

ensure_text_guard_script

# Hard gate before deploy: block if mojibake/syntax checks fail.
run_text_guard() {
  local pybin=""
  if command -v python3 >/dev/null 2>&1; then
    if python3 - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 6) else 1)
PY
    then
      pybin="python3"
    fi
  fi

  if [[ -z "$pybin" ]] && command -v python >/dev/null 2>&1; then
    if python - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 6) else 1)
PY
    then
      pybin="python"
    fi
  fi

  if [[ -z "$pybin" ]]; then
    fatal "Python >= 3.6 is required for text guard: tools/check_mojibake_guard.py"
  fi

  "$pybin" tools/check_mojibake_guard.py --root .
}

run_js_syntax_guard() {
  if ! command -v node >/dev/null 2>&1; then
    fatal "Node.js is required for JS syntax gate (node --check static/js/app.js)."
  fi
  node --check static/js/app.js
}

log "Running pre-upgrade guards (mojibake + JS syntax)..."
run_text_guard
run_js_syntax_guard
log "Pre-upgrade guards passed."


log "执行部署脚本..."
chmod +x deploy.sh
./deploy.sh

log "升级完成，进行基础检查...."
docker compose ps
docker logs --tail 80 data_detection_app || true
docker logs --tail 80 data_detection_postgres || true

if command -v curl >/dev/null 2>&1; then
  curl -I "http://127.0.0.1:16897/" || true
fi

log "Done."
