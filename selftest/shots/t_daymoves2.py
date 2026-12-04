"""1 分钟版新动作演示镜头（不进正片）：验 engine/day_moves2.py。场地 = stage 的水面，不要关卡门。
分几段，用环境变量 DM2_SEG 切（每段帧数不同），DM2_CAM 切机位，DM2_CAPE 切披风盖脸的两种做法（wrap / flag）。

  DM2_SEG=wake   （140 帧）睡觉布景：柿子躺在枕头上（枕头直接用道具二期 engine/props2.py 的 Pillow，摆法 PILLOW_LIE）
       0–12 仰面睡 → 12–24 翻身侧躺抱枕头（roll_on='pillow'）→ 24–40 咂嘴两下 → 44–56 翻回来 →
       60–67 抡杖砸耳边的手机（第 67 帧砸实）→ 67–71 直挺挺弹坐 → 76–90 闭眼直挺挺站起（梦游）→
       92–102 杖往水里一戳摆架势 → 106–118 伸懒腰 → 118 起定住
       机位：wide（片头俯拍机位 SLEEP_CAM）/ face（正对侧躺时的脸，看咂嘴）/ top（从脚那头上方看仰面的脸，看抡砸）/
             front（从他左前方看脸，看弹坐、梦游站起、戳杖、伸懒腰；杖在他右手，不挡脸）/ side（侧面）
  DM2_SEG=hero   （132 帧）站在 HOME 面朝 +X
       0–12 → 英雄姿势一（杖高举、披风被风扬起）→ 26–38 → 英雄姿势二（弓步指天）→ 50–62 回英雄姿势一 →
       62–70 身后大号探出来挥手，第 70 帧反手一敲（身子和头不动）→ 76–94 披风盖脸（DM2_CAPE）→
       96–112 慢慢转头、眼珠斜过来、死鱼眼 → 116–124 手掌一甩
       机位：wide / face（脸部特写）/ bonk（看反手敲）
  DM2_SEG=water  （150 帧）
       0–16 沉到只露眼睛（披风跟着身子一截截没进水里）→ 16–34 水面上只剩一双眼睛（白色水线圈 + 涟漪）→
       34 蹿出水面，第 41 帧一章盖在气泡顶上（气泡留到第 41 帧，第 42 帧起才消失）→ 往后弹开落水、杖竖着戳在身边 →
       72–78 沉到胸口、78–100 左手伸出去掀盒盖（盒子第 42 帧才出现，免得挡住前面那双眼睛）→
       100 被顶出来，飞、落水、侧滚一整圈停在一边
       机位：wide / eyes（贴水看眼睛）/ sink（从左后方看沉水时披风一截截没进水里）/ strike（看盖章）/ lid / roll（看侧滚）
  DM2_SEG=dash   （72 帧）冲刺（披风拉直；离方块近了杖自动收起来）→ 第 30 帧跳起来一章盖在大方块正面 4.6 米高处
       （约 3 倍身高）→ 往后弹开、落回水面站好（杖竖着戳在身边，不碰方块）
       机位：wide / hit（贴着方块正面、从他右前方看他的脸和两手）/ land（看落地）
  DM2_SEG=end    （64 帧）片尾：枕着枕头躺着，10–40 慢慢把杖举过头顶（◆ 停在片头牌字面上：gem_for_title 现读 props2 的
       TITLE_*；wide 机位画一个品牌色细框标出片头牌字面在哪），一边眉毛往下沉；44–56 每 4 帧手抖一下、抖 3 下
       （SLEEP_CAM 1080p 下 ◆ 上下约 ±35 像素）
       机位：wide（SLEEP_CAM）/ face
  DM2_SEG=bots1  （120 帧）大号梦游飘（横线眼）→ 60 起躲在柿子身后探头挥手；中号坐在震动的手机上被震（^ ^ 眼）；
       小号打哈欠 → 60 起双手夹着大板子斜着朝镜头跑进来、92 停下转身让板面对镜头、98 起往板上添一笔（品牌色那一笔，M.pen_on_board 投到板面上）；
       板面上用 M.board_corners + day_ui.decal（默认剔除背面）贴界面那一路的场记板 tex_clapper(10)，验四个角的顺序
       机位：wide / bot（近）/ caret（斜 40 度近看中号的 ^ ^ 眼）/ drift（看大号梦游）/ board（看板子）
  DM2_SEG=bots2  （110 帧）大号沉到只剩天线 → 40 蹦出水面；中号憋气只露眼睛、眼睛鼓起来 → 36–44 浮回水面 →
       44 一头扎进水里（'dive' 只能从水面起跳；入水那几帧手、天线、身子、脚各有水线圈）；
       小号 50 起扑到震动的手机上按住（肚子落在手机正上方）
       机位：wide / bot / press（侧面看扑上去按住）
  DM2_SEG=bots3  （60 帧）三只站成一排，第 6 / 9 / 12 帧起一只接一只直挺挺往后倒（多米诺）；
       另一只被弹飞（mobs 的 tumble），天线一直打转，落地以后还在转
       机位：wide / row（近看一排倒下）

替身道具（编号 130–139，只在这个演示里用）：131 手机（砸）/ 132 大手机（坐、扑）/ 133 气泡 /
134 盒子 / 135 盒盖 / 136 大方块 / 137 大板子。枕头用 props2 的真枕头（编号 105）。地上品牌色十字 = 盖章 / 砸点的目标。
场地关远景（Stage far=False）。DM2_F0=全片帧号偏移（默认 0）：水线涟漪、披风布纹按 DM2_F0 + 镜头内帧号走，演示正片怎么传。
"""
import os
import numpy as np
import geom as G
from pack import Pack
import ids
import comp
import hero as H
import mobs
import day_moves as D
import day_moves2 as M
import props2 as PR2
from rig import mix
from stage import Stage, light_rig

SEG = os.environ.get('DM2_SEG', 'wake')
CAM = os.environ.get('DM2_CAM', 'wide')
CAPE = os.environ.get('DM2_CAPE', 'wrap')
F0 = int(os.environ.get('DM2_F0', '0'))
LENS = dict(wake=140, hero=132, water=150, dash=72, end=64, bots1=120, bots2=110, bots3=60)
FRAMES = LENS[SEG]
P1, P2 = D.POSES, M.POSES2
BOT_SIZE = dict(big=0.95, mid=0.8, small=0.62)
SLEEP_CAM = ((2.6, -2.02, 3.45), (1.1, 0.39, 0.36), 30.0)

PROP = {131: dict(name='演示·手机替身', fill='black', outline=1.0, crease=0.6),
        132: dict(name='演示·大手机替身', fill='black', outline=1.0, crease=0.6),
        133: dict(name='演示·气泡替身', fill='white', outline=1.0, crease=0.4),
        134: dict(name='演示·盒子', fill='tone', hatch=60.0, outline=1.0, crease=0.8),
        135: dict(name='演示·盒盖', fill='white', outline=1.0, crease=0.8),
        136: dict(name='演示·大方块', fill='tone', hatch=40.0, outline=1.1, crease=0.8),
        137: dict(name='演示·大板子', fill='white', outline=1.0, crease=0.8)}

CAMS = dict(
    wake=dict(wide=SLEEP_CAM, face=((0.62, -1.30, 0.80), (-0.43, -0.25, 0.44), 32.0),
              top=((0.55, -0.75, 1.55), (-0.50, -0.20, 0.36), 30.0),
              front=((1.85, 0.55, 1.10), (0.0, 0.0, 0.78), 30.0),
              side=((0.7, -3.2, 1.05), (0.15, 0.0, 0.6), 30.0)),
    hero=dict(wide=((1.5, -3.7, 1.5), (-0.1, 0.0, 0.75), 30.0), face=((1.45, -1.55, 1.2), (0.0, 0.0, 1.02), 34.0),
              bonk=((0.2, -3.2, 1.3), (-0.55, 0.15, 0.75), 30.0)),
    water=dict(wide=((0.6, -4.8, 1.9), (-0.05, -0.25, 0.65), 24.0), eyes=((1.75, -0.85, 0.36), (0.0, 0.0, 0.12), 34.0),
               strike=((2.9, -4.6, 2.0), (0.7, 0.0, 1.35), 26.0), lid=((1.35, -1.25, 0.75), (0.15, 0.15, 0.25), 32.0),
               roll=((0.3, -4.2, 1.6), (-0.9, -0.9, 0.25), 28.0),
               sink=((-1.5, -1.7, 1.1), (0.0, 0.0, 0.45), 30.0)),
    dash=dict(wide=((-0.6, -9.6, 3.0), (-0.3, 0.0, 2.4), 24.0), hit=((1.58, -1.5, 5.0), (1.05, 0.0, 4.45), 26.0),
              land=((1.2, -4.2, 1.5), (0.2, 0.0, 0.8), 28.0)),
    end=dict(wide=SLEEP_CAM, face=((0.35, -1.9, 1.2), (-0.4, -0.1, 0.55), 30.0)),
    bots1=dict(wide=((1.0, -4.0, 1.5), (0.9, 0.3, 0.45), 30.0), bot=((1.9, -2.2, 0.9), (1.7, 0.2, 0.35), 32.0),
               caret=((1.85, -1.45, 0.78), (1.55, -0.45, 0.55), 34.0),
               drift=((0.9, -1.6, 1.0), (0.6, 0.9, 0.55), 30.0), board=((1.6, -3.2, 0.8), (2.15, -1.2, 0.3), 30.0)),
    bots2=dict(wide=((1.3, -3.9, 1.5), (1.3, 0.3, 0.35), 30.0), bot=((1.3, -2.6, 0.75), (1.1, 0.3, 0.35), 30.0),
               press=((1.25, -0.8, 0.8), (2.05, 0.4, 0.18), 32.0)),
    bots3=dict(wide=((1.0, -4.2, 1.6), (0.9, 0.3, 0.45), 30.0), row=((0.9, -2.3, 0.75), (0.8, 0.3, 0.3), 30.0)))

# ---- 场景里的点
PHONE_A = (M.SMASH2_AT[0], M.SMASH2_AT[1])        # 被砸的手机（他耳朵边、枕头外）
PHONE_SIZE = (0.10, 0.18, 0.03)
BIG_PHONE = (0.62, 0.34, 0.06)                    # 能坐上去的大手机
BUBBLE = (1.0, 0.0, 1.1)                          # 气泡中心（盖章目标点在它顶上）
BUBBLE_R = 0.17
BOX_AT, BOX_S = (0.44, 0.10), 0.34                # 盒子（漂在他身前偏左，露出水面 0.20）
TALL_AT, TALL = (1.95, 0.0), (0.6, 1.3, 5.2)      # 大方块（大怪替身）：深、宽、高
HIT_DASH = (TALL_AT[0] - TALL[0] / 2, 0.0, 4.6)   # 大方块正面的盖章点：约 3 倍身高（他连柿子叶高 1.58 米）
SMASH = M.lie_smash2(h=PHONE_SIZE[2])             # 抡砸：◆ 尖砸在手机顶面上（不是水面）
BONK_UP = 0.08                                    # 反手敲：◆ 尖落在大号头顶上方 8 厘米，◆ 最低那个角刚好碰到头顶（扎进 ≤1 厘米）


def sm(u):
    return float(G.smooth(u))


def ramp(f, a, b):
    return float(np.clip((f - a) / float(b - a), 0.0, 1.0))


# ================================================================ 替身道具网格
def _props(pk):
    pk.add('prop.phone', G.box(*PHONE_SIZE, center=(0, 0, PHONE_SIZE[2] / 2)), id=131)
    pk.add('prop.bigphone', G.box(*BIG_PHONE, center=(0, 0, BIG_PHONE[2] / 2)), id=132)
    pk.add('prop.bubble', G.sphere(BUBBLE_R, 24, 12), id=133)
    pk.add('prop.box', G.box(BOX_S, BOX_S, BOX_S, center=(0, 0, BOX_S / 2)), id=134)
    pk.add('prop.lid', G.box(BOX_S + 0.03, BOX_S + 0.03, 0.035, center=(BOX_S / 2 + 0.015, 0, 0.0175)), id=135)
    pk.add('prop.tall', G.box(*TALL, center=(0, 0, TALL[2] / 2)), id=136)
    pk.add('prop.board', G.box(1.0, 1.0, 1.0), id=137)


# ================================================================ 各段：柿子这一帧
def hero_wake(f, cache):
    """睡觉布景这一段：返回 (pose, rt, kw)。"""
    O = H.root((0, 0, 0))
    kw = dict(blink=1.0, cape='hold')
    lp = P2['lie_p']
    if f < 60:
        if f < 12:
            return lp, O, kw
        if f < 24:
            u = sm((f - 12) / 12)
            kw.update(roll=M.SIDE_ROLL * u, roll_on='pillow', palm='l' if u > 0.5 else None, cape='sim')
            return mix(lp, P2['side_hug'], u), O, kw
        if f < 44:
            kw.update(roll=M.SIDE_ROLL, roll_on='pillow', palm='l', mouth=M.smack(f / 24, 26 / 24, n=2, per=0.28,
                                                                                  amp=M.SMACK_WIDE),
                      brow=(0.0, 0.0), cape='sim')
            return P2['side_hug'], O, kw
        if f < 56:
            u = sm((f - 44) / 12)
            kw.update(roll=M.SIDE_ROLL * (1 - u), roll_on='pillow', palm='l' if u < 0.5 else None, cape='sim')
            return mix(P2['side_hug'], lp, u), O, kw
        return lp, O, kw
    r, s, h = SMASH
    if f < 67:
        kw.update(brow=(0.0, 0.8))
        if f < 63:
            return mix(lp, r, sm((f - 60) / 3)), O, kw
        if f < 65:
            return mix(r, s, (f - 63) / 2), O, kw
        return mix(s, h, (f - 65) / 2), O, kw
    if f < 76:
        kw.update(cape='sim' if f >= 69 else 'hold')
        return M.bolt_up((f - 67) / 4.0, h), O, kw
    kw.update(cape='sim')
    if f < 92:
        return M.rise_stiff((f - 76) / 14.0), O, kw
    if f < 104:
        return M.plant_jab((f - 92) / 10.0), O, dict(kw, blink=1.0 if f < 97 else 0.0, brow=0.5 if f >= 97 else 0.0)
    if f < 118:
        u = sm((f - 104) / 12)
        return mix(P2['plant'], P2['stretch'], u), O, dict(kw, blink=float(u > 0.3), mouth=0.85 * u, brow=0.0)
    return P2['stretch'], O, dict(kw, blink=1.0, mouth=0.85, dt=0.0)


def hero_hero(f, cache):
    O = H.root((0, 0, 0))
    kw = dict(blink=0.0, cape='sim', wind=cache['wind'], cape_t=(F0 + f) / 24.0)   # 布纹按全片时间走
    st, a, b = P1['stand_up'], P2['hero_a'], P2['hero_b']
    if f < 12:
        return mix(st, a, sm(f / 12)), O, dict(kw, brow=0.4 * sm(f / 12))
    if f < 26:
        return a, O, dict(kw, brow=0.4)
    if f < 38:
        return mix(a, b, sm((f - 26) / 12)), O, dict(kw, brow=0.5, palm='l')
    if f < 50:
        return b, O, dict(kw, brow=0.5, palm='l')
    if f < 62:
        return mix(b, a, sm((f - 50) / 12)), O, dict(kw, brow=0.4)
    if f < 76:
        mid, hit = cache['bonk']
        if f < 66:
            p = a
        elif f < 68:
            p = mix(a, mid, sm((f - 66) / 2))
        elif f < 70:
            p = mix(mid, hit, float(G.ease_in((f - 68) / 2, 2.0)))
        elif f < 73:
            p = hit
        else:
            p = mix(hit, a, sm((f - 73) / 3))
        return p, O, dict(kw, brow=0.4)
    # 披风盖脸
    stand = P1['stand_up']
    if f < 96:
        p = mix(a, stand, sm((f - 76) / 6))
        k = sm((f - 78) / 4) * (1.0 - sm((f - 90) / 6))
        kw.update(cape_shape=CAPE, cape_k=k, wind=None, mouth=0.0)
        return p, O, kw
    if f < 114:
        u = sm((f - 98) / 14)
        return stand, O, dict(kw, wind=None, turn=-42.0 * u, gaze=(-1.0 * sm((f - 104) / 6), 0.0), lid=0.38, brow=0.0)
    q = dict(kw, wind=None, turn=-42.0 * (1 - sm((f - 112) / 4)), gaze=(-1.0 * (1 - sm((f - 112) / 4)), 0.0), lid=0.38,
             palm='l')
    if f < 118:
        return mix(stand, P2['flick_a'], sm((f - 112) / 6)), O, q
    if f < 120:
        return mix(P2['flick_a'], P2['flick_b'], float(G.ease_out((f - 118) / 2, 2.0))), O, q
    return P2['flick_b'], O, q


def hero_water(f, cache):
    O = H.root((0, 0, 0))
    dz = cache['sink']
    kw = dict(blink=0.0, cape='sim', cape_t=(F0 + f) / 24.0)
    if f < 34:                                      # 沉水：披风不再托在水面上，跟着身子一截截没进水里
        u = sm(f / 16.0)
        z = -dz * u
        if f >= 16:
            kw.update(gaze=(-1.0 * sm((f - 22) / 4), 0.0))
        kw['cape_sink'] = True
        return P2['hide_sub'], G.T((0, 0, z)) @ O, kw
    sk = cache['strike']
    if f < 72:                                      # 蹿出水 → 盖章 → 弹开落水（Strike 自己在出水那段给 cape_sink）
        p, rt, k2 = sk.at(f)
        kw.update(k2)
        kw['brow'] = 0.6
        return p, rt, kw
    # 沉到胸口 → 掀盒盖
    z = -0.55 * sm((f - 72) / 6.0)
    bury = G.T((0, 0, z)) @ O
    if f < 100:
        p = mix(sk.at(71)[0], H.POSES['stand'], sm((f - 72) / 6.0)) if f < 78 else M.lift_lid((f - 78) / 22.0, cache['lid0'], bury)
        return p, bury, dict(kw, cape_sink=True, palm='l' if f >= 80 else None, brow=0.3)
    tb = cache['tumble']
    p, rt, k2 = tb.at(f)
    kw.update(k2)
    if f < tb.f0 + 6:                               # 被顶出水那几帧：披风从水里跟着拖出来，不是一帧冒出来
        kw['cape_sink'] = True
    return p, rt, kw


def hero_dash(f, cache):
    sk = cache['strike']
    kw = dict(blink=0.0, cape='sim', wind=cache['wind'], brow=0.7)
    p, rt, k2 = sk.at(f)                           # 冲刺那段也走 Strike（pre=冲刺步态），离方块近了杖自动收起来
    kw.update(k2)
    return p, rt, kw


def hero_end(f, cache):
    O = H.root((0, 0, 0))
    kw = dict(blink=1.0, cape='hold', brow=(0.0, 0.8 * sm((f - 6) / 6)))
    if f < 10:
        return P2['lie_p'], O, kw
    p = M.lie_raise((f - 10) / 30.0, gem=cache['gem'], rt=O)
    p = M.tremble(p, f, 44, up=cache['up'], rt=O, **M.END_SHAKE)
    return p, O, kw


HERO = dict(wake=hero_wake, hero=hero_hero, water=hero_water, dash=hero_dash, end=hero_end)


# ================================================================ 各段：小机器人这一帧（返回 {名字: place 参数}）
def bots_at(f, cache):
    t = f / 24.0
    if SEG == 'wake':
        return dict(big=dict(pos=(1.6 + 0.004 * f, 0.7 + 0.002 * f, 0), yaw=200.0, action='drift', t=t),
                    mid=dict(pos=(2.3, 0.7, 0), yaw=-110.0, action='massage', t=t, ground=BIG_PHONE[2]),
                    small=dict(pos=(2.95, 0.7, 0), yaw=-120.0, action='yawn', t=(f % 40) / 24.0, dur=1.3))
    if SEG == 'hero':
        bg = dict(pos=(-0.85, 0.45, 0), yaw=-60.0, action='idle', t=t)
        if 58 <= f < 72:
            bg.update(action='peek', t=(f - 58) / 24, side=-1.0, out=sm((f - 58) / 5))
        elif f >= 72:
            bg.update(action='topple', t=(f - 72) / 24, eye='line')
        return dict(big=bg)
    if SEG == 'end':
        return {}
    if SEG == 'bots1':
        big = dict(pos=(-0.2 + 0.02 * min(f, 50), 0.9, 0), yaw=0.0, action='drift', t=t)
        if f >= 60:
            big = dict(pos=(0.05, 0.75, 0), yaw=-90.0, action='peek', t=(f - 60) / 24, side=1.0,
                       out=sm((f - 62) / 6))
        mid = dict(pos=(1.55, -0.45, 0), yaw=-120.0, action='massage', t=t, ground=BIG_PHONE[2])
        if f < 60:
            small = dict(pos=(2.6, 0.7, 0), yaw=-110.0, action='yawn', t=(f % 34) / 24.0, dur=1.2)
        else:
            d = 0.035 * min(f - 60, 32)            # 斜着朝镜头跑进来（从右后方进画），停下后转身让板面对镜头
            x, y = 3.12 - 0.866 * d, -0.64 - 0.5 * d
            yaw = -150.0 + 60.0 * sm((f - 92) / 6)
            mk = None if f < 98 else (f - 98) / 24.0
            small = dict(pos=(x, y, 0), yaw=yaw, action='board', t=(f - 60) / 24.0, run=1 if f < 92 else 0, mark=mk)
        return dict(big=big, mid=mid, small=small)
    if SEG == 'bots2':
        if f < 40:
            big = dict(pos=(0.45, 0.6, 0), yaw=-70.0, action='snorkel', t=t, sink='antenna')
        else:
            big = dict(pos=(0.45, 0.6, 0), yaw=-70.0, action='breach', t=(f - 40) / 24.0, depth=0.85, dur=0.7)
        if f < 36:
            mid = dict(pos=(1.35, 0.15, 0), yaw=-80.0, action='hold_breath', t=t, sink='eyes',
                       bulge=sm((f - 10) / 14))
        elif f < 44:                                 # 浮回水面（'dive' 只能从水面起跳）
            mid = dict(pos=(1.35, 0.15, 0), yaw=-80.0, action='hold_breath', t=t,
                       sink=cache['mid_sink'] * (1 - sm((f - 36) / 8)), bulge=1 - sm((f - 36) / 8))
        else:
            mid = dict(pos=(1.35, 0.15, 0), yaw=-80.0, action='dive', t=(f - 44) / 24.0, dur=0.5, sink=0.0)
        if f < 50:
            small = dict(pos=(2.7, -0.3, 0), yaw=135.0, action='idle', t=t)
        else:
            small = dict(pos=(2.7, -0.3, 0), yaw=135.0, action='pounce', t=(f - 50) / 24.0,
                         to=(2.1, 0.35, BIG_PHONE[2]), dur=0.45, height=0.4, buzz=1.0)
        return dict(big=big, mid=mid, small=small)
    if SEG == 'bots3':
        out = {}
        for i, k in enumerate(('big', 'mid', 'small')):
            f0 = 6 + 3 * i
            x = 0.2 + 0.55 * i
            if f < f0:
                out[k] = dict(pos=(x, 0.3, 0), yaw=-90.0, action='idle', t=t)
            else:
                out[k] = dict(pos=(x, 0.3, 0), yaw=-90.0, action='topple', t=(f - f0) / 24.0)
        return dict(out, twin=dict(cache['twin'].at(f), ant_spin=1.6))
    if SEG == 'water':
        return {}
    return {}


# ================================================================ 搭场景
def build(ctx):
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=FRAMES)
    ids.apply_base(pk)
    ids.register(pk, PROP)
    st = Stage(seed=3, lanes=(), far=False)
    st.add_to(pk)
    _props(pk)
    pk.point('fill')
    pil = None
    if SEG in ('wake', 'end'):
        pil = PR2.Pillow('pil').add_to(pk)
    hero = None
    if SEG in HERO:
        hero = M.DayHero2('hero')
        hero.add_to(pk)
    bots = {}
    if SEG in ('wake', 'bots1', 'bots2', 'bots3'):
        for k in ('big', 'mid', 'small'):
            bots[k] = M.DayBot2(k, BOT_SIZE[k]).add_to(pk)
    elif SEG == 'hero':
        bots['big'] = M.DayBot2('big', BOT_SIZE['big']).add_to(pk)
    cache = {}
    targets = []
    if SEG == 'wake':
        targets = [list(M.SMASH2_AT)]
    if SEG == 'hero':
        cache['wind'] = H.gusty(**M.HERO_WIND)
        # 反手敲的目标：大号探出来那一刻的头顶（先摆一遍拿位置）
        tmp = Pack(frames=1)
        bb = M.DayBot2('tmp', BOT_SIZE['big']).add_to(tmp)
        inf = bb.place(tmp, 0, pos=(-0.85, 0.45, 0), yaw=-60.0, action='peek', t=12 / 24, side=-1.0, out=1.0, spring=False)
        tgt = np.asarray(inf['top'], float) + (0, 0, BONK_UP)
        cache['bonk'] = M.back_bonk(tgt, H.root((0, 0, 0)))
        cache['bonk_B'] = inf['M']
        targets = [tgt.tolist()]
    if SEG == 'water':
        cache['sink'] = M.sink_depth(P2['hide_sub'])
        top = (BUBBLE[0], BUBBLE[1], BUBBLE[2] + BUBBLE_R)
        cache['strike'] = M.Strike((0.0, 0.0, -cache['sink']), top, 41, f_go=34, style='down', hold=4)
        cache['lid0'] = (BOX_AT[0] - BOX_S / 2, BOX_AT[1], 0.20 + 0.035)
        cache['tumble'] = M.Tumble((0.0, 0.0, -0.55), 100, away=(-0.9, -0.35), up=0.75, roll_to=360.0, roll_dir=-1,
                                   roll_frames=16, yaw=0.0)
        targets = [list(top)]
    if SEG == 'dash':
        cache['wind'] = H.gusty(base=(-5.0, 0.0, 0.6), gust=0.4, turb=0.3)
        cache['x0'], cache['v'] = -3.0, 0.2
        f_go = 16
        x0, v = cache['x0'], cache['v']
        start = (x0 + v * f_go, 0.0, 0.0)
        cache['strike'] = M.Strike(start, HIT_DASH, 30, f_go=f_go, style='thrust', hold=4, over=0.3,
                                   normal=(-1.0, 0.0, 0.0), face_r=None,
                                   pre=lambda f: (H.gait('dash', v * f), H.root((x0 + v * f, 0, 0))))
        targets = [list(HIT_DASH)]
    if SEG == 'end':
        eye, tg, lens = SLEEP_CAM
        cache['gem'], cache['gem_px'] = M.gem_for_title(eye, tg, lens, H.root((0, 0, 0)))
        cache['up'] = G.look_at(eye, tg)[:3, 1]
    if SEG == 'bots2':
        cache['mid_sink'] = M.DayBot2('tmp', BOT_SIZE['mid']).sink_depth('eyes')
    if SEG == 'bots3':
        tw = M.DayBot2('twin', BOT_SIZE['mid']).add_to(pk)
        bots['twin'] = tw
        cache['twin'] = D.Drop(tw, (2.2, 0.9, 0.0), away=(0.15, -1.0), f_hit=2, fall_h=0.4, speed=1.8, up=2.6,
                               spin=600.0)
    O = H.root((0, 0, 0))
    water, tips, gems, hero_a = [], [], [], []
    pens, stroke = [], []                 # 小机器人往板上添的那一笔（演示用：笔尖贴到板面上）
    boardq = []                           # 大板子正面四个角（M.board_corners，左上、右上、右下、左下），draw 里贴场记板板面
    for f in range(FRAMES):
        st.place(pk, f, gate=False)
        light_rig(pk, f)
        rings = []
        # 道具
        if pil is not None:
            pil.place(pk, f, pos=M.PILLOW_POS, yaw=M.PILLOW_YAW, dent=1.0, dent_at=M.PILLOW_DENT_AT)
        if SEG == 'wake':
            if f < 71:
                buzz = 0.012 * np.sin(2 * np.pi * f / 2.0) if f >= 54 else 0.0
                sink = -0.25 * sm((f - 67) / 3)       # 砸实（第 67 帧）以后才往下沉
                pk.xf(f, 'prop.phone', G.T((PHONE_A[0] + buzz, PHONE_A[1], sink)) @ G.R('Z', 20))
            pk.xf(f, 'prop.bigphone', G.T((2.3, 0.7, 0.0)) @ G.R('Z', 70) @
                  G.T((0, 0, 0.006 * max(np.sin(2 * np.pi * 8 * f / 24), 0))))
        if SEG == 'water':
            if f <= 41:                     # 气泡留到盖实那一帧（第 41 帧）
                pk.xf(f, 'prop.bubble', G.T(BUBBLE))
            if f > 41:                      # 盒子等气泡破了才出现，免得挡住前面「只露眼睛」那一下的脸
                pk.xf(f, 'prop.box', G.T((BOX_AT[0], BOX_AT[1], 0.20 - BOX_S)))
                ang = float(np.degrees(np.arcsin(0.15 * sm((f - 89) / 11) / (BOX_S + 0.03))))   # 跟着手往上掀 0.15 米
                hinge = (BOX_AT[0] + BOX_S / 2 + 0.015, BOX_AT[1], 0.20)
                pk.xf(f, 'prop.lid', G.T(hinge) @ G.R('Y', ang) @ G.T((-(BOX_S + 0.03), 0, 0)))
        if SEG == 'dash':
            pk.xf(f, 'prop.tall', G.T((TALL_AT[0], TALL_AT[1], 0.0)))
        if SEG in ('bots1', 'bots2'):
            at = (1.55, -0.45) if SEG == 'bots1' else (2.1, 0.35)
            bz = 0.006 * max(np.sin(2 * np.pi * 8 * f / 24), 0)
            pk.xf(f, 'prop.bigphone', G.T((at[0], at[1], bz)) @ G.R('Z', 60 if SEG == 'bots1' else 135))
        # 柿子
        if hero is not None:
            p, rt, kw = HERO[SEG](f, cache)
            info = hero.place(pk, f, p, rt, **kw)
            rings += [np.round(r, 4).tolist() for r in info['water']]
            tips.append([round(float(x), 4) for x in info['staff_tip']])
            gems.append([round(float(x), 4) for x in info['stamp']])
            hero_a.append(M.DayHero2.anchors(info))
        if SEG == 'bots1':
            if 'stand' not in cache:
                cache['stand'] = M.DayHero2('hero')
                cache['stand'].add_to(pk)
            cache['stand'].place(pk, f, P1['stand_up'], H.root((0.0, 0.0, 0.0), -90.0), blink=0.0)
        # 小机器人
        for k, kw in bots_at(f, cache).items():
            info = bots[k].place(pk, f, **kw)
            rings += [np.round(r, 4).tolist() for r in info.get('water', [])]
            if k == 'small' and 'board' in info:
                bw, bh, bt = info['board_size']
                pk.xf(f, 'prop.board', info['board'] @ G.S((bt, bw, bh)))
                bq = M.board_corners(info)
                boardq.append([bq.round(4).tolist(), [bw, bh]])
                if info.get('pen') is not None:
                    stroke.append(M.pen_on_board(info, lift=0.006).round(4).tolist())
        if len(boardq) <= f:
            boardq.append(None)
        pens.append(list(stroke))
        water.append(rings)
        cams = CAMS[SEG]
        eye, tgt, lens = cams.get(CAM, cams['wide'])
        pk.cam(f, G.look_at(eye, tgt), lens)
        pk.point_at(f, 'fill', (eye[0] + 0.5, eye[1] + 0.8, eye[2] + 0.6), 3.0)
    pk.extra['stage'] = st.dump()
    pk.extra['water'] = water
    pk.extra['targets'] = targets
    pk.extra['tips'] = tips
    pk.extra['gems'] = gems
    pk.extra['hero'] = hero_a
    pk.extra['pens'] = pens
    pk.extra['boardq'] = boardq
    if SEG == 'end':
        pk.extra['gem_target'] = [float(x) for x in cache['gem']]
        pk.extra['gem_px'] = list(cache['gem_px'])
    if SEG in ('water', 'dash'):
        s = cache['strike']
        pk.extra['strike'] = dict(f_hit=s.f_hit, f_land=s.f_land, tip_err=s.tip_err, target=[float(x) for x in s.target])
    return pk


def _cross(cv, p, r=0.07):
    """目标点：画一个品牌色十字加小圆，不被遮挡。"""
    p = np.asarray(p, float) + (0, 0, 0.004)
    a = np.linspace(0, 2 * np.pi, 25)
    ring = np.stack([p[0] + r * np.cos(a), p[1] + r * np.sin(a), np.full(25, p[2])], 1)
    cv.poly3d(ring, 2.0 * cv.k + 1, layer='ui', color=comp.ACCENT, occlude=False)
    for d in ((1, 0, 0), (0, 1, 0)):
        cv.line3d(p - np.array(d) * r * 1.6, p + np.array(d) * r * 1.6, 2.0 * cv.k + 1, layer='ui', color=comp.ACCENT,
                  occlude=False)


def draw(ctx, f, P, cv):
    Stage.load(ctx.extra['stage']).draw(cv, f, P)
    M.draw_waterline(cv, ctx.extra['water'][f], F0 + f)      # 正片里传全片帧号（或世界秒 t=），拆镜头时涟漪不跳
    for t in ctx.extra.get('targets', []):
        _cross(cv, t)
    bq = (ctx.extra.get('boardq') or [None] * (f + 1))[f]
    if bq is not None:                             # 演示用：照说明拿 M.board_corners 贴界面那一路的场记板板面（默认剔除背面）
        import day_ui as DU
        import day_ui2 as DU2
        tex = DU2.tex_clapper(10)
        (bw, bh) = bq[1]
        th = tex.shape[0] / float(tex.shape[1]) * bw   # 按贴图宽高比放在板面中间，上下各留 6%
        fit = min(1.0, 0.88 * bh / th)
        uw, vh = fit, fit * th / bh
        DU.decal(cv, P, DU.sub_quad(bq[0], ((1 - uw) / 2, (1 - vh) / 2, (1 + uw) / 2, (1 + vh) / 2)), 137, tex)
    pen = (ctx.extra.get('pens') or [[]] * (f + 1))[f]
    if len(pen) >= 2:
        cv.poly3d(pen, 3.0 * cv.k + 1, layer='ui', color=comp.ACCENT, occlude=True)
    if SEG == 'end' and CAM == 'wide':            # 演示用：片头牌字面在画面上的位置（品牌色细框，现读 props2 的 TITLE_*）
        q = M.title_quad(*SLEEP_CAM) * (cv.W / 1920.0)
        cv.poly2d(np.concatenate([q, q[:1]]), 1.5 * cv.k + 1, layer='ui', color=comp.ACCENT)
    hs = ctx.extra.get('hero') or []
    if hs:
        H.draw_glow(cv, hs[f])
    return dict(grain=0.03)


if __name__ == '__main__':
    # 不出图自查：逐帧重算一遍柿子 / 机器人，量穿插、水线、像素
    class _C:
        res, fps, name = (960, 540), 24, 'T_DAYMOVES2'
    pk = build(_C())
    ex = pk.extra
    print('段', SEG, '帧数', FRAMES, '有水线圈的帧', sum(1 for w in ex['water'] if w))
    cache = {}
    if 'strike' in ex:
        s = ex['strike']
        print('盖章 第 %d 帧 ◆尖误差 %.3f（tips 记录：%s 目标 %s）落水第 %d 帧' % (
            s['f_hit'], s['tip_err'], ex['tips'][s['f_hit']], s['target'], s['f_land']))
    if SEG == 'dash':
        # 柿子所有零件（含杖和 ◆）越过方块正面（x = 1.65）、落在方块范围里的最深处，逐帧
        x0, v = -3.0, 0.2
        sk = M.Strike((x0 + v * 16, 0.0, 0.0), HIT_DASH, 30, f_go=16, style='thrust', hold=4, over=0.3,
                      normal=(-1.0, 0.0, 0.0), face_r=None,
                      pre=lambda f: (H.gait('dash', v * f), H.root((x0 + v * f, 0, 0))))
        fx = TALL_AT[0] - TALL[0] / 2
        worst = []
        for f in range(FRAMES):
            p, rt, _ = sk.at(f)
            P = M.hero_pts(p, rt)
            m = (np.abs(P[:, 1]) < TALL[1] / 2) & (P[:, 2] > 0) & (P[:, 2] < TALL[2])
            d = float((P[m, 0] - fx).max()) if m.any() else -9.0
            worst.append(d)
        hold = range(sk.f_hit, sk.f_hit + 4)
        print('冲刺盖章：除了盖实那 4 帧，柿子任何零件越过方块正面最深 %+.3f 米（负 = 没碰到）；盖实那 4 帧最深 %+.3f；'
              '落水第 %d 帧，落地后（第 %d–%d 帧）离方块最近 %.3f 米' % (
                  max(d for f, d in enumerate(worst) if f not in hold), max(worst[f] for f in hold), sk.f_land,
                  sk.f_land, FRAMES - 1, -max(worst[sk.f_land:])))
        print('  逐帧（每 4 帧）：' + ' '.join('%d:%+.2f' % (f, worst[f]) for f in range(0, FRAMES, 4)))
    if SEG == 'water':
        sk = M.Strike((0.0, 0.0, -M.sink_depth(P2['hide_sub'])), (BUBBLE[0], BUBBLE[1], BUBBLE[2] + BUBBLE_R), 41,
                      f_go=34, style='down', hold=4)
        worst = []
        for f in range(34, 72):
            p, rt, _ = sk.at(f)
            P = M.hero_pts(p, rt)
            r = np.linalg.norm(P - np.array(BUBBLE), axis=1)
            worst.append((f, float(BUBBLE_R - r.min())))
        print('盖气泡：每帧柿子零件扎进气泡（球）最深（正 = 扎进去）：' + ' '.join('%d:%+.3f' % w for w in worst[::2]))
        print('  盖实以外的帧最深 %+.3f 米' % max(d for f, d in worst if not 41 <= f < 45))
        wl = [f for f in range(FRAMES) if ex['water'][f]]
        print('有水线圈的帧：%d–%d 之间 %d 帧；第 20 帧 %d 圈' % (wl[0], wl[-1], len(wl), len(ex['water'][20])))
    if SEG == 'end':
        cam = G.look_at(SLEEP_CAM[0], SLEEP_CAM[1])
        prj = lambda x: G.project(cam, SLEEP_CAM[2], (1920, 1080), np.atleast_2d(x))[0][0]
        quad = M.title_quad(*SLEEP_CAM)
        g = np.array(ex['gems'][40])
        h = np.array(ex['hero'][40]['head']) if 'head' in ex['hero'][40] else None
        print('片头牌字面四个角（1080p）', np.round(quad).tolist(), '中心', np.round(quad.mean(0)).tolist())
        print('片尾 ◆ 中心', np.round(g, 3), '目标', np.round(ex['gem_target'], 3), '差 %.3f' % np.linalg.norm(g - ex['gem_target']),
              '投影 1080p', np.round(prj(g), 1), 'gem_for_title 给的像素', np.round(ex['gem_px'], 1))
        hc = M._head_c(M.lie_raise(1.0, gem=np.array(ex['gem_target'])))
        print('◆ 离头中心 %.0f 像素（1080p）' % np.linalg.norm(prj(g) - prj(hc)))
        ys = [prj(np.array(ex['gems'][f]))[1] for f in range(40, 60)]
        print('手抖 ◆ 中心竖直像素（第 40–59 帧）：', [round(y - ys[0], 1) for y in ys])
    if SEG == 'wake':
        print('第 67 帧 ◆尖', ex['tips'][67], '目标', M.SMASH2_AT, '+ 手机厚', PHONE_SIZE[2])
        pv = []
        for f in (0, 12, 15, 18, 21, 24, 40, 44, 50, 56):
            p, rt, kw = hero_wake(f, {})
            R = M.rolled(p, kw.get('roll', 0.0), rt, kw.get('roll_on', 'water')) if kw.get('roll') else rt
            pc = G.xform(R, M._PIV)
            pv.append('%d:(%+.3f,%+.3f,%.3f) 头离枕头 %+.3f' % (f, pc[0], pc[1], pc[2], M.pillow_gap(p, R)))
        print('翻身时骨盆中心（世界）和头离枕头：', '；'.join(pv))
    if SEG == 'hero':
        mid, hit = M.back_bonk(np.array(ex['targets'][0]), H.root((0, 0, 0)))
        P = M.hero_pts(hit, H.root((0, 0, 0)), ('◆', '杖'))
        tmp = Pack(frames=1)
        bb = M.DayBot2('tmp', BOT_SIZE['big']).add_to(tmp)
        inf = bb.place(tmp, 0, pos=(-0.85, 0.45, 0), yaw=-60.0, action='peek', t=12 / 24, side=-1.0, out=1.0, spring=False)
        q = G.xform(np.linalg.inv(inf['M']), P)
        rr = mobs.egg_r(np.clip(q[:, 2], mobs.EGG_ZB, mobs.EGG_ZT))
        inside = (q[:, 2] > mobs.EGG_ZB) & (q[:, 2] < mobs.EGG_ZT) & (np.hypot(q[:, 0], q[:, 1]) < rr)
        dep = float((rr - np.hypot(q[:, 0], q[:, 1]))[inside].max()) if inside.any() else 0.0
        print('反手敲：目标 = 大号头顶上方 %.2f 米；杖和 ◆ 顶点 %d 个，进了大号蛋身的 %d 个，最深 %.3f 米' % (
            BONK_UP, len(P), int(inside.sum()), dep))
    if SEG == 'bots1':
        eye, tgt, lens = CAMS['bots1']['board']
        cam = G.look_at(eye, tgt)
        for f in (80, 100, 112, 119):
            C = np.array(ex['boardq'][f][0])
            xy, _ = G.project(cam, lens, (960, 540), C)
            cull = float(np.cross(C[3] - C[0], C[1] - C[0]) @ (np.array(eye) - C.mean(axis=0)))
            n = np.cross(C[3] - C[0], C[1] - C[0])
            facing = float(G.norm(n) @ G.norm(np.array(eye) - C.mean(axis=0)))
            print('第 %d 帧 board 机位：四个角投到半尺寸画面 %s；decal 剔除值 %+.3f（>0 才画），板面朝向和指向镜头的点积 %+.2f' % (
                f, ' '.join('(%d,%d)' % tuple(np.round(p)) for p in xy), cull, facing))
    if SEG == 'bots2':
        wl = [f for f in range(40, 70) if ex['water'][f]]
        print('第 40–69 帧有水线圈的帧：', wl)
