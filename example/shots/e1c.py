"""E1C（第 1 段 · 他蹿起来盖章、「妥」飞进任务栏、气泡沉下去；段内第 90–135 帧）。世界时间线全在 shots/e1_world.py，这里只放机位。
机位：拉开的中景：气泡、他、三根天线和左上任务栏都在画面里（印飞的 7 帧必须在同一个镜头里）；他蹿起来时镜头跟着往上仰。"""
import numpy as np
from shots import e1_world as W
from shots import common as C

SEG = '1'
OFF = 90
FRAMES = 46
G0 = C.START[SEG] + OFF


def CAM(g):
    """全片帧 g → (eye, target, lens)。"""
    u = C.ramp(g, G0, G0 + FRAMES - 1, 'lin')
    eye = np.array((0.20 + 0.10 * u, -5.30 + 0.20 * u, 1.75))
    # 镜头跟着他往上仰：起跳前对着气泡和他，盖章那几帧仰到半空，落回来以后放下来
    tz = C.keys(g, [(W.HOP, 1.00), (W.STAMP - 2, 1.80), (W.STAMP + 4, 1.80), (W.STRIKE.f_land, 1.00)])
    tx = C.keys(g, [(W.HOP, -0.05), (W.STAMP, -0.30), (W.STRIKE.f_land, 0.10)])
    return eye, np.array((tx, 0.30, tz)), 26.0


def build(ctx):
    return W.build(ctx, CAM, OFF, FRAMES)


def draw(ctx, f, P, cv):
    return W.draw(ctx, f, P, cv)
