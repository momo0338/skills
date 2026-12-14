---
name: job-source-audit
version: 1.1.0
description: 从公司名单源头（可翻页的公司名录页面 URL，或直接粘贴的单位清单）批量查找各单位 2027 届校园招聘的官方公众号原文链接（mp.weixin.qq.com/s/...），按单位专名对内容流水线 db 查重剔除已写过稿的单位，产出结构化表格（单位名｜公众号名｜公告标题｜发布日期｜网申截止｜可点击链接）+ 纯链接清单。只要单位自有官方号原文，中介号/高校就业号/国聘等第三方平台号/转载站一律剔除；无公众号原文的单独列一节。触发词：招聘公众号原文采集、公众号原文整理、查这批公司的招聘公告、跑这个名单页、job-source-audit。
metadata:
  agent_created: true
---

# Job-Source-Audit：按名单源头批量采集招聘官方公众号原文

一句话触发：`按 job-source-audit 跑 <名单页URL>`。可选：查重库路径、是否要子公司号、是否限定届别（默认 2027 届）。

## 负一、跨 AI 环境适配层（任何 AI 必须先读本节）

> 本技能通过软链同时挂在 DSH / Claude / Gemini / Codex / WorkBuddy 五个 AI 上。脚本（`scripts/pipeline.py`）纯 Python 标准库、天然跨平台；**唯一需要适配的是「命令前缀」和「浏览器/web 搜索工具名」**。本节把两者抽象成占位符，下面的流程只引用占位符，不写死任何 AI 的私有工具名。

### 1. 命令前缀（把占位符替换成本环境的真实命令）

| 占位符 | 含义 | 取值规则 |
|---|---|---|
| `<PY>` | Python 解释器 | 一律用 `python3`（脚本 shebang 为 `#!/usr/bin/env python3`，实测 3.11~3.14 均可）。⛔ 不要再写死 `/usr/local/bin/python3`——那是 DSH 环境的历史路径，其他 AI 上不存在 |
| `<SKILL>` | 本技能根目录 | 用你读到的 SKILL.md 所在目录的绝对路径（软链指向 `/Users/zhugx/src/skills/job-source-audit`；若本机能读到该路径直接用，否则用你加载技能时解析出的真实路径） |
| `<DB>` | 查重库 | 默认 `/Users/zhugx/src/mashangzhiye/data/内容流水线.db`；用户可用「查重库用 xxx.db」覆盖 |
| `<MP>` | 微信核验脚本 | 默认 `<SKILL>/../mp-search/scripts/mp_search.py`（同一 skills 仓库下）；凭证在 `~/.config/ima/`，缺失则该环节如实标注「未核验」 |

**开机自检（30 秒，跑一次即可）**：
```bash
python3 --version
python3 <SKILL>/scripts/pipeline.py --help        # 能列命令即脚本可用
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8766/api/datasets/central_enterprises/items?page=1  # 200 则名单 API 可用
```
- API 返回 200：走 §二 Step1 的 API 直连（最优）。
- API 连不上（Connection refused）：不要停，退回 §二 Step1 的「浏览器兜底」，或让用户直接粘贴单位清单。
- `python3` 不存在：让用户安装 Python 3 或指定可用的解释器路径，替换 `<PY>`。

### 2. 能力层工具映射（把「要做的动作」映射成你手上的工具）

流程里只描述**动作**，各 AI 用自己等价的工具完成。按你所在环境查表：

| 动作（流程中的写法） | DSH 原工具 | WorkBuddy | Claude / Gemini / Codex 等 |
|---|---|---|---|
| 网页搜索 | `web_search` | `WebSearch` | 内置 web search |
| 打开 URL | `dsh_browser_goto` | `mcp__browser__tab_goto` | 内置浏览器 / 网页打开工具 |
| 读页面可见文本 | `dsh_browser_content(format:"txt")` | `mcp__browser__dom_cua_get_visible_dom` 或 `cua_execute` 读文本 | 浏览器 DOM/文本读取工具；无浏览器则用 `curl`/WebFetch 抓 HTML 后抽文本 |
| 读 DOM 表格行 | `dsh_browser_execute` 读 `table tbody tr` | `mcp__browser__dom_cua_get_visible_dom` | 浏览器 DOM 工具 |
| 页面等待渲染 | `wait(ms)` | `cua_execute` 内等待 / 工具自带等待 | 浏览器等待动作 |
| 并行子任务 | subagent（name: cen1/b1） | `Agent` 子代理并行 | 本环境的并行子代理/并发调用机制 |

**降级原则**：
- 有浏览器工具 → 按流程走，效果最好（`out.niuqizp.com/source` 注入的链接必须真浏览器打开才能拿到）。
- 无浏览器工具 → 用 `curl`/WebFetch 抓页面 HTML 后正则抽 `mp.weixin.qq.com/s/...`；拿不到注入链接的单位如实列入「未找到」，**不编造**。`mp_search.py content` 是本地脚本（`curl` 同级），任何能跑 shell 的 AI 都能用，不受浏览器缺失影响。
- 无 web 搜索 → 让用户提供 jobID 或单位清单，或直接用名单官网的招聘专栏检索。
- 无论哪种环境，§一 硬口径（只要官方原文、反查 nickname、查重、不编造）**一字不变**，全部适用。

## 零、工作目录与收尾纪律（每跑必守）

**三类文件，只放各自位置，收尾后工作目录只留「最终结果」：**

| 类别 | 位置 | 收尾处理 |
|---|---|---|
| 临时文件（名单 JSON、查重结果、subagent 回传、findings、db 副本、抓取中间态） | `<任务 cwd>/data/tmp/job-source-audit/<slug>/` | **任务结束整目录删除** |
| 最终结果（报告 md；链接清单 txt 仅用户要时留） | `<任务 cwd>/` 根下 | 保留，交付给用户 |
| 技能内容回填（本次新发现的坑位/通道，追加到本 SKILL.md §三 已知坑位） | `~/.dsh/skills/job-source-audit/` | 保留，入库复用 |

- slug 约定：`<YYYYMMDD>-<名单短名>`，如 `20261123-central`、`20261122-internet-top100`。
- **db 副本**：若查重库在沙箱外需复制，副本必须放任务临时目录内（如 `<tmp>/dedup.db`），不得散落工作目录根；收尾随临时目录一起删。
- 环境差异：若某工作区没有 `data/tmp/`，按同样相对路径新建；绝不把临时文件丢在工作目录根或 `/tmp` 裸目录。

**收尾三件事（缺一不可）：**
1. **回填技能**：本次若发现 SKILL.md §三 已知坑位 未记录的新坑/新通道/新主体规则，追加进去；没有就不动。
2. **清理临时**：`<PY> <SKILL>/scripts/pipeline.py cleanup --cwd <任务cwd> --task-dir <tmp/slug>`。脚本有护栏，只删 `<cwd>/data/tmp/job-source-audit/<slug>/` 之下，拒绝删根目录。
3. **交付结果**：`present` 报告 md + 贴链接清单；告知技能仓库的 git 改动待用户提交（本技能不自动 commit/push）。

## 一、硬口径（不可协商）

1. **只要单位自有官方公众号原文**：链接必须 `mp.weixin.qq.com/s/...`，且用 `mp_search.py content` 反查 `nickname` 确认是本单位/集团自有招聘号。中介号、高校就业中心号、求职号、国聘/国家大学生就业平台、地方人才号、国资小新等一律剔除。
2. **只要 2027 届正式校招/秋招**：暑期实习、校园大使、26 届旧稿、社招不进主表（确无其它时可放"边缘项"并标注）。
3. **网申截止**：只采信公告正文/权威转载正文明确写出的日期；微信正文为图片、文本层提不到就写"未披露"。**严禁用牛企直聘 `validThrough`（它是"发布日期+90天"占位值）**。
4. **查重**：按**单位专名整串**匹配 `drafts` ∪ `articles` 标题，匹配到即剔除并注明"已写过"。必须人工复核假阳性（同名/近名不同主体，如"农业发展集团"vs"农业发展银行"、"中国医药集团"vs"通用技术中国医药"）。
5. **不编造**：链接、标题、日期、截止日任何一项核验失败就如实标注，不脑补。

## 二、标准流程

### Step 1 — 建任务临时目录 + 取名单
- 先建临时目录：`<PY> <SKILL>/scripts/pipeline.py init --cwd <任务cwd> --slug <YYYYMMDD-名单短名>`，回显路径即本次唯一临时根目录，所有中间文件都写这里。
- **优先直连 API**（本机「中国公开数据查询」站，源头 URL 形如 `http://127.0.0.1:8766/enterprise/central`）：从路径取数据集 key（末段，如 `central`/`internet-top100`/`fund-companies`，映射到 `central_enterprises`/`internet_enterprises`/`fund_companies`），一次拉全量：
  ```bash
  <PY> <SKILL>/scripts/pipeline.py fetch \
    --base http://127.0.0.1:8766 --dataset central_enterprises \
    --out <临时目录>/list.json
  ```
  接口：`/api/datasets/{key}/items?page=N&page_size=100`，返回 `items` + `total`，脚本自动翻完。字段 `name`/`short_name`/`province`/`industry`。**比浏览器翻页稳得多，优先用**。
- 仅当 API 不可用时退回浏览器（工具按 §负一 映射）：先把每页设成 100，再读 `table tbody tr` DOM 文本（**不要用「只返回摘要/8 行」的 scrape 类工具，实测会漏**；DSH 下即 `dsh_browser_scrape` 有此坑，改用 execute/DOM 读取）；翻页 `?page_size=100&page=N` 且做稳定性等待。
- 按法定主体去重（同品牌多法人合并统计并注明）。JSON 每项至少含 `name`（全称）、`short`（简称）。

### Step 2 — 查重
```bash
<PY> <SKILL>/scripts/pipeline.py dedup \
  --companies <名单.json> --db "<DB>" \
  --out <查重结果.json>
```
输出 written / notw 两表。**必须人工复核 written**：把"集团级公告命中"和"仅子公司级命中"分开；剔除假阳性并移回 notw。

### Step 3 — 调研（并行 subagent）
把 notw 按 10-11 家一组切分，起 5-6 个 subagent 并行（name 用简短英文如 cen1/b1）。**浏览器/web 搜索工具一律按 §负一 能力层映射表用你本环境的等价工具**，`dsh_browser_*` 仅是 DSH 的写法，不是硬性要求。每个 subagent 的 prompt 必须包含：
1. 网页搜索（`web_search`）：`site:campus.niuqizp.com/job- <企业简称> 2027 校园招聘 企业公众号`，记 job ID。
2. 浏览器打开 `https://out.niuqizp.com/source/?RefPlatform=web&RefDomain=campus&Channel=campus&ID=<jobID>`，读页面可见文本（DSH: `dsh_browser_content`；WorkBuddy: `dom_cua_get_visible_dom`；无浏览器则 curl HTML 抽文本），从文本取 `mp.weixin.qq.com/s/...` 和"企业/微信公众号 XXX 审核并发布"。
3. 核验（纯本地脚本，任何能跑 shell 的 AI 都能用）：`<PY> <MP> content <链接> -o <任务临时目录>/wxv_<name>.json`，再读 JSON 的 `nickname`；只有自有招聘号才采信。⚠️ 实测 `content` 返回的 `title` 常为空、`nickname` 可靠——标题/日期需靠第 4 步补，昵称核验以本步为准。
4. 浏览器打开 mp 链接并等待渲染（约 2800ms），读页面文本：首行=标题，署名行=公众号名+发布日期。无浏览器工具则 curl 抓 HTML 用正则抽 `msg_title` / `publish_time`，抽不到就写"未披露"。
5. 截止日按硬口径第 3 条。
6. 输出固定列：单位名｜公众号名｜公告标题｜发布日期｜网申截止｜可点击链接；另列"未找到"节。
给 subagent 写明：先回传部分结果、尽快结束、不要编造、**不要清理临时目录**（只允许 lead 在 Step6 统一清理）。

### Step 4 — 汇总渲染
把各 subagent 回传整理成 findings JSON：
```json
{"ok":[{unit,acct,title,date,deadline,url}], "sub":[...], "no":[{unit,reason,site}], "written":{...}, "meta":{"title":"...","source_url":"...","as_of":"YYYY-MM-DD"}}
```
```bash
<PY> <SKILL>/scripts/pipeline.py render --findings <findings.json> --out <报告.md> --links <链接清单.txt>
```
渲染固定五节：〇查重剔除 / 一官方原文 / 二子公司号或边缘项 / 三只有官网源 / 四可靠性说明。

### Step 5 — 交付
- `present` 报告 md；
- 把 `--links` 文件内容按一行一条贴到对话里（用户要复制）；
- 说明脱敏占位 `{{SECRET_xxx}}` 会自动还原成真实链接。

### Step 6 — 收尾（按 §零 执行）
1. 回填：本次新坑/新通道追加到 §三 已知坑位；无则不改。
2. 清理：`pipeline.py cleanup --cwd <任务cwd> --task-dir <Step1 的临时目录>`。
3. 核对工作目录根只留最终结果 md（+ 用户要的链接 txt），临时文件已清空。

## 二之补、同一数据源重复跑（补全欠缺）

名单会变、公众号会发新公告、上次「未找到」的可能后来补发。用**台账（ledger）**做增量，不每次从头全查：

台账文件放**工作目录根**，与最终结果并列持久保留（不属于临时文件）：`<cwd>/<主题>招聘台账.json`。每单位记 `status`（found / sub / no_official / written）、链接/标题/日期/截止、`last_checked`。

**首次跑**：Step1 拉全量名单 → 台账不存在时 `ledger-plan` 会把全部单位判为 new → 调研 → `ledger-apply` 写入台账 → 报告。

**几天后重跑同一源**：
```bash
# 1. 拉最新全量名单（源方可能新增企业）
pipeline.py fetch --base ... --dataset ... --out <tmp>/list.json
# 2. 增量计划：仅「名单新增」+「距上次核验 >= N 天的 no_official/sub」进入 todo
pipeline.py ledger-plan --list <tmp>/list.json --ledger <cwd>/<主题>招聘台账.json \
  --out <tmp>/plan.json --retry-days 14
# 3. 只按 plan.json 的 todo 调研（原先 found 的直接跳过，省 90% 工作量）
# 4. 回填台账 + 导出累计结果 + 重新渲染完整报告
pipeline.py ledger-apply --ledger <台账> --findings <本轮findings> --plan <tmp>/plan.json
pipeline.py ledger-export --ledger <台账> --out <tmp>/findings_all.json
pipeline.py render --findings <tmp>/findings_all.json --out <cwd>/<主题>招聘公告_官方公众号原文.md --links <cwd>/<主题>链接清单.txt
```
- **`--retry-days` 口径（朱总 2026-11-24 纠正）**：增量的含义是「**found（已找到结果的）不重跑，no_official（没跑出结果的）必须再去试**」——上次"未找到"往往是工具通道问题（凭据过期/搜狗反爬/curl 沙箱）导致的**假阴性**，不是真没有。默认 `--retry-days 14` 仅用于"常规周期性复扫"；**当用户要求补全/重跑某批时，一律传 `--retry-days 0`**，把所有 no_official/sub 立即纳入 todo，不要因为"刚跑过不满14天"就整体跳过。实测教训：曾把 454 家 no_official 全跳过被朱总指出，重跑后新挖出 found+17/sub+30（中国石油等一搜就有原文，证明上次是假阴性）。
- `found` 状态永不重试（除非用户要求复核失效链接）。
- `ledger-plan` 还会报 `dropped`（源方名单里已移除的单位），供人工确认是否从报告剔除。
- `ledger-apply` 用本轮 findings 覆盖对应单位并写 `last_checked=今天`；plan 中本轮查过但无结果的也更新检查日期，避免每轮重复重试。
- 台账是「必要持久文件」，收尾时**不删**；只有 `data/tmp/job-source-audit/<slug>/` 下的临时文件才清理。

## 三、已知坑位
- **跨 AI 适配**：本技能挂 DSH/Claude/Gemini/Codex/WorkBuddy 五个 AI，命令前缀用 `<PY>/<SKILL>/<DB>/<MP>` 占位符（见 §负一），不要再写死 `/usr/local/bin/python3` 或 `dsh_browser_*`；脚本纯标准库，实测通用 `python3` 下 init/fetch/dedup/render/cleanup 全链路跑通。
- **微信 content 的 title 常空**：`mp_search.py content` 实测 `nickname` 可靠、`title` 多为空串；`ok=false` 时 nickname 也空——此时改用牛企源头页署名文本作主体证据。标题/发布日期须另从 mp 页面文本或 HTML 抽取，不要指望 content 一并返回。
- **牛企源头页 mp 链接在截图里、不在 visible DOM**（2026-11-23 WorkBuddy 实测）：`out.niuqizp.com/source/?...&ID=<jobID>` 打开后，`dom_cua_get_visible_dom` 只返回「点此复制」按钮，**取不到 mp 链接和署名**；必须 `tab_screenshot` 截图读文本，才能拿到 `https://mp.weixin.qq.com/s/...` 和「此信息由微信公众号XXX审核并发布」署名。给 subagent 的 prompt 必须写明这点，否则只查 DOM 的单位全军覆没。可从牛企 job 页 HTML 的 `a.post-button`/跳转链接直接取（截图 OCR 易把 I/l/0/O 看混，HTML 提取更准）。
- **牛企 source 页常是第三方转载，不可直接采信主体**（2026-11-23 实测）：`out.niuqizp.com/source` 跳转页署名多为「就在长大」「XX高校就业」等转载号，而企业真实自有号原文常由「国聘/国聘行动」平台号或高校就业号代发。**两条更可靠通道**：① WebSearch 找教育站/中公/公考站引用的微信原文短链，再用 `mp_search.py content` 核验 nickname（中粮、中煤等已验证）；② 直接 WebSearch `<企业简称> 2027 校园招聘 公众号`，从摘要里「来源:微信公众号XXX」定位自有号。拿到链接后**一律 content 反查 nickname 定主体**，牛企署名仅作旁证。
- **mp_search 子命令稳定性**（2026-11-23 实测）：`biz`/`account`/`sogou` 命令会因浏览器占用被 SIGTERM、搜狗触发反爬；**只有 `content`（通道E，HTTP）稳定**。主体核验只用 `content`。
- **mp_search 凭据可能过期 + 子代理沙箱差异**（2026-11-23 实测）：`search`/`biz` 通道需微信扫码登录，凭证过期后直接不可用（`~/.config/ima/` 里的凭证会失效）；部分子代理环境的 `curl` 被沙箱阻断、浏览器打开 mp 文章会跳验证码页。**应对**：主体核验只依赖 `content`；查链接改用 WebSearch（外部搜索不受沙箱限制）+ 牛企 job 页 HTML 提取，避开直接 curl mp.weixin.qq.com。
- **查 mp 链接最优通道：curl 牛企 job 页**（2026-11-24 实测）：`curl -s -m 15 "https://campus.niuqizp.com/job-<jobID>.html" | grep -oE "https?://mp\.weixin\.qq\.com/s[^\"' <]+"` 能**直接拿到 mp 直链**，比浏览器截图快得多也不易超时。jobID 来自 `site:campus.niuqizp.com/job-` 的 WebSearch。WebSearch 频繁超时时，优先用这条 curl 通道，浏览器（tab_screenshot）只作兜底。牛企 job 页同时含 `out.niuqizp.com/source/?...ID=<jobID>` 可作署名旁证。
- 「摘要式 scrape」在 Vue 表格上只返回 8 行（DSH 下即 `dsh_browser_scrape`）→ 一律用 DOM/execute 读全量行。
- 翻页后先读到上一页残留（8 行）→ 稳定性循环。
- 微信正文图片化 → 文本层提不到截止日，写"未披露"。
- `mp_search.py` 的 `biz`/`account` 子命令在本机超时/频控，不要用；只用 `content` 反查 nickname。
- `out.niuqizp.com/source` 源头页必须浏览器打开（web_fetch 拿不到注入的链接）。
- 子 agent 要独立临时文件（`-o <任务临时目录>/wxv_<name>.json`），避免并发覆盖；不要写 /tmp 裸目录。
- **临时文件不散落**：所有中间产物（含 db 副本、名单 JSON、findings）只在 `data/tmp/job-source-audit/<slug>/`；收尾必须 cleanup，禁止留在工作目录根。
- 查重 db 沙箱外读取：可复制到任务临时目录再以 `file:<path>?mode=ro` 打开，副本随临时目录一起删。
- 名单抓取优先 API：`/api/datasets/{key}/items?page=1&page_size=100` 一次拿全（返回 total），不要先尝试浏览器 DOM 翻页；只有 API 挂了才退回浏览器。
- 台账文件（`招聘台账.json`）是持久文件，收尾不删；别误当临时文件清理。
- **名单跨年去重**：榜单源常含同一公司不同年份的重复行（互联网百强 280 行去重后 190 家），`fetch` 已按简称去重；手工建名单时也要先按法定主体去重。
- **名称形态不一致**：报告用全称（"中国有研科技集团有限公司"）、API 用简称（"中国有研科技集团"）会导致 ledger-plan 误判 new/dropped；`ledger-plan` 已加互相包含匹配（长度≥4 子串），无需手动统一。
- **首次只查了子集**：基金/互联网百强台账覆盖了重点子集，重跑时 todo 会列出大量未查单位（正常，正是增量补全的价值），按优先级分批调研即可。
- **查重去「中国」前缀**：榜单全称（"中国工商银行股份有限公司"）与稿件标题（"工商银行江苏省分行…"）差一个「中国」，`dedup` 的 `keys()` 已同时生成去前缀 key；金融/央企类名录务必靠这条，否则大行/央企全漏。
- **同名不同主体的查重复核**：除假阳性外，还要反向查 DB——稿件用子公司/简称（"人保健康"、"中国人寿集团"、"中国信达"）发布而名单用集团全称时，整串匹配会漏，需按别名手工补记 written。
- **通用词假阳性**：像"机场管理""XX管理"这类通用词会把同行业不同主体全命中（如"山东省机场管理"命中黑龙江/湖南/广西/河北/辽宁等）。`keys()` 已尽量去后缀，但遇到通用词必须人工复核 written：逐个到 DB 确认标题里的主体名是否真是本单位，假阳性移回 notw。真实写过只认标题里出现本单位专属名称的。
- **render 兼容两种 written 形态**：`ledger-export` 输出 written 为名单（list），`pipeline.py render` 已兼容 list 与 dict 两种；不可假设一定是 dict。
- **整批零命中是正常的**：机场集团/部分国企Routinely走官网/国聘/ATS，无自有招聘号——主表为空、全进「未找到」节是正确的诚实结果，不要为了凑数把高校号/中介号/国聘号塞进主表。
- **上级集团号覆盖下属单位 → 边缘项**：子公司/地市公司没有独立招聘号、由集团官方号统一发（招商港口覆盖汕头/湛江港、江苏省港口集团覆盖南通/镇江），反查 nickname 是集团号——这种不进主表，放「子公司号/边缘项」节并注明覆盖范围。
- **⚠️ nickname 核验通过 ≠ 本单位自有号（2026-11-24 血泪教训）**：`content` 反查 nickname 成功只说明号是真实的，**必须再看发布主体本身是谁**。三种高频误判，务必按此降档：
  1. **省市级公共就业号 → no**：「江苏省应届生招聘」「山东省应届生招聘」「XX人才市场」「XX就业驿站」「衡阳招聘信息」「连云港招聘服务」等是公共就业服务号，正文哪怕提到本单位也**进 no**，reason 写明"公共就业号非自有号"。曾误判南京钢铁(江苏省应届生招聘)、山东钢铁日照、华菱钢管(衡阳招聘信息)、连云港港口(连云港招聘服务)为 ok。
  2. **国资/集团号代发 → sub**：「武汉国资」发地铁岗位、「八闽国资」发福建港口、「华能雅江」发雅江集团、「才聚齐鲁」发山东港口——发布号是国资机构/母公司号、正文里单位只是被列进去的成员/子公司，**归 sub 旁证，绝不进 ok**。曾误判武汉地铁(武汉国资)、厦门轨道为 ok。
  3. **核验失败不得当 ok**：`content` 返回 ok=false/nickname 空时，即使正文看着对也不能进主表，降 no 或 sub 并注明"主体未核验"。
  判定口诀：**发 ok 前抄出发布号 nickname 自问"这号是本单位自己的招聘号吗？"——不是本单位自己的（只是正文提到了它），就降 sub 或 no。** 一篇覆盖几十家子公司的集团/国资合辑最容易误判。
- **subagent 会误删共享临时目录**：若让 subagent 自行清理，它可能把 lead 的任务临时目录一起删掉；**临时目录只允许 lead 在 Step6 cleanup 统一删**，给 subagent 的 prompt 明确「不要清理临时目录」。
- **财政部央企/文化单位零命中正常**：出版社/报社/文化传媒类单位多由主管部委统一组织「2027年度公开招聘」，该批公告惯例在**12月前后**发布（2026年度那批为2025-12发布），11月查自然大多未出；如实列「未找到」并注明时间背景即可。
- **同名义不同主体要排除**：如「中国广播电视网络集团」≠北京广播电视台、「中国东方演艺集团」≠中国东方资产/中国东方电气、「中国文化传媒集团」≠中国文化产业发展集团、「中国出版集团」旗下不含名单里各出版社——按主体名逐一核对，避免误收。