#!/usr/bin/env bash
# Sync the latest successfully published GitHub Pages single-file dashboard to
# movies/watch/index.html. Works with macOS launchd; no Python or gh required.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/movies/watch/index.html"
OLD_TORRENT="$ROOT/movies/watch/torrent-index.html"
URL="https://birdqian.github.io/douban-movie-torrent-tracker/bird-cinema-offline.html"
FALLBACK="https://raw.githubusercontent.com/birdqian/douban-movie-torrent-tracker/main/docs/bird-cinema-offline.html"
LOG="$ROOT/data/cinema-sync.log"
mkdir -p "$ROOT/data" "$ROOT/movies/watch"
TMP="$(mktemp "$ROOT/movies/watch/.cinema-sync.XXXXXXXX")"
trap 'rm -f "$TMP"' EXIT
NOW="$(date '+%F %T')"
download() {
  /usr/bin/curl -fL --compressed --retry 1 --connect-timeout 8 --max-time 35 -sS \
    -H 'Cache-Control: no-cache' "$1" -o "$TMP"
}
valid() {
  [[ -s "$TMP" ]] && [[ $(wc -c < "$TMP") -ge 20000 ]] \
    && /usr/bin/grep -q 'INLINE_WEEKLY=' "$TMP" \
    && /usr/bin/grep -q 'INLINE_DOUBAN=' "$TMP" \
    && /usr/bin/grep -q '全球电影精选' "$TMP"
}
if ! download "$URL" || ! valid; then
  printf '%s WARN Pages inaccessible/invalid; trying GitHub raw fallback\n' "$NOW" >> "$LOG"
  if ! download "$FALLBACK" || ! valid; then
    printf '%s ERROR all sources failed (existing index kept)\n' "$NOW" >> "$LOG"
    echo "ERROR: unable to download a valid cinema page; see $LOG" >&2
    exit 1
  fi
fi
# Both sources have been checked for embedded movie data and expected page signature.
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
