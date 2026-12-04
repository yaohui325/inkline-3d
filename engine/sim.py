"""物理：披风（质点网格）和头发（弹簧骨骼链）。求解器自己写，纯 numpy，不碰 bpy。

照参考片的说法
- 披风是一张质点网格，相邻质点保持固定间距（结构 / 剪切 / 弯曲三种定距），每个三角面按
  「风速 − 面自身速度」在法线上的分量承受风压，并与绑在骨骼上的胶囊体碰撞。
- 头发是一串弹簧骨骼，由头部的运动带动：根部跟着锚点走，每一节往静止朝向回弹（越靠根越硬），
  受重力、风、胶囊碰撞。

求解：位置法（Verlet 积分 + 分批高斯-赛德尔逐约束投影，XPBD 柔度，所以软硬不随子步数变）。
不炸：按这一帧钉点 / 胶囊挪了多远自动切子步（冲刺半秒 6 米 → 每帧 32 子步；子步数变了速度按比例换算）；
      限速；拴绳（离钉点不超过沿布静止距离的 1.08 倍）；钉点一帧挪超过 3 米当切镜头，整块布刚体搬过去。
      第一步按钉点做刚体对齐（平移 + 转），静止形状朝向和开场姿势不一致也不会被猛拽。
不穿：碰撞放在每个子步最后；两个胶囊夹出的缝里多推几轮；胶囊在子步之间插值，快动作也推得对方向。
不抖：推出去的那一下不变成反弹速度（摩擦按胶囊表面速度算）；内部阻尼只耗相邻点之间的来回抖；
      慢下来的点额外加一点阻尼；颤振低于起颤风速（默认 2 米/秒）不起作用。
耗时（机器上同时有别的任务时实测）：披风 16×22（开尾流）每帧平均 14 毫秒、最慢 28 毫秒；
      8 根头发（一个 Chain(count=8)）最慢 4.4 毫秒；合计最慢 33 毫秒。

用法（镜头或 hero.py 里）
  cl = Cloth(rest, nu, nv, pins, **CAPE)                  # rest: (nv,nu,3) 或 (N,3) 世界坐标，顶点编号 = iv*nu + iu
  pk.add('hero.cape', cl.template(sub=2), id=5, dyn=True)
  cl.settle(pin_pos0, caps0, wind, frames=36, keepout=guard0)   # 开拍前先让它垂好
  for f in range(F):
      cl.step(1 / 24, pin_pos[f], caps[f], wind, keepout=guard[f])  # 返回 (N,3)
      pk.dyn(f, 'hero.cape', cl.render(sub=2))            # sub=2：按 Catmull-Rom 加密一倍再渲，褶子更圆

  hair = Chain(n=8, length=0.3, count=6, inertia=0.25)    # 6 根一起算（向量化）；count=1 时 step 返回 (n,3)
  sm = StrandMesh(8, count=6, kind='tube', radius=(0.022, 0.004))
  pk.add('hero.hair', sm.template(), id=7, dyn=True)
  for f ...:
      pts = hair.step(1 / 24, roots[f], dirs[f], caps[f], wind)          # dirs：(3,) 或 (6,3) 方向
      pts = hair.step(1 / 24, roots[f], root_rot=M_head[f], ...)         # 或者直接给头骨矩阵（3x3 / 4x4）
      pk.dyn(f, 'hero.hair', sm.verts(pts, side=head_left_axis))

胶囊：[(p0, p1, r), ...] 或 [(p0, p1, r0, r1), ...]（两头半径不同），世界坐标，每帧给一次；
      子步之间自动插值，所以同一个模拟每帧的胶囊个数和顺序要一样（个数变了就不插值）。
风：None / 常向量 (3,) / 函数 wind(points (N,3), t 秒) -> (N,3)；gusty_wind() 造一个带阵风、固定种子的。

★ 主角披风的推荐参数（shots/t_sim.py 里验过：冲刺、8 帧急停、转身都看过图）
  CAPE = dict(density=0.25, stretch=1.0, shear=0.9, bend=0.3, damping=0.3, air=(0.05, 0.6), skin=0.03,
              lift=0.3, thickness=0.018, friction=0.15,
              inertia=0.35,                                    # 起跑不被甩到头顶，急停不从头顶扣下来
              wake=0.7, flutter=0.5, flutter_len=(0.9, 0.5), flutter_hz=3.5)   # 冲刺时在肩背高度带着大浪往后拖
  头发：Chain(..., inertia=0.25)：冲刺起步不往上翘成鸡冠，急停不竖成扫帚。

★ 急停不罩脸（分镜 S09「急停、身体前倾，第 24 帧张嘴大喊」照抄这三条）
  1. 披风 inertia=0.35、头发 inertia=0.25（见上）。
  2. 给披风一个头部挡板，走 keepout（只推布、不挡风，也不要给头发）：
       keepout = [(头心, 头心, 头半径 + 0.12)]
  3. 刹车给 6 到 8 帧减速，不要 1 到 2 帧砍到 0（那是 20g，布一定顺着自身长度从头顶冲过去）；
     刹车时上身往前倾（t_sim 里跑步 20 度 → 刹车第 5 帧 34 度），头往前让开。
  实测（t_sim：冲 6 米后 8 帧刹停）：72 帧里布挡住头的面积 0%，急停开始后第 8 帧脸完全露出；
  布从水平拖在背后甩下来、梢部往下抽：底边（上身坐标，领口 +0.47，垂好 -0.60）急停后第 8 帧到骨盆
  高度（-0.02），第 12 帧 -0.41，第 14 帧垂好（-0.60）。不会往前甩过身体——那样一定罩脸，是故意不要的。
  不要做的：躯干碰撞体用一根圆胶囊（领口会成 U 形，布卷成窄条）；刹车 1 到 2 帧到 0。

★ 站着、披风边缘在小风里抖（分镜 S02）：颤振靠的是顺布面的气流，站着时风正面吹在布上，颤振起不来；
  要用风本身的快变乱流：
       wind = gusty_wind(base=(-1.2, 0.4, 0), flicker=1.5)          # 1 到 1.5 米/秒的风
       Cloth(..., rest_damping=2, internal=20)                       # 静止阻尼调小，不然小抖被吃掉
  实测：边缘每帧动 8 到 15 毫米、每秒来回约 3 次，底边仍是垂着的。
"""
import numpy as np
import scipy.sparse as sps
from scipy.sparse.csgraph import dijkstra
import geom as G

GRAVITY = (0.0, 0.0, -9.81)
SOFT = 1.0e-3          # 「硬度」0..1 → XPBD 柔度的换算尺：柔度 = (1/硬度 − 1) × SOFT（秒²，按平均质点质量 = 1 算）


# ---------------------------------------------------------------- 小工具

def _unit(v, eps=1e-9):
    n = np.sqrt((v * v).sum(-1, keepdims=True))
    return v / np.maximum(n, eps)


def wind_at(wind, pts, t):
    """把风（None / 常向量 / 函数）在一批点上求值，返回和 pts 同形状的 (N,3)。"""
    pts = np.asarray(pts, np.float64)
    if wind is None:
        return np.zeros_like(pts)
    if callable(wind):
        w = np.asarray(wind(pts.reshape(-1, 3), float(t)), np.float64)
        return np.broadcast_to(w, pts.reshape(-1, 3).shape).reshape(pts.shape)
    return np.broadcast_to(np.asarray(wind, np.float64), pts.shape)


def gusty_wind(base=(1.0, 0.0, 0.0), gust=0.35, turb=0.25, scale=1.2, period=2.0, seed=0,
               flicker=0.0, flicker_hz=(3.0, 6.0), flicker_scale=0.3):
    """造一个风函数 wind(points, t) -> (N,3)：主风 base（米/秒）× 阵风起伏 + 随风飘走的空间湍流。
    gust：阵风起伏幅度（相对主风）；turb：湍流幅度（相对主风速度，主风很小时按 0.5 米/秒算）；
    scale：湍流团大小（米）；period：阵风大致周期（秒）。固定种子，同一时刻同一点永远同一个值。
    flicker：再叠一层小团、快变的乱风（幅度相对主风速度，0 = 关）——站着时让披风边缘在小风里抖（S02），
             1 到 1.5 米/秒的风给 1.0 左右；flicker_hz 这层乱风的频率范围（赫兹）；flicker_scale 团的大小（米）。"""
    base = np.asarray(base, np.float64)
    sp = float(np.linalg.norm(base))
    rng = np.random.default_rng(seed)
    g_ph = rng.uniform(0, 2 * np.pi, 3)
    g_f = np.array([1.0, 1.73, 2.9]) / period * rng.uniform(0.85, 1.15, 3)
    g_a = np.array([0.55, 0.30, 0.15])
    kv = _unit(rng.normal(size=(4, 3))) * (2 * np.pi / scale) * rng.uniform(0.7, 1.3, (4, 1))
    dirs = _unit(rng.normal(size=(4, 3)))
    ph = rng.uniform(0, 2 * np.pi, 4)
    om = 2 * np.pi * rng.uniform(0.3, 1.2, 4)
    amp = turb * max(sp, 0.5) * 0.5
    fk = None
    if flicker > 0:                                    # 这几个随机数排在后面抽，不影响 flicker=0 时的旧风
        kf = _unit(rng.normal(size=(6, 3))) * (2 * np.pi / flicker_scale) * rng.uniform(0.7, 1.3, (6, 1))
        df = _unit(rng.normal(size=(6, 3)))
        pf = rng.uniform(0, 2 * np.pi, 6)
        of = 2 * np.pi * rng.uniform(flicker_hz[0], flicker_hz[1], 6)
        fk = (kf, df, pf, of, flicker * max(sp, 0.5) * 0.45)

    def fn(points, t):
        p = np.asarray(points, np.float64).reshape(-1, 3)
        g = 1.0 + gust * float((g_a * np.sin(2 * np.pi * g_f * t + g_ph)).sum())
        q = p - base * t
        s = np.sin(q @ kv.T + om * t + ph)            # (N,4)
        out = base * g + (s @ dirs) * amp
        if fk is not None:
            kf, df, pf, of, af = fk
            out = out + (np.sin(p @ kf.T + of * t + pf) @ df) * af
        return out
    return fn


def caps_array(capsules):
    """胶囊列表 [(p0,p1,r) 或 (p0,p1,r0,r1)] → (C,8) 数组：p0 xyz, p1 xyz, r0, r1。"""
    if capsules is None:
        return np.zeros((0, 8))
    if isinstance(capsules, np.ndarray) and capsules.ndim == 2 and capsules.shape[1] == 8:
        return capsules.astype(np.float64)
    out = np.zeros((len(capsules), 8))
    for k, c in enumerate(capsules):
        out[k, 0:3] = c[0]
        out[k, 3:6] = c[1]
        out[k, 6] = c[2]
        out[k, 7] = c[3] if len(c) > 3 else c[2]
    return out


def _closest(P, C):
    """每个点对每个胶囊：轴上最近点的参数 t (M,K)、从轴指向点的向量 D (M,K,3)、距离 d (M,K)、该处半径 r (M,K)。"""
    A = C[:, 0:3]
    AB = C[:, 3:6] - A
    L2 = np.maximum((AB * AB).sum(1), 1e-12)
    AP = P[:, None, :] - A[None]
    t = np.clip(np.einsum('mkc,kc->mk', AP, AB) / L2, 0.0, 1.0)
    D = AP - t[..., None] * AB[None]
    d = np.sqrt(np.einsum('mkc,mkc->mk', D, D))
    r = C[None, :, 6] + (C[None, :, 7] - C[None, :, 6]) * t
    return t, D, d, r


def push_out(P, C, margin=0.0, passes=4):
    """把点推到胶囊外面（表面再往外 margin）。每轮只推出陷得最深的那个胶囊；两个胶囊夹出的缝里
    （关节、腋下）一轮推出这个又进了那个，所以对刚被推过的点再查几轮，收敛到缝里不来回跳。
    返回 (新位置, 碰到没有 (M,), 外法线 (M,3), 碰的胶囊编号 (M,), 轴上参数 t (M,))，后三样取第一次碰到的那个胶囊。"""
    P = np.array(P, np.float64)
    M = len(P)
    hit_any = np.zeros(M, bool)
    nrm = np.zeros((M, 3))
    kk = np.zeros(M, int)
    tt = np.zeros(M)
    if len(C) == 0 or M == 0:
        return P, hit_any, nrm, kk, tt
    act = np.arange(M)
    for it in range(passes):
        t, D, d, r = _closest(P[act], C)
        pen = r + margin - d
        k = pen.argmax(1)
        loc = np.nonzero(pen[np.arange(len(act)), k] > 0)[0]
        if len(loc) == 0:
            break
        idx, ki = act[loc], k[loc]
        Dk, dk, pk_ = D[loc, ki], d[loc, ki], pen[loc, ki]
        n = np.where(dk[:, None] > 1e-7, Dk / np.maximum(dk, 1e-7)[:, None], np.array([0.0, 0.0, 1.0]))
        P[idx] += n * pk_[:, None]
        new = ~hit_any[idx]
        sel = idx[new]
        nrm[sel], kk[sel], tt[sel] = n[new], ki[new], t[loc, ki][new]
        hit_any[idx] = True
        act = idx
    return P, hit_any, nrm, kk, tt


def _catmull_rom(n, sub):
    """n 个控制点加密成 (n-1)*sub+1 个点的 Catmull-Rom 插值矩阵（两端外推虚点），穿过原来的点。"""
    m = (n - 1) * sub + 1
    B = np.zeros((m, n))
    for k in range(m):
        s = k / sub
        i = min(int(np.floor(s)), n - 2)
        u = s - i
        w = (-0.5 * u ** 3 + u ** 2 - 0.5 * u, 1.5 * u ** 3 - 2.5 * u ** 2 + 1,
             -1.5 * u ** 3 + 2 * u ** 2 + 0.5 * u, 0.5 * u ** 3 - 0.5 * u ** 2)
        for idx, wt in zip((i - 1, i, i + 1, i + 2), w):
            if idx < 0:
                B[k, 0] += 2 * wt
                B[k, 1] -= wt
            elif idx > n - 1:
                B[k, n - 1] += 2 * wt
                B[k, n - 2] -= wt
            else:
                B[k, idx] += wt
    return B


def _rot_between(a, b):
    """把单位向量 a 转到单位向量 b 的最小旋转 (3,3)。"""
    a, b = _unit(np.asarray(a, np.float64)), _unit(np.asarray(b, np.float64))
    v = np.cross(a, b)
    c = float(a @ b)
    if c < -1 + 1e-9:                                   # 反向：绕任意一根垂直轴转 180 度
        p = np.cross(a, (1.0, 0.0, 0.0))
        if p @ p < 1e-8:
            p = np.cross(a, (0.0, 1.0, 0.0))
        p = _unit(p)
        return 2 * np.outer(p, p) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def _rigid_fit(A, B):
    """A 这排点 → B 这排点的最佳刚体变换（平移 + 旋转，Kabsch）。返回 (R, ca, cb)，B ≈ (A − ca) @ R.T + cb。
    少于 2 个点只平移；点共线时只转那根线的方向（绕线自转的角度定不了，不乱猜）。"""
    A, B = np.asarray(A, np.float64), np.asarray(B, np.float64)
    ca, cb = A.mean(0), B.mean(0)
    if len(A) < 2:
        return np.eye(3), ca, cb
    H = (A - ca).T @ (B - cb)
    U, S, Vt = np.linalg.svd(H)
    if S[0] < 1e-12:
        return np.eye(3), ca, cb
    if len(A) < 3 or S[1] < 1e-6 * S[0]:
        return _rot_between(U[:, 0], Vt[0]), ca, cb
    d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
    return Vt.T @ np.diag([1.0, 1.0, d]) @ U.T, ca, cb


def _frames_from_dirs(z, x_hint=(1.0, 0.0, 0.0)):
    """一批方向 (K,3) → 一批旋转 (K,3,3)，列 = 局部 x、y、z，局部 z = 这个方向（同 geom.frame 的约定）。"""
    z = _unit(np.asarray(z, np.float64).reshape(-1, 3))
    h = np.broadcast_to(np.asarray(x_hint, np.float64), z.shape)
    x = h - z * (h * z).sum(1, keepdims=True)
    bad = (x * x).sum(1) < 1e-10
    if bad.any():
        alt = np.array([0.0, 1.0, 0.0]) - z[bad] * z[bad, 1:2]
        x[bad] = alt
    x = _unit(x)
    y = np.cross(z, x)
    return np.stack([x, y, z], axis=2)


# ---------------------------------------------------------------- 披风

def drape(top, nv, length, center=None, down=(0.0, 0.0, -1.0), flare=0.5, pleat=0.15, waves=3.5):
    """从一排顶边点往下长出一块布的静止形状 (nv, nu, 3)，给 Cloth(rest=...) 用。
    top     (nu,3) 顶边（领口弧、肩线……），一般就是钉点
    center  顶边围绕的中心（领口弧就给脖子根那一点）；越往下，各列离中心越远（flare=0.5 → 底边宽 1.5 倍）
    pleat / waves  底部的褶量（相对半径，往下线性变大）和横向几道褶：静止形状自带多出来的布，垂下来就有褶子"""
    top = np.asarray(top, np.float64).reshape(-1, 3)
    nu = len(top)
    c = top.mean(0) if center is None else np.asarray(center, np.float64)
    dn = _unit(np.asarray(down, np.float64))
    u = np.linspace(0, 1, nu)[None, :, None]
    v = np.linspace(0, 1, nv)[:, None, None]
    rad = (top - c)[None] * (1 + flare * v) * (1 + pleat * v * np.sin(2 * np.pi * waves * u))
    return c + rad + dn * length * v


class Cloth:
    """nu × nv 的质点网格（拓扑 = geom.grid_faces(nu, nv)，顶点编号 = iv*nu + iu）。

    rest     静止形状（世界坐标），也是初始位置；三种定距的长度、拴绳长度、质量都从它算。
    pins     钉住的顶点编号；step 时 pin_pos 按同样顺序给这些点的世界坐标。
    density  面密度 千克/米²（布 0.2 左右，厚呢子 0.4）
    stretch / shear / bend  三种定距的硬度 0..1（1 = 绝对不变）；bend 低 → 褶子多、软；高 → 挺括
    damping  每秒速度衰减（0.3 左右；越大越黏）
    internal 布内部的阻尼（1/秒）：每个点的速度往相邻点的平均速度靠，只耗掉相邻点之间的来回抖，整体甩动和长波不受影响
    rest_damping / rest_speed  慢于 rest_speed（米/秒）的点额外加的阻尼：大动作不受影响，落定时不留微抖
    air      风压系数 (线性项, 平方项)：压力 = (a0 + a1·|vn| + lift·|vt|)·vn·面积，
             vn = 相对风速（风速 − 面自身速度）在面法线上的分量，vt = 顺着布面的分量
    lift     小迎角时平板的法向力（∝ 空速 × vn）：高速时布顺着气流拉直，不往下耷拉（0 = 关，1 左右明显）
    skin     顺着布面的摩擦风阻（让高速时布被拉直）
    flutter  布面颤振：相对风顺着布面吹得越快，沿布往下走的波浪越明显（0 = 关）
    flutter_onset (起颤风速, 再加多少到满幅)（米/秒）：顺布面的相对风低于起颤风速不颤。默认 (2, 4)：
             跑起来才颤、落定不被它推着抖。站着要边缘在小风里抖（S02），给 (0.3, 1.0) 加 flutter=0.6 左右
    flutter_len  两道颤振波的波长（米），默认 (0.55, 0.33)；要「一节一节往后走的大浪」给 (0.9, 0.5) 左右
    flutter_hz   颤振频率上限（赫兹），None = 不封顶（旧行为）。冲刺 14 米/秒时不封顶的波一秒抖 8 到 14 次，
             24 帧每秒根本看不出往后走，只像乱抖；给 3.5 左右，一个浪约 7 帧，看得出一节一节往后推
    wake     身体挡风 0..1（0 = 关，旧行为）：披风在身体背后的尾流里，吹到的风打折（离身体越远恢复越多），
             尾流里的乱流照样拍布（颤振按没挡之前的风速算）。效果：冲刺时披风不再是一块被吹平的木板，
             中间垂进尾流、两边被风托着，带着浪往后拖。0.7 左右；wake_len 尾流衰减长度（米）
             挡风的只是 capsules 里的胶囊，keepout 里的不挡风
    inertia  线性惯性比例 0..1（游戏引擎布料的 linear inertia / world acceleration scale）：钉点整体
             加速 / 刹车时，布只「感受」这个比例的惯性，其余部分当场跟着身体一起变速。1 = 纯物理；
             0.35 左右 = 起跑不被甩到头顶、急停不从头顶扣下来，但仍有往后拖、往前甩的动作。
             只管钉点的整体平移（领口中心的速度变化），不管转身（转身照样把布带起来）
    thickness  布离胶囊表面留的厚度（米）；friction  贴着身体时的摩擦 0..1
    tether   拴绳：离钉点不超过静止（沿布）距离的多少倍
    step_len 每个子步钉点 / 胶囊最多挪多远（米），据此自动定子步数，夹在 [min_sub, max_sub]
    max_speed 质点限速（米/秒）；teleport 钉点一帧挪超过这么远就当切镜头，整块布刚体搬过去（平移 + 转）
    """

    def __init__(self, rest, nu, nv, pins, density=0.25, stretch=1.0, shear=0.9, bend=0.3,
                 damping=0.3, internal=40.0, rest_damping=10.0, rest_speed=0.2, air=(0.05, 0.6), lift=0.0, skin=0.03,
                 flutter=0.0, flutter_onset=(2.0, 4.0), flutter_len=(0.55, 0.33), flutter_hz=None,
                 wake=0.0, wake_len=2.5, inertia=1.0, thickness=0.018, friction=0.3,
                 tether=1.08, gravity=GRAVITY, max_speed=40.0, step_len=0.025, min_sub=12, max_sub=32,
                 iters=2, teleport=3.0, ground=0.01, seed=0):
        X = np.asarray(rest, np.float64).reshape(-1, 3).copy()
        assert len(X) == nu * nv, 'rest 顶点数应为 nu*nv'
        self.nu, self.nv, self.N = int(nu), int(nv), int(nu * nv)
        self.rest = X.copy()
        self.faces = G.grid_faces(nu, nv)
        self.pins = np.asarray(pins, int).ravel()
        self.free = np.ones(self.N, bool)
        self.free[self.pins] = False
        self.free_idx = np.nonzero(self.free)[0]
        self.g = np.asarray(gravity, np.float64)
        self.damping, self.air, self.skin, self.flutter = float(damping), tuple(air), float(skin), float(flutter)
        self.lift = float(lift)
        fo = tuple(float(v) for v in flutter_onset)
        self.flutter_onset = (fo[0], max(fo[1], 1e-3))
        self.flutter_len = np.array([max(float(v), 1e-3) for v in flutter_len])
        self.flutter_hz = None if flutter_hz is None else float(flutter_hz)
        self.wake, self.wake_len = float(np.clip(wake, 0.0, 1.0)), max(float(wake_len), 1e-3)
        self._shield = None            # 这一帧每个三角面被身体挡掉多少风 (M,)，None = 不挡
        self._u_body = np.zeros(3)     # 这一帧领口中心的速度（尾流跟着身体走）
        self.inertia = float(np.clip(inertia, 0.0, 1.0))
        self.rest_damping, self.rest_speed = float(rest_damping), float(rest_speed)
        self.internal = float(internal)
        self.thickness, self.friction, self.max_speed = float(thickness), float(friction), float(max_speed)
        self.step_len, self.min_sub, self.max_sub, self.iters = float(step_len), int(min_sub), int(max_sub), int(iters)
        self.teleport, self.ground = float(teleport), ground

        # ---- 质量：每个质点分到相邻三角形面积的三分之一
        F = self.faces
        cr = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]])
        area = 0.5 * np.sqrt((cr * cr).sum(1))
        va = np.bincount(F.ravel(), weights=np.repeat(area / 3, 3), minlength=self.N)
        va = np.maximum(va, 1e-8)
        self.mass = density * va
        self.face_mass = np.maximum(density * area, 1e-8)
        w = va.mean() / va                      # 约束求解用的逆质量（按平均质点质量 = 1 归一）
        w[self.pins] = 0.0
        self.w = w
        M = len(F)
        self.Fv = sps.csr_matrix((np.full(3 * M, 1.0 / 3.0), (F.ravel(), np.repeat(np.arange(M), 3))), shape=(self.N, M))

        # ---- 三种定距：结构（上下左右）、剪切（对角）、弯曲（隔一个）
        iu, iv = np.meshgrid(np.arange(nu), np.arange(nv))

        def pairs(du, dv):
            bu, bv = iu + du, iv + dv
            ok = (bu >= 0) & (bu < nu) & (bv >= 0) & (bv < nv)
            return np.stack([(iv * nu + iu)[ok], (bv * nu + bu)[ok]], 1)

        def alpha(k):
            k = float(np.clip(k, 1e-4, 1.0))
            return (1.0 / k - 1.0) * SOFT

        groups = [(((1, 0), (0, 1)), alpha(stretch)), (((1, 1), (-1, 1)), alpha(shear)), (((2, 0), (0, 2)), alpha(bend))]
        E, A = [], []
        for offs, al in groups:
            for du, dv in offs:
                p = pairs(du, dv)
                E.append(p)
                A.append(np.full(len(p), al))
        E = np.concatenate(E)
        A = np.concatenate(A)
        keep = (w[E[:, 0]] + w[E[:, 1]]) > 0
        E, A = E[keep], A[keep]
        L = np.sqrt(((X[E[:, 1]] - X[E[:, 0]]) ** 2).sum(1))
        # 上色分批：同一批里没有两条约束共用一个质点 → 一批可以整体向量化，批与批之间是高斯-赛德尔
        color = np.full(len(E), -1)
        used = [set() for _ in range(self.N)]
        for e, (i, j) in enumerate(E):
            c = 0
            while c in used[i] or c in used[j]:
                c += 1
            color[e] = c
            used[i].add(c)
            used[j].add(c)
        self.batches = []
        for c in range(color.max() + 1):
            s = color == c
            I, J = E[s, 0], E[s, 1]
            self.batches.append((I, J, L[s], w[I][:, None], w[J][:, None], w[I] + w[J], A[s]))
        self.n_constraints = len(E)
        # 内部阻尼用的邻接平均（结构 + 剪切邻居，按行归一）
        nb = np.concatenate([pairs(du, dv) for du, dv in ((1, 0), (0, 1), (1, 1), (-1, 1))])
        nb = np.concatenate([nb, nb[:, ::-1]])
        Adj = sps.csr_matrix((np.ones(len(nb)), (nb[:, 0], nb[:, 1])), shape=(self.N, self.N))
        deg = np.asarray(Adj.sum(1)).ravel()
        self.Avg = (sps.diags(1.0 / np.maximum(deg, 1)) @ Adj).tocsr()

        # ---- 拴绳：沿布的（测地）距离，图上走直线 + 斜线 + 马步，误差 3% 以内
        self.t_free = np.zeros(0, int)
        geo_min = np.zeros(self.N)
        if len(self.pins):
            gp = [pairs(du, dv) for du, dv in ((1, 0), (0, 1), (1, 1), (-1, 1), (2, 1), (1, 2), (-2, 1), (-1, 2))]
            gp = np.concatenate(gp)
            gl = np.sqrt(((X[gp[:, 1]] - X[gp[:, 0]]) ** 2).sum(1))
            graph = sps.csr_matrix((gl, (gp[:, 0], gp[:, 1])), shape=(self.N, self.N))
            D = dijkstra(graph, directed=False, indices=self.pins)          # (P, N)
            k = min(3, len(self.pins))
            order = np.argsort(D, axis=0, kind='stable')[:k]                 # 每个点最近的 k 个钉点
            Lt = np.take_along_axis(D, order, 0).T * float(tether)            # (N, k)
            ok = self.free & np.isfinite(Lt).all(1)
            self.t_free = np.nonzero(ok)[0]
            self.t_idx = order.T[self.t_free]
            self.t_len = Lt[self.t_free]
            geo_min = np.where(np.isfinite(D.min(0)), D.min(0), 0.0)
        # 颤振用的布面坐标：离钉点多远（沿布）、横向位置 -1..1
        uu = (iu.ravel() / max(nu - 1, 1)) * 2 - 1
        self._fs = geo_min[F].mean(1)
        self._fu = uu[F].mean(1)
        rng = np.random.default_rng(seed)
        self._fph0 = rng.uniform(0, 2 * np.pi, 2)
        self._fph = np.zeros(2)

        # ---- 状态
        self.x = X.copy()
        self.xp = X.copy()             # Verlet 的上一位置（碰到身体的点会被改，用来改速度）
        self.xr = X.copy()             # 真正的上一位置（内部阻尼、静止阻尼看它，不被碰撞改）
        self.t = 0.0
        self._pin_prev = None
        self._caps_prev = None
        self._u_prev = np.zeros(3)     # 上一帧领口中心的速度（米/秒），惯性比例用
        self._h_last = None            # 上一帧的子步长：子步数变了要把 Verlet 的「上一位置」按比例换算
        self._cr = {}
        self._h = 1 / 24 / self.min_sub
        self.last_substeps = 0

    # ---------------- 对外
    @property
    def velocity(self):
        """上一个子步的速度（米/秒，近似）。"""
        return (self.x - self.xp) / self._h

    def reset(self, pos=None):
        """回到静止形状（或给定位置），速度清零。"""
        self.x = (self.rest if pos is None else np.asarray(pos, np.float64).reshape(-1, 3)).copy()
        self.xp = self.x.copy()
        self.xr = self.x.copy()
        self._pin_prev = None
        self._caps_prev = None
        self._u_prev = np.zeros(3)
        self._h_last = None
        self._fph[:] = 0

    def _carry(self, R, ca, cb):
        """整块布（连同速度）刚体搬一下：x → (x − ca) R^T + cb。"""
        for k in ('x', 'xp', 'xr'):
            setattr(self, k, (getattr(self, k) - ca) @ R.T + cb)

    def settle(self, pin_pos, capsules=None, wind=None, frames=36, dt=1 / 24, extra_damping=3.0, keepout=None):
        """开拍前预跑：钉点和胶囊不动，多加点阻尼跑 frames 帧让布垂好；跑完速度清零、时间回到 0。"""
        d0 = self.damping
        self.damping = d0 + extra_damping
        self.t = -frames * dt
        for _ in range(frames):
            self.step(dt, pin_pos, capsules, wind, keepout=keepout)
        self.damping = d0
        self.xp = self.x.copy()
        self.xr = self.x.copy()
        self._u_prev = np.zeros(3)
        self.t = 0.0
        return self.x.copy()

    def template(self, sub=1):
        """给 pk.add(..., dyn=True) 用的网格（拓扑固定，顶点数 = 加密后的点数）。"""
        if sub <= 1:
            return G.mesh(self.rest, self.faces, True)
        mu, mv = (self.nu - 1) * sub + 1, (self.nv - 1) * sub + 1
        return G.mesh(self.render(sub, self.rest), G.grid_faces(mu, mv), True)

    def render(self, sub=1, x=None):
        """当前（或给定）质点位置 → 渲染用顶点。sub>1 时按 Catmull-Rom 双向加密，穿过原来的质点。"""
        X = self.x if x is None else np.asarray(x, np.float64)
        if sub <= 1:
            return X.astype(np.float32)
        if sub not in self._cr:
            self._cr[sub] = (_catmull_rom(self.nv, sub), _catmull_rom(self.nu, sub))
        Bv, Bu = self._cr[sub]
        Xg = X.reshape(self.nv, self.nu, 3)
        Xh = np.einsum('av,vuc,bu->abc', Bv, Xg, Bu)
        return Xh.reshape(-1, 3).astype(np.float32)

    def step(self, dt, pin_pos=None, capsules=None, wind=None, t=None, keepout=None):
        """推进 dt 秒，返回 (N,3) 世界坐标。pin_pos：(P,3) 钉点这一帧末的位置；capsules：这一帧末的胶囊。
        t：这一帧末的时刻（给风函数用），不给就自己累加。
        keepout：只给布用的挡板胶囊（格式同 capsules）：只把布推开，不挡风。典型用法是头部挡板
                 [(头心, 头心, 头半径 + 0.12)]，急停时布绕开头，不罩脸。个数每帧也要一样。"""
        if t is not None:
            self.t = float(t) - dt
        P = len(self.pins)
        pin_now = np.asarray(pin_pos, np.float64).reshape(P, 3) if P else np.zeros((0, 3))
        cb = caps_array(capsules)
        self._ncb = len(cb)                         # 前 _ncb 个是身体（挡风），后面是只推布的挡板
        caps = np.concatenate([cb, caps_array(keepout)]) if keepout is not None else cb
        if self._pin_prev is None:                  # 第一步：整块布按钉点刚体对齐（平移 + 转）搬过去
            if P:
                self._carry(*_rigid_fit(self.x[self.pins], pin_now))
            self._pin_prev = pin_now.copy()
            self._caps_prev = caps.copy()
        pin_prev = self._pin_prev
        caps_prev = self._caps_prev if self._caps_prev.shape == caps.shape else caps
        disp = 0.0
        u_now = np.zeros(3)
        if P:
            dd = np.sqrt(((pin_now - pin_prev) ** 2).sum(1))
            if dd.max() > self.teleport:            # 切镜头 / 瞬移：整块布刚体搬过去，不让它被拽飞
                self._carry(*_rigid_fit(pin_prev, pin_now))
                pin_prev = pin_now
                caps_prev = caps
                dd = dd * 0
                self._u_prev = np.zeros(3)
            disp = dd.max()
            u_now = (pin_now - pin_prev).mean(0) / dt
        if len(caps):
            cd = np.sqrt(((caps[:, :6] - caps_prev[:, :6]).reshape(-1, 3) ** 2).sum(1))
            disp = max(disp, float(cd.max()))
        n = int(np.clip(np.ceil(disp / self.step_len), self.min_sub, self.max_sub))
        h = dt / n
        if self._h_last is not None and abs(h - self._h_last) > 1e-12:
            # Verlet 里「速度」= 这一子步和上一子步的位移差；子步长变了，位移差要按比例换算，
            # 不然子步数从 12 变 32 时速度凭空 ×2.7、从 32 变 12 时凭空丢掉六成
            s = h / self._h_last
            self.xp = self.x - (self.x - self.xp) * s
            self.xr = self.x - (self.x - self.xr) * s
        self._h_last = h
        if self.inertia < 1.0:                      # 惯性比例：领口整体的速度变化，(1 − inertia) 份当场给全布
            kick = (1.0 - self.inertia) * (u_now - self._u_prev) * h
            fi = self.free_idx
            self.xp[fi] -= kick
            self.xr[fi] -= kick
        self._u_prev = u_now
        self._u_body = u_now
        self._shield = self._wake_shield(self.x, caps_prev[:self._ncb], u_now, wind) if self.wake > 0 else None
        self._h = h
        self.last_substeps = n
        dcap = (caps - caps_prev) / n
        for s in range(n):
            a = (s + 1) / n
            pin_s = pin_prev + (pin_now - pin_prev) * a
            caps_s = caps_prev + (caps - caps_prev) * a
            self._substep(h, pin_s, caps_s, dcap, wind)
        self._pin_prev = pin_now.copy()
        self._caps_prev = caps.copy()
        return self.x.copy()

    # ---------------- 内部
    def _wake_shield(self, x, C, u, wind):
        """身体尾流：每个三角面被身体胶囊挡掉多少风 (M,) 0..wake。顺着「风相对身体」的方向看，
        面落在某个胶囊的影子里（横向离轴线不超过半径，尾流往下游慢慢变宽）、又在它下游，就挡；
        离身体越远挡得越少（按 wake_len 指数衰减）。每帧算一次（布一帧挪不了多远）。"""
        if len(C) == 0:
            return None
        F = self.faces
        cen = x[F].mean(1)
        wb = wind_at(wind, cen, self.t).mean(0) - u                # 风相对身体
        sp = float(np.sqrt(wb @ wb))
        if sp < 0.3:
            return None
        e = wb / sp
        A, B = C[:, 0:3], C[:, 3:6]
        prj = lambda p: p - (p @ e)[..., None] * e                 # 投到垂直于来流的平面上
        Ap, ABp, cp = prj(A), prj(B - A), prj(cen)
        L2 = np.maximum((ABp * ABp).sum(1), 1e-12)
        tt = np.clip(np.einsum('mkc,kc->mk', cp[:, None, :] - Ap[None], ABp) / L2, 0.0, 1.0)
        Dp = cp[:, None, :] - (Ap[None] + tt[..., None] * ABp[None])
        dl = np.sqrt(np.einsum('mkc,mkc->mk', Dp, Dp))             # 横向离轴线多远
        r = C[None, :, 6] + (C[None, :, 7] - C[None, :, 6]) * tt
        ax = A[None] + tt[..., None] * (B - A)[None]
        s = np.einsum('mkc,c->mk', cen[:, None, :] - ax, e)       # 在轴线下游多远
        spread = 0.04 + 0.2 * np.maximum(s, 0.0)
        lateral = np.exp(-(np.maximum(dl - r, 0.0) / spread) ** 2)
        along = G.smooth(s / (r + 0.05)) * np.exp(-np.maximum(s, 0.0) / self.wake_len)
        keep = np.prod(1.0 - lateral * along, axis=1)              # 几个胶囊的影子叠起来
        return self.wake * (1.0 - keep)

    def _aero(self, x, vel, wind, h):
        """每个三角面的风压 → 每个质点的加速度。"""
        F = self.faces
        a, b, c = x[F[:, 0]], x[F[:, 1]], x[F[:, 2]]
        cen = (a + b + c) / 3.0
        cr = np.cross(b - a, c - a)
        ar2 = np.sqrt((cr * cr).sum(1))
        nh = cr / np.maximum(ar2, 1e-12)[:, None]
        vf = (vel[F[:, 0]] + vel[F[:, 1]] + vel[F[:, 2]]) / 3.0
        wf = wind_at(wind, cen, self.t)
        if self._shield is not None:                               # 尾流里的风：相对身体的那部分打折
            wf0 = wf
            wf = wf - (wf - self._u_body) * self._shield[:, None]
        rel = wf - vf                                              # 相对风速
        vn = (rel * nh).sum(1)
        rt = rel - vn[:, None] * nh
        rts = np.sqrt((rt * rt).sum(1))
        if self.flutter > 0:                                       # 顺布面的气流越快，波越明显，波沿布往下走
            if self._shield is not None:                           # 尾流里的乱流照样拍布：颤振按没挡之前的风速算
                r0 = wf0 - vf
                r0 = r0 - (r0 * nh).sum(1)[:, None] * nh
                drive = np.sqrt((r0 * r0).sum(1))
            else:
                drive = rts
            lam = self.flutter_len
            cspd = 0.45 * float(drive.mean())                      # 波往下游走的速度
            if self.flutter_hz is not None:
                cspd = np.minimum(cspd, self.flutter_hz * lam)
            self._fph += 2 * np.pi * h * cspd / lam
            wave = (0.6 * np.sin(2 * np.pi * self._fs / lam[0] - self._fph[0] - self._fph0[0] + 0.9 * self._fu)
                    + 0.4 * np.sin(2 * np.pi * self._fs / lam[1] - self._fph[1] - self._fph0[1] - 1.4 * self._fu))
            v0, dv = self.flutter_onset                            # 低于起颤风速不颤（真布有临界风速），落定时不会被它推着抖
            onset = np.clip((drive - v0) / dv, 0.0, 1.0)
            vn = vn + self.flutter * drive * onset * wave
        area = 0.5 * ar2
        a0, a1 = self.air
        fn = (a0 + a1 * np.abs(vn) + self.lift * rts) * vn * area   # lift 项：小迎角时平板受力 ∝ 空速 × 法向分量，高速时把布拉直
        lim = 0.9 * self.face_mass * np.abs(vn) / h                # 一个子步里风最多把法向相对速度抹平，不许推过头
        fn = np.clip(fn, -lim, lim)
        ft = self.skin * rts * area
        ft = np.minimum(ft, 0.5 * self.face_mass / h)
        force = fn[:, None] * nh + ft[:, None] * rt
        return (self.Fv @ force) / self.mass[:, None]

    def _substep(self, h, pin_s, caps_s, dcap, wind):
        x, xp = self.x, self.xp
        v = x - xp
        vr = x - self.xr                                           # 真实位移（贴着身体的点，v 里有被碰撞改过的部分）
        k = self.damping
        if self.rest_damping > 0:                                  # 静止阻尼：慢下来的点额外多耗一点，落定后不留微抖
            sr = np.sqrt((vr * vr).sum(1))
            k = k + self.rest_damping * np.clip(1.0 - sr / (self.rest_speed * h), 0.0, 1.0)[:, None]
        v = v * np.exp(-k * h)
        if self.internal > 0:                                      # 内部阻尼：相邻点之间的相对速度衰减（按真实位移算，不把碰撞里的假速度传给邻居）
            c = 1.0 - np.exp(-self.internal * h)
            fi = self.free_idx
            v[fi] += c * ((self.Avg @ vr)[fi] - vr[fi])
        sp2 = (v * v).sum(1)
        vmax = self.max_speed * h
        over = sp2 > vmax * vmax
        if over.any():                                             # 限速
            v[over] *= (vmax / np.sqrt(sp2[over]))[:, None]
        acc = self._aero(x, v / h, wind, h) + self.g
        xn = x + v + acc * (h * h)
        if len(self.pins):
            xn[self.pins] = pin_s
        dt2 = h * h
        lam = [0.0] * len(self.batches)                            # XPBD 拉格朗日乘子，每个子步清零
        for _ in range(self.iters):                                # 定距（分批高斯-赛德尔，XPBD）
            for bi, (I, J, L, wI, wJ, ws, al) in enumerate(self.batches):
                d = xn[J] - xn[I]
                ln = np.maximum(np.sqrt(np.einsum('ij,ij->i', d, d)), 1e-9)
                at = al / dt2
                dl = (L - ln - at * lam[bi]) / (ws + at)          # Δλ = (−C − α̃λ) / (w_i + w_j + α̃)
                lam[bi] = lam[bi] + dl
                c = d * (dl / ln)[:, None]
                xn[J] += wJ * c
                xn[I] -= wI * c
        if len(self.t_free):                                       # 拴绳：离钉点不超过静止距离的 tether 倍
            tf = self.t_free
            pp = pin_s[self.t_idx]                                 # (Nf,k,3)
            d = xn[tf][:, None, :] - pp
            ln = np.sqrt(np.einsum('nkc,nkc->nk', d, d))
            over = ln - self.t_len
            j = over.argmax(1)
            r = np.arange(len(tf))
            bad = over[r, j] > 0
            if bad.any():
                b = r[bad]
                jb = j[bad]
                xn[tf[b]] = pp[b, jb] + d[b, jb] * (self.t_len[b, jb] / ln[b, jb])[:, None]
        nxp = x.copy()                                             # 下一子步的「上一位置」；碰到东西的点改它来改速度
        fi = self.free_idx                                         # 碰撞：胶囊 + 地面，摩擦按胶囊表面速度算
        if len(caps_s):
            pf = xn[fi]
            new, hit, nrm, kk, tt = push_out(pf, caps_s, self.thickness)
            if hit.any():
                hi = np.nonzero(hit)[0]
                vin = pf[hi] - x[fi[hi]]                           # 推出去之前这一子步的位移
                k = kk[hi]
                vc = dcap[k, 0:3] + (dcap[k, 3:6] - dcap[k, 0:3]) * tt[hi][:, None]   # 胶囊表面这一子步的位移
                rel = vin - vc
                vn = (rel * nrm[hi]).sum(1)
                vt = rel - vn[:, None] * nrm[hi]
                vnew = vc + vt * (1 - self.friction) + nrm[hi] * np.maximum(vn, 0)[:, None]
                nxp[fi[hi]] = new[hi] - vnew                       # 推出去那一下不算速度，不反弹
            xn[fi] = new
        if self.ground is not None:
            low = (xn[:, 2] < self.ground) & self.free
            if low.any():
                vin = xn[low] - nxp[low]
                xn[low, 2] = self.ground
                vin[:, 2] = np.maximum(vin[:, 2], 0)
                vin[:, :2] *= (1 - self.friction)
                nxp[low] = xn[low] - vin
        self.xp = nxp
        self.xr = x
        self.x = xn
        self.t += h


# ---------------------------------------------------------------- 头发 / 链条

class Chain:
    """一串质点（头发、围巾尾巴、流苏、怪物尾巴）。可以一次算 count 根（向量化），每根 n 个点、段长固定。

    length   每根总长（米），标量或 (count,)
    rest     静止形状：每一节在锚点坐标系里的朝向，(n-1,3) 或 (count,n-1,3)；不给 = 全部沿锚点 +Z（直的）
             锚点坐标系：step 给 root_dir（方向）时，局部 +Z = 这个方向、局部 +X 尽量贴 x_hint；
             给 root_rot（3x3 / 4x4 矩阵）时就用这个矩阵（头的骨头矩阵直接传进来，弯的发型也能跟着头转）。
    stiff    (根部, 梢部) 回弹硬度（1/秒²），中间按等比过渡：越靠根越硬
    damping  每秒速度衰减；drag  空气阻力（1/秒，速度往风速靠）；radius  碰撞粗细（米）
    dftl     定长修正回馈到速度的比例（0..1，Müller 的 DFTL，越大越不「拖泥」，太大会抖）
    inertia  线性惯性比例 0..1（游戏弹簧骨骼常见的 inertia 项）：根部加速 / 刹车时链条只感受这个比例，
             其余当场跟着根部变速。1 = 纯物理（冲刺起步会把头发往上甩成鸡冠）；主角头发 0.25 左右
    """

    def __init__(self, n=8, length=0.3, count=1, rest=None, stiff=(300.0, 10.0), damping=1.0, drag=3.0,
                 gravity=GRAVITY, radius=0.012, max_speed=40.0, step_len=0.03, min_sub=3, max_sub=16,
                 teleport=3.0, ground=0.005, dftl=0.85, x_hint=(1.0, 0.0, 0.0), inertia=1.0):
        self.n, self.K = int(n), int(count)
        m = self.n - 1
        self.length = np.broadcast_to(np.asarray(length, np.float64), (self.K,)).copy()
        self.seg = self.length / m
        if rest is None:
            r = np.zeros((self.K, m, 3))
            r[..., 2] = 1.0
        else:
            r = np.broadcast_to(np.asarray(rest, np.float64), (self.K, m, 3)).copy()
        self.rest = _unit(r)
        s0, s1 = float(stiff[0]), float(stiff[1])
        f = np.arange(m) / max(m - 1, 1)
        self.k = s0 * (max(s1, 1e-6) / max(s0, 1e-6)) ** f              # (m,) 每节的硬度
        self.g = np.asarray(gravity, np.float64)
        self.damping, self.drag, self.radius = float(damping), float(drag), float(radius)
        self.max_speed, self.step_len, self.min_sub, self.max_sub = float(max_speed), float(step_len), int(min_sub), int(max_sub)
        self.teleport, self.ground, self.dftl = float(teleport), ground, float(dftl)
        self.x_hint = np.asarray(x_hint, np.float64)
        self.inertia = float(np.clip(inertia, 0.0, 1.0))
        self.x = None
        self.xp = None
        self.t = 0.0
        self._prev = None
        self._u_prev = np.zeros((self.K, 3))
        self._h_last = None
        self.last_substeps = 0

    def _rot(self, root_dir=None, root_rot=None):
        """锚点坐标系 (count,3,3)。规则写死、不猜：
        root_rot（矩阵）：(3,3) / (4,4) 全部共用，(count,3,3) / (count,4,4) 逐根。
        root_dir（方向）：(3,) 全部共用，(count,3) 逐根。
        旧写法兼容：root_dir 也收矩阵，但只认没有歧义的形状——(4,4)、(count,3,3)、(count,4,4)，以及
        count≠3 时的 (3,3)。count=3 时 (3,3) 一律当逐根方向；三根共用一个矩阵请走 root_rot。
        形状对不上直接报错。"""
        K = self.K
        if root_rot is not None:
            R = np.asarray(root_rot, np.float64)
            if R.shape[-2:] == (4, 4):
                R = R[..., :3, :3]
            if R.shape == (3, 3) or R.shape == (K, 3, 3):
                return np.broadcast_to(R, (K, 3, 3))
            raise ValueError('root_rot 形状 %s 不对：给 (3,3)/(4,4)，或逐根 (%d,3,3)/(%d,4,4)' % (R.shape, K, K))
        if root_dir is None:
            raise ValueError('Chain.step 要给 root_dir（方向）或 root_rot（矩阵）')
        D = np.asarray(root_dir, np.float64)
        if D.shape == (3,) or D.shape == (K, 3):
            return _frames_from_dirs(np.broadcast_to(D, (K, 3)), self.x_hint)
        if D.shape in ((4, 4), (K, 4, 4)):
            return np.broadcast_to(D[..., :3, :3], (K, 3, 3))
        if D.shape == (K, 3, 3) or (D.shape == (3, 3) and K != 3):
            return np.broadcast_to(D, (K, 3, 3))
        raise ValueError('root_dir 形状 %s 对不上 count=%d：方向给 (3,) 或 (%d,3)；矩阵请用 root_rot=' % (D.shape, K, K))

    def reset(self):
        self.x = None
        self._prev = None
        self._u_prev = np.zeros((self.K, 3))
        self._h_last = None

    def settle(self, root_pos, root_dir=None, capsules=None, wind=None, frames=24, dt=1 / 24, root_rot=None):
        """开拍前预跑，跑完速度清零、时间回到 0。"""
        self.t = -frames * dt
        for _ in range(frames):
            out = self.step(dt, root_pos, root_dir, capsules, wind, root_rot=root_rot)
        self.xp = self.x.copy()
        self._u_prev = np.zeros((self.K, 3))
        self.t = 0.0
        return out

    def step(self, dt, root_pos, root_dir=None, capsules=None, wind=None, t=None, root_rot=None):
        """root_pos (3,) 或 (count,3)；root_dir 方向 (3,) / (count,3)；或者 root_rot 矩阵 (3,3) / (4,4) / (count,3,3)。
        返回 count=1 且 root_pos 是 (3,) 时 (n,3)，否则 (count,n,3)。"""
        if t is not None:
            self.t = float(t) - dt
        rp_in = np.asarray(root_pos, np.float64)
        if rp_in.shape not in ((3,), (self.K, 3)):
            raise ValueError('root_pos 形状 %s 对不上 count=%d：给 (3,) 或 (%d,3)' % (rp_in.shape, self.K, self.K))
        single = rp_in.ndim == 1
        rp = np.broadcast_to(rp_in, (self.K, 3)).copy()
        rd = np.einsum('kab,kib->kia', self._rot(root_dir, root_rot), self.rest)   # (K,m,3) 世界里的静止朝向
        caps = caps_array(capsules)
        if self.x is None:                                                      # 第一次：按静止形状摆直
            x = np.zeros((self.K, self.n, 3))
            x[:, 0] = rp
            for i in range(1, self.n):
                x[:, i] = x[:, i - 1] + rd[:, i - 1] * self.seg[:, None]
            self.x, self.xp = x, x.copy()
            self._prev = (rp.copy(), rd.copy(), caps.copy())
            self._u_prev = np.zeros((self.K, 3))
        rp0, rd0, caps0 = self._prev
        if caps0.shape != caps.shape:
            caps0 = caps
        dr = np.sqrt(((rp - rp0) ** 2).sum(1))
        if dr.max() > self.teleport:
            sh = (rp - rp0)[:, None, :]
            self.x += sh
            self.xp += sh
            rp0, rd0, caps0 = rp, rd, caps
            dr = dr * 0
            self._u_prev = np.zeros((self.K, 3))
        disp = float(dr.max())
        disp = max(disp, float((np.sqrt(((rd - rd0) ** 2).sum(-1)) * self.length[:, None]).max()))
        if len(caps):
            disp = max(disp, float(np.sqrt(((caps[:, :6] - caps0[:, :6]).reshape(-1, 3) ** 2).sum(1)).max()))
        n = int(np.clip(np.ceil(disp / self.step_len), self.min_sub, self.max_sub))
        h = dt / n
        if self._h_last is not None and abs(h - self._h_last) > 1e-12:      # 子步长变了：位移差按比例换算（同 Cloth）
            self.xp = self.x - (self.x - self.xp) * (h / self._h_last)
        self._h_last = h
        u_now = (rp - rp0) / dt
        if self.inertia < 1.0:                                                  # 惯性比例：根部速度变化的 (1 − inertia) 份当场给整根
            self.xp[:, 1:] -= ((1.0 - self.inertia) * (u_now - self._u_prev) * h)[:, None, :]
        self._u_prev = u_now
        self.last_substeps = n
        for s in range(n):
            a = (s + 1) / n
            self._substep(h, rp0 + (rp - rp0) * a, _unit(rd0 + (rd - rd0) * a), caps0 + (caps - caps0) * a, wind)
        self._prev = (rp.copy(), rd.copy(), caps.copy())
        out = self.x.copy()
        return out[0] if (single and self.K == 1) else out

    def _ftl(self, x):
        """定长：从根往梢逐节拉回段长（follow the leader），返回每个点被挪了多少。"""
        corr = np.zeros_like(x)
        for i in range(1, self.n):
            d = x[:, i] - x[:, i - 1]
            ln = np.sqrt((d * d).sum(1))
            nx = x[:, i - 1] + d * (self.seg / np.maximum(ln, 1e-9))[:, None]
            corr[:, i] = nx - x[:, i]
            x[:, i] = nx
        return corr

    def _substep(self, h, root, dirs, caps, wind):
        x, xp = self.x, self.xp
        v = (x - xp) * np.exp(-self.damping * h)
        sp2 = (v * v).sum(-1)
        vmax = self.max_speed * h
        over = sp2 > vmax * vmax
        if over.any():
            v[over] *= (vmax / np.sqrt(sp2[over]))[:, None]
        acc = np.broadcast_to(self.g, x.shape).copy()
        if self.drag > 0:
            w = wind_at(wind, x.reshape(-1, 3), self.t).reshape(x.shape)
            acc += self.drag * (w - v / h)
        tgt = x[:, :-1] + dirs * self.seg[:, None, None]                      # 每节想回到的位置：父点 + 静止朝向 × 段长
        acc[:, 1:] += self.k[None, :, None] * (tgt - x[:, 1:])
        xn = x + v + acc * (h * h)
        xn[:, 0] = root
        corr = self._ftl(xn)
        if len(caps):
            body = xn[:, 1:].reshape(-1, 3)
            new, hit, _, _, _ = push_out(body, caps, self.radius)
            if hit.any():
                xn[:, 1:] = new.reshape(self.K, self.n - 1, 3)
                self._ftl(xn)
                new, hit, _, _, _ = push_out(xn[:, 1:].reshape(-1, 3), caps, self.radius)
                xn[:, 1:] = new.reshape(self.K, self.n - 1, 3)
        if self.ground is not None:
            xn[:, 1:, 2] = np.maximum(xn[:, 1:, 2], self.ground + self.radius)
        nxp = x.copy()
        if self.dftl > 0:                                                      # DFTL：下一个点被拽回的量回馈给速度
            nxp[:, :-1] += self.dftl * corr[:, 1:]
        self.xp = nxp
        self.x = xn
        self.t += h


# ---------------------------------------------------------------- 链条 → 能渲的网格

class StrandMesh:
    """把 count 根、每根 n 个点的链条变成固定顶点数的管子（kind='tube'）或扁带（kind='ribbon'）。
    拓扑只建一次：template() 给 pk.add(..., dyn=True)，每帧 verts(pts) 给 pk.dyn。
    radius (根, 梢) 管子半径；width (根, 梢) 扁带宽度；也可以给 (n,) 逐点数组。seg 管子一圈几个点。"""

    def __init__(self, n, count=1, kind='tube', radius=(0.02, 0.004), width=(0.05, 0.01), seg=6):
        self.n, self.count, self.kind, self.seg = int(n), int(count), kind, int(seg)
        if kind == 'tube':
            _, f1 = G._rings_to_mesh(np.zeros((self.n, self.seg, 3)), True, True)
            self.per = self.n * self.seg + 2
            r = np.asarray(radius, np.float64)
            self.r = np.linspace(r[0], r[1], self.n) if r.size == 2 and self.n != 2 else np.broadcast_to(r, (self.n,)).copy()
            self.r = np.maximum(self.r, 0.0015)
            ang = np.linspace(0, 2 * np.pi, self.seg, endpoint=False)
            self._cs = np.cos(ang)[None, :, None]
            self._sn = np.sin(ang)[None, :, None]
        elif kind == 'ribbon':
            n_ = self.n
            f1 = []
            for i in range(n_ - 1):
                f1 += [(i, i + 1, n_ + i + 1), (i, n_ + i + 1, n_ + i)]
            f1 = np.array(f1)
            self.per = 2 * n_
            wd = np.asarray(width, np.float64)
            self.w = np.linspace(wd[0], wd[1], n_) if wd.size == 2 and n_ != 2 else np.broadcast_to(wd, (n_,)).copy()
        else:
            raise ValueError(kind)
        self.f = np.concatenate([f1 + k * self.per for k in range(self.count)]).astype(np.int32)

    def template(self):
        return G.mesh(np.zeros((self.count * self.per, 3)), self.f, True)

    def verts(self, pts, side=None):
        """pts (n,3) 或 (count,n,3) → (V,3) float32。side：管子起始朝向 / 扁带横向展开的方向提示，
        (3,) 或 (count,3)；给锚点的一根轴（比如头的左右轴），每帧一致就不会拧来拧去。"""
        P = np.asarray(pts, np.float64).reshape(self.count, self.n, 3)
        T = _unit(np.gradient(P, axis=1))
        sd = np.broadcast_to(np.asarray((0.0, 0.0, 1.0) if side is None else side, np.float64), (self.count, 3))
        if self.kind == 'ribbon':
            # 横向 = side 在切线垂面上的投影；带子某处正好顺着 side 走（投影太短）时，改用上一点的横向
            # 平行移过来（两者按投影长短平滑过渡），整根都和 side 平行时退到任取一根垂直轴——带子不会塌成一条线
            across = np.zeros_like(P)
            prev = None
            for i in range(self.n):
                t = T[:, i]
                a = sd - t * (sd * t).sum(1, keepdims=True)
                na = np.sqrt((a * a).sum(1, keepdims=True))
                a = a / np.maximum(na, 1e-12)
                if prev is None:                                                # 第一点的备用方向：任取一根不平行的轴
                    alt = np.cross(t, np.array([1.0, 0.0, 0.0]))
                    alt = np.where((alt * alt).sum(1, keepdims=True) < 0.1, np.cross(t, np.array([0.0, 1.0, 0.0])), alt)
                else:                                                           # 之后：上一点的横向平行移过来
                    alt = prev - t * (prev * t).sum(1, keepdims=True)
                    alt = np.where((alt * alt).sum(1, keepdims=True) < 1e-8, np.cross(t, np.array([0.0, 0.0, 1.0])), alt)
                alt = _unit(alt)
                if prev is not None:                                            # 投影翻了面就跟着翻回来，带子不拧半圈
                    a = np.where((a * alt).sum(1, keepdims=True) < 0, -a, a)
                else:
                    alt = np.where((alt * a).sum(1, keepdims=True) < 0, -alt, alt)
                wgt = np.clip((na - 0.05) / 0.25, 0.0, 1.0)
                c = _unit(wgt * a + (1 - wgt) * alt)
                across[:, i] = c
                prev = c
            a = P + across * self.w[None, :, None] / 2
            b = P - across * self.w[None, :, None] / 2
            return np.concatenate([a, b], axis=1).reshape(-1, 3).astype(np.float32)
        x = np.cross(sd, T[:, 0])
        bad = (x * x).sum(1) < 1e-8
        if bad.any():
            x[bad] = np.cross(np.array([1.0, 0.0, 0.0]), T[bad, 0])
        x = _unit(x)
        rings = np.zeros((self.count, self.n, self.seg, 3))
        for i in range(self.n):                                                 # 平行移动标架，圈不会拧
            t = T[:, i]
            x = _unit(x - t * (x * t).sum(1, keepdims=True))
            y = np.cross(t, x)
            rings[:, i] = P[:, i, None, :] + self.r[i] * (self._cs * x[:, None, :] + self._sn * y[:, None, :])
        V = np.concatenate([rings.reshape(self.count, self.n * self.seg, 3), P[:, :1], P[:, -1:]], axis=1)
        return V.reshape(-1, 3).astype(np.float32)
