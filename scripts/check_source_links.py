#!/usr/bin/env python3
"""Check user-selected external BT site before each Bird Cinema publish.

This is reachability checking, NOT a safety, identity, copyright or search-result audit.
If blocked, record unverified without blocking the rest of the movie site.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "thepiratebay10.info"
BASE = "https://" + DOMAIN + "/"
CHECKS = {"homepage": BASE, "search": BASE + "search.php?q=The%20Raid%202%202014"}

def probe(url):
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; BirdCinemaLinkCheck/1.0)", "Accept": "text/html"})
        with urlopen(req, timeout=9) as resp:
            final = resp.geturl()
            content_type = resp.headers.get("Content-Type", "")
            valid = resp.status == 200 and urlparse(final).hostname == DOMAIN and "text/html" in content_type.lower()
            resp.read(2000)
            return {"verified": bool(valid), "http_status": resp.status, "same_host": urlparse(final).hostname == DOMAIN}
    except HTTPError as ex:
        return {"verified": False, "http_status": ex.code}
    except (URLError, TimeoutError, OSError, ValueError):
        return {"verified": False, "http_status": None}

def main():
    result = {"site": BASE, "checked_at_utc": datetime.now(timezone.utc).isoformat(), "scope": "network reachability only", "checks": {name: probe(url) for name, url in CHECKS.items()}}
    path = ROOT / "docs" / "source_status.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, status in result["checks"].items():
        print(name, "verified" if status["verified"] else "UNVERIFIED", status["http_status"])
    print("Reachability failure does not stop publishing; UI must mark uncertain links.")

if __name__ == "__main__":
    main()
