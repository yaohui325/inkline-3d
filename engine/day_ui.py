"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

《超级个体的一天》用到的平面件：贴图、左上任务栏、日历撕页转场、几个漫画小符号。

全部是二维的：只画在 comp.Canvas 上（镜头的 draw 里调），不建三维物体、不占物体编号。
颜色只有黑、白、柿子橙（ACC）；日历纸是米白。随机数一律固定种子，同一帧出两次一模一样。
尺寸参数按 1080p 像素写（内部乘 cv.k），三维尺寸按米；t / g 都是「出现后过了几帧」。

用法（镜头的 draw 里）：
  import day_ui as D
  # 贴图：四个角的世界坐标（左上、右上、右下、左下）+ 物体编号（只贴在这个编号的像素上，被挡住的自动剪掉）
  D.decal(cv, P, D.box_patch(M, (0.42, 0.07, 0.78), '-y', (0.78, 0.12), 0.15, D.tex_badge()), 91, D.tex_badge(),
          scale=D.pop(f - 6))
  D.scan(cv, P, D.sub_quad(card, D.QR_RECT), 90, (f - 28) / 12)      # 扫码光线，进度 0..1
  D.taskbar(cv, f - 0, (D.ding(f - 14), D.ding(f - 20), D.ding(f - 26)))   # 镜头第 0 帧滑进来，三个 ◇ 依次亮
  D.calendar(cv, f / 24)                                              # 日历撕页，进度 0..1
  D.ring_lines(cv, 闹钟中心, f); D.buzz_lines(cv, 手机中心, f); D.anger(cv, 太阳穴, f - 20)
"""
import numpy as np
import cv2
import comp
import over as O
from brand import ON_ACCENT

ACC = O.ACC
BLACK = O.BLACK
WHITE = O.WHITE
PAPER = (0.96, 0.94, 0.87)        # 日历纸正面：米白
PAPER_BACK = (0.90, 0.88, 0.81)   # 纸背：略暗一点

_TEX = {}


def _cached(key, make):
    v = _TEX.get(key)
    if v is None:
        v = make()
        _TEX[key] = v
    return v


def _c01(x):
    return float(np.clip(x, 0.0, 1.0))


def _eob(x, s=1.70158):
    """先冲过头再回来（ease out back）：s=1.7 冲过 10%，s=3 冲过 25%。"""
    x = _c01(x) - 1.0
    return 1.0 + (s + 1.0) * x ** 3 + s * x ** 2


def _rgba(img):
    a = np.asarray(img, np.float32)
    if a.max() > 1.5:
        a = a / 255.0
    if a.shape[2] == 3:
        a = np.concatenate([a, np.ones(a.shape[:2] + (1,), np.float32)], axis=2)
    return a


# ================================================================ 时间小工具
def pop(t, dur=6, over=3.0):
    """冒出来：0 → 放大冲过头 → 1（放大回弹）。over=3 冲过约 25%。t<0 返回 0。给 decal 的 scale 用。"""
    if t < 0:
        return 0.0
    return _eob(t / float(dur), over)


def ding(t, dur=6):
    """任务栏 ◇ 亮起的进度：t<0 为 0，dur 帧走到 1。变回 ◇ 用 1 - ding(t, 4)。"""
    if t < 0:
        return 0.0
    return _c01(t / float(dur))


# ================================================================ 1. 贴图
def box_face(M, size, face, rect=(0, 0, 1, 1), center=(0, 0, 0), lift=0.003):
    """盒子（geom.box(sx, sy, sz, center) 再乘 4×4 矩阵 M）某个面上的一块矩形 → 四个角的世界坐标（左上、右上、右下、左下）。
    face：'-y'（正面，上 = +Z）/ '+y' / '-x' / '+x' / '+z'（顶面，上 = +Y，从 −Y 侧看字是正的）。
    rect = (u0, v0, u1, v1)：在这个面上从左到右、从上到下的比例。lift：往面外抬多少米（防闪烁）。"""
    sx, sy, sz = size
    c = np.asarray(center, np.float64)
    h = np.array((sx, sy, sz), np.float64) / 2
    X, Y, Z = np.eye(3)
    table = {
        '-y': (-Y, X, Z, sx, sz), '+y': (Y, -X, Z, sx, sz),
        '-x': (-X, -Y, Z, sy, sz), '+x': (X, Y, Z, sy, sz),
        '+z': (Z, X, Y, sx, sy),
    }
    n, r, u, w, hh = table[face]
    fc = c + n * np.abs(n @ h) * 1.0
    u0, v0, u1, v1 = rect

    def P(a, b):
        return fc + r * (a - 0.5) * w + u * (0.5 - b) * hh + n * lift
    pts = np.array([P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)])
    return pts @ np.asarray(M)[:3, :3].T + np.asarray(M)[:3, 3]


def box_patch(M, size, face, uv, width, tex=None, aspect=None, center=(0, 0, 0), lift=0.003):
    """在盒子某个面上放一块贴图：中心在面上 uv 比例处，宽 width 米，高按贴图的宽高比（或 aspect）算。"""
    sx, sy, sz = size
    fw, fh = {'-y': (sx, sz), '+y': (sx, sz), '-x': (sy, sz), '+x': (sy, sz), '+z': (sx, sy)}[face]
    if aspect is None:
        aspect = tex.shape[1] / tex.shape[0] if tex is not None else 1.0
    du, dv = width / fw / 2, width / aspect / fh / 2
    return box_face(M, size, face, (uv[0] - du, uv[1] - dv, uv[0] + du, uv[1] + dv), center, lift)


def quad(center, right, up, w, h):
    """世界里一块矩形：中心、往右的方向、往上的方向、宽高（米）→ 四个角（左上、右上、右下、左下）。"""
    c = np.asarray(center, np.float64)
    r = np.asarray(right, np.float64)
    r = r / np.linalg.norm(r)
    u = np.asarray(up, np.float64)
    u = u - r * (u @ r)
    u = u / np.linalg.norm(u)
    return np.array([c - r * w / 2 + u * h / 2, c + r * w / 2 + u * h / 2, c + r * w / 2 - u * h / 2, c - r * w / 2 - u * h / 2])


def sub_quad(corners, rect):
    """四边形里的一块：rect = (u0, v0, u1, v1) 按比例（从左到右、从上到下），平面四边形上是准的。"""
    C = np.asarray(corners, np.float64).reshape(4, 3)

    def P(a, b):
        top = C[0] + (C[1] - C[0]) * a
        bot = C[3] + (C[2] - C[3]) * a
        return top + (bot - top) * b
    u0, v0, u1, v1 = rect
    return np.array([P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)])


def _plane_depth(cv, C, X0, Y0, X1, Y1):
    """这块四边形所在平面，在 [X0,X1)×[Y0,Y1) 每个像素上离镜头多远（沿视轴，和 P['z'] 同一种量法）。"""
    inv = np.linalg.inv(np.asarray(cv.cam, np.float64))
    pc = C @ inv[:3, :3].T + inv[:3, 3]
    n = np.cross(pc[1] - pc[0], pc[3] - pc[0])
    c = float(n @ pc[0])
    fpx = cv.lens / 36.0 * cv.W
    xs = (np.arange(X0, X1) + 0.5 - cv.W / 2) / fpx
    ys = -(np.arange(Y0, Y1) + 0.5 - cv.H / 2) / fpx
    den = n[0] * xs[None, :] + n[1] * ys[:, None] - n[2]
    den = np.where(np.abs(den) < 1e-9, 1e-9, den)
    return (c / den).astype(np.float32)


def _clip_mask(cv, P, C, obj_id, box, inset, bias):
    """只留 obj_id 的像素（往里缩 inset 像素，给挡在前面的东西留出描边），再按深度去掉同编号自己挡自己的部分。"""
    X0, Y0, X1, Y1 = box
    r = int(round(inset * cv.k))
    xa, ya, xb, yb = max(0, X0 - r), max(0, Y0 - r), min(cv.W, X1 + r), min(cv.H, Y1 + r)
    m = np.isin(np.asarray(P['id'])[ya:yb, xa:xb], np.atleast_1d(obj_id)).astype(np.uint8)
    if r >= 1:
        m = cv2.erode(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    m = m[Y0 - ya:Y0 - ya + (Y1 - Y0), X0 - xa:X0 - xa + (X1 - X0)].astype(np.float32)
    if bias is not None:
        z = np.asarray(P['z'], np.float32)[Y0:Y1, X0:X1]
        m *= (z > _plane_depth(cv, C, X0, Y0, X1, Y1) - bias)
    return cv2.GaussianBlur(m, (0, 0), 0.6)


def _to_layer(cv, layer, rgb, a, box, power=1.0):
    """把一块（不预乘的颜色 rgb + 透明度 a）落到画布的某一层。"""
    X0, Y0, X1, Y1 = box
    if layer == 'ui':
        dst = cv.ui[Y0:Y1, X0:X1]
        sa = a[..., None]
        da = dst[..., 3:4]
        na = sa + da * (1 - sa)
        dst[..., :3] = (rgb * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
        dst[..., 3:4] = na
    elif layer == 'light':
        cv.light[Y0:Y1, X0:X1] += rgb * (a * power)[..., None]
    elif layer == 'ink':                                   # 黑白贴图：亮处进白墨、暗处进黑墨（跟墨稿一起吃暗角和光晕）
        lum = rgb.mean(axis=2)
        cv.ink_white[Y0:Y1, X0:X1] = np.maximum(cv.ink_white[Y0:Y1, X0:X1], a * lum)
        cv.ink_black[Y0:Y1, X0:X1] = np.maximum(cv.ink_black[Y0:Y1, X0:X1], a * (1 - lum))
    elif layer in ('ink_white', 'ink_black'):
        t = getattr(cv, layer)
        t[Y0:Y1, X0:X1] = np.maximum(t[Y0:Y1, X0:X1], a * min(power, 1.0))
    else:
        raise ValueError(layer)


def decal(cv, P, corners, obj_id, rgba, layer='ui', alpha=1.0, scale=1.0, power=1.0, glow=0.0, glow_color=None,
          inset=1.5, bias=0.06, cull=True):
    """把一张平面图（RGBA）按透视贴到世界里一块四边形上。

    corners  四个角的世界坐标：左上、右上、右下、左下（从正面看）
    obj_id   只贴在这个编号（或编号列表）的像素上：被别的东西挡住的部分自动剪掉；None = 不剪
    layer    'ui'（默认，最上层，不受辉光）/ 'light'（加进光层发光，强度 power）/
             'ink'（黑白贴图：白进白墨、黑进黑墨，跟墨稿一起吃暗角）/ 'ink_white' / 'ink_black'（按透明度当蒙版）
    scale    绕四边形中心整体缩放（冒出来放大回弹用 pop()）
    glow     >0 时同样的形状另加一份进光层（颜色 glow_color，默认柿子橙）
    inset    剪的时候往里缩几像素（1080p），给挡在前面的东西留出黑描边
    bias     深度容差（米）：同编号自己挡自己时也剪掉；None = 不做深度判断
    cull     背面朝镜头时不画
    四个角有在镜头背后的就不画。返回贴上去的像素框 (x0, y0, x1, y1) 或 None。"""
    if rgba is None or alpha <= 0.003 or scale <= 0.01:
        return None
    C = np.asarray(corners, np.float64).reshape(4, 3)
    if scale != 1.0:
        c0 = C.mean(axis=0)
        C = c0 + (C - c0) * scale
    xy, d = cv.project(C)
    if np.any(d <= 0.05):
        return None
    if cull:
        n = np.cross(C[3] - C[0], C[1] - C[0])
        if float(n @ (np.asarray(cv.cam)[:3, 3] - C.mean(axis=0))) <= 0:
            return None
    if np.abs(xy).max() > 8 * max(cv.W, cv.H):
        return None
    X0, X1 = int(np.floor(max(0, xy[:, 0].min()))), int(np.ceil(min(cv.W, xy[:, 0].max())))
    Y0, Y1 = int(np.floor(max(0, xy[:, 1].min()))), int(np.ceil(min(cv.H, xy[:, 1].max())))
    if X1 - X0 < 1 or Y1 - Y0 < 1:
        return None
    img = _rgba(rgba)
    h, w = img.shape[:2]
    pm = img.copy()
    pm[..., :3] *= pm[..., 3:4]
    # 屏幕上比贴图小很多时先按面积缩一遍，透视变形时才不闪、不起锯齿
    ex = max(np.linalg.norm(xy[1] - xy[0]), np.linalg.norm(xy[2] - xy[3])) / w
    ey = max(np.linalg.norm(xy[3] - xy[0]), np.linalg.norm(xy[2] - xy[1])) / h
    fx, fy = min(1.0, ex * 1.5), min(1.0, ey * 1.5)
    if fx < 0.95 or fy < 0.95:
        w, h = max(2, int(round(w * fx))), max(2, int(round(h * fy)))
        pm = cv2.resize(pm, (w, h), interpolation=cv2.INTER_AREA)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32(xy - (X0, Y0))
    Mp = cv2.getPerspectiveTransform(src, dst)
    out = cv2.warpPerspective(pm, Mp, (X1 - X0, Y1 - Y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                              borderValue=(0, 0, 0, 0))
    a = np.clip(out[..., 3], 0, 1) * alpha
    if obj_id is not None:
        a = a * _clip_mask(cv, P, C, obj_id, (X0, Y0, X1, Y1), inset, bias)
    if a.max() <= 0.003:
        return None
    rgb = np.clip(out[..., :3] / np.maximum(out[..., 3:4], 1e-6), 0, 1)
    _to_layer(cv, layer, rgb, a, (X0, Y0, X1, Y1), power)
    if glow > 0:
        col = np.asarray(ACC if glow_color is None else glow_color, np.float32)
        cv.light[Y0:Y1, X0:X1] += a[..., None] * col * glow
    return (X0, Y0, X1, Y1)


# ================================================================ 2. 现成的贴图（返回 RGBA float32 0..1，不预乘，带缓存）
def _rrect(x, y, w, h, r, n=10):
    """圆角矩形的多边形点（屏幕坐标，y 朝下）。"""
    r = min(r, w / 2, h / 2)
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for a in np.radians(np.linspace(a0, a0 + 90, n)):
            pts.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    return pts


def _circle(cx, cy, r, n=28):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return list(zip(cx + r * np.cos(a), cy + r * np.sin(a)))


def tex_badge(s='99+', h=160):
    """手机角标：强调色圆角块（胶囊形）加自适应黑白字「99+」，外面一圈黑边。约 1.6:1。"""
    def make():
        ti = O.text(s, 'lanting', h * 0.60, fill=ON_ACCENT, seed=3)
        th, tw = ti.shape[:2]
        W = max(h * 1.15, tw + h * 0.62)
        ow = h * 0.06
        sp = O.Sprite(W + 2 * ow + 6, h + 2 * ow + 6)
        x0, y0 = ow + 3, ow + 3
        sp.poly(_rrect(x0, y0, W, h, h / 2), BLACK, rough=1.0, seed=4, grow=ow)
        sp.poly(_rrect(x0, y0, W, h, h / 2), ACC, rough=0.8, seed=5)
        sp.stamp(ti, x0 + W / 2, y0 + h / 2 + h * 0.02)
        return sp.rgba()
    return _cached(('badge', s, h), make)


def tex_gai(size=360):
    """稿纸上的「改」：橙色行楷大字，细黑边（白纸上也压得住），边缘带一点毛糙和飞白。"""
    return _cached(('gai', size), lambda: O.text('改', 'xingkai', size, fill=ACC, stroke=size * 0.03, stroke_color=BLACK,
                                                 rough=size * 0.005, dry=0.18, seed=11))


QR_N = 21                 # 二维码 21×21 格
QR_MOD = 24               # 每格多少像素（贴图里）
QR_PAD = 44               # 卡片边到二维码的留白
QR_TEXT = 132             # 「本人扫码」那一行占多高
QR_W = QR_N * QR_MOD + 2 * QR_PAD                       # 592
QR_H = QR_PAD + QR_N * QR_MOD + 22 + QR_TEXT + 34      # 736
QR_RECT = (QR_PAD / QR_W, QR_PAD / QR_H, (QR_PAD + QR_N * QR_MOD) / QR_W, (QR_PAD + QR_N * QR_MOD) / QR_H)
"""二维码图案在卡片贴图里的范围（u0, v0, u1, v1），给 sub_quad 算扫码光线的四个角。"""


def tex_qr(seed=7):
    """二维码牌面：白卡、粗黑框，上面是扫不出来的装饰二维码（三个角的定位方块 + 稀疏的随机方块，固定种子，
    边缘带手绘毛糙），底下一行「本人扫码」（兰亭黑特粗，大而清楚）。黑白两色。"""
    def make():
        rng = np.random.default_rng(seed)
        sp = O.Sprite(QR_W, QR_H)
        card = [(3, 3), (QR_W - 3, 3), (QR_W - 3, QR_H - 3), (3, QR_H - 3)]
        sp.poly(card, WHITE, rough=1.2, seed=seed + 1)
        sp.line(card, 9, BLACK, rough=1.4, seed=seed + 2, closed=True)
        m, x0, y0, N = QR_MOD, QR_PAD, QR_PAD, QR_N

        def sq(i, j, a, b):                                  # 从格 (i, j) 起 a×b 格的手绘方块
            jit = rng.uniform(-0.07, 0.07, 8) * m
            xa, ya, xb, yb = x0 + j * m, y0 + i * m, x0 + (j + b) * m, y0 + (i + a) * m
            return [(xa + jit[0], ya + jit[1]), (xb + jit[2], ya + jit[3]), (xb + jit[4], yb + jit[5]), (xa + jit[6], yb + jit[7])]
        finders = [(0, 0), (0, N - 7), (N - 7, 0)]
        busy = np.zeros((N, N), bool)
        for i, j in finders:
            busy[max(0, i - 1):i + 8, max(0, j - 1):j + 8] = True
        blacks = [sq(i, j, 1, 1) for i in range(N) for j in range(N) if not busy[i, j] and rng.random() < 0.36]
        blacks += [sq(i, j, 7, 7) for i, j in finders]
        sp.paint(sp.mask(sp.bpoly(*blacks), rough=1.6, seed=seed + 3), BLACK)
        sp.paint(sp.mask(sp.bpoly(*[sq(i + 1, j + 1, 5, 5) for i, j in finders]), rough=1.2, seed=seed + 4), WHITE)
        sp.paint(sp.mask(sp.bpoly(*[sq(i + 2, j + 2, 3, 3) for i, j in finders]), rough=1.2, seed=seed + 5), BLACK)
        ti = O.text('本人扫码', 'lanting', 120, fill=BLACK, tracking=0.04, seed=seed + 6)
        if ti.shape[1] > N * m:                              # 字宽不超过二维码宽
            ti = cv2.resize(ti, None, fx=N * m / ti.shape[1], fy=N * m / ti.shape[1], interpolation=cv2.INTER_AREA)
        sp.stamp(ti, QR_W / 2, y0 + N * m + 22 + QR_TEXT / 2)
        return sp.rgba()
    return _cached(('qr', seed), make)


def tex_scan(prog, w=64, h=256, width=0.045, trail=0.28):
    """扫码光线：一条橙色横线在第 prog（0 顶 → 1 底）处，上方拖一截渐淡的余光。不缓存（便宜）。"""
    yy = (np.arange(h, dtype=np.float32) + 0.5) / h
    xx = (np.arange(w, dtype=np.float32) + 0.5) / w
    d = yy - prog
    core = np.clip(1 - np.abs(d) / (width / 2), 0, 1) ** 0.6
    tail = np.where(d < 0, np.exp(d / trail * 3.0) * 0.30, 0.0)
    edge = np.clip(np.minimum(xx, 1 - xx) / 0.03, 0, 1)
    a = np.maximum(core, tail)[:, None] * edge[None, :]
    out = np.zeros((h, w, 4), np.float32)
    out[..., :3] = ACC
    out[..., 3] = a
    return out


def scan(cv, P, corners, obj_id, prog, power=2.2, **kw):
    """扫码光线：在四边形上从上往下扫，prog 0..1（之外不画）。界面层一条实的橙线，光层再加一份出辉光。"""
    if prog < 0 or prog > 1:
        return None
    tex = tex_scan(prog)
    decal(cv, P, corners, obj_id, tex, layer='light', power=power, **kw)
    return decal(cv, P, corners, obj_id, tex, layer='ui', **kw)


# ================================================================ 3. 左上角任务栏
TB = dict(x=0.045, y=0.075, h=80, pad=20, slot=112, slant=16, icon=50, dia=30, gap=44)
"""任务栏尺寸（1080p 像素）：左上角在画面 (x, y) 比例处；三格，每格一个线条图标 + 一个 ◇。"""
TB_KINDS = ('phone', 'paper', 'camera')


def _tb_w():
    return TB['pad'] * 2 + TB['slant'] + 3 * TB['slot'] - (TB['slot'] - TB['icon'] / 2 - TB['gap'] - TB['dia'] / 2 - 4)


def _tb_plate(k):
    def make():
        w, h, sl = _tb_w() * k, TB['h'] * k, TB['slant'] * k
        sp = O.Sprite(w + 8 * k + 4, h + 8 * k + 4)
        pts = O.para(4 * k + 2, 4 * k + 2, w, h, sl)
        sp.poly(pts, WHITE, rough=0.9 * k, seed=21, grow=2.6 * k)
        sp.poly(pts, BLACK, rough=0.8 * k, seed=22)
        return sp.rgba()
    return _cached(('tbplate', round(k, 3)), make)


def _tb_icon(kind, k):
    """线条图标（白线，50×50 的格子里画）：手机 / 稿纸 / 摄像机。"""
    def make():
        S = TB['icon']
        sp = O.Sprite(S * k + 4, S * k + 4)
        q = lambda pts: [(2 + x * k, 2 + y * k) for x, y in pts]
        lw = 4.2 * k
        if kind == 'phone':
            sp.line(q(_rrect(13, 3, 24, 44, 5, 6)), lw, WHITE, closed=True, rough=0.5 * k, seed=31)
            sp.line(q([(21, 8.5), (29, 8.5)]), 3 * k, WHITE)
            sp.poly(q(_circle(25, 41, 2.4, 12)), WHITE)
        elif kind == 'paper':
            sp.line(q([(9, 3), (32, 3), (41, 12), (41, 47), (9, 47)]), lw, WHITE, closed=True, rough=0.5 * k, seed=32)
            sp.line(q([(32, 3), (32, 12), (41, 12)]), 3 * k, WHITE)
            for y, x1 in ((21, 35), (29, 35), (37, 28)):
                sp.line(q([(15, y), (x1, y)]), 3 * k, WHITE)
        else:
            sp.line(q([(4, 21), (33, 21), (33, 45), (4, 45)]), lw, WHITE, closed=True, rough=0.5 * k, seed=33)
            sp.line(q([(33, 29), (46, 22), (46, 44), (33, 37)]), lw, WHITE, closed=True, rough=0.5 * k, seed=34)
            for cx in (12, 26):
                sp.line(q(_circle(cx, 11.5, 6.5, 18)), 3.4 * k, WHITE, closed=True)
        return sp.rgba()
    return _cached(('tbicon', kind, round(k, 3)), make)


def _tb_dia(kind, k):
    """◇ 的三张底图：'hollow' 白线空心、'full' 橙色实心加白边、'white' 白色实心（亮起那一闪）。"""
    def make():
        D = TB['dia'] * k
        s = D + 8 * k
        c, r = s / 2, D / 2
        pts = [(c, c - r), (c + r, c), (c, c + r), (c - r, c)]
        sp = O.Sprite(s, s)
        if kind == 'hollow':
            sp.poly(pts, BLACK, grow=1.0 * k)
            sp.line(pts, 3.6 * k, WHITE, closed=True)
        elif kind == 'full':
            sp.poly(pts, WHITE, grow=2.0 * k)
            sp.poly(pts, ACC)
        else:
            sp.poly(pts, WHITE, grow=2.0 * k)
        return sp.rgba()
    return _cached(('tbdia', kind, round(k, 3)), make)


def _ring_img(r, w, color=ACC):
    """一圈细环（不缓存，便宜）：半径 r、环宽 w（像素）。"""
    s = int(np.ceil(r + w + 3)) * 2 + 1
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) - s // 2
    d = np.abs(np.hypot(xx, yy) - r)
    out = np.zeros((s, s, 4), np.float32)
    out[..., :3] = color
    out[..., 3] = np.clip(w / 2 - d + 0.5, 0, 1)
    return out


def _diamond(cv, x, y, s, k, pop=True):
    """画一个 ◇ / ◆：s=0 空心，1 实心橙；中间是「叮」地亮起：放大回弹、先闪白、外面扩一圈光。pop=False 只做淡变。"""
    s = _c01(s)
    fill = _c01(s / 0.35) if pop else s
    b = float(np.sin(np.pi * s)) if (pop and 0 < s < 1) else 0.0
    sc = 1.0 + 0.6 * b * (1 - 0.3 * s)
    O.put(cv, _tb_dia('hollow', k), x, y, scale=sc, alpha=1 - fill)
    O.put(cv, _tb_dia('full', k), x, y, scale=sc, alpha=fill, glow=(0.45 + 1.8 * b) * fill)
    if pop and 0 < s < 1:
        flash = _c01(1 - abs(s - 0.22) / 0.22)
        O.put(cv, _tb_dia('white', k), x, y, scale=sc, alpha=0.95 * flash)
        rr = TB['dia'] * k * (0.55 + 1.5 * s)
        ring = _ring_img(rr, max(1.0, 4.5 * k * (1 - s)))
        O.put(cv, ring, x, y, alpha=min(1.0, s * 6) * (1 - s), glow=1.6)


def taskbar(cv, g, state=(0, 0, 0), pop=True, x=None, y=None):
    """左上角任务栏：黑底斜切小牌，三格「线条图标 + ◇」（手机、稿纸、摄像机，没有字）。
    g      出现后过了几帧（<0 不画）：前 9 帧从左上角滑进来，略冲过头再停住
    state  三个 0..1：0 = 空心 ◇，1 = 实心橙 ◆，中间值是「叮」地亮起的过程（用 ding(f - 亮起帧) 给）
    pop    False 时中间值只做淡变（◆ 一起变回 ◇ 用）
    x, y   牌子左上角在画面的比例位置，默认 TB 里的 (0.045, 0.075)：离上边 81 像素，躲开竖屏平台顶部的界面"""
    if g < 0:
        return
    k = cv.k
    x = (TB['x'] if x is None else x) * cv.W
    y = (TB['y'] if y is None else y) * cv.H
    plate = _tb_plate(k)
    off = -(x + plate.shape[1] + 30 * k) * (1 - _eob(g / 9.0, 1.4))
    yy = y - 22 * k * (1 - _c01(g / 9.0)) ** 2                # 从左上角斜着滑进来
    X = x + off
    O.put(cv, plate, X - 4 * k - 2, yy - 4 * k - 2, anchor=(0, 0))
    cy = yy + TB['h'] * k / 2
    for i, kind in enumerate(TB_KINDS):
        sx = X + (TB['pad'] + TB['slant'] / 2 + i * TB['slot'] + TB['icon'] / 2) * k
        O.put(cv, _tb_icon(kind, k), sx, cy)
        _diamond(cv, sx + TB['gap'] * k, cy, state[i], k, pop)


# ================================================================ 4. 日历撕页转场
CAL = dict(w=1300, h=860, x=310, y=150, bind=(-46, 10), holes=24, perf=54, band=(72, 190), body=(222, 44), stack=3)
"""日历尺寸（1080p 像素）：纸 1300×860，左上角在 (310, 150)；装订条在纸顶 y=-46..10；撕口（齿孔）在纸顶往下 54。"""
CAL_TEXT = '又一天'
_FN = (0, 2, 5, 8, 21, 24)
"""日历时间表（按 24 帧算，t = 帧 / 24）：0–2 纸角抖两下；2–5 右下角掀起、往左上翻，露出背面排线和底下新的一页；
5–8 从齿孔处撕下、边翻边飞出画面；8–21 新的一页「又一天」停住；21–24 整页淡出。"""


def _tear_y(k):
    """撕口：沿齿孔的一条锯齿线（每个 x 一个 y，固定种子）。"""
    w = int(round(CAL['w'] * k))
    rng = np.random.default_rng(91)
    step = max(2, int(round(16 * k)))
    n = w // step + 3
    ys = CAL['perf'] * k + rng.uniform(-6, 6, n) * k * np.where(np.arange(n) % 2, 1.0, -0.6)
    return np.interp(np.arange(w), np.arange(n) * step, ys).astype(np.float32)


def _paper(k, back=False):
    """一张空白纸（米白，黑描边）。"""
    w, h = CAL['w'] * k, CAL['h'] * k
    sp = O.Sprite(w, h)
    rect = [(1, 1), (w - 1, 1), (w - 1, h - 1), (1, h - 1)]
    sp.poly(rect, PAPER_BACK if back else PAPER, rough=0.8 * k, seed=41)
    return sp, rect


def _front_marks(sp, k):
    """正面共有的：顶上的装订孔和齿孔虚线、橙色色带。"""
    w = CAL['w'] * k
    for u in (0.12, 0.27, 0.42, 0.58, 0.73, 0.88):
        sp.poly(_circle(u * w, CAL['holes'] * k, 9 * k, 16), BLACK)
    yp = CAL['perf'] * k
    for x in np.arange(10 * k, w - 10 * k, 16 * k):
        sp.line([(x, yp), (x + 8 * k, yp)], 2.4 * k, BLACK, alpha=0.75)
    b0, b1 = CAL['band']
    band = [(40 * k, b0 * k), (w - 40 * k, b0 * k), (w - 40 * k, b1 * k), (40 * k, b1 * k)]
    sp.poly(band, ACC, rough=0.9 * k, seed=42)
    sp.line(band, 3.2 * k, BLACK, rough=0.7 * k, seed=43, closed=True)
    sp.hatch(sp.mask(sp.bpoly(band)), WHITE, gap=22 * k, width=2.4 * k, angle=60, seed=44, alpha=0.35)


def _cal_tex(k):
    """日历的几张底图（按画布比例缓存）：旧页正面、纸背、新的一页、撕剩的纸条、装订条、底下的纸摞和影子。"""
    def make():
        w, h = int(round(CAL['w'] * k)), int(round(CAL['h'] * k))
        bt, bb = CAL['body']
        # 旧的一页：月历格（7×5，没有数字），过去的日子画斜杠划掉，今天那格涂橙
        sp, rect = _paper(k)
        _front_marks(sp, k)
        gx0, gx1, gy0, gy1 = 56 * k, w - 56 * k, bt * k, h - bb * k
        cw, ch = (gx1 - gx0) / 7, (gy1 - gy0) / 5
        today = 12
        r, c = divmod(today, 7)
        sp.poly([(gx0 + c * cw, gy0 + r * ch), (gx0 + (c + 1) * cw, gy0 + r * ch), (gx0 + (c + 1) * cw, gy0 + (r + 1) * ch),
                 (gx0 + c * cw, gy0 + (r + 1) * ch)], ACC, rough=0.8 * k, seed=45)
        for i in range(6):
            sp.line([(gx0, gy0 + i * ch), (gx1, gy0 + i * ch)], 3.2 * k, BLACK, rough=0.8 * k, seed=46 + i)
        for j in range(8):
            sp.line([(gx0 + j * cw, gy0), (gx0 + j * cw, gy1)], 3.2 * k, BLACK, rough=0.8 * k, seed=56 + j)
        for i in range(today):
            r, c = divmod(i, 7)
            sp.line([(gx0 + (c + 0.28) * cw, gy0 + (r + 0.74) * ch), (gx0 + (c + 0.72) * cw, gy0 + (r + 0.26) * ch)],
                    4.4 * k, BLACK, rough=0.9 * k, seed=70 + i)
        sp.line(rect, 4 * k, BLACK, rough=0.8 * k, seed=47, closed=True)
        front = sp.rgba()[:h, :w]
        # 纸背：略暗的米白加一层斜排线
        sp, rect = _paper(k, back=True)
        sp.hatch(sp.mask(sp.bpoly(rect)), BLACK, gap=15 * k, width=3.0 * k, angle=52, seed=48, broken=0.2)
        sp.line(rect, 4 * k, BLACK, rough=0.8 * k, seed=49, closed=True)
        back = sp.rgba()[:h, :w]
        # 新的一页：色带 + 内框 + 「又一天」
        sp, rect = _paper(k)
        _front_marks(sp, k)
        inner = [(56 * k, bt * k), (w - 56 * k, bt * k), (w - 56 * k, h - bb * k), (56 * k, h - bb * k)]
        sp.line(inner, 3.0 * k, BLACK, rough=0.8 * k, seed=50, closed=True)
        ti = O.text(CAL_TEXT, 'weibei_sc', 300 * k, fill=BLACK, tracking=0.10, rough=1.4 * k, dry=0.30, seed=51)
        sp.stamp(ti, w / 2, (bt * k + h - bb * k) / 2)
        sp.line(rect, 4 * k, BLACK, rough=0.8 * k, seed=52, closed=True)
        new = sp.rgba()[:h, :w]
        # 撕口：上面一截（撕剩的纸条）和下面的整页
        ty = _tear_y(k)
        yy = np.arange(h, dtype=np.float32)[:, None]
        below = np.clip(yy - ty[None, :] + 0.5, 0, 1)
        f_torn, b_torn = front.copy(), back.copy()
        f_torn[..., 3] *= below
        b_torn[..., 3] *= below
        rem = front.copy()
        rem[..., 3] *= 1 - below
        rem = rem[:int(np.ceil(ty.max() + 2))]
        # 底下：影子 + 一摞纸边 + 新的一页（拼成一张，左上角在纸的 (-pad, -pad)）
        pad = int(round(40 * k))
        U = np.zeros((h + 2 * pad, w + 2 * pad, 4), np.float32)
        sh = np.zeros(U.shape[:2], np.float32)
        sh[pad + int(18 * k):pad + h + int(18 * k) + int(CAL['stack'] * 7 * k), pad + int(16 * k):pad + w + int(16 * k)] = 0.55
        sh = cv2.GaussianBlur(sh, (0, 0), 7 * k)
        U[..., 3] = sh
        U[..., :3] = BLACK

        def over(img, ox, oy):
            hh, ww = img.shape[:2]
            dst = U[oy:oy + hh, ox:ox + ww]
            sa, da = img[..., 3:4], dst[..., 3:4]
            na = sa + da * (1 - sa)
            dst[..., :3] = (img[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
            dst[..., 3:4] = na
        for i in range(CAL['stack'], 0, -1):                 # 底下几张纸的边，一张比一张低一点
            edge = np.zeros((h, w, 4), np.float32)
            edge[..., :3] = PAPER
            edge[..., 3] = 1.0
            edge[:, :max(1, int(3 * k))] = (*BLACK, 1.0)
            edge[:, -max(1, int(3 * k)):] = (*BLACK, 1.0)
            edge[-max(1, int(3 * k)):] = (*BLACK, 1.0)
            over(edge, pad, pad + int(round(i * 7 * k)))
        over(new, pad, pad)
        # 装订条：黑条白边，六个白色铁圈穿进孔里
        bw, b0, b1 = w + 52 * k, CAL['bind'][0] * k, CAL['bind'][1] * k
        sp = O.Sprite(bw + 8 * k, (b1 - b0) + 40 * k)
        oy = 4 * k
        bar = O.para(4 * k, oy, bw, b1 - b0, 0)
        sp.poly(bar, WHITE, grow=2.5 * k, rough=0.8 * k, seed=53)
        sp.poly(bar, BLACK, rough=0.8 * k, seed=54)
        for u in (0.12, 0.27, 0.42, 0.58, 0.73, 0.88):
            cx = 4 * k + 26 * k + u * w
            yh = oy + (CAL['holes'] - CAL['bind'][0]) * k
            ring = [(cx - 8 * k, yh), (cx - 8 * k, oy + (b1 - b0) * 0.45), (cx + 8 * k, oy + (b1 - b0) * 0.45), (cx + 8 * k, yh)]
            sp.line(ring, 9 * k, BLACK)
            sp.line(ring, 5 * k, WHITE)
        binding = sp.rgba()
        return dict(front=front, back=back, f_torn=f_torn, b_torn=b_torn, rem=rem, under=U, pad=pad, binding=binding)
    return _cached(('cal', round(k, 3)), make)


def _folded(front, back, L, ang):
    """把一张纸的右下角沿折线往左上翻过去：折线垂直于方向 ang（度，从纸里指向右下角），离右下角 L（占对角方向全长的比例）。
    翻过去的部分露出纸背（back），盖在正面上，带一圈黑边和一点影子。
    返回 (RGBA, ox, oy)：图的 (0,0) 在纸的局部坐标 (ox, oy) 处。"""
    h, w = front.shape[:2]
    n = np.array((np.cos(np.radians(ang)), np.sin(np.radians(ang))))
    E = w * n[0] + h * n[1]
    p = np.array((w, h), np.float64) - n * (L * E)
    R = np.eye(2) - 2 * np.outer(n, n)
    tv = 2 * (p @ n) * n
    cor = np.array([(0, 0), (w, 0), (w, h), (0, h)], np.float64)
    flap = cor @ R.T + tv
    allp = np.vstack([cor, flap])
    ox, oy = int(np.floor(allp[:, 0].min())) - 6, int(np.floor(allp[:, 1].min())) - 6
    CW, CH = int(np.ceil(allp[:, 0].max())) - ox + 7, int(np.ceil(allp[:, 1].max())) - oy + 7
    X = np.arange(CW, dtype=np.float32) + ox + 0.5
    Y = np.arange(CH, dtype=np.float32) + oy + 0.5
    s = (X[None, :] - p[0]) * n[0] + (Y[:, None] - p[1]) * n[1]       # >0 在右下角那一侧
    out = np.zeros((CH, CW, 4), np.float32)
    out[-oy:-oy + h, -ox:-ox + w] = front
    out[..., 3] *= np.clip(0.5 - s, 0, 1)
    if L > 0.002:
        pm = back.copy()
        pm[..., :3] *= pm[..., 3:4]
        A = np.hstack([R, (tv - (ox, oy))[:, None]]).astype(np.float32)
        fl = cv2.warpAffine(pm, A, (CW, CH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        fa = fl[..., 3] * np.clip(0.5 - s, 0, 1)
        r = max(1, int(round(h / 280)))
        k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        sha = cv2.GaussianBlur(cv2.dilate(fa, k3), (0, 0), h / 60) * 0.45     # 翻起那块投在正面上的影子
        O._over(out[..., :3], out[..., 3], BLACK, sha * (out[..., 3] > 0))
        O._over(out[..., :3], out[..., 3], BLACK, cv2.dilate(fa, k3))        # 翻起那块的黑描边（先涂一圈大一号的黑）
        col = fl[..., :3] / np.maximum(fl[..., 3:4], 1e-6)
        rgb, al = out[..., :3], out[..., 3]
        na = fa + al * (1 - fa)
        rgb[...] = (col * fa[..., None] + rgb * (al * (1 - fa))[..., None]) / np.maximum(na, 1e-6)[..., None]
        al[...] = na
    return out, ox, oy


def calendar(cv, t, dim=0.5, hide_ui=True):
    """日历撕页转场。t = 进度 0..1（整段按 24 帧设计：t = 帧 / 24），t<0 或 ≥1 不画。全部画在界面层。
    画面被一张占大半屏的米白日历纸盖住（顶上黑色装订条 + 铁圈 + 装订孔、橙色色带、7×5 空白月历格，划掉的日子、今天涂橙，
    底下露出一摞纸边；不出现任何数字）：纸角先抖两下 → 右下角掀起往左上翻、露出背面的排线和底下新的一页 →
    从齿孔处撕下、边翻边飞出画面 → 新的一页上三个大字「又一天」停住 → 整页淡出。
    dim：日历后面的画面压暗多少（0 = 不压）。
    hide_ui：True 时把调用前已经画进界面层的东西（任务栏、贴图、小符号）先藏起来，整页淡出时跟着淡回来；
             想让某样界面压在日历上面，就在 calendar 之后再画它。分段时刻见 _FN。"""
    if t < 0 or t >= 1:
        return
    k = cv.k
    u = t * 24.0
    T = _cal_tex(k)
    fade = 1.0 - _c01((u - _FN[4]) / (_FN[5] - _FN[4]))
    if hide_ui:
        cv.ui[..., 3] *= 1.0 - fade
    if dim > 0:
        a = dim * fade
        cv.ui[..., :3] = (np.asarray(BLACK, np.float32) * a + cv.ui[..., :3] * cv.ui[..., 3:4] * (1 - a)) / \
            np.maximum(a + cv.ui[..., 3:4] * (1 - a), 1e-6)
        cv.ui[..., 3:4] = a + cv.ui[..., 3:4] * (1 - a)
    PX, PY = CAL['x'] * k, CAL['y'] * k
    if u < _FN[1]:                                         # 纸角抖：整张纸跟着轻轻一颤
        j = np.random.default_rng(300 + int(u)).uniform(-1, 1, 2) * 4 * k
        PX, PY = PX + j[0], PY + j[1]
    pad = T['pad']
    O.put(cv, T['under'], round(PX) - pad, round(PY) - pad, anchor=(0, 0), alpha=fade)
    # 旧的一页
    if u < _FN[1]:
        L, ang = ((0.075, 58.0), (0.035, 66.0))[int(u)]
        img, ox, oy = _folded(T['front'], T['back'], L, ang)
        O.put(cv, img, round(PX) + ox, round(PY) + oy, anchor=(0, 0), alpha=fade)
    elif u < _FN[2]:
        e = (u - _FN[1]) / (_FN[2] - _FN[1])
        L = 0.08 + 0.34 * (e * e * (3 - 2 * e))
        img, ox, oy = _folded(T['front'], T['back'], L, 60.0 + 6 * e)
        O.put(cv, img, round(PX) + ox, round(PY) + oy, anchor=(0, 0), alpha=fade)
    elif u < _FN[3]:
        e = (u - _FN[2]) / (_FN[3] - _FN[2])
        L = 0.42 + 0.36 * e
        img, ox, oy = _folded(T['f_torn'], T['b_torn'], L, 66.0 + 8 * e)
        h, w = T['front'].shape[:2]
        ax, ay = (w / 2 - ox) / img.shape[1], (h / 2 - oy) / img.shape[0]
        m = e ** 1.7
        cx = PX + w / 2 - 620 * k * m
        cy = PY + h / 2 - 1250 * k * m - 30 * k * e
        O.put(cv, img, cx, cy, anchor=(ax, ay), angle=32 * m, scale=1 + 0.18 * m, alpha=fade)
    if u >= _FN[2]:                                        # 撕剩在装订条下面的一截纸条
        O.put(cv, T['rem'], round(PX), round(PY), anchor=(0, 0), alpha=fade)
    O.put(cv, T['binding'], round(PX) - 30 * k, round(PY) + (CAL['bind'][0] - 4) * k, anchor=(0, 0), alpha=fade)


# ================================================================ 5. 小符号
def _strokes(cv, polys, core=WHITE, edge=BLACK, ow=2.0, glow=0.0, glow_color=None):
    """一组粗细渐变的线（像素坐标），黑边白芯（或别的颜色），贴进界面层。polys = [(点 (N,2), 逐点线宽), ...]。"""
    if not polys:
        return
    allp = np.vstack([np.asarray(p, np.float64) for p, _ in polys])
    wmax = max(float(np.max(w)) for _, w in polys)
    pad = wmax + ow * 2 + 4
    x0, y0 = int(np.floor(allp[:, 0].min() - pad)), int(np.floor(allp[:, 1].min() - pad))
    x1, y1 = int(np.ceil(allp[:, 0].max() + pad)), int(np.ceil(allp[:, 1].max() + pad))
    if x1 <= 0 or y1 <= 0 or x0 >= cv.W or y0 >= cv.H or (x1 - x0) * (y1 - y0) > 4 * cv.W * cv.H:
        return
    mc = np.zeros((y1 - y0, x1 - x0), np.uint8)
    me = np.zeros_like(mc)
    for pts, ws in polys:
        pts = np.asarray(pts, np.float64) - (x0, y0)
        ws = np.broadcast_to(np.asarray(ws, np.float64), (len(pts),))
        for i in range(len(pts) - 1):
            wm = (ws[i] + ws[i + 1]) / 2
            a, b = tuple(int(v * 16) for v in pts[i]), tuple(int(v * 16) for v in pts[i + 1])
            cv2.line(me, a, b, 255, max(1, int(round(wm + 2 * ow))), cv2.LINE_AA, 4)
            cv2.line(mc, a, b, 255, max(1, int(round(wm))), cv2.LINE_AA, 4)
    img = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
    O._over(img[..., :3], img[..., 3], edge, me.astype(np.float32) / 255.0)
    O._over(img[..., :3], img[..., 3], core, mc.astype(np.float32) / 255.0)
    gimg = None
    if glow > 0:
        gimg = np.zeros_like(img)
        gimg[..., 3] = mc.astype(np.float32) / 255.0
    O.put(cv, img, x0, y0, anchor=(0, 0), glow=glow, glow_color=glow_color, glow_img=gimg)


def _arc(cx, cy, rad, a0, a1, n=10):
    a = np.radians(np.linspace(a0, a1, n))
    return np.stack([cx + rad * np.cos(a), cy - rad * np.sin(a)], axis=1)


def _taper(n, w0, w1=0.25):
    """中间粗两头细的逐点线宽。"""
    return w0 * (w1 + (1 - w1) * np.sin(np.linspace(0, np.pi, n)) ** 0.7)


def _px(cv, pos3d, r, min_px):
    xy, d = cv.project([pos3d])
    if d[0] <= 0.05:
        return None
    return xy[0], max(r * cv.px_per_m(d[0]), min_px * cv.k)


def ring_lines(cv, pos3d, f, r=0.24, n=3, min_px=40):
    """闹钟狂响：东西两边各 n 道抖动的弧线（白芯黑边），每两帧换一次形状。r = 最里一道离中心多远（米）。"""
    got = _px(cv, pos3d, r, min_px)
    if got is None:
        return
    (cx, cy), R = got
    rng = np.random.default_rng(1700 + int(f) // 2)
    polys = []
    w0 = max(2.0, min(7.0 * cv.k, R * 0.09))
    for side in (0.0, 180.0):
        jx, jy = rng.uniform(-1, 1, 2) * R * 0.07
        for j in range(n):
            rad = R * (1.0 + 0.30 * j) * rng.uniform(0.94, 1.06)
            span = rng.uniform(26, 40) * (1 - 0.12 * j)
            mid = side + rng.uniform(-12, 12)
            pts = _arc(cx + jx, cy + jy, rad, mid - span, mid + span, 11)
            polys.append((pts, _taper(len(pts), w0 * (1 - 0.18 * j))))
    for side in (1, -1):                                   # 头顶两撇「噔噔」的短线
        a = np.radians(90 + side * rng.uniform(28, 40))
        p0 = np.array((cx + np.cos(a) * R * 1.05, cy - np.sin(a) * R * 1.05))
        p1 = np.array((cx + np.cos(a) * R * 1.45, cy - np.sin(a) * R * 1.45))
        polys.append((np.stack([p0, p1]), np.array((w0 * 0.9, w0 * 0.4))))
    _strokes(cv, polys, ow=1.8 * cv.k + 0.6)


def buzz_lines(cv, pos3d, f, r=0.20, min_px=30):
    """手机震动：两边各两道短括号线「((  ))」，每两帧左右换一下位置和弧度。r = 括号离中心多远（米）。"""
    got = _px(cv, pos3d, r, min_px)
    if got is None:
        return
    (cx, cy), R = got
    rng = np.random.default_rng(2300 + int(f) // 2)
    polys = []
    w0 = max(2.0, min(6.0 * cv.k, R * 0.10))
    sh = (1 if (int(f) // 2) % 2 else -1) * R * 0.05
    for side in (0.0, 180.0):
        for j in range(2):
            rad = R * (1.0 + 0.22 * j) * rng.uniform(0.96, 1.04)
            span = rng.uniform(17, 24)
            pts = _arc(cx + sh, cy, rad, side - span, side + span, 8)
            polys.append((pts, _taper(len(pts), w0 * (1 - 0.15 * j), 0.4)))
    _strokes(cv, polys, ow=1.6 * cv.k + 0.6)


def anger(cv, pos3d, t, r=0.075, min_px=18, glow=0.9):
    """太阳穴上的橙色小怒筋（💢：四道往里弯的短弧围成十字缝），黑边。t = 出现后几帧（<0 不画）：
    前 4 帧放大回弹冒出来，之后每两帧一跳、形状微变。r = 半径（米）；glow 往光层加一点。"""
    if t < 0:
        return
    got = _px(cv, pos3d, r, min_px)
    if got is None:
        return
    (cx, cy), R = got
    s = _eob(t / 4.0, 3.0) if t < 4 else (1.0 + 0.14 * ((int(t) // 2) % 2))
    R = R * s
    rng = np.random.default_rng(3100 + int(t) // 2)
    polys = []
    for q in range(4):
        th = np.radians(45 + 90 * q + rng.uniform(-6, 6))
        sp = np.radians(31 + rng.uniform(-3, 3))
        p0 = np.array((np.cos(th - sp), -np.sin(th - sp))) * R
        p2 = np.array((np.cos(th + sp), -np.sin(th + sp))) * R
        c = np.array((np.cos(th), -np.sin(th))) * R * rng.uniform(0.36, 0.46)
        u = np.linspace(0, 1, 9)[:, None]
        pts = (1 - u) ** 2 * p0 + 2 * u * (1 - u) * c + u ** 2 * p2 + (cx, cy)
        polys.append((pts, _taper(len(pts), R * 0.30, 0.45)))
    _strokes(cv, polys, core=ACC, edge=BLACK, ow=1.6 * cv.k + 0.8, glow=glow)
