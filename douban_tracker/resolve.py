"""为电影选择最佳 torrent 候选.
规则: 在文件 ≤ max_size_gb(默认20G) 的候选中选分辨率最高者;
无体积元数据的候选作为兜底(已知体积受限者优先)。"""
import logging
import re
from typing import Any

from .sources.model import TorrentCandidate
from .titles import is_latin_text

log = logging.getLogger("dmt.resolve")

_HEIGHT = re.compile(r"(\d{3,4})p", re.I)

def _resolution(c: TorrentCandidate) -> int:
    """解析分辨率高度用于比较: 2160p=2160 ... 未知=-1."""
    q = (c.quality or "")
    m = _HEIGHT.search(q)
    if m:
        return int(m.group(1))
    if "4k" in q.lower():
        return 2160
    # 从文件名类字段尝试
    for src in (c.title or "", (c.extra or {}).get("size_note") or ""):
        m = _HEIGHT.search(src)
        if m:
            return int(m.group(1))
    return -1

def _kind_rank(c: TorrentCandidate, prefer_types: list[str]) -> int:
    t = (c.kind or "").lower()
    for i, p in enumerate(prefer_types):
        if p.lower() in t:
            return i
    return len(prefer_types) + 2

def query_titles(movie: dict[str, Any], tmdb: Any | None = None) -> list[str]:
    """返回可搜索的英文/拉丁标题候选列表."""
    titles: list[str] = []
    for k in ("en_title", "original_script"):
        v = (movie.get(k) or "").strip()
        if v and is_latin_text(v) and v not in titles:
            titles.append(v)
    return titles

def pick_best(cands: list[TorrentCandidate], movie: dict[str, Any],
              prefer_qualities: list[str] | None = None,
              prefer_types: list[str] | None = None,
              min_seeds: int = 1, max_size_gb: float = 20.0) -> TorrentCandidate | None:
    if not cands:
        return None
    pref_types = prefer_types or ["bluray", "web", "hdr"]

    def rank(c: TorrentCandidate):
        return (-_resolution(c),                      # 分辨率高优先
                _kind_rank(c, pref_types),            # bluray > web > ...
                -(c.seeds if c.seeds else 0))         # 种子数兜底

    viable = [c for c in cands if (c.seeds or 0) >= min_seeds]
    if not viable:
        return None
    cap_mb = max_size_gb * 1024
    known = [c for c in viable if (c.size_mb or 0) > 0]
    cap_ok = [c for c in known if c.size_mb <= cap_mb]
    unknown_size = [c for c in viable if not (c.size_mb or 0) > 0]
    pool = cap_ok or unknown_size        # 优先"已知且≤上限"; 无信息再兜底
    if not pool:
        log.info("所有候选均超过 %g GB(共%d个)", max_size_gb, len(cap_ok and [c for c in known if c.size_mb > cap_mb] or []))
        return None
    return sorted(pool, key=rank)[0]
