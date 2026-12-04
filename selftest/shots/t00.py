"""测试镜头：定格冲刺姿势 + 披风 + 一只怪，镜头缓慢横移。只用来验证管线，不进正片。"""
import numpy as np
import geom as G
from pack import Pack
import comp

FRAMES = 24

def build(ctx):
    F = FRAMES
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=F)
    pk.style(1, name='地面', fill='floor', outline=0)
    pk.style(2, name='皮肤', fill='tone', hatch=30)
    pk.style(3, name='大衣', fill='black', hatch=50)
    pk.style(5, name='披风', fill='accent', hatch=64)
    pk.style(6, name='帽子', fill='tone', hatch=20)
    pk.style(7, name='武器', fill='white')
    pk.style(8, name='怪物', fill='tone', hatch=120, t_lit=0.62, t_mid=0.34, t_dark=0.14)
    pk.style(9, name='碎块', fill='tone', hatch=10)
    parts = []
    def seg(name, p0, p1, r0, r1, id):
        p0, p1 = np.array(p0, float), np.array(p1, float)
        pk.add(name, G.capsule(np.linalg.norm(p1 - p0), r0, r1), id=id)
        parts.append((name, G.frame(p0, p1 - p0)))
    def put(name, mesh, id, M, **kw):
        pk.add(name, mesh, id=id, **kw)
        parts.append((name, M))
    put('floor', G.plane(80, 80), 1, np.eye(4))
    head = np.array((.20, 0, 1.66))
    seg('torso', (0, 0, .92), (.10, 0, 1.36), .13, .16, 3); seg('neck', (.10, 0, 1.36), (.15, 0, 1.52), .06, .05, 2)
    put('head', G.sphere(.115), 2, G.T(head))
    seg('r_thigh', (0, -.10, .90), (.38, -.14, .55), .085, .065, 3); seg('r_shin', (.38, -.14, .55), (.50, -.14, .10), .06, .045, 3)
    seg('l_thigh', (0, .10, .90), (-.36, .12, .52), .085, .065, 3); seg('l_shin', (-.36, .12, .52), (-.82, .14, .12), .06, .045, 3)
    seg('r_uarm', (.12, -.20, 1.42), (.42, -.30, 1.38), .055, .045, 3); seg('r_farm', (.42, -.30, 1.38), (.72, -.22, 1.42), .045, .038, 3)
    seg('l_uarm', (.12, .20, 1.42), (-.10, .36, 1.25), .055, .045, 3); seg('l_farm', (-.10, .36, 1.25), (-.28, .40, 1.38), .045, .038, 3)
    put('hat', G.lathe([(0.27, 0.0), (0.26, 0.015), (0.12, 0.03), (0.115, 0.12), (0.0, 0.13)], 24), 6, G.T(head + (0, 0, .085)) @ G.R('Y', 14))
    hand = np.array((.74, -.22, 1.42)); aim = G.norm((1, .1, .22))
    put('blade', G.box(.012, .09, 1.5, center=(0, 0, .75)), 7, G.frame(hand, aim, (0, 0, 1)) @ G.T((0, 0, -.18)))
    mon_c = np.array((2.7, .25, 1.0))
    put('mon', G.icosphere_lumpy(.95, seed=3, amp=.22, seg=28, rings=16), 8, G.T(mon_c))
    rng = np.random.default_rng(2)
    for i in range(9):
        d = G.norm(rng.normal(size=3) + (0, 0, .5))
        pk.add('spk%d' % i, G.cone(.16, .65, 10), id=8, mesh_key='spike'); parts.append(('spk%d' % i, G.frame(mon_c + d * .8, d)))
    pk.add('eye', G.sphere(.17), id=0, glow=True)
    nu, nv = 14, 14
    UU, VV = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(0, 1, nv))
    pk.add('cloak', G.mesh(np.zeros((nu * nv, 3)), G.grid_faces(nu, nv)), id=5, dyn=True)
    pk.sun('key'); pk.point('rim')
    tips = []
    for f in range(F):
        t = f / (F - 1)
        for name, M in parts:
            pk.xf(f, name, M)
        ph = t * 6.28
        X = 0.08 - 1.25 * VV - 0.10 * np.sin(VV * 5 + UU * 2.0 - ph)
        Y = UU * (0.22 + 0.30 * VV) + 0.08 * np.sin(VV * 7 + 1.0 - ph) * VV
        Z = 1.46 - 0.35 * VV ** 1.4 + 0.10 * np.sin(VV * 6.0 + UU * 3.0 - ph * 2) * VV + 0.05 * np.cos(UU * 4)
        pk.dyn(f, 'cloak', np.stack([X, Y, Z], axis=-1).reshape(-1, 3))
        pk.xf(f, 'eye', G.T(mon_c + (-.78, -.38, .18))); pk.glow(f, 'eye', comp.ACCENT, 4.0 + 3.0 * np.sin(ph * 2))
        pk.sun_at(f, 'key', G.norm((-.75, -.35, .55)), 0.9)
        pk.point_at(f, 'rim', mon_c + (-1.2, -.6, .3), 0.5)
        pk.cam(f, G.look_at((0.6 + 1.2 * t, -4.3, .62), (1.05, 0, 1.02)), 32)
        tips.append((hand + aim * 1.32).tolist())
    pk.extra['tip'] = tips
    return pk

def draw(ctx, f, P, cv):
    comp.floor_grid(cv, floor_id=1)
    tip = np.array(ctx.extra['tip'][f])
    cv.disc3d(tip, 0.10, layer='light', power=2.5, soft=0.9)                     # 刀尖一点光
    for i in range(10):                                                          # 刀尖迸出的火花（二维，带遮挡）
        a = i * 0.7 + f * 0.3
        d = np.array((np.cos(a) * 0.6, -0.4, np.sin(a) * 0.6))
        cv.poly3d([tip + d * 0.15, tip + d * 0.55], [2.4, 0.4], layer='light', power=2.0)
    return dict(grain=0.03)
