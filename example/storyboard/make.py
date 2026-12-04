#!/usr/bin/env python3
"""从 storyboard/data.py（经 shots/plan.py 换成全片帧号）生成两份东西，都别手改，要改就改 data.py 再跑一遍：
    storyboard/分镜表.html   人读的分镜表页（给定稿的人看：每段几秒、谁干什么、上屏的字、音效点、镜头怎么拆）
    shots/STORYBOARD.md      制作用分镜（写镜头的人看：每一拍在全片第几帧、卡点、任务栏和时间牌的帧）
在工程目录跑：<python> storyboard/make.py
页面里的强调色取品牌色（引擎 brand.ACCENT，找不到引擎时用灰色），不写死色值。
"""
import html
import os
import re
import shlex
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent             # storyboard/
ROOT = HERE.parent                                 # 工程目录
sys.path.insert(0, str(ROOT))
from shots import plan as P                        # noqa: E402

SB = P.SB
E = html.escape


def accent_css():
    """品牌色 → CSS 的 rgb()。引擎位置：INKLINE_HOME → 上一级的 engine/ → ./ink 里记的位置；都找不到用灰色。"""
    cands = []
    if os.environ.get('INKLINE_HOME'):
        cands.append(Path(os.environ['INKLINE_HOME']).expanduser() / 'engine')
    cands.append(ROOT.parent / 'engine')
    ink = ROOT / 'ink'
    if ink.is_file():
        m = re.search(r'SKILL="\$PROJECT"/(.+)', ink.read_text(encoding='utf-8'))
        if m:
            cands.append(ROOT / shlex.split(m.group(1))[0] / 'engine')
    for c in cands:
        if (c / 'brand.py').is_file():
            os.environ.setdefault('INKLINE_PROJECT', str(ROOT))
            sys.path.insert(0, str(c.resolve()))
            import brand
            return 'rgb(%d %d %d)' % tuple(int(round(v * 255)) for v in brand.ACCENT)
    return 'GrayText'


def sec(g):
    return '%.2f' % (g / P.FPS)


def span(gv):
    """拍点的全片帧（数 / (起, 止) / [几个]）→ (帧的写法, 秒的写法)。"""
    if isinstance(gv, tuple):
        return '%d–%d' % gv, '%s–%s' % (sec(gv[0]), sec(gv[1]))
    if isinstance(gv, list):
        return ' / '.join(map(str, gv)), ' / '.join(sec(x) for x in gv)
    return str(gv), sec(gv)


def first(gv):
    return gv[0] if isinstance(gv, (tuple, list)) else gv


SOUND_WORD = {k: v.split('：')[0] for k, v in SB.SOUNDS.items()}  # 'kuang' → '哐'


# ================================================================ 制作用分镜（Markdown）
def make_md():
    L = []
    w = L.append
    w('# 《%s》制作用分镜' % P.TITLE)
    w('')
    w('由 storyboard/make.py 从 storyboard/data.py 生成，**别手改**；要改数字改 data.py 再重新生成。')
    w('人读的页面是 storyboard/分镜表.html（内容同源）。画幅 %d×%d，%d 帧每秒；动态分镜阶段出半尺寸。' % (P.SIZE[0], P.SIZE[1], P.FPS))
    w('帧号一律是全片故事帧（第 0 帧 = 0 秒）；播放速度 %d/%d，成片 %d 帧。' % (P.SPEED_NUM, P.SPEED_DEN, P.OUT_TOTAL))
    w('')
    w('## 段（全片 %d 帧 = %.2f 秒）' % (P.TOTAL, P.TOTAL / P.FPS))
    w('')
    w('| 段 | 名字 | 时间牌 | 帧数 | 全片帧 | 秒 |')
    w('|---|---|---|---|---|---|')
    for s in SB.SEGS:
        a = P.START[s['id']]
        sg = s.get('sign')
        w('| %s | %s | %s | %d | %d–%d | %s–%s |' % (s['id'], s['name'], sg['text'] if sg else '—', s['frames'], a,
                                                   a + s['frames'] - 1, sec(a), sec(a + s['frames'])))
    w('')
    w('## 镜头（文件 shots/<名字小写>.py，里面的 SEG / OFF / FRAMES 必须和这里一样）')
    w('')
    w('| 镜头 | 段 | 段内起始帧 | 帧数 | 全片帧 | 机位 |')
    w('|---|---|---|---|---|---|')
    for r in P.SHOTS:
        a = P.START[r['seg']] + r['off']
        w('| %s | %s | %d | %d | %d–%d | %s |' % (r['name'], r['seg'], r['off'], r['frames'], a, a + r['frames'] - 1, r['desc']))
    w('')
    w('## 拍点')
    for s in SB.SEGS:
        w('')
        w('### 第 %s 段 · %s' % (s['id'], s['name']))
        w('')
        w('| 拍点名 | 全片帧 | 秒 | 谁 | 干什么 | 层 | 音效 |')
        w('|---|---|---|---|---|---|---|')
        for b in P.BEATS:
            if b['seg'] != s['id']:
                continue
            fr, sc = span(b['gf'])
            snd = '%s（%s）' % (b['sound'], SOUND_WORD[b['sound']]) if b['sound'] else ''
            w('| %s%s | %s | %s | %s | %s | %s | %s |' % (b['key'], ' ★界面' if b['ui'] else '', fr, sc, b['who'], b['what'],
                                                      b['layer'], snd))
    w('')
    w('★界面 = 只亮一两帧的界面事件，改播放速度也一帧不许丢（plan.UI_PROTECT）。')
    w('')
    w('## 卡点（声音按这些帧对齐；镜头烘焙时 common.Kit.cue 回填真实帧到 work/cues/）')
    w('')
    w('| 卡点名 | 音效 | 全片帧 | 秒 |')
    w('|---|---|---|---|')
    for k, c in sorted(P.CUES.items(), key=lambda kv: kv[1]['frames'][0]):
        w('| %s | %s（%s） | %s | %s |' % (k, c['sound'], SOUND_WORD[c['sound']], ' / '.join(map(str, c['frames'])),
                                         ' / '.join(sec(x) for x in c['frames'])))
    w('')
    w('## 界面')
    w('')
    w('- 任务栏：%d 格（%s），第 %d 帧砸进左上角。' % (P.TB_N, '、'.join(P.TB_ICONS), P.TB_SLAM))
    for i, (a, d) in enumerate(zip(P.TB_FLY_START, P.TB_DING)):
        w('- 第 %d 格：「妥」印第 %d 帧揭起、飞 %d 帧，第 %d 帧「叮」亮成品牌色 ◆。这几帧里不许切镜头。' % (i + 1, a, P.TB_FLY, d))
    for seg, txt, f0, f1, where in P.SIGNS:
        w('- 时间牌「%s」：第 %d 帧从水里顶上来（%s），停到第 %d 帧开始沉。' % (txt, f0, '左下角' if where == 'corner' else where, f1))
    w('- 上屏的字只有：%s。' % '、'.join(SB.TEXTS))
    w('')
    return '\n'.join(L)


# ================================================================ 人读的分镜表页（HTML）
CSS = '''
:root{--bg:Canvas;--fg:CanvasText;--mute:color-mix(in srgb,CanvasText 60%,Canvas);--line:color-mix(in srgb,CanvasText 16%,Canvas);
--card:color-mix(in srgb,CanvasText 4%,Canvas);--acc:@@ACC@@;color-scheme:light dark}
:root[data-theme="light"]{color-scheme:light}:root[data-theme="dark"]{color-scheme:dark}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 -apple-system,"PingFang SC","Noto Sans SC",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 16px 60px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:34px 0 10px}.sub{color:var(--mute);margin:0 0 18px}
.story{border-left:4px solid var(--acc);padding:10px 14px;background:var(--card);border-radius:6px}
.set{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:16px 0}
.set div{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 12px}.set small{display:block;color:var(--mute)}
.bar{position:relative;display:flex;height:46px;border:1px solid var(--line);border-radius:8px;overflow:hidden;margin:10px 0 4px}
.bar>div{border-right:1px solid var(--line);padding:4px 8px;font-size:13px;overflow:hidden;white-space:nowrap}
.ticks{position:relative;height:74px;margin-bottom:8px}.tick{position:absolute;top:0;width:2px;height:16px;background:var(--fg)}
.tick.s{background:var(--acc);height:22px}.tick span{position:absolute;top:22px;left:-20px;width:60px;font-size:11px;color:var(--mute);text-align:center}
.tick span.lo{top:42px}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:640px;font-size:14px}
th,td{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}th{color:var(--mute);font-weight:600}
td.n{white-space:nowrap;font-variant-numeric:tabular-nums}.snd{color:var(--acc);font-weight:600}
.chips span{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:2px 12px;margin:0 6px 6px 0}
.note{color:var(--mute);font-size:13px}
'''


def make_html():
    acc = accent_css()
    total = P.TOTAL
    bar = ''.join('<div style="flex:%d" title="%s">%s<br><small>%s 秒</small></div>' % (
        s['frames'], E(s['name']), E(s['name']), '%.1f' % (s['frames'] / P.FPS)) for s in SB.SEGS)
    ticks, k = '', 0
    for b in P.BEATS:
        if b['sound']:
            gs = b['gf'] if isinstance(b['gf'], list) else [first(b['gf'])]
            for i, g in enumerate(gs):                         # 几下连着的（比如三声「噗」）只在第一下标字
                lab = '' if i else '<span%s>%s%s %s</span>' % (' class="lo"' if k % 2 else '',   # 标字一高一低错开，窄屏不叠
                                                             E(SOUND_WORD[b['sound']]),
                                                             '×%d' % len(gs) if len(gs) > 1 else '', sec(g))
                k += 0 if i else 1
                ticks += '<div class="tick s" style="left:%.2f%%">%s</div>' % (100.0 * g / total, lab)
    rows = ''
    for s in SB.SEGS:
        a = P.START[s['id']]
        for (name, off, fr, desc) in s['shots']:
            g0, g1 = a + off, a + off + fr
            beats = [b for b in P.BEATS if b['seg'] == s['id'] and g0 <= first(b['gf']) < g1]
            what = '<br>'.join('%s：%s' % (E(b['who']), E(b['what'])) for b in beats) or '—'
            snd = ' '.join('<span class="snd">%s</span> %s 秒' % (E(SOUND_WORD[b['sound']]), span(b['gf'])[1])
                           for b in beats if b['sound']) or '—'
            texts = [t for t in SB.TEXTS if any(t in b['what'] for b in beats)]
            rows += '<tr><td class="n">%s<br><small>%s–%s 秒</small></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                E(name), sec(g0), sec(g1), what, E(desc), E('、'.join(texts)) or '—', snd)
    beat_rows = ''
    for b in P.BEATS:
        fr, sc = span(b['gf'])
        beat_rows += '<tr><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td><td>%s</td><td class="n">%s</td><td>%s</td></tr>' % (
            sc, fr, E(b['who']), E(b['what']), E(b['layer']),
            '<span class="snd">%s</span>' % E(SB.SOUNDS[b['sound']]) if b['sound'] else '')
    story = SB.FILM.get('story') or P.TITLE
    body = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>分镜表 · %(title)s</title><style>%(css)s</style></head><body><div class="wrap">
<h1>分镜表 · %(title)s</h1>
<p class="sub">由 storyboard/make.py 从 storyboard/data.py 生成；要改内容改 data.py，再跑一遍。</p>
<div class="story">%(story)s</div>
<div class="set"><div><small>全片</small><b>%(secs).1f 秒 · %(frames)d 帧 · %(nshots)d 个镜头</b></div>
<div><small>画幅</small><b>横屏 %(w)d×%(h)d · %(fps)d 帧每秒</b></div>
<div><small>播放速度</small><b>%(sn)d/%(sd)d 倍（变速旋钮在 data.py）</b></div>
<div><small>声音</small><b>一条不断的小曲 · 约 %(lufs).0f LUFS</b></div></div>
<h2>时间轴</h2>
<div class="bar">%(bar)s</div><div class="ticks">%(ticks)s</div>
<p class="note">块宽按帧数；下面的竖线是音效点（彩色 = 品牌色）。片尾最后一帧硬切，接回片头牌往下砸，能循环。</p>
<h2>分镜表（按镜头）</h2>
<div class="tbl"><table><thead><tr><th>镜头</th><th>发生什么</th><th>机位</th><th>上屏的字</th><th>声音</th></tr></thead><tbody>%(rows)s</tbody></table></div>
<h2>逐拍</h2>
<div class="tbl"><table><thead><tr><th>秒</th><th>全片帧</th><th>谁</th><th>干什么</th><th>层</th><th>音效</th></tr></thead><tbody>%(beats)s</tbody></table></div>
<h2>全片上屏的字（只有这些）</h2>
<div class="chips">%(chips)s</div>
<h2>界面</h2>
<p>左上任务栏 %(tbn)d 格（%(icons)s），时间牌出现那一帧一起砸进来；「妥」印飞进第 1 格，第 %(ding)s 秒「叮」亮成品牌色。</p>
</div></body></html>
''' % dict(title=E(P.TITLE), css=CSS.replace('@@ACC@@', acc), story=E(story), secs=total / P.FPS, frames=total,
           nshots=len(P.SHOTS), w=P.SIZE[0], h=P.SIZE[1], fps=P.FPS, sn=P.SPEED_NUM, sd=P.SPEED_DEN,
           lufs=SB.FILM['loudness'], bar=bar, ticks=ticks, rows=rows, beats=beat_rows,
           chips=''.join('<span>%s</span>' % E(t) for t in SB.TEXTS), tbn=P.TB_N, icons=E('、'.join(P.TB_ICONS)),
           ding=' / '.join(sec(d) for d in P.TB_DING))
    return body


def main():
    md = ROOT / 'shots' / 'STORYBOARD.md'
    md.write_text(make_md(), encoding='utf-8')
    page = HERE / '分镜表.html'
    page.write_text(make_html(), encoding='utf-8')
    print('OUT', md.relative_to(ROOT))
    print('OUT', page.relative_to(ROOT))


if __name__ == '__main__':
    main()
