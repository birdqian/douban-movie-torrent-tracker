"""维基百科 zh->en 片名桥.
在 GitHub Actions 海外出口上运行(本地直连维基百科通常被墙).
思路: zh.wikipedia 检索 "<中文名> <年份> 电影", 取非消歧义、标题匹配的条目的英文跨语言链接."""
import logging
import re
import time
from typing import Any

import requests

log = logging.getLogger("dmt.wiki")

API = "https://zh.wikipedia.org/w/api.php"
UA = "dmt-tracker/1.0 (personal watchlist; github.com/birdqian/douban-movie-torrent-tracker)"


def _clean(en: str) -> str:
    return re.sub(r"\s*\([^)]*\)\s*$", "", en).strip()


def en_title_for(zh: str, year: int | None, sess: requests.Session, timeout: int = 12) -> str | None:
    q = (zh or "").strip()
    if not q:
        return None
    if year:
        q = f"{q} {year} 电影"
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": q, "gsrlimit": 4, "maxlag": 5,
        "prop": "langlinks|pageprops", "lllang": "en",
        "ppprop": "wikibase_item|disambiguation",
    }
    pages = None
    for attempt in range(2):
        try:
            r = sess.get(API, params=params, headers={"User-Agent": UA}, timeout=timeout)
            if r.status_code == 429 and attempt == 0:
                time.sleep(25)  # 退避后重试一次
                continue
            r.raise_for_status()
            pages = (r.json().get("query") or {}).get("pages") or {}
            break
        except Exception as e:
            log.warning("wiki query fail %s: %s", zh, e)
            return None
    if pages is None:
        return None
    zh_key = (zh or "").strip()[:2]
    for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        pp = p.get("pageprops") or {}
        if "disambiguation" in pp:
            continue
        title = p.get("title", "")
        if zh_key and not title.startswith(zh_key):
            continue
        en = next(((l.get("title") or l.get("*")) for l in p.get("langlinks", []) if l.get("lang") == "en"), None)
        if en:
            return _clean(en)
    return None


def enrich_store(store: Any, limit: int = 250, delay: float = 1.2) -> dict[str, int]:
    """给缺英文名(空或非拉丁文, 如谚文/西里尔)的 wanted 电影补 en_title, 返回统计."""
    from .titles import is_latin_text
    allrows = store.conn.execute(
        "select douban_id, zh_title, en_title, year from movies "
        "where wanted=1 order by rating desc").fetchall()
    rows = [(str(m), z, y) for m, z, e, y in allrows if not is_latin_text(e or "")][:limit]
    sess = requests.Session()
    got = miss = 0
    storm = 0
    for mid, zh, year in rows:
        en = en_title_for(zh, year, sess)
        if en:
            store.set_en_title(str(mid), en)
            got += 1
            log.info("wiki %s -> %s", zh, en)
            storm = 0
        else:
            miss += 1
            storm += 1
        if storm >= 6:  # 连续 429/失败: zh-wiki 在限流云出口, 中止本轮, 别浪费 25s×N
            log.warning("zh-wiki 连续 %d 次失败, 中止本轮补名", storm)
            miss = len(rows) - got  # 报剩余为 no_match
            break
        time.sleep(delay)
    return {"tried": len(rows), "en_titled": got, "no_match": miss}
