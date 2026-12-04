"""不能直接跑：16 秒版旧片配乐编排，只读样板。

镜头帧表、配乐段落、卡点与导出设置仍绑定旧片；原片工程不随技能分发。
复用函数请 import engine/audio.py 或 engine/audio_day.py；新片另写自己的编排。
"""
if __name__ == "__main__":
    raise SystemExit("不能直接跑：这是旧片配乐的只读样板，请为新工程编写自己的时间线。")

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile
from scipy.ndimage import uniform_filter1d

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from paths import PROJECT, WORK
from audio_day import *  # 已迁入引擎的合成函数
sys.dont_write_bytecode = True           # 不往 engine/__pycache__ 里留缓存
import audio as A  # noqa: E402  旧片合成脚本：只借函数

# ════════════════════════════════════════════════════════════════════════
# 卡点表：全片帧号（24 帧每秒，第 0 帧 = 0 秒，全片 380 帧，循环）。画面改了只改这里。
# ════════════════════════════════════════════════════════════════════════
FPS = 24
TOTAL_FRAMES = 380

CUE = {
    # ── D1 闹钟（0–35）
    "alarm_ring": (349.4, 17),       # 闹钟铃：从 349.4 帧响到片尾，接回片头一直响到第 17 帧戛然而止
    "smash": 17,                     # 一杖砸下：闷响 + 水声
    "sit_up": 23,                    # 他直挺挺弹坐起来（一下衣料「嗖」）
    "bots_land": (26, 26.6, 27.2),   # 三只小机器人落地（三下小「嗒」）
    # ── D2 打地鼠（36–126）
    "phone_pop": 42,                 # 手机冒出来「噗」
    "phone_buzz": ((42.6, 50.4), (51.4, 59)),   # 嗡嗡震动两下，到 59 被盖章打断
    "stamp_a": (59, 79),             # 前两下盖章「啪」
    "paper_pop": 64,                 # 稿纸冒出
    "paper_pop2": (83, 84.4),        # 又冒两摞
    "camera_pop": 86,                # 摄像机冒出
    "slide_up": (91, 103),           # 大号被稿纸顶上天：上滑的滑稽音
    "stamp_b": (103, 110, 116, 121, 125),       # 五下越来越快的「啪」
    # ── D3 本人扫码（127–205）
    "sign_rise": 127,                # 二维码牌从水里升起（音乐同时抽空）
    "bounce_small": 146,             # 小号撞上被弹回「嘣」
    "bounce_mid": 152,               # 中号被弹回
    "fall_whistle": (158, 162),      # 大号从天上掉下来：下坠哨音
    "bounce_big": 162,               # 大号砸中牌子被弹开（三下里最大）
    "sit_down": (169, 169.6, 170.2), # 三只一屁股坐地
    "hush": (172, 184),              # 完全安静（它们回头看他）
    "steps": (184, 190),             # 他走过去两步
    "scan_beep": 194,                # 扫码「滴」（全片最好笑的点，前后都干净）
    "sign_sink": 199,                # 牌子沉水「咕嘟」
    "tilt_dun": 201,                 # 三只歪头「噔」（200–206 之间）
    # ── D4 合体大怪（206–263）
    "suck": (206, 214),              # 东西被吸到一起：上行的吸气声
    "clicks": (214, 215.8, 217.6, 219.4, 221.2, 223),   # 一节一节接上「咔」
    "roar": 227,                     # 长虫一吼：低频咆哮 + 冲击
    "dash": (236, 241),              # 冲刺风声
    "stab": 241,                     # 一杖捅进去：重击
    "stab_hush": (241.6, 245),       # 之后几乎静音（定 4 帧）
    "blasts": (245, 248, 251, 254, 257, 260, 263),       # 七连爆（全片最响）
    # ── D5 升级，倒头就睡（264–321）
    "dings": (264, 267, 270),        # 三声「叮」：任务栏三个菱形依次亮起，一个比一个高
    "level_up": 268,                 # LEVEL UP：重音 + 约 0.7 秒向上的胜利琶音
    "hero_fall": 290,                # 他直挺挺倒下（水声）
    "bots_fall": (294, 296, 298),    # 三只依次倒下
    "dream_stamps": (305, 313),      # 梦里盖章两下（很轻、带点迟钝）
    # ── D6 又一天（322–379）
    "rip": 324,                      # 撕日历纸「唰」
    "alarm_pop": 349,                # 闹钟「噗」地冒出来（铃声 349.4 起，见 alarm_ring）
}

# 配乐表（帧号）。节拍只在 D2（36–127）和 D4（214–264）两段明显，别处让位给音效。
MUS = {
    # D2：轻快的节拍，由慢到快。每个数是一拍的起点（拍长 11.5 → 10 → 8 → 7/6/5/4 帧），第 59、79、103… 拍正好落在盖章上
    "d2_beats": (36, 47.5, 59, 69, 79, 87, 95, 103, 110, 116, 121, 125),
    "d2_end": 127,                   # 127 硬切（二维码牌升起，音乐抽空）
    "d2_harmony": ((36, "C"), (59, "F"), (79, "G")),
    "d2_climb": {103: 43, 110: 45, 116: 47, 121: 48, 125: 50},   # 最后五下贝斯一级级往上爬（G2 A2 B2 C3 D3）
    "bed": (127, 168),               # 很轻的铺底，168 前淡完（172 起完全安静）
    # D4：每拍 9 帧（160 BPM），从 214 起；241–245 抽空；264 节拍停
    "d4_beat": (214, 9.0),
    "d4_end": 264,
    "d4_harmony": ((214, "Cm"), (232, "Ab"), (245, "Ab"), (254, "Bb")),
    "d4_snare": (223, 259),
    "d4_fill": (236.5, 238.75),      # 冲刺时的两下加花
    "d4_crash": 245,                 # 爆炸起时音乐带一记镲回来
    "victory": 268,                  # LEVEL UP 下面的 C 大调长和弦，约 1.2 秒淡完
    "long_tone": (330, 346),         # 「又一天」：只留一个长音
}

# ════════════════════════════════════════════════════════════════════════
# 基础常量
# ════════════════════════════════════════════════════════════════════════
SEED = 20261202
SR = 48000
SPF = SR // FPS                          # 每帧 2000 个采样点
N = TOTAL_FRAMES * SPF                   # 760 000 个采样点
ROOT = PROJECT
OUT = WORK / "audio_day"
TARGET_LUFS = -14.0
CEILING_DBTP = -1.5                      # 限幅上限（真峰值）；交付线是 −1 dBFS
MUSIC_IN_SCORE = 0.55                    # 混音里配乐相对音效的比例
BOOM_TAIL = 0.22                         # 264 画面切到升级后，七连爆尾巴留多少（0.22 ≈ −13 dB）
BOOM_SAT = 0.35                          # 七连爆软饱和的拐点（相对它自己的峰值）
BOOM_GAIN = 1.7                          # 饱和后的七连爆音量
SHOTS = {"D1": 0, "D2": 36, "D3": 127, "D4": 206, "D5": 264, "D6": 322}

# 借旧片的工具函数
T, lp, hp, bp, vfilt = A.T, A.lp, A.hp, A.bp, A.vfilt
gsin, saw, pulse, modal = A.gsin, A.saw, A.pulse, A.modal
edge, st, balance, normalize, unit_rms, mtof = A.edge, A.st, A.balance, A.normalize, A.unit_rms, A.mtof




def secs(f0, f1):
    return round((f1 - f0) / FPS, 6)


# ════════════════════════════════════════════════════════════════════════
# 环形总线：超出片尾的部分接回片头（片子循环播放）
# ════════════════════════════════════════════════════════════════════════
def fold(y):
    n = len(y)
    k = -(-n // N)
    pad = np.zeros((k * N,) + y.shape[1:])
    pad[:n] = y
    return pad.reshape((k, N) + y.shape[1:]).sum(axis=0)


class LoopBus:
    def __init__(self):
        self.dry = np.zeros((N, 2))
        self.wet = np.zeros((N, 2))

    def add(self, y, frame, gain=1.0, pan=0.0, send=0.0):
        y = np.asarray(y, float)
        if y.ndim == 1:
            y = st(y, pan)
        elif pan:
            y = balance(y, pan)
        y = y * gain
        start = int(round(frame * SPF)) % N
        pos = 0
        while pos < len(y):
            s = (start + pos) % N
            k = min(len(y) - pos, N - s)
            self.dry[s:s + k] += y[pos:pos + k]
            if send:
                self.wet[s:s + k] += y[pos:pos + k] * send
            pos += k

    def render(self, ir):
        out = self.dry.copy()
        if np.any(self.wet):
            for c in range(2):
                out[:, c] += fold(signal.fftconvolve(self.wet[:, c], ir[:, c]))
        return out


def gate(ranges, fade_out=0.008, fade_in=0.004):
    """区间内为 0 的增益曲线：区间起点开始 fade_out 内降到 0，到区间终点时刚好回到 1。"""
    g = np.ones(N)
    for f0, f1 in ranges:
        a, b = int(round(f0 * SPF)), min(N, int(round(f1 * SPF)))
        fo, fi = int(fade_out * SR), int(fade_in * SR)
        g[a:a + fo] = np.minimum(g[a:a + fo], np.linspace(1, 0, len(g[a:a + fo])))
        g[a + fo:max(a + fo, b - fi)] = 0
        if b < N:
            g[b - fi:b] = np.minimum(g[b - fi:b], np.linspace(0, 1, fi))
        else:
            g[b - fi:b] = 0
    return g


def silence(ranges, fade_out=0.015, fade_in=0.001):
    """真静音：淡出在区间起点之前做完，区间里全是 0，区间终点之后才淡入（不碰终点那一帧的起音）。"""
    g = np.ones(N)
    for f0, f1 in ranges:
        a, b = int(round(f0 * SPF)), min(N, int(round(f1 * SPF)))
        fo, fi = int(fade_out * SR), int(fade_in * SR)
        g[a - fo:a] = np.minimum(g[a - fo:a], np.linspace(1, 0, fo))
        g[a:b] = 0
        if b + fi <= N:
            g[b:b + fi] = np.minimum(g[b:b + fi], np.linspace(0, 1, fi))
    return g


def duck(events):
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
# 音效
# ════════════════════════════════════════════════════════════════════════


















































def build_sfx():
    fx = LoopBus()        # 普通音效
    held = LoopBus()      # 捅进去那一下：不受 241.6–245 抽空影响
    C = CUE
    PAN_CLOCK, PAN_BOTS, PAN_ITEMS = -0.35, 0.3, 0.25

    # ── D1 闹钟：铃声从 349.4 帧响过片尾，接回开头响到 17 帧硬停（环形总线自动接回片头）
    a, b = C["alarm_ring"]
    fx.add(alarm_ring((TOTAL_FRAMES - a + b) / FPS), a, 0.19, pan=PAN_CLOCK)
    fx.add(bloop("alarm_pop", 150, 560), C["alarm_pop"], 0.40, pan=PAN_CLOCK, send=0.05)
    fx.add(splash("alarm_pop_sp", 0.35), C["alarm_pop"], 0.18, pan=PAN_CLOCK)
    fx.add(smash(), C["smash"], 0.42, pan=PAN_CLOCK * 0.6, send=0.1)
    fx.add(splash("smash_sp", 0.9, spray_hi=2000.0, spray_g=0.45), C["smash"] + 0.3, 0.4, pan=PAN_CLOCK, send=0.12)
    fx.add(swish("sit_up"), C["sit_up"], 0.14, pan=-0.1)
    for k, fr in enumerate(C["bots_land"]):
        fx.add(tap_land(f"land{k}", (0.85, 1.0, 1.2)[k]), fr, 0.22, pan=PAN_BOTS + 0.15 * k, send=0.06)

    # ── D2 打地鼠
    fx.add(bloop("phone_pop", 170, 620), C["phone_pop"], 0.38, pan=PAN_ITEMS, send=0.06)
    fx.add(splash("phone_sp", 0.3), C["phone_pop"], 0.16, pan=PAN_ITEMS)
    segs = C["phone_buzz"]
    b0 = segs[0][0]
    fx.add(phone_buzz([((x - b0) / FPS, (y - b0) / FPS) for x, y in segs]), b0, 0.22, pan=PAN_ITEMS)
    stamps = list(C["stamp_a"]) + list(C["stamp_b"])
    for k, fr in enumerate(stamps):
        late = k >= len(C["stamp_a"])
        fx.add(stamp_pa(f"stamp{k}", weight=1.0, tok=(k - 2) * 0.7 if late else 0.0), fr, 0.36 if not late else 0.33 + 0.015 * (k - 2),
               pan=PAN_ITEMS * (0.4 + 0.3 * math.sin(k * 1.7)), send=0.08)
    fx.add(bloop("paper_pop", 200, 700), C["paper_pop"], 0.34, pan=PAN_ITEMS + 0.1, send=0.06)
    fx.add(splash("paper_sp", 0.3), C["paper_pop"], 0.14, pan=PAN_ITEMS + 0.1)
    for k, fr in enumerate(C["paper_pop2"]):
        fx.add(bloop(f"paper_pop2_{k}", (220, 185)[k], (760, 640)[k]), fr, 0.3, pan=(0.45, 0.05)[k], send=0.06)
    fx.add(bloop("camera_pop", 150, 540, 1.2), C["camera_pop"], 0.36, pan=0.5, send=0.06)
    fx.add(splash("camera_sp", 0.35), C["camera_pop"], 0.14, pan=0.5)
    a, b = C["slide_up"]
    fx.add(slide_whistle(secs(a, b)), a, 0.14, pan=0.2, send=0.1)

    # ── D3 本人扫码
    fx.add(surge(), C["sign_rise"], 0.3, pan=0.3, send=0.08)
    fx.add(boing("boing_s", 330.0, 0.7), C["bounce_small"], 0.34, pan=0.35, send=0.08)
    fx.add(boing("boing_m", 250.0, 0.85), C["bounce_mid"], 0.42, pan=0.3, send=0.08)
    a, b = C["fall_whistle"]
    fx.add(fall_whistle(secs(a, b)), a, 0.2, pan=0.3, send=0.06)
    fx.add(boing("boing_b", 160.0, 1.3), C["bounce_big"], 0.6, pan=0.3, send=0.1)
    fx.add(A.heavy_hit("boing_b_hit", f_hi=90.0, f_lo=45.0, sub_dec=8.0, punch=0.5, crack=0.3, sec=0.5),
           C["bounce_big"], 0.3, pan=0.3)
    for k, fr in enumerate(C["sit_down"]):
        fx.add(thud_soft(f"sit{k}", (62, 72, 84)[k]), fr, 0.42, pan=0.2 + 0.15 * k)
    for k, fr in enumerate(C["steps"]):
        fx.add(step_wet(k), fr, 0.42, pan=0.05 + 0.1 * k, send=0.02)
    fx.add(scan_beep(), C["scan_beep"], 0.26, pan=0.15)
    fx.add(gulp(), C["sign_sink"], 0.4, pan=0.3, send=0.04)
    fx.add(dun(), C["tilt_dun"], 0.3, pan=0.25, send=0.05)

    # ── D4 合体大怪
    a, b = C["suck"]
    fx.add(suck(secs(a, b)), a, 0.34, send=0.08)
    for k, fr in enumerate(C["clicks"]):
        fx.add(click_ka(k, heavy=(k == len(C["clicks"]) - 1)), fr, 0.3, pan=0.25 + 0.06 * k, send=0.08)
    fx.add(A.roar(0.85), C["roar"], 0.36, pan=0.35, send=0.15)
    fx.add(A.heavy_hit("day_roar_hit", f_hi=85.0, f_lo=36.0, sub_dec=4.0, punch=0.5, crack=0.2, sec=0.9),
           C["roar"], 0.42, pan=0.3, send=0.1)
    fx.add(splash("roar_wave", 1.0, 0.7), C["roar"] + 1, 0.22, pan=0.2)
    a, b = C["dash"]
    fx.add(A.dash_wind(secs(a, b)), a, 0.45, send=0.05)
    held.add(stab_hit(), C["stab"], 0.5, pan=0.2)
    boom = LoopBus()      # 七连爆单独一路：过一道软饱和让它更密更响；264 画面切走时尾巴压下去，让第一声「叮」干净
    blasts = C["blasts"]
    for k, fr in enumerate(blasts):
        pan = -0.1 + 0.7 * k / (len(blasts) - 1)
        boom.add(balance(A.blast(k, len(blasts)), pan), fr, 0.64, send=0.18)
    boom.add(A.blast_rumble(secs(blasts[0], blasts[-1])), blasts[0], 0.52, send=0.1)

    # ── D5 升级，倒头就睡
    for k, (fr, f) in enumerate(zip(C["dings"], (1318.5, 1568.0, 2093.0))):
        fx.add(ding(f, f"ding{k}"), fr, 0.26, pan=-0.45, send=0.12)
    fx.add(A.heavy_hit("levelup_hit", f_hi=120.0, f_lo=42.0, sub_dec=4.5, punch=0.6, crack=0.7), C["level_up"], 0.4,
           send=0.2)
    fx.add(A.crash("day_lvl_crash", 1.4, 3.2), C["level_up"], 0.13)
    fx.add(levelup_arp(), C["level_up"], 0.3, send=0.18)
    thud, sp = body_fall()
    fx.add(thud, C["hero_fall"], 0.42, pan=0.1)
    fx.add(sp, C["hero_fall"], 0.5, pan=0.1, send=0.1)
    for k, fr in enumerate(C["bots_fall"]):
        fx.add(splash(f"bot_fall{k}", (0.55, 0.45, 0.38)[k], attack=0.0015, spray_dec=22.0), fr, 0.34,
               pan=0.25 + 0.15 * k, send=0.06)
    for k, fr in enumerate(C["dream_stamps"]):
        fx.add(dream_stamp(k), fr, 0.22, pan=0.05)

    # ── D6 又一天
    fx.add(rip(), C["rip"], 0.36, send=0.06)

    ir = A.reverb_ir("day_night_room", 0.9, 1.2, lo=200, hi=6000, predelay=0.012)
    hush = silence([C["hush"]])
    stab_quiet = gate([C["stab_hush"]], fade_out=0.006)
    cut = int(round(C["dings"][0] * SPF)) - int(0.004 * SR)       # 七连爆尾巴：264 帧前 4 毫秒起，25 毫秒压到 −13 dB
    tail_curve = np.ones(N)
    m = int(0.025 * SR)
    tail_curve[cut:cut + m] = np.linspace(1, BOOM_TAIL, m)
    tail_curve[cut + m:] = BOOM_TAIL
    bm = boom.render(ir)
    c = BOOM_SAT * float(np.max(np.abs(bm)))
    bm = np.tanh(bm / c) * c * BOOM_GAIN                          # 软饱和：削掉尖峰、抬高密度（不是削波，后面还有限幅）
    return (fx.render(ir) * (hush * stab_quiet)[:, None] + held.render(ir) * hush[:, None]
            + bm * (hush * tail_curve)[:, None])


# ════════════════════════════════════════════════════════════════════════
# 配乐
# ════════════════════════════════════════════════════════════════════════
CHORDS = {  # 名称: (贝斯根音 MIDI, 中音区和弦 MIDI)
    "C": (36, (60, 64, 67)), "F": (41, (60, 65, 69)), "G": (43, (59, 62, 67)),
    "Cm": (36, (60, 63, 67)), "Ab": (32, (60, 63, 68)), "Bb": (34, (58, 62, 65)),
}


def chord_of(harmony, frame):
    name = harmony[0][1]
    for f0, nm in harmony:
        if frame >= f0:
            name = nm
    return CHORDS[name]




def build_music():
    K = A.kick(f0=150.0, f1=55.0, click=0.25, adec=12.0, name="kick_day")
    KH = A.kick()                       # D4 用重一点的
    CL, HC = A.clap(), A.hat()

    # ── D2：轻快、由慢到快（C → F → G → 贝斯一级级往上爬）
    d2 = LoopBus()
    beats = list(MUS["d2_beats"]) + [MUS["d2_end"]]
    harm = MUS["d2_harmony"]
    climb = MUS["d2_climb"]
    for i, b in enumerate(beats[:-1]):
        half = (beats[i + 1] - b) / 2
        root, tones = chord_of(harm, b)
        rolling = b in climb
        if rolling:
            root = climb[b]
        d2.add(K, b, 0.55 if i % 2 == 0 else 0.48)
        if i % 2 == 1 or rolling:
            d2.add(CL, b, 0.28 + (0.06 if rolling else 0.0), pan=0.05, send=0.12)
        d2.add(HC, b + half, 0.26, pan=0.25)
        if rolling:
            d2.add(HC, b, 0.14, pan=0.3)
        dur = round(min(half / FPS * 0.8, 0.18), 3)
        d2.add(A.bass(root, dur, 900.0), b, 0.30)
        d2.add(A.bass(root + 12, dur, 900.0), b + half, 0.22)
        up = 12 + (5 if rolling and b >= 116 else 0)
        d2.add(A.blip(tones[i % 3] + up), b, 0.15, pan=0.3, send=0.1)
        d2.add(A.blip(tones[(i + 1) % 3] + up), b + half, 0.12, pan=-0.3, send=0.1)

    # ── D3：很轻的铺底，168 前淡完
    bed = LoopBus()
    a, b = MUS["bed"]
    sec = secs(a, b)
    tt = T(sec)
    bed.add(A.pad((48, 55, 64), sec, 520, attack=0.12, release=0.05, name="day_bed")
            * np.clip((sec - tt) / 0.9, 0, 1)[:, None], a, 0.24, send=0.15)

    # ── D4：C 小调，每拍 9 帧；冲刺加花；241–245 抽空；245 带镲回来；264 停
    d4 = LoopBus()
    start, beat = MUS["d4_beat"]
    end = MUS["d4_end"]
    harm4 = MUS["d4_harmony"]
    eighth = beat / 2
    for j in range(int(round((end - start) / eighth))):
        fr = start + j * eighth
        root, tones = chord_of(harm4, fr)
        if j % 2 == 0:
            d4.add(KH, fr, 0.62)
        else:
            d4.add(HC, fr, 0.22, pan=0.25)
        d4.add(A.bass(root + (12 if j % 2 else 0), round(min(eighth / FPS * 0.85, 0.16), 3), 700.0), fr, 0.32)
    for fr in MUS["d4_snare"]:
        d4.add(CL, fr, 0.4, pan=0.05, send=0.15)
    for k, fr in enumerate(MUS["d4_fill"]):
        d4.add(CL, fr, 0.28 + 0.1 * k, pan=0.05, send=0.15)
    bounds = [f for f, _ in harm4] + [end]
    for f0, f1 in zip(bounds[:-1], bounds[1:]):
        root, tones = chord_of(harm4, f0)
        sec = secs(f0, f1)
        d4.add(A.pad((root + 12, root + 19), sec + 0.05, 700, attack=0.03, release=0.05, name=f"d4pad{f0}"), f0, 0.3,
               send=0.15)
    d4.add(A.crash("day_crash", 1.2, 2.8), MUS["d4_crash"], 0.12)

    # ── D5 / D6：LEVEL UP 下的 C 大调长和弦；「又一天」的长音
    tail = LoopBus()
    v = MUS["victory"]
    sec = 1.3
    tt = T(sec)
    tail.add(A.pad((60, 64, 67, 72), sec, 2800, 1200, attack=0.006, release=0.4, name="day_victory")
             * np.exp(-tt * 1.1)[:, None], v, 0.5, send=0.25)
    tail.add(A.bass(36, 0.9, 700.0), v, 0.32)
    tail.add(K, v, 0.5)
    a, b = MUS["long_tone"]
    tail.add(long_tone(secs(a, b)), a, 0.16, send=0.3)

    ir = A.reverb_ir("day_room_music", 1.0, 1.5, predelay=0.012)
    out = (d2.render(ir) * gate([(MUS["d2_end"], TOTAL_FRAMES)])[:, None]
           + bed.render(ir)
           + d4.render(ir) * gate([(CUE["stab"], CUE["blasts"][0]), (end, TOTAL_FRAMES)], fade_out=0.006)[:, None]
           + tail.render(ir))
    return out * silence([CUE["hush"]])[:, None]


# ════════════════════════════════════════════════════════════════════════
# 母带：响度归一 + 环形前瞻限幅（片尾接片头，限幅器也按环形算）+ 16 位
# ════════════════════════════════════════════════════════════════════════
def limit_loop(x, ceiling_db):
    P = int(0.25 * SR)
    xp = np.concatenate([x[-P:], x, x[:P]])
    return A.limiter(xp, ceiling_db)[P:P + N]


def master(x, label):
    gain_db = TARGET_LUFS - A.integrated_lufs(x)
    ceiling = CEILING_DBTP
    for _ in range(12):
        y = limit_loop(x * 10 ** (gain_db / 20), ceiling)
        lufs = A.integrated_lufs(y)
        tp = 20 * math.log10(A.true_peak(y))
        if tp > CEILING_DBTP + 0.05:
            ceiling -= tp - CEILING_DBTP + 0.05
            continue
        if abs(lufs - TARGET_LUFS) < 0.05:
            break
        gain_db += TARGET_LUFS - lufs
    print(f"  {label}: 增益 {gain_db:+.2f} dB，响度 {lufs:.2f} LUFS（近似 BS.1770），真峰值 {tp:.2f} dBTP")
    return y


def generate():
    OUT.mkdir(parents=True, exist_ok=True)
    print("合成配乐 …")
    music = build_music()
    print("合成音效 …")
    sfx = build_sfx()
    C = CUE
    dk = duck([*[(f, 0.2, 0.1) for f in list(C["stamp_a"]) + list(C["stamp_b"])],
               (C["slide_up"][0], 0.15, 0.3), (C["roar"], 0.45, 0.35), (C["dash"][0], 0.2, 0.2),
               (C["blasts"][0], 0.6, 0.5), (C["dings"][0], 0.2, 0.2), (C["level_up"], 0.35, 0.3)])
    score = music * (dk * MUSIC_IN_SCORE)[:, None] + sfx
    print(f"母带（目标 {TARGET_LUFS} LUFS，真峰值 ≤ {CEILING_DBTP} dBTP）…")
    for name, x in (("score", score), ("sfx", sfx), ("music", music)):
        y = master(x, name)
        assert len(y) == N
        wavfile.write(OUT / f"{name}.wav", SR, A.to_int16(y))
    print(f"已写入 {OUT}/score.wav、sfx.wav、music.wav（各 {N} 个采样点 = {N / SR:.4f} 秒 = {TOTAL_FRAMES} 帧）")


# ════════════════════════════════════════════════════════════════════════
# 自检：时长 / 峰值 / 响度 / 静音段 / 最响段 / 首尾接缝 / 卡点 / 图
# ════════════════════════════════════════════════════════════════════════






def cue_list():
    """（名称, 帧, 频带低, 频带高, 核对用的分轨, 方式）方式：onset 起音 / offset 戛然而止 / tight 紧挨着的连串起音。"""
    C, M = CUE, MUS
    c = [("D1 闹钟铃声戛然而止", C["alarm_ring"][1], 8000, 12000, "sfx", "offset"),
         ("D1 一杖砸下·闷响", C["smash"], 30, 200, "sfx", "onset"),
         ("D1 弹坐起来·嗖", C["sit_up"], 700, 3000, "sfx", "onset"),
         ("D1 三只小机器人落地", C["bots_land"][0], 900, 3500, "sfx", "onset"),
         ("D2 音乐进", M["d2_beats"][0], 30, 150, "music", "onset"),
         ("D2 手机冒出·噗", C["phone_pop"], 150, 900, "sfx", "onset"),
         ("D2 手机震动停（被盖章）", C["phone_buzz"][-1][1], 322, 350, "sfx", "offset")]
    for k, fr in enumerate(list(C["stamp_a"]) + list(C["stamp_b"])):
        c.append((f"D2 盖章·啪{k + 1}", fr, 3000, 10000, "sfx", "onset"))
    c += [("D2 稿纸冒出", C["paper_pop"], 150, 900, "sfx", "onset"),
          ("D2 又冒两摞", C["paper_pop2"][0], 150, 900, "sfx", "onset"),
          ("D2 摄像机冒出", C["camera_pop"], 150, 900, "sfx", "onset"),
          ("D2 上滑音起", C["slide_up"][0], 330, 480, "sfx", "onset"),
          ("D2 上滑音止", C["slide_up"][1], 1000, 1800, "sfx", "offset"),
          ("D3 音乐抽空", M["d2_end"], 30, 110, "music", "offset"),
          ("D3 二维码牌升起", C["sign_rise"], 2000, 6000, "sfx", "onset"),
          ("D3 小号弹回·嘣", C["bounce_small"], 150, 700, "sfx", "onset"),
          ("D3 中号弹回·嘣", C["bounce_mid"], 150, 700, "sfx", "onset"),
          ("D3 下坠哨音", C["fall_whistle"][0], 1500, 2100, "sfx", "onset"),
          ("D3 大号砸中·嘣", C["bounce_big"], 30, 400, "sfx", "onset")]
    c += [("D3 三只坐地", C["sit_down"][0], 40, 300, "sfx", "onset")]
    c += [(f"D3 脚步{k + 1}", fr, 40, 300, "sfx", "onset") for k, fr in enumerate(C["steps"])]
    c += [("D3 扫码·滴", C["scan_beep"], 1950, 2050, "sfx", "onset"),
          ("D3 牌子沉水·咕嘟", C["sign_sink"], 100, 350, "sfx", "onset"),
          ("D3 歪头·噔", C["tilt_dun"], 380, 460, "sfx", "onset"),
          ("D4 吸到一起·吸气声", C["suck"][0], 800, 4000, "sfx", "onset")]
    c += [(f"D4 接上·咔{k + 1}", fr, 3500, 7000, "sfx", "tight") for k, fr in enumerate(C["clicks"])]
    c += [("D4 节拍进", M["d4_beat"][0], 30, 150, "music", "onset"),
          ("D4 长虫一吼", C["roar"], 25, 150, "sfx", "onset"),
          ("D4 冲刺风声", C["dash"][0], 800, 4000, "sfx", "onset"),
          ("D4 一杖捅进去", C["stab"], 25, 12000, "sfx", "onset")]
    c += [(f"D4 第{k + 1}爆", fr, 6000, 16000, "sfx", "tight") for k, fr in enumerate(C["blasts"])]
    c += [(f"D5 叮{k + 1}", fr, f * 0.985, f * 1.015, "sfx", "onset")
          for k, (fr, f) in enumerate(zip(C["dings"], (1318.5, 1568.0, 2093.0)))]
    c += [("D5 LEVEL UP 重音", C["level_up"], 25, 250, "sfx", "onset"),
          ("D5 LEVEL UP 琶音首音", C["level_up"], 505, 540, "sfx", "onset"),
          ("D5 他倒下·水声", C["hero_fall"], 300, 5000, "sfx", "onset")]
    c += [(f"D5 小机器人倒下{k + 1}", fr, 800, 5000, "sfx", "onset") for k, fr in enumerate(C["bots_fall"])]
    c += [(f"D5 梦里盖章{k + 1}", fr, 300, 2000, "sfx", "onset") for k, fr in enumerate(C["dream_stamps"])]
    c += [("D6 撕日历·唰", C["rip"], 1500, 8000, "sfx", "onset"),
          ("D6 长音起", M["long_tone"][0], 500, 545, "music", "onset"),
          ("D6 闹钟冒出·噗", C["alarm_pop"], 130, 700, "sfx", "onset"),
          ("D6 铃声响起", C["alarm_ring"][0], 2330, 2370, "sfx", "onset")]
    return c


def frame_rms_db(x):
    return 20 * np.log10(np.sqrt((x[:N] ** 2).reshape(TOTAL_FRAMES, SPF, 2).mean(axis=(1, 2))) + 1e-12)


def seg_momentary_max(starts, ml, a, b):
    """窗口（400 毫秒）整个落在 [a, b) 帧里的瞬时响度最大值。"""
    s = starts / SPF
    sel = (s >= a) & (s + 0.4 * FPS <= b)
    return float(ml[sel].max()) if sel.any() else float("nan")


def draw_pictures(score_path):
    W, H = TOTAL_FRAMES * 4, 600            # 每帧 4 像素，x = 帧号 × 4
    cue_frames = sorted({round(fr, 1) for _, fr, *_ in cue_list()})
    lines = [f"drawbox=x={int(f * 4)}:y=0:w=1:h={H}:color=0x808080@0.9:t=fill" for f in SHOTS.values()]
    lines += [f"drawbox=x={int(round(f * 4))}:y=0:w=1:h=24:color=red@0.9:t=fill" for f in cue_frames]
    a, b = CUE["hush"]
    lines += [f"drawbox=x={a * 4}:y={H - 10}:w={(b - a) * 4}:h=10:color=0x00ffff@0.7:t=fill",
              f"drawbox=x={CUE['blasts'][0] * 4}:y={H - 10}:w={(CUE['blasts'][-1] + 1 - CUE['blasts'][0]) * 4}:h=10:"
              f"color=yellow@0.8:t=fill"]
    marks = ",".join(lines)
    ff = ffmpeg_bin("ffmpeg")
    jobs = [("spectrum.png", f"[0:a]showspectrumpic=s={W}x{H}:legend=0:mode=combined:color=intensity:scale=log:"
                             f"fscale=log,format=rgb24,{marks}[v]"),
            ("waveform.png", f"color=c=0x12161c:s={W}x{H}[bg];[0:a]showwavespic=s={W}x{H}:split_channels=1:"
                             f"colors=0x5fc4ff|0x7be0a8:scale=lin[w];[bg][w]overlay=format=auto,format=rgb24,{marks}[v]")]
    for name, graph in jobs:
        subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(score_path), "-filter_complex",
                        graph, "-map", "[v]", "-frames:v", "1", str(OUT / name)], check=True, timeout=300)
        print(f"  图：{OUT / name}")

    # 接缝图：把片尾 340–379 帧和片头 0–39 帧拼在一起看（循环播放时就是这样连着的）
    sr, raw = wavfile.read(score_path)
    z0, z1, px = 340, 40, 16
    roll = np.concatenate([raw[z0 * SPF:], raw[:z1 * SPF]])
    Wz = (TOTAL_FRAMES - z0 + z1) * px
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "seam.wav"
        wavfile.write(tmp, sr, roll)
        zm = ",".join(f"drawbox=x={int(round(x * px))}:y=0:w={3 if x == TOTAL_FRAMES - z0 else 1}:h=600:"
                      f"color={'white' if x == TOTAL_FRAMES - z0 else 'red'}@0.8:t=fill"
                      for x in (CUE["alarm_pop"] - z0, CUE["alarm_ring"][0] - z0, TOTAL_FRAMES - z0,
                                TOTAL_FRAMES - z0 + CUE["smash"], TOTAL_FRAMES - z0 + CUE["sit_up"],
                                TOTAL_FRAMES - z0 + 26, TOTAL_FRAMES - z0 + MUS["d2_beats"][0]))
        graph = (f"[0:a]asplit[a1][a2];[a1]showspectrumpic=s={Wz}x300:legend=0:mode=combined:color=intensity:"
                 f"scale=log:fscale=log,format=rgb24[s];color=c=0x12161c:s={Wz}x300[bg];[a2]showwavespic=s={Wz}x300:"
                 f"split_channels=1:colors=0x5fc4ff|0x7be0a8:scale=lin[w];[bg][w]overlay=format=auto,format=rgb24[wv];"
                 f"[s][wv]vstack,{zm}[v]")
        subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(tmp), "-filter_complex", graph,
                        "-map", "[v]", "-frames:v", "1", str(OUT / "seam.png")], check=True, timeout=300)
    print(f"  图：{OUT / 'seam.png'}（片尾 340–379 帧 + 片头 0–39 帧，白线 = 循环接缝）")


def check():
    files = {k: OUT / f"{k}.wav" for k in ("score", "sfx", "music")}
    data = {}
    print("一、时长 / 峰值 / 响度")
    print("  文件 | 采样点 | 帧数 | 时长(秒) | 采样峰值 dBFS | 削波点数 | 响度 LUFS（ffmpeg loudnorm）| 真峰值 dBTP（loudnorm）")
    for k, p in files.items():
        sr, raw = wavfile.read(p)
        x = raw.astype(np.float64) / 32768.0
        data[k] = x
        clipped = int(np.sum(np.abs(raw.astype(np.int32)) >= 32767))
        li, ltp = loudnorm(p)
        print(f"  {k}.wav | {len(x)} | {len(x) / SPF:g} | {len(x) / sr:.6f} | {20 * math.log10(np.max(np.abs(x))):.2f} | "
              f"{clipped} | {li:.1f} | {ltp:.2f}   （{sr} Hz，{raw.shape[1]} 声道，{raw.dtype}）")

    x = data["score"]
    print("二、安静段（score.wav）")
    for name, (a, b), src in (("完全安静 172–184 帧", CUE["hush"], "score"),
                              ("捅进去后几乎静音 242.3–245 帧（重击本身占 241–242.2）", (242.3, 245), "score"),
                              ("第二步之后、「滴」之前 192–194 帧", (192, 194), "score"),
                              ("「滴」之后、沉水之前 198–199 帧", (198, 199), "score"),
                              ("「又一天」331–346 帧，只看音效分轨（应该只剩长音，音效几乎没有）", (331, 346), "sfx"),
                              ("「又一天」331–346 帧，混音（只有长音）", (331, 346), "score")):
        seg = data[src][int(a * SPF):int(b * SPF)]
        rms = np.sqrt(np.mean(seg ** 2))
        pk = np.max(np.abs(seg))
        print(f"  {name}：RMS {20 * math.log10(rms + 1e-12):.1f} dBFS，峰值 {20 * math.log10(pk + 1e-12):.1f} dBFS"
              f"{'（全是 0，数字静音）' if pk == 0 else ''}")

    print("三、最响段（score.wav，瞬时响度 = 400 毫秒窗）")
    starts, ml = A.momentary_lufs(x)
    i = int(np.argmax(ml))
    print(f"  全片瞬时响度最大 {ml[i]:.1f} LUFS，窗口 {starts[i] / SPF:.1f}–{(starts[i] + 0.4 * SR) / SPF:.1f} 帧")
    segs = (("开头闹钟 0–17", (0, 17)), ("片尾闹钟 349–380", (349, 380)), ("D2 盖章段 36–127", (36, 127)),
            ("D3 弹回 140–172", (140, 172)), ("D4 吼 + 冲刺 206–241", (206, 241)), ("七连爆 245–264", (245, 264)),
            ("LEVEL UP 264–290", (264, 290)), ("倒下 290–322", (290, 322)), ("撕纸 + 长音 322–349", (322, 349)))
    fr = frame_rms_db(x)
    for name, (a, b) in segs:
        print(f"  {name}：瞬时响度最大 {seg_momentary_max(starts, ml, a, b):.1f} LUFS，单帧 RMS 最大 {fr[a:b].max():.1f} dBFS")
    top = np.argsort(fr)[::-1][:5]
    print("  单帧 RMS 最大的 5 帧：" + "、".join(f"第{t}帧 {fr[t]:.1f} dBFS" for t in sorted(top)))

    print("四、首尾接缝（循环播放时第 379 帧接回第 0 帧）")
    d_seam = np.abs(x[0] - x[-1]).max()
    dif = np.abs(np.diff(x[349 * SPF:], axis=0)).max(axis=1)
    print(f"  接缝处相邻两个采样点之差 {d_seam:.4f}；片尾闹钟段相邻采样点之差：中位数 {np.median(dif):.4f}，"
          f"99% 分位 {np.percentile(dif, 99):.4f}（接缝差不超过这个就听不出断）")
    pw, hop = A.band_db(x, 2000, 3000)
    per = SPF // hop
    band = 10 * np.log10(pw[:len(pw) // per * per].reshape(-1, per).mean(axis=1) + 1e-20)
    print(f"  铃声频带（2–3 kHz）逐帧能量：片尾 375–379 帧 {', '.join(f'{v:.1f}' for v in band[375:380])} dB | "
          f"片头 0–4 帧 {', '.join(f'{v:.1f}' for v in band[0:5])} dB | 17–21 帧（砸下后）"
          f"{', '.join(f'{v:.1f}' for v in band[17:22])} dB")

    print("五、卡点核对（容差 ±2 帧；起音 = 该频带后 10 ms 比前 40 ms 能量突增 ≥ 6 dB、离卡点最近的一个；"
          "紧挨着的连串 = 搜 ±0.8 帧、前窗 25 ms；戛然而止 = 该频带第一次掉到之前 6 dB 以下、并且整整 1 帧没回来的时刻，"
          "且卡点后 1–2 帧比之前低 ≥ 12 dB）")
    print("  卡点 | 应在第几帧 | 分轨实测 | score 实测 | 偏差（帧） | 结论")
    cache = {}
    ok_all = True
    rows = []
    for name, frm, lo, hi, stem, mode in cue_list():
        res = []
        for src in (stem, "score"):
            key = (src, round(lo, 1), round(hi, 1))
            if key not in cache:
                cache[key] = A.band_db(data[src], lo, hi)
            pw, hop = cache[key]
            if mode == "offset":
                g, v = offset_near(pw, hop, frm)
                res.append((g, v, v >= 12 or src != stem))     # 戛然而止只按分轨判（混音里有别的声音垫着）
            elif mode == "tight":
                g, v, _ = A.onset_near(pw, hop, frm, radius=0.8, pre_ms=25, post_ms=5)
                res.append((g, v, g is not None and v >= 6))
            else:
                g, v, _ = A.onset_near(pw, hop, frm)
                res.append((g, v, g is not None and v >= 6))
        judged = res[:1] if mode == "offset" else res
        ok = all(g is not None and abs(g - frm) <= 2.0 and good for g, v, good in judged)
        ok_all &= ok
        cells = []
        for (g, v, _), src in zip(res, (stem, "score")):
            if g is None:
                cells.append(f"{src} 未检测到")
            else:
                sign = "−" if mode == "offset" else "+"
                cells.append(f"{src} {g:.1f}（{sign}{v:.0f} dB）")
        dev = res[0][0] - frm if res[0][0] is not None else float("nan")
        rows.append((name, frm, dev, ok))
        print(f"  {name} | {frm:g} | {cells[0]} | {cells[1]} | {dev:+.1f} | {'通过' if ok else '未通过'}")
    print(f"  卡点总结论：{'全部通过' if ok_all else '有未通过项'}（共 {len(rows)} 项）")
    print("六、图")
    draw_pictures(files["score"])
    return ok_all


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="只核对已生成的 wav，并出频谱图 / 波形图 / 接缝图")
    args = ap.parse_args()
    if args.check:
        check()
    else:
        generate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
