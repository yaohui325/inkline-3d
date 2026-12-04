"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

新道具（《超级个体的一天》用）：闹钟、手机、稿纸摞、摄像机、二维码牌。纯 numpy，不碰 Blender。

编号（只用镜头临时段 90–99 里的 90–95，96–99 留给别人）：
  90  道具·白壳（tone：亮处留白、暗处排线）      闹钟钟身、手机机身、摄像机镜头筒
  91  道具·黑件（black：涂黑，亮处出白排线）     闹钟铃铛 / 小锤 / 脚 / 钟面外圈，摄像机机身 / 提手 / 灯座，二维码牌的板 / 柱 / 底座
  92  道具·贴字面（white：永远留白）              闹钟钟面、稿纸最上面翘起的那张、二维码牌牌面、牌子下面的小标签条
  93  纯黑面（不出白排线）：手机屏、摄像机镜片
  94 / 95  稿纸甲 / 乙（一张一张交替，相邻两张之间出一道线）
  摄像机顶上的小灯是发光体（glow=True，编号 0），只进光层，颜色固定柿子橙 comp.ACCENT。

坐标约定照 README：世界 Z 朝上、米。道具局部坐标：原点在底面中心（立在水面上时 z=0），
  **+X 是正面**（钟面、屏幕、镜头、牌面都朝 +X），+Y 是从正面看过去的右手边，+Z 朝上。
  yaw（度）= 绕 Z 转多少：0 = 正面朝 +X，-90 = 正面朝 -Y（主机位那一侧）。要正面对着相机，用 yaw_to(pos, eye)。

统一用法（五个类一样）：
  import props
  c = props.Clock('c1').add_to(pk)                 # 名字前缀区分，同一种东西可以放好几个（网格共用）
  for f in range(F):
      info = c.place(pk, f, pos=(-0.75, -0.45), yaw=-60, rise=r(f), squash=s(f), t=f / 24, ring=1)
      quad, fid = c.face(pos=(-0.75, -0.45), yaw=-60, rise=r(f), squash=s(f), t=f / 24, ring=1)
  rise    0 = 整个在水面下（这一帧不摆，等于不可见），1 = 完全冒出；中间按比例往下沉（被水面挡住）。
          可以大于 1（冒头时的过冲），曲线由镜头自己给，这里只按 rise 摆高度。
  squash  1 = 原样，0.6 = 压扁到六成高（底面不动，横向略胀开）。压扁后再把 rise 降到 0 就是「被砸扁沉回水里」。
  t       秒。只有闹钟（狂响）、手机（震动）用它；别的道具可以不给。
  place 返回 info（numpy 数组，放进 pk.extra 前用 props.jsonable(info)）：
    base 底面中心、top 顶面中心、center 中心、height 现在的高（米，已乘 squash）、face 贴字面四个角、face_id、shown（这一帧摆了没有）；
    各道具另有几样，见各类的说明。
  face(...) 参数和 place 一样（不用 pk、f），返回 (四个角的世界坐标 (4,3)，这块面的编号)。
    四个角的顺序：从正面看过去的 左上、右上、右下、左下。角就在那块面的表面上（不悬空），二维贴图按它贴，不会被这块面自己挡住。
    props.quad(corners, u, v) 取面上一点（u 从左到右 0..1，v 从上到下 0..1）。

二维小工具（镜头 draw 里用）：
  shake_lines(cv, center, size, t, ...)  东西两边几道抖动短弧（闹钟狂响、手机震动），每 2 帧换一版。
  blink(t, hz=3.0, low=0.15)              摄像机小灯一闪一闪的亮度（给 Camera 的 lamp 参数）。

随机数：稿纸每张的错位用固定种子（默认按名字算），同一帧出两次一模一样。
"""
import zlib
import numpy as np
import geom as G
import comp
import ids
from mobs import bevel_box          # 倒角方块（硬边，棱上一条斜面，上墨时出双线）

FPS = 24.0
ACCENT = comp.ACCENT

# ================================================================ 编号与样式

ID_SHELL, ID_DARK, ID_FACE, ID_SCREEN, ID_SHEET_A, ID_SHEET_B = 90, 91, 92, 93, 94, 95
ID_GLOW = 0                          # 发光体：只进光层

STYLES = {
    ID_SHELL: dict(name='道具·白壳', fill='tone', hatch=35.0, t_lit=0.45, t_mid=0.24, t_dark=0.08),
    ID_DARK: dict(name='道具·黑件', fill='black', hatch=28.0, t_lit=0.55, crease=0.8),
    ID_FACE: dict(name='道具·贴字面', fill='white', outline=1.0, crease=0.0),
    ID_SCREEN: dict(name='道具·纯黑面', fill='black', t_lit=9.0, crease=0.0),
    ID_SHEET_A: dict(name='稿纸·甲', fill='tone', hatch=20.0, t_lit=0.40, t_mid=0.20, t_dark=0.06, crease=0.6),
    ID_SHEET_B: dict(name='稿纸·乙', fill='tone', hatch=20.0, t_lit=0.40, t_mid=0.20, t_dark=0.06, crease=0.6),
}

SINK_PAD = 0.03          # rise=0 时最高点再往水下多沉这么多（米）
BULGE = 0.45             # 压扁时横向胀开：squash=0.6 → 横向 ×1.18
LAMP_POWER = 6.0         # 摄像机小灯亮度 1 时的发光强度


def apply(pk):
    """把本模块全部样式登记进场景包（add_to 会自动调）。"""
    ids.register(pk, STYLES)


# ================================================================ 几何小工具

def _rrect(w, h, r, n=5):
    """圆角矩形（逆时针），中心在原点，x 向宽 w、y 向高 h，圆角半径 r，每个角 n 段。"""
    pts = []
    for cx, cy, a0 in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0),
                       (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        for a in np.radians(np.linspace(a0, a0 + 90, n + 1)):
            pts.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    return pts


# prism 造出来的东西（多边形在 XY、沿 Z 拉厚）→ 道具局部：多边形的 x → 局部 Y，y → 局部 Z，厚度 → 局部 X（正面朝 +X）
_YZX = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], np.float64)


def _plate(w, h, d, r, n=5):
    """立着的圆角薄板：宽 w（局部 Y）、高 h（局部 Z）、厚 d（局部 X），中心在原点，硬边。"""
    return G.moved(G.prism(_rrect(w, h, r, n), -d / 2, d / 2), _YZX)


def _revolve_x(profile, seg=32, cap0=True, cap1=True, smooth=True):
    """绕局部 X 轴的旋转体：profile = [(半径, x), ...] 从后往前。cap0 / cap1：两头要不要封口。"""
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    rings = np.array([[(x, r * np.cos(a), r * np.sin(a)) for a in ang] for r, x in profile])
    v, f = G._rings_to_mesh(rings, cap0, cap1)
    return G.mesh(v, f, smooth)


def _dome(r, seg=24, rings=6):
    """半球（铃铛）：底面在 z=0，往 +Z 鼓起，底面封口。"""
    prof = [(r * np.cos(a), r * np.sin(a)) for a in np.linspace(0, np.pi / 2, rings + 1)]
    return G.lathe(prof, seg, True)


def _seg(p0, p1, r0, r1=None, seg=12):
    """一根从 p0 到 p1 的胶囊（世界 / 局部坐标都行）。"""
    p0, p1 = np.asarray(p0, np.float64), np.asarray(p1, np.float64)
    return G.moved(G.capsule(float(np.linalg.norm(p1 - p0)), r0, r1, seg=seg, cap=3), G.frame(p0, p1 - p0))


def yaw_to(pos, eye, offset=0.0):
    """让道具正面（+X）水平对着 eye 的 yaw（度）；offset 再往左右偏多少度（正 = 逆时针）。"""
    d = np.asarray(eye, np.float64)[:2] - np.asarray(pos, np.float64)[:2]
    return float(np.degrees(np.arctan2(d[1], d[0])) + offset)


def quad(corners, u, v):
    """贴字面上一点：u 从左到右 0..1，v 从上到下 0..1（corners = 左上、右上、右下、左下）。"""
    c = np.asarray(corners, np.float64)
    top = c[0] + (c[1] - c[0]) * u
    bot = c[3] + (c[2] - c[3]) * u
    return top + (bot - top) * v


def jsonable(x):
    """把 info（numpy 数组、矩阵）转成能存进 pk.extra 的列表。"""
    if isinstance(x, dict):
        return {k: jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def blink(t, hz=3.0, low=0.15, duty=0.5):
    """一闪一闪：每秒 hz 次，亮的那段 = 1，灭的那段 = low。按秒算，定格就传固定的 t。"""
    ph = (float(t) * hz) % 1.0
    return 1.0 if ph < duty else float(low)


def _wave(t, hz, ph=0.0):
    return float(np.sin(2 * np.pi * hz * float(t) + ph))


# ================================================================ 网格（同一种东西共用一份）

_MESH = {}


def _mesh(key):
    if key not in _MESH:
        _MESH[key] = _BUILD[key]()
    return _MESH[key]


# ---- 闹钟（高约 0.45 米）
CLK_R, CLK_D = 0.155, 0.11           # 钟身半径、厚
CLK_FEET = 0.06                      # 钟身底离地
CLK_ZC = CLK_FEET + CLK_R            # 钟身中心高
CLK_FACE_R = 0.128                   # 白钟面半径
CLK_FACE_X = CLK_D / 2 + 0.006       # 钟面表面在局部 x
CLK_BELL_R, CLK_BELL_A = 0.078, 40.0  # 铃铛半径、离竖直多少度
CLK_HINGE = np.array((0.0, 0.0, CLK_ZC + CLK_R - 0.01))   # 小锤转轴


def _clk_shell():
    b = 0.012
    m = _revolve_x([(CLK_R - b, -CLK_D / 2), (CLK_R, -CLK_D / 2 + b), (CLK_R, CLK_D / 2 - b),
                    (CLK_R - b, CLK_D / 2)], seg=36)
    return G.moved(m, G.T((0, 0, CLK_ZC)))


def _clk_rim():
    """钟面外一圈黑边（开口的环带，往前略鼓）。"""
    x0 = CLK_D / 2 - 0.004
    m = _revolve_x([(CLK_FACE_R - 0.002, x0 + 0.004), (CLK_R + 0.006, x0), (CLK_R + 0.010, x0 + 0.010),
                    (CLK_R - 0.004, x0 + 0.018), (CLK_FACE_R + 0.004, x0 + 0.012)], seg=36, cap0=False, cap1=False)
    return G.moved(m, G.T((0, 0, CLK_ZC)))


def _clk_face():
    m = _revolve_x([(CLK_FACE_R, CLK_FACE_X - 0.006), (CLK_FACE_R, CLK_FACE_X)], seg=36, smooth=False)
    return G.moved(m, G.T((0, 0, CLK_ZC)))


def _clk_bells():
    parts = []
    for s in (-1, 1):
        a = np.radians(CLK_BELL_A) * s
        d = np.array((0.0, np.sin(a), np.cos(a)))
        c = np.array((0.0, 0.0, CLK_ZC)) + d * (CLK_R - 0.022)
        parts.append(G.moved(_dome(CLK_BELL_R), G.frame(c, d, (1, 0, 0))))
        parts.append(G.moved(G.sphere(0.016, 10, 5), G.T(c + d * (CLK_BELL_R + 0.008))))   # 铃铛顶上的小钮
    return G.merge(*parts)


def _clk_feet():
    parts = []
    for s in (-1, 1):
        a = np.radians(34.0) * s
        p0 = np.array((0.0, np.sin(a) * CLK_R * 0.82, CLK_ZC - np.cos(a) * CLK_R * 0.82))
        p1 = np.array((0.0, s * (CLK_R * 0.62 + 0.03), 0.016))
        parts.append(_seg(p0, p1, 0.016, 0.022))
    return G.merge(*parts)


def _clk_hammer():
    """小锤：转轴在原点，沿 +Z 一根短杆 + 一颗锤头。"""
    return G.merge(_seg((0, 0, 0), (0, 0, 0.05), 0.011), G.moved(G.sphere(0.03, 14, 7), G.T((0, 0, 0.068))))


# ---- 手机（高约 0.5 米，略后仰）
PH_W, PH_H, PH_D, PH_R = 0.26, 0.50, 0.036, 0.045
PH_LEAN = 12.0
PH_SCR_W, PH_SCR_H, PH_SCR_Z = 0.214, 0.40, 0.258
PH_SCR_X = PH_D / 2 + 0.004          # 屏幕表面


def _ph_body():
    return G.moved(_plate(PH_W, PH_H, PH_D, PH_R), G.T((0, 0, PH_H / 2)))


def _ph_screen():
    return G.moved(_plate(PH_SCR_W, PH_SCR_H, 0.006, 0.022), G.T((PH_SCR_X - 0.003, 0, PH_SCR_Z)))


# ---- 稿纸（一摞约 0.35 米见方、0.3 米高，十张）
PP_W = 0.34                          # 纸边长
PP_PITCH = 0.03                      # 一张占多高
PP_H0 = 0.30
PP_TOP_W, PP_TOP_D = 0.33, 0.008     # 翘起的那张：边长、厚
PP_CURL = 40.0                       # curl=1 时翘起多少度


def _pp_sheet():
    return G.box(PP_W, PP_W, PP_PITCH)


def _pp_top():
    """最上面那张：铰链在原点（纸的前沿），纸往 -X 伸出去，底面在 z=0。"""
    return G.box(PP_TOP_W, PP_TOP_W, PP_TOP_D, center=(-PP_TOP_W / 2, 0, PP_TOP_D / 2))


# ---- 摄像机（高约 0.44 米）
CAM_BODY = (0.34, 0.17, 0.25)        # 长（X）、宽、高
CAM_BX = -0.04                       # 机身中心 x（前沿在 x=0.13）
CAM_LZ = 0.125                       # 镜头中心高
CAM_LENS_X1 = 0.31                   # 镜头前沿 x
CAM_BAR = (-0.15, 0.07, 0.06)        # 提手：后柱 x、前柱 x、横杆离机身顶多高
CAM_LAMP_R = 0.04
CAM_LAMP = np.array((0.015, 0.0, CAM_BODY[2] + CAM_BAR[2] + 0.0175 + 0.025 + CAM_LAMP_R - 0.01))


def _cam_body():
    L, W, H = CAM_BODY
    return bevel_box(L, W, H, 0.018, center=(CAM_BX, 0, H / 2))


def _cam_lens():
    return _revolve_x([(0.066, 0.10), (0.074, 0.13), (0.074, 0.23), (0.104, 0.285), (0.104, CAM_LENS_X1)], seg=28)


def _cam_glass():
    return _revolve_x([(0.086, CAM_LENS_X1 - 0.004), (0.086, CAM_LENS_X1 + 0.004)], seg=28, smooth=False)


def _cam_handle():
    """长条平提手（两根短柱 + 一根横杆，硬边）+ 横杆上的灯座。圆拱提手配方盒会被看成挂锁，所以做成平的。"""
    H = CAM_BODY[2]
    x0, x1, hb = CAM_BAR
    bar = bevel_box(x1 - x0 + 0.04, 0.045, 0.035, 0.008, center=((x0 + x1) / 2, 0, H + hb))
    posts = [bevel_box(0.035, 0.04, hb + 0.01, 0.006, center=(x, 0, H + (hb - 0.01) / 2)) for x in (x0, x1)]
    seat = G.moved(G.cylinder(0.034, 0.025, 16, False), G.T((CAM_LAMP[0], 0, H + hb + 0.0175)))
    return G.merge(bar, *posts, seat, smooth=False)


def _cam_lamp():
    return G.sphere(CAM_LAMP_R, 16, 8)


# ---- 二维码牌（牌 0.9 米见方、厚 0.06 米，立在一根短柱上）
QR_W, QR_T = 0.90, 0.06
QR_Z0 = 0.42                         # 牌子下沿高
QR_ZC = QR_Z0 + QR_W / 2
QR_FACE_W = 0.78                     # 白牌面边长
QR_FACE_X = QR_T / 2 + 0.006
QR_LABEL = (0.60, 0.15, 0.30)        # 标签条：宽、高、中心高
QR_LABEL_X = 0.04 + 0.03             # 标签条表面


def _qr_board():
    return bevel_box(QR_T, QR_W, QR_W, 0.016, center=(0, 0, QR_ZC))


def _qr_face():
    return G.box(0.006, QR_FACE_W, QR_FACE_W, center=(QR_FACE_X - 0.003, 0, QR_ZC))


def _qr_stand():
    base = bevel_box(0.42, 0.32, 0.05, 0.012, center=(0, 0, 0.025))
    post = G.moved(G.cylinder(0.042, QR_Z0 + 0.1 - 0.05, 14, True), G.T((0, 0, 0.05)))
    return G.merge(base, post, smooth=False)


def _qr_label():
    w, h, zc = QR_LABEL
    return bevel_box(0.03, w, h, 0.006, center=(QR_LABEL_X - 0.015, 0, zc))


_BUILD = {
    'clock.shell': _clk_shell, 'clock.rim': _clk_rim, 'clock.face': _clk_face, 'clock.bells': _clk_bells,
    'clock.feet': _clk_feet, 'clock.hammer': _clk_hammer,
    'phone.body': _ph_body, 'phone.screen': _ph_screen,
    'paper.sheet': _pp_sheet, 'paper.top': _pp_top,
    'camera.body': _cam_body, 'camera.lens': _cam_lens, 'camera.glass': _cam_glass, 'camera.handle': _cam_handle,
    'camera.lamp': _cam_lamp,
    'qr.board': _qr_board, 'qr.face': _qr_face, 'qr.stand': _qr_stand, 'qr.label': _qr_label,
}


# ================================================================ 基类

class Prop:
    """五种道具共用的摆法。子类给 KIND、H（原样高度）、_spec()、_pose()、_face_local()，按需 _extra()、_glow()。"""
    KIND = 'prop'
    H = 0.45

    def __init__(self, name):
        self.name = name
        self.key = 'prop.%s.%s' % (self.KIND, name)

    # ---- 子类实现
    def _spec(self):
        """[(部件名, 网格键, 编号, glow)]"""
        raise NotImplementedError

    def _pose(self, t=0.0, **kw):
        """{部件名: 4×4}（道具局部，压扁、冒出之前）；不在字典里的部件这一帧不摆。"""
        raise NotImplementedError

    def _face_local(self, which=None, **kw):
        """(部件名, 四个角在该部件网格坐标里的位置 (4,3), 编号)"""
        raise NotImplementedError

    def height(self, **kw):
        """原样（不压扁）时的高（米）。"""
        return self.H

    def _extra(self, Mr, loc, **kw):
        return {}

    def _glow(self, pk, f, **kw):
        pass

    # ---- 公共
    def add_to(self, pk):
        apply(pk)
        for part, mk, i, glow in self._spec():
            pk.add(self.key + '.' + part, _mesh(mk), id=i, glow=glow, shadow=not glow, mesh_key='prop.' + mk)
        return self

    def n(self, part):
        """部件的物体名。"""
        return self.key + '.' + part

    def root(self, pos, yaw=0.0, rise=1.0, squash=1.0, **kw):
        """道具局部 → 世界（含冒出的下沉量和压扁）。"""
        p = np.zeros(3)
        p[:len(pos)] = pos[:3]
        h = self.height(**kw) * squash
        dz = -(h + SINK_PAD) * (1.0 - rise)
        k = 1.0 + BULGE * (1.0 - squash)
        return G.T(p + (0, 0, dz)) @ G.R('Z', yaw) @ G.S((k, k, squash))

    def place(self, pk, f, pos, yaw=0.0, rise=1.0, squash=1.0, t=0.0, **kw):
        Mr = self.root(pos, yaw, rise, squash, **kw)
        loc = self._pose(t, **kw)
        shown = rise > 0
        if shown:
            for part, M in loc.items():
                pk.xf(f, self.n(part), Mr @ M)
            self._glow(pk, f, **kw)
        return self._info(Mr, loc, shown, **kw)

    def face(self, pos, yaw=0.0, rise=1.0, squash=1.0, t=0.0, which=None, **kw):
        Mr = self.root(pos, yaw, rise, squash, **kw)
        loc = self._pose(t, **kw)
        part, cl, i = self._face_local(which, **kw)
        return G.xform(Mr @ loc[part], cl), i

    def _info(self, Mr, loc, shown, **kw):
        h = self.height(**kw)
        part, cl, i = self._face_local(None, **kw)
        info = dict(base=G.xform(Mr, (0, 0, 0)), top=G.xform(Mr, (0, 0, h)), center=G.xform(Mr, (0, 0, h / 2)),
                    height=float(h * Mr[2, 2]), face=G.xform(Mr @ loc[part], cl), face_id=int(i), shown=bool(shown))
        info.update(self._extra(Mr, loc, **kw))
        return info


# ================================================================ 闹钟

class Clock(Prop):
    """闹钟：圆柱钟身（白钟面朝前）+ 顶上两个半球铃铛 + 中间一个小锤 + 两只短脚，高约 0.47 米（到锤头顶）。
    place / face 额外参数：
      ring 0..1  狂响的程度：整只左右快速晃（±11°，带一点跳）、小锤在两个铃铛之间来回敲（±30°）。t 必须跟着帧走。
    info 另有：bells（两个铃铛顶 (2,3)）、hammer（锤头中心）、face_c（钟面中心）、face_r（钟面半径，米）。
    贴字面 = 钟面：钟面是圆的，四个角是它的外接正方形（画指针、刻度用 quad 取点）。编号 92。"""
    KIND = 'clock'
    H = 0.47

    def _spec(self):
        return [('shell', 'clock.shell', ID_SHELL, False), ('rim', 'clock.rim', ID_DARK, False),
                ('face', 'clock.face', ID_FACE, False), ('bells', 'clock.bells', ID_DARK, False),
                ('feet', 'clock.feet', ID_DARK, False), ('hammer', 'clock.hammer', ID_DARK, False)]

    def _rock(self, t, ring):
        if ring <= 0:
            return np.eye(4), 0.0
        w = _wave(t, 7.3)
        a = 11.0 * ring * w + 2.5 * ring * _wave(t, 13.1, 0.7)
        hop = 0.022 * ring * abs(w)
        yj = 4.0 * ring * _wave(t, 5.1, 1.0)
        swing = 30.0 * ring * _wave(t, 11.0, 0.5)
        return G.T((0, 0, hop)) @ G.R('Z', yj) @ G.R('X', a), swing

    def _pose(self, t=0.0, ring=0.0, **kw):
        Rk, swing = self._rock(t, ring)
        out = {p: Rk for p in ('shell', 'rim', 'face', 'bells', 'feet')}
        out['hammer'] = Rk @ G.T(CLK_HINGE) @ G.R('X', swing)
        return out

    def _face_local(self, which=None, **kw):
        r, x, z = CLK_FACE_R, CLK_FACE_X, CLK_ZC
        return 'face', np.array([(x, -r, z + r), (x, r, z + r), (x, r, z - r), (x, -r, z - r)]), ID_FACE

    def _extra(self, Mr, loc, **kw):
        M = Mr @ loc['shell']
        tops = []
        for s in (-1, 1):
            a = np.radians(CLK_BELL_A) * s
            d = np.array((0.0, np.sin(a), np.cos(a)))
            tops.append(G.xform(M, np.array((0, 0, CLK_ZC)) + d * (CLK_R - 0.022 + CLK_BELL_R + 0.02)))
        return dict(bells=np.array(tops), hammer=G.xform(Mr @ loc['hammer'], (0, 0, 0.068)),
                    face_c=G.xform(M, (CLK_FACE_X, 0, CLK_ZC)), face_r=float(CLK_FACE_R * Mr[0, 0]))


# ================================================================ 手机

class Phone(Prop):
    """手机：立着的圆角薄板（往后仰 12°），白机身、正面一块黑屏，高约 0.5 米。
    place / face 额外参数：
      buzz 0..1  震动：小幅快速抖（左右约 ±1.4 厘米、歪 ±2.5°、带一点跳）。t 必须跟着帧走。
    info 另有：badge（屏幕右上角，「99+」角标往这里贴）。
    贴字面 = 屏幕（圆角矩形的外接矩形，0.214 × 0.40 米），编号 93。"""
    KIND = 'phone'
    H = 0.50

    def _spec(self):
        return [('body', 'phone.body', ID_SHELL, False), ('screen', 'phone.screen', ID_SCREEN, False)]

    def _pose(self, t=0.0, buzz=0.0, **kw):
        M = G.R('Y', -PH_LEAN)
        if buzz > 0:
            dy = 0.014 * buzz * (0.7 * _wave(t, 13.7) + 0.3 * _wave(t, 21.3, 1.1))
            rx = 2.5 * buzz * _wave(t, 17.9, 0.4)
            hop = 0.006 * buzz * abs(_wave(t, 9.7, 0.2))
            M = G.T((0, dy, hop)) @ G.R('X', rx) @ M
        return dict(body=M, screen=M)

    def _face_local(self, which=None, **kw):
        w, h, x, z = PH_SCR_W / 2, PH_SCR_H / 2, PH_SCR_X, PH_SCR_Z
        return 'screen', np.array([(x, -w, z + h), (x, w, z + h), (x, w, z - h), (x, -w, z - h)]), ID_SCREEN

    def _extra(self, Mr, loc, **kw):
        return dict(badge=G.xform(Mr @ loc['screen'], (PH_SCR_X, PH_SCR_W / 2, PH_SCR_Z + PH_SCR_H / 2)))


# ================================================================ 稿纸摞

class PaperStack(Prop):
    """一摞稿纸：一张张薄板（每张 3 厘米高，编号 94 / 95 交替，看得出一张一张，每张随机错开一点），
    最上面一张翘起来、朝正面立着（编号 92，「改」字贴这张）。原样 0.34 米见方、0.3 米高（十张）。
    PaperStack(name, max_h=0.3, seed=None)
      max_h：这一摞最高要长到多高（米）；按它预先备好纸（max_h=3 → 100 张）。超过 max_h 时每张纸按比例拉厚。
      seed：每张纸的错位种子，默认按名字算。
    place / face 额外参数：
      height  这一摞多高（米，不含翘起那张），默认 0.3。长高时整摞从水里往上顶（新纸从水下补上来，上面的纸不变）。
      curl    0..1：最上面那张翘多少（1 = 40°，0 = 平躺）。上面要趴东西时调成 0。
      lean    (dx, dy)：长高时整摞往一边歪，顶上偏多少米（按高度平方往上递增），局部坐标。
    info 另有：top（顶面中心：要趴在上面的东西就摆在这里）、sheets（这一帧摆了几张）。"""
    KIND = 'paper'
    H = PP_H0

    def __init__(self, name, max_h=PP_H0, seed=None):
        super().__init__(name)
        self.max_h = float(max_h)
        self.n_max = int(np.ceil(self.max_h / PP_PITCH - 1e-6)) + 1
        seed = zlib.crc32(name.encode()) if seed is None else int(seed)
        rng = np.random.default_rng(seed)
        self.jit = np.stack([rng.uniform(-0.013, 0.013, self.n_max), rng.uniform(-0.013, 0.013, self.n_max),
                             rng.uniform(-4.0, 4.0, self.n_max)], axis=1)

    def _spec(self):
        out = [('top', 'paper.top', ID_FACE, False)]
        for i in range(self.n_max):              # i = 从上往下数第几张
            out.append(('s%03d' % i, 'paper.sheet', ID_SHEET_A if i % 2 == 0 else ID_SHEET_B, False))
        return out

    def height(self, height=PP_H0, curl=1.0, **kw):
        return float(height) + PP_TOP_W * np.sin(np.radians(PP_CURL * curl)) + PP_TOP_D

    def _layout(self, height):
        h = max(float(height), 0.0)
        n = int(np.ceil(h / PP_PITCH - 1e-6))
        if n <= self.n_max:
            return h, n, PP_PITCH
        return h, self.n_max, h / self.n_max

    def _shift(self, z, h, lean):
        if h <= 0:
            return np.zeros(2)
        u = np.clip(z / h, 0, 1) ** 2
        return np.asarray(lean, np.float64)[:2] * u

    def _pose(self, t=0.0, height=PP_H0, curl=1.0, lean=(0.0, 0.0), **kw):
        h, n, p = self._layout(height)
        out = {}
        for i in range(n):
            zc = h - (i + 0.5) * p
            dx, dy, a = self.jit[i]
            sx, sy = self._shift(zc, h, lean)
            out['s%03d' % i] = G.T((dx + sx, dy + sy, zc)) @ G.R('Z', a) @ G.S((1, 1, p / PP_PITCH))
        sx, sy = self._shift(h, h, lean)
        out['top'] = G.T((PP_W / 2 - 0.01 + sx, sy, h)) @ G.R('Y', PP_CURL * curl)
        return out

    def _face_local(self, which=None, **kw):
        L, w, z = PP_TOP_W, PP_TOP_W / 2, PP_TOP_D
        return 'top', np.array([(-L, -w, z), (-L, w, z), (0, w, z), (0, -w, z)]), ID_FACE

    def _info(self, Mr, loc, shown, height=PP_H0, curl=1.0, lean=(0.0, 0.0), **kw):
        info = super()._info(Mr, loc, shown, height=height, curl=curl, lean=lean, **kw)
        h = max(float(height), 0.0)
        sx, sy = self._shift(h, h, lean)
        info['top'] = G.xform(Mr, (sx, sy, h + PP_TOP_D))
        info['sheets'] = sum(1 for k in loc if k.startswith('s'))
        return info


# ================================================================ 摄像机

class Camera(Prop):
    """摄像机：黑色方盒机身 + 白色圆筒镜头（纯黑镜片）+ 顶上一根长条平提手，提手上一颗发光小灯（柿子橙），高约 0.44 米。
    镜头朝正面（+X）。侧着看最好认：yaw 取「对着相机」再偏 40–60°。
    place 额外参数：
      lamp  小灯亮度（0 = 灭，1 = 正常亮，可以大于 1）。一闪一闪用 props.blink(t)。
    info 另有：lamp（灯心）、lamp_k（这一帧的亮度）、lens（镜头前沿中心）。
    贴字面 = 镜片（黑色圆，四个角是外接正方形），编号 93（和手机屏同一种纯黑）。"""
    KIND = 'camera'
    H = 0.43

    def _spec(self):
        return [('body', 'camera.body', ID_DARK, False), ('lens', 'camera.lens', ID_SHELL, False),
                ('glass', 'camera.glass', ID_SCREEN, False), ('handle', 'camera.handle', ID_DARK, False),
                ('lamp', 'camera.lamp', ID_GLOW, True)]

    def _pose(self, t=0.0, **kw):
        I = np.eye(4)
        return dict(body=I, lens=G.T((0, 0, CAM_LZ)), glass=G.T((0, 0, CAM_LZ)), handle=I, lamp=G.T(CAM_LAMP))

    def _glow(self, pk, f, lamp=1.0, **kw):
        pk.glow(f, self.n('lamp'), ACCENT, LAMP_POWER * max(float(lamp), 0.0))

    def _face_local(self, which=None, **kw):
        r, x = 0.086, CAM_LENS_X1 + 0.004
        return 'glass', np.array([(x, -r, r), (x, r, r), (x, r, -r), (x, -r, -r)]), ID_SCREEN

    def _extra(self, Mr, loc, lamp=1.0, **kw):
        return dict(lamp=G.xform(Mr, CAM_LAMP), lamp_k=float(lamp), lens=G.xform(Mr, (CAM_LENS_X1, 0, CAM_LZ)))


# ================================================================ 二维码牌

class QRBoard(Prop):
    """二维码牌：黑色方牌（0.9 米见方、厚 0.06 米）立在一根短柱上，正面一块白牌面（0.78 米见方，留白，图案别人贴），
    柱子正面、牌子下面一条白色小标签条（0.6 × 0.15 米，「本人扫码」贴这条）。牌子下沿离水 0.42 米，总高 1.32 米。
    face(..., which='qr' | 'label')：默认牌面；'label' = 标签条。编号都是 92。
    info 另有：label（标签条四个角）。"""
    KIND = 'qr'
    H = QR_Z0 + QR_W

    def _spec(self):
        return [('board', 'qr.board', ID_DARK, False), ('face', 'qr.face', ID_FACE, False),
                ('stand', 'qr.stand', ID_DARK, False), ('label', 'qr.label', ID_FACE, False)]

    def _pose(self, t=0.0, **kw):
        I = np.eye(4)
        return dict(board=I, face=I, stand=I, label=I)

    def _face_local(self, which=None, **kw):
        if which == 'label':
            w, h, zc = QR_LABEL
            x = QR_LABEL_X
            return 'label', np.array([(x, -w / 2, zc + h / 2), (x, w / 2, zc + h / 2), (x, w / 2, zc - h / 2),
                                      (x, -w / 2, zc - h / 2)]), ID_FACE
        r, x, z = QR_FACE_W / 2, QR_FACE_X, QR_ZC
        return 'face', np.array([(x, -r, z + r), (x, r, z + r), (x, r, z - r), (x, -r, z - r)]), ID_FACE

    def _extra(self, Mr, loc, **kw):
        _, cl, _ = self._face_local('label')
        return dict(label=G.xform(Mr @ loc['label'], cl))


KINDS = dict(clock=Clock, phone=Phone, paper=PaperStack, camera=Camera, qr=QRBoard)


# ================================================================ 二维：抖动线

def shake_lines(cv, center, size, t, n=3, width=3.2, layer='ink_white', power=1.0, seed=0, hold=2, sides=(-1, 1)):
    """在 center（世界点）左右两边画 n 道抖动短弧（漫画里表示狂响、震动）。
    size：东西的半宽（米），弧从 1.25 倍 size 往外排。width：线宽（像素 @1080p）。每 hold 帧换一版（一拍二）。
    弧在面对相机的平面里，会被挡在前面的东西遮住。"""
    k = int(np.floor(float(t) * FPS / hold + 1e-6))
    rng = np.random.default_rng((int(seed) * 7919 + k * 104729) % (2 ** 32))
    c = np.asarray(center, np.float64)
    right, up = cv.cam[:3, 0], cv.cam[:3, 1]
    s = np.linspace(0, 1, 9)
    for sd in sides:
        for i in range(n):
            r = size * (1.25 + 0.3 * i + rng.uniform(0, 0.1))
            a0 = rng.uniform(-30, -10) + 12 * i
            span = rng.uniform(32, 48) - 6 * i
            a = np.radians(a0 + span * s)
            pts = [c + right * sd * r * np.cos(x) + up * r * np.sin(x) for x in a]
            w = width * cv.k * (0.35 + 0.65 * np.sin(np.pi * s) ** 0.6)
            cv.poly3d(pts, w, layer=layer, power=power)
