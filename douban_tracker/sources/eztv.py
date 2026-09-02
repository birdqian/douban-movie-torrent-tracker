"""EZTV 源 (imdb_id -> torrents, 主要是剧集/特辑)."""
import logging

from ..sources.http import fetch
from ..sources.model import TorrentCandidate

log = logging.getLogger("dmt.eztv")

class EztvSource:
    name = "eztv"

    def __init__(self, cfg: dict):
        self.base = (cfg.get("base") or "https://eztvx.to").rstrip("/")
        self.timeout = int(cfg.get("timeout", 20))

    def by_imdb(self, imdb_id: str, query_title: str = "", year: int | None = None) -> list[TorrentCandidate]:
        if not imdb_id:
            return []
        out: list[TorrentCandidate] = []
        try:
            r = fetch(f"{self.base}/api/get-torrents", params={"imdb_id": imdb_id},
                      timeout=self.timeout)
            for t in (r.json().get("torrents") or []):
                out.append(TorrentCandidate(
                    source=self.name, title=t.get("filename") or query_title, year=year,
                    size_mb=float(t.get("size_bytes") or 0) / (1024 * 1024),
                    seeds=t.get("seeds", 0), leechers=t.get("peers", 0),
                    info_hash=(t.get("hash") or "").upper(),
                    magnet=t.get("magnet_url") or "",
                    page_url=f"{self.base}/ep/{t.get('id')}"))
        except Exception as e:
            log.debug("eztv fail %s: %s", imdb_id, e)
        return out
