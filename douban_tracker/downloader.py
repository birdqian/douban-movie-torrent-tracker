"""把候选落盘为 .torrent 文件, 或降级为磁力(.magnet) sidecar; 可选复制到监视目录."""
import logging, re
from datetime import datetime
from pathlib import Path
from typing import Any

from .sources.http import fetch

log = logging.getLogger("dmt.downloader")

_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://exodus.desync.com:6969/announce",
    "udp://open.demonii.com:1337/announce",
]

def make_magnet(info_hash: str, name: str, trackers: bool = True) -> str:
    h = (info_hash or "").upper()
    if not re.fullmatch(r"[0-9A-F]{40}", h):
        return ""
    parts = [f"xt=urn:btih:{h}", "dn=" + name.replace(" ", ".")]
    if trackers:
        parts += ["tr=" + t for t in _TRACKERS]
    return "magnet:?" + "&".join(parts)

def slugify(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", (s or "")).strip("-").lower()[:80] or "movie"

def download_candidate(cand, douban_id: str, download_dir: Path) -> dict[str, Any]:
    download_dir.mkdir(parents=True, exist_ok=True)
    info_hash = (cand.info_hash or "").upper()
    if not info_hash and cand.magnet:
        m = re.search(r"btih:([0-9A-Fa-f]{40})", cand.magnet)
        info_hash = m.group(1).upper() if m else ""
    base_name = f"{douban_id}_{slugify(cand.title)}"
    if cand.quality:
        base_name += f"_{cand.quality}"
    saved: str | None = None
    if cand.torrent_url:
        try:
            r = fetch(cand.torrent_url, referer=cand.page_url or cand.torrent_url, timeout=15)
            if r.status_code == 200 and len(r.content) > 100 and r.content[:1] == b"d":
                path = download_dir / (base_name + ".torrent")
                path.write_bytes(r.content)
                saved = str(path)
            else:
                log.info("torrent url unavailable (%s %dB), fallback magnet for %s",
                         r.status_code, len(r.content), douban_id)
        except Exception as e:
            log.info("torrent url timeout/fail (%s) for %s -> magnet fallback", e, douban_id)
    if not saved:
        magnet = cand.magnet or make_magnet(info_hash, f"{cand.title} {cand.year or ''}".strip())
        if magnet:
            path = download_dir / (base_name + ".magnet")
            path.write_text(magnet + "\n", encoding="utf-8")
            saved = str(path)
    return {"source": cand.source, "info_hash": info_hash, "quality": cand.quality,
            "kind": cand.kind, "size_mb": cand.size_mb, "seeds": cand.seeds,
            "magnet": cand.magnet or (make_magnet(info_hash, cand.title) if info_hash else ""),
            "file": saved, "title": cand.title,
            "saved_at": datetime.now().isoformat(timespec="seconds")}
