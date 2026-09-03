# PRODUCT.md — douban-movie-torrent-tracker

## 产品
自动追踪豆瓣高分（≥8.0）韩国/美国/欧洲电影，并在可达的 torrent 站点匹配片源，
把 .torrent/磁力产物落盘到本地监视目录。GitHub Actions 云端每日采集+解析，本地 launchd 每 24h 同步。

## 本文件覆盖的表面：movies/watch/index.html（torrent 清单报告页）
- **用户**：机主本人（开发者），中文界面。
- **场景（Operate）**：在已就绪的片单里快速找到想看的电影 → 复制磁力/确认文件已在监视目录。
- **内容**：每部"已拿到 torrent/磁力"的电影：中文名、英文名、年份、豆瓣评分、地区、
  画质(2160p/1080p/…)、类型(bluray/web)、体积、种子数、来源、磁力链接、本地文件名、豆瓣链接。
- **交互（用户已确认）**：搜索 + 画质/地区筛选 + 列排序；单文件离线可用，无外部资源。
- **视觉（用户已确认）**：深色影院风；高对比；画质徽章醒目。
- **生成方式**：python -m douban_tracker report [--out PATH]，数据 = 本地 SQLite 记录 ∪ torrents 分支 manifest（按 douban_id 合并）。每次 run_local.sh 后自动重建。
- **合规**：仅元数据/磁力；页面页脚带版权提示。

> 注：PRODUCT.md 由本次新增报告页时推断创建（用户一次问询确认风格与交互），假设已标注。
