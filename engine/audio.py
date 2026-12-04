#!/usr/bin/env python3
"""音频合成器库，内附《超级个体》早期试验片的配乐 + 音效。
全部用 numpy / scipy 算波形，不用任何素材、不联网。

不带参数只打印说明，以退出码 2 结束，不写文件。
新片的声音脚本请照 example/audio_film.py 编写。

生成早期试验配乐的全部三个文件（两次运行逐字节相同）：
    .venv/bin/python "<技能目录>/engine/audio.py" --demo
只核对 work/audio/demo/ 下已生成的文件（时长 / 峰值 / 响度 / 静音段 / 卡点表），
频谱图、波形图仍按原约定写入 work/audio/：
    .venv/bin/python "<技能目录>/engine/audio.py" --check

产物（48 kHz / 16 位 / 双声道 / 正好 27.25 秒 = 1 308 000 个采样点）：
    work/audio/demo/score.wav   配乐 + 音效完整混音
    work/audio/demo/sfx.wav     只有音效（没有节拍和旋律）
    work/audio/demo/music.wav   只有配乐
画面帧数微调：只改下面的「卡点表 F」和「配乐段落表 M / HARMONY」里的帧号，重跑即可。
"""
import argparse
import math
import re
import shutil
import subprocess
import sys
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile
from scipy.ndimage import maximum_filter1d, uniform_filter1d

# ════════════════════════════════════════════════════════════════════════
# 卡点表：全片帧号（24 帧每秒，第 0 帧 = 0 秒）。画面帧数微调只改这里。
# ════════════════════════════════════════════════════════════════════════
FPS = 24
TOTAL_FRAMES = 654                       # 27.25 秒（S10 从 84 帧缩到 60 帧）
BPM = 144                                # 一拍 = 10 帧，一小节 = 40 帧；第 0 帧是第一拍

SHOTS = {"S01": 0, "S02": 54, "S03": 78, "S04": 150, "S05": 192, "S06": 252,
         "S07": 336, "S08": 372, "S09": 402, "S10": 468, "S11": 528, "S12": 582}

F = {
    # S01 抢跑
    "bot_pass": (8, 18, 30),     # 三只召唤兽贴着镜头掠过的那一刻（「嗖」最响处），之后远去
    "bot_run_end": 54,           # 踩水声到这一帧为止
    # S02 压眉
    "brow": 54,                  # 音乐收一点，低音铺垫起
    # S03 口令封印
    "dong": 90,                  # 杖戳地「咚」
    "freeze": 92,                # 时间停止：节拍和一切声音抽空，只留高频长音 + 咚的余振
    # S04 执行
    "stamp": 162,                # 「执行」大印砸下
    "unfreeze": 164,             # 解冻：节拍带着上扬冲击回来
    "launch": 166,               # 召唤兽弹射出去的「嗖」
    # S05 Boss 登场
    "boss_rise": (198, 232),     # 破水升起：低频隆隆 + 水声渐强
    "boss_growl": 230,           # 低吼下滑音
    # S06 越打越长
    "zap": (260, 280, 300),      # 三次出手：电光命中
    "pop": (272, 292, 312),      # Boss 反而长出一节：滑稽的「啵」
    "roar": (312, 336),          # Boss 一吼（低频咆哮）
    "roar_wave": 316,            # 吼出的冲击波，把召唤兽掀飞
    # S07 关掉挂机
    "steps": (339, 345),         # 往前两步
    "auto_off": 350,             # 按下 AUTO OFF：界面「咔哒」
    "fruit_glow": (352, 372),    # 头顶柿子亮起来：由弱渐强的长音
    # S08 开口
    "tension": (372, 391),       # 紧张的上行音，越来越亮
    "hush": (391, 394),          # 张嘴前全部收住的留白（3 帧）
    "mouth_open": 394,           # 张嘴：音乐落地
    # S09 我宣布
    "dash": (402, 418),          # 冲刺：持续的风噪上行
    "brake": (418, 426),         # 急停：短促的刹车摩擦
    "shout": 426,                # 张嘴大喊：强冲击 + 号角式持续强音
    "charge_end": 438,           # 426–438 蓄势，号角音高持续上滑
    "pierce": (438, 446),        # 字枪贯穿：极快的高速掠过声
    "flash": 446,                # 白闪：全频一击
    # S10 七连爆
    "blast_first": 468,
    "blast_gap": 1.7,            # 每爆间隔 1.7 帧
    "blast_count": 7,
    "blast_pan": (-0.3, 0.6),    # 声像从中间偏左移到偏右
    "crit": 474,                 # 暴击提示音
    "debris": (478, 518),        # 残骸落水的零星噼啪和水声
    # S11 升级
    "pillar": 528,               # 升级光柱起：上升的亮音
    "level_up": 536,             # LEVEL UP：重音 + 约 1 秒向上琶音
    # S12 预告与片名
    "dark": 582,                 # 气氛转暗：低沉长音
    "eyes": 606,                 # 远处黑影双眼亮起：不祥低音重击 + 高频泛音
    "title": 622,                # 片名：收束重音 + 扫过的亮音
}
FADE_OUT_SEC = 0.3               # 结尾淡出

# 配乐段落（帧号；节拍网格固定从第 0 帧起）
M = {
    "intro": (0, 54),            # 第 0 帧就起拍
    "pull": (54, 92),            # 收一点：只剩轻拍 + 低音铺垫，92 硬切
    "groove": (170, 200),        # 解冻后回到节拍
    "boss": (200, 240),          # Boss 登场：半拍感，压重
    "battle": (240, 312),        # 越打越长：满编
    "bed": (312, 391),           # 吼声后只剩低铺底，391 硬切留白
    "drive": (400, 418),         # 冲刺：四踩 + 16 分音符贝斯，418 急停
    "charge": (426, 446),        # 蓄势：持续和弦垫在号角下面
    "victory": (480, 576),       # 胜利段（D 大调）
    "victory_arp_mute": (536, 562),   # 让出 LEVEL UP 琶音
    "dark": (582, 622),          # 转暗的低铺底；646 换收束和弦
}
# 和弦进行（起始帧, 和弦名）
HARMONY = [(0, "Dm"), (40, "Bb"), (54, "Dm"), (164, "Dm"), (200, "Bb"), (220, "A"),
           (240, "Dm"), (280, "Bb"), (300, "C"), (312, "Dm"),
           (480, "D"), (496, "Bm"), (508, "G"), (520, "A"), (536, "D"), (582, "Dm")]
CHORDS = {  # 名称: (贝斯根音 MIDI, 中音区三和弦 MIDI)
    "Dm": (38, (62, 65, 69)), "Bb": (34, (58, 62, 65)), "C": (36, (60, 64, 67)),
    "A": (33, (57, 61, 64)), "D": (38, (62, 66, 69)), "Bm": (35, (59, 62, 66)),
    "G": (31, (55, 59, 62)),
}

# ════════════════════════════════════════════════════════════════════════
# 基础常量
# ════════════════════════════════════════════════════════════════════════
SEED = 20261126
SR = 48000
SPF = SR // FPS                          # 每帧 2000 个采样点
N = TOTAL_FRAMES * SPF                   # 1 308 000 个采样点 = 27.25 秒
from paths import PROJECT, WORK
ROOT = PROJECT
OUT = WORK / "audio"
TARGET_LUFS = -14.0
CEILING_DBTP = -1.5                      # 限幅上限（真峰值），交付线是 −1 dBFS
BEAT_FRAMES = FPS * 60 / BPM            # 10 帧
MUSIC_IN_SCORE = 0.62                    # 混音里配乐相对音效的比例
SFX_IN_SCORE = 1.0


def blast_frames():
    return [F["blast_first"] + k * F["blast_gap"] for k in range(F["blast_count"])]


# ════════════════════════════════════════════════════════════════════════
# DSP 小工具
# ════════════════════════════════════════════════════════════════════════
def T(sec):
    return np.arange(max(1, int(round(sec * SR)))) / SR


def R(name):
    """每个声音用自己名字派生的固定种子：与生成顺序无关，两次运行完全一致。"""
    return np.random.default_rng([SEED, zlib.crc32(name.encode("utf-8"))])


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _sos(kind, f, order):
    return signal.butter(order, f, btype=kind, fs=SR, output="sos")


def lp(x, f, order=2):
    return signal.sosfilt(_sos("lowpass", f, order), x, axis=0)


def hp(x, f, order=2):
    return signal.sosfilt(_sos("highpass", f, order), x, axis=0)


def bp(x, lo, hi, order=2):
    return signal.sosfilt(_sos("bandpass", [lo, hi], order), x, axis=0)


def vfilt(x, fc, kind="lowpass", width=1.6, order=2, block=128):
    """逐块换系数的扫频滤波；fc 是每个采样点的截止（或中心）频率。"""
    x = np.asarray(x, float)
    fc = np.broadcast_to(np.asarray(fc, float), (len(x),))
    out = np.empty_like(x)
    zi = None
    for a in range(0, len(x), block):
        b = min(len(x), a + block)
        f = float(np.clip(fc[(a + b - 1) // 2], 25.0, SR * 0.45))
        if kind == "bandpass":
            sos = _sos("bandpass", [max(20.0, f / width), min(SR * 0.47, f * width)], order)
        else:
            sos = _sos(kind, f, order)
        if zi is None:
            zi = np.zeros((sos.shape[0], 2) + x.shape[1:])
        out[a:b], zi = signal.sosfilt(sos, x[a:b], axis=0, zi=zi)
    return out


def normalize(y):
    return y / max(float(np.max(np.abs(y))), 1e-12)


def unit_rms(y):
    return y / max(float(np.sqrt(np.mean(y ** 2))), 1e-12)


def edge(y, a=0.001, r=0.005):
    """首尾短淡入淡出，去爆音。"""
    n = len(y)
    e = np.ones(n)
    na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    if na:
        e[:na] = np.linspace(0, 1, na)
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr)
    return y * (e if y.ndim == 1 else e[:, None])


def st(y, pan=0.0):
    """单声道 → 双声道，等功率声像（居中时两边各为原值）。"""
    a = (np.clip(pan, -1, 1) + 1) * np.pi / 4
    return np.stack([y * np.cos(a), y * np.sin(a)], axis=1) * np.sqrt(2)


def balance(y2, pan):
    """双声道整体推声像。"""
    a = (np.clip(pan, -1, 1) + 1) * np.pi / 4
    return y2 * (np.array([np.cos(a), np.sin(a)]) * np.sqrt(2))


def _phase(freq, n, ph0=0.0):
    f = np.broadcast_to(np.asarray(freq, float), (n,))
    dt = f / SR
    p = (ph0 + np.concatenate(([0.0], np.cumsum(dt)[:-1]))) % 1.0
    return p, dt


def _blep(p, dt):
    y = np.zeros_like(p)
    m = p < dt
    x = p[m] / dt[m]
    y[m] = 2 * x - x * x - 1
    m = p > 1 - dt
    x = (p[m] - 1) / dt[m]
    y[m] = x * x + 2 * x + 1
    return y


def saw(freq, n, ph0=0.0):
    """polyBLEP 锯齿波（抗混叠）。"""
    p, dt = _phase(freq, n, ph0)
    return 2 * p - 1 - _blep(p, dt)


def pulse(freq, n, duty=0.5, ph0=0.0):
    """polyBLEP 方波 / 脉冲波（两路锯齿相减，无直流）。"""
    p, dt = _phase(freq, n, ph0)
    q = (p + duty) % 1.0
    return (2 * p - 1 - _blep(p, dt)) - (2 * q - 1 - _blep(q, dt))


def gsin(freq, n=None, ph0=0.0):
    """可变频率正弦（相位累加）。"""
    freq = np.asarray(freq, float)
    if n is None:
        n = len(freq)
    p, _ = _phase(freq, n, ph0)
    return np.sin(2 * np.pi * p)


def modal(t, modes, phases=None):
    """一组衰减正弦（木 / 金属的共振）：modes = [(频率, 幅度, 衰减), ...]"""
    y = np.zeros_like(t)
    for i, (f, a, d) in enumerate(modes):
        ph = 0.0 if phases is None else phases[i]
        y += a * np.sin(2 * np.pi * f * t + ph) * np.exp(-d * t)
    return y


def crackle(n, r, density, lo=1800, hi=9000):
    """稀疏随机脉冲：噼啪 / 电火花。density 可以是数组。"""
    gate = r.random(n) < density
    return bp(gate * r.standard_normal(n), lo, hi)


# ════════════════════════════════════════════════════════════════════════
# 混音总线 / 混响 / 抽空遮罩 / 闪避
# ════════════════════════════════════════════════════════════════════════
class Bus:
    def __init__(self):
        self.dry = np.zeros((N, 2))
        self.wet = np.zeros((N, 2))

    def add(self, y, frame, gain=1.0, pan=0.0, send=0.0):
        y = np.asarray(y, float)
        if y.ndim == 1:
            y = st(y, pan)
        start = int(round(frame * SPF))
        a, b = max(0, -start), min(len(y), N - start)
        if b <= a:
            return
        blk = y[a:b] * gain
        self.dry[start + a:start + b] += blk
        if send:
            self.wet[start + a:start + b] += blk * send

    def render(self, ir):
        out = self.dry.copy()
        if np.any(self.wet):
            for c in range(2):
                out[:, c] += signal.fftconvolve(self.wet[:, c], ir[:, c])[:N]
        return out


def reverb_ir(name, t60, length, lo=180, hi=6500, predelay=0.015):
    r = R(name)
    t = T(length)
    ir = r.standard_normal((len(t), 2)) * np.exp(-6.91 * t / t60)[:, None]
    ir = bp(ir, lo, hi)
    ir *= np.minimum(1, t / 0.03)[:, None]
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    return np.vstack([np.zeros((int(predelay * SR), 2)), ir])


def gate_mask(ranges, fade_out=0.008, fade_in=0.004):
    """区间内为 0 的增益曲线：区间起点开始 fade_out 内降到 0，到区间终点时刚好回到 1。"""
    g = np.ones(N)
    for f0, f1 in ranges:
        a, b = int(round(f0 * SPF)), int(round(f1 * SPF))
        fo, fi = int(fade_out * SR), int(fade_in * SR)
        g[a:a + fo] = np.minimum(g[a:a + fo], np.linspace(1, 0, fo))
        g[a + fo:b - fi] = 0
        g[b - fi:b] = np.minimum(g[b - fi:b], np.linspace(0, 1, fi))
    return g


def duck_curve(events):
    """混音里大音效出现时把配乐让开：events = [(帧, 深度 0..1, 恢复秒数), ...]"""
    g = np.ones(N)
    for fr, depth, rel in events:
        t0 = fr / FPS
        a, b = max(0, int((t0 - 0.012) * SR)), min(N, int((t0 + rel * 6) * SR))
        tt = np.arange(a, b) / SR - t0
        curve = np.where(tt < 0, 1 - depth * (1 + tt / 0.012), 1 - depth * np.exp(-np.maximum(tt, 0) / rel))
        g[a:b] = np.minimum(g[a:b], curve)
    return g


# ════════════════════════════════════════════════════════════════════════
# 配乐乐器
# ════════════════════════════════════════════════════════════════════════
@lru_cache(maxsize=None)
def kick(f0=165.0, f1=52.0, click=0.35, adec=10.0, name="kick"):
    t = T(0.36)
    n = len(t)
    body = gsin(f1 + (f0 - f1) * np.exp(-t * 32)) * np.exp(-t * adec)
    ck = hp(R(name).standard_normal(n), 3000) * np.exp(-t * 550) * click
    y = np.tanh(1.6 * (body + ck)) / np.tanh(1.6)
    return edge(y, 0.0004, 0.03)


@lru_cache(maxsize=None)
def clap(name="clap"):
    t = T(0.3)
    n = len(t)
    nz = bp(R(name).standard_normal(n), 1000, 7000)
    e = np.zeros(n)
    for d in (0.0, 0.009, 0.018):
        k = int(d * SR)
        e[k:] += np.exp(-300 * t[:n - k])
    k = int(0.018 * SR)
    e[k:] += 0.55 * np.exp(-17 * t[:n - k])
    body = np.sin(2 * np.pi * 190 * t) * np.exp(-38 * t) * 0.45
    return edge(normalize(nz * e * 0.5 + body), 0.0003, 0.02)


@lru_cache(maxsize=None)
def hat(name="hat", sec=0.09, decay=45.0):
    t = T(sec)
    n = len(t)
    r = R(name)
    metal = sum(pulse(f, n, 0.5, r.random()) for f in (3150, 4280, 5370, 6910, 8190))
    y = hp(r.standard_normal(n) + 0.25 * metal, 7000, 3)
    return edge(normalize(y * np.exp(-decay * t)), 0.0002, 0.01)


@lru_cache(maxsize=None)
def bass(note, sec, cutoff=850.0):
    t = T(sec)
    n = len(t)
    f = mtof(note)
    y = lp(0.5 * saw(f, n) + 0.3 * pulse(f, n, 0.5), cutoff, 2)
    sub = 0.4 * np.sin(2 * np.pi * f * t)
    e = np.minimum(1, t / 0.003) * (0.6 + 0.4 * np.exp(-12 * t)) * np.clip((sec - t) / 0.02, 0, 1)
    return np.tanh(1.5 * (y + sub) * e) / np.tanh(1.5)


@lru_cache(maxsize=None)
def blip(note, sec=0.11, duty=0.25, decay=20.0, cutoff=6500.0):
    t = T(sec)
    y = lp(0.5 * pulse(mtof(note), len(t), duty), cutoff, 2) * np.exp(-decay * t) * np.minimum(1, t / 0.002)
    return edge(y, 0, 0.006)


def pad(notes, sec, cutoff=1800.0, cutoff_end=None, attack=0.3, release=0.4, name="pad"):
    t = T(sec)
    n = len(t)
    r = R(name)
    out = np.zeros((n, 2))
    for m in notes:
        for det, p in ((-0.08, -0.75), (0.0, 0.0), (0.08, 0.75)):
            y = saw(mtof(m + det), n, r.random())
            a = (p + 1) * np.pi / 4
            out[:, 0] += y * np.cos(a)
            out[:, 1] += y * np.sin(a)
    out /= 2.2 * len(notes)
    out = vfilt(out, np.geomspace(cutoff, cutoff_end, n)) if cutoff_end else lp(out, cutoff, 2)
    e = np.minimum(1, t / attack) * np.clip((sec - t) / release, 0, 1)
    return out * e[:, None]


def drone(notes, sec, cutoff=450.0, attack=0.4, release=0.3, curve=None):
    """低音铺底：三角波 + 正弦，curve 为可选的音量曲线（与采样点等长）。"""
    t = T(sec)
    n = len(t)
    y = np.zeros(n)
    for i, m in enumerate(notes):
        f = mtof(m)
        p, _ = _phase(f, n, 0.13 * i)
        y += (4 * np.abs(p - 0.5) - 1) * 0.6 + 0.5 * np.sin(2 * np.pi * f * t + i)
    y = lp(y / len(notes), cutoff, 2)
    e = np.minimum(1, t / attack) * np.clip((sec - t) / release, 0, 1)
    if curve is not None:
        e = e * curve
    return y * e


@lru_cache(maxsize=None)
def crash(name="crash", sec=1.8, decay=2.6):
    t = T(sec)
    n = len(t)
    nz = R(name).standard_normal((n, 2))
    y = hp(nz, 3500, 2) * np.exp(-decay * t)[:, None] + bp(nz[:, ::-1], 5000, 11000) * (np.exp(-1.4 * t) * 0.35)[:, None]
    return edge(normalize(y), 0.0005, 0.05)


def noise_swell(sec, f_from, f_to, name, power=2.0):
    t = T(sec)
    y = vfilt(R(name).standard_normal((len(t), 2)), np.geomspace(f_from, f_to, len(t)), "bandpass", width=1.6)
    return normalize(y) * ((t / sec) ** power)[:, None]


def rise_stab():
    """解冻时节拍回来带的「上扬冲击」：和弦从低 7 个半音迅速滑上来。"""
    t = T(0.9)
    n = len(t)
    semis = -7 * np.exp(-t / 0.035)
    out = np.zeros((n, 2))
    for m, p in ((62, -0.45), (65, 0.45), (69, -0.2), (74, 0.2)):
        f = mtof(m + semis)
        y = 0.5 * pulse(f, n, 0.3) + 0.5 * saw(f * 1.003, n)
        out += st(y, p)
    cut = 900 + 4300 * np.minimum(1, t / 0.06) * np.exp(-t * 2.2)
    out = vfilt(out, cut) * (np.minimum(1, t / 0.002) * np.exp(-t * 3.2))[:, None]
    return edge(out / 4, 0, 0.05)


def tension(sec):
    """S08 紧张的上行音：音高上滑 5 个半音、滤波越开越亮、16 分 → 32 分的颤动。"""
    t = T(sec)
    n = len(t)
    p = t / sec
    ratio = 2 ** (5 * p ** 1.5 / 12)
    out = np.zeros((n, 2))
    for m, pan in ((50, -0.5), (57, 0.5), (62, 0.0), (69, -0.2)):
        for det in (-0.07, 0.07):
            out += st(saw(mtof(m + det) * ratio, n, 0.37 * m % 1), pan + det * 3)
    out = vfilt(out / 8, 650 * (7000 / 650) ** p)
    rate = 9.6 * (1 + p)                        # 144 BPM 的 16 分音符 → 32 分音符
    ph = np.concatenate(([0.0], np.cumsum(rate)[:-1] / SR)) % 1.0
    gate = 0.25 + 0.75 * np.exp(-ph * 5)
    amp = (0.5 + 0.5 * p ** 1.3) * np.minimum(1, t / 0.004)
    return out * (gate * amp)[:, None]


def drop_hit():
    """S08 张嘴：音乐落地（低音下潜 + 一记短和弦）。"""
    t = T(0.9)
    n = len(t)
    sub = gsin(37 + 70 * np.exp(-t * 25)) * np.exp(-t * 3.0)
    stab = sum(pulse(mtof(m), n, 0.25) for m in (62, 65, 69)) / 3
    stab = lp(stab, 3500) * np.exp(-t * 7) * 0.5
    y = np.tanh(1.3 * (sub + stab)) / np.tanh(1.3)
    return edge(y, 0.0005, 0.05)


def chord_at(frame):
    name = HARMONY[0][1]
    for f0, nm in HARMONY:
        if frame >= f0:
            name = nm
    return CHORDS[name]


def build_music():
    mus = Bus()
    K, KS = kick(), kick(f0=140.0, click=0.12, adec=10.0, name="kick_soft")
    CL, HC = clap(), hat()
    step = BEAT_FRAMES / 4             # 16 分音符 = 2.5 帧

    def steps(f0, f1):
        return range(math.ceil(f0 / step - 1e-9), math.ceil(f1 / step - 1e-9))

    def drums(f0, f1, kick_steps, snare_steps, hat8=True, hat16=False, kg=0.65, sg=0.45, hg=0.4):
        for s in steps(f0, f1):
            fr, q = s * step, s % 16
            if q in kick_steps:
                mus.add(K, fr, kg)
            if q in snare_steps and not any(0 <= p - fr <= 3 for p in F["pop"]):   # 「啵」那一拍让出来
                mus.add(CL, fr, sg, pan=0.05, send=0.15)
            if hat8 and q % 4 == 2:
                mus.add(HC, fr, hg, pan=0.25)
            elif hat16 and q % 2 == 1:
                mus.add(HC, fr, hg * 0.45, pan=0.3)

    def bassline(f0, f1, mode="8th", gain=0.30, cutoff=1300.0):
        for s in steps(f0, f1):
            fr = s * step
            root = chord_at(fr)[0]
            room = round((f1 - fr) / FPS, 3)                 # 贝斯音不拖过本段终点
            if mode == "8th" and s % 2 == 0:
                mus.add(bass(root + (12 if s % 4 == 2 else 0), min(0.19, room), cutoff), fr, gain)
            elif mode == "16th":
                mus.add(bass(root, min(0.095, room), cutoff), fr, gain * (1.0 if s % 4 == 0 else 0.72))

    def arp(f0, f1, gain=0.2, mute=None):
        for s in steps(f0, f1):
            fr = s * step
            if mute and mute[0] <= fr < mute[1]:
                continue
            if any(-1 <= fr - p < 5 for p in F["pop"]):            # 「啵」那一下让出来
                continue
            tones = [m + 12 for m in chord_at(fr)[1]]
            note = (tones[0], tones[1], tones[2], tones[0] + 12)[s % 4]
            mus.add(blip(note), fr, gain * (1.0 if s % 4 == 0 else 0.8), pan=(-0.35 if s % 2 else 0.35), send=0.12)

    def chord_pads(f0, f1, gain, cutoff, attack=0.08, release=0.12, octave=0):
        bounds = [f for f, _ in HARMONY if f0 < f < f1]
        edges_ = [f0] + bounds + [f1]
        for a, b in zip(edges_[:-1], edges_[1:]):
            tones = tuple(m + octave for m in chord_at(a)[1])
            mus.add(pad(tones, (b - a) / FPS + release, cutoff, attack=attack, release=release,
                        name=f"pad{a}"), a, gain, send=0.2)

    # ── S01 抢跑（第 0 帧起拍）
    f0, f1 = M["intro"]
    drums(f0, f1, (0, 6, 8), (4, 12))
    bassline(f0, f1)
    arp(f0, f1)

    # ── S02–S03 收一点：只剩轻拍 + 低音铺垫，咚的那一拍落地，92 硬切
    f0, f1 = M["pull"]
    sec = (f1 - f0) / FPS + 0.05
    tt = T(sec)
    mus.add(drone((38, 50), sec, cutoff=380, attack=0.03, release=0.02, curve=0.7 + 0.3 * (tt / sec) ** 1.5),
            f0, 0.6)
    mus.add(pad(CHORDS["Dm"][1], sec, 600, 1100, attack=0.3, release=0.02, name="pull_pad"), f0, 0.32, send=0.2)
    for fr, g in ((60, 0.40), (70, 0.40), (80, 0.48), (85, 0.36)):
        mus.add(KS, fr, g)
    mus.add(noise_swell((F["dong"] - 78) / FPS, 800, 5000, "build"), 78, 0.05, send=0.3)
    mus.add(K, F["dong"], 0.7)
    mus.add(bass(38, 0.3, 600.0), F["dong"], 0.4)

    # ── S04 解冻：上扬冲击 + 回到节拍
    mus.add(K, F["unfreeze"], 0.7)
    mus.add(rise_stab(), F["unfreeze"], 0.55, send=0.25)
    f0, f1 = M["groove"]
    drums(f0, f1, (0, 6, 8), (4, 12))
    bassline(f0, f1)
    arp(f0, f1)

    # ── S05 Boss 登场：半拍感，长贝斯
    f0, f1 = M["boss"]
    drums(f0, f1, (0, 10), (8,), hg=0.13)
    for a, b in ((200, 220), (220, 240)):
        mus.add(bass(chord_at(a)[0], (b - a) / FPS, 500.0), a, 0.36)
    chord_pads(f0, f1, 0.42, 1100)

    # ── S06 越打越长：满编
    f0, f1 = M["battle"]
    mus.add(crash(), f0, 0.16)
    drums(f0, f1, (0, 4, 8, 12), (4, 12), hat16=True)
    bassline(f0, f1)
    arp(f0, f1)

    # ── 吼声 → S07 只剩低铺底 → S08 紧张上行音，391 硬切留白
    f0, f1 = M["bed"]
    sec = (f1 - f0) / FPS + 0.05
    tt = T(sec)
    bed_curve = np.interp(tt * FPS + f0, [f0, F["roar"][1] - 4, F["roar"][1] + 4, f1], [0.9, 0.9, 0.45, 0.5])
    mus.add(drone((38, 45), sec, cutoff=420, attack=0.1, release=0.02, curve=bed_curve), f0, 0.5)
    a, b = F["tension"]
    mus.add(pad(CHORDS["Dm"][1], (a - F["roar"][1]) / FPS, 520, attack=0.5, release=0.08,
                name="bed_pad"), F["roar"][1], 0.22)
    mus.add(tension((b - a) / FPS + 0.02), a, 0.9, send=0.1)

    # ── S08 张嘴：音乐落地；S09 冲刺段
    mus.add(drop_hit(), F["mouth_open"], 0.75, send=0.2)
    f0, f1 = M["drive"]
    drums(f0, f1, (0, 4, 8, 12), (), hg=0.14)
    bassline(f0, f1, mode="16th", gain=0.30, cutoff=1000.0)

    # ── 蓄势：持续和弦垫在号角下面
    f0, f1 = M["charge"]
    mus.add(pad((50, 57, 62), (f1 - f0) / FPS, 700, 2600, attack=0.04, release=0.05, name="charge"), f0, 0.42,
            send=0.2)

    # ── 胜利段（D 大调）+ LEVEL UP 小节
    f0, f1 = M["victory"]
    mus.add(crash(), f0, 0.22)
    drums(f0, f1, (0, 6, 8), (4, 12), hat16=True, kg=0.62, sg=0.33)
    bassline(f0, f1, gain=0.27)
    arp(f0, f1, mute=M["victory_arp_mute"])
    chord_pads(f0, f1, 0.22, 3000)
    mus.add(crash(), F["level_up"], 0.14)
    vt = M["victory"][1]                                  # 胜利段收尾的长音：从胜利段结束拖到转暗
    mus.add(pad(CHORDS["D"][1], (F["dark"] - vt) / FPS + 0.08, 1600, attack=0.01, release=0.1, name="vic_tail"),
            vt, 0.30, send=0.25)
    mus.add(bass(38, (F["dark"] - vt) / FPS, 600.0), vt, 0.30)

    # ── S12 转暗：低沉长音 → 646 收束和弦
    f0, f1 = M["dark"]
    sec = (f1 - f0) / FPS + 0.1
    tt = T(sec)
    mus.add(drone((38, 45, 50), sec, cutoff=520, attack=0.04, release=0.1, curve=0.6 + 0.4 * np.minimum(1, tt / 0.6)),
            f0, 0.55)
    mus.add(pad(CHORDS["Dm"][1], sec, 550, attack=0.6, release=0.1, name="dark_pad"), f0, 0.3, send=0.2)
    sec = (TOTAL_FRAMES - F["title"]) / FPS
    tt = T(sec)
    mus.add(pad((50, 57, 64, 65, 69), sec, 2400, 900, attack=0.01, release=0.05, name="final") *
            np.exp(-tt * 0.9)[:, None], F["title"], 0.5, send=0.35)
    mus.add(drone((38, 50), sec, cutoff=380, attack=0.01, release=0.05) * np.exp(-tt * 0.8), F["title"], 0.6)
    mus.add(K, F["title"], 0.6)

    out = mus.render(reverb_ir("room_music", 1.1, 1.6, predelay=0.012))
    hold_off = gate_mask([(F["freeze"], F["unfreeze"]), F["hush"], (F["brake"][0], F["shout"])])
    return out * hold_off[:, None]



# ════════════════════════════════════════════════════════════════════════
# 音效
# ════════════════════════════════════════════════════════════════════════
def whoosh_pass(name, approach=0.22, recede=0.5, f_near=2600.0, f_far=650.0):
    """召唤兽贴着镜头掠过：先逼近（亮、响、在左）→ 掠过 → 远去（变闷、变小、往右）。"""
    sec = approach + recede
    t = T(sec)
    n = len(t)
    env = np.where(t < approach, (t / approach) ** 2.2, np.exp(-(t - approach) / 0.15))
    fc = np.where(t < approach, f_near * (0.8 + 0.2 * t / approach),
                  f_far + (f_near - f_far) * np.exp(-(t - approach) / 0.09))
    y = normalize(vfilt(R(name).standard_normal(n), fc, "bandpass", width=1.9)) * env
    pan = np.tanh((t - approach) / 0.08) * 0.75 - 0.05
    return st_move(y, pan)


def st_move(y, pan):
    a = (np.clip(pan, -1, 1) + 1) * np.pi / 4
    return np.stack([y * np.cos(a), y * np.sin(a)], axis=1) * np.sqrt(2)


def water_step(name, size=1.0):
    """踩水：一点溅水 + 很轻的「噗」。"""
    t = T(0.12)
    n = len(t)
    r = R(name)
    nz = bp(r.standard_normal(n), 900, 5500) * np.exp(-38 * t) * 0.6
    f = (520 + 260 * r.random()) / np.sqrt(size) * (1 - 0.45 * np.minimum(1, t / 0.04))
    plip = gsin(f) * np.exp(-55 * t) * 0.35
    thud = np.sin(2 * np.pi * 95 * t) * np.exp(-45 * t) * 0.25
    return edge(nz + plip + thud, 0.0005, 0.01)


def dong():
    """杖戳地：低频冲击 + 短木质敲击；金属余振单独返回（时间停止后还要留着）。"""
    t = T(1.0)
    n = len(t)
    r = R("dong")
    sub = gsin(44 + 30 * np.exp(-t * 20)) * np.exp(-t * 4.5) * 0.6
    thump = gsin(80 + 90 * np.exp(-t * 45)) * np.exp(-t * 16) * 0.8
    wood = modal(t, ((430, 0.5, 30), (710, 0.35, 38), (1180, 0.25, 50), (1790, 0.15, 65)))
    click = bp(r.standard_normal(n), 1200, 7000) * np.exp(-t * 320) * 0.7
    body = np.tanh(1.5 * (sub + thump + wood + click)) / np.tanh(1.5)
    tr = T(2.6)
    ring = modal(tr, ((1487, 0.10, 1.9), (2231, 0.07, 2.3), (3351, 0.05, 2.8), (4893, 0.03, 3.4)), (0, 1, 2, 3))
    ring = ring * np.minimum(1, tr / 0.002)
    return edge(body, 0.0003, 0.02), edge(ring, 0, 0.1)


def stasis(sec):
    """时间停止：很轻的高频长音（D7 + A7，左右微失谐慢慢拍动）。"""
    t = T(sec)
    L = 0.6 * np.sin(2 * np.pi * 2349.3 * t) + 0.35 * np.sin(2 * np.pi * 3520.0 * t + 0.7)
    Rr = 0.6 * np.sin(2 * np.pi * 2350.4 * t + 1.3) + 0.35 * np.sin(2 * np.pi * 3521.3 * t + 2.1)
    e = np.minimum(1, t / 0.35) ** 2 * (0.85 + 0.15 * np.sin(2 * np.pi * 0.45 * t)) * np.clip((sec - t) / 0.08, 0, 1)
    return np.stack([L * e, Rr * e], axis=1)


def stamp():
    """「执行」大印：比咚更脆更响（硬起音 + 拍击 + 印章金属声）。"""
    t = T(0.8)
    n = len(t)
    r = R("stamp")
    crack = hp(r.standard_normal(n), 2000, 2) * np.exp(-t * 160) * 1.1
    slam = bp(r.standard_normal(n), 250, 2600) * np.exp(-t * 28) * 0.7
    thump = gsin(68 + 130 * np.exp(-t * 38)) * np.exp(-t * 10) * 1.0
    clank = modal(t, ((1046, 0.22, 16), (2093, 0.14, 20), (3140, 0.08, 26)))
    y = np.tanh(1.7 * (crack + slam + thump + clank)) / np.tanh(1.7)
    return edge(y, 0.0002, 0.03)


def launch_whoosh():
    """解冻后三只召唤兽弹射出去：三层快速上扬的嗖，从左往右。"""
    sec = 0.6
    t = T(sec)
    n = len(t)
    r = R("launch")
    y = np.zeros(n)
    for k, off in enumerate((0.0, 0.05, 0.1)):
        tt = np.clip(t - off, 0, None)
        env = np.where(t < off, 0, np.minimum(1, tt / 0.012) * np.exp(-tt / 0.14))
        fc = 1400 * (5 + k) ** np.minimum(1, tt / 0.25)
        y += normalize(vfilt(r.standard_normal(n), fc, "bandpass", width=1.7)) * env * (1 - 0.15 * k)
        snap = np.where(t < off, 0, hp(r.standard_normal(n), 3000) * np.exp(-tt * 120)) * 0.6 * (1 - 0.15 * k)
        y += snap
    return st_move(y, -0.5 + 1.3 * np.minimum(1, t / 0.35))


def boss_rise(rise_sec, tail=0.9):
    """Boss 破水：低频隆隆 + 水声渐强，起点有一下水面拱起。"""
    sec = rise_sec + tail
    t = T(sec)
    n = len(t)
    r = R("boss_rise")
    p = np.clip(t / rise_sec, 0, 1)
    cresc = np.where(t < rise_sec, 0.3 + 0.7 * p ** 1.6, np.exp(-(t - rise_sec) / 0.32)) * np.minimum(1, t / 0.015)
    rumble = unit_rms(lp(r.standard_normal(n), 110, 4)) * 0.35
    rumble += 0.3 * np.sin(2 * np.pi * 39 * t) + 0.2 * np.sin(2 * np.pi * 41.5 * t + 1)
    rumble *= cresc
    slosh = 0.6 + 0.4 * normalize(lp(r.standard_normal(n), 5, 2))
    wlev = np.where(t < rise_sec, 0.35 + 0.65 * p ** 1.3, np.exp(-(t - rise_sec) / 0.45)) * np.minimum(1, t / 0.012)
    water = unit_rms(bp(r.standard_normal((n, 2)), 350, 5000)) * 0.22 * (slosh * wlev)[:, None]
    bulge = bp(r.standard_normal(n), 300, 3000) * np.exp(-t * 10) * 1.6     # 水面拱起的那一下
    drops = crackle(n, r, 0.0015 + 0.004 * p, 900, 4500) * 1.8 * (wlev > 0.2)
    mono = np.tanh(1.2 * rumble) + bulge + drops
    return st(mono, 0.1) + water


def growl():
    """Boss 低吼：从 110 Hz 往下滑到 55 Hz，粗糙的颤动 + 口腔共鸣。"""
    sec = 1.0
    t = T(sec)
    n = len(t)
    r = R("growl")
    f = 55 + 55 * np.exp(-t / 0.35)
    y = saw(f, n) + 0.7 * saw(f * 1.012, n, 0.3) + 0.4 * pulse(f * 0.5, n, 0.5)
    rate = 27 + 6 * normalize(lp(r.standard_normal(n), 5))
    y *= 1 + 0.55 * np.sin(2 * np.pi * np.cumsum(rate) / SR)
    form = bp(y, 220, 700) + 0.45 * bp(y, 900, 1700) + 0.6 * lp(y, 180)
    breath = bp(r.standard_normal(n), 300, 1800) * 0.25
    e = np.minimum(1, t / 0.03) * np.exp(-t * 1.6) * np.clip((sec - t) / 0.15, 0, 1)
    out = np.tanh(0.9 * (form + breath) * e)
    return edge(out, 0, 0.02)


def zap(k):
    """召唤兽出手：短促的电光命中（激光下滑 + 电火花 + 一记小冲击）。"""
    t = T(0.36)
    n = len(t)
    r = R(f"zap{k}")
    tone = pulse(300 + 1700 * np.exp(-t / 0.03) * (1 + 0.1 * k), n, 0.5) * np.exp(-t * 18) * 0.22
    tone = lp(tone, 6000)
    burst = hp(r.standard_normal(n), 3000) * np.exp(-t * 55) * 0.8
    sparks = crackle(n, r, 0.05 * np.exp(-t * 9), 2500, 10000) * 2.2
    thump = gsin(60 + 80 * np.exp(-t * 40)) * np.exp(-t * 22) * 0.55
    buzz = bp(saw(118, n), 500, 3000) * np.exp(-t * 20) * 0.25
    y = np.tanh(1.3 * (tone + burst + sparks + thump + buzz)) / np.tanh(1.3)
    return edge(y, 0.0002, 0.02)


def pop(k):
    """Boss 反而长出一节：滑稽的「啵」（音高往上弹 + 一点弹簧颤）。一次比一次高。"""
    t = T(0.25)
    n = len(t)
    f0 = 240 * 2 ** (k * 3 / 12)
    f = f0 * (1 + 1.6 * np.minimum(1, t / 0.05) ** 0.7) * (1 + 0.05 * np.sin(2 * np.pi * 16 * t) * np.exp(-t * 12))
    y = gsin(f) * np.exp(-t * 20) * np.minimum(1, t / 0.0015)
    click = bp(R(f"pop{k}").standard_normal(n), 1200, 4500) * np.exp(-t * 600) * 0.6
    return edge(y + click, 0, 0.01)


def roar(sec):
    """Boss 一吼：低频咆哮（多路失谐锯齿 + 粗糙调制 + 共鸣 + 气声）。"""
    t = T(sec)
    n = len(t)
    r = R("roar")
    f = 74 - 12 * (t / sec)
    y = saw(f, n) + 0.8 * saw(f * 1.017, n, 0.4) + 0.6 * saw(f * 0.991, n, 0.7) + 0.4 * pulse(f / 2, n, 0.5)
    rate = 30 + 8 * normalize(lp(r.standard_normal(n), 6))
    y *= 1 + 0.6 * np.sin(2 * np.pi * np.cumsum(rate) / SR)
    form = bp(y, 250, 800) + 0.6 * bp(y, 1000, 2200) + 0.8 * lp(y, 160)
    breath = bp(r.standard_normal(n), 200, 3000) * 0.5
    e = np.minimum(1, t / 0.06) * np.clip((sec - t) / 0.35, 0, 1)
    mono = np.tanh(0.7 * (form + breath) * e)
    side = bp(r.standard_normal(n), 400, 2500) * 0.12 * e
    return st(mono) + np.stack([side, -side], axis=1)


def shockwave():
    """吼出的冲击波：低频轰 + 一股气浪从右往左把召唤兽掀飞。"""
    sec = 1.2
    t = T(sec)
    n = len(t)
    r = R("shockwave")
    sub = gsin(30 + 45 * np.exp(-t * 12)) * np.exp(-t * 3.5)
    air = vfilt(r.standard_normal(n), np.geomspace(7000, 250, n), "lowpass") * np.exp(-t * 3.2) * np.minimum(1, t / 0.004)
    air = normalize(air) * 0.7
    return st(np.tanh(1.4 * sub) / np.tanh(1.4)) * 0.9 + st_move(air, 0.6 - 1.2 * np.minimum(1, t / 0.5))


def footstep(k):
    t = T(0.25)
    n = len(t)
    r = R(f"step{k}")
    thud = gsin(55 + 50 * np.exp(-t * 40)) * np.exp(-t * 28) * 0.8
    scuff = bp(r.standard_normal(n), 600, 3500) * np.exp(-t * 45) * 0.4
    wet = bp(r.standard_normal(n), 1500, 7000) * np.exp(-t * 25) * 0.16
    return edge(thud + scuff + wet, 0.0005, 0.02)


def ui_click():
    """按下 AUTO OFF：清脆的界面「咔哒」（按下 + 回弹两下）。"""
    t = T(0.2)
    n = len(t)
    r = R("click")
    c1 = modal(t, ((2900, 0.6, 160), (1450, 0.35, 120))) + hp(r.standard_normal(n), 3000) * np.exp(-t * 900) * 0.6
    d = int(0.045 * SR)
    c2 = np.zeros(n)
    t2 = t[:n - d]
    c2[d:] = modal(t2, ((2150, 0.4, 170), (1075, 0.2, 130))) + hp(r.standard_normal(n - d), 3000) * np.exp(-t2 * 900) * 0.35
    return edge(c1 + c2, 0.0002, 0.01)


def fruit_glow(sec):
    """头顶柿子亮起：由弱渐强的暖色长音，越来越亮。"""
    t = T(sec)
    n = len(t)
    p = t / sec
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5 * t)
    y = (0.5 * gsin(587.3 * vib) + 0.35 * gsin(880.0 * vib, ph0=0.3) + 0.25 * gsin(1174.7 * vib, ph0=0.6)
         + 0.18 * p ** 2 * gsin(1760.0 * vib) + 0.1 * p ** 2 * gsin(2349.3 * vib))
    sparkle = hp(R("glow").standard_normal(n), 6000) * 0.04 * p ** 2
    amp = (0.12 + 0.88 * p ** 1.8) * np.minimum(1, t / 0.015) * np.clip((sec - 0.05 - t) / 0.08, 0, 1)
    return (y + sparkle) * amp


def dash_wind(sec):
    """冲刺：持续的风噪，中心频率往上走，从左往右。"""
    t = T(sec)
    n = len(t)
    r = R("dash")
    p = np.clip(t / sec, 0, 1)
    y = normalize(vfilt(r.standard_normal(n), 450 * (3200 / 450) ** p, "bandpass", width=1.7))
    flutter = 1 + 0.25 * normalize(lp(r.standard_normal(n), 18))
    amp = (0.3 + 0.7 * p ** 1.2) * flutter * np.minimum(1, t / 0.015) * np.clip((sec - t) / 0.08, 0, 1)
    kick_off = bp(r.standard_normal(n), 800, 4000) * np.exp(-t * 25) * 0.8 * np.minimum(1, t / 0.002)
    return st_move(y * amp + kick_off, -0.5 + 0.9 * p)


def brake(sec):
    """急停：短促的刹车摩擦（尖锐摩擦音 + 擦地噪声 + 水花）。"""
    total = sec + 0.12
    t = T(total)
    n = len(t)
    r = R("brake")
    f = 2300 * (1 - 0.12 * np.minimum(1, t / sec)) * (1 + 0.006 * normalize(lp(r.standard_normal(n), 40)))
    squeal = (gsin(f) + 0.4 * gsin(2 * f)) * (0.6 + 0.4 * np.abs(normalize(lp(r.standard_normal(n), 60)))) * 0.35
    grit = bp(r.standard_normal(n), 1500, 6000) * 0.5
    spray = bp(r.standard_normal(n), 600, 6000) * np.exp(-t * 7) * 0.4
    thud = gsin(50 + 40 * np.exp(-t * 30)) * np.exp(-t * 30) * 0.45
    scrape = hp(r.standard_normal(n), 2500) * np.exp(-t * 45) * 0.7
    e = np.minimum(1, t / 0.003) * np.where(t < sec, 1.0, np.exp(-(t - sec) / 0.03))
    return st(edge((squeal + grit + spray) * e + scrape + thud, 0, 0.01), 0.15)


def heavy_hit(name, f_hi=80.0, f_lo=38.0, sub_dec=3.5, punch=0.8, crack=0.9, sec=1.0):
    """一记强冲击：低频下潜 + 中频拍击 + 高频硬起音。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    sub = gsin(f_lo + (f_hi - f_lo) * np.exp(-t * 18)) * np.exp(-t * sub_dec)
    mid = bp(r.standard_normal(n), 150, 2500) * np.exp(-t * 22) * punch
    top = hp(r.standard_normal(n), 2500) * np.exp(-t * 140) * crack
    y = np.tanh(1.5 * (sub + mid + top)) / np.tanh(1.5)
    return edge(y, 0.0002, 0.03)


def horn(sec, slide=5.0):
    """「我宣布」的持续强音：号角式铜管合成，D 上的五度叠置，音高持续上滑 slide 个半音。"""
    total = sec + 0.04
    t = T(total)
    n = len(t)
    p = np.clip(t / sec, 0, 1)
    semis = slide * p ** 1.2 + 0.15 * np.minimum(1, t / 0.25) * np.sin(2 * np.pi * 5.5 * t)
    ratio = 2 ** (semis / 12)
    out = np.zeros((n, 2))
    for m, pan in ((38, 0.0), (50, -0.3), (57, 0.3), (62, 0.0)):
        for det in (-0.06, 0.06):
            out += st(saw(mtof(m + det) * ratio, n, (m * 0.17) % 1), pan + det * 4)
    cut = 500 + 2700 * np.minimum(1, t / 0.06) + 1500 * p
    out = vfilt(out / 8, cut)
    amp = np.minimum(1, t / 0.025) * (1 + 0.2 * p) * np.clip((total - t) / 0.04, 0, 1)
    return np.tanh(1.6 * out * amp[:, None]) / np.tanh(1.6)


def pierce(sec):
    """字枪贯穿：极快的高速掠过（多普勒下滑 + 尖啸），从左往右。"""
    total = sec + 0.15
    t = T(total)
    n = len(t)
    r = R("pierce")
    env = np.minimum(1, t / 0.01) * np.exp(-t / 0.13)
    zing = (gsin(900 + 4300 * np.exp(-t / 0.08)) * 0.5 + 0.2 * gsin(1800 + 8600 * np.exp(-t / 0.08))) * env
    nz = normalize(vfilt(r.standard_normal(n), 1200 + 6800 * np.exp(-t / 0.09), "bandpass", width=2.0)) * env
    return st_move(0.55 * zing + 0.8 * nz, -0.7 + 1.55 * np.tanh(t / 0.12))


def flash_hit():
    """白闪：全频一击（白噪声爆发 + 低频 + 硬起音），留长尾巴。"""
    sec = 1.6
    t = T(sec)
    n = len(t)
    r = R("flash")
    nz = r.standard_normal((n, 2))
    white = hp(nz, 40) * np.exp(-t * 10)[:, None] * 0.55 + lp(nz[:, ::-1], 3000) * (np.exp(-t * 4) * 0.25)[:, None]
    sub = gsin(30 + 60 * np.exp(-t * 14)) * np.exp(-t * 3)
    top = hp(r.standard_normal(n), 3000) * np.exp(-t * 200) * 0.8
    y = white + st(sub + top)
    return edge(np.tanh(1.3 * y) / np.tanh(1.3), 0.0002, 0.05)


def blast(k, count):
    """七连爆中的一爆：低频冲击 + 噪声爆裂 + 火星噼啪。最后一爆尾巴最长。"""
    last = k == count - 1
    sec = 1.9 if last else 1.2
    t = T(sec)
    n = len(t)
    r = R(f"blast{k}")
    sub_g = 1.0 if k in (0, count - 1) else 0.35
    sub = gsin(34 + 70 * np.exp(-t * 16)) * np.exp(-t * (3.5 if last else 5.0)) * sub_g
    thump = gsin(70 + 110 * np.exp(-t * 30)) * np.exp(-t * 14) * 0.7
    low = np.tanh(1.4 * (sub + thump)) / np.tanh(1.4)          # 饱和只压低频层，爆裂的起音不压扁
    nz = r.standard_normal((n, 2))
    burst = vfilt(nz, 9000 * (900 / 9000) ** np.minimum(1, t / 0.5), "lowpass")
    burst = burst / np.sqrt(np.mean(burst[:int(0.03 * SR)] ** 2))
    tail = 0.3 if last else 0.12
    burst *= ((np.exp(-t * 60) * (1 - tail) + tail * np.exp(-t * (4.0 if last else 6.0)))
              * np.minimum(1, t / 0.0005))[:, None] * 0.35
    crack = unit_rms(hp(nz[:, ::-1], 2500)) * (np.exp(-t * 150) * 0.3)[:, None]
    fire = crackle(n, r, 0.0015 * np.exp(-t * 3) * (t > 0.08), 1500, 7000) * 1.6   # 爆后零星的火星
    y = st(low * 0.65 + fire) + burst + crack
    return edge(y, 0.0002, 0.05)


def blast_rumble(chain_sec, tail=0.45):
    """七连爆底下持续的隆隆和火焰轰鸣：撑住整串爆炸的分量，高频不留底，免得盖住每一爆的起音。"""
    sec = chain_sec + tail * 4
    t = T(sec)
    n = len(t)
    r = R("blast_rumble")
    env = np.minimum(1, t / 0.008) * np.where(t < chain_sec, 1.0, np.exp(-(t - chain_sec) / tail))
    low = unit_rms(lp(r.standard_normal(n), 140, 4)) * 0.4 + 0.25 * np.sin(2 * np.pi * 41 * t) + 0.18 * np.sin(2 * np.pi * 55 * t + 1)
    mid = unit_rms(bp(r.standard_normal((n, 2)), 150, 1100, 4)) * 0.6
    return st(np.tanh(low * env)) + mid * env[:, None]


def crit_ping():
    """暴击提示音：清亮的一声（A6 / E7 / A7 / D8 的铃音）。"""
    t = T(0.9)
    n = len(t)
    y = modal(t, ((1760, 0.5, 5.5), (2637, 0.3, 7), (3520, 0.2, 9), (4699, 0.1, 12)), (0, 0.5, 1, 1.5))
    tick = hp(R("crit").standard_normal(n), 4000) * np.exp(-t * 1000) * 0.3
    return edge((y + tick) * np.minimum(1, t / 0.0005), 0, 0.05)


def debris_bits():
    """残骸落水：零星的噼啪 + 方块砸回水面（每个都在 debris 区间里，越往后越稀越轻）。"""
    r = R("debris")
    a, b = F["debris"]
    events = []
    for i in range(14):
        fr = a + (b - a) * r.random() ** 1.6
        events.append((fr, "crk", 0.55 * (1 - 0.7 * (fr - a) / (b - a)), 0.1 + 0.7 * r.random()))
    for i in range(9):
        fr = a + 2 + (b - a - 2) * r.random() ** 1.3
        events.append((fr, "spl", 0.75 * (1 - 0.6 * (fr - a) / (b - a)), -0.1 + 0.9 * r.random()))
    events.sort()
    out = []
    for i, (fr, kind, g, pan) in enumerate(events):
        rr = R(f"debris{i}")
        if kind == "crk":
            t = T(0.05)
            y = hp(rr.standard_normal(len(t)), 2000) * np.exp(-t * 120)
        else:
            t = T(0.45)
            n = len(t)
            size = 0.7 + 0.6 * rr.random()
            y = (gsin((160 + 60 * np.exp(-t * 25)) / size) * np.exp(-t * 18) * 0.5
                 + bp(rr.standard_normal(n), 500, 5000) * np.exp(-t * 14) * 0.6
                 + hp(rr.standard_normal(n), 3000) * np.exp(-t * 20) * 0.25)
        out.append((fr, edge(y, 0.0003, 0.01), g, pan))
    return out


def water_churn(sec):
    t = T(sec)
    n = len(t)
    r = R("churn")
    slosh = 0.6 + 0.4 * normalize(lp(r.standard_normal(n), 4, 2))
    y = unit_rms(bp(r.standard_normal((n, 2)), 300, 3500)) * (slosh * np.exp(-t / 0.7) * np.minimum(1, t / 0.05))[:, None]
    return y


def pillar(rise=8 / FPS, tail=1.2):
    """升级光柱：上升的亮音（正弦往上扫 + 亮的嘶声），之后留一点光柱嗡鸣。"""
    sec = rise + tail
    t = T(sec)
    n = len(t)
    p = np.clip(t / rise, 0, 1)
    sweep = gsin(440 * 2 ** (2 * p)) * 0.5 + gsin(660 * 2 ** (2 * p), ph0=0.25) * 0.25
    shimmer = hp(R("pillar").standard_normal(n), 5000) * 0.25 * p ** 2
    rise_env = np.where(t < rise, (0.3 + 0.7 * p ** 1.5) * np.minimum(1, t / 0.012), np.exp(-(t - rise) / 0.05))
    hum = (gsin(np.full(n, 880.0)) + 0.6 * gsin(np.full(n, 1318.5))) * 0.12 * (1 + 0.3 * np.sin(2 * np.pi * 7 * t))
    hum_env = np.clip((t - rise * 0.6) / 0.1, 0, 1) * np.exp(-np.maximum(t - rise, 0) * 2.2)
    return (sweep + shimmer) * rise_env + hum * hum_env


def levelup_jingle():
    """LEVEL UP：约 1 秒、向上的胜利琶音（方波，D 大调），最后一个长音带颤音 + 回声。"""
    notes = (74, 78, 81, 86, 90, 93)
    gap = 0.065
    total = 1.25
    n = int(total * SR)
    dry = np.zeros(n)
    for i, m in enumerate(notes):
        sec = 0.16
        t = T(sec)
        y = (pulse(mtof(m), len(t), 0.25) * 0.5 + 0.35 * pulse(mtof(m - 12), len(t), 0.5) * 0.5)
        y = lp(y, 7000) * np.exp(-t * 11) * np.minimum(1, t / 0.0015)
        s = int(i * gap * SR)
        dry[s:s + len(t)] += edge(y, 0, 0.01)
    s = int(len(notes) * gap * SR)
    sec = total - len(notes) * gap - 0.15
    t = T(sec)
    vib = 2 ** (0.25 * np.minimum(1, t / 0.2) * np.sin(2 * np.pi * 6 * t) / 12)
    tail = (pulse(mtof(86) * vib, len(t), 0.25) * 0.5 + pulse(mtof(93) * vib, len(t), 0.125) * 0.35)
    tail = lp(tail, 6500) * np.exp(-t * 2.4) * np.minimum(1, t / 0.002)
    dry[s:s + len(t)] += edge(tail, 0, 0.08)
    out = st(dry, -0.1)
    d = int(0.125 * SR)
    echo = np.zeros_like(out)
    echo[d:] = st(dry[:-d], 0.5) * 0.28
    return out + echo


def eyes_hit():
    """黑影双眼亮起：不祥的低音重击（低频 + D2/E♭2 小二度）+ 刺耳的高频泛音。"""
    sec = 2.2
    t = T(sec)
    n = len(t)
    r = R("eyes")
    boom = gsin(30 + 40 * np.exp(-t * 10)) * np.exp(-t * 2.2)
    cluster = lp(saw(mtof(38), n) + saw(mtof(39), n, 0.5), 260) * np.exp(-t * 1.6) * 0.5
    knock = bp(r.standard_normal(n), 80, 900) * np.exp(-t * 16) * 0.6
    low = np.tanh(1.3 * (boom + cluster + knock)) / np.tanh(1.3)
    att = np.minimum(1, t / 0.03) * np.exp(-t * 1.4)
    over = np.stack([np.sin(2 * np.pi * 2793.8 * t), np.sin(2 * np.pi * 2959.96 * t + 1)], axis=1) * (att * 0.07)[:, None]
    return edge(st(low) + over, 0.0002, 0.05)


def title_sweep(sec=1.1):
    """片名：一道扫过的亮音（噪声带往上扫 + 亮正弦），从左往右。"""
    t = T(sec)
    n = len(t)
    p = t / sec
    env = np.minimum(1, t / 0.02) * np.exp(-np.maximum(t - 0.25, 0) / 0.25)
    nz = normalize(vfilt(R("title_sweep").standard_normal(n), 1200 * (12000 / 1200) ** p, "bandpass", width=1.5))
    shine = gsin(2000 * (6500 / 2000) ** p) * 0.2
    return st_move((nz * 0.8 + shine) * env, -0.7 + 1.4 * p)


def build_sfx():
    fx = Bus()      # 时间停止段会被抽空
    keep = Bus()    # 时间停止段保留：咚的金属余振 + 停时高频长音

    # ── S01：三只召唤兽贴镜头掠过 + 踩水
    passes = F["bot_pass"]
    shapes = ((0.24, 0.55, 2200.0, 600.0, 0.55), (0.22, 0.5, 2600.0, 650.0, 0.48), (0.18, 0.45, 3200.0, 750.0, 0.42))
    for k, (pf, (ap, rc, fn, ff, g)) in enumerate(zip(passes, shapes)):
        fx.add(whoosh_pass(f"pass{k}", ap, rc, fn, ff), pf - ap * FPS, g, send=0.12)
    for k, (pf, interval, size, g) in enumerate(zip(passes, (4.0, 3.4, 2.8), (1.3, 1.0, 0.75), (0.16, 0.14, 0.12))):
        r = R(f"steps{k}")
        fr = r.random() * interval
        i = 0
        while fr < F["bot_run_end"]:
            d = fr - pf
            lvl = 0.35 + 0.65 * math.exp(-(d / 6) ** 2) if d < 0 else math.exp(-d / 9)
            pan = float(np.clip(-0.6 + 0.08 * (fr - pf + 4), -0.8, 0.8))
            fx.add(water_step(f"step{k}_{i}", size), fr, g * lvl * (0.85 + 0.3 * r.random()), pan=pan)
            fr += interval * (0.92 + 0.16 * r.random())
            i += 1

    # ── S03：咚 → 时间停止
    body, ring = dong()
    fx.add(body, F["dong"], 0.48, send=0.25)
    keep.add(ring, F["dong"], 0.1, send=0.35)
    keep.add(stasis((F["stamp"] - F["freeze"]) / FPS), F["freeze"], 0.006, send=0.3)

    # ── S04：执行大印 → 解冻 → 弹射
    fx.add(stamp(), F["stamp"], 0.42, send=0.2)
    fx.add(launch_whoosh(), F["launch"], 0.5, send=0.1)

    # ── S05：Boss 破水 + 低吼
    a, b = F["boss_rise"]
    fx.add(boss_rise((b - a) / FPS), a, 0.3, send=0.15)
    fx.add(growl(), F["boss_growl"], 0.5, pan=0.2, send=0.2)

    # ── S06：三次电光命中 → 啵；一吼 + 冲击波
    for k, fr in enumerate(F["zap"]):
        fx.add(zap(k), fr, 0.42, pan=0.25, send=0.12)
    for k, fr in enumerate(F["pop"]):
        fx.add(pop(k), fr, 0.5, pan=0.35 + 0.15 * k, send=0.1)
    a, b = F["roar"]
    fx.add(roar((b - a) / FPS), a, 0.3, send=0.25)
    fx.add(shockwave(), F["roar_wave"], 0.36, send=0.2)

    # ── S07：两步 → 咔哒 → 柿子亮起
    for k, fr in enumerate(F["steps"]):
        fx.add(footstep(k), fr, 0.45, pan=-0.1)
    fx.add(ui_click(), F["auto_off"], 0.42, pan=0.35, send=0.08)
    a, b = F["fruit_glow"]
    fx.add(fruit_glow((b - a) / FPS), a, 0.2, send=0.06)

    # ── S09：冲刺 → 急停 → 我宣布（冲击 + 号角上滑）→ 贯穿 → 白闪
    a, b = F["dash"]
    fx.add(dash_wind((b - a) / FPS), a, 0.5, send=0.08)
    a, b = F["brake"]
    fx.add(brake((b - a - 1.5) / FPS), a, 0.35, send=0.1)          # 在喊之前收住
    fx.add(heavy_hit("shout_hit"), F["shout"], 0.45, send=0.25)
    fx.add(horn((F["charge_end"] - F["shout"]) / FPS), F["shout"], 0.22, send=0.25)
    a, b = F["pierce"]
    fx.add(pierce((b - a) / FPS), a, 0.6, send=0.15)
    fx.add(flash_hit(), F["flash"], 0.42, send=0.5)

    # ── S10：七连爆 + 暴击提示 + 残骸落水
    frames = blast_frames()
    p0, p1 = F["blast_pan"]
    for k, fr in enumerate(frames):
        pan = p0 + (p1 - p0) * k / max(1, len(frames) - 1)
        fx.add(balance(blast(k, len(frames)), pan), fr, 0.6, send=0.25)
    fx.add(blast_rumble((frames[-1] - frames[0]) / FPS), frames[0], 0.5, send=0.15)
    fx.add(crit_ping(), F["crit"], 0.7, pan=0.1, send=0.3)
    for fr, y, g, pan in debris_bits():
        fx.add(y, fr, g, pan=pan, send=0.15)
    a, b = F["debris"]
    fx.add(water_churn((b - a) / FPS + 1.0), a - 2, 0.06, send=0.1)

    # ── S11：光柱 → LEVEL UP
    fx.add(pillar(rise=(F["level_up"] - F["pillar"]) / FPS), F["pillar"], 0.38, send=0.3)
    fx.add(heavy_hit("levelup_hit", f_hi=120.0, f_lo=42.0, sub_dec=4.5, punch=0.6, crack=0.7), F["level_up"], 0.42,
           send=0.25)
    fx.add(crash("levelup_crash", 1.6, 3.0), F["level_up"], 0.18)
    fx.add(levelup_jingle(), F["level_up"], 0.32, send=0.25)

    # ── S12：双眼亮起 → 片名
    fx.add(eyes_hit(), F["eyes"], 0.4, send=0.35)
    fx.add(heavy_hit("title_hit", f_hi=90.0, f_lo=36.0, sub_dec=2.6, punch=0.7, crack=0.6, sec=1.4), F["title"], 0.36,
           send=0.3)
    fx.add(crash("title_crash", 1.4, 2.4), F["title"], 0.15)
    fx.add(title_sweep(), F["title"], 0.3, send=0.35)

    ir = reverb_ir("hall_sfx", 1.8, 2.4, predelay=0.02)
    hush = gate_mask([F["hush"]])
    frozen = gate_mask([(F["freeze"], F["stamp"])], fade_out=0.012)
    return fx.render(ir) * (frozen * hush)[:, None] + keep.render(ir) * hush[:, None]


# ════════════════════════════════════════════════════════════════════════
# 母带：响度（ITU-R BS.1770 / EBU R128 积分响度）+ 前瞻限幅 + 16 位
# ════════════════════════════════════════════════════════════════════════
def k_weight(x):
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]
    a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]
    a2 = [1.0, -1.99004745483398, 0.99007225036621]
    return signal.lfilter(b2, a2, signal.lfilter(b1, a1, x, axis=0), axis=0)


def block_power(x, win=0.4, hop=0.1):
    p = (k_weight(x) ** 2).sum(axis=1)
    cs = np.concatenate(([0.0], np.cumsum(p)))
    w, h = int(win * SR), int(hop * SR)
    starts = np.arange(0, len(p) - w + 1, h)
    return starts, (cs[starts + w] - cs[starts]) / w


def integrated_lufs(x):
    _, z = block_power(x)
    lk = -0.691 + 10 * np.log10(z + 1e-20)
    g = z[lk > -70]
    if not len(g):
        return -math.inf
    rel = -0.691 + 10 * np.log10(g.mean()) - 10
    return -0.691 + 10 * np.log10(z[(lk > -70) & (lk > rel)].mean())


def momentary_lufs(x, hop=0.01):
    starts, z = block_power(x, 0.4, hop)
    return starts, -0.691 + 10 * np.log10(z + 1e-20)


def true_peak(x):
    return float(np.max(np.abs(signal.resample_poly(x, 4, 1, axis=0))))


def limiter(x, ceiling_db, look=0.0015, release=0.06):
    """前瞻限幅：4 倍过采样测峰 → 前瞻窗口内取最大压缩量 → 指数恢复 → 同长平滑。"""
    c = 10 ** (ceiling_db / 20)
    up = np.abs(signal.resample_poly(x, 4, 1, axis=0)).max(axis=1)
    pk = np.maximum(up[:len(x) * 4].reshape(-1, 4).max(axis=1), np.abs(x).max(axis=1))
    gr = np.maximum(0.0, 20 * np.log10(np.maximum(pk, 1e-12) / c))
    L = max(2, int(look * SR))
    hold = maximum_filter1d(gr, size=L, origin=-(L // 2))          # 窗口 [n, n+L)
    lr = -1.0 / (release * SR)
    idx = np.arange(len(hold))
    with np.errstate(divide="ignore"):
        lg = np.where(hold > 0, np.log(np.maximum(hold, 1e-300)), -np.inf)
    rel = np.exp(idx * lr + np.maximum.accumulate(lg - idx * lr))     # 衰减保持：max_m hold[m]·r^(n−m)
    rel = np.where(np.isfinite(rel), rel, 0.0)
    smooth = uniform_filter1d(rel, size=L, origin=(L - 1) // 2)       # 窗口 (n−L, n]
    return x * (10 ** (-smooth / 20))[:, None]


def fade_tail(x):
    n = int(FADE_OUT_SEC * SR)
    y = x.copy()
    y[-n:] *= (np.cos(np.linspace(0, np.pi / 2, n)) ** 2)[:, None]
    return y


def master(x, label):
    gain_db = TARGET_LUFS - integrated_lufs(x)
    ceiling = CEILING_DBTP
    for _ in range(12):
        y = fade_tail(limiter(x * 10 ** (gain_db / 20), ceiling))
        lufs = integrated_lufs(y)
        tp = 20 * math.log10(true_peak(y))
        if tp > CEILING_DBTP + 0.05:
            ceiling -= tp - CEILING_DBTP + 0.05
            continue
        if abs(lufs - TARGET_LUFS) < 0.05:
            break
        gain_db += TARGET_LUFS - lufs
    print(f"  {label}: 增益 {gain_db:+.2f} dB，响度 {lufs:.2f} LUFS（近似 BS.1770），真峰值 {tp:.2f} dBTP")
    return y


def to_int16(y):
    return np.clip(np.round(y * 32767.0), -32767, 32767).astype("<i2")


def generate():
    demo_dir = OUT / "demo"
    demo_dir.mkdir(parents=True, exist_ok=True)
    print("合成配乐 …")
    music = build_music()
    print("合成音效 …")
    sfx = build_sfx()
    duck = duck_curve([(F["dong"], 0.5, 0.25),
                       (F["boss_rise"][0], 0.2, 0.3), (F["boss_growl"], 0.3, 0.3), *[(p, 0.25, 0.12) for p in F["pop"]], (F["roar"][0], 0.35, 0.35), (F["shout"], 0.55, 0.3),
                       (F["flash"], 0.6, 0.3), (F["blast_first"], 0.7, 0.6), (F["level_up"], 0.45, 0.35),
                       (F["eyes"], 0.4, 0.5), (F["title"], 0.3, 0.6)])
    score = music * (duck * MUSIC_IN_SCORE)[:, None] + sfx * SFX_IN_SCORE
    print("母带（目标 −14 LUFS，真峰值 ≤ −1.5 dBTP）…")
    for name, x in (("score", score), ("sfx", sfx), ("music", music)):
        y = master(x, name)
        assert len(y) == N
        wavfile.write(demo_dir / f"{name}.wav", SR, to_int16(y))
    print(f"已写入 {demo_dir}/score.wav、sfx.wav、music.wav（各 {N} 个采样点 = {N / SR:.4f} 秒）")


# ════════════════════════════════════════════════════════════════════════
# 自检：时长 / 峰值 / 响度 / 静音段 / 卡点 / 频谱图与波形图
# ════════════════════════════════════════════════════════════════════════
def read_wav(path):
    sr, d = wavfile.read(path)
    return sr, d.astype(np.float64) / 32768.0


def ffmpeg_bin(name):
    return shutil.which(name) or f"/opt/homebrew/bin/{name}"


def ebur128(path):
    res = subprocess.run([ffmpeg_bin("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-af",
                          "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    s = res.stderr[res.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s+([-\d.]+)\s+LUFS", s)
    pk = re.search(r"Peak:\s+([-\d.]+)\s+dBFS", s)
    return float(i.group(1)), float(pk.group(1))


def ffprobe_duration(path):
    res = subprocess.run([ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "stream=duration,sample_rate,channels,"
                          "bits_per_sample,codec_name", "-of", "default=nw=1", str(path)], capture_output=True, text=True)
    return res.stdout.strip().replace("\n", " ")


def band_db(x, lo, hi, hop=48):
    mono = x.mean(axis=1)
    if lo and hi:
        y = signal.sosfiltfilt(_sos("bandpass", [lo, hi], 4), mono)
    elif lo:
        y = signal.sosfiltfilt(_sos("highpass", lo, 4), mono)
    elif hi:
        y = signal.sosfiltfilt(_sos("lowpass", hi, 4), mono)
    else:
        y = mono
    cnt = len(y) // hop
    return (y[:cnt * hop].reshape(cnt, hop) ** 2).mean(axis=1), hop


def onset_near(power, hop, frame, radius=2.5, pre_ms=40, post_ms=10, floor_db=-55, min_rise=6.0):
    """在 frame ± radius 帧里找起音：后 post_ms 平均功率比前 pre_ms 高 ≥ min_rise dB 的局部最大，取离卡点最近的一个。
    窗口里没有显著起音时，返回突增最大处（会被判为不通过）。"""
    step = hop / SR
    c = frame / FPS / step
    rr = radius / FPS / step
    pre, post = int(pre_ms / 1000 / step), int(post_ms / 1000 / step)
    cs = np.concatenate(([0.0], np.cumsum(power)))
    idx = np.arange(max(pre + 1, int(math.floor(c - rr))), min(len(power) - post - 1, int(math.ceil(c + rr)) + 1))
    if not len(idx):
        return None, None, None
    after = (cs[idx + post] - cs[idx]) / post
    before = (cs[idx] - cs[idx - pre]) / pre
    lvl = 10 * np.log10(after + 1e-20)
    rise = 10 * np.log10((after + 1e-20) / (before + 1e-20))
    rise = np.where(lvl > floor_db, rise, -np.inf)
    peak = np.zeros(len(idx), bool)
    peak[1:-1] = (rise[1:-1] >= rise[:-2]) & (rise[1:-1] >= rise[2:]) & (rise[1:-1] >= min_rise)
    if peak.any():
        cand = np.flatnonzero(peak)
        j = cand[np.argmin(np.abs(idx[cand] - c) - 1e-3 * rise[cand])]
    else:
        j = int(np.argmax(rise))
        if not np.isfinite(rise[j]):
            return None, None, None
    return idx[j] * step * FPS, float(rise[j]), float(lvl[j])


def peak_near(power, hop, frame, radius=6):
    step = hop / SR
    a = int(round((frame - radius) / FPS / step))
    b = int(round((frame + radius) / FPS / step))
    sm = uniform_filter1d(power, size=int(0.02 / step))
    i = a + int(np.argmax(sm[a:b]))
    return i * step * FPS, 10 * math.log10(sm[i] + 1e-20)


def cue_list():
    """（名称, 帧, 频带低, 频带高, 核对用的分轨, 方式）方式：onset 起音 / peak 最响处。"""
    c = []
    for k, fr in enumerate(F["bot_pass"]):
        c.append((f"S01 召唤兽掠过·嗖{k + 1}（最响处）", fr, 800, 6000, "sfx", "peak"))
    c += [("S02 音乐收 + 低音铺垫", F["brow"], 30, 120, "music", "onset"),
          ("S03 咚", F["dong"], 30, 400, "sfx", "onset"),
          ("S04 执行大印", F["stamp"], 2000, 12000, "sfx", "onset"),
          ("S04 解冻·上扬冲击", F["unfreeze"], 300, 1000, "music", "onset"),
          ("S04 弹射嗖", F["launch"], 3000, 10000, "sfx", "onset"),
          ("S05 Boss 破水起", F["boss_rise"][0], 200, 3000, "sfx", "onset"),
          ("S05 低吼下滑", F["boss_growl"], 150, 900, "sfx", "onset")]
    for k, fr in enumerate(F["zap"]):
        c.append((f"S06 电光命中{k + 1}", fr, 3000, 12000, "sfx", "onset"))
    for k, fr in enumerate(F["pop"]):
        c.append((f"S06 啵{k + 1}", fr, 1200, 4500, "sfx", "onset"))
    c += [("S06 一吼（咆哮起）", F["roar"][0], 200, 900, "sfx", "onset"),
          ("S06 吼的冲击波", F["roar_wave"], 25, 120, "sfx", "onset")]
    for k, fr in enumerate(F["steps"]):
        c.append((f"S07 脚步{k + 1}", fr, 40, 3500, "sfx", "onset"))
    c += [("S07 咔哒", F["auto_off"], 2000, 8000, "sfx", "onset"),
          ("S07 柿子亮起长音", F["fruit_glow"][0], 500, 1300, "sfx", "onset"),
          ("S08 紧张上行音", F["tension"][0], 250, 3000, "music", "onset"),
          ("S08 张嘴·音乐落地", F["mouth_open"], 25, 4000, "music", "onset"),
          ("S09 冲刺风噪", F["dash"][0], 900, 4000, "sfx", "onset"),
          ("S09 急停刹车", F["brake"][0], 1800, 6000, "sfx", "onset"),
          ("S09 我宣布·冲击 + 号角", F["shout"], 25, 12000, "sfx", "onset"),
          ("S09 贯穿掠过", F["pierce"][0], 3000, 12000, "sfx", "onset"),
          ("S09 白闪", F["flash"], 25, 16000, "sfx", "onset")]
    for k, fr in enumerate(blast_frames()):
        c.append((f"S10 第{k + 1}爆", fr, 6000, 16000, "sfx", "onset"))
    c += [("S10 暴击提示音", F["crit"], 1740, 1780, "sfx", "onset"),
          ("S11 光柱上升音", F["pillar"], 400, 1200, "sfx", "onset"),
          ("S11 LEVEL UP 重音", F["level_up"], 25, 250, "sfx", "onset"),
          ("S11 LEVEL UP 琶音首音", F["level_up"], 560, 640, "sfx", "onset"),
          ("S12 转暗低音", F["dark"], 30, 300, "music", "onset"),
          ("S12 双眼·低音重击", F["eyes"], 25, 200, "sfx", "onset"),
          ("S12 片名·收束重音", F["title"], 25, 12000, "sfx", "onset")]
    return c


def draw_pictures(score_path, extra_dir=None):
    W, H = TOTAL_FRAMES * 4, 600            # 每帧 4 像素，x = 帧号 × 4
    cue_frames = sorted({round(fr, 1) for _, fr, *_ in cue_list()})
    lines = [f"drawbox=x={int(f * 4)}:y=0:w=1:h={H}:color=0x808080@0.9:t=fill" for f in SHOTS.values()]
    lines += [f"drawbox=x={int(round(f * 4))}:y=0:w=1:h=24:color=red@0.9:t=fill" for f in cue_frames]
    lines += [f"drawbox=x={int(F['freeze'] * 4)}:y={H - 10}:w={int((F['stamp'] - F['freeze']) * 4)}:h=10:"
              f"color=0x00ffff@0.6:t=fill",
              f"drawbox=x={int(F['blast_first'] * 4)}:y={H - 10}:w={int(12 * 4)}:h=10:color=yellow@0.8:t=fill"]
    marks = ",".join(lines)
    ff = ffmpeg_bin("ffmpeg")
    jobs = [("spectrum.png", f"[0:a]showspectrumpic=s={W}x{H}:legend=0:mode=combined:color=intensity:scale=log:"
                             f"fscale=log,format=rgb24,{marks}[v]"),
            # 上半 = 左声道、下半 = 右声道（分开画，不把立体声平均掉）
            ("waveform.png", f"color=c=0x12161c:s={W}x{H}[bg];[0:a]showwavespic=s={W}x{H}:split_channels=1:"
                             f"colors=0x5fc4ff|0x7be0a8:scale=lin[w];[bg][w]overlay=format=auto,format=rgb24,{marks}[v]")]
    if extra_dir:
        jobs.append((str(Path(extra_dir) / "waveform_log.png"),
                     f"color=c=0x12161c:s={W}x{H}[bg];[0:a]showwavespic=s={W}x{H}:split_channels=1:"
                     f"colors=0x5fc4ff|0x7be0a8:scale=log[w];[bg][w]overlay=format=auto,format=rgb24,{marks}[v]"))
        z0, z1, px = 440, 500, 24              # 局部：440–500 帧，每帧 24 像素
        zm = ",".join(f"drawbox=x={int(round((f - z0) * px))}:y=0:w=1:h={H}:color=red@0.7:t=fill"
                      for f in [F["shout"], F["charge_end"], F["flash"], *blast_frames(), F["crit"]] if z0 <= f < z1)
        jobs.append((str(Path(extra_dir) / "zoom_440_500.png"),
                     f"color=c=0x12161c:s={(z1 - z0) * px}x{H}[bg];[0:a]atrim=start={z0 / FPS}:end={z1 / FPS},"
                     f"asetpts=PTS-STARTPTS,showwavespic=s={(z1 - z0) * px}x{H}:split_channels=1:"
                     f"colors=0x5fc4ff|0x7be0a8:scale=lin[w];[bg][w]overlay=format=auto,format=rgb24,{zm}[v]"))
    for name, graph in jobs:
        target = Path(name) if Path(name).is_absolute() else OUT / name
        subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(score_path), "-filter_complex",
                        graph, "-map", "[v]", "-frames:v", "1", str(target)], check=True, timeout=300)
        print(f"  图：{target}")


def check(extra_dir=None):
    files = {k: OUT / "demo" / f"{k}.wav" for k in ("score", "sfx", "music")}
    data = {}
    print("一、时长 / 峰值 / 响度")
    print("  文件 | 采样点 | 时长(秒) | 采样峰值 dBFS | 真峰值 dBTP | 削波点数 | 响度 LUFS（ffmpeg ebur128）| 响度（本脚本近似）")
    for k, p in files.items():
        sr, x = read_wav(p)
        data[k] = x
        raw = wavfile.read(p)[1]
        clipped = int(np.sum(np.abs(raw.astype(np.int32)) >= 32767))
        i_ff, pk_ff = ebur128(p)
        print(f"  {k}.wav | {len(x)} | {len(x) / sr:.6f} | {20 * math.log10(np.max(np.abs(x))):.2f} | {pk_ff:.2f} | "
              f"{clipped} | {i_ff:.1f} | {integrated_lufs(x):.2f}")
        print(f"    ffprobe：{ffprobe_duration(p)}")

    x = data["score"]
    print("二、静音段与最响处（score.wav）")
    for name, (a, b) in (("时间停止 94–160 帧", (94, 160)), ("留白 391.3–393.8 帧", (391.3, 393.8))):
        seg = x[int(a * SPF):int(b * SPF)]
        rms = 20 * math.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)
        pk = 20 * math.log10(np.max(np.abs(seg)) + 1e-12)
        print(f"  {name}：RMS {rms:.1f} dBFS，峰值 {pk:.1f} dBFS")
    seg = x[int(86 * SPF):int(92 * SPF)]
    print(f"  对照：86–92 帧（咚和抽空之前）RMS {20 * math.log10(np.sqrt(np.mean(seg ** 2))):.1f} dBFS")
    starts, ml = momentary_lufs(x)
    i = int(np.argmax(ml))
    print(f"  瞬时响度（400 ms 窗）最大 {ml[i]:.1f} LUFS，窗口 {starts[i] / SPF:.1f}–{(starts[i] + 0.4 * SR) / SPF:.1f} 帧")
    for name, (a, b) in (("七连爆 466–490", (466, 490)), ("咚 88–100", (88, 100)), ("执行 160–172", (160, 172)),
                         ("我宣布 424–438", (424, 438)), ("白闪 444–456", (444, 456)), ("LEVEL UP 558–572", (558, 572)),
                         ("双眼 628–640", (628, 640)), ("片名 644–656", (644, 656))):
        sel = (starts / SPF >= a - 9.6) & (starts / SPF <= b - 9.6)
        seg = x[int(a * SPF):int(b * SPF)]
        frm = np.sqrt((seg[:len(seg) // SPF * SPF] ** 2).reshape(-1, SPF, 2).mean(axis=(1, 2)))
        print(f"    {name} 帧：瞬时响度最大 {ml[sel].max():.1f} LUFS，单帧 RMS 最大 {20 * math.log10(frm.max()):.1f} dBFS")
    fr_rms = 20 * np.log10(np.sqrt((x[:TOTAL_FRAMES * SPF] ** 2).reshape(TOTAL_FRAMES, SPF, 2).mean(axis=(1, 2))) + 1e-12)
    top = np.argsort(fr_rms)[::-1][:5]
    print("  单帧 RMS 最大的 5 帧：" + "、".join(f"第{t}帧 {fr_rms[t]:.1f} dBFS" for t in sorted(top)))

    print("三、卡点核对（容差 ±2 帧；起音 = 该频带后 10 ms 比前 40 ms 能量突增 ≥ 6 dB、离卡点最近的一个；"
          "最响处 = 20 ms 平滑后峰值）")
    print("  卡点 | 应在第几帧 | 分轨实测（帧 / 突增 dB）| score 实测（帧 / 突增 dB）| 结论")
    cache = {}
    ok_all = True
    for name, fr, lo, hi, stem, mode in cue_list():
        res = []
        for src in (stem, "score"):
            key = (src, lo, hi)
            if key not in cache:
                cache[key] = band_db(data[src], lo, hi)
            pw, hop = cache[key]
            if mode == "peak":
                got, lvl = peak_near(pw, hop, fr)
                res.append((got, None, lvl))
            elif name.startswith("S10 第"):      # 七爆相隔只有 71 ms：搜索 ±0.8 帧，前窗缩到 25 ms
                res.append(onset_near(pw, hop, fr, radius=0.8, pre_ms=25, post_ms=5))
            else:
                res.append(onset_near(pw, hop, fr))
        ok = all(g is not None and abs(g - fr) <= 2.0 and (rise is None or rise >= 6) for g, rise, _ in res)
        ok_all &= ok
        cells = []
        for (g, rise, lvl), src in zip(res, (stem, "score")):
            if g is None:
                cells.append(f"{src}：未检测到")
            elif rise is None:
                cells.append(f"{src}：{g:.1f}（峰 {lvl:.0f} dB）")
            else:
                cells.append(f"{src}：{g:.1f}（+{rise:.0f} dB）")
        print(f"  {name} | {fr:g} | {cells[0]} | {cells[1]} | {'通过' if ok else '未通过'}")
    print(f"  卡点总结论：{'全部通过' if ok_all else '有未通过项'}")
    print("四、图")
    draw_pictures(files["score"], extra_dir)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="生成早期试验配乐，写入 work/audio/demo/")
    ap.add_argument("--check", action="store_true", help="只核对 work/audio/demo/ 下的 wav，并出频谱图 / 波形图")
    ap.add_argument("--extra-dir", help="额外的对数波形图放哪（自检用）")
    args = ap.parse_args()
    if args.check:
        check(args.extra_dir)
    elif args.demo:
        generate()
    else:
        print("这是音频合成器库，文件里带有一条早期试验片的配乐。")
        print("新片的声音脚本请照 example/audio_film.py 编写。")
        print("要生成这条试验配乐，请加 --demo（写入 work/audio/demo/）。")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
