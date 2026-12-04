"""演示镜头：engine/day_ui.py 的平面件演一遍（72 帧），只用来验证，不进正片。

场景：夜里的水面（场地模块，不出门、不要月亮），几个临时方块（编号 90–96，只在这个演示镜头里用）：
  90 立着的板（二维码牌）   91 手机   92 一摞稿纸   93 最上面翘起的一张   94 前景方块（6–40 帧从右往左走过板前面）
  95 闹钟替身   96 头替身
时间表（帧）
  2–     任务栏从左上角滑进来；14 / 20 / 26 三个 ◇ 依次「叮」地亮成 ◆；38 一起变回 ◇（只淡变，不弹）
  6–     手机角标「99+」放大回弹冒出来；6–20 手机震动括号线
  0–47   闹钟替身周围的抖动弧线
  一直   板上贴二维码牌面（前景方块走过时被挡住一块）；翘起那张稿纸上贴「改」
  28–40  扫码光线从上扫到下（前景方块正好挡着一部分）
  30–47  头替身太阳穴上的品牌色怒筋
  48–71  日历撕页（t = (f - 48) / 24）
"""
import numpy as np
import geom as G
from pack import Pack
import ids
import day_ui as D
from stage import Stage, light_rig

FRAMES = 72
CAL0 = 48

STYLES = {
    90: dict(name='演示·立板', fill='white', outline=1.0, crease=1.0),
    91: dict(name='演示·手机', fill='black', outline=1.0, crease=0.6, t_lit=2.0),
    92: dict(name='演示·稿纸摞', fill='white', outline=1.0, crease=1.0),
    93: dict(name='演示·翘起的稿纸', fill='white', outline=1.0, crease=1.0),
    94: dict(name='演示·前景方块', fill='tone', hatch=50),
    95: dict(name='演示·闹钟替身', fill='white', outline=1.0, crease=1.0),
    96: dict(name='演示·头替身', fill='tone', hatch=30),
}

# 物体：尺寸（geom.box 的全长）、盒子中心（局部）、世界矩阵
BOARD, BOARD_C = (1.25, 0.07, 1.62), (0, 0, 0.81)
MB = G.T((0.85, 0.65, 0)) @ G.R('Z', -14)
PHONE, PHONE_C = (0.42, 0.07, 0.80), (0, 0, 0.40)
MP = G.T((-1.35, 0.15, 0)) @ G.R('Z', 15)
STACK, STACK_C = (0.62, 0.82, 0.30), (0, 0, 0.15)
MS = G.T((-0.35, 1.30, 0)) @ G.R('Z', 8)
SHEET, SHEET_C = (0.60, 0.80, 0.014), (0, 0.40, 0.007)         # 铰在近边上，远边翘起 26 度（纸面朝镜头）
MSH = G.T(G.xform(MS, (0, -0.40, 0.301))) @ G.R('Z', 8) @ G.R('X', 26)
OCC, OCC_C = (0.50, 0.50, 1.05), (0, 0, 0.525)
ALARM, ALARM_C = (0.26, 0.18, 0.32), (0, 0, 0.16)
MA = G.T((2.15, -0.70, 0)) @ G.R('Z', -20)
HEAD_C = np.array((-2.25, -0.25, 0.95))
EYE, TGT, LENS = (0.0, -4.7, 1.85), (-0.1, 0.35, 0.62), 30.0


def occ_x(f):
    """前景方块：6–40 帧从 x=2.3 往左走到 0.3（一路挡着板的一块，扫码时正好挡住光线中段），不挡手机和稿纸。"""
    return 2.3 - 2.0 * float(G.smooth((f - 6) / 34.0))


def build(ctx):
    F = FRAMES
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=F)
    ids.apply_base(pk)
    ids.register(pk, STYLES)
    st = Stage(seed=3, moon=False, lanes=())
    st.add_to(pk)
    pk.add('board', G.box(*BOARD, center=BOARD_C), id=90)
    pk.add('phone', G.box(*PHONE, center=PHONE_C), id=91)
    pk.add('stack', G.box(*STACK, center=STACK_C), id=92)
    pk.add('sheet', G.box(*SHEET, center=SHEET_C), id=93)
    pk.add('occ', G.box(*OCC, center=OCC_C), id=94)
    bells = [G.moved(G.sphere(0.07, 12, 6), G.T((sx, 0, 0.33))) for sx in (-0.09, 0.09)]
    pk.add('alarm', G.merge(G.box(*ALARM, center=ALARM_C), *bells), id=95)
    pk.add('head', G.merge(G.moved(G.capsule(0.45, 0.17, 0.15), G.T((0, 0, 0.12))), G.moved(G.sphere(0.25, 18, 9), G.T((0, 0, 0.83)))), id=96)
    for f in range(F):
        st.place(pk, f, gate=False)
        light_rig(pk, f)
        pk.xf(f, 'board', MB)
        pk.xf(f, 'phone', MP)
        pk.xf(f, 'stack', MS)
        pk.xf(f, 'sheet', MSH)
        pk.xf(f, 'occ', G.T((occ_x(f), -0.20, 0)))
        pk.xf(f, 'alarm', MA)
        pk.xf(f, 'head', G.T((HEAD_C[0], HEAD_C[1], 0)))
        pk.cam(f, G.look_at(EYE, TGT), LENS)
    pk.extra['stage'] = st.dump()
    return pk


def draw(ctx, f, P, cv):
    st = Stage.load(ctx.extra['stage'])
    st.draw(cv, f, P, reflect=False)
    # 贴图：板上的二维码牌面（被前景方块挡住的部分自动剪掉）、扫码光线、手机角标、稿纸上的「改」
    qr = D.tex_qr()
    card = D.box_patch(MB, BOARD, '-y', (0.5, 0.5), 1.12, qr, center=BOARD_C)
    D.decal(cv, P, card, 90, qr)
    D.scan(cv, P, D.sub_quad(card, D.QR_RECT), 90, (f - 28) / 12.0)
    badge = D.tex_badge()
    D.decal(cv, P, D.box_patch(MP, PHONE, '-y', (0.72, 0.12), 0.22, badge, center=PHONE_C), 91, badge, scale=D.pop(f - 6))
    gai = D.tex_gai()
    D.decal(cv, P, D.box_patch(MSH, SHEET, '+z', (0.5, 0.52), 0.46, gai, center=SHEET_C), 93, gai)
    # 小符号
    if 6 <= f < 21:
        D.buzz_lines(cv, G.xform(MP, (0, 0, 0.42)), f)
    if f < CAL0:
        D.ring_lines(cv, G.xform(MA, (0, 0, 0.2)), f)
    if 30 <= f < CAL0:
        D.anger(cv, HEAD_C + (0.16, -0.17, 0.10), f - 30)
    st.reflect(cv, f, P)
    # 任务栏：滑进来 → 依次亮 → 一起变回
    if f < 38:
        state = (D.ding(f - 14), D.ding(f - 20), D.ding(f - 26))
    else:
        state = (1 - D.ding(f - 38, 4),) * 3
    D.taskbar(cv, f - 2, state, pop=f < 38)
    # 日历撕页（盖着的时候任务栏藏起来，淡出时一起回来）
    D.calendar(cv, (f - CAL0) / 24.0)
    return dict(grain=0.03)
