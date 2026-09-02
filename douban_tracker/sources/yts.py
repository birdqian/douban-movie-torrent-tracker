"""YTS 源.
- mode=ajax: yts.rs 镜像 /ajax/search + 电影页 __NEXT_DATA__ 内嵌 JSON (含 seeds/size/hash/url)
- mode=api : 官方 /api/v2 接口 (GH Actions 海外可达 yts.mx 时用于下载真 .torrent 文件)
.torrent 文件默认由 yts.mx 提供; 镜像不可下载时下载器会降级为磁力."""
import json, logging, re
from typing import Any

from ..sources.http import fetch
from ..sources.model import TorrentCandidate

log = logging.getLogger("dmt.yts")

def _parse_quality_type(txt: str):
    m = re.search(r"(\d{3,4}p)", txt or "")
    q = m.group(1) if m else ""
    rest = re.sub(r"[^a-z0-9]", "", (txt or "").lower()).replace(q, "")
    return q, rest

def _extract_movie_from_html(html: str) -> dict[str, Any]:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            data = json.loads(m.group(1))
            return (data.get("props") or {}).get("pageProps") or {}
        except Exception:
            pass
    return {}

class YtsSource:
    name = "yts"

    def __init__(self, cfg: dict):
        self.base = (cfg.get("base") or "https://yts.rs").rstrip("/")
        self.mode = cfg.get("mode", "ajax")
        self.timeout = int(cfg.get("timeout", 20))

    def find_movie(self, query: str, year: int | None) -> dict[str, Any] | None:
        try:
            if self.mode == "api":
                r = fetch(f"{self.base}/api/v2/list_movies.json",
                          params={"query_term": query, "limit": 10}, timeout=self.timeout)
                movies = ((r.json().get("data") or {}).get("movies")) or []
            else:
                r = fetch(f"{self.base}/ajax/search", params={"query": query},
                          timeout=self.timeout)
                movies = r.json().get("data") or []
        except Exception as e:
            log.debug("yts search fail q=%r: %s", query, e)
            return None
        _STOP = {"the","and","a","an","of","de","la","le","les","der","die","das","des","el","los","las","for","with","un","une","et","il","lo"}
        def _tok(s: str) -> set[str]:
            return {x for x in re.findall(r"[a-z0-9]+", s.lower()) if len(x) > 2 and x not in _STOP}
        def _norm(s: str) -> str:
            return re.sub(r"[^a-z0-9]", "", (s or "").lower())
        qset = _tok(query)
        cands = []
        for m in movies:
            ty = m.get("year")
            if year and ty and abs(int(ty) - year) > 2:      # 年份硬约束 ±2
                continue
            if year and not ty:      # 无年份信息时不做近邻匹配(防张冠李戴)
                continue
            mt = _tok(str(m.get("title_english") or ""))
            if qset:
                if not (qset & mt):
                    continue
                if len(qset) <= 1 and len(mt) > 1:      # 单关键词只信完整单词片名
                    continue
            else:
                if _norm(str(m.get("title_english") or "")) != _norm(query):
                    continue
            cands.append(m)
        if not cands:
            return None
        def _ov(m):
            return len(qset & _tok(str(m.get("title_english") or "")))
        cands.sort(key=lambda m: (-_ov(m), abs((m.get("year") or 0) - (year or 0))))
        return cands[0]

    def movie_torrents(self, movie: dict[str, Any]) -> list[TorrentCandidate]:
        out: list[TorrentCandidate] = []
        try:
            title_long = movie.get("title_long") or movie.get("title_english") or ""
            if self.mode == "api":
                rid = movie.get("id")
                if not rid:
                    return out
                r = fetch(f"{self.base}/api/v2/movie_details.json",
                          params={"movie_id": rid, "with_images": "false", "with_cast": "false"},
                          timeout=self.timeout)
                m = ((r.json().get("data") or {}).get("movie")) or {}
                for t in m.get("torrents") or []:
                    url = t.get("url") or ""
                    out.append(_mk(title_long, m.get("year"), t.get("quality", ""), t.get("type", ""),
                                   t.get("size_bytes") or t.get("size"), t.get("seeds", 0), t.get("peers", 0),
                                   t.get("hash", ""), url, None))
                return out
            # ajax mode: 抓电影页拿内嵌 JSON(含种子等) 或降级 anchor
            slug = movie.get("slug")
            if not slug:
                return out
            r = fetch(f"{self.base}/movie/{slug}", timeout=self.timeout)
            html = r.text
            props = _extract_movie_from_html(html)
            mm = props.get("movie") or {}
            for t in mm.get("torrents") or []:
                url = t.get("url") or ""
                out.append(_mk(mm.get("title_long") or title_long, mm.get("year"),
                               t.get("quality", ""), t.get("type", ""),
                               t.get("size_bytes"), t.get("seeds", 0), t.get("peers", 0),
                               t.get("hash", ""), url, f"{self.base}/movie/{slug}"))
            if not out:  # 兜底: 页面 anchor
                for a in re.finditer(r'<a[^>]+href="([^"]*torrent/download/([A-Fa-f0-9]{40}))"[^>]*>\s*([^<]{0,40})', html):
                    url, h, txt = a.group(1), a.group(2).upper(), a.group(3)
                    if url.startswith("/"):
                        url = self.base + url
                    q, kind = _parse_quality_type(txt)
                    out.append(TorrentCandidate(source=self.name, title=mm.get("title_long") or title_long,
                                                year=mm.get("year"), quality=q, kind=kind,
                                                info_hash=h, torrent_url=url,
                                                page_url=f"{self.base}/movie/{slug}"))
        except Exception as e:
            log.debug("yts movie_torrents fail: %s", e)
        return out

def _mk(title, year, quality, kind, size, seeds, peers, hash_, url, page_url):
    if url and not str(url).startswith("http"):
        url = None
    return TorrentCandidate(source="yts", title=title, year=year, quality=quality or "",
                            kind=kind or "", size_mb=_bytes_to_mb(size), seeds=int(seeds or 0),
                            leechers=int(peers or 0), info_hash=(hash_ or "").upper(),
                            torrent_url=url or "", page_url=page_url or "")

def _bytes_to_mb(v) -> float:
    try:
        return float(v) / (1024 * 1024)
    except (TypeError, ValueError):
        return 0.0
