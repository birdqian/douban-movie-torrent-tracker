"""GitHub Actions 辅助: 从 data/watchlist.json 初始化临时库并解析下载."""
import json
import logging
from pathlib import Path
from typing import Any

from .config import Config
from .pipeline import Pipeline
from .watchlist import load_watchlist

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

def _git(args: list[str], cwd: Path, text: bool = True) -> str:
    import subprocess
    r = subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=text)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(map(str, args))}: {r.stderr[:300]}")
    return r.stdout

def pull_gh_torrents(cfg: Config, dest_dir: Path) -> dict[str, Any]:
    """拉取 origin/torrents 分支产物 -> dest (默认 downloads/watch)."""
    import subprocess, tarfile, tempfile
    root = cfg.root()
    branch = cfg.get("gh_artifact_branch", "torrents")
    _git(["fetch", "--depth=1", "origin", branch + ":refs/remotes/origin/" + branch], root)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        tar_path = root / ".git" / "dmt_torrents.tar"
        subprocess.run(["git", "archive", "--format=tar", "-o", str(tar_path),
                        "refs/remotes/origin/" + branch], cwd=str(root), check=True)
        with tarfile.open(tar_path, "r") as tf:
            tf.extractall(tmp)
        tar_path.unlink(missing_ok=True)
        src_dir = tmp / "torrents"
        copied, magnet, torrent = [], 0, 0
        dest_dir.mkdir(parents=True, exist_ok=True)
        if src_dir.exists():
            for f in sorted(src_dir.iterdir()):
                if not f.is_file() or f.name in ("manifest.json", "index.txt"):
                    continue
                out = dest_dir / f.name
                out.write_bytes(f.read_bytes())
                copied.append(str(out))
                if f.suffix == ".magnet":
                    magnet += 1
                else:
                    torrent += 1
        return {"files_copied": len(copied), "torrent": torrent, "magnet": magnet,
                "dest": str(dest_dir)}
