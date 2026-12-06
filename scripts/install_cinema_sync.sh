#!/usr/bin/env bash
# Install lightweight cinema sync without modifying the existing torrent launchd job.
set -euo pipefail
BASE="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.dmt.cinema-sync.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$BASE/data" "$BASE/movies/watch"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.dmt.cinema-sync</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$BASE/scripts/sync_cinema_html.sh</string>
  </array>
  <key>StartInterval</key><integer>900</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$BASE/data/cinema-launchd.out.log</string>
  <key>StandardErrorPath</key><string>$BASE/data/cinema-launchd.err.log</string>
</dict>
</plist>
EOF
launchctl bootout "gui/$(id -u)/com.dmt.cinema-sync" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl kickstart -k "gui/$(id -u)/com.dmt.cinema-sync"
echo "installed: $PLIST"
echo "website: file://$BASE/movies/watch/index.html"
