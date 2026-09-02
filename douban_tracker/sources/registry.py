"""按配置组装启用的源并聚合搜索."""
import logging

from ..sources.model import TorrentCandidate
from .eztv import EztvSource
from .l337x import L337xSource
from .piratebay import PirateBaySource
from .yts import YtsSource

log = logging.getLogger("dmt.registry")

class Registry:
    def __init__(self, sources_cfg: dict, env: str = "local"):
        self.sources: list = []
        for name in ("yts", "eztv", "l337x", "piratebay"):
            scfg = dict(sources_cfg.get(name) or {})
            if not scfg.get("enabled"):
                continue
            if env == "gh":
                scfg.setdefault("enabled", True)
            cls = {"yts": YtsSource, "eztv": EztvSource,
                   "l337x": L337xSource, "piratebay": PirateBaySource}[name]
            try:
                self.sources.append(cls(scfg))
            except Exception as e:
                log.warning("init source %s failed: %s", name, e)

    def collect(self, titles: list[str], year: int | None, imdb_id: str | None) -> list[TorrentCandidate]:
        out: list[TorrentCandidate] = []
        seen: set[tuple[str, str]] = set()
        for title in titles:
            for src in self.sources:
                try:
                    cands: list[TorrentCandidate] = []
                    if isinstance(src, YtsSource):
                        mov = src.find_movie(title, year)
                        if mov:
                            cands = src.movie_torrents(mov)
                    elif isinstance(src, EztvSource):
                        cands = src.by_imdb(imdb_id or "", title, year)
                    elif isinstance(src, L337xSource):
                        cands = src.search(title, year)
                        for c in cands:
                            src.resolve_detail(c)
                    elif isinstance(src, PirateBaySource):
                        cands = src.search(title, year)
                    for c in cands:
                        key = (c.source, (c.info_hash or c.magnet or c.torrent_url)[:24])
                        if key in seen:
                            continue
                        seen.add(key)
                        out.append(c)
                except Exception as e:
                    log.warning("source %s error for %r: %s", getattr(src, "name", "?"), title, e)
        return out
