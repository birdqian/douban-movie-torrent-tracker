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
EN_REST = "https://en.wikipedia.org/w/rest.php/v1/search/page"
EN_WIKI = "https://en.wikipedia.org/wiki/"
UA = "dmt-tracker/1.0 (personal watchlist; github.com/birdqian/douban-movie-torrent-tracker)"

_WORDS = re.compile(r"[a-z0-9]+")
_RATE = re.compile(r"(\d{1,3})%(?:\s|</?[a-zA-Z]+>|&#160;|&nbsp;)*of [\d,]+ critics")  # 2024+ 新句式, 容忍内嵌标签
_RATE2 = re.compile(r"approval rating of (\d{1,3})%")          # 旧句式
_RATE3 = re.compile(r"(\d{1,3})% approval rating")
_RATE_ALT = re.compile(r"Rotten Tomatoes[^<>]{0,160}?(\d{1,3})%")  # 兜底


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

    def __init__(self, timeout: int = 15, delay: float = 2.0):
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

    def _search_pages(self, q: str) -> list[dict]:
        # 优先 REST 端点(api.php 对云 IP 常回空体), 失败退回 api.php; 各重试一次(退避 20s)
        for attempt in range(2):
            try:
                j = self.sess.get(EN_REST, params={"q": q, "limit": 5}, timeout=self.timeout).json()
                return [{"title": p.get("title"), "pageprops": {},
                         "index": i + 1} for i, p in enumerate(j.get("pages") or [])]
            except Exception as e:
                if attempt:
                    log.warning("wiki rest search fail (%s): %s", q, e)
                    raise
                time.sleep(20)
            try:
                j = self.sess.get(EN_API, params={
                    "action": "query", "format": "json", "generator": "search",
                    "gsrsearch": q, "gsrlimit": 5, "prop": "pageprops",
                    "ppprop": "disambiguation"}, timeout=self.timeout).json()
                pages = (j.get("query") or {}).get("pages") or {}
                return sorted(pages.values(), key=lambda x: x.get("index", 99))
            except Exception as e:
                if attempt:
                    log.warning("wiki api search fail (%s): %s", q, e)
                    raise
                time.sleep(20)
        return []

    def _article(self, title: str, year: int | None) -> str | None:
        toks = [t for t in (title or "").split() if t]
        dedup = list(dict.fromkeys(toks))  # 去掉 'F1 F1: The Movie' 这类重复
        nodigits = [t for t in dedup if not t.rstrip(":,.'").isdigit()]
        queries = []
        base = " ".join(dedup)
        core = " ".join(nodigits) if len(nodigits) >= 2 else base
        for b in (base, core):
            queries.append(f"{b} {year} film" if year else f"{b} film")
        seen: set[str] = set()
        tw = _words(title)
        ranked: list[tuple[int, str]] = []
        for q in queries:
            for p in self._search_pages(q):
                t = p.get("title") or ""
                if t in seen or t.lower().startswith("list of"):
                    continue
                seen.add(t)
                if "disambiguation" in (p.get("pageprops") or {}):
                    continue
                pw = _words(t)
                ov = tw & pw
                if tw and ov and any(len(w) >= 4 for w in ov):
                    ranked.append((len(ov), t))
        if not ranked:
            return None
        ranked.sort(key=lambda x: -x[0])
        return ranked[0][1]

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
        m = _RATE.search(html) or _RATE2.search(html) or _RATE3.search(html) or _RATE_ALT.search(html)
        if not m:
            log.info("rt(no score in article) %s <- %s", title, art)
            return None
        val = int(m.group(1))
        if val > 100:
            return None
        log.info("rt %s -> %s%% (via %s)", title, val, art)
        return val
