"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

《超级个体的一天》1 分钟版的平面件（第二期）：六格任务栏、「妥」印、时间牌、片名贴图、日历撕页第二版、
各种字贴图、漫画小符号、天上的太阳月亮、大号怒筋。

写法照 day_ui.py：只在镜头的 draw 里用（cv = comp.Canvas），全部是平面的，不建三维物体、不占物体编号。
颜色只有黑 BLACK、白 WHITE、柿子橙 ACC（日历纸是米白，沿用 day_ui）。尺寸参数按 1080p 像素写（内部乘 cv.k），三维尺寸按米。
屏幕位置 xy 一律是画面比例 (0..1, 0..1)，世界位置 pos 是三维点（米）。随机数一律固定种子，同一帧出两次一模一样。
贴图（tex_*）返回不预乘的 RGBA（float32 0..1），带缓存；贴到物体上用 day_ui.decal，平放在屏幕上用本模块的 put_tex。

时间：任务栏、「妥」印、时间牌都只吃「全片帧号 gf」（shots/plan.py（兼容 min_plan.py）的 TB_* / SIGNS 常量，本模块每次现取），
镜头里算好 gf = plan.START[段] + 段内帧 传进来就行；别的东西的 t 都是「出现后过了几帧」，小于 0 不画。

用法（镜头的 draw 里，画完场景之后）：
  import day_ui as D, day_ui2 as D2
  D2.sky(cv, 'sun', (0.86, 0.30))                       # 天上（只画在天空像素上，东西挡得住；自动让开任务栏）
  if D2.seal_state(gf, i) == 'before':                  # 第 i 格的「妥」还没揭下来：镜头自己贴在东西上
      D.decal(cv, P, 四个角, 编号, D2.tex_tuo())        # （'flying' = 任务栏那边在画，'gone' = 已经飞走，都别贴）
  D2.waterline(cv, P, (x, y, 0), 0.2, t=世界秒)          # 沉在水里的东西周围的水线圈 + 涟漪
  D2.hud6(cv, gf)                                       # 左上六格任务栏（砸进来、叮、闪、变回，全按全片帧号）
  D2.fly_seal(cv, gf, src_xy, n=1, quads=[四个角])       # 「妥」印从原处揭下来飞进对应的图标（quads 给了就按透视揭、大小对得上）
  D2.signs(cv, gf, eye_xy=None)                         # 左下时间牌（凌晨 1:00 在 eye_xy）
  D2.calendar2(cv, 段内帧)                               # 第 9 段日历撕页（0..40 帧），最后调
"""
import os
from paths import load_plan
import numpy as np
import cv2
import comp
import over as O
import day_ui as D
from brand import ON_ACCENT

ACC = O.ACC
BLACK = O.BLACK
WHITE = O.WHITE
NEAR_BLACK = (0.07, 0.07, 0.07)      # 场记板的黑板面（比纯黑亮一点点，上面的粉笔字才像写在板上）

_MP = None


def plan():
    """工程 shots/plan.py（兼容 min_plan）的全片帧号、任务栏与时间牌。"""
    global _MP
    if _MP is None:
        _MP = load_plan(required=True)
    return _MP


_TEX = {}


def _cached(key, make):
    v = _TEX.get(key)
    if v is None:
        v = make()
        _TEX[key] = v
    return v


_c01 = D._c01
_eob = D._eob
_keys = O._keys


def _rot(pts, deg, c):
    a = np.radians(deg)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return (np.asarray(pts, np.float64) - c) @ R.T + c


def _at(cv, pos=None, xy=None):
    """世界点或画面比例 → 像素坐标；在镜头背后返回 None。"""
    if pos is not None:
        p, d = cv.project([pos])
        if d[0] <= 0.05:
            return None
        return float(p[0, 0]), float(p[0, 1])
    if xy is not None:
        return xy[0] * cv.W, xy[1] * cv.H
    return None


def xy_of(cv, pos3d):
    """世界点 → 画面比例 (x, y)（给 fly_seal 的 src_xy、signs 的 eye_xy 用）；在镜头背后返回 None。"""
    p = _at(cv, pos=pos3d)
    return None if p is None else (p[0] / cv.W, p[1] / cv.H)


def _resize(img, sx, sy):
    h, w = img.shape[:2]
    nw, nh = max(2, int(round(w * sx))), max(2, int(round(h * sy)))
    pm = img.copy()
    pm[..., :3] *= pm[..., 3:4]
    inter = cv2.INTER_AREA if (sx < 1 and sy < 1) else cv2.INTER_LINEAR
    out = cv2.resize(pm, (nw, nh), interpolation=inter)
    out[..., :3] /= np.maximum(out[..., 3:4], 1e-6)
    return np.clip(out, 0, 1)


def _put2(cv, img, x, y, sx=1.0, sy=None, anchor=(0.5, 0.5), angle=0.0, alpha=1.0, glow=0.0, glow_color=None):
    """O.put 的加强版：横竖可以分开缩放（压扁、拉长）。"""
    sy = sx if sy is None else sy
    if abs(sx - sy) < 1e-3:
        return O.put(cv, img, x, y, anchor=anchor, scale=sx, angle=angle, alpha=alpha, glow=glow, glow_color=glow_color)
    if sx <= 0.01 or sy <= 0.01:
        return None
    return O.put(cv, _resize(img, sx, sy), x, y, anchor=anchor, angle=angle, alpha=alpha, glow=glow, glow_color=glow_color)


def _put_quad(cv, img, quad, alpha=1.0, glow=0.0, glow_color=None):
    """把一张 RGBA 按透视贴到屏幕上的一块四边形（左上、右上、右下、左下，像素）。「妥」印揭起一角时用。"""
    Q = np.asarray(quad, np.float64)
    X0, X1 = int(np.floor(max(0, Q[:, 0].min()))), int(np.ceil(min(cv.W, Q[:, 0].max())))
    Y0, Y1 = int(np.floor(max(0, Q[:, 1].min()))), int(np.ceil(min(cv.H, Q[:, 1].max())))
    if X1 - X0 < 2 or Y1 - Y0 < 2 or alpha <= 0.003:
        return None
    pm = img.copy()
    pm[..., :3] *= pm[..., 3:4]
    h, w = pm.shape[:2]
    ex = max(np.linalg.norm(Q[1] - Q[0]), np.linalg.norm(Q[2] - Q[3])) / w
    ey = max(np.linalg.norm(Q[3] - Q[0]), np.linalg.norm(Q[2] - Q[1])) / h
    if ex < 0.8 or ey < 0.8:
        w, h = max(2, int(round(w * min(1, ex * 1.3)))), max(2, int(round(h * min(1, ey * 1.3))))
        pm = cv2.resize(pm, (w, h), interpolation=cv2.INTER_AREA)
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(Q - (X0, Y0)))
    out = cv2.warpPerspective(pm, M, (X1 - X0, Y1 - Y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                              borderValue=(0, 0, 0, 0))
    a = np.clip(out[..., 3], 0, 1) * alpha
    rgb = np.clip(out[..., :3] / np.maximum(out[..., 3:4], 1e-6), 0, 1)
    D._to_layer(cv, 'ui', rgb, a, (X0, Y0, X1, Y1))
    if glow > 0:
        cv.light[Y0:Y1, X0:X1] += a[..., None] * np.asarray(ACC if glow_color is None else glow_color, np.float32) * glow
    return (X0, Y0, X1, Y1)


def put_tex(cv, tex, xy=None, pos=None, h=200, t=None, angle=0.0, alpha=1.0, glow=0.0, anchor=(0.5, 0.5), pop_dur=6):
    """把一张贴图平放在屏幕上：xy 画面比例或 pos 世界点，h = 屏幕上多高（1080p 像素）。
    t 给了就当「出现后第几帧」：t<0 不画，前 pop_dur 帧放大回弹冒出来（day_ui.pop）。返回像素框或 None。
    例：D2.put_tex(cv, D2.tex_zaima(), xy=(0.5, 0.45), h=760, t=f - 72)   # 大怪吼出满屏的「在吗」"""
    if t is not None and t < 0:
        return None
    p = _at(cv, pos, xy)
    if p is None:
        return None
    s = h * cv.k / tex.shape[0] * (D.pop(t, pop_dur) if t is not None else 1.0)
    return O.put(cv, tex, p[0], p[1], anchor=anchor, scale=s, angle=angle, alpha=alpha, glow=glow)


# ================================================================ 1. 贴图（tex_*：不预乘 RGBA，带缓存）
TITLE = '超级个体的一天'
TITLE_FONT = 'lanting'          # 兰亭黑特粗：比过魏碑、冬青黑、苹方，七个字连在一起最好认
TUO_FONT = 'lanting'            # 「妥」：比过 13 种字体（魏碑、行楷、兰亭黑、冬青黑、苹方、楷体三种、报隶、隶变、手札、圆体、宋体），
#                                 黑字压在橙底上、半尺寸 70 像素时兰亭黑最清楚；行楷和隶书小了会读成「委」「安」


def tex_title(size=180, font=None):
    """片名「超级个体的一天」：白底黑字（兰亭黑特粗），外面一道粗黑框、里面一道细黑框，边缘略毛糙。整张约 1506×324（4.6:1），字高约占整张高的 52%。
    片头大木牌的牌面、第 9 段日历旧页都用这一张（同字同样式）。"""
    font = font or TITLE_FONT

    def make():
        ti = O.text(TITLE, font, size, fill=BLACK, tracking=0.06, rough=size * 0.006, seed=61)
        th, tw = ti.shape[:2]
        padx, pady = size * 0.46, size * 0.36
        W, H = tw + 2 * padx, th + 2 * pady
        m = size * 0.05
        sp = O.Sprite(W + 2 * m, H + 2 * m)
        rect = [(m, m), (W + m, m), (W + m, H + m), (m, H + m)]
        sp.poly(rect, WHITE, rough=size * 0.008, seed=62)
        sp.line(rect, size * 0.075, BLACK, rough=size * 0.008, seed=63, closed=True)
        q = size * 0.15
        inner = [(m + q, m + q), (W + m - q, m + q), (W + m - q, H + m - q), (m + q, H + m - q)]
        sp.line(inner, size * 0.026, BLACK, rough=size * 0.005, seed=64, closed=True)
        sp.stamp(ti, m + W / 2, m + H / 2)
        return sp.rgba()
    return _cached(('title', size, font), make)


def tex_tuo(size=200, font=None, seed=71):
    """「妥」印：柿子橙方印，印面一个黑色「妥」（兰亭黑特粗），细黑内框，外面一圈细黑边（贴在白东西上也压得住）；
    边缘毛糙、印泥不匀处露几个白点。正方形，边长约 size × 1.12。"""
    font = font or TUO_FONT

    def make():
        S = float(size)
        m = S * 0.06
        sp = O.Sprite(S + 2 * m, S + 2 * m)
        j = S * 0.012
        box = [(m, m + j), (m + S, m), (m + S - j, m + S), (m + j * 0.8, m + S - j * 0.6)]
        sp.poly(box, BLACK, rough=S * 0.010, seed=seed, grow=S * 0.022)
        sp.poly(box, ACC, rough=S * 0.016, seed=seed + 1)
        q = S * 0.075
        inner = [(m + q, m + q + j * 0.5), (m + S - q, m + q), (m + S - q - j * 0.4, m + S - q), (m + q, m + S - q)]
        sp.line(inner, S * 0.024, BLACK, rough=S * 0.006, seed=seed + 2, closed=True, alpha=0.9)
        g = O._noise(sp.H, sp.W, S * 0.022 * sp.ss, seed + 3)
        sp.paint(sp.mask(sp.bpoly(box), 0, -S * 0.03, 0) * np.clip((g - 0.84) * 9, 0, 1), WHITE, 0.85)
        ti = O.text('妥', font, S * 0.74, fill=BLACK, rough=S * 0.004, dry=0.10, seed=seed + 4)
        sp.stamp(ti, m + S / 2, m + S / 2 + S * 0.01)
        return sp.rgba()
    return _cached(('tuo', size, font, seed), make)


def tex_jiafang(d=180):
    """「甲方」头像牌：圆形黑底、白字「甲方」（兰亭黑特粗）、一圈白边，最外一圈细黑边（挂在白气泡上也分得开）。"""
    def make():
        mg = 8
        s = d + 2 * mg
        c = s / 2
        sp = O.Sprite(s, s)
        sp.poly(D._circle(c, c, d / 2 + 3, 72), BLACK, seed=81)
        sp.poly(D._circle(c, c, d / 2, 72), WHITE, rough=1.0, seed=82)
        sp.poly(D._circle(c, c, d / 2 - d * 0.075, 72), BLACK, seed=83)
        ti = O.text('甲方', 'lanting', d * 0.34, fill=WHITE, tracking=0.02, seed=84)
        sp.stamp(ti, c, c + d * 0.01)
        return sp.rgba()
    return _cached(('jiafang', d), make)


def tex_zaima(bubble=True, tail='bl', badge=True, size=190):
    """「在吗」：白气泡（圆角、黑描边，tail = 'bl' 尾巴朝左下 / 'br' 朝右下 / None 没尾巴）上两个黑粗字（兰亭黑特粗），
    badge=True 左上角挂「甲方」头像牌。bubble=False 只出字（黑字白描边、透明底），给已经是白色气泡的三维物体贴字面用。
    大小：size 是字号；整张约 720×520（带头像牌和尾巴）。贴满屏、贴指甲盖大的都用这一张，put_tex 按高度缩放。"""
    def make():
        ti = O.text('在吗', 'lanting', size, fill=BLACK, tracking=0.04, seed=86)
        if not bubble:
            return O.text('在吗', 'lanting', size, fill=BLACK, stroke=size * 0.05, stroke_color=WHITE, tracking=0.04, seed=86)
        th, tw = ti.shape[:2]
        bw, bh = tw + size * 0.95, th + size * 0.75
        r = bh * 0.40
        ow = size * 0.065
        bd = size * 0.92 if badge else 0
        mx = max(bd * 0.45, ow + 4)
        my = max(bd * 0.45, ow + 4)
        tail_h = size * 0.50 if tail else 0
        sp = O.Sprite(bw + 2 * mx + 4, bh + my + tail_h + ow + 8)
        body = D._rrect(mx, my, bw, bh, r, 12)
        shapes = [body]
        if tail:
            if tail == 'br':
                tl = [(mx + bw * 0.60, my + bh - 2), (mx + bw * 0.80, my + bh - 2), (mx + bw * 0.90, my + bh + tail_h)]
            else:
                tl = [(mx + bw * 0.20, my + bh - 2), (mx + bw * 0.40, my + bh - 2), (mx + bw * 0.10, my + bh + tail_h)]
            shapes.append(tl)
        for s_ in shapes:
            sp.poly(s_, BLACK, rough=1.0, seed=87, grow=ow)
        for s_ in shapes:
            sp.poly(s_, WHITE, rough=0.8, seed=88)
        sp.stamp(ti, mx + bw / 2, my + bh / 2 + size * 0.02)
        if badge:
            sp.stamp(tex_jiafang(int(bd)), mx + bd * 0.10, my + bd * 0.10)
        return sp.rgba()
    return _cached(('zaima', bubble, tail, badge, size), make)


def tex_xin(color='acc', size=160):
    """「新」字贴纸：小方贴纸（圆角、细黑边），黑粗字「新」。color='acc' 柿子橙（全场只有第一个盒子用），'white' 白底。"""
    def make():
        S = float(size)
        m = S * 0.06
        sp = O.Sprite(S + 2 * m, S + 2 * m)
        sq = D._rrect(m, m, S, S, S * 0.14, 8)
        sp.poly(sq, BLACK, rough=S * 0.006, seed=101, grow=S * 0.035)
        sp.poly(sq, ACC if color == 'acc' else WHITE, rough=S * 0.008, seed=102)
        ti = O.text('新', 'lanting', S * 0.72, fill=BLACK, seed=103)
        sp.stamp(ti, m + S / 2, m + S / 2 + S * 0.01)
        return sp.rgba()
    return _cached(('xin', color, size), make)


def tex_ai(size=220):
    """盒子侧面的「AI」：黑粗字（兰亭黑特粗）加一圈细白边（压在排线上也分得开），透明底。"""
    return _cached(('ai', size), lambda: O.text('AI', 'lanting', size, fill=BLACK, stroke=size * 0.035,
                                                stroke_color=WHITE, tracking=0.06, seed=111))


# ---------------------------------------------------------------- 12-02 加：给大怪和盒子那一路（boss2）的正式贴图
def tex_box_ai(size=300, rim=0.0):
    """盒子面上的「AI」正式贴图（给 boss2.draw_box(ai=…) / draw_boss(ai=…)）：黑粗字（兰亭黑特粗），透明底，横版，
    图贴着字裁（默认 365×265，约 1.38:1），boss2 按「AI 该占的那块」等比放进去。rim>0 时字外加一圈白边（宽 = rim × 字号），
    贴在有排线的面上才用；默认 0 = 纯黑字。"""
    return _cached(('box_ai', size, rim), lambda: O.text('AI', 'lanting', size, fill=BLACK, tracking=0.06,
                                                         stroke=size * rim, stroke_color=WHITE, rough=size * 0.004,
                                                         seed=112))


def tex_box_xin(accent=True, size=360):
    """盒子「新」贴纸的正式贴图（给 boss2.draw_box(new=…)）：size×size 正方形整块铺满，boss2 用贴纸的编号把它剪成十二角形。
    accent=True：整块强调色底、自适应黑白字「新」（字外一圈细黑边）——全画面只给一个；
    accent=False：透明底黑色「新」（贴在白贴纸上）。字高约占边长的 0.58；十二角凹进去最深处是个直径约边长 0.76 的圆，
    字整个在这个圆里（实测最远的字像素离中心 0.381 边长），剪不到字。"""
    def make():
        S = int(size)
        if accent:
            t = O.text('新', 'lanting', S * 0.62, fill=ON_ACCENT, stroke=S * 0.024, stroke_color=BLACK, seed=113)
        else:
            t = O.text('新', 'lanting', S * 0.62, fill=BLACK, seed=114)
        img = np.zeros((S, S, 4), np.float32)
        if accent:
            img[..., :3] = np.asarray(ACC, np.float32)
            img[..., 3] = 1.0
        h, w = t.shape[:2]
        y0, x0 = (S - h) // 2, (S - w) // 2
        sy0, sx0 = max(0, -y0), max(0, -x0)
        y0, x0 = max(0, y0), max(0, x0)
        hh, ww = min(h - sy0, S - y0), min(w - sx0, S - x0)
        src = t[sy0:sy0 + hh, sx0:sx0 + ww]
        dst = img[y0:y0 + hh, x0:x0 + ww]
        sa, da = src[..., 3:4], dst[..., 3:4]
        na = sa + da * (1 - sa)
        dst[..., :3] = (src[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
        dst[..., 3:4] = na
        return img
    return _cached(('box_xin', bool(accent), int(size)), make)


def _tally(n, box, seed, cells=3):
    """n 笔「正」字（手写粉笔，每 5 笔一个「正」）：每一笔是一条带一点弯和抖的折线。box = (x0, y0, x1, y1)。
    格子数固定（cells，不够才加），从左往右写：加笔画时前面写好的字不会挪位置、不会变小。"""
    rng = np.random.default_rng(seed)
    full = max(int(cells), int(np.ceil(n / 5.0)))
    x0, y0, x1, y1 = box
    gap = (x1 - x0) * 0.05
    cw = ((x1 - x0) - gap * (full - 1)) / max(full, 1)
    ch = min(y1 - y0, cw * 1.12)
    y0 = y1 - ch
    sx = x0
    # 「正」的五笔（字格里的比例坐标，y 朝下）：横、竖、短横、左下短竖、底横
    S5 = [((0.10, 0.10), (0.90, 0.07)), ((0.50, 0.09), (0.51, 0.92)), ((0.52, 0.50), (0.84, 0.49)),
          ((0.21, 0.44), (0.20, 0.92)), ((0.02, 0.93), (0.98, 0.90))]
    lines = []
    for i in range(n):
        c, s_ = divmod(i, 5)
        cx0 = sx + c * (cw + gap)
        (a, b), (p, q) = S5[s_]
        jit = rng.uniform(-0.035, 0.035, 4)
        A = np.array((cx0 + (a + jit[0]) * cw, y0 + (b + jit[1]) * ch))
        B = np.array((cx0 + (p + jit[2]) * cw, y0 + (q + jit[3]) * ch))
        nrm = np.array((-(B - A)[1], (B - A)[0])) / max(np.linalg.norm(B - A), 1e-6)
        M = (A + B) / 2 + nrm * rng.uniform(-0.03, 0.03) * cw
        u = np.linspace(0, 1, 7)[:, None]
        lines.append((1 - u) ** 2 * A + 2 * u * (1 - u) * M + u ** 2 * B)
    return lines, cw


# ---- 场记板上的条数（12-03 精修：盲测「“第正正一条”最后一笔像“下”“丁”，反应了一下才明白」「干脆写“第18条”」→ 改写阿拉伯数字）
CB_NUM_BOX = (0.235, 0.115, 0.765, 0.645)      # 数字占板面贴图的哪一块（宽、高的比例）：下划线（0.68）上方、「第」「条」中间
CB_NUM_W = 0.137                               # 粉笔笔画粗 = 数字高 × 0.137（640×420 的板面上约 30 像素；近景里半尺寸约 15 像素，中景约 4 像素）
# 手写数字的笔画（字格里的比例坐标，x 朝右、y 朝下）：每个数字一到两笔，每一笔是几个控制点，按 Catmull-Rom 连成顺滑的粉笔线；
# 'corner' 的点是折角（不圆过去）。写的顺序就是小号手走的顺序。
_DIGITS = {
    '0': [[(0.50, 0.02), (0.20, 0.13), (0.09, 0.50), (0.20, 0.87), (0.50, 0.98), (0.80, 0.87), (0.91, 0.50), (0.80, 0.13),
           (0.50, 0.02), (0.36, 0.06)]],
    '1': [[(0.20, 0.25), (0.56, 0.02), 'corner', (0.56, 0.98)]],
    '2': [[(0.12, 0.28), (0.24, 0.08), (0.50, 0.01), (0.76, 0.09), (0.86, 0.29), (0.76, 0.52), (0.45, 0.76), (0.10, 0.97),
           'corner', (0.92, 0.97)]],
    '3': [[(0.13, 0.15), (0.40, 0.02), (0.72, 0.06), (0.85, 0.24), (0.72, 0.42), (0.42, 0.48), 'corner', (0.76, 0.56),
           (0.89, 0.76), (0.74, 0.94), (0.42, 0.99), (0.11, 0.88)]],
    '4': [[(0.56, 0.02), 'corner', (0.08, 0.66), 'corner', (0.94, 0.66)], [(0.70, 0.24), 'corner', (0.70, 0.99)]],
    '5': [[(0.84, 0.03), 'corner', (0.24, 0.03), 'corner', (0.18, 0.45), (0.50, 0.38), (0.82, 0.52), (0.88, 0.76), (0.70, 0.95),
           (0.40, 0.99), (0.12, 0.88)]],
    '6': [[(0.74, 0.05), (0.42, 0.10), (0.18, 0.40), (0.12, 0.70), (0.30, 0.95), (0.60, 0.97), (0.84, 0.78), (0.80, 0.55),
           (0.52, 0.45), (0.24, 0.55), (0.14, 0.66)]],
    '7': [[(0.10, 0.04), 'corner', (0.90, 0.04), 'corner', (0.40, 0.98)]],
    '8': [[(0.72, 0.12), (0.50, 0.02), (0.24, 0.12), (0.28, 0.34), (0.50, 0.47), (0.78, 0.62), (0.80, 0.88), (0.50, 0.99),
           (0.20, 0.88), (0.22, 0.62), (0.50, 0.47), (0.72, 0.32), (0.72, 0.12)]],
    '9': [[(0.84, 0.30), (0.70, 0.08), (0.42, 0.04), (0.18, 0.18), (0.18, 0.40), (0.42, 0.52), (0.72, 0.44), (0.84, 0.30),
           'corner', (0.80, 0.60), (0.66, 0.98)]],
}


def _catmull(pts, m=8):
    """控制点 → 顺滑折线（每段插 m 个点，端点各复制一次）。"""
    P = np.asarray(pts, np.float64)
    if len(P) < 3:
        return np.stack([P[0] + (P[-1] - P[0]) * s for s in np.linspace(0, 1, m + 1)])
    Q = np.concatenate([P[:1], P, P[-1:]])
    out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1], Q[i], Q[i + 1], Q[i + 2]
        for s in np.linspace(0, 1, m, endpoint=False):
            s2, s3 = s * s, s * s * s
            out.append(0.5 * (2 * p1 + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s2 + (-p0 + 3 * p1 - 3 * p2 + p3) * s3))
    out.append(P[-1])
    return np.asarray(out)


def _digit_lines(ch, box, seed):
    """一个手写数字在 box=(x0, y0, x1, y1) 里的笔画（像素折线列表）。字略往右斜 6°，控制点带一点抖（固定种子）。"""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = box
    lines = []
    for stroke in _DIGITS[ch]:
        segs, cur = [], []
        for p in stroke:
            if isinstance(p, str):
                segs.append(cur)
                cur = [cur[-1]]
                continue
            j = rng.uniform(-0.022, 0.022, 2)
            cur.append((p[0] + j[0], p[1] + j[1]))
        segs.append(cur)
        pts = np.concatenate([_catmull(s) if len(s) > 1 else np.asarray(s) for s in segs if len(s)])
        px = x0 + pts[:, 0] * (x1 - x0) + (0.5 - pts[:, 1]) * (y1 - y0) * np.tan(np.radians(6.0))
        py = y0 + pts[:, 1] * (y1 - y0)
        lines.append(np.stack([px, py], 1))
    return lines


def clapper_digits(num, w=640, h=420, seed=91):
    """场记板上手写条数的笔画：返回 (每一位数字的笔画列表（像素折线，640×420 板面贴图坐标）, 笔画粗)。
    两位数固定排两个字格（个位在右边）；同一位上同一个数字每次画出来一模一样（种子只跟位置和数字有关），
    所以 10 → 11 → 12 换个位时十位的「1」一个像素都不动。m4_world 用它画近景里正在写的橙色那一笔、算小号手走的路线。"""
    s = str(int(num))
    X0, Y0, X1, Y1 = (CB_NUM_BOX[0] * w, CB_NUM_BOX[1] * h, CB_NUM_BOX[2] * w, CB_NUM_BOX[3] * h)
    dh = Y1 - Y0
    dw = dh * 0.60
    gap = dh * 0.13
    n = max(2, len(s))
    tot = n * dw + (n - 1) * gap
    sx = (X0 + X1) / 2 - tot / 2
    s = s.rjust(n)
    out = []
    for i, ch in enumerate(s):
        if ch == ' ':
            continue
        bx = sx + i * (dw + gap)
        out.append(_digit_lines(ch, (bx, Y0, bx + dw, Y1), seed + 31 + 17 * (n - 1 - i) + int(ch)))
    return out, dh * CB_NUM_W


def tex_clapper(n=10, w=640, h=420, seed=91):
    """场记板的板面：黑板面、细粉笔框；印好的「第」「条」（白、规整）、中间一道下划线，下划线上方手写粉笔数字（条数），
    一眼读出「第 10 条」。约 640×420。
    12-03 起 n 是条数（原来是「正」字笔画数，盲测读不懂）；n 带千位表示个位正在被擦：
      n = 条数 + 1000 → 个位擦掉了，只剩一抹粉笔灰（近景里小号刚抹掉旧的个位、正在写新的那几帧）；
      n = 条数 + 2000 → 个位擦到一半（只剩四成，上面一抹灰）。"""
    mode, num = divmod(int(n), 1000)

    def make():
        sp = O.Sprite(w, h)
        board = [(2, 2), (w - 2, 2), (w - 2, h - 2), (2, h - 2)]
        sp.poly(board, NEAR_BLACK, rough=1.0, seed=seed)
        g = O._noise(sp.H, sp.W, 3.0 * sp.ss, seed + 1)
        # 12-02：框线往外挪（16 → 10）、「第」「条」字号 0.30 → 0.255、「正」的字格略收窄（0.225–0.775 → 0.235–0.765），
        # 板子 640 宽时「第」「条」离框线、离「正」都留 12 像素以上（原来字压在框线上）
        q = w * 10 / 640.0
        frame = [(q, q), (w - q, q), (w - q, h - q), (q, h - q)]
        fm = sp.mask(sp.blines([frame], 4.5 * w / 640.0, closed=True), rough=1.2, seed=seed + 2)
        sp.paint(fm * np.clip(0.45 + 0.7 * g, 0, 1), WHITE, 0.8)
        t1 = O.text('第', 'lanting', h * 0.255, fill=WHITE, seed=seed + 3)
        t2 = O.text('条', 'lanting', h * 0.255, fill=WHITE, seed=seed + 4)
        uy = h * 0.68
        ul = sp.mask(sp.blines([[(w * 0.225, uy), (w * 0.775, uy)]], 7), rough=0.6, seed=seed + 5)
        sp.paint(ul, WHITE, 0.95)
        if num > 0:
            digs, sw = clapper_digits(num, w, h, seed)
            chalk = np.clip(0.55 + 0.75 * O._noise(sp.H, sp.W, 2.2 * sp.ss, seed + 8), 0, 1)
            keep = [ln for d in (digs[:-1] if mode else digs) for ln in d]
            if keep:
                m = sp.mask(sp.blines(keep, sw), rough=1.6, seed=seed + 7)
                sp.paint(m * chalk, WHITE, 0.97)
            if mode:
                last = np.concatenate(digs[-1])
                if mode == 2:                                 # 擦到一半：个位只剩四成
                    m = sp.mask(sp.blines(digs[-1], sw), rough=1.6, seed=seed + 7)
                    sp.paint(m * chalk, WHITE, 0.40)
                # 一抹粉笔灰：几道横着的宽笔触，压在原来个位的地方（看得出「擦过」，但不像字）
                (ax, ay), (bx, by) = last.min(0), last.max(0)
                cy = (ay + by) / 2
                rows = [[(ax - 6, cy + d - 4), (bx + 8, cy + d + 6)] for d in (-0.26 * (by - ay), 0.0, 0.24 * (by - ay))]
                m = sp.mask(sp.blines(rows, (by - ay) * 0.26), rough=6.0, seed=seed + 9)
                sp.paint(m * np.clip(0.3 + 0.9 * O._noise(sp.H, sp.W, 5.0 * sp.ss, seed + 10), 0, 1), WHITE, 0.10)
        sp.stamp(t1, w * 0.1225, h * 0.50)
        sp.stamp(t2, w * 0.8775, h * 0.50)
        return sp.rgba()
    return _cached(('clapper', int(n), w, h, seed), make)


# ================================================================ 2. 左上六格任务栏
TB6 = dict(x=56, y=44, h=182, pad=18, slant=18, slot=110, icon=104, icon_cy=66, dia=42, dia_cy=146)
"""六格任务栏尺寸（1080p 像素）：牌子左上角在 (x, y)，高 h；六格，每格一个白色剪影图标（只量看得见的白色部分，
实测 98–100 像素高，竖着拿手机看横屏也认得出）+ 下面一个 ◇。整块 714×182，占画面左上 (56..770, 44..226)，
即画面比例 x 0.03–0.40、y 0.04–0.21。「叮」和六格一起闪时光圈会出这块：光圈离图标中心最远约 144 像素（带辉光 147），
出了任务栏往右最多 51（带辉光 55）、往下最多 27（带辉光 31），左边和上边直接到画面边；叮的 8 帧内消失，一起闪的光圈 7 帧内消失。"""
TB6_KINDS = ('phone', 'paper', 'qr', 'camera', 'bubble', 'aibox')


def _tb6_w():
    return 2 * TB6['pad'] + TB6['slant'] + 6 * TB6['slot']


def tb_slot_xy(cv, i, part='icon'):
    """第 i 格（0..5）图标（part='icon'）或 ◇（part='dia'）停稳后的中心，画面像素。fly_seal 的终点就是这里。"""
    k = cv.k
    x = (TB6['x'] + TB6['pad'] + TB6['slant'] / 2 + TB6['slot'] * (i + 0.5)) * k
    y = (TB6['y'] + (TB6['icon_cy'] if part == 'icon' else TB6['dia_cy'])) * k
    return x, y


def _tb6_plate(k):
    def make():
        w, h, sl = _tb6_w() * k, TB6['h'] * k, TB6['slant'] * k
        sp = O.Sprite(w + 8 * k + 4, h + 8 * k + 4)
        pts = O.para(4 * k + 2, 4 * k + 2, w, h, sl)
        sp.poly(pts, WHITE, rough=0.9 * k, seed=121, grow=3.0 * k)
        sp.poly(pts, BLACK, rough=0.8 * k, seed=122)
        return sp.rgba()
    return _cached(('tb6plate', round(k, 3)), make)


def _icon_shapes(kind):
    """图标的形状（100×100 的格子里，y 朝下）：white = 白色剪影的多边形，black = 压在上面的黑色细节，
    blines = 黑色线（点列, 线宽），text = (字, 字体, 字号, x, y, 颜色)，hatch = 侧面排线的多边形。
    12-02：二维码、摄像机、气泡、AI 盒（稿纸也略加）在格子里撑高（白色部分原来只有 86–90 像素），现在六个的白色部分 98–100 像素。"""
    W, Bk, L, T, Hh = [], [], [], [], []
    if kind == 'phone':
        W.append(D._rrect(27, 4, 46, 92, 10, 8))
        Bk.append(D._rrect(33.5, 14, 33, 64, 3, 4))
        Bk.append(D._circle(50, 87.5, 3.8, 14))
        L.append(([(44, 9), (56, 9)], 2.6))
        T.append(('badge', 72, 15))                                        # 右上角「99+」角标
    elif kind == 'paper':
        W.append([(19, 3), (62, 3), (81, 22), (81, 97), (19, 97)])
        W.append([(62, 3), (62, 22), (81, 22)])
        L.append(([(62, 4), (62, 22), (80, 22)], 4.0))
        for y, x1 in ((38, 71), (51, 71), (64, 71), (77, 56)):
            L.append(([(29, y), (x1, y)], 5.2))
    elif kind == 'qr':
        o, sc = 3.0, 94.0 / 86.0                                           # 原来 7..93 的格子放大到 3..97
        T_ = lambda x, y: (o + (x - 7) * sc, o + (y - 7) * sc)
        R_ = lambda pts: [T_(x, y) for x, y in pts]
        W.append(D._rrect(3, 3, 94, 94, 6.5, 4))
        rng = np.random.default_rng(131)
        for (x, y) in ((13, 13), (57, 13), (13, 57)):
            Bk.append(R_([(x, y), (x + 30, y), (x + 30, y + 30), (x, y + 30)]))
            Bk.append(('w', R_([(x + 5.5, y + 5.5), (x + 24.5, y + 5.5), (x + 24.5, y + 24.5), (x + 5.5, y + 24.5)])))
            Bk.append(R_([(x + 10.5, y + 10.5), (x + 19.5, y + 10.5), (x + 19.5, y + 19.5), (x + 10.5, y + 19.5)]))
        cell = 7.3
        for i in range(5):
            for j in range(5):
                if rng.random() < 0.5 or (i, j) in ((0, 0), (4, 4), (2, 2)):
                    x, y = 51 + j * cell, 51 + i * cell
                    Bk.append(R_([(x, y), (x + cell * 0.92, y), (x + cell * 0.92, y + cell * 0.92), (x, y + cell * 0.92)]))
        for (x, y) in ((47, 17), (47, 31), (17, 47), (31, 47), (47, 47)):
            if rng.random() < 0.8:
                Bk.append(R_([(x, y), (x + 5.8, y), (x + 5.8, y + 5.8), (x, y + 5.8)]))
    elif kind == 'camera':
        W.append(D._circle(25, 22, 18, 30))
        W.append(D._circle(57, 21, 17, 30))
        W.append(D._rrect(4, 40, 62, 57, 8, 6))
        W.append([(64, 53), (97, 38), (97, 95), (64, 80)])
        Bk.append(D._circle(25, 22, 5.2, 14))
        Bk.append(D._circle(57, 21, 5.0, 14))
        L.append(([(66, 51), (66, 82)], 4.0))
        Bk.append(D._circle(18, 54, 3.8, 12))
    elif kind == 'bubble':
        W.append(D._rrect(3, 3, 94, 70, 30, 10))
        W.append([(19, 68), (43, 68), (9, 97)])
        for x in (28, 50, 72):
            Bk.append(D._circle(x, 38, 7.0, 16))
    elif kind == 'aibox':
        front = [(5, 33), (65, 33), (65, 97), (5, 97)]
        top = [(5, 33), (31, 4), (95, 4), (65, 33)]
        side = [(65, 33), (95, 4), (95, 70), (65, 97)]
        W += [front, top, side]
        Hh.append(side)
        L.append(([(5, 33), (65, 33), (95, 4)], 3.6))
        L.append(([(65, 33), (65, 97)], 3.6))
        T.append(('AI', 35, 66))
    return W, Bk, L, T, Hh


def _tb6_icon(kind, k, white=False):
    """白色实心剪影图标，格子 104×104（1080p），白色部分高 94–100。white=True 是亮起那一闪：整个剪影纯白（细节也白），外面再胀一圈白。"""
    def make():
        u = TB6['icon'] / 100.0 * k
        pad = 8 * k + 4
        S = 100 * u + 2 * pad
        sp = O.Sprite(S, S)
        q = lambda pts: [(pad + x * u, pad + y * u) for x, y in pts]
        Wp, Bk, L, T, Hh = _icon_shapes(kind)
        for p in Wp:
            sp.poly(q(p), BLACK if not white else WHITE, grow=(3.2 if not white else 5.0) * k, seed=141)
        for p in Wp:
            sp.poly(q(p), WHITE, rough=0.4 * k, seed=142)
        if not white:
            for p in Hh:
                sp.hatch(sp.mask(sp.bpoly(q(p)), grow=-2.5 * k), BLACK, gap=7.5 * u, width=2.4 * u, angle=62, seed=143)
            for p in Bk:
                if isinstance(p, tuple) and p[0] == 'w':
                    sp.poly(q(p[1]), WHITE)
                else:
                    sp.poly(q(p), BLACK)
            for pts, lw in L:
                sp.line(q(pts), lw * u, BLACK)
            for name, x, y in T:
                if name == 'badge':
                    pill = q(D._rrect(x - 25, y - 14, 50, 28, 14, 8))
                    sp.poly(pill, BLACK, grow=3.6 * u)
                    sp.poly(pill, WHITE)
                    sp.stamp(O.text('99+', 'impact', 25 * u, fill=BLACK, seed=144), pad + x * u, pad + y * u)
                else:
                    sp.stamp(O.text(name, 'lanting', 36 * u, fill=BLACK, seed=145), pad + x * u, pad + y * u)
        return sp.rgba()
    return _cached(('tb6icon', kind, round(k, 3), white), make)


def _tb6_dia(kind, k):
    """◇ 的几张底图（约 42 像素高）：'hollow' 白线空心、'full' 橙色实心加白边、'white' 白色实心（亮起那一下闪白）、
    'hollow_hot' 空心但白线加粗（第六格闪两下用：还是空心）。hud6(mute=True) 时亮着的格子用 'white'（实心、不是橙色）。"""
    def make():
        Dd = TB6['dia'] * k
        s = Dd + 14 * k
        c, r = s / 2, Dd / 2
        pts = [(c, c - r), (c + r * 0.86, c), (c, c + r), (c - r * 0.86, c)]
        sp = O.Sprite(s, s)
        if kind == 'hollow':
            sp.poly(pts, BLACK, grow=1.2 * k)
            sp.line(pts, 4.4 * k, WHITE, closed=True)
        elif kind == 'hollow_hot':
            sp.poly(pts, BLACK, grow=2.0 * k)
            sp.line(pts, 7.5 * k, WHITE, closed=True)
        elif kind == 'full':
            sp.poly(pts, WHITE, grow=2.6 * k)
            sp.poly(pts, ACC)
        else:
            sp.poly(pts, WHITE, grow=2.6 * k)
        return sp.rgba()
    return _cached(('tb6dia', kind, round(k, 3)), make)


def _soft_disc(r):
    """柔边白色圆（闪白用，不缓存：便宜）。"""
    s = int(np.ceil(r * 2.4)) | 1
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) - s // 2
    d = np.hypot(xx, yy) / max(r, 1)
    out = np.zeros((s, s, 4), np.float32)
    out[..., :3] = 1.0
    out[..., 3] = np.clip(1.15 - d, 0, 1) ** 1.3
    return out


def _slot_state(i, gf, mp):
    """第 i 格在全片第 gf 帧的样子：lit 0..1（橙色 ◆ 的量）、sc 放大倍数、flash 闪白 0..1、ring 光圈进度（None 不画）、
    blink 第六格白色空闪、glow 额外辉光。"""
    st = dict(lit=0.0, sc=1.0, flash=0.0, ring=None, ring_a=1.0, blink=0.0, glow=0.0, pop=True)
    gd = gf - mp.TB_DING[i]
    if gd >= 0:
        st['lit'] = 1.0
        if gd < 8:
            st['sc'] = _keys(gd, [(0, 1.42), (1, 1.24), (2, 0.93), (3, 1.05), (4, 0.985), (5, 1.0)])
            st['flash'] = (1.0, 0.55, 0.18)[gd] if gd < 3 else 0.0
            st['ring'] = gd / 8.0
            st['glow'] = 1.4 * (1 - gd / 8.0)
    if i == 5:
        gb = gf - mp.TB_BLINK6
        if 0 <= gb < 6 and gd < 0:
            on = gb in (0, 1, 4, 5)
            st['blink'] = 1.0 if on else 0.0
            st['sc'] = 1.14 if on else 1.0
    ga = gf - mp.TB_FLASH_ALL
    if 0 <= ga < 14 and st['lit'] > 0:
        on = ga in (0, 1, 4, 5)
        st['flash'] = max(st['flash'], 0.9 if on else 0.0)
        st['sc'] = max(st['sc'], _keys(ga, [(0, 1.30), (2, 1.0), (4, 1.22), (6, 1.0)]))
        if ga < 8 and gd >= 8:
            st['ring'] = ga / 8.0
            st['ring_a'] = 0.6
        st['glow'] = max(st['glow'], 1.8 * (1 - ga / 14.0))
    gr = gf - mp.TB_REVERT
    if gr >= 0:
        e = _c01(gr / 4.0)
        st['lit'] = 1.0 - e
        st['sc'] = 1.0 - 0.14 * np.sin(np.pi * e)
        st['flash'] = 0.0
        st['ring'] = None
        st['pop'] = False
    return st


def _slam(g):
    """砸进来：(往下偏多少像素, 横向缩放, 竖向缩放)。第 0 帧就砸实（压扁），之后弹一下停住。"""
    dy = _keys(g, [(0, 0.0), (1, -18.0), (2, 6.0), (3, -2.0), (4, 0.0)])
    sy = _keys(g, [(0, 0.80), (1, 1.05), (2, 0.97), (3, 1.0)])
    sx = _keys(g, [(0, 1.06), (1, 0.98), (2, 1.01), (3, 1.0)])
    return dy, sx, sy


def _slam_lines(cv, X0, Y0, w, h, g, k):
    """砸实那一刻：牌子上方几道竖的速度线（第 0、1 帧），底边和右端几道往外崩的落地短线（第 0–5 帧）。"""
    polys = []
    if g <= 1:
        rng = np.random.default_rng(151)
        for j in range(9):
            x = X0 + w * (0.06 + 0.11 * j) + rng.uniform(-8, 8) * k
            y1 = Y0 - (6 + 10 * g) * k
            y0 = max(-4.0, y1 - rng.uniform(26, 44) * k * (1.0 - 0.5 * g))
            if y1 - y0 > 4 * k:
                polys.append((np.array([(x, y0), (x, y1)]), np.array((0.6, 3.2 * k * (1 - 0.4 * g)))))
    if g < 6:
        e = g / 6.0
        rng = np.random.default_rng(152)
        base = Y0 + h
        out = (8 + 46 * (1 - (1 - e) ** 2)) * k
        ln = 34 * k * (1 - e) ** 1.2
        if ln > 3 * k:
            for j, fx in enumerate((0.10, 0.30, 0.52, 0.74, 0.93)):
                ang = np.radians(90 + (fx - 0.5) * 70 + rng.uniform(-8, 8))
                d = np.array((np.cos(ang), np.sin(ang)))
                p0 = np.array((X0 + w * fx, base)) + d * out
                polys.append((np.stack([p0, p0 + d * ln]), np.array((4.4 * k, 1.2 * k))))
            for ang in (-14, 14):
                d = np.array((np.cos(np.radians(ang)), np.sin(np.radians(ang))))
                p0 = np.array((X0 + w + 4 * k, Y0 + h * (0.55 + ang / 60.0))) + d * out
                polys.append((np.stack([p0, p0 + d * ln]), np.array((4.4 * k, 1.2 * k))))
    if polys:
        D._strokes(cv, polys, ow=1.8 * k + 0.6)


def hud6(cv, gf, mute=False):
    """左上六格任务栏，只吃全片帧号 gf（时间全在 shots/min_plan.py 的 TB_* 里）：
    - gf < TB_SLAM：不画；TB_SLAM 那一帧「哐」地砸实（压扁 + 上方速度线 + 底边落地短线），弹一下，第 4 帧停稳；
    - 第 i 格在 TB_DING[i] 亮成橙色 ◆：那一帧图标放大约 1.4 倍再弹回、闪白、外扩一圈橙光，橙色辉光 8 帧内回落；
      弹完以后 ◆ 只是一个小小的实心橙块（约 42 像素高），不带常亮的橙色光晕（全片规矩：同一画面最多一处橙色焦点）；
    - TB_BLINK6：第六格 ◇ 闪两下（第 0–1、4–5 帧）：白线加粗、带白光，还是空心；
    - TB_FLASH_ALL：六个 ◆ 一起闪两下（白闪 + 放大 + 光圈），辉光 14 帧内回落；
    - TB_REVERT：六个 ◆ 在 4 帧内一起淡回 ◇（略缩一下，不弹）。
    mute=True（12-02 加）：亮着的 ◆ 暂时画成白色实心（不是橙色，也不发光），给「全画面只剩一个橙色」的那几帧用，
    比如第 7 段一章盖在大怪脸上那 4 帧；要不要用、用在哪几帧由写镜头的人定。
    第 9 段日历盖着时照常调它，再调 calendar2 就会被藏起来。"""
    mp = plan()
    g = gf - mp.TB_SLAM
    if g < 0:
        return
    k = cv.k
    dy, sx, sy = _slam(g) if g < 5 else (0.0, 1.0, 1.0)
    X, Y = TB6['x'] * k, TB6['y'] * k
    w, h = _tb6_w() * k, TB6['h'] * k
    base = Y + h                                          # 压扁时以底边为准
    cxp = X + w / 2

    def tf(x, y):
        return cxp + (x - cxp) * sx, base + (y - base) * sy + dy * k
    plate = _tb6_plate(k)
    px, py = tf(X - 4 * k - 2, Y - 4 * k - 2)
    _put2(cv, plate, px, py, sx, sy, anchor=(0, 0))
    if g < 6:
        _slam_lines(cv, X + (w - w * sx) / 2, Y + h - h * sy + dy * k, w * sx, h * sy, g, k)
    for i, kind in enumerate(TB6_KINDS):
        s = _slot_state(i, gf, mp)
        ix, iy = tf(*tb_slot_xy(cv, i, 'icon'))
        dx_, dy_ = tf(*tb_slot_xy(cv, i, 'dia'))
        if s['flash'] > 0:
            O.put(cv, _soft_disc(58 * k), ix, iy, scale=s['sc'], alpha=0.85 * s['flash'])
        icon = _tb6_icon(kind, k)
        _put2(cv, icon, ix, iy, sx * s['sc'], sy * s['sc'], glow=0.0)
        if s['flash'] > 0:
            _put2(cv, _tb6_icon(kind, k, white=True), ix, iy, sx * s['sc'], sy * s['sc'], alpha=0.75 * s['flash'],
                  glow=0.6 * s['flash'], glow_color=(1.0, 1.0, 1.0))
        if s['blink'] > 0:
            O.put(cv, _soft_disc(40 * k), ix, iy, alpha=0.35 * s['blink'])
        lit = s['lit']
        dsc = s['sc']
        if s['blink'] > 0:                                  # 第六格闪：空心 ◇ 的白线加粗 + 白光，不填实心
            _put2(cv, _tb6_dia('hollow_hot', k), dx_, dy_, sx * dsc, sy * dsc, alpha=s['blink'], glow=0.9 * s['blink'],
                  glow_color=(1.0, 1.0, 1.0))
        else:
            _put2(cv, _tb6_dia('hollow', k), dx_, dy_, sx * dsc, sy * dsc, alpha=1 - lit)
        if lit > 0:
            if mute:
                _put2(cv, _tb6_dia('white', k), dx_, dy_, sx * dsc, sy * dsc, alpha=lit)
            else:                                           # 辉光只在「叮」、一起闪那几帧有；平时是不发光的小橙块
                _put2(cv, _tb6_dia('full', k), dx_, dy_, sx * dsc, sy * dsc, alpha=lit, glow=s['glow'] * lit)
        if s['flash'] > 0:
            _put2(cv, _tb6_dia('white', k), dx_, dy_, sx * dsc, sy * dsc, alpha=0.95 * s['flash'])
        if s['ring'] is not None and s['ring'] < 1 and not mute:
            e = s['ring']
            rr = (58 + 80 * (1 - (1 - e) ** 2)) * k
            O.put(cv, D._ring_img(rr, max(1.0, 8.0 * k * (1 - e))), ix, iy + 10 * k, alpha=(1 - e) ** 1.2 * s['ring_a'],
                  glow=1.8 * s['ring_a'])


# ================================================================ 3. 「妥」印揭下来飞进图标
def seal_flying(gf):
    """这一帧有没有「妥」印在飞：返回第几格（0..5），没有返回 None。镜头在这几帧别再把印贴在东西上（已经揭下来了）。
    注意它只管「正在飞」那 6 帧；印飞进图标以后原处也不能再贴——写镜头请用 seal_state(gf, i)。"""
    mp = plan()
    for i, f0 in enumerate(mp.TB_FLY_START):
        if f0 <= gf < f0 + mp.TB_FLY:
            return i
    return None


SEAL_BEFORE, SEAL_FLYING, SEAL_GONE = 'before', 'flying', 'gone'


def seal_state(gf, i):
    """（12-02 加）第 i 格（0..5）的「妥」印在全片第 gf 帧该在哪，告诉写镜头的人谁来画：
    'before' = 还没揭下来（gf < TB_FLY_START[i]）：贴在东西上或水面上，镜头自己画（day_ui.decal + tex_tuo）；
    'flying' = 正在飞（TB_FLY_START[i] ≤ gf < TB_DING[i]，6 帧）：fly_seal 在画，镜头别画；
    'gone'   = 已经飞进图标（gf ≥ TB_DING[i]）：谁都别画（原处不再贴，任务栏那格已经亮了）。
    一个镜头里有几个印属于同一格（比如上午第一次的两个印都属于第 0 格），它们一起揭、一起飞、一起进图标。
    例：if D2.seal_state(gf, 0) == 'before': D.decal(cv, P, 四个角, 编号, D2.tex_tuo())"""
    mp = plan()
    i = int(i)
    if gf < mp.TB_FLY_START[i]:
        return SEAL_BEFORE
    if gf < mp.TB_DING[i]:
        return SEAL_FLYING
    return SEAL_GONE


def seal_peeled(gf, i):
    """（12-02 加）第 i 格的「妥」是不是已经从原处揭下来了（gf ≥ TB_FLY_START[i]）。True 以后原处一直不再贴。"""
    return seal_state(gf, i) != SEAL_BEFORE


def _bez(p0, c, p1, s):
    return (1 - s) ** 2 * p0 + 2 * s * (1 - s) * c + s ** 2 * p1


def _ghost(tex):
    return _cached(('ghost', id(tex)), lambda: O.recolor(tex, ACC))


def _flap(cv, tri, k):
    """屏幕上一小块白色三角（黑边）：「妥」印揭起来的那一角露出的背面。"""
    tri = np.asarray(tri, np.float64)
    x0, y0 = np.floor(tri.min(axis=0) - 6 * k - 2).astype(int)
    x1, y1 = np.ceil(tri.max(axis=0) + 6 * k + 2).astype(int)
    sp = O.Sprite(x1 - x0, y1 - y0)
    pts = tri - (x0, y0)
    sp.poly(pts, BLACK, grow=2.4 * k)
    sp.poly(pts, WHITE)
    O.put(cv, sp.rgba(), x0, y0, anchor=(0, 0))


FLY_S = (0.0, 0.07, 0.25, 0.50, 0.78, 1.0)      # 6 帧里每帧走到弧线的哪儿（先慢后快）；第 5 帧正好落在图标上，下一帧 = TB_DING「叮」
FLY_LAG = 0.06                                   # 第 j 个印起步晚多少（只在前几帧落后，越飞越追上，第 5 帧一起到）


def _is_pt(v):
    """v 是不是一个点 (x, y)（不是点的列表）。"""
    if v is None:
        return False
    try:
        return len(v) == 2 and all(np.ndim(x) == 0 and x is not None for x in v)
    except TypeError:
        return False


def _quad_px(cv, q):
    """世界里的四个角 → 屏幕像素四边形；有角在镜头背后返回 None。也接受已经是像素或画面比例的 4×2。"""
    if q is None:
        return None
    Q = np.asarray(q, np.float64)
    if Q.shape == (4, 3):
        xy, d = cv.project(Q)
        if np.any(d <= 0.05) or np.abs(xy).max() > 8 * max(cv.W, cv.H):
            return None
        return np.asarray(xy, np.float64)
    if Q.shape == (4, 2):
        return Q * (cv.W, cv.H) if np.abs(Q).max() <= 1.5 else Q
    return None


def _bilin(Q, u, v):
    """四边形（左上、右上、右下、左下）里的点：u、v 都是 -1..1（-1 = 左 / 上）。"""
    a, b = (u + 1) / 2.0, (v + 1) / 2.0
    top = Q[0] + (Q[1] - Q[0]) * a
    bot = Q[3] + (Q[2] - Q[3]) * a
    return top + (bot - top) * b


def fly_seal(cv, gf, src_xy, n=1, size=150, arc=0.22, spin=-40.0, seed=0, quads=None):
    """「妥」印从原处揭下来，沿往下兜的弧线（从图标下方斜着钻进去，不从别的图标上面掠过）飞进对应那一格图标，
    边飞边缩小、边转，后面拖两层橙色残影。哪一格、哪几帧全按 min_plan：
    TB_FLY_START[i] 那一帧（第 0 帧）在原处揭起一角，第 1–4 帧飞，第 5 帧所有的印都正好落在图标上（缩到约 44 像素），
    TB_DING[i]（第 6 帧）印已经进了图标、图标弹一下「叮」，这里不再画。一次飞几个印，每一个都在第 5 帧落到图标上。
    起点（两种给法，可以混用）：
      src_xy：画面比例 (x, y)，或 n 个点的列表；只给一个点而 n > 1 时其余的自动错开。列表里的 None（点在镜头背后）跳过不飞。
      quads（12-02 加）：每个印在世界里的四个角（就是贴它时传给 day_ui.decal 的那四个角），一个或一个列表。
        给了就从那枚印在画面上的位置、大小起飞，第 0 帧按透视揭起一角（平躺在水面上的印揭起来也还是扁的，不会突然变大立起来）；
        起飞大小 = 那块四边形在画面上的面积开方。某个四边形有角在镜头背后就退回 src_xy 的点，那个也没有就跳过。
    size：没给 quads 的印揭下来时多大（1080p 像素，边长）；可以是一个数，也可以每个印一个数的列表。
      要和画面里那枚印对上，就量出那枚印在画面上的边长传进来，或者直接给 quads。
    arc：弧线往下兜多少（按起止点距离的比例）。返回第几格，这一帧没在飞或者一个起点都没有就返回 None。
    例（第 2 段上午，两个印从水面揭下来）：D2.fly_seal(cv, gf, None, n=2, quads=[印1四个角, 印2四个角])
        或者 D2.fly_seal(cv, gf, [D2.xy_of(cv, p1), D2.xy_of(cv, p2)], n=2, size=画面上那枚印的边长)"""
    i = seal_flying(gf)
    if i is None:
        return None
    mp = plan()
    t = gf - mp.TB_FLY_START[i]
    k = cv.k
    if _is_pt(src_xy):
        srcs = [src_xy]
    elif src_xy is None:
        srcs = []
    else:
        srcs = list(src_xy)
    if quads is None:
        qlist = []
    else:
        qa = None
        try:
            qa = np.asarray(quads, np.float64)
        except (ValueError, TypeError):
            pass
        qlist = [quads] if (qa is not None and qa.ndim == 2) else list(quads)
    nn = max(1, int(n), len(qlist))                          # 飞几个：n 个（quads 给得比 n 多就按 quads 的个数）
    first = next((s for s in srcs if _is_pt(s)), None)
    tex = tex_tuo()
    tx, ty = tb_slot_xy(cv, i, 'icon')
    tgt = np.array((tx, ty))
    end_sz = TB6['icon'] * 0.42 * k
    drawn = 0
    for j in range(nn):
        Qp = _quad_px(cv, qlist[j]) if j < len(qlist) else None
        sz_j = size[j] if (np.ndim(size) == 1 and j < len(size)) else (size[0] if np.ndim(size) == 1 else size)
        sz0 = float(sz_j) * k
        rot0 = (-6.0 + 11.0 * j)
        if Qp is not None:
            p0 = Qp.mean(axis=0)
            x_, y_ = Qp[:, 0], Qp[:, 1]
            area = 0.5 * abs(np.dot(x_, np.roll(y_, -1)) - np.dot(y_, np.roll(x_, -1)))
            sz0 = max(np.sqrt(area), 6.0 * k)
            e = Qp[1] - Qp[0]
            rot0 = float(-np.degrees(np.arctan2(e[1], e[0])))
        else:
            if j < len(srcs):
                s0 = srcs[j]
                if not _is_pt(s0):
                    continue                                 # 点在镜头背后（None）：这个印跳过不飞
            elif first is not None and j >= len(srcs):
                s0 = (first[0] + 0.045 * j, first[1] + 0.03 * j)
            else:
                continue
            p0 = np.array((s0[0] * cv.W, s0[1] * cv.H))
        drawn += 1
        if t == 0:                                           # 揭起一角：右下角往左上翻起，整块略放大
            if Qp is not None:
                C = p0 + (Qp - p0) * 1.06
                quad = np.array([_bilin(C, -1, -1), _bilin(C, 1, -1), _bilin(C, 0.70, 0.55), _bilin(C, -1, 1)])
                fl = np.array([_bilin(C, 1, -0.2), _bilin(C, 0.70, 0.55), _bilin(C, 0.15, 0.98)])
            else:
                hw = sz0 / 2 * 1.06
                quad = _rot(np.array([(-hw, -hw), (hw, -hw), (hw * 0.70, hw * 0.55), (-hw, hw)]), rot0, (0, 0)) + p0
                fl = _rot(np.array([(hw, -hw * 0.2), (hw * 0.70, hw * 0.55), (hw * 0.15, hw * 0.98)]), rot0, (0, 0)) + p0
            _put_quad(cv, tex, quad, glow=0.35)
            _flap(cv, fl, k)                                 # 翻起来的那一角露出的背面：一小块白三角加黑边
            continue
        lag = FLY_LAG * j * max(0.0, 1.0 - (t - 1) / 3.0)   # 第 1 帧落后最多，第 4 帧起追平
        s = _c01(FLY_S[t] - lag) if t < len(FLY_S) else 1.0
        d = tgt - p0
        L = np.linalg.norm(d)
        nrm = np.array((d[1], -d[0])) / max(L, 1e-6)
        if nrm[1] < 0:                                       # 往下兜：从图标下方斜着钻进去，不从别的图标上面掠过
            nrm = -nrm
        ctrl = (p0 + tgt) / 2 + nrm * L * (arc + 0.10 * j)
        sz = sz0 + (end_sz - sz0) * s ** 0.8
        for back, al in ((0.14, 0.12), (0.07, 0.26), (0.0, 1.0)):    # 后面两层同样大小的淡橙残影，看得出往哪飞
            ss = _c01(s - back)
            if back > 0 and (ss <= 0.0 or t < 2):
                continue
            p = _bez(p0, ctrl, tgt, ss)
            if back == 0 and s >= 1.0:                      # 落在图标上：几个印稍微错开一点，看得出是几个
                p = p + np.array((-5.0 + 10.0 * (j % 2), -4.0 + 8.0 * ((j // 2) % 2))) * k * (nn > 1)
            img = tex if back == 0 else _ghost(tex)
            O.put(cv, img, p[0], p[1], scale=sz / tex.shape[0], angle=rot0 + spin * ss, alpha=al,
                  glow=(0.55 if back == 0 else 0.25) * al)
    return i if drawn else None


# ================================================================ 4. 时间牌（左下角）
SIGN = dict(x=60, base=1040, w=632, h=150, border=9, post_w=24, post_h=62, size=104, font='lanting')
"""时间牌尺寸（1080p 像素）：牌子左边在 x，柱子扎进「水面线」base；牌面 w×h，白边框，白字（兰亭黑特粗，字号 104）。
字号 104 = 守「关键的字至少画面高的 1/12」：只量牌面里的白字，汉字高 98–99、数字高 93（半尺寸 49 / 47），都 ≥ 90 / 45。
七块同一个字号、同样大小：牌宽按最宽的「中午 12:00」定（字墨宽 567 + 两边白框 9 + 两边各留约 24 = 632，
半尺寸也放得下不缩）。整块（牌 + 柱）632×212，占画面 (60..692, 828..1040)。
12-02 两次改：520×132 → 564×132（「中午 12:00」不再被缩）→ 632×150、字号 92 → 104（字高过 1/12）。"""
SIGN_RISE_KEYS = [(0, 0.80), (1, 1.10), (2, 0.96), (3, 1.0)]       # 冒出来 4 帧：第 0 帧就冒出八成（「咚」）
SIGN_SINK_KEYS = [(0, 1.04), (1, 0.78), (2, 0.46), (3, 0.16), (4, -0.06)]   # 沉下去 5 帧


def tex_sign(s, k=1.0, post=True):
    """一块时间牌：黑牌面、白边框、白字（居中），post=True 下面带一根黑芯白边的短柱。按画布比例 k 出（缓存）。"""
    def make():
        c = SIGN
        w, h, b = c['w'] * k, c['h'] * k, c['border'] * k
        ph = c['post_h'] * k if post else 0
        m = 6 * k + 3
        sp = O.Sprite(w + 2 * m, h + ph + 2 * m)
        if post:
            pw = c['post_w'] * k
            pst = [(m + w / 2 - pw / 2, m + h - 4 * k), (m + w / 2 + pw / 2, m + h - 4 * k),
                   (m + w / 2 + pw / 2, m + h + ph), (m + w / 2 - pw / 2, m + h + ph)]
            sp.poly(pst, WHITE, rough=0.6 * k, seed=161, grow=3.2 * k)
            sp.poly(pst, BLACK, rough=0.5 * k, seed=162)
        board = [(m, m), (m + w, m), (m + w, m + h), (m, m + h)]
        sp.poly(board, BLACK, rough=0.8 * k, seed=163, grow=2.0 * k)
        sp.poly(board, WHITE, rough=0.9 * k, seed=164)
        inner = [(m + b, m + b), (m + w - b, m + b), (m + w - b, m + h - b), (m + b, m + h - b)]
        sp.poly(inner, BLACK, rough=0.7 * k, seed=165)
        ti = O.text(s, c['font'], c['size'] * k, fill=WHITE, tracking=0.03, seed=166)
        room = w - 2 * b - 40 * k
        xs = np.where((ti[..., 3] > 0.3).any(axis=0))[0]
        ink = float(xs.max() - xs.min() + 1) if len(xs) else 0.0     # 按字的墨宽比（字图两边自带几像素空白）
        if ink > room:                                     # 七块现在都放得下（全尺寸、半尺寸都不缩）；只有以后换了更长的字才会缩
            print('[day_ui2] 时间牌「%s」比牌子宽，字被缩小了：把 SIGN["w"] 加宽' % s)
            ti = cv2.resize(ti, None, fx=room / ink, fy=room / ink, interpolation=cv2.INTER_AREA)
        sp.stamp(ti, m + w / 2, m + h / 2 + 2 * k)
        return sp.rgba(), m
    return _cached(('sign', s, round(k, 3), post), make)


def _water_lines(cv, cx, y, g, k, half=60, spread=70):
    """水面线上左右两道往外散开的短横线（牌子顶出水 / 沉下去时），g = 第几帧（0..6），之后只留两道静止的短线。"""
    polys = []
    if g < 7:
        e = g / 7.0
        off = (half * 0.35 + spread * (1 - (1 - e) ** 2)) * k
        ln = 46 * k * (1 - e) ** 1.1 + 14 * k
        for sgn in (-1, 1):
            p0 = np.array((cx + sgn * off, y))
            polys.append((np.stack([p0, p0 + (sgn * ln, 0)]), np.array((4.0 * k, 1.2 * k))))
            p1 = np.array((cx + sgn * (off * 0.55 + 10 * k), y - (10 + 22 * e) * k))
            polys.append((np.stack([p1, p1 + (sgn * 10 * k, -16 * k * (1 - e))]), np.array((3.4 * k, 1.0 * k))))
    else:
        for sgn in (-1, 1):
            p0 = np.array((cx + sgn * half * 0.45 * k, y))
            polys.append((np.stack([p0, p0 + (sgn * 34 * k, 0)]), np.array((3.6 * k, 1.0 * k))))
    D._strokes(cv, polys, ow=1.6 * k + 0.6)


def sign(cv, s, g, gs, where='corner', eye_xy=None):
    """画一块时间牌：g = 冒出来之后第几帧，gs = 开始沉之后第几帧（还没沉就给负数）。
    where='corner'：左下角从水里顶上来（4 帧带回弹）、停住、5 帧沉下去，牌子在水面线以下的部分剪掉，水面线上有散开的短线；
    where='eye'：没有柱子，在 eye_xy（画面比例，牌子中心）放大回弹冒出来，沉的时候往下掉、缩小、变淡。"""
    if g < 0 or gs >= len(SIGN_SINK_KEYS):
        return
    k = cv.k
    c = SIGN
    if where == 'eye':
        img, m = tex_sign(s, k, post=False)
        xy = eye_xy if eye_xy is not None else (0.66, 0.38)
        x, y = xy[0] * cv.W, xy[1] * cv.H
        if gs < 0:
            sc = _keys(g, [(0, 1.28), (1, 0.92), (2, 1.04), (3, 1.0)])
            O.put(cv, img, x, y, scale=sc)
        else:
            e = gs / 4.0
            O.put(cv, img, x, y + 70 * k * e ** 1.5, scale=1.0 - 0.35 * e, alpha=1 - e ** 1.3)
        return
    img, m = tex_sign(s, k, post=True)
    r = _keys(gs, SIGN_SINK_KEYS) if gs >= 0 else _keys(g, SIGN_RISE_KEYS)
    full_h = (c['h'] + c['post_h']) * k
    base = c['base'] * k
    top = base - full_h * r - m                               # 图的上沿（含边距）
    vis = int(round(base - top))
    if vis > 2:
        crop = img[:min(vis, img.shape[0])].copy()
        fe = max(1, int(round(1.5 * k)))
        if crop.shape[0] < img.shape[0]:
            crop[-fe:, :, 3] *= np.linspace(1, 0, fe, dtype=np.float32)[:, None]
        O.put(cv, crop, c['x'] * k - m, top, anchor=(0, 0))
    cx = (c['x'] + c['w'] / 2) * k
    _water_lines(cv, cx, base, gs if gs >= 0 else g, k)


def signs(cv, gf, eye_xy=None):
    """七块时间牌的总入口，只吃全片帧号（时间全在 min_plan.SIGNS）。左下角六块同位置同大小；
    「凌晨 1:00」那块冒在 eye_xy（画面比例，镜头给他眼边的位置；不给就放在 (0.66, 0.38)）。"""
    mp = plan()
    for seg, s, f0, fs, where in mp.SIGNS:
        if f0 <= gf < fs + mp.SIGN_SINK:
            sign(cv, s, gf - f0, gf - fs, where, eye_xy)


# ================================================================ 5. 日历撕页第二版（第 9 段，41 帧）
CAL2 = dict(scale=1.12, y=72, n=41, jit=5, tear=10)
"""日历第二版：纸按 day_ui 的 1300×860 放大 1.12 倍（1456×963），左右居中、纸顶在 y=72，连装订条和底下纸摞
几乎占满画面；后面全黑。时间（帧）：0–4 静止能读（旧页「超级个体的一天」）；5–6 纸角抖一下；10 开始撕，
10–13 撕下、翻着往左上飞出画面；新一页「又一天」从 12 帧起露全、到 40 帧稳稳停住；第 41 帧起不画（直接切回画面）。"""


def _cal2_tex(kk):
    def make():
        C = D.CAL
        w, h = int(round(C['w'] * kk)), int(round(C['h'] * kk))
        bt, bb = C['body']
        # 旧页：色带 + 片名卡（tex_title，和片头牌同一张）
        sp, rect = D._paper(kk)
        D._front_marks(sp, kk)
        bw = (w - 2 * 56 * kk) * 0.90
        tt = tex_title()
        tt = cv2.resize(tt, None, fx=bw / tt.shape[1], fy=bw / tt.shape[1], interpolation=cv2.INTER_AREA)
        sp.stamp(tt, w / 2, (bt * kk + h - bb * kk) / 2)
        sp.line(rect, 4 * kk, BLACK, rough=0.8 * kk, seed=247, closed=True)
        front = sp.rgba()[:h, :w]
        sp, rect = D._paper(kk, back=True)
        sp.hatch(sp.mask(sp.bpoly(rect)), BLACK, gap=15 * kk, width=3.0 * kk, angle=52, seed=248, broken=0.2)
        sp.line(rect, 4 * kk, BLACK, rough=0.8 * kk, seed=249, closed=True)
        back = sp.rgba()[:h, :w]
        sp, rect = D._paper(kk)
        D._front_marks(sp, kk)
        inner = [(56 * kk, bt * kk), (w - 56 * kk, bt * kk), (w - 56 * kk, h - bb * kk), (56 * kk, h - bb * kk)]
        sp.line(inner, 3.0 * kk, BLACK, rough=0.8 * kk, seed=250, closed=True)
        ti = O.text(D.CAL_TEXT, 'weibei_sc', 300 * kk, fill=BLACK, tracking=0.10, rough=1.4 * kk, dry=0.30, seed=251)
        sp.stamp(ti, w / 2, (bt * kk + h - bb * kk) / 2)
        sp.line(rect, 4 * kk, BLACK, rough=0.8 * kk, seed=252, closed=True)
        new = sp.rgba()[:h, :w]
        ty = D._tear_y(kk)
        yy = np.arange(h, dtype=np.float32)[:, None]
        below = np.clip(yy - ty[None, :] + 0.5, 0, 1)
        f_torn, b_torn = front.copy(), back.copy()
        f_torn[..., 3] *= below
        b_torn[..., 3] *= below
        rem = front.copy()
        rem[..., 3] *= 1 - below
        rem = rem[:int(np.ceil(ty.max() + 2))]
        pad = int(round(40 * kk))
        U = np.zeros((h + 2 * pad, w + 2 * pad, 4), np.float32)

        def over(img, ox, oy):
            hh, ww = img.shape[:2]
            dst = U[oy:oy + hh, ox:ox + ww]
            sa, da = img[..., 3:4], dst[..., 3:4]
            na = sa + da * (1 - sa)
            dst[..., :3] = (img[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
            dst[..., 3:4] = na
        lw = max(1, int(3 * kk))
        for i in range(C['stack'], 0, -1):
            edge = np.zeros((h, w, 4), np.float32)
            edge[..., :3] = D.PAPER
            edge[..., 3] = 1.0
            edge[:, :lw] = (*BLACK, 1.0)
            edge[:, -lw:] = (*BLACK, 1.0)
            edge[-lw:] = (*BLACK, 1.0)
            over(edge, pad, pad + int(round(i * 7 * kk)))
        over(new, pad, pad)
        bw2, b0, b1 = w + 52 * kk, C['bind'][0] * kk, C['bind'][1] * kk
        sp = O.Sprite(bw2 + 8 * kk, (b1 - b0) + 40 * kk)
        oy = 4 * kk
        bar = O.para(4 * kk, oy, bw2, b1 - b0, 0)
        sp.poly(bar, WHITE, grow=2.5 * kk, rough=0.8 * kk, seed=253)
        sp.poly(bar, BLACK, rough=0.8 * kk, seed=254)
        for u in (0.12, 0.27, 0.42, 0.58, 0.73, 0.88):
            cx = 4 * kk + 26 * kk + u * w
            yh = oy + (C['holes'] - C['bind'][0]) * kk
            ring = [(cx - 8 * kk, yh), (cx - 8 * kk, oy + (b1 - b0) * 0.45), (cx + 8 * kk, oy + (b1 - b0) * 0.45), (cx + 8 * kk, yh)]
            sp.line(ring, 9 * kk, BLACK)
            sp.line(ring, 5 * kk, WHITE)
        binding = sp.rgba()
        return dict(front=front, back=back, f_torn=f_torn, b_torn=b_torn, rem=rem, under=U, pad=pad, binding=binding)
    return _cached(('cal2', round(kk, 3)), make)


def calendar2(cv, t, fade=0, hide_ui=True):
    """第 9 段日历撕页（整段 41 帧 = 1.7 秒）。t = 段内第几帧（0..40），t<0 或 t≥41 不画。全部画在界面层，后面全黑。
    旧页印着「超级个体的一天」（tex_title，和片头牌同一张）；第 5 帧纸角抖一下；第 10 帧开始撕（右下角掀起），11 帧撕下往左上飞，12 帧只剩一角在画面边上，13 帧已飞出；
    新一页「又一天」从第 12 帧起露全，稳稳停到第 40 帧（1.2 秒）；第 41 帧不画 = 直接切回画面。
    fade：最后几帧淡出（默认 0 = 硬切，最多 2）。
    hide_ui=True（默认）：调用前已经画进界面层的东西（任务栏、时间牌）被日历盖住、看不见；
    hide_ui=False：这些东西留在日历上面照常看得见（12-02 修好：原来不管传什么都被盖住）。所以要藏就最后调它，要留就也最后调它。
    复用 day_ui 日历的纸、色带、装订条、撕口、翻角画法（day_ui._paper / _front_marks / _tear_y / _folded）。"""
    n = CAL2['n']
    if t < 0 or t >= n:
        return
    k = cv.k
    kk = k * CAL2['scale']
    T = _cal2_tex(kk)
    fade = int(min(max(fade, 0), 2))
    a = 1.0 if fade == 0 else _c01((n - t) / (fade + 1.0))
    saved = None if hide_ui else cv.ui.copy()
    if hide_ui:
        cv.ui[..., 3] *= 1.0 - a
    cv.ui[..., :3] = (np.asarray(BLACK, np.float32) * a + cv.ui[..., :3] * cv.ui[..., 3:4] * (1 - a)) / \
        np.maximum(a + cv.ui[..., 3:4] * (1 - a), 1e-6)
    cv.ui[..., 3:4] = a + cv.ui[..., 3:4] * (1 - a)
    try:
        _calendar2_body(cv, t, T, k, kk, a)
    finally:
        if saved is not None:                               # 原来的界面层原样叠回日历上面
            sa = saved[..., 3:4]
            da = cv.ui[..., 3:4]
            na = sa + da * (1 - sa)
            cv.ui[..., :3] = (saved[..., :3] * sa + cv.ui[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
            cv.ui[..., 3:4] = na


def _calendar2_body(cv, t, T, k, kk, a):
    n = CAL2['n']
    h, w = T['front'].shape[:2]
    PX = (cv.W - w) / 2
    PY = CAL2['y'] * k
    j0, j1 = CAL2['jit'], CAL2['tear']
    if j0 <= t < j0 + 2:                                   # 纸角抖一下：整张纸跟着一颤
        jj = np.random.default_rng(400 + int(t)).uniform(-1, 1, 2) * 4 * kk
        PX, PY = PX + jj[0], PY + jj[1]
    pad = T['pad']
    O.put(cv, T['under'], round(PX) - pad, round(PY) - pad, anchor=(0, 0), alpha=a)
    if t < j1:
        if j0 <= t < j0 + 2:
            L, ang = ((0.07, 58.0), (0.03, 64.0))[t - j0]
            img, ox, oy = D._folded(T['front'], T['back'], L, ang)
            O.put(cv, img, round(PX) + ox, round(PY) + oy, anchor=(0, 0), alpha=a)
        else:
            O.put(cv, T['front'], round(PX), round(PY), anchor=(0, 0), alpha=a)
    elif t == j1:                                          # 第 10 帧：右下角猛地掀起来
        img, ox, oy = D._folded(T['front'], T['back'], 0.30, 62.0)
        O.put(cv, img, round(PX) + ox, round(PY) + oy, anchor=(0, 0), alpha=a)
    elif t < j1 + 4:                                       # 11–13：从齿孔撕下，翻着往左上飞；第 12 帧只剩一角在左上边上，第 13 帧已出画
        e = (t - j1) / 3.0
        img, ox, oy = D._folded(T['f_torn'], T['b_torn'], 0.36 + 0.30 * e, 64.0 + 8 * e)
        ax, ay = (w / 2 - ox) / img.shape[1], (h / 2 - oy) / img.shape[0]
        m = e ** 1.4
        cx = PX + w / 2 - 700 * kk * m
        cy = PY + h / 2 - 756 * kk * m - 30 * kk * e
        O.put(cv, img, cx, cy, anchor=(ax, ay), angle=38 * m, scale=1 + 0.16 * m, alpha=a)
    if t >= j1 + 1:
        O.put(cv, T['rem'], round(PX), round(PY), anchor=(0, 0), alpha=a)
    O.put(cv, T['binding'], round(PX) - 30 * kk, round(PY) + (D.CAL['bind'][0] - 4) * kk, anchor=(0, 0), alpha=a)


# ================================================================ 6. 小符号
def _cross_tex(px, k):
    def make():
        S = px * k
        m = S * 0.12
        sp = O.Sprite(S + 2 * m, S + 2 * m)
        c = S / 2 + m
        L, Wd = S * 0.50, S * 0.115
        for ang in (45, -45):
            bar = _rot(np.array([(c - L, c - Wd), (c + L, c - Wd), (c + L, c + Wd), (c - L, c + Wd)]), ang, (c, c))
            sp.poly(bar, BLACK, rough=S * 0.006, seed=171, grow=S * 0.045)
        for ang in (45, -45):
            bar = _rot(np.array([(c - L, c - Wd), (c + L, c - Wd), (c + L, c + Wd), (c - L, c + Wd)]), ang, (c, c))
            sp.poly(bar, WHITE, rough=S * 0.008, seed=172)
        return sp.rgba()
    return _cached(('cross', px, round(k, 3)), make)


CROSS_SIZES = dict(s=150, m=230, l=340)
"""扫码失败的「✕」三种大小（1080p 像素边长）：小号机器人 s、中号 m、大号砸下来 l。"""


def cross(cv, t, xy=None, pos=None, size='m', hold=14, seed=0):
    """扫码失败的白色大「✕」（白芯黑边）：t = 出现后第几帧，第 0 帧就冒出来（放大 1.5 倍）回弹，第 1–6 帧抖一下，
    停到 hold 帧，之后 3 帧缩小淡掉。size = 's' / 'm' / 'l' 或直接给像素。xy 画面比例，pos 世界点。"""
    if t < 0 or t > hold + 3:
        return
    p = _at(cv, pos, xy)
    if p is None:
        return
    px = CROSS_SIZES.get(size, size) if isinstance(size, str) else size
    img = _cross_tex(int(px), cv.k)
    sc = _keys(t, [(0, 1.5), (1, 0.88), (2, 1.07), (3, 0.97), (4, 1.0)]) * (1 - 0.4 * _c01((t - hold) / 3.0))
    al = 1 - _c01((t - hold) / 3.0)
    sh = O._shake(seed + 17, t, 12 * cv.k * (1 - (t - 1) / 6.0)) if 1 <= t <= 6 else (0, 0)
    O.put(cv, img, p[0] + sh[0], p[1] + sh[1], scale=sc, angle=(3 * np.sin(t * 2.1) if t < 7 else 0), alpha=al,
          glow=0.35 * al, glow_color=(1.0, 1.0, 1.0))


def _ring3d(cv, center, r, width_px, dashes=0, phase=0.0, dash_on=0.55, bias=0.06, n=96):
    """世界里一个水平的圆（z = center 的 z），按透视投到屏幕上，被挡在前面的东西挡住（按深度比）。
    dashes>0 画成虚线（dashes 段，每段亮 dash_on），phase 让虚线转起来。返回 (蒙版, 像素框) 或 None。"""
    c = np.asarray(center, np.float64)
    if len(c) == 2:
        c = np.array((c[0], c[1], 0.0))
    th = np.linspace(0, 2 * np.pi, n + 1) + phase
    pts = np.stack([c[0] + r * np.cos(th), c[1] + r * np.sin(th), np.full_like(th, c[2])], 1)
    xy, d = cv.project(pts)
    if (d <= 0.05).any() or np.abs(xy).max() > 6 * max(cv.W, cv.H):
        return None
    pad = int(width_px) + 4
    X0, Y0 = int(max(0, xy[:, 0].min() - pad)), int(max(0, xy[:, 1].min() - pad))
    X1, Y1 = int(min(cv.W, xy[:, 0].max() + pad + 1)), int(min(cv.H, xy[:, 1].max() + pad + 1))
    if X1 - X0 < 2 or Y1 - Y0 < 2:
        return None
    m = np.zeros((Y1 - Y0, X1 - X0), np.uint8)
    dep = np.full((Y1 - Y0, X1 - X0), 1e9, np.float32)
    lw = max(1, int(round(width_px)))
    for i in range(n):
        if dashes > 0 and ((i / n * dashes) % 1.0) > dash_on:
            continue
        a, b = xy[i] - (X0, Y0), xy[i + 1] - (X0, Y0)
        cv2.line(m, (int(a[0] * 16), int(a[1] * 16)), (int(b[0] * 16), int(b[1] * 16)), 255, lw, cv2.LINE_AA, 4)
        seg = np.full_like(dep, 1e9)
        cv2.line(seg, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), float((d[i] + d[i + 1]) / 2), lw + 3)
        np.minimum(dep, seg, out=dep)
    vis = (m.astype(np.float32) / 255.0) * (np.asarray(cv.z, np.float32)[Y0:Y1, X0:X1] > dep - bias)
    return vis, (X0, Y0, X1, Y1)


def waterline(cv, P, center, radius, t=0.0, width=4.0, ripple=True, period=1.1, power=1.0):
    """水线圈：东西和水面相交的地方一圈白色椭圆（世界里 z=0、半径 radius 米的圆，按透视投下来，后半圈被东西自己挡住），
    再加一圈往外扩、渐淡的涟漪（世界时间 t 秒，每 period 秒一圈）。给沉到只露眼睛、只剩天线、扎进水里用。
    width 是 1080p 像素线宽。画在白墨层（跟墨稿一起吃暗角）。P 不用（深度取 cv.z），留着和 day_ui.decal 一样的写法。"""
    k = cv.k
    c = np.asarray(center, np.float64)
    c = np.array((c[0], c[1], 0.0))
    got = _ring3d(cv, c, radius, width * k)
    if got is not None:
        m, (X0, Y0, X1, Y1) = got
        cv.ink_white[Y0:Y1, X0:X1] = np.maximum(cv.ink_white[Y0:Y1, X0:X1], m * min(power, 1.0))
    if ripple:
        e = (float(t) / period) % 1.0
        rr = radius * (1.15 + 1.4 * (1 - (1 - e) ** 2)) + 0.05
        al = (1 - e) ** 1.4 * power
        got = _ring3d(cv, c, rr, max(1.0, width * 0.7 * k * (1 - 0.5 * e)), dashes=7, phase=0.4, dash_on=0.8)
        if got is not None and al > 0.01:
            m, (X0, Y0, X1, Y1) = got
            cv.ink_white[Y0:Y1, X0:X1] = np.maximum(cv.ink_white[Y0:Y1, X0:X1], m * al)


def dash_ring(cv, center, t, dur=9, r0=1.6, r1=0.40, hold=12, width=5.0, dashes=24, spin=0.9):
    """从天上砸下来之前水面上的白色虚线圈：世界里 z=0 的圆，t = 出现后第几帧，dur 帧内由 r0 米缩到 r1 米（先快后慢），
    缩到之后停 hold 帧一闪一闪，然后不画。虚线慢慢转。被挡在前面的东西挡住。"""
    if t < 0 or t > dur + hold:
        return
    e = _c01(t / float(dur))
    r = r0 + (r1 - r0) * (1 - (1 - e) ** 2.2)
    al = 1.0 if t <= dur else (0.55 + 0.45 * ((int(t) // 2) % 2))
    got = _ring3d(cv, center, r, width * cv.k, dashes=dashes, phase=spin * t / 24.0 * 2 * np.pi / 4)
    if got is not None:
        m, (X0, Y0, X1, Y1) = got
        cv.ink_white[Y0:Y1, X0:X1] = np.maximum(cv.ink_white[Y0:Y1, X0:X1], m * al)


def _star_tex(px, k):
    def make():
        S = px * k
        m = S * 0.1
        sp = O.Sprite(S + 2 * m, S + 2 * m)
        c = S / 2 + m
        pts = []
        for i in range(16):
            a = np.radians(90 + i * 22.5)
            rr = S / 2 if i % 4 == 0 else (S * 0.13 if i % 2 else S * 0.09)
            pts.append((c + rr * np.cos(a), c - rr * np.sin(a)))
        sp.poly(pts, BLACK, grow=S * 0.04)
        sp.poly(pts, WHITE)
        return sp.rgba()
    return _cached(('star', px, round(k, 3)), make)


def twinkle(cv, t, xy=None, pos=None, size=90):
    """天上一个小「✦」闪一下（白芯细黑边，带白辉光）：t = 出现后第几帧，0–2 帧长大冲过头，2–7 帧边转边缩没。size 1080p 像素。"""
    if t < 0 or t > 7:
        return
    p = _at(cv, pos, xy)
    if p is None:
        return
    sc = _keys(t, [(0, 0.2), (1, 1.0), (2, 1.25), (3, 1.0), (5, 0.55), (7, 0.0)])
    if sc <= 0.02:
        return
    O.put(cv, _star_tex(int(size), cv.k), p[0], p[1], scale=sc, angle=-12 * t, glow=1.3, glow_color=(1.0, 1.0, 1.0))


def _z_tex(px, k):
    return _cached(('z', px, round(k, 3)), lambda: O.text('z', 'impact', px * k, fill=WHITE, stroke=5.5 * k,
                                                         stroke_color=BLACK, seed=181))


def zzz(cv, t, xy=None, pos=None, size=130, period=16, life=40, scatter_at=None, seed=0):
    """睡觉的「z」一个接一个往右上飘（边飘边变大、左右轻晃、最后淡掉）。t = 世界帧（连续走，镜头之间不跳），
    每 period 帧冒一个，每个活 life 帧；第 0 帧时已经在飘了（不从空开始）。xy 画面比例或 pos 世界点 = 冒出来的地方（头顶）。
    scatter_at：被震散的那一帧（同一套 t）：已有的 z 往四周崩开、打转，再用约 1 秒慢慢聚回原来的路线；震散后 20 帧内不冒新的。"""
    p = _at(cv, pos, xy)
    if p is None:
        return
    k = cv.k
    j1 = int(np.floor(t / period))
    for j in range(j1 - int(np.ceil(life / period)) - 1, j1 + 1):
        tj = j * period
        a = t - tj
        if a < 0 or a >= life:
            continue
        if scatter_at is not None and scatter_at <= tj < scatter_at + 20:
            continue
        rng = np.random.default_rng((seed * 1009 + j * 7919) & 0x7fffffff)
        big = 1.0 if j % 2 == 0 else 0.74
        g = size / 84.0                                    # 飘的距离跟着字号走，字大了不挤成一团
        dx = (a * 1.5 + 9 * np.sin(a * 0.22 + j)) * k * g
        dy = -a * 3.3 * k * g
        sc = (0.55 + 0.6 * (a / life)) * big
        ang = 12 + 10 * np.sin(a * 0.17 + j * 1.3)
        al = _c01(a / 4.0) * (1 - _c01((a - (life - 10)) / 10.0))
        if scatter_at is not None and tj < scatter_at <= t:
            u = t - scatter_at
            burst = (1 - np.exp(-u / 1.2)) * np.exp(-max(0.0, u - 3) / 9.0)
            ang0 = rng.uniform(-np.pi * 0.95, -np.pi * 0.05)
            dist = rng.uniform(130, 210) * k * g
            dx += np.cos(ang0) * dist * burst
            dy += np.sin(ang0) * dist * burst
            ang += rng.choice((-1, 1)) * 300 * burst
        O.put(cv, _z_tex(int(size), k), p[0] + dx, p[1] + dy, scale=sc, angle=ang, alpha=al)


# ================================================================ 7. 天上：太阳、月亮
def _sky_mask(kind, R, t, crescent, tb=None):
    s = int(np.ceil(R * 2.2)) * 2 + 3
    c = s / 2.0
    ss = 2
    m = np.zeros((s * ss, s * ss), np.uint8)
    S = lambda v: int(round(v * ss * 16))
    if kind == 'sun':
        cv2.circle(m, (S(c), S(c)), S(R), 255, -1, cv2.LINE_AA, 4)
        rng = np.random.default_rng(191 + (int(t) // 3 if tb is None else int(tb)))
        n = 12
        for i in range(n):
            a = 2 * np.pi * i / n + np.radians(4 * np.sin(t * 0.05)) + rng.uniform(-0.04, 0.04)
            r0, r1 = R * 1.30, R * (1.78 + 0.08 * ((i % 2) * 2 - 1))
            wd = R * 0.13
            d = np.array((np.cos(a), np.sin(a)))
            nn = np.array((-d[1], d[0]))
            p0, p1 = c + d * r0, c + d * r1
            poly = np.array([p0 + nn * wd, p1 + nn * wd * 0.45, p1 - nn * wd * 0.45, p0 - nn * wd])
            cv2.fillPoly(m, [np.round(poly * ss * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    else:
        a = np.radians(crescent)
        cv2.circle(m, (S(c), S(c)), S(R), 255, -1, cv2.LINE_AA, 4)
        off = np.array((np.cos(a), -np.sin(a))) * R * 0.46
        cv2.circle(m, (S(c + off[0]), S(c + off[1])), S(R * 0.94), 0, -1, cv2.LINE_AA, 4)
    m = cv2.resize(m.astype(np.float32) / 255.0, (s, s), interpolation=cv2.INTER_AREA)
    return m


HUD_KEEP_OUT = 12      # 天上的东西离任务栏至少留多少（1080p 像素）


def hud_box(cv=None, margin=0):
    """（12-02 加）任务栏停稳后占的地方：(x0, y0, x1, y1)。给了 cv 就是这块画布的像素，不给就是画面比例。
    margin = 往外再扩多少（1080p 像素）。1080p 下是 (56, 44, 770, 226)，画面比例 x 0.029–0.401、y 0.041–0.209。"""
    x0 = TB6['x'] - margin
    y0 = TB6['y'] - margin
    x1 = TB6['x'] + _tb6_w() + margin
    y1 = TB6['y'] + TB6['h'] + margin
    if cv is None:
        return x0 / 1920.0, y0 / 1080.0, x1 / 1920.0, y1 / 1080.0
    k = cv.k
    return x0 * k, y0 * k, x1 * k, y1 * k


def sky_xy(kind, xy, r=58):
    """（12-02 加）天上的圆实际画在哪（画面比例）：圆（太阳连刺线）碰到任务栏那块（外扩 12 像素）就往下推到刚好让开；
    没碰到就原样返回。sky(avoid_hud=True) 就是按这个画的；写镜头时想知道太阳最后落在哪可以先问它。"""
    ext = r * (1.86 if kind == 'sun' else 1.0) + 3             # 太阳的刺线伸到半径的 1.86 倍
    x0, y0, x1, y1 = hud_box(None, HUD_KEEP_OUT)
    cx, cy = xy[0] * 1920.0, xy[1] * 1080.0
    if cx + ext > x0 * 1920.0 and cx - ext < x1 * 1920.0 and cy - ext < y1 * 1080.0:
        cy = max(cy, y1 * 1080.0 + ext)
    return cx / 1920.0, cy / 1080.0


def sky(cv, kind, xy, r=58, t=0.0, occlude=True, glow=0.45, crescent=35.0, power=1.0, avoid_hud=True, tb=None):
    """天上远处的圆，平面画在屏幕坐标 xy（画面比例）上，r = 圆的半径（1080p 像素）。
    kind='sun'：白圆 + 一圈 12 道短刺线（每 3 帧微微抖一下）；kind='moon'：弯月（crescent = 缺口朝哪边，度，0 = 右，逆时针）。
    occlude=True 只画在天空像素上（地平线、东西都挡得住它）。画在白墨层，另往光层加一层白色柔光（glow）。
    avoid_hud=True（12-02 加，默认开）：太阳月亮任何时候都不进任务栏那块——圆（连刺线）碰到任务栏（外扩 12 像素）
    就往下推到刚好让开（见 sky_xy），比如第 2 段太阳往左上升，升到 y≈0.32 就停在任务栏下面；传 False 才照原位置画。
    场地自己的月亮请在公共件里关掉（Stage(moon=False)），天上只用这一个。t 是世界帧（太阳刺线跟着微微转）。
    tb（12-03 播放速度）：刺线抖的第几拍，给了就不用 int(t) // 3（1 分钟版给 C.cad_of(ctx, f, 3)）。"""
    k = cv.k
    R = r * k
    if avoid_hud:
        xy = sky_xy(kind, xy, r)
    cx, cy = xy[0] * cv.W, xy[1] * cv.H
    m = _sky_mask(kind, R, t, crescent, tb)
    s = m.shape[0]
    x0, y0 = int(round(cx - s / 2)), int(round(cy - s / 2))
    X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(cv.W, x0 + s), min(cv.H, y0 + s)
    if X1 - X0 < 2 or Y1 - Y0 < 2:
        return
    mm = m[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
    if occlude:
        bg = (np.asarray(cv.id)[Y0:Y1, X0:X1] == 0) & (np.asarray(cv.z)[Y0:Y1, X0:X1] > 9e3)
        mm = mm * bg
    cv.ink_white[Y0:Y1, X0:X1] = np.maximum(cv.ink_white[Y0:Y1, X0:X1], mm * min(power, 1.0))
    if glow > 0:
        G0 = int(np.ceil(R * 1.6))
        gx0, gy0, gx1, gy1 = max(0, x0 - G0), max(0, y0 - G0), min(cv.W, x0 + s + G0), min(cv.H, y0 + s + G0)
        if gx1 - gx0 > 2 and gy1 - gy0 > 2:
            big = np.zeros((gy1 - gy0, gx1 - gx0), np.float32)
            big[Y0 - gy0:Y1 - gy0, X0 - gx0:X1 - gx0] = mm
            gl = cv2.GaussianBlur(big, (0, 0), max(1.0, R * 0.45))
            if occlude:
                gl *= (np.asarray(cv.id)[gy0:gy1, gx0:gx1] == 0)
            cv.light[gy0:gy1, gx0:gx1] += gl[..., None] * np.float32(glow)


# ================================================================ 8. 大号怒筋
def anger_big(cv, pos3d, t, span=0.22, min_px=90, glow=1.2, tc=None):
    """太阳穴上的大号橙色怒筋（四道往里弯的短弧，黑边加粗）：span = 整个怒筋多宽（米，默认 0.22 ≈ 头宽 0.48 的一半弱，
    面积约头正面的 1/5），min_px = 屏幕上至少多宽（1080p 像素，全景里也看得见；12-02 默认 82 → 90，合「至少画面高的 1/12」）。
    t = 出现后第几帧：前 4 帧放大回弹冒出来，
    之后每两帧一跳。day_ui.anger 只有 1.6 像素的细黑边、线宽跟着半径走，放大后边太细，所以这里另写一份，形状和它一样。
    tc（12-03 播放速度）：出现后第几个成片帧，给了「每两帧一跳」就按它数（改速度以后 t 是小数故事帧，按 t 数会不匀）。"""
    if t < 0:
        return
    p, d = cv.project([pos3d])
    if d[0] <= 0.05:
        return
    cx, cy = p[0]
    k = cv.k
    R = max(span / 2 * cv.px_per_m(d[0]), min_px / 2 * k)
    ti = int(t) if tc is None else int(tc)
    s = _eob(t / 4.0, 3.0) if t < 4 else (1.0 + 0.13 * ((ti // 2) % 2))
    R = R * s
    rng = np.random.default_rng(3100 + ti // 2)
    polys = []
    for q in range(4):
        th = np.radians(45 + 90 * q + rng.uniform(-6, 6))
        sp_ = np.radians(31 + rng.uniform(-3, 3))
        p0 = np.array((np.cos(th - sp_), -np.sin(th - sp_))) * R
        p2 = np.array((np.cos(th + sp_), -np.sin(th + sp_))) * R
        c = np.array((np.cos(th), -np.sin(th))) * R * rng.uniform(0.36, 0.46)
        u = np.linspace(0, 1, 11)[:, None]
        pts = (1 - u) ** 2 * p0 + 2 * u * (1 - u) * c + u ** 2 * p2 + (cx, cy)
        polys.append((pts, D._taper(len(pts), R * 0.34, 0.45)))
    D._strokes(cv, polys, core=ACC, edge=BLACK, ow=max(2.0, R * 0.075) + 0.6, glow=glow)
