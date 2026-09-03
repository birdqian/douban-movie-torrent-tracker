"""豆瓣采集: 高分榜单扫描 + 新片扫描 + 详情(subject_abstract)补全."""
import logging, math, time
from typing import Any

from .http_client import HttpClient, RiskControlError

log = logging.getLogger("dmt.douban")

NEW_SEARCH = "https://movie.douban.com/j/new_search_subjects"
OLD_SEARCH = "https://movie.douban.com/j/search_subjects"
ABSTRACT = "https://movie.douban.com/j/subject_abstract"

class DoubanClient:
    def __init__(self, cfg: dict):
        d = cfg.get("douban", {})
        self.min_rating = float(d.get("min_rating", 8.0))
        self.http = HttpClient(
            delay=float(d.get("request_delay", 1.2)),
            timeout=int(d.get("timeout", 20)),
            max_retries=int(d.get("max_retries", 3)),
        )

    # ---------- 频道扫描(高分/近一年热门/近三年大尺度) ----------
    def channel_scan(self, ch: dict[str, Any]) -> list[dict[str, Any]]:
        import datetime
        name = ch.get("name") or (ch.get("tags") or [""])[0]
        sort = ch.get("sort") or "U"
        rng = ch.get("range") or "8,10"
        yr = ch.get("year_range") or ""
        if not yr and ch.get("within_years"):
            nowy = datetime.date.today().year
            yr = f"{nowy - int(ch['within_years'])},{nowy}"
        pages = int(ch.get("pages") or 3)
        ch_min = float(ch.get("min_rating") or 0)
        out: list[dict[str, Any]] = []
        for tag in ch.get("tags") or []:
            seen: set[str] = set()
            for page in range(pages):
                params = {"sort": sort, "range": rng,
                          "tags": "电影," + tag, "start": page * 20}
                if yr:
                    params["year_range"] = yr
                try:
                    j = self.http.get_json(NEW_SEARCH, params=params)
                except RiskControlError:
                    raise
                subs = j.get("data") or []
                if not subs and page == 0:
                    for wait in (8, 15):  # 首页为空疑似会话限流: 冷却+重建会话再试
                        time.sleep(wait)
                        self.http.reset()
                        try:
                            j = self.http.get_json(NEW_SEARCH, params=params)
                        except RiskControlError:
                            raise
                        subs = j.get("data") or []
                        if subs:
                            break
                    if not subs:
                        log.warning("channel %s tag %s 首页为空(疑似限流)", name, tag)
                if not subs:
                    break
                for s in subs:
                    sid = str(s.get("id"))
                    if sid in seen:
                        continue
                    seen.add(sid)
                    out.append({
                        "douban_id": sid,
                        "zh_title": (s.get("title") or "").strip(),
                        "rating": float(s.get("rate") or 0),
                        "douban_url": s.get("url") or f"https://movie.douban.com/subject/{sid}/",
                        "directors": s.get("directors") or [],
                        "tag": tag, "channel": name,
                        "channel_min_rating": ch_min,
                        "channel_pedigree": bool(ch.get("pedigree")),
                        "channel_pedigree": bool(ch.get("pedigree")),
                    })
        return out

    # ---------- 高分榜单(兼容旧配置) ----------
    def hot_scan(self, tags: list[str], pages_per_tag: int = 6) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for tag in tags:
            seen: set[str] = set()
            for page in range(pages_per_tag):
                try:
                    j = self.http.get_json(NEW_SEARCH, params={
                        "sort": "U", "range": f"{self.min_rating:.1f},10",
                        "tags": "电影," + tag, "start": page * 20,
                    })
                except RiskControlError:
                    raise
                subs = j.get("data") or []
                if not subs:
                    break
                for s in subs:
                    sid = str(s.get("id"))
                    if sid in seen:
                        continue
                    seen.add(sid)
                    out.append({
                        "douban_id": sid,
                        "zh_title": (s.get("title") or "").strip(),
                        "rating": float(s.get("rate") or 0),
                        "douban_url": s.get("url") or f"https://movie.douban.com/subject/{sid}/",
                        "directors": s.get("directors") or [],
                        "tag": tag,
                    })
        return out

    # ---------- 新片扫描(按时间) ----------
    def recent_scan(self, countries: list[str], min_rating: float, max_pages: int = 1) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for country in countries:
            try:
                j = self.http.get_json(OLD_SEARCH, params={
                    "type": "movie", "tag": country, "sort": "time",
                    "page_limit": 50, "page_start": 0,
                })
            except RiskControlError:
                raise
            subs = j.get("subjects") or []
            if max_pages > 1:
                for page in range(1, max_pages):
                    try:
                        j2 = self.http.get_json(OLD_SEARCH, params={
                            "type": "movie", "tag": country, "sort": "time",
                            "page_limit": 50, "page_start": page * 50,
                        })
                        subs += j2.get("subjects") or []
                    except RiskControlError:
                        raise
            for s in subs:
                try:
                    rate = float(s.get("rate") or 0)
                except (TypeError, ValueError):
                    rate = 0.0
                if rate < min_rating:
                    continue
                out.append({
                    "douban_id": str(s["id"]),
                    "zh_title": (s.get("title") or "").strip(),
                    "rating": rate,
                    "douban_url": s.get("url") or f"https://movie.douban.com/subject/{s['id']}/",
                    "tag": country,
                })
        return out

    # ---------- 详情(subject_abstract) ----------
    def fetch_detail(self, douban_id: str) -> dict[str, Any] | None:
        """返回含 original_script/en_title 的完整电影 dict, None 表示无."""
        j = self.http.get_json(ABSTRACT, params={"subject_id": douban_id})
        sub = (j or {}).get("subject") or {}
        if not sub or not sub.get("id"):
            return None
        title = sub.get("title") or ""
        from .titles import split_subject_title, is_latin_text
        zh, orig, year = split_subject_title(title)
        region = sub.get("region") or ""
        if isinstance(region, list):
            region = ",".join(str(x) for x in region)
        types = sub.get("types") or []
        if isinstance(types, str):
            types = [types]
        directors = sub.get("directors") or []
        if isinstance(directors, str):
            directors = [directors]
        actors = sub.get("actors") or []
        if isinstance(actors, str):
            actors = [actors]
        en = orig if is_latin_text(orig) else ""
        needs = 1 if orig and not en else 0
        return {
            "douban_id": str(sub["id"]),
            "zh_title": zh or title,
            "original_script": orig,
            "en_title": en,
            "needs_title": needs,
            "subtype": (str(sub.get("subtype") or "") + ("|TV" if sub.get("is_tv") else "")),
            "year": int(sub.get("release_year") or year or 0) or None,
            "rating": float(sub.get("rate") or 0),
            "region": region,
            "regions": [],
            "directors": directors,
            "actors": actors[:5],
            "types": types,
            "douban_url": sub.get("url") or f"https://movie.douban.com/subject/{sub['id']}/",
            "wanted": True,
        }

    def close(self):
        self.http.close()

def rate_str(v: float) -> str:
    return f"{v:.1f}"
