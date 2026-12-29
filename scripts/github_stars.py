#!/usr/bin/env python3
"""GitHub 新星 · 候选抓取（AI 前沿情报台）

用途：每天早六日报更新「GitHub 新星」栏目时，先用本脚本从 GitHub 官方 API 抓候选，
再由编辑（人或模型）按口径筛选 6–10 条、写一句中文说明，写入 digest 的 github 板块。

数据源：GitHub 官方 Search API（通过已登录的 gh CLI 调用，gh api search/repositories）。
星数 = 抓取时刻 API 返回的 stargazers_count，输出里记录 fetched_at（Asia/Shanghai）。

候选池（默认）：
  A. 近 30 天内创建、星数 >= --min-stars（默认 300），按星数降序，取前 --pages 页（每页 100）。
  B. 近 30 天内创建、带 AI 相关 topic（llm / ai-agents / mcp / agent-skills / coding-agents /
     developer-tools / local-llm / rag / inference 等），星数 >= --topic-min-stars（默认 100）。
  C. 可选 --growth：近 90 天内创建、近 7 天仍有推送、星数 >= --min-stars，用来补「近期涨星快」的项目。
     GitHub 官方 API 不提供历史星数，无法直接算增速；这里只作补充候选，是否「涨得快」由编辑结合
     前几期 github_stars 候选文件里的星数对比判断。

自动标记（flags，只提示不代替人工判断）：
  awesome      名称/描述含 awesome、curated list、资源合集
  adult        成人向关键词
  jailbreak    破甲 / jailbreak / 绕过限制类
  placeholder  仓库只有 README/论文 PDF 等、几乎没有代码（size 很小或根目录只有文档）
  low-fork     fork/star 比例极低（< 0.5%），疑似刷星，需人工看
  no-desc      没有 description（不一定剔除，看 README）
  not-ai       描述和 topics 里看不到 AI / 开发者工具关键词（仅提示）

用法：
  python3 scripts/github_stars.py                       # 输出到 stdout
  python3 scripts/github_stars.py -o /tmp/gh-cands.json # 写文件
  python3 scripts/github_stars.py --days 30 --growth
  python3 scripts/github_stars.py --readme owner/repo   # 打印某仓库 README 纯文本前段，便于写说明
"""
import argparse, datetime as dt, json, re, subprocess, sys, urllib.parse

AI_TOPICS = ["llm", "ai-agents", "ai-agent", "mcp", "agent-skills", "agent-skill", "coding-agents",
             "developer-tools", "local-llm", "rag", "inference", "claude-code", "codex", "ai"]
AI_WORDS = re.compile(r"\b(ai|llm|llms|agent|agents|agentic|mcp|model|models|gpt|claude|codex|gemini|qwen|"
                      r"inference|rag|embedding|diffusion|transformer|coding|developer|devtools|cli|sdk)\b|"
                      r"智能体|大模型|模型|开发者", re.I)
AWESOME = re.compile(r"awesome|curated (list|collection)|资源(列表|合集)|合集", re.I)
ADULT = re.compile(r"nsfw|uncensored|girlfriend|waifu|futa|adult|porn|hentai|18\+", re.I)
JAILBREAK = re.compile(r"jailbreak|破甲|破限|bypass", re.I)


def gh_json(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"gh api failed: {path}\n{r.stderr}")
    return json.loads(r.stdout)


def search(q, pages):
    out = []
    for p in range(1, pages + 1):
        qs = urllib.parse.urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": 100, "page": p})
        d = gh_json("search/repositories?" + qs)
        items = d.get("items", [])
        out.extend(items)
        if len(items) < 100:
            break
    return out


def flags_for(r):
    name = r["full_name"]
    desc = r.get("description") or ""
    topics = r.get("topics") or []
    text = " ".join([name, desc] + topics)
    f = []
    if AWESOME.search(name) or AWESOME.search(desc) or "awesome-list" in topics or "awesome" in topics:
        f.append("awesome")
    if ADULT.search(text):
        f.append("adult")
    if JAILBREAK.search(text):
        f.append("jailbreak")
    if r.get("size", 0) < 200:
        f.append("placeholder?")
    stars = r.get("stargazers_count", 0)
    if stars >= 500 and r.get("forks_count", 0) / max(stars, 1) < 0.005:
        f.append("low-fork")
    if not desc:
        f.append("no-desc")
    if not AI_WORDS.search(text):
        f.append("not-ai?")
    if r.get("archived"):
        f.append("archived")
    if r.get("fork"):
        f.append("fork")
    return f


def readme(repo):
    r = subprocess.run(["gh", "api", f"repos/{repo}/readme", "-H", "Accept: application/vnd.github.raw"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(r.stderr)
    t = re.sub(r"<[^>]+>", " ", r.stdout)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    print(t[:4000])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--min-stars", type=int, default=300)
    ap.add_argument("--topic-min-stars", type=int, default=100)
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--growth", action="store_true")
    ap.add_argument("-o", "--output")
    ap.add_argument("--readme")
    a = ap.parse_args()
    if a.readme:
        return readme(a.readme)

    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    since = (now.date() - dt.timedelta(days=a.days)).isoformat()
    queries = [("new", f"created:>={since} stars:>={a.min_stars}", a.pages)]
    for t in AI_TOPICS:
        queries.append((f"topic:{t}", f"created:>={since} topic:{t} stars:>={a.topic_min_stars}", 1))
    if a.growth:
        since90 = (now.date() - dt.timedelta(days=90)).isoformat()
        pushed7 = (now.date() - dt.timedelta(days=7)).isoformat()
        queries.append(("growth", f"created:>={since90} pushed:>={pushed7} stars:>={a.min_stars}", 1))

    pool = {}
    for label, q, pages in queries:
        for r in search(q, pages):
            k = r["full_name"]
            if k not in pool:
                pool[k] = {
                    "repo": k,
                    "url": r["html_url"],
                    "stars": r["stargazers_count"],
                    "forks": r["forks_count"],
                    "language": r.get("language"),
                    "created": r["created_at"][:10],
                    "pushed": r["pushed_at"][:10],
                    "license": (r.get("license") or {}).get("spdx_id"),
                    "description": r.get("description"),
                    "topics": r.get("topics") or [],
                    "size_kb": r.get("size"),
                    "owner_type": (r.get("owner") or {}).get("type"),
                    "queries": [],
                }
                pool[k]["flags"] = flags_for(r)
            pool[k]["queries"].append(label)
    cands = sorted(pool.values(), key=lambda x: -x["stars"])
    res = {
        "fetched_at": now.strftime("%Y-%m-%d %H:%M Asia/Shanghai"),
        "window_days": a.days,
        "created_since": since,
        "queries": [q for _, q, _ in queries],
        "count": len(cands),
        "candidates": cands,
    }
    s = json.dumps(res, ensure_ascii=False, indent=2) + "\n"
    if a.output:
        open(a.output, "w", encoding="utf-8").write(s)
        print(f"github_stars: {len(cands)} candidates → {a.output} (fetched {res['fetched_at']})", file=sys.stderr)
    else:
        sys.stdout.write(s)


if __name__ == "__main__":
    main()
