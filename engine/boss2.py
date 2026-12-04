"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

1 分钟版第 6–8 段：AI 盒子、盒子雨（盒子堆）、合体大怪、漂在水面上的「新」盒子。纯 numpy，不碰 Blender。

分镜：shots/MIN_STORYBOARD.md 第 6、7、8 段；数据源 shots/min_plan.py（PILE_AT、BOSS_AT、HERO_POPPED）。

编号（min_plan 分给本模块 116–129，写法照 ids.py 的规矩：样式写在本模块 STYLES，add_to 时 ids.register）：
  116–119  盒子·黑壳 4 色（12-03 起 black：整体涂黑、只有很亮的面出几道白排线，棱和外轮廓是白线；原来是白壳 tone）：
           挨着的盒子自动分到不同号，盒子和盒子之间才有分界线；盒盖也从这 4 个号里取
  120      盒子·内壁（纯黑，不出白排线）：盖子掀开后看得见的里面；12-03 起黑壳盒子的「新」贴纸也用这个号（黑底、外沿白线，
           不是橙的「新」写白字）
  121      「新」贴纸底（white：永远留白）：12-03 起只有漂盒子（FloatBox）用；十二角爆炸贴纸，「新」字贴这块
  122 / 123 大怪·白件 甲 / 乙（tone，门槛压低，几乎全白）：转白以后的手机壳、摄像机、二维码牌、稿纸层（甲乙交替）
  124      大怪·贴字面（white）：转白以后的二维码牌面、稿纸顶页（「改」贴这里）
  125      大怪·手机屏（纯黑）：怒眼、99+、裂纹都贴这里
  126 / 127 飞散的稿纸 甲 / 乙（tone）：连环爆时从两条胳膊里炸出来的纸（≤ 15 张）
  128–129  （12-03 起）漂盒子·白壳 甲 / 乙：第 8 段漂着的「新」盒子（FloatBox）还是原来的白壳，样式照抄原来的 117 / 119
  转白以前（刚从水里冒回来、正在飞的时候）用的是道具原来的样子，编号就是 props.py 的 90–95（同一种样式）。
  发光体（盒子里的光、转白以前摄像机的小灯）编号 0，只进光层。

坐标约定：世界 Z 朝上、米。盒子、大怪的局部坐标都是：原点在底面中心，**+X 是正面**（「AI」大字、「新」贴纸、
  大怪的脸都朝 +X），从正面看 +Y 是右手边。yaw（度）= 绕 Z 转多少；要正面对着某一点用 props.yaw_to(pos, 那一点)。

用法（镜头的 build 里；完整例子 shots/t_boss2.py）：
  import boss2 as B
  box = B.AIBox('ai1', size=0.6, light=True).add_to(pk)          # 第 6 段砸在他面前的那个，盒子里能发光
  info = box.place(pk, f, pos=(0.74, 0, 0), yaw=-60, lid=lid_deg, light=k)
  rain = B.BoxRain().add_to(pk)                                     # 盒子雨：12 个，落点先按格子摆好
  infos = rain.place(pk, f, t0=第一个落地的帧, shake=抖, grow=长)    # 落、叠、抖、长
  boss = B.Boss2(rain, src=dict(...)).add_to(pk)                    # 合体大怪：盒子用的就是盒子雨那 12 个
  bi = boss.place(pk, f, boxes=u, arms=u, chest=u, head=u, cam=u, white=w, sway=s, roar=r, look=点)
  boss.plan_blast(f0, kw=那一帧给 place 的参数, fx=特效集, sp=水花, wt=世界时间函数)   # 连环爆，之后照常 place
  fb = B.FloatBox('nb', size=0.5).add_to(pk); fb.place(pk, f, (x, y), t=世界秒, sink=0..1, squash=1)
  pk.extra 里存 B.slim(info)（去掉矩阵、转成列表）。
镜头的 draw 里：
  B.draw_box(cv, P, info, accent=是不是那个唯一的橙「新」)       # 「AI」大字 + 「新」贴纸（贴图暂时用 over.text 出，见 tex_*）
  B.draw_box_light(cv, info, k)                                   # 盒子里冒出来的橙光（光柱 + 光晕），可以再加 B.face_glow 照他的脸
  B.draw_boss(cv, P, bi, eyes='angry', badge=1, crack=0)          # 怒眼、99+、「改」、二维码
  B.draw_waterline(cv, info)                                      # 和水面相交处的白色水线圈（盒子、大怪的腿、漂着的盒子）

随机数一律固定种子；同一组参数出两次一模一样。所有时间都是镜头自己的帧号（f）或世界时间（t，秒），见各函数说明。
"""
import zlib
import numpy as np
import cv2
import geom as G
import comp
from brand import ON_ACCENT, BOX_HOT, accent_mask
import ids
import props as PR
from fx import GRAV
from mobs import bevel_box

FPS = 24.0
ACCENT = comp.ACCENT
FIRE = tuple(float(c) ** 1.65 for c in ACCENT)     # 光层里的橙（叠回画面、出完辉光正好落回柿子橙，同 fx.FIRE）

# ================================================================ 编号与样式

ID_BOX = (116, 117, 118, 119)
ID_BOX_IN = 120
ID_STICKER = 121
ID_W_A, ID_W_B, ID_W_FACE, ID_W_SCREEN = 122, 123, 124, 125
ID_SHEET_A, ID_SHEET_B = 126, 127
ID_FLOAT = (128, 128, 129, 129)      # 12-03：漂盒子（FloatBox）的壳 / 盖按 color 取这里（color=1 → 壳 128、盖 129，同原来的 117 / 119）
ID_STK_DARK = ID_BOX_IN              # 12-03：黑壳盒子的「新」贴纸用内壁那个号（纯黑、不出白排线，外沿描白线；贴纸和内壁碰不到一起）
ID_GLOW = 0

# 12-03 第 6 段返修（盲测：「满屏都是白箱子」「怼脸特写白花花一片」）：盒子壳从白壳排线（tone，亮面全白）改成黑壳（black）：
# 整体涂黑，只有受光很亮的面（t_mid 以上）出几道白色长排线；外轮廓、棱线压在黑上自动画成白线；「AI」「新」由 draw_box 换成白字。
# 第 6、7 段共用（盒子堆、大怪身上的盒子）；第 8 段漂着的「新」盒子改用 ID_FLOAT，还是原来的白壳。
# 门槛实测（M6C 近景）：盒子受光一般 0.5–1.1，被盒子里的灯照着的盖子内侧到 1.8 以上；t_mid 0.6 时近景的盖子又是满满一片白线，
# 定成 2.2：基本不出白排线，只剩白棱、白轮廓和白字（「黑底白线」），近景里他的脸最亮。
_BOX_DARK = dict(fill='black', t_lit=3.2, t_mid=2.2, t_dark=0.08, crease=1.0)
STYLES = {
    116: dict(name='盒子·黑壳1', hatch=38.0, **_BOX_DARK),
    117: dict(name='盒子·黑壳2', hatch=52.0, **_BOX_DARK),
    118: dict(name='盒子·黑壳3', hatch=24.0, **_BOX_DARK),
    119: dict(name='盒子·黑壳4', hatch=64.0, **_BOX_DARK),
    ID_BOX_IN: dict(name='盒子·内壁', fill='black', t_lit=9.0, crease=0.0),
    ID_STICKER: dict(name='盒子·「新」贴纸（白，漂盒子用）', fill='white', outline=1.0, crease=0.0),
    128: dict(name='漂盒子·白壳甲', fill='tone', hatch=52.0, t_lit=0.42, t_mid=0.22, t_dark=0.08, crease=0.9),
    129: dict(name='漂盒子·白壳乙', fill='tone', hatch=64.0, t_lit=0.42, t_mid=0.22, t_dark=0.08, crease=0.9),
    ID_W_A: dict(name='大怪·白件甲', fill='tone', hatch=40.0, t_lit=0.30, t_mid=0.13, t_dark=0.04, crease=0.8),
    ID_W_B: dict(name='大怪·白件乙', fill='tone', hatch=56.0, t_lit=0.30, t_mid=0.13, t_dark=0.04, crease=0.8),
    ID_W_FACE: dict(name='大怪·贴字面', fill='white', outline=1.0, crease=0.0),
    ID_W_SCREEN: dict(name='大怪·手机屏', fill='black', t_lit=9.0, crease=0.0),
    ID_SHEET_A: dict(name='飞散的稿纸甲', fill='tone', hatch=20.0, t_lit=0.32, t_mid=0.15, t_dark=0.05, crease=0.6),
    ID_SHEET_B: dict(name='飞散的稿纸乙', fill='tone', hatch=70.0, t_lit=0.32, t_mid=0.15, t_dark=0.05, crease=0.6),
}
DARK_IDS = frozenset(i for i, s in STYLES.items() if s.get('fill') == 'black' and i in ID_BOX + (ID_STK_DARK, ID_STICKER))   # 黑壳 / 黑贴纸：上面的字画白的


def apply(pk):
    """把本模块全部样式（和 props.py 的 90–95）登记进场景包。add_to 会自动调。"""
    PR.apply(pk)
    ids.register(pk, STYLES)


# ================================================================ 小工具：缓动、四元数、矩阵拆分

def _c01(x):
    return float(np.clip(x, 0.0, 1.0))


def _sm(u):
    return float(G.smooth(_c01(u)))


def _eo(u, p=2.0):
    return float(G.ease_out(_c01(u), p))


def _ei(u, p=2.0):
    return float(G.ease_in(_c01(u), p))


def back_out(u, s=1.4):
    """0 → 冲过 1 一点 → 1（s=1.4 冲过约 8%）。"""
    u = _c01(u) - 1.0
    return float(1 + (s + 1) * u ** 3 + s * u ** 2)


def _q_of(R):
    """3×3 旋转 → 四元数 (w, x, y, z)。"""
    m = np.asarray(R, np.float64)
    tr = m[0, 0] + m[1, 1] + m[2, 2]
    if tr > 0:
        s = np.sqrt(tr + 1.0) * 2
        q = (0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s)
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = ((m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s)
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = ((m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s)
    else:
        s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = ((m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s)
    q = np.array(q, np.float64)
    return q / np.linalg.norm(q)


def _R_of(q):
    w, x, y, z = np.asarray(q, np.float64) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def _slerp(a, b, t):
    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    d = float(a @ b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + (b - a) * t
        return q / np.linalg.norm(q)
    th = np.arccos(np.clip(d, -1, 1))
    return (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.sin(th)


def _split(M):
    """4×4（旋转 × 缩放，无剪切）→ (位置, 3×3 旋转, 三个缩放)。"""
    M = np.asarray(M, np.float64)
    A = M[:3, :3]
    s = np.linalg.norm(A, axis=0)
    R = A / np.maximum(s, 1e-9)
    if np.linalg.det(R) < 0:
        R[:, 2] *= -1
        s[2] *= -1
    return M[:3, 3].copy(), R, s


def _R4(R3):
    m = np.eye(4)
    m[:3, :3] = R3
    return m


def _blend_xf(M0, M1, u, c_local=(0, 0, 0), arc=0.0, spin=None):
    """两个摆法之间插值：绕零件局部的 c_local 点走，中心走直线再往上拱 arc 米；旋转走球面插值；缩放线性。
    spin=(轴, 度)：路上额外绕世界轴转一圈半圈（到 u=1 时转完、回正）。"""
    c = np.asarray(c_local, np.float64)
    p0, R0, s0 = _split(M0)
    p1, R1, s1 = _split(M1)
    c0 = G.xform(np.asarray(M0), c)
    c1 = G.xform(np.asarray(M1), c)
    u = float(u)
    q = _slerp(_q_of(R0), _q_of(R1), u)
    R = _R_of(q)
    if spin is not None:
        R = G.R_axis(spin[0], spin[1] * u * (1 - u) * 4.0)[:3, :3] @ R
    s = s0 + (s1 - s0) * u
    cc = c0 + (c1 - c0) * u + np.array([0, 0, arc * 4.0 * u * (1 - u)])
    return G.T(cc) @ _R4(R) @ G.S(s) @ G.T(-c)


def _rng(*salt):
    return np.random.default_rng([abs(int(x)) % (2 ** 31) for x in salt])


def _seed(name):
    return zlib.crc32(str(name).encode('utf-8'))


def slim(x):
    """info → 能存进 pk.extra 的东西：去掉 4×4 矩阵 M / Mw / mats（盒子的 Mb 留着，画水线要用），numpy 转列表，小数留 4 位。"""
    if isinstance(x, dict):
        return {k: slim(v) for k, v in x.items() if k not in ('M', 'Mw', 'mats')}
    if isinstance(x, (list, tuple)):
        return [slim(v) for v in x]
    if isinstance(x, np.ndarray):
        return np.round(x.astype(np.float64), 4).tolist() if x.dtype.kind == 'f' else x.tolist()
    if isinstance(x, (np.floating,)):
        return round(float(x), 5)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


# ================================================================ 穿插检查：有向包围盒（OBB）
# 一个 OBB = (中心 (…,3), 三根轴 (…,3,3)（列是单位向量）, 三个半长 (…,3))。前面的「…」可以是任意批量维，一次算很多对。

def obb(M, lo, hi):
    """局部坐标里的轴对齐盒 [lo, hi]（三个数）经 4×4 M（旋转 × 缩放，无剪切）放到世界 → OBB。"""
    M = np.asarray(M, np.float64)
    lo, hi = np.asarray(lo, np.float64), np.asarray(hi, np.float64)
    A = M[..., :3, :3]
    n = np.linalg.norm(A, axis=-2)
    ax = A / np.maximum(n[..., None, :], 1e-12)
    c = np.einsum('...ij,j->...i', A, (lo + hi) / 2) + M[..., :3, 3]
    return c, ax, (hi - lo) / 2 * n


def obb_depth(a, b):
    """两个（或两批）OBB 的穿插深度（米）：> 0 = 穿进去多深（沿最省的那根分离轴），<= 0 = 没碰到（离多远的下界）。
    a、b 的批量维可以广播。15 根分离轴（各自 3 根 + 两两叉乘 9 根），叉乘退化的轴跳过。"""
    ca, Aa, ea = (np.asarray(x, np.float64) for x in a)
    cb, Ab, eb = (np.asarray(x, np.float64) for x in b)
    shp = np.broadcast_shapes(ca.shape[:-1], Aa.shape[:-2], ea.shape[:-1], cb.shape[:-1], Ab.shape[:-2], eb.shape[:-1])
    La = np.swapaxes(np.broadcast_to(Aa, shp + (3, 3)), -1, -2)        # 每行一根轴
    Lb = np.swapaxes(np.broadcast_to(Ab, shp + (3, 3)), -1, -2)
    ea = np.broadcast_to(ea, shp + (3,))
    eb = np.broadcast_to(eb, shp + (3,))
    Lx = np.cross(La[..., :, None, :], Lb[..., None, :, :]).reshape(shp + (9, 3))
    nx = np.linalg.norm(Lx, axis=-1)
    Lx = Lx / np.maximum(nx[..., None], 1e-12)
    L = np.concatenate([La, Lb, Lx], axis=-2)                          # (…,15,3)
    valid = np.concatenate([np.ones(shp + (6,), bool), nx > 1e-6], axis=-1)
    d = np.broadcast_to(cb - ca, shp + (3,))
    ra = np.sum(np.abs(np.einsum('...kj,...ij->...ki', L, La)) * ea[..., None, :], -1)
    rb = np.sum(np.abs(np.einsum('...kj,...ij->...ki', L, Lb)) * eb[..., None, :], -1)
    s = ra + rb - np.abs(np.einsum('...kj,...j->...k', L, d))
    return np.where(valid, s, np.inf).min(-1)


def _quad_dir(p0, p1, p2, p3, normal):
    """一个四边形的两个三角形，按要的法线方向定绕向。"""
    n = np.cross(np.subtract(p1, p0), np.subtract(p2, p0))
    if float(n @ np.asarray(normal, np.float64)) < 0:
        return [p0, p3, p2, p1]
    return [p0, p1, p2, p3]


def _quads_mesh(quads, smooth=False):
    v, f = [], []
    for q in quads:
        b = len(v)
        v += [tuple(p) for p in q]
        f += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
    return G.mesh(v, f, smooth)


# ================================================================ AI 盒子：网格（边长 1 的单位盒子，摆的时候乘 size）

BOX_H = 0.92             # 盒身高（盖上盖子后总高 ≈ 1.0，看着是个方盒子）
BOX_T = 0.055            # 壁厚、底厚
LID_T = 0.075            # 盖子厚
LID_O = 0.028            # 盖子四周比盒身大出去多少
HINGE = np.array((-0.5 - LID_O, 0.0, BOX_H))       # 盖子的转轴：后沿（−X 那边）顶上；lid 角度越大前沿抬得越高
STK = dict(y=0.30, z=0.69, r=0.175, tilt=14.0, n=12, inner=0.78, d=0.014)   # 「新」贴纸：正面右上角，十二角爆炸形
STK_X = 0.5 + 0.002                                # 贴纸背面贴在正面上
LAMP_LOCAL = np.array((0.0, 0.0, BOX_H - 0.10))    # 盒子里的点光（壁挡住四周，只往上照）
LAMP_E = 0.75            # light=1 时点光强度（1 米处正对受光 0.75；他脸离盒口约 0.6 米时受光约 2）
GLOW_POWER = 1.5         # light=1 时盒口那块发光板的强度（再高辉光会冲成黄色）
# 「AI」字放哪（贴字面上的比例：从左到右 u、从上到下 v）：正面避开右上角的贴纸，其余三面居中
AI_RECT = dict(front=(0.10, 0.40, 0.90, 0.93), side=(0.12, 0.18, 0.88, 0.86))


HINGE_YAW = dict(back=0.0, left=90.0, front=180.0, right=-90.0)


def lid_matrix(lid, hinge='back'):
    """盖子（单位盒子坐标）掀开 lid 度的矩阵；hinge 选转轴那条边。盖子是正方形，绕 Z 转过去再转回来就换了一条边。"""
    h = HINGE_YAW[hinge] if isinstance(hinge, str) else float(hinge)
    return G.R('Z', h) @ G.T(HINGE) @ G.R('Y', -float(lid)) @ G.T(-HINGE) @ G.R('Z', -h)


def _tray():
    """盒身：开口朝上的厚壁方盒（外面 5 个面 + 口沿），和盒子里面（4 面内壁 + 底）分成两块网格。"""
    a, b, H, T = 0.5, 0.5 - BOX_T, BOX_H, BOX_T
    out = []
    out.append(_quad_dir((-a, -a, 0), (a, -a, 0), (a, a, 0), (-a, a, 0), (0, 0, -1)))
    for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if nx:
            q = [(nx * a, -a, 0), (nx * a, a, 0), (nx * a, a, H), (nx * a, -a, H)]
        else:
            q = [(-a, ny * a, 0), (a, ny * a, 0), (a, ny * a, H), (-a, ny * a, H)]
        out.append(_quad_dir(*q, (nx, ny, 0)))
    # 口沿：外框和内框之间的四条梯形
    O = [(-a, -a), (a, -a), (a, a), (-a, a)]
    I = [(-b, -b), (b, -b), (b, b), (-b, b)]
    for i in range(4):
        j = (i + 1) % 4
        out.append(_quad_dir((O[i][0], O[i][1], H), (O[j][0], O[j][1], H), (I[j][0], I[j][1], H), (I[i][0], I[i][1], H),
                             (0, 0, 1)))
    shell = _quads_mesh(out)
    ins = []
    for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):        # 内壁法线朝盒子中间
        if nx:
            q = [(nx * b, -b, T), (nx * b, b, T), (nx * b, b, H), (nx * b, -b, H)]
        else:
            q = [(-b, ny * b, T), (b, ny * b, T), (b, ny * b, H), (-b, ny * b, H)]
        ins.append(_quad_dir(*q, (-nx, -ny, 0)))
    ins.append(_quad_dir((-b, -b, T), (b, -b, T), (b, b, T), (-b, b, T), (0, 0, 1)))
    return shell, _quads_mesh(ins)


def _lid():
    w = 1.0 + 2 * LID_O
    return bevel_box(w, w, LID_T, 0.014, center=(0, 0, BOX_H + LID_T / 2))


def _star(n, r_out, r_in, d):
    """十二角爆炸贴纸：在 YZ 平面里（法线朝 +X），中心在原点，背面在 x=0、正面在 x=d。"""
    ring = []
    for k in range(2 * n):
        a = np.pi * k / n + np.pi / 2
        r = r_out if k % 2 == 0 else r_in
        ring.append((r * np.cos(a), r * np.sin(a)))
    v, f = [], []
    for x, nrm in ((d, 1.0), (0.0, -1.0)):
        c = len(v)
        v.append((x, 0.0, 0.0))
        for y, z in ring:
            v.append((x, y, z))
        m = len(ring)
        for k in range(m):
            a, b = c + 1 + k, c + 1 + (k + 1) % m
            tri = (c, a, b)
            n_ = np.cross(np.subtract(v[a], v[c]), np.subtract(v[b], v[c]))
            f.append(tri if n_[0] * nrm > 0 else (c, b, a))
    m = len(ring)
    for k in range(m):
        y0, z0 = ring[k]
        y1, z1 = ring[(k + 1) % m]
        q = _quad_dir((0, y0, z0), (0, y1, z1), (d, y1, z1), (d, y0, z0), (0, (y0 + y1) / 2, (z0 + z1) / 2))
        b = len(v)
        v += q
        f += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
    return G.mesh(v, f, False)


def _sticker_mesh():
    return _star(STK['n'], STK['r'], STK['r'] * STK['inner'], STK['d'])


STK_M = G.T((STK_X, STK['y'], STK['z'])) @ G.R('X', STK['tilt'])     # 贴纸在单位盒子上的摆法（往右歪一点）
STK_FIRST = 0.24          # 第一个 AI 盒子（全片唯一的橙「新」）建议的贴纸半径（边长的倍数）：0.6 米的盒子字高约 0.17 米
STK_LID = 0.48            # 贴在盖子上时默认的贴纸半径（FloatBox 用）。12-02 第二轮 0.36 → 0.48（盖子半宽 0.528，放得下）：
                          # 第 8 段俯拍里 0.5 米的漂盒子「新」字高 45 像素以上（半尺寸，实测见 boss2.md）


def _stk_m(r=None, on='front'):
    """贴纸（单位盒子坐标里）的摆法：r = 十二角外接圆半径（边长的倍数），on = 'front' 正面右上角（往右歪 14°）/ 'lid' 盖子顶面正中
    （字头朝盒子背面，从正面上方看是正的；这时矩阵要乘在盖子的矩阵上）。r 变大时正面那张往左下挪，四个角不出正面。"""
    r = STK['r'] if r is None else float(r)
    k = r / STK['r']
    if on == 'lid':
        return G.T((0.0, 0.0, BOX_H + LID_T + 0.002)) @ G.R('Y', -90.0) @ G.S((1.0, k, k))
    dy = dz = max(r - STK['r'], 0.0) * 1.0
    return G.T((STK_X, STK['y'] - dy, STK['z'] - dz)) @ G.R('X', STK['tilt']) @ G.S((1.0, k, k))


def _stk_quad(Ms):
    """贴纸的外接正方形（贴「新」用）：贴纸自己坐标里的四个角经 Ms 变到单位盒子 / 盖子坐标。"""
    r = STK['r'] * 1.02
    x = STK['d'] + 0.003
    return G.xform(Ms, np.array([(x, -r, r), (x, r, r), (x, r, -r), (x, -r, -r)]))


def _ai_front(r=None):
    """正面「AI」那块（贴字面比例 u0, v0, u1, v1）：贴纸越大，「AI」越往左下让。"""
    r = STK['r'] if r is None else float(r)
    if r <= STK['r'] + 1e-6:
        return AI_RECT['front']
    e = r - STK['r']
    return (0.10 - 0.06 * min(e / 0.065, 1.0), 0.40 + 2.15 * e, 0.90 - 1.6 * e, 0.93 + 0.03 * min(e / 0.065, 1.0))


def _glow_plate():
    w = 1.0 - 2 * BOX_T - 0.03
    return G.box(w, w, 0.012, center=(0, 0, BOX_H - 0.07))


_MESH = {}


def _mesh(key):
    if key not in _MESH:
        if key in ('box.shell', 'box.inside'):
            sh, ins = _tray()
            _MESH['box.shell'], _MESH['box.inside'] = sh, ins
        elif key == 'box.lid':
            _MESH[key] = _lid()
        elif key == 'box.sticker':
            _MESH[key] = _sticker_mesh()
        elif key == 'box.glow':
            _MESH[key] = _glow_plate()
        elif key == 'sheet':
            _MESH[key] = G.box(1.0, 1.0, 0.02, center=(0, 0, 0.01))
        else:
            raise KeyError(key)
    return _MESH[key]


# 单位盒子上的几块贴字面（盒子局部、单位尺寸），四个角：从正面看 左上、右上、右下、左下
_E = 0.004


def _face_local(side):
    a, H = 0.5 + _E, BOX_H
    if side == 'front':
        return np.array([(a, -0.5, H), (a, 0.5, H), (a, 0.5, 0), (a, -0.5, 0)])
    if side == 'back':
        return np.array([(-a, 0.5, H), (-a, -0.5, H), (-a, -0.5, 0), (-a, 0.5, 0)])
    if side == 'right':           # +Y 那面（从那边看过去，左手是 +X）
        return np.array([(0.5, a, H), (-0.5, a, H), (-0.5, a, 0), (0.5, a, 0)])
    if side == 'left':            # −Y 那面
        return np.array([(-0.5, -a, H), (0.5, -a, H), (0.5, -a, 0), (-0.5, -a, 0)])
    raise KeyError(side)


def _sticker_local():
    r = STK['r'] * 1.02
    c = np.array((STK_X + STK['d'] + 0.003, STK['y'], STK['z']))
    a = np.radians(STK['tilt'])
    right = np.array((0, np.cos(a), np.sin(a)))
    up = np.array((0, -np.sin(a), np.cos(a)))
    return np.array([c - right * r + up * r, c + right * r + up * r, c + right * r - up * r, c - right * r - up * r])


SIDES = ('front', 'right', 'back', 'left')


# ================================================================ AI 盒子

class AIBox:
    """AI 盒子：开口朝上的厚壁方盒（白壳排线上墨、里面纯黑）+ 一块能掀开的盖子（后沿是转轴）+ 正面右上角一张十二角「新」贴纸。
    AIBox(name, size=0.6, color=0, light=False, sticker=True)
      size    边长（米）；盖上盖子总高约等于 size。「掀开里面又是一个小一号的」：里面那个 size 取外面的 0.72 倍左右。
      color   白壳用 116–119 里的第几个（0–3）；盖子自动用另一个号。挨着的盒子给不同的 color 才有分界线（BoxRain 自动分）。
      light   True：盒子里放一块发光板 + 一盏只往上照的点光（盖子掀开才透出来，照亮掀盖人的脸）。要用光的盒子才开（每个多一盏灯）。
      sticker False：不要「新」贴纸；True = 默认大小（十二角外接圆半径 = 边长 × 0.175）；给数字 = 半径是边长的几倍（12-02 加）。
              第一个 AI 盒子（全片唯一橙的「新」）建议 sticker=STK_FIRST（0.24）：近景读得出（见 boss2.md 实测），「AI」自动往左下让。
      sticker_on 'front'（默认，正面右上角）/ 'lid'（盖子顶面正中，俯拍时用；FloatBox 默认这个）（12-02 加）
    摆：place(pk, f, pos=(x, y[, z]), yaw=0, rise=1, squash=1, lid=0, light=0, tilt=(0, 0), k=1, M=None) -> info
      pos     底面中心（世界）；rise 0 = 整个在水下（这一帧不摆）、1 = 完全冒出（同 props）；squash 压扁（底面不动、横向略胀）
      lid     盖子掀开多少度（0 = 盖好，110 左右 = 掀到后面立着，最多 170）
      hinge   盖子的转轴在哪条边：'back'（默认，背面那条边，往后掀）/ 'front' / 'left'（−Y）/ 'right'（+Y）。
              谁来掀，转轴就放在离他远的那条边（盖子往外翻，光才照得到他的脸，盖子也不会挡在他脸前）
      light   盒子里的光 0..1（只有 light=True 的盒子有用）；盖子盖着时光被挡住，不用手动关
      tilt    (往前栽多少度, 往右歪多少度)：漂在水上晃、被砸歪用
      k       整体再缩放多少倍（大怪身上的盒子比堆里的大）
      M       直接给 4×4（盒子局部，单位米 → 世界，可以带缩放）；给了就不管 pos / yaw / rise / squash / tilt / k
    info（世界坐标）：base 底面中心、center、top（盖子顶面中心，盖好时）、mouth（盒口中心）、height、size（这一帧的边长）、
      faces{front,right,back,left}（四面贴字面四个角）、ai{同上}（「AI」字该占的那块，已经避开贴纸）、sticker（贴纸外接正方形四个角）、
      up（盒子自己的 +Z 方向）、ids{shell, lid, sticker}、lid、light、shown、Mb（单位盒子 → 世界，画水线用）。"""
    KIND = 'aibox'
    ID_SHELLS = ID_BOX          # 壳和盖按 color 从这 4 个号里取（12-03：FloatBox 换成 ID_FLOAT，还是白壳）
    ID_STK = ID_STK_DARK        # 「新」贴纸的号（12-03：黑贴纸；FloatBox 还是白贴纸 ID_STICKER）

    def __init__(self, name, size=0.6, color=0, light=False, sticker=True, sticker_on='front'):
        self.name = str(name)
        self.key = 'boss2.box.' + self.name
        self.s = float(size)
        self.color = int(color) % 4
        self.lid_color = (self.color + 2) % 4
        self.has_light = bool(light)
        self.has_sticker = bool(sticker)
        self.stk_r = STK['r'] if isinstance(sticker, bool) else float(sticker)
        assert sticker_on in ('front', 'lid'), sticker_on
        self.stk_on = sticker_on if self.has_sticker else 'front'
        self.stk_m = _stk_m(self.stk_r, self.stk_on)
        self.ai_rect = dict(front=_ai_front(self.stk_r if self.stk_on == 'front' else None), side=AI_RECT['side'])

    def recolor(self, color, lid_color=None):
        """add_to 之前改颜色（BoxRain 分色用）。"""
        self.color = int(color) % 4
        self.lid_color = (self.color + 2) % 4 if lid_color is None else int(lid_color) % 4
        return self

    @property
    def ids(self):
        return dict(shell=self.ID_SHELLS[self.color], lid=self.ID_SHELLS[self.lid_color], sticker=self.ID_STK, inside=ID_BOX_IN)

    def n(self, part):
        return self.key + '.' + part

    def add_to(self, pk):
        apply(pk)
        i = self.ids
        pk.add(self.n('shell'), _mesh('box.shell'), id=i['shell'], mesh_key='boss2.box.shell')
        pk.add(self.n('inside'), _mesh('box.inside'), id=ID_BOX_IN, mesh_key='boss2.box.inside')
        pk.add(self.n('lid'), _mesh('box.lid'), id=i['lid'], mesh_key='boss2.box.lid')
        if self.has_sticker:
            pk.add(self.n('sticker'), _mesh('box.sticker'), id=i['sticker'], mesh_key='boss2.box.sticker')
        if self.has_light:
            pk.add(self.n('glow'), _mesh('box.glow'), id=ID_GLOW, glow=True, shadow=False, mesh_key='boss2.box.glow')
            pk.point(self.n('lamp'))
        return self

    def height(self, k=1.0):
        return self.s * k * (BOX_H + LID_T)

    def matrix(self, pos=(0, 0, 0), yaw=0.0, rise=1.0, squash=1.0, tilt=(0.0, 0.0), k=1.0):
        """盒子局部（单位米、原点在底面中心）→ 世界。和 props 一样：rise<1 往水下沉、squash 压扁时横向略胀。"""
        p = np.zeros(3)
        p[:len(pos)] = np.asarray(pos, np.float64)[:3]
        h = self.height(k) * squash
        dz = -(h + PR.SINK_PAD) * (1.0 - rise)
        b = 1.0 + PR.BULGE * (1.0 - squash)
        Rt = G.R('Y', tilt[0]) @ G.R('X', -tilt[1])
        return G.T(p + (0, 0, dz)) @ G.R('Z', yaw) @ Rt @ G.S((k * b, k * b, k * squash))

    def unit(self, Mw):
        """盒子局部（米）→ 世界 的矩阵，换成单位盒子 → 世界（乘上边长）。"""
        return np.asarray(Mw, np.float64) @ G.S(self.s)

    def place(self, pk, f, pos=(0, 0, 0), yaw=0.0, rise=1.0, squash=1.0, lid=0.0, light=0.0, tilt=(0.0, 0.0), k=1.0,
              M=None, hinge='back'):
        Mw = self.matrix(pos, yaw, rise, squash, tilt, k) if M is None else np.asarray(M, np.float64)
        shown = bool(M is not None or rise > 0)
        Mb = self.unit(Mw)
        lid = float(np.clip(lid, 0.0, 170.0))
        Ml = Mb @ lid_matrix(lid, hinge)
        lk = float(max(light, 0.0)) if self.has_light else 0.0
        if shown:
            pk.xf(f, self.n('shell'), Mb)
            pk.xf(f, self.n('inside'), Mb)
            pk.xf(f, self.n('lid'), Ml)
            if self.has_sticker:
                pk.xf(f, self.n('sticker'), (Ml if self.stk_on == 'lid' else Mb) @ self.stk_m)
            if self.has_light and lk > 0:
                pk.xf(f, self.n('glow'), Mb)
                pk.glow(f, self.n('glow'), FIRE, GLOW_POWER * lk)
                sc = float(np.linalg.norm(Mb[:3, 0]))
                pk.point_at(f, self.n('lamp'), G.xform(Mb, LAMP_LOCAL), LAMP_E * lk * max(sc / 0.6, 0.4))
        return self.info(Mb, lid, lk, shown, Ml, hinge)

    def info(self, Mb, lid=0.0, light=0.0, shown=True, Ml=None, hinge='back'):
        """不摆进场景包，只算 info（Mb = 单位盒子 → 世界）。"""
        Mb = np.asarray(Mb, np.float64)
        if Ml is None:
            Ml = Mb @ lid_matrix(lid, hinge)
        X = lambda p: G.xform(Mb, p)
        faces = {s: X(_face_local(s)) for s in SIDES}
        ai = {s: _fit_rect(faces[s], self.ai_rect['front' if s == 'front' else 'side']) for s in SIDES}
        sz = float(np.linalg.norm(Mb[:3, 0]))
        up = G.norm(Mb[:3, 2])
        return dict(kind='aibox', name=self.name, shown=bool(shown), base=X((0, 0, 0)), center=X((0, 0, BOX_H / 2)),
                    top=X((0, 0, BOX_H + LID_T)), mouth=X((0, 0, BOX_H)), height=float(np.linalg.norm(Mb[:3, 2]) * (BOX_H + LID_T)),
                    size=sz, faces=faces, ai=ai, sticker=(G.xform(Ml if self.stk_on == 'lid' else Mb, _stk_quad(self.stk_m)) if self.has_sticker else None),
                    lid_tip=G.xform(Ml @ G.R('Z', HINGE_YAW.get(hinge, 0.0) if isinstance(hinge, str) else float(hinge)),
                                    (0.5 + LID_O, 0, BOX_H + LID_T)), up=up, ids=self.ids, lid=float(lid),
                    light=float(light), Mb=Mb)

    def nest_matrix(self, outer_info, lift=0.0, yaw=0.0):
        """把这个（小一号的）盒子放进 outer_info 那个盒子里：底面坐在外盒的内底上，再往上抬 lift 米（冒出盒口用），
        朝向跟外盒一样再转 yaw 度。返回给 place(M=...) 的矩阵。"""
        Mb = np.asarray(outer_info['Mb'], np.float64)
        p, R, s = _split(Mb)
        floor = G.xform(Mb, (0, 0, BOX_T))
        return G.T(floor + R[:, 2] * lift) @ _R4(R) @ G.R('Z', yaw)


def _fit_rect(face, rect):
    """贴字面上的一块（比例），返回四个角；画字时再按字的宽高比在里面居中缩放（见 _fit_tex）。"""
    from day_ui import sub_quad
    return sub_quad(face, rect)


# ================================================================ 盒子雨（盒子堆）

# 默认落点：相对 anchor（第 6 段他站的地方 HOME），格距 0.74 米；(格 x, 格 y, 压在第几个上面（-1 = 落在水面）, 边长, yaw)
# 镜头在 −Y 往 +Y 看、他面朝 +X：j=−1 那一排离镜头最近（挡住他的腿），(1, 0) 留给第一个 AI 盒子（不在雨里）。
# yaw 都在 −90° 上下：盒子正面（「新」贴纸、「AI」）朝 −Y = 朝主机位，盖子往 +Y 那边掀。换机位就换 yaw（cells 参数）。
PITCH = 0.74
# 12-02：底层挨着的 0–5 号歪角收到 ±1° 以内（原来差 6–8°，盖子比盒身宽一圈，角上互相压进 1.5–3.6 厘米）；位置、堆中心不变
PILE_CELLS = [
    (0, -1, -1, 0.70, -89.3),     # 0 他正前（镜头这边）：挡住他的腿
    (-1, -1, -1, 0.68, -90.8),    # 1 小号埋在这里
    (-1, 0, -1, 0.70, -89.4),     # 2 他身后（画面上在他左边）
    (-1, 1, -1, 0.68, -90.7),     # 3 大号埋在这里
    (0, 1, -1, 0.70, -89.2),      # 4 他背后
    (1, 1, -1, 0.68, -90.8),      # 5 中号埋在这里
    (2, 0, -1, 0.66, -85.0),      # 6 第一个 AI 盒子右边
    (-2, 0, -1, 0.64, -95.0),     # 7 最左边
    (-1, 0, 2, 0.62, -84.0),      # 8 压在 2 上
    (0, 1, 4, 0.62, -96.0),       # 9 压在 4 上
    (2, 0, 6, 0.58, -94.0),       # 10 压在 6 上
    (-0.68, 0.68, 8, 0.60, -80.0),  # 11 最顶上：横跨 8 和 9（避开他的头），落下来之前先砸在他头上
]
PILE_ORDER = [0, 4, 2, 6, 1, 5, 3, 7, 8, 9, 10, 11]   # 落地先后（下面的先落）
HEAD_HIT = 11                                          # 这一个先砸他的头再弹到落点
HERO_HEAD_TOP = 1.60                                   # 他站直时头顶柿子多高（hero 实测 1.594）；砸头那一下盒子底停在这里

# 三只小机器人站直时的尺寸（mobs.Bot 实测，12-02，idle、天线不走弹簧）：身体顶、天线球心离脚底多高
BOT_TOP = dict(big=0.771, mid=0.642, small=0.511)
BOT_BALL = dict(big=0.914, mid=0.760, small=0.605)
BOT_CELL = dict(small=1, big=3, mid=5)                 # 埋在哪个盒子里
LAND_BULGE = 0.04                                      # 落地压扁那一帧横向最多胀开 4 厘米（每边 2 厘米），挨着的盒子最多蹭进 2 厘米


class BoxRain:
    """盒子雨：不超过 12 个大盒子，落点先按格子摆好（PILE_CELLS），按 PILE_ORDER 的先后从天上掉下来、翻着落、落地压扁回弹，
    下面的先落、上面的后落，所以不会穿插。落完是一堆：把站在 anchor 的他埋到胸口，三只（站在 bury()['bots'] 给的位置）只剩天线。
    BoxRain(name='rain', anchor=(0, 0), cells=PILE_CELLS, order=PILE_ORDER, head_hit=HEAD_HIT, seed=5, light=())
      anchor   他站的地方（世界 x, y）；所有落点相对它
      light    哪几个盒子里要能发光（编号列表；「手从盒子堆里伸出去掀下一个盒子」那个可以开）
    时间：place(pk, f, t0=第一个落地的帧, dt=每隔几帧落一个, fall=从多高掉, fall_frames=掉几帧, ...)
      第 k 个（按 order）在 t0 + k·dt 帧落地；砸头的那个先在 (落地 − hop) 帧砸到他头顶，再弹 hop 帧落到自己的位置。
      shake 0..1 整堆抖（每 2 帧换一下；12-02 起 = 整堆一起平移 ±2 厘米 + 每个盒子自己往上跳 0–3.5 厘米 ×（0.6 + 0.6·底面高/1.4），
            最上层自己最多跳约 4.1 厘米，再加上垫在下面那个跳的；压在上面的至少跟着下面的跳，不会穿插）；
      grow 0..1 整堆往上长（竖着拉长 1.6 倍、横向 1.15 倍，叠法不变，不会穿插）；
      （place 没有 t 参数：抖用帧号 f）lids={i: 度 或 (度, 转轴边)} 掀某几个盒子的盖（转轴边见 AIBox.place 的 hinge）；
      lights={i: 0..1}；hide=(i, ...) 这一帧不摆哪几个。
    返回 12 个 info（还没掉进画面的是 None）。
    bury(grow, shake, f[, t0, dt]) -> 这一帧他和三只该在哪（跟着盒子堆抖、长、落地压扁走；见函数说明）；
    warp(grow, shake, f, on=None) -> 盒子堆这一帧的整体变换，不在雨里的东西（第一个 AI 盒子和套在里面的）乘上它就跟着堆走；
    top_z(x, y, grow) -> 那一点盒子堆顶多高；land(i) 第 i 个落地帧。
    落地压扁那一帧盒子横向最多胀开 LAND_BULGE（每边 2 厘米），挨着的盒子会蹭进去 2 厘米以内、只有 1 帧（自查时可以忽略）。"""

    beat_of = None      # （12-03 返修 1）抖的拍子：None = int(f // 2)（照旧）；给一个 f → 第几拍 的函数就按它（提速后按成片帧数拍子）

    def __init__(self, name='rain', anchor=(0.0, 0.0), cells=None, order=None, head_hit=HEAD_HIT, seed=5, light=()):
        self.name = str(name)
        self.anchor = np.asarray(anchor, np.float64)[:2]
        self.cells = list(PILE_CELLS if cells is None else cells)
        assert len(self.cells) <= 12, '盒子雨不超过 12 个'
        self.order = list(PILE_ORDER if order is None else order)
        self.head_hit = head_hit
        self.seed = int(seed)
        n = len(self.cells)
        # 落点（世界）：底面中心、边长、yaw
        self.rest = []
        for i, (cx, cy, on, sz, yaw) in enumerate(self.cells):
            z = 0.0 if on < 0 else self.rest[on]['top']
            xy = self.anchor + np.array([cx, cy]) * PITCH
            self.rest.append(dict(xy=xy, z=float(z), size=float(sz), yaw=float(yaw), top=float(z + sz * (BOX_H + LID_T))))
        self._check()
        colors = self._colors()
        self.boxes = [AIBox('%s%d' % (self.name, i), self.rest[i]['size'], light=(i in tuple(light))).recolor(*colors[i])
                      for i in range(n)]
        rng = _rng(self.seed, 11)
        self.spin = []                    # 每个盒子下落时翻滚的轴和角度（落地时转回 0）
        for i in range(n):
            a = rng.uniform(0, 2 * np.pi)
            self.spin.append((np.array([np.cos(a), np.sin(a), rng.uniform(-0.3, 0.3)]), float(rng.uniform(70, 150)),
                              float(rng.uniform(-40, 40))))
        cen = np.mean([r['xy'] for r in self.rest], axis=0)
        self.center = np.array([cen[0], cen[1], 0.0])
        # 谁压在谁上面（抖的时候上面的跟着下面的一起跳，不会压进去）
        self.sup = {i: [j for j in range(n) if j != i and self.rest[i]['z'] >= self.rest[j]['top'] - 1e-3
                        and self._sat(self._rect(i, 0.06), self._rect(j, 0.06))] for i in range(n)}
        self._zorder = sorted(range(n), key=lambda i: self.rest[i]['z'])

    # ---- 落点检查和分色
    def _rect(self, i, pad=0.0):
        r = self.rest[i]
        h = r['size'] / 2 + pad
        a = np.radians(r['yaw'])
        R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        return r['xy'] + (np.array([[-h, -h], [h, -h], [h, h], [-h, h]]) @ R.T)

    @staticmethod
    def _sat(A, B):
        """两个凸四边形（俯视）有没有重叠。"""
        for P in (A, B):
            for k in range(4):
                e = P[(k + 1) % 4] - P[k]
                n = np.array([-e[1], e[0]])
                a, b = A @ n, B @ n
                if a.max() <= b.min() + 1e-9 or b.max() <= a.min() + 1e-9:
                    return False
        return True

    def _zover(self, i, j):
        a, b = self.rest[i], self.rest[j]
        return a['z'] < b['top'] - 1e-6 and b['z'] < a['top'] - 1e-6

    def _check(self):
        n = len(self.rest)
        for i in range(n):
            for j in range(i + 1, n):
                if self._zover(i, j) and self._sat(self._rect(i), self._rect(j)):
                    raise ValueError('盒子雨落点穿插：%d 和 %d' % (i, j))

    def _touch(self, i, j):
        """'side' 挨着放 / 'stack' j 压在 i 上 / None。"""
        a, b = self.rest[i], self.rest[j]
        near = self._sat(self._rect(i, 0.06), self._rect(j, 0.06))
        if not near:
            return None
        if abs(b['z'] - a['top']) < 1e-3:
            return 'stack'
        if abs(a['z'] - b['top']) < 1e-3:
            return 'under'
        if self._zover(i, j):
            return 'side'
        return None

    def _colors(self):
        """给每个盒子的壳和盖各分一个号（116–119），挨着的壳不同号、挨着的盖不同号、自己的壳和盖不同号、压在上面的壳和下面的盖不同号。"""
        n = len(self.rest)
        rel = {(i, j): self._touch(i, j) for i in range(n) for j in range(n) if i != j}
        sol = [None] * n

        def ok(i, c, l):
            if c == l:
                return False
            for j in range(i):
                cj, lj = sol[j]
                t = rel[(i, j)]
                if t == 'side' and (c == cj or l == lj):
                    return False
                if t == 'stack' and l == cj:       # j 压在 i 上
                    return False
                if t == 'under' and c == lj:       # i 压在 j 上
                    return False
            return True

        def go(i):
            if i == n:
                return True
            for c in range(4):
                for l in ((c + 2) % 4, (c + 1) % 4, (c + 3) % 4):
                    if ok(i, c, l):
                        sol[i] = (c, l)
                        if go(i + 1):
                            return True
            return False

        assert go(0), '盒子分色失败'
        return sol

    def add_to(self, pk):
        for b in self.boxes:
            b.add_to(pk)
        return self

    # ---- 时间表
    def land(self, i, t0=0.0, dt=2.2):
        """第 i 个盒子落到自己位置的帧。"""
        return float(t0) + dt * self.order.index(i)

    def _times(self, i, t0, dt, fall_frames, hop):
        fl = self.land(i, t0, dt)
        if i == self.head_hit:
            fv = fl
            fl = fv + hop
            return fv - fall_frames, fv, fl
        return fl - fall_frames, None, fl

    # ---- 一个盒子这一帧的矩阵（盒子局部米 → 世界）
    def rest_matrix(self, i, grow=0.0, shake=0.0, f=0, t=0.0):
        r = self.rest[i]
        M = G.T((r['xy'][0], r['xy'][1], r['z'])) @ G.R('Z', r['yaw'])
        return self._post(i, M, grow, shake, f)

    def _beat(self, f):
        """抖到第几拍（每拍换一次随机）：默认每 2 帧一拍；设了 beat_of 就按它。"""
        return int(f // 2) if self.beat_of is None else int(self.beat_of(f))

    def jolt(self, f, shake=1.0):
        """整堆一起晃的那一下（世界平移，米）：盒子堆抖的时候，埋在里面的他也加上这一下，才跟着堆走。"""
        if shake <= 0:
            return np.zeros(3)
        rng = _rng(self.seed, self._beat(f), 78)
        return np.array([rng.uniform(-1, 1) * 0.02, rng.uniform(-1, 1) * 0.02, 0.0]) * float(shake)

    def hop(self, i, f, shake=1.0):
        """第 i 个盒子这一帧往上跳多高（米，只往上）：自己跳的 + 垫在它下面那个跳的（压在上面的跟着下面的走）。"""
        if shake <= 0:
            return 0.0
        h = {}
        for j in self._zorder:
            own = _rng(self.seed, j, self._beat(f), 77).uniform(0.0, 0.035) * (0.6 + 0.6 * self.rest[j]['z'] / 1.4)
            h[j] = own * float(shake) + max([h[k] for k in self.sup[j]] or [0.0])
            if j == i:
                return h[j]
        return h[i]

    def warp(self, grow=0.0, shake=0.0, f=0, on=None):
        """盒子堆这一帧的整体变换（世界 → 世界的 4×4）：先抖（整堆一起平移 jolt，再加第 on 个盒子往上跳的 hop），
        再长（以堆中心为准横向 ×(1 + 0.15·grow)、竖向 ×(1 + 0.6·grow)）。
        不在雨里、但要跟着盒子堆走的东西（第一个 AI 盒子和套在里面的、埋着的三只）：
          这一帧的矩阵 = rain.warp(grow, shake, f, on=装着它 / 垫着它的那个盒子) @ 不抖不长时的矩阵
          on=None：站在水面上的（第一个 AI 盒子、他），只跟整堆平移和长，不往上跳。"""
        W = np.eye(4)
        if shake > 0:
            W = G.T(self.jolt(f, shake) + (0, 0, self.hop(on, f, shake) if on is not None else 0.0))
        if grow > 0:
            c = self.center
            g = float(grow)
            W = G.T(c) @ G.S((1 + 0.15 * g, 1 + 0.15 * g, 1 + 0.6 * g)) @ G.T(-c) @ W
        return W

    def _post(self, i, M, grow, shake, f):
        """抖、长。12-02 改：抖 = 整堆一起平移（jolt，±2 厘米）+ 每个盒子只往上跳（hop，压在上面的至少跟着下面的跳），
        不再各自乱转乱移（原来叠着的盒子会压进下面那个 2–7 厘米）。"""
        return self.warp(grow, shake, f, on=i) @ M

    def matrix(self, i, f, t0=0.0, dt=2.2, fall=4.6, fall_frames=9.0, hop=5.0, grow=0.0, shake=0.0, head=None):
        """第 i 个盒子第 f 帧：(盒子局部米 → 世界 的矩阵, 阶段)。阶段：None 还没出现 / 'fall' / 'hit' 砸头后弹 / 'land' 刚落地压扁 / 'rest'。
        head：砸头的那一点（世界，盒子底面中心停在这里）；不给 = anchor 上方 HERO_HEAD_TOP。"""
        r = self.rest[i]
        fd, fv, fl = self._times(i, t0, dt, fall_frames, hop)
        if f < fd:
            return None, None
        axis, ang, yaw0 = self.spin[i]
        end = np.array([r['xy'][0], r['xy'][1], r['z']])
        if fv is not None:
            hd = np.array([self.anchor[0], self.anchor[1], HERO_HEAD_TOP]) if head is None else np.asarray(head, np.float64)
        if f < (fv if fv is not None else fl):                      # 往下掉：按重力加速，越接近落点翻得越少
            a = (f - fd) / fall_frames
            tgt = hd if fv is not None else end
            p = tgt + np.array([0, 0, fall * (1 - a * a)])
            w = 1 - _sm(a) ** 0.8
            M = G.T(p) @ G.R('Z', r['yaw'] + yaw0 * w) @ G.T((0, 0, r['size'] / 2)) @ G.R_axis(axis, ang * w) @ \
                G.T((0, 0, -r['size'] / 2))
            return self._post(i, M, grow, shake, f), 'fall'
        if fv is not None and f < fl:                               # 砸在头上，往落点弹一下（翻半圈以内）
            b = (f - fv) / max(fl - fv, 1e-3)
            p = hd + (end - hd) * b + np.array([0, 0, 0.35 * 4 * b * (1 - b)])
            tw = 25.0 * np.sin(np.pi * b)
            M = G.T(p) @ G.R('Z', r['yaw']) @ G.T((0, 0, r['size'] / 2)) @ G.R('Y', -tw) @ G.T((0, 0, -r['size'] / 2))
            return self._post(i, M, grow, shake, f), 'hit'
        a = f - fl                                                  # 落地：压扁回弹
        sq = 1.0
        if a < 4:
            sq = float(np.interp(a, [0, 1, 2, 3, 4], [0.78, 1.07, 0.97, 1.01, 1.0]))
        b = 1.0 + min(PR.BULGE * (1.0 - sq), LAND_BULGE / r['size'])   # 12-02：落地横向胀开每边不超过 2 厘米
        M = G.T(end) @ G.R('Z', r['yaw']) @ G.S((b, b, sq))
        return self._post(i, M, grow, shake, f), ('land' if a < 4 else 'rest')

    def place(self, pk, f, t0=0.0, dt=2.2, fall=4.6, fall_frames=9.0, hop=5.0, grow=0.0, shake=0.0, lids=None,
              lights=None, hide=(), head=None):
        out = []
        for i, b in enumerate(self.boxes):
            if i in hide:
                out.append(None)
                continue
            M, ph = self.matrix(i, f, t0, dt, fall, fall_frames, hop, grow, shake, head)
            if M is None:
                out.append(None)
                continue
            lv = (lids or {}).get(i, 0.0)
            lv, hg = (lv if isinstance(lv, (tuple, list)) else (lv, 'back'))
            info = b.place(pk, f, M=M, lid=lv, light=(lights or {}).get(i, 0.0), hinge=hg)
            info['phase'] = ph
            info['index'] = i
            out.append(info)
        return out

    def events(self, t0=0.0, dt=2.2, hop=5.0):
        """每个盒子的关键帧（给声音、水花用）：[(帧, '砸头' / '落地', 第几个, 落点世界坐标)]，按帧排好。"""
        ev = []
        for i in range(len(self.rest)):
            fd, fv, fl = self._times(i, t0, dt, 9.0, hop)
            if fv is not None:
                ev.append((fv, '砸头', i, np.array([self.anchor[0], self.anchor[1], HERO_HEAD_TOP])))
            r = self.rest[i]
            ev.append((fl, '落地', i, np.array([r['xy'][0], r['xy'][1], r['z']])))
        return sorted(ev, key=lambda e: e[0])

    def top_z(self, x, y, grow=0.0):
        """世界点 (x, y) 正上方盒子堆的顶有多高（不在任何盒子上方 = 0）。grow 同 place。"""
        best = 0.0
        g = float(grow)
        c = self.center
        sx, sz = 1 + 0.15 * g, 1 + 0.6 * g
        q = np.array([c[0] + (x - c[0]) / sx, c[1] + (y - c[1]) / sx])
        for i in range(len(self.rest)):
            R = self._rect(i)
            inside = True
            for k in range(4):
                e = R[(k + 1) % 4] - R[k]
                w = q - R[k]
                if e[0] * w[1] - e[1] * w[0] < 0:
                    inside = False
                    break
            if inside:
                best = max(best, self.rest[i]['top'])
        return best * sz

    def bury(self, grow=0.0, shake=0.0, f=0, t0=None, dt=2.2, **fall):
        """埋好时他和三只该在哪（12-02 起跟着盒子堆走：盒子堆抖、长的时候每帧调一次，用这一帧的数摆）：
          grow, shake, f  同 place；不给 = 盒子全部落完、不抖不长时的位置（和 12-02 之前一样）
          t0, dt, **fall  给了 t0 就按 place 的时间表算装它那个盒子这一帧的真实矩阵（落地压扁那几帧盒子变矮，三只跟着往下压，
                          身体不会从压扁的盖子里戳出来）；这时 f 必须是真实帧号。盒子还没落地时三只照原样站在水面上（pos 的 z = 0）。
          hero:  pos 他站的地方（anchor 跟着整堆平移和长；z 恒为 0），chest 他身边盒子顶这一帧的高度（他胸口芯片 0.72 米，头顶 1.38 米）
          bots:  {big/mid/small: pos=(x, y, z), box=埋在第几个, yaw, covered=盒子落下来没有}：
                 z 是脚底高度（可以是负的，沉进水里；也可以是正的，悬在盒子里面看不见），身体顶比盖住它的盒子顶低 3 厘米以上，
                 天线球心比盒子顶高约 6 厘米 = 只露天线。摆的时候要给 ground=z（DayBot.place 的参数），不然它会被推回水面；
                 天线不要走弹簧（落地那一下弹簧会把球往下甩 6 厘米，天线有 3 帧看不见）。
                 yaw：斜 45° 摆（两只手对着盒子的对角，大号的手才不会从盒壁戳出来）。
                 盒子堆抖、长的时候三只必须每帧按这里给的位置摆（盒子长高 1.6 倍，不跟着走的话天线全没进盒子、大号从盒壁戳出来）。
          first: 第一个 AI 盒子留给它的位置（他正前方 +X 一格，跟着整堆平移和长），盒子雨不会落在这里。
                 第一个 AI 盒子（和套在里面的）的矩阵用 warp(grow, shake, f) @ 原矩阵 跟着走。"""
        W0 = self.warp(grow, shake, f)
        tops = {}
        for k in range(len(self.rest)):
            if t0 is None:
                M = self.rest_matrix(k, grow, shake, f)
            else:
                M, ph = self.matrix(k, f, t0, dt, grow=grow, shake=shake, **fall)
                if M is None or ph in ('fall', 'hit'):
                    tops[k] = None
                    continue
            tops[k] = (G.xform(M, (0, 0, 0)), G.xform(M, (0, 0, self.rest[k]['size'] * (BOX_H + LID_T))))
        hp = G.xform(W0, (self.anchor[0], self.anchor[1], 0.0))
        chest = max([tops[k][1][2] for k in (0, 2, 4) if tops.get(k)] or [0.0])
        out = dict(hero=dict(pos=(float(hp[0]), float(hp[1])), chest=float(chest)), bots={})
        for key, cell in BOT_CELL.items():
            r = self.rest[cell]
            if tops.get(cell) is None:
                out['bots'][key] = dict(pos=(float(r['xy'][0]), float(r['xy'][1]), 0.0), box=cell, yaw=float(r['yaw'] + 135.0),
                                        covered=False)
                continue
            base, top = tops[cell]
            z = top[2] + 0.06 - BOT_BALL[key]
            assert BOT_TOP[key] + z <= top[2] - 0.03 + 1e-6, key
            out['bots'][key] = dict(pos=(float(base[0]), float(base[1]), round(float(z), 3)), box=cell,
                                    yaw=float(r['yaw'] + 135.0), covered=True)
        fp = G.xform(W0, (*(self.anchor + np.array([1.0, 0.0]) * PITCH), 0.0))
        out['first'] = (float(fp[0]), float(fp[1]))
        return out


# ================================================================ 道具整体缩放（props 的类没有 k 参数，这里包一层）

def prop_matrix(prop, pos, yaw=0.0, rise=1.0, squash=1.0, k=1.0, **act):
    """props 道具的 root 再整体放大 k 倍（底面中心不动）。给 place_prop 用。"""
    p = np.zeros(3)
    p[:len(pos)] = np.asarray(pos, np.float64)[:3]
    h = prop.height(**act) * squash * k
    dz = -(h + PR.SINK_PAD) * (1.0 - rise)
    b = 1.0 + PR.BULGE * (1.0 - squash)
    return G.T(p + (0, 0, dz)) @ G.R('Z', yaw) @ G.S((k * b, k * b, k * squash))


def place_prop(pk, f, prop, M, t=0.0, **act):
    """把任何一个 props 道具（已 add_to）按任意 4×4（道具局部 → 世界，可以带缩放）摆进第 f 帧，返回和 prop.place 一样的 info。
    例：B.place_prop(pk, f, phone, B.prop_matrix(phone, (2, 0), yaw=-90, k=3.0), buzz=1, t=t)"""
    loc = prop._pose(t, **act)
    for part, Mp in loc.items():
        pk.xf(f, prop.n(part), np.asarray(M) @ Mp)
    prop._glow(pk, f, **act)
    return prop._info(np.asarray(M, np.float64), loc, True, **act)


# ================================================================ 合体大怪

# 盒子在大怪身上的位置（大怪局部：原点在两脚中间的水面，+X 朝前）：(x, y, 底面高, 边长, yaw)
# 腿：每条三个小一点的盒子；身子：三排、每排两个大盒子。叠法和间距都核过不穿插（见 _check_slots）。
# 12-02：身子左右两个盒子的间距从 ±0.47 拉到 ±0.485、歪角从 ±1–1.5° 收到 ±0.5°（盖子比盒身宽出一圈，原来左右两个盖子互相压进 5 毫米）
BOSS_SLOTS = [
    (0.02, 0.42, 0.00, 0.54, 3.0), (-0.01, -0.42, 0.00, 0.54, -2.0),      # 腿：最下
    (0.00, 0.43, 0.54, 0.50, -2.0), (0.02, -0.41, 0.54, 0.50, 3.0),       # 腿：中
    (0.01, 0.41, 1.04, 0.46, 2.0), (-0.01, -0.43, 1.04, 0.46, -3.0),      # 腿：上（顶在 1.50）
    (0.00, 0.485, 1.50, 0.88, 0.5), (0.01, -0.485, 1.50, 0.88, -0.5),     # 身子：下排
    (0.02, 0.485, 2.38, 0.86, -0.5), (0.00, -0.485, 2.38, 0.86, 0.5),     # 身子：中排（二维码牌贴在这一排正面）
    (0.00, 0.485, 3.24, 0.82, 0.5), (0.02, -0.485, 3.24, 0.82, -0.5),     # 身子：上排（肩膀，顶在 4.06）
]
BOSS_HIP = 1.50          # 身子从这里往前倾
BOSS_TOP = 4.06          # 身子顶（脖子）
LEAN_PIVOT = 0.27        # 身子前倾时绕腿最前沿那条线转（往后仰绕最后沿），身子底才不会压进腿顶
PHONE_K = 3.0            # 手机头放大多少倍（高 1.5 米、宽 0.78 米）
PHONE_DEPTH = 2.6        # 手机头再加厚多少倍（不然侧面看是一张纸）
ARM_K = 1.5              # 稿纸胳膊放大多少倍（粗 0.51 米）
ARM_H = 1.0              # 稿纸胳膊（放大前）多长：放大后 1.5 米
QR_K = 1.15              # 二维码护心镜放大多少倍（牌子 1.03 米见方）
CAM_K = 2.4              # 肩上的摄像机放大多少倍（高约 1.0 米、连镜头长 1.26 米）。12-02 从 2.0 加大
SHOULDER = np.array((0.10, 1.27, 3.78))            # 左肩（+Y），右肩把 y 取负。12-02 从 (0.10, 0.98, 3.86) 往外、往下挪：胳膊里侧离身子留 2 厘米以上
CAM_AT = np.array((0.0, 1.00, BOSS_TOP))           # 摄像机坐在左肩上（后半截压在肩膀盒子顶上、前半截伸出去），离手机转头扫过的范围 4 厘米以上
CAM_YAW = 75.0                                     # 12-02 从 28° 改成 75°：镜头朝外（左边），主机位看到侧面（机身 + 镜头筒 + 提手上一颗灯）
CHEST_AT = np.array((0.54, 0.0, 2.66))             # 护心镜牌子中心。12-02 从 x=0.45 往前挪：牌子背面离盒子盖沿 3 厘米、牌面离盒面 12 厘米
NECK = np.array((0.0, 0.0, BOSS_TOP))
HERO_H = 1.594           # 他站直时到头顶柿子的高度（hero.py 实测 'stiff' / H.POSES['stand']；到发顶 1.375）
BOSS_H = BOSS_TOP + PR.PH_H * PHONE_K               # 大怪总高 5.56 米 ≈ 他的 3.5 倍
ARM_REST = np.array((0.38, 0.32, -0.87))           # 胳膊垂着的方向（左臂；右臂 y 取负）
ARM_ROAR = np.array((0.72, 0.30, -0.62))           # 吼的时候胳膊往前下方伸（12-02：原来往前平举，低机位看着像两边平举）
ROAR_LEAN = 20.0         # 吼的时候身子前倾多少度（12-02 从 9° 加到 20°，低机位才看得出来）
ROAR_PITCH = 22.0        # 吼的时候头再往下压多少度
PHONE_HALF_D = PR.PH_D / 2 * PHONE_K * PHONE_DEPTH  # 手机头前后半厚（0.14 米）：低头绕前沿转、仰头绕后沿转，底边不压进肩膀
PART_KEYS = ('head', 'cam', 'arm0', 'arm1', 'chest')
PART_RISE = 0.3          # 各件进度 0–0.3 在原处从水里冒出来，过了 0.3 才开始飞
WHITE_AT = dict(head=0.10, cam=0.30, arm0=0.50, arm1=0.55, chest=0.80)   # white 扫过这个值时这件转白（从头往下）

# 原样（转白以前）和转白以后，各部件用的编号
_ORIG = dict(phone=dict(body=PR.ID_SHELL, screen=PR.ID_SCREEN),
             camera=dict(body=PR.ID_DARK, lens=PR.ID_SHELL, glass=PR.ID_SCREEN, handle=PR.ID_DARK),
             qr=dict(board=PR.ID_DARK, face=PR.ID_FACE, stand=PR.ID_DARK, label=PR.ID_FACE))
_WHITE = dict(phone=dict(body=ID_W_A, screen=ID_W_SCREEN),
              camera=dict(body=ID_W_A, lens=ID_W_B, glass=ID_W_SCREEN, handle=ID_W_B),
              qr=dict(board=ID_W_A, face=ID_W_FACE, stand=ID_W_A, label=ID_W_FACE))


_PHONE_BOX = (np.array((-PR.PH_D / 2, -PR.PH_W / 2, 0.0)), np.array((PR.PH_D / 2, PR.PH_W / 2, PR.PH_H)))
_CAM_BOX = (np.array((-0.21, -0.104, 0.0)), np.array((0.314, 0.104, 0.422)))     # 摄像机各零件合起来的外接盒（props 局部）


def _head_local(yaw_h, pitch):
    hx = PHONE_HALF_D if pitch >= 0 else -PHONE_HALF_D
    return G.T(NECK) @ G.R('Z', yaw_h) @ G.T((hx, 0, 0)) @ G.R('Y', pitch) @ G.T((-hx, 0, 0)) @ \
        G.S((PHONE_K * PHONE_DEPTH, PHONE_K, PHONE_K))


_CAM_OBB = obb(G.T(CAM_AT) @ G.R('Z', CAM_YAW) @ G.S(CAM_K), *_CAM_BOX)


def _head_yaw_clear(yaw_h, pitch, gap=0.02):
    """头往摄像机那边（+Y）转、同时低头 / 仰头时，手机的上半截会扫到肩上的摄像机：把往那边转的角度收到刚好留 gap 米。
    往另一边转、不转都不受影响。"""
    if yaw_h <= 0:
        return yaw_h
    if obb_depth(obb(_head_local(yaw_h, pitch), *_PHONE_BOX), _CAM_OBB) <= -gap:
        return yaw_h
    lo, hi = 0.0, 1.0
    for _ in range(14):
        m = (lo + hi) / 2
        if obb_depth(obb(_head_local(yaw_h * m, pitch), *_PHONE_BOX), _CAM_OBB) <= -gap:
            lo = m
        else:
            hi = m
    return yaw_h * lo


def _check_slots():
    for i, a in enumerate(BOSS_SLOTS):
        for j, b in enumerate(BOSS_SLOTS[:i]):
            if a[2] < b[2] + b[3] * (BOX_H + LID_T) - 1e-6 and b[2] < a[2] + a[3] * (BOX_H + LID_T) - 1e-6:
                ra = _rect2(a)
                rb = _rect2(b)
                assert not BoxRain._sat(ra, rb), '大怪身上的盒子穿插 %d %d' % (i, j)


def _rect2(sl):
    x, y, z, s, yaw = sl
    h = s / 2
    a = np.radians(yaw)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return np.array([x, y]) + (np.array([[-h, -h], [h, -h], [h, h], [-h, h]]) @ R.T)


_check_slots()


def _slot_stacks():
    """大怪身上上下叠着的格子 [(下面那格, 上面那格)]：下面那格的盖顶正好托着上面那格的底。"""
    out = []
    for a, (xa, ya, za, sa, _) in enumerate(BOSS_SLOTS):
        for b, (xb, yb, zb, sb, _) in enumerate(BOSS_SLOTS):
            if a != b and abs(za + sa * (BOX_H + LID_T) - zb) < 0.02 and abs(ya - yb) < 0.2:
                out.append((a, b))
    return out


_SLOT_STACKS = _slot_stacks()


# ================================================================ 拼装路线：盒子从堆里飞到大怪身上（12-02 新写）
# boxes 进度 u 分两段：
#   0 – ASM_BURST      整堆一起往外、往上炸开：每个盒子中心离堆中心的水平距离放大到 ASM_SPREAD[0] 倍再沿自己的方向往外推 [3] 米、
#                      高度放大到 [1] 倍、再整体抬 [2] 米；盒子只缩不胀、不转。两两中心距离只会变大（这一段也逐帧查过）。
#   ASM_BURST – 1      按「下面先到先占位」的顺序（腿最下一层 → … → 身子最上一层）一个个飞上身：
#                      炸开的位置 → （直飞 / 绕外圈 / 从上面越过）→ 进场点（自己位置的侧面、前面或后面，离开一个身位，高出 ASM_DROP）
#                      → 平移到自己位置正上方 → 落下 ASM_DROP 落位。转向、放大在到进场点之前做完，最后两段只平移。
#                      每个盒子能多早起飞，就从多早起飞：整条路线上每个采样时刻离所有别的盒子都要留 ASM_GAP 米（落位那一下除外）。
#                      12-02 第二轮：先只在 ASM_LMAX 米以内的路线里找（太长的路线 14 帧拼完时一帧跳 2.9 米，像闪现）；
#                      有盒子排不成或只能绕远，就和挡住它的、配在更后面位置上的盒子对调位置（里圈的先飞走让路）再排，最多 ASM_SWAPS 次。
ASM_BURST = 0.24
ASM_SPREAD = (1.35, 1.25, 0.35, 0.95)   # 水平距离放大倍数、高度放大倍数、整体抬高（米）、再沿各自方向往外推（米）
ASM_FLY = 0.30           # 每个盒子飞上身用多少 u
ASM_GAP = 0.015          # 规划时两个盒子之间至少留多少米
ASM_DROP = 0.03          # 先停在自己位置正上方 3 厘米，最后落位
ASM_STEP = 0.004         # 规划时 u 的采样间隔（14 帧拼完时每帧约 0.07，采样细 18 倍）
ASM_AVOID_GAP = 0.06     # 盒子离 avoid 里的人 / 三只至少多远（米）
ASM_LMAX = 4.6           # 12-02 第二轮：路线最长多少米（先只在这么长以内找；都排不成才用更长的）
ASM_PER_M = 0.012        # 路线每长 1 米，算作晚起飞多少 u（宁可稍晚一点，也别绕大圈）
ASM_SWAPS = 4            # 12-02 第二轮：排不成 / 飞得太快时最多对调几次位置再排
ASM_LREF = 3.6           # 12-02 第二轮：路线比这长的，飞的时间按长度加长（不然长路线一帧跳好几个盒子宽）
ASM_FRAMES = 14          # 12-02 第二轮：按多少帧拼完来算速度（分镜第 7 段腿和身子 14 帧拼好）
ASM_VMAX = 1.5           # 12-02 第二轮：拼装时盒子每帧最多走多少米（约 2.5 个盒子宽；再快像闪现）
_H_TOT = BOX_H + LID_T


def _pose_of(M, c_loc):
    """4×4（局部 → 世界，旋转 × 缩放）→ (局部点 c_loc 在世界的位置, 3×3 旋转, 三个缩放)。"""
    p, R, s = _split(M)
    return G.xform(np.asarray(M, np.float64), c_loc), R, s


def _M_of(P, R, s, c_loc):
    return G.T(P) @ _R4(R) @ G.S(s) @ G.T(-np.asarray(c_loc, np.float64))


def _polyline(pts):
    pts = np.asarray(pts, np.float64)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    return pts, np.concatenate([[0.0], np.cumsum(seg)])


def _along(pts, cum, d):
    d = float(np.clip(d, 0.0, cum[-1]))
    k = int(np.clip(np.searchsorted(cum, d, side='right') - 1, 0, len(pts) - 2))
    L = cum[k + 1] - cum[k]
    a = 0.0 if L < 1e-9 else (d - cum[k]) / L
    return pts[k] + (pts[k + 1] - pts[k]) * a


class _Assembly:
    """一次拼装的路线（世界坐标，按开始拼时大怪的 pos / yaw 和盒子堆的 grow 算）。Boss2.plan_assembly 建，place 用。"""

    def __init__(self, boss, pos, yaw, grow, avoid=()):
        rain = boss.rain
        # 要躲开的人和三只：竖着的圆柱 (x, y, 半径, 高) → 当成竖着的方块查（偏保守）
        self.avoid = [(np.array((float(a[0]), float(a[1]), float(a[3]) / 2)), np.eye(3),
                       np.array((float(a[2]), float(a[2]), float(a[3]) / 2))) for a in (avoid or ())]
        self.kb = np.ones(len(rain.boxes))          # 每个盒子炸开时往外推多少（1 = 照 ASM_SPREAD；靠近 avoid 的减小）
        self.n = n = len(rain.boxes)
        fr = boss.frames(pos, yaw)
        self.root = fr['root']
        Rr = self.root[:3, :3]
        self.size = np.array([r['size'] for r in rain.rest])
        self.cl = [np.array((0.0, 0.0, s * _H_TOT / 2)) for s in self.size]      # 每个盒子绕它自己的中心飞
        self.lo = [np.array((-s * (0.5 + LID_O), -s * (0.5 + LID_O), 0.0)) for s in self.size]   # 规划用的外接盒（连盖沿）
        self.hi = [np.array((s * (0.5 + LID_O), s * (0.5 + LID_O), s * _H_TOT)) for s in self.size]
        rest = [_pose_of(rain.rest_matrix(i, grow=grow), self.cl[i]) for i in range(n)]
        pc = np.array((rain.center[0], rain.center[1], 0.0))
        sh, sv, lift, push = ASM_SPREAD
        D = np.array((sh, sh, sv))
        self.push = push
        # 炸开以后（E）：中心按比例散开；缩放只缩不胀（往最后的大小靠）
        self.rest = rest
        self.pc, self.D, self.lift = pc, D, lift
        self.sA = [None] * n
        # 先按默认的「低的去腿、高的去身子」配一遍，再按炸开以后的位置重新配：哪个盒子离哪个位置近、在哪一侧
        E = []
        for i in range(n):
            E.append(self._spread(rest[i][0], 1.0))
        self.E = np.array(E)
        self.slot_of = self._assign(boss, fr)
        self.fr = fr
        self.ids = [(b.ids['shell'], b.ids['lid']) for b in rain.boxes]
        self.S = [None] * n
        self.U = np.arange(ASM_BURST, 1.0 + 1e-9, ASM_STEP)
        self._set_slots()
        self._plan(Rr)
        # 12-02 第二轮：有盒子排不成、或只能绕一大圈（路线 > ASM_LMAX）时，多半是炸开以后被里圈一个更晚飞的盒子挡住了：
        # 两个对调位置（里圈的先飞走让路）再排一次，最多 ASM_SWAPS 次，留排得最好的那一版
        keep = lambda: (self._score(), dict(self.slot_of), self.paths, self.report, self.diag, self.stretch, self.kb.copy(),
                        list(self.S), list(self.sA))
        best = keep()
        tried = set()
        self.swaps = []
        for _ in range(ASM_SWAPS):
            if best[0][0] == 0 and best[0][2] == 0:
                break
            sw = self._swap_pick(tried)
            if sw is None:
                break
            for i, j in sw:
                self.slot_of[i], self.slot_of[j] = self.slot_of[j], self.slot_of[i]
            self._set_slots()
            self._plan(Rr)
            cur = keep()
            if cur[0] < best[0]:
                best = cur
                self.swaps += sw
            else:
                (_, so, self.paths, self.report, self.diag, self.stretch, self.kb, self.S, self.sA) = best
                self.slot_of = dict(so)
        (_, so, self.paths, self.report, self.diag, self.stretch, self.kb, self.S, self.sA) = best
        self.slot_of = dict(so)

    def _set_slots(self):
        """按 slot_of 算每个盒子装好时的位置（S）、炸开以后缩到多大（sA），再按 avoid 定每个盒子炸开往外推多少（kb）。"""
        fr = self.fr
        for i in range(self.n):
            k = self.slot_of[i]
            x, y, z, s, yw = BOSS_SLOTS[k]
            kk = s / self.size[i]
            M1 = (fr['legs'] if k < 6 else fr['torso']) @ G.T((x, y, z)) @ G.R('Z', yw) @ G.S(kk)
            self.S[i] = _pose_of(M1, self.cl[i])
            self.sA[i] = np.minimum(self.rest[i][2], kk)
        self.kb = np.ones(self.n)
        if self.avoid:
            self._fit_burst()

    # ---- 配对：腿 / 身子每个位置配哪个盒子
    def _assign(self, boss, fr):
        from scipy.optimize import linear_sum_assignment
        inv = np.linalg.inv(self.root)
        C = np.zeros((self.n, len(BOSS_SLOTS)))
        for i in range(self.n):
            e = G.xform(inv, self.E[i])
            for k in range(len(BOSS_SLOTS)):
                x, y, z, s, yw = BOSS_SLOTS[k]
                tgt = np.array((x, y, z + s / 2))
                side = 0.0 if np.sign(e[1]) == np.sign(y) else 0.8          # 在大怪同一侧的优先
                C[i, k] = np.linalg.norm(e - tgt) + side + 0.6 * abs(e[2] - tgt[2])
        self.C = C
        r, c = linear_sum_assignment(C[:, :self.n] if self.n <= len(BOSS_SLOTS) else C)
        return {int(i): int(k) for i, k in zip(r, c)}

    # ---- 某个盒子在 u 时的样子（中心, 旋转, 缩放, 状态）。状态：0 在堆里 / 炸开、1 在飞、2 落位那一下、3 装好
    def _spread(self, P0, a, k=1.0):
        """炸开 a（0..1）时，原来中心在 P0 的盒子中心到哪。a 可以是数组。k = 水平方向散开、往外推打几折（躲人用）。"""
        a = np.atleast_1d(np.asarray(a, np.float64))
        d = P0 - self.pc
        rh = np.hypot(d[0], d[1])
        rad = np.array((d[0], d[1], 0.0)) / max(rh, 1e-6)
        Dk = np.array((1 + (self.D[0] - 1) * k, 1 + (self.D[1] - 1) * k, self.D[2]))
        P = self.pc + (1 + (Dk - 1)[None, :] * a[:, None]) * d + np.outer(a, (0, 0, self.lift)) + \
            np.outer(a * self.push * k, rad)
        return P if len(P) > 1 else P[0]

    def burst(self, i, u):
        a = _sm(u / ASM_BURST)
        P0, R0, s0 = self.rest[i]
        return self._spread(P0, a, self.kb[i]), R0, s0 + (self.sA[i] - s0) * a

    def _avoid_depth(self, c, A, e):
        """一串 OBB 离 avoid 里最近的那个「欠」多少米（> 0 = 比 ASM_AVOID_GAP 近）；没有 avoid 返回 -inf。"""
        if not self.avoid:
            return np.full(len(c), -np.inf)
        d = np.stack([obb_depth((c, A, e), (ac[None], aA[None], ae[None])) for ac, aA, ae in self.avoid], 0)
        return d.max(0) + ASM_AVOID_GAP

    def _burst_obbs(self, i, a, k):
        P0, R0, s0 = self.rest[i]
        P = np.atleast_2d(self._spread(P0, a, k))
        s = s0 + np.outer(a, self.sA[i] - s0)
        return self._obbs(i, P, np.broadcast_to(R0, (len(a), 3, 3)), s)

    def _fit_burst(self):
        """有 avoid 时：每个盒子炸开时往外推多少，推到刚好不碰人和三只为止；再把挨着、推得不一样多会撞上的盒子拉齐（取小的）。"""
        a = np.linspace(0.0, 1.0, 13)
        for i in range(self.n):
            if self._avoid_depth(*self._burst_obbs(i, a, 1.0)).max() <= -0.01:      # 多留 1 厘米：起飞后盒子还会变大一点
                continue
            lo, hi = 0.0, 1.0
            for _ in range(10):
                m = (lo + hi) / 2
                if self._avoid_depth(*self._burst_obbs(i, a, m)).max() <= -0.01:
                    lo = m
                else:
                    hi = m
            self.kb[i] = lo
        for _ in range(30):
            ob = [self._burst_obbs(i, a, self.kb[i]) for i in range(self.n)]
            C = np.array([o[0] for o in ob]); AA = np.array([o[1] for o in ob]); EE = np.array([o[2] for o in ob])
            bad = False
            for i in range(self.n):
                for j in range(i + 1, self.n):
                    if self.kb[i] == self.kb[j]:
                        continue
                    if obb_depth((C[i], AA[i], EE[i]), (C[j], AA[j], EE[j]))[1:].max() > 0.004:
                        self.kb[i] = self.kb[j] = min(self.kb[i], self.kb[j])
                        bad = True
            if not bad:
                break

    def at(self, i, u):
        P, R, s, st = self._traj(i, np.array([float(u)]), self.paths[i])
        return P[0], R[0], s[0], int(st[0])

    def matrix(self, i, u):
        P, R, s, st = self.at(i, u)
        return _M_of(P, R, s, self.cl[i]), st

    def _traj(self, i, U, pth, scale=None):
        """第 i 个盒子在一串 u 上的 (中心, 旋转, 缩放, 状态)，一次算完。pth = None：一直停在炸开的位置。"""
        U = np.asarray(U, np.float64)
        N = len(U)
        P0, R0, s0 = self.rest[i]
        a = np.clip(U / ASM_BURST, 0, 1)
        a = a * a * (3 - 2 * a)
        PE = np.atleast_2d(self._spread(P0, a, self.kb[i]))
        sE = s0 + np.outer(a, self.sA[i] - s0)
        P, s = PE.copy(), sE.copy()
        R = np.broadcast_to(R0, (N, 3, 3)).copy()
        st = np.zeros(N, int)
        if pth is None:
            return P, R, s, st
        b0, b1 = pth['b0'], pth['b1']
        PS, RS, sS = self.S[i]
        done = U >= b1
        P[done], R[done], s[done], st[done] = PS, RS, sS, 3
        fly = (U > b0) & ~done
        if fly.any():
            v = np.clip((U[fly] - b0) / (b1 - b0), 0, 1)
            v = v * v * (3 - 2 * v)
            pts, cum = pth['pts'], pth['cum']
            d = v * cum[-1]
            P[fly] = np.stack([np.interp(d, cum, pts[:, k]) for k in range(3)], 1)
            r = np.clip(d / max(pth['dA'], 1e-9), 0, 1)
            q0, q1 = _q_of(self.rest[i][1]), _q_of(RS)
            if q0 @ q1 < 0:
                q1 = -q1
            th = np.arccos(np.clip(q0 @ q1, -1, 1))
            if th < 1e-4:
                q = q0[None, :] + np.outer(r, q1 - q0)
            else:
                q = (np.outer(np.sin((1 - r) * th), q0) + np.outer(np.sin(r * th), q1)) / np.sin(th)
            q /= np.linalg.norm(q, axis=1, keepdims=True)
            w, x, y, z = q.T
            R[fly] = np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                               np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                               np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], 1)
            s[fly] = self.sA[i] + np.outer(r, sS - self.sA[i])
            st[fly] = np.where(d >= pth['dDrop'], 2, 1)
        return P, R, s, st

    # ---- 规划
    def _obbs(self, i, Ps, Rs, ss):
        """一串姿势 → 一串 OBB。"""
        lo, hi = self.lo[i], self.hi[i]
        A = Rs * ss[:, None, :]
        c = np.einsum('nij,j->ni', A, (lo + hi) / 2 - self.cl[i]) + Ps
        return c, Rs, (hi - lo) / 2 * np.abs(ss)

    def _timeline(self, i, pth=None):
        P, R, s, st = self._traj(i, self.U, pth)
        return self._obbs(i, P, R, s), st

    def _cands(self, i, Rr):
        """第 i 个盒子的候选路线（不含时间）：[(名字, 路点列表)]，路点最后三个固定是 进场点、正上方、落位。"""
        k = self.slot_of[i]
        PS = self.S[i][0]
        PE = self.burst(i, ASM_BURST)[0]
        s = BOSS_SLOTS[k][3]
        sg = 1.0 if BOSS_SLOTS[k][1] >= 0 else -1.0
        up = np.array((0, 0, ASM_DROP))
        out = []
        inv = np.linalg.inv(self.root)
        for dname, dl in (('侧面', (0, sg, 0)), ('前面', (1, 0, 0)), ('后面', (-1, 0, 0))):
            A = PS + Rr @ np.asarray(dl, np.float64) * (s + 0.25) + up
            A2 = PS + up
            out.append((dname + '直飞', [PE, A, A2, PS]))
            e, a = G.xform(inv, PE), G.xform(inv, A)
            rc = max(np.hypot(e[0], e[1]), np.hypot(a[0], a[1]), 2.2)
            te, ta = np.arctan2(e[1], e[0]), np.arctan2(a[1], a[0])
            dt = (ta - te + np.pi) % (2 * np.pi) - np.pi
            for nm, dd in (('绕近路', dt), ('绕远路', dt - np.sign(dt) * 2 * np.pi)):
                m = max(2, int(abs(dd) / np.radians(20)) + 1)
                arc = [G.xform(self.root, (rc * np.cos(te + dd * j / m), rc * np.sin(te + dd * j / m),
                                           e[2] + (a[2] - e[2]) * j / m)) for j in range(m + 1)]
                out.append((dname + nm, [PE] + arc + [A, A2, PS]))
            ztop = max(self.burst(j, ASM_BURST)[0][2] + self.size[j] * _H_TOT * 0.7 for j in range(self.n)) + \
                self.size[i] * _H_TOT * 0.7 + 0.1                     # 比炸开以后所有盒子都高
            for nm, zo in (('越过', max(PE[2], A[2]) + 0.9), ('从最上面越过', ztop)):
                out.append((dname + nm, [PE, np.array((PE[0], PE[1], zo)), np.array((A[0], A[1], zo)), A, A2, PS]))
        return out

    @staticmethod
    def _mkpath(pts, b0):
        pts, cum = _polyline(pts)
        fly = ASM_FLY * max(1.0, float(cum[-1]) / ASM_LREF)      # 12-02 第二轮：路线长的飞得久一点，速度不超
        return dict(b0=float(b0), b1=float(b0 + fly), pts=pts, cum=cum, dA=cum[-3], dDrop=cum[-2])

    def _worst(self, i, pth, TL, who=False):
        """这条路线（带时间）在整个拼装过程里离别的盒子最近时「欠」多少米（<= 0 = 全程够远）。
        who=True 时返回 (欠多少, 最卡的是谁：盒子编号；-1 = avoid 里的人 / 三只)。"""
        (c, A, e), st = self._timeline(i, pth)
        C, AA, EE, ST = TL
        m = np.ones(self.n, bool)
        m[i] = False
        dep = obb_depth((c[None], A[None], e[None]), (C[m], AA[m], EE[m]))          # (n-1, N)
        stj = ST[m]
        need = np.where((st[None] >= 2) | (stj >= 2), 0.004, -ASM_GAP)
        bad = np.where((st[None] == 3) & (stj == 3), -np.inf, dep - need)
        wb, wa = float(bad.max()), float(self._avoid_depth(c, A, e).max())
        if not who:
            return max(wb, wa)
        j = int(np.flatnonzero(m)[np.unravel_index(int(np.argmax(bad)), bad.shape)[0]])
        return (max(wb, wa), j if wb >= wa else -1)

    def _plan(self, Rr):
        n = self.n
        self.paths = [None] * n
        order = sorted(range(n), key=lambda i: self.slot_of[i])
        tls = [self._timeline(i) for i in range(n)]
        TL = [np.array([t[0][0] for t in tls]), np.array([t[0][1] for t in tls]), np.array([t[0][2] for t in tls]),
              np.array([t[1] for t in tls])]

        def put(i):
            (c, A, e), st = self._timeline(i, self.paths[i])
            TL[0][i], TL[1][i], TL[2][i], TL[3][i] = c, A, e, st

        self.report = []
        self.diag = {}
        prev = ASM_BURST
        PER_M = ASM_PER_M                               # 路线每长 1 米，算作晚起飞这么多（宁可稍晚一点，也别绕大圈）
        for i in order:
            best = None
            fallback = (np.inf, None)
            short_fb = {}                                # 不超过 ASM_LMAX 的每条路线：欠得最少时卡在谁
            cands = [(nm, pts, _polyline(pts)[1][-1]) for nm, pts in self._cands(i, Rr)]
            # 12-02 第二轮：先只试不超过 ASM_LMAX 米的路线（太长的路线 14 帧拼完时一帧要跳 2.9 米，像闪现）；都排不成才放开
            for pass_ in (0, 1):
                for name, pts, L in cands:
                    if (L > ASM_LMAX) != bool(pass_):
                        continue
                    for b0 in np.arange(prev, 1.0 - ASM_FLY + 1e-9, 0.01):
                        late = ASM_FLY * max(1.0, L / ASM_LREF) - ASM_FLY        # 长路线多飞的那点时间也算作晚
                        if best is not None and b0 + late + PER_M * L >= best[0]:
                            break
                        pth = self._mkpath(pts, b0)
                        w, j = self._worst(i, pth, TL, who=True)
                        if w <= 0:
                            best = (b0 + late + PER_M * L, name, pth)
                            break
                        if w < fallback[0]:
                            fallback = (w, (name, pth))
                        if pass_ == 0 and w < short_fb.get(name, (np.inf, -1))[0]:
                            short_fb[name] = (w, j)
                if best is not None:
                    break
            if best is None:                             # 找不到全程够远的：用欠得最少的那条，并记下来
                name, pth = fallback[1]
                self.paths[i] = pth
                self.report.append((i, self.slot_of[i], name, round(pth['b0'], 3), round(fallback[0], 4)))
            else:
                self.paths[i] = best[2]
                self.report.append((i, self.slot_of[i], best[1], round(best[2]['b0'], 3), 0.0))
            self.diag[i] = dict(L=float(self.paths[i]['cum'][-1]),
                                blockers=[int(j) for w, j in sorted(short_fb.values()) if j >= 0])
            put(i)
            prev = self.paths[i]['b0']
        # 整段飞行按比例拉长到正好 u=1 落完最后一个（时间等比拉长，各时刻的摆法不变，所以照样不碰）
        last = max(p['b1'] for p in self.paths)
        k = (1.0 - ASM_BURST) / max(last - ASM_BURST, 1e-6)
        for p in self.paths:
            p['b0'] = ASM_BURST + (p['b0'] - ASM_BURST) * k
            p['b1'] = ASM_BURST + (p['b1'] - ASM_BURST) * k
        self.stretch = k

    def speed(self, i, frames=ASM_FRAMES):
        """第 i 个盒子飞的时候最快每帧走多少米（boxes 从 0 到 1 用 frames 帧、线性给时）：路线长 × 1.5（缓入缓出的峰值）÷ 飞的帧数。"""
        p = self.paths[i]
        return 1.5 * float(p['cum'][-1]) / max((p['b1'] - p['b0']) * frames, 1e-6)

    def _score(self):
        """排得好不好（越小越好）：(一共欠多少米, 撞色几处, 14 帧拼完时超出 ASM_VMAX 的速度一共多少米 / 帧)。"""
        owe = sum(max(r[4], 0.0) for r in self.report)
        over = sum(max(self.speed(i) - ASM_VMAX, 0.0) for i in range(self.n))
        return (round(owe, 4), self._clash(self.slot_of), round(over, 3))

    def _clash(self, slot_of):
        """大怪身上叠着的两格：下面那个盒子的盖和上面那个盒子的壳编号一样（没有分界线）的有几处。"""
        at = {k: i for i, k in slot_of.items()}
        return sum(1 for lo, hi in _SLOT_STACKS if lo in at and hi in at and self.ids[at[lo]][1] == self.ids[at[hi]][0])

    def _swap_pick(self, tried):
        """按飞的先后找第一个排不成、或只能走太长路线的盒子，和挡住它的那个（配在更后面位置上的）对调。
        对调以后撞色（叠着的两格，下面的盖和上面的壳同号）变多的话，再把撞色那格上面的盒子和另一个盒子对调来补
        （挑配对代价加得最少、补完撞色不比原来多的那个）。返回要对调的 [(甲, 乙), …]；没有就返回 None。"""
        c0 = self._clash(self.slot_of)
        for i, k, name, b0, owe in self.report:
            if owe <= 0 and self.speed(i) <= ASM_VMAX:
                continue
            for j in dict.fromkeys(self.diag[i]['blockers']):
                if self.slot_of[j] <= self.slot_of[i] or (i, j) in tried:
                    continue
                tried.add((i, j))
                so = dict(self.slot_of)
                so[i], so[j] = so[j], so[i]
                if self._clash(so) <= c0:
                    return [(i, j)]
                at = {kk: b for b, kk in so.items()}
                best = None
                for lo, hi in _SLOT_STACKS:
                    if not (lo in at and hi in at and self.ids[at[lo]][1] == self.ids[at[hi]][0]):
                        continue
                    p = at[hi]
                    for q in range(self.n):
                        if q in (i, j, p):
                            continue
                        s2 = dict(so)
                        s2[p], s2[q] = s2[q], s2[p]
                        if self._clash(s2) > c0:
                            continue
                        d = (self.C[p, s2[p]] + self.C[q, s2[q]]) - (self.C[p, so[p]] + self.C[q, so[q]])
                        if best is None or d < best[0]:
                            best = (d, (p, q))
                if best is not None:
                    return [(i, j), best[1]]
        return None

    def land(self, i):
        """第 i 个盒子落位那一刻的 boxes 进度 u。"""
        return self.paths[i]['b1']


class Boss2:
    """合体大怪：盒子雨那 12 个盒子堆成腿和身子，两摞稿纸当胳膊，二维码牌贴在胸口当护心镜，一台巨大的手机当头（屏幕上怒眼、
    角上 99+），一台摄像机坐在左肩上。站直总高 BOSS_H ≈ 5.56 米 = 他（到头顶柿子 1.59 米）的 3.5 倍。
    Boss2(rain, name='boss2', src=None)
      rain  BoxRain（盒子就用它的 12 个 AIBox；大怪不另外建盒子）
      src   每件从哪里冒回来：dict(head=(x, y[, yaw]), cam=..., arm0=..., arm1=..., chest=...)，世界坐标，
            就是白天被盖下去的地方；不给的用默认（大怪四周）。yaw 是冒出来时正面朝哪（度），不给 = 朝 +X 转 180°（朝大怪外面）。
    摆：place(pk, f, pos=(0.15, 0.05), yaw=180, t=0, boxes=None, grow=1, arms=1, chest=1, head=1, cam=1, white=1,
              sway=0, roar=0, look=None, lean=0, head_pitch=0, hit=0, lamp='auto', stack=None, guard=True) -> info
      boxes   盒子从盒子堆飞到身上的进度 0..1（None = 这一帧不摆盒子，盒子归 rain.place 管）；0 = 还在堆里（按 grow 长过的样子）。
              12-02 起按排好的航线飞（plan_assembly，第一次 place 时按 pos / yaw / grow 自动排）：0–0.24 整堆往外炸开一点
              （只缩小、不转，盒子之间越拉越开），然后从最下面那格开始一个一个飞：先往上、绕到大怪外面（侧面 / 前面 / 后面），
              再落进自己那格；每个盒子全程和别的盒子至少隔 1.5 厘米（落进格子前最后 3 厘米只查不重叠），先到的先落位。
      arms / chest / head / cam   各件的进度 0..1：0 = 还在水下；0–0.3 从 src 的水里冒出来（原来的大小、原来的样子）；
              0.3–1 飞过去装上（边飞边放大、转到装上的朝向）；1 = 装好。
              ★ 各件过 0.3（开始飞）必须在 boxes 走到 1（盒子全落位）以后，不然会穿进还在飞的盒子；guard=True（默认）时
              boxes<1 的帧各件自动压在 0.3 等着（info['held'] 记下被压住的件），所以排错了是「停住再跳」而不是穿插。
              src 别放在 avoid（他和三只）那一侧：各件的航线不躲 avoid（白天冒出范围 x 1.2–3.4、y −0.9–0.9 随机 20 组实测 0 处，
              放在他们那一侧 20 组里 13 组会穿进人）。
      white   0..1 从头往下转白（WHITE_AT）：手机、摄像机、稿纸、二维码牌换成白件，摄像机小灯熄掉；盒子本来就是白的。
              「拼好后全身是白的、只有 99+ 是橙的」= white=1，99+ 由 draw_boss 画成橙的，「改」画成黑的。
      sway    亮相时微微晃（幅度倍数，0..1）；t 是世界时间（秒），晃和呼吸跟着它走
      roar    0..1 低头冲前方吼：身子往前倾 20°（12-02 从 9° 加大）、头往下压 22°、两条胳膊往前往下张
      look    世界里一点：头（手机）转过去对着它（左右最多 40°，往下最多 40°）；低头看三只用
      lean / head_pitch   身子再往前倾、头再往下压多少度（负数 = 往后仰；被盖章时往后一仰用）
      hit     0..1 整个哆嗦（每帧换一下，挨打、装上一件「哐」时给一点）。12-02 起整个大怪当一块硬的一起抖：平移和转角是正态分布的
              随机数，hit=1 时标准差 3 厘米、0.7°（偶尔到 3 倍：9 厘米、2.1°），各件不再各抖各的（原来盒子会从二维码牌里戳出来）
      lamp    转白以前摄像机小灯亮度；'auto'（12-02 起默认）= 只有这一帧的橙色焦点轮到它才亮（见下面 focus），否则熄；给数字 = 照旧
      stack   覆盖稿纸胳膊的长度（放大前，米）；不给 = 飞的路上从 0.3 长到 ARM_H
    连环爆：plan_blast(...) 登记以后照常每帧 place，炸掉的部件自动变成飞出去的碎块（见 plan_blast）。
    info：head（手机中心）、head_top、screen（手机屏四个角）、screen_id、badge（屏幕右上角那一点）、mouth（屏幕下沿往前 0.15 米：
      吼出来的「在吗」从这里出）、eyes（屏幕上放怒眼的那块四个角）、gai[2]（两条胳膊末端「改」那页四个角，没装上 / 炸掉为 None）、
      gai_id、qr / qr_id（护心镜牌面）、cam_lamp、white{各件是否已转白}、shown{各件}、boxes（12 个盒子的 info，画「AI」用）、
      feet（站在水里的盒子 Mb 列表，画水线用）、top（这一帧最高点 z）、debris（炸飞的东西，见 plan_blast）、root（大怪局部 → 世界）、
      focus（12-02 加：这一帧的橙色焦点。手机在场 = 'badge'（99+）；否则有没转白的胳膊 = 'gai'（draw_boss 只把画面上大的那条
      「改」画橙）；否则没转白的摄像机 = 'lamp'；都没有 = None）、lamp（这一帧摄像机小灯实际亮度）、
      gai_ids（12-02 第二轮加：两条胳膊顶页各自的编号；gai_id 还在，是后摆的那条的）、held（12-02 第二轮加：被 guard 压住的件）。
    盒子航线：plan_assembly(pos, yaw, grow) 先排好（返回每个盒子的航线报告），assembly_lands() = 每个盒子落位时的 boxes 进度，
      assembly_speed(frames=14)（12-02 第二轮加）= 拼装用这么多帧时每个盒子单帧最大位移。
    自查：check_pack(pk, 帧范围) 逐帧两两查穿插（见函数说明）。"""

    def __init__(self, rain, name='boss2', src=None):
        self.rain = rain
        self.name = str(name)
        self.key = 'boss2.' + self.name
        n = len(rain.boxes)
        assert n <= len(BOSS_SLOTS)
        # 盒子堆里的第几个 → 身上第几个位置：低的去腿、高的去身子
        order = sorted(range(n), key=lambda i: (rain.rest[i]['z'], rain.rest[i]['xy'][0]))
        self.slot_of = {i: k for k, i in enumerate(order)}
        self.src = dict(head=(2.3, -1.2), cam=(2.6, 1.1), arm0=(-1.6, 1.6), arm1=(-1.1, -1.9), chest=(2.9, 0.1))
        self.src.update(src or {})
        self.arm = [PR.PaperStack('%s_arm%d' % (self.name, a), max_h=PR.PP_H0) for a in (0, 1)]
        self.sheet_n = 15
        self._blast = None
        self._asm = None           # 拼装路线（plan_assembly 算，第一次用到时自动算）
        self._asm_key = None
        self._parts = None
        self._warned = False

    # ---------------------------------------------------------------- 登记
    def n(self, *parts):
        return self.key + '.' + '.'.join(parts)

    def add_to(self, pk):
        """登记大怪的零件（手机、摄像机、二维码牌、两摞稿纸各两套：原样 + 转白，再加 15 张飞散的纸）。
        盒子用的是 rain 的：rain 还没 add_to 的话这里顺手登记，登记过就不重复。"""
        apply(pk)
        for bx in self.rain.boxes:
            if not pk.has(bx.n('shell')):
                bx.add_to(pk)
        for look, tab in (('o', _ORIG), ('w', _WHITE)):
            for kind, prt in (('phone', ('body', 'screen')), ('camera', ('body', 'lens', 'glass', 'handle')),
                              ('qr', ('board', 'face', 'stand', 'label'))):
                obj = dict(phone='head', camera='cam', qr='chest')[kind]
                for p in prt:
                    pk.add(self.n(obj, look, p), PR._mesh(kind + '.' + p), id=tab[kind][p], mesh_key='prop.%s.%s' % (kind, p))
            for a in (0, 1):
                st = self.arm[a]
                for part, mk, i, glow in st._spec():
                    if look == 'w':
                        i = ID_W_FACE if part == 'top' else (ID_W_A if int(part[1:]) % 2 == 0 else ID_W_B)
                    pk.add(self.n('arm%d' % a, look, part), PR._mesh(mk), id=i, mesh_key='prop.' + mk)
        pk.add(self.n('cam', 'o', 'lamp'), PR._mesh('camera.lamp'), id=0, glow=True, shadow=False, mesh_key='prop.camera.lamp')
        pk.add(self.n('cam', 'w', 'lamp'), PR._mesh('camera.lamp'), id=ID_W_B, mesh_key='prop.camera.lamp')
        for s in range(self.sheet_n):
            pk.add(self.n('sheet%d' % s), _mesh('sheet'), id=ID_SHEET_A if s % 2 == 0 else ID_SHEET_B, mesh_key='boss2.sheet')
        return self

    # ---------------------------------------------------------------- 姿势（不摆进场景包）
    def _root(self, pos, yaw):
        p = np.zeros(3)
        p[:len(pos)] = np.asarray(pos, np.float64)[:3]
        return G.T(p) @ G.R('Z', yaw)

    def frames(self, pos=(0.15, 0.05), yaw=180.0, t=0.0, sway=0.0, roar=0.0, look=None, lean=0.0, head_pitch=0.0,
               hit=0.0, f=0):
        """各部件「装好时」的骨架矩阵（大怪局部 → 世界）：legs、torso、head（脖子处、未放大）、arm[2]（肩膀处，+Z 顺着胳膊）、cam、chest。"""
        Rt = self._root(pos, yaw)
        sw = float(sway)
        rx = 1.6 * sw * np.sin(2 * np.pi * t / 1.35)
        ry = 0.8 * sw * np.sin(2 * np.pi * t / 1.35 + 1.2)
        bob = 0.02 * sw * (0.5 + 0.5 * np.sin(2 * np.pi * t / 0.68))      # 呼吸只往上（12-02：原来上下 ±3 厘米，往下时身子压进腿）
        Mr = Rt @ G.R('X', rx) @ G.R('Y', ry)
        if hit > 0:
            # 12-02：哆嗦整个大怪一起抖（一个随机量加在根上，腿、身子、头、胳膊、护心镜都跟着走，零件之间不错位）
            rng = _rng(f, 991)
            c = np.array((0.0, 0.0, 2.4))
            Mr = Mr @ G.T(c + rng.normal(size=3) * 0.03 * hit) @ G.euler(*(rng.normal(size=3) * 0.7 * hit)) @ G.T(-c)
        lean_t = ROAR_LEAN * roar + lean
        px = LEAN_PIVOT if lean_t >= 0 else -LEAN_PIVOT
        Mt = Mr @ G.T((px, 0, BOSS_HIP)) @ G.R('Y', lean_t) @ G.T((-px, 0, bob - BOSS_HIP))
        # 头：转向 look，再往下压（低头绕手机底的前沿转、仰头绕后沿转：底边只会抬起来，不会压进肩膀）
        yaw_h, pitch_h = 0.0, 0.0
        if look is not None:
            lp = G.xform(np.linalg.inv(Mt), np.asarray(look, np.float64)) - (NECK + (0, 0, PR.PH_H * PHONE_K * 0.5))
            yaw_h = float(np.clip(np.degrees(np.arctan2(lp[1], lp[0])), -40, 40))
            pitch_h = float(np.clip(-np.degrees(np.arctan2(lp[2], np.hypot(lp[0], lp[1]))), -15, 40))
        pitch = pitch_h + ROAR_PITCH * roar + head_pitch + 1.5 * sw * np.sin(2 * np.pi * t / 1.35 + 2.0)
        hx = PHONE_HALF_D if pitch >= 0 else -PHONE_HALF_D
        yaw_h = _head_yaw_clear(yaw_h, pitch)
        Mh = Mt @ G.T(NECK) @ G.R('Z', yaw_h) @ G.T((hx, 0, 0)) @ G.R('Y', pitch) @ G.T((-hx, 0, 0))
        arms = []
        for a, sg in ((0, 1.0), (1, -1.0)):
            d = ARM_REST + (ARM_ROAR - ARM_REST) * float(roar)
            d = G.norm(d * np.array([1, sg, 1]) + np.array([0, 0, 0.03 * sw * np.sin(2 * np.pi * t / 1.35 + a)]))
            sh = SHOULDER * np.array([1, sg, 1])
            arms.append(Mt @ G.frame(sh, d, (0, 0, -1)))
        Mc = Mt @ G.T(CAM_AT) @ G.R('Z', CAM_YAW)
        Mq = Mt @ G.T(CHEST_AT)
        return dict(root=Rt, legs=Mr, torso=Mt, head=Mh, arms=arms, cam=Mc, chest=Mq)

    def slot_matrix(self, i, fr):
        """第 i 个（盒子雨编号）盒子装在身上时的矩阵（盒子局部米 → 世界）。"""
        k = self.slot_of[i]
        x, y, z, s, yw = BOSS_SLOTS[k]
        base = fr['legs'] if k < 6 else fr['torso']
        kk = s / self.rain.rest[i]['size']
        return base @ G.T((x, y, z)) @ G.R('Z', yw) @ G.S(kk)

    def _part_slot(self, key, fr, stack_h):
        """部件装好时的矩阵（道具局部 → 世界，含放大）。"""
        if key == 'head':
            return fr['head'] @ G.S((PHONE_K * PHONE_DEPTH, PHONE_K, PHONE_K))
        if key == 'cam':
            return fr['cam'] @ G.S(CAM_K)
        if key == 'chest':
            return fr['chest'] @ G.S(QR_K) @ G.T((0, 0, -PR.QR_ZC))
        a = int(key[-1])
        return fr['arms'][a] @ G.S(ARM_K)

    def _part_src(self, key, u_rise, stack_h):
        sp = self.src[key]
        p = np.array([sp[0], sp[1], 0.0])
        yw = float(sp[2]) if len(sp) > 2 else 0.0
        if key == 'head':
            h = PR.PH_H
            M = G.T(p + (0, 0, -(h + 0.03) * (1 - u_rise))) @ G.R('Z', yw) @ G.R('Y', -PR.PH_LEAN)
        elif key == 'cam':
            M = G.T(p + (0, 0, -(PR.Camera.H + 0.03) * (1 - u_rise))) @ G.R('Z', yw)
        elif key == 'chest':
            M = G.T(p + (0, 0, -(PR.QRBoard.H + 0.03) * (1 - u_rise))) @ G.R('Z', yw)
        else:
            h = stack_h + PR.PP_TOP_W * 0.6
            M = G.T(p + (0, 0, -(h + 0.03) * (1 - u_rise))) @ G.R('Z', yw)
        return M

    # 每件「绕哪一点飞」（零件局部坐标，未放大）
    _CEN = dict(head=(0, 0, PR.PH_H / 2), cam=(0, 0, 0.2), chest=(0, 0, PR.QR_ZC))
    # 各件最后一段从哪边进来（大怪局部，相对装好的位置，米）：胳膊从各自外侧、护心镜从正前方、手机从前上方、摄像机从肩膀外上方
    PART_APPROACH = dict(arm0=(0.15, 0.85, 0.25), arm1=(0.15, -0.85, 0.25), chest=(1.1, 0.0, 0.0), head=(0.55, 0.0, 0.6),
                         cam=(0.0, 0.35, 0.7))
    PART_RC = 2.6            # 绕着大怪飞的时候离大怪的竖轴至少多远（米）

    # ---------------------------------------------------------------- 拼装路线
    def plan_assembly(self, pos=(0.15, 0.05), yaw=180.0, grow=1.0, avoid=None):
        """按大怪站的位置、朝向和盒子堆长了多少（grow），算好盒子飞上身的路线、各件飞过来的路线（见 _Assembly 上面的说明）。
        第一次用到时自动调（place 给了 boxes、plan_blast），之后不变；同一个镜头里要换站位再拼一次就再调一次。
        avoid（12-02 加）：拼的时候站在旁边、盒子不能撞上的人和三只，[(x, y, 半径, 高), ...]（世界，米）。给了以后，
              靠近他们那一侧的盒子炸开时少往外推（推到刚好离他们 ASM_AVOID_GAP 6 厘米），飞的路线也全程离他们 6 厘米以上。
              建议：他 (HERO_POPPED, 0.45, 1.8)，三只各 (位置, 0.35, 1.0)。不给 = 不躲（12-02 之前的样子）。
              要在第一次 place 之前调（place 自己排的时候不知道 avoid）。
        返回规划报告 [(盒子编号, 身上第几个位置, 路线, 起飞时的 u, 欠多少米（0 = 全程离别的盒子 ≥ ASM_GAP、离 avoid ≥ 6 厘米）)]。"""
        av = tuple(tuple(round(float(x), 3) for x in a) for a in (avoid or ()))
        key = (round(float(pos[0]), 4), round(float(pos[1]), 4), round(float(yaw), 3), round(float(grow), 3), av)
        if self._asm is None or self._asm_key != key:
            self._asm = _Assembly(self, pos, yaw, grow, av)
            self._asm.Mslot = [_M_of(*self._asm.S[i], self._asm.cl[i]) for i in range(self._asm.n)]
            self._asm_key = key
            self.slot_of = dict(self._asm.slot_of)
            self._parts = self._plan_parts(pos, yaw)
        return self._asm.report

    def _asm_for(self, pos, yaw, grow):
        if self._asm is None:
            self.plan_assembly(pos, yaw, grow)
        return self._asm

    def assembly_lands(self):
        """拼装时每个盒子落位的 boxes 进度：[(u, 盒子编号, 身上第几个位置)]，按先后排好（给「哐」、水花用：u 换成帧）。
        最后一个正好 u=1。没规划过返回 []。"""
        if self._asm is None:
            return []
        return sorted((round(self._asm.land(i), 4), i, self.slot_of[i]) for i in range(self._asm.n))

    def assembly_speed(self, frames=14):
        """（12-02 第二轮加）boxes 从 0 走到 1 用 frames 帧（线性）时，每个盒子单帧最大位移：
        [(盒子编号, 身上第几个位置, 路线长米, 在整数帧上量的单帧最大位移米, 瞬时最快米 / 帧)]。没规划过返回 []。
        分镜第 7 段 14 帧拼完腿和身子；要求单帧位移 ≤ 1.5 米（约 2.5 个盒子宽），再快动起来像闪现。"""
        asm = self._asm
        if asm is None:
            return []
        N = int(frames)
        out = []
        for i in range(asm.n):
            P = np.array([asm.at(i, f / N)[0] for f in range(N + 1)])
            U = np.linspace(0.0, 1.0, 40 * N + 1)
            Q = np.array([asm.at(i, u)[0] for u in U])
            v = np.linalg.norm(np.diff(Q, axis=0), axis=1) / (U[1] - U[0]) / N
            out.append((i, self.slot_of[i], round(float(asm.paths[i]['cum'][-1]), 2),
                        round(float(np.linalg.norm(np.diff(P, axis=0), axis=1).max()), 3), round(float(v.max()), 3)))
        return out

    def _part_center(self, key):
        return np.asarray(self._CEN.get(key, (0, 0, PR.PP_H0 / 2)), np.float64)

    def _plan_parts(self, pos, yaw):
        fr = self.frames(pos, yaw)
        root = fr['root']
        inv = np.linalg.inv(root)
        out = {}
        for key in PART_KEYS:
            c = self._part_center(key)
            M0 = self._part_src(key, 1.0, PR.PP_H0)
            M1 = self._part_slot(key, fr, ARM_H)
            P0, P1 = G.xform(M0, c), G.xform(M1, c)
            A = P1 + root[:3, :3] @ np.asarray(self.PART_APPROACH[key], np.float64)
            e, a = G.xform(inv, P0), G.xform(inv, A)
            rc = max(np.hypot(e[0], e[1]), np.hypot(a[0], a[1]), self.PART_RC)
            te, ta = np.arctan2(e[1], e[0]), np.arctan2(a[1], a[0])
            dt = (ta - te + np.pi) % (2 * np.pi) - np.pi
            m = max(2, int(abs(dt) / np.radians(15)) + 1)
            arc = [G.xform(root, (rc * np.cos(te + dt * j / m), rc * np.sin(te + dt * j / m), e[2] + (a[2] - e[2]) * j / m))
                   for j in range(m + 1)]
            pts, cum = _polyline([P0] + arc + [A, P1])
            out[key] = dict(pts=pts, cum=cum, dA=cum[-2], M0=M0, M1=M1, c=c)
        return out

    def _part_M(self, key, u, fr, stack_h_final):
        """部件这一帧的矩阵和稿纸高度：u 见 place 的说明。返回 (M, stack_h, 阶段)；u<=0 返回 (None, ...)。
        12-02：飞的路线按 plan_assembly 算好的走（先往外绕到离大怪竖轴 PART_RC 米以外，再从自己那一侧的进场点平移进来），
        不再直线穿过身子。"""
        RISE = PART_RISE
        if u <= 0:
            return None, PR.PP_H0, None
        is_arm = key.startswith('arm')
        if u < RISE:
            r = back_out(u / RISE)
            return self._part_src(key, r, PR.PP_H0), PR.PP_H0, 'rise'
        s = (u - RISE) / (1 - RISE)
        M1 = self._part_slot(key, fr, stack_h_final)
        if s >= 1:
            return M1, (stack_h_final if is_arm else PR.PP_H0), 'on'
        pp = self._parts[key]
        v = _sm(s)
        d = v * pp['cum'][-1]
        P = _along(pp['pts'], pp['cum'], d)
        r = _c01(d / max(pp['dA'], 1e-9))
        _, R0, s0 = _pose_of(pp['M0'], pp['c'])
        _, R1, s1 = _pose_of(pp['M1'], pp['c'])
        M = _M_of(P, _R_of(_slerp(_q_of(R0), _q_of(R1), r)), s0 + (s1 - s0) * r, pp['c'])
        # 大怪这一帧在晃 / 哆嗦的话，越靠近身子越跟着它走
        dlt = M1 @ np.linalg.inv(pp['M1'])
        M = _blend_xf(np.eye(4), dlt, r) @ M
        sh = PR.PP_H0 + (stack_h_final - PR.PP_H0) * r if is_arm else PR.PP_H0
        return M, sh, 'fly'

    # ---------------------------------------------------------------- 摆
    def place(self, pk, f, pos=(0.15, 0.05), yaw=180.0, t=0.0, boxes=None, grow=1.0, arms=1.0, chest=1.0, head=1.0,
              cam=1.0, white=1.0, sway=0.0, roar=0.0, look=None, lean=0.0, head_pitch=0.0, hit=0.0, lamp='auto', stack=None,
              guard=True):
        """guard（12-02 第二轮加）：True（默认）= boxes 给了、又还没到 1（盒子还在飞）时，各件进度最多停在 PART_RISE（0.3，
        在原处冒出水面等着），不往身上飞——盒子没拼完时各件飞上去会穿进还在飞的盒子（实测 boxes=0.85 时胳膊进 10 号盒子 34 厘米）。
        被压住的件记在 info['held']，第一次压住时打一条警告。排帧时请让各件过 0.3 的那一帧在 boxes 走到 1 以后。False = 不管。"""
        self._asm_for(pos, yaw, grow)
        fr = self.frames(pos, yaw, t, sway, roar, look, lean, head_pitch, hit, f)
        bl = self._blast
        gone = set() if bl is None else {k for k, fb in bl['when'].items() if f >= fb}
        info = dict(kind='boss2', root=fr['root'], white={}, shown={}, boxes=[], feet=[], debris=[], gai=[None, None],
                    gai_id=None, gai_ids=[None, None], qr=None, qr_id=None, screen=None, screen_id=None, badge=None, mouth=None,
                    eyes=None, cam_lamp=None, head=None, head_top=None, held=[])
        tops = [0.0]
        # ---- 盒子
        if boxes is not None:
            ub = np.atleast_1d(np.asarray(boxes, np.float64))
            asm = self._asm_for(pos, yaw, grow)
            for i, bx in enumerate(self.rain.boxes):
                if ('box%d' % i) in gone:
                    continue
                u = float(ub[i] if len(ub) > 1 else ub[0])
                M1 = self.slot_matrix(i, fr)
                if u >= 1.0:
                    M = M1
                elif u <= 0.0:
                    M = self.rain.rest_matrix(i, grow=grow)
                else:
                    M, st = asm.matrix(i, u)
                    if st == 3:
                        M = M1
                    elif st == 2:                                    # 落位那一下：跟着大怪这一帧的晃、哆嗦走
                        M = M1 @ np.linalg.inv(asm.Mslot[i]) @ M
                bi = bx.place(pk, f, M=M)
                bi['index'] = i
                info['boxes'].append(bi)
                tops.append(float(bi['top'][2]))
                if abs(bi['base'][2]) < 0.05:
                    info['feet'].append(bi['Mb'])
        # ---- 各件
        U = dict(head=head, cam=cam, arm0=arms, arm1=arms, chest=chest)
        stack_final = ARM_H if stack is None else float(stack)
        hold = bool(guard) and boxes is not None and float(np.min(np.atleast_1d(np.asarray(boxes, np.float64)))) < 1.0
        got = {}
        for key in PART_KEYS:
            if key in gone:
                continue
            u = float(np.atleast_1d(U[key])[0])
            if hold and u > PART_RISE:                       # 盒子还没拼完：各件在原处等着，不往身上飞
                u = PART_RISE
                info['held'].append(key)
            M, sh, ph = self._part_M(key, u, fr, stack_final)
            info['shown'][key] = M is not None
            if M is None:
                continue
            wht = bool(white >= WHITE_AT[key] and ph == 'on')
            info['white'][key] = wht
            got[key] = (M, sh, ph, wht, u)
        # 这一帧的橙色焦点（同一帧最多一个）：手机在场 = 99+；否则还没转白的胳膊 = 「改」；否则还没转白的摄像机 = 灯
        if 'head' in got:
            foc = 'badge'
        elif any(k in got and not got[k][3] for k in ('arm0', 'arm1')):
            foc = 'gai'
        elif 'cam' in got and not got['cam'][3]:
            foc = 'lamp'
        else:
            foc = None
        info['focus'] = foc
        lamp_ = (1.0 if foc == 'lamp' else 0.0) if isinstance(lamp, str) else float(lamp)
        info['lamp'] = lamp_ if ('cam' in got and not got['cam'][3]) else 0.0
        for key, (M, sh, ph, wht, u) in got.items():
            look_ = 'w' if wht else 'o'
            tops.append(float(G.xform(M, (0, 0, 0.5))[2]))
            self._put(pk, f, key, M, look_, sh, ph, lamp_, u, info)
        if info['held'] and not self._warned:
            import warnings
            warnings.warn('boss2：第 %d 帧盒子还没拼完（boxes<1），%s 的进度过了 %.1f，先压在 %.1f 等着（见 Boss2.place 的 guard）'
                          % (f, '、'.join(info['held']), PART_RISE, PART_RISE), stacklevel=2)
            self._warned = True
        # ---- 炸飞的东西
        if bl is not None:
            self._place_debris(pk, f, info)
        info['top'] = max(tops)
        return info

    def _put(self, pk, f, key, M, look_, sh, ph, lamp, u, info):
        if key == 'head':
            for p in ('body', 'screen'):
                pk.xf(f, self.n('head', look_, p), M)
            self._head_info(M, look_, info)
        elif key == 'cam':
            loc = PR.Camera('x')._pose(0.0)
            for p in ('body', 'lens', 'glass', 'handle'):
                pk.xf(f, self.n('cam', look_, p), M @ loc[p])
            pk.xf(f, self.n('cam', look_, 'lamp'), M @ loc['lamp'])
            if look_ == 'o':
                pk.glow(f, self.n('cam', 'o', 'lamp'), ACCENT, PR.LAMP_POWER * float(lamp))
            info['cam_lamp'] = G.xform(M, PR.CAM_LAMP)
        elif key == 'chest':
            for p in ('board', 'face'):
                pk.xf(f, self.n('chest', look_, p), M)
            if ph == 'rise' or (ph == 'fly' and u < 0.42):          # 刚冒出来时连柱子一起，飞起来以后柱子沉回水里
                Ms = M if ph == 'rise' else self._part_src('chest', 1.0 - _c01((u - 0.3) / 0.12), PR.PP_H0)
                for p in ('stand', 'label'):
                    pk.xf(f, self.n('chest', 'o', p), Ms)
            info['qr'] = G.xform(M, PR.QRBoard('x')._face_local()[1])
            info['qr_id'] = _WHITE['qr']['face'] if look_ == 'w' else _ORIG['qr']['face']
            info['chest'] = G.xform(M, (0, 0, PR.QR_ZC))
        else:
            a = int(key[-1])
            st = self.arm[a]
            loc = st._pose(0.0, height=sh, curl=0.0)
            for part, Mp in loc.items():
                pk.xf(f, self.n(key, look_, part), M @ Mp)
            _, cl, _ = st._face_local()
            info['gai'][a] = G.xform(M @ loc['top'], cl)
            info['gai_id'] = ID_W_FACE if look_ == 'w' else PR.ID_FACE
            info['gai_ids'][a] = info['gai_id']             # 12-02 第二轮：两条胳膊各记各的（转白扫过两条之间那一帧编号不一样）

    def _head_info(self, M, look_, info):
        w, h, x, z = PR.PH_SCR_W / 2, PR.PH_SCR_H / 2, PR.PH_SCR_X + 0.0006, PR.PH_SCR_Z
        scr = G.xform(M, np.array([(x, -w, z + h), (x, w, z + h), (x, w, z - h), (x, -w, z - h)]))
        info['screen'] = scr
        info['screen_id'] = ID_W_SCREEN if look_ == 'w' else PR.ID_SCREEN
        info['badge'] = G.xform(M, (x, w, z + h))
        fwd = G.norm(M[:3, 0])
        info['mouth'] = G.xform(M, (x, 0, z - h * 0.75)) + fwd * 0.15
        info['eyes'] = G.xform(M, np.array([(x, -w * 0.92, z + h * 0.62), (x, w * 0.92, z + h * 0.62),
                                            (x, w * 0.92, z - h * 0.18), (x, -w * 0.92, z - h * 0.18)]))
        info['head'] = G.xform(M, (0, 0, PR.PH_H / 2))
        info['head_top'] = G.xform(M, (0, 0, PR.PH_H))

    # ---------------------------------------------------------------- 连环爆
    def plan_blast(self, f0, kw=None, dt=2.4, order=None, fx=None, sp=None, wt=None, scale=1.0, sheets=15, seed=31):
        """登记连环爆：从第 f0 帧起，从头往下一件一件炸，每 dt 帧一下（默认 16 下 × 2.4 帧 = 36 帧 = 1.5 秒）。登记以后照常每帧 place。
          kw     开炸那一刻给 place 的参数（pos、yaw、roar、look…）：飞出去的东西从这个姿势上起飞（炸的过程中大怪不再动）
          order  炸的顺序，默认 [head, [arm0, arm1], chest, cam, 12 个盒子从上往下一个一个]；每一项是部件名或部件名列表（同一下一起炸）
          fx     FXSet：每一下登记一次小爆炸（火球、黑烟、火花、镜头抖），只有第一下和最后一下白闪；不给就不登记
          sp / wt Spray 和「帧 → 世界秒」的函数：东西落水那一刻出一朵水花和一圈涟漪；不给就不登记
          sheets 胳膊炸开时飞出几张纸（两条一共，≤ 15）
        每一下飞出一样东西：手机翻着飞出去、稿纸炸成一张张飘下来、二维码牌往下沉进水里、摄像机从肩上栽进水里、盒子一个个炸开（盖子飞出去）。
        返回 [(帧, 部件名, 世界坐标)]（给声音和镜头用）。"""
        kw = dict(kw or {})
        kw.pop('boxes', None)
        self._asm_for(kw.get('pos', (0.15, 0.05)), kw.get('yaw', 180.0), kw.get('grow', 1.0))
        fr = self.frames(**{k: v for k, v in kw.items() if k in ('pos', 'yaw', 't', 'sway', 'roar', 'look', 'lean',
                                                              'head_pitch')})
        if order is None:                                  # 12-02：盒子改成从上往下一个一个炸（分镜「盒子一个个炸开」），dt 默认 3.6 → 2.4
            boxes_top_down = sorted(range(len(self.rain.boxes)), key=lambda i: -self.slot_of[i])
            order = ['head', ['arm0', 'arm1'], 'chest', 'cam'] + ['box%d' % i for i in boxes_top_down]
        when, deb, evs = {}, [], []
        wlook = lambda key: 'w' if float(kw.get('white', 1.0)) >= WHITE_AT[key] else 'o'   # 炸开那一刻转没转白
        rng = _rng(seed, 5)
        root = fr['root']
        fwd = G.norm(root[:3, 0])
        side = G.norm(root[:3, 1])
        stack_final = ARM_H if kw.get('stack') is None else float(kw['stack'])
        n_beat = len(order)
        sheets = int(min(sheets, self.sheet_n))
        for b, item in enumerate(order):
            fb = float(f0) + dt * b
            items = item if isinstance(item, (list, tuple)) else [item]
            centers = []
            for key in items:
                when[key] = fb
                if key.startswith('box'):
                    i = int(key[3:])
                    M = self.slot_matrix(i, fr)
                    bx = self.rain.boxes[i]
                    bi = bx.info(bx.unit(M))
                    c = bi['center']
                    centers.append((c, bi['size']))
                    Ml = bx.unit(M)
                    v = np.array([rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), rng.uniform(0.17, 0.24)]) + fwd * 0.04
                    deb.append(dict(kind='lid', key=key, box=i, f0=fb, M0=Ml, c0=G.xform(Ml, (0, 0, BOX_H + LID_T / 2)),
                                    v=v, axis=G.norm(rng.normal(size=3)), spin=float(rng.uniform(0.35, 0.6)),
                                    h=bi['size'] * 0.6))
                elif key == 'head':
                    M = self._part_slot('head', fr, PR.PP_H0)
                    c = G.xform(M, (0, 0, PR.PH_H / 2))
                    centers.append((c, 1.2))
                    v = -fwd * 0.09 + side * rng.uniform(-0.03, 0.03) + np.array([0, 0, 0.21])
                    deb.append(dict(kind='head', key=key, f0=fb, M0=M, c0=c, v=v, axis=side, spin=-0.42, h=PR.PH_H * PHONE_K,
                                    look=wlook(key)))
                elif key == 'cam':
                    M = self._part_slot('cam', fr, PR.PP_H0)
                    c = G.xform(M, (0, 0, 0.2))
                    centers.append((c, 0.8))
                    v = side * 0.07 + fwd * 0.03 + np.array([0, 0, 0.09])
                    deb.append(dict(kind='cam', key=key, f0=fb, M0=M, c0=c, v=v, axis=G.norm(fwd + side * 0.3), spin=0.3, look=wlook(key),
                                    h=PR.Camera.H * CAM_K))
                elif key == 'chest':
                    M = self._part_slot('chest', fr, PR.PP_H0)
                    c = G.xform(M, (0, 0, PR.QR_ZC))
                    centers.append((c, 0.9))
                    v = fwd * 0.035 + np.array([0, 0, 0.02])
                    deb.append(dict(kind='chest', key=key, f0=fb, M0=M, c0=c, v=v, axis=side, spin=0.05, h=PR.QR_W * QR_K,
                                    look=wlook(key)))
                else:                                        # 胳膊 → 一张张纸
                    a = int(key[-1])
                    M = self._part_slot(key, fr, stack_final)
                    base = G.xform(M, (0, 0, 0))
                    tip = G.xform(M, (0, 0, stack_final))
                    centers.append(((base + tip) / 2, 0.7))
                    k_here = sheets // 2 + (sheets % 2 if a == 0 else 0)
                    for s in range(k_here):
                        si = len([d for d in deb if d['kind'] == 'sheet'])
                        u = (s + 0.5) / k_here
                        p0 = base + (tip - base) * u
                        dirh = G.norm(np.array([rng.normal(), rng.normal(), 0.0]) + fwd * 0.8)
                        deb.append(dict(kind='sheet', key=key, sheet=si, f0=fb + rng.uniform(0, 1.5), c0=p0,
                                        v=dirh * rng.uniform(0.05, 0.10) + np.array([0, 0, rng.uniform(0.05, 0.12)]),
                                        yaw0=float(rng.uniform(0, 360)), om=float(rng.uniform(0.22, 0.34)),
                                        ph=float(rng.uniform(0, 6.28)), sway=float(rng.uniform(0.18, 0.32)),
                                        swd=G.norm(np.array([rng.normal(), rng.normal(), 0.0])), rock=float(rng.uniform(28, 48)),
                                        size=0.34 * ARM_K * rng.uniform(0.85, 1.0), term=float(rng.uniform(0.085, 0.11))))
            cpos = np.mean([c for c, _ in centers], axis=0)
            evs.append((fb, '+'.join(items), cpos))
            if fx is not None:
                for c, s in centers:
                    sc = 0.11 * scale * (s / 0.8) ** 0.7
                    R = 4.2 * sc
                    fl = 0.3 if b in (0, n_beat - 1) else 0.0
                    fx.blast(fb, (c[0], c[1], max(c[2] - 0.6 * R, 0.0)), scale=sc, flash=fl, smoke=True,
                             debris=items[0].startswith('box'), shake=True, ground=0.0, linger=6.0, debris_speed=0.8)
        self._blast = dict(when=when, debris=deb, f0=float(f0), dt=float(dt))
        if sp is not None and wt is not None:
            for d in deb:
                fe = self._water_entry(d)
                if fe is None:
                    continue
                p = self._debris_center(d, fe - d['f0'])
                big = d['kind'] in ('head', 'chest', 'cam')
                sp.emit(wt(fe), (p[0], p[1], 0.0), direction=(0, 0, 1), n=10 if big else 4, speed=2.6 if big else 1.2,
                        spread=40, size=0.7 if big else 0.3, ring=False)
                sp.ripple(wt(fe), (p[0], p[1], 0.0), r_max=1.1 if big else 0.4, life=0.8, power=0.6, rings=2 if big else 1)
        return evs

    # 每件碎块的轨迹
    def _debris_center(self, d, a):
        a = max(float(a), 0.0)
        if d['kind'] == 'sheet':
            k = 7.0
            e = 1 - np.exp(-a / k)
            vh = d['v'].copy()
            vh[2] = 0
            p = d['c0'] + vh * k * e
            vz0, term = d['v'][2], d['term']
            z = d['c0'][2] + vz0 * 5.0 * (1 - np.exp(-a / 5.0)) - term * (a - 5.0 * (1 - np.exp(-a / 5.0)))
            p = p + d['swd'] * d['sway'] * np.sin(d['om'] * a + d['ph'])
            p[2] = max(z, 0.004)
            return p
        p = d['c0'] + d['v'] * a
        p[2] -= 0.5 * GRAV * a * a * (0.75 if d['kind'] == 'chest' else 1.0)
        return p

    def _water_entry(self, d):
        """碎块落到水面那一帧（f0 之后），落不到返回 None。"""
        for a in np.arange(0.0, 120.0, 0.25):
            p = self._debris_center(d, a)
            if d['kind'] == 'sheet':
                if p[2] <= 0.0041:
                    return d['f0'] + a
            elif p[2] <= 0.0:
                return d['f0'] + a
        return None

    def _place_debris(self, pk, f, info):
        for d in self._blast['debris']:
            a = f - d['f0']
            if a < 0:
                continue
            c = self._debris_center(d, a)
            kd = d['kind']
            if kd == 'sheet':
                fe = self._water_entry(d)
                if fe is not None and f > fe + 16:                    # 漂一会儿沉掉
                    continue
                on_water = fe is not None and f >= fe
                if on_water:
                    rot = G.R('Z', d['yaw0'] + d['om'] * 30)
                    c = c.copy()
                    c[2] = 0.004 - 0.02 * _c01((f - fe - 8) / 8)
                else:
                    rk = d['rock'] * np.sin(d['om'] * a + d['ph'] + 1.3)
                    rot = G.R('Z', d['yaw0'] + np.degrees(d['om'] * 0.5 * a)) @ G.R('X', rk) @ G.R('Y', 0.5 * rk)
                M = G.T(c) @ rot @ G.S((d['size'], d['size'], 1.0))
                pk.xf(f, self.n('sheet%d' % d['sheet']), M)
                info['debris'].append(dict(kind='sheet', center=c))
                continue
            if c[2] < -0.6 * d['h'] - 0.05:                             # 整个沉下去了
                continue
            R = G.R_axis(d['axis'], np.degrees(d['spin'] * a))
            M = G.T(c) @ R @ G.T(-d['c0']) @ d['M0']
            if kd == 'lid':
                bx = self.rain.boxes[d['box']]
                pk.xf(f, bx.n('lid'), M)
            elif kd == 'head':
                for p in ('body', 'screen'):
                    pk.xf(f, self.n('head', d['look'], p), M)
                sub = {}
                self._head_info(M, d['look'], sub)
                info['debris'].append(dict(kind='head', center=c, screen=sub['screen'], screen_id=sub['screen_id'],
                                           badge=sub['badge']))
            elif kd == 'cam':
                loc = PR.Camera('x')._pose(0.0)
                for p in ('body', 'lens', 'glass', 'handle', 'lamp'):
                    pk.xf(f, self.n('cam', d['look'], p), M @ loc[p])
                info['debris'].append(dict(kind='cam', center=c))
            elif kd == 'chest':
                for p in ('board', 'face'):
                    pk.xf(f, self.n('chest', d['look'], p), M)
                info['debris'].append(dict(kind='chest', center=c, qr=G.xform(M, PR.QRBoard('x')._face_local()[1]),
                                           qr_id=ID_W_FACE if d['look'] == 'w' else PR.ID_FACE))

    def blast_done(self):
        """最后一件炸掉、所有碎块落水沉完的帧（之后什么都不剩）。没登记连环爆返回 None。"""
        if self._blast is None:
            return None
        last = max(self._blast['when'].values())
        end = last
        for d in self._blast['debris']:
            fe = self._water_entry(d)
            if fe is not None:
                end = max(end, fe + (16 if d['kind'] == 'sheet' else 10))
        return float(end)


# ================================================================ 漂在水面上的「新」小盒子

class FloatBox(AIBox):
    """漂在水面上、贴着「新」的小盒子（第 8 段被梦里那一章盖沉）。AIBox 的子类，用法一样，只是 place 换成漂的参数：
    FloatBox(name, size=0.5, color=1, sticker=True, sticker_on='lid', draft=0.22, ai=False)
      size       边长（米）。12-02 第二轮默认 0.32 → 0.5：第 8 段俯拍（SLEEP_CAM）里「新」才有 45 像素（半尺寸）；0.32 只有 31–34。
      sticker_on 「新」贴纸贴在哪：'lid'（默认，12-02 改：盖子顶面正中，第 8 段俯拍看得见）/ 'front'（正面右上角，平视机位用）
      sticker    同 AIBox；贴在盖子上时 True = 半径 STK_LID（12-02 第二轮 0.36 → 0.48 × 边长）
      draft      吃水：漂着时盒子高度的几成泡在水里（12-02 加，默认 0.22；原来写死 0.30，会把「AI」下半截泡掉）。
                 「AI」字（12-02 起）只放在每一面水线以上那块。
      ai         侧面贴不贴「AI」（12-02 第二轮加，默认 False：俯拍里侧面斜着、压在阴影排线里，看着是一团乱线；
                 第 8 段上屏的字也没有「AI」）。True = 照旧四面都贴（draw_box 按 info['ai'] 画）。
    place(pk, f, pos=(x, y), yaw=0, t=0, sink=0, squash=1, bob=1) -> info
      t      世界时间（秒）：上下浮（±2.5 厘米）、前后左右晃（±5°）跟着它走
      sink   0 = 漂着、1 = 整个沉下去（这一帧不摆）；被盖中时先给 squash 压扁、停一两帧、再把 sink 走到 1
      squash 压扁（底面不动）
    info 多一个 waterline（和水面相交那一圈的四个点，画白色水线圈用；不相交为 None）。"""
    KIND = 'floatbox'
    ID_SHELLS = ID_FLOAT        # 12-03：盒子雨、大怪的盒子改黑壳以后，第 8 段这个还是原来的白壳（样式照抄 117 / 119）
    ID_STK = ID_STICKER         # 白贴纸（同 12-03 以前）
    AI_FLOAT = dict(front=(0.10, 0.05, 0.90, 0.58), side=(0.12, 0.05, 0.88, 0.58))

    def __init__(self, name, size=0.5, color=1, sticker=True, sticker_on='lid', draft=0.22, ai=False):
        if sticker is True and sticker_on == 'lid':
            sticker = STK_LID
        super().__init__(name, size, color, light=False, sticker=sticker, sticker_on=sticker_on)
        self.draft = float(draft)
        self.show_ai = bool(ai)
        self.ai_rect = dict(front=self.AI_FLOAT['front'] if self.stk_on == 'lid' else _ai_front(self.stk_r),
                            side=self.AI_FLOAT['side'])

    def place(self, pk, f, pos=(0, 0), yaw=0.0, t=0.0, sink=0.0, squash=1.0, bob=1.0, **kw):
        h = self.height()
        wob = float(bob)
        z = -self.draft * h * squash + 0.025 * wob * np.sin(2 * np.pi * t / 1.7)
        z -= (h * squash + 0.05) * _ei(sink, 1.6)
        tilt = (5.0 * wob * np.sin(2 * np.pi * t / 2.3 + 0.7), 4.0 * wob * np.sin(2 * np.pi * t / 1.9))
        if sink >= 0.999:
            return dict(shown=False, waterline=None)
        p = np.asarray(pos, np.float64)
        M = self.matrix((p[0], p[1], z), yaw, 1.0, squash, tilt)
        info = super().place(pk, f, M=M, **kw)
        info['waterline'] = waterline_pts(info['Mb'])
        if not self.show_ai:
            info['ai'] = {}                                  # draw_box 见到空的就不贴「AI」
        return info


# ================================================================ 水线圈（盒子 / 大怪的腿 / 漂着的盒子和水面相交那一圈）

def waterline_pts(Mb, z=0.0):
    """单位盒子（Mb：单位 → 世界）四条竖棱和水面 z 的交点（按顺序围一圈）；没相交返回 None。"""
    Mb = np.asarray(Mb, np.float64)
    pts = []
    for cx, cy in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
        a = G.xform(Mb, (cx, cy, 0.0))
        b = G.xform(Mb, (cx, cy, BOX_H))
        if (a[2] - z) * (b[2] - z) > 0:
            if abs(a[2] - z) < 0.02:
                pts.append(a)
                continue
            return None
        s = (z - a[2]) / (b[2] - a[2]) if abs(b[2] - a[2]) > 1e-9 else 0.0
        pts.append(a + (b - a) * s)
    return np.array(pts)


def draw_waterline(cv, Mb_or_info, width=3.2, pad=0.045, ripple=0.0, t=0.0):
    """在水面上画一圈白线（和水面相交的地方），免得东西像飘在黑色虚空里。Mb_or_info：单位盒子的 Mb，或带 Mb / waterline 的 info。
    width 线宽（像素 @1080p），pad 往外让多少米；ripple>0 再往外画一圈淡一点、随 t 慢慢扩的涟漪。"""
    if isinstance(Mb_or_info, dict):
        pts = Mb_or_info.get('waterline')
        if pts is None and Mb_or_info.get('Mb') is not None:
            pts = waterline_pts(Mb_or_info['Mb'])
    else:
        pts = waterline_pts(Mb_or_info)
    if pts is None:
        return
    pts = np.asarray(pts, np.float64)
    c = pts.mean(axis=0)
    ring = c + (pts - c) * (1 + pad / max(np.linalg.norm(pts - c, axis=1).mean(), 1e-3))
    ring[:, 2] = 0.003
    loop = np.vstack([ring, ring[:1]])
    cv.poly3d(loop, width * cv.k, layer='ink_white', power=1.0)
    if ripple > 0:
        ph = (float(t) / 1.4) % 1.0
        r2 = c + (ring - c) * (1.25 + 0.6 * ph)
        r2[:, 2] = 0.003
        cv.poly3d(np.vstack([r2, r2[:1]]), max(1.0, width * 0.6 * cv.k), layer='ink_white', power=ripple * (1 - ph))


# ================================================================ 贴图（暂用；界面那一路做好正式的以后传进来替换）

_TEX = {}


def _cached(key, make):
    v = _TEX.get(key)
    if v is None:
        v = make()
        _TEX[key] = v
    return v


def tex_ai_temp():
    """临时的「AI」大字：黑色粗体（Impact），透明底，贴在白盒子侧面。正式版由界面那一路做。"""
    import over as O
    return _cached('ai', lambda: O.text('AI', 'impact', 300, fill=O.BLACK, rough=2.0, seed=21))


def tex_new_temp(accent=True):
    """临时的「新」贴纸图：accent=True 是强调色底、自适应黑白字、黑边（唯一的橙色焦点那个），False 是透明底黑字（贴在白贴纸上）。
    贴图整块铺满，靠贴纸的编号剪成十二角形。"""
    import over as O

    def make():
        S = 360
        t = O.text('新', 'lanting', 230, fill=ON_ACCENT if accent else O.BLACK,
                   stroke=10 if accent else 0, stroke_color=O.BLACK, seed=23)
        img = np.zeros((S, S, 4), np.float32)
        if accent:
            img[..., :3] = np.array(O.ACC, np.float32)
            img[..., 3] = 1.0
        h, w = t.shape[:2]
        y0, x0 = (S - h) // 2, (S - w) // 2
        ys, xs = slice(max(y0, 0), max(y0, 0) + min(h, S)), slice(max(x0, 0), max(x0, 0) + min(w, S))
        src = t[:min(h, S), :min(w, S)]
        a = src[..., 3:4]
        img[ys, xs, :3] = src[..., :3] * a + img[ys, xs, :3] * (1 - a)
        img[ys, xs, 3:4] = a + img[ys, xs, 3:4] * (1 - a)
        return img
    return _cached(('new', bool(accent)), make)


def tex_eyes(mood='angry', pupil=(0.0, 0.0), w=640, h=420):
    """手机屏上的两只怒眼：白色眼白（上沿往鼻梁斜着压下来）+ 黑眼珠 + 两道往里压的白眉。透明底，贴在黑屏上。
    mood：'angry'（瞪）/ 'roar'（吼：眼睁更大、眼珠缩小）。pupil=(左右, 上下)：眼珠往哪看（-1..1，+ = 往右 / 往下）。"""
    key = ('eyes', mood, round(float(pupil[0]), 2), round(float(pupil[1]), 2), w, h)

    def make():
        ss = 3
        W, H = w * ss, h * ss
        m = np.zeros((H, W), np.uint8)
        pm = np.zeros((H, W), np.uint8)
        roar = mood == 'roar'
        for sd in (-1, 1):
            cx, cy = W * (0.5 + sd * 0.235), H * 0.60
            rx, ry = W * 0.175, H * (0.27 if roar else 0.22)
            ang = np.linspace(0, 2 * np.pi, 72, endpoint=False)
            pts = np.stack([cx + rx * np.cos(ang), cy + ry * np.sin(ang)], 1)
            # 怒：上沿从外眼角往鼻梁斜着压下来，砍掉一块
            yo, yi = cy - ry * (0.95 if roar else 0.70), cy - ry * (0.05 if roar else -0.25)
            xo, xi = cx + sd * rx * 1.1, cx - sd * rx * 1.1
            keep = []
            for x, y in pts:
                u = (x - xo) / (xi - xo)
                ylim = yo + (yi - yo) * u
                keep.append((x, max(y, ylim)))
            cv2.fillPoly(m, [np.round(np.array(keep)).astype(np.int32)], 255, cv2.LINE_AA)
            # 眉：一道粗白条，外高里低
            bw = H * 0.075
            b0 = np.array([xo + sd * W * 0.01, yo - H * 0.11])
            b1 = np.array([xi - sd * W * 0.03, yi - H * 0.07])
            nrm = G.norm(np.array([-(b1 - b0)[1], (b1 - b0)[0]]))
            poly = np.array([b0 + nrm * bw / 2, b1 + nrm * bw * 0.35, b1 - nrm * bw * 0.35, b0 - nrm * bw / 2])
            cv2.fillPoly(m, [np.round(poly).astype(np.int32)], 255, cv2.LINE_AA)
            # 眼珠
            pr = W * (0.045 if roar else 0.062)
            px = cx + float(pupil[0]) * rx * 0.45 - sd * rx * 0.12
            py = cy + ry * 0.18 + float(pupil[1]) * ry * 0.35
            cv2.circle(pm, (int(px), int(py)), int(pr), 255, -1, cv2.LINE_AA)
        m = cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        pm = cv2.resize(pm, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        img = np.zeros((h, w, 4), np.float32)
        img[..., :3] = (1 - pm)[..., None]
        img[..., 3] = m
        return img
    return _cached(key, make)


def tex_crack(seed=3, w=420, h=780, at=(0.5, 0.42)):
    """屏幕裂纹：从盖章那一点往四周裂开的白色折线（带黑边），透明底，贴满整块屏幕。"""
    def make():
        rng = _rng(seed, 9)
        ss = 2
        W, H = w * ss, h * ss
        white = np.zeros((H, W), np.uint8)
        c = np.array([W * at[0], H * at[1]])
        lines = []
        for k in range(9):
            a = 2 * np.pi * k / 9 + rng.uniform(-0.25, 0.25)
            p = c.copy()
            pts = [p.copy()]
            L = rng.uniform(0.55, 0.95) * max(W, H)
            n = 7
            for j in range(n):
                a2 = a + rng.uniform(-0.45, 0.45)
                p = p + np.array([np.cos(a2), np.sin(a2)]) * L / n
                pts.append(p.copy())
                if j == 2 and rng.random() < 0.6:
                    b = p.copy()
                    bp = [b.copy()]
                    for _ in range(3):
                        a3 = a2 + rng.choice([-1, 1]) * rng.uniform(0.5, 1.0)
                        b = b + np.array([np.cos(a3), np.sin(a3)]) * L / n * 0.8
                        bp.append(b.copy())
                    lines.append(bp)
            lines.append(pts)
        for pts in lines:
            cv2.polylines(white, [np.round(np.array(pts)).astype(np.int32)], False, 255, int(9 * ss), cv2.LINE_AA)
        r = int(0.06 * W)
        cv2.circle(white, tuple(np.round(c).astype(int)), r, 255, int(6 * ss), cv2.LINE_AA)
        black = cv2.dilate(white, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9 * ss, 9 * ss)))
        white = cv2.resize(white, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        black = cv2.resize(black, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        img = np.zeros((h, w, 4), np.float32)
        img[..., :3] = white[..., None]
        img[..., 3] = np.maximum(black, white)
        return img
    return _cached(('crack', seed, w, h, at), make)


def _fit_tex(quad, tex, fill=1.0):
    """在四边形里按贴图的宽高比居中放一块（不拉变形），fill 占多少。"""
    from day_ui import sub_quad
    q = np.asarray(quad, np.float64)
    wq = np.linalg.norm(q[1] - q[0])
    hq = np.linalg.norm(q[3] - q[0])
    a = tex.shape[1] / tex.shape[0]
    if wq / max(hq, 1e-9) > a:
        fw, fh = a * hq / wq * fill, fill
    else:
        fw, fh = fill, wq / a / hq * fill
    return sub_quad(q, (0.5 - fw / 2, 0.5 - fh / 2, 0.5 + fw / 2, 0.5 + fh / 2))


# ================================================================ draw：盒子

def _d2():
    """界面那一路（day_ui2）的正式贴图模块；没有就返回 None（用本模块的临时贴图）。"""
    try:
        import day_ui2 as D2
    except Exception:
        return None
    return D2 if hasattr(D2, 'tex_box_ai') and hasattr(D2, 'tex_box_xin') else None


def tex_box_ai():
    """盒子上的「AI」：有 day_ui2.tex_box_ai（界面那一路 12-02 交的正式贴图）就用它，没有用临时的 tex_ai_temp。"""
    D2 = _d2()
    return D2.tex_box_ai() if D2 is not None else tex_ai_temp()


def tex_box_new(accent=True):
    """盒子上的「新」：有 day_ui2.tex_box_xin 就用它（强调色底自适应黑白字 / 透明底黑字），没有用临时的 tex_new_temp。"""
    D2 = _d2()
    return D2.tex_box_xin(bool(accent)) if D2 is not None else tex_new_temp(bool(accent))


NEW_GLYPH = 0.58          # 「新」字高约占贴图边长的几成（day_ui2.tex_box_xin 的说明；临时贴图约 0.59）


def draw_box(cv, P, info, ai=None, new=None, accent=False, sides=SIDES, alpha=1.0, new_scale=1.0):
    """盒子上的字：看得见的几面贴「AI」大字，贴纸上贴「新」。info 是 AIBox.place 的 info（slim 过的也行）。
    ai / new：贴图（RGBA）；不给（12-02 起）= 界面那一路的正式贴图 day_ui2.tex_box_ai / tex_box_xin，没有才用临时的。
    accent：这个「新」是不是橙的（全画面最多一个橙色焦点）。True / False，或者 0..1 的数（12-02 加）= 黑「新」和橙「新」之间渐变
            （比如盒子里的光亮起来时把「新」从橙渐变成黑，同一帧只留一个橙色焦点）。给了 new 时只按 accent > 0.5 当真假用。
    12-03：黑壳（DARK_IDS）上的「AI」、黑贴纸上不是橙的「新」自动换成白字（传进来的黑字贴图照样给，这里换色）；橙「新」不变。"""
    import day_ui as DU
    if not info or not info.get('shown', True):
        return
    ai = tex_box_ai() if ai is None else ai
    ids_ = info['ids']
    sid = ids_['shell'] if isinstance(ids_, dict) else ids_[0]
    kid = int(ids_.get('sticker', ID_STICKER)) if isinstance(ids_, dict) else ID_STICKER
    if int(sid) in DARK_IDS:
        ai = _on_dark(ai)
    for s in sides:
        q = (info.get('ai') or {}).get(s)
        if q is None:                                        # 12-02 第二轮：FloatBox(ai=False) 的 info['ai'] 是空的
            continue
        DU.decal(cv, P, _fit_tex(q, ai, 0.95), sid, ai, alpha=alpha, inset=1.0)
    if info.get('sticker') is not None:
        a = float(accent)
        dk = kid in DARK_IDS
        if new is not None:
            if dk and a <= 0.5:
                new = _on_dark(new)
            DU.decal(cv, P, info['sticker'], kid, new, alpha=alpha, scale=new_scale, inset=0.5,
                     glow=0.25 if a > 0.5 else 0.0)
            return
        if a < 1.0:
            nb = tex_box_new(False)
            DU.decal(cv, P, info['sticker'], kid, _on_dark(nb) if dk else nb, alpha=alpha, scale=new_scale, inset=0.5)
        if a > 0.0:
            DU.decal(cv, P, info['sticker'], kid, tex_box_new(True), alpha=alpha * min(a, 1.0), scale=new_scale,
                     inset=0.5, glow=0.25 * min(a, 1.0))


_DARK_TEX = {}


def _on_dark(tex):
    """黑字贴图 → 同形状的白字（贴在黑壳 / 黑贴纸上）。按贴图对象缓存（界面那一路的贴图本身是缓存过的，同一张每次是同一个对象）。"""
    k = id(tex)
    hit = _DARK_TEX.get(k)
    if hit is not None and hit[0] is tex:
        return hit[1]
    out = np.array(tex, np.float32, copy=True)
    out[..., :3] = 1.0
    _DARK_TEX[k] = (tex, out)
    return out


def new_px(cv_or_P, info, half=True):
    """这个盒子的「新」字在画面上多高（像素，半尺寸；half=False 给 1080p）：贴纸外接方沿自身上下方向投影的长度 × NEW_GLYPH。
    cv_or_P：有 project 方法的画布，或者 (look_at 矩阵, 镜头焦距) 二元组（不出图自查用）。"""
    q = np.asarray(info['sticker'], np.float64)
    if isinstance(cv_or_P, tuple):
        M, lens = cv_or_P
        xy, _ = G.project(M, lens, (960, 540) if half else (1920, 1080), q)
    else:
        xy, _ = cv_or_P.project(q)
        xy = xy * ((540.0 / cv_or_P.H) if half else (1080.0 / cv_or_P.H))
    return float(np.linalg.norm((xy[0] + xy[1]) / 2 - (xy[3] + xy[2]) / 2) * NEW_GLYPH)


def draw_box_light(cv, info, k=1.0, t=0.0, rays=7, height=0.9):
    """盖子掀开时盒子里冒出来的橙光：盒口一团光晕 + 往上散开的几道光柱（光层，会被挡在前面的东西遮住）。
    k 亮度（0 不画）；height 光柱多高（米，按盒子边长 0.6 米算，盒子大小自动缩放）。"""
    if k <= 0 or not info or not info.get('shown', True):
        return
    up = np.asarray(info['up'], np.float64)
    m = np.asarray(info['mouth'], np.float64)
    s = float(info['size'])
    sc = s / 0.6
    open_k = _c01(float(info.get('lid', 0.0)) / 50.0)
    k = k * open_k
    if k <= 0:
        return
    cv.disc3d(m + up * 0.12 * sc, 0.30 * sc, layer='light', color=FIRE, power=0.55 * k, soft=1.0)
    cv.disc3d(m + up * 0.02 * sc, 0.20 * sc, layer='light', color=BOX_HOT, power=0.6 * k, soft=0.8)
    right = np.cross(up, np.asarray(cv.cam)[:3, 2])
    right = G.norm(right) if np.linalg.norm(right) > 1e-6 else np.array([1.0, 0, 0])
    for j in range(rays):
        u = (j + 0.5) / rays - 0.5
        wob = 0.08 * np.sin(2 * np.pi * (t * 0.9 + j * 0.37))
        a = m + right * u * s * 0.8
        b = m + up * height * sc * (0.75 + 0.25 * np.cos(j * 1.7)) + right * (u * s * 2.2 + wob * sc)
        pts = np.linspace(a, b, 8)
        w = np.linspace(5.0, 0.5, 8) * cv.k * sc * (1.0 if j % 2 == 0 else 0.6)
        cv.poly3d(pts, w, layer='light', color=ACCENT, power=0.5 * k)      # 细线直接用柿子橙（FIRE 在细线上会偏红）


def face_glow(cv, pos, k=1.0, r=0.26, out=0.42):
    """盒子里的光照在他脸上：脸前一团软的橙光（光层）。pos = 他头中心（hero anchors 的 head）；
    光团往镜头那边挪 out 米（不然在头里面，被脸挡掉）。点光只让脸变亮（排线变少），橙色靠这一团。"""
    if k <= 0:
        return
    p = np.asarray(pos, np.float64)
    eye = np.asarray(cv.cam)[:3, 3]
    p = p + G.norm(eye - p) * out
    cv.disc3d(p, r, layer='light', color=ACCENT, power=0.45 * k, soft=1.0)


# ================================================================ draw：大怪

def qr_face_tex():
    """二维码牌面贴图（同 day_common.qr_face_tex：day_ui.tex_qr 卡片上半截的正方形）。"""
    import day_ui as DU

    def make():
        img = DU.tex_qr()
        w = img.shape[1]
        return np.ascontiguousarray(img[:w])
    return _cached('qr_face', make)


BADGE_GLYPH = 0.457       # day_ui.tex_badge('99+') 里白字「99+」占贴图高的几成（实测 85 / 186 行）
BADGE_MIN_PX = 45.0       # 「99+」字高至少多少像素（半尺寸；= 1080p 的 90 像素 = 画面高 1/12）


def badge_quad(screen, scale=1.0):
    """「99+」角标贴在手机屏右上角（中心压在角上往外伸出一点）。宽 = 屏宽的 0.72 倍 × scale。"""
    import day_ui as DU
    q = np.asarray(screen, np.float64)
    right = q[1] - q[0]
    up = q[0] - q[3]
    tex = DU.tex_badge('99+')
    w = np.linalg.norm(right) * 0.72 * scale
    h = w * tex.shape[0] / tex.shape[1]
    c = q[1] - G.norm(right) * w * 0.22 - G.norm(up) * h * 0.18
    return DU.quad(c, right, up, w, h), tex


def _unproject(cv, xy, depth):
    """画面像素点（cv 的分辨率）+ 沿视轴的距离 → 世界点（G.project 的反算，横向 36 毫米传感器）。"""
    M = np.asarray(cv.cam, np.float64)
    lens = float(cv.lens)
    fpx = lens / 36.0 * cv.W
    xy = np.asarray(xy, np.float64).reshape(-1, 2)
    pc = np.stack([(xy[:, 0] - cv.W / 2) / fpx * depth, -(xy[:, 1] - cv.H / 2) / fpx * depth, -np.full(len(xy), depth)], 1)
    return G.xform(M, pc)


def badge_fit(cv, screen, size=1.0, min_px=BADGE_MIN_PX):
    """「99+」角标这一帧的四个角：先按 badge_quad(screen, size)（贴在手机屏右上角，跟着手机转）；字高（沿角标自己的上下）
    不到 min_px 像素（半尺寸）时，换成正对镜头的通知气泡：字高正好 min_px，左下角压在手机屏右上角上、往右上伸出去，
    整块挪进画面里（离画面边 4 像素）。近景本来就够大的不变。min_px=0 不放大。
    返回 (四个角（世界）, 贴图, 放大了几倍, 字高像素（半尺寸）)。"""
    q, tex = badge_quad(screen, size)
    xy, d = cv.project(q)
    k_half = 540.0 / cv.H
    gl = float(np.linalg.norm((xy[0] + xy[1]) / 2 - (xy[3] + xy[2]) / 2)) * BADGE_GLYPH * k_half
    if min_px <= 0 or gl >= min_px or gl <= 1e-6 or np.any(d <= 0.05):
        return q, tex, 1.0, gl
    scr = np.asarray(screen, np.float64)
    cxy, cd = cv.project(scr[1:2])
    h = min_px / k_half / BADGE_GLYPH
    w = h * tex.shape[1] / tex.shape[0]
    x0, y0 = cxy[0, 0] - 0.12 * w, cxy[0, 1] - 0.85 * h          # 左下角压在屏幕右上角上，往右上伸出去（不挡怒眼）
    m = 4.0 / k_half
    x0 = float(np.clip(x0, m, cv.W - m - w))
    y0 = float(np.clip(y0, m, cv.H - m - h))
    rect = np.array([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)])
    qq = _unproject(cv, rect, float(cd[0]) * 0.97)
    return qq, tex, float(h / max(np.linalg.norm((xy[0] + xy[1]) / 2 - (xy[3] + xy[2]) / 2), 1e-6)), float(min_px)


GAI_GLYPH = 0.98 * 0.88  # 稿纸顶页上「改」字高占顶页贴字面的几成（day_ui.tex_gai 字占贴图 98%，贴在顶页 6%–94% 那块）
GAI_MIN_PX = 45.0         # 「改」是橙色焦点时字高至少多少像素（半尺寸）
GAI_SWITCH = 1.2          # gai_accent='auto'：两条胳膊画面上差不多大时固定橙 0 号，另一条大出 20% 才换（免得来回跳）
GAI_TAG_PAD = 1.05        # 「改」牌按字高 min_px × 1.05 做（出图后字边缘抗锯齿，按像素量会少 1 像素左右）


def gai_px(cv, q):
    """（12-02 第二轮加）稿纸顶页上的「改」在画面上多大（像素，半尺寸）：字框投到画面上的高、宽取小的那个（斜着看时字被压扁，
    读不读得出看窄的那边）。q = info['gai'][a]（顶页四个角）。cv：有 project / H 的画布。"""
    if q is None:
        return 0.0
    from day_ui import sub_quad
    xy, d = cv.project(sub_quad(np.asarray(q, np.float64), (0.06, 0.06, 0.94, 0.94)))
    if np.any(d <= 0.05):
        return 0.0
    h = np.linalg.norm((xy[0] + xy[1]) / 2 - (xy[3] + xy[2]) / 2)
    w = np.linalg.norm((xy[1] + xy[2]) / 2 - (xy[0] + xy[3]) / 2)
    return float(min(h, w) * 0.98 * (540.0 / cv.H))


def gai_hot(cv, info, gai_accent='auto', badge_on=None, pick=None):
    """（12-02 第二轮从 draw_boss 拆出来）这一帧哪条「改」是橙的：返回 (还没转白的胳膊编号列表, 橙的那条：0 / 1 / 'all' / None)。
    gai_accent、pick（= draw_boss 的 gai_pick）见 draw_boss。badge_on 不给 = 有手机屏就当 99+ 在场。"""
    gq = info.get('gai') or []
    wht = info.get('white', {})
    live = [a for a, q in enumerate(gq) if q is not None and not wht.get('arm%d' % a)]
    scr = info.get('screen')
    if badge_on is None:
        badge_on = scr is not None
    if gai_accent == 'auto':
        foc = info.get('focus', 'badge' if scr is not None else ('gai' if live else None))
        if badge_on or foc != 'gai' or not live:
            hot = None
        elif len(live) == 1:
            hot = live[0]
        elif pick in (0, 1):
            hot = int(pick)
        else:
            hot = 1 if _quad_px(cv, gq[1]) > GAI_SWITCH * _quad_px(cv, gq[0]) else 0
    elif gai_accent is True:
        hot = 'all'
    elif gai_accent is None or gai_accent is False:
        hot = None
    else:
        hot = int(gai_accent)
    return live, hot


def tex_gai_tag():
    """（12-02 第二轮加）正对镜头的「改」牌：白纸片（黑毛边）上一个橙色行楷「改」（day_ui.tex_gai，细黑边）。
    远景里稿纸胳膊上的「改」太小时，draw_boss 用它代替（见 gai_min_px）。返回 (贴图, 字高占牌高的几成)。"""
    import day_ui as DU
    import over as O

    def make():
        S = 360
        g = DU.tex_gai(270)
        sp = O.Sprite(S, S)
        ow = S * 0.035
        rr = DU._rrect(ow + 4, ow + 4, S - 2 * ow - 8, S - 2 * ow - 8, S * 0.06)
        sp.poly(rr, O.BLACK, rough=1.2, seed=41, grow=ow)
        sp.poly(rr, O.WHITE, rough=1.0, seed=42)
        sp.stamp(g, S / 2, S / 2)
        img = np.ascontiguousarray(sp.rgba())
        hot = accent_mask(img)      # 品牌色像素（字）；默认严格沿用原 R/B 判断
        rows = np.flatnonzero(hot.any(1))
        frac = float((rows.max() - rows.min() + 1) / img.shape[0]) if len(rows) else 0.6
        return img, frac
    return _cached('gai_tag', make)


def gai_tag_fit(cv, q, min_px=GAI_MIN_PX, tilt=-6.0):
    """（12-02 第二轮加）「改」牌这一帧的四个角（世界）：正对镜头，中心压在顶页中心上，字高 min_px × GAI_TAG_PAD 像素（半尺寸），
    往右下歪 tilt 度（像一张纸），整块挪进画面里（离画面边 4 像素）。返回 (四个角, 贴图)。"""
    tex, frac = tex_gai_tag()
    c3 = np.asarray(q, np.float64).mean(axis=0)
    cxy, cd = cv.project(c3[None])
    k_half = 540.0 / cv.H
    h = min_px * GAI_TAG_PAD / k_half / max(frac, 1e-3)
    m = 4.0 / k_half + h * 0.6
    cx = float(np.clip(cxy[0, 0], m, cv.W - m))
    cy = float(np.clip(cxy[0, 1], m, cv.H - m))
    a = np.radians(tilt)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    rect = np.array([(-h / 2, -h / 2), (h / 2, -h / 2), (h / 2, h / 2), (-h / 2, h / 2)]) @ R.T + (cx, cy)
    return _unproject(cv, rect, float(cd[0]) * 0.97), tex


def _seen(cv, P, q, obj_id):
    """顶页（四个角 q）投到画面上那块里，有几成像素的编号是 obj_id（被挡住、背对时是 0）。"""
    if q is None or P is None or 'id' not in P:
        return 1.0
    xy, d = cv.project(np.asarray(q, np.float64))
    if np.any(d <= 0.05):
        return 0.0
    m = np.zeros((cv.H, cv.W), np.uint8)
    cv2.fillPoly(m, [np.round(xy).astype(np.int32)], 1)
    n = int(m.sum())
    if n == 0:
        return 0.0
    return float((np.asarray(P['id'])[m > 0] == int(obj_id)).sum() / n)


def _quad_px(cv, q):
    if q is None:
        return 0.0
    xy, d = cv.project(np.asarray(q, np.float64))
    if np.any(d <= 0.05):
        return 0.0
    x, y = xy[:, 0], xy[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def draw_boss(cv, P, info, eyes='angry', pupil=(0.0, 0.0), badge=1.0, crack=0.0, gai=True, qr=True, boxes=True,
              eyes_alpha=1.0, ai=None, gai_accent='auto', badge_size=1.0, badge_min_px=BADGE_MIN_PX, gai_min_px=GAI_MIN_PX,
              gai_pick=None):
    """大怪身上的贴图：手机屏上的怒眼（eyes=None 不画；'angry' / 'roar'）、右上角橙色「99+」（badge 0..1 = 冒出来的缩放，0 = 熄掉不画）、
    屏幕裂纹（crack 0..1 = 裂开的程度，盖章以后给）、两条胳膊末端的「改」、护心镜二维码、每个盒子的「AI」（盒子上的「新」一律黑）。
    炸飞的手机（info['debris'] 里 kind='head'）也照样画屏幕裂纹。
    12-02 加（同一帧最多一个橙色焦点）：
      gai_accent  哪条胳膊的「改」是橙的：'auto'（默认）= 按 place 算好的 info['focus']：手机（99+）在场时两个「改」都黑，
                  只有胳膊在场时画面上大的那条橙、另一条黑；0 / 1 = 指定那条橙；None / False = 都黑；True = 都橙（12-02 以前的画法）。
                  转白以后的胳膊永远是黑「改」。
      badge_size  「99+」角标的大小（倍数，默认 1 = 屏宽 0.72 倍）
      badge_min_px 「99+」字高至少几像素（半尺寸，默认 45）：远景里自动以角标左下角为准往右上放大到这么大；0 = 不自动放大。
    12-02 第二轮加：
      gai_accent='auto' 两条胳膊画面上差不多大时固定橙 0 号，另一条大出 GAI_SWITCH（20%）才换成它（免得来回跳）。
      gai_pick    只在 gai_accent='auto' 时有用：0 / 1 = 「改」轮到当焦点时固定橙这条（两条都在、都没转白时），不按大小挑；
                  手机一到照样两条都黑。正片建议每个镜头给 gai_pick（选画面里一直看得见的那条），不要靠大小自动挑。
                  （gai_accent 直接给 0 / 1 是「不管 99+ 在不在都橙这条」，和 12-02 第一轮一样，会和 99+ 同时橙，正片别这么用。）
      gai_min_px  橙色那条「改」字高不到这么多像素（半尺寸，默认 45；字框投影的高、宽取小的）时，在顶页上叠一张正对镜头的
                  「改」牌（白纸片 + 橙「改」，字高正好 gai_min_px，见 tex_gai_tag / gai_tag_fit）；顶页被挡住（看得见的不到 2 成）时不叠。
                  近景本来够大的不变；0 = 不叠。只管橙的那条，黑的不叠。
      info 里有 gai_ids（每条胳膊各自的编号）就按条用；没有用 gai_id（老 info）。
    返回 dict(focus=这一帧画了的橙色焦点 'badge' / 'gai0' / 'gai1' / None, badge_scale=99+ 自动放大了几倍, badge_px=99+ 字高像素（半尺寸），
              gai_px=橙「改」在顶页上的字高（半尺寸）, gai_tag=有没有叠「改」牌)。"""
    import day_ui as DU
    import over as O
    out = dict(focus=None, badge_scale=1.0, badge_px=0.0, gai_px=0.0, gai_tag=False)
    if boxes:
        for bi in info.get('boxes', []):
            draw_box(cv, P, bi, ai=ai, sides=('front', 'right', 'left', 'back'))
    if qr and info.get('qr') is not None:
        DU.decal(cv, P, info['qr'], info['qr_id'], qr_face_tex(), inset=1.0)
    scr = info.get('screen')
    badge_on = scr is not None and badge > 0
    if gai:
        gq = info.get('gai') or []
        gids = info.get('gai_ids') or [None, None]
        live, hot = gai_hot(cv, info, gai_accent, badge_on, gai_pick)
        black = _cached('gai_black', lambda: O.recolor(DU.tex_gai(), O.BLACK))
        for a, q in enumerate(gq):
            if q is None:
                continue
            gid = gids[a] if a < len(gids) and gids[a] is not None else info['gai_id']
            orange = a in live and (hot == 'all' or hot == a)
            DU.decal(cv, P, DU.sub_quad(q, (0.06, 0.06, 0.94, 0.94)), gid, DU.tex_gai() if orange else black,
                     inset=1.0)
            if orange and out['focus'] is None:
                out['focus'] = 'gai%d' % a
                out['gai_px'] = gai_px(cv, q)
            if orange and gai_min_px > 0 and gai_px(cv, q) < gai_min_px and _seen(cv, P, q, gid) >= 0.2:
                tq, ttex = gai_tag_fit(cv, q, gai_min_px)
                DU.decal(cv, P, tq, None, ttex, inset=0.0)
                out['gai_tag'] = True
    if scr is not None:
        if eyes:
            DU.decal(cv, P, info['eyes'], info['screen_id'], tex_eyes(eyes, pupil), alpha=eyes_alpha * (1 - _c01(crack * 1.5)),
                     inset=0.5, glow=0.12)
        if badge > 0:
            q, tex, sc, px = badge_fit(cv, scr, badge_size, badge_min_px)
            DU.decal(cv, P, q, None, tex, scale=badge, glow=0.25)
            out.update(focus='badge', badge_scale=sc, badge_px=px * float(badge))
        if crack > 0:
            DU.decal(cv, P, scr, info['screen_id'], tex_crack(), alpha=_c01(crack * 2), inset=0.5, glow=0.3 * _c01(crack))
    for d in info.get('debris', []):
        if d.get('kind') == 'head' and crack > 0:
            DU.decal(cv, P, d['screen'], d['screen_id'], tex_crack(), inset=0.5)
        if d.get('kind') == 'chest' and qr:
            DU.decal(cv, P, d['qr'], d['qr_id'], qr_face_tex(), inset=1.0)
    return out


_SHELL_PARTS = [(np.array((-0.5, -0.5, 0.0)), np.array((0.5, 0.5, BOX_T))),                   # 底
                (np.array((0.5 - BOX_T, -0.5, 0.0)), np.array((0.5, 0.5, BOX_H))),            # 前墙（+X）
                (np.array((-0.5, -0.5, 0.0)), np.array((-0.5 + BOX_T, 0.5, BOX_H))),          # 后墙
                (np.array((-0.5, 0.5 - BOX_T, 0.0)), np.array((0.5, 0.5, BOX_H))),            # 右墙（+Y）
                (np.array((-0.5, -0.5, 0.0)), np.array((0.5, -0.5 + BOX_T, BOX_H)))]          # 左墙


def _group_of(name, others=()):
    """场景包里的物体名 → 属于哪一件（同一件里的零件不互相查）；不参加检查返回 None。"""
    p = name.split('.')
    if name.startswith('boss2.box.'):
        return 'box:' + p[2] if p[3] in ('shell', 'lid') else None
    if name.startswith('boss2.') and len(p) >= 4 and p[2] in PART_KEYS:
        return 'part:' + p[2]
    for pre in others:
        if name.startswith(pre):
            return pre.rstrip('.')
    return None


def check_pack(pk, frames, tol=0.01, others=(), only=None):
    """自查：场景包里本模块的东西逐帧两两查穿插（有向包围盒：每个零件按它自己网格的外接盒，跟着它这一帧的矩阵走）。
      分组：每个盒子（壳 + 盖）一组、大怪的手机 / 摄像机 / 二维码牌 / 两条胳膊各一组；同一组里的零件不互相查。
      others  另外要一起查的物体名前缀（比如 ('hero.', 'mob.big.')，各算一组）；only = 只报含这几组之一的对。
      tol     穿进去不到这么深（米）的不报（贴着放的东西数值上会有毫米级的「碰」）。
    返回 [(帧, 组甲, 组乙, 深度米, 物体甲, 物体乙)]，每一帧每一对组只报最深的一处。"""
    objs = []
    for o in pk.objects:
        if o['dyn']:
            continue
        g = _group_of(o['name'], others)
        if g is None:
            continue
        if o['mesh'] == 'boss2.box.shell':            # 盒身是空心的：拆成底 + 四面墙（套娃、盒子里埋机器人才不算穿插）
            for lo, hi in _SHELL_PARTS:
                objs.append((o['name'], g, lo, hi))
            continue
        v = np.asarray(pk.meshes[o['mesh']]['v'], np.float64)
        objs.append((o['name'], g, v.min(0), v.max(0)))
    out = []
    for f in frames:
        vis = [(n, g, lo, hi) for n, g, lo, hi in objs if pk._vis[n][f]]
        if len(vis) < 2:
            continue
        Ms = np.array([pk._xf[n][f] for n, _, _, _ in vis])
        los = np.array([lo for _, _, lo, _ in vis])
        his = np.array([hi for _, _, _, hi in vis])
        A = Ms[:, :3, :3]
        nrm = np.linalg.norm(A, axis=1)
        ax = A / np.maximum(nrm[:, None, :], 1e-12)
        c = np.einsum('nij,nj->ni', A, (los + his) / 2) + Ms[:, :3, 3]
        e = (his - los) / 2 * nrm
        gs = [g for _, g, _, _ in vis]
        ii, jj = np.triu_indices(len(vis), 1)
        keep = np.array([gs[i] != gs[j] and (only is None or gs[i] in only or gs[j] in only) for i, j in zip(ii, jj)], bool)
        ii, jj = ii[keep], jj[keep]
        if len(ii) == 0:
            continue
        dep = obb_depth((c[ii], ax[ii], e[ii]), (c[jj], ax[jj], e[jj]))
        best = {}
        for k in np.nonzero(dep > tol)[0]:
            i, j = ii[k], jj[k]
            key = tuple(sorted((gs[i], gs[j])))
            if key not in best or dep[k] > best[key][0]:
                best[key] = (float(dep[k]), vis[i][0], vis[j][0])
        for key, (d, a, b) in sorted(best.items()):
            out.append((int(f), key[0], key[1], round(d, 4), a, b))
    return out


def check_verts(pk, frames, prefixes=('hero.', 'mob.'), tol=0.005, skip=('eye_glow', 'stalk', 'ball')):
    """自查（12-02 加）：别人的东西（他、三只……按物体名前缀）每个顶点有没有进到本模块盒子的壁、底、盖里。
    盒子是空心的：进到盒子里面的空腔不算（埋在盒子里的三只、套娃）；天线（stalk、ball）本来就穿过盖子露出来，默认不查。
    比 check_pack 准（不按外接盒算），慢一些。tol 米以内不报。
    返回 [(帧, 前缀后第一段名字（'hero' / 'mob.big'…）, 盒子名, '壳' / '盖', 深度米, 物体名)]，每帧每对只报最深的。"""
    groups = {}
    for o in pk.objects:
        n = o['name']
        if any(n.endswith(k) for k in skip):
            continue
        for pre in prefixes:
            if n.startswith(pre):
                rest = n[len(pre):].split('.')
                g = pre + rest[0] if len(rest) > 1 else pre.rstrip('.')
                groups.setdefault(g, []).append(o)
    boxes = [o['name'][:-len('.shell')] for o in pk.objects if o['name'].startswith('boss2.box.') and o['name'].endswith('.shell')]
    e = 0.5 + LID_O
    out = []
    for f in frames:
        for g, objs in groups.items():
            P, src = [], []
            for o in objs:
                n = o['name']
                if not pk._vis[n][f]:
                    continue
                v = np.asarray(pk._dyn[n][f], np.float64) if o['dyn'] else \
                    G.xform(pk._xf[n][f], np.asarray(pk.meshes[o['mesh']]['v'], np.float64))
                P.append(v)
                src += [n] * len(v)
            if not P:
                continue
            P = np.concatenate(P)
            src = np.array(src)
            for bx in boxes:
                if not pk._vis[bx + '.shell'][f]:
                    continue
                for part, M in (('壳', pk._xf[bx + '.shell'][f]), ('盖', pk._xf[bx + '.lid'][f])):
                    lp = G.xform(np.linalg.inv(M), P)
                    s = float(np.linalg.norm(np.asarray(M)[:3, 0]))
                    if part == '壳':
                        m = (np.abs(lp[:, 0]) < 0.5) & (np.abs(lp[:, 1]) < 0.5) & (lp[:, 2] > 0) & (lp[:, 2] < BOX_H)
                        m &= ~((np.abs(lp[:, 0]) < 0.5 - BOX_T) & (np.abs(lp[:, 1]) < 0.5 - BOX_T) & (lp[:, 2] > BOX_T))
                        if not m.any():
                            continue
                        d = np.min(np.stack([0.5 - np.abs(lp[m, 0]), 0.5 - np.abs(lp[m, 1]), lp[m, 2], BOX_H - lp[m, 2]], 1), 1)
                    else:
                        m = (np.abs(lp[:, 0]) < e) & (np.abs(lp[:, 1]) < e) & (lp[:, 2] > BOX_H) & (lp[:, 2] < BOX_H + LID_T)
                        if not m.any():
                            continue
                        d = np.min(np.stack([e - np.abs(lp[m, 0]), e - np.abs(lp[m, 1]), lp[m, 2] - BOX_H,
                                             BOX_H + LID_T - lp[m, 2]], 1), 1)
                    k = int(np.argmax(d))
                    if d[k] * s > tol:
                        out.append((int(f), g, bx.split('.')[-1], part, round(float(d[k] * s), 4), str(src[m][k])))
    return out


def draw_boss_waterlines(cv, info, t=0.0, ripple=0.4):
    """大怪站在水里的那几个盒子（两条腿最下面）脚下各一圈水线。"""
    for Mb in info.get('feet', []):
        draw_waterline(cv, Mb, ripple=ripple, t=t)


if __name__ == '__main__':
    # 不出图自查：盒子雨落点、埋人位置、大怪各部分高度
    r = BoxRain()
    print('盒子雨', len(r.boxes), '个；颜色（壳, 盖）', [(b.color, b.lid_color) for b in r.boxes])
    for i, s in enumerate(r.rest):
        print('  %2d  xy=(%.2f, %.2f)  底 %.2f  顶 %.2f  边长 %.2f  第 %d 个落' % (i, s['xy'][0], s['xy'][1], s['z'], s['top'],
                                                                           s['size'], r.order.index(i)))
    print('埋好', r.bury())
    print('大怪总高 %.2f 米 = 他（%.3f）的 %.2f 倍' % (BOSS_H, HERO_H, BOSS_H / HERO_H))
