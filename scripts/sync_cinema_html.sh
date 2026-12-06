#!/usr/bin/env bash
# Sync the latest successfully published GitHub Pages single-file dashboard to
# movies/watch/index.html. Works with macOS launchd; no Python or gh required.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/movies/watch/index.html"
OLD_TORRENT="$ROOT/movies/watch/torrent-index.html"
URL="https://birdqian.github.io/douban-movie-torrent-tracker/bird-cinema-offline.html"
LOG="$ROOT/data/cinema-sync.log"
mkdir -p "$ROOT/data" "$ROOT/movies/watch"
TMP="$(mktemp "$ROOT/movies/watch/.cinema-sync.XXXXXXXX")"
trap 'rm -f "$TMP"' EXIT
NOW="$(date '+%F %T')"
if ! /usr/bin/curl -fL --compressed --retry 2 --connect-timeout 10 --max-time 50 -sS -H 'Cache-Control: no-cache' "$URL" -o "$TMP"; then
  printf '%s ERROR download failed (existing index kept)\n' "$NOW" >> "$LOG"
  exit 1
fi
# Reject error/maintenance pages, remote JSON-dependent versions, and truncated output.
if [[ ! -s "$TMP" ]] || [[ $(wc -c < "$TMP") -lt 20000 ]] || \
  ! /usr/bin/grep -q 'INLINE_WEEKLY=' "$TMP" || \
  ! /usr/bin/grep -q 'INLINE_DOUBAN=' "$TMP" || \
  ! /usr/bin/grep -q '全球电影精选' "$TMP"; then
  printf '%s ERROR invalid HTML (existing index kept)\n' "$NOW" >> "$LOG"
  exit 1
fi
if [[ -f "$DEST" ]] && /usr/bin/cmp -s "$TMP" "$DEST"; then
  printf '%s OK already current\n' "$NOW" >> "$LOG"
  exit 0
fi
# First switch: preserve the previous torrent report, unless it is already a
# Bird Cinema HTML or the new torrent report already exists.
if [[ -f "$DEST" && ! -e "$OLD_TORRENT" ]] && \
  ! /usr/bin/grep -q 'INLINE_WEEKLY=' "$DEST"; then
  /bin/cp -p "$DEST" "$OLD_TORRENT"
fi
/bin/chmod 644 "$TMP"
/bin/mv -f "$TMP" "$DEST"
printf '%s OK synced %s bytes to %s\n' "$NOW" "$(wc -c < "$DEST" | tr -d ' ')" "$DEST" >> "$LOG"
echo "synced: $DEST"
