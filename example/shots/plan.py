"""全片总表：段的帧数和起点、每个拍点在全片第几帧、任务栏和时间牌的时间、卡点表、播放速度。

只放数据和换算，不建任何东西。数据唯一来源是 storyboard/data.py；这里只把「段内帧号」换成「全片帧号」。
写镜头、做界面（引擎 day_ui2 也读这个文件）、做声音、机检，都从这里取数，不要各自换算。

时间约定：24 帧每秒。段 seg 的段内第 f 帧 → 全片帧号 = START[seg] + f。
换一条片：不用改这个文件，改 storyboard/data.py。
"""
import os
import importlib.util

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
_spec = importlib.util.spec_from_file_location('storyboard_data', os.path.join(_ROOT, 'storyboard', 'data.py'))
SB = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SB)

FPS = int(SB.FILM['fps'])
SIZE = tuple(SB.FILM['size'])
TITLE = SB.FILM['title']

# ================================================================ 段和帧数
ORDER = [s['id'] for s in SB.SEGS]                       # 段的顺序，比如 ['T', '1']
FRAMES = {s['id']: int(s['frames']) for s in SB.SEGS}    # 每段多少个故事帧
NAME = {s['id']: s['name'] for s in SB.SEGS}
START = {}
_acc = 0
for _s in ORDER:
    START[_s] = _acc
    _acc += FRAMES[_s]
TOTAL = _acc                                             # 全片故事帧数


def gf(seg, f):
    """段 seg 的段内第 f 帧 → 全片帧号（不夹边：给段外的数会原样算出段外的帧号）。"""
    return START[str(seg)] + f


def seg_of(g):
    """全片帧号 → (段, 段内帧)。"""
    for s in ORDER:
        if START[s] <= g < START[s] + FRAMES[s]:
            return s, g - START[s]
    raise ValueError(g)


# ================================================================ 播放速度（变速旋钮）
# 本文件和所有镜头、世界、声音里的帧号都是「故事帧」，改速度时一个都不改。
# 成片按 SPEED = 分子 / 分母 播放：成片第 n 帧画的是故事帧 n × 分子 / 分母（大多是小数），仍是 24 帧每秒。
# 默认取 storyboard/data.py 的 FILM['speed']（1 倍）；环境变量 INKLINE_SPEED=8/7 临时覆盖（=1 回到原速）。
# 要求：TOTAL × 分母 能被分子整除（成片帧数是整数）。


def _speed():
    v = os.environ.get('INKLINE_SPEED')
    if v:
        if '/' in v:
            a, b = v.split('/')
            return int(a), int(b)
        return int(v), 1
    return tuple(int(x) for x in SB.FILM.get('speed', (1, 1)))


SPEED_NUM, SPEED_DEN = _speed()
SPEED = SPEED_NUM / SPEED_DEN
OUT_TOTAL = TOTAL * SPEED_DEN // SPEED_NUM               # 成片帧数（1 倍时 = TOTAL）
assert OUT_TOTAL * SPEED_NUM == TOTAL * SPEED_DEN, '全片 %d 个故事帧按 %d/%d 倍换不成整数个成片帧' % (TOTAL, SPEED_NUM, SPEED_DEN)


def story_of(n):
    """成片第 n 帧 → 故事帧（可能是小数）。"""
    return n * SPEED_NUM / SPEED_DEN


def out_first(gs):
    """故事帧 gs 以后（含）的第一个成片帧：story_of(n) >= gs 的最小 n。"""
    return -((-int(round(gs * SPEED_DEN * 1000))) // (SPEED_NUM * 1000))


def story_sec(gs):
    """故事帧 → 成片里的秒数。"""
    return gs / (FPS * SPEED)


# ================================================================ 拍点：段内帧号 → 全片帧号
def _glob(seg, f):
    if isinstance(f, tuple):
        return tuple(gf(seg, x) for x in f)
    if isinstance(f, list):
        return [gf(seg, x) for x in f]
    return gf(seg, f)


# 每一拍：dict(seg, key, f（段内，原样）, gf（全片：数 / (起, 止) / [几个]）, who, what, layer, sound, ui)
BEATS = [dict(seg=s, key=b['key'], f=b['f'], gf=_glob(s, b['f']), who=b['who'], what=b['what'], layer=b['layer'],
              sound=b.get('sound'), ui=bool(b.get('ui'))) for s in ORDER for b in SB.BEATS.get(s, [])]
BEAT = {(b['seg'], b['key']): b for b in BEATS}


def B(seg, key):
    """拍点 (段, 名) 的全片帧号：一个数就是那一帧；一段 (起, 止) 或几个 [a, b, c] 给第一个。要全部用 beat_frames。"""
    v = BEAT[(str(seg), key)]['gf']
    return v[0] if isinstance(v, (tuple, list)) else v


def beat_frames(seg, key):
    """拍点 (段, 名) 的全部全片帧号（列表）：一个数 → [它]；(起, 止) → [起, 止]；[a, b, c] → 原样。"""
    v = BEAT[(str(seg), key)]['gf']
    return list(v) if isinstance(v, (tuple, list)) else [v]


# 卡点表：带 sound 的拍点就是卡点，卡点名 = 拍点名。{名: dict(seg, frames=[全片帧, …], sound)}
# 镜头烘焙时可以把真实事件帧回填到 work/cues/<镜头名>.json（common.Kit.cue），声音那一路优先用回填。
CUES = {b['key']: dict(seg=b['seg'], frames=beat_frames(b['seg'], b['key']), sound=b['sound'])
        for b in BEATS if b['sound']}
assert len(CUES) == len([b for b in BEATS if b['sound']]), '带声音的拍点重名了'

# ================================================================ 左上任务栏（引擎 day_ui2 的「妥」印飞行读这里的 TB_*）
TB_ICONS = tuple(SB.TASKBAR['icons'])                    # 从左到右每格的图标
TB_N = len(TB_ICONS)                                     # 几格
TB_SLAM = B(*SB.TASKBAR['slam'])                         # 砸进左上角那一帧（之前不画）
TB_FLY = 6                                               # 「妥」印揭起、沿弧线飞进图标用几帧；第 7 帧「叮」
TB_FLY_START = []                                        # 第 i 格的印起飞那一帧（下标 = 格子，从 0 起连续）
for _i, _fl in enumerate(SB.FLIGHTS):
    assert _fl['slot'] == _i, 'FLIGHTS 要按格子 0、1、2… 依次写（第 %d 条写成了第 %d 格）' % (_i, _fl['slot'])
    assert _fl['slot'] < TB_N, '任务栏只有 %d 格' % TB_N
    TB_FLY_START.append(B(_fl['seg'], _fl['beat']))
TB_DING = [f + TB_FLY for f in TB_FLY_START]             # 第 i 格亮成 ◆ 的帧（= 声音里的「叮」）

# ================================================================ 时间牌（左下角，引擎 day_ui2.signs 读 SIGNS / SIGN_SINK）
SIGN_RISE, SIGN_SINK = 4, 5                              # 冒出来 4 帧（带回弹，「咚」在第 0 帧），沉下去 5 帧
SIGNS = [(s['id'], s['sign']['text'], gf(s['id'], s['sign']['at']), gf(s['id'], s['sign']['hold']),
          s['sign'].get('where', 'corner')) for s in SB.SEGS if s.get('sign')]

# ================================================================ 镜头文件
# 一段可以按机位拆成几个镜头文件 shots/<名字小写>.py，文件里写 SEG / OFF / FRAMES（段、段内起始帧、帧数），
# 同一段的几个文件首尾相接、正好铺满本段。下面按 data.py 的 SEGS[*]['shots'] 列出来，镜头文件里的三个数必须和它一样。
SHOTS = [dict(name=n, seg=s['id'], off=int(o), frames=int(k), desc=d) for s in SB.SEGS for (n, o, k, d) in s['shots']]
for _s in ORDER:
    _row = sorted((r for r in SHOTS if r['seg'] == _s), key=lambda r: r['off'])
    _at = 0
    for _r in _row:
        assert _r['off'] == _at, '第 %s 段的镜头 %s 没有接上（应该从第 %d 帧开始）' % (_s, _r['name'], _at)
        _at += _r['frames']
    assert _at == FRAMES[_s], '第 %s 段的镜头加起来 %d 帧，本段 %d 帧' % (_s, _at, FRAMES[_s])
SHOT = {r['name']: r for r in SHOTS}

# ================================================================ 改播放速度时要保护的界面帧
# 只亮一两帧的界面事件，改速度以后每一帧都要画到（公共件 common.ui_table 用）：任务栏砸进来、「妥」印揭起到「叮」后两帧、
# 时间牌冒出来的回弹、data.py 里标了 ui=True 的拍点（那一帧 + 下一帧）。全片故事帧，两头都算。
UI_PROTECT = [(TB_SLAM, TB_SLAM + 5)]
UI_PROTECT += [(a, d + 2) for a, d in zip(TB_FLY_START, TB_DING)]
UI_PROTECT += [(f0, f0 + 3) for _seg, _txt, f0, _fs, _w in SIGNS]
UI_PROTECT += [(f, f + 1) for b in BEATS if b['ui'] for f in beat_frames(b['seg'], b['key'])[:1]]
