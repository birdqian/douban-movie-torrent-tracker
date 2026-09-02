"""海盗湾(实验): 需配置可达 mirrors; 默认关闭."""
import logging

from ..sources.http import fetch
from ..sources.model import TorrentCandidate, title_matches

log = logging.getLogger("dmt.tpb")

class PirateBaySource:
    name = "piratebay"

    def __init__(self, cfg: dict):
        self.mirrors = cfg.get("mirrors") or []

    def search(self, query: str, year: int | None) -> list[TorrentCandidate]:
        out: list[TorrentCandidate] = []
        for base in self.mirrors:
            base = base.rstrip("/")
            try:
                r = fetch(f"{base}/search.php", params={"q": query}, timeout=25)
                r.raise_for_status()
                rows = r.text.split('<tr')[1:]
                for row in rows[:40]:
                    if "magnet:?" not in row:
                        continue
                    m = row.split('<div class="detname">')
                    name = m[1][:200] if len(m) > 1 else query
                    out.append(TorrentCandidate(
                        source=self.name, title=name, year=year, magnet=row.split("magnet:?")[1][:160]))
                if out:
                    return out
            except Exception as e:
                log.debug("tpb mirror %s fail: %s", base, e)
        return out
