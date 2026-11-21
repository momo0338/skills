#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wx_table_probe.py — 表格单元格「真实渲染」探测（零 Token，浏览器实测）

背景：wx_cell_wrap_check.py 用「字数 × 字宽估算」判断折行，实测命中率约 2/3，
      导致「改列宽 → gen → preview → 看图」反复 3~6 轮。本脚本改用 Playwright
      真实排版，按 Range.getClientRects() 逐字符取行，直接给出：
        · 每个 td 的行数
        · 每行字数分布
        · 末行孤字（=1 字）判定  ← 真正会难看的那种
      因为读的是浏览器 layout 结果，与微信客户端渲染一致（同字体、同 table-layout:fixed）。

用法：
  python3 wx_table_probe.py <html> [--width 375] [--json]

退出码：0 全部健康；1 存在孤字（可接在 gen 后做门禁）。
"""
import json
import os
import sys

def probe(html_path, width=375):
    from playwright.sync_api import sync_playwright

    url = 'file://' + os.path.abspath(html_path)
    js = r"""
    () => {
      const out = [];
      const tables = document.querySelectorAll('table');
      tables.forEach((tb, ti) => {
        const ths = Array.from(tb.querySelectorAll('th')).map(x => x.textContent.trim());
        const rows = Array.from(tb.querySelectorAll('tr'));
        rows.forEach((tr, ri) => {
          const tds = Array.from(tr.querySelectorAll('td'));
          tds.forEach((td, ci) => {
            const text = (td.textContent || '').replace(/\s+/g, '');
            if (!text) return;
            // 逐字符取 rect，按 top 分组成行
            const range = document.createRange();
            const counts = [];
            let lastTop = null;
            const walker = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
              const node = walker.currentNode;
              for (let i = 0; i < node.nodeValue.length; i++) {
                const ch = node.nodeValue[i];
                if (/\s/.test(ch)) continue;
                range.setStart(node, i); range.setEnd(node, i + 1);
                const rects = range.getClientRects();
                if (!rects.length) continue;
                const top = Math.round(rects[0].top);
                if (lastTop === null || Math.abs(top - lastTop) > 2) {
                  counts.push(1); lastTop = top;
                } else {
                  counts[counts.length - 1]++;
                }
              }
            }
            const widthPct = td.getAttribute('width') || (td.style.width || '');
            out.push({
              table: ti + 1,
              row: ri + 1,
              col: ci + 1,
              width: widthPct,
              lines: counts.length,
              per_line: counts,
              total: text.length,
              text: text.slice(0, 26),
              orphan: counts.length > 1 && counts[counts.length - 1] === 1
            });
          });
        });
      });
      return out;
    }
    """

    with sync_playwright() as p:
        b = p.chromium.launch(args=['--no-sandbox'])
        pg = b.new_page(viewport={'width': width, 'height': 900},
                        device_scale_factor=1)
        pg.goto(url, wait_until='load')
        pg.wait_for_timeout(250)
        data = pg.evaluate(js)
        b.close()
    return data

def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    width = 375
    if '--width' in sys.argv:
        width = int(sys.argv[sys.argv.index('--width') + 1])
    as_json = '--json' in sys.argv

    data = probe(path, width)
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return

    print(f"[table-probe] {os.path.basename(path)} @ {width}px | 单元格 {len(data)} 个")
    orph = [d for d in data if d['orphan']]
    wrapped = [d for d in data if d['lines'] > 1]
    for d in data:
        if d['lines'] > 1:
            flag = '⛔ 孤字' if d['orphan'] else '·'
            print(f"  {flag} 表{d['table']} 行{d['row']} 列{d['col']} w={d['width']:>4} "
                  f"行{d['lines']} 每行{d['per_line']} 「{d['text']}」")
    print(f"[table-probe] 折行 {len(wrapped)} 格 / 其中孤字 {len(orph)} 格")
    sys.exit(1 if orph else 0)

if __name__ == '__main__':
    main()