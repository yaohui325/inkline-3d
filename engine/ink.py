"""说明：文中的「柿子橙／橙色／橙光」指默认品牌色；换色后跟随 brand.ACCENT。

上墨：把 Blender 导出的四样数据（哪个物体 / 朝向 / 距离 / 受光）画成黑白漫画稿。

参考片口播：外轮廓粗，背光的一侧更粗；转折线细，收笔处变尖；阴影不涂灰色，光越少排线越密，
再暗就交叉着排，最暗的地方直接涂黑。

入口：ink_frame(P, styles, frame_no, cfg) -> dict(rgb=(H,W,3) float32 0..1, tone=(H,W), line=(H,W), line_white=(H,W))
  P 是 np.load 出来的一帧数据（id / n / z / light），styles 是 meta.json 里的 styles，cfg 见 CFG_DEFAULT。
  tone = 上线之前的底色亮度，line = 线的覆盖度，line_white = 线是白的（1）还是黑的（0）。

★ 写镜头的人只需要记一件事：draw 的返回值里带上
      return dict(..., ink=ink.scene_anchors(ctx, f, cv))
  排线就钉在每个物体自己身上（物体动、被挡、出入画框、推拉镜头都不游泳）。不带也能出图，只是靠画面自己猜（见「排线钉在哪」）。
  要自己指定钉在哪：ink=ink.anchors_px(cv, {编号: 世界坐标点 或 点的列表})。两个函数的说明见文件末尾。

线
- 比较相邻像素：物体换了、距离突然跳开、朝向突然转折，就在这两个像素之间的缝上记一个「线点」（缝两边的像素都记）。
  距离跳开只认「比远侧继续往外的坡度陡得多」的，光滑曲面快到侧影处不误判；转折隔一个像素再比一次，面交界不漏。
- 线点按小范围加权平均，求出亚像素的线心和走向：像素台阶被抹平（不出锯齿），两侧的点并成一根（不出双线）。
- 再按大范围看：离线头多近（收笔变尖），这段线一共多长（太短的毛刺直接消掉）；沿线方向各伸 1.5 像素接上漏检的点（不断成虚线）。
- 线宽 = 类别（外轮廓 > 遮挡线 > 转折线）× 背光加粗 × 沿线笔压起伏；每个像素找最近的线点，按到线心的距离算覆盖度（自带抗锯齿）。
  外轮廓 / 遮挡线和转折线分开找最近点，粗细不互相啃；太薄的东西（刀身、头发丝）里不画转折线。最细不细于 w_min（按 1080p 算 3 像素，半尺寸就是 1.5 像素，按画面高度缩放）。
  转折线除了比相邻像素的朝向，1080p 时还隔 5 个像素再比一次（半尺寸不比，见 _crease_far），两种分辨率出的线量差不多。
- 线压在什么上就反着画：压在黑上画白线，压在白上画黑线。
  白物体受光一侧贴着黑底时，白线往外让开：物体边上先留一道细黑缝，再描白线（参考 f_3s 兜帽），亮面也看得出外轮廓。
排线（fill='tone'）
- 预先画一张「门槛图样」：一组组平行短线，长短不一、两头尖，每根线有自己的出现门槛。
- 暗度 D：受光在 t_lit 处 D=0，t_mid 处 D=0.5，t_dark 处 D=1。覆盖率随 D 连续爬升（实测见 ink_cmp.py curve）：
    D 0.02→0.47  主排线一根根出现，到 0.47 全部出齐、满宽（t_mid 处主排线铺满）
    D 0.48→0.79  第二层斜着交叉排上来；主排线随暗度略变粗
    D 0.74→0.93  第三层
    D 0.88→1.0   所有线渐渐加粗合缝（窄的暗带连成一条，不碎成珠子）
    D ≥ 1        直接涂黑（t_dark 就是实黑开始的地方）
  边缘按门槛图的梯度做一像素过渡，不出灰；孤立的小墨点（线头碎渣）最后清掉。
- 受光先按物体分开去噪抹顺（中值 + 物体内模糊，不跨物体串色），再算暗度，明暗交界不出麻点。
- 按离镜头的远近把线弯成横切面那样的弧，顺着形体走（bend；参照深度是钉点的深度，没有就用同一物体附近的平均深度，被挡不影响别处）。
- 黑色物体（fill='black'）的白排线：亮的地方顺着排线方向往暗处多伸一段（只在自己那一块里伸），排成贯穿的长线，不是贴着轮廓的一排短钩。
- 太淡的发丝线（刚过门槛、零点几像素宽）整笔不画；孤立的小墨点 / 白点清掉。
排线钉在哪（不游泳）
- 先把画面切成「块」：同一编号、中间没有线隔开的一片像素（脸和手、头发和杖箍各是各的块）。排线图样以钉点为原点。
- 镜头传了钉点（scene_anchors / anchors_px）：每个物体（焊死在一起的一组物体）一个钉点 = 它正面表面上一个固定点投到画面上的位置。
  块里只有一个物体 → 用它的钉点；块里有好几个物体（胳膊 = 上臂 + 前臂 + 拳头）→ 逐像素归给三维距离最近的那个，各钉各的，关节处排线断开。
  参照深度也用钉点的，推拉镜头时图样跟着缩放。被挡、出画框、别的部件在动，都不影响这一块（实测见 ink_cmp.py occl / edge / swim）。
- 没传：钉点 = 这一块的重心；块的外边被画框或前面的东西切掉一部分时，重心改按「这一列 / 这一行有多厚」加权（被切得越多权越重，
  连续变化），钉点留在最厚的那一段上；同编号、挨得很近的块软合并（被细东西从中间切开时钉点不跳）。
  这只是猜：被挡住一大块、两边都出画框、方块形的东西出画框时仍会慢慢滑，动的镜头请传钉点。
- 每两帧换一版手抖（三版轮换）：同一套线，起笔、长短、角度、粗细略变；线的笔压起伏也跟着变一点。
- 线宽、排线间距、图样都按画面高度缩放，半尺寸和全尺寸看起来一致。
"""
import os
import numpy as np
import cv2

from brand import ACCENT
from paths import WORK

# 每个物体编号怎么画。fill：
#   'tone'   受光定色：亮处留白、中间排线（越暗越密，再暗交叉）、最暗涂黑（脸、手、亮色衣物、怪物）
#   'black'  深色物体：整体涂黑，只有亮处出白色长排线（大衣、裤子、靴子）
#   'accent' 强调色物体：平涂强调色，暗处压黑色排线，最亮处出白线（披风、围巾）
#   'white'  永远留白（纸片、牙、眼白、刀）
#   'floor'  地面：涂黑，不出线（网格线由合成阶段另画）
#   'none'   不画
#   'smoke'  烟团：整团涂黑，白色粗轮廓，受光一侧几圈白色弧线表示体积
#   'stone'  石头、建筑：受光面留白压粗黑线（稀、不交叉）；暗过 t_mid 整面翻黑，黑底上拉白色长线；暗过 t_dark 全黑（参考 f_174s）
# 其他字段：outline 外轮廓线宽倍数（0 = 不描）、crease 转折线倍数、hatch 排线角度（度）、
#   t_lit / t_mid / t_dark 受光门槛（tone：高于 t_lit 留白，t_mid 处主排线刚好铺满、开始交叉，低于 t_dark 涂黑；
#   stone：t_mid 是黑白翻转的地方）、line_k 这个编号所有线的线宽倍数、hatch_k 排线密度倍数（2 = 线距减半、线也细一半）。
FILLS = ('tone', 'black', 'accent', 'white', 'floor', 'none', 'smoke', 'stone')
F_TONE, F_BLACK, F_ACC, F_WHITE, F_FLOOR, F_NONE, F_SMOKE, F_STONE = range(8)
STYLE_DEFAULT = dict(fill='tone', outline=1.0, crease=1.0, hatch=38.0, t_lit=0.55, t_mid=0.28, t_dark=0.10,
                     line_k=1.0, hatch_k=1.0)
# 某种 fill 没写门槛时用这里的（写了以样式为准）
FILL_DEFAULT = dict(
    stone=dict(t_lit=0.80, t_mid=0.55, t_dark=0.25, hatch_k=0.6),
    smoke=dict(line_k=1.2, t_mid=0.30),
)

CFG_DEFAULT = dict(
    accent=ACCENT,              # 品牌强调色（默认柿子橙）
    w_sil=3.2,                  # 外轮廓线宽（像素，按 1080p 算，别的分辨率自动缩放）
    w_depth=2.3,                # 自己挡自己 / 物体挡物体的线
    w_crease=1.5,               # 转折线
    w_min=3.0,                  # 任何线最细不细于这么宽（像素 @1080p，别的分辨率按画面高度缩放）。12-03 前是「实际像素 1.5」：
                                #   半尺寸 = 1080p 的 3 像素、1080p 只有 1.5，1080p 的细转折线比审过的半尺寸细一半；改成按 1080p 算 3.0，半尺寸不变
    crease_far=None,            # 转折线额外隔几个像素比朝向（None = 按分辨率自动，见 _crease_far）
    back_k=0.75,                # 背光一侧加粗：最暗处线宽 ×(1 + back_k)
    press=0.5,                  # 沿线笔压起伏（线宽在 1-press/2 .. 1+press/2 之间慢慢变）
    taper=7.0,                  # 收笔变尖的长度尺度（像素 @1080p）
    gap=1.1,                    # 白物体亮面贴黑底时，物体边和白轮廓之间那道黑缝的半宽（像素 @1080p；0 = 不让开）
    crease_deg=32.0,            # 朝向差多少度算转折
    depth_k=0.012,              # 距离跳变阈值（相对距离）
    depth_ratio=3.0,            # 跳变要比两边的坡度大这么多倍才算（斜面不误判）
    hatch_gap=11.0,             # 排线间距（像素 @1080p）
    hatch_w=4.4,                # 排线满宽（像素 @1080p，越暗还会略粗）
    hatch_len=180.0,            # 一组排线的平均长度（像素 @1080p）
    cross=58.0,                 # 交叉排线和主排线的夹角（度）
    cross3=47.0,                # 最暗前再加的第三层（和主排线另一侧的夹角）
    bend=0.16,                  # 排线顺着形体弯的程度（0 = 不弯）
    black_ext=0.35,             # 黑衣服上的白排线顺着排线方向往暗处多伸多长（× hatch_len；0 = 不伸）
    speck=45.0,                 # 比这小（面积，像素 @1080p；且长宽都不到 13 像素）的孤立墨点 / 碎线头 / 白点清掉
    boil=2,                     # 每几帧换一次手抖（一拍二）
    anchors=None,               # 钉点：{编号: (x, y) | (x, y, z) | [(x, y, z, r, s), ...]}，用 scene_anchors / anchors_px 生成
    fpx=None,                   # 焦距（像素），scene_anchors / anchors_px 会带上；没有就按 32mm 估
    group_px=20.0,              # 自动钉点：同编号的块相距多近（像素 @1080p）算挨着、软合并
    zref_sigma=0.15,            # 没有钉点深度时，弯排线用的「附近平均深度」的范围（× 画高）
)

_TILES = {}
_GRIDS = {}
TILE = 2048                     # 图样边长（像素 @1080p；横跨全屏的大墙也看不出重复）
NOLINE = 2.0                    # 门槛图里「没有线」处的值


# ------------------------------------------------------------------ 小工具

def _grid(H, W):
    key = (H, W)
    if key not in _GRIDS:
        Y, X = np.mgrid[0:H, 0:W]
        _GRIDS.clear()
        _GRIDS[key] = (X.astype(np.float32), Y.astype(np.float32), X.astype(np.int32), Y.astype(np.int32))
    return _GRIDS[key]


def _blur(a, s):
    return cv2.GaussianBlur(a, (0, 0), s, borderType=cv2.BORDER_REPLICATE)


def _ss(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _cov(f, floor=1e-4):
    """隐式边界的覆盖度：f>0 处有墨，按 f 的梯度把边缘做成一个像素宽的过渡（抗锯齿，不发糊）。"""
    gx = cv2.Sobel(f, cv2.CV_32F, 1, 0, ksize=3, borderType=cv2.BORDER_REPLICATE)
    gy = cv2.Sobel(f, cv2.CV_32F, 0, 1, ksize=3, borderType=cv2.BORDER_REPLICATE)
    g = np.sqrt(gx * gx + gy * gy) * 0.125
    return np.clip(f / np.maximum(g, floor) + 0.5, 0, 1)


def _periodic_noise(T, cells, rng):
    """无缝低频噪声 0..1（左右上下接得上）。"""
    small = rng.random((cells, cells)).astype(np.float32)
    big = cv2.resize(np.tile(small, (3, 3)), (3 * T, 3 * T), interpolation=cv2.INTER_CUBIC)[T:2 * T, T:2 * T]
    big = (big - big.mean()) / (big.std() + 1e-6)
    return np.clip(0.5 + 0.2 * big, 0, 1).astype(np.float32)


# ------------------------------------------------------------------ 排线图样

def _tile(k, variant, C):
    """排线门槛图样 (T,T,2)：通道 0 = 门槛（这根线在暗度超过几时出现、越暗越粗；没线处 = NOLINE），通道 1 = 低频噪声。
    同一套线（同一布局种子），variant 不同只是手抖：起笔、长短、角度、粗细略变。"""
    key = (round(k, 4), int(variant), C['hatch_gap'], C['hatch_w'], C['hatch_len'])
    if key in _TILES:
        return _TILES[key]
    T = max(64, int(round(TILE * k)))
    g = C['hatch_gap'] * k
    hw = C['hatch_w'] * k * 0.5
    Lb = C['hatch_len'] * k
    n_rows = max(8, int(round(T / g)))
    g = T / n_rows
    rng = np.random.default_rng(20261126)
    st = []          # 每根线：行号, 起点 u0, 长 L, 门槛 t, 斜度, 弯, 半宽, 行内上下偏移
    j = 0
    while j < n_rows:
        n = min(int(rng.integers(2, 7)), n_rows - j)
        Ls, gaps, tot = [], [], 0.0
        while tot < T:                                   # 这一排的「一组组」首尾相接正好一圈，图样无缝
            Lp, gp = Lb * rng.uniform(0.45, 1.4), Lb * rng.uniform(0.04, 0.35)
            Ls.append(Lp); gaps.append(gp); tot += Lp + gp
        sc = T / tot
        u = rng.uniform(0, T)
        for Lp, gp in zip(Ls, gaps):
            Lp, gp = Lp * sc, gp * sc
            tp = rng.random()
            slant = rng.normal(0, 0.22) * Lp / max(n, 1)  # 一组线的起笔沿排列方向错开（斜着一排下来）
            tilt = np.radians(rng.normal(0, 2.2))
            for r in range(n):
                if rng.random() < 0.07:
                    continue
                L = Lp * rng.uniform(0.72, 1.0)
                u0 = u + slant * (r - n / 2) + (Lp - L) * rng.random()
                t = float(np.clip(0.72 * tp + 0.28 * rng.random(), 0, 1))
                st.append((j + r, u0, L, t, tilt + np.radians(rng.normal(0, 0.7)), rng.normal(0, 0.3) * hw,
                           hw * rng.uniform(0.8, 1.15), rng.normal(0, 0.1) * g))
            u += Lp + gp
        j += n
    S = np.array(st, np.float64)
    N = len(S)
    rv = np.random.default_rng(7001 + 97 * int(variant))      # 手抖：每一版不一样
    S[:, 1] += rv.normal(0, 0.035 * Lb, N)
    S[:, 2] *= rv.uniform(0.92, 1.06, N)
    S[:, 4] += np.radians(rv.normal(0, 0.6, N))
    S[:, 5] += rv.normal(0, 0.12 * hw, N)
    S[:, 6] *= rv.uniform(0.9, 1.1, N)
    S[:, 7] += rv.normal(0, 0.06 * g, N)

    tile = np.full((T, T), NOLINE, np.float32)
    B = int(np.ceil(2.4 * hw * 1.2 + 2))                   # 线心上下各算到门槛升满为止
    for row, u0, L, t, tilt, bow, hwm, dv in S:              # 一根一根画进去，相交处取较低的门槛（谁先出现算谁）
        cols = np.floor(u0) + np.arange(int(np.ceil(L)) + 2)
        du = cols - u0
        s = du / L
        ok = (s >= 0) & (s <= 1)
        cols, du, s = cols[ok], du[ok], s[ok]
        if len(cols) == 0:
            continue
        taper = np.clip(s / 0.06, 0, 1) ** 0.5 * np.clip((1 - s) / 0.16, 0, 1) ** 0.6   # 起笔短尖，收笔长一点的尖
        hwu = np.maximum(hwm * taper, 1e-3)
        vc = (row + 0.5) * g + dv + np.tan(tilt) * (du - L / 2) + bow * 4 * s * (1 - s)
        rows_v = np.arange(int(np.floor(vc.min())) - B, int(np.ceil(vc.max())) + B + 1)
        r = np.abs(rows_v[:, None] - vc[None, :]) / hwu[None, :]
        # 一过门槛就有半根线宽（不出发丝线），再暗一点长到满宽；再往外门槛陡升（越暗只略粗），
        # 一直连续升到「没线」的值 NOLINE —— 门槛图必须连续，抗锯齿按梯度算才不会在线边上出灰圈
        h = (0.04 + 0.5 * t) + 0.24 * np.clip(r - 0.5, 0, 0.5) + 1.2 * np.maximum(r - 1.0, 0)
        h = np.minimum(h, NOLINE).astype(np.float32)
        ix = np.ix_(rows_v % T, cols.astype(np.int64) % T)
        tile[ix] = np.minimum(tile[ix], h)
    cells = max(4, int(round(11 * T / (1024 * k))))
    base = _periodic_noise(T, cells, np.random.default_rng(31))
    var = _periodic_noise(T, cells, np.random.default_rng(900 + int(variant)))
    out = np.dstack([tile, 0.72 * base + 0.28 * var]).astype(np.float32)
    if len(_TILES) >= 6:
        _TILES.clear()
    _TILES[key] = out
    return out


# ------------------------------------------------------------------ 样式表

def _style_tables(styles, ids):
    t = dict(fill=np.full(256, F_NONE, np.uint8))
    for key in ('outline', 'crease', 'hatch', 't_lit', 't_mid', 't_dark', 'line_k', 'hatch_k'):
        t[key] = np.full(256, STYLE_DEFAULT[key], np.float32)
    t['outline'][0] = 0.0
    for i in ids:
        i = int(i)
        if i == 0:
            continue
        raw = styles.get(str(i), styles.get(i, {})) or {}
        s = dict(STYLE_DEFAULT)
        s.update(FILL_DEFAULT.get(raw.get('fill', 'tone'), {}))
        s.update(raw)
        f = FILLS.index(s['fill']) if s['fill'] in FILLS else F_TONE
        t['fill'][i] = f
        for key in ('outline', 'crease', 'hatch', 't_lit', 't_mid', 't_dark', 'line_k', 'hatch_k'):
            t[key][i] = float(s.get(key, STYLE_DEFAULT[key]))
    f = t['fill']
    t['draw'] = (f != F_NONE) & (f != F_FLOOR) & (t['outline'] > 0)
    t['draw'][0] = False
    t['inner'] = (f != F_NONE) & (f != F_FLOOR)          # 物体内部的遮挡线 / 转折线能不能画；也是「要分块、要钉点」的物体
    t['inner'][0] = False
    t['bgish'] = (f == F_NONE) | (f == F_FLOOR)           # 挡在它前面的线算「外轮廓」
    t['bgish'][0] = True
    return t


# ------------------------------------------------------------------ 缝：相邻像素之间哪里换了物体、哪里距离跳开

def _seams(idm, z, tab, C):
    H, W = idm.shape
    out = []
    for axis in (1, 0):
        if axis == 1:
            p, q = (slice(None), slice(0, W - 1)), (slice(None), slice(1, W))
        else:
            p, q = (slice(0, H - 1), slice(None)), (slice(1, H), slice(None))
        ip, iq = idm[p], idm[q]
        zp, zq = z[p], z[q]
        nearp = zp <= zq
        zn = np.minimum(zp, zq)
        adz = np.abs(zq - zp)
        diff = ip != iq
        # 同一物体，距离突然跳开：跳变要比「远侧那一边」继续往外的坡度陡得多。
        # 光滑曲面快到侧影时坡度越来越陡（远侧更陡）→ 不算；真遮挡时远侧是另一块平缓的面 → 算。
        prev = np.empty_like(adz)
        nxt = np.empty_like(adz)
        if axis == 1:
            prev[:, 1:], prev[:, 0] = adz[:, :-1], adz[:, 0]
            nxt[:, :-1], nxt[:, -1] = adz[:, 1:], adz[:, -1]
        else:
            prev[1:], prev[0] = adz[:-1], adz[0]
            nxt[:-1], nxt[-1] = adz[1:], adz[-1]
        same = ~diff & tab['inner'][ip]
        far_slope = np.where(nearp, nxt, prev)
        jump = same & (adz > C['depth_k'] * zn) & (adz > C['depth_ratio'] * far_slope)
        out.append(dict(axis=axis, p=p, q=q, ip=ip, iq=iq, nearp=nearp, own=np.where(nearp, ip, iq),
                        far=np.where(nearp, iq, ip), zn=zn, adz=adz, diff=diff, jump=jump, same=same))
    return out


# ------------------------------------------------------------------ 块：同编号、中间没有线隔开的一片

def _pieces(idm, z, seams, tab, Xf, Yf):
    H, W = idm.shape
    drawm = tab['inner'][idm]
    cut = np.zeros((H, W), bool)
    for s in seams:                                     # 缝两边，远的那个像素标成「切口」（近的物体保持完整）
        sep = s['diff'] | s['jump']
        cut[s['q']] |= sep & s['nearp']
        cut[s['p']] |= sep & ~s['nearp']
    m = (drawm & ~cut).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4, ltype=cv2.CV_32S)
    hole = drawm & (lab == 0)                           # 切口上的像素从同编号的邻居那里接块号
    pairs = (((slice(None), slice(0, W - 1)), (slice(None), slice(1, W))),
             ((slice(None), slice(1, W)), (slice(None), slice(0, W - 1))),
             ((slice(0, H - 1), slice(None)), (slice(1, H), slice(None))),
             ((slice(1, H), slice(None)), (slice(0, H - 1), slice(None))))
    for _ in range(2):
        if not hole.any():
            break
        for tsl, ssl in pairs:
            take = hole[tsl] & (lab[ssl] > 0) & (idm[ssl] == idm[tsl])
            if take.any():
                sub = lab[tsl]
                sub[take] = lab[ssl][take]
                hole[tsl] &= ~take
    L = lab.ravel()
    cnt = np.bincount(L, minlength=n).astype(np.float64)
    c1 = np.maximum(cnt, 1)
    PC = dict(n=n, area=cnt,
              cx=np.bincount(L, weights=Xf.ravel(), minlength=n) / c1,
              cy=np.bincount(L, weights=Yf.ravel(), minlength=n) / c1,
              zm=np.bincount(L, weights=np.minimum(z, 1e3).ravel(), minlength=n) / c1,
              id=np.rint(np.bincount(L, weights=idm.ravel().astype(np.float64), minlength=n) / c1).astype(np.int32),
              l=st[:, 0].astype(np.float64), t=st[:, 1].astype(np.float64),
              w=np.maximum(st[:, 2], 1).astype(np.float64), h=np.maximum(st[:, 3], 1).astype(np.float64))
    PC['id'][0] = 0
    return lab, PC


# ------------------------------------------------------------------ 钉点

def _parse_anchors(user):
    """镜头给的钉点 → {编号: (m,5) 数组 [x, y, z, r, s]}（z、r 可以是 nan，s 默认 1）。
    认这些写法：(x, y) / (x, y, z) / (x, y, z, r, s) / 它们的列表 / cv.project 的原样返回值 (xy, 深度)。"""
    out = {}
    if not user:
        return out
    for i, v in dict(user).items():
        try:
            i = int(i)
        except (TypeError, ValueError):
            continue
        rows = []
        try:
            if isinstance(v, (tuple, list)) and len(v) == 2 and np.ndim(v[0]) == 2:      # cv.project 的返回值
                xy = np.asarray(v[0], np.float64).reshape(-1, 2)
                d = np.asarray(v[1], np.float64).reshape(-1)
                rows = [(a[0], a[1], b) for a, b in zip(xy, d)]
            elif isinstance(v, (tuple, list, np.ndarray)) and len(v) and np.ndim(v[0]) >= 1:
                for r in v:
                    try:
                        rows.append(tuple(np.asarray(r, np.float64).reshape(-1)))
                    except (TypeError, ValueError):
                        continue
            else:
                rows = [tuple(np.asarray(v, np.float64).reshape(-1))]
        except (TypeError, ValueError):                  # 写错的钉点跳过，不让整帧出错
            continue
        cand = []
        for r in rows:
            r = list(r)[:5] + [np.nan] * (5 - min(len(r), 5))
            x, y, zz, rr, s = r
            if not (np.isfinite(x) and np.isfinite(y)):
                continue
            if np.isfinite(zz) and zz <= 0.05:          # 在镜头背后
                continue
            cand.append((x, y, zz, rr, s if np.isfinite(s) and s > 0 else 1.0))
        if cand:
            out[i] = np.array(cand, np.float64)
    return out


def _cut_fraction(PC, lab, seams, tab, H, W):
    """每块的外边有多少是「被切掉的」：贴着画框边，或者前面挡着别的东西（不是背景 / 地面）。0 = 整块都看得见。"""
    n = PC['n']
    B = np.zeros(n)
    Cn = np.zeros(n)
    for s in seams:
        sep = s['diff'] | s['jump']
        if not sep.any():
            continue
        nearp = s['nearp']
        lp, lq = lab[s['p']], lab[s['q']]
        m = sep & (lp > 0)
        B += np.bincount(lp[m], minlength=n)
        Cn += np.bincount(lp[m & ~nearp & tab['inner'][s['iq']]], minlength=n)
        m = sep & (lq > 0)
        B += np.bincount(lq[m], minlength=n)
        Cn += np.bincount(lq[m & nearp & tab['inner'][s['ip']]], minlength=n)
    for e in (lab[0], lab[-1], lab[:, 0], lab[:, -1]):
        e = e[e > 0]
        B += np.bincount(e, minlength=n)
        Cn += np.bincount(e, minlength=n)
    return Cn / np.maximum(B, 1)


def _cand_logw(px, py, pz, cand, W, H, fpx, k):
    """像素（屏幕坐标 + 深度）离每个候选钉点有多近：(候选数, 像素数) 的对数权重。有深度按三维距离 / 物体半径，没深度按屏幕距离。"""
    logw = np.empty((len(cand), len(px)), np.float32)
    for c in range(len(cand)):
        x, y, zz, rr, _s = cand[c]
        if np.isfinite(zz):
            rr = rr if np.isfinite(rr) and rr > 0 else 0.3
            X = (px - W / 2) * pz / fpx - (x - W / 2) * zz / fpx
            Y = (py - H / 2) * pz / fpx - (y - H / 2) * zz / fpx
            d2 = X * X + Y * Y + (pz - zz) ** 2
        else:
            rr = rr if np.isfinite(rr) and rr > 0 else 150.0 * k
            d2 = (px - x) ** 2 + (py - y) ** 2
        logw[c] = -2.0 * d2 / (rr * rr)
    return logw


def _piece_anchors(PC, user, lab, idm, z, H, W, k, C, fpx, cutf):
    """每块一个钉点 (ax, ay)、参照深度 az（nan = 没有，用附近平均深度）、图样缩放 sc。"""
    n = PC['n']
    pid, cx, cy = PC['id'], PC['cx'], PC['cy']
    ax, ay = cx.copy(), cy.copy()
    # 1) 自动：同编号、屏幕上挨着（外框相交或相距不到 group_px）的块软合并成一组，组的钉点由「这一组每一列 / 每一行有多厚」算：
    #    没被切的组 = 重心；外边被画框边或前面的东西切掉一部分时，按厚度的 p 次方加权（p 随被切程度从 1 连续升到 3），
    #    钉点偏向最厚的那一段（圆的东西切掉两成，钉点只挪半径的 6%，普通重心挪 13%）。
    #    厚度分布按面积相加再算，所以一块被细东西切成两半、一根刺时而连着身体时而断开，组的钉点都不跳。
    area = PC['area']
    big = np.nonzero((area >= 20.0 * k * k) & (pid > 0))[0]
    if len(big) > 600:
        big = big[np.argsort(-area[big])[:600]]
    if len(big):
        nb = len(big)
        remap = np.zeros(n, np.int64)
        remap[big] = np.arange(1, nb + 1)
        rl = remap[lab]
        sel = rl > 0
        Xi = np.broadcast_to(np.arange(W, dtype=np.int64), (H, W))[sel]
        Yi = np.broadcast_to(np.arange(H, dtype=np.int64)[:, None], (H, W))[sel]
        rs = rl[sel]
        colh = np.bincount(rs * W + Xi, minlength=(nb + 1) * W).reshape(nb + 1, W)[1:].astype(np.float64)
        rowh = np.bincount(rs * H + Yi, minlength=(nb + 1) * H).reshape(nb + 1, H)[1:].astype(np.float64)
        sg = C['group_px'] * k
        A = area[big]
        Hc, Hr = np.empty_like(colh), np.empty_like(rowh)
        cutg = np.empty(nb)
        pb = pid[big]
        for i in np.unique(pb).tolist():                    # 只在同编号里合并（按编号分块算，块多也不慢）
            ii = np.nonzero(pb == i)[0]
            l, t = PC['l'][big[ii]], PC['t'][big[ii]]
            r_, b_ = l + PC['w'][big[ii]], t + PC['h'][big[ii]]
            gx = np.maximum(0, np.maximum(l[:, None], l[None]) - np.minimum(r_[:, None], r_[None]))
            gy = np.maximum(0, np.maximum(t[:, None], t[None]) - np.minimum(b_[:, None], b_[None]))
            G = np.exp(-(gx * gx + gy * gy) / (sg * sg))
            Hc[ii], Hr[ii] = G @ colh[ii], G @ rowh[ii]
            cutg[ii] = (G @ (cutf[big[ii]] * A[ii])) / (G @ A[ii])
        p_ = (1.0 + 2.0 * _ss(cutg / 0.35))[:, None]
        wc = (Hc / np.maximum(Hc.max(1, keepdims=True), 1e-9)) ** p_ * (Hc > 0)
        wr_ = (Hr / np.maximum(Hr.max(1, keepdims=True), 1e-9)) ** p_ * (Hr > 0)
        ax[big] = (wc @ np.arange(W)) / np.maximum(wc.sum(1), 1e-12)
        ay[big] = (wr_ @ np.arange(H)) / np.maximum(wr_.sum(1), 1e-12)
    az = np.full(n, np.nan)
    sc = np.ones(n)
    multi = {}
    if not user:
        return ax, ay, az, sc, multi
    # 2) 镜头给了钉点：每块按「块里的像素离哪个物体近」取钉点（块内求和，可以相加：切开的两半拿到同一个钉点）
    sub = (slice(0, H, 2), slice(0, W, 2))
    lab_s = lab[sub].ravel()
    id_s = idm[sub].ravel()
    Ys, Xs = np.mgrid[0:H:2, 0:W:2]
    Xs, Ys = Xs.ravel().astype(np.float64), Ys.ravel().astype(np.float64)
    z_s = np.minimum(z[sub].ravel(), 1e3).astype(np.float64)
    for i, cand in user.items():
        idx = np.nonzero(pid == i)[0]
        idx = idx[idx > 0]
        if not len(idx):
            continue
        if len(cand) == 1:
            ax[idx], ay[idx], az[idx], sc[idx] = cand[0, 0], cand[0, 1], cand[0, 2], cand[0, 4]
            continue
        sel = np.nonzero((id_s == i) & (lab_s > 0))[0]
        px = np.concatenate([Xs[sel], cx[idx]])
        py = np.concatenate([Ys[sel], cy[idx]])
        pz = np.concatenate([z_s[sel], PC['zm'][idx]])
        pl = np.concatenate([lab_s[sel], idx])
        m = len(cand)
        logw = _cand_logw(px, py, pz, cand, W, H, fpx, k)
        logw -= logw.max(0, keepdims=True)
        wgt = np.exp(logw)
        wgt /= wgt.sum(0, keepdims=True)
        S = np.stack([np.bincount(pl, weights=wgt[c], minlength=n)[idx] for c in range(m)], axis=1)   # (块, 候选)
        S /= np.maximum(S.sum(1, keepdims=True), 1e-12)
        # 块里只有一个物体：钉点就是它的（不掺别的）。块里有好几个物体（胳膊 = 上臂 + 前臂 + 拳头，中间没线隔开）：
        # 排线逐像素归给最近的那个，各钉各的（关节处排线断开，像一段一段画的）；这一块的线（笔压噪声）用按像素数平均的钉点
        sig = S > 0.002
        one = sig.sum(1) <= 1
        best = np.argmax(S, axis=1)
        for jj in np.nonzero(~one)[0]:
            multi[int(idx[jj])] = cand[sig[jj]]
        ax[idx] = np.where(one, cand[best, 0], S @ cand[:, 0])
        ay[idx] = np.where(one, cand[best, 1], S @ cand[:, 1])
        sc[idx] = np.where(one, cand[best, 4], S @ cand[:, 4])
        zc = cand[:, 2]
        fin = np.isfinite(zc)
        if fin.any():
            Sw = S[:, fin]
            ok = Sw.sum(1) > 0.5
            zb = np.full(len(idx), np.nan)
            zb[ok] = (Sw[ok] @ zc[fin]) / Sw[ok].sum(1)
            az[idx] = np.where(one, zc[best], zb)
    return ax, ay, az, sc, multi


def _id_boxes(idm, ids, Xi, Yi):
    H, W = idm.shape
    i32 = idm.astype(np.int32)
    ch = np.bincount((i32 * W + Xi).ravel(), minlength=256 * W).reshape(256, W)
    rh = np.bincount((i32 * H + Yi).ravel(), minlength=256 * H).reshape(256, H)
    box = {}
    for i in ids:
        i = int(i)
        cx = np.nonzero(ch[i])[0]
        cy = np.nonzero(rh[i])[0]
        if len(cx):
            box[i] = (int(cy[0]), int(cy[-1]) + 1, int(cx[0]), int(cx[-1]) + 1)
    return box


def _zref_local(z, idm, need, box, k, C):
    """弯排线的参照深度（没有钉点深度时）：同一物体附近的平均深度（低分辨率上按物体分开模糊）。
    只看附近：被挡住、出画框只影响挨着的地方，不会让整片排线挪。"""
    H, W = idm.shape
    q = max(1, int(round(8 * k)))
    zs = np.minimum(z[::q, ::q], 1e3).astype(np.float32)
    idsm = idm[::q, ::q]
    hs, ws = zs.shape
    sig = max(1.0, C['zref_sigma'] * H / q)
    pad = int(3 * sig) + 2
    out = np.full((H, W), np.nan, np.float32)
    for i in need:
        if i not in box:
            continue
        y0, y1, x0, x1 = box[i]
        ly0, ly1 = max(0, y0 // q - pad), min(hs, (y1 - 1) // q + 2 + pad)
        lx0, lx1 = max(0, x0 // q - pad), min(ws, (x1 - 1) // q + 2 + pad)
        m = (idsm[ly0:ly1, lx0:lx1] == i).astype(np.float32)
        if m.sum() < 1:
            continue
        num = _blur(zs[ly0:ly1, lx0:lx1] * m, sig)
        den = _blur(m, sig)
        rat = num / np.maximum(den, 1e-6)
        fy0, fx0 = ly0 * q, lx0 * q
        up = cv2.resize(rat, ((lx1 - lx0) * q, (ly1 - ly0) * q), interpolation=cv2.INTER_LINEAR)
        fy1, fx1 = min(H, fy0 + up.shape[0]), min(W, fx0 + up.shape[1])
        up = up[:fy1 - fy0, :fx1 - fx0]
        mm = idm[fy0:fy1, fx0:fx1] == i
        o = out[fy0:fy1, fx0:fx1]
        o[mm] = up[mm]
    return out


# ------------------------------------------------------------------ 受光去噪

def _smooth_light(light, idm, box, tab, k):
    """按物体分开抹顺受光（不跨物体串色），去掉明暗交界的采样麻点。"""
    out = light.copy()
    sig = max(0.7, 1.1 * k)
    pad = int(3 * sig) + 2
    H, W = idm.shape
    for i, (y0, y1, x0, x1) in box.items():
        if tab['fill'][i] in (F_NONE, F_FLOOR, F_WHITE):
            continue
        y0, y1, x0, x1 = max(0, y0 - pad), min(H, y1 + pad), max(0, x0 - pad), min(W, x1 + pad)
        m = idm[y0:y1, x0:x1] == i
        mf = m.astype(np.float32)
        sub = cv2.medianBlur(light[y0:y1, x0:x1], 5)
        num = _blur(sub * mf, sig)
        den = _blur(mf, sig)
        o = out[y0:y1, x0:x1]
        o[m] = (num[m] / np.maximum(den[m], 1e-4))
    return out


def _darkness(L, a, b, c):
    """受光 → 暗度：t_lit 处 0，t_mid 处 0.5，t_dark 处 1，更暗继续往上（涂黑的边界要有坡度才能抗锯齿）。"""
    d1 = 0.5 * (a - L) / np.maximum(a - b, 1e-3)
    d2 = 0.5 + 0.5 * (b - L) / np.maximum(b - c, 1e-3)
    return np.where(L >= b, np.maximum(d1, -1.0), d2).astype(np.float32)


# ------------------------------------------------------------------ 排线：暗度 → 墨

def _layers(D, hA, hB, hC, off=0.0):
    """三层排线 + 合缝 + 涂黑。覆盖率随暗度连续爬升（见文件头的表）。off > 0 整体往暗处推（强调色用）。"""
    Db = D + 0.5 * _ss((D - off - 0.88) / 0.12)                     # 0.88 → 1：所有线渐渐加粗，合上线之间的缝
    a = _cov(Db - (off + 0.02 + 0.72 * (hA - 0.04)))                  # 主排线：0.02→0.38 一根根出现，0.47 全部满宽
    b = _cov(Db - (off + 0.48 + 0.50 * (hB - 0.04)))                  # 交叉：0.48→0.73 出现
    c = _cov(Db - (off + 0.74 + 0.30 * (hC - 0.04)))                  # 第三层：0.74→0.89 出现
    return np.maximum(np.maximum(a, b), np.maximum(c, _cov(D - (1.0 + off))))


def _despeck(ink, mask, k, area):
    """清掉孤立的小墨点（排线头上的碎渣、明暗交界冒出的圆疙瘩）。ink 0..1，原地改。"""
    b = ((ink > 0.5) & mask).astype(np.uint8)
    if not b.any():
        return ink
    n, lab2, st, _ = cv2.connectedComponentsWithStats(b, connectivity=8)
    if n <= 1:
        return ink
    small = (st[:, 4] < area * k * k) & (np.maximum(st[:, 2], st[:, 3]) < 13.0 * k + 2)
    small[0] = False
    if not small.any():
        return ink
    kill = small[lab2]
    near = cv2.dilate(kill.view(np.uint8), np.ones((3, 3), np.uint8)) > 0
    ink[kill | (near & (ink < 0.5) & mask)] = 0.0
    return ink


def _solid(a, k):
    """去掉淡灰的发丝线：一笔线自己最浓处都不到 0.75 的（刚过门槛、只有零点几像素宽），整笔不画；实的线边上的抗锯齿保留。"""
    r = 1 if k < 0.75 else 2
    pk = cv2.dilate(a, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
    return a * np.clip((pk - 0.6) / 0.15, 0, 1)


def _line_kernel(angle_deg, length):
    """沿排线方向的一条线（膨胀用）。"""
    L = max(3, int(length) | 1)
    ker = np.zeros((L, L), np.uint8)
    a = np.radians(angle_deg)
    c = L // 2
    for s in np.linspace(-c, c, 2 * L):
        ker[int(round(c - s * np.sin(a))), int(round(c + s * np.cos(a)))] = 1
    return ker


# ------------------------------------------------------------------ 线

def _crease_far(k, C):
    """转折线还要再隔几个像素比一次朝向（缝两边各往外 d 个像素，即隔 2d+1 个像素）。半尺寸不加（返回空）。
    cfg 里 crease_far 给了（列表）就用给的（对比试验用）。"""
    if C.get('crease_far') is not None:
        return tuple(int(d) for d in C['crease_far'])
    if k < 0.75:
        return ()
    return (2,)                 # 实测（6 帧）：只加隔 5 时 1080p 转折线的量是半尺寸的 0.8–1.4 倍；再加隔 7 就到 1.4–2.4 倍，多了


def _edges(idm, n, tab, lum, shade, seams, AX, AY, Xf, Yf, k, C):
    """在相邻像素之间的缝上找线：返回各累加量（落在缝两边的两个像素上）。"""
    H, W = idm.shape
    keys = ('w', 'x', 'y', 'nx', 'ny', 'ft', 'fn', 'th', 'ww', 'wc', 'ax', 'ay')
    A = {key: np.zeros((H, W), np.float32) for key in keys}
    best = np.zeros((H, W), np.float32)
    owner = np.zeros((H, W), np.uint8)
    cos_t = np.cos(np.radians(C['crease_deg']))
    nz = n[:, :, 2]
    # 离物体边界多远：太薄的东西（刀身、头发丝）和贴着轮廓的地方不画转折线，免得细东西被一串碎点占满
    bd = np.zeros((H, W), np.uint8)
    bd[:, 1:] |= idm[:, 1:] != idm[:, :-1]
    bd[:, :-1] |= idm[:, 1:] != idm[:, :-1]
    bd[1:] |= idm[1:] != idm[:-1]
    bd[:-1] |= idm[1:] != idm[:-1]
    din = cv2.distanceTransform(np.where(bd > 0, 0, 255).astype(np.uint8), cv2.DIST_L2, 3)
    rr = max(2, int(round(3 * k)) + 1)                    # 取附近的最大值 = 这一处东西的半个厚度（沿着细东西不忽有忽无）
    rt = max(4, int(round(10 * k)))                       # 再看大一圈：这东西本身是不是细（细的白东西不让开外轮廓）
    dthk = cv2.dilate(din * (idm > 0), cv2.getStructuringElement(cv2.MORPH_RECT, (2 * rt + 1, 2 * rt + 1)))
    din = cv2.dilate(din, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rr + 1, 2 * rr + 1))) * (idm > 0)
    for s in seams:
        axis, p, q = s['axis'], s['p'], s['q']
        ip, nearp, own, far, zn, adz, diff, jump, same = (s[x] for x in ('ip', 'nearp', 'own', 'far', 'zn', 'adz',
                                                                          'diff', 'jump', 'same'))
        # 1) 物体换了：线归近的那个物体
        outer = tab['bgish'][far] | (adz > 0.25 * zn)
        sp_, sq_ = shade[p], shade[q]
        sh = np.where(nearp, sp_, sq_)
        w_id = (diff & tab['draw'][own]) * np.where(outer, C['w_sil'], C['w_depth']) * tab['outline'][own] * (1 + C['back_k'] * sh)
        # 2) 同一物体，距离突然跳开
        w_dep = jump * C['w_depth'] * tab['outline'][own] * (1 + 0.7 * C['back_k'] * sh)
        # 3) 同一物体，朝向突然转折
        dot = (n[p] * n[q]).sum(-1)
        # 面的交界那个像素的朝向是两边混出来的，相邻两像素只差一半角度 → 再隔一个像素比一次，取较急的
        n2a, n2b = np.empty_like(n[p]), np.empty_like(n[q])
        if axis == 1:
            n2a[:, 1:], n2a[:, 0] = n[:, :-2], n[:, 0]
            n2b[:, :-1], n2b[:, -1] = n[:, 2:], n[:, -1]
            i2a = np.concatenate([idm[:, :1], idm[:, :-2]], axis=1)
            i2b = np.concatenate([idm[:, 2:], idm[:, -1:]], axis=1)
        else:
            n2a[1:], n2a[0] = n[:-2], n[0]
            n2b[:-1], n2b[-1] = n[2:], n[-1]
            i2a = np.concatenate([idm[:1], idm[:-2]], axis=0)
            i2b = np.concatenate([idm[2:], idm[-1:]], axis=0)
        dot2 = (n2a * n2b).sum(-1)
        dot = np.minimum(dot, np.where((i2a == ip) & (i2b == ip), dot2 + 0.03, 1.0))
        # 12-03 1080p：朝向比较的距离按画面高度换算。半尺寸比的是隔 1、隔 3 个像素（= 1080p 的 2、6 个像素）；
        # 1080p 只比 1、3 的话，同一道倒角、圆角摊在两倍的像素上，每一步转得慢一半，转折线检测少一大半（实测只剩半尺寸的 3–6 成）。
        # 所以分辨率高时再比隔 5 个像素（加同样的 0.03 余量）。半尺寸（k < 0.75）不走这里，结果和以前一个像素都不差。
        for d in _crease_far(k, C):
            L_ = W - 1 if axis == 1 else H - 1
            Lfull = W if axis == 1 else H
            ia = np.clip(np.arange(L_) - d, 0, Lfull - 1)
            ib = np.clip(np.arange(L_) + 1 + d, 0, Lfull - 1)
            if axis == 1:
                na, nb_, ia_, ib_ = n[:, ia], n[:, ib], idm[:, ia], idm[:, ib]
            else:
                na, nb_, ia_, ib_ = n[ia], n[ib], idm[ia], idm[ib]
            dd = (na * nb_).sum(-1)
            dot = np.minimum(dot, np.where((ia_ == ip) & (ib_ == ip), dd + 0.03, 1.0))
        cs = np.clip((cos_t - dot) / 0.3, 0, 1) * (same & ~jump)
        thick = np.minimum(din[p], din[q])
        w_cre = cs * C['w_crease'] * tab['crease'][own] * (1 + 0.3 * C['back_k'] * 0.5 * (sp_ + sq_)) \
            * np.clip((thick - 4.5 * k - 2.0) / (2.0 * k), 0, 1)       # 薄东西（半厚不到约 6 像素 @1080p）里不画转折线
        w = (w_id + w_dep + w_cre) * tab['line_k'][own]
        on = w > 0.02
        if not on.any():
            continue
        w = np.where(on, w, 0).astype(np.float32)
        # 线心在缝上；朝向：从近指向远（转折线：指向更朝镜头的一侧）
        if axis == 1:
            mx, my = Xf[p] + 0.5, Yf[p]
            ex, ey = 1.0, 0.0
        else:
            mx, my = Xf[p], Yf[p] + 0.5
            ex, ey = 0.0, 1.0
        is_cre = (w_cre > 0) & (w_id + w_dep <= 0)
        sgn = np.where(is_cre, np.where(nz[q] >= nz[p], 1.0, -1.0), np.where(nearp, 1.0, -1.0)).astype(np.float32)
        lp, lq = lum[p], lum[q]
        ft = np.where(is_cre, 0.5 * (lp + lq), np.where(nearp, lq, lp))     # 线压在什么上（远侧）
        fn = np.where(is_cre, 0.5 * (lp + lq), np.where(nearp, lp, lq))     # 物体自己这一侧
        thn = np.where(nearp, dthk[p], dthk[q])                             # 物体自己这一侧有多厚（半厚，看大一圈）
        axn = np.where(nearp, AX[p], AX[q])
        ayn = np.where(nearp, AY[p], AY[q])
        wc = np.where(is_cre, w, 0)
        for sl in (p, q):
            A['w'][sl] += w
            A['x'][sl] += w * mx
            A['y'][sl] += w * my
            A['nx'][sl] += w * sgn * ex
            A['ny'][sl] += w * sgn * ey
            A['ft'][sl] += w * ft
            A['fn'][sl] += w * fn
            A['th'][sl] += w * thn
            A['ww'][sl] += w * w
            A['wc'][sl] += wc
            A['ax'][sl] += w * axn
            A['ay'][sl] += w * ayn
            b = best[sl]
            up = w > b
            best[sl] = np.where(up, w, b)
            owner[sl] = np.where(up, own, owner[sl])
    return A, owner


def _lines(A, owner, tile, k, C, Xf, Yf):
    """线点 → 线的覆盖度和颜色。"""
    H, W = owner.shape
    line = np.zeros((H, W), np.float32)
    lwht = np.zeros((H, W), np.float32)
    E = A['w'] > 0
    if not E.any():
        return line, lwht
    ys, xs = np.nonzero(E)
    gapk = max(0.0, float(C['gap'])) * k
    mg = int(np.ceil(0.5 * k * float(np.sqrt(A['ww'].max())) * 1.3 + 2 * gapk)) + 12      # 最粗那根线的半宽 + 让开的距离 + 余量
    mg = min(mg, 64)
    y0, y1 = max(0, ys.min() - mg), min(H, ys.max() + mg + 1)
    x0, x1 = max(0, xs.min() - mg), min(W, xs.max() + mg + 1)
    R = (slice(y0, y1), slice(x0, x1))
    ss = max(0.9, 1.3 * k)
    G = {key: _blur(A[key][R], ss) for key in A}
    Er = E[R]
    my_, mx_ = np.nonzero(Er)
    gw = np.maximum(G['w'][my_, mx_], 1e-6)
    cx = G['x'][my_, mx_] / gw
    cy = G['y'][my_, mx_] / gw
    nx = G['nx'][my_, mx_] / gw
    ny = G['ny'][my_, mx_] / gw
    coh = np.sqrt(nx * nx + ny * ny)
    nx, ny = nx / np.maximum(coh, 1e-6), ny / np.maximum(coh, 1e-6)
    ft = G['ft'][my_, mx_] / gw
    fn = G['fn'][my_, mx_] / gw
    th = G['th'][my_, mx_] / gw
    lax = G['ax'][my_, mx_] / gw
    lay = G['ay'][my_, mx_] / gw
    wav = G['ww'][my_, mx_] / gw
    is_cre = (A['w'][R][my_, mx_] - A['wc'][R][my_, mx_]) < 0.02          # 只有转折线经过的点才归「转折线」

    # 收笔变尖 + 去毛刺：大范围里看线点的分布（缩一半算，省时间）
    st = max(2.0, C['taper'] * k)
    f = 2 if k > 0.7 else 1
    Ew = Er.astype(np.float32)
    if f > 1:
        hh, ww_ = (Ew.shape[0] + 1) // 2 * 2, (Ew.shape[1] + 1) // 2 * 2
        pad = lambda a: np.pad(a, ((0, hh - a.shape[0]), (0, ww_ - a.shape[1])))
        dn = lambda a: cv2.resize(pad(a), (ww_ // 2, hh // 2), interpolation=cv2.INTER_AREA)
        e_c = dn(Ew)
        x_c = dn(np.where(Er, Xf[R], 0).astype(np.float32))
        y_c = dn(np.where(Er, Yf[R], 0).astype(np.float32))
    else:
        e_c, x_c, y_c = Ew, np.where(Er, Xf[R], 0).astype(np.float32), np.where(Er, Yf[R], 0).astype(np.float32)
    sc = st / f
    Ge, Gx, Gy = _blur(e_c, sc), _blur(x_c, sc), _blur(y_c, sc)
    iy, ix = np.minimum(my_ // f, Ge.shape[0] - 1), np.minimum(mx_ // f, Ge.shape[1] - 1)
    ge = np.maximum(Ge[iy, ix], 1e-6)
    ox = Gx[iy, ix] / ge - (mx_ + x0)
    oy = Gy[iy, ix] / ge - (my_ + y0)
    endness = np.abs(ox * (-ny) + oy * nx) / (0.8 * st)            # 沿线方向偏到一边 = 靠近线头
    mass = ge * np.sqrt(2 * np.pi) * sc * f / 2.0                 # 一根长直线约为 1（两侧都记了点，缩一半后正好一层），短毛刺远小于 1
    tap = np.clip(1 - endness, 0, 1) ** 0.85 * np.clip((mass - 0.3) / 0.35, 0, 1)   # 短于约 1.2 倍收笔长度的碎点直接消掉

    # 沿线笔压起伏 + 一点点手抖位移（噪声钉在所属那一块的钉点上，随一拍二变化）
    T = tile.shape[0]
    ow = owner[R][my_, mx_]
    rnd = np.random.default_rng(5).random((256, 2)).astype(np.float32) * T
    gx_ = (mx_ + x0 - lax) * 0.45 + rnd[ow, 0]
    gy_ = (my_ + y0 - lay) * 0.45 + rnd[ow, 1]
    nz1 = tile[np.mod(gy_, T).astype(np.int32), np.mod(gx_, T).astype(np.int32), 1]
    nz2 = tile[np.mod(gy_ + T * 0.37, T).astype(np.int32), np.mod(gx_ + T * 0.61, T).astype(np.int32), 1]
    press = 1 - C['press'] / 2 + C['press'] * nz1
    hw = 0.5 * k * wav * tap * press
    shift = (nz2 - 0.5) * 0.9 * k * (coh > 0.35)
    cx = cx + nx * shift
    cy = cy + ny * shift
    lw = np.clip((0.42 - ft) / 0.14 + 0.5, 0, 1)                    # 压在黑上 → 白线
    # 白物体受光一侧贴着黑底：线往外让开，中间留一道细黑缝（黑缝本身盖住物体边上的像素台阶）
    # 细东西（刀身、杖、头发丝，半厚不到约 7 像素 @1080p）不让开：白线就压在边上，读成一根实的白条，不读成三道
    gapm = (~is_cre) * (coh > 0.35) * lw * np.clip((fn - 0.55) / 0.2, 0, 1) * (gapk > 0) \
        * np.clip((th - 6.0 * k) / (3.0 * k), 0, 1)
    gb = gapk * gapm                                                # 黑缝半宽
    off = gapm * (gb + np.maximum(hw, 0.5 * C['w_min'] * k))        # 白线线心往外挪多少

    # 每个像素找最近的线点（外轮廓 / 遮挡线 和 转折线分开找，粗细不互相啃）
    hmin = 0.5 * float(C['w_min']) * k
    reach = min(float((np.maximum(hw, hmin) + off).max()) + 1.6, mg - 2.0) if len(hw) else 0
    lr = np.zeros((y1 - y0, x1 - x0), np.float32)
    wr = np.zeros_like(lr)
    for cls in (False, True):
        sel = is_cre == cls
        if not sel.any():
            continue
        src = np.full(Er.shape, 255, np.uint8)
        src[my_[sel], mx_[sel]] = 0
        dist, lab = cv2.distanceTransformWithLabels(src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        near = dist < reach
        L = lab[near]
        tabn = int(lab.max()) + 1
        own_lab = lab[my_[sel], mx_[sel]]

        def tb(v):
            o = np.zeros(tabn, np.float32)
            o[own_lab] = v[sel]
            return o[L]
        qy, qx = np.nonzero(near)
        dx = qx.astype(np.float32) - (tb(cx) - x0)
        dy = qy.astype(np.float32) - (tb(cy) - y0)
        tnx, tny, tco = tb(nx), tb(ny), tb(coh)
        dn_ = dx * tnx + dy * tny                                     # 沿法向（正 = 往远侧）
        dt_ = np.maximum(np.abs(-dx * tny + dy * tnx) - 1.5, 0)      # 沿线方向各伸 1.5 像素，把检测漏掉的一两个点接上
        coh_ok = tco > 0.35
        h_ = tb(hw)
        o_ = tb(off)
        dl = np.where(coh_ok, np.sqrt((dn_ - o_) ** 2 + dt_ * dt_), np.sqrt(dx * dx + dy * dy))
        # 线要么是一根实的线、要么没有：太细的不画成淡灰（最细按 w_min 画，再细就在很短一段里收掉）
        fade = np.clip((h_ - 0.22 * k) / (0.18 * k), 0, 1)
        cl = np.clip(np.maximum(h_, hmin) - dl + 0.5, 0, 1) * fade
        b_ = tb(gb)
        cb = np.where(b_ > 0.05, np.clip(b_ - np.sqrt(dn_ * dn_ + dt_ * dt_) + 0.5, 0, 1) * fade, 0)
        tot = np.minimum(cl + cb, 1.0)
        white = np.where(tot > 0, tb(lw) * cl / np.maximum(cl + cb, 1e-6), 0)
        old = lr[qy, qx]
        up = tot > old
        wr[qy, qx] = np.where(up, white, wr[qy, qx])
        lr[qy, qx] = np.maximum(old, tot)
    line[R] = lr
    lwht[R] = wr
    return line, lwht


# ------------------------------------------------------------------ 主入口

def ink_frame(P, styles, frame_no=0, cfg=None):
    C = dict(CFG_DEFAULT)
    if cfg:
        C.update(cfg)
    idm = np.ascontiguousarray(P['id'])
    H, W = idm.shape
    k = H / 1080.0
    z = np.minimum(np.nan_to_num(P['z'].astype(np.float32), nan=1e4, posinf=1e4), 1e4)
    n = P['n'].astype(np.float32) * np.float32(1 / 127.0)
    light = np.nan_to_num(P['light'].astype(np.float32), nan=0.0, posinf=4.0, neginf=0.0)
    step = int(frame_no) // max(1, int(C['boil']))
    variant = step % 3
    ids = [int(i) for i in np.unique(idm)]
    tab = _style_tables(styles or {}, ids)
    Xf, Yf, Xi, Yi = _grid(H, W)
    tile = _tile(k, variant, C)
    T = tile.shape[0]
    fill = tab['fill'][idm]
    fpx = float(C['fpx']) if C.get('fpx') else 0.889 * W          # 没给焦距：按 32mm 镜头估

    # ---------- 缝、块、钉点
    seams = _seams(idm, z, tab, C)
    lab, PC = _pieces(idm, z, seams, tab, Xf, Yf)
    user = _parse_anchors(C.get('anchors'))
    cutf = _cut_fraction(PC, lab, seams, tab, H, W)
    pax, pay, paz, psc, multi = _piece_anchors(PC, user, lab, idm, z, H, W, k, C, fpx, cutf)
    # 没分到块的零星像素（切口上接不到邻居的）用这个编号所有块的面积加权平均
    area = PC['area'].copy()
    area[0] = 0
    sid = np.bincount(PC['id'], weights=area, minlength=256)
    idx_ax = np.bincount(PC['id'], weights=area * pax, minlength=256) / np.maximum(sid, 1e-9)
    idx_ay = np.bincount(PC['id'], weights=area * pay, minlength=256) / np.maximum(sid, 1e-9)
    has = lab > 0
    AX = np.where(has, pax.astype(np.float32)[lab], idx_ax.astype(np.float32)[idm])
    AY = np.where(has, pay.astype(np.float32)[lab], idx_ay.astype(np.float32)[idm])
    AXl, AYl = AX, AY                                   # 线的笔压噪声用整块的钉点（沿线连续，接缝处线宽不跳）
    PZ = np.where(has, paz.astype(np.float32)[lab], np.nan)
    PS = np.where(has, psc.astype(np.float32)[lab], 1.0).astype(np.float32)
    if multi:
        AX, AY = AX.copy(), AY.copy()
        for j, cand in multi.items():
            y0, x0 = int(PC['t'][j]), int(PC['l'][j])
            y1, x1 = y0 + int(PC['h'][j]), x0 + int(PC['w'][j])
            mm = lab[y0:y1, x0:x1] == j
            yy, xx = np.nonzero(mm)
            if not len(yy):
                continue
            pzz = np.minimum(z[y0:y1, x0:x1][mm], 1e3).astype(np.float64)
            c = np.argmax(_cand_logw(xx + float(x0), yy + float(y0), pzz, cand, W, H, fpx, k), axis=0)
            for arr, col in ((AX, 0), (AY, 1), (PZ, 2), (PS, 4)):
                sub = arr[y0:y1, x0:x1]
                sub[mm] = cand[c, col]
    box = _id_boxes(idm, ids, Xi, Yi)

    # ---------- 受光：按物体抹顺，再按门槛换成暗度
    Ls = _smooth_light(light, idm, box, tab, k)
    t_lit, t_mid, t_dark = tab['t_lit'][idm], tab['t_mid'][idm], tab['t_dark'][idm]

    tone = np.zeros((H, W), np.float32)     # 有多白（1 白 0 黑）
    acc = np.zeros((H, W), np.float32)      # 强调色的量
    lum = np.zeros((H, W), np.float32)      # 线压在这里时，底子算亮还是算暗（决定线的颜色）
    shade = np.zeros((H, W), np.float32)    # 背光程度（加粗外轮廓）

    hatched = (fill == F_TONE) | (fill == F_BLACK) | (fill == F_ACC) | (fill == F_STONE) | (fill == F_SMOKE)
    tone[fill == F_WHITE] = 1.0
    lum[fill == F_WHITE] = 1.0
    if hatched.any():
        hy, hx = np.nonzero(hatched.any(axis=1))[0], np.nonzero(hatched.any(axis=0))[0]
        R = (slice(hy[0], hy[-1] + 1), slice(hx[0], hx[-1] + 1))
        idr = idm[R]
        fr = fill[R]
        # 参照深度：钉点有深度用钉点的，没有就用同一物体附近的平均深度
        AZr = PZ[R].copy()
        SCr = PS[R]
        need = [i for i in ids if i in box and tab['fill'][i] in (F_TONE, F_BLACK, F_ACC, F_STONE, F_SMOKE)]
        if np.isnan(AZr).any():
            idz = set(np.unique(idr[np.isnan(AZr)]).tolist())
            zl = _zref_local(z, idm, [i for i in need if i in idz], box, k, C)[R]
            AZr = np.where(np.isnan(AZr), zl, AZr)
        if np.isnan(AZr).any():
            zbar = np.bincount(idm.ravel(), weights=np.minimum(z, 1e3).ravel(), minlength=256) / \
                np.maximum(np.bincount(idm.ravel(), minlength=256), 1)
            AZr = np.where(np.isnan(AZr), zbar.astype(np.float32)[idr], AZr)
        zr = z[R]
        rel = (zr - AZr) / np.maximum(AZr, 1e-3)
        bend = C['bend'] * W * 0.3 * np.tanh(rel / 0.3)
        sk = tab['hatch_k'][idr] * SCr
        a = np.radians(tab['hatch'])
        rnd = np.random.default_rng(11).random((256, 4)).astype(np.float32) * T
        dx = Xf[R] - AX[R]
        dy = Yf[R] - AY[R]
        ca, sa = np.cos(a).astype(np.float32)[idr], np.sin(a).astype(np.float32)[idr]
        mxA = np.mod((dx * ca - dy * sa) * sk + rnd[idr, 0], T)
        myA = np.mod((dx * sa + dy * ca + bend) * sk + rnd[idr, 1], T)
        sA = cv2.remap(tile, mxA, myA, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
        hA, noi = sA[:, :, 0], sA[:, :, 1]
        t0 = np.ascontiguousarray(tile[:, :, 0])
        b = a - np.radians(C['cross'])
        cb, sb = np.cos(b).astype(np.float32)[idr], np.sin(b).astype(np.float32)[idr]
        mxB = np.mod((dx * cb - dy * sb) * sk + rnd[idr, 2], T)
        myB = np.mod((dx * sb + dy * cb + bend) * sk + rnd[idr, 3], T)
        hB = cv2.remap(t0, mxB, myB, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
        c3 = a + np.radians(C['cross3'])
        cc, sc_ = np.cos(c3).astype(np.float32)[idr], np.sin(c3).astype(np.float32)[idr]
        mxC = np.mod((dx * cc - dy * sc_) * sk + rnd[idr, 0] * 0.37, T)
        myC = np.mod((dx * sc_ + dy * cc + bend) * sk + rnd[idr, 1] * 0.61, T)
        hC = cv2.remap(t0, mxC, myC, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

        D = _darkness(Ls[R], t_lit[R], t_mid[R], t_dark[R]) + (noi - 0.5) * 0.09   # 明暗分界带一点手抖
        Dc = np.clip(D, 0, 1)
        to = np.zeros_like(D)
        ac = np.zeros_like(D)
        lu = np.zeros_like(D)
        shd = np.clip(D, 0, 1)
        inkR = np.zeros_like(D)                               # tone / stone / accent 的墨（清碎点用）
        mk = np.zeros(D.shape, bool)

        m = fr == F_TONE
        if m.any():
            ink = _layers(D, hA, hB, hC)
            inkR[m] = ink[m]
            mk |= m
            lu[m] = (1 - Dc)[m]
        m = fr == F_STONE
        if m.any():
            # 受光面：白底粗黑线（稀、不交叉）；暗过 t_mid 整面翻黑，黑底上拉白色长线（越暗越少越细）；暗度 1 全黑
            mxS = np.mod((dx * ca - dy * sa) * sk * 0.5 + rnd[idr, 2], T)          # 沿线方向拉长一倍
            myS = np.mod((dx * sa + dy * ca + bend) * sk + rnd[idr, 3] + 0.5 * C['hatch_gap'] * k, T)
            hS = cv2.remap(t0, mxS, myS, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
            lit_ink = _cov(D - (0.04 + 0.6 * (hA - 0.04)))
            flip = _cov(D - 0.5 - 0.08 * (noi - 0.5))
            Dw = (D - 0.5) / 0.5
            white = _cov((1.0 - Dw) - (0.05 + 0.9 * (hS - 0.04))) * (1 - _cov(D - 1.0))
            ink = lit_ink * (1 - flip) + (1 - white) * flip
            inkR[m] = ink[m]
            mk |= m
            lu[m] = (1 - Dc)[m]
        m = fr == F_ACC
        mac = m
        if m.any():
            ink = _layers(D, hA, hB, hC, off=0.2)                    # 强调色比 tone 晚一档变暗：橙色多留一些
            hi = _cov((Ls[R] - t_lit[R] - 0.12) * 3.0 - (0.05 + hB))       # 亮过 t_lit 一截：白线一根根出来
            inkR[m] = ink[m]
            mk |= m
            ac_hi = hi
            lu[m] = (0.75 * (1 - Dc))[m]
        if mk.any():
            inkR = _despeck(_solid(inkR, k), mk, k, C['speck'])
            to[mk] = (1 - inkR)[mk]
            if mac.any():
                ac[mac] = ((1 - inkR) * (1 - ac_hi))[mac]
                to[mac] = ((1 - inkR) * ac_hi)[mac]
        m = fr == F_BLACK
        if m.any():
            # 涂黑，亮处出白排线；亮的地方顺着排线方向往暗处多伸一段（排成贯穿的长线，不是贴着轮廓的一排短钩）
            Wd = (Ls[R] - t_mid[R]) / np.maximum(t_lit[R] + 0.3 - t_mid[R], 1e-3) + (noi - 0.5) * 0.15
            ext = int(C['black_ext'] * C['hatch_len'] * k)
            if ext >= 3:
                # 一块一块地伸（只在自己这一块里伸，不越过轮廓伸进同编号的别的部件）
                Wd = Wd.astype(np.float32)
                ry0, rx0 = R[0].start, R[1].start
                labr = lab[R]
                pcs = np.unique(labr[m & (Wd > 0.1)])
                for j in pcs[pcs > 0].tolist():
                    y0 = max(int(PC['t'][j]), ry0) - ry0
                    x0 = max(int(PC['l'][j]), rx0) - rx0
                    y1 = min(int(PC['t'][j] + PC['h'][j]), R[0].stop) - ry0
                    x1 = min(int(PC['l'][j] + PC['w'][j]), R[1].stop) - rx0
                    mi = labr[y0:y1, x0:x1] == j
                    wi = np.where(mi, Wd[y0:y1, x0:x1], -1.0).astype(np.float32)
                    ker = _line_kernel(float(tab['hatch'][int(PC['id'][j])]), ext)
                    pd = ker.shape[0] // 2
                    wpad = cv2.copyMakeBorder(wi, pd, pd, pd, pd, cv2.BORDER_CONSTANT, value=-1.0)
                    de = cv2.dilate(wpad, ker)[pd:-pd, pd:-pd]
                    sub = Wd[y0:y1, x0:x1]
                    sub[mi] = np.maximum(sub[mi], (de - 0.04)[mi])
            wl_ = _cov(Wd - (0.12 + 1.0 * hA))
            wl_ = _despeck(_solid(wl_, k), m, k, C['speck'])
            to[m] = wl_[m]
            lu[m] = 0.06
        m = fr == F_SMOKE
        if m.any():
            # 烟团：涂黑；受光一侧沿朝向的等值线出几圈白色弧线（像画烟团一圈圈的体积）
            nzs = _blur(np.ascontiguousarray(n[R][:, :, 2]), max(1.0, 2.0 * k))
            arcs = np.zeros_like(D)
            lit = np.clip((Ls[R] - t_mid[R]) / 0.15, 0, 1)
            for lvl, wgt, ph in ((0.55, 1.0, 0.0), (0.74, 0.9, 0.31), (0.9, 0.75, 0.57)):
                fa = nzs - lvl
                gx = cv2.Sobel(fa, cv2.CV_32F, 1, 0, ksize=3) * 0.125
                gy = cv2.Sobel(fa, cv2.CV_32F, 0, 1, ksize=3) * 0.125
                dist = np.abs(fa) / np.maximum(np.sqrt(gx * gx + gy * gy), 1e-4)
                nn = np.mod(noi + ph, 1.0)
                brk = np.clip((np.abs(nn - 0.5) - 0.12) / 0.05, 0, 1) * lit     # 弧线断成几段
                hw_ = 2.1 * k * wgt * brk
                arcs = np.maximum(arcs, np.clip(np.maximum(hw_, 0.6) - dist + 0.5, 0, 1) * np.clip((hw_ - 0.25) / 0.3, 0, 1))
            to[m] = arcs[m]
            lu[m] = 0.0
        hm = hatched[R]
        tone[R][hm] = to[hm]
        acc[R][hm] = ac[hm]
        lum[R][hm] = lu[hm]
        shade[R][hm] = shd[hm]

    # ---------- 线
    A, owner = _edges(idm, n, tab, lum, shade, seams, AXl, AYl, Xf, Yf, k, C)
    line, line_white = _lines(A, owner, tile, k, C, Xf, Yf)

    accent = np.array(C['accent'], np.float32)
    rgb = tone[:, :, None] + acc[:, :, None] * accent
    rgb = np.clip(rgb, 0, 1)
    base_lum = np.clip(tone + acc * 0.55, 0, 1)
    rgb = rgb * (1 - line[:, :, None]) + (line_white * line)[:, :, None]
    return dict(rgb=rgb.astype(np.float32), tone=base_lum, line=line, line_white=line_white)


# ------------------------------------------------------------------ 给写镜头的人：钉点

_SCENE = {}


def _scene_info(ctx):
    """读这个镜头的烘焙数据：每个物体的网格中心和半径、哪些物体焊死在一起（整个镜头里相对位置不变、互相挨着、同编号），
    每组一个参照点（组里最大那个物体的中心）。结果按烘焙目录缓存。"""
    bd = getattr(ctx, 'bake_dir', None) or os.path.join(WORK, 'bake', ctx.name)
    sp = os.path.join(bd, 'static.npz')
    try:
        stamp = (bd, os.path.getmtime(sp), os.path.getmtime(os.path.join(bd, 'frames.npz')))
    except OSError:
        return None
    if stamp in _SCENE:
        return _SCENE[stamp]
    meta = getattr(ctx, 'meta', None)
    if not meta:
        import json
        meta = json.load(open(os.path.join(bd, 'meta.json')))
    fr = getattr(ctx, 'fr', None)
    if fr is None:
        fr = np.load(os.path.join(bd, 'frames.npz'))
    styles = meta.get('styles', {})
    static = np.load(sp)
    xf, vis = np.asarray(fr['xf']), np.asarray(fr['vis'])
    F = xf.shape[0]
    mesh_c = {}
    objs = []
    for k_, od in enumerate(meta['objects']):
        i = int(od['id'])
        st = styles.get(str(i), {}) or {}
        if i == 0 or od.get('glow') or st.get('fill', 'tone') in ('none', 'floor'):
            continue
        if not vis[:, k_].any():
            continue
        if od.get('dyn'):
            dv = np.asarray(fr['dyn__' + od['name']], np.float64)          # (F, V, 3)
            c = dv.mean(1)
            r = np.sqrt(((dv - c[:, None]) ** 2).sum(-1)).max(1)
            objs.append(dict(k=k_, id=i, dyn=True, c=c, r=float(np.max(r[vis[:, k_]])) + 1e-3))
            continue
        key = od['mesh']
        if key not in mesh_c:
            v = np.asarray(static[key + '__v'], np.float64)
            lo, hi = v.min(0), v.max(0)
            vv = v if len(v) <= 4000 else v[np.linspace(0, len(v) - 1, 4000).astype(int)]
            mesh_c[key] = ((lo + hi) / 2, float(np.linalg.norm(hi - lo) / 2), vv)
        cl, rl, vl = mesh_c[key]
        M = xf[:, k_]
        c = np.einsum('fij,j->fi', M[:, :3, :3], cl) + M[:, :3, 3]
        scale = np.linalg.norm(M[:, :3, :3], axis=1).max(1)
        # 正面那一点：镜头里这个物体露在外面的中间位置在哪（取它可见那几帧的中间一帧，网格上朝镜头最突出的点，往里收一点），
        # 记成物体自己坐标系里的固定点。物体转动时钉点跟着它正面的表面走，不是跟着藏在里面的中心走。
        vf = np.nonzero(vis[:, k_])[0]
        fm = int(vf[len(vf) // 2])
        cam_p = np.asarray(fr['cam'])[fm][:3, 3]
        Mi = np.linalg.inv(M[fm])
        cam_l = Mi[:3, :3] @ cam_p + Mi[:3, 3]
        dirl = cam_l - cl
        dirl = dirl / max(np.linalg.norm(dirl), 1e-9)
        sup = vl[np.argmax((vl - cl) @ dirl)]
        fl = cl + 0.8 * dirl * float((sup - cl) @ dirl)
        front = np.einsum('fij,j->fi', M[:, :3, :3], fl) + M[:, :3, 3]
        objs.append(dict(k=k_, id=i, dyn=False, c=c, front=front, cl=cl, r=float(rl * np.max(scale[vis[:, k_]])) + 1e-3))
    # 焊死的分组（只在同编号、都是刚体之间找）
    par = list(range(len(objs)))

    def root(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    by_id = {}
    for j, o in enumerate(objs):
        if not o['dyn']:
            by_id.setdefault(o['id'], []).append(j)
    for i, js in by_id.items():
        if len(js) < 2 or len(js) > 400:
            continue
        inv = {j: np.linalg.inv(xf[:, objs[j]['k']]) for j in js}
        for a_ in range(len(js)):
            ja = js[a_]
            va = vis[:, objs[ja]['k']]
            for b_ in range(a_ + 1, len(js)):
                jb = js[b_]
                both = va & vis[:, objs[jb]['k']]
                if not both.any():
                    continue
                f0 = int(np.argmax(both))
                if np.linalg.norm(objs[ja]['c'][f0] - objs[jb]['c'][f0]) > 1.05 * (objs[ja]['r'] + objs[jb]['r']):
                    continue
                rel = inv[ja][both] @ xf[both][:, objs[jb]['k']]
                if np.abs(rel - rel[0]).max() > 1e-4:
                    continue
                par[root(ja)] = root(jb)
    groups = {}
    for j in range(len(objs)):
        groups.setdefault(root(j), []).append(j)
    G = []
    for js in groups.values():
        rt = max(js, key=lambda j: objs[j]['r'])
        o = objs[rt]
        rp = o['c'] if o['dyn'] else o['front']
        if o['dyn'] or len(js) == 1:
            G.append(dict(id=o['id'], members=[o['k']], ref=rp, vis=vis[:, o['k']].copy(), r=o['r']))
            continue
        # 参照点 = 根物体（组里最大的）的正面点（组是刚体，参照点在组里不动）；根物体看不见的帧，用组里别的物体按固定偏移推算
        ref = np.full((F, 3), np.nan)
        rv = vis[:, o['k']]
        ref[rv] = rp[rv]
        rr = o['r']
        for j in js:
            if j == rt:
                continue
            oj = objs[j]
            both = rv & vis[:, oj['k']]
            f0 = int(np.argmax(both)) if both.any() else None
            if f0 is None:
                continue
            off = np.linalg.inv(xf[f0, oj['k']]) @ np.append(rp[f0], 1.0)
            pts = np.einsum('fij,j->fi', xf[:, oj['k']], off)[:, :3]
            fill_ = np.isnan(ref[:, 0]) & vis[:, oj['k']]
            ref[fill_] = pts[fill_]
            rr = max(rr, float(np.linalg.norm(oj['c'][f0] - o['c'][f0])) + oj['r'])
        G.append(dict(id=o['id'], members=[objs[j]['k'] for j in js], ref=ref, vis=~np.isnan(ref[:, 0]), r=rr))
    # 每组在整个镜头里离镜头的中位距离（推拉镜头时把图样缩放回这个距离）
    cam = np.asarray(fr['cam'])
    for g in G:
        dd = []
        for f in np.nonzero(g['vis'])[0]:
            p = np.linalg.inv(cam[f]) @ np.append(g['ref'][f], 1.0)
            if -p[2] > 0.05:
                dd.append(-p[2])
        g['zmed'] = float(np.median(dd)) if dd else np.nan
    info = dict(groups=G)
    if len(_SCENE) > 4:
        _SCENE.clear()
    _SCENE[stamp] = info
    return info


def scene_anchors(ctx, f, cv, zoom=1.0):
    """镜头 draw 里调：return dict(..., ink=ink.scene_anchors(ctx, f, cv))
    按烘焙数据给每个物体（焊死在一起的算一组）算钉点：参照点投到画面上的位置、深度、大小；推拉镜头时图样跟着缩放（zoom=0 关掉）。
    返回 {'anchors': {编号: [(x, y, z, r, s), ...]}, 'fpx': 焦距像素}，直接当上墨参数用；要再加别的上墨参数：
        ink=dict(ink.scene_anchors(ctx, f, cv), boil=3)
    读不到烘焙数据时返回 {}（上墨退回自动钉点，不报错）。"""
    info = _scene_info(ctx)
    if not info:
        return {}
    out = {}
    pts, keep = [], []
    for g in info['groups']:
        if g['vis'][f] and np.isfinite(g['ref'][f]).all():
            pts.append(g['ref'][f])
            keep.append(g)
    fpx = float(cv.lens) / 36.0 * cv.W
    if not pts:
        return dict(anchors={}, fpx=fpx)
    xy, d = cv.project(np.array(pts))
    for g, (x, y), dz in zip(keep, xy, d):
        if dz <= 0.05 or not (np.isfinite(x) and np.isfinite(y)):
            continue
        s = 1.0
        if zoom and np.isfinite(g['zmed']):
            s = float(np.clip((dz / g['zmed']) ** zoom, 0.6, 1.7))
        out.setdefault(int(g['id']), []).append((float(x), float(y), float(dz), float(g['r']), s))
    return dict(anchors=out, fpx=fpx)


def anchors_px(cv, pts, radius=0.3):
    """自己指定钉点：pts = {编号: 世界坐标点 (3,) 或 点的列表 (N,3)}。
    一个编号给多个点时，每一块按离哪个点近（三维距离，radius 米内算近）钉在哪个点上。
    返回 {'anchors': ..., 'fpx': ...}，用法同 scene_anchors：return dict(..., ink=ink.anchors_px(cv, {2: head, 3: [hair, band]}))"""
    out = {}
    for i, p in pts.items():
        p = np.asarray(p, np.float64).reshape(-1, 3)
        xy, d = cv.project(p)
        rows = [(float(a[0]), float(a[1]), float(b), float(radius), 1.0) for a, b in zip(xy, d) if b > 0.05]
        if rows:
            out[int(i)] = rows
    return dict(anchors=out, fpx=float(cv.lens) / 36.0 * cv.W)


# ------------------------------------------------------------------ 旧接口（第一版的屏幕排线，留着给可能在用的地方）

def hatch_layer(shape, angle, gap, seed, width=1.15, wobble=0.9, min_len=40, max_len=170):
    """一层屏幕坐标的排线：一根根断续的短线，带手抖。返回 (H,W) float32，1 = 有墨。（第一版接口，上墨本身已不用）"""
    h, w = shape
    rng = np.random.default_rng(seed * 7919 + int(angle * 10) + int(gap * 100))
    img = np.zeros((h, w), np.uint8)
    a = np.radians(angle)
    d = np.array([np.cos(a), -np.sin(a)])
    nrm = np.array([np.sin(a), np.cos(a)])
    diag = float(np.hypot(h, w))
    c = np.array([w / 2, h / 2])
    k = -diag / 2
    while k < diag / 2:
        s = -diag / 2 + rng.uniform(0, 30)
        off = k + rng.normal(0, wobble)
        while s < diag / 2:
            ln = rng.uniform(min_len, max_len)
            p0 = c + nrm * off + d * s
            p1 = c + nrm * (off + rng.normal(0, wobble)) + d * (s + ln)
            if -50 < p0[0] < w + 50 or -50 < p1[0] < w + 50:
                cv2.line(img, (int(p0[0] * 16), int(p0[1] * 16)), (int(p1[0] * 16), int(p1[1] * 16)), 255,
                         max(1, int(round(width + rng.uniform(-0.3, 0.3)))), cv2.LINE_AA, 4)
            s += ln + rng.uniform(4, 26)
        k += gap * rng.uniform(0.82, 1.18)
    return img.astype(np.float32) / 255.0
