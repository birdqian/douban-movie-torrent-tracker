"""可选: TMDB 把缺英文名的电影(韩文/俄文等原题)映射成英文片名+IMDb id.
在 config.json 填 tmdb_api_key 后启用; 否则自动跳过."""
import logging
from typing import Any

from .http_client import HttpClient

log = logging.getLogger("dmt.tmdb")
BASE = "https://api.themoviedb.org/3"

class TMDBClient:
    def __init__(self, api_key: str):
        self.key = api_key
        self.http = HttpClient(delay=0.2, timeout=15, max_retries=2, referer="")

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    def resolve(self, zh_title: str, year: int | None) -> dict[str, Any] | None:
        """zh 名 -> {'en_title','imdb_id','tmdb_id','year'}."""
        if not self.enabled:
            return None
        params = {"api_key": self.key, "query": zh_title, "language": "zh-CN"}
        try:
            j = self.http.get_json(BASE + "/search/movie", params=params)
        except Exception as e:
            log.warning("tmdb search failed: %s", e)
            return None
        cand = None
        for r in (j.get("results") or []):
            if year and r.get("release_date", "").startswith(str(year)):
                cand = r
                break
        if cand is None and (j.get("results")):
            cand = j["results"][0]
        if not cand:
            return None
        mid = cand.get("id")
        en = cand.get("title") or cand.get("original_title") or ""
        imdb = None
        if mid:
            try:
                ext = self.http.get_json(f"{BASE}/movie/{mid}/external_ids",
                                         params={"api_key": self.key})
                imdb = ext.get("imdb_id")
            except Exception as e:
                log.warning("tmdb external_ids failed: %s", e)
        # 英文名以英文标题优先(zh-CN 查询下 title 可能是中文)
        if not _is_latin(en):
            try:
                j2 = self.http.get_json(BASE + "/movie/" + str(mid),
                                        params={"api_key": self.key, "language": "en-US"})
                en = (j2.get("title") or j2.get("original_title") or en)
            except Exception as e:
                log.warning("tmdb detail failed: %s", e)
        if not en:
            return None
        return {"en_title": en.strip(), "imdb_id": imdb, "tmdb_id": mid,
                "year": int((cand.get("release_date") or "0000")[:4]) or None}

def _is_latin(s: str) -> bool:
    from .titles import is_latin_text
    return is_latin_text(s)
