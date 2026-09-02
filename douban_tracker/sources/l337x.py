"""1337x 源(HTML): 通常仅 GitHub Actions/海外出口可达.
返回 .torrent 直链(https://host/torrent/<id>/<slug>.torrent) 或 magnet."""
import html as htmllib
import logging, re

from bs4 import BeautifulSoup

from ..sources.http import fetch
from ..sources.model import TorrentCandidate, title_matches

log = logging.getLogger("dmt.l337x")

_QUAL = re.compile(r"\b(2160p|1080p|720p|480p)\b", re.I)

class L337xSource:
    name = "1337x"

    def __init__(self, cfg: dict):
        self.base = (cfg.get("base") or "https://1337x.to").rstrip("/")
        self.timeout = int(cfg.get("timeout", 30))

    def search(self, query: str, year: int | None) -> list[TorrentCandidate]:
        out: list[TorrentCandidate] = []
        url = f"{self.base}/search/{query.replace(' ', '%20')}/1/"
        try:
            r = fetch(url, timeout=self.timeout)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            rows = soup.select("table.table-list tbody tr, table tbody tr")
            for tr in rows:
                a = tr.select_one("td.name a:last-of-type, td.name a[href*='/torrent/']")
                if not a:
                    continue
                name = htmllib.unescape(a.get_text(" ", strip=True))
                if not title_matches(name, query, year):
                    continue
                href = a.get("href", "")
                page = href if href.startswith("http") else self.base + href
                tds = tr.find_all("td")
                seeds = leech = 0
                size = 0.0
                for td in tds:
                    txt = td.get_text(" ", strip=True).lower()
                    if txt.isdigit() and not seeds and not leech:
                        seeds = int(txt)
                    if "gb" in txt or "mb" in txt:
                        try:
                            v = float(re.findall(r"[\d.]+", txt)[0])
                            size = v * 1024 if "gb" in txt else v
                        except Exception:
                            pass
                out.append(TorrentCandidate(
                    source=self.name, title=name, year=year,
                    quality=(_QUAL.search(name).group(1).lower() if _QUAL.search(name) else ""),
                    kind="", size_mb=size, seeds=seeds, leechers=leech,
                    page_url=page, extra={"detail": page}))
        except Exception as e:
            log.debug("1337x search fail q=%r: %s", query, e)
        return out

    def resolve_detail(self, cand: TorrentCandidate) -> TorrentCandidate:
        """从详情页拿 magnet / .torrent 直链."""
        try:
            r = fetch(cand.page_url, timeout=self.timeout)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if href.startswith("magnet:?"):
                    cand.magnet = href
                elif re.search(r"/torrent/\d+/.*\.torrent$", href):
                    cand.torrent_url = href if href.startswith("http") else self.base + href
        except Exception as e:
            log.debug("1337x detail fail %s: %s", cand.page_url, e)
        return cand
