#!/usr/bin/env python3
"""Export the GitHub Pages cinema dashboard to a single, offline HTML file.

The original movies/watch/index.html torrent report is never overwritten.
Run from any working directory:
  python3 scripts/export_offline_site.py
  python3 scripts/export_offline_site.py --out /path/to/my-movies.html
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DEFAULT_OUT = ROOT / "movies" / "watch" / "bird-cinema.html"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    page = (DOCS / "index.html").read_text(encoding="utf-8")
    weekly = json.loads((DOCS / "weekly.json").read_text(encoding="utf-8"))
    douban = json.loads((DOCS / "douban.json").read_text(encoding="utf-8"))
    collections = json.loads((DOCS / "collections.json").read_text(encoding="utf-8"))
    creators = json.loads((DOCS / "creators.json").read_text(encoding="utf-8"))
    posters = json.loads((DOCS / "posters.json").read_text(encoding="utf-8"))
    source_status = json.loads((DOCS / "source_status.json").read_text(encoding="utf-8"))
    # Avoid script end-tag injection and keep all film data inside one HTML file.
    def js(data):
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    original = 'let weekly={issues:[]}, douban={movies:[]}, collections={groups:[]}, creators={groups:[]}, posters={posters:{}}, sourceStatus={checks:{}}, tab="weekly";'
    replacement = 'const INLINE_WEEKLY=' + js(weekly) + ';\nconst INLINE_DOUBAN=' + js(douban) + ';\nconst INLINE_COLLECTIONS=' + js(collections) + ';\nconst INLINE_CREATORS=' + js(creators) + ';\nconst INLINE_POSTERS=' + js(posters) + ';\nconst INLINE_SOURCE_STATUS=' + js(source_status) + ';\n' + original
    if page.count(original) != 1:
        raise RuntimeError("Unable to locate dashboard state initialization")
    page = page.replace(original, replacement)
    for file, variable in (("weekly.json", "INLINE_WEEKLY"), ("douban.json", "INLINE_DOUBAN"), ("collections.json", "INLINE_COLLECTIONS"), ("creators.json", "INLINE_CREATORS"), ("posters.json", "INLINE_POSTERS"), ("source_status.json", "INLINE_SOURCE_STATUS")):
        old = 'fetch("./' + file + '",{cache:"no-store"})'
        new = 'Promise.resolve({ok:true,json:()=>Promise.resolve(' + variable + ')})'
        if page.count(old) != 1:
            raise RuntimeError(f"Unable to locate fetch for {file}")
        page = page.replace(old, new)
    out = args.out.expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    # Never overwrite the legacy torrent report.
    legacy = (ROOT / "movies" / "watch" / "index.html").resolve()
    if out == legacy:
        parser.error("Refusing to overwrite movies/watch/index.html (existing torrent report)")
    out.write_text(page, encoding="utf-8")
    print(f"Offline cinema HTML: {out} ({len(weekly.get('issues', []))} issues, {len(douban.get('movies', []))} Douban movies)")
    print("Open directly in Safari or Chrome (file:// works; no JSON fetch required).")

if __name__ == "__main__":
    main()
