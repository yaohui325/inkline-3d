"""E1A（第 1 段 · 时间牌、打哈欠、气泡砸下来、徽章冒出来；段内第 0–45 帧）。世界时间线全在 shots/e1_world.py，这里只放机位。
机位：正前方中景、略俯，慢慢往前推一点：先对着他和三只，虚线圈出来以后往左摇；他在画面右中，三只在他身后，气泡砸在画面左中。"""
import numpy as np
from shots import e1_world as W
from shots import common as C

SEG = '1'
OFF = 0
FRAMES = 46
G0 = C.START[SEG] + OFF


def CAM(g):
    """全片帧 g → (eye, target, lens)。"""
    u = C.ramp(g, G0, G0 + FRAMES - 1, 'lin')
    pan = C.ramp(g, W.RING - 4, W.LAND, 'io')           # 先对着他和三只，虚线圈出来以后往左摇，把落点让进画面
    eye = np.array((W.CAM_MAIN_EYE[0] + 0.40 * (1 - pan), W.CAM_MAIN_EYE[1] + 0.40 * u, 1.45 - 0.05 * u))
    tgt = np.array((0.15 + 0.50 * (1 - pan), 0.40, 0.78))
    return eye, tgt, 26.0


def build(ctx):
    return W.build(ctx, CAM, OFF, FRAMES)


def draw(ctx, f, P, cv):
    return W.draw(ctx, f, P, cv)
