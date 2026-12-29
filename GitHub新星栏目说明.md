# GitHub 新星栏目说明

2026-12-29 按用户要求新增（「每天在情报台里单独列一栏，从 GitHub 上找比较新、有用、星数比较高的东西」）。
栏目随早六日报（及 08:00 补刀）每天更新，不另开推站时刻。

## 数据

日报数据 `digest.json` 与 `digest-YYYY-MM-DD.json` 新增同级板块 `github`（两份必须同步）：

```json
"github": {
  "date": "2026-12-29",
  "fetched_at": "2026-12-29 23:15 Asia/Shanghai",
  "note": "可选",
  "items": [
    {"repo": "owner/name", "url": "https://github.com/owner/name", "stars": 1234,
     "language": "Python", "created": "YYYY-MM-DD", "license": "MIT",
     "summary": "一句中文说明"}
  ]
}
```

历史日报没有该板块，不回补。

## 展示

- 完整日报页：在「生态动态」之后、页脚之前单独一节 `#sec-github`，标题「⭐ GitHub 新星」；页内目录 `.page-toc` 在「生态动态」后加「GitHub 新星」。
- Hub：在「日报时间线」Tab 的「今日精选」列表之后单独一块 `#ghStars`，展示最新一期；卡片沿用 newsitem 的边框、圆角、字阶与配色变量，暗色（跟随系统与手动深色）和窄屏（单列）均适配。
- 两处都由 `scripts/render_github_stars.py` 写入标记块（`<!-- github-stars:start -->` … `<!-- github-stars:end -->`），幂等。
- `hub.html` / `index.html` 的改动只发生在上述标记块；`window.HUB` 注入块不动，`build-hub` 不会冲掉本栏目。`index.html` 由 `scripts/sync-hub-index.sh` 从 hub.html 同步。

## 选品口径

1. 数据源只用 GitHub 官方 API（`gh api search/repositories`、`gh api repos/...`）。星数取抓取时刻 API 的 `stargazers_count`，并记录抓取时间（Asia/Shanghai）。不得凭记忆或第三方榜单填星数。
2. 候选：近 30 天内创建、与 AI / LLM / 智能体 / MCP / 开发者工具相关、星数高的仓库；可补充近 90 天内创建且近期仍活跃的项目（GitHub 官方 API 不提供历史星数，是否「涨星快」可与前几期候选文件对比）。
3. 剔除：awesome 列表或资源堆砌；成人向；破甲 / jailbreak / 绕过限制类；刷星可疑（如 fork 与 star 比例极低、几乎没有 issue 与代码）；无实质内容；只有 README 或论文 PDF 的占位仓库；已归档或 fork 仓库。
4. 每期 6–10 条，按星数降序。每条写：owner/repo 链接、星数、主语言、创建日期、许可证、一句中文说明（它是什么、为什么有用）。说明必须依据仓库 description 或 README，不编造；README 写明预览 / 演示 / 不适合生产的，要在说明里带上。
5. 许可证为空或 NOASSERTION 时页面显示「未标注」。
6. 与前一天重复：同一仓库可以连续上榜（星数每天刷新），但优先补入新出现的项目，避免整栏天天一样。

## 每日操作

```bash
cd /workspace/ai-daily-digest && git pull --rebase origin main
python3 scripts/github_stars.py -o /tmp/gh-cands-$(date +%F).json     # 抓候选
python3 scripts/github_stars.py --readme owner/repo                    # 看 README 写说明
# 筛选 6–10 条，写入 digest.json 与 digest-YYYY-MM-DD.json 的 github 板块（两者同步）
# 生成当天 AI日报-YYYY-MM-DD.html（沿用既有日报流程）
python3 scripts/render_github_stars.py          # 写入当天日报页与 hub.html
./scripts/sync-hub-index.sh                     # hub.html → index.html
python3 scripts/render_github_stars.py --check
node scripts/build-hub.mjs --check
node scripts/preflight-check.mjs
```

若当天没有合格候选，可不写 github 板块：日报页不出现该节，Hub 沿用最近一期带 github 的日报。
