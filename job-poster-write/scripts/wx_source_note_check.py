#!/usr/bin/env python3
"""source_note 拆词根治工具（job-poster-write 配套）。

【为什么不是"预测折行"】
2026-11-17 实测：同一 342px/350px 宽度参数，会把"招聘公告"判成拆词、却又漏判
"招聘官网"——不同汉字/标点 fallback 宽度不同，断点会漂移。中济通篇曾据此改 12 次
吃掉 31 分钟（SKILL.md 铁律 8）。预测不可靠 ⇒ 改为约束。

【根治办法】
source_note 里用 ⟦…⟧ 包住「不许被拆开」的专有名词，gen 时转成
<span style="white-space:nowrap">…</span>，渲染时无论宽度如何都不会从词中间换行。
宽度模拟仅作参考提示，不再作为硬性判据。

用法：
  python3 wx_source_note_check.py check /tmp/wxwork_x/facts.json
  python3 wx_source_note_check.py check --text "码上职业…来源：⟦华安证券招聘公告⟧，…"
  python3 wx_source_note_check.py make --source "华安证券招聘公告" --by "安徽省国资委发布"
  python3 wx_source_note_check.py render --text "…⟦词⟧…"   # 输出最终 HTML 片段
"""
import argparse, json, re, sys

PREFIX = '码上职业仅作排版整理，以官方页面为准。'
FONT_CJK, FONT_ASCII = 12.5, 6.3
WARN_W = 355   # 375px视口−padding20；仅作提示，非硬判定
# 这些词若裸露在 source_note 中且可能被拆，判为风险（已用 ⟦⟧ 包裹则不算）
RISK_WORDS = ('官网', '门户', '发布', '转发', '整理', '公告', '有限公司', '集团',
              '招聘', '职业', '科技', '股份', '大学', '学院', '中心', '平台', 'Moka', '国聘')


def text_w(s):
    return sum(FONT_ASCII if ord(c) < 128 else FONT_CJK for c in s.replace('⟦','').replace('⟧',''))


def plain(s):
    return s.replace('⟦', '').replace('⟧', '')


def wrap_preview(s, width=WARN_W):
    lines, cur = [], ''
    for c in plain(s):
        if text_w(cur + c) > width and cur:
            lines.append(cur); cur = c
        else:
            cur += c
    if cur: lines.append(cur)
    return lines


def check_note(note):
    """返回 (ok, 问题列表)。硬规则只管结构；折行仅提示。"""
    issues, p = [], plain(note)
    if not note:
        return False, ['source_note 为空']
    if len(p) > 60:
        issues.append(f'{len(p)} 字，超过 60 硬上限（目标 ≤50）')
    if re.search(r'https?://', p):
        issues.append('含完整 URL，375px 下必然断词')
    if not p.startswith('码上职业'):
        issues.append('未以「码上职业」开头（品牌名须占行首，避免中间被拆）')
    # 高危裸露词：只查固定前缀之后的部分；前缀「码上职业…整理」在行首，不会被拆
    body = note[len(PREFIX):] if note.startswith(PREFIX) else note
    outside = re.sub(r'⟦[^⟧]*⟧', '', body)
    naked = [w for w in RISK_WORDS if w in outside]
    if naked:
        issues.append('高危词未用 ⟦⟧ 包裹：' + '、'.join(naked[:6]))
    if note.count('⟦') != note.count('⟧'):
        issues.append('⟦⟧ 标记不配对')
    return not issues, issues


def render_note(note):
    """把 ⟦词⟧ 转为 nowrap span；供 cmd_gen 调用。"""
    return re.sub(r'⟦([^⟧]+)⟧',
                  r'<span style="white-space:nowrap">\1</span>', note)


def cmd_check(args):
    if args.text:
        note = args.text
    else:
        f = json.load(open(args.facts, encoding='utf-8'))
        note = str(f.get('source_note') or '')
    ok, issues = check_note(note)
    p = plain(note)
    print(f'[source_note] {len(p)} 字 / {text_w(p):.0f}px')
    print(f'[source_note] 折行参考（仅提示，以 nowrap 标记为准）：')
    for i, ln in enumerate(wrap_preview(note), 1):
        print(f'   {i}: {ln}')
    if ok:
        print('[source_note] ✅ 结构合规；专有名词已锁定，不会被拆')
    else:
        for it in issues:
            print(f'[source_note] ❌ {it}')
        print('[source_note] 💡 用 make 子命令重生成；gen 会自动把 ⟦⟧ 渲染成 nowrap')
        sys.exit(2)


def cmd_make(args):
    if re.search(r'https?://', args.source + args.by):
        sys.exit('[make] source/by 不得含 URL')
    src = args.source
    if len(src) > 10:
        print(f'[make] ⚠️ 来源「{src}」{len(src)} 字，建议简称 ≤8 字', file=sys.stderr)
    note = PREFIX + f'来源：⟦{src}⟧，⟦{args.by}⟧。'
    ok, issues = check_note(note)
    print(f'[source_note] 生成（{len(plain(note))} 字）：{note}')
    print(f'[source_note] 渲染后：{render_note(note)}')
    if ok:
        print('[source_note] ✅ 安全，可写入 facts.json')
    else:
        for it in issues: print(f'[source_note] ⚠️ {it}')
        sys.exit(2)


def cmd_render(args):
    print(render_note(args.text))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('check'); p.add_argument('facts', nargs='?'); p.add_argument('--text')
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser('make'); p.add_argument('--source', required=True); p.add_argument('--by', required=True)
    p.set_defaults(fn=cmd_make)
    p = sub.add_parser('render'); p.add_argument('--text', required=True); p.set_defaults(fn=cmd_render)
    a = ap.parse_args(); a.fn(a)
