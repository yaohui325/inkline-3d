#!/usr/bin/env python3
"""样片配乐 + 音效：一条不断的小曲 + 卡在画面那一帧的音效。全部用 numpy / scipy 算波形，不用素材、不联网。

在工程目录（本文件所在目录）跑：
    <python> audio_film.py            生成 work/audio/score.wav，打印并写出核对表 work/audio/cue_table.txt
    <python> audio_film.py --cues     只打印最终卡点表（回填之后的，标出每项来自默认还是哪个回填文件），不出声音
<python> 是装好依赖的工程 Python（见 README.md）。引擎位置：环境变量 INKLINE_HOME（技能目录）优先，
没设就用本工程上一级的 engine/，再不行读 tools/new_film.py 生成的 ./ink 里记的位置。

时间从哪来（换一条片只改 storyboard/data.py，这里不用改）：
  - 卡点：shots/plan.py 的 CUES（data.py 里带 sound 的拍点，卡点名 = 拍点名）。镜头烘焙时 common.Kit.cue 把真实事件帧回填到
    work/cues/<镜头名>.json（格式 {"seg": "1", "cues": {"卡点名": [全片故事帧, …]}}）。某个卡点在某一段有回填，
    这一段的这个卡点就整个换成回填的帧；没有回填照默认。回填里写错的条目不用、列在核对表里。
  - 配乐的段落：下面的 SECTIONS 按拍点名取帧（几点换乐器）。
  - 播放速度：shots/plan.py 的 SPEED（INKLINE_SPEED 环境变量临时覆盖）。帧号全是故事帧；故事帧 f 在成片里是第
    f / (24 × SPEED) 秒。声音本身的长度（衰减、包络）保持真实秒数，不变调。

配乐：全片一个速度（每拍 BEAT 个故事帧，原速 120 BPM），一套和弦进行（HARMONY，一小节一个和弦），一条主旋律（THEME）
按全局拍子走；段落之间拍子和低音接着走，只换主奏乐器和配器。片尾最后一帧硬切，接回第 0 帧正好是新一小节的第一拍（能循环）。
音效：SOUNDS（data.py）里每一种对应下面 SFX 表里的一个合成函数；卡点那一帧起音，同时配乐让一下（DUCK）。
母带：整片响度 LOUDNESS（data.py 的 FILM['loudness']），真峰值不超过 FILM['peak']（限幅器压到再低 0.5 dB，留给 AAC 编码）。

产物（48 kHz / 16 位 / 双声道，长度 = 成片帧数 × 2000 个采样点）：
    work/audio/score.wav       配乐 + 音效（拼片用这个）
    work/audio/cue_table.txt   核对表：每个卡点的帧、秒、来源、量到的起音偏差、音效比配乐高几 dB
"""
import argparse
import json
import math
import os
import re
import shlex
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True                     # 不往 shots/、engine/ 里留缓存
HERE = Path(__file__).resolve().parent


def find_engine():
    """引擎目录：INKLINE_HOME（技能目录）→ 本工程上一级的 engine/ → ./ink 里记的技能目录。"""
    cands = []
    if os.environ.get('INKLINE_HOME'):
        cands.append(Path(os.environ['INKLINE_HOME']).expanduser() / 'engine')
    cands.append(HERE.parent / 'engine')
    ink = HERE / 'ink'
    if ink.is_file():
        m = re.search(r'SKILL="\$PROJECT"/(.+)', ink.read_text(encoding='utf-8'))
        if m:
            cands.append(HERE / shlex.split(m.group(1))[0] / 'engine')
    for c in cands:
        if (c / 'run.py').is_file():
            return c.resolve()
    raise SystemExit('找不到引擎：请设环境变量 INKLINE_HOME=<技能目录>')


ENGINE = find_engine()
os.environ.setdefault('INKLINE_PROJECT', str(HERE))
sys.path[:0] = [str(HERE), str(ENGINE)]

import numpy as np                                 # noqa: E402
from scipy.io import wavfile                       # noqa: E402

import audio as A                                  # noqa: E402  引擎：合成器、限幅、响度
import audio_day as AD                             # noqa: E402  引擎：可复用音效
from shots import plan as P                        # noqa: E402

T, R, lp, hp, bp, gsin, modal, edge, st, mtof = A.T, A.R, A.lp, A.hp, A.bp, A.gsin, A.modal, A.edge, A.st, A.mtof

# ================================================================ 时间基
SR = 48000
FPS = P.FPS
OUT_SPF = SR // FPS                                # 成片每帧 2000 个采样点
SPF = SR * P.SPEED_DEN / (FPS * P.SPEED_NUM)       # 每个故事帧几个采样点（原速 2000）
N = P.OUT_TOTAL * OUT_SPF                          # 整条声音的采样点数 = 成片时长
OUT = HERE / 'work' / 'audio'
CUE_DIR = HERE / 'work' / 'cues'
LOUDNESS = float(P.SB.FILM.get('loudness', -16.0))
PEAK = float(P.SB.FILM.get('peak', -1.0))
CEILING = PEAK - 0.5                               # 限幅器的真峰值上限：比交付线再低 0.5 dB，留给 AAC 编码的过冲


def smp(f):
    """故事帧 → 采样点。"""
    return int(round(f * SPF))


def out_frame(f):
    """故事帧 → 成片帧（小数）。"""
    return f * P.SPEED_DEN / P.SPEED_NUM


# ================================================================ 卡点：默认表 + 回填
def load_cues(cue_dir=CUE_DIR):
    """返回 (cues, source, problems)：cues = {卡点名: dict(seg, frames, sound)}；source = {卡点名: 来源说明}。"""
    cues = {k: dict(v, frames=list(v['frames'])) for k, v in P.CUES.items()}
    source = {k: '默认（data.py）' for k in cues}
    problems = []
    got = {}                                       # (卡点名, 段) → [帧, …]，几个镜头回填同一段的同一卡点就合起来
    files = sorted(cue_dir.glob('*.json')) if cue_dir.is_dir() else []
    for fp in files:
        try:
            d = json.loads(fp.read_text(encoding='utf-8'))
            seg, items = str(d['seg']), dict(d['cues'])
        except (ValueError, KeyError, TypeError) as ex:
            problems.append('%s 读不懂（%s），没用' % (fp.name, ex))
            continue
        lo, hi = P.START.get(seg, -1), P.START.get(seg, -1) + P.FRAMES.get(seg, 0)
        for name, frames in items.items():
            if name not in cues:
                problems.append('%s 里的卡点「%s」不在卡点表里（data.py 没给它配声音），没用' % (fp.name, name))
                continue
            if cues[name]['seg'] != seg:
                problems.append('%s 里的卡点「%s」属于第 %s 段，回填写成了第 %s 段，没用' % (fp.name, name, cues[name]['seg'], seg))
                continue
            ok = [f for f in frames if isinstance(f, (int, float)) and lo <= f < hi]
            if len(ok) != len(frames):
                problems.append('%s 里「%s」有帧号不在第 %s 段（%d–%d），去掉了' % (fp.name, name, seg, lo, hi - 1))
            if ok:
                got.setdefault((name, seg), ([], []))
                got[(name, seg)][0].extend(ok)
                got[(name, seg)][1].append(fp.name)
    for (name, seg), (frames, names) in got.items():
        cues[name]['frames'] = sorted(frames)
        source[name] = '回填 ' + '、'.join(names)
    return cues, source, problems


CUES, CUE_SRC, CUE_PROBLEMS = load_cues()


def cue(name, i=0):
    return CUES[name]['frames'][i]


# ================================================================ 配乐的格子与和声
BEAT = 12                                          # 每拍几个故事帧（原速 120 BPM）；全片长度要是整拍（228 帧 = 19 拍），循环时拍子才接得上
BAR = 4                                            # 一小节几拍
HARMONY = ('C', 'Am', 'F', 'G', 'Fm')              # 一小节一个和弦，按小节循环；最后一小节换小调色彩（影子罩下来）
CHORD = {                                          # 和弦名 → (低音 MIDI, 中音区三和弦 MIDI)
    'C': (36, (60, 64, 67)), 'Am': (45, (57, 60, 64)), 'F': (41, (57, 60, 65)), 'G': (43, (55, 59, 62)),
    'Fm': (41, (56, 60, 65)),
}
# 主旋律：(第几拍起, 几拍长, MIDI)；20 拍正好 5 小节，跟和声一起走（最后一小节是影子段，主旋律停，片子在第 19 拍硬切）
THEME = ((0, 1, 76), (1, .5, 79), (1.5, .5, 76), (2, 1, 72), (3, 1, 74),
         (4, 1.5, 76), (5.5, .5, 74), (6, 1, 72), (7, 1, 69),
         (8, .5, 69), (8.5, .5, 72), (9, 1, 77), (10, .5, 76), (10.5, .5, 74), (11, 1, 72),
         (12, 1, 71), (13, 1, 74), (14, 1, 79), (15, .5, 77), (15.5, .5, 74),
         (16, 1, 68), (17, 1, 72), (18, 1, 77), (19, 1, 75))
THEME_LEN = 20


def chord_at(f):
    return HARMONY[int(f // (BEAT * BAR)) % len(HARMONY)]


# 段落：(名字, 从哪一拍点开始)。到下一段开始为止；只换乐器，拍子不断。
SECTIONS = (
    ('title', 0),                                  # 片头牌：拨弦主旋律 + 鼓
    ('morning', P.B('1', 'sign')),                 # 上午 9:00 打哈欠：音乐盒主旋律、木鱼走针、垫底和弦，没有鼓
    ('rush', P.B('1', 'land')),                    # 气泡砸下来到盖章：拨奏 + 八分低音 + 军鼓，最密
    ('done', P.B('1', 'stamp')),                   # 盖完章、印飞进任务栏：钟琴主旋律，松下来
    ('shadow', P.B('1', 'shadow')),                # 影子罩下来：主旋律停，只剩低音心跳 + 越来越亮的和弦 + 走针
)
SEC_GAIN = {'title': 1.0, 'morning': 1.2, 'rush': 1.0, 'done': 0.95, 'shadow': 1.0}


def sec_at(f):
    name = SECTIONS[0][0]
    for s, f0 in SECTIONS:
        if f >= f0:
            name = s
    return name


def sec_span(name):
    for i, (s, f0) in enumerate(SECTIONS):
        if s == name:
            return f0, (SECTIONS[i + 1][1] if i + 1 < len(SECTIONS) else P.TOTAL)
    raise KeyError(name)


# ================================================================ 乐器（几件合成乐器，都很短）
@lru_cache(maxsize=None)
def pluck(m, sec=0.5, bright=1.0, decay=4.0):
    """拨弦（加法合成）：每个泛音一条衰减正弦，高泛音衰减得快。"""
    t = T(sec)
    f = mtof(m)
    y = np.zeros_like(t)
    for h in range(1, 25):
        if h * f > 15000:
            break
        a = abs(math.sin(math.pi * h * 0.19)) / h ** (1.25 - 0.25 * bright)
        y += a * np.sin(2 * np.pi * h * f * t + 0.7 * h) * np.exp(-decay * (1 + 0.3 * h ** 1.3 / bright) * t)
    return edge(y / 1.5 * np.minimum(1, t / 0.0012), 0, 0.02)


@lru_cache(maxsize=None)
def mbox(m, sec=1.6):
    """音乐盒：基音 + 很弱的八度 + 簧片的 6.27 倍泛音，起音一下「叮」，慢慢衰减（犯困的早上）。"""
    t = T(sec)
    f = mtof(m)
    y = modal(t, ((f, 1.0, 2.4), (2.0 * f, 0.12, 5.0), (6.27 * f, 0.12, 13.0)), (0.0, 0.7, 1.3))
    y += hp(R('mbox%d' % m).standard_normal(len(t)), 5000) * np.exp(-t * 900) * 0.12
    return edge(y * np.minimum(1, t / 0.0008), 0, 0.04)


@lru_cache(maxsize=None)
def glock(m, sec=1.6):
    """钟琴：亮、长，泛音不和谐（2.76、5.40 倍）。"""
    t = T(sec)
    f = mtof(m)
    y = modal(t, ((f, 1.0, 1.9), (2.76 * f, 0.35, 4.5), (5.40 * f, 0.15, 8.0)), (0, 0.4, 0.9))
    return edge(y * np.minimum(1, t / 0.0005), 0, 0.04)


@lru_cache(maxsize=None)
def soft_bass(m, sec):
    """很软的低音（正弦 + 一点二次谐波）。"""
    t = T(sec)
    f = mtof(m)
    y = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t + 0.3)
    env = np.minimum(1, t / 0.012) * (0.6 + 0.4 * np.exp(-t * 3)) * np.clip((sec - t) / 0.1, 0, 1)
    return y * env * 0.7


@lru_cache(maxsize=None)
def snare(name='snare', tone=190.0):
    t = T(0.3)
    n = len(t)
    r = R(name)
    nz = bp(r.standard_normal(n), 1500, 8500) * np.exp(-t * 22)
    body = (np.sin(2 * np.pi * tone * t) + 0.5 * np.sin(2 * np.pi * tone * 1.7 * t)) * np.exp(-t * 35) * 0.6
    crack = hp(r.standard_normal(n), 4000) * np.exp(-t * 400) * 0.5
    return edge(A.normalize(nz + body + crack), 0.0003, 0.02)


@lru_cache(maxsize=None)
def woodtick(hi=True):
    """小木鱼「嘀嗒」：像钟在走。"""
    t = T(0.12)
    s = 1.0 if hi else 0.75
    y = modal(t, ((1900 * s, 0.6, 70), (3100 * s, 0.3, 90)))
    y += bp(R('tick%s' % hi).standard_normal(len(t)), 2000, 8000) * np.exp(-t * 600) * 0.5
    return edge(y * np.minimum(1, t / 0.0003), 0, 0.01)


class Bus:
    """立体声轨：add(声音, 故事帧, 音量, 声像)。超出片尾的部分直接切掉（片尾是硬切）。"""

    def __init__(self):
        self.x = np.zeros((N, 2))

    def add(self, y, f, gain=1.0, pan=0.0):
        y = np.asarray(y, float)
        if y.ndim == 1:
            y = st(y, pan)
        s = smp(f)
        a, b = max(0, -s), min(len(y), N - s)
        if b > a:
            self.x[s + a:s + b] += y[a:b] * gain


def beats_in(f0, f1, step=1.0):
    """[f0, f1) 里落在格子上的拍（以拍为单位，step = 几拍一下）。"""
    k = math.ceil(f0 / (BEAT * step) - 1e-9)
    out = []
    while k * BEAT * step < f1 - 1e-9:
        out.append(k * step)
        k += 1
    return out


def build_music():
    bus = Bus()
    kick = A.kick(f0=150.0, f1=55.0, click=0.25, adec=12.0, name='kick_film')
    hat = A.hat()
    for name, _f0 in SECTIONS:
        a, b = sec_span(name)
        g = SEC_GAIN[name]
        # 主旋律：主旋律按全局拍子走，每段从当时那一拍接着弹
        inst = {'title': lambda m, d: pluck(m, 0.6, 1.2, 3.0), 'morning': lambda m, d: mbox(m),
                'rush': lambda m, d: pluck(m, 0.4, 1.0, 7.0), 'done': lambda m, d: glock(m + 12)}.get(name)
        if inst:
            for loop in range(int(a // (BEAT * THEME_LEN)), int(b // (BEAT * THEME_LEN)) + 1):
                for pos, dur, m in THEME:
                    f = (loop * THEME_LEN + pos) * BEAT
                    if a <= f < b:
                        bus.add(inst(m, dur), f, 0.32 * g, pan=0.15)
        # 低音：每拍一下（rush 每半拍一下，morning 每两拍一下，shadow 每拍一下越来越响）
        step = {'rush': 0.5, 'morning': 2.0}.get(name, 1.0)
        for k in beats_in(a, b, step):
            f = k * BEAT
            root = CHORD[chord_at(f)][0]
            if name == 'shadow':
                u = (f - a) / max(1, b - a)
                bus.add(soft_bass(root, 0.45), f, (0.55 + 0.45 * u) * g)
            else:
                bus.add(soft_bass(root, step * BEAT / FPS / P.SPEED * 0.95), f, 0.55 * g)
        # 鼓：片头、rush、done 有底鼓；rush 加军鼓（2、4 拍）；片头、rush、done 有八分踩镲
        if name in ('title', 'rush', 'done', 'shadow'):
            for k in beats_in(a, b, 1.0 if name in ('rush', 'shadow') else 2.0):
                bus.add(kick, k * BEAT, (0.45 if name == 'shadow' else 0.6) * g)
        if name == 'rush':
            for k in beats_in(a, b, 1.0):
                if int(round(k)) % 2 == 1:
                    bus.add(snare(), k * BEAT, 0.28 * g)
        if name in ('title', 'rush', 'done'):
            for k in beats_in(a, b, 0.5):
                bus.add(hat, k * BEAT, (0.10 if (k * 2) % 2 == 0 else 0.07) * g, pan=0.3)
        # 走针：morning 和 shadow 每拍一下木鱼（像钟在走）
        if name in ('morning', 'shadow'):
            for k in beats_in(a, b, 1.0):
                bus.add(woodtick(int(round(k)) % 2 == 0), k * BEAT, 0.16 * g, pan=-0.25)
        # 垫底和弦：morning 很轻；shadow 一路变亮变响（紧张）
        if name in ('morning', 'shadow'):
            for bar in range(int(a // (BEAT * BAR)), int(math.ceil(b / (BEAT * BAR)))):
                f0 = max(a, bar * BEAT * BAR)
                f1 = min(b, (bar + 1) * BEAT * BAR)
                if f1 <= f0:
                    continue
                sec = (f1 - f0) / FPS / P.SPEED
                notes = CHORD[chord_at(f0)][1]
                if name == 'morning':
                    y = A.pad(notes, sec + 0.3, cutoff=900.0, attack=0.25, release=0.3, name='pad_m%d' % bar)
                    bus.add(y, f0, 0.35 * g)
                else:
                    y = A.pad(notes, sec + 0.05, cutoff=500.0, cutoff_end=3200.0, attack=0.4, release=0.05,
                              name='pad_s%d' % bar)
                    bus.add(y * np.linspace(0.4, 1.0, len(y))[:, None], f0, 0.55 * g)
    return bus.x


# ================================================================ 音效（SOUNDS 里每种一个函数）
def kuang(name, weight=1.0, metal=1.0, sec=1.0, water=1.0):
    """「哐」：重东西砸进水里——一记重击 + 铁皮余振 + 水花。weight 越大越低。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    w = weight ** 0.3
    hit = A.heavy_hit('film_' + name, f_hi=105.0 / w, f_lo=42.0 / w, sub_dec=5.0, punch=0.9, crack=0.7, sec=sec)
    clang = modal(t, ((210 / w, 0.5, 9), (347 / w, 0.42, 11), (563 / w, 0.35, 13), (911 / w, 0.25, 16),
                      (1427 / w, 0.16, 20)), r.random(5) * 6)
    y = st(np.tanh(1.2 * (hit * 0.9 + metal * clang * 0.5)) / np.tanh(1.2))
    sp = AD.splash('film_sp_' + name, size=1.3 * water)
    m = min(len(sp), n)
    y[:m] += sp[:m] * 0.6 * water
    return edge(y, 0, 0.04)


def dong(name, f0=261.6):
    """时间牌的「咚」：空心木牌被敲一下（几个不和谐的木头泛音 + 一下敲击 + 低频一墩）。f0 越低越闷。"""
    t = T(0.7)
    n = len(t)
    r = R(name)
    body = modal(t, ((f0, 1.0, 16), (2.57 * f0, 0.45, 30), (4.1 * f0, 0.22, 48), (6.3 * f0, 0.08, 70)), (0, 0.4, 0.9, 1.7))
    knock = bp(r.standard_normal(n), 700, 4500) * np.exp(-t * 260) * 0.55
    thump = gsin(95 + 60 * np.exp(-t * 50)) * np.exp(-t * 28) * 0.6
    y = np.tanh(1.4 * (body + knock + thump)) / np.tanh(1.4)
    return edge(y * np.minimum(1, t / 0.0006), 0, 0.03)


def pu(name, k=0):
    """「噗」：小机器人被压进水里——音高往下一沉 + 一口气 + 小水花。k = 第几只（一只比一只高一点）。"""
    t = T(0.35)
    n = len(t)
    r = R(name)
    p = 2 ** (k * 3 / 12)
    f = (420 - 260 * (1 - np.exp(-t / 0.04))) * p
    tone = gsin(f) * np.exp(-t * 16) * np.minimum(1, t / 0.002) * 0.8
    puff = lp(r.standard_normal(n), 1400) * np.exp(-t * 40) * 0.6
    y = st(tone + puff)
    sp = AD.splash('film_pu_' + name, size=0.45)
    m = min(len(sp), n)
    y[:m] += sp[:m] * 0.5
    return edge(y, 0, 0.03)


TWEAK = {'second_land': dict(f0=196.0, gain=0.7)}   # 个别卡点换个音高、音量：第二个气泡压到位的「咚」更低、更轻（再轻就压不过配乐 6 dB）
SFX = {                                            # 音效名 → 一次触发用哪个声音（i = 这个卡点的第几下）、音量
    'kuang': lambda key, i: (kuang(key, weight=1.4 if key == 'land' else 1.1, water=1.0 if key == 'land' else 0.7), 1.0),
    'dong': lambda key, i: (dong(key, f0=TWEAK.get(key, {}).get('f0', 261.6)), TWEAK.get(key, {}).get('gain', 0.8)),
    'pu': lambda key, i: (pu('%s%d' % (key, i), i), 0.75),
    'pa': lambda key, i: (AD.stamp_pa(key, weight=1.2), 1.0),
    'ding': lambda key, i: (AD.ding(mtof(84 + 2 * i), key + str(i)), 0.6),
}
assert set(P.SB.SOUNDS) <= set(SFX), 'data.py 的 SOUNDS 里有声音还没写合成函数：%s' % (set(P.SB.SOUNDS) - set(SFX))
DUCK = {'kuang': (0.6, 0.35), 'dong': (0.5, 0.25), 'pu': (0.4, 0.15), 'pa': (0.6, 0.3), 'ding': (0.45, 0.3)}   # 让多深、几秒恢复


def build_sfx():
    bus = Bus()
    events = []                                    # (故事帧, 卡点名, 音效名, 第几下)
    for key, c in CUES.items():
        for i, f in enumerate(c['frames']):
            y, g = SFX[c['sound']](key, i)
            bus.add(y, f, g)
            events.append((f, key, c['sound'], i))
    return bus.x, sorted(events)


def duck_curve(events):
    """音效出来时把配乐让开：卡点前 12 毫秒压下去，按指数恢复。"""
    g = np.ones(N)
    for f, _key, snd, _i in events:
        depth, rel = DUCK[snd]
        s0 = smp(f)
        a, b = max(0, s0 - int(0.012 * SR)), min(N, s0 + int(rel * 6 * SR))
        tt = (np.arange(a, b) - s0) / SR
        curve = np.where(tt < 0, 1 - depth * (1 + tt / 0.012), 1 - depth * np.exp(-np.maximum(tt, 0) / rel))
        g[a:b] = np.minimum(g[a:b], curve)
    return g


# ================================================================ 母带
MUSIC_IN_SCORE = 0.5                               # 混音里配乐相对音效的比例


def master(x, target=LOUDNESS):
    """整片拉到 target（默认 LOUDNESS），限幅到 CEILING；首尾各 3 毫秒去爆音（片尾硬切、循环接回片头）。"""
    gain_db = target - A.integrated_lufs(x)
    ceiling = CEILING
    y = x
    for _ in range(12):
        y = A.limiter(x * 10 ** (gain_db / 20), ceiling)
        e = int(0.003 * SR)
        y[:e] *= np.linspace(0, 1, e)[:, None]
        y[-e:] *= np.linspace(1, 0, e)[:, None]
        lufs = A.integrated_lufs(y)
        tp = 20 * math.log10(A.true_peak(y))
        if tp > CEILING + 0.05:
            ceiling -= tp - CEILING + 0.05
            continue
        if abs(lufs - target) < 0.05:
            break
        gain_db += target - lufs
    return y, lufs, tp


def to_int16(y):
    return np.clip(np.round(y * 32767.0), -32767, 32767).astype('<i2')


# ================================================================ 核对表
def rms_db(x, s0, s1):
    s0, s1 = max(0, s0), min(len(x), s1)
    return 10 * math.log10(float((x[s0:s1] ** 2).mean()) + 1e-20) if s1 > s0 else -200.0


def cue_lines():
    lines = ['卡点表（全片故事帧；成片秒 = 成片帧 / 24；播放速度 %d/%d）' % (P.SPEED_NUM, P.SPEED_DEN)]
    for key, c in sorted(CUES.items(), key=lambda kv: kv[1]['frames'][0]):
        fs = c['frames']
        lines.append('  %-11s %-6s 段 %-2s 故事帧 %-16s 成片 %-22s %s' % (
            key, c['sound'], c['seg'], ','.join(str(f) for f in fs),
            ','.join('%.2f 秒' % (out_frame(f) / FPS) for f in fs), CUE_SRC[key]))
    for p in CUE_PROBLEMS:
        lines.append('  ★ ' + p)
    return lines


def check(music_mix, sfx, events, lufs, tp, fi, ftp):
    """逐条量：起音离卡点几帧（成片帧）、起音后 100 毫秒里音效比（让过的）配乐高几 dB。"""
    lines = cue_lines()
    lines.append('')
    lines.append('逐条核对（起音在音效分轨上量；「高出」= 音效比同时段配乐高几 dB，要 ≥ 6）')
    power, hop = A.band_db(sfx, None, None)
    ok = True
    for f, key, snd, i in events:
        fo = out_frame(f)
        at, rise, _lvl = A.onset_near(power, hop, fo, radius=1.5)
        s0 = smp(f)
        diff = rms_db(sfx, s0, s0 + int(0.1 * SR)) - rms_db(music_mix, s0, s0 + int(0.1 * SR))
        good = at is not None and abs(at - fo) <= 1.0 and diff >= 6.0
        ok &= good
        lines.append('  %-11s %-6s 第 %d 下  卡点成片帧 %7.2f  起音 %7s  偏差 %6s 帧  高出 %5.1f dB  %s' % (
            key, snd, i + 1, fo, '—' if at is None else '%.2f' % at, '—' if at is None else '%+.2f' % (at - fo), diff,
            '通过' if good else '不通过'))
    lines.append('')
    lines.append('整片：%d 个采样点 = %.3f 秒（成片 %d 帧 = %.3f 秒）；引擎近似 BS.1770 响度 %.2f LUFS，真峰值 %.2f dBTP'
                 % (N, N / SR, P.OUT_TOTAL, P.OUT_TOTAL / FPS, lufs, tp))
    whole = P.TOTAL % BEAT == 0                    # 片尾硬切回片头：全片是整拍，循环时拍子才不抢不拖（只提示，不计入通过）
    lines.append('循环接缝：全片 %d 个故事帧 = %.2f 拍%s' % (P.TOTAL, P.TOTAL / BEAT, '，整拍，拍子接得上' if whole
                 else '，不是整拍——循环播放时片尾那一拍会被截断（★提示：把片长调成 BEAT 的整数倍）'))
    if fi is not None:
        lines.append('ffmpeg ebur128 复量 score.wav：%.2f LUFS（目标 %.1f ± 0.5），真峰值 %.2f dBTP（上限 %.1f）'
                     % (fi, LOUDNESS, ftp, PEAK))
        ok &= abs(fi - LOUDNESS) <= 0.5 and ftp <= PEAK
    else:
        lines.append('ffmpeg 量不出响度（没装 ffmpeg？），响度和峰值未验证')
        ok = False
    lines.append('核对：%s' % ('全部通过' if ok else '有不通过的项（见上）'))
    return lines, ok


def ffmpeg_loudness(path):
    """用 ffmpeg 的 ebur128 滤镜量（ITU-R BS.1770 整体响度，带门限；peak=true 量真峰值），量不出来给 (None, None)。
    不用 loudnorm 的 input_i：这条片实测它比 ebur128 低 0.5 LU，两种量法一差就踩到 ±0.5 的边；统一用 ebur128。"""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'ebur128=peak=true',
                        '-f', 'null', '-'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    s = r.stderr[r.stderr.rfind('Summary:'):]
    i = re.search(r'I:\s*([-+\d.]+)\s*LUFS', s)
    t = re.search(r'Peak:\s*([-+\d.]+)\s*dBFS', s)
    return (float(i.group(1)) if i else None), (float(t.group(1)) if t else None)


def main():
    ap = argparse.ArgumentParser(description='样片配乐 + 音效')
    ap.add_argument('--cues', action='store_true', help='只打印最终卡点表')
    a = ap.parse_args()
    if a.cues:
        print('\n'.join(cue_lines()))
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    print('合成配乐 …', flush=True)
    music = build_music()
    print('合成音效 …', flush=True)
    sfx, events = build_sfx()
    music_mix = music * (duck_curve(events) * MUSIC_IN_SCORE)[:, None]
    score, lufs, tp = master(music_mix + sfx)
    wavfile.write(OUT / 'score.wav', SR, to_int16(score))
    fi, ftp = ffmpeg_loudness(OUT / 'score.wav')
    if fi is not None and abs(fi - LOUDNESS) > 0.2:
        # 自己算的响度和 ffmpeg（成片验收用它）差了零点几 dB：按 ffmpeg 的读数把目标挪一下，再做一遍
        score, lufs, tp = master(music_mix + sfx, target=LOUDNESS - (fi - lufs))
        wavfile.write(OUT / 'score.wav', SR, to_int16(score))
        fi, ftp = ffmpeg_loudness(OUT / 'score.wav')
    lines, ok = check(music_mix, sfx, events, lufs, tp, fi, ftp)
    (OUT / 'cue_table.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    print('OUT', (OUT / 'score.wav').relative_to(HERE))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
