#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PYTHON_BIN="python3"
if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
elif [[ -n "${CONDA_PREFIX:-}" && -x "${CONDA_PREFIX}/bin/python" ]]; then
  PYTHON_BIN="${CONDA_PREFIX}/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
elif command -v conda >/dev/null 2>&1; then
  CONDA_ENV_NAME="${CONDA_DEFAULT_ENV:-base}"
  echo "Using Conda environment: ${CONDA_ENV_NAME}"
  exec conda run -n "${CONDA_ENV_NAME}" python run_prod.py
else
  echo "[ERROR] No Python interpreter found."
  echo "[HINT] Create .venv, or install python3/python, or activate a conda environment."
  exit 1
fi

echo "========================================"
echo "  数据探查系统 - 生产模式启动中..."
echo "========================================"
echo
echo "访问地址: http://localhost:16897"
echo "按 Ctrl+C 停止服务"
echo "========================================"
echo

exec "$PYTHON_BIN" run_prod.py
