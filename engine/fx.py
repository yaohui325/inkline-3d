"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

特效：全程序化，不用任何素材，也不做流体模拟（照参考片的做法）。

一次爆炸 = 同一套零件：一道白闪 + 一大两小三团火球 + 八十六条火花（56 + 30）+ 十团黑烟 + 九块残骸。
连环爆 = 同一次爆炸写在一个循环里，每一次晚 1.7 帧、往后挪 9.2 米。

  三维（进 Blender、和人物一样送去上墨）
    黑烟：疙瘩球捏成的团，从小涨大、上升、最后缩没
    残骸：盒子、楔子，走抛物线（重力是真实的 2.9 倍）、自转、落地弹一下、停住、再缩没
    爆炸点光：照亮黑烟、残骸和周围的东西（可关）
  二维，画到光层 'light'（合成时自动出辉光）
    火球（圆盘先猛涨，再从边缘烧穿；中心白热、外圈强调色、边缘破碎；贴地的下半团往两边铺开，
    和地面的交界是碎的，不是一刀切）、白闪、火花、斩击弧光、武器拖尾、地面冲击环、升级光柱、聚气
  二维，画到墨稿 'ink_white' / 'ink_black'
    漫画速度线（平行 / 放射集中线，一拍二地抖）、冲击集中线
  合成参数 cfg(f)：整屏白闪 flash、黑白反转的冲击帧 invert；相机抖动 shake(f)
  公用：toss_plan / toss_at / toss_xf —— 抛物线 + 落地弹一下 + 停住（Boss 碎块也能用）

用法（镜头脚本里）
  fx = FXSet(seed=7)                                      # 一个场景包里放两套时给不同的 name
  fx.chain_blast(30, start=(4, 0, 0))                     # build() 里加事件
  fx.add_to(pk)                                           # 登记三维物体（黑烟、残骸、爆炸点光）
  for f in range(F):
      fx.place(pk, f)                                     # 每帧摆位置
      sh = fx.shake(f); pk.cam(f, G.look_at(eye + sh, target + sh), lens)
  pk.extra['fx'] = fx.dump()
  # draw(ctx, f, P, cv) 里：
  fx = FXSet.load(ctx.extra['fx']); fx.draw(cv, f); return fx.cfg(f)

所有东西只由事件参数和种子决定（同一帧出两次一模一样），draw 不依赖 build 时的内存状态。
时间单位是帧（可以是小数），长度单位是米，世界 Z 朝上。
"""
import numpy as np
import cv2
import geom as G
import ids
from comp import ACCENT
from brand import HOT

FPS = 24
GRAV = 9.81 * 2.9 / FPS ** 2          # 0.0494 米/帧²：真实重力的 2.9 倍，残骸和火花才能很快落回地面
BLAST_R = 4.2                         # scale=1 时大火球的半径（米）

# ---------------------------------------------------------------- 上墨样式（编号 20–29 是特效段）
SMOKE_FILL = 'smoke'                  # 上墨模块的烟团专用画法（整团涂黑 + 白色粗轮廓 + 受光一侧几段白弧线）；改回 'black' 也能用
SMOKE_OUTLINE = 1.5
# crease=0：不画子球之间的转折线（不然一团烟像一串葡萄）。'smoke' 的体积白弧线只在受光超过 t_mid 处出；
# 默认 0.30 时连太阳照到的一面都画满一圈圈弧线 → 门槛抬到 1.2（太阳够不着，只有贴着火、被爆炸点光照亮的那一侧出几笔），
# 参考片的烟基本是实心黑团 + 一圈白边。借用 'black' 时再把亮部门槛抬到够不着，不出白排线
_SMOKE_EXTRA = dict(crease=0.0, t_lit=1.6, t_mid=1.2) if SMOKE_FILL != 'black' else dict(crease=0.0, hatch=60, t_lit=5.0)
ID_SMOKE, ID_WRECK, ID_WRECK_DARK = 20, 21, 22
STYLES = {
    ID_SMOKE: dict(name='黑烟', fill=SMOKE_FILL, outline=SMOKE_OUTLINE, **_SMOKE_EXTRA),
    ID_WRECK: dict(name='残骸', fill='tone', outline=1.3, crease=1.0, hatch=24, t_lit=0.5, t_mid=0.26, t_dark=0.1),
    ID_WRECK_DARK: dict(name='残骸·暗', fill='black', outline=1.3, crease=1.0, hatch=70),
}

# ---------------------------------------------------------------- 光的颜色（只有一种强调色：柿子橙）
# 光层叠回画面用的是屏幕混合，越亮越往黄里推；所以光层里的火色取柿子橙的 1.65 次方（更深一点），
# 叠到画面上、出完辉光，正好落回柿子橙（实测：功率 0.7 时出 (224,102,16)，柿子橙是 (255,107,20)）。
WHITE = (1.0, 1.0, 1.0)
# HOT 由品牌色提供；默认保持原来的白热颜色。
FIRE = tuple(float(c) ** 1.65 for c in ACCENT)   # 火、弧光外沿、光柱外圈

NPUFF = 4                             # 烟团网格有几种（成批共用）
TRAIL = 2.2                           # 火花拖影长度（帧）
FB_EXT = 3.0                          # 火球的绘制框是 ±FB_EXT 倍半径；火舌最高约 2.7 倍，2.82 倍以外强制为 0


# ================================================================ 小工具

def _c01(x):
    return np.clip(x, 0.0, 1.0)


def _js(v):
    """转成能进 JSON 的东西。"""
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, (np.floating, np.integer)):
        return v.item()
    if isinstance(v, (list, tuple)):
        return [_js(x) for x in v]
    if isinstance(v, dict):
        return {k: _js(x) for k, x in v.items()}
    return v


def _v3(p):
    return np.asarray(p, np.float64).reshape(3)


# ---- 噪声：按坐标哈希的值噪声，和分辨率无关，种子固定就永远一样
_K1 = np.uint64(0x9E3779B97F4A7C15)
_K2 = np.uint64(0xC2B2AE3D27D4EB4F)
_MASK64 = (1 << 64) - 1


def _hash(ix, iy, seed):
    sv = np.uint64((int(seed) * 0x165667B19E3779F9 + 0x27D4EB2F165667C5) & _MASK64)
    h = ix.astype(np.uint64) * _K1 + iy.astype(np.uint64) * _K2 + sv
    h ^= h >> np.uint64(29)
    h *= _K2
    h ^= h >> np.uint64(32)
    h *= _K1
    h ^= h >> np.uint64(29)
    return (h >> np.uint64(40)).astype(np.float32) * np.float32(1.0 / (1 << 24))


def _vnoise(x, y, seed):
    xf, yf = np.floor(x), np.floor(y)
    ix, iy = xf.astype(np.int64), yf.astype(np.int64)
    tx, ty = (x - xf).astype(np.float32), (y - yf).astype(np.float32)
    tx = tx * tx * (3 - 2 * tx)
    ty = ty * ty * (3 - 2 * ty)
    a = _hash(ix, iy, seed)
    b = _hash(ix + 1, iy, seed)
    c = _hash(ix, iy + 1, seed)
    d = _hash(ix + 1, iy + 1, seed)
    return a + (b - a) * tx + (c - a) * ty + (a - b - c + d) * tx * ty


def _fbmz(x, y, seed, octaves=4):
    """分形噪声，归一到大约均值 0、标准差 1。"""
    x = np.asarray(x, np.float64)
    y = np.asarray(y, np.float64)
    s, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        s = s + amp * _vnoise(x, y, int(seed) * 31 + 1013 * o)
        tot += amp * amp
        amp *= 0.5
        x = x * 2.07 + 17.3
        y = y * 2.07 - 9.1
    norm = 0.205 * np.sqrt(tot)                     # 单层值噪声标准差约 0.205
    return ((s - 0.5 * sum(0.5 ** o for o in range(octaves))) / norm).astype(np.float32)


def _vnoise_grid(xs, ys, seed):
    """规则网格上的值噪声：xs 是每一列的坐标、ys 是每一行的坐标（都是一维）。
    结果和 _vnoise(X, Y) 逐元素完全相同，但哈希只在用到的格点上算一次，大图快好几倍。"""
    xf, yf = np.floor(xs), np.floor(ys)
    ix, iy = xf.astype(np.int64), yf.astype(np.int64)
    tx, ty = (xs - xf).astype(np.float32), (ys - yf).astype(np.float32)
    tx = (tx * tx * (3 - 2 * tx))[None, :]
    ty = (ty * ty * (3 - 2 * ty))[:, None]
    ix0, iy0 = int(ix.min()), int(iy.min())
    Hg = _hash(np.arange(ix0, int(ix.max()) + 2)[None, :], np.arange(iy0, int(iy.max()) + 2)[:, None], seed)
    cx, cy = ix - ix0, iy - iy0
    r0, r1 = Hg[cy], Hg[cy + 1]
    a, b, c, d = r0[:, cx], r0[:, cx + 1], r1[:, cx], r1[:, cx + 1]
    return a + (b - a) * tx + (c - a) * ty + (a - b - c + d) * tx * ty


def _fbm_grid(xs, ys, seed, octaves=4):
    """_fbmz 的规则网格版：返回 (len(ys), len(xs))，数值和 _fbmz(网格) 一样。"""
    x = np.asarray(xs, np.float64)
    y = np.asarray(ys, np.float64)
    s, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        s = s + amp * _vnoise_grid(x, y, int(seed) * 31 + 1013 * o)
        tot += amp * amp
        amp *= 0.5
        x = x * 2.07 + 17.3
        y = y * 2.07 - 9.1
    norm = 0.205 * np.sqrt(tot)
    return ((s - 0.5 * sum(0.5 ** o for o in range(octaves))) / norm).astype(np.float32)


def _ring_noise(ang, freq, ox, oy, seed, octaves=2, n=1440):
    """绕一圈的噪声（只和角度有关）：在一圈 n 个角度上算好，再按每个像素的角度插值。"""
    th = np.linspace(-np.pi, np.pi, n + 1)
    v = _fbmz(np.cos(th) * freq + ox, np.sin(th) * freq + oy, seed, octaves)
    return np.interp(ang.ravel(), th, v).reshape(ang.shape).astype(np.float32)


# ---- 四元数（残骸的翻滚和落地摆正），(w, x, y, z)
def _qaxis(axis, ang):
    ax = G.norm(np.asarray(axis, np.float64))
    return np.concatenate([[np.cos(ang / 2)], ax * np.sin(ang / 2)])


def _qmul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def _slerp(a, b, t):
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + (b - a) * t
        return q / np.linalg.norm(q)
    th = np.arccos(d)
    return (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.sin(th)


def _qmat4(q):
    w, x, y, z = q
    m = np.eye(4)
    m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                 [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                 [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return m


def quat(axis=(0, 0, 1), deg=0.0):
    """绕 axis 转 deg 度的四元数 (w, x, y, z)，给 toss_xf 的 q0 / qf 用。"""
    return _qaxis(axis, np.radians(deg))


# ================================================================ 公用：抛物线 + 落地弹一下 + 停住

def toss_plan(p0, v, ground=0.0, hr=0.0, grav=GRAV, bounce=0.32, slide=0.45):
    """一块东西从 p0 以初速 v（米/帧）抛出去：抛物线落地 → 弹一下 → 停住。只算一次，每帧用 toss_at / toss_xf 取。
    hr：物体中心离它底面多高（落地时中心停在 ground + hr）。bounce：落地后竖直速度留几成；slide：水平速度留几成。
    返回 dict：t1 落地用了几帧，t2 弹那一下用了几帧，p2 最后停在哪（t1 + t2 帧后停住）。"""
    p0, v = _v3(p0), _v3(v)
    g = float(grav)
    rz = float(ground) + float(hr)
    dz = max(p0[2] - rz, 0.0)
    t1 = (v[2] + np.sqrt(v[2] * v[2] + 2 * g * dz)) / g
    p1 = p0 + v * t1
    p1[2] = rz
    vz_hit = v[2] - g * t1
    v2 = np.array([v[0] * slide, v[1] * slide, -vz_hit * bounce])
    t2 = 2 * v2[2] / g
    p2 = p1 + v2 * t2
    p2[2] = rz
    return dict(p0=p0, v=v, g=g, t1=float(t1), p1=p1, v2=v2, t2=float(t2), p2=p2)


def toss_at(plan, a):
    """起飞后第 a 帧（可以是小数）：返回 (位置, 阶段, 这一段过了几帧)。阶段 0 = 在飞，1 = 弹起来那一下，2 = 停住。"""
    a = max(float(a), 0.0)
    g, t1, t2 = plan['g'], plan['t1'], plan['t2']
    if a < t1:
        pos = plan['p0'] + plan['v'] * a
        pos[2] -= 0.5 * g * a * a
        return pos, 0, a
    if a < t1 + t2:
        tau = a - t1
        pos = plan['p1'] + plan['v2'] * tau
        pos[2] -= 0.5 * g * tau * tau
        return pos, 1, tau
    return plan['p2'].copy(), 2, a - t1 - t2


def toss_xf(plan, a, axis=(1, 0, 0), spin=0.3, q0=None, qf=None):
    """第 a 帧的 4×4 矩阵（位置 + 朝向，不含缩放）：飞的时候绕 axis 每帧转 spin 弧度；弹那一下转慢、
    慢慢摆到 qf（落地后的朝向，默认 = 不转）；停住后就是 qf。q0 是起飞时的朝向。四元数用 quat() 造。"""
    q0 = np.array([1.0, 0, 0, 0]) if q0 is None else np.asarray(q0, np.float64)
    qf = np.array([1.0, 0, 0, 0]) if qf is None else np.asarray(qf, np.float64)
    pos, ph, tau = toss_at(plan, a)
    if ph == 0:
        q = _qmul(_qaxis(axis, spin * tau), q0)
    elif ph == 1:
        qt = _qmul(_qaxis(axis, spin * (plan['t1'] + 0.4 * tau)), q0)
        q = _slerp(qt, qf, float(G.smooth(tau / max(plan['t2'], 1e-3))))
    else:
        q = qf
    return G.T(pos) @ _qmat4(q)


# ================================================================ 画法：在一块裁剪图上画，再落到画布的某一层

def _bbox(cv, pts, pad=2):
    pts = np.asarray(pts, np.float64).reshape(-1, 2)
    x0 = int(np.floor(pts[:, 0].min() - pad))
    x1 = int(np.ceil(pts[:, 0].max() + pad))
    y0 = int(np.floor(pts[:, 1].min() - pad))
    y1 = int(np.ceil(pts[:, 1].max() + pad))
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, cv.W), min(y1, cv.H)
    if x1 - x0 < 1 or y1 - y0 < 1:
        return None
    return x0, y0, x1, y1


def _put(cv, box, m, layer='light', color=None, power=1.0):
    """把裁剪块 m（0..1）落到画布的某一层。"""
    if box is None or power <= 0:
        return
    x0, y0, x1, y1 = box
    m = m.astype(np.float32)
    if layer == 'light':
        c = cv.accent if color is None else np.asarray(color, np.float32)
        cv.light[y0:y1, x0:x1] += m[:, :, None] * (c * np.float32(power))
    elif layer in ('ink_white', 'ink_black'):
        sl = getattr(cv, layer)[y0:y1, x0:x1]
        mm = np.clip(m * power, 0, 1)
        np.maximum(sl, mm, out=sl)
        if layer == 'ink_white':                     # 后画的白线压在前面涂的黑上（比如火身盖掉墨稿之后再画的速度线）
            cv.ink_black[y0:y1, x0:x1] *= 1 - mm
    elif layer == 'ui':
        full = np.zeros((cv.H, cv.W), np.float32)
        full[y0:y1, x0:x1] = m
        cv._put(full, 'ui', color, power)
    else:
        raise ValueError(layer)


def _raster(cv, polys, vals, depth=None, bias=0.08, pad=2):
    """一批像素空间的凸多边形（每个 K 个点，(Q,K,2)）画到一块裁剪图上。
    超采样画、按场景深度逐像素挡掉、再缩回：边缘自带抗锯齿，相邻多边形之间没有接缝。
    vals 每个多边形的强度；depth 每个多边形的深度（米，None = 不做遮挡）。返回 (box, m) 或 None。"""
    P = np.asarray(polys, np.float64)
    if P.ndim != 3 or len(P) == 0:
        return None
    Q = len(P)
    vals = np.broadcast_to(np.asarray(vals, np.float64), (Q,))
    ok = np.isfinite(P).all(axis=(1, 2)) & (vals > 1e-4)
    ok &= (np.abs(P[:, :, 0]) < 8 * cv.W).all(1) & (np.abs(P[:, :, 1]) < 8 * cv.H).all(1)
    if depth is not None:
        depth = np.broadcast_to(np.asarray(depth, np.float64), (Q,))
        ok &= np.isfinite(depth) & (depth > 0.05)
    if not ok.any():
        return None
    P, vals = P[ok], vals[ok]
    if depth is not None:
        depth = depth[ok]
    box = _bbox(cv, P, pad)
    if box is None:
        return None
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    ss = 3 if w * h <= 300000 else 2
    hv = np.zeros((h * ss, w * ss), np.float32)
    hd = np.full((h * ss, w * ss), -1e9, np.float32) if depth is not None else None
    pts = np.round(((P - (x0, y0)) * ss - 0.5) * 16).astype(np.int32)   # 像素 i 的中心在 i+0.5（和 Blender 一致）
    for q in range(len(P)):
        cv2.fillPoly(hv, [pts[q]], float(vals[q]), cv2.LINE_8, 4)
        if hd is not None:
            cv2.fillPoly(hd, [pts[q]], float(depth[q]), cv2.LINE_8, 4)
    if hd is not None:
        zh = cv2.resize(cv.z[y0:y1, x0:x1], (w * ss, h * ss), interpolation=cv2.INTER_NEAREST)
        hv *= (zh > hd - bias)
    return box, cv2.resize(hv, (w, h), interpolation=cv2.INTER_AREA)


def _streak_polys(hxy, txy, w):
    """一头粗一头尖的短线：头 hxy、尾 txy（像素），头宽 w（像素）。返回 (N,4,2)。"""
    dv = hxy - txy
    L = np.linalg.norm(dv, axis=1)
    small = L < 0.35
    dn = dv / np.maximum(L, 1e-6)[:, None]
    dn[small] = (1.0, 0.0)
    pp = np.stack([-dn[:, 1], dn[:, 0]], 1)
    hw = (np.asarray(w, np.float64) / 2)[:, None]
    tail = np.where(small[:, None], hxy - dn * hw * 1.5, txy)
    return np.stack([tail, hxy + pp * hw, hxy + dn * hw * 0.8, hxy - pp * hw], 1)


def _streaks(cv, H3, T3, wpx, vals, layer='light', color=WHITE, power=1.0, bias=0.1):
    """三维里的一批短线（头 H3、尾 T3），按深度遮挡画。"""
    if len(H3) == 0:
        return
    hxy, hd = cv.project(H3)
    txy, td = cv.project(T3)
    ok = (hd > 0.1) & (td > 0.1)
    if not ok.any():
        return
    polys = _streak_polys(hxy[ok], txy[ok], np.asarray(wpx, np.float64)[ok])
    r = _raster(cv, polys, np.asarray(vals, np.float64)[ok], ((hd + td) / 2)[ok], bias)
    if r:
        _put(cv, r[0], r[1], layer, color, power)


def _disc(cv, c, radius, layer='light', color=WHITE, power=1.0, soft=0.0, occlude=True, bias=None, floor_ok=False):
    """面向镜头的圆（裁剪块版，比 Canvas.disc3d 省内存）。soft>0 边缘虚化。
    floor_ok=True：地面像素不挡它（贴地的光晕不会被地面切出一道直边）。"""
    if power <= 0:
        return
    xy, d = cv.project(_v3(c)[None])
    d = float(d[0])
    if d < 0.1:
        return
    r = radius * cv.px_per_m(d)
    if r < 0.4 or r > 6 * cv.W:
        return
    x, y = xy[0]
    box = _bbox(cv, [[x - r, y - r], [x + r, y + r]], 2)
    if box is None:
        return
    x0, y0, x1, y1 = box
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + 0.5
    rr = np.hypot(xx - x, yy - y) / r
    if soft > 0:
        m = G.smooth((1 - rr) / soft)
    else:
        m = np.clip((1 - rr) * r + 0.5, 0, 1)
    if occlude:
        b = 0.05 + radius if bias is None else bias
        ok = cv.z[y0:y1, x0:x1] > d - b
        if floor_ok:
            ok |= cv.id[y0:y1, x0:x1] == ids.FLOOR
        m = m * ok
    _put(cv, box, m, layer, color, power)


def _ring_draw(cv, c, R, wid, color, power, z=0.02, white=0.0, seg=96):
    """地面上的一个圆环（世界里 z 高度的水平环），带遮挡。white>0 再在外沿压一道白线。"""
    if R <= 0 or wid <= 0 or power <= 0:
        return
    c = _v3(c)
    th = np.linspace(0, 2 * np.pi, seg + 1)
    cs = np.stack([np.cos(th), np.sin(th), np.zeros_like(th)], 1)

    def band(ro, ri, col, pw):
        O = c + cs * ro + (0, 0, z)
        I = c + cs * max(ri, 0.0) + (0, 0, z)
        oxy, od = cv.project(O)
        ixy, idd = cv.project(I)
        polys = np.stack([oxy[:-1], oxy[1:], ixy[1:], ixy[:-1]], 1)
        dep = (od[:-1] + od[1:] + idd[1:] + idd[:-1]) / 4
        dmin = np.minimum(np.minimum(od[:-1], od[1:]), np.minimum(idd[:-1], idd[1:]))
        dep = np.where(dmin > 0.1, dep, -1)
        r = _raster(cv, polys, 1.0, dep, 0.15)
        if r:
            _put(cv, r[0], r[1], 'light', col, pw)

    band(R + wid / 2, R - wid / 2, color, power)
    if white > 0:
        band(R + wid / 2, R + wid * 0.1, WHITE, white)


def _sdist(F, st):
    """粗网格上的场 F（>0 = 里面）→ 到边界的有符号距离，单位是细网格像素（粗网格一格 = st 个像素）。"""
    gy, gx = np.gradient(F)
    return F / np.maximum(np.hypot(gx, gy), 1e-5) * np.float32(st)


# ================================================================ 网格（成批共用）

def _puff_mesh(k):
    """一团烟：一个大疙瘩球 + 四到六个小疙瘩球捏在一起，整体半径约 1（外轮廓是一圈扇贝边）。"""
    rng = np.random.default_rng(1000 + k)
    parts = [G.icosphere_lumpy(0.62, seed=k * 10, amp=0.16, seg=16, rings=9)]
    for i in range(int(rng.integers(4, 7))):
        d = G.norm(rng.normal(size=3) * (1, 1, 0.6) + (0, 0, 0.15))
        r = rng.uniform(0.30, 0.50)
        parts.append(G.moved(G.icosphere_lumpy(r, seed=k * 10 + i + 1, amp=0.18, seg=12, rings=7),
                             G.T(d * rng.uniform(0.45, 0.68))))
    return G.merge(*parts)


def _wedge_mesh():
    """楔子：直角三角形截面的柱，包围盒是 [-0.5, 0.5]³，平放时底面朝下。"""
    m = G.prism([(-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5)], -0.5, 0.5)
    return G.moved(m, G.R('X', 90))


# ================================================================ 特效集

class FXSet:
    def __init__(self, seed=0, name='fx', reflect=0.0):
        """name：三维物体名字的前缀（同一个场景包里放两套特效时各起一个，比如 'fx'、'fx_boss'）。
        reflect：火球在水面上的倒影有多亮（0 = 不画；水面场景建议 0.5，地面网格场景用 0）。"""
        self.seed = int(seed)
        self.name = str(name)
        self.reflect = float(reflect)
        self.ev = []
        self._cache = {}
        self._light = None
        # （12-03 播放速度）k = 一个场景包帧走多少「故事帧」（1 分钟版成片 8/7 倍速时 k = 8/7；默认 1 = 和以前一模一样）。
        # k ≠ 1 时：登记事件给的帧号、place / draw / cfg / shake 给的 f 都是场景包帧；事件起点往后对齐到最近的场景包帧
        # （冲击帧、白闪的第 0 帧一定画到），寿命、衰减这些时长一律按故事帧。内部时间 = 场景包帧 × k。
        self.k = 1.0

    # ------------------------------------------------------------ 存取
    def dump(self):
        """能进 JSON 的数据：pk.extra['fx'] = fx.dump()。"""
        d = dict(seed=self.seed, name=self.name, reflect=self.reflect, ev=_js(self.ev))
        if self.k != 1.0:
            d['k'] = self.k
        return d

    @staticmethod
    def load(d):
        fx = FXSet(d.get('seed', 0), d.get('name', 'fx'), d.get('reflect', 0.0))
        fx.ev = [dict(e) for e in d.get('ev', [])]
        fx.k = float(d.get('k', 1.0))
        return fx

    _TKEYS = ('t', 't0', 't1', 'f0')

    def _kf(self, f):
        """场景包帧 → 内部时间（故事帧刻度）。"""
        return f if self.k == 1.0 else f * self.k

    def _add(self, k, **kw):
        if self.k != 1.0:                   # 起点对齐到它以后最近的场景包帧（同一事件的几个时间一起挪），再换成故事帧刻度
            k0 = next((key for key in self._TKEYS if key in kw), None)
            if k0 is not None:
                t = float(kw[k0])
                sh = float(np.ceil(t - 1e-6)) - t
                for key in self._TKEYS:
                    if key in kw:
                        kw[key] = (float(kw[key]) + sh) * self.k
        e = dict(k=k, sd=int((self.seed * 1000003 + len(self.ev) * 7919 + 17) % 2147483647))
        e.update({key: _js(v) for key, v in kw.items()})
        self.ev.append(e)
        return len(self.ev) - 1

    def _u(self):
        """一个故事帧 = 多少场景包帧（组合特效里各零件之间错开的帧数用它换算）。"""
        return 1.0 / self.k

    def _rng(self, *salt):
        return np.random.default_rng([self.seed & 0x7FFFFFFF, len(self.ev)] + list(salt))

    # ------------------------------------------------------------ 零件（单个事件）
    def flare(self, t, pos, size=1.0, life=3.0, flash=0.0, power=1.0):
        """一道白闪：爆点一团强光 + 十字星芒；flash>0 时整屏也白一下。"""
        return self._add('flare', t=float(t), pos=_v3(pos), size=float(size), life=float(life),
                         flash=float(flash), power=float(power))

    def fireball(self, t, pos, radius, attack=3.0, life=24.0, burn=(0.28, 1.0), r0=0.25, grow=3.0,
                 rise=0.0, power=1.0, ground=None):
        """火球：球体先猛地涨大（attack 帧内从 r0 倍涨到满），再从边缘烧穿（寿命比例 burn[0]→burn[1]）。
        中心白热，外圈强调色，边缘破碎不规则，顶上带尖火舌，后段里面烧出大洞和小黑点。rise：每帧往上飘多少米。
        ground：地面高度（米）。给了的话，贴地的下半团往两边铺开，和地面交界是碎的；不给就只按深度图遮挡。"""
        return self._add('fireball', t=float(t), pos=_v3(pos), radius=float(radius), attack=float(attack),
                         life=float(life), burn=[float(burn[0]), float(burn[1])], r0=float(r0), grow=float(grow),
                         rise=float(rise), power=float(power), ground=None if ground is None else float(ground))

    def sparks(self, t, pos, dir=(0, 0, 1), spread=120.0, n=56, speed=(0.3, 1.2), life=10.0, width=2.8,
               drag=0.08, grav=GRAV, power=1.0):
        """火花：三维弹道粒子（带空气阻力和重力），投到画面上画成一头粗一头尖的短线。
        dir 喷射方向，spread 喷射锥的全角（度），speed 初速范围（米/帧），width 头宽（像素，按 1080p）。"""
        return self._add('sparks', t=float(t), pos=_v3(pos), dir=_v3(dir), spread=float(spread), n=int(n),
                         speed=[float(speed[0]), float(speed[1])], life=float(life), width=float(width),
                         drag=float(drag), grav=float(grav), power=float(power))

    def smoke(self, t, pos, radius, n=10, size=1.0, rise=1.0, linger=10.0, ground=0.0, low=0):
        """黑烟（三维，进上墨）：n 团疙瘩球捏的烟，围着 pos 在半径 radius 里冒出来，停 linger 帧左右后缩没。
        其中 low 团贴着地面、围着火脚一圈冒（挡住火和地面的交界，参考片里火脚也压着黑烟）。"""
        return self._add('smoke', t=float(t), pos=_v3(pos), radius=float(radius), n=int(n), size=float(size),
                         rise=float(rise), linger=float(linger), ground=float(ground), low=int(low))

    def debris(self, t, pos, radius, n=9, size=1.0, speed=1.0, rest=10.0, ground=0.0):
        """残骸（三维，进上墨）：盒子和楔子，抛物线飞出、自转、落地弹一下停住，停 rest 帧后缩没。
        speed 调初速（同时决定飞多高、多久落地：落地 + 弹一下的总帧数大约和 speed 成正比）。"""
        return self._add('debris', t=float(t), pos=_v3(pos), radius=float(radius), n=int(n), size=float(size),
                         speed=float(speed), rest=float(rest), ground=float(ground))

    def ring(self, t, pos, r0=0.3, r1=4.0, life=10.0, width=0.35, power=1.2, white=0.8, color=None):
        """地面冲击环：从 r0 扩到 r1，越扩越细、越淡。pos 的 z 就是地面高度。"""
        return self._add('ring', t=float(t), pos=_v3(pos), r0=float(r0), r1=float(r1), life=float(life),
                         width=float(width), power=float(power), white=float(white),
                         color=_js(FIRE if color is None else color))

    def slash(self, t, center, axis, start, radius=2.0, arc=150.0, width=0.45, sweep=3.0, fade=5.0, ghosts=2,
              power=1.0):
        """斩击弧光：世界里一道圆弧（圆心 center，弧面法线 axis，从 start 方向开始转 arc 度，右手定则）。
        月牙形，中间粗两头尖，白芯加强调色外沿；sweep 帧内沿弧线扫过，再 fade 帧淡出，ghosts 道残影。"""
        return self._add('slash', t=float(t), center=_v3(center), axis=_v3(axis), start=_v3(start),
                         radius=float(radius), arc=float(arc), width=float(width), sweep=float(sweep),
                         fade=float(fade), ghosts=int(ghosts), power=float(power))

    def trail(self, f0, tips, roots, length=6.0, width=1.0, power=1.0):
        """武器拖尾：tips / roots 是从第 f0 帧起每帧的刀尖、刀根世界坐标，画成渐隐的月牙带子。
        width：带子占刀身的比例（1 = 刀根到刀尖整段）。刀尖一侧白芯，往刀根是越来越淡的强调色，尾巴收窄。"""
        tips = np.asarray(tips, np.float64).reshape(-1, 3)
        roots = np.asarray(roots, np.float64).reshape(-1, 3)
        assert len(tips) == len(roots)
        return self._add('trail', f0=float(f0), tips=tips, roots=roots, length=float(length), width=float(width),
                         power=float(power))

    def pillar(self, t, pos, radius=0.8, height=40.0, life=30.0, dots=40, power=1.0):
        """升级光柱：从地面冲天，带上升的光点和地面光环（一圈常亮 + 一圈圈往外扩）。"""
        return self._add('pillar', t=float(t), pos=_v3(pos), radius=float(radius), height=float(height),
                         life=float(life), dots=int(dots), power=float(power))

    def charge(self, t, pos, radius=3.0, dur=12.0, n=44, width=1.0, power=1.0):
        """聚气：一堆光点拖着能量线，绕着往 pos 吸，中心的光球越聚越亮。dur 帧后吸完。
        width：能量线粗细（1 = 约 4 厘米粗，随远近缩放，最细不少于 1 像素）。"""
        return self._add('charge', t=float(t), pos=_v3(pos), radius=float(radius), dur=float(dur), n=int(n),
                         width=float(width), power=float(power))

    def lines(self, t0, t1, mode='radial', focus=(0.5, 0.5), focus3d=None, angle=0.0, n=90, inner=0.3,
              width=1.0, layer='ink_white', power=1.0, boil=2):
        """漫画速度线（屏幕空间）。mode='radial' 朝焦点的放射集中线（focus 是 0..1 的屏幕坐标，
        或 focus3d 世界点，每帧投影），inner 是中间留空的半径（占半对角线）；mode='parallel'
        朝 angle 度（0 = 向右，90 = 向上）的平行线。长短粗细随机，每 boil 帧换一次（一拍二）。"""
        return self._add('lines', t0=float(t0), t1=float(t1), mode=mode, focus=list(focus),
                         focus3d=None if focus3d is None else _v3(focus3d), angle=float(angle), n=int(n),
                         inner=float(inner), width=float(width), layer=layer, power=float(power), boil=int(boil))

    def impact(self, t, invert=2, flash=0.0):
        """冲击帧：从第 t 帧起 invert 帧黑白反转；flash>0 时整屏再白一下。"""
        return self._add('impact', t=float(t), invert=int(invert), flash=float(flash))

    def rumble(self, t, amp=0.1, decay=5.0):
        """相机抖动：从 t 起幅度 amp 米，按 decay 帧指数衰减（shake(f) 取值）。"""
        return self._add('rumble', t=float(t), amp=float(amp), decay=float(decay))

    # ------------------------------------------------------------ 组合
    def blast(self, t, pos, scale=1.0, flash=0.25, smoke=True, debris=True, shake=True, ground=None,
              debris_speed=1.0, linger=7.0):
        """一次爆炸（同一套零件）：一道白闪，一大两小三团火球，56 + 30 条火花，十团黑烟（七团在火的上半边、
        三团贴地围着火脚），九块残骸。pos 是爆点的地面位置（z = 地面高度，ground 不给就用它）。
        debris_speed 调残骸飞多高多久（0.8 ≈ 起爆后 40 帧内全部停稳），linger 调黑烟停多久（默认 7：和火差不多一起散）。"""
        s = float(scale)
        p = _v3(pos)
        gz = p[2] if ground is None else float(ground)
        R = BLAST_R * s
        rnd = self._rng(1)
        c = p + (0, 0, 0.6 * R)
        u = self._u()                                     # 原速时 1.0（乘 1.0 不改任何一位）
        self.flare(t - 0.4 * u, c, size=0.62 * R, life=3.0, flash=flash)
        self.fireball(t, c, R, attack=3.0, life=24.0, burn=(0.26, 1.0), rise=0.02 * R, ground=gz)
        for j in range(2):
            off = np.array([rnd.uniform(-0.8, 0.8), rnd.uniform(-0.5, 0.5), rnd.uniform(0.15, 0.75)]) * R
            self.fireball(t + 1.0 * u + 1.6 * j * u + rnd.uniform(0, 1.0) * u, c + off, R * (0.47 - 0.07 * j) * rnd.uniform(0.9, 1.1),
                          attack=2.4, life=16.0, burn=(0.18, 1.0), rise=0.022 * R, ground=gz)
        self.sparks(t, c, (0, 0, 1), 120, 56, speed=(0.45 * s, 1.7 * s), life=12.0, drag=0.06)
        self.sparks(t + 0.5 * u, c, (0, 0, 1), 150, 30, speed=(0.30 * s, 1.2 * s), life=14.0, width=2.4, drag=0.06)
        if smoke:
            self.smoke(t, c, R, n=10, linger=linger, ground=gz, low=3)
        if debris:
            self.debris(t, c, R, n=9, speed=debris_speed, ground=gz)
        if shake:
            self.rumble(t, 0.10 * s, 5.0)

    def chain_blast(self, t0, start, step=(9.2, 0, 0), n=7, dt=1.7, scale=1.0, **kw):
        """连环爆：同一次爆炸写在一个循环里，每一次晚 dt 帧，往后挪 step 米。
        kw 原样传给 blast（ground、debris_speed、linger、smoke、debris、shake）。"""
        st = _v3(step)
        for k in range(n):
            self.blast(t0 + k * dt * self._u(), _v3(start) + st * k, scale, flash=0.3 if k == 0 else 0.05, **kw)

    def hit(self, t, pos, dir=(0, 0, 1), scale=1.0, invert=2, lines=6, ring=True, ground=0.0):
        """重击：爆点白闪 + 迸火花 + 冲击帧（黑白反转）+ 冲击集中线 + 地面冲击环 + 抖动。"""
        s = float(scale)
        p = _v3(pos)
        self.flare(t, p, size=0.32 * s, life=3.0, flash=0.0)
        self.sparks(t, p, dir, 110, 44, speed=(0.10 * s, 0.42 * s), life=9.0, width=2.0, drag=0.12)
        self.impact(t, invert=invert, flash=0.15)
        if lines:
            self.lines(t, t + lines * self._u(), 'radial', focus3d=p, n=120, inner=0.22, width=1.2)
        if ring:
            self.ring(t, (p[0], p[1], ground), 0.25 * s, 3.4 * s, life=9.0, width=0.3 * s)
        self.rumble(t, 0.06 * s, 4.0)

    # ------------------------------------------------------------ 派生参数（只由事件和种子决定）
    def _cached(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def _spark_params(self, ei):
        def mk():
            e = self.ev[ei]
            rng = np.random.default_rng([11, e['sd']])
            n = e['n']
            d = G.norm(_v3(e['dir']))
            hh = np.radians(e['spread']) / 2
            cz = 1 - rng.random(n) * (1 - np.cos(hh))
            sz = np.sqrt(np.clip(1 - cz * cz, 0, 1))
            ph = rng.random(n) * 2 * np.pi
            F = G.frame((0, 0, 0), d)
            dirs = cz[:, None] * d + (sz * np.cos(ph))[:, None] * F[:3, 0] + (sz * np.sin(ph))[:, None] * F[:3, 1]
            lo, hi = e['speed']
            v = lo + (hi - lo) * rng.random(n) ** 1.2
            life = e['life'] * rng.uniform(0.55, 1.0, n)
            delay = rng.uniform(0, 0.8, n)
            w = e['width'] * rng.uniform(0.55, 1.3, n)
            return dirs * v[:, None], life, delay, w
        return self._cached(('sp', ei), mk)

    def _spark_pos(self, e, V, a):
        k = e['drag']
        x = (1 - np.exp(-k * a)) / k if k > 1e-6 else a
        p = _v3(e['pos']) + V * x[:, None]
        p[:, 2] -= 0.5 * e['grav'] * a * a
        return p

    def _smoke_params(self, ei):
        def mk():
            e = self.ev[ei]
            rng = np.random.default_rng([31, e['sd']])
            R = e['radius']
            n, low = e['n'], min(int(e.get('low', 0)), e['n'])
            a0 = rng.uniform(0, 2 * np.pi)
            out = []
            for j in range(n):
                if j < n - low:                                            # 火的上半边
                    d = G.norm(rng.normal(size=3) * (1, 1, 0.45) + (0, 0, 1.0))
                    p0 = _v3(e['pos']) + d * R * rng.uniform(0.45, 1.0)
                    p0[2] = max(p0[2], e['ground'] + 0.2 * R)
                    t0 = e['t'] + 0.8 + rng.uniform(0, 3.0) + 0.15 * j
                    size = R * rng.uniform(0.22, 0.36) * e['size']
                    vout, vup = d * R * rng.uniform(0.010, 0.022), R * rng.uniform(0.010, 0.026) * e['rise']
                else:                                                      # 贴地：围着火脚均匀一圈
                    an = a0 + 2 * np.pi * (j - (n - low) + rng.uniform(-0.25, 0.25)) / low
                    d = np.array([np.cos(an), np.sin(an), 0.0])
                    size = R * rng.uniform(0.22, 0.40) * e['size']
                    p0 = np.array([e['pos'][0], e['pos'][1], e['ground']]) + d * R * rng.uniform(0.5, 0.95)
                    p0[2] += size * rng.uniform(0.75, 1.05)                # 坐在地上（底下是圆的，不陷进地里排成一条线）
                    t0 = e['t'] + 0.3 + rng.uniform(0, 2.0)
                    vout, vup = d * R * rng.uniform(0.014, 0.024), R * rng.uniform(0.002, 0.006) * e['rise']
                out.append(dict(
                    p0=p0, t0=t0, size=size,
                    grow=rng.uniform(3.5, 6.5), hold=e['linger'] * rng.uniform(0.7, 1.3), shrink=rng.uniform(5, 9),
                    vout=vout, vup=vup,
                    axis=G.norm(rng.normal(size=3)), w=np.radians(rng.uniform(-2.5, 2.5)),
                    q0=_qaxis(G.norm(rng.normal(size=3)), rng.uniform(0, 2 * np.pi)), mesh=j % NPUFF))
            return out
        return self._cached(('sm', ei), mk)

    def _wreck_params(self, ei):
        def mk():
            e = self.ev[ei]
            rng = np.random.default_rng([23, e['sd']])
            R = e['radius']
            s = R / BLAST_R
            out = []
            for j in range(e['n']):
                kind = 'wedge' if j % 3 == 2 else 'box'
                dims = np.array([rng.uniform(0.45, 1.1), rng.uniform(0.3, 0.8), rng.uniform(0.14, 0.42)]) * 0.8 * s * e['size']
                ang = rng.uniform(0, 2 * np.pi)
                vh = rng.uniform(0.10, 0.36) * e['speed'] * np.sqrt(s)
                vz = rng.uniform(0.42, 0.80) * e['speed'] * np.sqrt(s)
                hr = dims[2] / 2
                rad = rng.uniform(0, 0.35) * R
                p0 = _v3(e['pos']) + (np.cos(ang) * rad, np.sin(ang) * rad, 0)
                p0[2] = max(p0[2] + rng.uniform(-0.2, 0.3) * R, e['ground'] + hr + 0.05)
                v = np.array([np.cos(ang) * vh, np.sin(ang) * vh, vz])
                plan = toss_plan(p0, v, e['ground'], hr)
                yaw = rng.uniform(0, 2 * np.pi)
                qf = _qaxis((0, 0, 1), yaw)
                if kind == 'box' and rng.random() < 0.5:
                    qf = _qmul(qf, _qaxis((1, 0, 0), np.pi))
                out.append(dict(
                    kind=kind, dims=dims, t0=e['t'] + rng.uniform(0, 0.8), plan=plan,
                    axis=G.norm(rng.normal(size=3)), w=np.radians(rng.uniform(14, 34)) * rng.choice([-1, 1]),
                    q0=_qaxis(G.norm(rng.normal(size=3)), rng.uniform(0, 2 * np.pi)), qf=qf,
                    rest=e['rest'] * rng.uniform(0.6, 1.4), hr=hr, ground=e['ground'],
                    id=ID_WRECK if j % 2 == 0 else ID_WRECK_DARK))
            return out
        return self._cached(('wr', ei), mk)

    # ------------------------------------------------------------ 三维：登记 + 每帧摆位置
    def _objects(self):
        """(物体名, 事件序号, 第几个, 类别)。"""
        for ei, e in enumerate(self.ev):
            if e['k'] == 'smoke':
                for j in range(e['n']):
                    yield '%s.s%d.%d' % (self.name, ei, j), ei, j, 'smoke'
            elif e['k'] == 'debris':
                for j in range(e['n']):
                    yield '%s.w%d.%d' % (self.name, ei, j), ei, j, 'debris'

    def add_to(self, pk, light=True):
        """登记要进 Blender 的三维东西（黑烟、残骸）和上墨样式；light=True 再加一盏跟着爆炸走的点光。"""
        ids.register(pk, STYLES)
        for name, ei, j, kind in self._objects():
            if kind == 'smoke':
                p = self._smoke_params(ei)[j]
                key = 'fx.puff%d' % p['mesh']                 # 网格不带前缀：两套特效也共用同一份
                mesh = pk.meshes[key] if key in pk.meshes else _puff_mesh(p['mesh'])
                pk.add(name, mesh, id=ID_SMOKE, shadow=False, mesh_key=key)
            else:
                p = self._wreck_params(ei)[j]
                key = 'fx.wreck_' + p['kind']
                mesh = pk.meshes[key] if key in pk.meshes else (G.box(1, 1, 1) if p['kind'] == 'box' else _wedge_mesh())
                pk.add(name, mesh, id=p['id'], mesh_key=key)
        if light:
            self._light = self.name + '.light'
            if not any(l['name'] == self._light for l in pk.lights):
                pk.point(self._light)

    def _smoke_xf(self, p, f):
        a = f - p['t0']
        tot = p['grow'] + p['hold'] + p['shrink']
        if a < 0 or a > tot:
            return None
        if a < p['grow']:
            sc = 0.2 + 0.8 * float(G.ease_out(a / p['grow'], 2.5))
        elif a < p['grow'] + p['hold']:
            sc = 1.0 + 0.08 * (a - p['grow']) / p['hold']
        else:
            sc = 1.08 * (1 - float(G.ease_in((a - p['grow'] - p['hold']) / p['shrink'], 1.8)))
        if sc < 0.03:
            return None
        pos = p['p0'] + p['vout'] * (1 - np.exp(-0.1 * a)) / 0.1 + (0, 0, p['vup'] * a)
        q = _qmul(_qaxis(p['axis'], p['w'] * a), p['q0'])
        return G.T(pos) @ _qmat4(q) @ G.S(p['size'] * sc)

    def _wreck_xf(self, p, f):
        a = f - p['t0']
        if a < 0:
            return None
        plan = p['plan']
        M = toss_xf(plan, a, p['axis'], p['w'], p['q0'], p['qf'])
        sc = 1.0
        tau = a - plan['t1'] - plan['t2']
        if tau > p['rest']:                                 # 停够了缩没（贴着地面缩）
            sc = 1 - float(G.ease_in((tau - p['rest']) / 4.0, 2.0))
            if sc <= 0.03:
                return None
            M[2, 3] = p['ground'] + p['hr'] * sc
        return M @ G.S(p['dims'] * sc)

    def place(self, pk, f):
        """第 f 帧：摆黑烟、残骸的位置（没出现的帧不摆 = 不可见），爆炸点光放到最亮的光源上。"""
        fk = self._kf(f)
        for name, ei, j, kind in self._objects():
            if not pk.has(name):
                continue
            M = self._smoke_xf(self._smoke_params(ei)[j], fk) if kind == 'smoke' else self._wreck_xf(self._wreck_params(ei)[j], fk)
            if M is not None:
                pk.xf(f, name, M)
        if self._light:
            best = self._light_at(fk)
            if best is not None:
                pk.point_at(f, self._light, best[0], best[1])

    def _light_at(self, f):
        best = None
        for e in self.ev:
            k = e['k']
            pos, en = None, 0.0
            if k == 'fireball':
                a = f - e['t']
                if -0.6 <= a < e['life']:
                    u = _c01(a / e['life'])
                    up = float(G.ease_out(_c01((a + 0.6) / e['attack']), e['grow']))
                    R = e['radius'] * (e['r0'] + (1 - e['r0']) * up)
                    en = 0.55 * R * R * up * (1 - u) ** 1.6 * e['power']
                    pos = _v3(e['pos']) + (0, 0, e['rise'] * max(a, 0))
            elif k == 'flare':
                a = f - e['t']
                if 0 <= a < e['life']:
                    en = 1.2 * e['size'] ** 2 * (1 - a / e['life']) * e['power']
                    pos = _v3(e['pos'])
            elif k == 'pillar':
                a = f - e['t']
                if 0 <= a < e['life']:
                    en = 6.0 * max(e['radius'], 0.3) ** 2 * _c01(a / 2) * _c01((e['life'] - a) / 8) * e['power']
                    pos = _v3(e['pos']) + (0, 0, 1.2)
            if pos is not None and en > 0 and (best is None or en > best[1]):
                best = (pos, float(en))
        return best

    # ------------------------------------------------------------ 合成参数、相机抖动
    def cfg(self, f):
        """这一帧的合成参数：flash 整屏白闪强度，invert 黑白反转（冲击帧）。"""
        f = self._kf(f)
        flash, inv = 0.0, 0.0
        for e in self.ev:
            if e['k'] == 'flare' and e['flash'] > 0:
                a = f - e['t']
                if 0 <= a < 6:
                    flash += e['flash'] * np.exp(-a / 0.9)
            elif e['k'] == 'impact':
                a = f - e['t']
                if 0 <= a < e['invert']:
                    inv = 1.0
                if 0 <= a < 6 and e['flash'] > 0:
                    flash += e['flash'] * np.exp(-a / 1.0)
        return dict(flash=float(min(flash, 0.7)), invert=float(inv))

    def shake(self, f):
        """这一帧相机该抖的位移（世界坐标，米）。摆相机时 eye 和 target 都加上。"""
        f = self._kf(f)
        off = np.zeros(3)
        for e in self.ev:
            if e['k'] != 'rumble':
                continue
            a = f - e['t']
            if a < 0 or a > e['decay'] * 5:
                continue
            amp = e['amp'] * np.exp(-a / e['decay'])
            rng = np.random.default_rng([53, e['sd'], int(np.floor(f))])
            v = rng.normal(size=3) * (1.0, 1.0, 0.7)
            off += G.norm(v) * amp * rng.uniform(0.6, 1.0)
        return off

    # ------------------------------------------------------------ 二维：画
    def draw(self, cv, f):
        """把这一帧的二维特效画到 cv（comp.Canvas）上。"""
        f = self._kf(f)
        order = ('ring', 'pillar', 'fireball', 'flare', 'sparks', 'charge', 'trail', 'slash', 'lines')
        for kind in order:
            if kind == 'fireball':
                self._draw_fireballs(cv, f)
                continue
            fn = getattr(self, '_draw_' + kind)
            for ei, e in enumerate(self.ev):
                if e['k'] == kind:
                    fn(cv, ei, e, f)

    # ---- 火球：先画到一张单独的火层上（远的先画，近的盖上去，像一层层涂上去的颜色），最后整张加进光层。
    #      这样几团火叠在一起不会越叠越白，冲成一块没结构的白。reflect>0 时再在水面上画一份倒影（压在火的后面）。
    def _draw_fireballs(self, cv, f):
        act = []
        for ei, e in enumerate(self.ev):
            if e['k'] == 'fireball' and -0.6 <= f - e['t'] < e['life']:
                c = _v3(e['pos']) + (0, 0, e['rise'] * max(f - e['t'], 0.0))
                _, d = cv.project(c[None])
                act.append((-float(d[0]), ei))
        if not act:
            return
        act.sort()
        buf = np.zeros((cv.H, cv.W, 3), np.float32)
        refl = None
        if self.reflect > 0:
            refl = dict(buf=np.zeros((cv.H, cv.W, 3), np.float32), alpha=np.zeros((cv.H, cv.W), np.float32))
        for _, ei in act:
            self._draw_fireball(cv, ei, self.ev[ei], f, buf, refl)
        if refl is not None:
            buf += refl['buf'] * (1 - refl['alpha'])[..., None]
        cv.light += buf

    def _draw_fireball(self, cv, ei, e, f, buf, refl=None):
        a = f - e['t']
        life = e['life']
        u = float(_c01(a / life))
        up = float(G.ease_out(_c01((a + 0.6) / e['attack']), e['grow']))
        R = e['radius'] * (e['r0'] + (1 - e['r0']) * up) * (1 + 0.10 * u)
        b0, b1 = e['burn']
        er = float(_c01((u - b0) / max(b1 - b0, 1e-3))) ** 1.15
        c = _v3(e['pos']) + (0, 0, e['rise'] * max(a, 0.0))
        xy, dd = cv.project(np.stack([c, c + (0, 0, R)]))
        d = float(dd[0])
        if d < 0.3:
            return
        rp = R * cv.px_per_m(d)
        if rp < 0.8 or rp > 6 * cv.W:
            return
        cx, cy = xy[0]
        uv = xy[1] - xy[0]                                               # 世界的「上」在画面上朝哪
        ul = float(np.hypot(uv[0], uv[1]))
        uv = uv / ul if (dd[1] > 0.05 and ul > 0.05 * rp) else np.array([0.0, -1.0])
        box = _bbox(cv, [[cx - rp * FB_EXT, cy - rp * FB_EXT], [cx + rp * FB_EXT, cy + rp * FB_EXT]], 1)
        if box is None:
            return
        x0, y0, x1, y1 = box
        w, h = x1 - x0, y1 - y0
        sd = e['sd']
        # 所有的场都在粗网格上算（每个半径 56 格），换成「到边界的距离」再放大到细网格，阈值在细网格上取：边还是硬的
        st = max(1.0, rp / 56.0)
        gw, gh = int(np.ceil((w - 1) / st)) + 2, int(np.ceil((h - 1) / st)) + 2
        xc = ((x0 + np.arange(gw) * st + 0.5 - cx) / rp).astype(np.float32)        # 粗网格每一列 / 每一行的坐标（单位 R）
        yc = ((y0 + np.arange(gh) * st + 0.5 - cy) / rp).astype(np.float32)
        X, Y = np.meshgrid(xc, yc)
        rr = np.hypot(X, Y)
        Pv = X * uv[0] + Y * uv[1]                                       # 沿世界「上」的分量
        Ph = Y * uv[0] - X * uv[1]                                       # 水平分量
        gz = e.get('ground')
        near = 0.0
        if gz is not None:
            M = cv.cam
            rz, uz, bz = M[2, 0], M[2, 1], M[2, 2]                       # 相机右 / 上 / 朝后三个方向的世界 Z 分量
            gb = (c[2] - gz) / R + X * rz - Y * uz                       # 过球心、正对镜头的平面上这一点离地多高（单位 R）
            near = _c01(1 - gb / 0.6) ** 1.3
            Ph = Ph / (1 + 0.6 * near * (0.45 + 0.55 * up))              # 贴地的下半团往两边铺开（火压在地上）
        rw = np.hypot(Ph, Pv)
        sn = Pv / np.maximum(rr, 1e-3)                                   # 1 = 正上方
        # 火舌：绕一圈的噪声。宽的是大团的火苗，窄的是又高又尖的火舌（|噪声| 的谷底 → 尖顶），都只往上窜
        ang = np.arctan2(Pv, Ph + 1e-6)
        na = _ring_noise(ang, 2.4, 0.05 * a, 0.0, sd + 13)
        nr = _ring_noise(ang, 5.0, 0.12 * a + 3.3, -1.1, sd + 43)
        nh = _ring_noise(ang, 2.8, -0.07 * a + 8.1, 2.0, sd + 47)
        upw = _c01(0.1 + 0.9 * sn) ** 1.2
        lobe = 0.40 * _c01((na - 0.3) / 1.4) ** 1.4
        spike = 1.4 * _c01(1 - np.abs(nr) / 0.6) ** 1.8 * _c01(0.35 + 0.5 * nh)
        tongue = np.minimum(lobe + spike, 1.6) * upw * (1 - 0.45 * er) * (0.35 + 0.65 * up)
        s = 1 - rw / (1 + tongue)
        n1 = _fbm_grid(xc * 2.4, (yc + 0.035 * a) * 2.4, sd, 3)                # 团块：往上翻滚
        n4 = _fbm_grid(xc * 7.5 + 1.3, (yc + 0.05 * a) * 7.5, sd + 29, 2)      # 碎边
        n2 = _fbm_grid(xc * 4.3 + 5.2, (yc + 0.06 * a) * 4.3, sd + 7, 2)       # 白热斑
        n3 = _fbm_grid(xc * 3.3 - 2.7, (yc + 0.045 * a) * 3.3, sd + 19, 2)     # 烧穿的大洞
        n6 = _fbm_grid(xc * 10.0 + 7.7, (yc + 0.05 * a) * 10.0, sd + 37, 2)    # 烧穿的小黑点
        hf = s + n1 * (0.09 + 0.22 * er) + n4 * (0.045 + 0.05 * er)      # 越烧到后面，噪声越占上风 → 碎成片
        th = -0.02 + 1.3 * er ** 1.5 + 0.45 * er * near                  # 阈值从外往里推 = 从边缘烧穿；火脚烧得更快
        D = _sdist(hf - th, st)
        D = np.minimum(D, _sdist(n3 - (-3.0 + 2.9 * u + 0.8 * rr), st))           # 寿命过半，里面一块块烧穿（越靠外越早）
        D = np.minimum(D, _sdist(n4 - (-2.3 + 1.2 * u), st))
        D = np.minimum(D, _sdist((3.3 - 2.2 * _c01((u - 0.1) / 0.55)) - n6, st))  # 小黑点越烧越多
        D = np.minimum(D, (FB_EXT * 0.94 - rr) * rp)                              # 保险：框边以内就收成 0，永远不被框截出直边
        sz = np.sqrt(_c01(1 - rw * rw))                                  # 球的前表面往镜头凸出多少（单位 R）
        if gz is not None:
            # 和地面的交界：按球前表面那一点离地多高来切（是一段往下鼓的弧），再从底边往上啃出大大小小的缺口
            # （像前面扬起的灰和碎块挡住了火脚）→ 碎的，不是一刀切的横线；只往上啃、不往下滴
            g = gb + sz * bz
            ng = _fbm_grid(xc * 2.8 + 4.4, yc * 1.2 - 0.04 * a, sd + 53, 2)
            bite = 0.32 * _c01(ng + 0.15) ** 1.3 + 0.08 * _c01(n4 + 0.3)
            D = np.minimum(D, _sdist(g + 0.025 + 0.02 * n4 - bite * (0.5 + 0.6 * up), st))
        # 两档火色（像赛璐璐的明暗）：暗档整块铺底，亮档是噪声斑
        Dbr = np.minimum(D, _sdist(n2 * 0.6 + n1 * 0.8 + 0.9 * s - 0.6 - 0.6 * u, st))
        Dmid = np.minimum(D, _sdist(hf - th - 0.16, st))
        # 白热：刚炸开时是一大团（外面留一圈橙边），之后只剩芯里几块
        gap = 0.30 + 0.45 * float(G.ease_out(_c01(a / (0.45 * life)), 2.0))
        Dhot = np.minimum(D, _sdist(0.8 * s + 0.17 * n2 + 0.06 * n1 - 0.5 * th - gap, st))
        # 遮挡用的深度：别的物体按偏平的深度挡（前半边的烟能盖住火）；地面按球的前表面挡，边上带噪声
        dzo = d - 0.2 * R * sz
        dzf = d - R * sz - 0.12 * R * n4
        F4 = np.stack([D, Dbr, Dmid, Dhot], -1).astype(np.float32)
        Z2 = np.stack([dzo, dzf], -1).astype(np.float32)
        if st > 1.0:
            mx = np.broadcast_to((np.arange(w, dtype=np.float32) / np.float32(st))[None, :], (h, w)).astype(np.float32)
            my = np.broadcast_to((np.arange(h, dtype=np.float32) / np.float32(st))[:, None], (h, w)).astype(np.float32)
            F4 = cv2.remap(F4, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            Z2 = cv2.remap(Z2, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        else:
            F4, Z2 = F4[:h, :w], Z2[:h, :w]
        m = np.clip(F4 + 0.5, 0.0, 1.0)
        body, bright, mid, hot = m[..., 0], m[..., 1], m[..., 2], m[..., 3]
        z = cv.z[y0:y1, x0:x1]
        flo = cv.id[y0:y1, x0:x1] == ids.FLOOR
        bias = 0.05 + 0.03 * R
        if gz is not None:
            vis = (z > Z2[..., 0] - bias) | flo                          # 地面已经按上面的碎边切过了，不再挡
        else:
            vis = np.where(flo, z > Z2[..., 1], z > Z2[..., 0] - bias)
        alpha = float(_c01((a + 0.6) / 0.6) * _c01((1 - u) / 0.15)) * e['power']
        k = vis.astype(np.float32) * np.float32(alpha)
        A = body * k
        fire = (0.36 * (1 - 0.2 * u)) * body + 0.30 * mid + 0.32 * bright           # 暗边 → 柿子橙 → 亮斑
        Pc = (fire * k)[..., None] * np.asarray(FIRE, np.float32) + (hot * k)[..., None] * np.asarray(HOT, np.float32)
        sl = buf[y0:y1, x0:x1]
        sl *= (1 - A)[..., None]
        sl += Pc
        # 火身是不透明的：把它后面的墨稿涂黑（被火挡住的烟、盒子、地面网格的白线不再从火里透出来，像肥皂泡）
        ib = cv.ink_black[y0:y1, x0:x1]
        np.maximum(ib, A, out=ib)
        if refl is not None:
            ra = refl['alpha'][y0:y1, x0:x1]
            ra *= 1 - A
            ra += A
            if gz is not None:
                self._reflect_patch(cv, f, refl['buf'], A, Pc, box, (cx, cy), c, gz, rp)

    def _reflect_patch(self, cv, f, rbuf, A, Pc, box, cxy, c, gz, rp):
        """水面倒影：把这团火上下翻过来，贴到它在水下的镜像位置，只画在水面像素上；
        切成一条条水平的断纹（每两帧换一次），离水线越远越淡。"""
        x0, y0, x1, y1 = box
        h, w = A.shape
        pxy, pd = cv.project(np.array([[c[0], c[1], 2 * gz - c[2]], [c[0], c[1], gz]]))
        if pd[0] < 0.3 or pd[1] < 0.3:
            return
        dy = int(round(pxy[0, 1] + cxy[1]))                              # 原来第 y 行 → 倒影第 dy - y 行
        dx = int(round(pxy[0, 0] - cxy[0]))
        ty0, tx0 = dy - (y1 - 1), x0 + dx
        a0, b0 = max(0, -ty0), max(0, -tx0)
        a1, b1 = min(h, cv.H - ty0), min(w, cv.W - tx0)
        if a1 <= a0 or b1 <= b0:
            return
        Y0, X0, hh, ww = ty0 + a0, tx0 + b0, a1 - a0, b1 - b0
        flo = (cv.id[Y0:Y0 + hh, X0:X0 + ww] == ids.FLOOR).astype(np.float32)
        if not flo.any():
            return
        k = cv.k
        ys = (np.arange(Y0, Y0 + hh, dtype=np.float32) + 0.5)[:, None]
        xs = (np.arange(X0, X0 + ww, dtype=np.float32) + 0.5)[None, :]
        sd = self.seed * 7 + int(np.floor(f / 2))
        dash = _c01((_vnoise(xs / (46 * k), ys / (3.1 * k), sd) - 0.36) * 7)
        rows = (np.mod(ys / (3.4 * k), 1.0) < 0.62).astype(np.float32)
        fade = np.exp(-np.maximum(ys - pxy[1, 1], 0) / (1.4 * rp))
        msk = flo * dash * rows * fade * np.float32(self.reflect)
        Af = A[::-1][a0:a1, b0:b1] * msk
        Pf = Pc[::-1][a0:a1, b0:b1] * msk[..., None]
        sl = rbuf[Y0:Y0 + hh, X0:X0 + ww]
        sl *= (1 - Af)[..., None]
        sl += Pf

    # ---- 白闪
    def _draw_flare(self, cv, ei, e, f):
        a = f - e['t']
        L = e['life']
        if a < 0 or a > L:
            return
        k = (1 - a / L) ** 1.6 * e['power']
        size = e['size'] * (0.6 + 0.4 * float(G.ease_out(min(a / 1.0, 1.0), 2)))
        _disc(cv, e['pos'], size, 'light', WHITE, 0.9 * k, soft=0.9, floor_ok=True)
        _disc(cv, e['pos'], size * 0.4, 'light', WHITE, 1.8 * k, soft=0.25, floor_ok=True)
        xy, d = cv.project(_v3(e['pos'])[None])
        if d[0] < 0.2:
            return
        r = size * cv.px_per_m(float(d[0]))
        c = xy[0]
        polys = []
        for dv, L1, wd in (((1, 0), 2.2, 0.08), ((-1, 0), 2.2, 0.08), ((0, 1), 1.1, 0.07), ((0, -1), 1.1, 0.07)):
            dv = np.array(dv, float)
            pv = np.array([-dv[1], dv[0]])
            polys.append([c + dv * r * L1, c + pv * r * wd, c - dv * r * 0.1, c - pv * r * wd])
        rs = _raster(cv, polys, 1.0, float(d[0]) - size, 0.1)
        if rs:
            _put(cv, rs[0], rs[1], 'light', WHITE, 1.4 * k)

    # ---- 火花
    def _draw_sparks(self, cv, ei, e, f):
        V, life, delay, w = self._spark_params(ei)
        a = f - e['t'] - delay
        on = (a >= 0) & (a < life)
        if not on.any():
            return
        a, V, life, w = a[on], V[on], life[on], w[on]
        head = self._spark_pos(e, V, a)
        tail = self._spark_pos(e, V, np.maximum(a - TRAIL, 0))
        u = a / life
        val = (1 - u) ** 0.9 * _c01(a / 0.4 + 0.3)
        wpx = np.maximum(w * cv.k * (1 - 0.45 * u), 1.1)
        _streaks(cv, head, tail, wpx * 3.0, val * 0.5, 'light', FIRE, 1.2 * e['power'])
        _streaks(cv, head, tail, wpx, val, 'light', HOT, 2.4 * e['power'])

    # ---- 地面冲击环
    def _draw_ring(self, cv, ei, e, f):
        a = f - e['t']
        if a < 0 or a > e['life']:
            return
        u = a / e['life']
        R = e['r0'] + (e['r1'] - e['r0']) * float(G.ease_out(u, 2.6))
        wid = e['width'] * (1 - 0.7 * u)
        k = (1 - u) ** 1.4
        _ring_draw(cv, e['pos'], R, wid, e['color'], e['power'] * k, white=e['white'] * k)

    # ---- 斩击弧光
    def _slash_geom(self, e, a, rscale=1.0):
        sweep, fade = e['sweep'], e['fade']
        head = float(G.ease_out(_c01(a / sweep), 2.5))
        tail = float(G.ease_in(_c01((a - 0.35 * sweep) / (0.65 * sweep + fade)), 1.4))
        if head - tail < 0.02:
            return None
        alpha = 1 - float(_c01((a - sweep) / fade)) ** 1.3
        if alpha <= 0.01:
            return None
        ax = G.norm(_v3(e['axis']))
        e1 = _v3(e['start'])
        e1 = G.norm(e1 - ax * np.dot(e1, ax))
        e2 = np.cross(ax, e1)
        arc = np.radians(e['arc'])
        s = np.linspace(0, 1, 48)
        th = arc * (tail + (head - tail) * s)
        prof = np.sin(np.pi * s ** 1.5) ** 0.75                         # 月牙：两头尖，最粗处偏向刀头
        wd = e['width'] * prof * (0.55 + 0.45 * head)
        dirs = np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2
        return _v3(e['center']), dirs, e['radius'] * rscale, wd, alpha

    def _band(self, cv, c, dirs, r_out, r_in, vals, color, power, bias=0.12):
        """沿一圈方向 dirs，从半径 r_in 到 r_out 的带子（逐点半径），带遮挡。"""
        O = c + dirs * np.asarray(r_out)[:, None]
        I = c + dirs * np.asarray(r_in)[:, None]
        oxy, od = cv.project(O)
        ixy, idd = cv.project(I)
        polys = np.stack([oxy[:-1], oxy[1:], ixy[1:], ixy[:-1]], 1)
        dep = (od[:-1] + od[1:] + idd[1:] + idd[:-1]) / 4
        dmin = np.minimum(np.minimum(od[:-1], od[1:]), np.minimum(idd[:-1], idd[1:]))
        dep = np.where(dmin > 0.1, dep, -1)
        v = np.asarray(vals, np.float64)
        v = (v[:-1] + v[1:]) / 2 if v.ndim and len(v) == len(dirs) else v
        r = _raster(cv, polys, v, dep, bias)
        if r:
            _put(cv, r[0], r[1], 'light', color, power)

    def _draw_slash(self, cv, ei, e, f):
        a = f - e['t']
        if a < 0 or a > e['sweep'] + e['fade'] + e['ghosts'] + 1:
            return
        P = e['power']
        for g in range(e['ghosts'], -1, -1):                            # 先画残影，最后画本体
            gm = self._slash_geom(e, a - 0.9 * g, 1.0 - 0.035 * g)
            if gm is None:
                continue
            c, dirs, R, wd, al = gm
            k = al * P * (0.4 ** g)
            if g == 0:
                self._band(cv, c, dirs, R + 0.14 * wd, R - 0.85 * wd, 1.0, FIRE, 0.85 * k)
                self._band(cv, c, dirs, R - 0.04 * wd, R - 0.62 * wd, 1.0, HOT, 1.8 * k)
            else:
                self._band(cv, c, dirs, R - 0.15 * wd, R - 0.55 * wd, 1.0, FIRE, 0.9 * k)

    # ---- 武器拖尾：月牙形的带子。刀尖一侧一道窄白芯，往刀根是越来越淡的饱和强调色；越老的部分越窄、越淡
    _TRAIL_STRIPS = (  # (从刀尖算起的宽度比例 起, 止, 颜色, 功率, 沿长度渐隐的次方)
        (0.00, 0.40, FIRE, 1.00, 1.3), (0.40, 0.75, FIRE, 0.50, 1.5), (0.75, 1.00, FIRE, 0.18, 1.8),
        (0.00, 0.08, HOT, 1.50, 2.6), (0.08, 0.17, HOT, 0.50, 2.8),
    )

    def _draw_trail(self, cv, ei, e, f):
        tips = np.asarray(e['tips'], np.float64)
        roots = np.asarray(e['roots'], np.float64)
        L = e['length']
        i = f - e['f0']
        if self.k != 1.0:                   # tips 是每个场景包帧一个
            i, L = i / self.k, L / self.k
        n = len(tips)
        k0 = max(0, int(np.ceil(i - L)))
        k1 = min(int(np.floor(i)), n - 1)
        if k1 - k0 < 1:
            return
        T, par = _catmull(tips[k0:k1 + 1], 4)
        B, _ = _catmull(roots[k0:k1 + 1], 4)
        par = par + k0
        age = _c01((i - par) / L)                                         # 0 = 刚扫过，1 = 最老
        fresh = 1 - age
        if n - 1 < i:                                                     # 刀已经不在了：拖尾整体收掉
            fresh = fresh * _c01(1 - (i - (n - 1)) / L)
        wv = e['width'] * (0.25 + 0.75 * (1 - age) ** 0.8)               # 尾巴收窄
        cache = {}

        def edge(fr):
            if fr not in cache:
                cache[fr] = cv.project(T + (B - T) * (wv * fr)[:, None])
            return cache[fr]

        for f0, f1, col, pw, ex in self._TRAIL_STRIPS:
            axy, ad = edge(f0)
            bxy, bd = edge(f1)
            polys = np.stack([axy[:-1], axy[1:], bxy[1:], bxy[:-1]], 1)
            dep = (ad[:-1] + ad[1:] + bd[1:] + bd[:-1]) / 4
            dmin = np.minimum(np.minimum(ad[:-1], ad[1:]), np.minimum(bd[:-1], bd[1:]))
            v = ((fresh[:-1] + fresh[1:]) / 2) ** ex
            r = _raster(cv, polys, v, np.where(dmin > 0.1, dep, -1), 0.12)
            if r:
                _put(cv, r[0], r[1], 'light', col, pw * e['power'])

    # ---- 升级光柱
    def _draw_pillar(self, cv, ei, e, f):
        a = f - e['t']
        life = e['life']
        if a < 0 or a > life:
            return
        sd = e['sd']
        base = _v3(e['pos'])
        rise = float(G.ease_out(min(a / 3.0, 1.0), 2.5))
        out = float(_c01((life - a) / 8.0))
        fl = 1 + 0.07 * np.sin(a * 2.3) + 0.04 * np.sin(a * 5.1 + 1)
        rad = e['radius'] * (0.3 + 0.7 * float(G.ease_out(min(a / 2.5, 1.0), 2))) * (0.08 + 0.92 * float(G.smooth(out))) * fl
        top = e['height'] * rise
        P = e['power'] * (0.4 + 0.6 * out)
        # 地面光环：一圈常亮 + 每 7 帧往外扩一圈
        _ring_draw(cv, base, e['radius'] * 1.55, e['radius'] * 0.28, FIRE, 1.1 * P, white=0.9 * P)
        for m in range(int(life // 7) + 1):
            ap = a - 7 * m
            if 0 <= ap < 12:
                uu = ap / 12
                _ring_draw(cv, base, e['radius'] * (1.3 + 3.6 * float(G.ease_out(uu, 2))), e['radius'] * 0.2 * (1 - 0.6 * uu),
                           FIRE, 1.0 * P * (1 - uu) ** 1.3, white=0.6 * P * (1 - uu) ** 1.3)
        # 柱身：沿轴线投影，逐行算中心和宽度
        zs = np.linspace(0, max(top, 0.05), 48)
        xy, d = cv.project(base + np.stack([np.zeros_like(zs), np.zeros_like(zs), zs], 1))
        ok = d > 0.2
        if ok.sum() >= 2 and rad > 0.01:
            xs, ys, ds, zz = xy[ok, 0], xy[ok, 1], d[ok], zs[ok]
            o = np.argsort(ys)
            xs, ys, ds, zz = xs[o], ys[o], ds[o], zz[o]
            wpx = rad * cv.lens / 36.0 * cv.W / ds
            box = _bbox(cv, np.concatenate([np.stack([xs - wpx - 2, ys], 1), np.stack([xs + wpx + 2, ys], 1)]), 2)
            if box is not None and ys[-1] - ys[0] > 0.5:
                x0, y0, x1, y1 = box
                yy = np.arange(y0, y1) + 0.5
                xc = np.interp(yy, ys, xs)
                wc = np.interp(yy, ys, wpx)
                dc = np.interp(yy, ys, ds)
                zc = np.interp(yy, ys, zz)
                rows = ((yy >= ys[0]) & (yy <= ys[-1])).astype(np.float32)[:, None]
                xx = np.arange(x0, x1) + 0.5
                U = (xx[None, :] - xc[:, None]) / np.maximum(wc[:, None], 1e-3)
                body = _c01((1 - np.abs(U)) * wc[:, None] + 0.5)
                core = _c01((0.36 - np.abs(U)) * wc[:, None] + 0.5)
                stv = _fbmz(U * 2.6 + 3.1, np.broadcast_to(zc[:, None] * 0.45 - a * 0.6, U.shape), sd, 3)
                streak = _c01((stv - 0.4) * 0.9) * body
                topf = _c01((top - zc) / (0.1 * top + 0.3))[:, None]
                vis = cv.z[y0:y1, x0:x1] > dc[:, None] - rad - 0.1
                m = rows * topf * vis
                _put(cv, box, body * m, 'light', FIRE, 0.9 * P)
                _put(cv, box, np.maximum(core, streak * 0.75) * m, 'light', HOT, 1.4 * P)
        # 上升的光点
        rng = np.random.default_rng([61, sd])
        n = e['dots']
        HL = 2.2 + e['height'] * 0.12
        th0 = rng.uniform(0, 2 * np.pi, n)
        rr = e['radius'] * rng.uniform(1.15, 2.8, n)
        sp = rng.uniform(0.08, 0.26, n) * (1 + e['radius'])
        z0 = rng.uniform(0, HL, n)
        z = (z0 + sp * a) % HL
        an = th0 + 0.05 * a
        pos = base + np.stack([rr * np.cos(an), rr * np.sin(an), z], 1)
        val = np.sin(np.pi * z / HL) ** 0.8 * _c01(a / 2.0) * out
        tail = pos - np.stack([np.zeros(n), np.zeros(n), 0.2 + sp * 2.2], 1)
        wpx = 2.4 * cv.k * rng.uniform(0.6, 1.3, n)
        _streaks(cv, pos, tail, wpx * 2.4, val * 0.5, 'light', FIRE, 1.0 * e['power'])
        _streaks(cv, pos, tail, wpx, val, 'light', HOT, 1.5 * e['power'])

    # ---- 聚气
    def _draw_charge(self, cv, ei, e, f):
        a = f - e['t']
        dur = e['dur']
        if a < 0 or a > dur + 1.5:
            return
        rng = np.random.default_rng([71, e['sd']])
        n = e['n']
        R = e['radius']
        c = _v3(e['pos'])
        d = G.norm(rng.normal(size=(n, 3)) * (1, 1, 0.7))
        r0 = R * rng.uniform(0.5, 1.0, n)
        tj = rng.uniform(0, dur * 0.6, n)
        Tj = np.minimum(rng.uniform(4.5, 8.0, n), np.maximum(dur - tj, 2.0))
        sw = rng.uniform(0.5, 1.3, n) * rng.choice([-1, 1], n)
        wj = rng.uniform(0.6, 1.3, n)

        def P(s):
            ang = sw * (1 - s) ** 1.5
            ca, sa = np.cos(ang), np.sin(ang)
            dd = np.stack([d[:, 0] * ca - d[:, 1] * sa, d[:, 0] * sa + d[:, 1] * ca, d[:, 2]], 1)
            return c + dd * (r0 * (1 - G.ease_in(s, 2.2)))[:, None]

        s = (a - tj) / Tj
        on = (s >= 0) & (s <= 1)
        if on.any():
            s1 = np.clip(s, 0, 1)
            head = P(s1)
            tail = P(np.clip(s1 - 0.16, 0, 1))
            val = (_c01(s1 / 0.25) * (1 - _c01((s1 - 0.85) / 0.15))) * on
            _, hd = cv.project(head)
            ppm = cv.lens / 36.0 * cv.W / np.maximum(hd, 0.1)              # 这一点 1 米多少像素
            wpx = np.maximum(0.04 * e.get('width', 1.0) * ppm * wj * (0.6 + 0.8 * s1), 1.0 * cv.k)
            _streaks(cv, head[on], tail[on], (wpx * 2.6)[on], (val * 0.5)[on], 'light', FIRE, 1.0 * e['power'])
            _streaks(cv, head[on], tail[on], wpx[on], val[on], 'light', HOT, 1.4 * e['power'])
        g = float(G.ease_out(_c01(a / dur), 2))
        endk = float(_c01((dur + 1.5 - a) / 1.5))
        pul = 1 + 0.12 * np.sin(a * 3.1)
        _disc(cv, c, R * 0.30 * g * pul, 'light', FIRE, 0.8 * g * endk * e['power'], soft=0.95)
        _disc(cv, c, R * 0.10 * (0.4 + 0.6 * g) * pul, 'light', HOT, 1.8 * g * endk * e['power'], soft=0.3)

    # ---- 漫画速度线 / 冲击集中线
    def _draw_lines(self, cv, ei, e, f):
        t0, t1 = e['t0'], e['t1']
        if f < t0 or f >= t1:
            return
        boil = int(np.floor(f / max(e['boil'], 1)))
        rng = np.random.default_rng([41, e['sd'], boil])
        W, H, k = cv.W, cv.H, cv.k
        diag = float(np.hypot(W, H))
        dur = max(t1 - t0, 1e-3)
        env = float(_c01((t1 - f) / (0.45 * dur)) ** 0.7)                   # 收尾时线变少（不变灰）
        N = int(e['n'])
        keep = rng.random(N) < 0.35 + 0.65 * env
        if e['mode'] == 'radial':
            if e.get('focus3d') is not None:
                xy, d = cv.project(_v3(e['focus3d'])[None])
                if d[0] <= 0.1:
                    return
                fc = xy[0]
            else:
                fc = np.array([e['focus'][0] * W, e['focus'][1] * H])
            th = (np.arange(N) + rng.uniform(0, 0.9, N)) / N * 2 * np.pi
            r_in = e['inner'] * 0.5 * diag * (1 + 1.1 * rng.random(N) ** 2)
            r_out = np.full(N, 1.3 * diag)
            wo = e['width'] * k * (2.0 + 13.0 * rng.random(N) ** 2.4)
            dv = np.stack([np.cos(th), np.sin(th)], 1)
            pv = np.stack([-dv[:, 1], dv[:, 0]], 1)
            tip = fc + dv * r_in[:, None]
            bs = fc + dv * r_out[:, None]
            # 朝焦点收成尖的细三角：让它在屏幕边上（约半对角线处）正好宽 wo
            wpx = wo * (r_out - r_in) / np.maximum(0.5 * diag - r_in, 0.15 * diag)
            polys = np.stack([tip, bs + pv * wpx[:, None] / 2, bs - pv * wpx[:, None] / 2, tip], 1)
        else:
            ang = np.radians(e['angle'])
            dv = np.array([np.cos(ang), -np.sin(ang)])
            pv = np.array([np.sin(ang), np.cos(ang)])
            cc = np.array([W / 2, H / 2]) + pv[None, :] * (rng.uniform(-0.62, 0.62, N) * diag)[:, None] \
                + dv[None, :] * (rng.uniform(-0.55, 0.55, N) * diag)[:, None]
            L = diag * rng.uniform(0.18, 0.7, N)
            wd = e['width'] * k * (1.6 + 6.0 * rng.random(N) ** 2.0)
            pk = rng.uniform(-0.2, 0.3, N)                                    # 最粗处的位置
            polys = np.stack([cc - dv * (L / 2)[:, None],
                              cc + dv * (L * pk)[:, None] + pv * (wd / 2)[:, None],
                              cc + dv * (L / 2)[:, None],
                              cc + dv * (L * pk)[:, None] - pv * (wd / 2)[:, None]], 1)
        polys = polys[keep]
        if len(polys) == 0:
            return
        r = _raster(cv, polys, 1.0, None)
        if r:
            _put(cv, r[0], r[1], e['layer'], WHITE, e['power'])


def _catmull(P, sub):
    """Catmull-Rom 加密：P (n,3) → 点和参数（以原来的帧序号计）。"""
    P = np.asarray(P, np.float64)
    n = len(P)
    if n < 2:
        return P.copy(), np.zeros(n)
    Pp = np.concatenate([P[:1] * 2 - P[1:2], P, P[-1:] * 2 - P[-2:-1]])
    out, par = [], []
    for i in range(n - 1):
        p0, p1, p2, p3 = Pp[i], Pp[i + 1], Pp[i + 2], Pp[i + 3]
        for s in range(sub):
            t = s / sub
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
            par.append(i + t)
    out.append(P[-1])
    par.append(n - 1.0)
    return np.array(out), np.array(par)
