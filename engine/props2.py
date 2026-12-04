"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

道具二期（《超级个体的一天》1 分钟版用）：片头大木牌、枕头、三脚架摄像机、场记板、对话气泡（带泡沫雨）、纸塔（加一张单独的顶纸）。
纯 numpy，不碰 Blender。写法、坐标、place / face / root / info 的约定全部照 engine/props.py（看那边的文件头），
摄像机机身这些现成网格直接从 props.py 拿来用，props.py 本身一个字节不动。

编号（只用 100–115 里的 100–109，110–115 留空）：
  100  白壳（tone：亮处留白、暗处排线）       摄像机镜头筒
  101  黑件（black：涂黑，亮处出白排线）      牌子底板和柱子、三脚架、摄像机机身 / 提手 / 灯座、场记板板身、拍板条黑段
  102  贴字面（white：永远留白）               纸塔顶上翘起的那张（和单独的 TopSheet）、片头牌白字面（TitleBoard(face='white') 时）
  103  纯黑面（不出白排线）                    片头牌字面（默认，片名贴图整块盖在上面）、场记板黑板面、摄像机镜片、录制灯灭了的灯泡
  104  白边框（white）                         场记板白边框、拍板条白段
  105  枕头（tone，排线稀）
  106  气泡（tone，只有很暗的背光面才排线）    气泡身子和尾巴同一个编号（接缝处不画线）
  107 / 108  纸塔甲 / 乙（一张一张交替，每张 6.25 厘米厚，交界出细层线；背光面只排线不涂黑）
  109  泡沫小球（white）
  录制灯亮着时是发光体（glow=True，编号 0），只进光层，颜色固定柿子橙。

坐标约定照 README / props.py：世界 Z 朝上、米。道具局部坐标：原点在底面中心（立在水面上时 z=0），
  **+X 是正面**（牌面、字面、镜头都朝 +X），从正面看 +Y 是右手边，+Z 朝上。yaw（度）= 绕 Z 转：0 = 正面朝 +X，
  -90 = 正面朝 -Y（主机位那一侧）。要正面对着相机用 props.yaw_to(pos, eye)。

七个类的统一用法（和 props 一样，只多一个 scale）：
  import props2 as P2
  b = P2.Bubble('b1').add_to(pk)                    # build 里构造、登记一次（名字区分，同一种东西放几个都行）
  for f in range(F):
      info = b.place(pk, f, pos, yaw=0, rise=1, squash=1, t=f/24, scale=1, **动作参数)   # 每帧摆
  quad, fid = b.face(pos, yaw=0, rise=1, squash=1, t=f/24, scale=1, which=None, **动作参数)
  rise    0 = 整个在水下（这一帧不摆），1 = 完全冒出，可以大于 1（过冲）。
  squash  1 = 原样，0.55 = 压扁（底面不动，横向略胀）。压扁后把 rise 降到 0 = 被盖扁沉回水里。
  scale   整体放大缩小（气泡从 1 倍胀到 3–4 倍、指甲盖小气泡用它；别的道具一般不用）。
  info 公共字段：base 底面中心、top 顶面中心、center、height（已乘 squash 和 scale）、face 贴字面四个角（左上、右上、右下、左下，
    从正面看）、face_id、shown、waterline（圆水线 dict(c, r)），扁长的东西另有 waterline_seg（贴着轮廓的跑道形水线），
    以及各类自己的几样（见各类说明）。放进 pk.extra 前用 props.jsonable(info)。

二维小工具（镜头 draw 里用）：waterline（圆 / 跑道形水线 + 涟漪）、title_speed_lines（片头牌下砸的速度线）、
  fit_quad（贴图按自己的宽高比放进一块贴字面，不拉变形）。
时间小工具：TitleBoard.motion（带初速度下砸 → 立住 → 沉）、Pillow.pop（噗地冒出来）、rec_blink（录制灯越闪越慢到灭）、
  Bubble.poke（尾巴尖点一下）、Bubble.tail_to（尾巴尖对准一个点）、Foam（泡沫雨）。
随机数全用固定种子，同一帧出两次一模一样。
"""
import zlib
import numpy as np
import geom as G
import comp
import ids
import props as PR
from mobs import bevel_box
from fx import toss_plan, toss_at, GRAV

FPS = 24.0
ACCENT = comp.ACCENT

# ================================================================ 编号与样式（照抄 props.py 的样式）

ID_SHELL, ID_DARK, ID_FACE, ID_SCREEN, ID_FRAME = 100, 101, 102, 103, 104
ID_PILLOW, ID_BUBBLE, ID_TOWER_A, ID_TOWER_B, ID_FOAM = 105, 106, 107, 108, 109
ID_GLOW = 0
FOAM_MAX = 20                  # 整个镜头（一个场景包）里泡沫小球最多几个

STYLES = {
    ID_SHELL: dict(name='道具二·白壳', fill='tone', hatch=35.0, t_lit=0.45, t_mid=0.24, t_dark=0.08),
    ID_DARK: dict(name='道具二·黑件', fill='black', hatch=28.0, t_lit=0.55, crease=0.8),
    ID_FACE: dict(name='道具二·贴字面', fill='white', outline=1.0, crease=0.0),
    ID_SCREEN: dict(name='道具二·纯黑面', fill='black', t_lit=9.0, crease=0.0),
    ID_FRAME: dict(name='道具二·白边框', fill='white', outline=1.0, crease=0.0),
    ID_PILLOW: dict(name='枕头', fill='tone', hatch=25.0, t_lit=0.42, t_mid=0.20, t_dark=0.06, crease=0.5),
    ID_BUBBLE: dict(name='对话气泡', fill='tone', hatch=30.0, t_lit=0.22, t_mid=0.09, t_dark=0.03, crease=0.0),
    # 纸塔：背光面只排线、不整面涂黑（t_dark 给负数 = 再暗也到不了实黑），读成一根白纸柱，不是一摞黑白方盒
    ID_TOWER_A: dict(name='纸塔·甲', fill='tone', hatch=20.0, t_lit=0.30, t_mid=0.10, t_dark=-0.12, crease=0.6, line_k=0.75),
    ID_TOWER_B: dict(name='纸塔·乙', fill='tone', hatch=20.0, t_lit=0.30, t_mid=0.10, t_dark=-0.12, crease=0.6, line_k=0.75),
    ID_FOAM: dict(name='泡沫', fill='white', outline=1.0, crease=0.0),
}

SINK_PAD = PR.SINK_PAD         # rise=0 时最高点再往水下多沉 3 厘米
BULGE = PR.BULGE               # 压扁时横向胀开
yaw_to, quad, jsonable = PR.yaw_to, PR.quad, PR.jsonable


def apply(pk):
    """把本模块全部样式登记进场景包（add_to 会自动调）。只登记 100–109，不碰 props.py 的 90–95。"""
    ids.register(pk, STYLES)


def back_out(u, s=1.4):
    """过冲回弹：u 0..1，冲过 1 一点再落回 1（和 t_props 里的一样）。"""
    u = float(np.clip(u, 0.0, 1.0)) - 1.0
    return float(1 + (s + 1) * u ** 3 + s * u ** 2)


# ================================================================ 几何小工具

_YZX = PR._YZX                  # 多边形在 XY、沿 Z 拉厚 → 道具局部：x → Y、y → Z、厚度 → X（正面朝 +X）


def _slab(poly_yz, x0, x1):
    """在 YZ 平面里的一个凸多边形，沿 X 从 x0 拉到 x1（硬边）。"""
    return G.moved(G.prism(poly_yz, x0, x1), _YZX)


def _clip(poly, a, b, c):
    """凸多边形 poly（(u, v) 点列）只留 a·u + b·v + c ≥ 0 的那一半。"""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = np.asarray(poly[i], float), np.asarray(poly[(i + 1) % n], float)
        sp, sq = a * p[0] + b * p[1] + c, a * q[0] + b * q[1] + c
        if sp >= 0:
            out.append(tuple(p))
        if (sp >= 0) != (sq >= 0):
            k = sp / (sp - sq)
            out.append(tuple(p + (q - p) * k))
    return out


def _stripes(L, h, pitch, slant):
    """拍板条上的斜条纹：长 L（u 方向）、高 h（v 方向）的长条，按 u − slant·v = 常数 切成一条条，返回 [(多边形, 第几条)]。"""
    rect = [(0, 0), (L, 0), (L, h), (0, h)]
    lo = min(0.0, -slant * h)
    hi = max(L, L - slant * h)
    out, k, c = [], 0, lo - pitch
    while c < hi:
        p = _clip(rect, 1.0, -slant, -c)                 # u − slant·v ≥ c
        p = _clip(p, -1.0, slant, c + pitch) if p else p  # u − slant·v ≤ c + pitch
        if len(p) >= 3 and abs(_area(p)) > 1e-6:
            out.append((p, k))
            k += 1
        c += pitch
    return out


def _area(p):
    p = np.asarray(p, float)
    return 0.5 * float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))


def _grid_mesh(nu, nv, flip=False):
    f = G.grid_faces(nu, nv)
    return f[:, ::-1].copy() if flip else f


def sub_quad(corners, rect):
    """四边形里的一块：rect = (u0, v0, u1, v1) 按比例（从左到右、从上到下）。和 day_ui.sub_quad 一样。"""
    C = np.asarray(corners, np.float64).reshape(4, 3)

    def P(a, b):
        top = C[0] + (C[1] - C[0]) * a
        bot = C[3] + (C[2] - C[3]) * a
        return top + (bot - top) * b
    u0, v0, u1, v1 = rect
    return np.array([P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)])


def fit_quad(corners, tex=None, aspect=None, fill=1.0):
    """把一张贴图按它自己的宽高比放进一块贴字面（居中、不拉变形、两边或上下留空），返回新的四个角，直接给 day_ui.decal。
    tex = RGBA 贴图（取它的宽高比），或者直接给 aspect = 宽 / 高。fill<1 再整体缩一点（留边）。
      例：tt = D2.tex_title(); D.decal(cv, P, P2.fit_quad(info['face'], tt), P2.ID_SCREEN, tt)"""
    C = np.asarray(corners, np.float64).reshape(4, 3)
    if aspect is None:
        aspect = float(tex.shape[1]) / float(tex.shape[0])
    qw = 0.5 * (np.linalg.norm(C[1] - C[0]) + np.linalg.norm(C[2] - C[3]))
    qh = 0.5 * (np.linalg.norm(C[3] - C[0]) + np.linalg.norm(C[2] - C[1]))
    qa = qw / max(qh, 1e-9)
    if aspect >= qa:
        fw, fh = 1.0, qa / aspect
    else:
        fw, fh = aspect / qa, 1.0
    fw, fh = fw * float(fill), fh * float(fill)
    return sub_quad(C, ((1 - fw) / 2, (1 - fh) / 2, (1 + fw) / 2, (1 + fh) / 2))


# ---- 水线：网格和水面的交线 → 圆 / 跑道
def water_section(V, F, z=0.0):
    """网格（世界坐标顶点 V (N,3)、三角面 F (M,3)）和高度 z 的水平面相交的那一圈点 (K,3)；不相交返回 None。"""
    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64).reshape(-1, 3)
    d = V[:, 2] - float(z)
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        da, db = d[F[:, a]], d[F[:, b]]
        m = (da < 0) != (db < 0)
        if m.any():
            k = (da[m] / (da[m] - db[m]))[:, None]
            pts.append(V[F[m, a]] + (V[F[m, b]] - V[F[m, a]]) * k)
    if not pts:
        return None
    P = np.concatenate(pts)
    P[:, 2] = 0.0
    return P


def _capsule(P, pad=0.03):
    """一圈交点 → 跑道形水线 dict(a, b = 两头半圆的圆心（水面上）, w = 半宽, c = 中心, r = 能整个罩住的圆半径)。"""
    xy = np.asarray(P, np.float64)[:, :2]
    c0 = xy.mean(axis=0)
    q = xy - c0
    if len(q) >= 3 and np.ptp(q, axis=0).max() > 1e-6:
        _, vec = np.linalg.eigh(q.T @ q)
        u = vec[:, 1]
    else:
        u = np.array((1.0, 0.0))
    v = np.array((-u[1], u[0]))
    s, t = q @ u, q @ v
    w = 0.5 * float(t.max() - t.min()) + pad
    half = 0.5 * float(s.max() - s.min()) + pad
    L = half - w
    if L <= 0:
        w, L = max(w, half), 0.0
    cc = c0 + u * 0.5 * float(s.max() + s.min()) + v * 0.5 * float(t.max() + t.min())
    a, b = cc - u * L, cc + u * L
    return dict(c=np.array((cc[0], cc[1], 0.0)), r=float(L + w), a=np.array((a[0], a[1], 0.0)),
                b=np.array((b[0], b[1], 0.0)), w=float(w))


def _wl_seg(V, F, pad=0.03):
    """东西和水面的交接线（跑道形）：东西浮在水上不碰水 → None；坐在水面上（最低点在 0 附近）→ 取底面往上 8 毫米那一圈；
    扎进水里 → 取 z=0 那一圈。"""
    V = np.asarray(V, np.float64)
    zmin = float(V[:, 2].min())
    if zmin > 0.02 or float(V[:, 2].max()) < 0.0:
        return None
    z = 0.0 if zmin < -0.005 else zmin + 0.008
    P = water_section(V, F, z)
    if P is None or len(P) < 2:
        return None
    return _capsule(P, pad)


# ================================================================ 网格（同一种东西共用一份）

_MESH = {}


def _mesh(key):
    if key not in _MESH:
        kind, _, arg = key.partition('#')
        _MESH[key] = _BUILD[kind](arg) if arg else _BUILD[kind]()
    return _MESH[key]


# ---- 片头大木牌（12-02 改：牌面整块贴界面那一路的片名贴图 day_ui2.tex_title（白底黑字，自带一粗一细两道黑框），
#      牌子本身只留一圈 5 厘米的黑边，不再另做白边框；字面宽高比和贴图一样，贴上去不拉变形）
TB_TEX_ASPECT = 1506.0 / 324.0       # day_ui2.tex_title() 的宽高比（12-02 实测 1506×324 像素 = 4.65:1）
TB_INK_MIN = 0.491                   # 贴图里单个字（「一」除外）墨迹高 / 整张贴图高，最矮的是「天」（12-02 实测；title_ink() 现场量）
TB_FACE_H = 0.70
TB_FACE = (round(TB_FACE_H * TB_TEX_ASPECT, 3), TB_FACE_H)   # 贴字面 3.254 × 0.70 米
TB_RIM = 0.05                        # 字面外一圈黑边
TB_GAP, TB_FRAME_W, TB_MARGIN = 0.0, 0.0, TB_RIM            # 旧名字留着：白边框和黑缝去掉了（贴图自带框）
TB_PW = TB_FACE[0] + 2 * TB_RIM      # 牌子宽 3.354
TB_PH = TB_FACE[1] + 2 * TB_RIM      # 牌子高 0.80
TB_PT = 0.09                         # 牌子厚
TB_POST_R = 0.075                    # 柱子半粗（方柱）
TB_POST_UP = 0.34                    # 立住时柱子露出水面多长（沿柱子量）
TB_BURY = 1.8                        # 插住以后柱子水下那段多长（下砸时这段不出现，柱尖就是露出来那段的下端）
TB_X0 = TB_POST_R                    # 牌子背面贴着柱子前沿
TB_XF = TB_X0 + TB_PT                # 牌子正面
TB_ZC = TB_POST_UP + TB_PH / 2       # 牌子中心高（沿柱子量）
TB_PROUD_FRAME, TB_PROUD_FACE = 0.014, 0.006
# 睡觉布景机位 SLEEP_CAM = eye (2.6, -2.02, 3.45)、target (1.1, 0.39, 0.36)、lens 30 下，
# TitleBoard('t').fit(eye, target, 30, screen=(0.55, 0.165)) 算出的落点（字面中心在画面横向 55%、纵向 16.5%）。
# 半尺寸实测（fit 按 tex_title 真实墨迹算）：立稳时最矮的字（「天」）61 像素，牌子 y 9–170（上三分之一以内）。
TITLE_AT = (0.846, 1.251)
TITLE_YAW = -61.8
TITLE_TILT = 29.5
# 片头那一砸推荐的时间参数（第 0 帧就在画面上三分之一里往下砸、带速度线，第 5 帧入水）：
#   TitleBoard.motion(f, TITLE_HIT, **TITLE_FALL, f_sink=..., sink=5)
TITLE_HIT = 5
TITLE_FALL = dict(fall=5, start=0.28, kick=0.6)   # start 0.28：第 0 帧七个字整排已在画内（0.32 时「超」最上一笔被画面上沿裁掉）


def _tb_plate():
    return bevel_box(TB_PT, TB_PW, TB_PH, 0.018, center=(TB_X0 + TB_PT / 2, 0, TB_ZC))


def _tb_post():
    """柱子露在水面以上那段：原点（入水点）往上到牌子背后。"""
    top = TB_POST_UP + TB_PH * 0.85
    return bevel_box(2 * TB_POST_R, 2 * TB_POST_R, top, 0.012, center=(0, 0, top / 2))


def _tb_stake():
    """插住以后才出现的水下那段（略细一丝，藏在上一段里面，补上入水点那道倒角缝）。"""
    r = TB_POST_R * 0.995
    return bevel_box(2 * r, 2 * r, TB_BURY + 0.10, 0.012, center=(0, 0, 0.05 - TB_BURY / 2))


def _tb_face():
    x0, x1 = TB_XF - 0.002, TB_XF + TB_PROUD_FACE
    return G.box(x1 - x0, TB_FACE[0], TB_FACE[1], center=((x0 + x1) / 2, 0, TB_ZC))


# ---- 枕头（12-02 改：加厚到 0.23 米，四边鼓成软垫；窝改成横向更宽的椭圆，正对他躺下时的后脑勺）
PIL_N = 24                           # 每面网格分段
PIL_SIZE = (1.02, 0.52, 0.23)        # 长（局部 X）、宽、厚。他是大头（头连头发宽约 0.68 米），枕头要比头宽，俯拍才露得出来
PIL_FULL = 0.20                      # 四边有多鼓：厚度从边缝往里涨的指数（越小越鼓、越像软垫；旧版 0.32 像托盘）
PIL_PINCH = 0.09                     # 四条边中间往里收一点 → 四个角尖
PIL_DENT = 0.12                      # 窝深（dent=1）
PIL_DENT_R = (0.32, 0.21)            # 窝的半径：沿枕头长边（横着垫时 = 顺着他肩膀那个方向）、沿短边
# 他躺在 HERO_LIE = (0, 0)（头朝 −X）时，枕头的摆法：直接 **PILLOW_LIE 传给 place（再加 rise / stretch 等）。
# 窝心对准他后脑勺（世界 x = −0.57：t_props2 自查量的头和头发最低点，和新动作那一路实测一致），枕头本身还在 (−0.72, 0) 不动（让开闹钟 CLOCK_AT）。
PILLOW_LIE = dict(pos=(-0.72, 0.0), yaw=90.0, dent=1.0, dent_at=(0.0, -0.15))


def _pil_param(n=PIL_N):
    s = np.linspace(-1, 1, n + 1)
    s = np.sign(s) * np.abs(s) ** 0.85                    # 边上密一点，角更尖
    S, T = np.meshgrid(s, s)                              # 行 = v（局部 Y），列 = u（局部 X）
    return S.ravel(), T.ravel()


def _dent_r(r):
    r = np.atleast_1d(np.asarray(r, np.float64))
    return (float(r[0]), float(r[-1]))


def _pil_surf(S, T, size, dent_depth, dent_r, dent=0.0, dent_at=(0.0, 0.0), stretch=1.0):
    """枕头顶面 / 底面（局部坐标）：返回 X, Y, 顶 z, 底 z。"""
    a, b, c = size[0] / 2, size[1] / 2, size[2] / 2
    X = a * S * (1.0 - PIL_PINCH * (1.0 - T ** 2))
    Y = b * T * (1.0 - PIL_PINCH * (1.0 - S ** 2))
    h = c * np.clip(1.0 - S ** 2, 0, 1) ** PIL_FULL * np.clip(1.0 - T ** 2, 0, 1) ** PIL_FULL
    zt, zb = c + h, c - h
    if dent > 0:
        rx, ry = _dent_r(dent_r)
        r2 = ((X - dent_at[0]) / rx) ** 2 + ((Y - dent_at[1]) / ry) ** 2
        d = float(dent) * dent_depth * np.exp(-r2)
        zt = np.maximum(zt - d, zb + 0.15 * (zt - zb))
        g = 1.0 + 0.06 * float(dent) * np.exp(-r2 * 0.25)
        X = dent_at[0] + (X - dent_at[0]) * g
        Y = dent_at[1] + (Y - dent_at[1]) * g
    k = 1.0 / np.sqrt(max(stretch, 1e-3))
    return X * k, Y * k, zt * stretch, zb * stretch


def pillow_top(dent=1.0, dent_at=(0.0, 0.0), size=PIL_SIZE, dent_depth=PIL_DENT, dent_r=PIL_DENT_R, n=48):
    """枕头顶面的点（枕头局部坐标，(N,3)），和 Pillow 画出来的是同一个公式（新动作那一路算头离枕头多远用，不用手抄公式）。"""
    S, T = _pil_param(n)
    X, Y, zt, _ = _pil_surf(S, T, size, dent_depth, dent_r, dent, dent_at)
    return np.stack([X, Y, zt], 1)


_PGAP = {}


def pillow_gap(V, pos=None, yaw=None, dent=None, dent_at=None, size=PIL_SIZE, dent_depth=PIL_DENT, dent_r=PIL_DENT_R,
               rise=1.0):
    """一堆世界坐标的点 V（比如头、头发、柿子的全部顶点）离枕头顶面最近多少米：正 = 悬在上面，负 = 扎进枕头。
    只算落在枕头正上方的点；一个都不在上方返回 9.0。pos / yaw / dent / dent_at 不给 = PILLOW_LIE（他躺在原点时的摆法）。
    rise 和 place 的一样（冒出来途中枕头矮一截）。新动作那一路拿它定「头抬多高」：二分到 pillow_gap ≈ 几毫米。"""
    pos = PILLOW_LIE['pos'] if pos is None else pos
    yaw = PILLOW_LIE['yaw'] if yaw is None else yaw
    dent = PILLOW_LIE['dent'] if dent is None else dent
    dent_at = PILLOW_LIE['dent_at'] if dent_at is None else dent_at
    key = (tuple(np.round(pos, 5)), round(float(yaw), 4), round(float(dent), 4), tuple(np.round(dent_at, 5)),
           tuple(size), float(dent_depth), _dent_r(dent_r), round(float(rise), 4))
    if key not in _PGAP:
        from scipy.spatial import cKDTree
        h = size[2]
        dz = -(h + SINK_PAD) * (1.0 - float(rise))
        M = G.T((pos[0], pos[1], dz)) @ G.R('Z', float(yaw))
        P = G.xform(M, pillow_top(dent, dent_at, size, dent_depth, dent_r, n=64))
        if len(_PGAP) > 64:
            _PGAP.clear()
        _PGAP[key] = (P, cKDTree(P[:, :2]))
    P, tree = _PGAP[key]
    V = np.asarray(V, np.float64).reshape(-1, 3)
    d, i = tree.query(V[:, :2])
    m = d < 0.025
    if not m.any():
        return 9.0
    return float((V[m, 2] - P[i[m], 2]).min())


def _pillow_head_z():
    p = pillow_top(PILLOW_LIE['dent'], PILLOW_LIE['dent_at'])
    i = int(np.argmin((p[:, 0] - PILLOW_LIE['dent_at'][0]) ** 2 + (p[:, 1] - PILLOW_LIE['dent_at'][1]) ** 2))
    return float(p[i, 2])


PILLOW_HEAD_Z = round(_pillow_head_z(), 4)   # 窝底离水面多高（米）：照 PILLOW_LIE 摆时，后脑勺最低点落在这个高度上
# 头该抬多高：他用 16 秒版的躺姿（day_moves.POSES['lie']，平躺在水面上）躺在原点时，头、头发、柿子整体要往上抬这么多米
# 才不扎进枕头（t_props2 自查：pillow_gap 实测，刚好贴住）。真抬法（腰胸往脸那边弯）请用 pillow_gap 现场二分。
PILLOW_HEAD_LIFT = 0.149


def _pillow():
    """拓扑 + 默认尺寸的原样顶点（逐帧顶点由 Pillow._dverts 给）。"""
    nu = nv = PIL_N + 1
    top = _grid_mesh(nu, nv)
    bot = _grid_mesh(nu, nv, flip=True) + nu * nv
    v = Pillow('_rest')._dverts()['body']
    return G.mesh(v, np.concatenate([top, bot]), True)


# ---- 三脚架摄像机（props.Camera 的机身网格 + 三条腿 + 顶上一颗大录制灯）
TRI_H = 0.40                         # 摄像机底面离水多高（三脚架顶）
TRI_FOOT_R = 0.36                    # 三只脚落在多大的圈上
TRI_LEGS = (180.0, 60.0, -60.0)      # 三条腿的方位（度，0 = 朝镜头那一面 +X）：一条朝后、两条朝前斜开
REC_R = 0.085                        # 录制灯半径（props.Camera 的小灯是 0.04）
REC_SEAT_H = 0.035
REC_C = np.array((PR.CAM_LAMP[0], 0.0, PR.CAM_BODY[2] + PR.CAM_BAR[2] + 0.0175 + REC_SEAT_H + REC_R * 0.78))
REC_POWER = 9.0                      # 灯亮度 1 时的发光强度（props 的小灯是 6）


def _tri_legs():
    hub = np.array((0.0, 0.0, TRI_H - 0.07))
    parts = []
    for a in TRI_LEGS:
        r = np.radians(a)
        foot = np.array((TRI_FOOT_R * np.cos(r), TRI_FOOT_R * np.sin(r), 0.012))
        parts.append(PR._seg(hub + (foot - hub) * 0.04, foot, 0.024, 0.017))
        knee = hub + (foot - hub) * 0.45                    # 腿中间一道卡箍
        parts.append(G.moved(G.cylinder(0.031, 0.04, 12, True), G.frame(knee, foot - hub)))
    col = G.moved(G.cylinder(0.03, 0.14, 12, True), G.T(hub + (0, 0, -0.07)))
    head = bevel_box(0.16, 0.13, 0.07, 0.012, center=(PR.CAM_BX, 0, TRI_H - 0.035))
    handle = PR._seg((PR.CAM_BX - 0.07, 0.0, TRI_H - 0.04), (PR.CAM_BX - 0.30, 0.10, TRI_H - 0.16), 0.014)   # 云台摇杆
    return G.merge(*parts, col, head, handle, smooth=False)


def _rec_seat():
    return G.moved(G.cylinder(REC_R * 0.72, REC_SEAT_H, 18, False),
                   G.T((REC_C[0], 0, PR.CAM_BODY[2] + PR.CAM_BAR[2] + 0.0175)))


def _rec_bulb():
    return G.moved(G.sphere(REC_R, 20, 10), G.T(REC_C))


def _rec_dead():
    return G.moved(G.sphere(REC_R * 0.97, 20, 10), G.T(REC_C))


# ---- 场记板（比小号机器人 0.62 米还大：板 0.80 × 0.60，上面两根黑白斜条纹的拍板条）
CB_W, CB_H, CB_T = 0.80, 0.60, 0.035
CB_STICK_H, CB_STICK_T = 0.10, 0.035
CB_GAP = 0.006                       # 两根拍板条合上时中间那道缝
CB_HINGE = np.array((0.0, -CB_W / 2, CB_H + CB_STICK_H + CB_GAP))   # 上面那根的转轴（从正面看左端）
CB_FACE_IN = 0.045                   # 黑板面离板边
CB_FRAME_W = 0.014
CB_PITCH = CB_W / 6.5


def _cb_board():
    return bevel_box(CB_T, CB_W, CB_H, 0.008, center=(0, 0, CB_H / 2))


def _cb_face():
    w, h = CB_W - 2 * CB_FACE_IN, CB_H - 2 * CB_FACE_IN
    return G.box(0.006, w, h, center=(CB_T / 2 + 0.001, 0, CB_H / 2))


def _cb_frame():
    w = CB_W - 2 * CB_FACE_IN + 2 * CB_FRAME_W + 0.01
    h = CB_H - 2 * CB_FACE_IN + 2 * CB_FRAME_W + 0.01
    fw = CB_FRAME_W
    x = CB_T / 2 + 0.0015
    zc = CB_H / 2
    return G.merge(G.box(0.006, w, fw, center=(x, 0, zc + h / 2 - fw / 2)),
                   G.box(0.006, w, fw, center=(x, 0, zc - h / 2 + fw / 2)),
                   G.box(0.006, fw, h, center=(x, -w / 2 + fw / 2, zc)),
                   G.box(0.006, fw, h, center=(x, w / 2 - fw / 2, zc)), smooth=False)


def _cb_stripes(which):
    """which = 'lo<k>' / 'hi<k>'：下（固定）/ 上（会开合）拍板条的第 k 条。上面那根在转轴坐标里（转轴在原点）。"""
    lo = which.startswith('lo')
    k = int(which[2:])
    polys = _stripes(CB_W, CB_STICK_H, CB_PITCH, 1.0 if lo else -1.0)
    p, _ = polys[k]
    if lo:
        pts = [(u - CB_W / 2, v + CB_H) for u, v in p]
    else:
        pts = [(u, v) for u, v in p]
    if _area(pts) < 0:
        pts = pts[::-1]
    return _slab(pts, -CB_STICK_T / 2, CB_STICK_T / 2)


def _cb_pin():
    return G.moved(G.cylinder(0.022, CB_STICK_T + 0.02, 12, False), G.frame((-CB_STICK_T / 2 - 0.01, 0, 0), (1, 0, 0)))


CB_NLO = len(_stripes(CB_W, CB_STICK_H, CB_PITCH, 1.0))
CB_NHI = len(_stripes(CB_W, CB_STICK_H, CB_PITCH, -1.0))


# ---- 对话气泡（白色鼓包：正面看是圆角胶囊，前后面平、边缘圆；尖尾巴单独一件）
BB_W, BB_H, BB_D = 0.90, 0.52, 0.30   # scale=1 时宽、高、厚
BB_N = 3.2                            # 正面轮廓的超椭圆指数（2 = 椭圆，越大越方）
BB_RINGS, BB_SEG = 15, 64
BB_TAIL_R = 0.12                      # 尾巴根部半径（scale=1）
BB_TAIL_LEN = 0.20                    # 尾巴露在外面多长（scale=1，tail_len=1）
BB_FACE = (0.30, 0.13, 0.39)          # 贴字面：半宽、下沿高、上沿高（scale=1）
BB_AVATAR = (-0.43, 0.50)             # 「甲方」头像牌挂点（从正面看左上角：局部 y、z）。12-02 往外挪一点：牌子放大后不压字
BB_AVATAR_D = 0.34                    # 建议头像牌直径（米 × scale）。12-02 从 0.22 放大
BB_C = np.array((0.0, 0.0, BB_H / 2))  # 气泡中心


def _bb_radius(theta):
    a, b = BB_W / 2, BB_H / 2
    return 1.0 / ((np.abs(np.cos(theta)) / a) ** BB_N + (np.abs(np.sin(theta)) / b) ** BB_N) ** (1.0 / BB_N)


def _bubble_rest():
    """气泡身子原样的顶点（底面中心在原点，正面朝 +X）。"""
    th = np.linspace(0, 2 * np.pi, BB_SEG, endpoint=False)
    R = _bb_radius(th)
    s = np.linspace(0.0, 1.0, BB_RINGS + 2)[1:-1]
    rings = []
    for si in s:
        c, sn = np.cos(np.pi * si), np.sin(np.pi * si)
        x = BB_D / 2 * np.sign(c) * np.abs(c) ** 0.5
        r = np.abs(sn) ** 0.5
        rings.append(np.stack([np.full_like(th, x), R * r * np.cos(th), BB_H / 2 + R * r * np.sin(th)], axis=1))
    v, f = G._rings_to_mesh(np.array(rings), True, True)
    return np.asarray(v, np.float64), np.asarray(f)


_BB_V, _BB_F = _bubble_rest()


def _bubble():
    return G.mesh(_BB_V, _BB_F, True)


def _bb_tail():
    """尾巴：沿 +Z 从 0 到 1 的尖锥，前后方向（局部 X）压扁成鳍状；长度用缩放给。"""
    prof = [(1.0, 0.0), (0.82, 0.25), (0.55, 0.55), (0.25, 0.82), (0.03, 1.0)]
    m = G.lathe(prof, 18, True)
    return G.moved(m, G.S((0.62, 1.0, 1.0)))


def _bb_edge(d):
    """从气泡中心沿单位方向 d（局部）走多远碰到表面（scale=1，没压扁）。"""
    d = np.asarray(d, np.float64)
    rho = np.hypot(d[1], d[2])
    th = np.arctan2(d[2], d[1])
    q = (abs(d[0]) / (BB_D / 2)) ** 4 + (rho / _bb_radius(th)) ** 4
    return float(1.0 / max(q, 1e-12) ** 0.25)


# ---- 泡沫小球
def _foam():
    return G.sphere(1.0, 12, 6)


# ---- 纸塔（12-02 改：截面和第一期稿纸摞 props.PaperStack 一样 0.34 米见方；每截不再错开、不再转角，四条竖棱连成一条；
#      六截各 0.5 米，每截由 8 张 6.25 厘米厚的纸叠成（编号 107 / 108 一张一张交替，交界出细层线，读成一沓纸而不是一摞方盒）；
#      顶上一张翘起的纸和稿纸摞那张一样 0.33 米见方、翘 40°）
PT_W = PR.PP_W                       # 0.34：柱子边长（= props.PaperStack 的纸边长，纸「嗖」地长成纸塔时宽度不跳）
PT_SEG_H = 0.50
PT_NSEG = 6                          # 最高 3.0 米
PT_SHEETS = 8                        # 每截几张纸（层线间距 = 0.5 / 8 = 6.25 厘米）
PT_PITCH = PT_SEG_H / PT_SHEETS
PT_MAX = PT_SEG_H * PT_NSEG
PT_TOP_W, PT_TOP_D = PR.PP_TOP_W, 0.012    # 顶上那张纸：边长 0.33、厚
PT_CURL = PR.PP_CURL                 # curl=1 时翘多少度（40，同稿纸摞）
PT_HINGE = 0.01                      # 顶纸的铰链离柱子前沿多远（同稿纸摞）
PT_SHEET_FALL = 12                   # 塌了以后顶纸最多几帧落进水里


def _pt_seg(arg=''):
    w = float(arg) if arg else PT_W
    return G.box(w, w, PT_PITCH)       # 一张纸（不倒角：竖棱只出一道线，上下连成一条）


def _pt_top(arg=''):
    w = float(arg) if arg else PT_TOP_W
    return G.box(w, w, PT_TOP_D, center=(-w / 2, 0, PT_TOP_D / 2))


_BUILD = {
    'tb.plate': _tb_plate, 'tb.post': _tb_post, 'tb.stake': _tb_stake, 'tb.face': _tb_face,
    'pillow': _pillow,
    'tc.body': PR._cam_body, 'tc.lens': PR._cam_lens, 'tc.glass': PR._cam_glass, 'tc.handle': PR._cam_handle,
    'tc.legs': _tri_legs, 'tc.seat': _rec_seat, 'tc.bulb': _rec_bulb, 'tc.dead': _rec_dead,
    'cb.board': _cb_board, 'cb.face': _cb_face, 'cb.frame': _cb_frame, 'cb.stripe': _cb_stripes, 'cb.pin': _cb_pin,
    'bubble': _bubble, 'bubble.tail': _bb_tail,
    'foam': _foam,
    'pt.seg': _pt_seg, 'pt.top': _pt_top,
}


# ================================================================ 基类

class Prop2(PR.Prop):
    """道具共用的摆法（在 props.Prop 上加了 scale 和逐帧变形件）。
    子类给 KIND、H、_spec()、_pose()、_face_local()，按需 _dspec() / _dverts()（逐帧变形的部件）、_extra()、_glow()。"""
    KIND = 'prop2'
    H = 0.5

    def __init__(self, name):
        self.name = name
        self.key = 'prop2.%s.%s' % (self.KIND, name)

    def _dspec(self):
        """逐帧变形的部件：[(部件名, 网格键, 编号)]。网格的顶点每帧由 _dverts 给。"""
        return []

    def _dverts(self, t=0.0, **kw):
        """{部件名: 这一帧的局部顶点 (N,3)}（变形件的部件矩阵是单位阵）。"""
        return {}

    def add_to(self, pk):
        apply(pk)
        for part, mk, i, glow in self._spec():
            pk.add(self.n(part), _mesh(mk), id=i, glow=glow, shadow=not glow, mesh_key='props2.' + mk)
        for part, mk, i in self._dspec():
            pk.add(self.n(part), _mesh(mk), id=i, dyn=True)
        return self

    def root(self, pos, yaw=0.0, rise=1.0, squash=1.0, scale=1.0, **kw):
        """道具局部 → 世界（含冒出的下沉量、压扁、整体缩放）。"""
        p = np.zeros(3)
        p[:len(pos)] = np.asarray(pos, np.float64)[:3]
        h = self.height(**kw) * squash * scale
        dz = -(h + SINK_PAD) * (1.0 - rise)
        k = 1.0 + BULGE * (1.0 - squash)
        return G.T(p + (0, 0, dz)) @ G.R('Z', yaw) @ G.S(scale) @ G.S((k, k, squash))

    def place(self, pk, f, pos, yaw=0.0, rise=1.0, squash=1.0, t=0.0, scale=1.0, **kw):
        Mr = self.root(pos, yaw, rise, squash, scale, **kw)
        loc = self._pose(t, **kw)
        shown = rise > 0
        if shown:
            dv = self._dverts(t=t, **kw)
            for part, M in loc.items():
                if part in dv:
                    pk.dyn(f, self.n(part), G.xform(Mr @ M, dv[part]).astype(np.float32))
                else:
                    pk.xf(f, self.n(part), Mr @ M)
            self._glow(pk, f, **kw)
        return self._info(Mr, loc, shown, t=t, **kw)

    def info(self, pos, yaw=0.0, rise=1.0, squash=1.0, t=0.0, scale=1.0, **kw):
        """不摆进场景包，只算这一帧的 info（参数和 place 一样）。登记水花、算落点时用。"""
        Mr = self.root(pos, yaw, rise, squash, scale, **kw)
        return self._info(Mr, self._pose(t, **kw), rise > 0, t=t, **kw)

    def face(self, pos, yaw=0.0, rise=1.0, squash=1.0, t=0.0, which=None, scale=1.0, **kw):
        Mr = self.root(pos, yaw, rise, squash, scale, **kw)
        loc = self._pose(t, **kw)
        part, cl, i = self._face_local(which, t=t, **kw)
        return G.xform(Mr @ loc[part], cl), i

    def _info(self, Mr, loc, shown, t=0.0, **kw):
        h = self.height(**kw)
        part, cl, i = self._face_local(None, t=t, **kw)
        info = dict(base=G.xform(Mr, (0, 0, 0)), top=G.xform(Mr, (0, 0, h)), center=G.xform(Mr, (0, 0, h / 2)),
                    height=float(h * Mr[2, 2]), face=G.xform(Mr @ loc[part], cl), face_id=int(i), shown=bool(shown))
        info.update(self._extra(Mr, loc, t=t, **kw))
        return info


# ================================================================ 片头大木牌

_INK = {}


def ink_frac(tex, dark=0.4):
    """一张贴图里黑字墨迹从最上到最下占整张高的比例（只认不透明的深色像素）。给字面高 × 它 = 字高。"""
    t = np.asarray(tex, np.float32)
    m = (t[..., 3] > 0.5) & (t[..., :3].mean(-1) < dark)
    rows = np.where(m.any(axis=1))[0]
    if len(rows) == 0:
        return 0.0
    return float(rows.max() - rows.min() + 1) / t.shape[0]


def title_ink(tex=None):
    """片名贴图（默认 day_ui2.tex_title()）里七个字每个字的墨迹高占整张贴图高的比例。
    返回 dict(each=[七个数], min=除「一」以外最矮的那个, aspect=贴图宽高比)。量不出来（贴图改了样子）时 min 用 TB_INK_MIN。
    做法：去掉横竖贯通的框线，剩下的墨迹按空白列切成一个个字，每个字量上下沿。"""
    key = 'default' if tex is None else id(tex)
    if key in _INK:
        return _INK[key]
    if tex is None:
        import day_ui2
        tex = day_ui2.tex_title()
    t = np.asarray(tex, np.float32)
    H_, W_ = t.shape[:2]
    ink = (t[..., 3] > 0.5) & (t[..., :3].mean(-1) < 0.4)
    rows = np.where(ink.mean(axis=1) > 0.85)[0]          # 横框线（几乎整行都是墨）
    cols = np.where(ink.mean(axis=0) > 0.85)[0]          # 竖框线（几乎整列都是墨；字的竖笔画只占一半高，不会被当成框）
    y0 = int(rows[rows < H_ / 2].max()) + 3 if (rows < H_ / 2).any() else 0
    y1 = int(rows[rows > H_ / 2].min()) - 3 if (rows > H_ / 2).any() else H_
    x0 = int(cols[cols < W_ / 2].max()) + 3 if (cols < W_ / 2).any() else 0
    x1 = int(cols[cols > W_ / 2].min()) - 3 if (cols > W_ / 2).any() else W_
    sub = ink[y0:y1, x0:x1]
    on = sub.any(axis=0)
    groups, s = [], None
    for i, c in enumerate(on):
        if c and s is None:
            s = i
        if not c and s is not None:
            groups.append([s, i])
            s = None
    if s is not None:
        groups.append([s, len(on)])
    while len(groups) > 7:                                # 一个字被空白切成两半：把最窄的空隙并起来
        gaps = [groups[i + 1][0] - groups[i][1] for i in range(len(groups) - 1)]
        j = int(np.argmin(gaps))
        groups[j] = [groups[j][0], groups[j + 1][1]]
        del groups[j + 1]
    each = []
    for g0, g1 in groups:
        r = np.where(sub[:, g0:g1].any(axis=1))[0]
        each.append(float(r.max() - r.min() + 1) / H_)
    if len(each) == 7:
        mn = min(e for i, e in enumerate(each) if i != 5)     # 第 6 个字是「一」
    else:
        mn = TB_INK_MIN
    out = dict(each=each, min=float(mn), aspect=float(W_) / H_)
    _INK[key] = out
    return out


class TitleBoard(Prop2):
    """片头大木牌：一块黑色大牌子（3.354 × 0.80 米，厚 0.09）插在一根方柱上，牌面一块贴字面（3.254 × 0.70 米，宽高比和
    day_ui2.tex_title 一样 4.65:1），外面一圈 5 厘米黑边；片名贴图（白底黑字、自带一粗一细两道黑框）整块盖在字面上，
    不画木纹。柱子立住时露出水面 0.34 米。
    TitleBoard(name, face='black')：face='black' 字面纯黑（默认；贴图是白底，整块盖住）/ 'white' 字面纯白。
    【局部原点】= 柱子和水面的交点（落点），+Z 是柱子方向（tilt 之前），牌面朝 +X。
    place / face 额外参数：
      tilt   牌面往上仰多少度（顶部往牌子背后倒）。俯拍要读得出就让牌面对着相机：用 face_tilt() 或 fit() 算。
      drop   沿柱子方向离「插好」的位置还差多远（米）。下砸时从 start 减到 0，插深一点给负数。
      wob    插住以后的晃动：额外仰角（度），roll 额外左右歪（度）。
      stuck  柱子插住了没有：True 才有水下那段柱子；不给 = drop ≤ 0 就算插住。下砸途中柱尖在水面上方、一点不进水。
      motion() 一次给出 rise / drop / wob / roll / speed / stuck，直接 **展开传进来。
    info 另有：impact（柱子和水面的交点：水花和冲击环放这里）、axis（柱子朝上的单位向量）、speed（沿柱子往下的速度，米/帧，
      给速度线用）、plate（牌子四个角：左上、右上、右下、左下）、face_c（字面中心）、tip（柱尖）、
      waterline（柱子入水那一圈，dict(c, r)）、waterline_seg（沉下去时牌子和水面的交接线，跑道形 dict(a, b, w, c, r)，没碰水 None）。
    睡觉布景机位（SLEEP_CAM）下推荐的落点：TITLE_AT / TITLE_YAW / TITLE_TILT，时间参数 TITLE_HIT / TITLE_FALL（模块常量）。"""
    KIND = 'title'

    def __init__(self, name, face='black'):
        super().__init__(name)
        self.face_kind = face
        self.face_id = ID_SCREEN if face == 'black' else ID_FACE

    def _spec(self):
        return [('post', 'tb.post', ID_DARK, False), ('stake', 'tb.stake', ID_DARK, False),
                ('plate', 'tb.plate', ID_DARK, False), ('face', 'tb.face', self.face_id, False)]

    def height(self, tilt=0.0, **kw):
        a = np.radians(tilt)
        return float((TB_POST_UP + TB_PH) * np.cos(a) + (TB_X0 + TB_PT) * max(np.sin(a), 0.0)) + 0.02

    def _B(self, tilt=0.0, drop=0.0, wob=0.0, roll=0.0, **kw):
        B = G.R('Y', -(tilt + wob)) @ G.R('X', roll)
        axis = B[:3, 2]
        return G.T(axis * drop) @ B, axis

    def _pose(self, t=0.0, stuck=None, **kw):
        M, _ = self._B(**kw)
        out = dict(post=M, plate=M, face=M)
        if stuck is None:
            stuck = float(kw.get('drop', 0.0)) <= 1e-6
        if stuck:
            out['stake'] = M
        return out

    def _face_local(self, which=None, **kw):
        w, h = TB_FACE[0] / 2, TB_FACE[1] / 2
        x, z = TB_XF + TB_PROUD_FACE + 0.001, TB_ZC
        return 'face', np.array([(x, -w, z + h), (x, w, z + h), (x, w, z - h), (x, -w, z - h)]), self.face_id

    def _extra(self, Mr, loc, speed=0.0, **kw):
        M = Mr @ loc['plate']
        w, h = TB_PW / 2, TB_PH / 2
        x = TB_XF
        plate = G.xform(M, np.array([(x, -w, TB_ZC + h), (x, w, TB_ZC + h), (x, w, TB_ZC - h), (x, -w, TB_ZC - h)]))
        axis = G.norm(Mr[:3, :3] @ loc['plate'][:3, 2])
        o = G.xform(M, (0, 0, 0))                  # 柱子上「插好时和水面相交」的那一点（下砸时在水面上方）
        if o[2] < 0 and axis[2] > 1e-3:            # 沉下去时：柱子轴线和水面的交点
            imp = o + axis * (-o[2] / axis[2])
        else:
            imp = o.copy()
        imp[2] = 0.0
        k = np.linalg.norm(Mr[:3, 0])
        V = G.xform(M, _mesh('tb.plate')['v'].astype(np.float64))
        seg = _wl_seg(V, _mesh('tb.plate')['f']) if V[:, 2].min() < 0.0 else None
        return dict(impact=imp, axis=axis, speed=float(speed), plate=plate,
                    face_c=G.xform(M, (TB_XF + TB_PROUD_FACE, 0, TB_ZC)), tip=o,
                    waterline=dict(c=imp, r=float(TB_POST_R * 2.2 * k)), waterline_seg=seg)

    # ---- 时间：带初速度下砸 → 插住晃两下 → 停 → 快速沉回水里
    @staticmethod
    def motion(f, f_hit, fall=6, start=5.0, f_sink=None, sink=5, wob=7.0, plunge=0.10, settle=12, kick=0.6):
        """第 f 帧的动作参数 dict(rise, drop, wob, roll, speed, stuck)，直接 **传给 place / face。
        f_hit：柱尖碰到水那一帧（水花、「轰」、镜头抖都在这一帧）。fall：从 start 米高处（沿柱子量，柱尖离水面的距离）
        砸下来用几帧，越砸越快、到 f_hit 速度最大，不减速。f_hit 之前 fall 帧以前 rise=0（不摆）。
        kick：一开始就带的速度，占「平均速度 start/fall」的几成（12-02 加，默认 0.6）：f_hit − fall 那一帧 speed 就大于 0，
          速度线第一帧就有；末速度 = (2 − kick) × 平均速度。kick=0 就是从静止开始加速。
        wob：插住后往后仰晃的幅度（度），按 settle 帧衰减；plunge：插住那一下多插进去多深（米），再弹回 0。
        f_sink：开始沉的那一帧（None = 不沉）；sink：用几帧沉完（0.2 秒 = 5 帧），沉完 rise=0。"""
        f0 = f_hit - fall
        out = dict(rise=1.0, drop=0.0, wob=0.0, roll=0.0, speed=0.0, stuck=False)
        if f < f0:
            out['rise'] = 0.0
            out['drop'] = start
            return out
        if f < f_hit:
            tau = float(f - f0)
            v0 = float(kick) * start / fall
            acc = 2.0 * (start - v0 * fall) / fall ** 2
            out['drop'] = start - v0 * tau - 0.5 * acc * tau * tau
            out['speed'] = v0 + acc * tau
            return out
        out['stuck'] = True
        a = float(f - f_hit)
        env = np.exp(-a / (settle / 3.0))
        out['drop'] = -plunge * env * np.cos(np.pi * a / 3.0)
        out['wob'] = wob * env * np.cos(np.pi * a / 4.0) if a > 0 else wob * 0.6
        out['roll'] = 1.8 * env * np.sin(np.pi * a / 5.0)
        if f_sink is not None and f >= f_sink:
            u = (f - f_sink + 1) / float(sink)
            out['rise'] = float(max(0.0, 1.0 - G.ease_in(min(u, 1.0), 1.6))) if u < 1.0 else 0.0
        return out

    # ---- 机位：让牌面对着相机、牌子落在画面的某个位置
    def face_tilt(self, at, eye, k=0.85):
        """牌子插在 at（水面上的 (x, y)）时，牌面往上仰多少度才对着相机 eye：k=1 正对，0.85 = 正对的八成五（还看得出是立着的）。"""
        e = np.asarray(eye, np.float64)
        p = np.array((at[0], at[1], 0.0))
        tl = 0.0
        for _ in range(3):
            M, ax = self._B(tilt=tl)
            c = G.xform(G.T(p) @ G.R('Z', yaw_to(at, e)) @ M, (TB_XF, 0, TB_ZC))
            d = e - c
            tl = k * float(np.degrees(np.arctan2(d[2], np.hypot(d[0], d[1]))))
        return tl

    def fit(self, eye, target, lens, screen=(0.5, 0.165), res=(960, 540), k=0.85, tilt=None, guess=None, scale=1.0, ink=None):
        """反算落点：让字面中心落在画面 screen（比例坐标，(0.5, 0.165) = 横向正中、上三分之一的中间），牌面朝着相机。
        返回 dict(at=(x, y)、yaw、tilt、face_px=字面在画面上的 (宽, 高) 像素、char_px=最矮的字（「一」除外）多高（像素）、
        char_each=七个字各多高、plate_y=牌子在画面上的 (上沿, 下沿) 像素、center_px=字面中心)。
        字高按真实贴图的墨迹算（title_ink()，12-02 改；旧版按字面高 63% 估，高估了约 25%）；ink 给数就用这个比例。
        eye / target / lens 和镜头 pk.cam 给的一样；res 是出图尺寸（半尺寸 960×540）。"""
        eye, target = np.asarray(eye, np.float64), np.asarray(target, np.float64)
        Mc = G.look_at(eye, target)
        want = np.array((screen[0] * res[0], screen[1] * res[1]))

        def face_xy(xy):
            tl = self.face_tilt(xy, eye, k) if tilt is None else tilt
            yw = yaw_to(xy, eye)
            q, _ = self.face((xy[0], xy[1], 0.0), yaw=yw, tilt=tl, scale=scale)
            px, _ = G.project(Mc, lens, res, q)
            return px.mean(axis=0), q, px, tl, yw

        if guess is None:                                   # 先从镜头对准的那一点附近找起
            xy = np.asarray(target, np.float64)[:2].copy()
        else:
            xy = np.asarray(guess, np.float64)[:2]
        for _ in range(12):
            c, *_ = face_xy(xy)
            err = c - want
            if np.hypot(*err) < 0.3:
                break
            J = np.zeros((2, 2))
            for j in range(2):
                d = np.zeros(2)
                d[j] = 0.02
                J[:, j] = (face_xy(xy + d)[0] - c) / 0.02
            xy = xy - np.linalg.solve(J, err)
        c, q, px, tl, yw = face_xy(xy)
        fw = 0.5 * (np.linalg.norm(px[1] - px[0]) + np.linalg.norm(px[2] - px[3]))
        fh = 0.5 * (np.linalg.norm(px[3] - px[0]) + np.linalg.norm(px[2] - px[1]))
        tk = title_ink() if ink is None else dict(min=float(ink), each=[float(ink)] * 7, aspect=TB_TEX_ASPECT)
        fitk = min(1.0, (TB_FACE[0] / TB_FACE[1]) / tk['aspect'])        # 贴图比字面宽时，按宽放、上下留空
        inf = self.info((xy[0], xy[1], 0.0), yaw=yw, tilt=tl, scale=scale)
        pl, _ = G.project(Mc, lens, res, inf['plate'])
        return dict(at=(float(xy[0]), float(xy[1])), yaw=float(yw), tilt=float(tl), face_px=(float(fw), float(fh)),
                    char_px=float(fh * fitk * tk['min']), char_each=[float(fh * fitk * e) for e in tk['each']],
                    plate_y=(float(pl[:, 1].min()), float(pl[:, 1].max())), center_px=(float(c[0]), float(c[1])))


def title_speed_lines(cv, info, f, n=14, length=1.6, width=4.2, seed=0, power=1.0, ref=0.08, kb=None):
    """片头牌往下砸时的速度线：从牌子背后往上拖出 n 道白线（顺着柱子方向，越快越长）。线的起点撒在整块牌子上、
    往牌子背后挪 0.12 米，所以被牌子自己挡住，只在牌子上沿以上和左右两边露出来（牌子上沿出了画面时，两边的线照样看得见）。
    info = TitleBoard.place / info 的返回（或 pk.extra 里存的那份），speed ≤ 0.005 时不画。每 2 帧换一版。
    ref：速度到多少（米/帧）时线长 = length（再快最多 1.6 倍）。12-02 从 0.25 改成 0.08：片头一砸只走 0.34 米，
    速度 0.04–0.10 米/帧，按旧值线短得看不见。"""
    sp = float(info.get('speed', 0.0))
    if sp <= 0.005:
        return
    pl = np.asarray(info['plate'], np.float64)
    ax = np.asarray(info['axis'], np.float64)
    nrm = G.norm(np.cross(pl[1] - pl[0], pl[3] - pl[0]))       # 牌面朝外
    k = int(f) // 2 if kb is None else int(kb)                  # kb：手抖第几拍（12-03 播放速度，同 waterline）
    rng = np.random.default_rng((int(seed) * 7919 + k * 104729) % (2 ** 32))
    L = length * min(sp / float(ref), 1.6)
    for i in range(n):
        u = -0.18 + 1.36 * (i + rng.uniform(0.15, 0.85)) / n
        v = rng.uniform(0.0, 1.0) if 0.0 <= u <= 1.0 else rng.uniform(0.35, 1.1)
        top = pl[0] + (pl[1] - pl[0]) * u
        bot = pl[3] + (pl[2] - pl[3]) * u
        p = top + (bot - top) * v - nrm * 0.12
        ln = L * rng.uniform(0.5, 1.0) + float(np.dot(top - p, ax))
        cv.poly3d([p, p + ax * ln * 0.55, p + ax * ln], np.array([1.0, 0.75, 0.12]) * width * cv.k,
                  layer='ink_white', power=power)


def title_splash(sp, fx, f_hit, t_hit, info_or_at, toward=None, scale=0.75, shake=0.06, crown_h=0.55, crown_r=0.5):
    """（可选的便利函数）片头牌插进水里那一下：在落点登记一次大溅水（水冠 + 水珠 + 三圈涟漪）、一道冲击环、0.15 秒镜头抖；
    toward=(x, y) 再往那边甩一簇水（溅他一身）。sp = stage.Spray，fx = fx.FXSet；t_hit = 世界时间（秒），f_hit = 镜头帧。
    crown_h / crown_r：水冠高、底圈半径（米）。默认压矮压小（0.55 / 0.5），水冠约 13 帧塌完，不长时间挡住旁边的大机器人；
    要更猛就加大（crown_h=1.0 时水冠要 18 帧才塌完）。要在 sp.add_to / fx.add_to 之前调。"""
    at = info_or_at['impact'] if isinstance(info_or_at, dict) else info_or_at
    at = np.array((at[0], at[1], 0.0))
    sp.splash(t_hit, at, scale=scale, radius=crown_r, height=crown_h)
    if toward is not None:
        d = np.array((toward[0] - at[0], toward[1] - at[1], 0.0))
        d = G.norm(d) * 0.9 + np.array((0, 0, 0.75))
        sp.emit(t_hit + 0.02, at, direction=G.norm(d), n=14, speed=4.0, spread=20, size=0.6, ring=False)
    if fx is not None:
        fx.ring(f_hit, at, r0=0.2, r1=2.2, life=9, width=0.12, power=0.9, color=(1.0, 1.0, 1.0))   # 白环：画面里只留一处橙
        if shake:
            fx.rumble(f_hit, shake, 1.6)          # 衰减 1.6 帧：约 0.15 秒抖完


# ================================================================ 枕头

class Pillow(Prop2):
    """枕头：鼓起来的软垫，四个角尖、侧面一圈中缝。默认 1.02 × 0.52 × 0.23 米（局部 X 长、Y 宽、厚），四边鼓（PIL_FULL）。
    任务给的是约 0.45 × 0.30 × 0.12，但他是大头，头连头发宽约 0.68 米，那么小的枕头在俯拍里整个被头盖住，所以放大了；
    放大后厚度跟着加到 0.23，不然像一块板。长边横着垫在头下（yaw = 90，长边顺着世界 Y）。
    他躺在原点时的标准摆法：place(pk, f, **PILLOW_LIE, ...)（窝正对后脑勺）；头要抬多高见 PILLOW_HEAD_Z / PILLOW_HEAD_LIFT / pillow_gap。
    Pillow(name, size=PIL_SIZE, dent_depth=PIL_DENT, dent_r=PIL_DENT_R)：尺寸、窝深、窝半径（一个数 = 圆窝，(沿长边, 沿短边) = 椭圆窝）。
    place / face 额外参数：
      dent      0..1：被头压出一个窝（1 = 窝深 dent_depth），窝周围略往外胀。
      dent_at   (x, y)：窝的位置（枕头局部，米），默认正中；他躺在原点时用 PILLOW_LIE['dent_at']。
      stretch   竖向拉长（>1）/ 压扁（<1），横向反着缩放、体积大致不变；冒出来用 Pillow.pop() 给。
    info 另有：head_at（窝底，世界坐标：后脑勺放这里）、waterline（圆 dict(c, r)）、waterline_seg（贴着枕头底边的跑道形水线）。
    贴字面 = 顶面外接矩形，编号 105（一般用不上）。"""
    KIND = 'pillow'

    def __init__(self, name, size=PIL_SIZE, dent_depth=PIL_DENT, dent_r=PIL_DENT_R):
        super().__init__(name)
        self.size = tuple(float(x) for x in size)
        self.dent_depth, self.dent_r = float(dent_depth), _dent_r(dent_r)
        self.H = self.size[2]
        self._S, self._T = _pil_param()

    def _spec(self):
        return []

    def _dspec(self):
        return [('body', 'pillow', ID_PILLOW)]

    def height(self, stretch=1.0, **kw):
        return self.size[2] * float(stretch)

    def _surf(self, dent=0.0, dent_at=(0.0, 0.0), stretch=1.0):
        return _pil_surf(self._S, self._T, self.size, self.dent_depth, self.dent_r, dent, dent_at, stretch)

    def _pose(self, t=0.0, **kw):
        return dict(body=np.eye(4))

    def _dverts(self, t=0.0, dent=0.0, dent_at=(0.0, 0.0), stretch=1.0, **kw):
        X, Y, zt, zb = self._surf(dent, dent_at, stretch)
        top = np.stack([X, Y, zt], 1)
        bot = np.stack([X, Y, zb], 1)
        return dict(body=np.concatenate([top, bot]))

    def _face_local(self, which=None, stretch=1.0, **kw):
        a, b = self.size[0] / 2, self.size[1] / 2
        k = 1.0 / np.sqrt(max(stretch, 1e-3))
        z = self.size[2] * stretch
        return 'body', np.array([(-a * k, -b * k, z), (-a * k, b * k, z), (a * k, b * k, z), (a * k, -b * k, z)]), ID_PILLOW

    def _extra(self, Mr, loc, dent=0.0, dent_at=(0.0, 0.0), stretch=1.0, **kw):
        X, Y, zt, zb = self._surf(dent, dent_at, stretch)
        i = int(np.argmin((X - dent_at[0]) ** 2 + (Y - dent_at[1]) ** 2))
        k = np.linalg.norm(Mr[:3, 0])
        V = G.xform(Mr, np.concatenate([np.stack([X, Y, zt], 1), np.stack([X, Y, zb], 1)]))
        return dict(head_at=G.xform(Mr, (X[i], Y[i], zt[i])),
                    waterline=dict(c=G.xform(Mr, (0, 0, 0)) * (1, 1, 0), r=float(0.55 * max(self.size[:2]) * k)),
                    waterline_seg=_wl_seg(V, _mesh('pillow')['f'], pad=0.02))

    # 「噗」地冒出来：每帧（按 dur=6 算）的 (rise, stretch)。第 2 帧整只离开水面最高（底面离水约 13 厘米），第 4 帧落回压扁。
    POP_KEYS = ((0.0, 0.0, 1.0), (1.0, 0.92, 1.32), (2.0, 1.42, 1.16), (3.0, 1.22, 0.98), (4.0, 1.0, 0.78),
                (5.0, 1.0, 1.07), (6.0, 1.0, 1.0))

    @staticmethod
    def pop(a, dur=6):
        """「噗」地冒出来：a = 冒出后第几帧（可以是小数），返回 dict(rise, stretch)，**传给 place。
        12-02 改大过冲：第 1 帧竖着拉长 1.32 倍冲出水面，第 2 帧整只腾空（rise 1.42，底面离水约 13 厘米，全景里看得出「噗」），
        第 3 帧往下掉，第 4 帧落回水面压扁到 0.78，第 5 帧弹一下，dur 帧后停稳。dur 改了按比例伸缩。"""
        u = float(a) / float(dur) * 6.0
        if u <= 0:
            return dict(rise=0.0, stretch=1.0)
        if u >= 6:
            return dict(rise=1.0, stretch=1.0)
        k = np.array(Pillow.POP_KEYS)
        return dict(rise=float(np.interp(u, k[:, 0], k[:, 1])), stretch=float(np.interp(u, k[:, 0], k[:, 2])))


# ================================================================ 三脚架摄像机

class TripodCamera(Prop2):
    """三脚架摄像机：props.Camera 的机身（黑方盒、白镜头筒、纯黑镜片、长条平提手）架在三条黑腿上，
    提手上一颗大号录制灯（半径 0.085 米，props.Camera 的小灯是 0.04），总高约 0.92 米（到灯顶），大约到他胸口。
    镜头朝 +X。侧着看最好认：yaw 取「对着相机」再偏 40–60°。
    place 额外参数：
      lamp  录制灯亮度：0 = 灭（灯泡变成一颗纯黑的球，白描边），>0 = 亮（发光体，强度 9 × lamp，可以大于 1）。
            「一闪一闪 → 越闪越慢 → 灭」用 rec_blink(t, ...)。
    info 另有：lamp（灯心）、lamp_r（灯半径，世界米）、lamp_on、lamp_k、lens（镜头前沿中心）、legs（三只脚 (3,3)）、
      waterline（三只脚各一个水线圈 list）。贴字面 = 镜片外接正方形，编号 103。"""
    KIND = 'tcam'
    H = TRI_H + REC_C[2] + REC_R

    def _spec(self):
        return [('legs', 'tc.legs', ID_DARK, False), ('body', 'tc.body', ID_DARK, False),
                ('lens', 'tc.lens', ID_SHELL, False), ('glass', 'tc.glass', ID_SCREEN, False),
                ('handle', 'tc.handle', ID_DARK, False), ('seat', 'tc.seat', ID_DARK, False),
                ('lamp', 'tc.bulb', ID_GLOW, True), ('dead', 'tc.dead', ID_SCREEN, False)]

    def _pose(self, t=0.0, lamp=1.0, **kw):
        I = np.eye(4)
        up = G.T((0, 0, TRI_H))
        out = dict(legs=I, body=up, lens=up @ G.T((0, 0, PR.CAM_LZ)), glass=up @ G.T((0, 0, PR.CAM_LZ)), handle=up,
                   seat=up)
        if float(lamp) > 0.0:
            out['lamp'] = up
        else:
            out['dead'] = up
        return out

    def _glow(self, pk, f, lamp=1.0, **kw):
        if float(lamp) > 0.0:
            pk.glow(f, self.n('lamp'), ACCENT, REC_POWER * float(lamp))

    def _face_local(self, which=None, **kw):
        r, x = 0.086, PR.CAM_LENS_X1 + 0.004
        return 'glass', np.array([(x, -r, r), (x, r, r), (x, r, -r), (x, -r, -r)]), ID_SCREEN

    def _extra(self, Mr, loc, lamp=1.0, **kw):
        legs = [G.xform(Mr, (TRI_FOOT_R * np.cos(np.radians(a)), TRI_FOOT_R * np.sin(np.radians(a)), 0.0))
                for a in TRI_LEGS]
        k = np.linalg.norm(Mr[:3, 0])
        wl = [dict(c=p * (1, 1, 0), r=float(0.06 * k)) for p in legs]
        up = G.T((0, 0, TRI_H))
        return dict(lamp=G.xform(Mr @ up, REC_C), lamp_r=float(REC_R * k), lamp_on=bool(float(lamp) > 0), lamp_k=float(lamp),
                    lens=G.xform(Mr @ up, (PR.CAM_LENS_X1, 0, PR.CAM_LZ)), legs=np.array(legs), waterline=wl)


def rec_blink(t, t_slow, t_off, hz=8.0, hz_end=2.5, duty=0.4, dim=0.55):
    """录制灯：t < t_slow 时每秒 hz 下一闪一闪；t_slow → t_off 之间频率从 hz 按比例一路降到 hz_end（越闪越慢），
    亮的那几下也越来越暗（亮度从 1 降到 dim）；t ≥ t_off 灭（0）。按秒算，世界时间、镜头时间都行，返回 0 或亮度。
    灭的那几拍返回 0 → 灯泡变黑球。整串闪烁的相位按 t_off 对齐：最后一下亮正好在 t_off 那一刻结束、接着灭，
    不会出现「最后一下亮得特别长」。
    12-02 默认参数改成 hz=8、hz_end=2.5、duty=0.4：分镜第 4 段给 12 帧（0.5 秒）闪慢再灭，24 帧每秒逐帧（# 亮 . 灭）是
      ##.##.##.##.|##..##...###|......    （竖线左边是 t_slow 之前，中间 12 帧是变慢，右边是灭）
    亮之间的空当 1 → 2 → 3 帧，看得出越闪越慢。"""
    t = float(t)
    if t >= t_off:
        return 0.0
    span = max(float(t_off) - float(t_slow), 1e-6)
    r = max(float(hz_end), 1e-3) / float(hz)

    def ph(tt):
        if tt < t_slow:
            return tt * hz
        x = tt - t_slow
        if abs(r - 1.0) < 1e-6:
            return t_slow * hz + hz * x
        return t_slow * hz + hz * span / np.log(r) * (r ** (x / span) - 1.0)

    shift = duty - (ph(t_off - 1e-6) % 1.0)
    br = 1.0 if t < t_slow else 1.0 - (1.0 - dim) * (t - t_slow) / span
    return float(br) if ((ph(t) + shift) % 1.0) < duty else 0.0


# ================================================================ 场记板

class Clapperboard(Prop2):
    """场记板：黑板身 0.80 × 0.60 米（比小号机器人 0.62 米还大），正面一块纯黑写字面（0.71 × 0.51 米，宽高比约 1.39:1；
    界面那一路的 day_ui2.tex_clapper(n) 用 fit_quad 贴这里），外面一圈细白框；上沿两根黑白斜条纹拍板条，上面那根绕左端转轴开合。
    原点在板底边中心，板面朝 +X。
    place / face 额外参数：
      open  上面那根拍板条张开多少度（0 = 合上，「咔」就是合上的那一帧；常用 0–40）。
      tilt  整块往后仰多少度（字面往上翻，俯拍时读得清）；roll 左右歪（度）。
    info 另有：grip_l / grip_r（左右两侧边中点，小机器人双手夹这里）、hinge（转轴）、tip（上拍板条右端，合上时「咔」的位置）、
      clap_tip（下拍板条右端）、waterline（圆）、waterline_seg（板底和水面的跑道形交接线）。贴字面 = 黑板面，编号 103。"""
    KIND = 'clap'
    H = CB_H + CB_STICK_H * 2 + CB_GAP

    def _spec(self):
        out = [('board', 'cb.board', ID_DARK, False), ('face', 'cb.face', ID_SCREEN, False),
               ('frame', 'cb.frame', ID_FRAME, False), ('pin', 'cb.pin', ID_DARK, False)]
        for k in range(CB_NLO):
            out.append(('lo%d' % k, 'cb.stripe#lo%d' % k, ID_FRAME if k % 2 == 0 else ID_DARK, False))
        for k in range(CB_NHI):
            out.append(('hi%d' % k, 'cb.stripe#hi%d' % k, ID_DARK if k % 2 == 0 else ID_FRAME, False))
        return out

    def _B(self, tilt=0.0, roll=0.0, **kw):
        return G.R('Y', -tilt) @ G.R('X', roll)

    def _pose(self, t=0.0, open=0.0, **kw):
        B = self._B(**kw)
        out = dict(board=B, face=B, frame=B)
        for k in range(CB_NLO):
            out['lo%d' % k] = B
        Mh = B @ G.T(CB_HINGE) @ G.R('X', float(open))
        for k in range(CB_NHI):
            out['hi%d' % k] = Mh
        out['pin'] = B @ G.T(CB_HINGE)
        return out

    def _face_local(self, which=None, **kw):
        w, h = CB_W / 2 - CB_FACE_IN, CB_H / 2 - CB_FACE_IN
        x, z = CB_T / 2 + 0.0045, CB_H / 2
        return 'face', np.array([(x, -w, z + h), (x, w, z + h), (x, w, z - h), (x, -w, z - h)]), ID_SCREEN

    def _extra(self, Mr, loc, **kw):
        B = Mr @ loc['board']
        V = G.xform(B, _mesh('cb.board')['v'].astype(np.float64))
        return dict(grip_l=G.xform(B, (0, -CB_W / 2 - 0.012, CB_H * 0.5)), grip_r=G.xform(B, (0, CB_W / 2 + 0.012, CB_H * 0.5)),
                    hinge=G.xform(B, CB_HINGE), tip=G.xform(Mr @ loc['hi0'], (0, CB_W, 0)),
                    clap_tip=G.xform(B, (0, CB_W / 2, CB_H + CB_STICK_H)),
                    waterline=dict(c=G.xform(B, (0, 0, 0)) * (1, 1, 0), r=float(CB_W * 0.62 * np.linalg.norm(Mr[:3, 0]))),
                    waterline_seg=_wl_seg(V, _mesh('cb.board')['f']))

    @staticmethod
    def clap(a, open_to=34.0, raise_dur=4, hold=3, snap=2):
        """开合一次的角度：a = 这一下开始后第几帧。raise_dur 帧张开到 open_to 度 → 停 hold 帧 → snap 帧猛地合上（合上那帧 = 「咔」，
        之后弹一下）。返回角度（度）。「咔」在第 raise_dur + hold + snap 帧。"""
        a = float(a)
        t1 = raise_dur
        t2 = t1 + hold
        t3 = t2 + snap
        if a <= 0:
            return 0.0
        if a < t1:
            return float(open_to * G.ease_out(a / t1, 2.0))
        if a < t2:
            return float(open_to)
        if a < t3:
            return float(open_to * (1.0 - G.ease_in((a - t2) / snap, 2.0)))
        b = a - t3
        return float(max(0.0, 4.0 * np.exp(-b / 1.5) * np.sin(np.pi * b / 2.0)))


# ================================================================ 对话气泡

class Bubble(Prop2):
    """对话气泡：白色鼓包（正面看是圆角胶囊，0.90 × 0.52 米、厚 0.30，scale=1），前后面平、边缘圆鼓；带一个尖尾巴（同编号，
    接缝不画线）。原点在气泡底面中心，正面朝 +X。指甲盖小气泡 = 同一个类，scale 按 bubble_scale_for() 算（要字高够大）。
    place / face 额外参数（scale 是公共参数：1 → 2 胀大一倍 → 3.5 左右半个画面）：
      press     0..1：压在水面上被挤扁（竖着压矮三成、横着胀开、底面压平贴住水面）。pos 的 z 给 0 时底面就压在水面上。
      tail_dir  尾巴朝向（度，在正面那个平面里）：0 = 朝下，90 = 朝右（局部 +Y），-90 = 朝左，180 = 朝上。
      tail_fwd  尾巴往前（+X，朝镜头那面）翘多少度。tail_len 尾巴露出的长度倍数（1 = 0.2 米 × scale）。
      tail_to(...) 直接给出对准某个点的这三个数。
      poke      「用尾巴尖点一下」的抖动，-1..1：尾巴伸长、身子跟着一颤。用 Bubble.poke(a) 按帧给。
    info 另有：tail_tip（尾巴尖，世界坐标）、avatar（左上角「甲方」头像牌中心）、right / up / normal（字面的右、上、朝外方向，
      单位向量，贴头像牌：day_ui.quad(avatar, right, up, d, d)）、avatar_d（建议头像牌直径 = 0.34 米 × scale）、
      bottom（底面最低点中心）、waterline（圆 dict(c, r)）、waterline_seg（压在水面上时贴着底边的跑道形水线，不碰水 None）。
    贴字面 = 正面中间一块（0.60 × 0.26 米 × scale，宽高比约 2.31:1），编号 106。"""
    KIND = 'bubble'
    H = BB_H

    def _spec(self):
        return [('tail', 'bubble.tail', ID_BUBBLE, False)]

    def _dspec(self):
        return [('body', 'bubble', ID_BUBBLE)]

    # ---- 变形（压在水上、点一下时颤）：身子顶点、贴字面角、挂点都走同一个函数
    @staticmethod
    def _deform(v, press=0.0, poke=0.0):
        v = np.array(v, np.float64, copy=True).reshape(-1, 3)
        p = float(np.clip(press, 0.0, 1.0))
        if poke:
            q = float(poke)
            v[:, 1] *= 1.0 + 0.05 * q
            v[:, 2] = BB_C[2] + (v[:, 2] - BB_C[2]) * (1.0 - 0.06 * q)
        if p > 0:
            v[:, 2] *= 1.0 - 0.30 * p
            v[:, 1] *= 1.0 + 0.20 * p
            v[:, 0] *= 1.0 + 0.12 * p
            z = v[:, 2] - 0.10 * BB_H * p
            flat = z < -0.004
            z[flat] = -0.004
            v[flat, :2] *= 1.0 + 0.06 * p
            v[:, 2] = z
        return v

    def _pose(self, t=0.0, tail_dir=0.0, tail_fwd=0.0, tail_len=1.0, poke=0.0, press=0.0, **kw):
        d = self._tail_d(tail_dir, tail_fwd)
        c = self._deform(BB_C, press, poke)[0]
        root, L_in = self._tail_root(c, tail_dir, tail_fwd)
        L = L_in + BB_TAIL_LEN * float(tail_len) * (1.0 + 0.3 * max(float(poke), 0.0))
        rad = BB_TAIL_R * (1.0 - 0.15 * p_(press))
        Mt = G.frame(root, d, (1, 0, 0)) @ G.S((rad, rad, L))
        return dict(body=np.eye(4), tail=Mt)

    @staticmethod
    def _tail_root(c, tail_dir, tail_fwd):
        """尾巴根：放在气泡中间那层（前后厚度的正中）、沿正面内的方向走到 0.62 倍边缘处。尾巴往前翘时也从侧边钻出来，
        不会从正面戳穿、挡住字。返回 (根的位置, 根到侧边那段藏在身子里的长度)。"""
        dp = Bubble._tail_d(tail_dir, 0.0)
        e = _bb_edge(dp)
        cf = max(float(np.cos(np.radians(np.clip(tail_fwd, -70.0, 70.0)))), 0.34)
        return np.asarray(c, np.float64) + dp * (0.62 * e), (0.38 * e) / cf

    @staticmethod
    def _tail_d(tail_dir, tail_fwd):
        a, b = np.radians(tail_dir), np.radians(tail_fwd)
        return np.array((np.sin(b), np.sin(a) * np.cos(b), -np.cos(a) * np.cos(b)))

    def _dverts(self, t=0.0, press=0.0, poke=0.0, **kw):
        return dict(body=self._deform(_BB_V, press, poke))

    def _face_local(self, which=None, press=0.0, poke=0.0, **kw):
        w, z0, z1 = BB_FACE
        x = BB_D / 2 + 0.004
        c = np.array([(x, -w, z1), (x, w, z1), (x, w, z0), (x, -w, z0)])
        return 'body', self._deform(c, press, poke), ID_BUBBLE

    def _extra(self, Mr, loc, press=0.0, poke=0.0, **kw):
        Mt = Mr @ loc['tail']
        tip = G.xform(Mt, (0, 0, 1.0))
        av = self._deform(np.array([(BB_D / 2 + 0.01, BB_AVATAR[0], BB_AVATAR[1])]), press, poke)[0]
        k = float(np.linalg.norm(Mr[:3, 0]))
        bot = self._deform(np.array([(0.0, 0.0, 0.0)]), press, poke)[0]
        V = G.xform(Mr, self._deform(_BB_V, press, poke))
        return dict(tail_tip=tip, avatar=G.xform(Mr, av), right=G.norm(Mr[:3, 1]), up=G.norm(Mr[:3, 2]),
                    normal=G.norm(Mr[:3, 0]), avatar_d=float(BB_AVATAR_D * k), bottom=G.xform(Mr, bot),
                    waterline=dict(c=G.xform(Mr, bot) * (1, 1, 0), r=float(BB_W * 0.42 * (1 + 0.3 * p_(press)) * k)),
                    waterline_seg=_wl_seg(V, _BB_F))

    # ---- 尾巴
    def tail_to(self, pos, target, yaw=0.0, scale=1.0, rise=1.0, squash=1.0, press=0.0, reach=1.0):
        """尾巴尖对准世界坐标 target：返回 dict(tail_dir, tail_fwd, tail_len)，**传给 place。
        reach<1 时尾巴尖停在差一点够到的地方（点之前的预备）。够不着时尾巴拉长（最长 4 倍）。"""
        Mr = self.root(pos, yaw, rise, squash, scale)
        loc = np.linalg.inv(Mr) @ np.append(np.asarray(target, np.float64), 1.0)
        c = self._deform(BB_C, press)[0]
        v0 = loc[:3] - c
        dr = float(np.degrees(np.arctan2(v0[1], -v0[2])))       # 正面内的朝向：从中心看目标
        root, _ = self._tail_root(c, dr, 0.0)
        v = loc[:3] - root                                       # 根在这个朝向上，从根量到目标
        dist = float(np.linalg.norm(v))
        d = v / max(dist, 1e-9)
        fwd = float(np.degrees(np.arcsin(np.clip(d[0], -1, 1))))
        _, L_in = self._tail_root(c, dr, fwd)
        vis = dist * reach - L_in
        return dict(tail_dir=dr, tail_fwd=fwd, tail_len=float(np.clip(vis / BB_TAIL_LEN, 0.15, 4.0)))

    @staticmethod
    def poke(a, dur=6):
        """点一下：a = 点下去之后第几帧，返回 poke 值。前 2 帧猛地伸出去（到 1），之后来回颤两下衰减，dur 帧后归 0。"""
        a = float(a)
        if a <= 0 or a >= dur:
            return 0.0
        if a < 2:
            return float(np.sin(np.pi / 2 * a / 2))
        b = a - 2
        return float(np.exp(-b / 1.6) * np.cos(np.pi * b / 1.6))


def p_(x):
    return float(np.clip(x, 0.0, 1.0))


ZAIMA_INK = 0.88          # day_ui2.tex_zaima(bubble=False)（只出字）贴进气泡字面后，「在吗」字高占字面高的比例（12-02 实测）


def bubble_scale_for(char_px, dist, lens, res=(960, 540), ink=None):
    """气泡要多大（scale）「在吗」两个字在画面上才有 char_px 像素高：dist = 气泡字面离镜头多远（米，沿视线），
    lens = 镜头焦距（和 pk.cam 一样，36 毫米画幅），res = 出图尺寸（半尺寸 960×540）。ink = 字高占字面高的比例，
    不给 = ZAIMA_INK（贴 day_ui2.tex_zaima(bubble=False) 用 fit_quad 放进字面）。
      例：分镜第 5 段指甲盖小气泡要字高 1/10 画面（半尺寸 54 像素）。演示 small 机位：lens 35、字面离镜头 0.95 米、按 60 像素算
      → bubble_scale_for(60, 0.95, 35) = 0.267，出图实测「在」59、「吗」55 像素（目标给 60 是留余量：斜看和尾巴点一下会小几像素）。"""
    fpx = float(lens) / 36.0 * float(res[0])
    k = ZAIMA_INK if ink is None else float(ink)
    face_h = float(char_px) * float(dist) / fpx / k
    return face_h / (BB_FACE[2] - BB_FACE[1])


# ---- 泡沫雨（气泡被盖破时）
class Foam:
    """气泡被盖破变成「泡沫雨」：小白球从气泡身上各处迸出来，手摆的抛物线（fx.toss_plan）落到水面，
    在水面停一下再缩没。没有物理碰撞，球和球、球和人都会互相穿过去（动态分镜够用）。
    数量上限：整个镜头（一个场景包）里所有 Foam 加起来不超过 FOAM_MAX = 20 个（分镜规矩），burst 和 add_to 都会查。
    用法（build 里登记一次、逐帧摆）：
      fm = P2.Foam('fm', n=16, seed=3)
      fm.burst(f0, center, size=(宽, 厚, 高), scale=1)   # 气泡破的那一帧、气泡中心、气泡大小（米，已乘 scale）——在 add_to 之前
      fm.add_to(pk)
      for f in range(F): balls = fm.place(pk, f)        # [(位置, 半径) 或 None]
      for f_land, p in fm.landings(): sp.ripple(wt(f_land), p, ...)   # 每个球落水出一圈小涟漪（也要在 sp.add_to 之前登记）
    球的半径：r × √scale（默认 r=(0.05, 0.11)；scale 3 时 0.087–0.19 米），出来头两帧从一半大长到全大。编号 109（白色）。"""

    def __init__(self, name, n=16, seed=0, r=(0.05, 0.11), float_=5, shrink=5):
        assert 1 <= n <= FOAM_MAX, '泡沫不超过 %d 个' % FOAM_MAX
        self.name, self.n, self.seed = name, int(n), int(seed)
        self.r = tuple(r)
        self.float_, self.shrink = int(float_), int(shrink)
        self.ev = []

    def count(self):
        """已经登记了多少个球（所有 burst 加起来）。"""
        return sum(len(p) for p in self.ev)

    def burst(self, f0, center, size, scale=1.0, up=0.06, out=0.07):
        """第 f0 帧炸开：球从中心为 center、大小 size=(宽, 厚, 高) 的椭球表面各处迸出，速度往外 out、往上 up（米/帧）。"""
        assert self.count() + self.n <= FOAM_MAX, '泡沫总数超过 %d 个（这个 Foam 已有 %d 个，再炸 %d 个）' % (
            FOAM_MAX, self.count(), self.n)
        rng = np.random.default_rng([self.seed, len(self.ev), 77])
        c = np.asarray(center, np.float64)
        hs = np.asarray(size, np.float64) / 2
        plans = []
        for i in range(self.n):
            th = rng.uniform(0, 2 * np.pi)
            z = rng.uniform(-0.7, 0.95)
            d = np.array((np.sqrt(1 - z * z) * np.cos(th), np.sqrt(1 - z * z) * np.sin(th), z))
            p0 = c + d * hs * rng.uniform(0.55, 0.95)
            rad = rng.uniform(*self.r) * float(scale) ** 0.5
            v = d * out * rng.uniform(0.5, 1.2) * float(scale) ** 0.5 + np.array((0, 0, up * rng.uniform(0.3, 1.2)))
            pl = toss_plan(p0, v, ground=0.0, hr=-rad * 0.3, grav=GRAV * 0.7, bounce=0.18, slide=0.3)
            plans.append(dict(plan=pl, r=float(rad), f0=int(f0)))
        self.ev.append(plans)

    def add_to(self, pk):
        apply(pk)
        have = sum(1 for o in pk.objects if o.get('id') == ID_FOAM)
        assert have + self.count() <= FOAM_MAX, '整个镜头的泡沫超过 %d 个（包里已有 %d 个，这次 %d 个）' % (
            FOAM_MAX, have, self.count())
        for e, plans in enumerate(self.ev):
            for i, _ in enumerate(plans):
                pk.add('prop2.foam.%s.%d.%d' % (self.name, e, i), _mesh('foam'), id=ID_FOAM, mesh_key='props2.foam')
        return self

    def place(self, pk, f):
        out = []
        for e, plans in enumerate(self.ev):
            for i, b in enumerate(plans):
                a = f - b['f0']
                if a < 0:
                    out.append(None)
                    continue
                pl = b['plan']
                rest = pl['t1'] + pl['t2']
                k = 1.0
                if a > rest + self.float_:
                    k = 1.0 - (a - rest - self.float_) / float(self.shrink)
                if k <= 0.02:
                    out.append(None)
                    continue
                p, _, _ = toss_at(pl, a)
                r = b['r'] * min(1.0, 0.5 + a * 0.25) * k
                pk.xf(f, 'prop2.foam.%s.%d.%d' % (self.name, e, i), G.T(p) @ G.S(r))
                out.append((p, r))
        return out

    def landings(self):
        """[(落水那一帧, 落点)]：给每个球登记一圈小涟漪用。"""
        out = []
        for plans in self.ev:
            for b in plans:
                pl = b['plan']
                out.append((int(round(b['f0'] + pl['t1'])), np.array((pl['p1'][0], pl['p1'][1], 0.0))))
        return out


# ================================================================ 纸塔

class PaperTower(Prop2):
    """纸塔：一整根白色方柱（默认 0.34 米见方 = 第一期稿纸摞 props.PaperStack 的纸边长；六截各 0.5 米，最高 3.0 米），
    每截是 8 张 6.25 厘米厚的纸叠起来（编号 107 / 108 一张一张交替，张与张之间出细层线，读成一沓纸），
    四条竖棱上下连成一条，背光面只排线不涂黑；倒塌时一截（8 张）一起动；
    顶上一张翘起来的纸（编号 102，0.33 米见方、翘 40°，和稿纸摞最上面那张一样，「改」贴这张）。
    PaperTower(name, seed=None, width=PT_W)：seed 倒塌时各截乱转的种子（默认按名字算）；width 柱子边长（米）。
    place / face 额外参数：
      height  露出水面多高（米，0–3.0）。长高时整根从水里往上顶（层线跟着往上走），露出来的部分永远是塔顶那几截。
      curl    0..1：顶上那张纸翘多少（1 = 40°，0 = 平躺）。上面要趴东西时给 0。
      lean    (dx, dy)：往一边歪，顶上偏多少米（按高度平方往上递增），局部坐标。长到 3 米时给一点晃显得摇摇欲坠。
      fall    盖章盖在塔脚后第几帧（None / 负数 = 立着）。塌法：最底下一截被打飞出去，上面几截一边往下掉、一边往 side 那边歪倒、
              各自乱转，约 11 帧全部没入水面；顶上那张纸飘一下，最多 sheet_fall 帧（默认 12）也落进水里。
      side    往哪边倒（度，局部方位，0 = +X 正面那边，90 = +Y）。
      sheet   False = 不摆顶上那张纸（12-02 加：镜头要自己处理那张「改」时用，比如第 2 段粘在大号头上飞走；
              info['sheet_M'] 给出它这一帧该在的位置，交给 TopSheet.place_M 接着摆就能无缝接上）。
      sheet_fall  塌了以后顶纸最多几帧落进水里（默认 12）。
    info 另有：top（塔顶中心：趴在上面的东西摆这里，已算上 lean；倒塌时跟着最上面那截走）、segs（这一帧露出几截）、
      sheet（顶上那张纸的中心，没摆 = None）、sheet_M（顶纸那一帧的 4×4，sheet=False 时也给）、sheet_face（顶纸贴字面四个角，同上）、
      waterline（塔脚水线圈 dict(c, r)）。"""
    KIND = 'tower'
    H = PT_MAX

    def __init__(self, name, seed=None, width=PT_W):
        super().__init__(name)
        seed = zlib.crc32(name.encode()) if seed is None else int(seed)
        rng = np.random.default_rng(seed)
        n = PT_NSEG
        self.w = float(width)
        self.top_w = self.w - (PT_W - PT_TOP_W)
        self.jit = np.zeros((n, 3))                        # 12-02：每截不再错开、不再转角（旧版 ±8 毫米、±1.5° 读成一摞盒子）
        self.fall_r = np.stack([rng.uniform(-1, 1, n), rng.uniform(-1, 1, n), rng.uniform(0.7, 1.3, n)], 1)

    def _spec(self):
        out = [('top', 'pt.top#%.4f' % self.top_w, ID_FACE, False)]
        for i in range(PT_NSEG):              # i = 从上往下数第几截，j = 这一截里从下往上第几张
            for j in range(PT_SHEETS):
                out.append(('s%d.%d' % (i, j), 'pt.seg#%.4f' % self.w, ID_TOWER_A if j % 2 == 0 else ID_TOWER_B, False))
        return out

    @staticmethod
    def _sheets(out):
        """一截（键 s<i>，截中心的 4×4）→ 这一截的 8 张纸（键 s<i>.<j>）。"""
        res = {}
        for k, M in out.items():
            if k.startswith('s'):
                for j in range(PT_SHEETS):
                    res['%s.%d' % (k, j)] = M @ G.T((0, 0, -PT_SEG_H / 2 + (j + 0.5) * PT_PITCH))
            else:
                res[k] = M
        return res

    def height(self, height=PT_MAX, curl=1.0, **kw):
        return float(max(height, 0.0)) + self.top_w * np.sin(np.radians(PT_CURL * curl)) + PT_TOP_D

    def _shift(self, z, h, lean):
        if h <= 0:
            return np.zeros(2)
        u = np.clip(z / h, 0, 1) ** 2
        return np.asarray(lean, np.float64)[:2] * u

    def _stand(self, height, lean):
        """立着时每截的矩阵和中心：[(i, M)]，以及顶面中心。"""
        h = float(np.clip(height, 0.0, PT_MAX))
        segs = []
        for i in range(PT_NSEG):
            ztop = h - i * PT_SEG_H
            if ztop <= 0.0:
                break
            zc = ztop - PT_SEG_H / 2
            sx, sy = self._shift(zc, h, lean)
            segs.append((i, G.T((sx, sy, zc))))
        sx, sy = self._shift(h, h, lean)
        return segs, np.array((sx, sy, h))

    def _sheet_local(self, height=PT_MAX, curl=1.0, lean=(0.0, 0.0), fall=None, side=0.0, sheet_fall=PT_SHEET_FALL, **kw):
        """顶纸这一帧的局部 4×4（落进水里以后 None）。"""
        segs, top = self._stand(height, lean)
        hinge = G.T((self.w / 2 - PT_HINGE, 0, 0))
        if fall is None or fall < 0:
            return G.T(top) @ hinge @ G.R('Y', PT_CURL * curl)
        if not segs:
            return None
        a = float(fall)
        sd = np.radians(side)
        dirv = np.array((np.cos(sd), np.sin(sd), 0.0))
        perp = np.array((-dirv[1], dirv[0], 0.0))
        sf = max(float(sheet_fall), 2.0)
        v_up = 0.03
        g_s = 2.0 * (top[2] + v_up * sf + 0.06) / (sf * sf)     # 落到 sf 帧时正好没入水面 6 厘米
        pos = top + dirv * (0.05 * a) + perp * 0.03 * a + np.array((0, 0, v_up * a - 0.5 * g_s * a * a))
        if pos[2] <= -0.05:
            return None
        return (G.T(pos) @ G.R_axis(dirv + perp * 0.5, 25.0 * np.sin(0.5 * a)) @ G.R('Z', 14.0 * a)
                @ hinge @ G.R('Y', PT_CURL * curl * max(0.0, 1.0 - a / 8.0)))

    def _pose(self, t=0.0, height=PT_MAX, curl=1.0, lean=(0.0, 0.0), fall=None, side=0.0, sheet=True,
              sheet_fall=PT_SHEET_FALL, **kw):
        segs, top = self._stand(height, lean)
        out = {}
        Ms = self._sheet_local(height, curl, lean, fall, side, sheet_fall) if sheet else None
        if fall is None or fall < 0:
            for i, M in segs:
                out['s%d' % i] = M
            if Ms is not None:
                out['top'] = Ms
            return self._sheets(out)
        a = float(fall)
        g = GRAV * 1.15
        sd = np.radians(side)
        dirv = np.array((np.cos(sd), np.sin(sd), 0.0))
        perp = np.array((-dirv[1], dirv[0], 0.0))
        n = len(segs)
        for j, (i, M) in enumerate(segs):
            fb = n - 1 - j                         # 从下往上数第几截（0 = 最底下那截）
            r = self.fall_r[i]
            c = M[:3, 3].copy()
            if fb == 0:                            # 最底下那截被打飞：往 side 的反方向滑出去、翻倒、沉
                d = -dirv * (0.10 * a - 0.0035 * a * a) + perp * 0.02 * a * r[0]
                d[2] = -0.012 * a * a
                rot = G.R_axis(np.cross((0, 0, 1), -dirv) + 1e-6, min(85.0, 22.0 * a)) @ G.R('Z', 9.0 * r[1] * a)
            else:
                d = dirv * (0.006 + 0.0045 * fb) * a * a * r[2] + perp * 0.01 * a * r[0]
                d[2] = -0.5 * g * a * a * (0.85 + 0.03 * fb)
                ang = min(80.0, (3.0 + 2.6 * fb) * a * r[2])
                rot = G.R_axis(np.cross((0, 0, 1), dirv) + 1e-6, ang) @ G.R('Z', 6.0 * r[1] * a)
            cn = c + d
            if cn[2] + PT_SEG_H * 0.75 < 0.0:      # 整截没进水里
                continue
            out['s%d' % i] = G.T(cn) @ rot @ G.T(-c) @ M
        if Ms is not None:
            out['top'] = Ms
        return self._sheets(out)

    def _face_local(self, which=None, **kw):
        L, w, z = self.top_w, self.top_w / 2, PT_TOP_D
        return 'top', np.array([(-L, -w, z), (-L, w, z), (0, w, z), (0, -w, z)]), ID_FACE

    def _info(self, Mr, loc, shown, t=0.0, **kw):
        info = dict(base=G.xform(Mr, (0, 0, 0)), shown=bool(shown and len(loc) > 0), face_id=ID_FACE)
        h = self.height(**kw)
        info['height'] = float(h * Mr[2, 2])
        info['center'] = G.xform(Mr, (0, 0, h / 2))
        ql = self._face_local()[1]
        if 'top' in loc:
            info['face'] = G.xform(Mr @ loc['top'], ql)
            info['sheet'] = G.xform(Mr @ loc['top'], (-self.top_w / 2, 0, PT_TOP_D))
        else:
            info['face'] = np.zeros((4, 3))
            info['sheet'] = None
            info['shown_face'] = False
        sk = {k: kw[k] for k in ('height', 'curl', 'lean', 'fall', 'side', 'sheet_fall') if k in kw}
        Ms = self._sheet_local(**sk)
        info['sheet_M'] = (Mr @ Ms) if Ms is not None else None
        info['sheet_face'] = G.xform(Mr @ Ms, ql) if Ms is not None else None
        segs, top = self._stand(kw.get('height', PT_MAX), kw.get('lean', (0.0, 0.0)))
        fall = kw.get('fall')
        if fall is not None and fall >= 0 and segs:
            k0 = 's%d.%d' % (segs[0][0], PT_SHEETS - 1)          # 最上面那截的最上面一张
            info['top'] = G.xform(Mr @ loc[k0], (0, 0, PT_PITCH / 2)) if k0 in loc else G.xform(Mr, (0, 0, -1.0))
        else:
            info['top'] = G.xform(Mr, top + (0, 0, PT_TOP_D))
        info['segs'] = len({k.split('.')[0] for k in loc if k.startswith('s')})
        k = float(np.linalg.norm(Mr[:3, 0]))
        info['waterline'] = dict(c=G.xform(Mr, (0, 0, 0)) * (1, 1, 0), r=float(self.w * 0.78 * k))
        return info

    def place(self, pk, f, pos, yaw=0.0, rise=1.0, squash=1.0, t=0.0, scale=1.0, **kw):
        info = super().place(pk, f, pos, yaw, rise, squash, t, scale, **kw)
        return info


class TopSheet(Prop2):
    """单独一张翘角的纸（和纸塔、稿纸摞最上面那张一样：0.33 米见方、厚 1.2 厘米、编号 102，「改」贴这张）。12-02 加：
    纸塔用 sheet=False 不摆顶纸时，镜头拿它接手（第 2 段粘在大号头上飞走、第 8 段被光柱冲掉飘走）。
    TopSheet(name, width=PT_TOP_W)。原点在纸底面中心，+X 那条边是铰链（翘起时 -X 那边抬起来）。
      .place(pk, f, pos, yaw=0, rise=1, curl=0, tilt=0, roll=0, ...) -> info   平时这样摆：curl 翘多少（0..1，1 = 40°），
                                                                            tilt 绕局部 Y 仰、roll 绕局部 X 歪（度）
      .place_M(pk, f, M) -> 贴字面四个角                                     直接给一个 4×4（比如纸塔 info['sheet_M']，或者
                                                                            「大号头顶的矩阵 @ 一点偏移」），无缝接手
    贴字面 = 纸的上表面（四个角从正面看左上、右上、右下、左下），编号 102。"""
    KIND = 'sheet'
    H = PT_TOP_D

    def __init__(self, name, width=PT_TOP_W):
        super().__init__(name)
        self.w = float(width)

    def _spec(self):
        return [('top', 'pt.top#%.4f' % self.w, ID_FACE, False)]

    def height(self, curl=0.0, **kw):
        return PT_TOP_D + self.w * float(np.sin(np.radians(PT_CURL * curl)))

    def _pose(self, t=0.0, curl=0.0, tilt=0.0, roll=0.0, **kw):
        return dict(top=G.R('Y', -tilt) @ G.R('X', roll) @ G.T((self.w / 2, 0, 0)) @ G.R('Y', PT_CURL * curl))

    def _face_local(self, which=None, **kw):
        L, w, z = self.w, self.w / 2, PT_TOP_D
        return 'top', np.array([(-L, -w, z), (-L, w, z), (0, w, z), (0, -w, z)]), ID_FACE

    def _extra(self, Mr, loc, **kw):
        return dict(sheet_M=Mr @ loc['top'])

    def place_M(self, pk, f, M):
        """直接按 4×4 摆（M = 纸的部件矩阵，和纸塔 info['sheet_M'] 同一种量），返回贴字面四个角。"""
        M = np.asarray(M, np.float64)
        pk.xf(f, self.n('top'), M)
        return G.xform(M, self._face_local()[1])


# ================================================================ 二维：水线圈

def _wl_path(c, r, a=None, b=None, w=None, n=48):
    """水线的一圈点：圆（中心 c、半径 r），或者跑道（两头圆心 a、b，半宽 w）。
    返回 (点 (m, 2), 每个点的「根」(m, 2))：点 = 根 + 往外的一段，抖动只抖往外那段，不把跑道拉长缩短。"""
    if a is not None and b is not None and w is not None:
        a, b = np.asarray(a, np.float64)[:2], np.asarray(b, np.float64)[:2]
        L = float(np.linalg.norm(b - a))
        u = (b - a) / L if L > 1e-6 else np.array((1.0, 0.0))
        v = np.array((-u[1], u[0]))
        th = np.linspace(-np.pi / 2, np.pi / 2, n // 2 + 1)
        d1 = np.cos(th)[:, None] * u + np.sin(th)[:, None] * v
        d2 = -d1
        pts = np.concatenate([b[None] + w * d1, a[None] + w * d2, b[None] + w * d1[:1]])
        base = np.concatenate([np.repeat(b[None], len(th), 0), np.repeat(a[None], len(th), 0), b[None]])
        return pts, base
    c = np.asarray(c, np.float64)[:2]
    th = np.linspace(0, 2 * np.pi, n + 1)
    return np.stack([c[0] + r * np.cos(th), c[1] + r * np.sin(th)], 1), np.repeat(c[None], n + 1, 0)


def waterline(cv, wl, f=0, width=2.6, power=1.0, seed=0, wobble=0.06, ring2=0.0, t=None, period=1.1, kb=None):
    """东西和水面相交处的白色水线：wl = info['waterline']（圆 dict(c, r)）、info['waterline_seg']（跑道 dict(a, b, w, ...)）
    或它们的列表。画在水面上（z=0.004），会被前面的东西挡住（后半圈被东西自己挡掉）。每 2 帧轻轻抖一下。
    ring2>0 时外面再画一圈淡一点的（半径 × (1 + ring2)）。
    t（12-02 加，秒，世界时间）：给了就再画一圈往外扩、渐淡的虚线涟漪（每 period 秒一圈，和 day_ui2.waterline 同一个样子）。
    width 是 1080p 像素线宽：要和 day_ui2.waterline 一样粗给 width=4.0。
    kb（12-03 播放速度）：手抖第几拍，给了就不用 int(f) // 2（改速度以后 f 是小数故事帧，按它数拍子会两拍两拍两拍一拍地不匀；
    1 分钟版 draw 里给 C.cad_of(ctx, f, 2) = 成片帧号 // 2）。不给（None）和以前一样。"""
    if wl is None:
        return
    if isinstance(wl, (list, tuple)):
        for i, w in enumerate(wl):
            waterline(cv, w, f, width, power, seed + i * 31, wobble, ring2, t, period, kb)
        return
    seg = wl.get('a') is not None and wl.get('b') is not None and wl.get('w')
    r = float(wl['w'] if seg else wl['r'])
    if r <= 0:
        return
    k = int(f) // 2 if kb is None else int(kb)
    rng = np.random.default_rng((int(seed) * 7919 + k * 104729) % (2 ** 32))
    ph = rng.uniform(0, 2 * np.pi, 2)

    def ring(rr, pw, wd, dashes=0):
        if seg:
            pts, base = _wl_path(None, None, wl['a'], wl['b'], rr)
        else:
            pts, base = _wl_path(wl['c'], rr)
        m = len(pts)
        s = np.linspace(0, 2 * np.pi, m)
        wob = 1.0 + wobble * (0.6 * np.sin(3 * s + ph[0]) + 0.4 * np.sin(5 * s + ph[1]))
        pts = base + (pts - base) * wob[:, None]
        P3 = np.concatenate([pts, np.full((m, 1), 0.004)], 1)
        if dashes <= 0:
            cv.poly3d(P3, wd * cv.k, layer='ink_white', power=pw)
            return
        per = max(m // dashes, 2)
        for j in range(0, m - 1, per):
            cv.poly3d(P3[j:j + int(per * 0.8) + 1], wd * cv.k, layer='ink_white', power=pw)

    ring(r, power, width)
    if ring2 > 0:
        ring(r * (1 + ring2), power * 0.55, width)
    if t is not None:
        e = (float(t) / period) % 1.0
        rr = r * (1.15 + 1.4 * (1 - (1 - e) ** 2)) + 0.05
        al = (1 - e) ** 1.4 * power
        if al > 0.01:
            ring(rr, al, max(1.0, width * 0.7 * (1 - 0.5 * e)), dashes=7)


KINDS = dict(title=TitleBoard, pillow=Pillow, tcam=TripodCamera, clap=Clapperboard, bubble=Bubble, tower=PaperTower,
             sheet=TopSheet)
