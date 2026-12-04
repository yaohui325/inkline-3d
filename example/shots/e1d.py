"""E1D（第 1 段 · 第二个气泡的影子罩下来、他抬头、第二个「在吗」压下来、硬切；段内第 136–198 帧）。
世界时间线全在 shots/e1_world.py，这里只放机位。
机位：他的全身中景、略俯，慢慢往前推：看得见他脚下一大片水面（气泡形的影子）和左边探出脑袋的三只；
他抬头那一下往前一推看清他的反应；第二个气泡压下来时往后拉、往上抬，把气泡、他和三只一起框进来，压到位以后停住。"""
import numpy as np
from shots import e1_world as W
from shots import common as C

SEG = '1'
OFF = 136
FRAMES = 63
G0 = C.START[SEG] + OFF

REACT_EYE, REACT_TGT = (1.70, -3.00, 1.30), (0.95, -0.40, 1.10)   # 抬头：往前一推、机位压低到平视，看得出他在往上看（俯拍会读成看镜头）
END_EYE, END_TGT = (1.90, -4.80, 1.60), (0.35, -0.30, 1.36)       # 压到位：放宽、平视，气泡整个在上半截、他在右、三只在左下
LENS, END_LENS = 28.0, 24.0                                       # 结尾换广一点的镜头：「在吗」字高约 120 像素（1080p，要 ≥ 90）


def CAM(g):
    """全片帧 g → (eye, target, lens)。"""
    u = C.ramp(g, G0, W.LOOK_UP, 'io')                    # 抬头之前：慢慢往前推，看得见整块影子
    eye = np.array((1.95 - 0.10 * u, -3.90 + 0.40 * u, 2.20 - 0.10 * u))
    tgt = np.array((0.80, -0.35, 0.60))
    p = C.ramp(g, W.LOOK_UP, W.LOOK_UP + 5, 'out')         # 抬头那一下：往前一推
    eye = eye + (np.array(REACT_EYE) - eye) * p
    tgt = tgt + (np.array(REACT_TGT) - tgt) * p
    q = C.ramp(g, W.SECOND - 4, W.SECOND + 6, 'io')        # 第二个气泡压下来（前 4 帧就开始）：往后拉、往上抬，赶在它进画之前拉开
    eye = eye + (np.array(END_EYE) - eye) * q
    tgt = tgt + (np.array(END_TGT) - tgt) * q
    c = C.ramp(g, W.LAND2, G0 + FRAMES - 1)                # 压到位以后还在往前蹭一点，到硬切都不停
    eye = eye + (tgt - eye) * 0.03 * c
    return eye, tgt, LENS + (END_LENS - LENS) * q


def build(ctx):
    return W.build(ctx, CAM, OFF, FRAMES)


def draw(ctx, f, P, cv):
    return W.draw(ctx, f, P, cv)
