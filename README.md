# douban-movie-torrent-tracker（豆瓣高分电影追踪 · .torrent 自动抓取）

持续追踪豆瓣上 **高评分（默认 ≥ 8.0）的韩国 / 美国 / 欧洲电影**，自动去可用的
torrent 站点（YTS / 1337x / EZTV 等）搜索匹配片源，并把 `.torrent` 文件 / 磁力链接
自动放进本地监视目录。**开发与调度托管在 GitHub**，项目同时利用本地网络（可访问豆瓣）
与 GitHub Actions（海外出口，可访问 1337x / yts.mx）形成互补。

> ⚠️ 版权提示：本工具只抓取 `.torrent` 元数据与磁力链接，不下载影片内容。
> P2P 下载可能涉及版权，请仅用于你拥有权利或法律允许的内容，风险自负。

## 架构

```
┌──────────────────────── 本地 (macOS/Linux, cron/launchd) ────────────────────────┐
│ ① douban collect   豆瓣高分榜单 + 新片扫描(按地区tag, 过滤 rating≥8)             │
│ ② subject detail   免登录接口补全: 中文名/原文名/年份/地区 → SQLite + watchlist.json│
│ ③ local resolve    yts.rs(搜索+元数据) / eztvx → 下载 .torrent 或降级 .magnet      │
│ ④ pull-gh          git fetch origin/torrents → 复制 Actions 抓到的 .torrent        │
└────────────────────────────────────────────────────────────────────────────────────┘
                              │ watchlist.json (commit 到 main)
                              ▼
┌──────────────────────── GitHub Actions (每日 UTC 03:23, 海外出口) ────────────────┐
│ 读 watchlist.json → yts.mx API / 1337x / EZTV 搜索 → 下载真实 .torrent            │
│ → 强推 orphan 分支 torrents/（manifest.json + *.torrent/*.magnet）                 │
└────────────────────────────────────────────────────────────────────────────────────┘
```

本地把 `movies/watch/`（或配置的 torrent 客户端监视目录）交给任意客户端
（qBittorrent / Transmission 等）即可自动入库。

## 快速开始（本地）

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 手动跑一次完整流水线（采集→解析→下载）
.venv/bin/python -m douban_tracker run --limit 30
# 常用子命令: collect / resolve / status / export / pull-gh
.venv/bin/python -m douban_tracker status
ls movies/watch/            # 看抓到的 .torrent / .magnet
```

编辑根目录 `config.json`：

| 配置 | 含义 |
|---|---|
| douban.min_rating | 高分阈值（默认 8.0） |
| douban.hot_tags | 高分榜扫描的地区标签：美国 / 韩国 / 欧洲（豆瓣原生聚合标签） |
| douban.recent_sweep.countries | 新片按时间扫描的国家/地区列表 |
| douban.request_delay | 豆瓣请求间隔（秒），别设太小人道一点 |
| tmdb_api_key | (可选) TMDB 免费 key；韩文/俄文等非拉丁原名的电影用它换英文片名 |
| torrent.sources.*.base | 各源地址；可按网络环境替换镜像 |
| torrent.download_dir | .torrent/.magnet 落盘目录（= 客户端监视目录） |
| watch_dir | 若与 download_dir 不同可单独指定客户端监视目录 |

## GitHub 侧设置（已含于仓库，云端自续闭环）

- `.github/workflows/collect.yml` —— 每天 UTC 01:11 在 Actions 上跑豆瓣采集（豆瓣对 Actions 出口可达），
  增量更新 `data/watchlist.json` 并由 dmt-bot 自动提交回 main；**即使本机不开机，追踪也持续进行**。
- 同步到本地：`git pull` 后执行 `python -m douban_tracker seed` 把 watchlist 回灌本地库。
- **片单报告**：`python -m douban_tracker report` 在监视目录生成 `movies/watch/index.html`（深色、可搜索/按画质与地区筛选/排序/一键复制磁力，单文件离线可用）；每次本地定时任务后自动重建。

- `.github/workflows/nightly.yml` —— 每天 UTC 03:23 在 Actions 海外出口解析并下载
  真实 .torrent（yts.mx API + 1337x + EZTV），结果强推 `torrents` 分支；
  也可 `workflow_dispatch` 手动触发（输入 limit 控制数量）。
- `.github/workflows/connectivity.yml` —— 手动触发，探测各站点在 Actions 出口的可用性。
- 用法：本地跑一次 `run` 提交 watchlist 到 main 后，触发 nightly 即可；
  之后本地 `pull-gh` 取回 .torrent。

## 定时调度（本地，macOS 示例；可选增强）

> 说明：本项目位于 `~/Documents` 下时，launchd 拉起的 bash 会受 macOS TCC（文稿文件夹隐私）拦截，
> 报 `Operation not permitted`。若需本地定时，任选其一：
> 1) 把仓库移出 Documents（如 `~/douban-movie-torrent-tracker`）后运行安装脚本；
> 2) 在 系统设置→隐私与安全性→完全磁盘访问 中给 `/bin/bash` 授权；
> 3) 不装本地定时，仅依赖上面两个 Actions 定时任务 + 手动 `pull-gh`。

```bash
./scripts/install_launchd.sh 21600   # 每 6 小时跑一次(默认)
./scripts/uninstall_launchd.sh
# Linux 可 crontab -e: 0 */6 * * * /path/to/douban-movie-torrent-tracker/scripts/run_local.sh
```

日志: `data/run.log`；状态: `data/state.sqlite3`；对外快照: `data/watchlist.json`（已提交）。

## 匹配规则要点

- 豆瓣 subject_abstract 标题形如 `奥德赛 The Odyssey (2026)`：中文名 + 原文名 + 年份；
  原文为拉丁字母时直接作为搜索词；韩文/俄文等需要 TMDB key 换英文名（否则该片只追踪不抓取）。
- 年份做硬约束（±2 年），避免同名词张冠李戴；
- **选片规则：在体积 ≤ `torrent.max_size_gb`（默认 20 GB）的候选中选分辨率最高者**
  （2160p→1080p→720p…），同分辨率再比 bluray/web 与种子数；体积未知者仅作兜底；
  更新配置后用 `resolve --force`（本地）或触发 nightly（CI）重选。
- **当前网络现实**（可按环境改 `config.json` 的 sources）：
  - 本地(中国大陆)：豆瓣 ✓、yts.rs ✓（搜索+元数据）、eztvx ✓；yts.mx/1337x/TPB 直连不通。
  - GitHub Actions(海外)：douban ✓、yts.rs ✓、thepiratebay.org ✓；yts.mx 文件域名 DNS 解析失败、
    1337x/eztvx 被 Cloudflare 拦(403)。
  - 因此两侧目前主要产出 `.magnet`（含 info-hash + 公共 trackers，任何客户端可加）；
    `.torrent` 文件直链在任一侧可达时（如换镜像/代理）会自动优先保存。

## 目录

```
douban_tracker/
  cli.py           命令行入口 (python -m douban_tracker ...)
  pipeline.py      端到端流水线编排
  douban.py        豆瓣榜单/新片/详情(subject_abstract)
  db.py            SQLite 状态
  watchlist.py     watchlist.json 导出
  downloader.py    .torrent 落盘 / 磁力降级
  gh.py            GitHub Actions 解析 + torrents 分支拉取
  sources/         yts / eztv / l337x / piratebay 适配器
scripts/           run_local.sh / install_launchd.sh
.github/workflows/ nightly.yml / connectivity.yml
config.json        全部可调参数
```

## 全球电影精选 + 豆瓣高分网页（2026-12）

- 源数据：`data/weekly_recommendations.json`（人工核实的每周电影精选；每期 8–12 部；禁止跨期重复），以及 `data/watchlist.json`（原有豆瓣追踪数据）。
- 网页：`docs/index.html`，使用 `docs/weekly.json`、`docs/douban.json`，有本周精选、豆瓣高分、历史片单、搜索、评分筛选。观影反馈仅存当前浏览器 localStorage，不跨设备同步。
- 同步脚本：`python scripts/sync_site.py`，校验每期片单并根据豆瓣数据重建静态 JSON。
- Actions：`.github/workflows/movie-site.yml`，在数据更新时以及每周六北京时间 10:15 重新构建和尝试发布网页。**重新构建并不自动产生新的电影精选**；需要审核后向 weekly_recommendations.json 添加新一期，页面只会显示真实日期。过期超过 8 天会明确警告。
- **GitHub Pages 启用步骤**：进入 Settings → Pages，在 Build and deployment 中选择 **GitHub Actions** 作为来源；随后重跑 `movie-site` 工作流。此仓库为 private，Pages 可用性受 GitHub 套餐与仓库设置限制。不要在未检查源数据版权和个人隐私前直接把整个仓库设为 public。
- 源码与静态文件已进入 GitHub 仓库，不代表 Pages 必然已上线；验证请查看 Actions 的 deploy job 是否成功。
- 原有 Torrent 处理、nightly-torrents 和本地离线报告保持原样；新站仅展示豆瓣元数据和合法观看渠道，不公开磁力链接。


### 近五年豆瓣优质电影（2026-12-05 调整）

- 不限定豆瓣 Top 250。新增「近五年高分」频道，通过豆瓣电影搜索按多个国家/地区、评分 7.5 分以上及最近五个完整日历年份（当年及前四年）扫描；实际可收录数量取决于豆瓣接口可访问性和页数限制。
- 网站「豆瓣高分」默认按近五年、评分 ≥7.5 展示，按年份降序、同年评分降序，可切换近三年、当年或全部年份，并可按评分筛选。
- 保留原有近一年热门、题材和高分经典等采集频道以及原有 Torrent 元数据流程，不会删除旧记录。新频道首次运行后才会逐步扩充数据，**前端筛选变更不等于豆瓣已采集完成**。
- 全球电影精选与豆瓣数据保持独立：精选是人工核实的每周 8–12 部；豆瓣是自动采集的高分候选，两者会有交集但不互相覆盖。


### Mac 本地 index.html 自动同步（2026-12-06）

**目标 URL**：`file:///Users/qianyifeng/douban-movie-torrent-tracker/movies/watch/index.html`。

GitHub Actions 成功部署后，Pages 发布完整离线版本 `bird-cinema-offline.html`。Mac 通过独立 `launchd` 每 900 秒（15 分钟）检查最新版本，将其**原子替换**为上述本机 `index.html`（运行中、登录后及唤醒后均可按系统调度同步）。断网时保留旧版，日志写入 `data/cinema-sync.log`。不需要一直开着浏览器，也不需要常驻服务器。

Mac **仅需安装一次**（目录必须是本机实际克隆位置）：

```bash
cd /Users/qianyifeng/douban-movie-torrent-tracker
git pull --ff-only origin main
bash scripts/install_cinema_sync.sh
bash scripts/sync_cinema_html.sh
open movies/watch/index.html
```

`scripts/install_cinema_sync.sh` 只安装网页同步，不改变已有的每日 Torrent 定时任务。`scripts/run_local.sh` 以后把 Torrent 传统清单写到 `movies/watch/torrent-index.html`，不再覆盖新的电影网站 `index.html`。首次同步会对旧 `index.html` 自动备份为 `torrent-index.html`（如果此前不存在）。旧版内容与 magnet 数据不会无意丢失。

**注意**：GitHub Pages 无法主动向关机/离线的 Mac 推送文件；Mac 必须开机联网且一次性安装本地 Agent 才能完成自动同步。GitHub 重新生成并成功部署后，Mac 下次检测才会更新。同步读取的是 GitHub Pages 发布成果，而非尚未部署成功的源文件。每周精选的人工编辑仍需独立写入 `data/weekly_recommendations.json`。
