"""SQLite 状态库: 电影与 torrent 记录."""
import json, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS movies (
  douban_id TEXT PRIMARY KEY,
  zh_title TEXT,
  en_title TEXT,              -- 拉丁/英文原名（可搜索）
  original_script TEXT,       -- 原标题原文（韩文等）
  year INTEGER,
  rating REAL,
  region TEXT,
  regions TEXT,
  directors TEXT,
  types TEXT,
  subtype TEXT,
  douban_url TEXT,
  wanted INTEGER DEFAULT 1,
  needs_title INTEGER DEFAULT 0,
  first_seen TEXT,
  last_seen TEXT,
  torrent_json TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  started_at TEXT,
  finished_at TEXT,
  kind TEXT,
  summary TEXT
);
"""

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        # 迁移: 老库补 subtype 列
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(movies)")}
        if "subtype" not in cols:
            self.conn.execute("ALTER TABLE movies ADD COLUMN subtype TEXT")
        self.conn.commit()

    def upsert_movie(self, m: dict[str, Any]) -> bool:
        """返回 True 表示新电影."""
        cur = self.conn.execute("SELECT douban_id, first_seen FROM movies WHERE douban_id=?", (m["douban_id"],))
        row = cur.fetchone()
        is_new = row is None
        first = row["first_seen"] if row else now_iso()
        self.conn.execute(
            """INSERT INTO movies (douban_id, zh_title, en_title, original_script, year, rating,
                region, regions, directors, types, subtype, douban_url, wanted, needs_title, first_seen, last_seen, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(douban_id) DO UPDATE SET
                 zh_title=excluded.zh_title, en_title=excluded.en_title,
                 original_script=excluded.original_script, year=excluded.year, rating=excluded.rating,
                 region=excluded.region, regions=excluded.regions, directors=excluded.directors,
                 types=excluded.types, subtype=excluded.subtype, douban_url=excluded.douban_url,
                 needs_title=excluded.needs_title, wanted=excluded.wanted,
                 last_seen=excluded.last_seen, updated_at=excluded.updated_at""",
            (m["douban_id"], m.get("zh_title"), m.get("en_title"), m.get("original_script"),
             m.get("year"), m.get("rating"), m.get("region"), json.dumps(m.get("regions") or [], ensure_ascii=False),
             json.dumps(m.get("directors") or [], ensure_ascii=False), json.dumps(m.get("types") or [], ensure_ascii=False),
             m.get("subtype"), m.get("douban_url"), 1 if m.get("wanted", True) else 0,
             1 if m.get("needs_title") else 0, first, now_iso(), now_iso()))
        self.conn.commit()
        return is_new

    def set_needs_title(self, douban_id: str):
        self.conn.execute("UPDATE movies SET needs_title=1, updated_at=? WHERE douban_id=?",
                          (now_iso(), douban_id))
        self.conn.commit()

    def set_en_title(self, douban_id: str, en_title: str):
        self.conn.execute("UPDATE movies SET en_title=?, needs_title=0, updated_at=? WHERE douban_id=?",
                          (en_title, now_iso(), douban_id))
        self.conn.commit()

    def set_torrent(self, douban_id: str, torrent: dict[str, Any]):
        self.conn.execute("UPDATE movies SET torrent_json=?, updated_at=? WHERE douban_id=?",
                          (json.dumps(torrent, ensure_ascii=False), now_iso(), douban_id))
        self.conn.commit()

    def movies(self, *, wanted_only: bool = True, with_torrent: bool | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM movies"
        conds, args = [], []
        if wanted_only:
            conds.append("wanted=1")
        if with_torrent is True:
            conds.append("torrent_json IS NOT NULL")
        elif with_torrent is False:
            conds.append("torrent_json IS NULL")
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY rating DESC, year DESC"
        rows = [dict(r) for r in self.conn.execute(sql).fetchall()]
        for r in rows:
            for k in ("regions", "directors", "types"):
                try:
                    r[k] = json.loads(r[k] or "[]")
                except Exception:
                    r[k] = []
            try:
                r["torrent"] = json.loads(r["torrent_json"]) if r.get("torrent_json") else None
            except Exception:
                r["torrent"] = None
        return rows

    def log_run(self, run_id: str, kind: str, summary: dict[str, Any]):
        self.conn.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)",
                          (run_id, now_iso(), now_iso(), kind, json.dumps(summary, ensure_ascii=False)))
        self.conn.commit()

    def close(self):
        self.conn.close()
