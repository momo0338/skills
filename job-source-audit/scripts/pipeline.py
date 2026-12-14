#!/usr/bin/env python3
"""job-source-audit 确定性步骤：init / dedup / render / cleanup。"""
import argparse, json, re, shutil, sqlite3, sys, urllib.request
from datetime import datetime
from pathlib import Path

TMP_SUBDIR = "data/tmp/job-source-audit"

def load(p): return json.loads(Path(p).read_text(encoding="utf-8"))
def dump(p, o): Path(p).write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding="utf-8")

def keys(name, brand=""):
    ks = set()
    for s in [brand, name]:
        if not s: continue
        s = re.sub(r"(股份|有限责任|有限|集团|控股|公司|科技|网络|信息|技术|软件|数字|互联网|电子商务)+$", "", s)
        s = re.sub(r"^(北京|上海|广州|深圳|杭州|厦门|福建|江苏|浙江|湖南|湖北|天津|山东|武汉|长沙|南京|重庆|成都|海南|贵州|河南|辽宁|黑龙江|吉林|江西|安徽|河北|陕西|四川|广西|云南|山西|甘肃|内蒙古|新疆|西藏|宁夏|青海)(市|省)?", "", s)
        if len(s) >= 3: ks.add(s)
        # 榜单/名录常用「中国XX」全称，而稿件标题常写「XX」——去「中国」前缀再加一个 key
        s2 = re.sub(r"^中国", "", s)
        if len(s2) >= 3: ks.add(s2)
    full = re.sub(r"(有限责任公司|股份|有限公司|集团有限公司|公司)$", "", name)
    if len(full) >= 3: ks.add(full)
    return {k for k in ks if len(k) >= 3}

def cmd_dedup(a):
    comps = load(a.companies)
    con = sqlite3.connect("file:"+a.db+"?mode=ro", uri=True)
    cur = con.cursor()
    titles = []
    for sql in ["SELECT title FROM drafts WHERE title IS NOT NULL",
                "SELECT published_title FROM articles WHERE published_title IS NOT NULL"]:
        cur.execute(sql); titles += [x[0] for x in cur.fetchall()]
    con.close()
    written, notw = {}, []
    for r in comps:
        name = r.get("name", "") or r.get("short", "")
        ks = keys(name, r.get("short", "") or r.get("brand", ""))
        hits = []
        for t in titles:
            for k in ks:
                if k in t: hits.append({"title": t, "key": k}); break
        if hits: written[name] = hits[:3]
        else: notw.append(r)
    dump(a.out, {"written": written, "notw": notw})
    print("[dedup] %d companies -> written %d, notw %d" % (len(comps), len(written), len(notw)))

def cmd_render(a):
    d = load(a.findings)
    ok, sub, no, written = d.get("ok", []), d.get("sub", []), d.get("no", []), d.get("written", {})
    meta = d.get("meta", {})
    L = ["# " + meta.get("title", "招聘公告 · 官方公众号原文"), "",
         "> 检索时间：" + meta.get("as_of", "") + "｜名单源：" + meta.get("source_url", ""),
         "> 口径：只要单位自有官方号原文（mp.weixin.qq.com），中介/高校/第三方平台号一律剔除；每条均反查 nickname 核验。", "", "---", "",
         "## 〇、查重：已写过（从清单剔除）", "", "| 单位 | 命中标题 |", "|---|---|"]
    if isinstance(written, dict):
        witems = [(k, (v[0]["title"] if isinstance(v[0], dict) else v[0])) for k, v in written.items()]
    else:
        witems = [(k, "（查重命中，已写过）") for k in written]
    for k, t in witems:
        L.append("| " + str(k) + " | " + str(t)[:70] + " |")
    L += ["", "---", "", "## 一、官方公众号原文（已核验）", "",
          "| 单位名 | 公众号名 | 公告标题 | 发布日期 | 网申截止 | 可点击链接 |", "|---|---|---|---|---|---|"]
    for r in ok:
        L.append("| " + str(r.get("unit","")) + " | " + str(r.get("acct","")) + " | " + str(r.get("title","")).replace("|","\\|") + " | " + str(r.get("date","")) + " | " + str(r.get("deadline","未披露")) + " | [原文](" + str(r.get("url","")) + ") |")
    L += ["", "**小计：" + str(len(ok)) + " 条。**", "", "---", "", "## 二、子公司号 / 边缘项（未计入主表）", "",
          "| 单位名 | 公众号名 | 公告标题 | 发布日期 | 网申截止 | 说明 |", "|---|---|---|---|---|---|"]
    for r in sub:
        L.append("| " + str(r.get("unit","")) + " | " + str(r.get("acct","")) + " | " + str(r.get("title","")).replace("|","\\|") + " | " + str(r.get("date","")) + " | " + str(r.get("deadline","未披露")) + " | " + str(r.get("note","")) + " |")
    L += ["", "---", "", "## 三、只有官网源 / 未找到公众号原文", "", "| 单位名 | 情况说明 | 官网 / 权威源 |", "|---|---|---|"]
    for r in no:
        L.append("| " + str(r.get("unit","")) + " | " + str(r.get("reason","")) + " | " + str(r.get("site","")) + " |")
    L += ["", "---", "", "## 四、数据可靠性说明", "",
          "1. 公众号主体：主表 " + str(len(ok)) + " 条均用 mp_search.py content 反查 nickname 通过。",
          "2. 发布日期取自微信文章页顶部时间。",
          "3. 网申截止：图片型正文提不到就写「未披露」；牛企 validThrough（发布+90天）一律弃用。",
          "4. 时效：投递前回官方网申系统核验。"]
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    links, seen = [], set()
    for r in ok:
        u = r.get("url", "")
        if u and u not in seen: seen.add(u); links.append(u)
    Path(a.links).write_text("\n".join(links) + "\n", encoding="utf-8")
    print("[render] report=" + a.out + " links=" + str(len(links)))

def cmd_fetch(a):
    """从「中国公开数据查询」站直接调 API 拉全量名单，绕开浏览器翻页。

    用法：pipeline.py fetch --base http://127.0.0.1:8766 \
        --dataset central_enterprises --out <名单.json>
    站点用 /api/datasets/{key}/items?page=N&page_size=100 分页，返回 items/total。
    """
    base = a.base.rstrip("/")
    url = f"{base}/api/datasets/{a.dataset}/items?page=1&page_size=100"
    def get(u):
        req = urllib.request.Request(u, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    first = get(url)
    total = first.get("total", 0)
    items = list(first.get("items", []))
    page = 1
    while len(items) < total:
        page += 1
        d = get(f"{base}/api/datasets/{a.dataset}/items?page={page}&page_size=100")
        items += d.get("items", [])
        if not d.get("items"): break
    # 归一化为技能约定字段：name=全称、short=简称
    # 榜单类源常含跨年重复行（如互联网百强 2024+2025 同一公司），按简称去重
    seen = set(); out = []
    for r in items:
        nm = r.get("name") or r.get("company_name") or ""
        sh = r.get("short_name") or nm
        key = sh or nm
        if not key or key in seen: continue
        seen.add(key)
        out.append({
            "name": nm, "short": sh,
            "province": r.get("province", ""),
            "industry": r.get("industry", ""),
            "raw": r,
        })
    dump(a.out, out)
    print(f"[fetch] dataset={a.dataset} total={total} dedup_rows={len(out)}")

def _today():
    return datetime.now().strftime("%Y-%m-%d")

def _load_ledger(p):
    if not Path(p).exists():
        return {"dataset": "", "updated_at": "", "units": {}}
    return load(p)

def cmd_ledger_plan(a):
    """增量计划：对比全量名单与台账，输出本轮只须调研的单位（新增 + 到期重试）。"""
    fresh = load(a.list)
    led = _load_ledger(a.ledger)
    units = led.get("units", {})
    import re as _re
    retry_days = a.retry_days
    todo, skip = [], []
    fresh_keys = {(r.get("short") or r.get("name")) for r in fresh if (r.get("short") or r.get("name"))}
    matched_ledger = set()
    def resolve(key):
        """名单简称 ↔ 台账键 可能一个全称一个简称；互相包含即视为同一单位。"""
        if key in units: return key
        for uk in units:
            if len(uk) >= 4 and len(key) >= 4 and (uk in key or key in uk):
                return uk
        return None
    for r in fresh:
        key = r.get("short") or r.get("name")
        if not key: continue
        lk = resolve(key)
        if lk is None:
            todo.append({"short": key, "name": r.get("name", ""), "reason": "new"})
            continue
        matched_ledger.add(lk)
        u = units[lk]
        st = u.get("status", "")
        last = u.get("last_checked", "")
        if st in ("no_official", "sub") and last and (datetime.now() - datetime.strptime(last, "%Y-%m-%d")).days >= retry_days:
            todo.append({"short": key, "name": r.get("name", ""), "reason": "retry", "last_checked": last})
        else:
            skip.append({"short": key, "status": st})
    # 台账里没有任何名单项匹配到的：标记 dropped（名单变动）
    dropped = [k for k in units if k not in matched_ledger]
    dump(a.out, {"todo": todo, "skip": skip, "dropped": dropped,
                 "summary": {"fresh": len(fresh), "todo": len(todo), "skip": len(skip), "dropped": len(dropped)}})
    print(f"[ledger plan] fresh={len(fresh)} todo={len(todo)} skip={len(skip)} dropped={len(dropped)}")

def cmd_ledger_apply(a):
    """把本轮调研结果并回台账；标记 last_checked=今天，保留历史未查项。"""
    led = _load_ledger(a.ledger)
    led["dataset"] = a.dataset or led.get("dataset", "")
    led["updated_at"] = _today()
    units = led.setdefault("units", {})
    fin = load(a.findings)
    for r in fin.get("ok", []):
        k = r.get("unit", "")
        if not k: continue
        units[k] = {"name": k, "status": "found", "acct": r.get("acct", ""),
                    "title": r.get("title", ""), "date": r.get("date", ""),
                    "deadline": r.get("deadline", "未披露"), "url": r.get("url", ""),
                    "note": r.get("note", ""), "last_checked": _today()}
    for r in fin.get("sub", []):
        k = r.get("unit", "")
        if not k: continue
        units[k] = {"name": k, "status": "sub", "acct": r.get("acct", ""),
                    "title": r.get("title", ""), "date": r.get("date", ""),
                    "deadline": r.get("deadline", "未披露"), "url": r.get("url", ""),
                    "note": r.get("note", ""), "last_checked": _today()}
    for r in fin.get("no", []):
        k = r.get("unit", "")
        if not k: continue
        units[k] = {"name": k, "status": "no_official", "reason": r.get("reason", ""),
                    "site": r.get("site", ""), "last_checked": _today()}
    for k in fin.get("written", []):
        if k in units and units[k].get("status") == "found":
            continue  # 已写过优先保留原文状态
        units[k] = {"name": k, "status": "written", "last_checked": _today()}
    # 本轮 plan 里 retry/new 但没出现在 findings 的，也更新 last_checked（避免每轮都重试）
    plan = load(a.plan) if a.plan else {}
    for r in plan.get("todo", []):
        k = r.get("short", "")
        if k in units and units[k].get("last_checked") != _today():
            units[k]["last_checked"] = _today()
    dump(a.ledger, led)
    print(f"[ledger apply] units={len(units)} updated_at={led['updated_at']}")

def cmd_ledger_export(a):
    """从台账导出完整 findings（供 render 用），包含历史累计的所有结果。"""
    led = _load_ledger(a.ledger)
    ok, sub, no, written = [], [], [], []
    for k, u in led.get("units", {}).items():
        st = u.get("status", "")
        if st == "found":
            ok.append({"unit": k, "acct": u.get("acct", ""), "title": u.get("title", ""),
                       "date": u.get("date", ""), "deadline": u.get("deadline", "未披露"),
                       "url": u.get("url", ""), "note": u.get("note", "")})
        elif st == "sub":
            sub.append({"unit": k, "acct": u.get("acct", ""), "title": u.get("title", ""),
                        "date": u.get("date", ""), "deadline": u.get("deadline", "未披露"),
                        "url": u.get("url", ""), "note": u.get("note", "")})
        elif st == "no_official":
            no.append({"unit": k, "reason": u.get("reason", ""), "site": u.get("site", "")})
        elif st == "written":
            written.append(k)
    out = {"ok": ok, "sub": sub, "no": no, "written": written,
           "meta": {"title": a.title or "招聘公告 · 官方公众号原文（累计）",
                    "source_url": a.source_url or led.get("dataset", ""),
                    "as_of": _today()}}
    dump(a.out, out)
    print(f"[ledger export] ok={len(ok)} sub={len(sub)} no={len(no)} written={len(written)}")

def task_root(cwd):
    """任务临时根目录：<cwd>/data/tmp/job-source-audit/。所有临时文件只能在此之下。"""
    return Path(cwd).resolve() / TMP_SUBDIR

def cmd_init(a):
    """建一个任务临时目录并打印路径。slug 形如 20261123-central。"""
    cwd = Path(a.cwd).resolve()
    stamp = datetime.now().strftime("%Y%m%d")
    slug = a.slug or stamp
    if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
        raise SystemExit("[init] slug 只能含字母/数字/下划线/连字符")
    tdir = task_root(cwd) / slug
    tdir.mkdir(parents=True, exist_ok=True)
    print(str(tdir))
    return tdir

def cmd_cleanup(a):
    """安全清理任务临时目录；仅允许删 <cwd>/data/tmp/job-source-audit/<slug>/ 之下的路径。"""
    cwd = Path(a.cwd).resolve()
    root = task_root(cwd).resolve()
    target = Path(a.task_dir).expanduser().resolve()

    # 三重护栏：必须是绝对/可解析路径、必须落在 root 之下、不能是 root 本身或更上层
    if root not in target.parents:
        raise SystemExit(f"[cleanup] 拒绝：{target} 不在 {root} 之下")
    if target == root:
        raise SystemExit("[cleanup] 拒绝：不能删任务根目录本身")
    if not target.exists():
        print(f"[cleanup] 已不存在，跳过：{target}")
        return
    shutil.rmtree(target)
    print(f"[cleanup] 已删除：{target}")

p = argparse.ArgumentParser()
sp = p.add_subparsers(dest="cmd", required=True)
d = sp.add_parser("dedup"); d.add_argument("--companies", required=True); d.add_argument("--db", required=True); d.add_argument("--out", required=True); d.set_defaults(fn=cmd_dedup)
r = sp.add_parser("render"); r.add_argument("--findings", required=True); r.add_argument("--out", required=True); r.add_argument("--links", required=True); r.set_defaults(fn=cmd_render)
f = sp.add_parser("fetch"); f.add_argument("--base", required=True); f.add_argument("--dataset", required=True); f.add_argument("--out", required=True); f.set_defaults(fn=cmd_fetch)
lp = sp.add_parser("ledger-plan"); lp.add_argument("--list", required=True); lp.add_argument("--ledger", required=True); lp.add_argument("--out", required=True); lp.add_argument("--retry-days", type=int, default=14); lp.set_defaults(fn=cmd_ledger_plan)
la = sp.add_parser("ledger-apply"); la.add_argument("--ledger", required=True); la.add_argument("--findings", required=True); la.add_argument("--plan", default=""); la.add_argument("--dataset", default=""); la.set_defaults(fn=cmd_ledger_apply)
le = sp.add_parser("ledger-export"); le.add_argument("--ledger", required=True); le.add_argument("--out", required=True); le.add_argument("--title", default=""); le.add_argument("--source-url", default=""); le.set_defaults(fn=cmd_ledger_export)
i = sp.add_parser("init"); i.add_argument("--cwd", required=True); i.add_argument("--slug", default=""); i.set_defaults(fn=cmd_init)
c = sp.add_parser("cleanup"); c.add_argument("--cwd", required=True); c.add_argument("--task-dir", required=True); c.set_defaults(fn=cmd_cleanup)
a = p.parse_args()
a.fn(a)