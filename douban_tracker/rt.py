"""烂番茄新鲜度获取(经英文维基百科, 仅海外出口可达).
en-wiki 影片条目 Critical response 的标准句式 "approval rating of NN%" 由
{{RT data}} 模板服务端渲染, 可直接从渲染 HTML 提取."""
import logging
import re
import time
from urllib.parse import quote

import requests

log = logging.getLogger("dmt.rt")

EN_API = "https://en.wikipedia.org/w/api.php"
EN_WIKI = "https://en.wikipedia.org/wiki/"
UA = "dmt-tracker/1.0 (personal watchlist; github.com/birdqian/douban-movie-torrent-tracker)"

_WORDS = re.compile(r"[a-z0-9]+")
_RATE = re.compile(r"approval rating of (\d{1,3})%")
_RATE2 = re.compile(r"(\d{1,3})% approval rating")
_RATE_ALT = re.compile(r"Rotten Tomatoes[^<>]{0,160}?(\d{1,3})%")


_STOP = {"the", "a", "an", "of", "and", "in", "on", "film", "movie", "le", "la", "les",
         "et", "de", "un", "une", "du", "des", "el", "los", "del", "ii", "iii"}


def _words(s: str) -> set[str]:
    return {w for w in _WORDS.findall((s or "").lower()) if w not in _STOP}


def _latin_part(title: str) -> str:
    """截掉混在 en_title 里的中文/全角部分, 只留拉丁词(库里有 '2021年维也纳新年音乐会 Neujahrskonzert...' 这类)."""
    lat = re.sub(r"[^\x00-\x7f]+", " ", title or "")
    lat = re.sub(r"[^A-Za-z0-9:!'?.\- ]+", " ", lat)
    return " ".join(lat.split())


class RTClient:
    """接口与旧版一致: score(en_title, year) -> 0-100 或 None."""

    def __init__(self, timeout: int = 15, delay: float = 1.2):
        self.sess = requests.Session()
        self.sess.headers.update({"User-Agent": UA})
        self.timeout = timeout
        self.delay = delay
        self.cache: dict[str, int | None] = {}
        self.last_was_net_fail = False

    def score(self, en_title: str, year: int | None = None) -> int | None:
        clean = _latin_part(en_title or "")
        key = clean.lower()
        if not key:
            self.last_was_net_fail = False
            return None
        if key in self.cache:
            self.last_was_net_fail = False
            return self.cache[key]
        val = self._lookup(clean, year)
        self.cache[key] = val
        time.sleep(self.delay)
        return val

    def _article(self, title: str, year: int | None) -> str | None:
        q = f"{title} film"
        if year:
            q = f"{title} {year} film"
        try:
            j = self.sess.get(EN_API, params={
                "action": "query", "format": "json", "generator": "search",
                "gsrsearch": q, "gsrlimit": 3, "prop": "pageprops",
                "ppprop": "disambiguation"}, timeout=self.timeout).json()
        except Exception as e:
            log.warning("wiki search fail %s: %s", title, e)
            return None
        pages = (j.get("query") or {}).get("pages") or {}
        tw = _words(title)
        best = None
        for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
            if "disambiguation" in (p.get("pageprops") or {}):
                continue
            pw = _words(p.get("title") or "")
            ov = tw & pw
            # 重叠词须含一个 >=4 字母的实词, 防止 'le'/'et' 之类虚词错配
            if tw and ov and any(len(w) >= 4 for w in ov):
                best = p.get("title")
                break
        return best

    def _lookup(self, title: str, year: int | None) -> int | None:
        try:
            art = self._article(title, year)
        except Exception:
            self.last_was_net_fail = True
            raise
        self.last_was_net_fail = False
        if not art:
            log.info("rt(no wiki article) %s", title)
            return None
        try:
            r = self.sess.get(EN_WIKI + quote(art.replace(" ", "_")), timeout=self.timeout)
            r.raise_for_status()
            html = r.text
        except Exception as e:
            log.warning("wiki page fail %s: %s", art, e)
            self.last_was_net_fail = True
            return None
        m = _RATE.search(html) or _RATE2.search(html) or _RATE_ALT.search(html)
        if not m:
            log.info("rt(no score in article) %s <- %s", title, art)
            return None
        val = int(m.group(1))
        if val > 100:
            return None
        log.info("rt %s -> %s%% (via %s)", title, val, art)
        return val
