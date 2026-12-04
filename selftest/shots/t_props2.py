"""道具二期演示镜头（72 帧）：只用来验证 engine/props2.py，不进正片。贴图全部用界面那一路的正式贴图（engine/day_ui2.py）。

  第 0–26 帧【睡觉布景，SLEEP_CAM 机位】：他枕着枕头躺在原点（枕头照 P2.PILLOW_LIE 摆，窝正对后脑勺；腰胸往脸那边弯
    LIE_BEND 度把头抬到窝里，用 P2.pillow_gap 现场二分），三只在脚那边睡成一排。
    片头大木牌第 0 帧已经在画面上三分之一里带速度线往下砸（P2.TITLE_FALL：带初速度，柱尖在水面上方、一点不进水），
    第 5 帧柱尖入水：大溅水、冲击环、镜头抖 0.15 秒；插住后晃两下立住，牌面朝着镜头往后仰；第 19–23 帧（0.2 秒）快速沉回水里，
    牌子和水面交接处画跑道形水线加涟漪。牌面贴 day_ui2.tex_title()。
  第 27–71 帧【五样东西一字排开，机位用 PROPS2_CAM 选】（从左到右：枕头、三脚架摄像机、场记板、纸塔、对话气泡）：
    b = 帧 − 27。
    b 2–8    枕头「噗」地冒出来（6 帧：第 2 帧整只腾空约 13 厘米，再落回压扁）；三脚架、场记板、纸塔、气泡依次冒出来
    b 10–16  枕头被（看不见的）头压出一个窝；录制灯一闪一闪，b 14 起越闪越慢（12 帧），b 26 灭（灯泡变成黑球）
    b 8–17   场记板张开再「咔」地合上（b 17 合上），b 19–28 再来一次（b 28 合上，板上「正」多一笔）
    b 10–18  纸塔从 0.3 米长到 3 米（顶上那张「改」跟着上去），长高后略晃
    b 12、16 气泡用尾巴尖去点纸塔脚，每点一下尾巴伸长、身子一颤；b 18–21 胀大一倍，b 23–26 胀到 3 倍并压在水面上被挤扁
              （压水那一圈画跑道形水线加涟漪）；左上角挂一块「甲方」头像牌（day_ui2.tex_jiafang，直径 info['avatar_d']）
    b 30     气泡被盖破：变成 16 颗泡沫往下落（落水各出一圈小涟漪），纸塔被盖在塔脚：最底下一截被打飞，上面一截截掉进水里，
              顶上的「改」12 帧内落水
    b 9–32   指甲盖小气泡（同一个类，scale 按 P2.bubble_scale_for 算：近景里「在吗」字高 ≥ 54 像素）飘在场记板右上角，
              b 14 尾巴点一下；场记板被盖扁时一起没
    b 32 / 33 三脚架摄像机、场记板被盖扁（贴上 day_ui2.tex_tuo「妥」，1 帧压扁、停 2 帧、4 帧沉完）；b 36 起枕头沉下去

环境变量：
  PROPS2_CAM=main（默认，全景）| lamp（录制灯近景）| clap（场记板近景）| bubble（气泡中近景）| tower（纸塔中景略俯）
            | avatar（大气泡近景：量「甲方」字高）| small（指甲盖小气泡近景：分镜第 5 段那组机位）
            | side（只影响前 27 帧：睡觉布景的侧面低机位，看头和枕头穿不穿）
            除 side 外只影响第 27 帧以后；前 27 帧默认是睡觉布景的 SLEEP_CAM。
  PROPS2_FACE=1  用橙框描出每块贴字面（左上角一个点），再用小橙点标出：落点、夹手点、头像牌挂点、尾巴尖、窝底、塔顶、灯心。

不出图自查：PYTHONPATH="<技能目录>/engine:." .venv/bin/python shots/t_props2.py
"""
import os
import numpy as np
import geom as G
from pack import Pack
import comp
import ids
import hero as H
import day_moves as DM
import day_ui as DU
import day_ui2 as D2
import props as PR
import props2 as P2
from stage import Stage, Spray, light_rig
from fx import FXSet

FRAMES = 72
FPS = 24.0
WHITE = (1.0, 1.0, 1.0)
CAM = os.environ.get('PROPS2_CAM', 'main')
FACE_DEBUG = os.environ.get('PROPS2_FACE', '') == '1'

# ---------------------------------------------------------------- 睡觉布景（照 shots/min_plan.py）
SLEEP_EYE, SLEEP_TGT, SLEEP_LENS = (2.6, -2.02, 3.45), (1.1, 0.39, 0.36), 30.0
SIDE_EYE, SIDE_TGT, SIDE_LENS = (-0.60, -2.9, 0.26), (-0.60, 0.0, 0.26), 35.0     # 侧面低机位（从他右手边平视）：看头和枕头
HERO_LIE = (0.0, 0.0)
BOT_SLEEP = dict(big=(1.6, 0.7), mid=(2.3, 0.7), small=(2.9, 0.7))
BOT_SIZE = dict(big=0.95, mid=0.80, small=0.62)
A_END = 27                           # 第 0–26 帧是睡觉布景

TB_SINK, TB_SINK_DUR = 19, 5

# ---------------------------------------------------------------- 一字排开
B0 = A_END
ROW = dict(pillow=(0.0, 0.0), tcam=(1.0, 0.0), clap=(2.0, 0.0), tower=(3.05, 0.0), bubble=(4.75, 0.25))

# 指甲盖小气泡：分镜第 5 段要「在吗」字高 ≥ 画面 1/10（半尺寸 54 像素）。这里按 lens 35、气泡字面离镜头 0.95 米、
# 目标 60 像素（留 6 像素余量）算 scale；small 机位就是这一组。
BS_POS, BS_UP = (2.55, -0.12, 0.72), 9
BS_LENS, BS_DIST, BS_CHAR = 35.0, 0.95, 60.0
BS_SCALE = round(P2.bubble_scale_for(BS_CHAR, BS_DIST, BS_LENS), 3)


def _small_eye():
    """small 机位：沿着朝向 main 机位的方向，离小气泡字面 BS_DIST 米。"""
    p = np.array(BS_POS, np.float64)
    c = p + np.array((0, 0, P2.BB_H / 2 * BS_SCALE))
    d = G.norm(np.array(CAMS0['main'][0]) - c)
    return tuple(c + d * (BS_DIST + P2.BB_D / 2 * BS_SCALE)), tuple(c)


CAMS0 = dict(
    main=((2.6, -6.9, 2.4), (2.6, 0.0, 1.05), 30.0),
    lamp=((1.6, -0.95, 1.08), (1.0, 0.0, 0.78), 32.0),
    clap=((2.18, -1.6, 0.62), (2.0, 0.0, 0.42), 32.0),
    bubble=((4.75, -4.4, 1.5), (4.75, 0.25, 0.75), 30.0),
    tower=((1.6, -5.2, 2.3), (3.05, 0.0, 1.45), 30.0),
    avatar=((4.55, -1.45, 0.62), (4.66, 0.25, 0.42), 30.0),
)
CAMS = dict(CAMS0)
CAMS['small'] = (*_small_eye(), BS_LENS)
EYE_B, TGT_B, LENS_B = CAMS.get(CAM, CAMS['main'])
YAW_EYE = CAMS0['main'][0]           # 道具朝向一律按 main 机位定（换机位只换看的角度，不换摆法）

PIL_POP = 2
TC_UP, TC_SMASH = 3, 32
CB_UP, CB_SMASH = 4, 33
TW_UP, TW_GROW0, TW_GROW1, TW_FALL = 5, 10, 18, 30
BB_UP, BB_POKES, BB_POP = 6, (12, 16), 30
SQ, HOLD, SINK = 1, 2, 4


def b_of(f):
    return f - B0


def ramp(x, a, b):
    return float(np.clip((x - a) / float(b - a), 0.0, 1.0))


def rise_up(b, b0, dur=5, over=1.4):
    if b < b0:
        return 0.0
    return P2.back_out((b - b0) / float(dur), over)


def smash_state(b, b0, low=0.55):
    """被盖扁：返回 (squash, rise 的倍数)。"""
    if b < b0:
        return 1.0, 1.0
    sq = 1.0 - (1.0 - low) * float(G.ease_out(min((b - b0 + 1) / float(SQ), 1.0), 2.0))
    k = 1.0
    if b > b0 + HOLD:
        k = 1.0 - float(G.ease_in(min((b - b0 - HOLD) / float(SINK), 1.0), 2.0))
    return sq, k


# ---------------------------------------------------------------- 躺在枕头上：腰胸往脸那边弯，把头抬到窝里（P2.pillow_gap 二分）
LIE_GAP = 0.004
_HEADS = ('head', 'hair', 'fruit', 'calyx')
_HP = None


def _head_parts():
    global _HP
    if _HP is None:
        h = H.Hero.__new__(H.Hero)
        h.name, h.idm, h.shade, h.sk = 'chk', H.IDS, False, DM.SK
        h._build_parts()
        _HP = h
    return _HP


def part_verts(pose, rt=None, keys=_HEADS):
    """这个姿势下几样零件的世界顶点 {零件名: (N,3)}（和渲染用的是同一套零件、同一个骨架解）。"""
    h = _head_parts()
    sol = H.Hero.solve(h, pose, rt, 0.0)
    out = {}
    for n, seg, m, i in h.rigid:
        k = n.split('.', 1)[1]
        if (keys is None or k in keys) and seg in sol['M']:
            out.setdefault(k, []).append(G.xform(sol['M'][seg], np.asarray(m['v'], np.float64)))
    return {k: np.concatenate(v) for k, v in out.items()}


def lie_pose(bend):
    return H._P(DM.POSES['lie'], spine=(0.0, bend, 0.0), chest=(0.0, bend, 0.0))


def fit_bend():
    lo, hi = -2.0, 20.0
    for _ in range(16):
        m = (lo + hi) / 2
        V = np.concatenate(list(part_verts(lie_pose(m)).values()))
        if P2.pillow_gap(V) < LIE_GAP:
            lo = m
        else:
            hi = m
    return round((lo + hi) / 2, 2)


# ---------------------------------------------------------------- 各道具每帧的参数
def title_kw(f):
    m = P2.TitleBoard.motion(f, P2.TITLE_HIT, f_sink=TB_SINK, sink=TB_SINK_DUR, **P2.TITLE_FALL)
    m.update(yaw=P2.TITLE_YAW, tilt=P2.TITLE_TILT)
    return m


def pillow_kw(f):
    if f < A_END:
        kw = dict(P2.PILLOW_LIE)
        kw['rise'] = 1.0
        return kw
    b = b_of(f)
    kw = dict(pos=ROW['pillow'], yaw=PR.yaw_to(ROW['pillow'], YAW_EYE, 35.0))
    kw.update(P2.Pillow.pop(b - PIL_POP))
    kw['dent'] = float(G.smooth(ramp(b, 10, 16))) * (1.0 - 0.6 * ramp(b, 24, 28))
    if b >= 36:
        kw['rise'] = 1.0 - float(G.ease_in(ramp(b, 36, 41), 2.0))
    return kw


def tcam_kw(f):
    b = b_of(f)
    sq, k = smash_state(b, TC_SMASH)
    t = b / FPS
    return dict(pos=ROW['tcam'], yaw=PR.yaw_to(ROW['tcam'], YAW_EYE, 48.0), rise=rise_up(b, TC_UP, 6) * k, squash=sq,
                lamp=P2.rec_blink(t, 14 / FPS, 26 / FPS))          # 默认参数：12 帧里越闪越慢再灭


def clap_kw(f):
    b = b_of(f)
    sq, k = smash_state(b, CB_SMASH)
    op = P2.Clapperboard.clap(b - 8) if b < 19 else P2.Clapperboard.clap(b - 19)
    return dict(pos=ROW['clap'], yaw=PR.yaw_to(ROW['clap'], YAW_EYE, 8.0), rise=rise_up(b, CB_UP, 5) * k, squash=sq,
                open=op, tilt=6.0)


def tower_kw(f):
    b = b_of(f)
    g = ramp(b, TW_GROW0, TW_GROW1)
    h = 0.3 + 2.7 * P2.back_out(g, 1.2) if g > 0 else 0.3
    sway = 0.06 * np.sin(2 * np.pi * (b - TW_GROW1) / 14.0) * ramp(b, TW_GROW1 - 2, TW_GROW1 + 2)
    kw = dict(pos=ROW['tower'], yaw=PR.yaw_to(ROW['tower'], YAW_EYE, 25.0), rise=rise_up(b, TW_UP, 5), height=h,
              curl=1.0, lean=(0.0, float(sway)), side=-60.0)
    if b >= TW_FALL:
        kw['fall'] = float(b - TW_FALL)
    return kw


def bubble_kw(f):
    b = b_of(f)
    sc = 1.0 + 1.0 * float(G.ease_out(ramp(b, 18, 21), 2.0)) + 1.0 * float(G.ease_out(ramp(b, 23, 26), 2.0))
    press = float(G.smooth(ramp(b, 23, 27)))
    z = 0.32 * (1.0 - ramp(b, 17, 21))
    kw = dict(pos=(ROW['bubble'][0], ROW['bubble'][1], z), yaw=PR.yaw_to(ROW['bubble'], YAW_EYE, 0.0),
              rise=rise_up(b, BB_UP, 6, 1.0), scale=sc, press=press)
    pk_ = 0.0
    for p0 in BB_POKES:
        pk_ += P2.Bubble.poke(b - p0)
    kw['poke'] = pk_
    return kw


BUB_TARGET = (3.3, -0.25, 0.25)       # 尾巴去点纸塔脚（略偏前）


def small_bubble_kw(f):
    b = b_of(f)
    if b < BS_UP or b >= CB_SMASH:
        return None
    u = (b - BS_UP) / 4.0
    sc = BS_SCALE * max(float(P2.back_out(min(u, 1.0), 2.2)), 0.05)
    return dict(pos=BS_POS, yaw=PR.yaw_to(BS_POS, YAW_EYE, 0.0), scale=sc, tail_dir=-55.0, tail_len=1.2,
                poke=P2.Bubble.poke(b - 14))


def build(ctx):
    F = FRAMES
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=F)
    ids.apply_base(pk)
    st = Stage(seed=3, moon=False, lanes=(), far=False)
    sp = Spray(seed=17)
    fx = FXSet(29, name='fx')

    # ---- 构造、登记都只做一次（add_to 在逐帧循环外面）
    tb = P2.TitleBoard('tb')
    pil = P2.Pillow('pil')
    tc = P2.TripodCamera('tc')
    cb = P2.Clapperboard('cb')
    tw = P2.PaperTower('tw')
    bb = P2.Bubble('bb')
    bs = P2.Bubble('bs')
    fm = P2.Foam('fm', n=16, seed=5)

    # ---- 水花和特效（都要在 add_to 之前登记）
    tb_info0 = tb.info((P2.TITLE_AT[0], P2.TITLE_AT[1], 0.0), **title_kw(P2.TITLE_HIT))
    P2.title_splash(sp, fx, P2.TITLE_HIT, P2.TITLE_HIT / FPS, tb_info0, toward=(-0.3, 0.1))
    sp.ripple((TB_SINK + 2) / FPS, tb_info0['impact'], r_max=1.6, life=0.8, power=0.7, rings=2)    # 牌子沉下去那一圈涟漪
    for name, b0 in (('pillow', PIL_POP), ('tcam', TC_UP), ('clap', CB_UP), ('tower', TW_UP), ('bubble', BB_UP)):
        p = ROW[name]
        sp.emit((B0 + b0 + 1) / FPS, (p[0], p[1], 0.0), direction=(0, 0, 1), n=10, speed=2.6, spread=40, size=0.55, ring=False)
        sp.ripple((B0 + b0 + 1) / FPS, (p[0], p[1], 0.0), r_max=0.8, life=0.7, power=0.7, rings=2)
    for name, b0 in (('tcam', TC_SMASH), ('clap', CB_SMASH)):
        p = ROW[name]
        sp.splash((B0 + b0) / FPS, (p[0], p[1], 0.0), scale=0.38)
        fx.ring(B0 + b0, (p[0], p[1], 0.0), r0=0.12, r1=1.3, life=8, width=0.10, power=1.0, color=WHITE)
    p = ROW['tower']
    sp.splash((B0 + TW_FALL + 6) / FPS, (p[0], p[1], 0.0), scale=0.7)
    fx.ring(B0 + TW_FALL, (p[0], p[1], 0.0), r0=0.15, r1=1.6, life=9, width=0.12, power=1.0, color=WHITE)
    # 气泡破：在气泡这一帧的中心炸出泡沫
    kwp = bubble_kw(B0 + BB_POP - 1)
    pos = kwp.pop('pos')
    binf = bb.info(pos, **kwp)
    sc = kwp['scale']
    c = np.asarray(binf['center'], np.float64)
    fm.burst(B0 + BB_POP, c, (P2.BB_W * sc * 1.1, P2.BB_D * sc, P2.BB_H * sc * 0.8), scale=sc)
    for fl, q in fm.landings():
        if fl < F:
            sp.ripple(fl / FPS, q, r_max=0.28, life=0.5, power=0.55, rings=1)
    fx.ring(B0 + BB_POP, (c[0], c[1], 0.0), r0=0.3, r1=2.4, life=8, width=0.12, power=0.8, color=WHITE)

    st.add_to(pk)
    sp.add_to(pk)
    fx.add_to(pk)
    for o in (tb, pil, tc, cb, tw, bb, bs):
        o.add_to(pk)
    fm.add_to(pk)

    hero = DM.DayHero('hero', fruit_light=2.5)
    hero.add_to(pk)
    bots = {k: DM.DayBot(k, BOT_SIZE[k]).add_to(pk) for k in BOT_SLEEP}
    wind = H.gusty()
    rt = H.root((HERO_LIE[0], HERO_LIE[1], 0.0), 0.0)
    bend = fit_bend()
    pose = lie_pose(bend)
    hero.reset(pose, rt, wind, frames=40)

    side = CAM == 'side'
    rec, heroes, cams = [], [], []
    for f in range(F):
        t = f / FPS
        st.place(pk, f, t=t, gate=False, far=False)
        light_rig(pk, f)
        E = {}
        if f < A_END:
            if side:
                eye, tgt, lens = np.array(SIDE_EYE), np.array(SIDE_TGT), SIDE_LENS
            else:
                eye, tgt, lens = np.array(SLEEP_EYE), np.array(SLEEP_TGT), SLEEP_LENS
            sh = fx.shake(f)
            eye, tgt = eye + sh, tgt + sh
            info = hero.place(pk, f, pose, rt, wind=wind, cape='hold', blink=1.0)
            heroes.append(H.Hero.anchors(info))
            for k, p in BOT_SLEEP.items():
                bots[k].place(pk, f, pos=(p[0], p[1], 0.0), yaw=-100.0, action='sit', t=30.0 + t, eye='line', glow=0.35)
            kw = title_kw(f)
            E['tb'] = tb.place(pk, f, (P2.TITLE_AT[0], P2.TITLE_AT[1], 0.0), t=t, **kw)
            kw = pillow_kw(f)
            E['pil'] = pil.place(pk, f, kw.pop('pos'), t=t, **kw)
        else:
            heroes.append(None)
            eye, tgt, lens = np.array(EYE_B), np.array(TGT_B), LENS_B
            for nm, o, fn in (('pil', pil, pillow_kw), ('tc', tc, tcam_kw), ('cb', cb, clap_kw), ('tw', tw, tower_kw)):
                kw = fn(f)
                E[nm] = o.place(pk, f, kw.pop('pos'), t=t, **kw)
            b = b_of(f)
            if b < BB_POP:
                kw = bubble_kw(f)
                pos = kw.pop('pos')
                kw.update(bb.tail_to(pos, BUB_TARGET, yaw=kw['yaw'], scale=kw['scale'], rise=kw['rise'], press=kw['press'],
                                     reach=0.9 if kw['poke'] <= 0.05 else 1.0))
                E['bb'] = bb.place(pk, f, pos, t=t, **kw)
            kw = small_bubble_kw(f)
            if kw is not None:
                E['bs'] = bs.place(pk, f, kw.pop('pos'), t=t, **kw)
            fm.place(pk, f)
        sp.place(pk, f, t, cam=eye)
        pk.cam(f, G.look_at(eye, tgt), lens)
        cams.append([list(map(float, eye)), list(map(float, tgt)), float(lens)])
        rec.append({k: PR.jsonable(v) for k, v in E.items()})
    pk.extra['stage'] = st.dump()
    pk.extra['spray'] = sp.dump()
    pk.extra['fx'] = fx.dump()
    pk.extra['props2'] = rec
    pk.extra['heroes'] = [PR.jsonable(h) if h else None for h in heroes]
    pk.extra['cams'] = cams
    pk.extra['bend'] = bend
    return pk


def _dot(cv, p, r=0.025):
    if p is not None:
        cv.disc3d(np.asarray(p, np.float64), r, layer='ui', color=comp.ACCENT, occlude=False)


def _outline(cv, q):
    q = np.asarray(q, np.float64)
    cv.poly3d(list(q) + [q[0]], max(1.5, 3.0 * cv.k), layer='ui', color=comp.ACCENT, occlude=False)
    _dot(cv, q[0], 0.02)


def _avatar(cv, P, d):
    """在气泡左上角贴一块「甲方」圆头像牌（正式贴图 day_ui2.tex_jiafang，直径 = info['avatar_d']，贴在字面那个平面上）。"""
    av = np.asarray(d['avatar'], np.float64) + np.asarray(d['normal'], np.float64) * 0.01
    q = DU.quad(av, d['right'], d['up'], d['avatar_d'], d['avatar_d'])
    DU.decal(cv, P, q, None, D2.tex_jiafang())


def _tuo(cv, P, center, right, up, size, ids_):
    """「妥」印（正式贴图 day_ui2.tex_tuo）贴在被盖的东西上，只贴在这几个编号的像素上。"""
    q = DU.quad(center, right, up, size, size)
    DU.decal(cv, P, q, ids_, D2.tex_tuo(), bias=0.3)


def draw(ctx, f, P, cv):
    st = Stage.load(ctx.extra['stage'])
    st.draw(cv, f, P, reflect=False)
    Spray.load(ctx.extra['spray']).draw(cv, f)
    a = ctx.extra['heroes'][f]
    if a:
        H.draw_glow(cv, a)
    E = ctx.extra['props2'][f]
    t = f / FPS
    b = f - B0

    d = E.get('tb')
    if d and d['shown']:
        tt = D2.tex_title()
        DU.decal(cv, P, P2.fit_quad(d['face'], tt), P2.ID_SCREEN, tt)
        P2.title_speed_lines(cv, d, f, seed=3)
        if f >= P2.TITLE_HIT:
            wl = d['waterline']
            D2.waterline(cv, P, wl['c'], wl['r'], t=t)                     # 柱子入水：圆水线（day_ui2）
            P2.waterline(cv, d.get('waterline_seg'), f, width=4.0, t=t)    # 牌子沉到水面：跑道形水线
    d = E.get('pil')
    if d and d['shown'] and f >= A_END:
        P2.waterline(cv, d.get('waterline_seg'), f, seed=2)
    d = E.get('tc')
    if d and d['shown']:
        P2.waterline(cv, d['waterline'], f, seed=3, width=2.0)
        if b >= TC_SMASH:
            M = np.asarray(cv.cam, np.float64)
            _tuo(cv, P, np.asarray(d['lens'], np.float64), M[:3, 0], M[:3, 1], 0.26, [P2.ID_DARK, P2.ID_SHELL, P2.ID_SCREEN])
    d = E.get('cb')
    if d and d['shown']:
        cl = D2.tex_clapper(10 if b < 28 else 11)
        DU.decal(cv, P, P2.fit_quad(d['face'], cl), P2.ID_SCREEN, cl)
        P2.waterline(cv, d.get('waterline_seg'), f, seed=4, t=t)
        if b >= CB_SMASH:
            q = np.asarray(d['face'], np.float64)
            r_, u_ = G.norm(q[1] - q[0]), G.norm(q[0] - q[3])
            _tuo(cv, P, q.mean(axis=0), r_, u_, 0.30, [P2.ID_SCREEN, P2.ID_DARK, P2.ID_FRAME])
    d = E.get('tw')
    if d and d['shown']:
        if d.get('sheet') is not None:
            DU.decal(cv, P, DU.sub_quad(d['face'], (0.06, 0.06, 0.94, 0.94)), P2.ID_FACE, DU.tex_gai())
        wl = d['waterline']
        if b < TW_FALL + 8:
            D2.waterline(cv, P, wl['c'], wl['r'], t=t)
    for k in ('bb', 'bs'):
        d = E.get(k)
        if d and d['shown']:
            zt = D2.tex_zaima(bubble=False)
            DU.decal(cv, P, P2.fit_quad(d['face'], zt), P2.ID_BUBBLE, zt)
            _avatar(cv, P, d)
            if k == 'bb':
                P2.waterline(cv, d.get('waterline_seg'), f, width=4.0, t=t)       # 压在水面上：跑道形水线

    if FACE_DEBUG:
        for k, d in E.items():
            if not d or not d['shown']:
                continue
            if np.abs(np.asarray(d['face'])).sum() > 0:
                _outline(cv, d['face'])
            for key in ('impact', 'grip_l', 'grip_r', 'avatar', 'tail_tip', 'head_at', 'lamp', 'hinge'):
                if key in d and d[key] is not None:
                    _dot(cv, d[key])
            if k == 'tw':
                _dot(cv, d['top'])

    F = FXSet.load(ctx.extra['fx'])
    F.draw(cv, f)
    cfg = dict(grain=0.03)
    cfg.update(F.cfg(f))
    st.reflect(cv, f, P)
    return cfg


if __name__ == '__main__':
    # 不出图自查：片头牌每帧的位置、字高、柱尖；枕头和头；纸塔顶纸落水；录制灯；气泡字高；泡沫数
    class _C:
        res, fps, name, extra = (960, 540), 24, 'T_PROPS2', {}
    pk = build(_C())
    res = (960, 540)
    tk = P2.title_ink()
    print('片名贴图每个字墨迹高 / 整张高：', ' '.join('%.3f' % e for e in tk['each']), ' 最矮（不算「一」）%.3f' % tk['min'])
    print('TITLE_AT', P2.TITLE_AT, 'YAW', P2.TITLE_YAW, 'TILT', P2.TITLE_TILT, 'FALL', P2.TITLE_FALL)
    Mc = G.look_at(SLEEP_EYE, SLEEP_TGT)
    for f in range(0, A_END):
        d = pk.extra['props2'][f].get('tb')
        if not d or not d['shown']:
            print('f%02d 牌子不在' % f)
            continue
        q = P2.fit_quad(d['face'], aspect=tk['aspect'])
        px, _ = G.project(Mc, SLEEP_LENS, res, q)
        pl, _ = G.project(Mc, SLEEP_LENS, res, np.array(d['plate']))
        fh = 0.5 * (np.linalg.norm(px[3] - px[0]) + np.linalg.norm(px[2] - px[1]))
        seg = d.get('waterline_seg')
        print('f%02d 字面中心 (%4.0f,%4.0f)  牌子 y %4.0f–%4.0f  最矮的字约 %.0f 像素  speed %.3f  柱尖 z %+.3f  插住 %s  牌子水线 %s' % (
            f, px[:, 0].mean(), px[:, 1].mean(), pl[:, 1].min(), pl[:, 1].max(), fh * tk['min'], d['speed'],
            d['tip'][2], 'Y' if f >= P2.TITLE_HIT else '-', ('长 %.2f 宽 %.2f' % (2 * (seg['r'] - seg['w']) + 2 * seg['w'], 2 * seg['w'])) if seg else '-'))
    bend = pk.extra['bend']
    V = part_verts(lie_pose(bend))
    print('躺姿腰胸各弯 %.2f 度；头、头发、柿子离枕头顶面（负 = 扎进去）：' % bend,
          '  '.join('%s %+.3f' % (k, P2.pillow_gap(v)) for k, v in V.items()))
    Vb = part_verts(lie_pose(bend), keys=None)
    hit = [(k, P2.pillow_gap(v)) for k, v in Vb.items() if P2.pillow_gap(v) < 9]
    print('全身在枕头正上方的零件：', '  '.join('%s %+.3f' % kv for kv in hit))
    V0 = np.concatenate(list(part_verts(DM.POSES['lie']).values()))
    print('平躺（day_moves 的 lie）时头要整体抬 %.3f 米；PILLOW_HEAD_LIFT = %.3f；窝底离水 PILLOW_HEAD_Z = %.3f' % (
        -P2.pillow_gap(V0), P2.PILLOW_HEAD_LIFT, P2.PILLOW_HEAD_Z))
    lowest = np.concatenate(list(V.values()))
    print('后脑勺最低点（世界）', lowest[np.argmin(lowest[:, 2])].round(3))
    for a in range(0, 7):
        kw = P2.Pillow.pop(a)
        print('枕头冒出第 %d 帧 rise %.2f stretch %.2f 底面离水 %+.3f 米' % (a, kw['rise'], kw['stretch'],
                                                                  P2.Pillow('x').info((0, 0, 0), **kw)['base'][2]))
    # 纸塔顶纸
    land = None
    for a in range(0, 40):
        kw = tower_kw(B0 + TW_FALL + a)
        inf = P2.PaperTower('tw').info(kw.pop('pos'), **kw)
        if inf['sheet'] is None:
            land = a
            break
    print('纸塔塌了以后顶纸第 %s 帧落进水里' % land)
    s = ''.join('#' if P2.rec_blink(b / FPS, 14 / FPS, 26 / FPS) > 0 else '.' for b in range(2, 32))
    print('录制灯 b2–31（# 亮）：', s[:12] + '|' + s[12:24] + '|' + s[24:])
    print('泡沫个数（整个包）', sum(1 for o in pk.objects if o['id'] == P2.ID_FOAM))
    print('小气泡 scale %.3f（lens %.0f、离镜头 %.2f 米，预计「在吗」字高 %.0f 像素）' % (BS_SCALE, BS_LENS, BS_DIST, BS_CHAR))
    fpx = 30 / 36 * 960
    print('大气泡 scale 1：头像牌直径 %.2f 米；lens 30 时离镜头 ≤ %.2f 米「甲方」字高才 ≥ 45 像素' % (
        P2.BB_AVATAR_D, fpx * P2.BB_AVATAR_D * 0.296 / 45))
    # 纸塔 sheet=False + TopSheet.place_M 接手：位置要和纸塔自己摆的那张一模一样
    import pack as _pk
    for kw in (dict(height=3.0), dict(height=3.0, fall=5.0, side=-60.0)):
        a1 = P2.PaperTower('tw2').info((3.0, 0.0, 0.0), yaw=20.0, **kw)
        a2 = P2.PaperTower('tw2').info((3.0, 0.0, 0.0), yaw=20.0, sheet=False, **kw)
        q = G.xform(np.asarray(a2['sheet_M']), P2.TopSheet('ts')._face_local()[1])
        print('纸塔 %s：sheet=False 时 info[sheet] = %s；TopSheet 按 sheet_M 摆的四个角和纸塔自带那张差 %.6f 米' % (
            kw, a2['sheet'], np.abs(q - np.asarray(a1['face'])).max()))
    # 泡沫总数上限按整个包算：炸两次各 12 颗 → add_to 报错
    pk2 = _pk.Pack(res=(960, 540), fps=24, frames=4)
    fa, fb = P2.Foam('fa', n=12), P2.Foam('fb', n=12)
    fa.burst(1, (0, 0, 0.5), (0.6, 0.3, 0.5))
    fb.burst(2, (1, 0, 0.5), (0.6, 0.3, 0.5))
    fa.add_to(pk2)
    try:
        fb.add_to(pk2)
        print('泡沫上限：没拦住（错）')
    except AssertionError as e:
        print('泡沫上限：两只 Foam 共 24 颗，第二只 add_to 时报错 →', e)
    print('物体数', len(pk.objects))
