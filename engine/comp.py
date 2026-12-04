"""合成：墨稿 + 地面线 + 二维特效 + 光层辉光 + 界面字，出最终的一帧。

光单独一层再叠回黑白画面（照参考片）：
  光层 L = Blender 发光物那一层（emit） + 二维画的光效（刀光、火花、拖尾）
  辉光 = L 的多级模糊相加；靠近光的地方把黑白稿染一点强调色；最后把光本身叠上去。

Canvas 是给镜头脚本画二维东西用的画布（会按距离和 Blender 那一帧的深度做遮挡）：
  cv = Canvas(P, cam, lens)
  cv.line3d(p0, p1, width_px, layer='light', color=ACCENT, power=2.0)   # 世界里的一条线
  cv.poly3d(points, widths_px, layer='ink_white')                             # 世界里的一条折线，逐点线宽，可收尖
  cv.disc3d(center, radius_m, layer='light', ...)                             # 世界里的一个面向镜头的圆
  cv.line2d / cv.poly2d / cv.blit(...)                                        # 直接按像素画（不做遮挡）
层：'light' 加到光层（会发光）；'ink_white' / 'ink_black' 是画在墨稿上的白线 / 黑线；'ui' 是最上面的界面层（不受辉光影响）。
"""
import numpy as np
import cv2
import geom as G

from brand import ACCENT


class Canvas:
    def __init__(self, P, cam, lens, accent=ACCENT):
        self.z = P['z']
        self.id = P['id']
        self.H, self.W = self.z.shape
        self.k = self.H / 1080.0
        self.cam, self.lens = np.asarray(cam), float(lens)
        self.accent = np.array(accent, np.float32)
        self.light = np.zeros((self.H, self.W, 3), np.float32)
        self.ink_white = np.zeros((self.H, self.W), np.float32)
        self.ink_black = np.zeros((self.H, self.W), np.float32)
        self.ui = np.zeros((self.H, self.W, 4), np.float32)      # 预乘前的 RGBA

    # ---- 投影
    def project(self, pts):
        return G.project(self.cam, self.lens, (self.W, self.H), pts)

    def px_per_m(self, depth):
        """离镜头 depth 米处，1 米等于多少像素。"""
        return self.lens / 36.0 * self.W / max(depth, 1e-3)

    # ---- 内部：把一张 0..1 的蒙版落到某一层
    def _put(self, mask, layer, color=None, power=1.0):
        if layer == 'light':
            c = self.accent if color is None else np.array(color, np.float32)
            self.light += mask[:, :, None] * c * power
        elif layer == 'ink_white':
            self.ink_white = np.maximum(self.ink_white, mask * min(power, 1.0))
        elif layer == 'ink_black':
            self.ink_black = np.maximum(self.ink_black, mask * min(power, 1.0))
        elif layer == 'ui':
            c = np.ones(3, np.float32) if color is None else np.array(color, np.float32)
            a = mask * min(power, 1.0)                    # 标准的「上盖」合成（颜色不预乘）
            da = self.ui[:, :, 3]
            na = a + da * (1 - a)
            self.ui[:, :, :3] = (c * a[:, :, None] + self.ui[:, :, :3] * (da * (1 - a))[:, :, None]) / np.maximum(na, 1e-6)[:, :, None]
            self.ui[:, :, 3] = na
        else:
            raise ValueError(layer)

    def _occlude(self, mask, depth, bias=0.06):
        """只留下没被场景挡住的部分：场景那一像素比这东西更远才画。"""
        return mask * (self.z > depth - bias)

    # ---- 三维：线、折线、圆
    def poly3d(self, pts, widths_px, layer='light', color=None, power=1.0, occlude=True, world_width=False):
        """widths_px 逐点线宽（像素）；world_width=True 时按米算、随远近缩放。"""
        pts = np.asarray(pts, np.float64).reshape(-1, 3)
        n = len(pts)
        if n < 2:
            return
        w = np.broadcast_to(np.asarray(widths_px, np.float64), (n,)).copy()
        xy, d = self.project(pts)
        if world_width:
            w = w * self.lens / 36.0 * self.W / np.maximum(d, 1e-3)
        m = np.zeros((self.H, self.W), np.uint8)
        dep = np.full((self.H, self.W), 1e9, np.float32) if occlude else None
        for i in range(n - 1):
            if d[i] <= 0.05 or d[i + 1] <= 0.05:
                continue
            a, b = xy[i], xy[i + 1]
            if max(abs(a[0]), abs(b[0])) > 6 * self.W or max(abs(a[1]), abs(b[1])) > 6 * self.H:
                continue
            ww = max(1, int(round((w[i] + w[i + 1]) / 2)))
            if (w[i] + w[i + 1]) / 2 < 0.35:
                continue
            seg = np.zeros((self.H, self.W), np.uint8) if occlude else m
            cv2.line(seg, (int(a[0] * 16), int(a[1] * 16)), (int(b[0] * 16), int(b[1] * 16)), 255, ww, cv2.LINE_AA, 4)
            if occlude:
                segf = seg > 0
                dm = (d[i] + d[i + 1]) / 2
                ok = segf & (self.z > dm - 0.06)
                m[ok] = np.maximum(m[ok], seg[ok])
        self._put(m.astype(np.float32) / 255.0, layer, color, power)

    def line3d(self, p0, p1, width_px, layer='light', color=None, power=1.0, occlude=True, world_width=False):
        self.poly3d([p0, p1], [width_px, width_px], layer, color, power, occlude, world_width)

    def disc3d(self, center, radius_m, layer='light', color=None, power=1.0, occlude=True, soft=0.0, ring=0.0):
        """面向镜头的圆。soft>0 边缘虚化（0..1 占半径的比例）；ring>0 只画圆环（环宽占半径的比例）。"""
        xy, d = self.project([center])
        if d[0] <= 0.05:
            return
        r = radius_m * self.px_per_m(d[0])
        if r < 0.4 or r > 4 * self.W:
            return
        x0, x1 = int(max(0, xy[0, 0] - r - 2)), int(min(self.W, xy[0, 0] + r + 3))
        y0, y1 = int(max(0, xy[0, 1] - r - 2)), int(min(self.H, xy[0, 1] + r + 3))
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1]
        rr = np.hypot(xx - xy[0, 0], yy - xy[0, 1]) / r
        if soft > 0:
            a = np.clip((1 - rr) / soft, 0, 1)
        else:
            a = np.clip((1 - rr) * r + 0.5, 0, 1)
        if ring > 0:
            a = a * np.clip((rr - (1 - ring)) * r + 0.5, 0, 1)
        m = np.zeros((self.H, self.W), np.float32)
        m[y0:y1, x0:x1] = a
        if occlude:
            m = self._occlude(m, d[0])
        self._put(m, layer, color, power)

    # ---- 二维：按像素画
    def poly2d(self, xy, widths_px, layer='ink_white', color=None, power=1.0):
        xy = np.asarray(xy, np.float64).reshape(-1, 2)
        w = np.broadcast_to(np.asarray(widths_px, np.float64), (len(xy),))
        m = np.zeros((self.H, self.W), np.uint8)
        for i in range(len(xy) - 1):
            ww = (w[i] + w[i + 1]) / 2
            if ww < 0.35:
                continue
            cv2.line(m, (int(xy[i, 0] * 16), int(xy[i, 1] * 16)), (int(xy[i + 1, 0] * 16), int(xy[i + 1, 1] * 16)), 255,
                     max(1, int(round(ww))), cv2.LINE_AA, 4)
        self._put(m.astype(np.float32) / 255.0, layer, color, power)

    def line2d(self, a, b, width_px, layer='ink_white', color=None, power=1.0):
        self.poly2d([a, b], [width_px, width_px], layer, color, power)

    def blit(self, mask, layer='ui', color=None, power=1.0):
        """直接贴一张 (H,W) 的 0..1 蒙版。"""
        self._put(mask.astype(np.float32), layer, color, power)

    def blit_rgba(self, rgba, x=0, y=0):
        """把一张 RGBA（0..1 浮点或 0..255 整数，没预乘）贴到界面层，左上角在 (x, y)。"""
        a = rgba.astype(np.float32)
        if a.max() > 1.5:
            a = a / 255.0
        h, w = a.shape[:2]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.W, x + w), min(self.H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        src = a[y0 - y:y1 - y, x0 - x:x1 - x]
        al = src[:, :, 3:4]
        dst = self.ui[y0:y1, x0:x1]
        da = dst[:, :, 3:4]
        na = al + da * (1 - al)
        dst[:, :, :3] = (src[:, :, :3] * al + dst[:, :, :3] * da * (1 - al)) / np.maximum(na, 1e-6)
        dst[:, :, 3:4] = na


def floor_grid(cv_, floor_id, extent=40, step=1.0, power=0.5, fade=26.0, width=1.0, major=5):
    """地面网格：世界里 z=0 平面上的线，只画在地面像素上，远处渐隐，每 major 格一条粗线。"""
    H, W = cv_.H, cv_.W
    g = np.zeros((H, W), np.uint8)
    n = int(extent / step)
    for k in range(-n, n + 1):
        thick = max(1, int(round(width * cv_.k * (1.8 if k % major == 0 else 1.0))))
        for a, b in (((k * step, -extent, 0), (k * step, extent, 0)), ((-extent, k * step, 0), (extent, k * step, 0))):
            pts = np.linspace(a, b, 96)
            xy, d = cv_.project(pts)
            ok = d > 0.3
            for i in range(len(pts) - 1):
                if ok[i] and ok[i + 1]:
                    p, q = xy[i], xy[i + 1]
                    if max(abs(p[0]), abs(q[0])) > 4 * W or max(abs(p[1]), abs(q[1])) > 4 * H:
                        continue
                    cv2.line(g, (int(p[0] * 16), int(p[1] * 16)), (int(q[0] * 16), int(q[1] * 16)), 255, thick, cv2.LINE_AA, 4)
    m = g.astype(np.float32) / 255.0 * (cv_.id == floor_id) * np.clip(1.25 - cv_.z / fade, 0, 1) * power
    cv_.ink_white = np.maximum(cv_.ink_white, m)


def bloom(L, k=1.0):
    out = L.copy()
    for s, w in ((5, 0.55), (14, 0.45), (36, 0.38), (90, 0.28)):
        out += cv2.GaussianBlur(L, (0, 0), s * k) * w
    return out


def compose(inked_rgb, P, cv_, cfg=None):
    """墨稿 + 画布各层 + 光层 → 最终一帧（uint8 BGR）。"""
    c = dict(glow=1.15, tint=0.55, vignette=0.28, grain=0.035, seed=0, flash=0.0, invert=0.0)
    if cfg:
        c.update(cfg)
    H, W = inked_rgb.shape[:2]
    k = H / 1080.0
    img = inked_rgb.astype(np.float32).copy()
    img = np.maximum(img, cv_.ink_white[:, :, None])
    img = img * (1 - cv_.ink_black[:, :, None])
    if c['invert'] > 0:                                   # 冲击帧：黑白反转
        img = img * (1 - c['invert']) + (1 - img) * c['invert']
    L = np.nan_to_num(P['emit'].astype(np.float32)) + cv_.light
    B = bloom(L, k)
    lum = B.max(axis=2, keepdims=True)
    tint = 1 - np.exp(-lum * c['tint'])                   # 靠近光的地方，白色部分染上光的颜色
    hue = B / np.maximum(lum, 1e-4)
    img = img * ((1 - tint) + tint * (0.35 + 0.65 * hue))
    img = 1 - (1 - img) * np.exp(-B * c['glow'])          # 光本身叠上去（屏幕混合，亮处自然过曝发白）
    if c['flash'] > 0:
        img = img + (1 - img) * c['flash']
    if c['vignette'] > 0:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
        img *= (1 - c['vignette'] * np.clip(r2 - 0.35, 0, 1.6) / 1.6)[:, :, None]
    if c['grain'] > 0:
        rng = np.random.default_rng(c['seed'])
        img += (rng.random((H // 2 + 1, W // 2 + 1)).astype(np.float32).repeat(2, 0).repeat(2, 1)[:H, :W, None] - 0.5) * c['grain']
    a = cv_.ui[:, :, 3:4]
    img = img * (1 - a) + cv_.ui[:, :, :3] * a
    return (np.clip(img, 0, 1)[:, :, ::-1] * 255 + 0.5).astype(np.uint8)
