"""新动作演示镜头（120 帧，不进正片）：验 engine/day_moves.py。场地 = stage 的水面，不要关卡门。

柿子（DayHero，躺姿原点在世界原点）：
  0–8    仰面躺着（闭眼，第 3 帧起只压右眉），披风 'hold' 冻住
  9–18   躺着抡杖砸头边：抬杖（5 帧）→ 抡过去 → 第 18 帧砸实（◆ 尖落在 (−0.75,−0.45,0)，替身闹钟沉下去）
  24–28  直挺挺弹坐起来（4 帧），披风切回 'sim'
  33–45  坐 → 蹲 → 站起摆架势
  45–61  朝身前两个点各盖一下章：A 水面 (1.0,−0.3,0) 第 50 帧盖实；B 盒子顶 (0.8,0.45,0.3) 第 58 帧盖实
  61–78  走两步（0.52 米）→ 凑脸到牌面（替身板，中心 (1.15,0.05,0.95)）
  78–92  立正 → 直挺挺向后倒（第 82–92 帧），第 92 帧起披风 'hold'
  92–119 躺着：举手 → 梦里盖两下章（97、103 起）→ 第 109–115 帧手垂下
小机器人（DayBot 中号）：
  8 起一屁股坐下（脸朝 +X、横线眼）→ 20–28 回头（yaw 转到 −140、眼睛变点眼）→ 34–67 趴在稿纸摞上被越顶越高 →
  67–73 被顶上天 → 74–92 从天上直线落下、第 92 帧砸中稿纸摞顶 → 被弹开（mobs 现成的 tumble）→ 停下躺倒
地上品牌色十字 = 盖章 / 砸点的目标点。
机位：环境变量 DM_CAM = wide（默认，全景）/ low（贴水侧看躺姿）/ hit（看砸闹钟）/ stamp（看盖章）/ fall（看后倒）/ bot（看机器人）
"""
import os
import numpy as np
import geom as G
from pack import Pack
import ids
import comp
import hero as H
import day_moves as D
from rig import mix
from stage import Stage, light_rig

FRAMES = 120
CAM = os.environ.get('DM_CAM', 'wide')
PROP = {90: dict(name='演示·闹钟替身', fill='tone', hatch=30.0, outline=1.0, crease=0.6),
        91: dict(name='演示·稿纸摞替身', fill='white', outline=1.0, crease=0.8),
        92: dict(name='演示·盒子', fill='tone', hatch=60.0, outline=1.0, crease=0.8),
        93: dict(name='演示·牌子替身', fill='white', outline=1.1, crease=0.8)}

STAMP_A = (1.0, -0.3, 0.0)
STAMP_B = (0.8, 0.45, 0.3)
BOX_B = (0.8, 0.45)
PLATE = (1.15, 0.05, 0.95)              # 凑脸的目标：牌面中心
WALK = 0.52                             # 走两步 = 一个步态循环
STACK = (2.35, 1.25)
F_HIT = 92                              # 机器人砸中稿纸摞那一帧
CAMS = {'wide': ((0.45, -3.7, 2.0), (0.55, 0.5, 0.5), 25.0),
        'low': ((-0.35, -2.5, 0.32), (-0.35, 0.0, 0.14), 32.0),
        'hit': ((-0.2, -2.6, 1.7), (-0.4, -0.2, 0.15), 30.0),
        'stamp': ((1.75, -2.9, 1.25), (0.6, 0.0, 0.62), 30.0),
        'fall': ((0.2, -3.3, 0.85), (0.15, 0.0, 0.5), 30.0),
        'bot': ((2.0, -2.2, 1.3), (2.45, 0.8, 0.45), 30.0)}


def sm(u):
    return float(G.smooth(u))


def stack_h(f):
    """稿纸摞高度：第 40–66 帧从 0.06 长到 0.75。"""
    return 0.06 + 0.69 * sm((f - 40) / 26.0)


def hero_at(f, poses):
    """这一帧柿子的 (姿势, root, 表情等参数)。"""
    P = D.POSES
    O = H.root((0, 0, 0))
    up_a, dn_a, up_b, dn_b, lean = poses
    W = H.root((WALK, 0, 0))
    kw = dict(blink=0.0, brow=0.0, cape='sim')
    if f < 24:
        kw.update(blink=1.0, cape='hold', brow=(0.0, 0.8 * sm((f - 3) / 3)))
        raise_, swing, hit = P['smash_raise'], P['smash_swing'], P['smash_hit']
        if f < 9:
            p = P['lie']
        elif f < 14:
            p = mix(P['lie'], raise_, sm((f - 9) / 5))
        elif f < 16:
            p = mix(raise_, swing, (f - 14) / 2)
        elif f < 18:
            p = mix(swing, hit, (f - 16) / 2)
        else:
            p = hit
        return p, O, kw
    if f < 45:
        if f < 28:
            p = mix(P['smash_hit'], P['sit'], float(G.ease_out((f - 24) / 4, 2.4)))
        elif f < 33:
            p = P['sit']
        elif f < 39:
            p = mix(P['sit'], P['crouch'], sm((f - 33) / 6))
        else:
            p = mix(P['crouch'], P['stand_up'], sm((f - 39) / 6))
        kw.update(brow=0.4 * sm((f - 39) / 6))
        return p, O, kw
    if f < 61:
        kw.update(brow=0.5)
        if f < 48:
            p = mix(P['stand_up'], up_a, sm((f - 45) / 3))
        elif f < 50:
            p = mix(up_a, dn_a, float(G.ease_in((f - 48) / 2, 2.0)))
        elif f < 53:
            p = dn_a
        elif f < 56:
            p = mix(dn_a, up_b, sm((f - 53) / 3))
        elif f < 58:
            p = mix(up_b, dn_b, float(G.ease_in((f - 56) / 2, 2.0)))
        else:
            p = dn_b
        return p, O, kw
    if f < 71:
        d = WALK * (f - 61) / 10
        p = H.gait('walk', d)
        if f < 64:
            p = mix(dn_b, p, sm((f - 60) / 4))
        return p, H.root((d, 0, 0)), kw
    if f < 82:
        if f < 78:
            p = mix(H.gait('walk', WALK), lean, sm((f - 71) / 6))
        else:
            p = mix(lean, P['stiff'], sm((f - 78) / 4))
        return p, W, kw
    if f < 92:
        return D.fall((f - 82) / 10), W, kw
    kw.update(blink=1.0, cape='hold')
    sh = lambda q: D.shift(q, (D.FALL_DX, 0, 0))
    if f < 97:
        p = mix(P['lie_b'], P['sleep_up'], sm((f - 92) / 5))
    elif f < 103:
        p = D.sleep_stamp((f - 97) / 6)
    elif f < 109:
        p = D.sleep_stamp((f - 103) / 6)
    elif f < 115:
        p = mix(P['sleep_up'], P['lie_b'], sm((f - 109) / 6))
    else:
        p = P['lie_b']
    return sh(p), W, kw


def bot_at(f, drop):
    """这一帧小机器人 place 的参数。"""
    if f < 8:
        return dict(pos=(2.75, 0.45, 0), yaw=0.0, action='idle', t=f / 24)
    if f < 34:
        yaw = -140.0 * sm((f - 20) / 8)
        return dict(pos=(2.75, 0.45, 0), yaw=yaw, action='sit', t=(f - 8) / 24, eye='line' if f < 24 else 'dot')
    if f < 67:
        g = stack_h(f)
        return dict(pos=(STACK[0] - 0.36, STACK[1], g), yaw=0.0, action='prone', t=(f - 34) / 24, ground=g)
    if f < drop.f_start:
        z = stack_h(f) + 6.0 * (f - 66) / 24                 # 被稿纸摞顶上天（6 米/秒往上飞出画）
        return dict(pos=(STACK[0], STACK[1], z), yaw=0.0, action='fall', t=f / 24)
    return drop.at(f)


def build(ctx):
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=FRAMES)
    ids.apply_base(pk)
    ids.register(pk, PROP)
    st = Stage(seed=3, lanes=())
    st.add_to(pk)
    hero = D.DayHero('hero')
    hero.add_to(pk)
    pk.point('fill')
    bot = D.DayBot('mid', 0.8).add_to(pk)
    # 替身道具：闹钟（圆柱 + 两个铃）、盒子、稿纸摞（单位高，逐帧拉高）、牌子（板 + 杆）
    clock = G.merge(G.cylinder(0.1, 0.16, 18), G.moved(G.sphere(0.05, 12, 6), G.T((0, 0.07, 0.17))),
                    G.moved(G.sphere(0.05, 12, 6), G.T((0, -0.07, 0.17))))
    pk.add('prop.clock', clock, id=90)
    pk.add('prop.box', G.box(0.3, 0.3, 0.3, center=(0, 0, 0.15)), id=92)
    pk.add('prop.stack', G.box(0.55, 0.42, 1.0, center=(0, 0, 0.5)), id=91)
    pk.add('prop.plate', G.merge(G.box(0.04, 0.5, 0.5, center=(0, 0, 0)), G.box(0.04, 0.05, 0.75, center=(0.03, 0, -0.6))), id=93)
    wind = H.gusty(base=(-0.8, 0.3, 0.0))
    O = H.root((0, 0, 0))
    up_a, dn_a = D.stamp_at(STAMP_A, O)
    up_b, dn_b = D.stamp_at(STAMP_B, O)
    lean = D.lean_to(PLATE, H.root((WALK, 0, 0)))
    poses = (up_a, dn_a, up_b, dn_b, lean)
    drop = D.drop(bot, (STACK[0], STACK[1], stack_h(F_HIT)), away=(-1.0, 0.25), f_hit=F_HIT, fall_h=2.76,
                  speed=2.2, up=2.4, spin=700.0)
    tips, faces = [], []
    for f in range(FRAMES):
        st.place(pk, f, gate=False)
        light_rig(pk, f)
        p, rt, kw = hero_at(f, poses)
        info = hero.place(pk, f, p, rt, wind=wind, **kw)
        tips.append([round(float(x), 4) for x in info['staff_tip']])
        faces.append([round(float(x), 4) for x in G.xform(info['M']['head'], H._head_surf(0.0, 0.0, 0.0))])
        bot.place(pk, f, **bot_at(f, drop))
        cz = -0.3 * sm((f - 15) / 4)                          # 闹钟被砸回水里
        if f < 22:
            pk.xf(f, 'prop.clock', G.T((D.SMASH_AT[0], D.SMASH_AT[1], cz)))
        pk.xf(f, 'prop.box', G.T((BOX_B[0], BOX_B[1], 0.0)))
        pk.xf(f, 'prop.stack', G.T((STACK[0], STACK[1], 0.0)) @ G.S((1, 1, stack_h(f))))
        pk.xf(f, 'prop.plate', G.T(PLATE) @ G.R('Z', -40))   # 牌面朝 −X 再往镜头这边偏
        eye, tgt, lens = CAMS[CAM]
        pk.cam(f, G.look_at(eye, tgt), lens)
        pk.point_at(f, 'fill', (eye[0] + 0.5, eye[1] + 0.8, eye[2] + 0.6), 3.0)
    pk.extra['stage'] = st.dump()
    pk.extra['tips'] = tips
    pk.extra['faces'] = faces
    pk.extra['targets'] = [list(D.SMASH_AT), list(STAMP_A), list(STAMP_B)]
    pk.extra['drop'] = dict(f_start=drop.f_start, f_rest=drop.f_rest, rest_pos=[float(x) for x in drop.rest_pos])
    return pk


def _cross(cv, p, r=0.07):
    """目标点：贴着水面（或盒子顶）画一个品牌色十字加小圆，不被遮挡。"""
    p = np.asarray(p, float) + (0, 0, 0.004)
    a = np.linspace(0, 2 * np.pi, 25)
    ring = np.stack([p[0] + r * np.cos(a), p[1] + r * np.sin(a), np.full(25, p[2])], 1)
    cv.poly3d(ring, 2.0 * cv.k + 1, layer='ui', color=comp.ACCENT, occlude=False)
    for d in ((1, 0, 0), (0, 1, 0)):
        cv.line3d(p - np.array(d) * r * 1.6, p + np.array(d) * r * 1.6, 2.0 * cv.k + 1, layer='ui', color=comp.ACCENT,
                  occlude=False)


def draw(ctx, f, P, cv):
    Stage.load(ctx.extra['stage']).draw(cv, f, P)
    for t in ctx.extra['targets']:
        _cross(cv, t)
    return dict(grain=0.03)


if __name__ == '__main__':
    # 不出图自查：◆ 尖在关键帧离目标多远、凑脸时脸离牌子多远
    class _C:
        res, fps, name = (960, 540), 24, 'T_DAYMOVES'
    pk = build(_C())
    T = pk.extra['tips']
    for f, tg in ((18, D.SMASH_AT), (50, STAMP_A), (58, STAMP_B)):
        print('第 %d 帧 ◆尖' % f, T[f], '目标', tg, '差 %.3f' % np.linalg.norm(np.array(T[f]) - tg))
    print('第 77 帧脸', pk.extra['faces'][77], '牌面', PLATE, '差 %.3f' % np.linalg.norm(np.array(pk.extra['faces'][77]) - PLATE))
    print('机器人掉落', pk.extra['drop'])
