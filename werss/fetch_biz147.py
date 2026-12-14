#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从单号详情接口补全147个高质量号的 faker_id(biz)。"""
import json, csv, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from client import WeRssClient, load_config

with open("/Users/zhugx/src/skills/werss/data_analysis_employment.json", encoding="utf-8") as f:
    D = json.load(f)
good = [r for r in D["results"] if r["win_count"] > 0 and r["recruit_count"] >= 5 and r["recruit_count"] / r["win_count"] >= 0.8]
print("高质量号:", len(good), flush=True)

base, ak, sk = load_config()
client = WeRssClient(base, ak, sk)

def get_faker(r):
    mid = r["id"]
    for attempt in range(3):
        try:
            res = client.request("GET", f"/api/v1/wx/mps/{mid}")
            d = res.get("data") or {}
            return {**r, "faker_id": d.get("faker_id"), "mp_intro": d.get("mp_intro")}
        except Exception as e:
            if attempt == 2:
                return {**r, "faker_id": None, "err": str(e)}
            time.sleep(1 + attempt)

out = []
with ThreadPoolExecutor(max_workers=6) as ex:
    futs = [ex.submit(get_faker, r) for r in good]
    done = 0
    for fut in as_completed(futs):
        out.append(fut.result())
        done += 1
        if done % 25 == 0:
            print(f"  {done}/{len(good)}", flush=True)

missing = [r for r in out if not r.get("faker_id")]
print("缺 faker_id:", len(missing))

# 排序并写 CSV
out.sort(key=lambda x: (-x["recruit_count"], x["name"]))
path = "/Users/zhugx/src/skills/werss/高质量招聘号147_含biz.csv"
with open(path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["公众号名", "faker_id(biz)", "mp_id", "近30天发文", "招聘公告数", "招聘占比"])
    for r in out:
        pct = f'{r["recruit_count"]/r["win_count"]*100:.0f}%'
        w.writerow([r["name"], r.get("faker_id") or "", r["id"], r["win_count"], r["recruit_count"], pct])
print("saved", path)

# 保存json
with open("/Users/zhugx/src/skills/werss/data_good147_biz.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
