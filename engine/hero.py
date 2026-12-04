"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

主角「柿子」：造型 + 骨架 + 披风 + 弹性件（柿子叶、翘起的那撮头发）+ 拍板杖。

造型出处：videocut-vibe/film/xiaoshizi.js 的方块小人（圆角方头、黑卷发、头顶柿子、黑 T 恤胸口芯片、黑裤白底板鞋），
按分镜角色表改成约 2.5 头身、发顶约 1.39 米（柿子顶约 1.55 米），腿和前臂拉长，好看出膝盖和手肘；
再加一件及膝短披风（柿子橙，布料模拟）和一根 1.45 米的拍板杖（顶上一块 ◆ 印章）。

上墨分工（编号 2–19 正常版、17/18 黑影版，见 STYLES）：
  脸和手 = 受光定色（亮处留白、暗处排线）；头发、T 恤、裤子、鞋面、杖箍 = 涂黑只在最亮处出白排线；
  披风和柿子 = 柿子橙；鞋底、芯片、杖身 = 永远白；五官 = 纯黑不描边（贴在头的圆角表面上，侧过去也跟着包）。
  黑影版（shade=True）：同一个模型全身涂黑、白色外轮廓，只有双眼发橙光；编号、物体名都和正常版错开，能同框。

用法（镜头的 build 里）
  import hero as H
  h = H.Hero('hero')                                 # 黑影版：H.Hero('shade', shade=True)
  h.add_to(pk)                                       # 登记零件和样式（一个镜头每个实例调一次）
  h.reset(H.POSES['stand'], H.root((0, 0, 0), 0), wind)       # 开拍前把披风、叶子按这个姿势垂好
  for f in range(F):
      info = h.place(pk, f, pose(f), H.root((x, 0, 0), yaw), brow=.5, fruit=.3, turn=-30, wind=wind)
      pk.extra.setdefault('hero', []).append(H.Hero.anchors(info))   # 要传给 draw 的点（JSON 安全）
  镜头的 draw 里：H.draw_glow(cv, ctx.extra['hero'][f])      # 柿子辉光、远景眼睛光点（fruit / eyes > 0 才画）
  pose(f) 可以是 POSES 里的姿势、rig.mix 混出来的、rig.Track.pose(f)，或 gait('dash', 已跑距离)。
  root 也可以直接给 4×4 矩阵（rig.Track.root_at(f)）或 (位置, 朝向度数)。
  杖换到左手：H.mirror(姿势)（整个姿势左右镜像）。

坐标约定同 rig.py：角色局部 +X 正前、+Y 左手、+Z 上，脚底 z=0，单位米。
"""
import inspect
import numpy as np
import cv2
import geom as G
import ids
import comp
from brand import GLOW_HOT
import sim
from rig import Skeleton, P, mirror as _rig_mirror

# ================================================================ 编号和上墨样式（2–19）
IDS = dict(skin=2, hair=3, tee=4, pants=5, shoe=6, sole=7, cape=8, fruit=9, calyx=10, leaf=11,
           face=12, chip=13, core=14, staff=15, stamp=16, band=19)
SHADE_BODY, SHADE_CAPE = 17, 18
SHADE_IDS = {k: SHADE_BODY for k in IDS}
SHADE_IDS['cape'] = SHADE_CAPE
_NO_WHITE = 9.0                     # t_lit 设到够不着：涂黑的东西不出白排线
STYLES = {
    2: dict(name='柿子·皮肤', fill='tone', hatch=32.0, outline=1.0, crease=0.8),
    3: dict(name='柿子·头发', fill='black', hatch=58.0, outline=1.0, crease=0.7, t_lit=0.74),
    4: dict(name='柿子·T恤', fill='black', hatch=48.0, outline=1.0, crease=0.6, t_lit=0.72),
    5: dict(name='柿子·裤子', fill='black', hatch=122.0, outline=1.0, crease=0.6, t_lit=0.72),
    6: dict(name='柿子·鞋面', fill='black', hatch=40.0, outline=1.0, crease=0.6, t_lit=0.72),
    7: dict(name='柿子·鞋底', fill='white', outline=1.0, crease=0.5),
    8: dict(name='柿子·披风', fill='accent', hatch=64.0, outline=1.1, crease=1.0, t_lit=0.62, t_mid=0.42, t_dark=0.1),
    9: dict(name='柿子·柿子', fill='accent', hatch=24.0, outline=1.1, crease=0.4, t_mid=0.22, t_dark=0.06),
    10: dict(name='柿子·柿蒂', fill='black', outline=0.8, crease=0.0, t_lit=_NO_WHITE),
    11: dict(name='柿子·叶子', fill='tone', hatch=70.0, outline=0.9, crease=1.8, t_lit=0.45, t_mid=0.22),   # 折线加粗：叶脉
    12: dict(name='柿子·五官', fill='black', outline=0.0, crease=0.0, t_lit=_NO_WHITE),
    13: dict(name='柿子·芯片', fill='white', outline=0.9, crease=0.4),
    14: dict(name='柿子·芯片芯', fill='black', outline=0.0, crease=0.0, t_lit=_NO_WHITE),
    15: dict(name='柿子·杖身', fill='white', outline=0.9, crease=0.3),
    16: dict(name='柿子·印章', fill='tone', hatch=18.0, outline=1.1, crease=1.0, t_lit=0.42, t_mid=0.2),
    SHADE_BODY: dict(name='黑影·身体', fill='black', outline=1.25, crease=0.45, t_lit=_NO_WHITE),
    SHADE_CAPE: dict(name='黑影·披风', fill='black', outline=1.25, crease=0.45, t_lit=_NO_WHITE),
    19: dict(name='柿子·杖箍', fill='black', outline=1.0, crease=0.5, t_lit=_NO_WHITE),
}

# 发光：光层颜色取柿子橙的 1.65 次方（同 fx.py 的 FIRE），屏幕混合 + 辉光之后正好落回柿子橙
GLOW_RGB = tuple(float(c) ** 1.65 for c in comp.ACCENT)
# GLOW_HOT 由品牌色提供；默认保持原来的亮果心颜色。
EYE_GLOW = 4.6                      # 眼睛发光体的最大强度（eyes=1）；从 0 连续往上加，不跳
SHADE_EYE_GLOW = 9.0

# ================================================================ 比例（米）
SKEL = dict(pelvis_up=0.05, spine=0.10, chest=0.17, neck=0.03, head=0.42,
            shoulder_w=0.21, shoulder_drop=0.035, upper_arm=0.16, forearm=0.18, hand=0.06,
            hip_w=0.088, hip_drop=0.03, thigh=0.20, shin=0.19, ankle=0.07, foot=0.17,
            weapon_len=1.45, r_torso=0.12, r_head=0.22, r_arm=0.06, r_leg=0.08)
HEIGHT = 1.35                       # 到发顶；头顶柿子再高约 0.17
STAFF_LEN = SKEL['weapon_len']
HEAD = dict(d=0.42, w=0.48, h=0.42, r=0.12, cx=0.02, taper=0.95)   # 头：深、宽、高、圆角、往前偏、下巴收窄（y）
FACE_X = HEAD['cx'] + HEAD['d'] / 2                                # 脸的正面在头坐标里的 x
# 五官（头坐标：y 往左为正，z 从头底量起）。贴在头的圆角表面上，越过圆角的部分跟着包到侧面 / 下巴
FACE = dict(eye=dict(y=0.106, z=0.195, w=0.058, h=0.086),
            brow=dict(y=0.104, z=0.272, len=0.104, th=0.034, drop=0.034),
            mouth=dict(z=0.118, w=0.086, h=0.017, z_open=0.104, w_open=0.20, h_open=0.13))
FRUIT_AT = ((-0.01, -0.03, 0.535), (-6.0, -7.0, 14.0))    # 柿子底心在头坐标里的位置、(rx, ry, rz) 倾斜
FRUIT_S = 1.25                      # 柿子整体放大（果身、蒂、叶的根都按这个比例）
FRUIT_R = 0.116 * FRUIT_S           # 果身最宽处半径
GEM_H = 0.28                        # ◆ 印章的高（宽 0.27，接近正菱形）


def root(pos=(0, 0, 0), yaw=0.0):
    """角色整体在世界里的矩阵：位置 + 朝向（绕 Z，度；0 = 面朝 +X）。"""
    return G.T(pos) @ G.R('Z', yaw)


def mirror(pose):
    """整个姿势左右镜像（杖换到左手，走位、扭身、看向全部跟着镜像）。"""
    return _rig_mirror(pose)


# ================================================================ 几何零件（纯 numpy）

def rbox(sx, sy, sz, r, seg=3, center=(0, 0, 0), taper=None):
    """圆角盒：尺寸是全长，r 圆角半径，seg 每个圆角分几段；taper=(x 比例, y 比例) 是底面相对顶面的收窄。"""
    h = np.array([sx, sy, sz], np.float64) / 2
    r = float(min(r, h.min() * 0.98))
    inn = h - r
    t = r * np.tan(np.linspace(0, np.pi / 4, seg + 1))        # 圆角里按角度均分
    axes = [np.concatenate([-(inn[a] + t[::-1]), inn[a] + t]) for a in range(3)]
    V, F = [], []
    for ax in range(3):
        a1, a2 = [k for k in range(3) if k != ax]
        U1, U2 = np.meshgrid(axes[a1], axes[a2], indexing='ij')
        n1, n2 = U1.shape
        for sg in (-1.0, 1.0):
            Pg = np.zeros((n1, n2, 3))
            Pg[..., ax] = sg * h[ax]
            Pg[..., a1], Pg[..., a2] = U1, U2
            b = sum(len(v) for v in V)
            V.append(Pg.reshape(-1, 3))
            idx = np.arange(n1 * n2).reshape(n1, n2) + b
            q = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)
            F.append(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]))
    V = np.concatenate(V)
    F = np.concatenate(F)
    c = np.clip(V, -inn, inn)                                    # 立方体表面 → 圆角盒表面
    d = V - c
    V = c + r * d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)
    key = np.round(V * 1e6).astype(np.int64)                     # 焊接重合点，法线才连续
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    V = V[first]
    F = inv.reshape(-1)[F]
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    flip = (n * V[F].mean(1)).sum(1) < 0                          # 凸体：法线一律朝外
    F[flip] = F[flip][:, [0, 2, 1]]
    if taper is not None:
        u = (V[:, 2] + h[2]) / (2 * h[2])
        V[:, 0] *= taper[0] + (1 - taper[0]) * u
        V[:, 1] *= taper[1] + (1 - taper[1]) * u
    return G.mesh(V + np.asarray(center, np.float64), F, True)


def _ell(rx, ry, rz, at=(0, 0, 0), seg=16, rings=8):
    return G.moved(G.sphere(1.0, seg, rings), G.T(at) @ G.S((rx, ry, rz)))


def _gem():
    """◆ 印章：上下两个四棱锥夹一圈腰（硬边），宽面在局部 XZ 平面里，从侧面看是一个大菱形。"""
    a, b = 0.135, 0.08                     # 前后半宽（局部 X）、左右半宽（局部 Y）
    z0, z1, z2, z3 = 0.0, 0.125, 0.155, GEM_H
    ring = lambda z: [(a, 0, z), (0, b, z), (-a, 0, z), (0, -b, z)]
    v = [(0, 0, z0)] + ring(z1) + ring(z2) + [(0, 0, z3)]
    f = []
    for i in range(4):
        j = (i + 1) % 4
        f += [(0, 1 + j, 1 + i), (1 + i, 1 + j, 5 + j), (1 + i, 5 + j, 5 + i), (9, 5 + i, 5 + j)]
    return G.mesh(v, f, False)


_FRUIT_PROFILE = np.array([(0.012, 0.000), (0.055, 0.005), (0.088, 0.020), (0.108, 0.045), (0.116, 0.072),
                           (0.111, 0.100), (0.095, 0.124), (0.068, 0.141), (0.036, 0.149), (0.014, 0.146)])


def _fruit():
    """柿子果身：扁圆，最宽处偏下，顶面微凹，四瓣略方（柿子从上看是圆角方形）。底心在原点。"""
    from scipy.interpolate import CubicSpline
    ctrl = _FRUIT_PROFILE
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(ctrl, axis=0), axis=1))]
    cs = CubicSpline(s, ctrl)
    prof = cs(np.linspace(0, s[-1], 22))
    m = G.lathe([tuple(p) for p in prof], seg=36)
    v = m['v'].astype(np.float64)
    th = np.arctan2(v[:, 1], v[:, 0])
    v[:, :2] *= (1 + 0.055 * np.cos(4 * th))[:, None]
    m['v'] = (v * FRUIT_S).astype(np.float32)
    return m


def _fruit_top_z(r):
    """果身顶面在半径 r（未放大）处的高度（未放大），给贴在顶上的蒂用。"""
    top = _FRUIT_PROFILE[5:][::-1]                      # 半径从小到大
    return np.interp(r, top[:, 0], top[:, 1])


def _calyx():
    """十字蒂 + 短茎：一片扁平的四角星，整片贴在柿子顶面上（离果皮 3 毫米），只在顶上那块平的地方，
    平视时几乎看不到、俯视是清楚的十字；不从果肩上垂下来，背面看不会像两个黑洞。茎是一截短粗的圆柱。"""
    ns, nr = 48, 4
    th = np.linspace(0, 2 * np.pi, ns, endpoint=False) + np.radians(45)
    lobe = 0.03 + 0.046 * np.abs(np.cos(2 * (th - np.radians(45)))) ** 2.2          # 四个尖角，指向斜 45 度
    v = [(0.0, 0.0, _fruit_top_z(0.0) + 0.004)]
    for k in range(1, nr + 1):
        rr = lobe * k / nr
        v += [(r * np.cos(a), r * np.sin(a), _fruit_top_z(r) + 0.004) for r, a in zip(rr, th)]
    f = []
    for s in range(ns):
        f.append((0, 1 + s, 1 + (s + 1) % ns))
    for k in range(nr - 1):
        for s in range(ns):
            a, b = 1 + k * ns + s, 1 + k * ns + (s + 1) % ns
            f += [(a, a + ns, b + ns), (a, b + ns, b)]
    star = G.mesh(v, f, True)
    stem = G.moved(G.capsule(0.032, 0.016, 0.012, seg=12, cap=3), G.T((0, 0, 0.138)) @ G.R('Y', 10))
    return G.moved(G.merge(star, stem), G.S(FRUIT_S))


def _hair():
    """蓬松黑卷发：几十团不规则的疙瘩球叠出来（顶、后脑、两鬓、刘海），轮廓一圈都是鼓包，不是头盔。
    后脑压扁、大小差别拉开、外圈再绕一圈小卷，从背后看不是一串一样大的圆球。两鬓往下盖住原来耳朵的位置。"""
    rng = np.random.default_rng(11)
    L = []   # (位置, 半径, 各轴比例, 起伏)

    def add(p, r, sc=(1, 1, 1), amp=0.24, var=(0.84, 1.14), jit=0.018):
        L.append((np.array(p, float) + rng.normal(0, jit, 3), r * rng.uniform(*var), sc, amp))
    for x in (-0.13, 0.0, 0.12):                         # 头顶：三排三列大团
        for y in (-0.16, 0.0, 0.16):
            add((x, y, 0.415 + 0.01 * (y == 0.0)), 0.13, (1.0, 1.0, 0.7))
    for p in ((-0.07, -0.09, 0.48), (0.05, 0.10, 0.475), (-0.15, 0.08, 0.46), (0.13, -0.11, 0.465)):
        add(p, 0.075, (1.0, 1.0, 0.85), 0.3)               # 头顶再冒几个小卷，轮廓更碎
    for i, y in enumerate((-0.19, -0.065, 0.06, 0.185)):  # 后脑上层：压扁、大小差得多、上下错开
        add((-0.185, y, 0.34 + 0.035 * (i % 2)), 0.118, (0.62, 1.0, 1.0), 0.3, (0.7, 1.32))
    for i, y in enumerate((-0.15, 0.0, 0.15)):            # 后脑下层
        add((-0.195, y * 0.95, 0.215 - 0.02 * (i % 2)), 0.1, (0.6, 1.0, 1.0), 0.3, (0.68, 1.3))
    for k in range(9):                                    # 外圈小卷：沿后发际线从右鬓绕到左鬓
        a = np.radians(-100 + 200 * k / 8)
        add((-0.03 + 0.205 * np.cos(np.pi - a) * 0.95, 0.262 * np.sin(np.pi - a), 0.115 + 0.03 * (k % 2)),
            0.052, (0.8, 0.8, 0.9), 0.34, (0.7, 1.35), 0.012)
    for y in (-0.10, 0.10):                              # 后颈发尾
        add((-0.17, y, 0.11), 0.078, (0.66, 1.0, 0.9), 0.3, (0.8, 1.2))
    for sy in (-1, 1):                                   # 两鬓 + 盖住耳朵的那一团
        add((-0.09, sy * 0.25, 0.34), 0.10, (1.0, 0.8, 1.0))
        add((0.06, sy * 0.25, 0.365), 0.088, (1.0, 0.72, 1.0))
        add((-0.05, sy * 0.262, 0.245), 0.074, (1.0, 0.6, 1.05))
        add((-0.035, sy * 0.258, 0.165), 0.058, (0.95, 0.52, 1.1), 0.28, (0.9, 1.05), 0.008)
    for i, y in enumerate((-0.18, -0.09, 0.0, 0.09, 0.18)):     # 刘海：一排，下沿高低错开
        add((0.212, y, 0.39 + (0.0 if i % 2 else 0.014)), 0.075, (0.6, 1.0, 1.05), 0.16)
    parts = []
    for k, (p, r, sc, amp) in enumerate(L):
        m = G.icosphere_lumpy(r, seed=100 + k, amp=amp, seg=14, rings=8)
        tilt = G.R('X', rng.uniform(-18, 18)) @ G.R('Y', rng.uniform(-18, 18))
        parts.append(G.moved(m, G.T(p) @ tilt @ G.R('Z', rng.uniform(0, 360)) @ G.S(sc)))
    return G.merge(*parts)


def _head():
    """圆角方头（不带耳朵：侧面一块带描边的耳朵会被看成一只眼睛，耳朵的位置由两鬓的头发盖住）。"""
    hd = HEAD
    return rbox(hd['d'], hd['w'], hd['h'], hd['r'], seg=5, center=(hd['cx'], 0, hd['h'] / 2), taper=(1.0, hd['taper']))


def _head_surf(sy, sz, off=0.0):
    """头表面上的点（头坐标）。sy = 横向弧长（左为正），sz = 离头盒中线的竖向弧长（上为正）：
    在正面平的那块就是平面坐标，越过圆角继续按弧长往侧面 / 下巴包。off = 沿法线往外抬多少米。"""
    hd = HEAD
    r = hd['r']
    ix, iy, iz = hd['d'] / 2 - r, hd['w'] / 2 - r, hd['h'] / 2 - r
    sy = np.asarray(sy, np.float64)
    sz = np.asarray(sz, np.float64)
    ay = np.clip((np.abs(sy) - iy) / r, 0.0, 1.5)
    az = np.clip((np.abs(sz) - iz) / r, 0.0, 1.5)
    gy = np.where(sy < 0, -1.0, 1.0)
    gz = np.where(sz < 0, -1.0, 1.0)
    n = np.stack([np.cos(ay) * np.cos(az), gy * np.sin(ay) * np.cos(az), gz * np.sin(az)], -1)
    c = np.stack([np.full(sy.shape, ix), gy * np.minimum(np.abs(sy), iy), gz * np.minimum(np.abs(sz), iz)], -1)
    p = c + n * (r + off)
    u = (p[..., 2] + hd['h'] / 2) / hd['h']
    p[..., 1] *= hd['taper'] + (1 - hd['taper']) * u                       # 跟头盒一样的下巴收窄
    p[..., 0] += hd['cx']
    p[..., 2] += hd['h'] / 2
    return p


# 五官贴片：中心点 + 3 圈 × 24 点，顶点数固定，逐帧只改位置
_DNR, _DNS = 3, 24
_DPER = 1 + _DNR * _DNS


def _decal_faces(count):
    f = [(0, 1 + s, 1 + (s + 1) % _DNS) for s in range(_DNS)]
    for k in range(_DNR - 1):
        for s in range(_DNS):
            a, b = 1 + k * _DNS + s, 1 + k * _DNS + (s + 1) % _DNS
            f += [(a, a + _DNS, b + _DNS), (a, b + _DNS, b)]
    f = np.array(f)
    return np.concatenate([f + k * _DPER for k in range(count)]).astype(np.int32)


def _outline(kind, a, b):
    """贴片的二维轮廓 (24,2)：ell 椭圆 / sq 圆角长条（眉毛）/ mouth 嘴（上沿平、下沿圆、越往下越窄）。"""
    th = np.linspace(0, 2 * np.pi, _DNS, endpoint=False)
    c, s = np.cos(th), np.sin(th)
    if kind == 'ell':
        return np.stack([a * c, b * s], 1)
    e = 0.5 if kind == 'sq' else 0.72
    x = a * np.sign(c) * np.abs(c) ** e
    y = b * np.sign(s) * np.abs(s) ** e
    if kind == 'mouth':
        bot = s < 0
        x = np.where(bot, x * (1 - 0.3 * np.abs(s)), x)
        y = np.where(bot, y, y * 0.5)
    return np.stack([x, y], 1)


def _decal(outline, cy, cz, ang=0.0, off=0.003):
    """一块五官贴片的顶点（头坐标）：轮廓按 3 圈填满，转 ang 度，中心放在 (cy, 离头底 cz)，贴到头表面。"""
    pts = [np.zeros((1, 2))] + [outline * (k / _DNR) for k in range(1, _DNR + 1)]
    q = np.concatenate(pts)
    a = np.radians(ang)
    q = q @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    return _head_surf(q[:, 0] + cy, q[:, 1] + cz - HEAD['h'] / 2, off)


def _chip():
    """胸口芯片：白色方板 + 四边各两根针脚（同一个编号）；黑芯另算，居中。"""
    parts = [rbox(0.012, 0.104, 0.104, 0.012)]
    for k in (-0.024, 0.024):
        for sy in (-1, 1):
            parts.append(rbox(0.01, 0.024, 0.017, 0.006, center=(0, sy * 0.062, k)))
            parts.append(rbox(0.01, 0.017, 0.024, 0.006, center=(0, k, sy * 0.062)))
    return G.merge(*parts)


def _shoe():
    upper = rbox(0.20, 0.105, 0.075, 0.035, center=(0.04, 0, -0.028))
    sole = G.merge(rbox(0.215, 0.115, 0.028, 0.012, center=(0.042, 0, -0.056)),
                   rbox(0.07, 0.11, 0.05, 0.022, center=(0.11, 0, -0.04)))      # 白鞋底 + 白鞋头
    return upper, sole


def _palm(side):
    """张开的手掌：一块扁圆角板（掌心朝局部 +X，手指朝局部 +Z）+ 拇指（左手在 -Y 侧，右手在 +Y 侧）。原点在掌根。"""
    sy = -1.0 if side == 'l' else 1.0
    plate = rbox(0.036, 0.104, 0.124, 0.018, center=(0, 0, 0.062))
    thumb = G.moved(G.capsule(0.05, 0.019, 0.015, seg=10, cap=3), G.T((0.004, sy * 0.044, 0.018)) @ G.R('X', -sy * 48))
    return G.merge(plate, thumb)


# ================================================================ 披风、弹性件
NU, NV, SUB = 19, 12, 2              # 披风质点网格（横 × 竖），渲染时加密一倍
CAPE_LEN = 0.52                      # 领口到下摆（到膝）
COLLAR = dict(deg=(78.0, 282.0), ax=0.13, by=0.215, z=0.165)
# 布料参数（sim.py 文档里冲刺 / 急停验过的那组为底；尾流挡风减到 0.3、升力和风压加大，冲刺时披风顺着气流摊平往后拖，
# 不缩成一团）；Hero(cape=dict(...)) 可逐项覆盖
CAPE_KW = dict(density=0.28, stretch=1.0, shear=0.9, bend=0.28, damping=0.3, air=(0.05, 0.9), lift=0.7, skin=0.04,
               flutter=0.55, flutter_len=(0.9, 0.5), flutter_hz=3.5, wake=0.3, inertia=0.35,
               thickness=0.02, friction=0.25)
LEAF = dict(n=5, len=0.2, wmax=0.12, stiff=(900.0, 260.0), damping=2.0, drag=2.5, tilt=40.0)   # wmax 叶片最宽处（米）
TUFT = dict(n=8, len=(0.32, 0.2), radius=(0.044, 0.0035), stiff=(800.0, 160.0), damping=2.2, drag=1.5)


def _collar_local(scale_x=1.0, scale_y=1.0, drop=0.0, back=0.0):
    th = np.radians(np.linspace(COLLAR['deg'][0], COLLAR['deg'][1], NU))
    return np.stack([COLLAR['ax'] * scale_x * np.cos(th) - back, COLLAR['by'] * scale_y * np.sin(th),
                     np.full(NU, COLLAR['z'] - drop)], 1)


def _cape_local():
    """披风静止形状（胸坐标）：领口从左肩前绕过后颈到右肩前，往下 0.52 米，越往下越宽、略往后；
    下摆比领口宽出一倍多（多留横向的布），下半截自带几道褶，垂下来是布的褶子而不是一张平板。"""
    u = np.linspace(0, 1, NU)
    hem = 0.82 + 0.18 * np.sin(np.pi * u)               # 后背最长、两侧短一点，下摆是一道弧
    rows = []
    for v in np.linspace(0, 1, NV):
        r = _collar_local(1 + 1.4 * v, 1 + 0.85 * v, 0.0, 0.04 * v)
        r[:, 2] -= CAPE_LEN * v * hem
        k = 1 + 0.34 * v ** 0.8 * np.sin(2 * np.pi * 4.5 * u + 0.6)
        r[:, :2] *= k[:, None]
        rows.append(r)
    return np.concatenate(rows)


def _bend_dirs(angles_deg, azim_deg):
    """一串段朝向：每段在「竖直 → 方位角 azim 的水平方向」这个平面里，与竖直夹角依次为 angles。"""
    az = np.radians(azim_deg)
    out = []
    for a in np.radians(angles_deg):
        out.append((np.sin(a) * np.cos(az), np.sin(a) * np.sin(az), np.cos(a)))
    return np.array(out)


# 叶子在柿子坐标里：从茎根往两边斜伸（前左、后右，正面和侧面都看得到），先略往上再往外、梢头微垂
LEAF_ROOT = np.array([[0.006, 0.004, 0.158], [-0.006, -0.004, 0.157]]) * FRUIT_S
LEAF_AZ = (52.0, 232.0)
LEAF_REST = np.stack([_bend_dirs((50, 60, 72, 86), LEAF_AZ[0]), _bend_dirs((54, 64, 78, 92), LEAF_AZ[1])])
# 翘起的那撮在头坐标里：右上方（+Y 侧，正脸看在画面右边），先竖起再往外勾，梢头打卷
TUFT_ROOT = np.array([[0.04, 0.165, 0.49], [-0.05, 0.19, 0.478]])
TUFT_REST = np.stack([_bend_dirs((4, 14, 30, 54, 86, 124, 166), 72), _bend_dirs((16, 30, 50, 78, 110, 146, 182), 98)])


LEAF_M = 13                         # 叶片渲染时沿长度的点数（模拟只有 LEAF['n'] 个点，按样条加密）


def _leaf_width(m=LEAF_M):
    """叶片宽度：根部窄、四成处最宽、叶尖收尖（卵形叶）。"""
    u = np.linspace(0, 1, m)
    return LEAF['wmax'] * np.sin(np.pi * np.clip(u, 0, 1) ** 0.72) ** 0.85 + 0.012 * (1 - u)


def _leaf_faces():
    m = LEAF_M
    f = []
    for k in range(2):
        b = k * m * 3
        for i in range(m - 1):
            for j in range(2):                                   # 左半片、右半片
                a, c = b + i * 3 + j, b + (i + 1) * 3 + j
                f += [(a, c, c + 1), (a, c + 1, a + 1)]
    return np.array(f, np.int32)


def _leaf_verts(pts, side, up):
    """两片叶子的顶点：链条的点按样条加密到 LEAF_M 个，每个点横着放三个点——左边、中脉、右边；中脉比两边低
    （叶片沿中脉对折出一道 V），网格按面着色，两半片之间是一道硬折线，上墨时画出叶脉：平视也读得出是叶子。"""
    from scipy.interpolate import CubicSpline
    P = np.asarray(pts, np.float64).reshape(2, LEAF['n'], 3)
    w = _leaf_width()
    out = np.zeros((2, LEAF_M, 3, 3))
    for k in range(2):
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[k], axis=0), axis=1))]
        d = d / max(d[-1], 1e-9)
        Q = CubicSpline(d, P[k], bc_type='natural')(np.linspace(0, 1, LEAF_M))
        t = G.norm(np.gradient(Q, axis=0))
        a = G.norm(side[k] - t * (t @ side[k])[:, None])
        nrm = G.norm(np.cross(t, a))
        nrm = np.where((nrm @ np.asarray(up, float))[:, None] < 0, -nrm, nrm)
        out[k, :, 0] = Q + a * w[:, None] / 2
        out[k, :, 1] = Q - nrm * (0.24 * w)[:, None]
        out[k, :, 2] = Q - a * w[:, None] / 2
    return out.reshape(-1, 3).astype(np.float32)


# ---- sim.py 的接口集中在这几行（那边改了接口只改这里）。参数按它现有的签名过滤，
#      它不认的参数不传、不报错，但会打印一次被丢掉的参数名（披风手感变了要知道为什么）。
_WARNED = set()


def _accepted(fn, kw, what):
    ps = inspect.signature(fn).parameters
    if any(p.kind == p.VAR_KEYWORD for p in ps.values()):
        return dict(kw)
    out = {k: v for k, v in kw.items() if k in ps}
    drop = sorted(set(kw) - set(out))
    if drop and (what, tuple(drop)) not in _WARNED:
        _WARNED.add((what, tuple(drop)))
        print('[hero] sim.%s 不认这些参数，已忽略：%s' % (what, ', '.join(drop)))
    return out


def _new_cloth(rest, over=None):
    kw = dict(CAPE_KW, seed=3)
    kw.update(over or {})
    return sim.Cloth(rest, NU, NV, pins=np.arange(NU), **_accepted(sim.Cloth.__init__, kw, 'Cloth'))


def _new_chain(n, length, count, rest, stiff, damping, drag, radius=0.01, inertia=0.25):
    kw = dict(n=n, length=length, count=count, rest=rest, stiff=stiff, damping=damping, drag=drag,
              radius=radius, ground=None, inertia=inertia)
    return sim.Chain(**_accepted(sim.Chain.__init__, kw, 'Chain'))


def _new_strands(n, count, kind, **kw):
    kw = dict(kw, count=count, kind=kind)
    return sim.StrandMesh(n, **_accepted(sim.StrandMesh.__init__, kw, 'StrandMesh'))


_CLOTH_KEEPOUT = 'keepout' in inspect.signature(sim.Cloth.step).parameters


def _cloth_step(cl, dt, pins, caps, wind, keep):
    if _CLOTH_KEEPOUT:
        return cl.step(dt, pins, caps, wind, keepout=keep)
    return cl.step(dt, pins, caps, wind)


def _cloth_settle(cl, pins, caps, wind, frames, keep):
    if _CLOTH_KEEPOUT:
        return cl.settle(pins, caps, wind, frames=frames, keepout=keep)
    return cl.settle(pins, caps, wind, frames=frames)


def gusty(base=(-1.2, 0.4, 0.0), gust=0.4, turb=0.3, seed=5, **kw):
    """顺手给一个阵风（sim.gusty_wind 的薄包装，base 米/秒）。默认是微风：站着时披风每帧只动约 5 毫米；
    定格镜头里要让人看得出「只有他的披风还在动」，用 3 米/秒以上（base=(-3, 1, 0) 每帧约 3.6 厘米）。
    其余参数（flicker 等）原样传给 sim.gusty_wind。"""
    kw = dict(base=base, gust=gust, turb=turb, scale=1.2, period=2.2, seed=seed, **kw)
    return sim.gusty_wind(**_accepted(sim.gusty_wind, kw, 'gusty_wind'))


# ================================================================ 主角
class Hero:
    """name：物体名前缀（同一个镜头里两个实例要不同名）；shade=True 是黑影版（全身涂黑、白轮廓、双眼发橙光）。
    fruit_light > 0：头顶柿子发光时顺带一盏点光（强度 = fruit × fruit_light），把发顶和叶子照亮一点。
    cape：覆盖披风布料参数（CAPE_KW 里的键，或 sim.Cloth 认的别的键，比如站着小风抖边用 rest_damping=2, internal=20）。"""

    def __init__(self, name='hero', shade=False, fruit_light=0.0, cape=None):
        self.name, self.shade = name, bool(shade)
        self.idm = SHADE_IDS if shade else IDS
        self.sk = Skeleton(HEIGHT, **SKEL)
        self.fruit_light = float(fruit_light)
        self.cloth = _new_cloth(_cape_local(), cape)
        self.leaves = _new_chain(LEAF['n'], LEAF['len'], 2, LEAF_REST, LEAF['stiff'], LEAF['damping'], LEAF['drag'])
        self.tuft = _new_chain(TUFT['n'], TUFT['len'], 2, TUFT_REST, TUFT['stiff'], TUFT['damping'], TUFT['drag'], 0.02)
        self.tuft_sm = _new_strands(TUFT['n'], 2, 'tube', radius=TUFT['radius'], seg=8)
        self._ready = False
        self._X = self._L = self._T = None
        self._build_parts()

    # ---------------------------------------------------------------- 零件表
    def _build_parts(self):
        d, I = SKEL, self.idm
        upper, sole = _shoe()
        rigid = [   # (零件名, 挂在哪段骨头, 网格（骨头局部坐标）, 编号键)
            ('pants_hip', 'pelvis', rbox(0.21, 0.32, 0.17, 0.065, center=(0, 0, -0.005)), 'pants'),
            ('tee_low', 'spine', rbox(0.21, 0.33, 0.15, 0.06, center=(0, 0, 0.055)), 'tee'),
            ('tee_up', 'chest', rbox(0.225, 0.36, 0.20, 0.07, seg=4, center=(0, 0, 0.08), taper=(1.0, 0.9)), 'tee'),
            ('neck', 'neck', G.moved(G.capsule(0.05, 0.062), G.T((0, 0, -0.01))), 'skin'),
            ('head', 'head', _head(), 'skin'),
            ('hair', 'head', _hair(), 'hair'),
            ('fruit', 'fruit', _fruit(), 'fruit'),
            ('calyx', 'fruit', _calyx(), 'calyx'),
            ('staff', 'staff', G.moved(G.capsule(1.12, 0.021, 0.021, seg=12), G.T((0, 0, 0.02))), 'staff'),
            ('stamp', 'staff', G.moved(_gem(), G.T((0, 0, STAFF_LEN - GEM_H))), 'stamp'),
            ('band', 'staff', G.merge(G.moved(G.cylinder(0.036, 0.045, 16), G.T((0, 0, STAFF_LEN - GEM_H - 0.04))),
                                      G.moved(G.cylinder(0.028, 0.05, 14), G.T((0, 0, -0.005)))), 'band'),
            ('chip', 'chest', G.moved(_chip(), G.T((0.121, 0, 0.098))), 'chip'),
        ]
        if not self.shade:
            rigid += [('chip_core', 'chest', rbox(0.012, 0.058, 0.058, 0.008, center=(0.127, 0, 0.098)), 'core')]
        for s in 'lr':
            rigid += [
                (s + '_sleeve', s + '_upper_arm', G.moved(G.capsule(0.085, 0.07, 0.063), G.T((0, 0, -0.022))), 'tee'),
                (s + '_uarm', s + '_upper_arm', G.capsule(d['upper_arm'], 0.046, 0.043), 'skin'),
                (s + '_farm', s + '_forearm', G.capsule(d['forearm'], 0.043, 0.037), 'skin'),
                (s + '_fist', s + '_hand', rbox(0.088, 0.09, 0.098, 0.038, center=(0, 0, 0.018)), 'skin'),
                (s + '_palm', s + '_palm', _palm(s), 'skin'),
                (s + '_thigh', s + '_thigh', G.capsule(d['thigh'], 0.081, 0.068), 'pants'),
                (s + '_shin', s + '_shin', G.capsule(d['shin'], 0.067, 0.056), 'pants'),
                (s + '_shoe', s + '_foot', upper, 'shoe'),
                (s + '_sole', s + '_foot', sole, 'sole'),
            ]
        self.rigid = [(self.name + '.' + n, seg, m, I[k]) for n, seg, m, k in rigid]

    def n(self, part):
        """零件的物体名（镜头里要单独隐藏 / 读取某个零件时用）。"""
        return self.name + '.' + part

    # ---------------------------------------------------------------- 登记
    def add_to(self, pk):
        ids.register(pk, STYLES)
        for name, seg, m, i in self.rigid:
            pk.add(name, m, id=i)
        if not self.shade:
            pk.add(self.n('face'), G.mesh(np.zeros((5 * _DPER, 3)), _decal_faces(5), True), id=IDS['face'], dyn=True)
        pk.add(self.n('eye_glow'), G.mesh(np.zeros((2 * _DPER, 3)), _decal_faces(2), True), id=0, glow=True, dyn=True)
        pk.add(self.n('cape'), self.cloth.template(sub=SUB), id=self.idm['cape'], dyn=True)
        pk.add(self.n('leaves'), G.mesh(np.zeros((2 * LEAF_M * 3, 3)), _leaf_faces(), False), id=self.idm['leaf'], dyn=True)
        pk.add(self.n('tuft'), self.tuft_sm.template(), id=self.idm['hair'], dyn=True)
        if self.fruit_light > 0 and not self.shade:
            pk.point(self.n('fruit_light'))
        return self

    # ---------------------------------------------------------------- 骨架
    @staticmethod
    def _root(r):
        if r is None:
            return np.eye(4)
        if isinstance(r, (tuple, list)) and len(r) == 2 and np.ndim(r[1]) == 0:
            return root(r[0], r[1])
        return np.asarray(r, np.float64)

    def solve(self, pose, rt=None, turn=0.0, nod=0.0):
        """反推骨架，再补上转头、柿子、杖、手掌的矩阵和常用点。返回 rig 的 dict(M, J, root)。
        turn：头在姿势之上再绕脖子转多少度（正 = 往左 +Y，负 = 往右 -Y；主机位在 -Y 侧，要让脸朝镜头给负数）；
        nod：再低头多少度（负 = 抬头）。"""
        rt = self._root(rt)
        sol = self.sk.solve(pose, rt)
        M, J = sol['M'], sol['J']
        if turn or nod:
            M['head'] = M['head'] @ G.R('Z', float(turn)) @ G.R('Y', float(nod))
            J['head_top'] = G.xform(M['head'], (0, 0, SKEL['head']))
            J['head_center'] = G.xform(M['head'], (0, 0, SKEL['head'] * 0.5))
        p, a = FRUIT_AT
        M['fruit'] = M['head'] @ G.T(p) @ G.euler(*a)
        for s in 'lr':                                            # 手掌：掌心顺着前臂朝外推，手指尽量朝上
            fw = G.norm(J[s + '_wrist'] - J[s + '_elbow'])
            up = rt[:3, 2] - fw * float(fw @ rt[:3, 2])
            if np.linalg.norm(up) < 0.2:
                up = rt[:3, 0] - fw * float(fw @ rt[:3, 0])
            up = G.norm(up)
            Mp = np.eye(4)
            Mp[:3, 0], Mp[:3, 2] = fw, up
            Mp[:3, 1] = np.cross(up, fw)
            Mp[:3, 3] = J[s + '_wrist'] + fw * 0.02 - up * 0.02
            M[s + '_palm'] = Mp
        if 'weapon' in M:
            w = M['weapon']
            aim, base = w[:3, 2], w[:3, 3]
            hint = np.cross(aim, rt[:3, 1])                       # 宽面落在角色的前后-上下平面里，侧面看是菱形
            if np.linalg.norm(hint) < 0.2:
                hint = rt[:3, 2]
            roll = float((pose.get('weapon') or {}).get('roll', 0.0))
            M['staff'] = G.frame(base, aim, hint) @ G.R('Z', roll)
            J['staff_base'], J['staff_tip'] = base, base + aim * STAFF_LEN
            J['stamp'] = base + aim * (STAFF_LEN - GEM_H / 2)
        return sol

    def capsules(self, sol):
        """披风碰撞用的胶囊（个数、顺序每帧固定）：躯干两根、肩、头、后脑头发、四肢八根、杖。"""
        M, J = sol['M'], sol['J']
        x = G.xform
        c = [(x(M['pelvis'], (0, sy, -0.02)), x(M['chest'], (0, sy, 0.13)), 0.112) for sy in (0.075, -0.075)]
        c += [(x(M['chest'], (0, 0.2, 0.13)), x(M['chest'], (0, -0.2, 0.13)), 0.075),
              (x(M['head'], (0.02, 0.10, 0.22)), x(M['head'], (0.02, -0.10, 0.22)), 0.215),
              (x(M['head'], (-0.06, 0.12, 0.29)), x(M['head'], (-0.06, -0.12, 0.29)), 0.21)]
        for s in 'lr':
            c += [(J[s + '_shoulder'], J[s + '_elbow'], 0.07), (J[s + '_elbow'], J[s + '_wrist'], 0.056),
                  (J[s + '_hip'], J[s + '_knee'], 0.088), (J[s + '_knee'], J[s + '_ankle'], 0.072)]
        if 'staff_base' in J:
            c.append((J['staff_base'], J['staff_tip'], 0.03))
        else:
            c.append((J['pelvis'], J['pelvis'] + 1e-3, 0.01))
        return c

    def _keepout(self, sol):
        """只推披风、不挡风的头部挡板（sim.py 的「急停不罩脸」做法）。"""
        hc = G.xform(sol['M']['head'], (0.02, 0, 0.22))
        return [(hc, hc, 0.36)]

    def _pins(self, sol):
        return G.xform(sol['M']['chest'], _collar_local())

    def _chain_roots(self, sol):
        Mf, Mh = sol['M']['fruit'], sol['M']['head']
        return G.xform(Mf, LEAF_ROOT), Mf[:3, :3], G.xform(Mh, TUFT_ROOT), Mh[:3, :3]

    # ---------------------------------------------------------------- 物理
    def reset(self, pose, rt=None, wind=None, frames=40, turn=0.0, nod=0.0):
        """镜头开头调一次：按这个姿势把披风、叶子、那撮头发摆好并预跑到静止（有风就是被风吹着的样子）。"""
        sol = self.solve(pose, rt, turn, nod)
        self.cloth.reset(G.xform(sol['M']['chest'], _cape_local()))
        self._X = _cloth_settle(self.cloth, self._pins(sol), self.capsules(sol), wind, frames, self._keepout(sol))
        lr, lR, tr, tR = self._chain_roots(sol)
        self.leaves.reset()
        self.tuft.reset()
        self._L = self.leaves.settle(lr, None, None, wind, frames=24, root_rot=lR)
        self._T = self.tuft.settle(tr, None, None, wind, frames=24, root_rot=tR)
        self._ready = True
        return sol

    def simulate(self, pose, rt=None, wind=None, dt=1 / 24, turn=0.0, nod=0.0):
        """只推进物理不摆进场景包（开拍前的预跑、或者镜头里他不可见的帧）。dt=0：披风和叶子原地定住。"""
        if not self._ready:
            return self.reset(pose, rt, wind, turn=turn, nod=nod)
        sol = self.solve(pose, rt, turn, nod)
        if dt > 0:
            self._X = _cloth_step(self.cloth, dt, self._pins(sol), self.capsules(sol), wind, self._keepout(sol))
            lr, lR, tr, tR = self._chain_roots(sol)
            self._L = self.leaves.step(dt, lr, None, None, wind, root_rot=lR)
            self._T = self.tuft.step(dt, tr, None, None, wind, root_rot=tR)
        return sol

    # ---------------------------------------------------------------- 五官
    @staticmethod
    def _face_local(brow, mouth, blink):
        e, br, m = FACE['eye'], FACE['brow'], FACE['mouth']
        eh = e['h'] * (1 - 0.88 * blink)
        parts = []
        for sy in (1.0, -1.0):
            parts.append(_decal(_outline('ell', e['w'] / 2, eh / 2), sy * e['y'], e['z'], 0.0, 0.0025))
        for sy in (1.0, -1.0):                                   # 眉头往里压：内端低、外端高
            parts.append(_decal(_outline('sq', br['len'] / 2, br['th'] / 2), sy * br['y'],
                                br['z'] - br['drop'] * brow, sy * (5.0 + 13.0 * brow), 0.003))
        w = m['w'] + (m['w_open'] - m['w']) * mouth
        h = m['h'] + (m['h_open'] - m['h']) * mouth
        z = m['z'] + (m['z_open'] - m['z']) * mouth
        parts.append(_decal(_outline('mouth', w / 2, h / 2), 0.0, z, 0.0, 0.0032))
        return np.concatenate(parts)

    @staticmethod
    def _eye_glow_local(blink, k=0.64):
        e = FACE['eye']
        eh = e['h'] * (1 - 0.88 * blink)
        return np.concatenate([_decal(_outline('ell', e['w'] / 2 * k, eh / 2 * k), sy * e['y'], e['z'], 0.0, 0.0058)
                               for sy in (1.0, -1.0)])

    # ---------------------------------------------------------------- 每帧
    def place(self, pk, f, pose, rt=None, brow=0.0, mouth=0.0, eyes=None, fruit=0.0, blink=0.0,
              wind=None, dt=1 / 24, staff=True, turn=0.0, nod=0.0, palm=None):
        """解骨架 → 推进披风和弹性件一步 → 把所有零件摆进第 f 帧。返回 info（世界坐标的常用点，见 anchors）。

        brow   眉毛下压 0..1（1 = 往下压一格并且眉头往里压，凶）
        mouth  张嘴 0..1（0 = 一条短横线，1 = 大黑洞嘴，宽到脸宽的四成，侧过 40 度以上的脸也看得清）
        eyes   眼睛发光 0..1（None：正常版 0，黑影版 1）。从 0 连续亮起来：黑点眼中间出一点橙光，越大越亮
        fruit  头顶柿子发光 0..1。柿子本身一直是上墨的橙色实体（描边、明暗、柿蒂都在），光由镜头 draw 里的
               H.draw_glow(cv, anchors) 叠上去：果身外一圈被果身挡住中心的光晕 + 果身自己亮起来。0 到 1 连续、不跳
        blink  眨眼 0..1
        wind   None / 向量（米/秒）/ 函数 wind(points, t)
        dt     这一帧物理走多少秒：1/24 正常；定格时身体不动、照常给 1/24 披风还会飘；0 = 披风叶子也定住；
               1/96 之类 = 慢动作
        staff  False 时不摆杖
        turn   头在姿势之上再转多少度（负 = 转向 -Y，也就是主机位那一侧）；nod 再低头多少度（负 = 抬头）
        palm   None / 'l' / 'r' / 'lr'：哪只手换成张开的手掌（拳头隐藏）。握杖的那只手别给
        """
        sol = self.simulate(pose, rt, wind, dt, turn, nod)
        M, J = sol['M'], sol['J']
        palm = palm or ''
        for name, seg, m, i in self.rigid:
            if seg == 'staff' and (not staff or 'staff' not in M):
                continue
            if name.endswith('_palm') and name[-6] not in palm:
                continue
            if name.endswith('_fist') and name[-6] in palm:
                continue
            pk.xf(f, name, M[seg])
        Mh = M['head']
        bl = float(np.clip(blink, 0, 1))
        if not self.shade:
            b, mo = float(np.clip(brow, 0, 1)), float(np.clip(mouth, 0, 1))
            pk.dyn(f, self.n('face'), G.xform(Mh, self._face_local(b, mo, bl)).astype(np.float32))
        e = (1.0 if self.shade else 0.0) if eyes is None else float(np.clip(eyes, 0, 1))
        if e > 0 and bl < 0.7:
            pw = SHADE_EYE_GLOW * e if self.shade else EYE_GLOW * e ** 1.2
            pk.dyn(f, self.n('eye_glow'), G.xform(Mh, self._eye_glow_local(bl)).astype(np.float32))
            pk.glow(f, self.n('eye_glow'), GLOW_RGB, pw)
        g = 0.0 if self.shade else float(np.clip(fruit, 0, 1))
        if self.fruit_light > 0 and not self.shade:
            pk.point_at(f, self.n('fruit_light'), G.xform(M['fruit'], (0, 0, 0.30)), self.fruit_light * g)
        pk.dyn(f, self.n('cape'), self.cloth.render(SUB, self._X))
        Rf, Rh = M['fruit'][:3, :3], Mh[:3, :3]
        pk.dyn(f, self.n('leaves'), _leaf_verts(self._L, self._leaf_side(Rf), Rf[:, 2]))
        pk.dyn(f, self.n('tuft'), self.tuft_sm.verts(self._T, side=Rh[:, 0]))
        info = self._info(sol, palm)
        info['glow'] = (g, e)
        info['shade'] = self.shade
        return info

    @staticmethod
    def _leaf_side(Rf):
        """叶面横向：水平那根轴绕叶子自身的方向再斜 LEAF['tilt'] 度，叶面斜着朝外上方，平视也看得到叶面。"""
        t = np.radians(LEAF['tilt'])
        out = []
        for k in range(2):
            d = LEAF_REST[k, 0]
            hz = G.norm(np.cross((0, 0, 1.0), d))
            out.append(Rf @ (np.cos(t) * hz + np.sin(t) * np.array((0, 0, 1.0))))
        return np.stack(out)

    # ---------------------------------------------------------------- 常用点
    def _info(self, sol, palm=''):
        M, J = sol['M'], sol['J']
        x = G.xform
        Mh = M['head']
        m = FACE['mouth']
        out = dict(M=M, J=J, root=sol['root'], cape=self._X.copy())
        out['head'] = x(Mh, (HEAD['cx'], 0, HEAD['h'] / 2))
        out['head_top'] = x(Mh, (0, 0, 0.55))
        out['mouth'] = x(Mh, _head_surf(0.0, m['z_open'] - HEAD['h'] / 2, 0.004))
        out['eye_l'] = x(Mh, _head_surf(FACE['eye']['y'], FACE['eye']['z'] - HEAD['h'] / 2, 0.006))
        out['eye_r'] = x(Mh, _head_surf(-FACE['eye']['y'], FACE['eye']['z'] - HEAD['h'] / 2, 0.006))
        out['fruit'] = x(M['fruit'], (0, 0, 0.075 * FRUIT_S))
        out['fruit_top'] = x(M['fruit'], (0, 0, 0.19 * FRUIT_S))
        out['chest'] = x(M['chest'], (0.133, 0, 0.098))
        soles = [x(M[s + '_foot'], (0.04, 0, -0.07)) for s in 'lr']
        out['feet'] = (soles[0] + soles[1]) / 2
        for s in 'lr':
            out['hand_' + s] = x(M[s + '_palm'], (0.02, 0, 0.062)) if s in palm else J[s + '_wrist']
        for k in ('staff_tip', 'staff_base', 'stamp'):
            if k in J:
                out[k] = J[k]
        out['face_dir'] = Mh[:3, 0].copy()
        return out

    @staticmethod
    def anchors(info):
        """info → 能存进 pk.extra 的 dict（世界坐标的常用点，列表形式；另带 glow=[柿子, 眼睛] 发光值、
        fruit_r 果身半径、shade 是不是黑影版，给 draw_glow 用）。"""
        keys = ('head', 'head_top', 'mouth', 'eye_l', 'eye_r', 'fruit', 'fruit_top', 'chest', 'feet',
                'hand_l', 'hand_r', 'staff_tip', 'staff_base', 'stamp', 'face_dir')
        a = {k: [round(float(v), 5) for v in info[k]] for k in keys if k in info}
        g = info.get('glow', (0.0, 0.0))
        a['glow'] = [round(float(g[0]), 4), round(float(g[1]), 4)]
        a['fruit_r'] = FRUIT_R
        a['shade'] = bool(info.get('shade', False))
        return a


# ================================================================ 二维光效（在镜头的 draw 里调）

def _dot(cv, xy, r_px, power, color, depth, bias=0.15):
    """画一个软光点（像素半径 r_px，至少 1 像素），被场景挡住就不画。"""
    x, y = float(xy[0]), float(xy[1])
    if not (-20 < x < cv.W + 20 and -20 < y < cv.H + 20):
        return
    xi, yi = int(np.clip(round(x), 0, cv.W - 1)), int(np.clip(round(y), 0, cv.H - 1))
    if cv.z[yi, xi] < depth - bias:
        return
    R = int(np.ceil(r_px * 3)) + 2
    x0, x1, y0, y1 = max(0, int(x) - R), min(cv.W, int(x) + R + 1), max(0, int(y) - R), min(cv.H, int(y) + R + 1)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = np.zeros((cv.H, cv.W), np.float32)
    m[y0:y1, x0:x1] = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * max(r_px, 1.0) ** 2))
    cv.blit(m, layer='light', color=color, power=power)


def draw_glow(cv, a, k=1.0):
    """镜头 draw(ctx, f, P, cv) 里调，a = 这一帧的 Hero.anchors(info)。按 place 时给的 fruit / eyes 画光：
      柿子：① 果身外一圈光晕，画在柿子背后（被果身挡住中心），② 果身自己亮起来，只加在柿子的像素上，
            中心偏白，强度封顶——亮到 1 描边、明暗、柿蒂还看得出是一颗柿子。fruit 从 0 往上连续变亮。
      眼睛：发光体本身由 Blender 那一层出；离得远、眼睛小到 3 像素以下时（比如 S12 远处的黑影），这里补一个光点。
    k 整体强度倍数。fruit=0 且 eyes=0 时什么都不画。"""
    gf, ge = a.get('glow', (0.0, 0.0))
    if gf > 0 and not a.get('shade'):
        c = np.asarray(a['fruit'], np.float64)
        r = float(a.get('fruit_r', FRUIT_R))
        xy, d = cv.project([c])
        if d[0] > 0.05:
            rpx = r * cv.px_per_m(d[0])
            hot = tuple(np.array(GLOW_RGB) * (1 - gf) + np.array(GLOW_HOT) * gf)
            # ① 光晕：贴着果身一圈亮边 + 外面一圈淡的大光，世界尺寸，越亮越大
            cv.disc3d(c, r * (1.22 + 0.3 * gf), layer='light', color=GLOW_RGB, power=k * 1.7 * gf ** 1.1, soft=0.55)
            cv.disc3d(c, r * (1.6 + 1.0 * gf), layer='light', color=GLOW_RGB, power=k * 0.55 * gf ** 1.3, soft=1.0)
            # ② 果身：只在柿子像素上，离投影中心越近越亮
            x0, x1 = int(max(0, xy[0, 0] - 1.6 * rpx)), int(min(cv.W, xy[0, 0] + 1.6 * rpx + 1))
            y0, y1 = int(max(0, xy[0, 1] - 1.6 * rpx)), int(min(cv.H, xy[0, 1] + 1.6 * rpx + 1))
            if x1 > x0 and y1 > y0:
                yy, xx = np.mgrid[y0:y1, x0:x1]
                rr = np.hypot(xx - xy[0, 0], yy - xy[0, 1]) / max(rpx, 1e-3)
                m = np.zeros((cv.H, cv.W), np.float32)
                m[y0:y1, x0:x1] = (cv.id[y0:y1, x0:x1] == IDS['fruit']) * np.clip(1.15 - rr * 0.75, 0, 1)
                m = cv2.GaussianBlur(m, (0, 0), max(0.8, 0.08 * rpx))
                cv.blit(m, layer='light', color=hot, power=k * 0.45 * gf ** 1.25)
    if ge > 0:
        for key in ('eye_l', 'eye_r'):
            if key not in a:
                continue
            xy, d = cv.project([a[key]])
            if d[0] <= 0.05:
                continue
            rpx = FACE['eye']['w'] * 0.5 * cv.px_per_m(d[0])
            if rpx < 3.0:
                _dot(cv, xy[0], max(0.9 * cv.k, rpx * 1.2), k * ge * (3.0 if a.get('shade') else 1.6), GLOW_RGB, d[0])


# ================================================================ 姿势库（几行数字，基于 BASE 改）
def hold(base, aim, grip, hand='r', roll=0.0):
    """杖怎么拿：杖底在 base（角色空间），朝 aim，手握在离杖底 grip 米处。返回 (手的 at, weapon dict)。"""
    a = G.norm(aim)
    at = tuple(np.asarray(base, float) + a * grip)
    return at, dict(hand=hand, aim=tuple(a), grip=float(grip), roll=float(roll))


def grip_at(fist, aim, grip, hand='r', roll=0.0):
    """反过来：拳头在 fist，杖朝 aim，握点离杖底 grip 米。返回 (手的 at, weapon dict)。"""
    a = G.norm(aim)
    return tuple(fist), dict(hand=hand, aim=tuple(a), grip=float(grip), roll=float(roll))


def _P(base=None, staff=None, elbow=None, **kw):
    """造一个姿势；staff=(手的 at, weapon dict) 时那只手（weapon 的 hand，默认右手）握杖，elbow 是握杖那只手的手肘朝向。"""
    if staff is not None:
        at, w = staff
        h = w.get('hand', 'r')
        el = elbow if elbow is not None else (-0.3, -1.0 if h == 'r' else 1.0, -0.3)
        kw[h + '_hand'] = dict(at=at, elbow=el)
        kw['weapon'] = w
    return P(base, **kw)


SOLE = dict(heel=-0.065, toe=0.15, h=0.07)     # 鞋底在脚坐标里：后跟、鞋尖的 x，踝到鞋底的高度


def ft(x, y, pitch=0.0, yaw=0.0, knee=None, lift=0.0):
    """一只脚：踝在 (x, y)，脚尖下压 pitch 度（负数 = 脚尖翘起、脚跟着地）；高度自动算到鞋底最低点正好贴地，
    lift 再往上抬多少米。knee 不写就朝前顶。"""
    s, c = np.sin(np.radians(pitch)), np.cos(np.radians(pitch))
    z = max(SOLE['toe'] * s + SOLE['h'] * c, SOLE['heel'] * s + SOLE['h'] * c) + lift
    k = knee if knee is not None else (1.0, 0.2 if y > 0 else -0.2, 0.0)
    return dict(at=(float(x), float(y), float(z)), yaw=float(yaw), pitch=float(pitch), knee=tuple(k))


BASE = P(hips=dict(loc=(0.0, 0.0, 0.475), rot=(0.0, 0.0, 0.0)),
         l_foot=ft(0.0, 0.10, yaw=8), r_foot=ft(0.0, -0.10, yaw=-8),
         l_hand=dict(at=(0.03, 0.265, 0.44), elbow=(-0.5, 0.6, -0.2)),
         r_hand=dict(at=(0.03, -0.265, 0.44), elbow=(-0.5, -0.6, -0.2)))


def _shoulders(hips, spine=(0, 0, 0), chest=(0, 0, 0)):
    """按骨盆 / 腰 / 胸的几行数字算两肩在角色空间的位置（步态里手的目标按肩来定）。"""
    d = SKEL
    pel = G.T(hips['loc']) @ G.euler(*hips['rot'])
    ch = pel @ G.T((0, 0, d['pelvis_up'])) @ G.euler(*spine) @ G.T((0, 0, d['spine'])) @ G.euler(*chest)
    return {s: G.xform(ch, (0, sy * d['shoulder_w'], d['chest'] - d['shoulder_drop'])) for s, sy in (('l', 1), ('r', -1))}


# ---- 杖的几种拿法（右手；左手用 mirror）
DRAG = dict(aim=(-0.93, -0.16, -0.30), grip=0.16)           # 走、跑：杖斜拖在身后，◆ 落在身后贴近地面
LANCE = dict(aim=(1.0, 0.03, 0.05), grip=0.2)               # 冲刺：像长枪平端在身前，◆ 领在最前面

# 步态参数：cycle 走完一整个循环（左右各一步）前进多少米；duty 一只脚贴地占一个循环的多少（支撑脚相对身体往后扫的
# 距离 = duty × cycle，正好等于身体前进的距离，脚不打滑）；x0 支撑区间中心；lift 摆动脚最高抬多少；
# land / push / swing 落地、蹬地、腾空时脚尖下压角度；lag 摆动脚先留在后面多久再往前送（>1 = 先踢后腿再送）；
# peak 抬脚最高点出现得多早（<1 越早）；hip 骨盆 (前后, 高)；bob 骨盆起伏（正 = 支撑中段最低）；
# lean 骨盆前倾、spine / chest_lean 腰和胸再前倾；twist 骨盆随步子扭、chest_twist 胸反着扭；
# arm 甩手幅度；hand 握杖手的位置（相对右肩）；look 看向（角色空间）
GAITS = dict(
    walk=dict(cycle=0.52, duty=0.6, x0=0.01, lift=0.075, land=-12.0, push=30.0, swing=18.0, lag=1.0, peak=1.0,
              w=0.09, toe=5.0, knee_up=0.0, hip=(0.0, 0.455), bob=-0.012, lean=3.0, spine=0.0, chest_lean=0.0,
              twist=7.0, chest_twist=10.0, arm=(0.03, 0.12, 0.0), hand=(-0.05, -0.07, -0.31), hand_swing=0.04,
              carry='drag', look=(3.0, 0.0, 1.0)),
    run=dict(cycle=1.2, duty=0.34, x0=0.03, lift=0.17, land=-6.0, push=48.0, swing=38.0, lag=1.3, peak=0.8,
             w=0.085, toe=3.0, knee_up=0.3, hip=(0.03, 0.44), bob=0.018, lean=12.0, spine=2.0, chest_lean=4.0,
             twist=9.0, chest_twist=12.0, arm=(0.02, 0.19, 0.06), hand=(-0.06, -0.08, -0.27), hand_swing=0.05,
             carry='drag', look=(3.0, 0.0, 0.88)),
    dash=dict(cycle=2.0, duty=0.22, x0=0.02, lift=0.24, land=0.0, push=58.0, swing=45.0, lag=1.5, peak=0.75,
              w=0.08, toe=0.0, knee_up=0.5, hip=(0.09, 0.425), bob=0.02, lean=30.0, spine=9.0, chest_lean=15.0,
              twist=8.0, chest_twist=10.0, arm=(0.0, 0.24, 0.09), hand=(0.19, -0.05, -0.16), hand_swing=0.02,
              carry='lance', look=(3.0, 0.0, -0.45)),
)


def gait(kind, dist, phase=0.0):
    """走 / 跑 / 冲刺的姿势：dist = 角色已经前进了多少米（整体位移由镜头自己给 root），返回这一刻的姿势。
    按相位直接算两只脚的轨迹：支撑期鞋底贴地、相对身体匀速往后扫（和身体前进一样快，不打滑），
    摆动期先踢后腿再把膝盖往前送；骨盆随步子起伏、扭动，另一只手反着甩，握杖的手按 carry 拿杖。
    phase 整体错开多少个循环（0..1）。每个循环前进：walk 0.52 米、run 1.2 米、dash 2.0 米。"""
    g = GAITS[kind]
    u = (float(dist) / g['cycle'] + phase) % 1.0
    D = g['duty']
    half = D * g['cycle'] / 2
    xf, xb = g['x0'] + half, g['x0'] - half
    feet = {}
    for s, ph, sy in (('l', u, 1.0), ('r', (u + 0.5) % 1.0, -1.0)):
        if ph < D:                                            # 支撑：鞋底贴地往后扫，脚跟着地 → 放平 → 脚尖蹬地
            t = ph / D
            x = xf - (xf - xb) * t
            pitch = float(np.interp(t, (0.0, 0.3, 0.75, 1.0), (g['land'], 0.0, 0.3 * g['push'], g['push'])))
            lift = 0.0
        else:                                                 # 摆动：先留在后面抬起，再往前送，落地前放平
            t = (ph - D) / (1 - D)
            x = xb + (xf - xb) * float(G.smooth(t ** g['lag']))
            pitch = float(np.interp(t, (0.0, 0.35, 0.8, 1.0), (g['push'], g['swing'], 0.4 * g['land'], g['land'])))
            lift = g['lift'] * np.sin(np.pi * t ** g['peak']) ** 0.9
        feet[s] = ft(x, sy * g['w'], pitch, sy * g['toe'], (1.0, sy * 0.12, g['knee_up']), lift)
    c = np.cos(2 * np.pi * u)                                 # +1：左脚刚落在前面
    hips = dict(loc=(g['hip'][0], 0.0, g['hip'][1] - g['bob'] * np.cos(4 * np.pi * (u - D / 2))),
                rot=(0.0, g['lean'], -g['twist'] * c))
    spine = (0.0, g['spine'], 0.0)
    chest = (0.0, g['chest_lean'], g['chest_twist'] * c)
    sh = _shoulders(hips, spine, chest)
    ax, aa, az = g['arm']
    l_hand = dict(at=tuple(sh['l'] + (ax - aa * c, 0.05, -0.30 + 0.12 * (kind != 'walk') + az * -c)),
                  elbow=(-0.5, 0.5, -0.4))
    fist = sh['r'] + np.array(g['hand']) + (g['hand_swing'] * c, 0.0, 0.0)
    cr = DRAG if g['carry'] == 'drag' else LANCE
    p = _P(BASE, staff=grip_at(tuple(fist), cr['aim'], cr['grip']), elbow=(-0.5, -0.8, -0.3),
           hips=hips, spine=spine, chest=chest, look=g['look'], l_foot=feet['l'], r_foot=feet['r'], l_hand=l_hand)
    return p


POSES = {}
# 站定：杖斜靠在右侧往后倒约 30 度，◆ 落在后脑勺后面（侧面、3/4 正面、正面都不挡脸和柿子），手垂在身侧握着
POSES['stand'] = _P(BASE, staff=hold((0.15, -0.36, 0.0), (-0.5, -0.05, 0.866), 0.64), elbow=(-0.2, -1.0, 0.2))
# 警戒：压低重心、左脚在前，杖像长枪端平略上挑指向前方（◆ 在身前胸口高度），左手前探
POSES['guard'] = _P(BASE, staff=grip_at((0.26, -0.22, 0.52), (1.0, 0.08, 0.28), 0.4), elbow=(-0.4, -1, -0.2),
                    hips=dict(loc=(-0.02, 0.0, 0.43), rot=(0, 6, 0)), chest=(0, 4, 10), look=(3, 0.0, 0.95),
                    l_foot=ft(0.16, 0.15, yaw=15, knee=(1, 0.4, 0)), r_foot=ft(-0.15, -0.16, yaw=-28, knee=(0.8, -0.6, 0)),
                    l_hand=dict(at=(0.24, 0.19, 0.60), elbow=(-0.3, 1.0, -0.6)))
# 举杖：右手举到耳后，握在杖的下段，杖往右后上方斜举，◆ 高高在头顶外侧（侧面看杖从后脑勺后面过，不压柿子）；
#       身子微微后仰，抬头
POSES['raise'] = _P(BASE, staff=grip_at((-0.12, -0.37, 1.02), (-0.18, -0.36, 1.0), 0.3), elbow=(0.2, -1.0, -0.4),
                    hips=dict(loc=(0.0, 0.0, 0.47), rot=(0, -5, 0)), chest=(0, -6, 0), look=(3, -0.3, 1.6),
                    l_foot=ft(0.05, 0.12, yaw=8), r_foot=ft(-0.04, -0.12, yaw=-8),
                    l_hand=dict(at=(0.06, 0.27, 0.48), elbow=(-0.5, 0.8, 0.0)))
# 戳地：杖底砸在右前方地面，杖身往后斜靠过右肩（◆ 在后脑勺后下方），俯身压低、脸朝前下方，左手往后甩
POSES['slam'] = _P(BASE, staff=hold((0.40, -0.40, 0.0), (-0.64, -0.08, 0.765), 0.76), elbow=(-0.3, -1, 0.3),
                   hips=dict(loc=(0.03, 0.0, 0.41), rot=(0, 10, -6)), chest=(0, 8, -6), look=(2.5, -0.5, 0.5),
                   l_foot=ft(0.17, 0.13, yaw=10, knee=(1, 0.3, 0)), r_foot=ft(-0.16, -0.14, yaw=-15, knee=(1, -0.3, 0)),
                   l_hand=dict(at=(-0.16, 0.33, 0.58), elbow=(0.2, 1.0, -0.6)))
# 杖尖前指：右肩领先，手臂伸直，杖平端指向正前方，左手往后
POSES['point'] = _P(BASE, staff=grip_at((0.44, -0.15, 0.76), (1, 0.0, 0.06), 0.25), elbow=(-0.2, -0.6, -1.0),
                    hips=dict(loc=(0.0, 0.0, 0.45), rot=(0, 4, 20)), chest=(0, 0, 15), look=(3, -0.1, 0.85),
                    r_foot=ft(0.18, -0.10, yaw=10), l_foot=ft(-0.12, 0.14, yaw=35, knee=(0.8, 0.6, 0)),
                    l_hand=dict(at=(-0.20, 0.21, 0.55), elbow=(0.4, 1.0, 0.0)))
# 走路、跑步、冲刺两拍：从步态里取（a = 左脚在前 / 左脚正蹬地，b = 换另一只脚）
POSES['walk_a'] = gait('walk', 0.0)
POSES['walk_b'] = gait('walk', GAITS['walk']['cycle'] / 2)
POSES['run_a'] = gait('run', GAITS['run']['cycle'] * 0.3)
POSES['run_b'] = gait('run', GAITS['run']['cycle'] * 0.8)
POSES['dash_a'] = gait('dash', GAITS['dash']['cycle'] * 0.2)
POSES['dash_b'] = gait('dash', GAITS['dash']['cycle'] * 0.7)
# 急停：重心后坐压低，左脚前撑脚跟铲地，冲刺时平端的杖往前下方一压、◆ 扎进前方地面刹车，左手往后上方甩
POSES['brake'] = _P(BASE, staff=grip_at((0.25, -0.30, 0.52), (1.0, -0.06, -0.5), 0.218), elbow=(-0.3, -1, -0.2),
                    hips=dict(loc=(-0.05, 0.0, 0.35), rot=(0, -8, 0)), spine=(0, 8, 0), chest=(0, 12, 0), look=(3, 0, 0.75),
                    l_foot=ft(0.25, 0.11, -28, 4, (1, 0.2, 0.6)), r_foot=ft(-0.20, -0.12, 0, -10, (1, -0.3, 0)),
                    l_hand=dict(at=(-0.14, 0.32, 0.78), elbow=(0.0, 1.0, -0.8)))
# 张嘴大喊：胸口顶出去、身子往镜头那侧（-Y）拧，脸再往 -Y 转到约 50 度、下巴抬起——主机位（-Y 侧）正侧面
#          也看得到张开的大嘴；两手往后摆，右手的杖斜拖在身后、◆ 贴近地面
POSES['shout'] = _P(BASE, staff=grip_at((-0.16, -0.33, 0.5), (-0.78, -0.3, -0.42), 0.22), elbow=(0.3, -1, 0.3),
                    hips=dict(loc=(0.02, 0.0, 0.43), rot=(0, 10, -8)), spine=(0, 2, 0), chest=(0, 6, -14),
                    look=(1.45, -1.75, 1.32),
                    l_foot=ft(0.22, 0.13, 0, 10, (1, 0.3, 0)), r_foot=ft(-0.20, -0.14, 22, -20, (1, -0.3, 0)),
                    l_hand=dict(at=(-0.02, 0.36, 0.54), elbow=(0.3, 0.8, 0.4)))
# 胜利：右手把杖往右后上方高高举起（◆ 远在头顶外侧，正面、侧面看杖都不从脸和柿子前面过），左手叉腰，挺胸抬头
POSES['victory'] = _P(BASE, staff=grip_at((-0.13, -0.37, 1.02), (-0.2, -0.42, 1.0), 0.22), elbow=(0.1, -1, -0.3),
                      hips=dict(loc=(0.0, 0.0, 0.47), rot=(0, -4, 0)), chest=(0, -8, 0), look=(3, -0.2, 1.5),
                      l_foot=ft(0.02, 0.15, yaw=15), r_foot=ft(-0.02, -0.15, yaw=-15),
                      l_hand=dict(at=(-0.02, 0.27, 0.53), elbow=(0.1, 1.0, 0.1)))
# 背影站定：杖换到左手，立在左侧略往后倒（过右肩看远处时，杖和 ◆ 都在身体另一侧，不挡视线），望向远处
POSES['back'] = _P(BASE, staff=hold((0.10, 0.36, 0.0), (-0.42, 0.06, 0.906), 0.64, hand='l'), elbow=(-0.2, 1.0, 0.2),
                   hips=dict(loc=(0.0, 0.0, 0.47), rot=(0, 0, 4)), look=(8, 0.2, 1.4),
                   l_foot=ft(0.02, 0.12, yaw=12), r_foot=ft(-0.02, -0.12, yaw=-12),
                   r_hand=dict(at=(0.0, -0.26, 0.44), elbow=(-0.5, -0.6, -0.2)))
# 出掌：弓步前冲，左手张开、手臂伸直往正前方平推到肩高（配 place(..., palm='l')），身子往右拧把左肩送出去；
#      右手的杖斜拖在身后。
#      镜头里要让他推向镜头，就把 root 的朝向转过去（主机位在 -Y：yaw=-90 面朝镜头）
POSES['press'] = _P(BASE, staff=grip_at((-0.055, -0.285, 0.437), DRAG['aim'], DRAG['grip']), elbow=(-0.5, -0.8, -0.3),
                    hips=dict(loc=(0.07, 0.0, 0.43), rot=(0, 12, -12)), chest=(0, 4, -14), look=(3, 0.3, 0.85),
                    l_foot=ft(0.25, 0.12, -8, 8, (1, 0.3, 0)), r_foot=ft(-0.19, -0.13, 30, -14, (1, -0.3, 0)),
                    l_hand=dict(at=(0.537, 0.113, 0.636), elbow=(-0.2, 0.7, -1.0)))

POSE_NAMES = {'stand': '站定', 'guard': '警戒', 'raise': '举杖', 'slam': '戳地', 'point': '杖尖前指',
              'walk_a': '走路·左脚前', 'walk_b': '走路·右脚前', 'run_a': '跑步·左脚蹬地', 'run_b': '跑步·右脚蹬地',
              'dash_a': '冲刺·左脚蹬地', 'dash_b': '冲刺·右脚蹬地', 'brake': '急停', 'shout': '张嘴大喊',
              'victory': '胜利', 'back': '背影站定', 'press': '出掌'}
POSE_ORDER = ['stand', 'guard', 'raise', 'slam', 'point', 'walk_a', 'walk_b', 'run_a', 'run_b',
              'dash_a', 'dash_b', 'brake', 'shout', 'victory', 'back', 'press']
POSE_PALM = {'press': 'l'}          # 这些姿势配张开的手掌（place 的 palm）


# ================================================================ 调姿势用的检查
VIEWS = {'正侧面': -90.0, '3/4 正面': -45.0, '正面': 0.0}     # 机位方位角（从角色指向机位，0 = 正前方，-90 = 右侧 -Y）


def _proj(p, az):
    """正交投影到机位画面：返回 (横, 竖, 离机位多远的相对量)。"""
    a = np.radians(az)
    cam = np.array([np.cos(a), np.sin(a), 0.0])               # 从角色指向机位
    right = np.cross(-cam, (0, 0, 1.0))                       # 画面向右
    p = np.asarray(p, float)
    return np.array([p @ right, p[2]]), -(p @ cam)


def clearance(sol, az):
    """某个机位下 ◆ 和柿子、◆ 和脸、杖身和嘴在画面上的净空（米，负 = 重叠），并判断 ◆ 是否躲在头后面。"""
    M, J = sol['M'], sol['J']
    if 'staff_base' not in J:
        return None
    Mh = M['head']
    fruit = G.xform(M['fruit'], (0, 0, 0.075 * FRUIT_S))
    face = G.xform(Mh, _head_surf(0.0, 0.0, 0.0))
    mouth = G.xform(Mh, _head_surf(0.0, FACE['mouth']['z_open'] - HEAD['h'] / 2, 0.0))
    gem = J['stamp']
    Ms = M['staff']
    corners = G.xform(Ms, [(0.135, 0, STAFF_LEN - GEM_H + 0.14), (-0.135, 0, STAFF_LEN - GEM_H + 0.14),
                           (0, 0.08, STAFF_LEN - GEM_H + 0.14), (0, -0.08, STAFF_LEN - GEM_H + 0.14),
                           (0, 0, STAFF_LEN - GEM_H), (0, 0, STAFF_LEN)])
    g2, gd = _proj(gem, az)
    gr = max(np.linalg.norm(_proj(c, az)[0] - g2) for c in corners)
    f2, fd = _proj(fruit, az)
    c2, cd = _proj(face, az)
    m2, md = _proj(mouth, az)
    behind = gd > cd + 0.18                                    # ◆ 比脸离机位远 0.18 米以上：在头后面，被头挡住
    out = dict(gem_fruit=np.linalg.norm(g2 - f2) - gr - FRUIT_R, gem_face=np.linalg.norm(g2 - c2) - gr - 0.2,
               behind=bool(behind))
    a2, _ = _proj(J['staff_base'], az)
    b2, _ = _proj(J['staff_base'] + (J['stamp'] - J['staff_base']) * (STAFF_LEN - GEM_H) / (STAFF_LEN - GEM_H / 2), az)
    seg = b2 - a2
    t = np.clip((m2 - a2) @ seg / max(seg @ seg, 1e-9), 0, 1)
    q = a2 + seg * t
    sd = _proj(J['staff_base'] + (J['stamp'] - J['staff_base']) * t, az)[1]
    out['staff_mouth'] = float(np.linalg.norm(m2 - q)) - 0.03
    out['staff_behind'] = bool(sd > md + 0.18)
    return out


GATE = dict(gem_fruit=0.02, gem_face=0.0, staff_mouth=0.06)   # 硬门槛（米）：小于它算挡住（◆ / 杖在头后面的不算）
GATE_SKIP = {'brake': ('正面',), 'point': ('正面',), 'guard': ('正面',)}   # 杖指向正前方的姿势，正面机位本来就是看杖尖


def reach_report(sk=None, quiet=False):
    """每个姿势：手脚够没够到（米）、鞋底最低点、杖穿没穿头；再按正侧面 / 3/4 正面 / 正面三个机位
    量 ◆ 与柿子、◆ 与脸、杖身与嘴在画面上的净空（负 = 重叠）——没过门槛的标「挡」。返回没过的项。
    调姿势时跑一下：.venv/bin/python -c 'import sys; sys.path.insert(0,"engine"); import hero; hero.reach_report()'。"""
    sk = sk or Skeleton(HEIGHT, **SKEL)
    h = Hero.__new__(Hero)
    h.sk = sk
    bad_all = []
    for k in POSE_ORDER:
        p = POSES[k]
        sol = Hero.solve(h, p, np.eye(4))
        J = sol['J']
        err = {}
        for s in 'lr':
            err[s + '手'] = np.linalg.norm(J[s + '_wrist'] - np.array(p[s + '_hand']['at']))
            err[s + '脚'] = np.linalg.norm(J[s + '_ankle'] - np.array(p[s + '_foot']['at']))
        low = min(G.xform(sol['M'][s + '_foot'], (x, 0, -0.07))[2] for s in 'lr' for x in (-0.06, 0.14))
        bad = ' '.join('%s %.3f' % (n, e) for n, e in err.items() if e > 0.005)
        if 'weapon' in sol['M']:                     # 杖有没有穿过头（头 + 头发近似成一个椭球）
            Mh = sol['M']['head']
            w = sol['M']['weapon']
            pts = w[:3, 3] + np.outer(np.linspace(0, STAFF_LEN, 60), w[:3, 2])
            loc = G.xform(np.linalg.inv(Mh), pts) - (0.02, 0, 0.26)
            inside = ((loc / (0.27, 0.31, 0.31)) ** 2).sum(1).min()
            if inside < 1:
                bad += ' 杖穿头（%.2f）' % inside
        views = []
        for vn, az in VIEWS.items():
            c = clearance(sol, az)
            if c is None:
                continue
            tags = []
            skip = vn in GATE_SKIP.get(k, ())
            for key in ('gem_fruit', 'gem_face'):
                ok = c[key] >= GATE[key] or c['behind'] or skip
                tags.append('%s%+.2f%s' % ('◆柿' if key == 'gem_fruit' else '◆脸', c[key], '' if ok else '挡'))
                if not ok:
                    bad_all.append((k, vn, key, c[key]))
            ok = c['staff_mouth'] >= GATE['staff_mouth'] or c['staff_behind'] or skip
            tags.append('杖嘴%+.2f%s' % (c['staff_mouth'], '' if ok else '挡'))
            if not ok:
                bad_all.append((k, vn, 'staff_mouth', c['staff_mouth']))
            views.append('%s[%s%s]' % (vn, ' '.join(tags), ' 头后' if c['behind'] else ''))
        if not quiet:
            print('%-8s %-8s 鞋底最低 %.3f  %s' % (k, POSE_NAMES[k], low, bad or '都够到了'))
            if views:
                print('         ' + '  '.join(views))
    if not quiet:
        print('没过门槛：%d 项' % len(bad_all) + ('' if not bad_all else '  ' + '; '.join('%s %s %s %.2f' % b for b in bad_all)))
    return bad_all
