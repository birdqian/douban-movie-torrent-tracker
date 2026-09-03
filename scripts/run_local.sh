#!/usr/bin/env bash
# 本地流水线: 豆瓣采集 -> 详情 -> 本地源解析(可达) -> 拉取 GH Actions 产物
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PY=".venv/bin/python"
LOG="data/run.log"
mkdir -p data movies/watch
# 缓存 gh token 供 launchd 环境(无交互 PATH)下 pull-gh 使用
if command -v gh >/dev/null 2>&1; then
  gh auth token > data/.gh_token 2>/dev/null || true
  chmod 600 data/.gh_token 2>/dev/null || true
fi
{
  echo "==== $(date '+%F %T') run ===="
  "$PY" -m douban_tracker run --limit 40 2>&1
  echo "---- pull gh artifacts ----"
  "$PY" -m douban_tracker pull-gh 2>&1 || echo "pull-gh failed(忽略)"
} >> "$LOG" 2>&1
echo "done"
