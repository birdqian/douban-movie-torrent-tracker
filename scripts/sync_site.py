#!/usr/bin/env python3
"""Validate curated weekly selections and rebuild static GitHub Pages JSON.

This script never invents new editorial recommendations. A new issue must be
reviewed and added to data/weekly_recommendations.json beforehand.
"""
import json
from pathlib import Path
from datetime import date

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DOCS = ROOT / "docs"

def main():
    document = json.loads((DATA / "weekly_recommendations.json").read_text("utf-8"))
    issues = document.get("issues", [])
    if not issues:
        raise ValueError("No weekly issues")
    seen_dates = set()
    seen_movies = set()
    for issue in sorted(issues, key=lambda x: x["issue_date"]):
        day = issue["issue_date"]
        date.fromisoformat(day)
        if day in seen_dates:
            raise ValueError(f"Duplicate issue date: {day}")
        seen_dates.add(day)
        films = issue.get("films", [])
        if not 8 <= len(films) <= 12:
            raise ValueError(f"{day}: expected 8-12 films, got {len(films)}")
        for film in films:
            for field in ("title", "original", "year", "summary", "why", "status", "link", "source"):
                if not film.get(field):
                    raise ValueError(f"{day}: missing {field} in film {film.get('title')}")
            if not (film.get("director") or film.get("cast")):
                raise ValueError(f"{day}: missing both director and cast in {film['title']}")
            key = (film["original"].casefold().strip(), film["year"])
            if key in seen_movies:
                raise ValueError(f"Repeated movie across issues: {film['original']}")
            seen_movies.add(key)
            for field in ("link", "source"):
                if not film[field].startswith("https://"):
                    raise ValueError(f"{day}: must use HTTPS in {field}")
    watch = json.loads((DATA / "watchlist.json").read_text("utf-8"))
    movies = []
    for m in watch.get("movies", []):
        actors = m.get("actors", [])
        if isinstance(actors, str):
            try:
                actors = json.loads(actors)
            except (ValueError, TypeError):
                actors = []
        if not isinstance(actors, list):
            actors = []
        movies.append({
            "id": m.get("douban_id"),
            "title": m.get("zh_title", ""),
            "original": m.get("en_title", ""),
            "year": m.get("year"),
            "rating": m.get("rating"),
            "region": m.get("region"),
            "genres": m.get("types") or [],
            "people": (m.get("directors") or [])[:2] + actors[:2],
            "source": m.get("douban_url") or ("https://movie.douban.com/subject/" + str(m.get("douban_id")) + "/"),
            "hasTorrent": bool(m.get("torrent"))
        })
    regional = json.loads((DATA / "regional_collections.json").read_text("utf-8"))
    for group in regional.get("groups", []):
        for section in group.get("sections", []):
            for film in section.get("movies", []):
                if not 2022 <= int(film.get("year", 0)) <= 2026:
                    raise ValueError("Regional movie outside 2022-2026: " + str(film.get("title")))
                for field in ("title", "original", "source", "evidence", "summary"):
                    if not film.get(field):
                        raise ValueError("Regional movie missing " + field + ": " + str(film))
    creators = json.loads((DATA / "creators_watchlist.json").read_text("utf-8"))
    for group in creators.get("groups", []):
        for person in group.get("people", []):
            for field in ("name", "original", "role", "focus", "evidence_url"):
                if not person.get(field):
                    raise ValueError("Creator missing " + field + ": " + str(person))
            if not person["evidence_url"].startswith("https://"):
                raise ValueError("Invalid creator source: " + person["name"])
    DOCS.mkdir(exist_ok=True)
    (DOCS / "weekly.json").write_text(json.dumps({"issues": sorted(issues, key=lambda i: i["issue_date"], reverse=True)}, ensure_ascii=False, indent=2) + "\n", "utf-8")
    (DOCS / "douban.json").write_text(json.dumps({"updated_at": watch.get("updated_at"), "count": len(movies), "movies": movies}, ensure_ascii=False, indent=2) + "\n", "utf-8")
    (DOCS / "collections.json").write_text(json.dumps(regional, ensure_ascii=False, indent=2) + "\n", "utf-8")
    (DOCS / "creators.json").write_text(json.dumps(creators, ensure_ascii=False, indent=2) + "\n", "utf-8")
    (DOCS / ".nojekyll").touch()
    print(f"Built {len(issues)} editorial issue(s), {len(movies)} Douban entries")
    print("Editorial freshness remains tied to actual issue_date, NOT build time.")

if __name__ == "__main__":
    main()
