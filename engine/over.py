"""界面和上屏的字（over = 叠在画面最上面的东西）。

这条片要让人一眼看出「游戏世界里闯关、打怪、升级」，界面是主要手段；但它是漫画墨线风，所以：
- 只用三种颜色：黑 BLACK、白 WHITE、品牌色 ACC（默认柿子橙，来自 brand.ACCENT）。
- 边缘带手绘毛糙：字和框都先算「每个像素到边有多远」，再用固定种子的噪声啃边；题字再加干笔的丝（飞白）和溅墨点。
- 不做圆角渐变：色块一律是斜切的平行四边形，深浅用排线而不是灰。

用法（镜头的 draw 里，cv 是 comp.Canvas）：
  import over as O
  O.corners(cv, f)
  O.status_card(cv, f - 26, name='柿子', level=[(0, 7), (50, 8, 0)], hp=[(0, .9), (36, .62)], exp=[(0, .35)])
  O.damage(cv, f - 50, 128, pos=(2.7, .25, 1.6), offset=O.scatter(0))
  cfg.update(O.level_up(cv, f - 74, sub='Lv.7 → Lv.8'))  # 返回合成参数建议（冲击帧的 flash），并进 draw 的返回值

摆位（写镜头时要自己挑的，模块不替你挑）
- 大字（片名、关卡牌、Boss 登场、LEVEL UP、拟声字）放在主体的头和身子以外：先看一眼主角在画面哪儿再定 xy / y。
- LEVEL UP 的放射线和冲击环默认绕开主角（编号 2–19），别的主体用 clear / clear_pos / clear_near 指定。
- 同一块画面上的元素在时间上错开（片名退完再进关卡牌；Boss 登场墨带退完、伤害数字和连击数消失后再升级）。
- 拟声字默认魏碑简体（weibei_sc）。行楷单字容易读错（「斩」像「新」），用行楷先出 1080p 原大看一眼。

约定
- t = 这个元素出现后过了几帧（24 帧每秒）；t < 0 或演完了就什么都不画。所有时长参数也按帧。
- 尺寸参数一律按 1080p 像素写，内部乘 cv.k（半尺寸出图比例不变）。手机看 1080p，最小字高不低于 28 像素。
- 屏幕位置 xy 一律是画面比例 (0..1, 0..1)；世界位置 pos 是三维点（米），内部用 cv.project 落到画面。
- 界面画进 cv.ui（不受辉光）；要发光的部分（glow 参数）把同样的形状另加一份到 cv.light。
- 数值轨（血、经验、等级）：一个数 = 不变；或 [(帧, 值), ...] / [(帧, 值, 过渡帧数), ...]：
  到那一帧开始从当时的值缓到新值，过渡帧数 0 = 瞬间跳。帧和 t 用同一个起点。
- 排好的字图、静态框图都进缓存（同样参数不重复排）；随机数一律固定种子，同一帧出两次一模一样。
"""
import os
from pathlib import Path
import zlib
from collections import OrderedDict
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
import comp
from brand import ACCENT, TITLE_HOT
from paths import PROJECT

BLACK = (0.02, 0.02, 0.02)
WHITE = (1.0, 1.0, 1.0)
ACC = tuple(float(c) for c in ACCENT)

# ---------------------------------------------------------------- 字体表
_A8 = '/System/Library/AssetsV2/com_apple_MobileAsset_Font8/'
FONTS = {
    # 名字: (文件, ttc 里第几个字面, 用途)
    'xingkai': (_A8 + '13b8ce423f920875b28b551f9406bf1014e0a656.asset/AssetData/Xingkai.ttc', 0, '行楷 SC 粗：题字、拟声字、关卡名'),
    'xingkai_light': (_A8 + '13b8ce423f920875b28b551f9406bf1014e0a656.asset/AssetData/Xingkai.ttc', 2, '行楷 SC 细'),
    'weibei': (_A8 + 'c4f5f063cf47a2009786f645b423c09ea75666b8.asset/AssetData/WeibeiTC-Bold.otf', 0,
               '魏碑繁体：缺「斩轰击杀级连选闯题验关」等简体字，缺字先退到 weibei_sc（同一种字形）'),
    'weibei_sc': (_A8 + 'c745f84f5eb15b1f594d3769dc86146fccee61ff.asset/AssetData/WeibeiSC-Bold.otf', 0,
                  '魏碑简体：拟声字默认用它（「斩」不会读成「新」），常用简体字都有'),
    'pingfang': (_A8 + '86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc', 11, '苹方 SC 中粗：兜底'),
    'pingfang_medium': (_A8 + '86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc', 7, '苹方 SC 中'),
    'hiragino': ('/System/Library/Fonts/Hiragino Sans GB.ttc', 2, '冬青黑 W6：界面里的中文'),
    'lanting': (_A8 + 'f14049099a04e570b893c01d9a4cd71f87c9e8d8.asset/AssetData/Lantinghei.ttc', 2, '兰亭黑 SC 特粗'),
    'impact': ('/System/Library/Fonts/Supplemental/Impact.ttf', 0, '数字、LEVEL UP'),
    'din': ('/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf', 0, '窄体英文数字：标签'),
    'menlo': ('/System/Library/Fonts/Menlo.ttc', 1, '等宽粗体：技能名、代码味的小字'),
}
FALLBACK = ('pingfang', 'hiragino')      # 逐字找不到字形时依次退到这里
ALT = {'weibei': ('weibei_sc',)}         # 某个字体缺字时，先退到同一种字形的另一个文件，再退到 FALLBACK
HERO_IDS = tuple(range(2, 20))           # ids.py 里主角的编号段（LEVEL UP 放射线默认避开它）

_fonts, _said = {}, set()


def _say(key, msg):
    if key not in _said:
        _said.add(key)
        print('[over] ' + msg)


# 保留 FONTS 原表供旧调用读取；每个名字的实际查找顺序放在 FONT_CANDIDATES。
# 原文件、原 TTC 字面始终第一，已安装原字体时不改变任何排字结果。
_FONT_DIRS = [
    Path('/System/Library/Fonts'), Path('/System/Library/Fonts/Supplemental'),
    Path('/Library/Fonts'), Path.home() / 'Library' / 'Fonts', PROJECT / 'fonts',
]
_FONT_DIRS.extend(Path(p).expanduser() for p in os.environ.get('INKLINE_FONT_DIR', '').split(os.pathsep) if p)
_SYSTEM_FONT_DIRS = [
    Path('/usr/share/fonts'), Path('/usr/local/share/fonts'),
    Path.home() / '.local' / 'share' / 'fonts', Path.home() / '.fonts',
    Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts',
]
_CJK_CANDIDATES = [
    ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 0),
    ('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', 0),
    ('/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc', 0),
    ('/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc', 0),
    (str(_SYSTEM_FONT_DIRS[-1] / 'msyh.ttc'), 0),
    (str(_SYSTEM_FONT_DIRS[-1] / 'msyhbd.ttc'), 0),
]


def _font_candidates(name):
    path, idx = FONTS[name][:2]
    basename = Path(path).name
    candidates = [(path, idx)]
    for folder in _FONT_DIRS:
        candidates.append((str(folder / basename), idx))
        # 项目字体也可用表里的短名字命名；单字体文件使用第 0 个字面。
        candidates.extend((str(folder / (name + suffix)), 0) for suffix in ('.ttf', '.otf', '.ttc'))
    candidates.extend(_CJK_CANDIDATES)
    return tuple(dict.fromkeys(candidates))


FONT_CANDIDATES = {name: _font_candidates(name) for name in FONTS}
_font_files = {}


def _loadable(path, idx):
    if not os.path.isfile(path):
        return False
    try:
        ImageFont.truetype(path, 16, index=idx)
        return True
    except (OSError, ValueError):
        return False


def _available_chinese_font():
    """最后兜底：在常见字体目录里找真正包含中文字形的可加载字体。"""
    for folder in dict.fromkeys(_FONT_DIRS + _SYSTEM_FONT_DIRS):
        if not folder.is_dir():
            continue
        for base, dirs, files in os.walk(folder):
            dirs.sort()
            for filename in sorted(files):
                if Path(filename).suffix.lower() not in ('.ttf', '.otf', '.ttc', '.otc'):
                    continue
                path = str(Path(base) / filename)
                try:
                    f = ImageFont.truetype(path, 32, index=0)
                    glyph = _gmask(f, '中')
                    absent = _gmask(f, '\U0010FFFD')
                    if glyph.size and glyph.max() > 0 and not (glyph.shape == absent.shape and np.array_equal(glyph, absent)):
                        return path, 0
                except (OSError, ValueError):
                    continue
    return None, 0


def _font_file(name):
    """字体名 → (文件, 序号)；候选都缺失时寻找本机任意中文字体。"""
    if name not in FONTS:
        _say(('name', name), '不认识的字体名 %s，使用中文备用字体' % name)
        name = 'pingfang'
    if name in _font_files:
        return _font_files[name]
    primary = FONTS[name][:2]
    candidates = FONT_CANDIDATES[name]
    for candidate in candidates:
        if _loadable(*candidate):
            if candidate != primary:
                _say(('file', name), '字体 %s 不可用，改用 %s' % (name, Path(candidate[0]).name))
            _font_files[name] = candidate
            return candidate
    # 原本的逐字备用链也参与文件级兜底，避免只有苹果资源字体时漏掉。
    for fallback in FALLBACK:
        for candidate in FONT_CANDIDATES[fallback]:
            if _loadable(*candidate):
                _say(('file', name), '字体 %s 不可用，改用 %s' % (name, Path(candidate[0]).name))
                _font_files[name] = candidate
                return candidate
    candidate = _available_chinese_font()
    if candidate[0] is None:
        _say(('file', name), '找不到可用中文字体；临时使用 Pillow 默认字体，中文可能显示方框，请在工程 fonts 目录提供字体')
    else:
        _say(('file', name), '字体 %s 不可用，改用 %s' % (name, Path(candidate[0]).name))
    _font_files[name] = candidate
    return candidate


def _font(name, size):
    size = max(4, int(round(size)))
    key = (name, size)
    f = _fonts.get(key)
    if f is None:
        path, idx = _font_file(name)
        f = ImageFont.truetype(path, size, index=idx) if path else ImageFont.load_default(size=size)
        _fonts[key] = f
    return f


_glyph_ok, _notdef = {}, {}


def _gmask(f, ch):
    m = f.getmask(ch)
    w, h = m.size
    if w * h == 0:
        return np.zeros((0, 0), np.uint8)
    return np.array(m, np.uint8).reshape(h, w)


def has_glyph(name, ch):
    """这个字体有没有这个字的字形（缺字时 PIL 会画方框或空白，跟「肯定没有的字」画出来一样就算缺）。"""
    if ch.isspace():
        return True
    key = (name, ch)
    if key not in _glyph_ok:
        f = _font(name, 64)
        if name not in _notdef:
            _notdef[name] = [_gmask(f, c) for c in ('\U000F0000', '\U0010FFFD', '￿')]
        m = _gmask(f, ch)
        ok = m.size > 0 and m.max() > 0 and not any(m.shape == t.shape and np.array_equal(m, t) for t in _notdef[name])
        _glyph_ok[key] = ok
    return _glyph_ok[key]


def missing(s, font):
    """这串字里，这个字体缺哪些字（不做兜底）。镜头里换字前可以先测。"""
    return ''.join(sorted(set(c for c in s if not has_glyph(font, c))))


def _chain(font):
    names = []
    for n in ([font] if isinstance(font, str) else list(font)):
        for m in (n,) + ALT.get(n, ()):
            if m not in names:
                names.append(m)
    return tuple(names) + tuple(n for n in FALLBACK if n not in names)


def _is_latin(ch):
    return ch.isascii() and not ch.isspace()


def _whole(chain, s, latin=None):
    """整串换字体：链上第一个「这串字全都有」的字体排到最前（有一个字缺就整串换下一个，免得一个词里混两种字体）。
    latin 给了的话，英文数字不算（它们走 latin 字体）。都凑不齐就原样返回（逐字退）。"""
    need = [c for c in s if not c.isspace() and not (latin and _is_latin(c))]
    for n in chain:
        if all(has_glyph(n, c) for c in need):
            if n != chain[0]:
                _say(('whole', s, chain[0]), '「%s」在 %s 里缺字，整串换成 %s' % (s, chain[0], n))
            return (n,) + tuple(x for x in chain if x != n)
    return chain


def _pick(chain, ch):
    for n in chain:
        if has_glyph(n, ch):
            return n
    _say(('glyph', ch), '所有字体都没有「%s」的字形，使用备用字体排字（可能是方框）' % ch)
    return 'pingfang'


def check_fonts(s='柿子闯关斩轰破杀击选题荒原第关空白页升级暴击连击经验LEVEL UP+128 EXP/daily-create'):
    """打印每个字体：文件在不在、这串字缺哪些。"""
    for n, (_, _, use) in FONTS.items():
        path, idx = _font_file(n)
        ok = path is not None
        print('%-16s %-4s 缺：%-24s %s' % (n, '在' if ok else '不在', missing(s, n) if ok else '-', use))


# ---------------------------------------------------------------- 缓存
_CACHE = OrderedDict()
_CACHE_BYTES = [0]
_CACHE_MAX = 160 * 1024 * 1024


def _cget(key):
    v = _CACHE.get(key)
    if v is not None:
        _CACHE.move_to_end(key)
    return v


def _cput(key, v):
    nb = sum(x.nbytes for x in v.values()) if isinstance(v, dict) else v.nbytes
    _CACHE[key] = v
    _CACHE_BYTES[0] += nb
    while _CACHE_BYTES[0] > _CACHE_MAX and len(_CACHE) > 1:
        _, old = _CACHE.popitem(last=False)
        _CACHE_BYTES[0] -= sum(x.nbytes for x in old.values()) if isinstance(old, dict) else old.nbytes
    return v


def _hk(v):
    """把参数变成能当缓存键的东西。"""
    if isinstance(v, dict):
        return tuple(sorted((k, _hk(x)) for k, x in v.items()))
    if isinstance(v, (list, tuple, np.ndarray)):
        return tuple(_hk(x) for x in v)
    if isinstance(v, (float, np.floating)):
        return round(float(v), 3)
    return v


# ---------------------------------------------------------------- 小工具：缓动、关键帧、噪声
def _c01(x):
    return float(np.clip(x, 0.0, 1.0))


def _span(t, a, b):
    """t 从 a 走到 b：0 → 1。"""
    return _c01((t - a) / max(b - a, 1e-6))


def _eo(x, p=3.0):
    return 1 - (1 - _c01(x)) ** p


def _ei(x, p=3.0):
    return _c01(x) ** p


def _eio(x):
    x = _c01(x)
    return x * x * (3 - 2 * x)


def _keys(t, pts):
    """关键帧线性插值：pts = [(帧, 值), ...]，两头夹住。"""
    if t <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts[:-1], pts[1:]):
        if t <= b:
            return va + (vb - va) * (t - a) / max(b - a, 1e-6)
    return pts[-1][1]


def _shake(seed, t, amp):
    """逐帧抖动的偏移（像素），固定种子。"""
    r = np.random.default_rng(int(seed) * 7919 + int(t) * 31 + 7)
    return r.uniform(-1, 1, 2) * amp


def _track(tr, t, dur=8.0, ease=_eo, instant=False):
    """数值轨求值（见文件头）。instant=True：所有跳变都按瞬间算（取「目标值」）。"""
    if tr is None:
        return 0.0
    if np.isscalar(tr):
        return float(tr)
    keys = sorted([tuple(k) for k in tr], key=lambda k: k[0])
    a = b = float(keys[0][1])
    f0, d0 = keys[0][0], 0.0

    def seg(a, b, f, d, tt):
        if d <= 0 or tt >= f + d:
            return b
        return a + (b - a) * ease((tt - f) / d)
    for k in keys[1:]:
        if t < k[0]:
            break
        a = seg(a, b, f0, d0, k[0])
        b, f0 = float(k[1]), k[0]
        d0 = 0.0 if instant else (float(k[2]) if len(k) > 2 else float(dur))
    return seg(a, b, f0, d0, t)


def _track_step(tr, t):
    """数值轨取「最近一次跳到的值」和「那次跳变过去了几帧」（等级这类不缓动的数）。"""
    if np.isscalar(tr):
        return tr, 1e9, None
    keys = sorted([tuple(k) for k in tr], key=lambda k: k[0])
    v, since, prev = keys[0][1], 1e9, None
    for k in keys[1:]:
        if t >= k[0]:
            prev, v, since = v, k[1], t - k[0]
    return v, since, prev


def _noise(h, w, scale, seed):
    """平滑噪声 0..1：特征尺寸约 scale 像素（跟图多大无关）。"""
    scale = max(1.5, float(scale))
    rng = np.random.default_rng(int(seed) & 0x7fffffff)
    sh = (max(2, int(h / scale) + 3), max(2, int(w / scale) + 3))
    small = rng.random(sh, dtype=np.float32)
    big = cv2.resize(small, (int(sh[1] * scale), int(sh[0] * scale)), interpolation=cv2.INTER_CUBIC)
    return np.clip(big[:h, :w], 0, 1)


def _fbm(h, w, scale, seed):
    """两层噪声叠起来，-1..1。"""
    v = 0.68 * _noise(h, w, scale, seed) + 0.32 * _noise(h, w, scale * 0.37, seed + 101)
    return np.clip((v - 0.5) * 2.8, -1, 1)


def _streak(h, w, along, across, angle, seed):
    """沿 angle（度）方向拉长的丝状噪声 0..1：干笔的飞白。"""
    rng = np.random.default_rng(int(seed) & 0x7fffffff)
    along, across = max(2.0, along), max(1.0, across)
    if abs(angle) < 0.01:
        rows, cols = max(2, int(h / across) + 3), max(2, int(w / along) + 3)
        small = rng.random((rows, cols), dtype=np.float32)
        big = cv2.resize(small, (int(cols * along), int(rows * across)), interpolation=cv2.INTER_CUBIC)
        return np.clip(big[:h, :w], 0, 1)
    D = int(np.ceil(np.hypot(h, w))) + 4
    rows, cols = max(2, int(D / across) + 3), max(2, int(D / along) + 3)
    small = rng.random((rows, cols), dtype=np.float32)
    big = cv2.resize(small, (int(cols * along), int(rows * across)), interpolation=cv2.INTER_CUBIC)
    big = np.pad(big, ((0, max(0, D - big.shape[0])), (0, max(0, D - big.shape[1]))), mode='reflect')[:D, :D]
    M = cv2.getRotationMatrix2D((D / 2, D / 2), angle, 1.0)
    rot = cv2.warpAffine(big, M, (D, D), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    y0, x0 = (D - h) // 2, (D - w) // 2
    return np.clip(rot[y0:y0 + h, x0:x0 + w], 0, 1)


def _sd(b):
    """二值图 → 到边的距离（像素）：里面为正、外面为负。"""
    b = (b > 0).astype(np.uint8)
    din = cv2.distanceTransform(b, cv2.DIST_L2, 5)
    dout = cv2.distanceTransform(1 - b, cv2.DIST_L2, 5)
    return din - dout


def _hatch(h, w, gap, width, angle, seed, wobble=0.35, broken=0.0, offset=None):
    """排线蒙版 0..1：angle 是线的方向（度，0 = 横线，45 = 「/」）；width 可以是逐像素的数组（做浓淡）。"""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.radians(angle)
    u = xx * np.sin(a) + yy * np.cos(a)
    if wobble > 0:
        u = u + (_noise(h, w, gap * 5, seed) - 0.5) * 2 * wobble * gap
    off = np.random.default_rng(seed).uniform(0, 1) if offset is None else offset
    ph = np.mod(u / gap + off, 1.0)
    d = np.abs(ph - 0.5) * gap
    m = np.clip(np.asarray(width, np.float32) * 0.5 - d + 0.5, 0, 1)
    if broken > 0:
        g = _streak(h, w, gap * 9, gap * 0.9, angle, seed + 3)
        m = m * np.clip((g - broken * 0.55) * 8, 0, 1)
    return m


def _over(rgb, a, color, m):
    """把一层颜色按蒙版 m 叠到 (rgb, a) 上（不预乘的 RGBA，原地改）。"""
    m = np.asarray(m, np.float32)
    na = m + a * (1 - m)
    keep = a * (1 - m)
    c = np.asarray(color, np.float32)
    rgb[...] = (c * m[..., None] + rgb * keep[..., None]) / np.maximum(na, 1e-6)[..., None]
    a[...] = na


def _down(rgb, a, ss, crop=True, margin=2):
    """超采样 → 原尺寸（预乘后按面积缩），出 RGBA；crop=True 裁掉四周空白。"""
    H, W = a.shape
    w, h = max(1, int(round(W / ss))), max(1, int(round(H / ss)))
    if ss != 1:
        pm = cv2.resize(rgb * a[..., None], (w, h), interpolation=cv2.INTER_AREA)
        aa = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)
    else:
        pm, aa = rgb * a[..., None], a
    out = np.zeros((h, w, 4), np.float32)
    out[..., :3] = pm / np.maximum(aa, 1e-6)[..., None]
    out[..., 3] = aa
    out[..., :3] = np.clip(out[..., :3], 0, 1)
    if crop:
        out = _crop(out, margin)
    return out


def _crop(img, margin=2):
    ys, xs = np.where(img[..., 3] > 0.004)
    if len(ys) == 0:
        return np.zeros((2, 2, 4), np.float32)
    y0, y1 = max(0, ys.min() - margin), min(img.shape[0], ys.max() + 1 + margin)
    x0, x1 = max(0, xs.min() - margin), min(img.shape[1], xs.max() + 1 + margin)
    return np.ascontiguousarray(img[y0:y1, x0:x1])


def _warp(img, M, size):
    """预乘后仿射变换一张 RGBA，出不预乘的 RGBA。"""
    pm = img.copy()
    pm[..., :3] *= pm[..., 3:4]
    out = cv2.warpAffine(pm, M, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    out[..., :3] /= np.maximum(out[..., 3:4], 1e-6)
    return np.clip(out, 0, 1)


def recolor(img, color):
    """同形状换成一种颜色（做错位阴影、光层形状）。"""
    out = img.copy()
    out[..., :3] = np.asarray(color, np.float32)
    return out


def _rim(img, width, color):
    """只留形状外沿一圈（宽 width 像素）的同色轮廓，做残影。只在 LEVEL UP 冲进来的两帧用，不缓存。"""
    a = img[..., 3]
    r = max(1, int(round(width)))
    er = cv2.erode(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    out = np.zeros_like(img)
    out[..., :3] = np.asarray(color, np.float32)
    out[..., 3] = np.clip(a - er, 0, 1)
    return out


# ---------------------------------------------------------------- 1. 基础排字
def text(s, font='hiragino', size=48, fill=WHITE, stroke=0.0, stroke_color=BLACK, stroke2=0.0, stroke2_color=WHITE,
         hatch=None, skew=0.0, rotate=0.0, tracking=0.0, line_gap=1.15, align='center',
         rough=0.0, dry=0.0, dry_angle=-14.0, spatter=0, spatter_color=None, latin=None, whole=False, seed=0):
    """排一段字，返回 RGBA 数组 (h, w, 4) float32 0..1（不预乘）。图的中心 = 字（含描边）的中心，溅墨点不会把中心带偏。

    size        字号（像素，调用方已经乘过 cv.k）
    font        字体名或字体名列表；每个字按顺序找第一个有字形的字体，最后退到可用中文字体
    latin       英文、数字、符号单独用的字体（比如 'impact'），不给就跟 font 走
    whole       True = 整串换字体：font 里只要缺一个字，整串都换链上下一个字体（不混排）
    fill        字身颜色；None = 空心（字里只有排线）
    stroke      外描边宽（像素），颜色 stroke_color；stroke2 是再外一圈，颜色 stroke2_color
    hatch       字里面的排线：dict(color, gap, width, angle, fade=(a, b), broken)；
                fade 按字高的比例：从 a 处线宽为 0 渐变到 b 处满宽（a > b 就反过来），做墨线的明暗
    skew        斜切（度，正数 = 往右倒的斜体）；rotate 旋转（度，逆时针为正）
    tracking    字距（按字号的比例）
    rough       毛糙（像素）：边缘被噪声啃掉 / 鼓出的幅度
    dry         干笔飞白 0..1：字身上沿 dry_angle 方向的丝状断口
    spatter     溅墨点个数：不描边、形状不规则、大小悬殊；只落在字的正下方一圈
                （字头附近的点会被读成笔画，两字之间的点会被读成「·」）。颜色 spatter_color，不给就用字身颜色
    seed        噪声种子（同参数同种子 → 同一张图）
    """
    key = ('text', s, _hk(font), _hk(size), _hk(fill), _hk(stroke), _hk(stroke_color), _hk(stroke2), _hk(stroke2_color),
           _hk(hatch), _hk(skew), _hk(rotate), _hk(tracking), _hk(line_gap), align, _hk(rough), _hk(dry), _hk(dry_angle),
           int(spatter), _hk(spatter_color), _hk(latin), bool(whole), int(seed))
    got = _cget(key)
    if got is not None:
        return got
    ss = 3 if size < 64 else 2
    sz = size * ss
    chain = _chain(font)
    lchain = _chain(latin) if latin else None
    if whole:
        chain = _whole(chain, s, latin)
    rows, maxw, asc, desc = [], 0.0, 0, 0
    for ln in s.split('\n'):
        items, x = [], 0.0
        for ch in ln:
            f = _font(_pick(lchain if (lchain and _is_latin(ch)) else chain, ch), sz)
            a_, d_ = f.getmetrics()
            asc, desc = max(asc, a_), max(desc, d_)
            items.append((ch, f, x))
            x += f.getlength(ch) + tracking * sz
        wid = x - (tracking * sz if items else 0.0)
        rows.append((items, wid))
        maxw = max(maxw, wid)
    if asc == 0:
        f = _font(chain[0], sz)
        asc, desc = f.getmetrics()
    lh = sz * line_gap
    pad = int(np.ceil((stroke + stroke2 + rough * 2.5 + (size * 0.34 if spatter else 0.0) + 3) * ss))
    Wd = int(np.ceil(maxw)) + 2 * pad
    Hd = int(np.ceil(asc + desc + lh * (len(rows) - 1))) + 2 * pad
    im = Image.new('L', (max(Wd, 4), max(Hd, 4)), 0)
    dr = ImageDraw.Draw(im)
    for r, (items, wid) in enumerate(rows):
        x0 = pad + (maxw - wid) * {'center': 0.5, 'right': 1.0}.get(align, 0.0)
        base = pad + asc + r * lh
        for ch, f, x in items:
            if ch.strip():
                dr.text((x0 + x, base), ch, font=f, fill=255, anchor='ls')
    m = np.asarray(im, np.float32) / 255.0
    if skew:
        tn = np.tan(np.radians(skew))
        Hh, Ww = m.shape
        ext = int(np.ceil(abs(tn) * Hh))
        M = np.float32([[1, -tn, tn * Hh / 2 + ext / 2], [0, 1, 0]])
        m = cv2.warpAffine(m, M, (Ww + ext, Hh), flags=cv2.INTER_LINEAR)
    b = (m > 0.5).astype(np.uint8)
    if not b.any():
        return _cput(key, np.zeros((2, 2, 4), np.float32))
    H, W = b.shape
    sd = _sd(b)
    sdf = sd
    if rough > 0:
        sdf = sd + _fbm(H, W, max(3.0, rough * 3.2) * ss, seed + 1) * rough * ss * 0.6
    if dry > 0:
        # 飞白：细丝状的断口（只够切断细笔画，粗笔画上留一道道发丝缝）
        g = _streak(H, W, size * 0.32 * ss, max(1.0, size * 0.0075) * ss, dry_angle, seed + 2)
        g = np.clip((g - (1.0 - 0.16 * dry)) / 0.035, 0, 1)
        sdf = sdf - g * size * 0.05 * ss * dry
        # 边上的颗粒：贴着边啃出零星小坑（纸面吃墨不匀）；尺寸按字号算，半尺寸和全尺寸一个样
        fn = _noise(H, W, max(1.5, size * 0.006 * ss), seed + 6)
        near = np.clip(1 - sd / (size * 0.03 * ss), 0, 1)
        sdf = sdf - np.clip((fn - (1 - 0.30 * dry)) / 0.06, 0, 1) * near * size * 0.0105 * ss
    F = np.clip(sdf + 0.5, 0, 1)
    rgb = np.zeros((H, W, 3), np.float32)
    al = np.zeros((H, W), np.float32)
    if stroke2 > 0:
        n = _fbm(H, W, max(3.0, rough * 3.6) * ss, seed + 3) * rough * ss * 0.8 if rough > 0 else 0.0
        _over(rgb, al, stroke2_color, np.clip(sd + (stroke + stroke2) * ss + n + 0.5, 0, 1))
    if stroke > 0:
        n = _fbm(H, W, max(3.0, rough * 3.4) * ss, seed + 4) * rough * ss * 0.7 if rough > 0 else 0.0
        _over(rgb, al, stroke_color, np.clip(sd + stroke * ss + n + 0.5, 0, 1))
    if fill is not None:
        _over(rgb, al, fill, F)
    Hm = None
    if hatch:
        hc = dict(color=BLACK, gap=size * 0.085, width=None, angle=50.0, fade=None, broken=0.0)
        hc.update(hatch)
        gap = hc['gap'] * ss
        wid = (hc['width'] if hc['width'] is not None else hc['gap'] * 0.42) * ss
        if hc['fade']:
            ys = np.where(b.any(axis=1))[0]
            top, bot = ys.min(), ys.max() + 1
            fa, fb = hc['fade']
            yy = (np.arange(H, dtype=np.float32) - top) / max(bot - top, 1)
            ramp = np.clip((yy - fa) / (fb - fa if fb != fa else 1e-3), 0, 1)
            wid = wid * ramp[:, None] * np.ones((1, W), np.float32)
        Hm = _hatch(H, W, gap, wid, hc['angle'], seed + 5, broken=hc['broken'])
        _over(rgb, al, hc['color'], F * Hm)
    if fill is None:
        al *= 1 - F * (1 - (Hm if Hm is not None else 0.0))
    core = al.copy()                                   # 字 + 描边（不含溅墨），用来定图的中心
    if spatter:
        spm = _spatter(b, sd, size, ss, stroke + stroke2, int(spatter), seed)
        if spm is not None:
            col = spatter_color if spatter_color is not None else (fill if fill is not None else stroke_color)
            _over(rgb, al, col, spm)
    out = _down(rgb, al, ss, crop=False)
    core = cv2.resize(core, (out.shape[1], out.shape[0]), interpolation=cv2.INTER_AREA) if ss != 1 else core
    if rotate:
        h, w = out.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), rotate, 1.0)
        c, s_ = abs(M[0, 0]), abs(M[0, 1])
        nw, nh = int(np.ceil(w * c + h * s_)) + 2, int(np.ceil(w * s_ + h * c)) + 2
        M[0, 2] += nw / 2 - w / 2
        M[1, 2] += nh / 2 - h / 2
        out = _warp(out, M, (nw, nh))
        core = cv2.warpAffine(core, M, (nw, nh), flags=cv2.INTER_LINEAR)
    return _cput(key, _crop_sym(out, core))


def _spatter(b, sd, size, ss, stroke, n, seed):
    """溅墨点蒙版（超采样尺寸）：不规则的墨点 + 周围几颗小卫星点 + 偶尔甩出一截尾巴。
    只放在字的凸包外面一圈（离字至少描边宽 + 字号 6%），并且只在字的正下方（尾巴可以甩出去）。"""
    H, W = b.shape
    rng = np.random.default_rng(seed + 77)
    pts = cv2.findNonZero(b)
    hull = np.zeros_like(b)
    cv2.fillConvexPoly(hull, cv2.convexHull(pts), 1)
    dh = cv2.distanceTransform(1 - hull, cv2.DIST_L2, 5)
    ys = np.where(b.any(axis=1))[0]
    xs = np.where(b.any(axis=0))[0]
    top, bot = ys.min(), ys.max()
    cx, cy = (xs.min() + xs.max()) / 2, (top + bot) / 2
    g0 = (stroke + size * 0.06) * ss
    ring = (dh > g0) & (dh < g0 + size * 0.15 * ss)
    # 只放在字的正下方（字的下半截高度以下、字宽中间八成以内）：字头附近的点会被读成笔画；
    # 夹在两个字中间的点会被读成间隔号「·」或句号
    ww = xs.max() - xs.min()
    ring &= (np.arange(H)[:, None] > top + (bot - top) * 0.50)
    ring &= (np.arange(W)[None, :] > xs.min() + ww * 0.10) & (np.arange(W)[None, :] < xs.max() - ww * 0.10)
    cand = np.flatnonzero(ring)
    if len(cand) == 0:
        return None
    sz = size * ss
    sb = np.zeros((H, W), np.uint8)
    for p in rng.choice(cand, size=min(n, len(cand)), replace=False):
        y0, x0 = divmod(int(p), W)
        r = sz * (0.004 + 0.024 * rng.random() ** 2.4)          # 多数是小点，偶尔一个大的
        ax = (max(1, int(round(r * rng.uniform(0.75, 1.45)))), max(1, int(round(r * rng.uniform(0.55, 1.0)))))
        cv2.ellipse(sb, (x0, y0), ax, float(rng.uniform(0, 180)), 0, 360, 1, -1)
        for _ in range(int(rng.integers(0, 4))):              # 周围几颗更小的卫星点
            d, a = r * rng.uniform(1.6, 3.4), rng.uniform(0, 2 * np.pi)
            cv2.circle(sb, (int(x0 + np.cos(a) * d), int(y0 + np.sin(a) * d)), max(1, int(r * rng.uniform(0.15, 0.4))), 1, -1)
        if rng.random() < 0.35:                               # 甩出去一截尾巴（背离字的方向，越来越细）
            v = np.array((x0 - cx, y0 - cy), np.float64)
            v = v / max(np.linalg.norm(v), 1e-6)
            for j in range(1, 6):
                cv2.circle(sb, (int(x0 + v[0] * r * j * 0.9), int(y0 + v[1] * r * j * 0.9)), max(1, int(r * (1 - j / 6.5))), 1, -1)
    if not sb.any():
        return None
    e = _sd(sb) + _fbm(H, W, max(3.0, size * 0.012 * ss), seed + 8) * size * 0.005 * ss
    return np.clip(e + 0.5, 0, 1)


def _crop_sym(img, core, margin=2):
    """裁掉四周空白，但让「字 + 描边」的中心正好落在图的中心（溅墨点只会让图对称地变大）。"""
    ys, xs = np.where(img[..., 3] > 0.004)
    if len(ys) == 0:
        return np.zeros((2, 2, 4), np.float32)
    cy_, cx_ = np.where(core > 0.004)
    if len(cy_) == 0:
        cy_, cx_ = ys, xs
    cx = (cx_.min() + cx_.max() + 1) / 2
    cy = (cy_.min() + cy_.max() + 1) / 2
    hw = max(cx - xs.min(), xs.max() + 1 - cx) + margin
    hh = max(cy - ys.min(), ys.max() + 1 - cy) + margin
    x0, x1 = int(np.floor(cx - hw)), int(np.ceil(cx + hw))
    y0, y1 = int(np.floor(cy - hh)), int(np.ceil(cy + hh))
    H, W = img.shape[:2]
    out = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
    sx0, sy0, sx1, sy1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    out[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = img[sy0:sy1, sx0:sx1]
    return out


def _ink_w(s, font, size, latin=None):
    """一串字排出来的墨迹宽（像素，不含描边），用来按真实字宽排间距。"""
    chain = _chain(font)
    lchain = _chain(latin) if latin else None
    w = 0.0
    for ch in s:
        f = _font(_pick(lchain if (lchain and _is_latin(ch)) else chain, ch), size)
        bb = f.getbbox(ch)
        w += (bb[2] - bb[0]) if len(s) == 1 else f.getlength(ch)
    return w


def stack(layers, glow_layer=None):
    """几张 RGBA 按偏移叠成一张（后面的盖前面的），整体淡入淡出时就不会互相透出来。
    layers = [(img, dx, dy), ...]：dx / dy 是这张图中心相对第一张图中心的偏移（像素）。
    返回 (合成图, anchor, glow)：anchor 是第一张图中心在合成图里的比例位置（直接传给 put），
    glow 是只含第 glow_layer 张形状的同尺寸 RGBA（传给 put 的 glow_img），没要就是 None。"""
    boxes = [(dx - im.shape[1] / 2, dy - im.shape[0] / 2, im.shape[1], im.shape[0]) for im, dx, dy in layers]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    W, H = int(np.ceil(x1 - x0)) + 1, int(np.ceil(y1 - y0)) + 1
    out = np.zeros((H, W, 4), np.float32)
    glow = np.zeros((H, W, 4), np.float32) if glow_layer is not None else None
    for i, ((im, _, _), bb) in enumerate(zip(layers, boxes)):
        ox, oy = int(round(bb[0] - x0)), int(round(bb[1] - y0))
        h, w = im.shape[:2]
        dst = out[oy:oy + h, ox:ox + w]
        sa, da = im[..., 3:4], dst[..., 3:4]
        na = sa + da * (1 - sa)
        dst[..., :3] = (im[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
        dst[..., 3:4] = na
        if i == glow_layer:
            glow[oy:oy + h, ox:ox + w, 3] = im[..., 3]
    return out, (-x0 / W, -y0 / H), glow


# ---------------------------------------------------------------- 贴到画布
def put(cv, img, x, y, anchor=(0.5, 0.5), scale=1.0, angle=0.0, alpha=1.0, glow=0.0, glow_color=None, glow_img=None):
    """把 RGBA 贴进界面层。(x, y) 画面像素；anchor 图上对齐点（比例）；angle 逆时针为正（度）。
    glow > 0：同样的形状（或另给的 glow_img）按 glow 的强度加进光层，周围会泛出辉光。返回贴上去的像素框。"""
    if img is None or alpha <= 0.003 or scale <= 0.01:
        return None
    ax, ay = anchor[0] * img.shape[1], anchor[1] * img.shape[0]
    if scale < 0.8:                                    # 缩小先按面积缩，免得锯齿
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if glow_img is not None:
            glow_img = cv2.resize(glow_img, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_AREA)
        ax, ay, scale = ax * scale, ay * scale, 1.0
    h, w = img.shape[:2]
    a = np.radians(angle)
    c, s_ = np.cos(a) * scale, np.sin(a) * scale
    cx = np.array([0, w, w, 0]) - ax
    cy = np.array([0, 0, h, h]) - ay
    X = x + c * cx + s_ * cy
    Y = y - s_ * cx + c * cy
    X0, X1 = int(np.floor(max(0, X.min()))), int(np.ceil(min(cv.W, X.max())))
    Y0, Y1 = int(np.floor(max(0, Y.min()))), int(np.ceil(min(cv.H, Y.max())))
    if X1 <= X0 or Y1 <= Y0:
        return None
    M = np.float32([[c, s_, x - c * ax - s_ * ay - X0], [-s_, c, y + s_ * ax - c * ay - Y0]])
    size = (X1 - X0, Y1 - Y0)

    def tf(im):
        pm = im.astype(np.float32).copy()
        pm[..., :3] *= pm[..., 3:4]
        if angle == 0 and abs(scale - 1) < 1e-6 and abs(M[0, 2] - round(M[0, 2])) < 1e-3 and abs(M[1, 2] - round(M[1, 2])) < 1e-3:
            out = np.zeros((size[1], size[0], 4), np.float32)
            ox, oy = int(round(M[0, 2])), int(round(M[1, 2]))
            sx0, sy0 = max(0, -ox), max(0, -oy)
            dx0, dy0 = max(0, ox), max(0, oy)
            ww, hh = min(w - sx0, size[0] - dx0), min(h - sy0, size[1] - dy0)
            if ww > 0 and hh > 0:
                out[dy0:dy0 + hh, dx0:dx0 + ww] = pm[sy0:sy0 + hh, sx0:sx0 + ww]
            return out
        return cv2.warpAffine(pm, M, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    src = tf(img) * alpha
    dst = cv.ui[Y0:Y1, X0:X1]
    sa = src[..., 3:4]
    da = dst[..., 3:4]
    na = sa + da * (1 - sa)
    dst[..., :3] = (src[..., :3] + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
    dst[..., 3:4] = na
    if glow > 0:
        ga = sa[..., 0] if glow_img is None else tf(glow_img)[..., 3] * alpha
        col = np.asarray(ACC if glow_color is None else glow_color, np.float32)
        cv.light[Y0:Y1, X0:X1] += ga[..., None] * col * glow
    return (X0, Y0, X1, Y1)


def wipe(img, frac, mode='lr', soft=0.08, rag=0.10, seed=0, out=False):
    """刷出 / 刷掉：frac 0..1 是刷过去的进度，边缘按行（或列）参差，像笔刷扫过去。
    mode：'lr' 从左往右，'rl'，'tb' 从上往下，'bt'，'c' 从中间往两边。out=True 时是刷掉（刷过的地方消失）。"""
    if img is None:
        return None
    frac = _c01(frac)
    if (frac >= 1 and not out) or (frac <= 0 and out):
        return img
    if (frac <= 0 and not out) or (frac >= 1 and out):
        return None
    h, w = img.shape[:2]
    horiz = mode in ('lr', 'rl', 'c')
    L, n = (w, h) if horiz else (h, w)
    rng = np.random.default_rng(seed + 991)
    r = cv2.resize(rng.random((max(2, n // 5 + 2), 1), dtype=np.float32), (1, n), interpolation=cv2.INTER_LINEAR)[:, 0]
    r = r * 0.7 + rng.random(n).astype(np.float32) * 0.3
    u = np.arange(L, dtype=np.float32) / max(L - 1, 1)
    if mode in ('rl', 'bt'):
        u = 1 - u
    if mode == 'c':
        u = np.abs(u - 0.5) * 2
    m = np.clip((frac * (1 + soft + rag) - u[None, :] - r[:, None] * rag) / soft, 0, 1)
    if out:
        m = 1 - m
    if not horiz:
        m = m.T
    o = img.copy()
    o[..., 3] *= m
    return o


# ---------------------------------------------------------------- 画框用的小画板（超采样，最后缩回）
class Sprite:
    """在一张小图上叠形状（平行四边形、折线、笔刷带），出 RGBA。坐标单位 = 输出像素。"""

    def __init__(self, w, h, ss=2):
        self.w, self.h, self.ss = int(np.ceil(w)), int(np.ceil(h)), ss
        self.H, self.W = self.h * ss, self.w * ss
        self.rgb = np.zeros((self.H, self.W, 3), np.float32)
        self.a = np.zeros((self.H, self.W), np.float32)
        self.post = []

    def bpoly(self, *polys):
        m = np.zeros((self.H, self.W), np.uint8)
        for p in polys:
            cv2.fillPoly(m, [np.round(np.asarray(p, np.float64) * self.ss * 16).astype(np.int32)], 1, cv2.LINE_8, 4)
        return m

    def blines(self, lines, width, closed=False):
        m = np.zeros((self.H, self.W), np.uint8)
        for p in lines:
            cv2.polylines(m, [np.round(np.asarray(p, np.float64) * self.ss * 16).astype(np.int32)], closed, 1,
                          max(1, int(round(width * self.ss))), cv2.LINE_8, 4)
        return m

    def mask(self, b, rough=0.0, grow=0.0, seed=0, scale=None):
        """二值形状 → 0..1 蒙版；rough 啃边幅度（像素），grow 往外扩（像素，负数往里缩）。"""
        sd = _sd(b) + grow * self.ss
        if rough > 0:
            sd = sd + _fbm(self.H, self.W, (scale or max(3.0, rough * 3.0)) * self.ss, seed) * rough * self.ss
        return np.clip(sd * 0.5 + 0.5, 0, 1)

    def paint(self, m, color, alpha=1.0):
        _over(self.rgb, self.a, color, m * alpha)

    def hatch(self, m, color, gap, width, angle=50.0, seed=0, alpha=1.0, broken=0.0):
        hm = _hatch(self.H, self.W, gap * self.ss, width * self.ss, angle, seed, broken=broken)
        _over(self.rgb, self.a, color, m * hm * alpha)

    def poly(self, pts, color, alpha=1.0, rough=0.0, seed=0, grow=0.0):
        m = self.mask(self.bpoly(pts), rough, grow, seed)
        self.paint(m, color, alpha)
        return m

    def line(self, pts, width, color, alpha=1.0, rough=0.0, seed=0, closed=False):
        m = self.mask(self.blines([pts], width, closed), rough, 0.0, seed)
        self.paint(m, color, alpha)
        return m

    def stamp(self, img, x, y, anchor=(0.5, 0.5)):
        """缩回之后再贴一张 RGBA（字）上去，免得字被放大缩小两遍变糊。"""
        self.post.append((img, x, y, anchor))

    def rgba(self, crop=False):
        out = _down(self.rgb, self.a, self.ss, crop=False)
        for img, x, y, anc in self.post:
            h, w = img.shape[:2]
            x0, y0 = int(round(x - anc[0] * w)), int(round(y - anc[1] * h))
            sx0, sy0 = max(0, -x0), max(0, -y0)
            dx0, dy0 = max(0, x0), max(0, y0)
            ww, hh = min(w - sx0, out.shape[1] - dx0), min(h - sy0, out.shape[0] - dy0)
            if ww <= 0 or hh <= 0:
                continue
            src = img[sy0:sy0 + hh, sx0:sx0 + ww]
            dst = out[dy0:dy0 + hh, dx0:dx0 + ww]
            sa, da = src[..., 3:4], dst[..., 3:4]
            na = sa + da * (1 - sa)
            dst[..., :3] = (src[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
            dst[..., 3:4] = na
        return _crop(out) if crop else out


def para(x, y, w, h, slant):
    """斜切平行四边形（两头都是「/」）：左上 (x+slant, y)，右下 (x+w-slant, y+h)。"""
    return [(x + slant, y), (x + w, y), (x + w - slant, y + h), (x, y + h)]


def tag(s, size=42, fill=ACC, color=BLACK, font='din', slant=0.45, padx=0.42, pady=0.20, rough=0.8, seed=0, tracking=0.04):
    """小标签：斜切色块里一行字（像参考片的「01 动作 PERF」）。size 是字号（像素，已乘 k）。"""
    key = ('tag', s, size, _hk(fill), _hk(color), _hk(font), slant, padx, pady, rough, seed, tracking)
    got = _cget(key)
    if got is not None:
        return got
    ti = text(s, font, size, fill=color, tracking=tracking, seed=seed)
    th, tw = ti.shape[:2]
    h = th + 2 * pady * size
    sl = slant * h
    w = tw + 2 * padx * size + sl
    sp = Sprite(w + 4, h + 4)
    sp.poly(para(2, 2, w, h, sl), fill, rough=rough, seed=seed)
    sp.stamp(ti, 2 + w / 2, 2 + h / 2)
    return _cput(key, sp.rgba(crop=True))


def brush_band(w, h, seed=0, dry=0.6, color=WHITE, tail='right', rough=None):
    """一笔刷过去的墨带（关卡牌、Boss 登场的底）：上下边参差，收笔那头散成丝（飞白）。返回 RGBA。"""
    key = ('band', int(w), int(h), seed, _hk(dry), _hk(color), tail, _hk(rough))
    got = _cget(key)
    if got is not None:
        return got
    ss = 2
    W, H = int(w) * ss, int(h) * ss
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, W, dtype=np.float32)
    n1 = cv2.resize(rng.random((1, 14), dtype=np.float32), (W, 1), interpolation=cv2.INTER_CUBIC)[0]
    n2 = cv2.resize(rng.random((1, 14), dtype=np.float32), (W, 1), interpolation=cv2.INTER_CUBIC)[0]
    swell = np.clip(np.sin(x * np.pi), 0, 1) ** 0.35                     # 中间饱满、两头略收
    top = H * (0.10 + 0.08 * (1 - swell) + 0.05 * n1)
    bot = H * (0.90 - 0.08 * (1 - swell) - 0.05 * n2)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rows = np.arange(H, dtype=np.float32) / H
    # 每一行（每一根笔毛）收笔的位置不同：散成丝
    hair = cv2.resize(rng.random((max(2, H // 6), 1), dtype=np.float32), (1, H), interpolation=cv2.INTER_LINEAR)[:, 0]
    hair = 0.55 * hair + 0.45 * rng.random(H).astype(np.float32)
    end = W * (0.80 + 0.20 * hair)
    start = W * (0.015 + 0.03 * cv2.resize(rng.random((6, 1), dtype=np.float32), (1, H), interpolation=cv2.INTER_CUBIC)[:, 0])
    b = (yy > top[None, :]) & (yy < bot[None, :]) & (xx < end[:, None]) & (xx > start[:, None])
    # 起笔那头圆一点
    b &= ~((xx < H * 0.5) & (((xx - H * 0.5) / (H * 0.5)) ** 2 + ((yy - H / 2) / (H * 0.5)) ** 2 > 1.0) & (xx < W * 0.08))
    sd = _sd(b.astype(np.uint8))
    rr = (h * 0.03 if rough is None else rough) * ss
    sd = sd + _fbm(H, W, max(4.0, rr * 2.5), seed + 1) * rr
    # 飞白：只在收笔那一段（后 30%）出横丝断口，越往后越多；中间写字的地方只留零星几道细丝
    g = _streak(H, W, W * 0.22, max(2.0, H * 0.014), 0.0, seed + 2)
    prog = np.clip((xx / W - 0.70) / 0.30, 0, 1) ** 1.3
    gap = np.clip((g - (1.0 - dry * (0.04 + 0.62 * prog))) / 0.06, 0, 1)
    sd = sd - gap * H * 0.5
    # 上下边沿吃进去的细丝（笔毛分叉），只在边上 15% 高度里
    g2 = _streak(H, W, W * 0.12, max(1.5, H * 0.010), 0.0, seed + 3)
    edge = np.clip(1 - np.minimum(yy - top[None, :], bot[None, :] - yy) / (H * 0.15), 0, 1)
    sd = sd - np.clip((g2 - (1.0 - 0.30 * dry)) / 0.06, 0, 1) * edge * H * 0.3
    m = np.clip(sd * 0.5 + 0.5, 0, 1)
    if tail == 'left':
        m = m[:, ::-1]
    rgb = np.zeros((H, W, 3), np.float32)
    al = np.zeros((H, W), np.float32)
    _over(rgb, al, color, m)
    return _cput(key, _down(rgb, al, ss, crop=False))


def _mask(cv):
    return np.zeros((cv.H, cv.W), np.uint8)


def _i16(*v):
    return tuple(int(round(x * 16)) for x in v)


def ui_mask(cv, m, color=WHITE, alpha=1.0):
    """把一张 (H,W) 蒙版（uint8 0..255 或 0..1 浮点）按颜色盖到界面层（正确的半透明叠加，边缘不发黑）。"""
    mf = m.astype(np.float32) / 255.0 if m.dtype == np.uint8 else m.astype(np.float32)
    ys, xs = np.nonzero(mf > 0.002)
    if len(ys) == 0:
        return
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    sa = (mf[y0:y1, x0:x1] * alpha)[..., None]
    dst = cv.ui[y0:y1, x0:x1]
    da = dst[..., 3:4]
    na = sa + da * (1 - sa)
    dst[..., :3] = (np.asarray(color, np.float32) * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
    dst[..., 3:4] = na


def light_mask(cv, m, color=ACC, power=1.0):
    """蒙版加进光层（会发光）。"""
    mf = m.astype(np.float32) / 255.0 if m.dtype == np.uint8 else m.astype(np.float32)
    ys, xs = np.nonzero(mf > 0.002)
    if len(ys) == 0:
        return
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    cv.light[y0:y1, x0:x1] += mf[y0:y1, x0:x1, None] * np.asarray(color, np.float32) * power


# ---------------------------------------------------------------- 位置
def _at(cv, pos=None, xy=None):
    """三维点或屏幕比例 → 像素；在镜头背后返回 None。"""
    if pos is not None:
        p, d = cv.project([pos])
        if d[0] <= 0.05:
            return None
        return float(p[0, 0]), float(p[0, 1])
    if xy is not None:
        return xy[0] * cv.W, xy[1] * cv.H
    return None


# ---------------------------------------------------------------- 2. 玩家状态牌（左上）
CARD = dict(w=560, h=166, slant=24)      # 状态牌底板（1080p 像素）；默认位置下右边到 x≈610，顶部居中的 Boss 血条从 650 起


def _card_geom(cv, x, y):
    k = cv.k
    ox, oy = x * cv.W, y * cv.H
    g = dict(k=k, ox=ox, oy=oy)
    g['emblem'] = (ox + 18 * k, oy + 15 * k, 122 * k, 136 * k)        # x, y, w, h
    g['name'] = (ox + 162 * k, oy + 45 * k)                          # 左边、竖向中线
    g['hp'] = (ox + 236 * k, oy + 82 * k, 300 * k, 26 * k)           # 血条 x, y, w, h
    g['exp'] = (ox + 236 * k, oy + 127 * k, 282 * k, 17 * k)
    g['hp_label'] = (ox + 160 * k, oy + 96 * k)
    g['exp_label'] = (ox + 160 * k, oy + 136 * k)
    return g


def card_xy(cv, which='exp', x=0.022, y=0.032):
    """状态牌上某个部件的屏幕比例坐标（经验飞过去的落点等）：which = 'exp' / 'hp' / 'emblem' / 'name' / 'right'。
    'right' 是整块牌子（含手绘重描线）的右边和下边 (x, y)：摆 Boss 血条时左端要比它再往右 30 像素（1080p）以上。"""
    g = _card_geom(cv, x, y)
    if which == 'right':
        return ((g['ox'] + (CARD['w'] + 8) * cv.k) / cv.W, (g['oy'] + (CARD['h'] + 12) * cv.k) / cv.H)
    if which in ('exp', 'hp'):
        bx, by, bw, bh = g[which]
        return ((bx + bw * 0.6) / cv.W, (by + bh / 2) / cv.H)
    if which == 'emblem':
        ex, ey, ew, eh = g['emblem']
        return ((ex + ew / 2) / cv.W, (ey + eh / 2) / cv.H)
    nx, ny = g['name']
    return (nx / cv.W, ny / cv.H)


def _card_plate(k, seed):
    key = ('card_plate', round(k, 4), seed)
    got = _cget(key)
    if got is not None:
        return got
    w, h, sl = CARD['w'] * k, CARD['h'] * k, CARD['slant'] * k
    m = 8 * k
    sp = Sprite(w + 2 * m, h + 2 * m)
    body = para(m, m, w, h, sl)
    sp.poly(body, BLACK, alpha=0.80, rough=1.2 * k, seed=seed)
    sp.line(body + [body[0]], 3.0 * k, WHITE, rough=0.9 * k, seed=seed + 1)
    # 右上角第二道线（手画的重描），左下角一截品牌色粗笔
    sp.line([(m + w - 150 * k, m - 5 * k), (m + w + 6 * k, m - 5 * k), (m + w - 4 * k, m + 26 * k)], 2.2 * k, WHITE,
            rough=0.8 * k, seed=seed + 2)
    sp.line([(m - 1 * k, m + h + 3 * k), (m + 120 * k, m + h + 3 * k)], 6 * k, ACC, rough=1.2 * k, seed=seed + 3)
    out = sp.rgba()
    return _cput(key, out)


def _emblem(k, flash, seed, label='LV'):
    key = ('emblem', round(k, 4), round(flash, 2), seed, label)
    got = _cget(key)
    if got is not None:
        return got
    w, h, sl = 122 * k, 136 * k, 16 * k
    m = 6 * k
    sp = Sprite(w + 2 * m, h + 2 * m)
    body = para(m, m, w, h, sl)
    col = tuple(np.array(ACC) * (1 - flash) + np.array(WHITE) * flash)
    sp.poly(body, BLACK, rough=1.0 * k, seed=seed, grow=3.5 * k)
    sp.poly(body, col, rough=1.0 * k, seed=seed + 1)
    # 暗部排线：右下三角压一层黑排线（墨线的阴影）
    sh = sp.bpoly([(m + w, m + h * 0.45), (m + w - sl, m + h), (m + w * 0.35, m + h)])
    sp.hatch(sp.mask(sh, 1.0 * k, 0, seed + 2) * sp.mask(sp.bpoly(body), 0, -2 * k, 0), BLACK, 7 * k, 2.4 * k, 50, seed + 3)
    if label:
        sp.stamp(text(label, ['din', 'hiragino'], 42 * k, fill=BLACK, tracking=0.08), m + w / 2 + 5 * k, m + 27 * k)
    return _cput(key, sp.rgba())


def _bar_static(w, h, slant, k, seed, empty_hatch=True):
    key = ('bar', round(w, 2), round(h, 2), round(slant, 2), round(k, 4), seed, empty_hatch)
    got = _cget(key)
    if got is not None:
        return got
    m = 5 * k
    W, H = w + 2 * m, h + 2 * m
    sp = Sprite(W, H)
    body = para(m, m, w, h, slant)
    inner = sp.mask(sp.bpoly(body), 0.5 * k, -1.0 * k, seed)
    sp.paint(inner, BLACK, 0.9)
    if empty_hatch:
        sp.hatch(inner, WHITE, 6 * k, 1.3 * k, 50, seed + 1, alpha=0.30)
    back = sp.rgba()
    fr = Sprite(W, H)
    fr.line(body + [body[0]], 2.6 * k, WHITE, rough=0.7 * k, seed=seed + 2)
    frame = fr.rgba()
    # 填充区的蒙版（1x）：留给每帧按数值切
    inn = cv2.resize(inner, (back.shape[1], back.shape[0]), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:back.shape[0], 0:back.shape[1]].astype(np.float32)
    u = (xx - m - slant * (1 - (yy - m) / max(h, 1))) / max(w - slant, 1)    # 沿血条方向的 0..1（顺着斜边）
    return _cput(key, dict(back=back, frame=frame, inner=inn.astype(np.float32), u=u.astype(np.float32),
                           geo=np.array([m, w, h, slant], np.float32)))


def bar_image(w, h, value, residue=None, lead=None, fill=WHITE, residue_color=ACC, lead_color=WHITE, segs=10,
              fill_hatch=None, flash=0.0, k=1.0, slant=None, seed=0, empty_hatch=True, segs_upto=1.0):
    """一根斜切的条（血条、经验条）。value / residue / lead 都是 0..1：
    residue > value 的那段是刚掉的残血（residue_color），lead > value 的那段是刚涨、还没追上的部分（lead_color 排线）。
    fill_hatch：在填充色上压一层排线 dict(color, gap, width, angle)。segs 分格数；segs_upto 只在 0..这个比例里切格
    （条上要压数字时，数字下面不切）。返回 RGBA。"""
    sl = (h * 0.55) if slant is None else slant
    st = _bar_static(w, h, sl, k, seed, empty_hatch)
    back, inner, u = st['back'], st['inner'], st['u']
    img = back.copy()
    rgb, al = img[..., :3], img[..., 3]
    m_, ww = float(st['geo'][0]), float(st['geo'][1])
    px = 1.0 / max(ww, 1)

    def seg(a, b):
        return inner * np.clip((u - a) / px + 0.5, 0, 1) * np.clip((b - u) / px + 0.5, 0, 1)
    value = _c01(value)
    if residue is not None and residue > value + 1e-4:
        _over(rgb, al, residue_color, seg(value, _c01(residue)))
    if lead is not None and lead > value + 1e-4:
        lm = seg(value, _c01(lead))
        hm = _hatch(img.shape[0], img.shape[1], 4.5 * k, 2.0 * k, 50, seed + 7, wobble=0.2)
        _over(rgb, al, lead_color, lm * np.maximum(hm, 0.35))
    fm = seg(0.0, value)
    col = tuple(np.array(fill) * (1 - flash) + np.array(WHITE) * flash)
    _over(rgb, al, col, fm)
    if fill_hatch:
        hc = dict(color=BLACK, gap=6 * k, width=2.0 * k, angle=50.0)
        hc.update(fill_hatch)
        hm = _hatch(img.shape[0], img.shape[1], hc['gap'], hc['width'], hc['angle'], seed + 8, wobble=0.25)
        _over(rgb, al, hc['color'], fm * hm * (1 - flash))
    if segs and segs > 1:                         # 分格：黑色斜杠切进填充里
        cuts = np.zeros_like(u)
        for i in range(1, segs):
            if i / segs > segs_upto:
                break
            cuts = np.maximum(cuts, np.clip(1.6 * k - np.abs(u - i / segs) * ww + 0.5, 0, 1))
        _over(rgb, al, BLACK, cuts * inner * np.clip((max(value, residue or 0, lead or 0) - u) / px + 0.5, 0, 1) * 0.9)
    fr = st['frame']
    _over(rgb, al, WHITE, fr[..., 3])
    return img


def status_card(cv, t, name, level=1, hp=1.0, exp=0.0, x=0.022, y=0.032, title=None, hp_max=None, hp_fmt='{}/{}',
                labels=None, out_at=None, seed=1):
    """玩家状态牌（左上）：等级徽章 + 名字 + 血条 + 经验条。
    level / hp / exp 都可以是数值轨（见文件头）：hp、exp 是 0..1；level 变的那一帧徽章闪白、数字弹一下。
    title：名字旁边的小称号（可不填）；hp_max：给了就在血条上靠右写「当前/上限」（压在条上，不出牌子）。
    labels：三个小标签 dict(lv='LV', hp='HP', exp='EXP')，只给要改的；值为 None 就不画。中文也行（如 hp='体力'），
            但最多两个字：标签放不下会自动缩小（最小 30 像素字号），三个字还是会压到条上。
    out_at：从这一帧开始退场（往左刷掉）。"""
    if t < 0:
        return
    lb = dict(lv='LV', hp='HP', exp='EXP')
    lb.update(labels or {})
    k = cv.k
    g = _card_geom(cv, x, y)
    ox, oy = g['ox'], g['oy']
    wipe_out = 0.0
    if out_at is not None and t >= out_at:
        wipe_out = _eio(_span(t, out_at, out_at + 8))
        if wipe_out >= 1:
            return
    # 底板：从左刷进来
    plate = _card_plate(k, seed)
    p = wipe(plate, _eo(_span(t, 0, 6)), 'lr', soft=0.12, seed=seed)
    if wipe_out:
        p = wipe(p, wipe_out, 'rl', soft=0.12, seed=seed, out=True)
    put(cv, p, ox - 8 * k, oy - 8 * k, anchor=(0, 0))
    if wipe_out > 0.5:
        return
    # 等级徽章
    lv, since, prev = _track_step(level, t)
    flash = 1.0 if since < 2 else (0.5 if since < 4 else 0.0)
    ex, ey, ew, eh = g['emblem']
    pop = _keys(t, [(2, 0.0), (5, 1.18), (7, 0.96), (9, 1.0)])
    if since < 8:
        pop *= _keys(since, [(0, 1.25), (3, 0.95), (6, 1.0)])
    em = _emblem(k, flash, seed + 10, lb['lv'])
    put(cv, em, ex + ew / 2, ey + eh / 2, scale=pop, glow=0.5 * flash)
    num = text(str(lv), 'impact', 84 * k, fill=BLACK, seed=seed)
    ns = pop * (_keys(since, [(0, 1.6), (2, 0.9), (4, 1.0)]) if since < 6 else 1.0)
    put(cv, num, ex + ew / 2 - 3 * k, ey + eh * 0.63, scale=ns)
    # 名字（+ 称号）
    nx, ny = g['name']
    nm = text(name, ['hiragino'], 54 * k, fill=WHITE, stroke=5 * k, stroke_color=BLACK, seed=seed)
    nm = wipe(nm, _eo(_span(t, 3, 9)), 'lr', soft=0.15, seed=seed + 1)
    put(cv, nm, nx, ny, anchor=(0, 0.5))
    if title and nm is not None:
        tg = tag(title, 34 * k, fill=BLACK, color=ACC, font=['hiragino'], seed=seed)
        tg = wipe(tg, _eo(_span(t, 6, 11)), 'lr', seed=seed + 2)
        put(cv, tg, nx + nm.shape[1] + 14 * k, ny, anchor=(0, 0.5))
    # 两根条
    grow = _eo(_span(t, 4, 14))
    hv = _track(hp, t, dur=6)
    hres = _track(hp, t - 9, dur=10)
    ev = _track(exp, t, dur=10)
    elead = _track(exp, t, instant=True)
    hit = _hp_hit(hp, t)
    bx, by, bw, bh = g['hp']
    nb, upto = None, 1.0
    if hp_max:
        # 「当前/上限」压在血条上靠右（白字黑边，跟着血条一起抖），不伸出牌子，不会撞到 Boss 血条；数字底下不切格
        s = hp_fmt.format(int(round(hv * hp_max)), hp_max)
        nb = text(s, 'din', 40 * k, fill=WHITE, stroke=6 * k, stroke_color=BLACK, tracking=0.03)
        upto = (bw - bh * 0.5 - 8 * k - nb.shape[1] - 6 * k) / bw
    hb = bar_image(bw, bh, hv * grow, residue=hres * grow, lead=None, fill=WHITE, residue_color=ACC, segs=10,
                   flash=0.0, k=k, slant=bh * 0.5, seed=seed + 20, segs_upto=upto)
    sh = _shake(seed, t, 5 * k) if hit < 3 else (0, 0)
    put(cv, wipe(hb, _eo(_span(t, 3, 9)), 'lr', soft=0.1, seed=seed + 3), bx - 5 * k + sh[0], by - 5 * k + sh[1], anchor=(0, 0))
    if nb is not None:
        put(cv, wipe(nb, _eo(_span(t, 7, 12)), 'lr', seed=seed + 7), bx + bw - bh * 0.5 - 8 * k + sh[0],
            by + bh * 0.5 + 1 * k + sh[1], anchor=(1, 0.5))
    lx, ly = g['hp_label']
    if lb['hp']:
        put(cv, wipe(_card_label(lb['hp'], WHITE, bx - lx - 8 * k, k), _eo(_span(t, 3, 7)), 'lr', seed=seed + 4),
            lx, ly, anchor=(0, 0.5))
    bx, by, bw, bh = g['exp']
    eb = bar_image(bw, bh, ev * grow, lead=elead * grow, fill=ACC, lead_color=WHITE, segs=0,
                   fill_hatch=dict(color=BLACK, gap=5.5 * k, width=1.6 * k), k=k, slant=bh * 0.5, seed=seed + 21)
    put(cv, wipe(eb, _eo(_span(t, 4, 10)), 'lr', soft=0.1, seed=seed + 5), bx - 5 * k, by - 5 * k, anchor=(0, 0))
    lx, ly = g['exp_label']
    if lb['exp']:
        put(cv, wipe(_card_label(lb['exp'], ACC, bx - lx - 8 * k, k), _eo(_span(t, 4, 8)), 'lr', seed=seed + 6),
            lx, ly, anchor=(0, 0.5))


def _card_label(s, color, avail, k):
    """状态牌左边的小标签（HP / EXP / 体力…）：放不下就缩小字号（最小 30 像素，1080p），不压到条上。"""
    img = text(s, ['din', 'hiragino'], 44 * k, fill=color, tracking=0.06)
    if img.shape[1] > avail:
        img = text(s, ['din', 'hiragino'], max(30 * k, 44 * k * avail / img.shape[1]), fill=color, tracking=0.06)
    return img


def _hp_hit(tr, t):
    """离最近一次掉血过了几帧（没掉过返回很大）。"""
    if np.isscalar(tr):
        return 1e9
    keys = sorted([tuple(k) for k in tr], key=lambda k: k[0])
    best, prev = 1e9, keys[0][1]
    for kk in keys[1:]:
        if t >= kk[0] and kk[1] < prev:
            best = t - kk[0]
        prev = kk[1]
    return best


# ---------------------------------------------------------------- 3. Boss 血条 + Boss 登场大字
def boss_bar(cv, t, name, hp=1.0, title=None, pos='top', width=620, x=0.5, label='BOSS', out_at=None, seed=3):
    """Boss 血条：名字 + 长血条。hp 是数值轨（掉血的那几帧给关键帧），掉血时一截白色残血停一下再缩回去。
    pos = 'top'（顶部）或 'bottom'（底部，在字幕区上面）；x 是血条中心的横向比例。
    label：名字前的小标签（做精英怪、小怪可以换成 'ELITE' / '精英'，None 不画）。
    登场时从中间往两边刷开、血从 0 涨满。
    和状态牌的安全距离（1080p）：状态牌在默认位置时右端在 x≈610；血条左端 = x·1920 − width/2，要 ≥ 640。
    默认宽 620、居中时左端在 650，刚好不碰。要加宽就把 x 往右挪，或者用 pos='bottom'；
    状态牌挪了位置时用 card_xy(cv, 'right', 牌子的 x, y) 量它的右边。"""
    if t < 0:
        return
    k = cv.k
    W, H = cv.W, cv.H
    bw, bh = width * k, 30 * k
    cx = x * W
    by = (96 * k) if pos == 'top' else (H - 230 * k)
    if out_at is not None and t >= out_at + 8:
        return
    a = 1.0 - (_span(t, out_at, out_at + 8) if out_at is not None else 0.0)
    fillup = _eo(_span(t, 5, 20), 2)
    hv = _track(hp, t, dur=3)
    hres = _track(hp, t - 10, dur=9)
    hit = _hp_hit(hp, t)
    flash = 1.0 if hit < 1 else (0.5 if hit < 2 else 0.0)
    img = bar_image(bw, bh, hv * fillup, residue=hres * fillup, fill=ACC, residue_color=WHITE, segs=12, flash=flash,
                    k=k, slant=bh * 0.6, seed=seed + 30)
    img = wipe(img, _eo(_span(t, 0, 7)), 'c', soft=0.06, seed=seed)
    sh = _shake(seed, t, 7 * k) if hit < 4 else (0, 0)
    put(cv, img, cx + sh[0], by + bh / 2 + sh[1], anchor=(0.5, 0.5), alpha=a, glow=0.35 * flash)
    # 名字行：BOSS 标签 + 名字（左），称号（右）
    left = cx - bw / 2
    tg = None
    if label:
        tg = tag(label, 42 * k, fill=ACC, color=BLACK, font=['din', 'hiragino'], seed=seed)
        tg = wipe(tg, _eo(_span(t, 3, 7)), 'lr', seed=seed + 1)
        put(cv, tg, left + 4 * k, by - 32 * k, anchor=(0, 0.5), alpha=a)
    nm = text(name, ['hiragino'], 52 * k, fill=WHITE, stroke=5 * k, stroke_color=BLACK, tracking=0.06, seed=seed)
    nm = wipe(nm, _eo(_span(t, 4, 10)), 'lr', soft=0.12, seed=seed + 2)
    put(cv, nm, left + (tg.shape[1] + 18 * k if tg is not None else 4 * k), by - 32 * k, anchor=(0, 0.5), alpha=a)
    if title:                                   # 称号：血条下面靠右一行小字
        tt = text(title, ['hiragino'], 34 * k, fill=WHITE, stroke=4 * k, stroke_color=BLACK, tracking=0.04, seed=seed)
        tt = wipe(tt, _eo(_span(t, 7, 13)), 'rl', seed=seed + 3)
        put(cv, tt, cx + bw / 2 - bh * 0.6, by + bh + 26 * k, anchor=(1, 0.5), alpha=a * 0.95)


def boss_intro(cv, t, name, title=None, side='right', hold=26, y=0.50, size=230, label='BOSS', max_width=0.80, seed=4):
    """Boss 登场：一道黑墨带横扫过来，名字大字从一侧切入、定住、再从另一侧甩出去。
    side = 'right'（从右边进）或 'left'；title 是名字上面的一行小字（称号 / 第几关守关者）；label 是小标签（None 不画）。
    名字太长时自动缩小，宽度不超过画面宽的 max_width。总长 = hold + 14 帧。
    墨带在画面中段盖住约 300 像素高（1080p）、约 1 秒，排镜头时避开主体的关键动作。"""
    if t < 0 or t > hold + 14:
        return
    k = cv.k
    W, H = cv.W, cv.H
    big_kw = dict(fill=WHITE, tracking=0.10, dry=0.55, spatter=10, seed=seed)
    bsz = size * k
    big = text(name, ['xingkai'], bsz, rough=2.4 * k, **big_kw)
    if big.shape[1] > max_width * W:
        bsz *= max_width * W / big.shape[1]
        big = text(name, ['xingkai'], bsz, rough=2.4 * k * bsz / (size * k), **big_kw)
    sgn = 1 if side == 'right' else -1
    cy = y * H
    t_out = hold + 6
    # 墨带
    band = brush_band(W * 1.25, 300 * k, seed=seed, dry=0.75, color=BLACK, tail='left' if side == 'right' else 'right')
    edge = brush_band(W * 1.25, 318 * k, seed=seed + 1, dry=0.9, color=WHITE, tail='left' if side == 'right' else 'right')
    e_in = _eo(_span(t, 0, 5))
    e_out = _ei(_span(t, t_out, t_out + 8))
    mode_in = 'rl' if side == 'right' else 'lr'
    mode_out = 'rl' if side == 'right' else 'lr'
    if e_out >= 1:
        return
    ed = wipe(wipe(edge, e_in, mode_in, soft=0.03, rag=0.12, seed=seed), e_out, mode_out, soft=0.03, rag=0.12, seed=seed, out=True)
    bd = wipe(wipe(band, e_in, mode_in, soft=0.03, rag=0.12, seed=seed), e_out, mode_out, soft=0.03, rag=0.12, seed=seed, out=True)
    put(cv, ed, W / 2, cy, angle=4 * sgn, alpha=0.9)
    put(cv, bd, W / 2, cy, angle=4 * sgn, alpha=0.93)
    # 速度线（白，顺着墨带，跟字一个方向跑）
    if t < 12:
        rng = np.random.default_rng(seed + 9)
        mm = _mask(cv)
        tn = np.tan(np.radians(4 * sgn))
        a_l = 1 - _span(t, 6, 12)
        for i in range(26):
            yy = cy + rng.uniform(-125, 125) * k
            L = rng.uniform(160, 620) * k
            v = rng.uniform(0.7, 1.3)
            xx = W * (0.5 + sgn * (0.62 - 0.11 * t * v)) + rng.uniform(-300, 300) * k
            y0 = yy - tn * (xx - W / 2)
            y1 = yy - tn * (xx + sgn * L - W / 2)
            cv2.line(mm, _i16(xx, y0), _i16(xx + sgn * L, y1), 255, max(1, int(rng.uniform(1.5, 4.5) * k)), cv2.LINE_AA, 4)
        ui_mask(cv, mm, WHITE, a_l * 0.85)
    # 大字（品牌色错位阴影和字先合成一张，整体淡出时阴影不会从字里透出来）
    sh = recolor(big, ACC)
    x_end = W * (0.5 + 0.02 * sgn)
    if t < 7:
        xx = x_end + sgn * (W * 0.75) * (1 - _eo(_span(t, 0, 7), 4))
    elif t < t_out:
        xx = x_end - sgn * W * 0.02 * _span(t, 7, t_out)
    else:
        xx = x_end - sgn * W * 0.02 - sgn * W * 0.9 * _ei(_span(t, t_out, t_out + 7), 2.5)
    al = 1.0 - _span(t, t_out + 3, t_out + 7)
    mg, anc, gl = stack([(sh, 10 * k * sgn, 12 * k), (big, 0, 0)], glow_layer=0)
    put(cv, mg, xx, cy, anchor=anc, angle=4 * sgn, alpha=al, glow=0.55 * al, glow_img=gl)
    # 上面一行：BOSS 标签 + 称号
    if 4 <= t:
        lx = xx - big.shape[1] * 0.45
        # 名字转了 4 度：标签行跟着名字左端的高度走（名字长时左端抬高 / 压低几十像素）
        ty = cy - big.shape[0] * 0.5 - 30 * k - np.sin(np.radians(4 * sgn)) * (lx - xx)
        tw = 0.0
        if label:
            tg = tag(label, 42 * k, fill=ACC, color=BLACK, font=['din', 'hiragino'], seed=seed)
            put(cv, wipe(tg, _eo(_span(t, 4, 8)), 'lr', seed=seed), lx, ty, anchor=(0, 0.5), angle=4 * sgn, alpha=al)
            tw = tg.shape[1] + 16 * k
        if title:
            tt = text(title, ['hiragino'], 40 * k, fill=WHITE, stroke=4 * k, stroke_color=BLACK, tracking=0.08, seed=seed)
            put(cv, wipe(tt, _eo(_span(t, 6, 12)), 'lr', seed=seed + 1), lx + tw, ty - 2 * k,
                anchor=(0, 0.5), angle=4 * sgn, alpha=al)


# ---------------------------------------------------------------- 4. 关卡牌
def stage_card(cv, t, stage, name=None, sub=None, hold=30, y=0.40, max_width=0.94, seed=5):
    """关卡牌：「第 N 关 · 关卡名」。一道白墨带从左刷进来，左边盖一枚品牌色方印（stage），右边黑色行楷写关卡名，
    停 hold 帧，再往右刷掉。只给一个参数、中间带「·」时自动拆成两半。sub 是墨带下面一行小字（可不填）。
    方印里的数字用 Impact 排（行楷的「1」只剩一道细斜线）。关卡名太长时整块按比例缩小，墨带宽不超过画面宽的 max_width。
    总长 = hold + 16 帧。"""
    if name is None and '·' in stage:
        stage, name = [s.strip() for s in stage.split('·', 1)]
    if t < 0 or t > hold + 16:
        return
    W, H = cv.W, cv.H
    cx, cy = W / 2, y * H
    t_out = hold + 8
    e_in = _eo(_span(t, 0, 7), 2.5)
    e_out = _ei(_span(t, t_out, t_out + 7), 2)
    if e_out >= 1:
        return

    def parts(k):
        title = text(name or '', ['xingkai'], 150 * k, fill=BLACK, tracking=0.08, rough=1.5 * k, dry=0.35, seed=seed)
        st = _seal(stage, k, seed)
        return title, st, st.shape[1] + title.shape[1] + 300 * k
    k = cv.k
    title, st, bw = parts(k)
    if bw > max_width * W:                         # 太长：整块按比例缩（字号、印、墨带一起缩）
        k = k * max_width * W / bw
        title, st, bw = parts(k)
    band = brush_band(bw, 220 * k, seed=seed, dry=0.7, color=WHITE)
    put(cv, wipe(wipe(band, e_in, 'lr', soft=0.04, rag=0.14, seed=seed), e_out, 'lr', soft=0.04, rag=0.14, seed=seed, out=True),
        cx, cy, angle=2)
    # 方印（盖章：大 → 砸下 → 抖一下）
    x0 = cx - bw / 2 + 90 * k
    sx = x0 + st.shape[1] / 2
    sc = _keys(t, [(5, 1.8), (7, 0.92), (9, 1.0)])
    sa = _span(t, 5, 6.5) * (1 - _span(t, t_out, t_out + 3))
    shk = _shake(seed, t, 6 * k) if 7 <= t < 9 else (0, 0)
    put(cv, st, sx + shk[0], cy + 2 * k + shk[1], scale=sc, angle=5, alpha=sa, glow=0.25 * sa)
    # 关卡名
    tx = x0 + st.shape[1] + 40 * k
    tt = wipe(title, _eo(_span(t, 5, 13)), 'lr', soft=0.12, seed=seed + 1)
    tt = wipe(tt, e_out, 'lr', soft=0.1, seed=seed + 1, out=True) if e_out > 0 else tt
    put(cv, tt, tx, cy + 2 * k, anchor=(0, 0.5), angle=2)
    if sub:
        sb = text(sub, ['din', 'hiragino'], max(44 * k, 40 * cv.k), fill=WHITE, stroke=4 * k, stroke_color=BLACK, tracking=0.32,
                  skew=-8, seed=seed)
        sb = wipe(sb, _eo(_span(t, 10, 17)), 'lr', seed=seed + 2)
        sb = wipe(sb, e_out, 'lr', seed=seed + 2, out=True) if e_out > 0 else sb
        put(cv, sb, cx + bw / 2 - 110 * k, cy + 140 * k, anchor=(1, 0.5), angle=2)


def _seal(s, k, seed):
    """品牌色长方印：粗糙色块 + 黑色行楷（「第 1 关」这类），印泥不匀处露白点。"""
    key = ('seal', s, round(k, 4), seed)
    got = _cget(key)
    if got is not None:
        return got
    tx = text(s, ['xingkai'], 74 * k, fill=BLACK, rough=0.9 * k, latin='impact', seed=seed)
    bw, bh = tx.shape[1] + 44 * k, tx.shape[0] + 30 * k
    m = 8 * k
    sp = Sprite(bw + 2 * m, bh + 2 * m)
    box = [(m, m + 2 * k), (m + bw, m), (m + bw - 2 * k, m + bh), (m + 2 * k, m + bh - 2 * k)]
    sp.poly(box, ACC, rough=3.0 * k, seed=seed)
    inner = [(m + 7 * k, m + 8 * k), (m + bw - 7 * k, m + 7 * k), (m + bw - 8 * k, m + bh - 7 * k), (m + 8 * k, m + bh - 8 * k)]
    sp.line(inner + [inner[0]], 2.6 * k, BLACK, rough=0.9 * k, seed=seed + 1, alpha=0.85)
    # 印泥不匀：零星白点
    g = _noise(sp.H, sp.W, 5 * sp.ss, seed + 2)
    sp.paint(sp.mask(sp.bpoly(box), 0, -4 * k, 0) * np.clip((g - 0.80) * 8, 0, 1), WHITE, 0.85)
    sp.stamp(tx, m + bw / 2, m + bh / 2)
    return _cput(key, sp.rgba(crop=True))


# ---------------------------------------------------------------- 5. 技能名横幅
def skill_banner(cv, t, name, label='SKILL', side='left', y=0.70, hold=16, seed=6):
    """放技能：画面一侧斜着切进一条品牌色斜切带，上面黑字写技能名，停 hold 帧，再甩出去。
    side = 'left' / 'right'：从哪边冲进来；「//」切口总在冲进来的那一头（朝画面里），字总是从左往右刷出。
    label 是带子上方的小标签（不要就传 None）。总长 = hold + 12 帧。"""
    if t < 0 or t > hold + 12:
        return
    k = cv.k
    W, H = cv.W, cv.H
    sgn = 1 if side == 'left' else -1
    t_out = hold + 6
    nm = text(name, ['menlo', 'hiragino'], 70 * k, fill=BLACK, skew=-12, tracking=0.0, seed=seed)
    bh = 128 * k
    sl = 64 * k
    bw = nm.shape[1] + 400 * k
    band = _skill_band(bw, bh, sl, k, seed, lead='right' if side == 'left' else 'left')
    e_in = _eo(_span(t, 0, 6), 4)
    e_out = _ei(_span(t, t_out, t_out + 6), 2.5)
    if e_out >= 1:
        return
    # 带子的终点：贴着画面边，露出整条
    x_end = (bw / 2 - 40 * k) if side == 'left' else (W - bw / 2 + 40 * k)
    dx = -sgn * (bw + 200 * k) * (1 - e_in) + sgn * W * 1.1 * e_out
    dy = (1 - e_in) * 70 * k
    cy = y * H
    # 速度线：带子上下几道白细线，从画面边拉到带子的前沿，冲进来以后缩掉
    if t < 9:
        a_tr = 1 - _span(t, 4, 9)
        rng = np.random.default_rng(seed + 5)
        mm = _mask(cv)
        lead = x_end + dx + sgn * (bw / 2 - sl * 0.5)
        for i in range(9):
            yy = cy + dy + rng.choice((-1, 1)) * rng.uniform(bh * 0.62, bh * 1.25)
            back = lead - sgn * rng.uniform(0.1, 0.5) * W * (1 - 0.7 * _eo(_span(t, 2, 9)))
            x1 = lead - sgn * rng.uniform(40, 180) * k
            cv2.line(mm, _i16(back, yy), _i16(x1, yy), 255, max(1, int(round(rng.uniform(2, 4.5) * k))), cv2.LINE_AA, 4)
        ui_mask(cv, mm, WHITE, a_tr * 0.9)
    put(cv, band, x_end + dx, cy + dy, glow=0.35 * (1 - _span(t, 6, 14)))
    # 字比带子晚一点，再往前滑一点
    tx = x_end + dx * 1.15 + sgn * 26 * k * (1 - _eo(_span(t, 3, 9)))
    tn = wipe(nm, _eo(_span(t, 2, 7)), 'lr', soft=0.1, seed=seed)
    put(cv, tn, tx - sgn * 30 * k, cy + dy - 2 * k)               # 往切口的反方向让一点，字不碰切口
    if label:
        lb = tag(label, 42 * k, fill=BLACK, color=ACC, font=['din', 'hiragino'], seed=seed)
        lx = x_end + dx - bw / 2 + 120 * k if side == 'left' else x_end + dx + bw / 2 - 120 * k - lb.shape[1]
        put(cv, wipe(lb, _eo(_span(t, 3, 8)), 'lr', seed=seed + 1), lx, cy + dy - bh / 2 - 4 * k, anchor=(0, 1))


def _skill_band(bw, bh, sl, k, seed, lead='right'):
    """技能条的底：品牌色斜切带 + 下沿排线 + 头上一道白高光 + 冲进来那一头（lead）的两道「/」切口。"""
    key = ('skillband', round(bw, 1), round(bh, 1), round(sl, 1), round(k, 4), seed, lead)
    got = _cget(key)
    if got is not None:
        return got
    m = 14 * k
    sp = Sprite(bw + 2 * m, bh + 2 * m)
    body = para(m, m, bw, bh, sl)
    sp.poly(body, BLACK, rough=1.2 * k, seed=seed, grow=5 * k)
    sp.poly(body, ACC, rough=1.0 * k, seed=seed + 1)
    # 带子下沿压一道黑排线（暗部）
    lo = [(m + sl * 0.18, m + bh * 0.82), (m + bw - sl * 0.82, m + bh * 0.82), (m + bw - sl, m + bh), (m, m + bh)]
    sp.hatch(sp.mask(sp.bpoly(lo), 0.8 * k, 0, seed + 2) * sp.mask(sp.bpoly(body), 0, -1 * k, 0), BLACK, 7 * k, 2.4 * k, 60,
             seed + 3)
    # 头上一道白细线（斜切的高光）、前端两道「/」切口（在字的外面）
    sp.line([(m + sl * 0.9, m + 9 * k), (m + bw - 16 * k, m + 9 * k)], 3.0 * k, WHITE, rough=0.6 * k, seed=seed + 4)
    for i, off in enumerate((118, 84)):
        x0 = m + bw - sl - off * k if lead == 'right' else m + (off - 13) * k
        sp.poly([(x0 + sl, m - 2 * k), (x0 + sl + 13 * k, m - 2 * k), (x0 + 13 * k, m + bh + 2 * k), (x0, m + bh + 2 * k)],
                BLACK, rough=0.5 * k, seed=seed + 5 + i)
    return _cput(key, sp.rgba())


# ---------------------------------------------------------------- 6. 伤害数字
def damage(cv, t, value, pos=None, xy=None, crit=False, offset=(0, 0), life=26, crit_label='暴击', seed=None):
    """伤害数字：钉在世界里一个点（pos）或屏幕位置（xy）上，弹出放大回弹、往上飘、淡出。
    crit=True 是暴击：更大、品牌色、带「暴击」小字和辉光。offset 是额外偏移（1080p 像素，配 scatter 用）。
    seed 不给时按数值和偏移算（同一个数字每帧一样，不同数字的倾角、漂移各不相同）。"""
    if t < 0 or t >= life:
        return
    p = _at(cv, pos, xy)
    if p is None:
        return
    if seed is None:
        seed = zlib.crc32(repr((str(value), int(round(offset[0])), int(round(offset[1])), bool(crit))).encode()) & 0xffff
    k = cv.k
    rng = np.random.default_rng(seed + 4242)
    s = str(value)
    if crit:
        img = text(s, 'impact', 118 * k, fill=ACC, stroke=8 * k, stroke_color=BLACK, stroke2=5 * k, stroke2_color=WHITE,
                   hatch=dict(color=WHITE, gap=9 * k, width=3.2 * k, angle=60, fade=(0.55, 0.0)), skew=-10,
                   rough=1.0 * k, seed=seed)
        sc = _keys(t, [(0, 0.3), (1, 1.75), (2, 1.3), (3, 0.92), (5, 1.0)])
        rise = 58
    else:
        img = text(s, 'impact', 78 * k, fill=WHITE, stroke=7 * k, stroke_color=BLACK, skew=-8, rough=0.8 * k, seed=seed)
        sc = _keys(t, [(0, 0.3), (1, 1.5), (2, 1.2), (3, 0.95), (5, 1.0)])
        rise = 74
    drift = rng.uniform(-24, 24)
    x = p[0] + (offset[0] + drift * _eo(t / life)) * k
    y = p[1] + (offset[1] - rise * _eo(t / life, 2)) * k
    al = 1 - _span(t, life - 7, life)
    ang = rng.uniform(-7, 7)
    put(cv, img, x, y, scale=sc, angle=ang, alpha=al, glow=(0.55 * al if crit else 0.0))
    if crit and crit_label:
        lb = text(crit_label, ['xingkai'], 64 * k, fill=WHITE, stroke=6 * k, stroke_color=BLACK, rough=1.2 * k, seed=seed)
        put(cv, lb, x - img.shape[1] * 0.42 * sc, y - img.shape[0] * 0.55 * sc, scale=_keys(t, [(1, 0.0), (3, 1.2), (5, 1.0)]),
            angle=ang + 12, alpha=al)


def scatter(i, r=110, seed=0):
    """让多个伤害数字散开不叠：第 i 个数字的偏移 (dx, dy)（1080p 像素），直接传给 damage 的 offset。
    黄金角螺旋 + 固定种子抖动：越后面的越往外，横向拉宽（数字比较扁），整体偏上。"""
    rng = np.random.default_rng(int(seed) * 1000 + int(i))
    a = i * 2.39996 + rng.uniform(-0.35, 0.35)
    rad = r * np.sqrt(i + 0.6) * rng.uniform(0.85, 1.12)
    return (float(np.cos(a) * rad * 1.45), float(np.sin(a) * rad * 0.9 - r * 0.35))


# ---------------------------------------------------------------- 7. 连击数、经验获得
def combo(cv, t, hits, xy=(0.86, 0.38), label='连击', linger=34, seed=7):
    """连击数：hits = 每一击发生的帧（和 t 同一个起点）。打到第几下就显示几，每下弹一次；
    数字下面一道白条倒计时，最后一击后 linger 帧消失。"""
    hs = sorted(h for h in hits if h <= t)
    if not hs or t < 0:
        return
    n, last = len(hs), hs[-1]
    since = t - last
    if since > linger:
        return
    k = cv.k
    x, y = xy[0] * cv.W, xy[1] * cv.H
    al = 1 - _span(since, linger - 6, linger)
    num = text(str(n), 'impact', 150 * k, fill=WHITE, stroke=8 * k, stroke_color=BLACK, stroke2=4 * k, stroke2_color=ACC,
               hatch=dict(color=ACC, gap=8 * k, width=3.4 * k, angle=60, fade=(0.35, 1.0)), skew=-10, rough=1.0 * k, seed=seed)
    sc = _keys(since, [(0, 1.5), (2, 0.9), (4, 1.0)])
    sh = _shake(seed, t, 7 * k) if since < 3 else (0, 0)
    put(cv, num, x + sh[0], y + sh[1], anchor=(1.0, 0.62), scale=sc, alpha=al, glow=0.3 * al * (since < 4))
    lb = text(label, ['xingkai'], 70 * k, fill=ACC, stroke=6 * k, stroke_color=BLACK, rough=1.2 * k, seed=seed)
    put(cv, lb, x + 10 * k, y + 18 * k, anchor=(0, 0.5), angle=8, alpha=al)
    # 倒计时条
    frac = 1 - since / max(linger, 1)
    bw, bh = 250 * k, 12 * k
    bar = bar_image(bw, bh, frac, fill=WHITE, segs=0, k=k, slant=bh * 0.8, seed=seed + 40, empty_hatch=False)
    put(cv, bar, x - bw + 70 * k, y + 72 * k, anchor=(0, 0.5), alpha=al)


def exp_gain(cv, t, amount, pos=None, xy=None, to=None, fmt='+{} EXP', fly_at=8, fly_dur=12, card=None, seed=8):
    """经验获得：「+N EXP」在 pos / xy 处弹出，停一下，再划一道弧飞进状态牌的经验条（to 不给就飞向 card_xy）。
    card = 状态牌的 (x, y)（不给用默认位置）。到达后在落点闪一下。总长 = fly_at + fly_dur + 6 帧。"""
    if t < 0 or t > fly_at + fly_dur + 6:
        return
    k = cv.k
    p0 = _at(cv, pos, xy)
    if p0 is None:
        return
    tgt = to if to is not None else card_xy(cv, 'exp', *(card or (0.022, 0.032)))
    p1 = (tgt[0] * cv.W, tgt[1] * cv.H)
    img = text(fmt.format(amount), ['din', 'hiragino'], 58 * k, fill=ACC, stroke=5 * k, stroke_color=BLACK, stroke2=2.5 * k,
               stroke2_color=WHITE, tracking=0.04, skew=-8, seed=seed)
    arrive = fly_at + fly_dur
    if t < arrive:
        if t < fly_at:
            x, y = p0[0], p0[1] - 34 * k * _eo(t / max(fly_at, 1))
            sc = _keys(t, [(0, 0.3), (2, 1.3), (4, 1.0)])
        else:
            u = _eio(_span(t, fly_at, arrive)) ** 1.3
            a0 = np.array((p0[0], p0[1] - 34 * k))
            a2 = np.array(p1)
            a1 = (a0 + a2) / 2 + np.array((0, -220 * k))
            q = (1 - u) ** 2 * a0 + 2 * (1 - u) * u * a1 + u * u * a2
            x, y = q
            sc = 1.0 - 0.5 * u
            # 拖尾：沿路径往回一串越来越小的点，进光层
            mm = _mask(cv)
            for j in range(1, 9):
                uu = max(0.0, u - j * 0.03)
                qq = (1 - uu) ** 2 * a0 + 2 * (1 - uu) * uu * a1 + uu * uu * a2
                cv2.circle(mm, _i16(*qq), int(max(1.0, (11 - j) * k) * 16), int(255 * (1 - j / 9)), -1, cv2.LINE_AA, 4)
            light_mask(cv, mm, ACC, 1.6)
        put(cv, img, x, y, scale=sc, glow=0.25)
    else:
        e = _span(t, arrive, arrive + 6)
        r = (14 + 60 * _eo(e)) * k
        mm = _mask(cv)
        cv2.circle(mm, _i16(*p1), int(r * 16), 255, max(1, int(round(6 * k * (1 - e)))), cv2.LINE_AA, 4)
        light_mask(cv, mm, ACC, 2.0 * (1 - e))
        ui_mask(cv, mm, WHITE, 0.9 * (1 - e))


# ---------------------------------------------------------------- 8. LEVEL UP
RAYS = dict(n=72, length=(260, 1000), width=(3, 12), gap=(1.05, 1.45), skip=0.25, alpha=1.0, rest=0.3, decay=10,
            light=0.25, layer='ink_white')


def clear_mask(cv, ids='hero', pad=20, pos=None, near=None):
    """整屏 0..1 蒙版：1 = 要留空的地方（主体本身 + 外面一圈 pad 像素，1080p），给放射线这类「别压在主体上」的东西用。
    ids：'hero'（主角编号 2–19）/ 编号列表 / None；pos：(世界点, 半径米) 或它的列表，在这些点周围留空；
    near：比这个距离（米）近的像素都留空（相当于「线画在这个深度后面」）。什么都没盖到返回 None。"""
    m = np.zeros((cv.H, cv.W), np.uint8)
    if isinstance(ids, str) and ids == 'hero':
        ids = HERO_IDS
    if ids is not None and len(ids):
        m[np.isin(cv.id, np.asarray(ids))] = 1
    if near is not None:
        m[cv.z < near] = 1
    if pos is not None:
        lst = [pos] if (len(pos) == 2 and np.isscalar(pos[1])) else pos
        for p, r in lst:
            xy, d = cv.project([p])
            if d[0] > 0.05:
                cv2.circle(m, (int(xy[0, 0]), int(xy[0, 1])), max(1, int(r * cv.px_per_m(d[0]))), 1, -1)
    if not m.any():
        return None
    pp = max(1, int(round(pad * cv.k)))
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pp + 1, 2 * pp + 1)))
    f = cv2.GaussianBlur(m.astype(np.float32), (0, 0), max(0.8, pp * 0.3))
    return np.clip((f - 0.15) * 1.6, 0, 1)


def level_up(cv, t, word='LEVEL UP', sub=None, xy=(0.5, 0.42), hold=40, size=290, font='impact', rays=None,
             clear='hero', clear_pad=20, clear_pos=None, clear_near=None, seed=9, tc=None):
    """LEVEL UP：全片最重要的字。大字从镜头前砸进画面（缩放回弹，拖两层品牌色残影）、背后炸开放射线、品牌色冲击环和辉光，
    可带一行副标题。返回合成参数建议（冲击帧 flash），镜头的 draw 用 cfg.update(...) 并进返回值。总长 = hold + 8 帧。
    第 0 帧字就是实的（1.55 倍大），第 2 帧砸到原大，放射线和冲击环在第 2 帧炸开。

    rays    放射线参数，只给要改的（默认见 RAYS）：n 根数、length=(最短, 最长) 1080p 像素、width=(最细, 最粗) 外端半宽、
            gap 起点离字多远（字外圈的倍数）、skip 随机空掉的比例、alpha 炸开时的强度、
            rest 衰减完剩多少、decay 炸开后几帧衰减到 rest、light 进光层的比例、layer 'ink_white'（会被光染色）或 'ui'。
            rays=False 不画放射线。
    clear   放射线和冲击环要绕开的主体：'hero'（默认，主角编号 2–19）/ 编号列表 / None（不绕）；clear_pad 主体外留空多宽
            （1080p 像素）；clear_pos=(世界点, 半径米) 或它的列表，再在这些点周围留空；clear_near=米：比它近的东西都留空。
    """
    hint = {}
    if t < 0 or t > hold + 8:
        return hint
    k = cv.k
    W, H = cv.W, cv.H
    cx, cy = xy[0] * W, xy[1] * H
    img = text(word, [font, 'impact', 'hiragino'], size * k, fill=WHITE, stroke=12 * k, stroke_color=BLACK, stroke2=8 * k,
               stroke2_color=ACC, hatch=dict(color=ACC, gap=11 * k, width=5.8 * k, angle=60, fade=(0.25, 0.95)),
               skew=-12, tracking=0.03, rough=1.4 * k, seed=seed)
    e_out = _span(t, hold, hold + 8)
    sc = _keys(t, [(0, 1.55), (1, 1.22), (2, 0.9), (3, 1.07), (4, 0.98), (5, 1.0)]) * (1 + 0.035 * _span(t, 5, hold)) \
        * (1 + 0.25 * _ei(e_out, 2))
    al = 1.0 - _ei(e_out, 1.5)
    amp = 16 * k * (1 - _span(t, 2, 8)) if t >= 2 else 0.0
    sh = _shake(seed, t, amp)
    rc = dict(RAYS)
    rc.update(rays or {})
    keep = None
    if t >= 2 and (t < 13 or rays is not False):
        cm = clear_mask(cv, clear, clear_pad, clear_pos, clear_near) if (clear is not None or clear_pos is not None
                                                                          or clear_near is not None) else None
        keep = None if cm is None else 1.0 - cm
    if t >= 2:
        # 放射线（默认画在墨稿的白线层：会被光染色；绕开主体）
        if rays is not False:
            _rays(cv, t - 2, cx, cy, img.shape[1] * 0.5, img.shape[0] * 0.55, k, seed, fade=1 - e_out, rc=rc, keep=keep,
                  tc=None if tc is None else tc - 2)        # tc（12-03 播放速度）：出现后第几个成片帧，集中线按它数拍子
        # 冲击波环（光层，同样绕开主体：看起来是从主体后面扩出去）
        e = _span(t, 2, 13)
        if e < 1:
            mm = _mask(cv)
            rx, ry = (260 + 1500 * _eo(e, 2.5)) * k, (110 + 640 * _eo(e, 2.5)) * k
            cv2.ellipse(mm, _i16(cx, cy), _i16(rx, ry), 0, 0, 360, 255, max(1, int(round(16 * k * (1 - e)))), cv2.LINE_AA, 4)
            ring = mm.astype(np.float32) / 255.0
            if keep is not None:
                ring *= keep
            light_mask(cv, ring, ACC, 2.2 * (1 - e))
    if t == 2:
        hint['flash'] = 0.28
    elif t == 3:
        hint['flash'] = 0.10
    if t < 2:                                       # 冲进来的两帧：后面拖两圈更大、更淡的品牌色轮廓残影（只描边，不糊成一片）
        gh = _rim(img, 7 * k, ACC)
        for f_, a_ in ((1.55, 0.35), (1.25, 0.7)):
            put(cv, gh, cx, cy, scale=sc * f_, alpha=a_ * al, glow=0.8 * a_)
    gl = (0.25 if t < 2 else (1.1 if t < 6 else 0.75 + 0.15 * np.sin(t * 0.7))) * (1 - e_out)
    put(cv, img, cx + sh[0], cy + sh[1], scale=sc, alpha=al, glow=gl)
    if sub:
        sb = text(sub, ['din', 'pingfang'], 78 * k, fill=WHITE, stroke=7 * k, stroke_color=BLACK, tracking=0.08, skew=-8, seed=seed)
        tg = wipe(sb, _eo(_span(t, 6, 12)), 'lr', soft=0.12, seed=seed)
        put(cv, tg, cx + sh[0] * 0.5, cy + img.shape[0] * 0.5 * sc + 46 * k, alpha=1 - e_out)
    return hint


def _rays(cv, t, cx, cy, rx, ry, k, seed, fade=1.0, rc=None, keep=None, tc=None):
    """集中线：从字的外圈往画面外放射的白色尖楔（外粗内尖），每两帧换一次（像手绘的抖）。
    强度：炸开那一帧 alpha，之后 decay 帧内缓到 rest；keep 是 0..1 的整屏蒙版（主体处为 0，线在那里断开）。"""
    rc = rc or RAYS
    W, H = cv.W, cv.H
    rng = np.random.default_rng(seed * 31 + int(t if tc is None else tc) // 2)
    mm = np.zeros((H, W), np.uint8)
    n = max(1, int(rc['n']))
    grow = 0.4 + 0.6 * _eo(_span(t, 0, 4), 2)            # 砸下那一帧就炸开一大半
    for i in range(n):
        th = (i + rng.uniform(-0.4, 0.4)) / n * 2 * np.pi
        c, s = np.cos(th), np.sin(th)
        r0 = 1.0 / np.sqrt((c / max(rx, 1)) ** 2 + (s / max(ry, 1)) ** 2)     # 椭圆上那一点的半径
        r0 *= rng.uniform(*rc['gap'])
        L = rng.uniform(*rc['length']) * k * grow
        w = rng.uniform(*rc['width']) * k
        if rng.random() < rc['skip']:
            continue
        p0 = (cx + c * r0, cy + s * r0)
        p1 = (cx + c * (r0 + L), cy + s * (r0 + L))
        nx, ny = -s, c
        poly = np.array([p0, (p1[0] + nx * w, p1[1] + ny * w), (p1[0] - nx * w, p1[1] - ny * w)])
        cv2.fillPoly(mm, [np.round(poly * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    strength = rc['alpha'] * (1 - (1 - rc['rest']) * _eo(_span(t, 1, 1 + rc['decay']), 1.6)) * fade
    if strength <= 0.003:
        return
    a = mm.astype(np.float32) * (strength / 255.0)
    if keep is not None:
        a *= keep
    if rc['layer'] == 'ui':
        ui_mask(cv, a, WHITE, 1.0)
    else:
        cv.blit(a, layer=rc['layer'])
    if rc['light'] > 0:
        light_mask(cv, a * rc['light'], ACC, 1.0)


# ---------------------------------------------------------------- 9. 拟声字
def sfx(cv, t, s, pos=None, xy=None, size=230, angle=-10, style='white', font='weibei_sc', hold=12, shadow=True,
        rough=2.4, dry=0.35, spatter=8, seed=10):
    """拟声字（「斩」「轰」「破」）：跳出来、抖三帧、停一会儿、放大淡出。
    font 默认魏碑简体 weibei_sc：碑刻笔触、字形清楚，「斩」「轰」「击」「杀」都有。也可以传 'xingkai'（更潦草，
    但行楷的「斩」和「新」只差字头一点，单字容易读错）或 'weibei'（繁体字形）。
    整串换字体：font 里只要缺一个字，整串换成 weibei_sc，再不行换行楷，同一个词不会混两种字体。
    style = 'white'（白字黑边）或 'black'（黑字白边）；shadow 在后面错开一层品牌色（和字先合成一张再淡出）。
    pos 钉世界点，xy 按屏幕放。rough 毛边（1080p 像素）、dry 飞白 0..1、spatter 溅墨点个数。总长 = hold + 5 帧。"""
    if t < 0 or t > hold + 5:
        return
    p = _at(cv, pos, xy)
    if p is None:
        return
    k = cv.k
    boil = int(t) // 2 if t < 8 else 4             # 前几帧墨线跟着抖（每两帧换一次毛边）
    if style == 'black':
        fill, sc_, st = BLACK, WHITE, 10 * k
    else:
        fill, sc_, st = WHITE, BLACK, 11 * k
    img = text(s, [font, 'weibei_sc', 'xingkai'], size * k, fill=fill, stroke=st, stroke_color=sc_, rough=rough * k, dry=dry,
               spatter=spatter, whole=True, seed=seed + boil * 13)
    sc = _keys(t, [(0, 1.45), (1, 1.1), (2, 0.96), (3, 1.0)]) * (1 + 0.28 * _ei(_span(t, hold, hold + 5), 1.5))
    al = 1 - _span(t, hold + 1, hold + 5)
    sh = _shake(seed, t, 11 * k) if 1 <= t <= 4 else (0, 0)
    x, y = p[0] + sh[0], p[1] + sh[1]
    if shadow and t >= 1:
        mg, anc, gl = stack([(recolor(img, ACC), 12 * k, 14 * k), (img, 0, 0)], glow_layer=0)
        put(cv, mg, x, y, anchor=anc, scale=sc, angle=angle, alpha=al, glow=0.35 * al, glow_img=gl)
    else:
        put(cv, img, x, y, scale=sc, angle=angle, alpha=al)


# ---------------------------------------------------------------- 10. 片名卡
def title_card(cv, t, title, sub=None, xy=(0.5, 0.45), size=230, stagger=3, sweep_at=None, hold=None, font='xingkai',
               latin='impact', spacing=0.07, seed=11):
    """片名卡：题字一个字一个字刷出来（干笔、溅墨，白字黑边），下面一行英文宽字距小字 + 品牌色短斜杠，再一道光从左扫到右。
    font    题字字体（默认行楷；缺任何一个字就整串换下一个字体）；latin 英文数字用的字体（默认 Impact，传 None 跟 font 走）。
    spacing 平均字距（按字号的比例）。字距按每个字真实的字宽排，再加一点固定种子的疏密、高低、歪斜变化。
    sweep_at 光扫过的起始帧（默认字写完后）：一条品牌色高光带从字面上划过去（画在界面层，看得见），外面一圈辉光。
    hold 给了就在那一帧开始往右刷掉（8 帧）。"""
    if t < 0:
        return
    k = cv.k
    W, H = cv.W, cv.H
    cx, cy = xy[0] * W, xy[1] * H
    e_out = 0.0
    if hold is not None:
        e_out = _ei(_span(t, hold, hold + 8), 2)
        if e_out >= 1:
            return
    chain = list(_whole(_chain(font), title, latin))
    rng = np.random.default_rng(seed + 5)
    st = 7 * k
    items = []                                   # (图 或 None=空格, 占宽, 竖向偏移, 角度)
    for i, c in enumerate(title):
        if c.isspace():
            items.append((None, size * k * 0.28, 0.0, 0.0))
            continue
        isl = bool(latin) and _is_latin(c)
        im = text(c, chain, size * k, fill=WHITE, stroke=st, stroke_color=BLACK, rough=2.6 * k, dry=0.45 if isl else 0.7,
                  spatter=4 if isl else 8, latin=latin, seed=seed + 17 * i)
        w = _ink_w(c, chain, size * k, latin) + 2 * st
        items.append((im, w, rng.uniform(-0.035, 0.05) * size * k, rng.uniform(-2.5, 1.5) if isl else rng.uniform(-4.5, 3.5)))
    gaps = []
    chars = [c for c in title]
    for i, (a, b) in enumerate(zip(items[:-1], items[1:])):
        if a[0] is None or b[0] is None:
            gaps.append(0.0)
        elif latin and _is_latin(chars[i]) and _is_latin(chars[i + 1]):
            gaps.append(size * k * 0.025 * rng.uniform(0.6, 1.4))          # 英文字母之间收紧
        else:
            gaps.append(size * k * spacing * rng.uniform(0.45, 1.6))         # 中文有疏有密
    total = sum(it[1] for it in items) + sum(gaps)
    nchar = sum(1 for it in items if it[0] is not None)
    t_done = (nchar - 1) * stagger + 5
    s0 = t_done + 6 if sweep_at is None else sweep_at
    e_sw = _span(t, s0, s0 + 12)
    sweeping = 0 < e_sw < 1
    before = cv.ui[..., 3].copy() if sweeping else None
    x = cx - total / 2
    boxes = []
    j = 0
    for i, (im, w, dy0, ang) in enumerate(items):
        if im is None:
            x += w + (gaps[i] if i < len(gaps) else 0)
            continue
        t0 = j * stagger
        j += 1
        e = _span(t, t0, t0 + 5)
        if e > 0:
            dy = -14 * k * (1 - _eo(e)) + dy0
            piece = wipe(im, _eo(e, 2), 'tb', soft=0.18, rag=0.2, seed=seed + i)
            if e_out > 0:
                piece = wipe(piece, e_out, 'lr', soft=0.15, seed=seed + i, out=True)
            bx = put(cv, piece, x + w / 2, cy + dy, scale=_keys(t - t0, [(0, 1.18), (4, 1.0)]), angle=ang)
            if bx is not None:
                boxes.append(bx)
        x += w + (gaps[i] if i < len(gaps) else 0)
    # 一道光扫过：品牌色高光带 + 更亮的芯直接叠在字面上（界面层），光层只给外面一圈晕
    if sweeping and boxes:
        X0, Y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        X1, Y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        a0 = before[Y0:Y1, X0:X1]
        m = np.clip((cv.ui[Y0:Y1, X0:X1, 3] - a0) / np.maximum(1 - a0, 1e-3), 0, 1)      # 只取片名自己的像素
        yy, xx = np.mgrid[Y0:Y1, X0:X1].astype(np.float32)
        pos_ = X0 - 200 * k + (X1 - X0 + 400 * k) * _eio(e_sw)
        d = (xx + (yy - (Y0 + Y1) / 2) * 0.45) - pos_
        band = np.exp(-(d / (30 * k)) ** 2) * m
        core = np.exp(-(d / (8 * k)) ** 2) * m
        rgb = cv.ui[Y0:Y1, X0:X1, :3]
        b_ = (band * 0.9)[..., None]
        rgb[...] = rgb * (1 - b_) + np.asarray(ACC, np.float32) * b_
        c_ = (core * 0.85)[..., None]
        rgb[...] = rgb * (1 - c_) + np.array(TITLE_HOT, np.float32) * c_
        cv.light[Y0:Y1, X0:X1] += band[..., None] * np.asarray(ACC, np.float32) * 1.2
    # 英文小字 + 品牌色短斜杠
    if sub:
        e = _eo(_span(t, t_done - 1, t_done + 7))
        sb = text(sub, ['din', 'hiragino'], 50 * k, fill=WHITE, stroke=4 * k, stroke_color=BLACK, tracking=0.55, skew=-10, seed=seed)
        sb = wipe(sb, e, 'lr', soft=0.1, seed=seed + 50)
        if e_out > 0:
            sb = wipe(sb, e_out, 'lr', soft=0.15, seed=seed + 50, out=True)
        sy = cy + size * k * 0.72
        put(cv, sb, cx + 30 * k, sy)
        if e > 0:
            bar = Sprite(90 * k, 20 * k)
            bar.poly(para(0, 2 * k, 88 * k, 14 * k, 8 * k), ACC, rough=1.0 * k, seed=seed)
            put(cv, wipe(bar.rgba(), e, 'lr', seed=seed), cx - (sb.shape[1] if sb is not None else 0) / 2 - 70 * k, sy,
                glow=0.4 * (1 - e_out))


# ---------------------------------------------------------------- 11. 通用：打字机小字、取景框角标
def typewriter(cv, t, s, xy=(0.03, 0.27), size=38, cps=1.0, font='hiragino', color=WHITE, plate=True, cursor=True,
               hold=None, seed=12):
    """打字机式逐字出现的小字说明。xy 是左边中点；cps = 每帧出几个字；plate 垫一块半透明黑底、左边一道品牌色竖条。
    hold 给了就在那一帧开始淡出（6 帧）。"""
    if t < 0:
        return
    k = cv.k
    al = 1.0
    if hold is not None:
        al = 1 - _span(t, hold, hold + 6)
        if al <= 0:
            return
    n = int(min(len(s), np.floor(t * cps + 1e-6)))
    x, y = xy[0] * cv.W, xy[1] * cv.H
    full = text(s, [font, 'hiragino'], size * k, fill=color, seed=seed)
    if plate:
        pk = ('tw_plate', s, size, round(k, 4), seed, _hk(font))
        pl = _cget(pk)
        if pl is None:
            pw, ph = full.shape[1] + 64 * k, full.shape[0] + 22 * k
            sp = Sprite(pw, ph)
            sp.poly(para(0, 0, pw, ph, 10 * k), BLACK, alpha=0.72, rough=0.8 * k, seed=seed)
            sp.poly(para(0, 0, 9 * k + 8 * k, ph, 8 * k), ACC, rough=0.6 * k, seed=seed + 1)
            pl = _cput(pk, sp.rgba())
        put(cv, wipe(pl, _eo(_span(t, 0, 5)), 'lr', seed=seed), x, y, anchor=(0, 0.5), alpha=al * 0.95)
    if n > 0:
        part = text(s[:n], [font, 'hiragino'], size * k, fill=color, seed=seed)
        put(cv, part, x + 30 * k, y, anchor=(0, 0.5), alpha=al)
        cx_ = x + 30 * k + part.shape[1] + 4 * k
    else:
        cx_ = x + 30 * k
    if cursor and (n < len(s) or (int(t) // 6) % 2 == 0):
        # 光标：抗锯齿的品牌色小块，按正确的半透明叠加盖上去（淡出时不会在底板上抠出洞）
        mm = _mask(cv)
        x0, x1 = cx_, cx_ + size * k * 0.5
        y0, y1 = y - size * k * 0.42, y + size * k * 0.42
        cv2.fillPoly(mm, [np.array([_i16(x0, y0), _i16(x1, y0), _i16(x1, y1), _i16(x0, y1)], np.int32)], 255, cv2.LINE_AA, 4)
        ui_mask(cv, mm, ACC, al)


def corners(cv, t, inset=34, length=70, width=5, color=WHITE, ticks=True, seed=13):
    """屏幕四角的取景框角标（L 形手绘粗线），开场从外往里收进来；ticks 在左右两边中间各加一道短刻度。"""
    if t < 0:
        return
    k = cv.k
    W, H = cv.W, cv.H
    key = ('corner', round(k, 4), inset, length, width, _hk(color), seed)
    im = _cget(key)
    if im is None:
        L, w = length * k, width * k
        sp = Sprite(L + 12 * k, L + 12 * k)
        sp.line([(6 * k, 6 * k + L), (6 * k, 6 * k), (6 * k + L, 6 * k)], w, color, rough=0.9 * k, seed=seed)
        sp.poly([(6 * k - w / 2, 6 * k - w / 2), (6 * k + 2.4 * w, 6 * k - w / 2), (6 * k - w / 2, 6 * k + 2.4 * w)], ACC,
                rough=0.4 * k, seed=seed + 1)
        im = _cput(key, sp.rgba())
    e = _eo(_span(t, 0, 7))
    off = (1 - e) * 40 * k
    i = inset * k - 6 * k
    hh, ww = im.shape[:2]
    put(cv, im, i - off, i - off, anchor=(0, 0), alpha=e)
    put(cv, im[:, ::-1].copy(), W - i + off, i - off, anchor=(1, 0), alpha=e)
    put(cv, im[::-1, :].copy(), i - off, H - i + off, anchor=(0, 1), alpha=e)
    put(cv, im[::-1, ::-1].copy(), W - i + off, H - i + off, anchor=(1, 1), alpha=e)
    if ticks:
        mm = _mask(cv)
        for xx, d in ((inset * k - off, 1), (W - inset * k + off, -1)):
            cv2.line(mm, _i16(xx, H / 2), _i16(xx + d * 26 * k, H / 2), 255, max(1, int(round(3.0 * k))), cv2.LINE_AA, 4)
        ui_mask(cv, mm, color, e)
