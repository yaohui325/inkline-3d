"""可复用的音效合成与响度检查函数；旧片时间线编排见 ../reference/audio_day.py。

函数体、48 kHz 采样率、24 fps 分析时间基和随机种子沿用原实现。
本模块可直接 import，不读取镜头帧表、不合成整片、不创建文件。
"""
import json
import math
import shutil
import subprocess
import zlib

import numpy as np
from scipy.ndimage import uniform_filter1d
import audio as A

SEED = 20261202
SR = 48000
FPS = 24
SPF = SR // FPS
T, lp, hp, bp, vfilt = A.T, A.lp, A.hp, A.bp, A.vfilt
gsin, saw, pulse, modal = A.gsin, A.saw, A.pulse, A.modal
edge, st, balance, normalize, unit_rms, mtof = A.edge, A.st, A.balance, A.normalize, A.unit_rms, A.mtof

__all__ = ['R', 'alarm_ring', 'splash', 'smash', 'swish', 'tap_land', 'bloop', 'phone_buzz', 'stamp_pa', 'slide_whistle', 'surge', 'boing', 'fall_whistle', 'thud_soft', 'step_wet', 'scan_beep', 'gulp', 'dun', 'suck', 'click_ka', 'stab_hit', 'ding', 'levelup_arp', 'body_fall', 'dream_stamp', 'rip', 'long_tone', 'ffmpeg_bin', 'loudnorm', 'offset_near']


def R(name):
    """每个声音用自己名字派生的固定种子：和生成顺序无关，两次运行完全一致。"""
    return np.random.default_rng([SEED, zlib.crc32(name.encode("utf-8"))])


def alarm_ring(sec, name="alarm"):
    """招牌声：双铃闹钟狂响。小锤每秒 18 下左右交替敲两只铃（D7 / F7，小三度），
    每下敲出一组不和谐的金属泛音 + 小锤咔嗒 + 钟壳的颤响；整体 3 Hz 抖动（闹钟在狂抖）。末尾硬停。"""
    n = int(round(sec * SR))
    t = np.arange(n) / SR
    r = R(name)
    y = np.zeros((n, 2))
    rate = 18.0
    bells = ((2349.3, -0.4), (2793.8, 0.25))
    parts = ((1.0, 1.0, 13.0), (1.0047, 0.55, 15.0), (2.43, 0.5, 24.0), (3.97, 0.28, 34.0), (5.62, 0.14, 46.0))
    L = int(0.32 * SR)
    tt = np.arange(L) / SR
    k = 0
    while k / rate < sec:
        f0, pan = bells[k % 2]
        s = int(round(k / rate * SR))
        seg = np.zeros(L)
        for ratio, amp, dec in parts:
            seg += amp * np.sin(2 * np.pi * f0 * ratio * tt + r.random() * 2 * np.pi) * np.exp(-dec * tt)
        click = hp(r.standard_normal(L), 3500) * np.exp(-tt * 900) * 0.6
        rattle = bp(r.standard_normal(L), 450, 1500) * np.exp(-tt * 70) * 0.3
        seg = (seg + click + rattle) * (0.85 + 0.15 * r.random()) * np.minimum(1, tt / 0.0004)
        e = min(L, n - s)
        y[s:s + e] += st(seg[:e], pan)
        k += 1
    wobble = 1 + 0.08 * np.sin(2 * np.pi * 3.1 * t)
    y *= wobble[:, None]
    tail = int(0.004 * SR)                 # 戛然而止：4 毫秒收掉
    y[-tail:] *= np.linspace(1, 0, tail)[:, None]
    return y


def splash(name, size=1.0, sec=None, spray_hi=7000.0, spray_g=0.6, attack=0.004, spray_dec=9.0):
    """水花：起头一下拍水 + 水体的闷声 + 落回的水珠（一串上扬的小气泡音）。size 越大越重越长。
    spray_hi 压低 = 更闷（东西被砸进水里）；attack 越短拍水越脆。"""
    sec = sec or 0.4 + 0.45 * size
    t = T(sec)
    n = len(t)
    r = R(name)
    att = np.minimum(1, t / attack)
    spray = bp(r.standard_normal((n, 2)), 500, spray_hi) * (att * np.exp(-t * spray_dec / math.sqrt(size)))[:, None] * spray_g
    body = lp(r.standard_normal(n), 900) * att * np.exp(-t * 14) * 0.7 * size
    plop = gsin((110 + 80 * np.exp(-t * 30)) / size ** 0.3) * np.exp(-t * 18) * 0.5 * size
    drops = np.zeros(n)
    for _ in range(int(5 + 8 * size)):
        t0 = 0.05 + r.random() * sec * 0.65
        f0, d = 500 + 1200 * r.random(), 0.025 + 0.03 * r.random()
        s = int(t0 * SR)
        m = min(int(d * SR), n - s)
        if m <= 0:
            continue
        x = np.arange(m) / SR
        drops[s:s + m] += (np.sin(2 * np.pi * np.cumsum(f0 * (1 + 1.5 * x / d)) / SR) * np.exp(-x * 80)
                           * (0.12 + 0.15 * r.random()) * math.exp(-t0 * 3))
    return edge(spray + st(body + plop + drops), 0.0003, 0.03)


def smash():
    """一杖砸下：闷响（低频下潜 + 木质闷敲，没有亮的起音）。"""
    t = T(1.1)
    n = len(t)
    r = R("smash")
    sub = gsin(42 + 75 * np.exp(-t * 28)) * np.exp(-t * 6)
    thunk = modal(t, ((150, 0.6, 22), (235, 0.45, 26), (390, 0.25, 34)))
    body = lp(r.standard_normal(n), 700, 2) * np.exp(-t * 30) * 1.2
    y = np.tanh(1.6 * (sub + thunk + body)) / np.tanh(1.6)
    return edge(y, 0.0003, 0.03)


def swish(name, sec=0.2, f0=700.0, f1=2600.0):
    """衣料一甩的「嗖」：带通噪声往上扫。"""
    t = T(sec)
    p = t / sec
    y = normalize(vfilt(R(name).standard_normal(len(t)), f0 * (f1 / f0) ** p, "bandpass", width=1.8))
    return edge(y * np.minimum(1, t / 0.003) * np.exp(-t / (sec * 0.35)), 0, 0.01)


def tap_land(name, pitch=1.0):
    """小机器人落地：一下小小的金属「嗒」+ 一点水声。pitch 越大越小只。"""
    t = T(0.25)
    n = len(t)
    r = R(name)
    tink = modal(t, ((1150 * pitch, 0.4, 55), (1830 * pitch, 0.25, 70), (2900 * pitch, 0.15, 90)))
    knock = gsin(120 * pitch + 80 * np.exp(-t * 50)) * np.exp(-t * 35) * 0.5
    wet = bp(r.standard_normal(n), 900, 5000) * np.exp(-t * 40) * 0.25
    return edge((tink + knock + wet) * np.minimum(1, t / 0.0005), 0, 0.01)


def bloop(name, f0=170.0, f1=620.0, size=1.0):
    """东西从水里冒出来的「噗」：音高往上一顶 + 一口气 + 一点水声。"""
    t = T(0.3)
    n = len(t)
    r = R(name)
    f = (f0 + (f1 - f0) * (1 - np.exp(-t / 0.025))) / size ** 0.3
    tone = gsin(f) * np.exp(-t * 22) * np.minimum(1, t / 0.002) * 0.8
    puff = lp(r.standard_normal(n), 1200) * np.exp(-t * 45) * 0.5
    wet = bp(r.standard_normal(n), 1500, 6000) * np.exp(-t * 30) * 0.15
    return edge(tone + puff + wet, 0, 0.02)


def phone_buzz(segs):
    """手机嗡嗡震：168 Hz 马达 + 机身在水面上的颤响。segs = 相对秒数的 [(起, 止), ...]，止处硬停。"""
    sec = segs[-1][1]
    t = T(sec)
    n = len(t)
    r = R("buzz")
    f = 168 * (1 + 0.012 * np.sin(2 * np.pi * 7 * t))
    motor = lp(pulse(f, n, 0.3), 900) * 0.8
    rattle = bp(r.standard_normal(n), 1000, 4000) * (0.5 + 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR)) ** 4 * 0.5
    g = np.zeros(n)
    for a, b in segs:
        ia, ib = int(a * SR), int(b * SR)
        g[ia:ib] = 1
    g = uniform_filter1d(g, int(0.008 * SR))
    g[-int(0.003 * SR):] *= np.linspace(1, 0, int(0.003 * SR))
    return (motor + rattle) * g


def stamp_pa(name, weight=1.0, tok=0.0, sink=True):
    """盖章「啪」：脆的拍击起音 + 有分量的低频一沉 + 木柄的「笃」；被盖的东西压扁沉下去带一小下「咕」。"""
    t = T(0.5)
    n = len(t)
    r = R(name)
    slap = bp(r.standard_normal(n), 900, 6500) * np.exp(-t * 95)
    snap = hp(r.standard_normal(n), 4500) * np.exp(-t * 320) * 0.7
    thump = gsin(58 + 120 * np.exp(-t * 40)) * np.exp(-t * 13) * 0.9 * weight
    k = 2 ** (tok / 12)
    wood = modal(t, ((480 * k, 0.35, 38), (790 * k, 0.25, 46), (1250 * k, 0.15, 60)))
    y = np.tanh(1.8 * (slap + snap + thump + wood)) / np.tanh(1.8)
    if sink:
        d = int(0.055 * SR)
        x = t[:n - d]
        y[d:] += gsin(300 - 130 * np.minimum(1, x / 0.12)) * np.exp(-x * 16) * np.minimum(1, x / 0.004) * 0.22
    return edge(y * np.minimum(1, t / 0.0003), 0, 0.03)


def slide_whistle(sec, f0=380.0, f1=1700.0):
    """滑哨往上滑：被稿纸顶上天。"""
    t = T(sec)
    n = len(t)
    p = t / sec
    f = f0 * (f1 / f0) ** (p ** 1.4) * (1 + 0.012 * np.sin(2 * np.pi * 6 * t))
    tone = gsin(f) + 0.18 * gsin(2 * f, ph0=0.3)
    breath = normalize(vfilt(R("slide").standard_normal(n), f, "bandpass", width=1.15)) * 0.12
    env = np.minimum(1, t / 0.02) * np.clip((sec - t) / 0.03, 0, 1) * (0.7 + 0.3 * p)
    return (tone + breath) * env


def surge(sec=0.9):
    """二维码牌从水里升起：一股水往上涌 + 低低的「呜」，之后几滴水落回。"""
    t = T(sec)
    n = len(t)
    r = R("surge")
    env = np.minimum(1, t / 0.012) * np.where(t < 0.25, 0.55 + 0.45 * t / 0.25, np.exp(-(t - 0.25) / 0.18))
    water = bp(r.standard_normal((n, 2)), 300, 4000) * env[:, None] * 0.5
    breach = bp(r.standard_normal(n), 1500, 6000) * np.exp(-t * 22) * np.minimum(1, t / 0.002) * 0.7   # 破水那一下
    whoom = gsin(55 + 45 * np.minimum(1, t / 0.3)) * env * 0.6
    drops = A.crackle(n, r, 0.002 * (t > 0.2) * np.exp(-t * 2), 900, 4000) * 1.4
    return water + st(whoom + drops + breach)


def boing(name, f0, size=1.0):
    """被弹回来的「嘣」：撞板的一下闷敲 + 弹簧似的音高往上一弹再颤。size 越大越低越长。"""
    sec = 0.35 + 0.4 * size
    t = T(sec)
    n = len(t)
    r = R(name)
    f = f0 * (1 + 0.55 * (1 - np.exp(-t / 0.03))) * (1 + 0.10 * np.sin(2 * np.pi * 13 * t) * np.exp(-t * 4))
    tone = gsin(f) + 0.35 * gsin(2 * f, ph0=0.2) + 0.12 * gsin(3 * f, ph0=0.5)
    tone = np.tanh(1.5 * tone) * np.exp(-t * 7 / size) * np.minimum(1, t / 0.002)
    s = size ** 0.3
    bonk = modal(t, ((210 / s, 0.6, 30), (340 / s, 0.4, 36), (560 / s, 0.25, 45)))
    bonk += lp(r.standard_normal(n), 1500) * np.exp(-t * 60) * 0.5
    return edge(0.6 * tone + bonk * size, 0, 0.03)


def fall_whistle(sec, f0=1900.0, f1=750.0):
    """从天上掉下来的哨音：往下滑，越来越响。"""
    t = T(sec)
    p = t / sec
    f = f0 * (f1 / f0) ** (p ** 0.8)
    y = gsin(f) + 0.1 * normalize(bp(R("fallw").standard_normal(len(t)), 800, 3000))
    return y * np.minimum(1, t / 0.01) * (0.5 + 0.5 * p) * np.clip((sec - t) / 0.006, 0, 1)


def thud_soft(name, f=70.0):
    """一屁股坐地：软软的「噗通」。"""
    t = T(0.3)
    n = len(t)
    r = R(name)
    y = gsin(f + 50 * np.exp(-t * 40)) * np.exp(-t * 30) * 0.8
    y += lp(r.standard_normal(n), 500) * np.exp(-t * 40) * 0.4
    y += bp(r.standard_normal(n), 900, 4000) * np.exp(-t * 40) * 0.12
    return edge(y * np.minimum(1, t / 0.001), 0, 0.02)


def step_wet(k):
    """踩水的一步：旧片的脚步 + 一点水声（很干，前后不拖尾巴）。"""
    y = A.footstep(10 + k)
    t = T(0.18)
    w = bp(R(f"stepw{k}").standard_normal(len(t)), 800, 5000) * np.exp(-t * 30) * 0.25
    out = np.zeros(max(len(y), len(t)))
    out[:len(y)] += y
    out[:len(t)] += w
    return edge(out, 0, 0.02)


def scan_beep(sec=0.17, f=2000.0):
    """扫码「滴」：干净的电子音（正弦 + 一点二次谐波），起音 1.5 毫秒，不带混响。"""
    t = T(sec)
    y = np.sin(2 * np.pi * f * t) + 0.12 * np.sin(2 * np.pi * 2 * f * t)
    return edge(y, 0.0015, 0.012)


def gulp():
    """牌子沉水「咕嘟」：两个往上冒的低气泡 + 水合拢的闷声。"""
    t = T(0.4)
    n = len(t)
    r = R("gulp")
    y = lp(r.standard_normal(n), 400) * np.exp(-t * 14) * 0.5 * np.minimum(1, t / 0.01)
    for d, f0 in ((0.0, 140.0), (0.075, 175.0)):
        s = int(d * SR)
        x = t[:n - s]
        y[s:] += gsin(f0 + 160 * np.minimum(1, x / 0.05)) * np.exp(-x * 22) * np.minimum(1, x / 0.002) * 0.7
    return edge(y, 0, 0.02)


def dun():
    """歪头「噔」：一下短短的拨弦（G4，尾音往上翘一点，像问号）。"""
    t = T(0.25)
    n = len(t)
    f = 392.0 * 2 ** (2 * (1 - np.exp(-t / 0.05)) / 12)
    y = (gsin(f) + 0.4 * gsin(2 * f) + 0.15 * gsin(3 * f)) * np.exp(-t * 14) * np.minimum(1, t / 0.001)
    y += hp(R("dun").standard_normal(n), 2000) * np.exp(-t * 400) * 0.2
    return edge(y, 0, 0.02)


def suck(sec):
    """东西被吸到一起：起头一把「呼」，然后上行的吸气声越来越尖越响，到终点硬收。"""
    t = T(sec)
    n = len(t)
    r = R("suck")
    p = t / sec
    nz = normalize(vfilt(r.standard_normal((n, 2)), 250 * (3000 / 250) ** p, "bandpass", width=1.6))
    nz *= ((0.15 + 0.85 * p ** 1.6) * np.minimum(1, t / 0.01))[:, None]
    tone = gsin(180 * 4 ** p) * 0.25 * p ** 1.2
    fwip = bp(r.standard_normal(n), 800, 4000) * np.exp(-t * 40) * 0.6 * np.minimum(1, t / 0.002)
    y = nz + st(tone + fwip)
    y[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))[:, None]    # 到终点收住，让第一下「咔」干净
    return y


def click_ka(k, heavy=False):
    """一节接上的「咔」：硬塑料 / 金属卡扣（高频共振 + 硬起音 + 一点低频敲击）。"""
    t = T(0.15)
    n = len(t)
    r = R(f"click{k}")
    s = 2 ** (r.uniform(-1.5, 1.5) / 12)
    y = modal(t, ((2600 * s, 0.5, 110), (3900 * s, 0.3, 140), (5300 * s, 0.2, 180)))
    y += hp(r.standard_normal(n), 3000) * np.exp(-t * 700) * 0.7
    y += gsin(150 + 120 * np.exp(-t * 60)) * np.exp(-t * 45) * (0.8 if heavy else 0.4)
    return edge(y * np.minimum(1, t / 0.0003), 0, 0.01)


def stab_hit():
    """一杖捅进去：重击，35 毫秒后突然收到几乎没声（画面定 4 帧），只留一丝很轻的高频耳鸣。"""
    y = A.heavy_hit("day_stab", f_hi=120.0, f_lo=40.0, sub_dec=4.0, punch=1.0, crack=1.0, sec=0.4)
    t = T(0.4)
    env = np.where(t < 0.035, 1.0, np.maximum(0.006, 1 - (t - 0.035) / 0.015))
    ring = np.sin(2 * np.pi * 3520 * t) * 0.012 * np.clip((t - 0.04) / 0.02, 0, 1) * np.clip((0.17 - t) / 0.03, 0, 1)
    return edge(y * env + ring, 0, 0.02)


def ding(f, name):
    """任务栏菱形亮起的「叮」：清亮的铃音。"""
    t = T(0.9)
    y = modal(t, ((f, 0.6, 4.5), (2.0 * f, 0.15, 7), (2.76 * f, 0.1, 9), (5.4 * f, 0.04, 14)), (0, 0.4, 0.9, 1.3))
    y += hp(R(name).standard_normal(len(t)), 4000) * np.exp(-t * 1000) * 0.2
    return edge(y * np.minimum(1, t / 0.0005), 0, 0.05)


def levelup_arp(total=0.72):
    """LEVEL UP：约 0.7 秒向上的胜利琶音（方波，C 大调 C5 E5 G5 C6 E6 G6 → 长音 C7 带颤音）。"""
    notes = (72, 76, 79, 84, 88, 91)
    gap = 0.052
    n = int(total * SR)
    dry = np.zeros(n)
    for i, m in enumerate(notes):
        t = T(0.15)
        y = pulse(mtof(m), len(t), 0.25) * 0.5 + 0.35 * pulse(mtof(m - 12), len(t), 0.5) * 0.5
        y = lp(y, 7000) * np.exp(-t * 12) * np.minimum(1, t / 0.0015)
        s = int(i * gap * SR)
        dry[s:s + len(t)] += edge(y, 0, 0.01)[:n - s]
    s = int(len(notes) * gap * SR)
    t = T(total - len(notes) * gap)
    vib = 2 ** (0.25 * np.minimum(1, t / 0.15) * np.sin(2 * np.pi * 6 * t) / 12)
    tail = pulse(mtof(96) * vib, len(t), 0.25) * 0.5 + pulse(mtof(84) * vib, len(t), 0.5) * 0.3
    tail = lp(tail, 6500) * np.exp(-t * 3.0) * np.minimum(1, t / 0.002)
    dry[s:s + len(t)] += edge(tail, 0, 0.08)[:n - s]
    out = st(dry, -0.05)
    d = int(0.11 * SR)
    echo = np.zeros_like(out)
    echo[d:] = st(dry[:-d], 0.45) * 0.25
    return out + echo


def body_fall():
    """他直挺挺倒进水里：背先拍水的闷响 + 大水花。"""
    t = T(0.5)
    thud = gsin(55 + 60 * np.exp(-t * 30)) * np.exp(-t * 12) * 0.9
    return thud, splash("hero_fall", 1.3, spray_dec=14.0)


def dream_stamp(k):
    """梦里盖章：很轻、软乎乎的「啪」，后面拖一个往下耷拉的「呜」——迟钝、好笑。"""
    t = T(0.55)
    n = len(t)
    r = R(f"dream{k}")
    slap = lp(bp(r.standard_normal(n), 600, 4000), 2200) * np.exp(-t * 70) * np.minimum(1, t / 0.003) * 0.8
    thump = gsin(70 + 60 * np.exp(-t * 30)) * np.exp(-t * 14) * 0.45
    d = int(0.05 * SR)
    x = t[:n - d]
    droop = np.zeros(n)
    droop[d:] = gsin(300 * 2 ** (-5 * np.minimum(1, x / 0.3) / 12)) * np.exp(-x * 6) * np.minimum(1, x / 0.03) * 0.3
    return edge(slap + thump + droop, 0, 0.03)


def rip():
    """撕日历纸「唰」：先是纸纤维被扯开的密集噼啪（0.16 秒），接着整页飞走的风声往右边去；0.25 秒内收完（330 起只留长音）。"""
    sec = 0.27
    t = T(sec)
    n = len(t)
    r = R("rip")
    dens = 0.35 * (t < 0.16)
    tear = A.crackle(n, r, dens, 1200, 9000) * np.minimum(1, t / 0.003) * (0.7 + 0.3 * t / 0.16) * 1.5
    tear += bp(r.standard_normal(n), 2000, 7000) * (t < 0.17) * np.minimum(1, t / 0.003) * 0.25
    tear *= np.clip((0.17 - t) / 0.01, 0, 1)
    fly = normalize(vfilt(r.standard_normal(n), 3200 * (700 / 3200) ** (t / sec), "bandpass", width=1.8))
    fly *= np.clip((t - 0.06) / 0.05, 0, 1) * np.exp(-np.maximum(t - 0.12, 0) / 0.05) * 0.55
    return edge(st(tear, -0.1) + A.st_move(fly, -0.1 + 0.9 * np.minimum(1, t / 0.22)), 0, 0.03)


def long_tone(sec, note=72):
    """「又一天」：一个很轻的长音（C5 正弦 + 一点泛音，慢慢起颤音），尾巴 0.25 秒收掉。"""
    t = T(sec)
    f = mtof(note) * (1 + 0.003 * np.sin(2 * np.pi * 4.5 * t) * np.minimum(1, t / 0.5))
    y = gsin(f) + 0.22 * gsin(2 * f, ph0=0.3) + 0.06 * gsin(3 * f, ph0=0.7)
    env = np.minimum(1, t / 0.03) * (0.85 + 0.15 * np.minimum(1, t / 0.4)) * np.clip((sec - t) / 0.25, 0, 1)
    return st(y * env)


def ffmpeg_bin(name):
    return shutil.which(name) or f"/opt/homebrew/bin/{name}"


def loudnorm(path):
    res = subprocess.run([ffmpeg_bin("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-af",
                          "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    s = res.stderr
    d = json.loads(s[s.rfind("{"):s.rfind("}") + 1])
    return float(d["input_i"]), float(d["input_tp"])


def offset_near(power, hop, frame, radius=2.0):
    """「戛然而止」：四分之一帧一格算能量；卡点前 0.25–2 帧里较响的那部分（75% 分位）当基准；
    从卡点前 radius 帧起，找第一个「比基准低 6 dB、并且之后整整 1 帧都没回来」的格子 = 停的时刻；
    再量卡点后 1–2 帧比基准低了多少 dB。窄带滤波器自己会拖约 1 帧尾巴，所以不用毫秒级窗口。"""
    per = 4                                                     # 每帧 4 格
    k = SPF / hop                                               # 每帧多少个分析点

    def lv(f0, f1):
        return 10 * math.log10(float(power[int(round(f0 * k)):int(round(f1 * k))].mean()) + 1e-20)

    grid = np.arange(int((frame - 2) * per), int((frame + radius + 2) * per)) / per
    lvs = {g: lv(g, g + 1 / per) for g in grid}
    base = float(np.percentile([lvs[g] for g in grid if frame - 2 <= g < frame - 0.25], 75))
    after = lv(frame + 1, frame + 2)
    stop = float("nan")
    for g in grid:
        if g < frame - radius or g > frame + radius:
            continue
        if all(lvs[g + j / per] < base - 6 for j in range(per)):
            stop = float(g)
            break
    return stop, base - after
