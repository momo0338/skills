#!/usr/bin/env python3
"""封面裁切定位器（job-poster-write 配套，2026-11-17 落地）。

【为什么重写旧 _auto_cover_box】旧版靠 Vision OCR 找标题块，海报标题多为艺术字，
OCR 认不出 ⇒ 回落 H=260 必切字（实测光明「天天有光」只露上半）。

【核心算法】先判底色明暗，再选**单一**文字阈值（双阈值并集会把彩色背景整片算成字）：
  - 深底海报（光明/招行）→ 亮字 lum>200
  - 浅底海报（三环/费森）→ 暗字 lum<110
按行统计文字像素占比，聚成连续字块；抗锯齿边界补偿 +22px（十八所实测）。
取舍规则：2.35:1 窗口装不下时，优先保标题、logo 可舍；大标语允许纵压 ≤40%，
宁可轻微压字也不切字（光明成功例）。

用法：
  python3 wx_cover_probe.py scan IMG [--probe 1400]
  python3 wx_cover_probe.py plan IMG [--keep logo|title]
"""
import argparse
import numpy as np
from PIL import Image

TARGET_RATIO = 2.35
ANTIALIAS_PAD = 22


def analyze(im, probe_h):
    a = np.array(im.crop((0, 0, im.width, min(probe_h, im.height))).convert('RGB')).astype(float)
    lum = a.mean(axis=2)
    # 底色 = 顶部 8% 中位亮度；深底取亮字，浅底取暗字
    bg_lum = float(np.median(lum[:max(8, a.shape[0] // 12)]))
    if bg_lum < 128:
        mask, label = (lum > 200), '亮字(深底)'
    else:
        mask, label = (lum < 110), '暗字(浅底)'
    rows = mask.mean(axis=1)
    return rows, bg_lum, label


def blocks(mask_rows, thresh=0.015, min_gap=16, min_h=10):
    active = mask_rows > thresh
    out, start, end, gap = [], None, None, 0
    for i, v in enumerate(active):
        if v:
            if start is None: start = i
            end = i; gap = 0
        elif start is not None:
            gap += 1
            if gap > min_gap:
                if end - start + 1 >= min_h: out.append((start, end))
                start, gap = None, 0
    if start is not None and end - start + 1 >= min_h:
        out.append((start, end))
    return out


def scan(path, probe_h):
    im = Image.open(path).convert('RGB')
    rows, bg, label = analyze(im, probe_h)
    bs = blocks(rows)
    print(f'[cover] 图 {im.width}x{im.height} 底色亮度={bg:.0f} 采用 {label}')
    print(f'[cover] 字块(含22px抗锯齿补偿): {[(s, e+ANTIALIAS_PAD) for s,e in bs[:8]]}')
    return im, bs


def plan(path, probe_h, keep):
    im, bs = scan(path, probe_h)
    need = round(im.width / TARGET_RATIO)
    if not bs:
        print('[cover] ⚠️ 未探到字块')
        return
    # 只取「从顶部起、遇到大断档为止」的连续块＝标题区。
    # 断档阈值：间距 > 窗口高的 22% 且 >60px（正文与标题之间必有留白）。
    gap_limit = max(60, int(need * 0.22))
    title_bs = [bs[0]]
    for a, b in zip(bs, bs[1:]):
        if b[0] - a[1] > gap_limit:
            break
        title_bs.append(b)
    top = title_bs[0][0]
    bot = max(x[1] for x in title_bs) + ANTIALIAS_PAD
    h = bot - top
    print(f'[cover] 标题区（{len(title_bs)}块）y{top}~{bot}（高{h}），不压缩窗口需{need}px')
    if h <= need:
        # 标题块顶部上方多留 12% 窗口高，避免抗锯齿/字顶被切（实测往常偏上 ~40px）
        y0 = max(0, top - max(18, int(need * 0.12)))
        print(f'[cover] ✅ 直裁：--top {y0} --bottom {y0+need}')
        return
    if keep == 'logo':
        print(f'[cover] 保logo+标题需纵压 {(1-need/h)*100:.0f}%：'
              f'--top {top} --bottom {bot} 后 resize 900x383')
    else:
        # 舍最上方矮块（通常是 logo）
        if len(title_bs) >= 2 and (title_bs[0][1]-title_bs[0][0]) < (title_bs[1][1]-title_bs[1][0]) * 0.8:
            t2 = title_bs[1][0]
        else:
            t2 = top
        h2 = bot - t2
        if h2 <= need:
            y0 = max(0, t2 - 4)
            print(f'[cover] ✅ 舍logo直裁：--top {y0} --bottom {y0+need}')
        else:
            print(f'[cover] ⚠️ 舍logo后仍高{h2}，纵压 {(1-need/h2)*100:.0f}%：'
                  f'--top {t2} --bottom {bot} 后 resize 900x383（宁压不切）')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['scan', 'plan']); ap.add_argument('img')
    ap.add_argument('--probe', type=int, default=1400)
    ap.add_argument('--keep', choices=['logo', 'title'], default='title')
    a = ap.parse_args()
    (scan if a.cmd == 'scan' else plan)(a.img, a.probe) if a.cmd == 'scan' else plan(a.img, a.probe, a.keep)
