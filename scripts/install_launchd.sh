#!/usr/bin/env bash
# 安装 macOS launchd 定时任务: 每 6 小时运行一次本地流水线
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
INTERVAL="${1:-21600}"   # seconds, 默认 21600 = 6h
PLIST="$HOME/Library/LaunchAgents/com.dmt.movie-tracker.plist"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.dmt.movie-tracker</string>
  <key>ProgramArguments</key>
  <array><string>$HERE/scripts/run_local.sh</string></array>
  <key>StartInterval</key><integer>$INTERVAL</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HERE/data/launchd.out.log</string>
  <key>StandardErrorPath</key><string>$HERE/data/launchd.err.log</string>
</dict>
</plist>
EOF
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "installed: $PLIST (interval ${INTERVAL}s)"
