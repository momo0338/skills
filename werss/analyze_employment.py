#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量分析「高校就业中心」637个号近30天发文：更新频率 + 招聘公告数量/占比。"""
import json, time, datetime, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from client import WeRssClient, load_config

WINDOW_DAYS = 30
NOW = int(time.time())
SINCE = NOW - WINDOW_DAYS * 86400

RECRUIT_KWS = ["招聘", "校招", "秋招", "春招", "招考", "宣讲", "岗位", "求职", "应聘",
               "事业单位", "国企", "双选", "选调", "人才引进", "事业编", "编制", "offer",
               "笔试", "面试", "面试", "就业实习", "暑期实习", "实习岗", "专场"]

def is_recruit(title: str) -> bool:
    return any(k.lower() in title.lower() for k in RECRUIT_KWS)

def fetch_one(client, mp):
    mid = mp["id"]; name = mp["name"]
    arts = []
    page = 1
    while True:
        for attempt in range(3):
            try:
                r = client.get_articles(mp_id=mid, page=page, limit=50)
                break
            except Exception as e:
                if attempt == 2:
                    return {"id": mid, "name": name, "error": str(e), "arts": []}
                time.sleep(1 + attempt)
        d = r.get("data") or {}
        lst = d.get("list") or []
        total = d.get("total", 0)
        arts.extend(lst)
        if len(arts) >= total or not lst:
            break
        page += 1
        if page > 20:
            break
    # 过滤窗口内
    win = [a for a in arts if (a.get("publish_time") or 0) >= SINCE]
    # 最新一篇（不限窗口，用于判断是否死号）
    all_ts = [a.get("publish_time") or 0 for a in arts if a.get("publish_time")]
    latest_ts = max(all_ts) if all_ts else 0
    recruit = [a for a in win if is_recruit(a.get("title") or "")]
    return {
        "id": mid, "name": name,
        "total_arts": total,
        "win_count": len(win),
        "recruit_count": len(recruit),
        "latest_ts": latest_ts,
        "win_titles": [a.get("title") for a in win],
        "recruit_titles": [a.get("title") for a in recruit],
    }

def main():
    base, ak, sk = load_config()
    client = WeRssClient(base, ak, sk)
    data = client.get_tags().get("data")
    t = [x for x in data["list"] if x["name"] == "高校就业中心"][0]
    mps = json.loads(t["mps_id"])
    print(f"total accounts: {len(mps)}", flush=True)

    results = []
    done = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_one, client, mp): mp for mp in mps}
        for fut in as_completed(futs):
            results.append(fut.result())
            done += 1
            if done % 25 == 0:
                print(f"  progress {done}/{len(mps)}", flush=True)

    out = "/Users/zhugx/src/skills/werss/data_analysis_employment.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"now": NOW, "since": SINCE, "results": results}, f, ensure_ascii=False)
    print(f"saved {out}, {len(results)} accounts", flush=True)

if __name__ == "__main__":
    main()
