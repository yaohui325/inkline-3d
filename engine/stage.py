"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

场地：夜里的黑色水面 + 关卡门 + 远景 + 水面鼓包，外加水花（Spray：水珠、水冠、涟漪、一路踩水）。

世界（见 shots/STORYBOARD.md「世界」）
  水面    z=0 的一大张地面（编号 ids.FLOOR），上墨时涂黑；网格线、两条长亮线、水纹反光、倒影、涟漪全在 draw 里画，
          而且只画在水面像素上，永远盖不住角色。
  关卡门  门中心在 x=6：两根下粗上细的方柱立在 y=±3.2（两层台座 + 柱身 + 腰箍 + 往上张开的柱顶 + 柱身前后各一枚凸起的 ◆ 徽记），
          白门楣 + 两端起翘的黑檐口，檐口上三盏 ◆ 灯（发光，亮度 0..1 逐帧可调）；
          黑白斜纹栏杆是对开的两根（各 2.79 米），横在 z=1.0、贴在门前（x≈5.0），各绕自己那根柱子内侧的轴抬起 82°，
          抬到头杆尖 z≈3.76，低于门楣底 4.64，门顶的剪影始终干净。
  远景    地平线附近稀疏的几块巨大方碑和悬浮方块（涂黑、细白边，不抢戏）；一轮低垂的大月亮（纯白 + 少量粗排线），
          水面上有它的一条反光路；很少很小的星星；地平线上方几片很淡的横向墨线云（压过月亮时是黑线）。
  鼓包    Stage.bulge(...)：水面拱起一个会随时间涨落的鼓包（S05 Boss 出水前），网格线顺着鼓包表面弯过去，脚下一圈圈水波。
  光      灯亮着时一个十字小光芒；从全灭到亮的那一下，◆ 框从灯上扩散出去（会被挡在前面的角色遮住）；
          发光物在水里有竖直的、断成一条条横纹的倒影光柱。
  主光    太阳从左前上方来，light_rig(pk, f) 一行放好。

用法（镜头脚本里）
  from stage import Stage, Spray, light_rig
  st = Stage(seed=3)
  sp = Spray(seed=5)
  sp.emit(10 / 24, pos=(1.5, 0.8, 0), direction=(0.4, 0, 1), n=26, speed=5.5, spread=35)   # 时间都是「世界时间」（秒）
  st.add_to(pk); sp.add_to(pk)                      # 水花、鼓包都要在 add_to 之前登记
  for f in range(F):
      t = 世界时间(f)                                   # 定格时 t 不走：水珠悬停、水纹不闪、方块不转
      st.place(pk, f, gate_open=g, lamps=(a, b, c), t=t)
      sp.place(pk, f, t, cam=eye)
      light_rig(pk, f)
      pk.cam(f, ...)
  pk.extra['stage'] = st.dump(); pk.extra['spray'] = sp.dump()
  # draw(ctx, f, P, cv) 里（先画场地，再画别的二维特效）：
  st = Stage.load(ctx.extra['stage']); st.draw(cv, f, P)
  Spray.load(ctx.extra['spray']).draw(cv, f)
  # 想让 fx 画在光层上的光束 / 爆炸 / 光柱也在水里有倒影：draw 时传 reflect=False，fx 画完后最后调 st.reflect(cv, f, P)

编号只用 30–49 这一段（地面用 ids.FLOOR），样式在 STYLES / SPRAY_STYLES。
所有随机都由种子和整数哈希决定，同一帧出两次一模一样；draw 不依赖 build 时的内存状态。
上墨模块（ink.py）和画布（comp.Canvas）的接口只在 _put / floor_map / _cam_info 三处碰，它们改了只跟着改这几处。
"""
import numpy as np
import cv2
import geom as G
import ids
import comp

FPS = 24
SUN_DIR = G.norm((-0.55, -0.6, 0.58))      # 从物体指向太阳
SUN_E = 0.9

GATE_X = 6.0
PILLAR_Y = 3.2
BAR_Z = 1.0
LAMP_POWER = 5.5                            # 灯亮度 1 时的发光强度

# ---------------------------------------------------------------- 编号（30–49）和上墨样式
ID_PILLAR, ID_STONE, ID_LINTEL, ID_PILLAR_SIDE = 30, 31, 32, 39
ID_BAR_W, ID_BAR_K, ID_HINGE = 33, 34, 35
ID_LAMP, ID_SEAT, ID_MARK = 36, 37, 38
ID_MONO, ID_CUBE = 40, 41
ID_DROP, ID_CROWN, ID_BULGE = 45, 46, 47

# 主光方向是定死的，门上三个能被照到的面受光很接近：正面（朝 -X）约 0.50、顶面 0.52、侧面（朝 -Y）0.53，背光面 0；
# 而且灯亮着时 Cycles 会把发光的灯当光源抽样，受光图上有 ±0.03 的颗粒，单靠一个门槛分不开这几个面。
# 所以柱身的正面 / 背面（编号 30）和两个侧面（编号 39）分开编号、各用各的门槛：正面落在中间调（粗排线约三成），
# 受光的侧面几乎留白，背光的面不管哪个编号都涂黑。门楣正面少量排线；深色门石整体涂黑、受光面出白排线。
STYLES = {
    ids.FLOOR: dict(name='水面', fill='floor', outline=0, crease=0),
    ID_PILLAR: dict(name='门柱·正背面', fill='stone', outline=1.35, crease=1.0, hatch=62, t_lit=0.62, t_mid=0.56,
                    t_dark=0.40, hatch_k=0.62),
    ID_PILLAR_SIDE: dict(name='门柱·侧面', fill='stone', outline=1.35, crease=1.0, hatch=62, t_lit=0.56, t_mid=0.44,
                         t_dark=0.20, hatch_k=0.62),
    ID_STONE: dict(name='门石·深色', fill='black', outline=1.25, crease=1.0, hatch=24, t_lit=0.50, t_mid=0.30),
    ID_LINTEL: dict(name='门楣', fill='stone', outline=1.35, crease=1.0, hatch=112, t_lit=0.56, t_mid=0.46, t_dark=0.30,
                    hatch_k=0.7),
    ID_BAR_W: dict(name='栏杆·白', fill='white', outline=1.1, crease=0.8),
    ID_BAR_K: dict(name='栏杆·黑', fill='black', outline=1.1, crease=0.8, hatch=40, t_lit=0.6),
    ID_HINGE: dict(name='栏杆轴、配重', fill='black', outline=1.1, crease=1.0, hatch=40, t_lit=0.5),
    ID_LAMP: dict(name='◆灯', fill='black', outline=1.2, crease=0.7, t_lit=2.0),
    ID_SEAT: dict(name='灯座', fill='black', outline=1.0, crease=1.0, t_lit=0.5),
    ID_MARK: dict(name='柱上◆徽记', fill='tone', outline=1.1, crease=1.0, hatch=150, t_lit=0.56, t_mid=0.44, t_dark=0.18),
    ID_MONO: dict(name='远景方碑', fill='black', outline=0.75, crease=0.6, t_lit=2.0),
    ID_CUBE: dict(name='悬浮方块', fill='black', outline=0.75, crease=0.7, hatch=24, t_lit=0.47),
    ID_BULGE: dict(name='水面鼓包', fill='black', outline=0.0, crease=0.0, t_lit=5.0, t_mid=4.0),   # 纯黑；网格、反光、上沿轮廓在 draw 里画
}
SPRAY_STYLES = {
    ID_DROP: dict(name='水珠', fill='white', outline=0.7, crease=0.0),
    ID_CROWN: dict(name='水冠', fill='tone', outline=1.15, crease=0.0, hatch=72, t_lit=0.30, t_mid=0.14, t_dark=0.04),
}

# ---------------------------------------------------------------- 关卡门尺寸（门的局部坐标：原点在门中心的水面上，+X 朝门后）
D = dict(
    base1=(2.10, 0.00, 0.30),           # 台座下层：边长、底、顶
    base2=(1.74, 1.50, 0.30, 0.62),     # 台座上层：底边长、顶边长、底、顶（四面微斜）
    shaft=(1.24, 0.96, 0.62, 4.30),     # 柱身：底边长、顶边长、底、顶（下粗上细）
    collar=(0.16, 3.22, 3.48),          # 腰箍：比柱身宽多少、底、顶
    cap=(1.06, 1.46, 4.30, 4.64),       # 柱顶：底边长、顶边长（往上张开）、底、顶
    lintel=(0.84, 4.05, 4.64, 5.22),    # 门楣：厚、半长、底、顶
    cornice=(1.24, 5.15, 5.22, 5.56, 0.62),   # 檐口：厚、半长、中间的底、中间的顶、两端起翘多高
    lamp_y=(-1.8, 0.0, 1.8),            # 三盏灯（从主角身后看：右、中、左）
    seat=(0.42, 0.26),                  # 灯座半对角线、高
    gem=(0.40, 0.60),                   # ◆ 灯芯：半宽、半高
    mark=(0.40, 0.60, 2.30, 0.14),      # 柱上 ◆ 徽记：半宽、半高、中心高度、凸出多少
    bar_x=-1.02,                        # 栏杆中线在门前多远（门局部 x）
    bar_y=2.85,                         # 两根栏杆的轴离门中线多远（在柱子内侧）
    bar=(0.22, 0.24),                   # 栏杆截面：厚（x）、高（z）
    bar_len=2.79, bar_cw=0.40,          # 轴前长度、轴后（配重）长度
    stripe=0.50, bar_max=82.0,          # 斜纹宽、全开角度
)

# 月亮：方位角（度，0 = +X，正值往 +Y 即从主角身后看偏左）、仰角、角半径、亮度、受光方向（屏幕 x右 y下 z朝镜头）、光晕
MOON = dict(az=6.0, el=3.6, r=8.0, power=1.0, light=(-0.62, -0.42, 0.66), halo=0.0)

# 地面网格：格子边长、每几格一条粗线、线宽（像素 @1080p）、远处亮度、近处亮度、近处的范围（米）、近处加粗、多远淡没
GRID = dict(step=1.6, major=5, width=1.0, power=0.42, major_power=0.62, near=8.0, near_boost=1.3,
            near_power=0.78, near_major=0.95, fade=46.0, lane_power=0.9, lane_w=0.075)

# 水纹反光的三层格子：格子边长、近、远、笔触长度（米）、线宽（像素，按 1080p）
GLINT_TIERS = (
    (0.75, 2.5, 26.0, 0.20, 0.75, 2.0),
    (2.4, 26.0, 110.0, 1.0, 4.0, 1.5),
    (8.0, 110.0, 700.0, 4.0, 15.0, 1.1),
)
GLINT_RATE = 7.0                    # 水纹每秒换几次（跟世界时间走，定格时不闪）

# 远景：方位角°、距离、类型、宽、厚、高、离水高度、偏航°、侧倾°（悬浮方块的高度指中心离水高度）
FAR = (
    (27.0, 235.0, 'slab', 17.0, 7.0, 60.0, -4.0, 14.0, 0.0),
    (-23.0, 285.0, 'slab', 12.0, 5.0, 42.0, -3.0, -22.0, 4.0),
    (60.0, 190.0, 'slab', 24.0, 9.0, 28.0, -3.0, 35.0, 0.0),
    (-47.0, 205.0, 'cube', 19.0, 19.0, 19.0, 27.0, 0.0, 0.0),
    (43.0, 330.0, 'cube', 22.0, 22.0, 22.0, 50.0, 0.0, 0.0),
    (97.0, 245.0, 'slab', 15.0, 6.0, 72.0, -4.0, 6.0, -5.0),
    (126.0, 175.0, 'cube', 14.0, 14.0, 14.0, 21.0, 0.0, 0.0),
    (157.0, 300.0, 'slab', 20.0, 8.0, 48.0, -4.0, -15.0, 0.0),
    (-96.0, 265.0, 'slab', 16.0, 7.0, 55.0, -4.0, 25.0, 3.0),
    (-138.0, 220.0, 'cube', 18.0, 18.0, 18.0, 25.0, 0.0, 0.0),
    (-176.0, 270.0, 'slab', 22.0, 8.0, 40.0, -4.0, 0.0, 0.0),
)

# 整体轴向换算：prism 造出来的 (a, b, c) → 世界 (x=c, y=a, z=b)，行列式 +1，面朝向不变
_YZX = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], np.float64)


# ================================================================ 小工具

def _hash(*args):
    """整数 → [0,1) 的确定性随机数（向量化；同样的整数永远给同样的数）。"""
    arrs = [np.atleast_1d(np.asarray(a)).astype(np.int64) for a in args]
    shape = np.broadcast(*arrs).shape
    h = np.full(shape, 1469598103934665603, np.uint64)
    with np.errstate(over='ignore'):
        for a in arrs:
            h = (h ^ np.broadcast_to(a, shape).astype(np.uint64)) * np.uint64(1099511628211)
            h ^= h >> np.uint64(29)
            h *= np.uint64(0xBF58476D1CE4E5B9)
            h ^= h >> np.uint64(32)
    return (h >> np.uint64(11)).astype(np.float64) / float(1 << 53)


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def _sstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _pair(r):
    """标量或 (x, y) → (x, y)。"""
    a = np.atleast_1d(np.asarray(r, np.float64))
    return (float(a[0]), float(a[0])) if a.size == 1 else (float(a[0]), float(a[1]))


def _prism_yz(poly_yz, x0, x1):
    """在 YZ 平面上画一个凸多边形，沿 X 从 x0 拉到 x1。"""
    return G.moved(G.prism(poly_yz, x0, x1), _YZX)


def _frustum(s0, s1, z0, z1, cx=0.0, cy=0.0, split=False):
    """方台（四面斜的盒子，硬边）：底边长 s0、顶边长 s1（可以是 (sx, sy)），从 z0 到 z1。
    split=True 时返回两块：(朝 ±X 的两面 + 顶底, 朝 ±Y 的两面)，给正面、侧面分开编号用。"""
    a0 = np.array(_pair(s0)) / 2
    a1 = np.array(_pair(s1)) / 2
    c = np.array([[-a0[0], -a0[1], z0], [a0[0], -a0[1], z0], [a0[0], a0[1], z0], [-a0[0], a0[1], z0],
                  [-a1[0], -a1[1], z1], [a1[0], -a1[1], z1], [a1[0], a1[1], z1], [-a1[0], a1[1], z1]])
    c += (cx, cy, 0.0)
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]

    def build(qs):
        v, f = [], []
        for q in qs:
            b = len(v)
            v += [c[i] for i in q]
            f += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
        return G.mesh(v, f, False)
    if split:                                    # (0,1,5,4) 朝 -Y、(2,3,7,6) 朝 +Y；其余朝 ±X 和上下
        return build([quads[0], quads[1], quads[3], quads[5]]), build([quads[2], quads[4]])
    return build(quads)


def _gem(hw, hh):
    """◆ 灯芯：上下拉长的八面体，从任何水平方向看都是 ◆。"""
    v = [(hw, 0, 0), (-hw, 0, 0), (0, hw, 0), (0, -hw, 0), (0, 0, hh), (0, 0, -hh)]
    f = [(4, 0, 2), (4, 2, 1), (4, 1, 3), (4, 3, 0), (5, 2, 0), (5, 1, 2), (5, 3, 1), (5, 0, 3)]
    return G.mesh(v, f, False)


def _mark_mesh(hw, hh, depth, inset=0.5):
    """柱面上凸起的 ◆ 徽记（局部：贴在 x=0 的面上，往 -X 凸出）。四个斜面朝上下左右，受光各不相同，
    再加一块平顶，读成一枚刻出来的宝石，而不是贴上去的一块黑片。"""
    out = np.array([(0.03, 0.0, hh), (0.03, hw, 0.0), (0.03, 0.0, -hh), (0.03, -hw, 0.0)])
    inn = out * (0.0, inset, inset)
    inn[:, 0] = -depth
    v, f = [], []
    for i in range(4):
        j = (i + 1) % 4
        b = len(v)
        v += [out[i], out[j], inn[j], inn[i]]
        f += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
    b = len(v)
    v += list(inn)
    f += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
    return G.mesh(v, f, False)


def _shaft_w(z):
    """柱身在高度 z 处的边长（下粗上细）。"""
    s0, s1, z0, z1 = D['shaft']
    return s0 + (s1 - s0) * (z - z0) / (z1 - z0)


def _cornice_z(y):
    """檐口在 y 处的底和顶（两端起翘）。"""
    ct, chy, cz0, cz1, lift = D['cornice']
    up = lift * (np.abs(y) / chy) ** 2.6
    return cz0 + up, cz1 + up * 1.15


def _cam_info(cv):
    cam = np.asarray(cv.cam, np.float64)
    o = cam[:3, 3]
    fwd = -cam[:3, 2]
    caz = float(np.arctan2(fwd[1], fwd[0]))
    fpx = cv.lens / 36.0 * cv.W
    return cam, o, fwd, caz, fpx


# ---- 画到画布上（Canvas 的层只在这里碰，comp.py 改了只跟着改这一处）
def _put(cv, sl, m, layer, color=None, power=1.0):
    """把一块 (h,w) 的蒙版 m 落到画布某层的 sl 区域（sl = (slice_y, slice_x)，None 表示整张）。
    光层也可以直接给 (h,w,3) 的彩色光（这时不再乘 color）。"""
    if sl is None:
        sl = (slice(None), slice(None))
    if layer == 'light' and m.ndim == 3:
        cv.light[sl] += m * power
    elif layer == 'ink_white':
        cv.ink_white[sl] = np.maximum(cv.ink_white[sl], m * min(power, 1.0))
    elif layer == 'ink_black':
        cv.ink_black[sl] = np.maximum(cv.ink_black[sl], m * min(power, 1.0))
    elif layer == 'light':
        c = np.array((1.0, 1.0, 1.0) if color is None else color, np.float32)
        cv.light[sl] += m[:, :, None] * c * power
    else:
        raise ValueError(layer)


def _fwidth(A):
    """每个像素在屏幕上走一格，A 变多少（横 + 竖）。"""
    d = np.zeros_like(A)
    gx = np.abs(np.diff(A, axis=1))
    gy = np.abs(np.diff(A, axis=0))
    d[:, :-1] += gx
    d[:, -1] += gx[:, -1]
    d[:-1, :] += gy
    d[-1, :] += gy[-1, :]
    return d


def floor_map(cv):
    """这一帧每个像素看到的水面点（世界 X、Y）、到水面的深度、每像素的世界尺度；结果缓存在画布上。
    floor = 这个像素看到的确实是水面（没被别的东西挡住，鼓包上不算）。"""
    fm = cv.__dict__.get('_stage_fm')
    if fm is not None:
        return fm
    H, W = cv.H, cv.W
    cam, o, _, _, fpx = _cam_info(cv)
    R = cam[:3, :3]
    u = ((np.arange(W) + 0.5 - W / 2) / fpx)[None, :]
    v = (-(np.arange(H) + 0.5 - H / 2) / fpx)[:, None]
    dx = R[0, 0] * u + R[0, 1] * v - R[0, 2]
    dy = R[1, 0] * u + R[1, 1] * v - R[1, 2]
    dz = R[2, 0] * u + R[2, 1] * v - R[2, 2]
    hit = (dz < -1e-7) & (o[2] > 0)
    tt = np.where(hit, o[2] / np.maximum(-dz, 1e-7), 0.0)
    tt = np.minimum(tt, 1e6)
    X = np.where(hit, o[0] + tt * dx, 0.0).astype(np.float32)
    Y = np.where(hit, o[1] + tt * dy, 0.0).astype(np.float32)
    fm = dict(X=X, Y=Y, t=tt.astype(np.float32), hit=hit, floor=hit & (cv.id == ids.FLOOR),
              fwX=_fwidth(X), fwY=_fwidth(Y))
    cv._stage_fm = fm
    return fm


def _world_of_pixels(cv, sl):
    """sl 区域里每个像素看到的那个点的世界坐标（由 Blender 的距离图反推；距离是沿视轴的平面深度）。"""
    cam, o, _, _, fpx = _cam_info(cv)
    H, W = cv.H, cv.W
    ys = np.arange(H)[sl[0]].astype(np.float64)
    xs = np.arange(W)[sl[1]].astype(np.float64)
    z = cv.z[sl].astype(np.float64)
    u = ((xs + 0.5 - W / 2) / fpx)[None, :] * z
    v = (-(ys + 0.5 - H / 2) / fpx)[:, None] * z
    R = cam[:3, :3]
    X = R[0, 0] * u + R[0, 1] * v - R[0, 2] * z + o[0]
    Y = R[1, 0] * u + R[1, 1] * v - R[1, 2] * z + o[1]
    Z = R[2, 0] * u + R[2, 1] * v - R[2, 2] * z + o[2]
    return X.astype(np.float32), Y.astype(np.float32), Z.astype(np.float32)


def _ring(cv, fm, cx, cy, r, w_px, power, layer='ink_white', color=None, gaps=0, seed=0, ax=1.0, ay=1.0):
    """水面上一个圆环（世界里 z=0 的圆，带透视），只画在水面像素上。gaps>0 把圆环断成几截；ax / ay 拉成椭圆。"""
    if r <= 0.01 or power <= 0.004:
        return
    H, W = cv.H, cv.W
    th = np.linspace(0, 2 * np.pi, 33)
    rr = r * 1.04 + 0.05
    pts = np.stack([cx + rr * ax * np.cos(th), cy + rr * ay * np.sin(th), np.zeros_like(th)], 1)
    xy, d = cv.project(pts)
    if (d <= 0.05).all():
        return
    pad = w_px + 3
    if (d <= 0.05).any():
        x0, y0, x1, y1 = 0, 0, W, H
    else:
        x0, y0 = int(max(0, xy[:, 0].min() - pad)), int(max(0, xy[:, 1].min() - pad))
        x1, y1 = int(min(W, xy[:, 0].max() + pad + 1)), int(min(H, xy[:, 1].max() + pad + 1))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    sl = (slice(y0, y1), slice(x0, x1))
    ok = fm['floor'][sl]
    if not ok.any():
        return
    X, Y = fm['X'][sl], fm['Y'][sl]
    dist = np.hypot((X - cx) / ax, (Y - cy) / ay)
    fw = np.maximum(_fwidth(dist), 1e-5)
    cov = np.clip(w_px * 0.5 + 0.5 - np.abs(dist - r) / fw, 0, 1) * ok
    if gaps > 0:
        ang = np.arctan2((Y - cy) / ay, (X - cx) / ax)
        ph = _hash(seed, 11)[0] * 6.283
        cov = cov * _sstep((np.sin(ang * gaps + ph) + 0.55) / 0.5)
    _put(cv, sl, cov.astype(np.float32), layer, color, power)


def _hatch_patch(h, w, angle, gap, width, seed, broken=0.35):
    """一小块排线（给月亮用）：断续的平行线，带一点手抖。返回 (h,w) float32。"""
    img = np.zeros((h, w), np.uint8)
    rng = np.random.default_rng(seed)
    a = np.radians(angle)
    d = np.array([np.cos(a), -np.sin(a)])
    n = np.array([np.sin(a), np.cos(a)])
    c = np.array([w / 2, h / 2])
    diag = float(np.hypot(h, w))
    k = -diag / 2
    while k < diag / 2:
        s = -diag / 2 + rng.uniform(0, gap * 3)
        while s < diag / 2:
            ln = rng.uniform(0.25, 0.8) * diag
            p0 = c + n * (k + rng.normal(0, 0.35)) + d * s
            p1 = c + n * (k + rng.normal(0, 0.35)) + d * (s + ln)
            cv2.line(img, (int(p0[0] * 16), int(p0[1] * 16)), (int(p1[0] * 16), int(p1[1] * 16)), 255,
                     max(1, int(round(width))), cv2.LINE_AA, 4)
            s += ln + rng.uniform(0, broken) * diag * 0.3
        k += gap * rng.uniform(0.85, 1.15)
    return img.astype(np.float32) / 255.0


def aim_moon(eye, point, r=4.5, el=None, **kw):
    """给 Stage(moon=...) 算一组月亮参数：从 eye 看过去，point 正好落在月亮和它那条水面反光路的正下方。
    el 不给时月心仰角 = 0.55 × 角半径（月亮下沿略沉进地平线）。例：S12 让远处黑影站在月亮的反光路上：
      Stage(moon=aim_moon(eye=(8.4, -0.7, 1.45), point=(60, 0, 1.0), r=4.5))
    注意：月亮只画在天上，镜头比黑影的头高时，黑影整个在地平线以下——它站在月亮的反光路上，而不是叠在月亮上。"""
    d = np.asarray(point, np.float64) - np.asarray(eye, np.float64)
    az = float(np.degrees(np.arctan2(d[1], d[0])))
    out = dict(az=az, el=float(0.55 * r if el is None else el), r=float(r))
    out.update(kw)
    return out


# ================================================================ 网格（门、栏杆、远景）

def _gate_meshes():
    """关卡门静止的部件（门局部坐标）。返回 {物体名: (网格, 编号)}。"""
    pil, pil_side, stone, mark, hinge = [], [], [], [], []
    s0, s1, z0, z1 = D['shaft']
    tilt = float(np.degrees(np.arctan((s0 - s1) / 2 / (z1 - z0))))       # 柱面往后仰的角度
    mhw, mhh, mz, mdep = D['mark']
    mk = _mark_mesh(mhw, mhh, mdep)
    bt = D['bar'][0]
    for sy in (-1.0, 1.0):
        y = sy * PILLAR_Y
        e, b0, b1 = D['base1']
        stone.append(G.box(e, e, b1 - b0, center=(0, y, (b0 + b1) / 2)))
        a, b, za, zb = D['base2']
        stone.append(_frustum(a, b, za, zb, 0, y))
        fx_, fy_ = _frustum(s0, s1, z0, z1, 0, y, split=True)
        pil.append(fx_)
        pil_side.append(fy_)
        cm, c0, c1 = D['collar']
        stone.append(_frustum(_shaft_w(c0) + cm, _shaft_w(c1) + cm, c0, c1, 0, y))
        a, b, za, zb = D['cap']
        stone.append(_frustum(a, b, za, zb, 0, y))
        xf = _shaft_w(mz) / 2                                             # 徽记贴在柱身前后两面
        mark.append(G.moved(mk, G.T((-xf, y, mz)) @ G.R('Y', tilt)))
        mark.append(G.moved(mk, G.T((xf, y, mz)) @ G.R('Z', 180) @ G.R('Y', tilt)))
        # 栏杆的轴鼓：固定在柱身前脸、靠门洞那一侧
        py = sy * D['bar_y']
        xf1 = -_shaft_w(BAR_Z) / 2 + 0.04
        ln = xf1 - (D['bar_x'] + bt / 2)
        hinge.append(G.moved(G.cylinder(0.21, ln, seg=18), G.T((xf1, py, BAR_Z)) @ G.R('Y', -90)))
    lt, lhy, lz0, lz1 = D['lintel']
    lint = G.box(lt, 2 * lhy, lz1 - lz0, center=(0, 0, (lz0 + lz1) / 2))
    # 檐口：沿 y 切成一段段梯形拼起来（每段都是凸的），两端起翘，最外一段的上沿再挑出去一点
    ct, chy = D['cornice'][0], D['cornice'][1]
    ys = np.linspace(-chy, chy, 21)
    for i in range(len(ys) - 1):
        ya, yb = ys[i], ys[i + 1]
        ba, ta = _cornice_z(ya)
        bb, tb = _cornice_z(yb)
        poly = [(ya, ba), (yb, bb), (yb, tb), (ya, ta)]
        if i == len(ys) - 2:
            poly[2] = (yb + 0.24, tb)
        if i == 0:
            poly[3] = (ya - 0.24, ta)
        stone.append(_prism_yz(poly, -ct / 2, ct / 2))
    sr, sh = D['seat']
    seat_m = G.lathe([(sr, 0.0), (sr, 0.07), (sr * 0.58, sh), (0.0, sh)], seg=4, smooth=False)
    seat_m = G.moved(seat_m, G.R('Z', 45))
    seats = [G.moved(seat_m, G.T((0, y, _cornice_z(y)[1] - 0.02))) for y in D['lamp_y']]
    return {
        'stage.gate_pillar': (G.merge(*pil), ID_PILLAR),
        'stage.gate_pillar_side': (G.merge(*pil_side), ID_PILLAR_SIDE),
        'stage.gate_stone': (G.merge(*stone), ID_STONE),
        'stage.gate_lintel': (lint, ID_LINTEL),
        'stage.gate_mark': (G.merge(*mark), ID_MARK),
        'stage.gate_hinge': (G.merge(*hinge), ID_HINGE),
        'stage.gate_seat': (G.merge(*seats), ID_SEAT),
    }


def _bar_meshes():
    """一根栏杆（局部坐标：原点在轴上，杆沿 +Y 伸出，+Z 朝上）。返回 {部件: (网格, 编号)}，两根共用。"""
    bt, bh = D['bar']
    L, cw, sw = D['bar_len'], D['bar_cw'], D['stripe']
    s0 = -0.06
    edges = list(np.arange(s0, L - sw * 0.6, sw)) + [L]
    sl = bh                                          # 斜纹：45°
    white, black = [], []
    last = len(edges) - 2
    for k in range(len(edges) - 1):
        a, b = edges[k], edges[k + 1]
        a0, a1 = (a, a) if k == 0 else (a - sl / 2, a + sl / 2)
        b0, b1 = (b, b) if k == last else (b - sl / 2, b + sl / 2)
        poly = [(a0, -bh / 2), (b0, -bh / 2), (b1, bh / 2), (a1, bh / 2)]
        (white if k % 2 == 1 else black).append(_prism_yz(poly, -bt / 2, bt / 2))
    # 配重：短而厚的一块，在轴后面（柱子正前方），全开时最低点 z≈0.62，碰不到台座
    cwm = G.box(bt + 0.08, cw - 0.06, bh + 0.18, center=(0, -(cw + 0.06) / 2, 0))
    # 轴头：穿过杆子、前后各露一截（左边那根是转了 180° 装的，前后都要有）
    hub = G.moved(G.cylinder(0.15, bt + 0.16, seg=18), G.T((bt / 2 + 0.08, 0, 0)) @ G.R('Y', -90))
    return {
        'w': (G.merge(*white), ID_BAR_W),
        'k': (G.merge(*black), ID_BAR_K),
        'hub': (G.merge(cwm, hub), ID_HINGE),
    }


GATE_PARTS = ('stage.gate_pillar', 'stage.gate_pillar_side', 'stage.gate_stone', 'stage.gate_lintel', 'stage.gate_mark',
              'stage.gate_hinge', 'stage.gate_seat')
BAR_PARTS = ('w', 'k', 'hub')


def _far_xf(item, t):
    az, dist, kind, w, d, h, z0, yaw, tilt = item
    a = np.radians(az)
    c = np.array([np.cos(a) * dist, np.sin(a) * dist, 0.0])
    if kind == 'slab':
        return G.T(c + (0, 0, z0 + h / 2)) @ G.R('Z', az + 90 + yaw) @ G.R('X', tilt) @ G.S((w, d, h))
    ph = (az * 0.37) % 6.283
    bob = 1.2 * np.sin(0.55 * t + ph)
    spin = 4.0 * t + az * 2.0
    return G.T(c + (0, 0, z0 + bob)) @ G.R('Z', spin) @ G.R('Y', 35.264) @ G.R('X', 45.0) @ G.S(w)


# 鼓包网格：极坐标的一圈圈（中心一个点 + NR 圈 × NS 段），半径到 1.3 倍（外圈沉在水面下）
BULGE_NR, BULGE_NS, BULGE_EXT = 26, 64, 1.3


def _bulge_faces():
    f = [(0, 1 + s, 1 + (s + 1) % BULGE_NS) for s in range(BULGE_NS)]
    for i in range(BULGE_NR - 1):
        for s in range(BULGE_NS):
            a = 1 + i * BULGE_NS + s
            b = 1 + i * BULGE_NS + (s + 1) % BULGE_NS
            f += [(a, a + BULGE_NS, b + BULGE_NS), (a, b + BULGE_NS, b)]
    return np.array(f, np.int32)


# ================================================================ 场地

class Stage:
    def __init__(self, seed=0, gate_x=GATE_X, moon=True, far=True, stars=80, grid=None,
                 lanes=(-PILLAR_Y, PILLAR_Y), reflect=True, glints=1.0, haze=0.07, clouds=1.0, auto_flare=True):
        """moon：True 用默认月亮，False/None 不要，dict 改其中几项（az/el/r/power…，见 MOON；aim_moon() 帮你算）。
        lanes：水面上沿 X 方向的长亮线（y 坐标），() 不要。glints：水纹反光的多少（0 关）。reflect：发光物的水中倒影。
        clouds：地平线上方横向墨线云的多少（0 关）。auto_flare：灯「从全灭到亮」时自动出 ◆ 扩散框（False 时只认 flare() 登记的）。"""
        self.seed = int(seed)
        self.gate_x = float(gate_x)
        if moon is True:
            moon = {}
        self.moon = dict(MOON, **moon) if isinstance(moon, dict) else None
        self.far = bool(far)
        self.n_stars = int(stars)
        self.grid = dict(GRID, **(grid or {}))
        self.lanes = [float(y) for y in lanes]
        self.reflect_on = bool(reflect)
        self.glints = float(glints)
        self.haze = float(haze)
        self.clouds = float(clouds)
        self.auto_flare = bool(auto_flare)
        self.bulges = []
        self.flares = [[], [], []]
        self._st = {}
        self._added = False

    # ------------------------------------------------------------ 存取
    def dump(self):
        return dict(seed=self.seed, gate_x=self.gate_x, moon=self.moon if self.moon else False, far=self.far,
                    stars=self.n_stars, grid=self.grid, lanes=self.lanes, reflect=self.reflect_on, glints=self.glints,
                    haze=self.haze, clouds=self.clouds, auto_flare=self.auto_flare,
                    bulges=self.bulges, flares=self.flares, st={str(k): v for k, v in self._st.items()})

    @staticmethod
    def load(d):
        d = dict(d)
        st = d.pop('st', {})
        bul = d.pop('bulges', [])
        fl = d.pop('flares', [[], [], []])
        s = Stage(**d)
        s._st = {int(k): v for k, v in st.items()}
        s.bulges = [dict(b) for b in bul]
        s.flares = [list(x) for x in fl]
        return s

    # ------------------------------------------------------------ 位置（给别的模块用）
    def gate_matrix(self):
        return G.T((self.gate_x, 0.0, 0.0))

    def lamp_pos(self, i):
        """第 i 盏灯（0 右 / 1 中 / 2 左，从主角身后看）灯芯中心的世界坐标。"""
        y = D['lamp_y'][i]
        return np.array((self.gate_x, y, _cornice_z(y)[1] - 0.02 + D['seat'][1] + D['gem'][1]))

    def bar_pivot(self, side=0):
        """栏杆的轴（side 0 = 右边那根 y<0，1 = 左边那根 y>0，从主角身后看）。"""
        sy = -1.0 if side == 0 else 1.0
        return np.array((self.gate_x + D['bar_x'], sy * D['bar_y'], BAR_Z))

    def bar_matrix(self, gate_open, side=0):
        """第 side 根栏杆的 4×4 矩阵。gate_open 0 = 放下（水平），1 = 抬起 82°，允许 -0.05..1.12（过冲）。"""
        ang = D['bar_max'] * float(np.clip(gate_open, -0.05, 1.12))
        M = G.T(self.bar_pivot(side))
        if side == 1:
            M = M @ G.R('Z', 180)
        return M @ G.R('X', ang)

    def bar_tip(self, gate_open):
        """两根栏杆的杆尖（世界坐标，(2,3)：[右边那根, 左边那根]）。gate_open 可以是一个数或 (右, 左)。
        杆的底边 z≈0.88（放下时），召唤兽从底下钻过去时对位用；全开时杆尖 z≈3.76。"""
        g = _pair(gate_open)
        return np.array([G.xform(self.bar_matrix(g[s], s), (0.0, D['bar_len'], 0.0)) for s in (0, 1)])

    # ------------------------------------------------------------ 事件
    def bulge(self, t0, pos, radius=3.0, height=1.4, rise=0.9, hold=0.8, fall=0.6, ripples=True):
        """水面拱起一个鼓包（S05：Boss 出水前，关卡门后的水面先鼓起来）。时间是世界时间（秒）。
        pos 鼓包中心 (x, y)；radius 半径米（可以是 (rx, ry) 拉成椭圆，比如 Boss 沿 +X 排开用 (6.5, 2.6)）；
        height 最高多少米；rise 涨起用几秒、hold 停几秒、fall 落下用几秒（fall=0 就一直不落，Boss 破水后它就该消失时
        自己把 hold 设到破水那一刻、fall 设短）；ripples 脚下出一圈圈水波。必须在 add_to 之前调。返回序号。"""
        if self._added:
            raise RuntimeError('Stage.bulge 要在 add_to(pk) 之前调用')
        rx, ry = _pair(radius)
        self.bulges.append(dict(t0=float(t0), pos=[float(pos[0]), float(pos[1])], rx=rx, ry=ry, h=float(height),
                                rise=float(rise), hold=float(hold), fall=float(fall), ripples=bool(ripples)))
        return len(self.bulges) - 1

    def flare(self, i, f0):
        """手动指定第 i 盏灯在第 f0 帧（镜头帧号）出一次「点亮」◆ 扩散框；这盏灯登记过就不再自动判断。"""
        self.flares[int(i)].append(int(f0))

    def _bulge_h(self, b, t):
        """鼓包在世界时间 t 的高度。"""
        tau = t - b['t0']
        if tau <= 0:
            return 0.0
        if tau < b['rise']:
            return b['h'] * float(1 - (1 - tau / max(b['rise'], 1e-3)) ** 2.2)
        tau -= b['rise']
        if tau < b['hold'] or b['fall'] <= 0:
            return b['h']
        tau -= b['hold']
        if tau >= b['fall']:
            return 0.0
        return b['h'] * float(1 - (tau / b['fall']) ** 1.4)

    def _bulge_verts(self, k, t):
        b = self.bulges[k]
        h = self._bulge_h(b, t)
        if h < 0.06:
            return None
        rr = np.linspace(0, BULGE_EXT, BULGE_NR + 1)[1:, None]
        th = np.linspace(0, 2 * np.pi, BULGE_NS, endpoint=False)[None, :]
        bump = np.clip(1 - rr * rr, 0, 1) ** 2
        tau = t - b['t0']
        wob = 0.045 * h * np.sin(5.5 * rr - 6.0 * tau + 1.7 * np.cos(2 * th)) * bump
        z = h * bump + wob - 0.05
        x = b['pos'][0] + b['rx'] * rr * np.cos(th)
        y = b['pos'][1] + b['ry'] * rr * np.sin(th)
        ring = np.stack([x, y, np.broadcast_to(z, x.shape)], -1).reshape(-1, 3)
        top = np.array([[b['pos'][0], b['pos'][1], h + 0.045 * h * np.sin(-6.0 * tau + 1.7) - 0.05]])
        return np.concatenate([top, ring]).astype(np.float32)

    # ------------------------------------------------------------ 三维
    def add_to(self, pk):
        """登记水面、关卡门（两根栏杆）、三盏灯、远景、鼓包和上墨样式。"""
        ids.register(pk, STYLES)
        pk.add('stage.floor', G.plane(1800, 1800), id=ids.FLOOR, shadow=False)
        for name, (m, i) in _gate_meshes().items():
            pk.add(name, m, id=i)
        bars = _bar_meshes()
        for s in (0, 1):
            for part in BAR_PARTS:
                m, i = bars[part]
                pk.add('stage.bar%d_%s' % (s, part), m, id=i, mesh_key='stage.bar_' + part)
        gem = _gem(*D['gem'])
        for i in range(3):
            pk.add('stage.lamp%d' % i, gem, id=ID_LAMP, glow=True, mesh_key='stage.gem')
        if self.far:
            box = G.box(1, 1, 1)
            for k, it in enumerate(FAR):
                pk.add('stage.far%d' % k, box, id=ID_MONO if it[2] == 'slab' else ID_CUBE, shadow=False,
                       mesh_key='stage.unit_box')
        if self.bulges:
            nv = 1 + BULGE_NR * BULGE_NS
            fc = _bulge_faces()
            for k in range(len(self.bulges)):
                pk.add('stage.bulge%d' % k, G.mesh(np.zeros((nv, 3)), fc, True), id=ID_BULGE, dyn=True)
        self._added = True

    def place(self, pk, f, gate_open=0.0, lamps=(0.0, 0.0, 0.0), t=None, gate=True, far=True,
              lamp_power=LAMP_POWER):
        """第 f 帧：gate_open 栏杆抬起 0..1（一个数 = 两根一起，(右, 左) = 分开）；lamps 三盏灯（右、中、左）各自亮度 0..1；
        t 世界时间（秒，默认 f/24，定格时传固定值）；gate=False 这一帧不出门；far=False 不出远景。"""
        t = f / FPS if t is None else float(t)
        lv = [float(np.clip(x, 0.0, 1.5)) for x in lamps]
        go = _pair(gate_open)
        self._st[int(f)] = dict(t=t, gate=list(go), lamps=lv, show_gate=bool(gate))
        if pk.styles.get(ids.FLOOR) != STYLES[ids.FLOOR]:        # 地面归场地管：镜头后调 ids.apply_base 也改不掉
            pk.style(ids.FLOOR, **STYLES[ids.FLOOR])
        pk.xf(f, 'stage.floor', np.eye(4))
        if gate:
            Mg = self.gate_matrix()
            for n in GATE_PARTS:
                pk.xf(f, n, Mg)
            for s in (0, 1):
                Mb = self.bar_matrix(go[s], s)
                for part in BAR_PARTS:
                    pk.xf(f, 'stage.bar%d_%s' % (s, part), Mb)
            for i in range(3):
                n = 'stage.lamp%d' % i
                pk.xf(f, n, G.T(self.lamp_pos(i)))
                pk.glow(f, n, comp.ACCENT, lamp_power * lv[i])
        if far and self.far:
            for k, it in enumerate(FAR):
                n = 'stage.far%d' % k
                if pk.has(n):
                    pk.xf(f, n, _far_xf(it, t))
        for k in range(len(self.bulges)):
            n = 'stage.bulge%d' % k
            V = self._bulge_verts(k, t)
            if V is not None and pk.has(n):
                pk.dyn(f, n, V)

    # ------------------------------------------------------------ 二维
    def draw(self, cv, f, P, t=None, reflect=True):
        """画这一帧的水面、鼓包、地平线、天空、灯的光芒和倒影。镜头的 draw 里最先调它。
        reflect=True：顺手画 Blender 发光体的倒影；想把 fx 画在光层上的光也算进倒影，就传 False，最后再调 reflect()。"""
        st = self._st.get(int(f), {})
        t = st.get('t', f / FPS) if t is None else float(t)
        fm = floor_map(cv)
        bg = (cv.id == 0) & (cv.z > 9e3)
        moon_xy = self._moon_screen(cv)
        self._draw_water(cv, fm)
        if self.glints > 0:
            self._draw_glints(cv, fm, t)
        if st.get('show_gate', True):
            self._draw_base_ripples(cv, fm, t)
        if self.bulges:
            self._draw_bulges(cv, fm, t)
        self._draw_horizon(cv, fm, bg, moon_xy)
        disc = None
        if self.moon:
            disc = self._draw_moon(cv, bg, t, moon_xy)
        if self.clouds > 0:
            self._draw_clouds(cv, bg, t, disc)
        if self.n_stars:
            self._draw_stars(cv, bg, t, moon_xy)
        if st.get('show_gate', True):
            self._draw_lamp_flares(cv, f, st)
        cv._stage_emit_done = False
        if reflect and self.reflect_on and 'emit' in P:
            E = np.nan_to_num(np.asarray(P['emit'], np.float32), nan=0.0, posinf=0.0)
            self._reflect_core(cv, E, cv.z, fm, t)
            cv._stage_emit_done = True
        cv._stage_light0 = cv.light.copy()                              # 记下场地自己画的光，reflect() 时不重复算

    def reflect(self, cv, f, P, t=None, power=0.5, depth=None):
        """水面倒影（镜头 draw 里最后调，在 fx 画完之后）：Blender 发光体（P['emit']，draw 已画过就不再画）
        + 画布光层里场地之后画上去的光（fx 的光束、爆炸、光柱、拖尾）。
        光层里的二维光没有距离，这样估：压在物体上的 = 那个物体的距离；压在天上的 = 附近最近的物体的距离（附近没东西就不出倒影）；
        压在水面上的默认不出倒影——分不清它是贴在水面上的光（冲击环、印环，本来就不该有倒影）还是悬在水面上方的光。
        depth：镜头知道这些光大概离镜头多远（米）时传进来（一个数，或者一张 (H,W) 的距离图），压在水面和天上的二维光都按它算，
        比如 S06 的光束传光束中点到镜头的距离。"""
        if not self.reflect_on:
            return
        st = self._st.get(int(f), {})
        t = st.get('t', f / FPS) if t is None else float(t)
        fm = floor_map(cv)
        L0 = cv.__dict__.get('_stage_light0')
        E = cv.light - L0 if L0 is not None else cv.light.copy()
        np.maximum(E, 0, out=E)
        has_emit = 'emit' in P and not cv.__dict__.get('_stage_emit_done', False)
        Z = cv.z.astype(np.float32)
        far_px = Z > 5e3
        on_floor = cv.id == ids.FLOOR
        if depth is not None:
            dz = np.broadcast_to(np.asarray(depth, np.float32), Z.shape)
            Z = np.where(far_px | on_floor, dz, Z)
        else:
            if far_px.any():
                k = cv.k
                rad = max(3, int(round(34 * k)))
                obj = np.where(far_px | on_floor, 1e4, Z).astype(np.float32)
                zm = cv2.erode(obj, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rad + 1, 2 * rad + 1)))
                Z = np.where(far_px, zm, Z)
            Z = np.where(on_floor, 1e4, Z)                               # 压在水面上的二维光：不出倒影
        if has_emit:
            Em = np.nan_to_num(np.asarray(P['emit'], np.float32), nan=0.0, posinf=0.0)
            sel = Em.max(axis=2) > 0.02
            Z = np.where(sel, cv.z, Z)
            E = E + Em
            cv._stage_emit_done = True
        self._reflect_core(cv, E, Z, fm, t, power=power)

    # ---- 水面：网格 + 两条长亮线 + 远处一层薄雾
    def _draw_water(self, cv, fm):
        fl = fm['floor']
        if not fl.any():
            return
        g, k = self.grid, cv.k
        D_ = fm['t']
        out = self._grid_cov(fm['X'], fm['Y'], fm['fwX'], fm['fwY'], D_, k)
        for yl in self.lanes:                                            # 两条长亮线：引向门、一直通到地平线
            fw = np.maximum(fm['fwY'], 1e-6)
            wl = np.clip(g['lane_w'] / fw, 1.8 * k, 9 * k)
            cov = np.clip(wl * 0.5 + 0.5 - np.abs(fm['Y'] - yl) / fw, 0, 1)
            fade = 0.35 + 0.65 * np.clip((240.0 - D_) / 200.0, 0, 1)
            out = np.maximum(out, cov * fade * g['lane_power'])
        if self.haze > 0:                                                # 远处水面微微泛灰，地平线不至于一刀切
            out = np.maximum(out, self.haze * np.clip((D_ - 50.0) / 500.0, 0, 1) ** 0.7)
        _put(cv, None, (out * fl).astype(np.float32), 'ink_white')

    def _grid_cov(self, X, Y, fwX, fwY, dist, k):
        """网格线覆盖度：近处更亮更粗，一格小于 3 像素就淡没（远处不出摩尔纹），远处渐隐。"""
        g = self.grid
        step = g['step']
        near = np.clip((g['near'] - dist) / g['near'], 0, 1) ** 0.8
        wpx = k * g['width'] * (1 + g['near_boost'] * near)
        p_min = g['power'] + (g['near_power'] - g['power']) * near
        p_maj = g['major_power'] + (g['near_major'] - g['major_power']) * near
        out = np.zeros(dist.shape, np.float32)
        for C, fw in ((X, fwX), (Y, fwY)):
            fw = np.maximum(fw, 1e-6)
            c = C / step
            n = np.round(c)
            dpx = np.abs(c - n) * step / fw
            major = np.mod(n, g['major']) == 0
            w = wpx * np.where(major, 1.5, 1.0)
            cov = np.clip(w * 0.5 + 0.5 - dpx, 0, 1)
            moire = np.clip((step / fw - 3.0) / 7.0, 0, 1)
            out = np.maximum(out, cov * moire * np.where(major, p_maj, p_min))
        far = np.clip((g['fade'] - dist) / (g['fade'] * 0.7), 0, 1) ** 1.6
        return (out * far).astype(np.float32)

    # ---- 水纹反光：一排排水平的白色短笔触（世界里固定的一片候选点，按月亮倒影的方向和远近决定哪些亮、跟世界时间闪）
    def _draw_glints(self, cv, fm, t):
        fl = fm['floor']
        if not fl.any():
            return
        H, W, k = cv.H, cv.W, cv.k
        cam, o, fwd, caz, fpx = _cam_info(cv)
        half = np.arctan(18.0 / cv.lens) + 0.2
        rgt = np.array([np.sin(caz), -np.cos(caz), 0.0])
        maz = np.radians(self.moon['az']) if self.moon else None
        msig = np.radians(self.moon['r']) * 0.6 if self.moon else 1.0
        canvas = np.zeros((H, W), np.uint8)
        for ti, (cell, r0, r1, lmin, lmax, wpx) in enumerate(GLINT_TIERS):
            i0, i1 = int(np.floor((o[0] - r1) / cell)), int(np.ceil((o[0] + r1) / cell))
            j0, j1 = int(np.floor((o[1] - r1) / cell)), int(np.ceil((o[1] + r1) / cell))
            ii, jj = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1), indexing='ij')
            ii, jj = ii.ravel(), jj.ravel()
            s = self.seed * 131 + ti
            px = (ii + _hash(ii, jj, s, 1)) * cell
            py = (jj + _hash(ii, jj, s, 2)) * cell
            dx, dy = px - o[0], py - o[1]
            dist = np.hypot(dx, dy)
            az = np.arctan2(dy, dx)
            sel = (dist >= r0) & (dist < r1) & (np.abs(_wrap(az - caz)) < half)
            if not sel.any():
                continue
            ii, jj, px, py, dist, az = ii[sel], jj[sel], px[sel], py[sel], dist[sel], az[sel]
            w_amb = self.glints * (0.075 * np.exp(-dist / 14.0) + 0.014)
            w_moon = np.zeros_like(dist)
            if maz is not None:
                w_moon = self.glints * 0.55 * np.exp(-(_wrap(az - maz) / msig) ** 2)
            w = w_amb + w_moon
            tick = np.floor(t * GLINT_RATE + _hash(ii, jj, s, 3) * 8.0).astype(np.int64)
            on = _hash(ii, jj, s, 4, tick) < w
            if not on.any():
                continue
            ii, jj, px, py, dist, w_moon = ii[on], jj[on], px[on], py[on], dist[on], w_moon[on]
            L = lmin + (lmax - lmin) * _hash(ii, jj, s, 5) ** 1.5
            br = np.clip((0.30 + 0.35 * _hash(ii, jj, s, 6)) * (1.0 + 2.2 * w_moon / max(self.glints, 1e-3)), 0, 1)
            cen = np.stack([px, py, np.zeros_like(px)], 1)
            A = cen - rgt * (L / 2)[:, None]
            B = cen + rgt * (L / 2)[:, None]
            axy, ad = cv.project(A)
            bxy, bd = cv.project(B)
            thick = k * wpx * np.clip(9.0 / np.maximum(dist, 1e-3), 0.85, 1.9)
            for a, b, da, db, th, v in zip(axy, bxy, ad, bd, thick, br):
                if da < 0.3 or db < 0.3:
                    continue
                m = (a + b) / 2
                dv = b - a
                ln = float(np.hypot(*dv))
                if ln < 1e-3:
                    continue
                if ln > 110 * k:                                         # 太近的笔触不许拉得太长
                    dv = dv / ln * 110 * k
                    ln = 110 * k
                if not (-ln < m[0] < W + ln and -4 < m[1] < H + 4):
                    continue
                nrm = np.array((-dv[1], dv[0])) / ln * th * 0.5
                poly = np.array([m - dv / 2, m + nrm, m + dv / 2, m - nrm]) * 16
                cv2.fillConvexPoly(canvas, poly.astype(np.int32), int(255 * v), cv2.LINE_AA, 4)
        _put(cv, None, canvas.astype(np.float32) / 255.0 * fl, 'ink_white')

    # ---- 门柱脚下慢慢扩散的水圈
    def _draw_base_ripples(self, cv, fm, t):
        k = cv.k
        for si, sy in enumerate((-1.0, 1.0)):
            for j in range(2):
                ph = (t / 2.8 + j * 0.5 + si * 0.27) % 1.0
                r = 1.25 + 1.7 * ph
                a = (1 - ph) ** 1.4 * float(_sstep(ph / 0.12)) * 0.75
                _ring(cv, fm, self.gate_x, sy * PILLAR_Y, r, 1.7 * k, a, gaps=3, seed=si * 7 + j + int(t / 2.8 + j * 0.5))

    # ---- 鼓包：网格线顺着鼓包表面弯过去 + 上沿一道白轮廓 + 脚下一圈圈水波
    def _draw_bulges(self, cv, fm, t):
        H, W, k = cv.H, cv.W, cv.k
        m = cv.id == ID_BULGE
        if m.any():
            rows = np.nonzero(m.any(axis=1))[0]
            cols = np.nonzero(m.any(axis=0))[0]
            y0, y1 = max(0, rows[0] - 3), min(H, rows[-1] + 4)
            x0, x1 = max(0, cols[0] - 3), min(W, cols[-1] + 4)
            sl = (slice(y0, y1), slice(x0, x1))
            mm = m[sl]
            X, Y, Z = _world_of_pixels(cv, sl)
            z = cv.z[sl].astype(np.float32)
            grid = np.clip(self._grid_cov(X, Y, _fwidth(X), _fwidth(Y), z, k) * 1.35, 0, 1)
            gl = self._bulge_glints(cv, t, sl)
            if gl is not None:
                grid = np.maximum(grid, gl)
            # 上沿轮廓：鼓包像素旁边是远得多的东西（远处水面、天）就是上沿
            zmax = cv2.dilate(z, np.ones((3, 3), np.uint8))
            edge = (mm & (zmax > z * 1.06 + 0.25)).astype(np.float32)
            r = max(1, int(round(1.1 * k)))
            edge = cv2.dilate(edge, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
            edge = np.clip(cv2.GaussianBlur(edge, (0, 0), 0.6) * 1.4, 0, 1) * mm
            _put(cv, sl, np.maximum(grid * mm, edge * 0.95).astype(np.float32), 'ink_white')
        for bi, b in enumerate(self.bulges):                            # 脚下的水波：涨起和落下时一圈圈往外推
            if not b.get('ripples', True):
                continue
            end = b['t0'] + b['rise'] + b['hold'] + max(b['fall'], 0.0)
            rm = 0.5 * (b['rx'] + b['ry'])
            ax, ay = b['rx'] / rm, b['ry'] / rm
            for j in range(8):
                tb = b['t0'] + j * 0.32
                if tb > end:
                    break
                age = t - tb
                if not (0 <= age < 1.5):
                    continue
                u = age / 1.5
                rr = rm * (0.92 + 0.85 * float(G.ease_out(u, 2.0)))
                _ring(cv, fm, b['pos'][0], b['pos'][1], rr, 1.6 * k, 0.7 * (1 - u) ** 1.3, gaps=3,
                      seed=self.seed * 29 + bi * 11 + j, ax=ax, ay=ay)

    def _bulge_glints(self, cv, t, sl):
        """鼓包上的水纹反光：在鼓包脚下撒一片固定的候选点，按鼓包表面的高度抬起来，画成和水面一样的水平白色短横道
        （画面里水平，顶上密、脚下疏；跟世界时间闪，定格时不动）。只留在鼓包自己的像素上、没被鼓包自己挡住的那些。
        返回 sl 区域的蒙版。"""
        H, W, k = cv.H, cv.W, cv.k
        cam, o, fwd, caz, fpx = _cam_info(cv)
        y0, x0 = sl[0].start, sl[1].start
        canvas = np.zeros((sl[0].stop - y0, sl[1].stop - x0), np.uint8)
        drew = False
        for bi, b in enumerate(self.bulges):
            h = self._bulge_h(b, t)
            if h < 0.06:
                continue
            cx, cy, rx, ry = b['pos'][0], b['pos'][1], b['rx'], b['ry']
            cell = 0.2 * float(np.sqrt(rx * ry)) / 2.0 + 0.1
            ni, nj = int(np.ceil(rx / cell)) + 1, int(np.ceil(ry / cell)) + 1
            ii, jj = np.meshgrid(np.arange(-ni, ni + 1), np.arange(-nj, nj + 1), indexing='ij')
            ii, jj = ii.ravel(), jj.ravel()
            s = self.seed * 53 + bi * 7
            px = cx + (ii + _hash(ii, jj, s, 1) - 0.5) * cell
            py = cy + (jj + _hash(ii, jj, s, 2) - 0.5) * cell
            rr = np.hypot((px - cx) / rx, (py - cy) / ry)
            tick = np.floor(t * GLINT_RATE + _hash(ii, jj, s, 3) * 8.0).astype(np.int64)
            on = (rr < 0.95) & (_hash(ii, jj, s, 4, tick) < 0.10 + 0.45 * np.clip(1 - rr, 0, 1) ** 1.5)
            if not on.any():
                continue
            ii, jj, px, py, rr = ii[on], jj[on], px[on], py[on], rr[on]
            L = cell * (0.35 + 0.9 * _hash(ii, jj, s, 5) ** 1.5)
            br = 0.5 + 0.5 * _hash(ii, jj, s, 6)
            q = np.hypot((px - cx) / rx, (py - cy) / ry)
            C3 = np.c_[px, py, h * np.clip(1 - q * q, 0, 1) ** 2 - 0.04]
            cxy, cd = cv.project(C3)
            th = np.clip(2.0 * k * 9.0 / np.maximum(cd, 1e-3), 0.9 * k, 2.4 * k)
            for c, dc, w_, v, l_ in zip(cxy, cd, th, br, L):
                if dc < 0.3:
                    continue
                xi, yi = int(c[0]), int(c[1])
                if not (0 <= xi < W and 0 <= yi < H):
                    continue
                if cv.id[yi, xi] != ID_BULGE or cv.z[yi, xi] < dc - 0.35:      # 只画看得见的那一面
                    continue
                ln = float(min(l_ * fpx / dc, 60 * k))
                m = np.array((c[0] - x0, c[1] - y0))
                dv = np.array((ln, 0.0))
                nrm = np.array((0.0, w_ * 0.5))
                poly = np.array([m - dv / 2, m + nrm, m + dv / 2, m - nrm]) * 16
                cv2.fillConvexPoly(canvas, poly.astype(np.int32), int(255 * v), cv2.LINE_AA, 4)
                drew = True
        if not drew:
            return None
        return canvas.astype(np.float32) / 255.0

    # ---- 地平线：一条细亮线（月亮那边更亮），只画在天和水上
    def _draw_horizon(self, cv, fm, bg, moon_xy):
        H, W, k = cv.H, cv.W, cv.k
        cam, o, fwd, caz, fpx = _cam_info(cv)
        a = caz + np.linspace(-1.75, 1.75, 120)
        P3 = np.stack([o[0] + np.cos(a) * 1e5, o[1] + np.sin(a) * 1e5, np.zeros_like(a)], 1)
        xy, d = cv.project(P3)
        ok = d > 1.0
        if ok.sum() < 2:
            return
        pts = xy[ok]
        if pts[:, 1].max() < -10 or pts[:, 1].min() > H + 10:
            return
        m = np.zeros((H, W), np.uint8)
        cv2.polylines(m, [np.round(pts * 16).astype(np.int32)], False, 255, max(1, int(round(1.3 * k))), cv2.LINE_AA, 4)
        prof = np.full(W, 0.5, np.float32)
        if moon_xy is not None:
            prof += 0.5 * np.exp(-((np.arange(W) - moon_xy[0]) / (0.22 * W)) ** 2).astype(np.float32)
        val = m.astype(np.float32) / 255.0 * prof[None, :] * (bg | fm['floor'])
        _put(cv, None, val, 'ink_white', power=0.95)
        _put(cv, None, cv2.GaussianBlur(val, (0, 0), 1.5 * k), 'light', (1.0, 1.0, 1.0), 0.22)

    # ---- 月亮
    def _moon_screen(self, cv):
        """月亮中心的屏幕坐标和半径（像素）；不在镜头前返回 None。"""
        if not self.moon:
            return None
        cam, o, fwd, caz, fpx = _cam_info(cv)
        az, el, rr = np.radians(self.moon['az']), np.radians(self.moon['el']), np.radians(self.moon['r'])
        d = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
        if d @ fwd < 0.05:
            return None
        up = cam[:3, 1]
        e = G.norm(up - d * (up @ d))
        pts = np.array([o + d * 1e4, o + (d * np.cos(rr) + e * np.sin(rr)) * 1e4])
        xy, dep = cv.project(pts)
        if (dep <= 1).any():
            return None
        r = float(np.hypot(*(xy[1] - xy[0])))
        return float(xy[0, 0]), float(xy[0, 1]), r

    def _draw_moon(self, cv, bg, t, mxy):
        """纯白的月面 + 少量粗排线：半影压黑线，暗面是黑底上稀疏的白线，暗边一圈细白边（整轮月亮读得出是圆的）。
        返回 (区域, 月面蒙版) 给云用；看不见时返回 None。"""
        if mxy is None:
            return None
        H, W, k = cv.H, cv.W, cv.k
        cx, cy, r = mxy
        if r < 2:
            return None
        x0, y0 = int(max(0, cx - r - 2)), int(max(0, cy - r - 2))
        x1, y1 = int(min(W, cx + r + 3)), int(min(H, cy + r + 3))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return None
        sl = (slice(y0, y1), slice(x0, x1))
        msk = bg[sl]
        if not msk.any():
            return None
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + 0.5
        dx, dy = (xx - cx) / r, (yy - cy) / r
        rr2 = dx * dx + dy * dy
        rad = np.sqrt(rr2)
        disc = np.clip((1 - rad) * r + 0.5, 0, 1)
        nz = np.sqrt(np.clip(1 - rr2, 0, 1))
        L = G.norm(self.moon['light'])
        lam = dx * L[0] + dy * L[1] + nz * L[2]
        # 亮面不画斑块（几块暗斑在大月亮上会读成眼睛和嘴）：亮面纯白，明暗交界往暗边排线，再由云压几道黑横线
        h, w = y1 - y0, x1 - x0
        boil = int(np.floor(t * 8))
        sc = float(np.clip(r / (160 * k), 0.75, 1.6))
        gap = max(3.2, 9.0 * k * sc)
        lw = 1.9 * k * min(sc, 1.25) + 0.4
        s0 = self.seed * 31 + boil * 7
        hA = _hatch_patch(h, w, 28.0, gap, lw, s0)
        hB = _hatch_patch(h, w, 28.0 + 64.0, gap * 1.15, lw, s0 + 1)
        hW = _hatch_patch(h, w, 28.0, gap * 1.35, lw * 0.85, s0 + 2)
        lit = _sstep((lam - 0.30) / 0.10)                                # 1 = 亮面，纯白
        drk = _sstep((0.10 - lam) / 0.08)                                # 1 = 暗面，黑底
        deep = _sstep((0.20 - lam) / 0.08)                               # 半影里更暗的一段：再加一层交叉
        blk = np.clip(hA * (1 - lit) + hB * deep, 0, 1)
        paper = (1 - drk) * (1 - blk) + drk * hW * 0.55
        rim = np.clip(1.0 - np.abs(rad - (1 - 1.4 / r)) * r / (0.8 * k + 0.35), 0, 1) * drk * 0.6
        val = (np.maximum(paper, rim) * disc * msk).astype(np.float32)
        _put(cv, sl, val, 'ink_white', power=self.moon['power'])
        if self.moon.get('halo', 0) > 0:                                 # 可选：一圈很淡的光晕（进光层，出辉光）
            R2 = 2.2 * r
            hx0, hy0 = int(max(0, cx - R2)), int(max(0, cy - R2))
            hx1, hy1 = int(min(W, cx + R2 + 1)), int(min(H, cy + R2 + 1))
            if hx1 - hx0 > 2 and hy1 - hy0 > 2:
                yy, xx = np.mgrid[hy0:hy1, hx0:hx1].astype(np.float32) + 0.5
                q = np.hypot(xx - cx, yy - cy) / r
                halo = np.clip(1.0 - (q - 1.0) / 1.2, 0, 1) ** 2 * (q > 0.98)
                hsl = (slice(hy0, hy1), slice(hx0, hx1))
                _put(cv, hsl, (halo * bg[hsl]).astype(np.float32), 'light', (1.0, 1.0, 1.0), self.moon['halo'])
        return sl, (disc * msk).astype(np.float32)

    # ---- 横向墨线云：地平线上方几片很淡的横线（压过月亮时是黑线），跟世界时间慢慢飘，定格时不动
    def _draw_clouds(self, cv, bg, t, disc):
        H, W, k = cv.H, cv.W, cv.k
        cam, o, fwd, caz, fpx = _cam_info(cv)
        rng = np.random.default_rng(self.seed * 5 + 4242)
        banks = []
        if self.moon:                                                    # 一片横过月亮下半截（照参考片）
            mr = self.moon['r']
            banks.append((self.moon['az'] + 0.25 * mr, self.moon['el'] - 0.15 * mr, 2.9 * mr, 5, 0.1 * mr, 1.0))
        for _ in range(9):
            banks.append((rng.uniform(-180, 180), rng.uniform(1.8, 10.5), rng.uniform(16, 42), int(rng.integers(3, 7)),
                          rng.uniform(0.22, 0.36), rng.uniform(0.6, 1.0)))
        segs = []
        for bi, (az_c, el_c, wid, rows, gapd, bw) in enumerate(banks):
            drift = (0.10 + 0.08 * _hash(self.seed, bi, 71)[0]) * t
            for r in range(rows):
                q = (r - (rows - 1) / 2) / ((rows + 1) / 2)
                env = float(np.sqrt(max(0.0, 1 - q * q)))
                el = el_c + (r - (rows - 1) / 2) * gapd
                for s in range(3):
                    hs = _hash(self.seed, bi, r, s, np.arange(4))
                    a0 = az_c + (hs[0] - 0.5) * wid * env
                    ln = (0.18 + 0.4 * hs[1]) * wid * env
                    br = (0.35 + 0.65 * hs[2]) * bw
                    if ln > 0.3 and hs[3] > 0.2:
                        segs.append((a0 + drift, ln, el, br))
        if not segs:
            return
        white = np.zeros((H, W), np.uint8)
        black = np.zeros((H, W), np.uint8)
        tw = max(1, int(round(1.1 * k)))
        tb = max(1, int(round(2.4 * k)))
        for a0, ln, el, br in segs:
            a = np.radians(a0 + np.linspace(-ln / 2, ln / 2, 9))
            e = np.radians(el)
            P3 = o + np.stack([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.full_like(a, np.sin(e))], 1) * 1e4
            xy, d = cv.project(P3)
            if (d <= 1).any():
                continue
            if xy[:, 0].max() < -10 or xy[:, 0].min() > W + 10 or xy[:, 1].max() < -10 or xy[:, 1].min() > H + 10:
                continue
            pts = [np.round(xy * 16).astype(np.int32)]
            cv2.polylines(white, pts, False, int(255 * br), tw, cv2.LINE_AA, 4)
            if disc is not None:
                cv2.polylines(black, pts, False, 255, tb, cv2.LINE_AA, 4)
        dm = np.zeros((H, W), np.float32)
        if disc is not None:
            dm[disc[0]] = disc[1]
        wv = white.astype(np.float32) / 255.0 * bg * (1 - dm)
        _put(cv, None, wv, 'ink_white', power=0.34 * min(self.clouds, 2.0))
        if disc is not None:
            _put(cv, None, black.astype(np.float32) / 255.0 * dm, 'ink_black', power=0.92)

    # ---- 星星：很少、很小，固定在天上，跟世界时间微微闪
    def _draw_stars(self, cv, bg, t, mxy):
        H, W, k = cv.H, cv.W, cv.k
        cam, o, fwd, caz, fpx = _cam_info(cv)
        rng = np.random.default_rng(self.seed * 7 + 99)
        n = self.n_stars
        az = rng.uniform(-np.pi, np.pi, n)
        el = np.arcsin(rng.uniform(np.sin(np.radians(4)), np.sin(np.radians(62)), n))
        b = rng.uniform(0.25, 0.85, n) ** 1.3
        big = rng.random(n) < 0.12
        ph = rng.uniform(0, 6.283, n)
        dirs = np.stack([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)], 1)
        xy, d = cv.project(o + dirs * 1e4)
        m = np.zeros((H, W), np.uint8)
        for (x, y), dd, bb, bg_, p in zip(xy, d, b, big, ph):
            if dd <= 1 or not (0 <= x < W and 0 <= y < H):
                continue
            if mxy is not None and np.hypot(x - mxy[0], y - mxy[1]) < mxy[2] * 1.25:
                continue
            tw = 0.7 + 0.3 * np.sin(2.1 * t + p)
            rad = (1.25 if bg_ else 0.75) * max(k, 0.5)
            cv2.circle(m, (int(x * 16), int(y * 16)), int(rad * 16), int(255 * bb * tw), -1, cv2.LINE_AA, 4)
        _put(cv, None, m.astype(np.float32) / 255.0 * bg, 'ink_white')

    # ---- 灯的光芒：亮着时一个十字小光芒（每盏灯各自一个亮点，不连成一根线）；点亮那一下，一个 ◆ 框从灯上扩散出去。
    #      都按距离遮挡：角色站在灯前时不会盖到角色身上。
    def _flare_onset(self, i, f):
        if self.flares[i]:
            on = [g for g in self.flares[i] if g <= f]
            return max(on) if on else None
        if not self.auto_flare:
            return None
        for g in range(int(f), int(f) - 10, -1):                         # 往回找最近一次「从全灭到亮」（闪烁不算）
            if g not in self._st or (g - 1) not in self._st:             # 前一帧没摆过：当作和这一帧一样，不算点亮
                return None
            cur = self._st[g]['lamps'][i]
            prev = self._st[g - 1]['lamps'][i]
            if cur >= 0.5 and prev < 0.05:
                return g
        return None

    def _draw_lamp_flares(self, cv, f, st):
        lv = st.get('lamps', [0.0, 0.0, 0.0])
        H, W, k = cv.H, cv.W, cv.k
        for i in range(3):
            v = lv[i]
            if v <= 0.02:
                continue
            c3 = self.lamp_pos(i)
            xy, d = cv.project(c3[None])
            if d[0] <= 0.3:
                continue
            x, y = xy[0]
            if not (-W * 0.2 < x < W * 1.2 and -H * 0.2 < y < H * 1.2):
                continue
            xi, yi = int(np.clip(x, 0, W - 1)), int(np.clip(y, 0, H - 1))
            if cv.z[yi, xi] < d[0] - 1.0:                                # 灯芯被挡住了
                continue
            vis = (cv.z > d[0] - 0.9).astype(np.float32)                 # 挡在灯前面的东西上不画
            ppm = cv.px_per_m(d[0])
            gh = D['gem'][1] * ppm
            m = np.zeros((H, W), np.uint8)
            th = max(1.0, 1.5 * k)
            ln, lv_ = gh * 1.3, gh * 0.55
            for poly in (((x - ln, y), (x, y - th), (x + ln, y), (x, y + th)),
                         ((x, y - lv_), (x + th, y), (x, y + lv_), (x - th, y))):
                cv2.fillConvexPoly(m, (np.array(poly) * 16).astype(np.int32), int(255 * min(v, 1.0)), cv2.LINE_AA, 4)
            _put(cv, None, m.astype(np.float32) / 255.0 * vis, 'light', comp.ACCENT, 1.4)
            onset = self._flare_onset(i, f)
            if onset is not None:                                        # 刚点亮：◆ 框往外扩散，白芯橙边
                a = f - onset
                if 0 <= a < 9:
                    s = gh * (1.2 + 0.55 * a ** 0.85)
                    q = np.array([(x, y - s), (x + s * 0.72, y), (x, y + s), (x - s * 0.72, y)]) * 16
                    m2 = np.zeros((H, W), np.uint8)
                    cv2.polylines(m2, [q.astype(np.int32)], True, 255, max(1, int(round(3.2 * k * (1 - a / 12.0)))),
                                  cv2.LINE_AA, 4)
                    fade = (1 - a / 9.0) ** 1.4
                    mm = m2.astype(np.float32) / 255.0 * vis
                    _put(cv, None, mm, 'light', comp.ACCENT, 2.2 * fade)
                    _put(cv, None, mm, 'ink_white', power=0.8 * fade)

    # ---- 倒影：每个发光点在水面上拉出一条竖直的光柱（从它正下方的水面往它的镜像点拉），
    #      再切成一条条水平的断纹，只画在水面像素上。高处的灯也能在门脚下的水里看到倒影光带。
    def _reflect_core(self, cv, E, Z, fm, t, power=0.5, n_s=96, max_px=5000):
        fl = fm['floor']
        if not fl.any():
            return
        lum = E.max(axis=2)
        vs, us = np.nonzero(lum > 0.02)
        if len(vs) == 0:
            return
        H, W, k = cv.H, cv.W, cv.k
        cam, o, fwd, caz, fpx = _cam_info(cv)
        z = np.asarray(Z, np.float64)[vs, us]
        keep = z < 5e3
        vs, us, z = vs[keep], us[keep], z[keep]
        if len(vs) == 0:
            return
        pc = np.stack([(us + 0.5 - W / 2) / fpx * z, -(vs + 0.5 - H / 2) / fpx * z, -z], 1)
        pw = pc @ cam[:3, :3].T + o
        up = pw[:, 2] > 0.02
        if not up.any():
            return
        pw, vs, us = pw[up], vs[up], us[up]
        col = E[vs, us]
        if len(pw) > max_px:                                             # 发光像素太多时均匀抽一部分，总能量不变
            idx = np.linspace(0, len(pw) - 1, max_px).astype(np.int64)
            col = col[idx] * (len(pw) / float(max_px))
            pw = pw[idx]
        foot, mir = pw.copy(), pw.copy()
        foot[:, 2] = 0.0
        mir[:, 2] = -mir[:, 2]
        fxy, fd = cv.project(foot)
        mxy, md = cv.project(mir)
        ok = (fd > 0.1) & (md > 0.1)
        if not ok.any():
            return
        fxy, mxy, col = fxy[ok], mxy[ok], col[ok]
        # 光柱从「正下方的水面」往镜像点拉，最长不超过画面高度的 0.6（镜头很低时镜像点远在画外，光柱照样看得见）；
        # 起头很快亮起、往镜头这边慢慢变暗（贴水面看时远处反光最强）；每个发光点的总能量固定，光柱越短越亮
        dv = mxy - fxy
        lpx = np.hypot(dv[:, 0], dv[:, 1])
        send = np.minimum(1.15, 0.6 * H / np.maximum(lpx, 1.0))
        u = np.linspace(0.0, 1.0, n_s)
        wts = _sstep(u / 0.06) * (1.0 - 0.8 * u) ** 1.3
        s = send[:, None] * u[None, :]
        xs = fxy[:, 0, None] + dv[:, 0, None] * s
        ys = fxy[:, 1, None] + dv[:, 1, None] * s
        tx, ty = np.round(xs - 0.5).astype(np.int64), np.round(ys - 0.5).astype(np.int64)
        inside = (tx >= 0) & (tx < W) & (ty >= 0) & (ty < H)
        if not inside.any():
            return
        val = col[:, None, :] * (wts * (4.0 / n_s))[None, :, None]       # 每个发光点的能量沿光柱摊开
        acc = np.zeros((H, W, 3), np.float32)
        np.add.at(acc, (ty[inside], tx[inside]), val[inside].astype(np.float32))
        acc = cv2.GaussianBlur(acc, (0, 0), sigmaX=1.4 * k + 0.3, sigmaY=3.0 * k + 0.5)
        # 水平断纹：一行行短横道，跟世界时间换（定格时不动）
        rows = max(2, int(round(3.4 * k)))
        seg = max(4, int(round(22 * k)))
        nr, nc = H // rows + 2, W // seg + 3
        tick = int(np.floor(t * GLINT_RATE))
        rr, cc = np.meshgrid(np.arange(nr), np.arange(nc), indexing='ij')
        small = _hash(rr, cc, self.seed * 3 + 1, tick).reshape(nr, nc).astype(np.float32)
        wide = cv2.resize(small, (nc * seg, nr), interpolation=cv2.INTER_LINEAR)[:, :W]
        band = np.repeat(wide, rows, axis=0)[:H]
        band = _sstep((band - 0.40) / 0.16)
        band[(np.arange(H) % rows) == rows - 1] *= 0.15
        _put(cv, None, (acc * (band * fl)[:, :, None]).astype(np.float32), 'light', power=power)


def light_rig(pk, f, energy=SUN_E, name='sun'):
    """按分镜的主光方向放一盏太阳光（左前上方，强度 0.9）。每帧调一次；第一次调时自动登记。"""
    if name not in [l['name'] for l in pk.lights]:
        pk.sun(name)
    pk.sun_at(f, name, SUN_DIR, energy)


# ================================================================ 水花

def _drop_mesh():
    """水珠：一头圆一头尖的水滴（局部 +Z = 飞的方向，圆头在前，尖尾在后），尺寸按圆头半径 1 算。"""
    prof = [(0.0, -2.3), (0.12, -1.75), (0.32, -1.1), (0.6, -0.55), (0.86, -0.15), (1.0, 0.22),
            (0.93, 0.58), (0.66, 0.86), (0.0, 1.0)]
    return G.lathe(prof, seg=10, smooth=True)


CROWN_KR, CROWN_NS = 7, 96          # 水冠网格：沿壁 7 圈 × 一圈 96 段


def _crown_faces():
    f = []
    for kk in range(CROWN_KR - 1):
        for s in range(CROWN_NS):
            a = kk * CROWN_NS + s
            b = kk * CROWN_NS + (s + 1) % CROWN_NS
            f += [(a, b, b + CROWN_NS), (a, b + CROWN_NS, a + CROWN_NS)]
    return np.array(f, np.int32)


class Spray:
    """水花：水珠（白色的小水滴，顺速度拉长、两头一圆一尖，走抛物线，落回水面消失，落点出小水圈）、
    水冠（大溅水时一圈向上张开、边缘一根根尖指的水墙，白底带黑排线）、水面上扩散的圆环、一路踩水。

    时间一律是「世界时间」（秒）：place(pk, f, t) 里 t 不走，水珠和水冠就全部悬停在半空。
    所有事件都要在 add_to 之前登记（之后再登记会直接报错，免得那批水珠悄悄不出）。
    """

    def __init__(self, seed=0, grav=1.6):
        self.seed = int(seed)
        self.grav = float(grav)          # 重力是真实的几倍（大一点水花落得利落）
        self.ev = []
        self.rp = []
        self.cr = []
        self._t = {}
        self._cache = {}
        self._added = False

    def dump(self):
        return dict(seed=self.seed, grav=self.grav, ev=self.ev, rp=self.rp, cr=self.cr,
                    t={str(k): v for k, v in self._t.items()})

    @staticmethod
    def load(d):
        s = Spray(d['seed'], d['grav'])
        s.ev, s.rp, s.cr = list(d['ev']), list(d['rp']), list(d.get('cr', []))
        s._t = {int(k): v for k, v in d.get('t', {}).items()}
        return s

    def _open(self):
        if self._added:
            raise RuntimeError('Spray：add_to(pk) 之后不能再登记水花（这批水珠没有物体，会悄悄不出）。先 emit / splash / trail，再 add_to')

    # ------------------------------------------------------------ 登记事件
    def emit(self, t0, pos, direction=(0, 0, 1), n=24, speed=5.0, spread=30.0, size=1.0, ring=True):
        """一小簇水珠。t0 世界时间（秒）；pos 水面上的出水点；direction 主方向；n 颗；speed 米/秒；
        spread 散开的半角（度）；size 水珠大小倍数；ring=True 出水点同时出一圈涟漪。返回事件序号。
        大的溅水（Boss 出水、重物砸水）别用一大把 emit 堆，用 splash()：中间是水冠，水珠只在外圈稀疏地散开。"""
        self._open()
        self.ev.append(dict(t0=float(t0), pos=[float(x) for x in pos], dir=[float(x) for x in G.norm(direction)],
                            n=int(n), speed=float(speed), spread=float(spread), size=float(size)))
        if ring:
            self.ripple(t0, (pos[0], pos[1], 0.0), r_max=0.9 + 0.45 * speed * size ** 0.5, life=1.0)
        return len(self.ev) - 1

    def ripple(self, t0, pos, r_max=1.5, life=0.9, power=0.8, rings=2):
        """水面上扩散的圆环（白色细线，带透视）。"""
        self.rp.append(dict(t0=float(t0), pos=[float(pos[0]), float(pos[1])], r=float(r_max), life=float(life),
                            power=float(power), rings=int(rings)))

    def crown(self, t0, pos, radius=0.9, height=1.3, life=None, spikes=14):
        """一圈水冠：从水面往上张开的一圈水墙，边缘是一根根长短不一的尖指，先猛地升起再慢慢塌回水里。
        radius 底圈半径米（可以是 (rx, ry) 椭圆）；height 最高多少米；life 几秒（默认按重力算：升到顶再落回）；
        spikes 边缘几根尖指。返回序号。"""
        self._open()
        rx, ry = _pair(radius)
        g = 9.81 * self.grav
        if life is None:
            life = 2.0 * np.sqrt(2.0 * height / g) * 1.05
        self.cr.append(dict(t0=float(t0), pos=[float(pos[0]), float(pos[1])], rx=rx, ry=ry, h=float(height),
                            life=float(life), spikes=int(spikes)))
        return len(self.cr) - 1

    def splash(self, t0, pos, scale=1.0, radius=None, height=None, n=None, size=None, crown=True, ring=True):
        """一次大溅水 = 水冠 + 外圈稀疏飞散的水珠 + 两三圈涟漪。scale 1 ≈ 重物砸水（水冠半径 0.9 米、高 1.3 米），
        2.5 ≈ Boss 出水；radius / height / n / size 可以单独改（radius 可以是 (rx, ry)）。返回 (水冠序号, 水珠事件序号)。"""
        self._open()
        sc = float(scale)
        rx, ry = _pair(0.9 * sc if radius is None else radius)
        h = 1.3 * sc if height is None else float(height)
        n = int(round(10 + 8 * sc)) if n is None else int(n)
        size = 0.85 + 0.25 * sc if size is None else float(size)
        ci = self.crown(t0, pos, (rx, ry), h, spikes=int(np.clip(10 + 3 * sc, 10, 22))) if crown else None
        g = 9.81 * self.grav
        v = float(np.sqrt(2 * g * h * 1.15))
        self.ev.append(dict(t0=float(t0) + 0.03, pos=[float(pos[0]), float(pos[1]), 0.0], dir=[0.0, 0.0, 1.0], n=n,
                            speed=v, spread=0.0, size=size, ann=[rx * 0.62, ry * 0.62], elev=[38.0, 74.0]))
        ei = len(self.ev) - 1
        if ci is not None:                                               # 每根尖指在水冠升到七成高时甩出一颗大一点的水珠
            c = self.cr[ci]
            t_tip = c['t0'] + 0.27 * c['life']
            tips = self._crown_tips(ci, t_tip)
            if tips is not None and len(tips[0]):
                P0, O = tips
                rng = np.random.default_rng([self.seed, ci, 733])
                m = len(P0)
                vo = rng.uniform(1.0, 2.4, m) * np.sqrt(sc)
                vu = rng.uniform(0.6, 2.2, m) * np.sqrt(sc)
                V0 = O * vo[:, None] + np.array((0, 0, 1.0)) * vu[:, None]
                self.ev.append(dict(t0=t_tip, pos=[float(pos[0]), float(pos[1]), 0.0], dir=[0.0, 0.0, 1.0], n=m,
                                    speed=0.0, spread=0.0, size=size, p0s=P0.round(4).tolist(), v0s=V0.round(4).tolist()))
        if ring:
            rm = 0.5 * (rx + ry)
            self.ripple(t0, (pos[0], pos[1], 0.0), r_max=rm * 2.6 + 0.6, life=1.5, power=0.85, rings=3)
        return ci, ei

    def trail(self, t0, t1, path, rate=6.0, n=9, speed=3.4, spread=26.0, size=0.7, side=0.14, back=0.55):
        """一路踩水：从世界时间 t0 到 t1，每秒 rate 步，在 path(t) 的位置（左右脚交替偏开 side 米）踩起一小簇水，
        水往上、略往身后甩（back 越大越往后）。path(t) 返回 (x, y) 或 (x, y, z)，是奔跑者脚下的位置；
        跑得越快溅得越高。返回事件序号列表。"""
        self._open()
        out = []
        kk = 0
        while True:
            tk = t0 + kk / float(rate)
            if tk > t1 + 1e-9:
                break
            p = np.asarray(path(tk), np.float64)[:2]
            vel = (np.asarray(path(tk + 0.02), np.float64)[:2] - np.asarray(path(tk - 0.02), np.float64)[:2]) / 0.04
            sp = float(np.hypot(*vel))
            fw = vel / sp if sp > 1e-6 else np.array((1.0, 0.0))
            perp = np.array((-fw[1], fw[0]))
            q = p + perp * side * (1.0 if kk % 2 == 0 else -1.0)
            d = (-back * fw[0], -back * fw[1], 1.0)
            spd = speed * (0.75 + 0.25 * min(sp / 4.0, 1.6))
            out.append(self.emit(tk, (q[0], q[1], 0.0), d, n, spd, spread, size, ring=False))
            self.ripple(tk, (q[0], q[1], 0.0), r_max=0.45 + 0.18 * spd, life=0.75, power=0.45, rings=1)
            kk += 1
        return out

    # ------------------------------------------------------------ 水珠参数（只由种子和事件决定）
    def _drops(self, ei):
        if ei in self._cache:
            return self._cache[ei]
        e = self.ev[ei]
        n = e['n']
        rng = np.random.default_rng([self.seed, ei, 77])
        up = np.array((0.0, 0.0, 1.0))
        if e.get('p0s'):                                                 # 指尖甩出的水珠：起点和速度直接给
            p0 = np.asarray(e['p0s'], np.float64)
            v0s = np.asarray(e['v0s'], np.float64)
            dirs = G.norm(v0s)
            spd = np.linalg.norm(v0s, axis=1)
        elif e.get('ann'):                                               # 水冠外圈：沿一圈往外、往上甩
            rx, ry = e['ann']
            phi = rng.uniform(0, 2 * np.pi, n)
            out = np.stack([np.cos(phi), np.sin(phi), np.zeros(n)], 1)
            el = np.radians(rng.uniform(e['elev'][0], e['elev'][1], n))
            dirs = np.cos(el)[:, None] * out + np.sin(el)[:, None] * up
            spd = e['speed'] * rng.uniform(0.5, 1.0, n) ** 0.8
            p0 = np.asarray(e['pos'], np.float64)[None, :] + np.stack(
                [rx * np.cos(phi), ry * np.sin(phi), np.full(n, 0.03)], 1) * rng.uniform(0.85, 1.1, n)[:, None]
        else:
            d = np.asarray(e['dir'])
            Mf = G.frame((0, 0, 0), d)
            ex, ey = Mf[:3, 0], Mf[:3, 1]
            cmax = np.cos(np.radians(e['spread']))
            cz = rng.uniform(cmax, 1.0, n)
            sz = np.sqrt(np.clip(1 - cz * cz, 0, 1))
            phi = rng.uniform(0, 2 * np.pi, n)
            dirs = cz[:, None] * d + sz[:, None] * (np.cos(phi)[:, None] * ex + np.sin(phi)[:, None] * ey)
            spd = e['speed'] * rng.uniform(0.4, 1.1, n) ** 0.7
            p0 = np.asarray(e['pos'], np.float64) + np.c_[rng.normal(0, 0.14, (n, 2)) * e['size'], np.full(n, 0.02)]
        v0 = dirs * spd[:, None]
        r = e['size'] * np.where(rng.random(n) < 0.12, rng.uniform(0.055, 0.08, n), rng.uniform(0.02, 0.045, n))
        if e.get('p0s'):
            r = e['size'] * rng.uniform(0.045, 0.07, n)
        g = 9.81 * self.grav
        vz = v0[:, 2]
        tl = (vz + np.sqrt(np.maximum(vz * vz + 2 * g * p0[:, 2], 0))) / g
        out = dict(p0=p0, v0=v0, r=r, tl=tl, g=g)
        self._cache[ei] = out
        return out

    def _names(self):
        for ei, e in enumerate(self.ev):
            for j in range(e['n']):
                yield ei, j, 'spray.%d.%d' % (ei, j)

    # ------------------------------------------------------------ 水冠形状
    def _crown_shape(self, ci):
        key = ('crown', ci)
        if key in self._cache:
            return self._cache[key]
        c = self.cr[ci]
        rng = np.random.default_rng([self.seed, ci, 501])
        n = c['spikes']
        ph = rng.uniform(0, 1)
        hk = rng.uniform(0.45, 1.15, n)                                  # 每根尖指的高低
        wk = rng.uniform(0.6, 1.4, n)                                    # 每根尖指往外甩多少
        th = np.linspace(0, 2 * np.pi, CROWN_NS, endpoint=False)
        q = th * n / (2 * np.pi) + ph
        idx = np.floor(q).astype(np.int64) % n
        tri = 1 - np.abs(2 * (q - np.floor(q)) - 1)                     # 0 = 两指之间的凹口，1 = 指尖
        pk_ = tri ** 3.4                                                 # 指尖窄、凹口宽：读成一圈水墙上冒出的尖，不是一丛叶子
        rim = 0.74 + 0.5 * hk[idx] * pk_
        out = 0.42 * wk[idx] * pk_
        wav = 0.07 * np.sin(3 * th + rng.uniform(0, 6.28)) + 0.04 * np.sin(5 * th + rng.uniform(0, 6.28))
        sh = dict(th=th, rim=rim, out=out, wav=wav, idx=idx, tri=tri)
        self._cache[key] = sh
        return sh

    def _crown_tips(self, ci, t):
        """水冠在世界时间 t 时每根尖指的指尖位置和往外的方向（(n,3), (n,3)）；水冠不在时返回 None。"""
        V = self._crown_verts(ci, t)
        if V is None:
            return None
        sh = self._crown_shape(ci)
        top = V.reshape(CROWN_KR, CROWN_NS, 3)[-1].astype(np.float64)
        pts, outs = [], []
        c = self.cr[ci]
        for kk in range(c['spikes']):
            sel = np.nonzero(sh['idx'] == kk)[0]
            if len(sel) == 0:
                continue
            j = sel[np.argmax(sh['tri'][sel])]
            p = top[j]
            o = np.array((p[0] - c['pos'][0], p[1] - c['pos'][1], 0.0))
            pts.append(p)
            outs.append(G.norm(o))
        return np.array(pts), np.array(outs)

    def _crown_verts(self, ci, t):
        c = self.cr[ci]
        tau = t - c['t0']
        life = c['life']
        if tau <= 0 or tau >= life:
            return None
        u = tau / life
        a = 0.36
        hu = 1 - (1 - u / a) ** 2 if u < a else 1 - ((u - a) / (1 - a)) ** 1.6
        h = c['h'] * hu
        if h < 0.05:
            return None
        sh = self._crown_shape(ci)
        g = 0.55 + 0.5 * (1 - (1 - u) ** 2)                              # 底圈从 0.55 倍半径慢慢张到 1.05 倍
        s = np.linspace(0, 1, CROWN_KR)[:, None]
        z = -0.08 * (1 - s) + h * sh['rim'][None, :] * s
        fl = (0.32 + 0.45 * u) * h * s ** 1.6 + sh['out'][None, :] * h * s ** 3  # 越往上越往外翻，指尖甩得更开
        k = 1 + sh['wav'][None, :]
        x = c['pos'][0] + (c['rx'] * g * k + fl) * np.cos(sh['th'])[None, :]
        y = c['pos'][1] + (c['ry'] * g * k + fl) * np.sin(sh['th'])[None, :]
        return np.stack([x, y, np.broadcast_to(z, x.shape)], -1).reshape(-1, 3).astype(np.float32)

    # ------------------------------------------------------------ 三维
    def add_to(self, pk):
        ids.register(pk, SPRAY_STYLES)
        mesh = _drop_mesh()
        for ei, j, name in self._names():
            pk.add(name, mesh, id=ID_DROP, shadow=False, mesh_key='stage.drop')
        if self.cr:
            fc = _crown_faces()
            for ci in range(len(self.cr)):
                pk.add('spray.crown%d' % ci, G.mesh(np.zeros((CROWN_KR * CROWN_NS, 3)), fc, True), id=ID_CROWN,
                       shadow=False, dyn=True)
        self._added = True

    def place(self, pk, f, t=None, cam=None, near=0.45, near_fade=1.5):
        """第 f 帧，世界时间 t（秒）：摆水珠和水冠。还没溅起或已落水的不摆（=不可见）。
        cam 给相机位置时，离镜头 near_fade 米以内的水珠按距离渐渐缩小，到 near 米缩没（不会一颗糊满屏，也不会一刀切少一块）。"""
        t = f / FPS if t is None else float(t)
        self._t[int(f)] = t
        eye = None if cam is None else np.asarray(cam, np.float64)
        for ei, e in enumerate(self.ev):
            tau = t - e['t0']
            if tau < 0:
                continue
            dd = self._drops(ei)
            for j in np.nonzero(tau < dd['tl'])[0]:
                name = 'spray.%d.%d' % (ei, j)
                if not pk.has(name):
                    continue
                pos, vel = self._state(dd, j, tau)
                sc = 1.0
                if eye is not None:
                    dist = float(np.linalg.norm(pos - eye))
                    sc = float(_sstep((dist - near) / max(near_fade - near, 1e-3)))
                    if sc < 0.03:
                        continue
                sp = float(np.linalg.norm(vel))
                sz = 0.85 + min(0.2 * sp, 1.9)                           # 顺着速度拉长，定格时也看得出往哪飞
                sx = 1.0 / np.sqrt(sz)
                r = dd['r'][j] * sc
                M = G.frame(pos, vel if sp > 1e-3 else (0, 0, 1)) @ G.S((r * sx, r * sx, r * sz))
                pk.xf(f, name, M)
        for ci in range(len(self.cr)):
            name = 'spray.crown%d' % ci
            V = self._crown_verts(ci, t)
            if V is not None and pk.has(name):
                pk.dyn(f, name, V)

    @staticmethod
    def _state(dd, j, tau):
        """第 j 颗水珠在 tau 秒时的位置、速度。"""
        g = dd['g']
        pos = dd['p0'][j] + dd['v0'][j] * tau
        pos[2] -= 0.5 * g * tau * tau
        vel = dd['v0'][j] - np.array((0, 0, g * tau))
        return pos, vel

    # ------------------------------------------------------------ 二维
    def draw(self, cv, f, t=None):
        """画涟漪和落点的小水圈（只画在水面像素上）。"""
        t = self._t.get(int(f), f / FPS) if t is None else float(t)
        fm = floor_map(cv)
        if not fm['floor'].any():
            return
        k = cv.k
        for ri, rp in enumerate(self.rp):
            age = t - rp['t0']
            if not (0 <= age < rp['life']):
                continue
            u = age / rp['life']
            for q in range(rp['rings']):
                uq = u - q * 0.22
                if uq <= 0:
                    continue
                r = rp['r'] * float(G.ease_out(uq / (1 - q * 0.22), 2.4))
                a = rp['power'] * (1 - u) ** 1.2 * (0.6 if q else 1.0)
                _ring(cv, fm, rp['pos'][0], rp['pos'][1], r, (1.6 if q == 0 else 1.1) * k, a, gaps=2 + q,
                      seed=self.seed * 13 + ri * 5 + q)
        for ei, e in enumerate(self.ev):
            dd = self._drops(ei)
            ta = t - e['t0'] - dd['tl']
            live = np.nonzero((ta >= 0) & (ta < 0.45))[0]
            for j in live:
                u = ta[j] / 0.45
                land = dd['p0'][j] + dd['v0'][j] * dd['tl'][j]
                r = (0.12 + 2.4 * dd['r'][j]) * float(G.ease_out(u, 2.0))
                _ring(cv, fm, land[0], land[1], r, 1.1 * k, 0.65 * (1 - u), gaps=0)
