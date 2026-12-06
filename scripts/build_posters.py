#!/usr/bin/env python3
"""Build a conservative poster catalogue for Bird Cinema.

Verified editorial poster URLs win. IMDb's public autosuggest is an optional
best-effort lookup for titles without a confirmed poster. Never guess an image.
The previous poster catalogue is reused when the lookup is unavailable.
"""
import json
import os
import re
import time
from difflib import SequenceMatcher
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DATA = ROOT / "data"


def key(title, year):
    return re.sub(r"\\s+", " ", str(title).strip()).casefold() + "|" + str(year)


def read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def lookup_imdb(title, year):
    """IMDb autocomplete returns title records with images (no account needed)."""
    slug = quote(title.strip(), safe="")
    prefix = quote(title.strip()[0].lower())
    url = "https://v3.sg.media-imdb.com/suggestion/" + prefix + "/" + slug + ".json"
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; BirdCinemaPosterBot/1.0)", "Accept": "application/json"})
    with urlopen(req, timeout=6) as response:
        data = json.loads(response.read(300000).decode("utf-8"))
    for result in data.get("d", []):
        name = result.get("l", "")
        released = result.get("y")
        image = (result.get("i") or {}).get("imageUrl", "")
        if not image.startswith("https://"):
            continue
        try:
            if abs(int(released) - int(year)) > 1:
                continue
        except (TypeError, ValueError):
            continue
        if SequenceMatcher(None, title.lower(), name.lower()).ratio() < .76:
            continue
        if str(result.get("q", "")).lower().startswith(("tv series", "tv mini", "tv episode")):
            continue
        return image
    return ""


def main():
    overrides = read(DATA / "poster_overrides.json", {"posters": {}}).get("posters", {})
    existing = read(DOCS / "posters.json", {"posters": {}}).get("posters", {})
    weekly = read(DOCS / "weekly.json", {"issues": []})
    regional = read(DOCS / "collections.json", {"groups": []})
    douban = read(DOCS / "douban.json", {"movies": []})
    creators = read(DOCS / "creators.json", {"groups": []})
    films = []
    for issue in weekly.get("issues", []):
        films.extend(issue.get("films", []))
    for group in regional.get("groups", []):
        for section in group.get("sections", []):
            films.extend(section.get("movies", []))
    films.extend(douban.get("movies", []))
    for group in creators.get("groups", []):
        for person in group.get("people", []):
            for field in ("notable_film", "recent_verified_film"):
                if isinstance(person.get(field), dict):
                    films.append(dict(person[field], original=person[field].get("title")))
    unique = {}
    for f in films:
        title = f.get("original") or f.get("title")
        year = f.get("year")
        if title and year:
            unique.setdefault(key(title, year), {"title": title, "year": year})
    posters = {k: v for k, v in existing.items() if k in unique and isinstance(v, dict) and str(v.get("url", "")).startswith("https://")}
    posters.update({k: v for k, v in overrides.items() if k in unique and isinstance(v, dict) and str(v.get("url", "")).startswith("https://")})
    max_new = max(0, int(os.getenv("BIRD_MAX_NEW_POSTER_LOOKUPS", "25")))
    attempts = 0
    for k, f in unique.items():
        if k in posters or attempts >= max_new:
            continue
        attempts += 1
        try:
            image_url = lookup_imdb(f["title"], f["year"])
            if image_url:
                posters[k] = {"url": image_url, "title": f["title"], "year": f["year"], "source": "IMDb suggestion; matched title and year"}
        except Exception:
            pass
        time.sleep(.08)
    DOCS.mkdir(exist_ok=True)
    (DOCS / "posters.json").write_text(json.dumps({"posters": posters, "total_candidates": len(unique), "verified_count": len(posters), "lookup_attempts": attempts}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Posters: {len(posters)}/{len(unique)} titles, attempted {attempts} new lookups. Missing posters have a clean fallback.")


if __name__ == "__main__":
    main()
