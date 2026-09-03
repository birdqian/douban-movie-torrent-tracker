#!/usr/bin/env bash
# 本地流水线: 同步云端 -> 豆瓣采集 -> 详情 -> 本地源解析 -> 拉取 GH Actions 产物
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PY=".venv/bin/python"
LOG="data/run.log"
REPO="birdqian/douban-movie-torrent-tracker"
mkdir -p data movies/watch
# 缓存 gh token 供 launchd 环境(无交互)使用
if command -v gh >/dev/null 2>&1 && gh auth token >/dev/null 2>&1; then
  gh auth token > data/.gh_token 2>/dev/null || true
  chmod 600 data/.gh_token 2>/dev/null || true
fi
{
  echo "==== $(date '+%F %T') run ===="
  # 同步云端 main(代码+watchlist), 失败不阻塞
  if [ -s data/.gh_token ]; then
    TOKEN=$(cat data/.gh_token)
    for i in 1 2 3; do
      git -c credential.helper= -c http.version=HTTP/1.1 pull --rebase --quiet \
        "https://x-access-token:${TOKEN}@github.com/${REPO}.git" main 2>&1 | head -3 && break \
        || { echo "(git pull retry $i)"; sleep 4; }
    done || echo "(git pull skipped)"
    "$PY" -m douban_tracker seed 2>&1 | tail -1
  fi
  "$PY" -m douban_tracker run --limit 40 2>&1
  echo "---- pull gh artifacts ----"
  "$PY" -m douban_tracker pull-gh 2>&1 || echo "pull-gh failed(忽略)"
  "$PY" -m douban_tracker report 2>&1 | tail -1 || echo "report failed(忽略)"
} >> "$LOG" 2>&1
echo "done"
