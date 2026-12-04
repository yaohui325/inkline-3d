"""特效演示镜头（96 帧）：只用来验证 fx.py，不进正片。

  第 2–8 帧   一把刀挥过去，带拖尾
  第 6 帧     斩击弧光劈在大盒子上：迸火花、冲击集中线、冲击帧（黑白反转）、地面冲击环、抖动
  第 16–28 帧 镜头拉远（带平行速度线）
  第 30 帧起  沿 +X 七连爆（每次晚 1.7 帧、往后挪 9.2 米）
  第 57 帧起  聚气，第 70 帧升级光柱 + 地面光环

环境变量 FX_CAM=side 换成照分镜 S10 摆的侧面大全景（只出静帧用）：相机在 −Y 看 +Y，
第 6 帧起七连爆，每次晚 1.7 帧、往后挪 3.2 米，残骸 debris_speed=0.8（第 50 帧前落完）。
FX_REFLECT=0.5 再打开火球的水面倒影（S10 在水面上，倒影要开）。
"""
import os
import numpy as np
import geom as G
from pack import Pack
import comp
import ids
from fx import FXSet

FRAMES = 96
CAM = os.environ.get('FX_CAM', 'demo')
REFLECT = float(os.environ.get('FX_REFLECT', '0'))

BOX_C = np.array([0.0, 0.0, 1.1])
NEAR = (np.array([-3.4, -6.0, 1.9]), np.array([0.3, 0.0, 1.25]), 30.0)
FAR = (np.array([-6.0, -22.0, 4.2]), np.array([18.0, -1.0, 3.2]), 24.0)
PILLAR = np.array([1.5, -8.5, 0.0])
SIDE = (np.array([21.6, -46.0, 3.2]), np.array([21.6, 0.0, 4.2]), 26.0)


def _cam(f):
    if CAM == 'side':
        return SIDE
    s = float(G.smooth((f - 16) / 12.0))
    eye = G.lerp(NEAR[0], FAR[0], s)
    tgt = G.lerp(NEAR[1], FAR[1], s)
    lens = G.lerp(NEAR[2], FAR[2], s)
    return eye, tgt, lens


def _slash_frame():
    """斩击弧所在的平面：朝着近景镜头。"""
    eye, tgt, _ = NEAR
    fwd = G.norm(tgt - eye)
    right = G.norm(np.cross(fwd, (0, 0, 1)))
    up = np.cross(right, fwd)
    tc = -fwd
    center = BOX_C + tc * 1.15 - right * 0.2 - up * 0.35
    e1 = G.norm(-right * 0.8 + up * 0.6)
    return center, tc, e1, right, up


def build(ctx):
    F = FRAMES
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=F)
    ids.apply_base(pk)
    pk.style(1, name='地面', fill='floor', outline=0, crease=0)       # 不让上墨在远处地面画出一道假地平线
    pk.style(90, name='大盒子', fill='tone', hatch=32)
    pk.style(91, name='演示刀', fill='white', outline=1.2)
    pk.add('floor', G.plane(300, 300), id=1)
    pk.add('box', G.box(2.2, 2.2, 2.2), id=90)
    pk.add('blade', G.box(0.05, 0.16, 1.4, center=(0, 0, 0.7)), id=91)
    pk.sun('key')

    fx = FXSet(seed=7, reflect=REFLECT)
    blade = {}
    if CAM == 'side':
        fx.chain_blast(6, start=(12.0, 0.0, 0.0), step=(3.2, 0, 0), debris_speed=0.8)
    else:
        center, axis, e1, right, up = _slash_frame()
        e2 = np.cross(G.norm(axis), e1)
        R, ARC = 1.45, -165.0

        def arc_dir(deg):
            a = np.radians(deg)
            return np.cos(a) * e1 + np.sin(a) * e2

        # 刀：第 2–8 帧沿弧挥过去（刀身沿半径方向），拖尾跟着
        tips, roots = [], []
        for f in range(0, 13):
            u = float(G.smooth((f - 2) / 6.0))
            ang = 25.0 + (ARC - 40.0) * u
            d = arc_dir(ang)
            tip, root = center + d * (R + 0.15), center + d * (R - 1.25)
            tips.append(tip)
            roots.append(root)
            blade[f] = G.frame(root, tip - root, axis)
        fx.trail(0, tips, roots, length=5, width=0.55)
        fx.slash(4.5, center, axis, e1, radius=R, arc=ARC, width=0.32, sweep=3.0, fade=6.0, ghosts=2)
        hit = center + arc_dir(ARC * 0.42) * R
        fx.hit(6, hit, dir=G.norm(axis + up * 0.6 + right * 0.3), scale=1.0, invert=2, lines=6)

        fx.lines(17, 27, 'parallel', angle=12, n=110, width=1.0, power=0.9)
        fx.chain_blast(30, start=(4.0, 0.5, 0.0))
        fx.charge(57, PILLAR + (0, 0, 1.0), radius=3.2, dur=12, width=1.5)
        fx.pillar(70, PILLAR, radius=0.75, height=40, life=26)

    fx.add_to(pk)
    for f in range(F):
        pk.xf(f, 'floor', np.eye(4))
        if CAM != 'side':
            pk.xf(f, 'box', G.T(BOX_C))
        if f in blade:
            pk.xf(f, 'blade', blade[f])
        fx.place(pk, f)
        pk.sun_at(f, 'key', G.norm((-0.5, -0.6, 0.62)), 0.85)
        eye, tgt, lens = _cam(f)
        sh = fx.shake(f)
        pk.cam(f, G.look_at(eye + sh, tgt + sh), lens)
    pk.extra['fx'] = fx.dump()
    return pk


def draw(ctx, f, P, cv):
    comp.floor_grid(cv, floor_id=1, extent=70)
    fx = FXSet.load(ctx.extra['fx'])
    fx.draw(cv, f)
    c = fx.cfg(f)
    c['grain'] = 0.03
    return c
