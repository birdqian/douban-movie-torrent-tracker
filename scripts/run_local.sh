#!/usr/bin/env bash
# 本地流水线: 同步云端(git->tarball兜底) -> 豆瓣采集 -> 解析 -> 拉取产物 -> 报告
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PY=".venv/bin/python"
LOG="data/run.log"
REPO="birdqian/douban-movie-torrent-tracker"
mkdir -p data movies/watch
if command -v gh >/dev/null 2>&1 && gh auth token >/dev/null 2>&1; then
  gh auth token > data/.gh_token 2>/dev/null || true
  chmod 600 data/.gh_token 2>/dev/null || true
fi

sync_code() {
  local TOKEN
  TOKEN=$(cat data/.gh_token 2>/dev/null || true)
  if [ -n "$TOKEN" ]; then
    for i in 1 2 3; do
      git -c credential.helper= -c http.version=HTTP/1.1 pull --rebase --autostash --quiet \
        "https://x-access-token:${TOKEN}@github.com/${REPO}.git" main >/dev/null 2>&1 && return 0
      sleep 5
    done
  fi
  # 兜底: api.github.com 走 tarball(不被墙), gh 已认证
  command -v gh >/dev/null 2>&1 || return 1
  local TMP
  TMP=$(mktemp -d) || return 1
  if gh api "repos/${REPO}/tarball/main" > "$TMP/src.tar.gz" 2>/dev/null; then
    tar -xzf "$TMP/src.tar.gz" -C "$TMP" --strip-components=1 2>/dev/null \
      && rsync -a --delete --exclude .git --exclude .venv --exclude data --exclude movies "$TMP"/ ./ \
      && rm -rf "$TMP" && return 0
  fi
  rm -rf "$TMP"
  return 1
}

{
  echo "==== $(date '+%F %T') run ===="
  if sync_code; then
    "$PY" -m douban_tracker seed 2>&1 | tail -1
  else
    echo "(code sync skipped)"
  fi
  "$PY" -m douban_tracker run --limit 40 2>&1
  echo "---- pull gh artifacts ----"
  "$PY" -m douban_tracker pull-gh 2>&1 || echo "pull-gh failed(忽略)"
  # 原有 Torrent 片单另存为 torrent-index.html，保留全部磁力与筛选功能。
  "$PY" -m douban_tracker report --out movies/watch/torrent-index.html 2>&1 | tail -1 || echo "torrent report failed(忽略)"
  # 以已成功部署的 GitHub Pages 单文件版本为准；网络失败保持旧 index.html。
  /bin/bash scripts/sync_cinema_html.sh 2>&1 || echo "cinema sync failed (old index preserved)"
} >> "$LOG" 2>&1
# 成功标记: 供看门狗判断"是否超时未跑", 触发错过补跑
touch data/.last_run_ok
echo "done"
