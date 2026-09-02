"""候选模型与匹配工具."""
import re
from dataclasses import dataclass, field

_STOP = {"the","and","a","an","of","de","la","le","les","el","los","las","der","die","das","des","un","une","et","del","della","il","lo","gli","i","en"}

@dataclass
class TorrentCandidate:
    source: str
    title: str            # 展示名
    year: int | None = None
    quality: str = ""     # 2160p/1080p/720p/...
    kind: str = ""        # bluray/web/hdtv...
    size_mb: float = 0
    seeds: int = 0
    leechers: int = 0
    info_hash: str = ""
    magnet: str = ""
    torrent_url: str = ""
    page_url: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self):
        return {"source": self.source, "title": self.title, "year": self.year,
                "quality": self.quality, "kind": self.kind, "size_mb": round(self.size_mb, 1),
                "seeds": self.seeds, "leechers": self.leechers, "info_hash": self.info_hash,
                "magnet": self.magnet, "torrent_url": self.torrent_url, "page_url": self.page_url}

def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())

def tokens(t: str) -> set[str]:
    ws = re.findall(r"[a-z0-9]+", (t or "").lower())
    return {x for x in ws if len(x) >= 2 and x not in _STOP and not x.isdigit()}

def year_in_text(t: str, y: int | None, tol: int = 1) -> bool:
    if not y:
        return True
    years = {int(m) for m in re.findall(r"(?<![0-9])(19|20)\d{2}(?![0-9])", t or "")}
    if not years:
        return True
    return any(abs(v - y) <= tol for v in years)

def title_matches(raw_name: str, query_title: str, year: int | None) -> bool:
    """文件名与查询标题的宽松匹配."""
    q = tokens(query_title)
    if not q:
        return bool(norm(raw_name))
    rt = tokens(raw_name)
    if not year_in_text(raw_name, year):
        return False
    common = q & rt
    if len(common) >= len(q):          # 全部词命中
        return True
    if len(q) == 1 and common:
        return True
    return len(common) >= 2 and len(common) / len(q) >= 0.6
