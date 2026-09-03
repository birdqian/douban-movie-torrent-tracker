"""GitHub Actions 辅助: 从 data/watchlist.json 初始化临时库并解析下载."""
import json
import logging
from pathlib import Path
from typing import Any

from .config import Config
from .pipeline import Pipeline
from .watchlist import export_watchlist, load_watchlist

log = logging.getLogger("dmt.gh")

def gh_resolve(limit: int, out_dir: str) -> dict[str, Any]:
    """在 CI 上运行: 库为空 -> 用仓库内 watchlist 播种后 resolve."""
    cfg = Config.load()
    docs = load_watchlist(cfg.state_dir())
    pl = Pipeline(cfg)
    try:
        for m in docs:
            pl.store.upsert_movie(m)
        res = pl.resolve_and_download(limit=limit, env="gh")
        recs = pl.store.movies(wanted_only=True, with_torrent=True)
        manifest = []
        for r in recs:
            t = r.get("torrent") or {}
            manifest.append({
                "douban_id": r["douban_id"], "zh_title": r.get("zh_title"),
                "en_title": r.get("en_title"), "year": r.get("year"), "rating": r.get("rating"),
                "torrent": t,
            })
        outp = Path(out_dir)
        outp.mkdir(parents=True, exist_ok=True)
        (outp / "manifest.json").write_text(
            json.dumps({"count": len(manifest), "items": manifest}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        (outp / "index.txt").write_text(
            "\n".join(f"{x['douban_id']}\t{x.get('zh_title', '')}\t{(x.get('torrent') or {}).get('source', '')}"
                       for x in manifest), encoding="utf-8")
        return res
    finally:
        pl.close()

def gh_collect() -> dict[str, Any]:
    """CI 上运行: 用仓库内 watchlist 播种状态库 -> 豆瓣采集 -> 导出 watchlist.json."""
    cfg = Config.load()
    docs = load_watchlist(cfg.state_dir())
    pl = Pipeline(cfg)
    try:
        for m in docs:
            m.setdefault("wanted", True)
            pl.store.upsert_movie(m)
        # 维基百科补英文名(海外出口可达; 韩剧/欧陆片的中文名 -> 英文名) —— 先于名望构建,
        # 因为烂番茄查询依赖拉丁 en_title
        col: dict[str, Any] = {}
        try:
            from .wiki_titles import enrich_store
            col["wiki_en"] = enrich_store(pl.store, limit=250)
        except Exception as e:
            col["wiki_en"] = {"error": str(e)[:120]}
        # 主创阵容监控: 导入上轮名望人库 -> 增量构建(烂番茄查询) -> 导出
        try:
            from .prestige import build_pass, export_people, import_people
            from .rt import RTClient
            n_imp = import_people(pl.store, cfg.state_dir())
            pp = build_pass(pl.store, RTClient(), limit=60, fetch_actors=pl.dc.fetch_detail)
            export_people(pl.store, cfg.state_dir())
            pp["people_imported"] = n_imp
            pp["people_total"] = pl.store.people_count()
            pre = pp
        except Exception as e:
            pre = {"error": str(e)[:120]}
        col_recent = pl.collect(recent=True)
        col.update(col_recent)
        col["prestige"] = pre
        downgraded = pl.apply_min_year()
        if downgraded:
            col["downgraded_old"] = downgraded
        exp = export_watchlist(pl.store, cfg.state_dir())
        return {"collect": col, "watchlist": str(exp)}
    finally:
        pl.close()

def _gh_token() -> str:
    import os, subprocess
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not tok:
        try:
            tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
        except Exception:
            tok = ""
    if not tok:
        p = Path(__file__).resolve().parent.parent / "data" / ".gh_token"
        if p.exists():
            tok = p.read_text(encoding="utf-8").strip()
    if not tok:
        raise RuntimeError("需要 GH_TOKEN 或已登录的 gh CLI 才能 pull-gh")
    return tok

def pull_gh_torrents(cfg: Config, dest_dir: Path) -> dict[str, Any]:
    """用 GitHub REST API 拉取 origin/torrents 分支产物 -> dest (默认 downloads/watch)."""
    import base64
    import requests

    repo = cfg.get("github_repo", "")
    branch = cfg.get("gh_artifact_branch", "torrents")
    headers = {"Authorization": "Bearer " + _gh_token(),
               "Accept": "application/vnd.github+json",
               "User-Agent": "dmt-pull"}
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied, magnet, torrent = [], 0, 0
    r = requests.get(f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1",
                     headers=headers, timeout=30)
    r.raise_for_status()
    for item in r.json().get("tree") or []:
        if item.get("type") != "blob" or not item.get("path", "").startswith("torrents/"):
            continue
        rel = item["path"][len("torrents/"):]
        if "/" in rel or rel == "index.txt":
            continue
        br = requests.get(f"https://api.github.com/repos/{repo}/git/blobs/{item['sha']}",
                          headers=headers, timeout=30)
        br.raise_for_status()
        raw = base64.b64decode(br.json().get("content") or "")
        if rel == "manifest.json":
            cfg.state_dir().mkdir(parents=True, exist_ok=True)
            (cfg.state_dir() / "gh_manifest.json").write_bytes(raw)
            continue
        out = dest_dir / Path(rel).name
        out.write_bytes(raw)
        copied.append(str(out))
        if out.suffix == ".magnet":
            magnet += 1
        else:
            torrent += 1
    return {"files_copied": len(copied), "torrent": torrent, "magnet": magnet,
            "dest": str(dest_dir)}