"""Rotten Tomatoes 分数查询(仅海外出口可达).
走 RT 搜索页内嵌 JSON 的电影结果块: title + tomatometer对象 + moviePageUrl(/m/slug) 三件套绑定,
避免误配页面里大量电视剧块的 tomatometer."""
import logging
import re
import time

import requests

log = logging.getLogger("dmt.rt")

SEARCH = "https://www.rottentomatoes.com/search"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

_WORDS = re.compile(r"[a-z0-9]+")
_ITEM = re.compile(
    r'"title":"((?:[^"\\]|\\.)*?)"[^{}]*?"tomatometer":\{"tomatometer":(\d+)[^{}]*?\}[^{}]*?'
    r'"moviePageUrl":"[^"]*?m(?:\\u002F|/)([a-z0-9_-]+)"', re.S)


def _words(s: str) -> set[str]:
    return set(_WORDS.findall((s or "").lower())) - {"the", "a", "of", "and"}


class RTClient:
    def __init__(self, timeout: int = 15, delay: float = 1.6):
        self.sess = requests.Session()
        self.sess.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        self.timeout = timeout
        self.delay = delay
        self.cache: dict[str, int | None] = {}

    def score(self, en_title: str, year: int | None = None) -> int | None:
        """返回烂番茄新鲜度(0-100), 查不到返回 None."""
        key = (en_title or "").strip().lower()
        if not key:
            return None
        if key in self.cache:
            return self.cache[key]
        val = self._lookup(en_title.strip())
        self.cache[key] = val
        time.sleep(self.delay)
        return val

    def _lookup(self, title: str) -> int | None:
        try:
            r = self.sess.get(SEARCH, params={"search": title}, timeout=self.timeout)
            if r.status_code in (403, 429):
                log.warning("rt blocked %s: %s", title, r.status_code)
                return None
            r.raise_for_status()
            html = r.text
        except Exception as e:
            log.warning("rt fetch fail %s: %s", title, e)
            return None
        items = _ITEM.findall(html)  # [(item_title, score, slug), ...]
        if not items:
            log.info("rt %s -> no movie items in page", title)
            return None
        tw = _words(title)
        best = None
        for it_title, sc, slug in items:
            ov = (_words(slug) | _words(it_title)) & tw
            if tw and ov:
                if best is None or len(ov) > best[2]:
                    best = (slug, int(sc), len(ov))
        if best is None:
            log.info("rt %s -> no word-overlap match (%d items)", title, len(items))
            return None
        log.info("rt %s -> %s (%s%%)", title, best[0], best[1])
        return best[1]
