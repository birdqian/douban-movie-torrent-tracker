"""为电影选择最佳 torrent 候选."""
import logging
from typing import Any

from .sources.model import TorrentCandidate
from .titles import is_latin_text

log = logging.getLogger("dmt.resolve")

def query_titles(movie: dict[str, Any], tmdb: Any | None = None) -> list[str]:
    """返回可搜索的英文/拉丁标题候选列表."""
    titles: list[str] = []
    for k in ("en_title", "original_script"):
        v = (movie.get(k) or "").strip()
        if v and is_latin_text(v) and v not in titles:
            titles.append(v)
    return titles

def pick_best(cands: list[TorrentCandidate], movie: dict[str, Any],
              prefer_qualities: list[str], prefer_types: list[str], min_seeds: int) -> TorrentCandidate | None:
    if not cands:
        return None
    def rank(c: TorrentCandidate):
        q = c.quality.lower()
        qi = prefer_qualities.index(q) if q in prefer_qualities else len(prefer_qualities) + 1
        t = (c.kind or "").lower()
        ti = prefer_types.index(t) if t in prefer_types else len(prefer_types) + 2
        seeds = c.seeds if c.seeds else 0
        return (qi, ti, -seeds, -(c.size_mb if c.size_mb else 0))
    cands = [c for c in cands if c.seeds >= min_seeds or (not c.seeds and min_seeds <= 1)]
    if not cands:
        return None
    return sorted(cands, key=rank)[0]
