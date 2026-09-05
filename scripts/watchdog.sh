#!/usr/bin/env bash
# 看门狗: run_local 超过 25 小时未成功(以 data/.last_run_ok 为准)则立即补跑.
# 覆盖主任务(每天12:30)因睡眠/关机错过窗口的情况. 由独立 LaunchAgent 每 30 分钟唤醒检查.
set -u
BASE="/Users/qianyifeng/douban-movie-torrent-tracker"
MARK="$BASE/data/.last_run_ok"
WL="$BASE/data/watchdog.log"
[ -f "$MARK" ] || { echo "[watchdog] $(date '+%F %T') 无标记文件, 创建并跳过本轮" >> "$WL"; touch "$MARK"; exit 0; }
LAST=$(stat -f %m "$MARK" 2>/dev/null || echo 0)
NOW=$(date +%s)
if [ $((NOW - LAST)) -lt 90000 ]; then exit 0; fi
pgrep -f "scripts/run_local.sh" >/dev/null && exit 0
if [ "${WATCHDOG_DRY:-0}" = "1" ]; then echo "[watchdog] dry: 已过期, 本将触发补跑" >> "$WL"; exit 0; fi
echo "[watchdog] $(date '+%F %T') 超25h未成功运行, 触发补跑" >> "$WL"
exec bash "$BASE/scripts/run_local.sh" >> "$WL" 2>&1
