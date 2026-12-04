"""道具演示镜头（48 帧）：只用来验证 engine/props.py，不进正片。

  五样东西在水面上排成一排（从左到右：闹钟、手机、稿纸摞、摄像机、二维码牌），相机在 −Y 侧略俯。
  第 0–16 帧：依次从水里冒出来（带一点过冲回弹，曲线在这里给）
  第 16–35 帧：各演各的——闹钟狂响（加抖动线）、手机震动（加抖动线）、稿纸从 0.3 米长到 3 米再缩回、摄像机小灯一闪一闪
  第 36–47 帧：依次被压扁（2 帧）→ 停 1 帧 → 沉回水里（4 帧），第 47 帧全部沉没
  钟面上的两根指针是用 face() 的四个角贴上去的（演示贴字面怎么用）。

环境变量：
  PROPS_CAM=close   近一点的机位（细看剪影）；PROPS_CAM=wide 拉远看长到 3 米的稿纸
  PROPS_FACE=1      把每样东西的贴字面四个角用品牌色框描出来（核对角的位置）
"""
import os
import numpy as np
import geom as G
from pack import Pack
import comp
import ids
import props
from stage import Stage, Spray, light_rig

FRAMES = 48
CAM = os.environ.get('PROPS_CAM', 'main')
FACE_DEBUG = os.environ.get('PROPS_FACE', '') == '1'

CAMS = dict(
    main=((1.7, -4.0, 1.45), (1.7, 0.0, 0.5), 30.0),
    close=((1.7, -2.9, 1.0), (1.7, 0.0, 0.42), 26.0),
    wide=((1.7, -7.0, 2.3), (1.7, 0.0, 1.35), 30.0),
)
EYE, TGT, LENS = CAMS.get(CAM, CAMS['main'])

# (名字, 类, x, 对着相机再偏多少度, 冒出的起始帧, 压扁的起始帧)
ROW = [
    ('clock', props.Clock, 0.0, 22.0, 0, 36),
    ('phone', props.Phone, 0.78, 12.0, 3, 37),
    ('paper', props.PaperStack, 1.58, 28.0, 6, 38),
    ('camera', props.Camera, 2.42, 50.0, 9, 39),
    ('qr', props.QRBoard, 3.4, 0.0, 11, 40),
]
RISE_DUR = 5          # 冒出用几帧
SQ_DUR, SINK_DUR = 2, 4


def back_out(u, s=1.4):
    """过冲回弹：冲过 1 一点再落回 1。"""
    u = np.clip(u, 0.0, 1.0) - 1.0
    return float(1 + (s + 1) * u ** 3 + s * u ** 2)


def rise_of(f, f_up, f_sq):
    if f < f_up:
        return 0.0
    r = back_out((f - f_up) / RISE_DUR)
    f_sink = f_sq + SQ_DUR + 1
    if f >= f_sink:
        r = float(1 - G.ease_in((f - f_sink) / SINK_DUR, 2.0))
    return r


def squash_of(f, f_sq):
    if f < f_sq:
        return 1.0
    return float(1 - 0.4 * G.ease_out((f - f_sq) / SQ_DUR, 2.0))


def paper_h(f):
    up = G.smooth((f - 17) / 10.0)
    down = G.smooth((f - 30) / 5.0)
    return float(0.3 + 2.7 * up * (1 - down))


def acts(name, f):
    """这一帧各道具自己的动作参数。"""
    on = 16 <= f <= 35
    t = f / 24.0
    if name == 'clock':
        return dict(ring=1.0 if on else 0.0)
    if name == 'phone':
        return dict(buzz=1.0 if 18 <= f <= 34 else 0.0)
    if name == 'paper':
        return dict(height=paper_h(f), curl=1.0)
    if name == 'camera':
        return dict(lamp=props.blink(t, hz=3.0, low=0.12) if on else 0.25)
    return {}


def build(ctx):
    F = FRAMES
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=F)
    ids.apply_base(pk)
    st = Stage(seed=3)
    sp = Spray(seed=11)
    objs = {}
    for name, cls, x, off, f_up, f_sq in ROW:
        pos = (x, 0.0, 0.0)
        sp.emit((f_up + 1) / 24, pos=pos, direction=(0, 0, 1), n=10, speed=2.6, spread=40, size=0.55)
        sp.ripple((f_sq + SQ_DUR + 1) / 24, pos, r_max=0.8, life=0.7, power=0.7)
        objs[name] = cls(name, max_h=3.0) if cls is props.PaperStack else cls(name)
    st.add_to(pk)
    sp.add_to(pk)
    for o in objs.values():
        o.add_to(pk)

    per_frame = []
    for f in range(F):
        t = f / 24.0
        st.place(pk, f, t=t, gate=False)
        sp.place(pk, f, t, cam=EYE)
        light_rig(pk, f)
        rec = {}
        for name, cls, x, off, f_up, f_sq in ROW:
            pos = (x, 0.0, 0.0)
            kw = dict(pos=pos, yaw=props.yaw_to(pos, EYE, off), rise=rise_of(f, f_up, f_sq), squash=squash_of(f, f_sq), t=t)
            kw.update(acts(name, f))
            info = objs[name].place(pk, f, **kw)
            info['act'] = acts(name, f)
            rec[name] = props.jsonable(info)
        per_frame.append(rec)
        pk.cam(f, G.look_at(EYE, TGT), LENS)
    pk.extra['stage'] = st.dump()
    pk.extra['spray'] = sp.dump()
    pk.extra['props'] = per_frame
    return pk


def _quad_outline(cv, q):
    q = np.asarray(q)
    cv.poly3d(list(q) + [q[0]], max(1.5, 3.0 * cv.k), layer='ui', color=comp.ACCENT)
    cv.disc3d(q[0], 0.02, layer='ui', color=comp.ACCENT)          # 左上角加一个点，看得出顺序


def draw(ctx, f, P, cv):
    st = Stage.load(ctx.extra['stage'])
    st.draw(cv, f, P, reflect=False)
    Spray.load(ctx.extra['spray']).draw(cv, f)
    E = ctx.extra['props'][f]
    t = f / 24.0

    c = E['clock']
    if c['shown']:
        q = c['face']
        cen = props.quad(q, 0.5, 0.5)
        for (u, v), w in (((0.5 + 0.0, 0.5 - 0.36), 0.016), ((0.5 + 0.26, 0.5 + 0.1), 0.02)):   # 分针指 12、时针指 4
            cv.poly3d([cen, props.quad(q, u, v)], [w, w * 0.7], layer='ink_black', world_width=True)
        cv.disc3d(cen, 0.014, layer='ink_black')
        if c['act'].get('ring', 0) > 0:
            props.shake_lines(cv, c['face_c'], 0.2, t, n=3, seed=1)
    p = E['phone']
    if p['shown'] and p['act'].get('buzz', 0) > 0:
        props.shake_lines(cv, props.quad(p['face'], 0.5, 0.5), 0.17, t, n=2, seed=2)

    if FACE_DEBUG:
        for name, d in E.items():
            if d['shown']:
                _quad_outline(cv, d['face'])
                if name == 'qr':
                    _quad_outline(cv, d['label'])
    st.reflect(cv, f, P)
    return dict(grain=0.03)
