#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计并分桶：更新频率 + 招聘公告质量。"""
import json, time, datetime

with open("/Users/zhugx/src/skills/werss/data_analysis_employment.json", encoding="utf-8") as f:
    D = json.load(f)
NOW = D["now"]; SINCE = D["since"]
R = D["results"]

def dt(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else "-"

def days_ago(ts):
    return (NOW - ts) / 86400 if ts else 99999

errs = [r for r in R if r.get("error")]
print(f"总号数: {len(R)}, 拉取失败: {len(errs)}")

# 分桶：按窗口内发文量
buckets = {"0篇(近30天没更)":0,"1-2篇":0,"3-5篇":0,"6-10篇":0,"11-20篇":0,"20篇以上":0}
for r in R:
    n = r["win_count"]
    if n == 0: buckets["0篇(近30天没更)"] += 1
    elif n <= 2: buckets["1-2篇"] += 1
    elif n <= 5: buckets["3-5篇"] += 1
    elif n <= 10: buckets["6-10篇"] += 1
    elif n <= 20: buckets["11-20篇"] += 1
    else: buckets["20篇以上"] += 1
print("\n=== 近30天发文量分布 ===")
for k,v in buckets.items(): print(f"  {k}: {v}")

# 招聘占比分桶
print("\n=== 招聘公告占比分布（窗口内发文的号）===")
active = [r for r in R if r["win_count"] > 0]
ratio_b = {"0%（全非招聘）":0,"1-30%":0,"30-50%":0,"50-80%":0,"80-100%":0}
for r in active:
    ratio = r["recruit_count"]/r["win_count"]
    if ratio == 0: ratio_b["0%（全非招聘）"] += 1
    elif ratio < 0.3: ratio_b["1-30%"] += 1
    elif ratio < 0.5: ratio_b["30-50%"] += 1
    elif ratio < 0.8: ratio_b["50-80%"] += 1
    else: ratio_b["80-100%"] += 1
for k,v in ratio_b.items(): print(f"  {k}: {v}")

# 僵尸号：最近一篇超过多少天
print("\n=== 更新新鲜度（距最新一篇天数，全量655号）===")
stale_b = {"7天内":0,"7-30天":0,"30-90天":0,"90-180天":0,"180天以上/无文章":0}
for r in R:
    d = days_ago(r["latest_ts"])
    if d <= 7: stale_b["7天内"] += 1
    elif d <= 30: stale_b["7-30天"] += 1
    elif d <= 90: stale_b["30-90天"] += 1
    elif d <= 180: stale_b["90-180天"] += 1
    else: stale_b["180天以上/无文章"] += 1
for k,v in stale_b.items(): print(f"  {k}: {v}")

# 总文章量、总招聘量
tot_win = sum(r["win_count"] for r in R)
tot_rec = sum(r["recruit_count"] for r in R)
print(f"\n近30天窗口内总发文: {tot_win} 篇, 其中招聘类: {tot_rec} 篇 ({tot_rec/tot_win*100:.1f}%)" if tot_win else "")

# TOP：高质量招聘号（按招聘篇数排序）
print("\n=== TOP 40 招聘公告数量榜（招募篇数/总篇数）===")
rank = sorted([r for r in R if r["recruit_count"]>0], key=lambda x:(x["recruit_count"], x["recruit_count"]/x["win_count"]), reverse=True)
for i,r in enumerate(rank[:40],1):
    print(f"{i:2d}. {r['recruit_count']:2d}/{r['win_count']:2d}篇  {r['name']}")

# 僵尸号清单（>90天没更）
print("\n=== 僵尸号（最近一篇 >90天）===")
zombies = sorted([r for r in R if days_ago(r["latest_ts"])>90], key=lambda x: days_ago(x["latest_ts"]), reverse=True)
print(f"共 {len(zombies)} 个")
for r in zombies[:60]:
    print(f"  {dt(r['latest_ts'])} ({int(days_ago(r['latest_ts']))}天前)  {r['name']}")

# 活跃但从不发招聘（近30天发>=5篇但招聘占比<20%）
print("\n=== 高频更新但几乎不发招聘（近30天>=5篇, 招聘占比<20%）===")
lowq = [r for r in R if r["win_count"]>=5 and r["recruit_count"]/r["win_count"]<0.2]
lowq.sort(key=lambda x:x["win_count"], reverse=True)
print(f"共 {len(lowq)} 个")
for r in lowq[:40]:
    pct = r["recruit_count"]/r["win_count"]*100
    print(f"  {r['win_count']:2d}篇/招聘{r['recruit_count']:2d}篇({pct:.0f}%)  {r['name']}")
