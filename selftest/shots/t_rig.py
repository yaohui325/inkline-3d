"""测试镜头：胶囊假人做 站立 → 架刀 → 蓄力 → 劈出 → 收势，验证骨架反推。不进正片。"""
import numpy as np
import geom as G
from pack import Pack
import comp, ids
from rig import Skeleton, Track, P

FRAMES = 48
STY = {2: dict(name='皮肤', fill='tone', hatch=30), 3: dict(name='上身', fill='black', hatch=50),
       4: dict(name='腿', fill='black', hatch=50), 7: dict(name='武器', fill='white')}

def build(ctx):
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=FRAMES)
    ids.apply_base(pk); ids.register(pk, STY)
    sk = Skeleton(1.75)
    d = sk.d
    pk.add('floor', G.plane(80, 80), id=1)
    seg = dict(pelvis=(G.capsule(d['pelvis_up'], .13, .12), 4), spine=(G.capsule(d['spine'], .12, .14), 3), chest=(G.capsule(d['chest'], .15, .13), 3),
               neck=(G.capsule(d['neck'], .05, .045), 2), head=(G.moved(G.sphere(.115), G.T((0.01, 0, d['head'] * .5))), 2))
    for s in 'lr':
        seg[s + '_upper_arm'] = (G.capsule(d['upper_arm'], .055, .045), 3); seg[s + '_forearm'] = (G.capsule(d['forearm'], .045, .036), 3)
        seg[s + '_hand'] = (G.capsule(d['hand'], .035, .03), 2)
        seg[s + '_thigh'] = (G.capsule(d['thigh'], .085, .062), 4); seg[s + '_shin'] = (G.capsule(d['shin'], .06, .042), 4)
        seg[s + '_foot'] = (G.moved(G.capsule(d['foot'], .045, .04), G.T((-.04, 0, -.03)) @ G.R('Y', 90)), 4)
    seg['weapon'] = (G.box(.012, .08, d['weapon_len'], center=(0, 0, d['weapon_len'] / 2)), 7)
    nose = G.moved(G.cone(.03, .06, 8), G.T((.10, 0, d['head'] * .45)) @ G.R('Y', 90))   # 鼻子：看脸朝哪
    seg['head'] = (G.merge(seg['head'][0], nose), 2)
    for n, (m, i) in seg.items():
        pk.add(n, m, id=i)
    pk.sun('key')
    W = dict(hand='r', grip=.14)
    stand = P(weapon=dict(W, aim=(.3, -.2, -.9)), r_hand=dict(at=(.10, -.32, .88)))
    ready = P(hips=dict(loc=(-.05, 0, .82), rot=(0, 8, -25)), chest=(0, 4, -18), look=(3, 0, 1.3),
              l_foot=dict(at=(.38, .16, .08), yaw=5, knee=(1, .3, 0)), r_foot=dict(at=(-.42, -.20, .08), yaw=-55, knee=(.6, -.8, 0)),
              r_hand=dict(at=(-.18, -.34, 1.08), elbow=(-.8, -.6, .1)), l_hand=dict(at=(.34, .22, 1.12), elbow=(-.2, .8, -.5)),
              weapon=dict(W, aim=(.75, .25, .55)))
    wind = P(ready, hips=dict(loc=(-.16, 0, .74), rot=(0, 14, -48)), chest=(0, 8, -38),
             r_hand=dict(at=(-.52, -.30, 1.30), elbow=(-.7, -.7, .4)), l_hand=dict(at=(.30, .30, 1.20)),
             weapon=dict(W, aim=(-.75, -.2, .65)))
    hit = P(hips=dict(loc=(.34, 0, .72), rot=(0, 22, 30)), chest=(0, 10, 34), look=(3, 0, .9),
            l_foot=dict(at=(.86, .14, .08), yaw=0, knee=(1, .2, 0)), r_foot=dict(at=(-.52, -.16, .12), yaw=-30, pitch=35, knee=(.8, -.5, -.2)),
            r_hand=dict(at=(.92, .12, .84), elbow=(-.3, -.8, .3)), l_hand=dict(at=(-.20, .46, 1.18), elbow=(-.6, .6, .2)),
            weapon=dict(W, aim=(.86, .35, -.38)))
    follow = P(hit, hips=dict(loc=(.38, 0, .70), rot=(0, 24, 42)), chest=(0, 12, 44), r_hand=dict(at=(.80, .40, .62)), weapon=dict(W, aim=(.55, .78, -.30)))
    tr = Track()
    tr.key(0, stand).key(10, ready, 'io').key(20, wind, 'out').key(24, hit, 'in').key(30, follow, 'out').key(47, follow)
    tr.root(0, (0, 0, 0)).root(20, (0, 0, 0)).root(25, (1.2, 0, 0), ease='in').root(47, (1.3, 0, 0), ease='out')
    tips = []
    for f in range(FRAMES):
        sol = sk.solve(tr.pose(f), tr.root_at(f))
        pk.xf(f, 'floor', np.eye(4))
        for n in seg:
            if n in sol['M']:
                pk.xf(f, n, sol['M'][n])
        tips.append([sol['J']['weapon_base'].tolist(), sol['J']['weapon_tip'].tolist()])
        pk.sun_at(f, 'key', G.norm((-.6, -.5, .6)), 0.9)
        pk.cam(f, G.look_at((1.0, -4.6, 1.0), (.6, 0, .95)), 35)
    pk.extra['tips'] = tips
    return pk

def draw(ctx, f, P_, cv):
    comp.floor_grid(cv, floor_id=1)
    tips = np.array(ctx.extra['tips'])
    for k in range(1, 7):                      # 刀尖拖尾
        if f - k >= 0 and 20 <= f <= 34:
            a, b = tips[f - k + 1, 1], tips[f - k, 1]
            cv.poly3d([a, b], [9 - k * 1.3, 9 - (k + 1) * 1.3], layer='light', power=1.6 * (1 - k / 7))
