"""端到端流水线: collect -> detail/enrich -> store -> export -> resolve -> download."""
import logging, time, uuid
from typing import Any

from .db import Store
from .douban import DoubanClient
from .tmdb import TMDBClient
from .watchlist import export_watchlist
from .prestige import hit as prestige_hit

log = logging.getLogger("dmt.pipeline")

class Pipeline:
    def __init__(self, cfg):
        self.cfg = cfg
        self.db_path = cfg.state_dir() / "state.sqlite3"
        self.store = Store(self.db_path)
        self.dc = DoubanClient(cfg["douban"])
        self.tmdb = TMDBClient((cfg.get("tmdb_api_key") or "").strip())
        self.min_year = int((cfg["douban"].get("min_year")) or 0)

    def apply_min_year(self) -> int:
        """按 douban.min_year 把过早的存量电影降级为不追踪(wanted=0), 返回降级数."""
        if not self.min_year:
            return 0
        cur = self.store.conn.execute(
            "update movies set wanted=0 where wanted=1 and year is not null and year < ?",
            (self.min_year,))
        self.store.conn.commit()
        return cur.rowcount or 0

    # ---------- 采集 ----------
    def collect(self, *, recent: bool = True, limit_new: int = 200) -> dict[str, Any]:
        dcfg = self.cfg["douban"]
        seen_raw: dict[str, dict] = {}
        new_full: list[dict] = []
        collected = 0
        channels = dcfg.get("channels") or []
        if channels:
            items: list[dict] = []
            for idx, ch in enumerate(channels):
                if idx:
                    time.sleep(8)  # 频道间冷却, 避免连续榜单触发限流
                try:
                    got = self.dc.channel_scan(ch)
                except Exception as e:
                    log.warning("channel %s fail: %s", ch.get("name"), e)
                    continue
                log.info("channel %s: %d items", ch.get("name"), len(got))
                items.extend(got)
        else:
            tags = list(dcfg.get("hot_tags") or []) + list(dcfg.get("extra_hot_tags") or [])
            items = self.dc.hot_scan(tags, int(dcfg.get("list_pages_per_tag", 6)))
        for m in items:
            collected += 1
            sid = m["douban_id"]
            if not m.get("ch_mins"):
                m["ch_mins"] = [] if m.get("channel_pedigree") else [float(m.get("channel_min_rating") or 0)]
            prev = seen_raw.get(sid)
            if prev is None:
                seen_raw[sid] = m
            else:  # 多频道命中: 评分线取各频道分别可过即过; pedigree 标志取或
                if not m.get("channel_pedigree"):
                    for f in m["ch_mins"]:
                        if f not in prev.setdefault("ch_mins", []):
                            prev["ch_mins"].append(f)
                if m.get("channel_pedigree"):
                    prev["channel_pedigree"] = True
        rs = dcfg.get("recent_sweep") or {}
        if recent and rs.get("enabled"):
            countries = rs.get("countries") or []
            for m in self.dc.recent_scan(countries, float(rs.get("min_rating", 8.0)),
                                         int(rs.get("max_pages", 1))):
                sid = m["douban_id"]
                if sid in seen_raw:
                    seen_raw[sid]["tag"] = seen_raw[sid].get("tag", "") + "+" + m["tag"]
                else:
                    seen_raw.setdefault(sid, m)
        # 先看库中已有
        known = {r["douban_id"] for r in self.store.movies(wanted_only=False)}
        todo = [m for m in seen_raw.values() if m["douban_id"] not in known][:limit_new]
        # 逐条拉详情(subject_abstract)
        for m in todo:
            try:
                d = self.dc.fetch_detail(m["douban_id"])
                if d:
                    d["regions"] = [m.get("tag", "").split("+")[0]]
                    is_tv = "TV" in (d.get("subtype") or "") or bool(d.get("is_tv"))
                    yr = d.get("year")
                    too_old = bool(self.min_year and yr and int(yr) < self.min_year)
                    ch_mins = m.get("ch_mins") or [float(m.get("channel_min_rating") or 0)]
                    rate = float(d.get("rating") or m.get("rating") or 0)
                    pass_floor = any(f <= 0 or rate >= f for f in ch_mins)
                    ph = []
                    if m.get("channel_pedigree"):
                        # 主创阵容监控: 名望主创(参与过 豆瓣>7 且 烂番茄>90% 电影)参与即入榜, 不看自身评分
                        ph = prestige_hit(self.store, d.get("directors") or [], d.get("actors") or [])
                        if ph:
                            d["pedigree"] = ph[0]
                            log.info("pedigree 入榜 %s <- %s(%s) RT=%s",
                                     d.get("zh_title"), ph[0]["name"], ph[0]["film"], ph[0]["rt"])
                    d["wanted"] = not is_tv and not too_old and (pass_floor or bool(ph))
                    new_full.append(d)
                else:
                    new_full.append({  # 兜底只有榜单字段
                        "douban_id": m["douban_id"], "zh_title": m["zh_title"],
                        "rating": m.get("rating", 0), "douban_url": m["douban_url"],
                        "en_title": "", "original_script": "", "year": None,
                        "region": "", "regions": [], "directors": m.get("directors", []),
                        "types": [], "wanted": True,
                    })
            except Exception as e:
                log.warning("detail fail %s: %s", m["douban_id"], e)
                new_full.append({"douban_id": m["douban_id"], "zh_title": m["zh_title"],
                                 "rating": m.get("rating", 0), "douban_url": m["douban_url"],
                                 "en_title": "", "original_script": "", "year": None,
                                 "region": "", "regions": [], "directors": [], "types": [],
                                 "wanted": True})
        inserted = 0
        for d in new_full:
            try:
                if self.store.upsert_movie(d):
                    inserted += 1
            except Exception as e:
                log.warning("upsert fail %s: %s", d["douban_id"], e)
        # 名望复活: 之前因评分落选的条目, 若主创命中名望库则复活(库内已有演员表, 零网络).
        # 年份守卫: min_year 之前被降级的老片不复活(用户要求 2020 前不进排序).
        revived = 0
        if any(m.get("channel_pedigree") for m in seen_raw.values()):
            known_rows = {r["douban_id"]: r for r in self.store.movies(wanted_only=False)}
            for sid, m in seen_raw.items():
                if not m.get("channel_pedigree"):
                    continue
                row = known_rows.get(sid)
                if not row or row.get("wanted"):
                    continue
                yr = row.get("year")
                if yr and self.min_year and int(yr) < self.min_year:
                    continue
                ph = prestige_hit(self.store, row.get("directors") or [], row.get("actors") or [])
                if ph:
                    self.store.revive(sid)
                    revived += 1
                    log.info("pedigree 复活 %s <- %s(%s) RT=%s",
                             row.get("zh_title"), ph[0]["name"], ph[0]["film"], ph[0]["rt"])
        return {"collected": collected, "crawled_new": len(todo), "inserted": inserted,
                "pedigree_revived": revived,
                "total_wanted": len(self.store.movies(wanted_only=True))}

    # ---------- 重新分类(清理历史遗留的电视剧条目) ----------
    def reclassify(self, limit: int = 2000) -> dict[str, Any]:
        changed, tv, movie = 0, 0, 0
        for m in self.store.movies(wanted_only=True):
            if changed + tv + movie >= limit:
                break
            try:
                d = self.dc.fetch_detail(m["douban_id"])
            except Exception as e:
                log.warning("reclassify detail fail %s: %s", m["douban_id"], e)
                continue
            if not d:
                continue
            is_tv = "TV" in (d.get("subtype") or "")
            yr = d.get("year")
            too_old = bool(self.min_year and yr and int(yr) < self.min_year)
            d["wanted"] = not is_tv and not too_old
            d["regions"] = m.get("regions") or []
            before = m.get("subtype") or ""
            self.store.upsert_movie(d)
            if is_tv:
                tv += 1
            else:
                movie += 1
            if before != d.get("subtype"):
                changed += 1
        return {"scanned": changed + tv + movie, "tv_now": tv, "kept_movies": movie, "subtype_changed": changed}

    # ---------- 英文名补全(TMDB) ----------
    def enrich_titles(self, limit: int = 30) -> int:
        if not self.tmdb.enabled:
            return 0
        done = 0
        for m in self.store.movies(wanted_only=True):
            if done >= limit:
                break
            if not m.get("needs_title"):
                continue
            en = self.tmdb.resolve(m.get("zh_title") or "", m.get("year"))
            if en:
                self.store.set_en_title(m["douban_id"], en["en_title"])
                if en.get("imdb_id"):
                    m2 = dict(m); m2["imdb_id"] = en["imdb_id"]
                done += 1
        return done

    # ---------- 解析与下载 ----------
    def resolve_and_download(self, *, limit: int = 30, force: bool = False,
                             env: str = "local") -> dict[str, Any]:
        from .downloader import download_candidate
        from .resolve import pick_best, query_titles
        from .sources.registry import Registry

        reg = Registry((self.cfg["torrent"].get("sources") or {}), env=env)
        tcfg = self.cfg["torrent"]
        out_dir = self.cfg.resolve_path(tcfg.get("download_dir", "downloads/watch"))
        watch_dir = (self.cfg.resolve_path(self.cfg.get("watch_dir")) if self.cfg.get("watch_dir") else None)
        prefer_q = tcfg.get("prefer_qualities") or ["2160p", "1080p", "720p", "480p"]
        prefer_t = tcfg.get("prefer_types") or []
        min_seeds = int(tcfg.get("min_seeds", 1))
        max_size_gb = float(tcfg.get("max_size_gb", 20))
        import datetime as _dt
        now = _dt.datetime.now(_dt.timezone.utc)
        movies = self.store.movies(wanted_only=True) if force else self.store.movies(wanted_only=True, with_torrent=False)
        movies.sort(key=lambda m: ((m.get("year") or 0), (m.get("rating") or 0)), reverse=True)
        matched, downloaded = 0, 0
        for movie in movies[:limit]:
            titles = query_titles(movie, self.tmdb)
            if not titles:
                continue
            cands = reg.collect(titles, movie.get("year"), None)
            best = pick_best(cands, movie, prefer_q, prefer_t, min_seeds, max_size_gb)
            if not best:
                log.info("no torrent for %s %s", movie["douban_id"], movie.get("zh_title"))
                continue
            matched += 1
            rec = download_candidate(best, movie["douban_id"], out_dir)
            rec["douban_id"] = movie["douban_id"]
            rec["zh_title"] = movie.get("zh_title")
            rec["en_title"] = movie.get("en_title")
            self.store.set_torrent(movie["douban_id"], rec)
            if watch_dir and rec.get("file"):
                src = Path(rec["file"])
                dst = watch_dir / src.name
                if not dst.exists():
                    watch_dir.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(src.read_bytes())
                rec["watched"] = str(dst)
            downloaded += 1
            log.info("OK %s -> %s [%s %s]", movie["zh_title"], rec.get("file"), best.source, best.quality)
        return {"attempted": min(len(movies), limit), "matched": matched, "downloaded": downloaded}

    # ---------- 汇总 ----------
    def run(self, *, do_resolve: bool = True, recent: bool = True,
            limit: int = 30, env: str = "local", tag: str = "run") -> dict[str, Any]:
        rid = uuid.uuid4().hex[:10]
        col = self.collect(recent=recent)
        enriched = self.enrich_titles()
        exp = export_watchlist(self.store, self.cfg.state_dir())
        res = {}
        if do_resolve:
            res = self.resolve_and_download(limit=limit, env=env)
        summary = {"run": tag, "collect": col, "enriched": enriched,
                   "watchlist_file": str(exp), "resolve": res}
        self.store.log_run(rid, tag, summary)
        return summary

    def close(self):
        self.store.close()
        self.dc.close()
