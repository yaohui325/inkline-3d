"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

召唤兽（三只蛋形机器人）与 Boss「AI 味」：造型 + 程序化动作。纯 numpy，不碰 Blender。

编号段 50–89（ids.py 分给本模块）：
  50–61  召唤兽：每只占 3 个号（身体 / 屏幕脸 / 手脚），最多 4 只同场；第几只按 add_to 的先后自动分
  62     召唤兽的发光件（两只眼、天线球）：glow=True，只进光层
  70–77  Boss：身体 / 头 / 空白脸 / 嘴里 / 角 / 文字行 / 背刺 / 关节

用法（镜头的 build 里）
  import mobs
  bots = [mobs.Bot('big', 0.95), mobs.Bot('mid', 0.80), mobs.Bot('small', 0.62)]
  boss = mobs.Boss()                       # 头在 x=12，头朝 −X，身体往 +X 排
  for b in bots: b.add_to(pk)
  boss.add_to(pk)
  for f in range(F):
      r = bots[0].place(pk, f, pos=(x, y, 0), yaw=0, action='run', t=f / 24)
      rb = boss.place(pk, f, t=f / 24, rise=1, n=4 + (f - 40) / 9, mouth=0, rear=0)
  返回的坐标是 numpy 数组；要传给 draw 就 .tolist() 放进 pk.extra。

造型
  召唤兽：米白蛋形身体（排线上墨）+ 正面一块黑屏脸（带唇边）+ 两只橙光眼 + 弹簧天线和发光球 + 黑色橡皮管短手短脚。
  Boss：深色身体（照参考帧 f_152s：黑底 + 一排排白色「文字行」），白色空白脸 + 锯齿裂嘴，两只往前弯的黑角；
        每节是一块上两角圆弧的「碑」，节距 3.2 米、节间只留 0.3 米缝，用几乎一样粗的黑鼓形关节连成一条；
        背上每节两根往后弯的尖刺；往尾巴越来越细，尾巴收成一个往上翘的尖。
        rear 让它像眼镜蛇一样立起来（头抬到 4.6 米、往前探，第一节在头后面斜竖成脖子），curl_y 让身子往一侧甩开。

坐标约定照 README：世界 Z 朝上、米；召唤兽局部 +X 正前、+Y 左手、脚底 z=0。
所有动作只由 (动作名, 动作自己的时间 t, 帧号 f) 决定，随机数全是固定种子：同一帧出两次一模一样。
唯一带记忆的是召唤兽天线的弹簧：它按 place 调过的历史帧算，镜头里照帧序逐帧调就行（build 本来就是这样）；
跨镜头接戏用 state() / set_state() 把上一镜的弹簧带过来。
"""
import zlib
import itertools
import numpy as np
from scipy.spatial import ConvexHull
import geom as G
import comp
import ids
import ink as _ink

FPS = 24.0
ACCENT = comp.ACCENT


# ================================================================ 和别的模块的接口（集中在这里，跟着改）

def _ink_has(fill):
    """ink.py 认不认这种 fill（新版在模块里声明 FILLS）。"""
    return fill in tuple(getattr(_ink, 'FILLS', ()))


# 深色物体的上墨方式：整体涂黑、只在受光处出白排线。ink 一直有 'black'；万一以后改名，退回 'tone'。
DARK = 'black' if _ink_has('black') else 'tone'
STONE = 'stone' if _ink_has('stone') else 'tone'     # 旧接口名，留给可能在用的地方（Boss 已经不用它）


# ================================================================ 编号与样式

BOT_BASE, BOT_MAX = 50, 4
ID_GLOW = 62
(ID_BOSS_BODY, ID_BOSS_HEAD, ID_BOSS_FACE, ID_BOSS_MAW,
 ID_BOSS_HORN, ID_BOSS_TEXT, ID_BOSS_FIN, ID_BOSS_JOINT) = range(70, 78)


def bot_ids(slot):
    """第 slot 只召唤兽的 (身体, 屏幕脸, 手脚) 三个编号。"""
    b = BOT_BASE + 3 * int(slot)
    return b, b + 1, b + 2


# 主光是定死的（分镜：从物体指向太阳 (-0.55,-0.6,0.58)，强度 0.9），Boss 身上能被照到的三个面受光很接近：
# 侧面（朝 −Y）0.54、顶面 0.52、正面（朝 −X）0.495，背光面 0。所以 Boss 的体积不靠这三个面拉开，
# 靠「深色身体 + 白描边 + 白色文字行 + 朝尾巴那一侧圆角的排线渐隐」：受光面只出稀疏的白排线，背光面全黑。
STYLES = {}
for _s in range(BOT_MAX):
    _b, _sc, _lm = bot_ids(_s)
    STYLES[_b] = dict(name='召唤兽%d·身体' % _s, fill='tone', hatch=40.0 + 14 * _s, t_lit=0.40, t_mid=0.21, t_dark=0.07)
    STYLES[_sc] = dict(name='召唤兽%d·屏幕脸' % _s, fill='black', t_lit=0.86, crease=0.0)   # 只有正对太阳的一角出一点白排线（玻璃反光）
    STYLES[_lm] = dict(name='召唤兽%d·手脚' % _s, fill='black', t_lit=0.70, crease=0.5)
STYLES[ID_GLOW] = dict(name='召唤兽·发光件', fill='none', outline=0.0, crease=0.0)
STYLES.update({
    ID_BOSS_BODY: dict(name='Boss·身体', fill=DARK, hatch=58.0, t_lit=0.66, t_mid=0.40, outline=1.25, crease=0.9),
    ID_BOSS_HEAD: dict(name='Boss·头', fill=DARK, hatch=64.0, t_lit=0.62, t_mid=0.36, outline=1.35, crease=1.0),
    ID_BOSS_FACE: dict(name='Boss·空白脸', fill='white', outline=1.2, crease=0.0),
    ID_BOSS_MAW: dict(name='Boss·嘴里', fill='black', t_lit=9.0, crease=0.0),
    ID_BOSS_HORN: dict(name='Boss·角', fill='black', hatch=20.0, t_lit=0.62, outline=1.25),
    ID_BOSS_TEXT: dict(name='Boss·文字行', fill='white', outline=0.5, crease=0.0),
    ID_BOSS_FIN: dict(name='Boss·背刺', fill='black', hatch=30.0, t_lit=0.70, outline=1.1),
    ID_BOSS_JOINT: dict(name='Boss·关节', fill='black', hatch=70.0, t_lit=0.95, outline=1.1),
})


def apply(pk):
    """把本模块全部样式登记进场景包（add_to 会自动调，单独用也行）。"""
    ids.register(pk, STYLES)


# ================================================================ 几何小工具

def _hull(points, smooth=False):
    """凸包 → 网格（三角面统一朝外）。"""
    P = np.asarray(points, np.float64)
    h = ConvexHull(P)
    F = h.simplices.copy()
    for i, (a, b, c) in enumerate(F):
        if np.cross(P[b] - P[a], P[c] - P[a]) @ h.equations[i][:3] < 0:
            F[i] = (a, c, b)
    used = np.unique(F)
    remap = np.full(len(P), -1)
    remap[used] = np.arange(len(used))
    return G.mesh(P[used], remap[F], smooth)


def bevel_box(sx, sy, sz, b, center=(0, 0, 0)):
    """倒角方块（硬边）：棱上一条 45 度斜面，上墨时出双线、受光时出一道亮边。尺寸是全长。"""
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    pts = []
    for ex, ey, ez in ((hx - b, hy - b, hz), (hx - b, hy, hz - b), (hx, hy - b, hz - b)):
        for s in itertools.product((-1, 1), repeat=3):
            pts.append((s[0] * ex, s[1] * ey, s[2] * ez))
    return _hull(np.asarray(pts) + np.asarray(center, np.float64))


def tablet(sx, sy, sz, r_top, b, n_arc=6):
    """石碑形的一块：侧面（XZ 截面）上两角是大圆角、下两角是直角，沿 Y 拉出厚度，侧面四周一圈窄倒角。硬边。"""
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    prof, nrm = [(-hx, -hz), (hx, -hz)], [(-0.7071, -0.7071), (0.7071, -0.7071)]
    for cx, a0, a1 in ((hx - r_top, 0.0, 90.0), (-hx + r_top, 90.0, 180.0)):
        for a in np.radians(np.linspace(a0, a1, n_arc)):
            prof.append((cx + r_top * np.cos(a), hz - r_top + r_top * np.sin(a)))
            nrm.append((np.cos(a), np.sin(a)))
    pts = []
    for (x, z), (nx, nz) in zip(prof, nrm):
        k = b * (1.4142 if abs(nx) > 0.6 and abs(nz) > 0.6 and z < 0 else 1.0)
        pts += [(x, hy - b, z), (x, -hy + b, z), (x - nx * k, hy, z - nz * k), (x - nx * k, -hy, z - nz * k)]
    return _hull(pts)


def _slab_y(ys, z_lo, z_hi, x0, x1):
    """沿 Y 单调的一块板（上下沿可以是锯齿），从 x0 拉到 x1，硬边。ys 递增，z_lo < z_hi 逐点给。"""
    ys = np.asarray(ys, np.float64)
    n = len(ys)
    zl = np.broadcast_to(np.asarray(z_lo, np.float64), (n,))
    zh = np.broadcast_to(np.asarray(z_hi, np.float64), (n,))
    v = []
    for x in (x0, x1):
        v += [(x, ys[i], zl[i]) for i in range(n)]
        v += [(x, ys[i], zh[i]) for i in range(n)]
    FL, FH, BL, BH = 0, n, 2 * n, 3 * n
    f = []

    def quad(a, b, c, d):
        f.extend([(a, b, c), (a, c, d)])
    for i in range(n - 1):
        quad(FL + i, FL + i + 1, FH + i + 1, FH + i)          # 前面
        quad(BL + i, BH + i, BH + i + 1, BL + i + 1)          # 后面
        quad(FL + i, BL + i, BL + i + 1, FL + i + 1)          # 下沿
        quad(FH + i, FH + i + 1, BH + i + 1, BH + i)          # 上沿
    quad(FL, FH, BH, BL)
    e = n - 1
    quad(FL + e, BL + e, BH + e, FH + e)
    return G.mesh(v, f, False)


def _bezier(pts, n):
    """任意阶贝塞尔取 n 个点。"""
    P = np.asarray(pts, np.float64)
    t = np.linspace(0, 1, n)[:, None]
    out = np.zeros((n, P.shape[1]))
    m = len(P) - 1
    from math import comb
    for i in range(m + 1):
        out += comb(m, i) * t ** i * (1 - t) ** (m - i) * P[i]
    return out


def _basis_x(x_dir, up=(0, 0, 1)):
    """局部 +X 朝 x_dir、+Z 尽量朝上的旋转（3x3）。"""
    x = G.norm(x_dir)
    y = np.cross(up, x)
    if np.linalg.norm(y) < 1e-6:
        y = np.array([0, 1.0, 0])
    y = G.norm(y)
    z = np.cross(x, y)
    return np.stack([x, y, z], axis=1)


def _M(R3=None, p=(0, 0, 0)):
    m = np.eye(4)
    if R3 is not None:
        m[:3, :3] = R3
    m[:3, 3] = p
    return m


def _smooth(t):
    return float(G.smooth(t))


def _ease_back(r, k=1.35):
    """先冲过头再落回（0→1）。"""
    r = float(np.clip(r, 0, 1)) - 1
    return 1 + (k + 1) * r ** 3 + k * r ** 2


def pop(u):
    """「啵」：0 → 过冲约 1.26 → 回落 0.94 → 1。"""
    u = float(np.clip(u, 0, 1))
    return 1 - np.exp(-4.2 * u) * np.cos(3.1 * np.pi * u)


def _wob(t, k, seed):
    """确定性的抖动（-1..1），给受击抖、蓄力抖用。"""
    return np.array([np.sin(t * 53.0 + 1.7 * k + seed), np.sin(t * 41.0 + 2.9 * k + seed * 1.3),
                     np.sin(t * 47.0 + 0.6 * k + seed * 0.7)])


# ================================================================ 召唤兽：造型（单位高度，place 时按 size 缩放）

EGG_ZB, EGG_ZT, EGG_R, EGG_P, EGG_E = 0.13, 0.845, 0.305, 2.25, 0.10   # 蛋：底、顶、半径、方圆度、下胖
CENTER = 0.48                                                            # 身体中心（翻滚绕这里转）
SCREEN_YC, SCREEN_ZC, SCREEN_A, SCREEN_B, SCREEN_P = 0.0, 0.598, 0.236, 0.156, 3.4
SCREEN_LIP = 0.018
EYE_Y, EYE_Z = 0.098, 0.608
ANT_BASE = np.array([-0.025, 0.0, 0.838])
ANT_DIR = G.norm(np.array([-0.26, 0.0, 1.0]))
ANT_LEN, BALL_R = 0.17, 0.046
HIP = np.array([0.0, 0.11, 0.21])
ANKLE = 0.046
FOOT_REST = np.array([0.025, 0.125, ANKLE])
SHOULDER = np.array([0.0, 0.245, 0.47])
HAND_REST = np.array([0.03, 0.385, 0.29])
LEG_LEN, ARM_LEN = 0.17, 0.25
LEG_R, ARM_R, HAND_R = (0.046, 0.04), (0.036, 0.032), 0.056
LIMB_N, LIMB_SEG = 7, 10
EYE_GLOW, BALL_GLOW = 2.6, 2.4    # 眼、天线球平时的发光强度（再高辉光会过曝成黄白，看不出柿子橙）
ATTACK_GLOW = 1.9                 # attack 顶出那一下眼睛最亮是平时的几倍（再高会糊成一团黄白）
SPRING_W, SPRING_Z, SPRING_WIN, SPRING_SUB = 2 * np.pi * 2.3, 0.17, 40, 3
# 站直时天线球顶的高度（单位高度）：size 指的就是它，place 时按 size / UNIT_H 缩放
UNIT_H = float(ANT_BASE[2] + ANT_DIR[2] * ANT_LEN + BALL_R)


def egg_r(z):
    """蛋在高度 z（单位高度）处的半径。"""
    z = np.asarray(z, np.float64)
    v = np.clip(2 * (z - EGG_ZB) / (EGG_ZT - EGG_ZB) - 1, -1, 1)
    return EGG_R * np.maximum(1 - np.abs(v) ** EGG_P, 0) ** (1 / EGG_P) * (1 - EGG_E * v)


R_LIE = float(egg_r(np.linspace(EGG_ZB, EGG_ZT, 400)).max())   # 躺在地上时身体中心离地多高（单位高度）


def _egg_surface(y, z, off=0.0):
    """蛋正面（+X 那面）上 (y, z) 处的点和法线，沿法线再推 off。"""
    r = float(egg_r(z))
    x = np.sqrt(max(r * r - y * y, 1e-8))
    dr = float(egg_r(z + 1e-4) - egg_r(z - 1e-4)) / 2e-4
    rho = np.hypot(x, y)
    n = G.norm(np.array([x / rho, y / rho, -dr]))
    return np.array([x, y, z]) + n * off, n


def _egg_samples():
    """蛋表面一圈圈的采样点（单位高度），防穿地用。"""
    zs = np.linspace(EGG_ZB, EGG_ZT, 15)
    th = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    pts = [(float(egg_r(z)) * np.cos(a), float(egg_r(z)) * np.sin(a), z) for z in zs for a in th]
    return np.array(pts + [(0, 0, EGG_ZB), (0, 0, EGG_ZT)])


_EGG_PTS = _egg_samples()


def _squircle(n, a, b, p, yc, zc, k=1.0):
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(th), np.sin(th)
    y = a * k * np.sign(c) * np.abs(c) ** (2 / p)
    z = b * k * np.sign(s) * np.abs(s) ** (2 / p)
    return np.stack([yc + y, zc + z], axis=1)


def _eye_frame(side):
    """眼睛在单位身体坐标里的矩阵：局部 x = 屏幕横向，y = 屏幕竖向，z = 屏幕法线。"""
    y = EYE_Y * (1 if side == 'l' else -1)
    p, n = _egg_surface(y, EYE_Z, SCREEN_LIP + 0.004)
    up = G.norm(np.array([0, 0, 1.0]) - n * n[2])
    hz = np.cross(up, n)
    return _M(np.stack([hz, up, n], axis=1), p)


_BOT_MESH = None


def _bot_meshes():
    global _BOT_MESH
    if _BOT_MESH is not None:
        return _BOT_MESH
    M = {}
    # 身体：旋转体蛋
    K = 30
    zs = EGG_ZB + (EGG_ZT - EGG_ZB) * (1 - np.cos(np.linspace(0, np.pi, K))) / 2
    prof = [(float(egg_r(z)), float(z)) for z in zs]
    prof[0], prof[-1] = (0.0, EGG_ZB), (0.0, EGG_ZT)
    M['body'] = G.lathe(prof, seg=44, smooth=True)
    # 屏幕脸：贴着蛋面的圆角方块，外沿一圈埋进身体、一圈翘出来成唇边，中间微微鼓
    NS = 56
    rings = []
    for k, off in ((1.0, -0.012), (1.0, SCREEN_LIP), (0.94, SCREEN_LIP + 0.003), (0.75, SCREEN_LIP + 0.005),
                   (0.5, SCREEN_LIP + 0.006), (0.25, SCREEN_LIP + 0.0065)):
        ol = _squircle(NS, SCREEN_A, SCREEN_B, SCREEN_P, SCREEN_YC, SCREEN_ZC, k)
        rings.append([_egg_surface(y, z, off)[0] for y, z in ol])
    v, f = G._rings_to_mesh(np.array(rings), cap_start=False, cap_end=True)
    M['screen'] = G.mesh(v, f, True)
    M['eye'] = G.sphere(1.0, 18, 10)
    th = np.radians(np.linspace(18, 162, 9))                       # 开心眼：倒 U 弧（^ ^）
    arc = np.stack([0.048 * np.cos(th), 0.042 * np.sin(th) - 0.018, np.zeros_like(th)], axis=1)
    M['joy'] = G.tube(arc, 0.0135, seg=8)
    M['ball'] = G.sphere(BALL_R, 16, 8)
    M['hand'] = G.sphere(HAND_R, 14, 7)
    M['foot'] = G.moved(G.sphere(1.0, 16, 8), G.T((0.03, 0, 0)) @ G.S((0.088, 0.064, ANKLE)))
    line = np.stack([np.zeros(LIMB_N), np.zeros(LIMB_N), np.linspace(0, 1, LIMB_N)], axis=1)
    M['limb'] = G.tube(line, 0.03, seg=LIMB_SEG)
    M['stalk'] = G.tube(line[:6], 0.01, seg=8)
    _BOT_MESH = M
    return M


_EYE_F = {'l': _eye_frame('l'), 'r': _eye_frame('r')}


def _limb_pts(p0, p1, L, bend, n=LIMB_N):
    """橡皮管手脚：两端 p0→p1，总长 L；比 L 短时朝 bend 方向弯出关节，比 L 长就直接拉长。"""
    p0, p1 = np.asarray(p0, np.float64), np.asarray(p1, np.float64)
    d = p1 - p0
    dl = np.linalg.norm(d)
    u = d / max(dl, 1e-9)
    b = np.asarray(bend, np.float64)
    b = b - u * (b @ u)
    b = G.norm(b) if np.linalg.norm(b) > 1e-6 else np.array([1.0, 0, 0])
    h = np.sqrt(max((L / 2) ** 2 - (dl / 2) ** 2, 0.0))
    mid = (p0 + p1) / 2 + b * h
    ctrl = 2 * mid - (p0 + p1) / 2
    return _bezier([p0, ctrl, p1], n)


def _tube_v(pts, r0, r1, seg):
    return G.tube(pts, np.linspace(r0, r1, len(pts)), seg=seg)['v']


# ================================================================ 召唤兽：动作（几行数字）

ACTIONS = ('idle', 'run', 'dash', 'duck', 'leap', 'attack', 'tumble', 'down', 'getup', 'cheer')


def _rest():
    fl, fr = FOOT_REST.copy(), FOOT_REST * (1, -1, 1)
    return dict(lift=0.0, fwd=0.0, side=0.0, lean=0.0, roll=0.0, turn=0.0, sq=1.0, sqf=1.0, spin=0.0,
                plant=1.0, fg_l=fl, fg_r=fr, fb_l=fl.copy(), fb_r=fr.copy(),
                h_l=HAND_REST.copy(), h_r=HAND_REST * (1, -1, 1),
                eye=1.0, line=0.0, happy=0.0, glow=EYE_GLOW, ball=BALL_GLOW, ant=0.0, blink=0.0, toss=0.0)


LEAP_PRE = 0.14          # leap 起跳前蓄力多久（秒）
GETUP_DUR = 0.85         # getup 默认多少秒爬起来
# 掀飞落地的物理：反弹系数、每次碰地水平速度和自转剩几成、贴地滑行的减速度（米/秒²）、自转衰减（每秒）
BOUNCE_E, BOUNCE_F, BOUNCE_W, SLIDE_DECEL, SPIN_DECAY = 0.40, 0.55, 0.45, 7.5, 7.0
# 躺倒（down）时手脚的位置（单位身体坐标，躺之前的；身体绕中心往后转 90 度后，脚翘向前上方、手往两边摊开）
DOWN_FB = np.array([0.20, 0.15, 0.10])
DOWN_H = np.array([0.12, 0.43, 0.40])


def leap_progress(t, dur=0.75):
    """leap 动作在时间 t 时水平方向走完了几成（0..1）：蓄力时 0，腾空时匀速走，落地后 1。
    自己挪 pos 时用：x = x0 + 距离 × leap_progress(t)，动作里就别再给 dist。"""
    return float(np.clip((float(t) - LEAP_PRE) / max(dur - LEAP_PRE, 0.2), 0, 1))


def _mirror(v):
    return np.asarray(v, np.float64) * (1, -1, 1)


def _blend(items):
    """[(姿势, 权重), ...] → 一个姿势：数字和向量按权重混。"""
    ws = np.array([max(float(w), 0.0) for _, w in items])
    ws = ws / max(ws.sum(), 1e-9)
    out = {}
    for k in items[0][0]:
        out[k] = sum(p[k] * w for (p, _), w in zip(items, ws))
    return out


class _TumbleTrack:
    """被掀飞的一整段：抛物线 → 碰地弹 1–2 下 → 贴地滑、自转变慢 → 停成仰面躺倒（自转总角度凑成 90° + 360°×整数）。
    按 240 Hz 一次算完存起来，之后按时间插值：同样的参数结果永远一样，和调用顺序无关。"""

    def __init__(self, vel, g, spin, r, c0, dt=1.0 / 240):
        v = np.asarray(vel, np.float64).copy()
        p = np.zeros(3)
        w, th = float(spin), 0.0
        T, P, TH = [0.0], [p.copy()], [0.0]
        self.bounces, self.landed, self.rest = [], None, None
        mode, nb = 'air', 0
        for i in range(1, int(9.0 / dt)):
            t = i * dt
            if mode == 'air':
                v[2] -= g * dt
                p = p + v * dt
                th += w * dt
                if c0 + p[2] < r and v[2] < 0:                  # 碰地：弹起、水平变慢、自转变慢
                    p[2] = r - c0
                    self.landed = t if self.landed is None else self.landed
                    self.bounces.append(t)
                    nb += 1
                    vz = -v[2] * BOUNCE_E
                    v[:2] *= BOUNCE_F
                    w *= BOUNCE_W
                    if vz < 1.1 or nb >= 3:
                        v[2] = 0.0
                        mode = 'slide'
                    else:
                        v[2] = vz
            else:                                               # 贴地滑：摩擦减速、自转按指数变慢
                sp = float(np.hypot(v[0], v[1]))
                if sp > 0:
                    v[:2] *= max(sp - SLIDE_DECEL * dt, 0.0) / sp
                p = p + np.array([v[0], v[1], 0.0]) * dt
                w *= np.exp(-SPIN_DECAY * dt)
                th += w * dt
                if self.rest is None and sp < 0.02 and abs(w) < 6.0:
                    self.rest = t
            T.append(t)
            P.append(p.copy())
            TH.append(th)
            if self.rest is not None and t > self.rest + 0.05:
                break
        self.T, self.P, TH = np.array(T), np.array(P), np.array(TH)
        if self.landed is not None:                             # 停下时正好仰面躺平：落地到停下之间把角度慢慢凑过去
            end = TH[-1]
            target = 90.0 + 360.0 * np.round((end - 90.0) / 360.0)
            t1 = self.rest if self.rest is not None else self.T[-1]
            u = np.clip((self.T - self.landed) / max(t1 - self.landed, 1e-3), 0, 1)
            TH = TH + (target - end) * u * u * (3 - 2 * u)
        self.TH = TH
        self.end = self.T[-1]

    def at(self, t):
        t = float(np.clip(t, 0.0, self.end))
        off = np.array([np.interp(t, self.T, self.P[:, i]) for i in range(3)])
        return off, float(np.interp(t, self.T, self.TH))

    def grounded(self, t):
        """0..1：已经贴地（最后一次碰地之后）多少。"""
        if self.landed is None or t < self.bounces[-1]:
            return 0.0
        return float(np.clip((t - self.bounces[-1]) / 0.25, 0, 1))


class Bot:
    """蛋形机器人召唤兽。size = 全高（米，站直时天线球顶的高度）：大 0.95 / 中 0.80 / 小 0.62。"""

    SIZES = dict(big=0.95, mid=0.80, small=0.62)

    def __init__(self, name, size=0.80, slot=None):
        self.name = str(name)
        self.H = float(self.SIZES.get(size, size)) if isinstance(size, str) else float(size)
        self.k = self.H / UNIT_H              # 单位高度 → 米
        self.slot = slot
        self.key = 'mob.' + self.name
        self._seed = (zlib.crc32(self.name.encode('utf-8')) % 1000) / 1000.0 * 6.283
        self._hist = {}           # 帧 → 天线静止时梢该在的世界位置（弹簧的历史）
        self._tip_local = None    # 天线梢相对身体的方向（定格时沿用）
        self._eye_last = None
        self._tracks = {}

    # ---- 登记
    def add_to(self, pk):
        apply(pk)
        used = getattr(pk, '_mobs_bot_slots', set())
        if self.slot is None:
            self.slot = min(set(range(BOT_MAX)) - used)
        assert self.slot not in used and self.slot < BOT_MAX, '召唤兽编号槽位冲突'
        used.add(self.slot)
        pk._mobs_bot_slots = used
        idb, idsc, idl = bot_ids(self.slot)
        M, k = _bot_meshes(), self.key
        pk.add(k + '.body', M['body'], id=idb, mesh_key='mob.bot.body')
        pk.add(k + '.screen', M['screen'], id=idsc, mesh_key='mob.bot.screen')
        for s in 'lr':
            pk.add(k + '.eye_' + s, M['eye'], id=ID_GLOW, glow=True, mesh_key='mob.bot.eye')
            pk.add(k + '.joy_' + s, M['joy'], id=ID_GLOW, glow=True, mesh_key='mob.bot.joy')
            pk.add(k + '.foot_' + s, M['foot'], id=idl, mesh_key='mob.bot.foot')
            pk.add(k + '.hand_' + s, M['hand'], id=idl, mesh_key='mob.bot.hand')
            pk.add(k + '.leg_' + s, M['limb'], id=idl, dyn=True)
            pk.add(k + '.arm_' + s, M['limb'], id=idl, dyn=True)
        pk.add(k + '.stalk', M['stalk'], id=idb, dyn=True)
        pk.add(k + '.ball', M['ball'], id=ID_GLOW, glow=True, mesh_key='mob.bot.ball')
        return self

    # ---- 跨镜头接戏：天线弹簧、眼型
    def state(self):
        """当前（最后摆过那一帧）的天线弹簧历史和眼型，能存进 JSON。下一镜用 set_state 接上。"""
        if not self._hist:
            return dict(hist=[], tip=None, eye=None)
        last = max(self._hist)
        hist = [[k - last] + [float(x) for x in self._hist[k]] for k in sorted(self._hist) if k > last - SPRING_WIN - 1]
        tip = None if self._tip_local is None else [float(x) for x in self._tip_local]
        eye = None if self._eye_last is None else [self._eye_last[0], float(self._eye_last[1]), float(self._eye_last[2])]
        return dict(hist=hist, tip=tip, eye=eye)

    def set_state(self, st, f0=0):
        """把上一镜 state() 存下的弹簧接到本镜：本镜第 f0 帧紧跟在上一镜最后一帧之后。
        在本镜第一次 place 之前调。之后照常逐帧 place（第 f0 帧就 frozen=True 也能和上一镜的定格对上）。"""
        for row in st.get('hist', []):
            self._hist[int(f0) - 1 + int(row[0])] = np.asarray(row[1:4], np.float64)
        if st.get('tip') is not None:
            self._tip_local = np.asarray(st['tip'], np.float64)
        if st.get('eye') is not None:
            e = st['eye']
            self._eye_last = (str(e[0]), float(e[1]), float(e[2]))
        return self

    def _track(self, o, z0):
        vel = np.asarray(o['vel'], np.float64)
        g = float(o.get('g', 9.8))
        spin = float(o.get('spin', 720.0))
        key = (tuple(np.round(vel, 6)), round(g, 6), round(spin, 6), round(float(z0), 6))
        if key not in self._tracks:
            self._tracks[key] = _TumbleTrack(vel, g, spin, R_LIE * self.k, float(z0) + CENTER * self.k)
        return self._tracks[key]

    def tumble_info(self, vel, g=9.8, spin=720.0, z0=0.0):
        """被掀飞（tumble 给了 vel）这一段的关键时刻（tumble 自己的时间，秒）：
        dict(landed 第一次碰地, bounces 每次碰地, rest 停下（之后接 'down'）, offset 停下时脚下点相对 pos 挪了多少（米）)。"""
        tr = self._track(dict(vel=vel, g=g, spin=spin), z0)
        off, _ = tr.at(tr.end)
        return dict(landed=tr.landed, bounces=list(tr.bounces), rest=tr.rest if tr.rest is not None else tr.end,
                    offset=np.array([off[0], off[1], 0.0]))

    # ---- 一个动作在时间 t 的姿势（单位：身体高度、度、秒）
    def pose(self, action, t, **o):
        t = float(t)
        p = _rest()
        k = self.k
        if action in ('idle', 'stand'):
            b = np.sin(2 * np.pi * t / 1.7 + self._seed)
            p.update(sq=1 + 0.03 * b, lean=2.5 * np.sin(2 * np.pi * t / 3.3 + self._seed * 0.7), blink=1.0)
            p['h_l'] = HAND_REST + (0, 0, 0.012 * b)
            p['h_r'] = _mirror(p['h_l'])
        elif action == 'run':
            ph = 2 * np.pi * o.get('cadence', 3.6) * t + self._seed
            s, c = np.sin(ph), np.cos(ph)
            st = o.get('stride', 0.13)
            p.update(lift=0.05 * abs(s), sq=0.93 + 0.11 * abs(s), lean=15 + 3 * np.sin(2 * ph), roll=4.5 * s,
                     blink=1.0, ant=10.0)
            p['fg_l'] = np.array([0.04 + st * c, 0.125, ANKLE + 0.09 * max(0.0, -s)])
            p['fg_r'] = np.array([0.04 - st * c, -0.125, ANKLE + 0.09 * max(0.0, s)])
            p['h_l'] = np.array([0.04 - 0.13 * c, 0.36, 0.33 + 0.03 * abs(c)])
            p['h_r'] = np.array([0.04 + 0.13 * c, -0.36, 0.33 + 0.03 * abs(c)])
        elif action == 'dash':
            w = 2 * np.pi * 7.0 * t + self._seed
            p.update(lift=0.11 + 0.012 * np.sin(w), lean=38.0, sq=0.92, sqf=1.14, plant=0.0, glow=EYE_GLOW * 1.3, ant=50.0)
            p['fb_l'] = np.array([-0.17 + 0.035 * np.sin(w), 0.10, 0.11 + 0.025 * np.cos(w)])
            p['fb_r'] = np.array([-0.17 - 0.035 * np.sin(w), -0.10, 0.11 - 0.025 * np.cos(w)])
            p['h_l'] = np.array([-0.30, 0.31, 0.40 + 0.02 * np.sin(w + 1)])
            p['h_r'] = np.array([-0.30, -0.31, 0.40 - 0.02 * np.sin(w + 1)])
        elif action == 'duck':
            ph = 2 * np.pi * o.get('cadence', 3.0) * t + self._seed
            s, c = np.sin(ph), np.cos(ph)
            p.update(sq=0.68 + 0.02 * np.sin(2 * ph), lean=22.0, roll=5.0 * s, ant=55.0, lift=0.01 * abs(s))
            p['fg_l'] = np.array([0.04 + 0.07 * c, 0.17, ANKLE + 0.05 * max(0.0, -s)])
            p['fg_r'] = np.array([0.04 - 0.07 * c, -0.17, ANKLE + 0.05 * max(0.0, s)])
            p['h_l'] = np.array([0.20, 0.36, 0.20 + 0.02 * s])
            p['h_r'] = np.array([0.20, -0.36, 0.20 - 0.02 * s])
        elif action == 'leap':
            dur = o.get('dur', 0.75)
            h = o.get('height', 0.6 * self.H) / k
            pre = LEAP_PRE
            air = max(dur - pre, 0.2)
            if t < pre:                                         # 蓄：压扁、往前俯
                u = _smooth(t / pre)
                p.update(sq=1 - 0.28 * u, lean=6 + 12 * u, ant=-10 * u)
                p['h_l'] = np.array([-0.12, 0.37, 0.30])
                p['h_r'] = _mirror(p['h_l'])
                prog = 0.0
            elif t < pre + air:                                 # 腾空：拉长 → 扑出去（身子放平、手往前够）
                u = (t - pre) / air
                p.update(lift=4 * h * u * (1 - u), sq=1 + 0.26 * (1 - u) ** 2 - 0.06 * u ** 3, sqf=1.06,
                         lean=18 + 42 * np.sin(np.pi * min(u * 1.15, 1.0)), plant=0.0, glow=EYE_GLOW * 1.25, ant=35 * (1 - u))
                p['fb_l'] = np.array([-0.11, 0.11, 0.08])
                p['fb_r'] = _mirror(p['fb_l'])
                p['h_l'] = np.array([0.30, 0.27, 0.62])
                p['h_r'] = _mirror(p['h_l'])
                prog = u
            else:                                               # 落地：压扁回弹
                u = t - pre - air
                p.update(sq=1 - 0.30 * np.exp(-9 * u) * np.cos(2 * np.pi * 3.2 * u), lean=14 * np.exp(-5 * u),
                         ant=-30 * np.exp(-6 * u))
                p['h_l'] = HAND_REST + np.array([0.08, 0.02, 0.05]) * np.exp(-6 * u)
                p['h_r'] = _mirror(p['h_l'])
                prog = 1.0
            p['fwd'] = o.get('dist', 0.0) / k * prog
        elif action == 'attack':
            ch = o.get('charge', 0.5)
            pk_ = ATTACK_GLOW
            if t < ch:                                          # 蓄力：后仰、压扁、发抖、眼睛越来越亮
                e = float(G.ease_in(t / ch, 2.0))
                p.update(lean=-13 * e, sq=1 - 0.17 * e, fwd=0.014 * e * np.sin(2 * np.pi * 26 * t),
                         side=0.010 * e * np.sin(2 * np.pi * 21 * t + 1), glow=EYE_GLOW * (1 + (pk_ - 1.25) * e),
                         ball=BALL_GLOW * (1 + 0.6 * e), ant=-15 * e)
                p['h_l'] = np.array([-0.15, 0.34, 0.40])
                p['h_r'] = _mirror(p['h_l'])
                p['fg_r'] = np.array([-0.09, -0.135, ANKLE])
            elif t < ch + 0.10:                                 # 往前顶：一下冲出去、拉长、眼睛最亮
                e = float(G.ease_out((t - ch) / 0.10, 3.0))
                p.update(fwd=0.36 * e, lean=-13 + 44 * e, sqf=1 + 0.26 * e, sq=0.83 + 0.07 * e, glow=EYE_GLOW * pk_,
                         ball=BALL_GLOW * 1.7, ant=-15 + 60 * e)
                p['h_l'] = np.array([0.32, 0.23, 0.48])
                p['h_r'] = _mirror(p['h_l'])
                p['fg_l'] = np.array([0.03 + 0.22 * e, 0.125, ANKLE])
                p['fg_r'] = np.array([-0.09, -0.135, ANKLE])
            else:                                               # 收：退回一点，弹两下
                u = (t - ch - 0.10) / 0.45
                e = _smooth(u)
                wob = np.exp(-6 * u) * np.sin(2 * np.pi * 2.6 * u)
                p.update(fwd=0.36 - 0.16 * e, lean=31 * (1 - e) + 3 * e, sqf=1.26 - 0.26 * e + 0.05 * wob,
                         sq=0.9 + 0.1 * e, glow=EYE_GLOW * (pk_ * (1 - e) + 1.1 * e), ball=BALL_GLOW * (1.7 * (1 - e) + e),
                         ant=45 * (1 - e))
                p['h_l'] = np.array([0.32, 0.23, 0.48]) * (1 - e) + HAND_REST * e
                p['h_r'] = _mirror(p['h_l'])
                p['fg_l'] = np.array([0.25, 0.125, ANKLE]) * (1 - e) + FOOT_REST * e
                p['fg_r'] = np.array([-0.09, -0.135, ANKLE]) * (1 - e) + _mirror(FOOT_REST) * e
        elif action == 'tumble':
            w = 2 * np.pi * 5.0 * t + self._seed
            p.update(spin=o.get('spin', 720.0) * t, sq=1 + 0.08 * np.sin(2 * np.pi * 3.3 * t), plant=0.0,
                     line=1.0, glow=EYE_GLOW * 0.75, ant=30 * np.sin(w * 0.8), toss=1.0)
            fl_l = np.array([0.06 * np.sin(w), 0.19, 0.06 + 0.05 * np.cos(w)])
            hl = np.array([0.08 * np.sin(w * 1.3 + 1), 0.45, 0.62 + 0.06 * np.cos(w * 1.3)])
            gnd = 0.0
            if o.get('vel') is not None:                        # 走物理：落地弹两下、滑停、躺平，手脚收成 down 的样子
                tr = self._track(o, o.get('_z0', 0.0))
                _, th = tr.at(t)
                gnd = tr.grounded(t)
                sq = 1 + 0.08 * np.sin(2 * np.pi * 3.3 * t) * (1 - gnd)
                for tb in tr.bounces:                           # 每次碰地压扁一下再弹回
                    if t >= tb:
                        sq -= 0.22 * np.exp(-13 * (t - tb)) * np.cos(2 * np.pi * 4.5 * (t - tb))
                # 高度全由轨迹管（停下时身体中心正好在 R_LIE 高），这里不再加 lift
                p.update(spin=th, sq=sq, ant=30 * np.sin(w * 0.8) * (1 - gnd) - 35 * gnd)
            fl_r = np.array([-0.06 * np.sin(w), -0.19, 0.06 - 0.05 * np.cos(w)])
            p['fb_l'] = fl_l * (1 - gnd) + DOWN_FB * gnd
            p['fb_r'] = fl_r * (1 - gnd) + _mirror(DOWN_FB) * gnd
            p['h_l'] = hl * (1 - gnd) + DOWN_H * gnd
            hr = np.array([-0.08 * np.sin(w * 1.3 + 1), -0.45, 0.62 - 0.06 * np.cos(w * 1.3)])
            p['h_r'] = hr * (1 - gnd) + _mirror(DOWN_H) * gnd
        elif action == 'down':                                  # 仰面躺倒、晕：横线眼、眼光暗、手脚抽两下
            w = 2 * np.pi * 1.4 * t + self._seed
            tw = np.exp(-1.2 * t)                               # 刚躺下时抽得多，慢慢不动
            p.update(spin=90.0, lift=R_LIE - CENTER, plant=0.0, line=1.0, glow=EYE_GLOW * 0.55, ball=BALL_GLOW * 0.6,
                     sq=1 + 0.015 * np.sin(2 * np.pi * t / 1.6), ant=-35 + 6 * np.sin(w) * tw)
            p['fb_l'] = DOWN_FB + np.array([0.0, 0.0, 0.035 * np.sin(2.3 * w) * tw])
            p['fb_r'] = _mirror(DOWN_FB) + np.array([0.0, 0.0, 0.035 * np.sin(2.3 * w + 2.0) * tw])
            p['h_l'] = DOWN_H + np.array([0.0, 0.0, 0.03 * np.sin(1.7 * w + 1) * tw])
            p['h_r'] = _mirror(DOWN_H) + np.array([0.0, 0.0, 0.03 * np.sin(1.7 * w + 2.5) * tw])
        elif action == 'getup':                                 # 从 down 爬起来：撑地 → 翻身蹦起 → 落地压扁、甩甩头
            dur = o.get('dur', GETUP_DUR)
            u = t / max(dur, 0.2)
            lie = R_LIE - CENTER
            push = np.array([-0.10, 0.36, 0.45])
            if u < 0.3:
                e = _smooth(u / 0.3)
                p.update(spin=90.0 - 6 * e, lift=lie, plant=0.0, line=1.0, glow=EYE_GLOW * (0.55 + 0.2 * e), ant=-35 + 10 * e)
                p['h_l'] = DOWN_H * (1 - e) + push * e
                p['fb_l'] = DOWN_FB + np.array([0.04, 0.0, -0.06]) * e
            elif u < 0.62:
                e = float(G.ease_out((u - 0.3) / 0.32, 2.2))
                p.update(spin=84.0 * (1 - e) - 10 * np.sin(np.pi * e), lift=lie * (1 - e) + 0.12 * np.sin(np.pi * e),
                         plant=_smooth((e - 0.75) / 0.25), line=1.0 if e < 0.5 else 0.0, eye=1 - 0.85 * np.sin(np.pi * e),
                         sq=1 + 0.12 * np.sin(np.pi * e), glow=EYE_GLOW * (0.75 + 0.25 * e), ant=-25 + 45 * e)
                p['h_l'] = push * (1 - e) + np.array([0.02, 0.40, 0.36]) * e
                p['fb_l'] = (DOWN_FB + np.array([0.04, 0.0, -0.06])) * (1 - e) + FOOT_REST * e
            else:
                v = (u - 0.62) / 0.38 * dur
                p.update(sq=1 - 0.18 * np.exp(-8 * v) * np.cos(2 * np.pi * 2.6 * v), roll=12 * np.exp(-4 * v) * np.sin(2 * np.pi * 3.0 * v),
                         ant=20 * np.exp(-5 * v) * np.cos(2 * np.pi * 2 * v), blink=1.0)
                p['h_l'] = HAND_REST + np.array([0.0, 0.03, 0.06]) * np.exp(-5 * v)
                p['fb_l'] = FOOT_REST.copy()
            p['h_r'] = _mirror(p['h_l'])
            p['fb_r'] = _mirror(p['fb_l'])
        elif action == 'cheer':
            per = o.get('period', 0.52)
            hh = o.get('height', 0.24 * self.H) / k
            u = (t % per) / per
            if u < 0.24:                                        # 着地：压扁
                kk = u / 0.24
                p.update(sq=1 - 0.22 * np.sin(np.pi * kk))
            else:                                               # 蹦起来：拉长
                v = (u - 0.24) / 0.76
                p.update(lift=4 * hh * v * (1 - v), sq=1 + 0.14 * (1 - v) ** 2 - 0.04 * v)
            p['plant'] = 1 - _smooth(p['lift'] / 0.035)
            p.update(lean=-5.0, happy=1.0, glow=EYE_GLOW * 1.3, ball=BALL_GLOW * 1.3)
            wv = np.sin(2 * np.pi * 4.0 * t)
            p['h_l'] = np.array([0.06, 0.37, 0.74 + 0.04 * wv])
            p['h_r'] = np.array([0.06, -0.37, 0.74 - 0.04 * wv])
            p['fb_l'] = np.array([0.0, 0.12, 0.05])
            p['fb_r'] = _mirror(p['fb_l'])
        else:
            raise ValueError('没有这个动作：%s（有 %s）' % (action, ' / '.join(ACTIONS)))
        return p

    def footfalls(self, action, t0, t1, **o):
        """[t0, t1) 这段动作时间里每一次「脚踩下去」的时刻：[(t, 'l'|'r'|'both'), ...]（动作自己的时间，秒）。
        run / duck 按步频算左右脚；leap 是落地那一下；cheer 是每次蹦完落地；别的动作没有。踩水花就在这些时刻、
        在 place 返回的 foot_l / foot_r 那一点出（两只都踩用 feet）。"""
        out = []
        if action in ('run', 'duck'):
            cad = o.get('cadence', 3.6 if action == 'run' else 3.0)
            for side, ph0 in (('l', 0.0), ('r', np.pi)):
                n0 = int(np.floor((2 * np.pi * cad * t0 + self._seed - ph0) / (2 * np.pi))) - 1
                for n in range(n0, n0 + int(np.ceil((t1 - t0) * cad)) + 3):
                    tt = (ph0 + 2 * np.pi * n - self._seed) / (2 * np.pi * cad)
                    if t0 <= tt < t1:
                        out.append((float(tt), side))
        elif action == 'leap':
            tt = LEAP_PRE + max(o.get('dur', 0.75) - LEAP_PRE, 0.2)
            if t0 <= tt < t1:
                out.append((float(tt), 'both'))
        elif action == 'cheer':
            per = o.get('period', 0.52)
            for n in range(int(np.floor(t0 / per)), int(np.ceil(t1 / per)) + 1):
                if t0 <= n * per < t1:
                    out.append((float(n * per), 'both'))
        return sorted(out)

    def _blink(self, f):
        """自动眨眼：约 2.9 秒一次，0.15 秒，每只错开。返回闭眼程度 0..1。"""
        per, dur = 2.9, 0.15
        u = ((f / getattr(self, 'spring_fps', FPS) + self._seed * 0.46) % per) / dur
        return float(np.sin(np.pi * u)) if u < 1 else 0.0

    def _spring(self, f):
        """天线梢：被弹簧拴在「静止时该在的位置」上，按最近 SPRING_WIN 帧的历史积分（不靠调用顺序之外的状态）。"""
        ks = [k for k in self._hist if f - SPRING_WIN <= k <= f]
        k0 = min(ks)
        Tg, last = [], self._hist[k0]
        for k in range(k0, f + 1):
            last = self._hist.get(k, last)
            Tg.append(last)
        Tg = np.array(Tg)
        if len(Tg) < 2:
            return Tg[-1]
        p = Tg[0].copy()
        fps = getattr(self, 'spring_fps', FPS)        # （12-03 播放速度）每个场景包帧走多少秒 = 1 / fps；默认 24 和以前一样
        v = (Tg[1] - Tg[0]) * fps
        h = 1.0 / (fps * SPRING_SUB)
        w, z = SPRING_W, SPRING_Z
        for i in range(1, len(Tg)):
            tv = (Tg[i] - Tg[i - 1]) * fps
            for s in range(SPRING_SUB):
                tp = Tg[i - 1] + (Tg[i] - Tg[i - 1]) * ((s + 1) / SPRING_SUB)
                v = v + (w * w * (tp - p) + 2 * z * w * (tv - v)) * h
                p = p + v * h
        return p

    # ---- 摆到某一帧
    def place(self, pk, f, pos=(0, 0, 0), yaw=0.0, action='idle', t=0.0, frozen=False, **opt):
        """摆这一帧。action：动作名（见 ACTIONS），或 [(动作名, t, 权重), ...] 混合几个动作（切换动作时用来过渡）。
        t：这个动作自己的时间（秒），定格镜头传固定的 t。frozen=True：连天线弹簧和眨眼也冻住（「全世界定住」用）。
        opt（都可不给）：
          eye='dot'|'line'|'happy' 强制眼型；blink=0..1 强制闭眼程度；glow=倍数（眼和天线球一起乘）；
          spring=False 天线不走弹簧（不按帧序调 place 时用，天线直接停在静止方向）；ground 地面高度（默认 0，身体不会穿过它）
          run/duck: cadence 步频（次/秒，默认 3.6 / 3.0）、stride 步幅（身高倍数，默认 0.13）
          leap: dur 全程秒（默认 0.75）、height 跳多高（米，默认 0.6×身高）、dist 往前扑多远（米，默认 0 = 位移由你给 pos）
          attack: charge 蓄力秒数（默认 0.5；之后 0.1 秒顶出去，再 0.45 秒收回）
          tumble: spin 角速度（度/秒，默认 720）、axis 世界里的旋转轴（默认身体的 −Y，往后翻）、
                  vel 初速度（世界，米/秒）：给了就走物理——抛物线、碰地弹 1–2 下、贴地滑停、最后仰面躺平；g 重力（默认 9.8）
          down / getup: 也认 axis（和前面 tumble 用的一致才接得上）；getup: dur 爬起来用几秒（默认 0.85）
          cheer: period 蹦一次多少秒（默认 0.52）、height 蹦多高（米，默认 0.24×身高）
        返回 dict（世界坐标，米）：center 身体中心 / eyes 两眼中点 / antenna 天线球 / feet 两脚底中点 /
          foot_l foot_r 左右脚底 / contact_l contact_r 左右脚着地程度 0..1（从 <0.5 变到 ≥0.5 那帧 = 踩下去）/
          hand_l hand_r 左右手 / front 脸正前方表面一点（光束、撞击从这出）/ top 头顶 / M 身体矩阵（单位高度坐标 → 世界）/
          grounded 身体是否贴着地（tumble 落地滑停后、down、getup 前半段为 True）/
          landed rest 被掀飞时第一次碰地、停下的时刻（tumble 自己的时间，没给 vel 时为 None）/
          rest_pos 停下后该接 'down' 的 pos（世界，z=0；没给 vel 时为 None）"""
        acts = [(action, t, 1.0)] if isinstance(action, str) else [tuple(a) for a in action]
        pos = np.asarray(pos, np.float64)
        ground = float(opt.get('ground', 0.0))
        o2 = dict(opt)
        o2['_z0'] = float(pos[2]) - ground
        p = _blend([(self.pose(a, tt, **o2), w) for a, tt, w in acts])
        kk = self.k
        root = G.T(pos) @ G.R('Z', yaw)
        Rr = root[:3, :3]
        info = dict(landed=None, rest=None, rest_pos=None)
        # 被掀飞：走物理轨迹（世界坐标）
        tumble_t = [tt for a, tt, w in acts if a == 'tumble' and w > 0]
        if tumble_t and opt.get('vel') is not None:
            tr = self._track(opt, o2['_z0'])
            off, _ = tr.at(float(tumble_t[0]))
            root = G.T(off * p['toss']) @ root
            end_off, _ = tr.at(tr.end)
            info.update(landed=tr.landed, rest=tr.rest if tr.rest is not None else tr.end,
                        rest_pos=np.array([pos[0] + end_off[0], pos[1] + end_off[1], ground]))
        axis = opt.get('axis')
        axis_l = np.array([0, -1.0, 0]) if axis is None else Rr.T @ G.norm(np.asarray(axis, np.float64))
        c = np.array([0, 0, CENTER])
        Rspin = G.R_axis(axis_l, p['spin']) if abs(p['spin']) > 1e-6 else np.eye(4)
        Rrot = Rspin @ G.R('Z', p['turn']) @ G.R('Y', p['lean']) @ G.R('X', p['roll'])
        a = 1 / np.sqrt(max(p['sq'], 0.2))
        b = 1 / np.sqrt(max(p['sqf'], 0.2))
        SQ = (G.T((0, 0, EGG_ZB)) @ G.S((a, a, p['sq'])) @ G.T((0, 0, -EGG_ZB)) @
              G.T(c) @ G.S((p['sqf'], b, b)) @ G.T(-c))
        Bu = G.T((p['fwd'], p['side'], p['lift'])) @ G.T(c) @ Rspin @ G.T(-c) @ \
            G.R('Z', p['turn']) @ G.R('Y', p['lean']) @ G.R('X', p['roll']) @ SQ
        RS = root @ G.S(kk)
        B = RS @ Bu
        Rw = Rr @ Rrot[:3, :3]
        pl = float(np.clip(p['plant'], 0, 1))
        # 防穿地：蛋身、手、（没踩地时的）脚都不许低于地面，低了就把身体整个往上推
        low = [G.xform(B, _EGG_PTS)[:, 2].min()]
        for s in 'lr':
            low.append(G.xform(B, p['h_' + s])[2] - HAND_R * kk)
            if pl < 0.5:
                low.append(G.xform(B, p['fb_' + s])[2] - ANKLE * kk)
        dz = ground - min(low)
        if dz > 0:
            B = G.T((0, 0, dz)) @ B
        k = self.key
        pk.xf(f, k + '.body', B)
        pk.xf(f, k + '.screen', B)

        # 眼：点眼（可眨）/ 横线（定住、晕）/ 开心弧
        if frozen and self._eye_last is not None:
            mode, opn, gl = self._eye_last
        else:
            mode = opt.get('eye') or ('happy' if p['happy'] > 0.5 else ('line' if p['line'] > 0.5 else 'dot'))
            opn = p['eye']
            if opt.get('blink') is not None:
                opn = 1 - float(opt['blink'])
            elif p['blink'] > 0.5 and mode == 'dot':
                opn = opn * (1 - self._blink(f))
            gl = p['glow'] * opt.get('glow', 1.0)
            self._eye_last = (mode, opn, gl)
        eyes = []
        for s in 'lr':
            E = B @ _EYE_F[s]
            eyes.append(G.xform(E, (0, 0, 0)))
            if mode == 'happy':
                pk.xf(f, k + '.joy_' + s, E)
                pk.glow(f, k + '.joy_' + s, ACCENT, gl)
            else:
                lw = 1.0 if mode == 'line' else 0.0
                shp = np.array([0.044, 0.066 * max(opn, 0.12), 0.020]) * (1 - lw) + np.array([0.064, 0.013, 0.014]) * lw
                pk.xf(f, k + '.eye_' + s, E @ G.S(shp))
                pk.glow(f, k + '.eye_' + s, ACCENT, gl)

        # 手脚：橡皮管，从身体上的挂点连到手、脚的落点
        feet, hands, contact = [], [], []
        for s, sg in (('l', 1.0), ('r', -1.0)):
            mir = np.array([1, sg, 1])
            ank = pl * G.xform(RS, p['fg_' + s]) + (1 - pl) * G.xform(B, p['fb_' + s])
            hip = G.xform(B, HIP * mir)
            bend = pl * (Rr @ np.array([1.0, 0.25 * sg, 0])) + (1 - pl) * (Rw @ np.array([1.0, 0.25 * sg, 0]))
            pk.dyn(f, k + '.leg_' + s, _tube_v(_limb_pts(hip, ank, LEG_LEN * kk, bend), LEG_R[0] * kk, LEG_R[1] * kk, LIMB_SEG))
            Rf = Rr if pl >= 0.5 else Rw
            pk.xf(f, k + '.foot_' + s, _M(Rf, ank) @ G.S(kk))
            sole = ank - Rf @ np.array([0, 0, ANKLE * kk])
            feet.append(sole)
            contact.append(float(np.clip(1 - (sole[2] - ground) / 0.025, 0, 1)) if pl >= 0.5 else 0.0)
            sh = G.xform(B, SHOULDER * mir)
            hand = G.xform(B, p['h_' + s])
            hands.append(hand)
            arm = _limb_pts(sh, hand, ARM_LEN * kk, Rw @ np.array([-0.7, 0.45 * sg, -0.5]))
            pk.dyn(f, k + '.arm_' + s, _tube_v(arm, ARM_R[0] * kk, ARM_R[1] * kk, LIMB_SEG))
            pk.xf(f, k + '.hand_' + s, _M(Rw, hand) @ G.S(kk))

        # 天线：根跟着身体，梢挂在弹簧上
        base = G.xform(B, ANT_BASE)
        rest = G.norm(B[:3, :3] @ (G.R('Y', -p['ant'])[:3, :3] @ ANT_DIR))
        L = ANT_LEN * kk
        if frozen and self._tip_local is not None:
            tdir = Rw @ self._tip_local
        elif opt.get('spring', True) is False:
            tdir = rest
            self._tip_local = Rw.T @ tdir
        else:
            self._hist[int(f)] = base + rest * L
            tip = self._spring(int(f))
            tdir = G.norm(tip - base)
            cosang = float(tdir @ rest)
            if cosang < np.cos(np.radians(75)):                 # 弯得太狠就压回 75 度以内
                perp = G.norm(tdir - rest * cosang)
                tdir = rest * np.cos(np.radians(75)) + perp * np.sin(np.radians(75))
            self._tip_local = Rw.T @ tdir
        ball = base + tdir * L
        stalk = _bezier([base, base + rest * L * 0.55, ball - tdir * BALL_R * kk * 0.5], 6)
        pk.dyn(f, k + '.stalk', _tube_v(stalk, 0.016 * kk, 0.011 * kk, 8))
        pk.xf(f, k + '.ball', _M(None, ball) @ G.S(kk))
        pk.glow(f, k + '.ball', ACCENT, p['ball'] * opt.get('glow', 1.0))
        cen = G.xform(B, c)
        grounded = bool(pl < 0.5 and cen[2] - ground < (R_LIE + 0.03) * kk)
        out = dict(center=cen, eyes=(eyes[0] + eyes[1]) / 2, antenna=ball, feet=(feet[0] + feet[1]) / 2,
                   foot_l=feet[0], foot_r=feet[1], contact_l=contact[0], contact_r=contact[1],
                   hand_l=hands[0], hand_r=hands[1],
                   front=G.xform(B, (float(egg_r(0.56)) + 0.03, 0, 0.56)), top=G.xform(B, (0, 0, EGG_ZT)), M=B,
                   grounded=grounded)
        out.update(info)
        return out


# ================================================================ Boss「AI 味」：造型（米）

HEAD_HALF = 1.2          # 头：2.4（深）× 2.4（宽）× 2.6（高）
HEAD_ZH = 1.3
MOUTH_Z = -0.52          # 嘴缝压低：上面留一大片空白脸
HINGE = np.array([0.90, 0.0, MOUTH_Z])
JAW_OPEN, SKULL_OPEN, ROAR_DIP = 42.0, 8.0, 9.0   # 张满嘴：下颚往下掉、上颚往上抬、整颗头往下压（度）
SEG_LEN, SEG_W, SEG_H = 2.9, 1.8, 2.2   # 每节：长（节距 3.2，留 0.3 米缝给关节）× 宽 × 高（往尾巴按 TAPER 收细，长不变）
SEG_ARCH, SEG_BEVEL = 0.62, 0.08        # 每节是一块「碑」：上两角圆弧半径、侧面一圈倒角
JOINT_R = 0.80           # 关节鼓最粗处半径（米，按该节的粗细再缩）
HOVER = 0.38             # 离水面浮起多少（身体底面）
HEAD_ZC = 1.80           # 头中心高度（比身体抬一截，探出来）
NECK = (0.85, 0.38, 0.12)  # 前几节再往上抬多少（米）：头昂起来、身子往尾巴方向低下去
TAPER = 0.20             # 越往尾巴越细：最后一节截面缩到 1 - TAPER
TAIL_K = 0.93            # 尾巴尖长度倍数：7 节时尖在 x≈34.4
REAR_H = 4.6             # rear=1 时头中心离水面多高（米）。S05 分镜机位下门楣挡住头所在深度 6.5 米以上：4.6 时脸和角尖都在门洞里
REAR_PITCH = -12.0       # 立起来时头往下压多少度（冲着底下的人；低机位看脸更正）
TEXT_ROWS, TEXT_PITCH, TEXT_H, TEXT_D = 6, 0.27, 0.14, 0.05
SINK_EXT_HEAD, SINK_EXT_SEG = 2.9, 2.3   # 沉在水下时要沉多深：中心以上最高点（角尖、背刺）再加一点


def _teeth():
    """嘴缝：一条不规则的横向锯齿（固定种子），牙少而大。返回 (ys, zs)，ys 从 -1 到 1。"""
    rng = np.random.default_rng(4927)
    K = 4
    ys = np.linspace(-1.0, 1.0, 2 * K + 1)
    ys[1:-1] += rng.uniform(-0.06, 0.06, len(ys) - 2)
    amp = rng.uniform(0.14, 0.26, len(ys))
    zs = MOUTH_Z + np.where(np.arange(len(ys)) % 2 == 1, -amp, amp * 0.5)
    zs[0] = zs[-1] = MOUTH_Z
    return ys, zs


def _text_mesh(i):
    """第 i 节两侧的「文字行」：薄的凸起横条，长短不一，分段落（段首缩进、段尾短、段间空一行）。"""
    rng = np.random.default_rng(1000 + 17 * i)
    hl, hy = SEG_LEN / 2 - 0.22, SEG_W / 2
    boxes = []
    for side in (-1, 1):
        z_top = (TEXT_ROWS - 1) / 2 * TEXT_PITCH - 0.06
        li, plen = 0, int(rng.integers(2, 5))
        for r in range(TEXT_ROWS):
            z = z_top - r * TEXT_PITCH
            if li == plen:                                       # 段间空行
                li, plen = 0, int(rng.integers(2, 5))
                continue
            last = li == plen - 1
            x0 = -hl + (0.30 if li == 0 else 0.0)
            x1 = hl if not last else -hl + 2 * hl * rng.uniform(0.32, 0.72)
            nw = int(rng.integers(2, 5))
            edges = np.concatenate([[0], np.sort(rng.uniform(0.12, 0.88, nw - 1)), [1]])
            for a, b in zip(edges[:-1], edges[1:]):
                xa = x0 + (x1 - x0) * a + (0.07 if a > 0 else 0)
                xb = x0 + (x1 - x0) * b - (0.07 if b < 1 else 0)
                if xb - xa < 0.16:
                    continue
                boxes.append(G.box(xb - xa, TEXT_D + 0.03, TEXT_H,
                                   center=((xa + xb) / 2, side * (hy + TEXT_D / 2 - 0.015), z)))
            li += 1
    return G.merge(*boxes, smooth=False)


def _spike(h, r0, x0, top):
    """背上一根往后弯的尖刺（刀片状：侧面看是弯钩，正面看是薄片）。"""
    s = np.linspace(0, 1, 10)
    pts = _bezier([(x0, 0, top - 0.25), (x0 + 0.05 * h, 0, top + 0.45 * h), (x0 + 0.30 * h, 0, top + 0.85 * h),
                   (x0 + 0.70 * h, 0, top + 1.0 * h)], 10)
    m = G.tube(pts, r0 * (1 - s) ** 1.05 + 0.014, seg=10)
    v = m['v'].astype(np.float64)
    v[:, 1] *= 0.55
    return G.mesh(v, m['f'], True)


_BOSS_MESH = None


def _boss_meshes():
    global _BOSS_MESH
    if _BOSS_MESH is not None:
        return _BOSS_MESH
    M = {}
    hh, zt, zm = HEAD_HALF, HEAD_ZH, MOUTH_Z
    # 头：上颚 + 下颚两块倒角方块，都绕后面的合页转
    M['skull'] = bevel_box(2 * hh, 2 * hh, zt - zm, 0.16, center=(0, 0, (zt + zm) / 2))
    M['jaw'] = bevel_box(2 * hh - 0.15, 2 * hh - 0.16, zt + zm, 0.14, center=(-0.075, 0, (zm - zt) / 2))
    # 空白脸：两块白板，中间是锯齿形的嘴缝（留 5 厘米缝，缝后是黑衬里）
    ys, zs = _teeth()
    gap, fx0, fx1 = 0.028, -hh - 0.055, -hh + 0.012
    M['face_up'] = _slab_y(ys, zs + gap, 1.06, fx0, fx1)
    M['face_lo'] = _slab_y(ys, -1.10, zs - gap, fx0, fx1)
    # 嘴里（挂上颚）：缝后衬里 + 上颚底 + 喉咙后壁；（挂下颚）：舌面。全黑，嘴一张开里面就是黑的
    wall = zm + zt - 0.12
    M['maw'] = G.merge(G.box(0.02, 2.0, 0.48, center=(-hh - 0.018, 0, zm - 0.065)),
                       G.box(2.0, 2.04, 0.04, center=(-0.1, 0, zm - 0.02)),
                       G.box(0.7, 2.04, wall, center=(0.55, 0, zm - wall / 2)), smooth=False)
    M['tongue'] = G.box(2.0, 2.04, 0.04, center=(-0.1, 0, zm + 0.02))
    # 角：两只粗角从头顶两侧往外张开、往上、再往前（冲着主角）弯；张得宽、抬得不高，
    # 剪影更横更凶，S05 那种低机位下角尖也不会被门楣挡掉
    horns = []
    for sg in (1, -1):
        cp = np.array([(0.35, 0.85, 0.90), (0.20, 1.75, 1.20), (-0.55, 2.45, 1.55), (-1.55, 2.25, 1.95)]) * (1, sg, 1)
        pts = _bezier(cp, 14)
        s = np.linspace(0, 1, 14)
        horns.append(G.tube(pts, 0.50 * (1 - s) ** 0.95 + 0.02, seg=14))
    M['horns'] = G.merge(*horns, smooth=True)
    # 身体一节：碑形；背上两根往后弯的尖刺；关节是粗短的鼓形（最粗处半径 1，按 JOINT_R 缩）
    M['seg'] = tablet(SEG_LEN, SEG_W, SEG_H, SEG_ARCH, SEG_BEVEL)
    top = SEG_H / 2
    M['fin'] = G.merge(_spike(1.05, 0.26, -0.62, top), _spike(0.72, 0.20, 0.55, top), smooth=True)
    M['joint'] = G.lathe([(0.0, -0.5), (0.80, -0.5), (0.95, -0.28), (1.0, 0.0), (0.95, 0.28), (0.80, 0.5), (0.0, 0.5)], 24, True)
    # 尾巴尖：从最后一节的背面收成一个往上翘的钝尖
    M['tail'] = _hull([(-0.3, y, z) for y in (-0.72, 0.72) for z in (-0.88, 0.88)] +
                      [(1.85, y, z) for y in (-0.09, 0.09) for z in (0.02, 0.30)])
    _BOSS_MESH = M
    return M


# 头上几处最低的点（头局部坐标）：张嘴时检查下颚有没有扎进水里
_JAW_LOW = np.array([(x, y, -HEAD_ZH) for x in (-HEAD_HALF, HINGE[0]) for y in (-HEAD_HALF, HEAD_HALF)])


class Boss:
    """「AI 味」：大段套话垒成的长虫。头在 HEAD_X（世界 x=12），头朝 −X，
    rear=0 时第 k 节（头算第 0 节）中心在 x = 12 + k × seg_len。"""

    HEAD_X = 12.0

    def __init__(self, n_max=7, seg_len=3.2, name='boss'):
        self.n_max, self.L = int(n_max), float(seg_len)
        self.key = 'mob.' + str(name)
        self._rear_cache = {}

    def add_to(self, pk):
        apply(pk)
        M, k = _boss_meshes(), self.key
        for part, i in (('skull', ID_BOSS_HEAD), ('jaw', ID_BOSS_HEAD), ('face_up', ID_BOSS_FACE),
                        ('face_lo', ID_BOSS_FACE), ('maw', ID_BOSS_MAW), ('tongue', ID_BOSS_MAW), ('horns', ID_BOSS_HORN)):
            pk.add(k + '.' + part, M[part], id=i, mesh_key='mob.boss.' + part)
        for i in range(1, self.n_max):
            pk.add(k + '.seg%d' % i, M['seg'], id=ID_BOSS_BODY, mesh_key='mob.boss.seg')
            pk.add(k + '.text%d' % i, _text_mesh(i), id=ID_BOSS_TEXT, mesh_key='mob.boss.text%d' % i)
            pk.add(k + '.fin%d' % i, M['fin'], id=ID_BOSS_FIN, mesh_key='mob.boss.fin')
            pk.add(k + '.joint%d' % i, M['joint'], id=ID_BOSS_JOINT, mesh_key='mob.boss.joint')
        pk.add(k + '.tail', M['tail'], id=ID_BOSS_BODY, mesh_key='mob.boss.tail')
        return self

    # ---- 脊线（Boss 局部坐标，+X 朝尾巴；s = 从头中心沿身体量的弧长，米）
    def _taper_c(self, u):
        """第 u 节（可以是小数）的截面倍数。"""
        u = np.asarray(u, np.float64)
        return np.where(u < 1, 1.0, 1.0 - TAPER * (u - 1) / max(self.n_max - 2, 1))

    def _taper(self, k):
        return float(self._taper_c(k))

    def _z_nodes(self, neck):
        return np.array([(HEAD_ZC if k == 0 else HOVER + SEG_H / 2 * self._taper(k)) + neck * (NECK[k] if k < len(NECK) else 0.0)
                         for k in range(self.n_max + 2)])

    def _rear_curve(self, rh):
        """立起来时前段的脊线：从头中心往下、往后弯成一根脖子，到水面变平（XZ 平面，按弧长取样）。"""
        key = round(float(rh), 4)
        if key not in self._rear_cache:
            # 头往前探、脖子接在头后面：先往后（+X）走一点，再几乎竖直落下，到水面转平。
            # 脖子落在头后面约 2.7 米（第一节斜 34°），下颚张满时整个前半截都在脖子外面（实测没有一处扎进去）
            zb = HOVER + SEG_H / 2 * self._taper(2)
            drop = max(rh - zb, 0.3)
            P0 = np.array([0.0, rh])
            P1 = np.array([0.95 * drop + 0.35, rh])
            P2 = np.array([0.72 * drop + 0.35, zb])
            P3 = np.array([1.45 * drop + 0.35, zb])
            C = _bezier([P0, P1, P2, P3], 600)
            S = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
            self._rear_cache[key] = (S, C)
        return self._rear_cache[key]

    def _spine(self, s, R, rh, zn, curl, t, wave):
        """脊线上弧长 s 处的点（不含出水下沉）：平躺 ↔ 立起来按 R 混，再加往一侧甩（curl）和波浪蠕动。"""
        s = np.atleast_1d(np.asarray(s, np.float64))
        u = s / self.L
        flat = np.stack([s, np.zeros_like(s), np.interp(u, np.arange(len(zn)), zn)], -1)
        out = flat
        if R > 1e-6:
            S, C = self._rear_curve(rh)
            inside = s <= S[-1]
            xr = np.where(inside, np.interp(s, S, C[:, 0]), C[-1, 0] + (s - S[-1]))
            zbody = HOVER + SEG_H / 2 * self._taper_c(np.maximum(u, 2.0))
            zr = np.where(inside, np.interp(s, S, C[:, 1]), zbody)
            rear = np.stack([xr, np.zeros_like(s), zr], -1)
            out = flat + (rear - flat) * R
        c = np.clip((s - 1.2 * self.L) / (2.0 * self.L), 0, 1)          # 从脖子落到水面那里才开始往一侧甩，脖子本身是直的
        c = c * c * (3 - 2 * c)
        c2 = np.clip((s - 3.5 * self.L) / (3.0 * self.L), 0, 1)
        lat = curl * c * (1 - 0.3 * c2 * c2 * (3 - 2 * c2))
        dz = 0.28 * wave * np.sin(2 * np.pi * t / 3.0 - 0.85 * u)
        dy = 0.16 * wave * np.sin(2 * np.pi * t / 4.1 - 0.7 * u + 1.3)
        return out + np.stack([np.zeros_like(s), dy + lat, dz], -1)

    def place(self, pk, f, t=0.0, rise=1.0, n=4, mouth=0.0, destroyed=0, hit=0.0, head_pitch=0.0, wave=1.0, neck=1.0,
              rear=0.0, rear_h=REAR_H, curl_y=0.0, look=None, root=None):
        """摆这一帧。
        t        时间（秒），只管缓慢的波浪蠕动；定格就传固定值
        rise     0..1 从水下升出来（头先出，身体一节节跟上，略冲过头再落回）
        n        当前节数（含头），1..n_max，可以是小数：最后一节按小数部分「啵」地从前一节后面弹出来（0 → 过冲 → 回弹）
        mouth    0..1 张嘴（下颚往下掉 42°、上颚抬 8°、整颗头往下压 9°，里面全黑）；下颚碰到水面时头自动抬高，不扎进水里
        destroyed 从头数已经炸掉几节（含头），炸掉的不显示
        hit      受击抖动 0..1（一个数，或逐节列表；列表不够长的自动补 0）
        head_pitch 头额外抬多少度（正 = 抬头）
        wave     蠕动幅度倍数（0 = 不动）
        neck     平躺时的昂头程度：1 = 头中心离水面约 2.65 米（嘴约 2.1 米）、0 = 头中心约 1.8 米
        rear     0..1 像眼镜蛇一样立起来：头中心抬到 rear_h（默认 4.6 米，嘴约 3.8 米，比平躺高约 2 米），头往前探、第一节在头后面竖成一根脖子，头往下压 12° 盯着底下；
                 立起来时整条往头这边收（7 节时尾巴尖从 x≈34.4 挪到约 32），rear=0 时各节回到 x = 12 + 3.2k
        curl_y   身子往一侧甩开多少米（+ = 往 +Y，− = 往 −Y），头不动；从正面（S05 那种机位）看身子才不会全被头挡住
        look     世界坐标的一点：头（脸）转过去对着它（只转头，身子不动）；不给就朝 −X
        root     4x4，Boss 自己的坐标 → 世界；不给 = 头放在 (12, 0, 0)
        返回 dict（世界坐标，米）：head 头中心 / mouth 嘴缝中间（脸前） / face 脸中心 / nodes 每节中心（[0] 是头） /
          tops 每节顶面中心 / tail 尾巴尖 / visible 每节是否显示 / n_nodes 现在有几节（含正在弹出的） /
          emerge 每节出水进度 0..1（0 = 还全在水下）/ breach 每节最高点是否已经出了水面（False→True 那帧放水花）/
          surface 每节正下方的水面点（放水花、涟漪用）/
          mats 每节的世界矩阵（[0] 是上颚；身体节含缩放，局部 +X 朝尾巴、+Z 朝背，碎块按它摆）"""
        root = G.T((self.HEAD_X, 0, 0)) if root is None else np.asarray(root, np.float64)
        Lg, k_ = self.L, self.key
        n = float(np.clip(n, 1, self.n_max))
        nfull = int(np.floor(n + 1e-6))
        frac = n - nfull
        N = min(nfull + (1 if frac > 1e-3 else 0), self.n_max)
        sc = np.ones(N)
        if N > nfull:
            sc[-1] = pop(frac)
        hl = list(np.atleast_1d(np.asarray(hit, np.float64)))
        hits = np.array(hl * self.n_max if len(hl) == 1 else (hl + [0.0] * self.n_max)[:self.n_max])
        R = float(np.clip(rear, 0, 1))
        zn = self._z_nodes(neck)
        # 每节在脊线上的弧长：正在弹出的那节从前一节后面滑出来
        s_nodes = np.arange(N) * Lg
        if N > nfull and N > 1:
            s_nodes[-1] = (N - 2) * Lg + Lg * max(sc[-1], 0.0)
        args = (R, rear_h, zn, curl_y, t, wave)
        P = self._spine(s_nodes, *args)
        if abs(curl_y) > 1e-6 and N > 1:                         # 往一侧甩只弯不拉长：节和节的间距保持不甩时的样子
            P0 = self._spine(s_nodes, R, rear_h, zn, 0.0, t, wave)
            Q = P.copy()
            for k in range(1, N):
                v = P[k] - P[k - 1]
                Q[k] = Q[k - 1] + v * (np.linalg.norm(P0[k] - P0[k - 1]) / max(np.linalg.norm(v), 1e-6))
            P = Q
        d = 0.45
        tan = G.norm(self._spine(s_nodes + d, *args) - self._spine(np.maximum(s_nodes - d, 0.0), *args))
        # 出水：每节按自己的时刻升起（头先），没升起时整个沉到最高点也在水下
        lag = 0.32
        tot = 1 + lag * (N - 1)
        rk = np.array([np.clip(rise * tot - lag * k, 0, 1) for k in range(N)])
        ext = np.array([SINK_EXT_HEAD] + [SINK_EXT_SEG * self._taper(k) for k in range(1, N)])
        sink = (P[:, 2] + ext + 0.25) * np.array([1 - _ease_back(r) for r in rk])
        cen = P - np.stack([np.zeros(N), np.zeros(N), sink], -1)
        if N > 1:                                                # 正在出水的节顺着前后节的高低差斜过来
            dsk = np.gradient(sink, Lg)
            tan = G.norm(tan - np.stack([np.zeros(N), np.zeros(N), dsk], -1))
        rolls = 4.0 * wave * np.cos(2 * np.pi * t / 4.1 - 0.7 * s_nodes / Lg + 1.3)
        rot = []
        for k in range(N):
            R3 = _basis_x(tan[k]) @ G.R('X', rolls[k])[:3, :3]
            c = cen[k]
            if hits[k] > 0:
                c = c + hits[k] * 0.16 * _wob(t, k, 1.0)
                w = _wob(t, k, 4.0)
                R3 = R3 @ G.euler(2.5 * hits[k] * w[0], 2.5 * hits[k] * w[1], 2.5 * hits[k] * w[2])[:3, :3]
            cen[k] = c
            rot.append(R3)
        vis = [bool(k >= destroyed and sc[k] > 0.02) for k in range(N)]
        half = [HEAD_HALF] + [SEG_LEN / 2] * (N - 1)

        def W(p):
            return G.xform(root, p)

        # 头：脸朝 −X（或朝 look），只跟着蠕动左右晃一点，不跟着脖子仰
        hd = np.array([tan[0][0], tan[0][1], 0.0])
        hd = G.norm(hd) if np.linalg.norm(hd) > 1e-3 else np.array([1.0, 0, 0])
        pitch_look = 0.0
        if look is not None:
            lp = G.xform(np.linalg.inv(root), np.asarray(look, np.float64)) - cen[0]
            hd = G.norm(np.array([-lp[0], -lp[1], 0.0])) if np.hypot(lp[0], lp[1]) > 1e-3 else hd
            pitch_look = np.degrees(np.arctan2(lp[2], np.hypot(lp[0], lp[1])))
        Rh = _basis_x(hd) @ G.R('X', 0.4 * rolls[0])[:3, :3]
        if hits[0] > 0:
            w = _wob(t, 0, 4.0)
            Rh = Rh @ G.euler(2.5 * hits[0] * w[0], 2.5 * hits[0] * w[1], 2.5 * hits[0] * w[2])[:3, :3]
        rot[0] = Rh
        pitch = head_pitch + REAR_PITCH * R - ROAR_DIP * mouth + (pitch_look - REAR_PITCH * R if look is not None else 0.0)

        def head_mats(c0):
            Mh = root @ _M(Rh, c0) @ G.R('Y', pitch)                 # 绕 Y 正转 = 脸（−X 面）往上抬
            hinge = lambda a: G.T(HINGE) @ G.R('Y', a) @ G.T(-HINGE)
            return Mh, Mh @ hinge(SKULL_OPEN * mouth), Mh @ hinge(-JAW_OPEN * mouth)

        Mh, Msk, Mjw = head_mats(cen[0])
        if rk[0] >= 1.0:                                        # 下颚别扎进水里：碰到水面就把头整颗抬高
            low = min(G.xform(Mjw, _JAW_LOW)[:, 2].min(), G.xform(Msk, _JAW_LOW + (0, 0, HEAD_ZH + MOUTH_Z))[:, 2].min())
            if low < 0.15:
                cen[0] = cen[0] + np.array([0, 0, 0.15 - low])
                Mh, Msk, Mjw = head_mats(cen[0])
        out_tops = []
        if vis[0]:
            for part, Mx in (('skull', Msk), ('face_up', Msk), ('maw', Msk), ('horns', Msk),
                             ('jaw', Mjw), ('face_lo', Mjw), ('tongue', Mjw)):
                pk.xf(f, k_ + '.' + part, Mx)
        mouth_p = (G.xform(Msk, (-HEAD_HALF - 0.06, 0, MOUTH_Z)) + G.xform(Mjw, (-HEAD_HALF - 0.06, 0, MOUTH_Z))) / 2
        face_p = G.xform(Msk, (-HEAD_HALF - 0.06, 0, 0.35))
        out_tops.append(G.xform(Msk, (0, 0, HEAD_ZH)))
        # 身体各节 + 关节 + 背刺
        mats = [Msk]
        for k in range(1, N):
            tp = self._taper(k)
            sx = syz = sc[k]
            if k == N - 1 and N > nfull:                         # 正在弹出的那节：横向比纵向慢半拍，弹出来时一压一拉
                syz = max(pop(max(frac - 0.07, 0.0) / 0.93), 0.02)
            s = syz * tp
            Mk = root @ _M(rot[k], cen[k]) @ G.S((sx, s, s))
            mats.append(Mk)
            if vis[k]:
                pk.xf(f, k_ + '.seg%d' % k, Mk)
                pk.xf(f, k_ + '.text%d' % k, Mk)
                fs = 1.15 - 0.4 * (k - 1) / max(self.n_max - 2, 1)   # 背刺：靠头的大，往尾巴变小
                top = SEG_H / 2
                pk.xf(f, k_ + '.fin%d' % k, Mk @ G.T((0, 0, top)) @ G.S(fs) @ G.T((0, 0, -top)))
            out_tops.append(W(cen[k] + rot[k] @ np.array([0, 0, SEG_H / 2 * s])))
            if vis[k] and vis[k - 1]:
                a = cen[k - 1] + tan[k - 1] * (half[k - 1] * (sc[k - 1] if k > 1 else 1.0) - 0.30)
                b = cen[k] - tan[k] * (half[k] * sc[k] - 0.30)
                dv = b - a
                ln = float(np.linalg.norm(dv))
                rs = JOINT_R * tp * min(1.0, max(syz, 0.3)) * min(sc[k - 1], 1.0)
                if ln > 1e-3 and rs > 0.05:
                    pk.xf(f, k_ + '.joint%d' % k, root @ G.frame((a + b) / 2, dv) @ G.S((rs, rs, max(ln, 0.25))))
        # 尾巴尖：骑在最后一节背后，新节弹出时跟着被顶出去
        last = N - 1
        hb = half[last] * (sc[last] if last > 0 else 1.0)
        tb = cen[last] + tan[last] * (hb + 0.05)
        ts = self._taper(max(last, 1)) * (0.8 if last == 0 else (syz if (last > 0 and N > nfull) else 1.0))
        tail_M = root @ _M(rot[last], tb) @ G.S((TAIL_K, ts, ts))
        if destroyed < N:
            pk.xf(f, k_ + '.tail', tail_M)
        tail_tip = G.xform(tail_M, (1.85, 0, 0.16))
        tops_z = np.array([cen[k][2] + ext[k] * (1.0 if k == 0 else sc[k]) for k in range(N)])
        surf = [W(np.array([c[0], c[1], 0.0])) for c in cen]
        for sp in surf:
            sp[2] = 0.0
        return dict(head=W(cen[0]), mouth=mouth_p, face=face_p, nodes=[W(c) for c in cen], tops=out_tops,
                    tail=tail_tip, visible=vis, n_nodes=N, mats=mats,
                    emerge=[float(np.clip(_ease_back(r), 0, 1)) for r in rk], breach=[bool(z > 0.0) for z in tops_z],
                    surface=surf)
