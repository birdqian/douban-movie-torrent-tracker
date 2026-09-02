#!/usr/bin/env bash
# 本地流水线: 豆瓣采集 -> 详情 -> 本地源解析(可达) -> 拉取 GH Actions 产物
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
PY=".venv/bin/python"
LOG="data/run.log"
mkdir -p data downloads/watch
{
  echo "==== $(date '+%F %T') run ===="
  "$PY" -m douban_tracker run --limit 40 2>&1
  echo "---- pull gh artifacts ----"
  "$PY" -m douban_tracker pull-gh 2>&1 || echo "pull-gh failed(忽略)"
} >> "$LOG" 2>&1
echo "done"
