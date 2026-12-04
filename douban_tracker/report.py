"""生成 torrent 清单 HTML 报告 (单文件, 离线可用, 深色影院风).
数据源: 本地 SQLite 中已有 torrent 记录的电影 ∪ torrents 分支 manifest(gh_manifest.json)."""
import html
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("dmt.report")


def gather_movies(cfg, store) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}

    def put(mid: str, rec: dict[str, Any]):
        cur = rows.get(mid)
        if not cur:
            rows[mid] = rec
            return
        # 合并: 保留信息更全的一条, 缺字段互相补
        for k, v in rec.items():
            if v and not cur.get(k):
                cur[k] = v
        if rec.get("magnet") and not cur.get("magnet"):
            cur["magnet"] = rec["magnet"]

    # 1) 云端 manifest(最全)
    mp = cfg.state_dir() / "gh_manifest.json"
    if mp.exists():
        try:
            doc = json.loads(mp.read_text(encoding="utf-8"))
            for it in doc.get("items") or []:
                t = it.get("torrent") or {}
                put(str(it.get("douban_id")), {
                    "douban_id": str(it.get("douban_id")),
                    "zh": it.get("zh_title") or "",
                    "en": it.get("en_title") or "",
                    "year": it.get("year"),
                    "rating": it.get("rating"),
                    "region": "",
                    "quality": (t.get("quality") or "").lower(),
                    "kind": t.get("kind") or "",
                    "size_mb": t.get("size_mb") or 0,
                    "seeds": t.get("seeds") or 0,
                    "source": t.get("source") or "",
                    "magnet": t.get("magnet") or "",
                    "file": Path(t.get("file") or "").name,
                })
        except Exception as e:
            log.warning("manifest parse fail: %s", e)

    # 2) 本地库(补地区/豆瓣链接/本地匹配)
    region_map: dict[str, str] = {}
    try:
        for m in store.movies(wanted_only=True):
            region_map[str(m["douban_id"])] = m.get("region") or ""
    except Exception as e:
        log.warning("region map fail: %s", e)
    for mid, rec in rows.items():
        if not rec.get("region"):
            rec["region"] = region_map.get(mid, "")
    try:
        for m in store.movies(wanted_only=True, with_torrent=True):
            t = m.get("torrent") or {}
            put(str(m["douban_id"]), {
                "douban_id": str(m["douban_id"]),
                "zh": m.get("zh_title") or "",
                "en": m.get("en_title") or "",
                "year": m.get("year"),
                "rating": m.get("rating"),
                "region": m.get("region") or "",
                "quality": (t.get("quality") or "").lower(),
                "kind": t.get("kind") or "",
                "size_mb": t.get("size_mb") or 0,
                "seeds": t.get("seeds") or 0,
                "source": t.get("source") or "",
                "magnet": t.get("magnet") or "",
                "file": Path(t.get("file") or "").name,
            })
    except Exception as e:
        log.warning("local db read fail: %s", e)

    out = list(rows.values())
    out.sort(key=lambda r: (-(r.get("rating") or 0), -(r.get("year") or 0)))
    return out


def _q_tier(q: str) -> int:
    try:
        return int(q.replace("p", "")) if q else 0
    except ValueError:
        return 0


def generate_report(cfg, store, out_path: Path) -> Path:
    movies = gather_movies(cfg, store)
    for m in movies:
        m["tier"] = _q_tier(m.get("quality") or "")
    payload = json.dumps(movies, ensure_ascii=False).replace("</", "<\\/")
    tpl = (Path(__file__).parent / "report_template.html").read_text(encoding="utf-8")
    n4k = sum(1 for m in movies if m["tier"] >= 2160)
    n1080 = sum(1 for m in movies if m["tier"] == 1080)
    weekly_dir = Path(__file__).resolve().parent.parent / "weekly"
    editions = []
    for path in sorted(weekly_dir.glob("*.json"), reverse=True):
        try:
            editions.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as e:
            log.warning("weekly edition read fail %s: %s", path, e)
    editions.sort(key=lambda issue: (issue.get("kind") != "collection", issue.get("date", "")), reverse=True)
    weekly_payload = json.dumps(editions, ensure_ascii=False).replace("</", "<\\/")
    page = (tpl
            .replace("__DATA__", payload)
            .replace("__WEEKLY__", weekly_payload)
            .replace("__GENERATED__", datetime.now().strftime("%Y-%m-%d %H:%M"))
            .replace("__TOTAL__", str(len(movies)))
            .replace("__N4K__", str(n4k))
            .replace("__N1080__", str(n1080)))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    return out_path
