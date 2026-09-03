"""命令行入口: python -m douban_tracker [cmd]"""
import argparse, json, logging, sys
from pathlib import Path

from .config import Config

def main(argv=None):
    ap = argparse.ArgumentParser(prog="dmt", description="豆瓣高分电影追踪 + torrent 抓取")
    ap.add_argument("--config", default=None)
    ap.add_argument("--debug", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="完整本地流水线: 采集+详情+解析+下载")
    p_run.add_argument("--no-resolve", action="store_true")
    p_run.add_argument("--no-recent", action="store_true")
    p_run.add_argument("--limit", type=int, default=30)

    p_col = sub.add_parser("collect", help="仅采集榜单并入库/导出 watchlist")
    p_col.add_argument("--no-recent", action="store_true")

    p_res = sub.add_parser("resolve", help="对未命中电影解析+下载 torrent")
    p_res.add_argument("--limit", type=int, default=30)
    p_res.add_argument("--force", action="store_true", help="忽略已有记录按新规则重新选择")
    p_res.add_argument("--gh", action="store_true", help="GitHub Actions 环境(启用海外源)")
    p_res.add_argument("--out", default=None)

    sub.add_parser("status", help="状态概览")
    sub.add_parser("export", help="导出 watchlist.json")

    p_ghc = sub.add_parser("gh-collect", help="CI: 用 watchlist 播种后豆瓣采集并导出")

    p_seed = sub.add_parser("seed", help="把 data/watchlist.json 回灌进本地状态库(无网络)")

    p_rep = sub.add_parser("report", help="生成 torrent 片单 HTML(movies/watch/index.html)")

    p_wk = sub.add_parser("wiki-enrich", help="维基百科补英文名(需海外网络)")
    p_wk.add_argument("--limit", type=int, default=50)
    p_rep.add_argument("--out", default=None, help="输出路径, 默认 movies/watch/index.html")

    p_gh = sub.add_parser("gh-resolve", help="CI: 用 watchlist 播种并海外解析下载")
    p_gh.add_argument("--limit", type=int, default=250)
    p_gh.add_argument("--out", default="out")

    p_pull = sub.add_parser("pull-gh", help="拉取 origin/torrents 分支产物到下载目录")
    p_pull.add_argument("--dest", default=None)

    p_re = sub.add_parser("reclassify", help="重新拉详情并剔除电视剧条目")
    p_re.add_argument("--limit", type=int, default=2000)
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = Config.load(args.config)

    from .pipeline import Pipeline
    pl = Pipeline(cfg)
    try:
        if args.cmd == "run":
            summary = pl.run(do_resolve=not args.no_resolve, recent=not args.no_recent,
                             limit=args.limit)
            print(json.dumps(summary, ensure_ascii=False, indent=1))
        elif args.cmd == "collect":
            col = pl.collect(recent=not args.no_recent)
            en = pl.enrich_titles()
            from .watchlist import export_watchlist
            p = export_watchlist(pl.store, cfg.state_dir())
            print(json.dumps({"collect": col, "enriched": en, "watchlist": str(p)},
                             ensure_ascii=False, indent=1))
        elif args.cmd == "resolve":
            env = "gh" if args.gh else "local"
            out = pl.resolve_and_download(limit=args.limit, force=args.force, env=env)
            if args.out:
                from .watchlist import load_watchlist
                manifest = load_watchlist(cfg.state_dir())
                outp = Path(args.out); outp.mkdir(parents=True, exist_ok=True)
                (outp / "manifest.json").write_text(
                    json.dumps([m.get("torrent") for m in manifest if m.get("torrent")],
                               ensure_ascii=False, indent=1), encoding="utf-8")
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif args.cmd == "wiki-enrich":
            from .wiki_titles import enrich_store
            print(json.dumps(enrich_store(pl.store, args.limit), ensure_ascii=False))
        elif args.cmd == "report":
            from pathlib import Path as _P
            from .report import generate_report
            out = _P(args.out) if args.out else cfg.resolve_path(cfg.get("torrent.download_dir", "movies/watch")) / "index.html"
            p2 = generate_report(cfg, pl.store, out)
            print(json.dumps({"report": str(p2)}, ensure_ascii=False))
        elif args.cmd == "seed":
            from .watchlist import load_watchlist
            docs = load_watchlist(cfg.state_dir())
            try:
                from .prestige import import_people
                import_people(pl.store, cfg.state_dir())
            except Exception:
                pass
            n = 0
            for m in docs:
                m.setdefault("wanted", True)
                pl.store.upsert_movie(m)
                n += 1
            print(json.dumps({"seeded": n, "downgraded_old": pl.apply_min_year()}, ensure_ascii=False))
        elif args.cmd == "gh-collect":
            from .gh import gh_collect
            res = gh_collect()
            print(json.dumps(res, ensure_ascii=False, indent=1))
        elif args.cmd == "gh-resolve":
            from .gh import gh_resolve
            res = gh_resolve(args.limit, args.out)
            print(json.dumps(res, ensure_ascii=False, indent=1))
        elif args.cmd == "pull-gh":
            from .gh import pull_gh_torrents
            dest = Path(args.dest) if args.dest else cfg.resolve_path(
                cfg["torrent"].get("download_dir", "downloads/watch"))
            res = pull_gh_torrents(cfg, dest)
            print(json.dumps(res, ensure_ascii=False, indent=1))
        elif args.cmd == "reclassify":
            res = pl.reclassify(limit=args.limit)
            from .watchlist import export_watchlist
            export_watchlist(pl.store, cfg.state_dir())
            print(json.dumps(res, ensure_ascii=False, indent=1))
        elif args.cmd == "status":
            st = {"total_wanted": len(pl.store.movies(wanted_only=True)),
                  "with_torrent": len(pl.store.movies(wanted_only=True, with_torrent=True)),
                  "without_torrent": len(pl.store.movies(wanted_only=True, with_torrent=False))}
            print(json.dumps(st, ensure_ascii=False, indent=1))
        elif args.cmd == "export":
            from .watchlist import export_watchlist
            p = export_watchlist(pl.store, cfg.state_dir())
            print(p)
    finally:
        pl.close()

if __name__ == "__main__":
    sys.exit(main())
