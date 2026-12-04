"""E1B（第 1 段 · 三只冲过去顶气泡，被压进水里只剩天线；段内第 46–89 帧）。世界时间线全在 shots/e1_world.py，这里只放机位。
机位：低一点、近一点，正前方：气泡在画面左边，三只从画面右边、他身后冲出来，冲到气泡前面排成一排；他在画面右边。"""
import numpy as np
from shots import e1_world as W
from shots import common as C

SEG = '1'
OFF = 46
FRAMES = 44
G0 = C.START[SEG] + OFF


def CAM(g):
    """全片帧 g → (eye, target, lens)。"""
    u = C.ramp(g, G0, G0 + FRAMES - 1, 'io')
    eye = np.array((-0.10 - 0.10 * u, -3.75 + 0.15 * u, 1.05))
    tgt = np.array((0.05 - 0.15 * u, 0.20, 0.55))
    return eye, tgt, 24.0


def build(ctx):
    return W.build(ctx, CAM, OFF, FRAMES)


def draw(ctx, f, P, cv):
    return W.draw(ctx, f, P, cv)
