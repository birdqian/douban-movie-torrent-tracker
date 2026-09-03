"""Rotten Tomatoes 分数查询(仅海外出口可达).
走 RT 搜索页内嵌 JSON: 成对提取 movie slug 与 tomatometer 数值."""
import logging
import re
import time
from typing import Any

import requests

log = logging.getLogger("dmt.rt")

SEARCH = "https://www.rottentomatoes.com/search"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

_SLUG = re.compile(r"/m/([a-z0-9_-]+)")
_SCORE = re.compile(r'"tomatometer":(\d+)')
_WORDS = re.compile(r"[a-z0-9]+")


def _slug_words(slug: str) -> set[str]:
    return set(_WORDS.findall(slug)) - {"the", "a", "of", "and", "in", "movie"}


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
        slugs = _SLUG.findall(html)
        scores = [int(x) for x in _SCORE.findall(html)]
        if not slugs or not scores:
            return None
        pairs = list(zip(slugs, scores))
        tw = set(_WORDS.findall(title.lower())) - {"the", "a", "of", "and"}
        best = None
        for slug, sc in pairs:
            sw = _slug_words(slug)
            ov = sw & tw
            if sw and tw and ov:
                if best is None or len(ov) > len(_slug_words(best[0]) & tw):
                    best = (slug, sc)
        if best is None:
            # 搜索结果里没有片名词重叠的条目: 视为查不到, 绝不猜第一个
            log.info("rt %s -> no word-overlap match", title)
            return None
        log.info("rt %s -> %s (%s%%)", title, best[0], best[1])
        return best[1]
