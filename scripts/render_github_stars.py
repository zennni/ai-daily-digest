#!/usr/bin/env python3
"""GitHub 新星 · 渲染（AI 前沿情报台）

数据源：digest.json 的 "github" 板块（与 digest-YYYY-MM-DD.json 同步）。结构：
  "github": {
    "date": "YYYY-MM-DD",                  # 所属日报日期
    "fetched_at": "YYYY-MM-DD HH:MM Asia/Shanghai",  # 星数抓取时间
    "note": "可选，一句口径说明",
    "items": [
      {"repo": "owner/name", "url": "https://github.com/owner/name",
       "stars": 1234, "language": "Python" | null, "created": "YYYY-MM-DD",
       "license": "MIT" | null, "summary": "一句中文说明"}
    ]
  }

本脚本只在标记块内写入，幂等，可重复运行：
  1. AI日报-<date>.html：在「生态动态」</section> 与 <footer> 之间写入
     <!-- github-stars:start --> … <section id="sec-github"> … <!-- github-stars:end -->，
     并在 .page-toc 的「生态动态」之后、「↑ 顶部」之前加 <a href="#sec-github">GitHub 新星</a>，
     在 </style> 前加 <!-- github-stars:css --> 样式（含暗色）。
  2. hub.html：在「日报时间线」视图 #newsList 之后、</div> 之前写入同样的标记块（静态 HTML），
     样式加在 </style> 前。index.html 不直接改，随后跑 scripts/sync-hub-index.sh 同步。
     window.HUB 注入块不动；build-hub 只替换 HUB 注入块，不会冲掉本栏目。

用法：
  python3 scripts/render_github_stars.py            # 渲染 digest.json 对应日期
  python3 scripts/render_github_stars.py --check    # 只检查产物是否与 digest.json 一致
  python3 scripts/render_github_stars.py --date 2026-12-29
若 digest.json 没有 github 板块：日报页不动；Hub 沿用最近一期带 github 的 digest-*.json。
"""
import argparse, glob, html, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = "<!-- github-stars:start -->", "<!-- github-stars:end -->"
CSS_START, CSS_END = "/* github-stars:css:start */", "/* github-stars:css:end */"

DAILY_CSS = """
/* GitHub 新星栏目 */
#sec-github .gh-lead{font-size:12.5px;color:var(--muted);margin:-6px 0 12px}
#sec-github .gh-card h3{font-size:15px;word-break:break-all}
#sec-github .gh-card h3 a{color:var(--text);text-decoration:none}
@media (hover:hover){#sec-github .gh-card h3 a:hover{color:var(--primary);text-decoration:underline}}
#sec-github .gh-stars{display:inline-block;font-size:12px;font-weight:600;color:#92400e;background:#fef3c7;border:1px solid #fcd34d;border-radius:999px;padding:0 8px;margin-left:6px;vertical-align:middle;white-space:nowrap}
#sec-github .gh-meta{display:flex;flex-wrap:wrap;gap:4px 12px}
@media (prefers-color-scheme: dark){
  #sec-github .gh-stars{color:#fcd34d;background:#3b2f0b;border-color:#854d0e}
}
"""

HUB_CSS = """
/* GitHub 新星栏目（日报时间线 Tab 底部，静态块，由 scripts/render_github_stars.py 写入） */
#ghStars{margin-top:18px}
#ghStars .gh-lead{font-size:12.5px;color:var(--muted);margin:-6px 0 12px}
#ghStars .gh-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:var(--bc-gap,10px)}
#ghStars .gh-item{border:1px solid var(--line);border-radius:8px;padding:var(--bc-pad,12px);background:var(--card);display:flex;flex-direction:column;min-width:0}
#ghStars .gh-item h4{font-size:var(--bc-name-fs,13px);font-weight:700;line-height:1.3;margin-bottom:3px;word-break:break-all}
#ghStars .gh-item h4 a{color:var(--text);text-decoration:none}
#ghStars .gh-item p{font-size:var(--bc-meta-fs,12.5px);color:var(--ink-soft);line-height:1.45;margin-bottom:6px;word-break:break-word}
#ghStars .gh-item .meta{font-size:11.5px;color:var(--muted);margin-top:auto}
#ghStars .gh-stars{display:inline-block;font-size:11px;font-weight:600;color:#92400e;background:#fef3c7;border:1px solid #fcd34d;border-radius:999px;padding:0 7px;margin-left:5px;white-space:nowrap;vertical-align:middle}
#ghStars .gh-more{font-size:12px;margin-top:10px}
#ghStars .gh-more a{color:var(--primary);text-decoration:none}
@media (hover:hover){
  #ghStars .gh-item h4 a:hover{color:var(--primary);text-decoration:underline}
  #ghStars .gh-more a:hover{text-decoration:underline}
}
@media (max-width:760px){
  #ghStars .gh-grid{grid-template-columns:1fr}
}
@media (prefers-color-scheme: dark){
  html:not([data-theme="light"]) #ghStars .gh-stars{color:#fcd34d;background:#3b2f0b;border-color:#854d0e}
}
html[data-theme="dark"] #ghStars .gh-stars{color:#fcd34d;background:#3b2f0b;border-color:#854d0e}
"""


def rd(name):
    with open(os.path.join(ROOT, name), encoding="utf-8", newline="") as f:
        return f.read()


def wr(name, s):
    with open(os.path.join(ROOT, name), "w", encoding="utf-8", newline="") as f:
        f.write(s)


def e(x):
    return html.escape("" if x is None else str(x), quote=True)


def stars_fmt(n):
    return f"{int(n):,}"


def meta_bits(it):
    lang = it.get("language") or "—"
    lic = it.get("license")
    lic = "未标注" if lic in (None, "", "NOASSERTION", "none") else lic
    return lang, lic


def validate(g):
    items = g.get("items") or []
    if not (1 <= len(items) <= 12):
        raise SystemExit(f"github.items 数量异常：{len(items)}")
    for it in items:
        for k in ("repo", "url", "stars", "created", "summary"):
            if it.get(k) in (None, ""):
                raise SystemExit(f"github 条目缺字段 {k}: {it}")
        if not str(it["url"]).startswith("https://github.com/"):
            raise SystemExit(f"github 条目链接不是 github.com: {it['url']}")
        if not isinstance(it["stars"], int):
            raise SystemExit(f"stars 必须是整数: {it['repo']}")


def daily_block(g, nl):
    items = g["items"]
    out = [START, '<section id="sec-github">',
           f'<h2>⭐ GitHub 新星 <span class="count">共 {len(items)} 个</span></h2>',
           f'<p class="gh-lead">近 30 天内新建、星数较高的 AI／开发者开源项目；星数为 GitHub API 实时值，抓取于 {e(g.get("fetched_at", ""))}。'
           + (e(g["note"]) if g.get("note") else "") + "</p>"]
    for it in items:
        lang, lic = meta_bits(it)
        out += ['<div class="card gh-card">',
                f'<h3><a href="{e(it["url"])}" target="_blank" rel="noopener">{e(it["repo"])}</a>'
                f'<span class="gh-stars">★ {stars_fmt(it["stars"])}</span></h3>',
                f'<p>{e(it["summary"])}</p>',
                f'<div class="meta gh-meta"><span>主语言：{e(lang)}</span><span>创建：{e(it["created"])}</span>'
                f'<span>许可证：{e(lic)}</span><a href="{e(it["url"])}" target="_blank" rel="noopener">GitHub ↗</a></div>',
                "</div>"]
    out += ["</section>", END]
    return nl.join(out) + nl


def hub_block(g, nl):
    items = g["items"]
    date = g.get("date", "")
    link = f"AI日报-{date}.html#sec-github"
    out = [START, '<div id="ghStars">',
           f'<h2 class="sec" id="ghStarsHead">GitHub 新星 · {e(date)}（近 30 天新建的高星 AI／开发者项目）</h2>',
           f'<p class="gh-lead">星数为 GitHub API 实时值，抓取于 {e(g.get("fetched_at", ""))}。'
           + (e(g["note"]) if g.get("note") else "") + "</p>",
           '<div class="gh-grid">']
    for it in items:
        lang, lic = meta_bits(it)
        out += ['<div class="gh-item">',
                f'<h4><a href="{e(it["url"])}" target="_blank" rel="noopener">{e(it["repo"])}</a>'
                f'<span class="gh-stars">★ {stars_fmt(it["stars"])}</span></h4>',
                f'<p>{e(it["summary"])}</p>',
                f'<div class="meta">{e(lang)} · 创建 {e(it["created"])} · {e(lic)}</div>',
                "</div>"]
    out += ["</div>",
            f'<div class="gh-more"><a href="{e(link)}" target="_blank">在 {e(date)} 日报中查看 ↗</a></div>',
            "</div>", END]
    return nl.join(out) + nl


def upsert_marked(s, block, anchor_before, nl):
    """Replace existing marked block, else insert block right before anchor_before."""
    if START in s:
        i, j = s.index(START), s.index(END) + len(END)
        if s[j:j + len(nl)] == nl:
            j += len(nl)
        return s[:i] + block + s[j:]
    k = s.index(anchor_before)
    return s[:k] + block + s[k:]


def upsert_css(s, css, nl):
    block = CSS_START + nl + css.strip(nl).replace("\n", nl) + nl + CSS_END + nl
    if CSS_START in s:
        i, j = s.index(CSS_START), s.index(CSS_END) + len(CSS_END)
        if s[j:j + len(nl)] == nl:
            j += len(nl)
        return s[:i] + block + s[j:]
    k = s.index("</style>")
    return s[:k] + block + s[k:]


def render_daily(g, date):
    name = f"AI日报-{date}.html"
    s = rd(name)
    nl = "\r\n" if "\r\n" in s else "\n"
    s2 = upsert_css(s, DAILY_CSS, nl)
    s2 = upsert_marked(s2, daily_block(g, nl), "<footer", nl)
    toc_link = '<a href="#sec-github">GitHub 新星</a>'
    if toc_link not in s2:
        m = re.search(r'<a href="#sec-ecosystem">[^<]*</a>', s2)
        if not m:
            raise SystemExit(f"{name}: 找不到目录里的生态动态链接")
        s2 = s2[:m.end()] + nl + toc_link + s2[m.end():]
    return name, s, s2


def render_hub(g):
    s = rd("hub.html")
    nl = "\r\n" if "\r\n" in s else "\n"
    s2 = upsert_css(s, HUB_CSS, nl)
    anchor = '  <div id="newsList"></div>' + nl + "</div>"
    if START not in s2 and anchor not in s2:
        raise SystemExit("hub.html: 找不到 #newsList 所在视图的结束位置")
    if START in s2:
        s2 = upsert_marked(s2, hub_block(g, nl), None, nl)
    else:
        k = s2.index(anchor) + len('  <div id="newsList"></div>' + nl)
        s2 = s2[:k] + hub_block(g, nl) + s2[k:]
    return "hub.html", s, s2


def latest_github():
    d = json.loads(rd("digest.json"))
    if d.get("github"):
        return d["github"], d["meta"]["date"], True
    for p in sorted(glob.glob(os.path.join(ROOT, "digest-*.json")), reverse=True):
        x = json.loads(open(p, encoding="utf-8").read())
        if x.get("github"):
            return x["github"], x["meta"]["date"], False
    return None, None, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--date")
    a = ap.parse_args()
    g, gdate, in_latest = latest_github()
    if not g:
        print("render_github_stars: 没有任何 digest 含 github 板块，跳过")
        return
    validate(g)
    g = dict(g)
    g.setdefault("date", gdate)
    drift = 0
    jobs = []
    date = a.date or gdate
    daily = json.loads(rd("digest.json"))
    if daily.get("github") and (a.date is None or a.date == daily["meta"]["date"]):
        jobs.append(render_daily(daily["github"] | {"date": daily["meta"]["date"]}, daily["meta"]["date"]))
    elif a.date:
        dd = json.loads(rd(f"digest-{a.date}.json"))
        if dd.get("github"):
            jobs.append(render_daily(dd["github"] | {"date": a.date}, a.date))
    jobs.append(render_hub(g))
    for name, old, new in jobs:
        if old == new:
            print(f"OK {name}: GitHub 新星块已是最新")
        elif a.check:
            print(f"DRIFT {name}: GitHub 新星块与 digest 不一致")
            drift += 1
        else:
            wr(name, new)
            print(f"{name}: 已写入 GitHub 新星块（{len(g['items'])} 条，来源 {g.get('date')}）")
    if drift:
        sys.exit(2)
    if not a.check and any(n == "hub.html" for n, _, _ in jobs):
        print("提示：hub.html 改动后运行 ./scripts/sync-hub-index.sh 同步 index.html")


if __name__ == "__main__":
    main()
