"""导出/载入 data/watchlist.json (给 GitHub Actions 与人类阅读)."""
import json
from datetime import datetime, timezone
from typing import Any

def export_watchlist(store, state_dir) -> dict[str, Any]:
    movies = store.movies(wanted_only=True)
    doc = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": len(movies),
        "movies": movies,
    }
    p = state_dir / "watchlist.json"
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return p

def load_watchlist(state_dir) -> list[dict[str, Any]]:
    p = state_dir / "watchlist.json"
    if not p.exists():
        return []
    return (json.loads(p.read_text(encoding="utf-8")) or {}).get("movies", [])
