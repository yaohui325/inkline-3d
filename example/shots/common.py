"""样片公共件：镜头家当 Kit、draw 里的公共底子（水面、水线圈、道具贴字、「妥」印）、界面（N 格任务栏、印飞进任务栏、
时间牌）、卡点回填、播放速度换算。每个镜头文件都 `from shots import common as C`。

全片的数（帧号、拍点、任务栏格数和时间、时间牌、卡点名）唯一来源是 storyboard/data.py，经 shots/plan.py 换成全片帧号；
这里只转一手（C.START、C.TB_DING …）。换一条片：改 data.py，这个文件不用动。

镜头文件约定：shots/<名字小写>.py，里面写 SEG / OFF / FRAMES 三个数（段、段内起始帧、帧数），和 build(ctx) / draw(ctx, f, P, cv)。
同一段的戏写进一个「世界文件」（比如 shots/e1_world.py，全部按全片帧号），镜头文件只给机位，build / draw 转给世界文件。

最小写法：

    from shots import common as C
    SEG, OFF, FRAMES = '1', 0, 60

    def build(ctx):
        kit = C.Kit(ctx, SEG, OFF, FRAMES, props={'bubble': ['bb']})
        kit.cue('land', kit.at(C.B('1', 'land')))          # 卡点回填：声音那一路读 work/cues/<镜头名>.json
        for f in kit.frames():                              # 第一次迭代前自动封口（场地、水花、特效 add_to）
            kit.stage(f)
            kit.hero(f, M2.POSES2['plant'], pos=(0, 0), yaw=0)
            kit.prop(f, 'bb', pos=(1.8, 0.2, 0), yaw=-90, rise=1.0, scale=2.4)
            kit.light(f, fill=2.0)
            kit.camera(f, (0.5, -5.0, 1.3), (0.6, 0.2, 0.8), lens=30)
        return kit.finish()

    def draw(ctx, f, P, cv):
        return C.draw_film(ctx, f, P, cv)                   # = draw_base（水面、水线圈、贴字、「妥」）+ draw_ui（任务栏、飞印、时间牌）

draw 里能读的（ctx.extra 里，世界坐标的列表，np.asarray(...) 转回来；f 是本镜头帧）：
  ctx.extra['kit']            dict(shot, seg, off, F, g0, …)；C.gf_of(ctx, f) = 全片帧号
  ctx.extra['heroes'][f][0]   柿子的点：head / eye_l / eye_r / mouth / stamp / staff_tip / hand_l / hand_r / chest / feet / water …
  ctx.extra['bots'][f]['big'] 小机器人的点：center / eyes / antenna / water …
  ctx.extra['props'][f][名字] 道具：kind / shown / face（贴字面四个角）/ face_id / base / top / center / waterline_seg …
                              气泡挂了徽章时另有 badge（字）/ badge_c（徽章中心）/ badge_d（直径米）/ badge_age（冒出后第几帧）
  ctx.extra['seals']          「妥」印：[{i 第几格, gs 盖下的全片帧, quad[f] 四个角, oid[f] 贴在哪个编号, on[f]}]
  ctx.extra['cams'][f]        [eye, target, lens]
"""
import os
import sys
import json
import zlib
import numpy as np
import geom as G
from pack import Pack
import comp
import ids
import rig
import hero as H
import props as PR
import props2 as P2
import day_moves2 as M2
import bot_v2
bot_v2.install(os.environ.get('BOT_V2', 'a'))    # 小机器人天线顶上用不发光的白球（'v1' = 发光的品牌色球）：画面里品牌色只留给焦点
import day_ui as DU
import day_ui2 as D2
import over as O
import brand
from stage import Stage, Spray, light_rig, SUN_E as _SUN_E
from fx import FXSet
from shots import plan as PL

FPS = PL.FPS
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # 工程目录（shots/ 的上一层）
CUE_DIR = os.path.join(ROOT, 'work', 'cues')                            # 卡点回填目录

# ================================================================ 全片的数（全部从 plan 转一手，改数去 storyboard/data.py）
ORDER = PL.ORDER
START = PL.START
SEG_FRAMES = PL.FRAMES
TOTAL = PL.TOTAL
B = PL.B                                   # B(段, 拍点名) → 全片帧号
beat_frames = PL.beat_frames
TB_ICONS, TB_N = PL.TB_ICONS, PL.TB_N
TB_SLAM, TB_FLY = PL.TB_SLAM, PL.TB_FLY
TB_FLY_START, TB_DING = PL.TB_FLY_START, PL.TB_DING
SIGNS = PL.SIGNS
SPEED_NUM, SPEED_DEN = PL.SPEED_NUM, PL.SPEED_DEN

# ================================================================ 场地、角色
STAGE_SEED = 3                                    # 场地种子：星星、云每个镜头都一样
STAGE_KW = dict(moon=False, far=False, lanes=())  # 不要场地自带的月亮、远景方块、门前长亮线：只留黑水和白网格
BOT_SIZE = dict(big=0.95, mid=0.80, small=0.62)   # 三只小机器人的身高（米）
BOTS = ('big', 'mid', 'small')
HERO_H = 1.594                                    # 柿子站直到头顶柿子的高度（米）

# 道具种类（Kit(props={种类: …}) 的键）：props.py 的 clock / phone / paper / camera / qr，props2.py 的 title / pillow /
# tcam / clap / bubble / tower。这条样片只用 title（片头牌）和 bubble（对话气泡）。
KINDS = dict(PR.KINDS)
KINDS.update(P2.KINDS)

SEAL_FRAC = 0.62          # 「妥」印贴在面上时边长占这一面短边的多少（不给 size 时）
SEAL_WATER = 0.34         # 直接盖在水面上的印多大（米）
SEAL_SINK_Z = 0.06        # 印的上沿低于这个高度（米）就算东西沉了，印留在它沉下去的那块水面上
_ALL_IDS = list(range(256))


# ================================================================ 写镜头的小工具
EASE = rig.EASE           # 'lin' / 'in' / 'out' / 'io' / 'snap' / 'over' / 'hold'


def _ease(name, u):
    if callable(name):
        return float(name(u))
    return float(EASE[name](float(u)))


def ramp(f, a, b, ease='io'):
    """第 a 帧到第 b 帧从 0 走到 1（之前 0、之后 1），ease 见 EASE。"""
    if b <= a:
        return 1.0 if f >= b else 0.0
    u = float(np.clip((f - a) / (b - a), 0.0, 1.0))
    return _ease(ease, u) if 0.0 < u < 1.0 else u


def keys(f, pts, ease='io'):
    """按时间在几个值之间缓动：pts = [(帧, 值), ...] 或 [(帧, 值, 这一段的缓动), ...]；值可以是数或数组。"""
    pts = sorted(pts, key=lambda p: p[0])
    v0 = np.asarray(pts[0][1], np.float64)
    if f <= pts[0][0]:
        return _out(v0)
    for a, b in zip(pts[:-1], pts[1:]):
        if f <= b[0]:
            e = b[2] if len(b) > 2 else ease
            u = ramp(f, a[0], b[0], e)
            va, vb = np.asarray(a[1], np.float64), np.asarray(b[1], np.float64)
            return _out(va + (vb - va) * u)
    return _out(np.asarray(pts[-1][1], np.float64))


def _out(v):
    return float(v) if np.ndim(v) == 0 else np.asarray(v, np.float64)


def decay(f, f0, k=4.0):
    """第 f0 帧起从 1 按指数衰减（k 帧降到 1/e），之前为 0。"""
    return 0.0 if f < f0 else float(np.exp(-(f - f0) / k))


def v3(p, z=0.0):
    """(x, y) 或 (x, y, z) → np.array 三维。"""
    p = np.asarray(p, np.float64).ravel()
    return np.array([p[0], p[1], z if len(p) < 3 else p[2]])


def back_out(u, s=1.4):
    """冒出来的过冲回弹：0 → 冲过 1 一点 → 1（s=1.4 冲过约 8%）。"""
    u = float(np.clip(u, 0.0, 1.0)) - 1.0
    return float(1 + (s + 1) * u ** 3 + s * u ** 2)


def yaw_to(p, q, off=0.0):
    """从 p 看向 q 的朝向（度，0 = +X）。"""
    return float(np.degrees(np.arctan2(q[1] - p[1], q[0] - p[0]))) + off


_DROP = ('M', 'J', 'mats', 'cape', 'Mw', 'Mr')


def _js(v):
    """numpy → 能进 JSON 的东西（保留 4 位小数，去掉 4×4 矩阵和披风质点）。"""
    if isinstance(v, dict):
        return {k: _js(x) for k, x in v.items() if k not in _DROP}
    if isinstance(v, (list, tuple)):
        return [_js(x) for x in v]
    if isinstance(v, np.ndarray):
        return np.round(v.astype(np.float64), 4).tolist() if v.dtype.kind == 'f' else v.tolist()
    if isinstance(v, np.floating):
        return round(float(v), 5)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, float):
        return round(v, 5)
    return v


def _arr(v):
    return None if v is None else np.asarray(v, np.float64)


# ================================================================ 播放速度
# 帧号分两种：「故事帧」= 分镜、plan、世界文件、卡点里的帧号（改速度不变）；「成片帧」= 真正渲染出来的第几帧。
# 成片第 n 帧画的是故事帧 n × 分子 / 分母。1 倍时两种帧号完全一样，下面这些函数原样返回。
# Kit 里的 f（kit.frames() 给的、kit.at 换出来的）都是「本镜头成片帧」；kit.gf(f) 给故事帧，kit.wt(f) 给故事秒。
# 时长（dur、hold、life …）一律按故事帧给。

def _snap(v):
    """浮点误差以内是整数就给 int。"""
    r = round(v)
    return int(r) if abs(v - r) < 1e-6 else float(v)


def out_first_of(gs, num=SPEED_NUM, den=SPEED_DEN):
    """故事帧 gs 以后（含）的第一个成片帧。"""
    return -((-int(round(gs * den * 1000))) // (num * 1000))


def _ui_protect():
    """改速度时界面上一帧都不能丢的几段（故事帧，两头都算），来自 plan.UI_PROTECT，重叠的并起来。"""
    out = []
    for a, b in sorted(PL.UI_PROTECT):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


_UI_TAB = {}
CATCH = 0.35       # 保护段放完以后追回真实时间：每个成片帧最多比平常多走这么多故事帧


def _catch_up(m, lag, S):
    """成片第 m 帧是保护段最后一帧、比真实时间晚 lag 个故事帧：之后几帧 [(成片帧, 故事帧)]，均匀追回。"""
    if lag <= CATCH:
        return []
    k = int(np.ceil(lag / CATCH - 1e-9))
    return [(m + j, (m + j) * S - lag * (1.0 - j / k)) for j in range(1, k)]


def ui_table(num=SPEED_NUM, den=SPEED_DEN):
    """全片每个成片帧给界面用的故事帧：平时是真实故事帧（小数）；保护段里一帧一个整数故事帧连着走（每一帧都画到，
    比真实时间最多晚一帧多），放完几帧慢慢追回。跨段切点的保护段在切点处拆开，保证在切点前放完。
    返回 [None 或 整数故事帧] × 成片帧数（None = 用真实故事帧）。"""
    key = (int(num), int(den))
    if key not in _UI_TAB:
        n_out = TOTAL * key[1] // key[0]
        tab = [None] * n_out
        if key[0] != key[1]:
            cuts = sorted(set(START.values()))
            pieces = []
            for a, b in _ui_protect():
                lo = a
                for c in cuts:
                    if lo < c <= b:
                        pieces.append((lo, c - 1, c))
                        lo = c
                pieces.append((lo, b, None))
            cur = -10 ** 9
            for a, b, c in pieces:
                na = max(out_first_of(a, *key), cur)
                ds = [d for d in TB_DING if a <= d <= b]
                if ds:       # 有「叮」的这一截按「叮」对齐：叮落在 out_first(叮)（和声音一样）
                    na = out_first_of(ds[0], *key) - (ds[0] - a)
                if c is not None:
                    na = min(na, out_first_of(c, *key) - (c - a))
                assert na >= cur, '界面时间表：%d–%d 和前一截重叠（切点 %s）' % (a, b, c)
                for j in range(b - a + 1):
                    if 0 <= na + j < n_out:
                        tab[na + j] = a + j
                cur = na + b - a + 1
            S = key[0] / key[1]
            ends = [m for m in range(n_out - 1) if tab[m] is not None and tab[m + 1] is None]
            starts = [m for m in range(1, n_out) if tab[m] is not None and tab[m - 1] is None]
            for m in ends:
                lag = m * S - tab[m]
                nc = [c for c in cuts if c > tab[m]]
                lim = out_first_of(nc[0], *key) if nc else n_out
                for q, v in _catch_up(m, lag, S):
                    if q >= lim or q >= n_out or tab[q] is not None:
                        break
                    tab[q] = v
            for m in starts:
                lead = tab[m] - m * S
                pc = [c for c in cuts if c <= tab[m]]
                lim = out_first_of(pc[-1], *key) if pc else 0
                for q, v in _catch_up(m, lead, S):
                    q = 2 * m - q
                    if q < lim or q < 0 or tab[q] is not None:
                        break
                    tab[q] = 2 * m * S - v
        _UI_TAB[key] = tab
    return _UI_TAB[key]


def ui_story(n, num=SPEED_NUM, den=SPEED_DEN):
    """全片成片第 n 帧给界面（任务栏、「妥」印、时间牌）用的故事帧。1 倍时就是 n。"""
    if num == den:
        return n
    tab = ui_table(num, den)
    v = tab[n] if 0 <= n < len(tab) else None
    return v if v is not None else _snap(n * num / den)


def ev_story(n, e, w=8, num=SPEED_NUM, den=SPEED_DEN):
    """对齐到事件 e（故事帧）的故事帧：e 以后的头 w 个成片帧一帧一个整数故事帧（冲击帧、放大回弹一帧不丢），
    之后几帧追回真实时间。1 倍时就是 n。"""
    if num == den:
        return n
    ne = out_first_of(e, num, den)
    if 0 <= n - ne < w:
        return int(e) + (n - ne)
    if n - ne >= w:
        m = ne + w - 1
        for q, v in _catch_up(m, m * num / den - (int(e) + w - 1), num / den):
            if q == n:
                return v
    return _snap(n * num / den)


def ev_g(g, e, w=8):
    """（build 里用）g 是某个成片帧的故事帧（kit.gf(f)）：换成对齐到事件 e 的故事帧，给只亮一两帧的东西用。1 倍原样返回。"""
    if SPEED_NUM == SPEED_DEN:
        return g
    return ev_story(int(round(g * SPEED_DEN / SPEED_NUM)), e, w)


# ================================================================ 「妥」印飞的时候不许切镜头
def fly_windows():
    """每一格「妥」印飞的那 7 帧：[(第几格, 起飞帧, 叮那一帧), …]（全片帧号，两头都算）。"""
    return [(i, a, b) for i, (a, b) in enumerate(zip(TB_FLY_START, TB_DING))]


def cut_in_fly(b):
    """全片第 b 帧前面切了一刀（b−1 和 b 不在同一个镜头）是不是切在某一格印飞的 7 帧中间：返回第几格或 None。"""
    for i, a, d in fly_windows():
        if a < b <= d:
            return i
    return None


# ================================================================ 镜头家当
class _StoryPack:
    """改速度时给「按本镜头故事帧算时间」的部件（props2.Foam 这类）用的场景包：写进场景包时把故事帧换成成片帧号。
    1 倍时 kit.spk 就是 kit.pk。"""
    _FRAME = ('xf', 'hide', 'dyn', 'glow', 'cam', 'sun_at', 'point_at')

    def __init__(self, kit):
        self._kit, self._pk = kit, kit.pk

    def __getattr__(self, k):
        v = getattr(self._pk, k)
        if k in self._FRAME:
            idx = self._kit.idx
            return lambda f, *a, **kw: v(idx(f), *a, **kw)
        return v


class Kit:
    """一个镜头的全套家当。

    kit = C.Kit(ctx, SEG, OFF, FRAMES, hero=True, bots=('big', 'mid', 'small'), props={...})
      SEG / OFF / FRAMES  镜头文件里那三个数（不给就从 shots.<镜头名> 模块里取）
      hero     要不要柿子（True / False，或 DayHero2 的参数 dict）
      bots     要哪几只小机器人（'big' / 'mid' / 'small'），() = 不要
      props    道具：{种类: 名字列表 / 个数 / {名字: 构造参数}}，例 {'bubble': ['bb'], 'title': {'tb': {}}}；kit.p['bb'] 取对象
      face     道具冒出时正面朝向的那一点（观众机位），不给 = (0.6, -5.0, 1.5)
      stage_kw 传给 Stage 的别的参数（clouds、stars …）；moon / far / lanes 固定关掉
      wind     披风的风（默认微风 H.gusty()）；seed 随机数种子（不给 = 按镜头名算）
    家当：kit.pk 场景包、kit.st 场地、kit.sp 水花、kit.fx 特效集、kit.h 柿子、kit.b['big'] 小机器人、kit.p['bb'] 道具。
    时间：kit.wt(f) 世界秒、kit.gf(f) 全片帧、kit.at(全片帧) 本镜头帧、kit.segf(f) 段内帧。
    登记水花 / 特效 / 道具冒出和被盖 / 小机器人计划都要在 kit.frames() 之前；「妥」印（kit.seal）、卡点（kit.cue）finish 之前都行。"""

    def __init__(self, ctx, seg=None, off=None, frames=None, hero=True, bots=BOTS, props=None, face=None, stage=True,
                 spray=True, fx=True, fx_reflect=0.0, stage_kw=None, wind=None, seed=None):
        self.shot = str(ctx.name).upper()
        if seg is None or off is None or frames is None:
            mod = sys.modules.get('shots.' + str(ctx.name).lower())
            seg = getattr(mod, 'SEG', None) if seg is None else seg
            off = getattr(mod, 'OFF', None) if off is None else off
            frames = getattr(mod, 'FRAMES', None) if frames is None else frames
        seg = str(seg).upper()
        if seg not in SEG_FRAMES:
            raise ValueError('%s：SEG=%r 不认识（应该是 %s 之一）' % (self.shot, seg, '、'.join(ORDER)))
        off, F = int(off), int(frames)
        if off < 0 or F < 1 or off + F > SEG_FRAMES[seg]:
            raise ValueError('%s：OFF=%d、FRAMES=%d 超出第 %s 段（本段 %d 帧）' % (self.shot, off, F, seg, SEG_FRAMES[seg]))
        row = PL.SHOT.get(self.shot)
        if row is not None and (row['seg'], row['off'], row['frames']) != (seg, off, F):
            raise ValueError('%s：SEG / OFF / FRAMES = %s / %d / %d，和 storyboard/data.py 里的 %s / %d / %d 不一样'
                             % (self.shot, seg, off, F, row['seg'], row['off'], row['frames']))
        self.seg, self.off, self.F = seg, off, F
        self.g0 = START[seg] + off
        # 播放速度：F = 本镜头故事帧数，N = 成片帧数（1 倍时 N = F）；n0 = 本镜头第一帧是全片成片第几帧
        self.num, self.den = SPEED_NUM, SPEED_DEN
        self.s1 = (self.num == self.den)
        self.S = self.num / self.den
        self.n0 = self.g0 if self.s1 else PL.out_first(self.g0)
        self.N = F if self.s1 else PL.out_first(self.g0 + F) - self.n0
        N = self.N
        self.seed = int(seed if seed is not None else zlib.crc32(self.shot.encode('utf-8')) % 100003)
        self.pk = pk = Pack(res=ctx.res, fps=ctx.fps, frames=N)
        self.spk = pk if self.s1 else _StoryPack(self)
        M2.FRAC_FRAMES = not self.s1                      # Strike 按小数故事帧算
        ids.apply_base(pk)
        if not stage:
            pk.add('floor', G.plane(400, 400), id=ids.FLOOR)
        skw = dict(stage_kw or {})
        skw.update(STAGE_KW)
        self.st = Stage(seed=STAGE_SEED, **skw) if stage else None
        self.sp = Spray(seed=self.seed) if spray else None
        self.fx = FXSet(self.seed, name='fx', reflect=fx_reflect) if fx else None
        if self.fx is not None and not self.s1:
            self.fx.k = self.S                            # 特效按故事帧走
        self.h = None
        if hero:
            hk = dict(fruit_light=2.5)
            if isinstance(hero, dict):
                hk.update(hero)
            self.h = M2.DayHero2('hero', **hk)
            self.h.add_to(pk)
        self.b = {k: M2.DayBot2(k, BOT_SIZE[k]).add_to(pk) for k in bots}
        for b_ in self.b.values():
            self._clock_bot(b_)
        self.p, self.kind = {}, {}
        for kind, spec in (props or {}).items():
            if kind not in KINDS:
                raise ValueError('道具种类 %r 不认识（认：%s）' % (kind, '、'.join(KINDS)))
            cls = KINDS[kind]
            if isinstance(spec, int):
                spec = ['%s%d' % (kind, i) for i in range(spec)]
            if not isinstance(spec, dict):
                spec = {n: {} for n in spec}
            for name, kw in spec.items():
                assert name not in self.p, '道具重名：' + name
                self.p[name] = (kw if isinstance(kw, PR.Prop) else cls(name, **(kw or {}))).add_to(pk)
                self.kind[name] = kind
        self.face_eye = v3(face if face is not None else (0.6, -5.0, 1.5))
        self.wind = H.gusty() if wind is None else wind
        self._closed = False
        self._plans, self._warm = {}, {}
        self._ready = False
        self._ev = {n: [] for n in self.p}
        self._seals = []
        self._cues = {}
        self._cam = [None] * N
        self._heroes = [[] for _ in range(N)]
        self._bots = [dict() for _ in range(N)]
        self._props = [dict() for _ in range(N)]
        self._eye = [None] * N
        self._staged = [False] * N
        self._lit = [False] * N
        self._fill = [None] * N
        self.hinfo = [None] * N

    # ---------------------------------------------------------------- 时间
    def wt(self, f):
        """本镜头第 f 帧的世界时间（秒）= 全片故事帧 / 24。水纹、水花都按它走，全片连续。"""
        return self.gf(f) / FPS

    def gf(self, f):
        """本镜头第 f 帧 → 全片帧号（故事帧；改速度以后可能是小数）。"""
        if self.s1:
            return self.g0 + f
        return _snap((self.n0 + f) * self.num / self.den)

    def at(self, gfr):
        """全片帧号 → 本镜头第几帧（plan 里的拍点、TB_DING 这些用它换算）。改速度以后是成片帧，可能带小数。"""
        if self.s1:
            return int(gfr) - self.g0
        return int(gfr) * self.den / self.num - self.n0

    def segf(self, f):
        """本镜头第 f 帧 → 段内第几帧。"""
        return self.off + f if self.s1 else _snap(self.gf(f) - START[self.seg])

    def el(self, f, f0):
        """本镜头成片帧 f0 到 f 之间走了多少故事帧。"""
        return f - f0 if self.s1 else (f - f0) * self.num / self.den

    def dur(self, n):
        """n 个故事帧 = 多少个成片帧。"""
        return n if self.s1 else n * self.den / self.num

    def fl(self, f):
        """本镜头成片帧 f → 本镜头故事帧（按故事帧算时间的部件用：部件.place(kit.spk, kit.fl(f), …)）。"""
        return f if self.s1 else _snap(self.gf(f) - self.g0)

    def wt_l(self, fs):
        """本镜头故事帧 fs → 世界秒。"""
        return (self.g0 + fs) / FPS

    def at_l(self, fs):
        """本镜头故事帧 fs → 本镜头成片帧（可能带小数）。"""
        return fs if self.s1 else (self.g0 + fs) * self.den / self.num - self.n0

    def idx(self, fs):
        """本镜头故事帧 fs → 本镜头成片帧号（整数，场景包下标）。"""
        return fs if self.s1 else int(round(self.at_l(fs)))

    def ui(self, f):
        """本镜头成片帧 f → 界面用的故事帧（ui_story：「妥」印揭起、飞、「叮」那几帧一帧不丢）。"""
        return self.g0 + f if self.s1 else ui_story(self.n0 + f, self.num, self.den)

    def _clock_bot(self, b):
        """小机器人天线弹簧、眨眼按故事时间走。"""
        if not self.s1:
            b.spring_fps = FPS / self.S
        return b

    # ---------------------------------------------------------------- 封口
    def frames(self):
        """封口（场地、水花、特效 add_to；按计划出小机器人踩水的水花；预热天线），返回 range(N)。"""
        self._close()
        return range(self.N)

    def _close(self):
        if self._closed:
            return
        for key, pl in self._plans.items():
            if pl['splash'] and self.sp is not None:
                self._plan_splash(key, pl)
        if self.st is not None:
            self.st.add_to(self.pk)
        if self.sp is not None:
            self.sp.add_to(self.pk)
        if self.fx is not None:
            self.fx.add_to(self.pk)
        for key in self.b:
            if key in self._warm:
                continue
            pl = self._plans.get(key)
            if pl is not None:
                self.bot_warm(key, pl['fn'], range(-pl['pre'], 0))
        self._closed = True

    # ---------------------------------------------------------------- 场地、灯、相机
    def stage(self, f, t=None, **kw):
        """摆水面（永远不出关卡门、不出远景方块）。t 不给 = 世界时间。"""
        self._close()
        if self.st is None:
            self.pk.xf(f, 'floor', np.eye(4))
        else:
            kw['gate'] = False
            kw['far'] = False
            self.st.place(self.pk, f, t=self.wt(f) if t is None else t, **kw)
        self._staged[f] = True

    def light(self, f, energy=_SUN_E, fill=0.0, fill_pos=None):
        """主光。要看清脸就给 fill（点光，1.5–3 合适）；fill_pos 不给：放在他头和相机之间偏上偏右。"""
        light_rig(self.pk, f, energy)
        self._lit[f] = True
        self._fill[f] = (float(fill), None if fill_pos is None else v3(fill_pos))

    def camera(self, f, eye, target, lens=28.0, roll=0.0, shake=1.0):
        """放相机（自动叠特效给的镜头抖动，shake 是倍数，0 = 不抖）。lens 毫米（横向 36 毫米底片）。"""
        eye, target = v3(eye), v3(target)
        if self.fx is not None and shake:
            sh = self.fx.shake(f) * shake
            eye, target = eye + sh, target + sh
        self.pk.cam(f, G.look_at(eye, target, roll=roll), float(lens))
        self._cam[f] = (eye, target, float(lens))

    # ---------------------------------------------------------------- 柿子
    def hero(self, f, pose, pos=(0, 0), yaw=0.0, rt=None, cape='sim', wind=None, **kw):
        """摆柿子（day_moves2.DayHero2）：pose 姿势，pos 脚底位置，yaw 朝向（度，0 = +X）。rt 给了就直接用
        （day_moves2.Strike 的 at(f) 返回 (pose, rt, kw)：kit.hero(f, pose, rt=rt, **kw)）。kw 原样给 DayHero2.place：
        brow / mouth / blink / gaze / lid / nod / turn / cape_sink …。第一次调用时按这一帧的姿势把披风预跑到静止。返回 info。"""
        self._close()
        if rt is None:
            rt = H.root(v3(pos), yaw)
        w = self.wind if wind is None else wind
        if not self.s1:
            kw.setdefault('dt', self.S / FPS)
        if not self._ready:
            self.h.reset(pose, rt, w, frames=40, turn=kw.get('turn', 0.0), nod=kw.get('nod', 0.0))
            self._ready = True
        info = self.h.place(self.pk, f, pose, rt, wind=w, cape=cape, **kw)
        a = M2.DayHero2.anchors(info)
        self._heroes[f].insert(0, a)
        self.hinfo[f] = info
        if 'eye_l' in info and 'eye_r' in info:
            self._eye[f] = (np.asarray(info['eye_l'], np.float64) + np.asarray(info['eye_r'], np.float64)) / 2
        return info

    def hero_warm(self, fn, frames):
        """开拍前预跑柿子（接戏用）：fn(f) → (姿势, rt)，frames 是负的帧号（如 range(-20, 0)）。"""
        for i, f in enumerate(list(frames)):
            pose, rt = fn(f)
            if i == 0:
                self.h.reset(pose, rt, self.wind)
            elif self.s1:
                self.h.simulate(pose, rt, self.wind)
            else:
                self.h.simulate(pose, rt, self.wind, dt=self.S / FPS)
        self._ready = True

    # ---------------------------------------------------------------- 小机器人
    def bot_plan(self, key, fn, splash=True, pre=14):
        """给一只小机器人定动作计划：fn(f) → dict(pos=(x, y[, z]), yaw=0, action='idle', t=秒, **opt)（t 不给 = 世界时间；
        opt 原样给 DayBot2.place：eye / blink / sink / bulge / mouth / dur / dist …）。fn 要能接负的帧号，返回 None = 这帧不摆。
        splash=True：封口时空跑一遍，脚踩下去那帧在脚下出一小簇水花。要在 frames() 之前调。"""
        assert not self._closed, 'bot_plan 要在 kit.frames() 之前调'
        self._plans[key] = dict(fn=fn, splash=splash, pre=int(pre))

    def bots(self, f):
        """按计划摆所有定了计划的小机器人，返回 {key: info}。"""
        out = {}
        for k, pl in self._plans.items():
            d = pl['fn'](f)
            if d is not None:
                out[k] = self.bot(f, k, **d)
        return out

    def _bot_args(self, d, f):
        d = dict(d)
        if d.get('t') is None:
            d['t'] = self.wt(f)
        d['pos'] = v3(d.get('pos', (0, 0)))
        return d

    def bot_warm(self, key, fn, frames):
        """接戏用：拿 fn(f) 在 frames 这些帧上空跑一遍替身，把天线弹簧、眼型接到本镜第 0 帧前。"""
        fs = [f for f in frames if fn(f) is not None]
        twin = self._clock_bot(type(self.b[key])(key, BOT_SIZE[key]))
        scratch = Pack(frames=max(len(fs), 1))
        twin.add_to(scratch)
        for i, f in enumerate(fs):
            twin.place(scratch, i, **self._bot_args(fn(f), f))
        self.b[key].set_state(twin.state(), 0)
        self._warm[key] = True

    def bot(self, f, key, pos=(0, 0), yaw=0.0, action='idle', t=None, frozen=False, **opt):
        """摆一只小机器人（DayBot2.place 的包装）。第一次调用前没预热过，就按这一帧的动作原地预热 12 帧。"""
        self._close()
        if key not in self._warm:
            d0 = dict(pos=pos, yaw=yaw, action=action, **opt)
            t0 = self.wt(f) if t is None else t
            self.bot_warm(key, lambda ff: dict(d0, t=t0 + self.el(ff, f) / FPS), range(f - 12, f))
        info = self.b[key].place(self.pk, f, pos=v3(pos), yaw=yaw, action=action, t=self.wt(f) if t is None else t,
                                 frozen=frozen, **opt)
        self._bots[f][key] = info
        return info

    _NO_SPLASH = ('prone', 'fall', 'tumble', 'down', 'sit', 'drift', 'massage', 'snorkel', 'hold_breath', 'dive', 'breach',
                  'topple', 'press', 'pounce', 'pounce_air')

    def _plan_splash(self, key, pl):
        """空跑计划，找出脚踩下去的帧，在脚下登记水花（脚离水 5 厘米以上的、沉水的、趴着坐着的不出）。"""
        fn, size = pl['fn'], BOT_SIZE[key]
        fs = [f for f in range(-pl['pre'], self.N) if fn(f) is not None]
        twin = self._clock_bot(type(self.b[key])(key, size))
        scratch = Pack(frames=max(len(fs), 1))
        twin.add_to(scratch)
        prev = None
        for i, f in enumerate(fs):
            d = self._bot_args(fn(f), f)
            act = d.get('action', 'idle')
            act = act if isinstance(act, str) else max(act, key=lambda a: a[2])[0]
            d['spring'] = False
            r = twin.place(scratch, i, **d)
            if prev is not None and act not in self._NO_SPLASH and d.get('sink') is None:
                heading = np.array([np.cos(np.radians(d.get('yaw', 0.0))), np.sin(np.radians(d.get('yaw', 0.0))), 0.0])
                for s in 'lr':
                    p = r.get('foot_' + s)
                    if p is None or ('contact_' + s) not in prev:
                        continue
                    if prev['contact_' + s] < 0.5 <= r['contact_' + s] and abs(p[2]) < 0.05:
                        big = 1.6 if act in ('leap', 'dash') else 1.0
                        self.sp.emit(self.wt(f), (p[0], p[1], 0.0), G.norm(-0.45 * heading + np.array((0, 0, 1.0))),
                                     n=int((5 + 6 * size) * big), speed=(2.0 + 1.8 * size) * big ** 0.5, spread=32,
                                     size=0.45 + 0.4 * size, ring=False)
                        self.sp.ripple(self.wt(f), (p[0], p[1], 0.0), r_max=0.35 + 0.5 * size * big, life=0.7, power=0.5,
                                       rings=1)
            prev = r

    # ---------------------------------------------------------------- 道具
    def prop(self, f, name, pos=None, yaw=0.0, rise=1.0, squash=1.0, t=None, mark=True, water=True, badge=None,
             badge_t0=None, badge_d=0.5, note=None, **act):
        """摆道具 name 的第 f 帧：pos 位置（道具原点，多在底面中心；可以给 z），yaw 朝向（度，正面朝 +X 转过去），
        rise 0..1 冒出水面多少（0 = 不摆），squash 压扁。t 不给 = 世界时间。act = 道具自己的动作参数
        （片头牌 tilt / drop / wob / roll / speed / stuck —— TitleBoard.motion 的结果直接 **展开；气泡 press / poke / tail_*；都认 scale）。
        mark=False：这一帧不贴字（片名、在吗）；water=False：不画这个道具的水线。
        badge='1'：气泡右上角挂一个品牌色小圆徽章（字是 badge），直径 badge_d 米；badge_t0 = 徽章冒出来那一帧（本镜头帧，
        冒出来时放大回弹；不给 = 一直在）。note：别的要带给 draw 的数（dict，原样存进这一帧的记录，比如往下砸的速度）。
        返回 info（没摆时 dict(shown=False)）。"""
        self._close()
        kind = self.kind[name]
        rec = dict(kind=kind, shown=False, act=_js(act), mark=bool(mark), water=bool(water), rise=round(float(rise), 4),
                   squash=round(float(squash), 4))
        info = None
        if pos is not None and rise > 0:
            tt = self.wt(f) if t is None else t
            info = self.p[name].place(self.pk, f, v3(pos), float(yaw), float(rise), float(squash), t=tt, **act)
            for k, v in info.items():
                if k in _DROP or k in rec:
                    continue
                if isinstance(v, np.ndarray) and v.shape == (4, 4):
                    continue
                rec[k] = _js(v)
            rec['shown'] = bool(info.get('shown', True))
            rec['yaw'] = round(float(yaw), 3)
            if badge is not None and kind == 'bubble':
                c = self.badge_spot(info)
                age = None if badge_t0 is None else _snap(self.el(f, badge_t0))
                rec.update(badge=str(badge), badge_c=_js(c), badge_d=float(badge_d), badge_age=age)
        if note:
            rec.update(_js(dict(note)))
        self._props[f][name] = rec
        return info if info is not None else dict(shown=False)

    @staticmethod
    def badge_spot(info):
        """气泡 info → 右上角徽章中心（世界坐标）：props2.Bubble 左上角「头像牌」挂点沿字面横向对称到右边。"""
        q = np.asarray(info['face'], np.float64)
        right = G.norm(np.asarray(info['right'], np.float64))
        av = np.asarray(info['avatar'], np.float64)
        return av + right * 2.0 * float(np.dot(q.mean(axis=0) - av, right))

    # ---------------------------------------------------------------- 「妥」印
    def seal(self, i, f_stamp, where, size=None, tilt=0.0, pop=4, spot=None):
        """登记一个「妥」印：属于任务栏第 i 格（0 起），本镜头第 f_stamp 帧盖下（可以是负数 = 镜头开始前就盖好了）。
        where 贴在哪：道具名（'bb'）贴在道具的贴字面上；世界点 (x, y) 直接平躺在那块水面上（边长 size，默认 0.34 米）。
        spot：贴在面上的哪一点。None = 字面正中；'badge' = 气泡右上角徽章那儿（盖住徽章）。
        tilt：躺在水面上的印远端往上翘多少度。pop：盖下时放大回弹几帧（0 = 直接出现）。
        谁画什么按 day_ui2.seal_state 定：还没揭 → draw_base 贴在原处；正在飞（6 帧）→ draw_ui 从原处飞进那一格；飞进以后谁都不画。
        规矩：起飞那一帧到「叮」这 7 帧中间不许切镜头（finish 和 check.py 都查）。"""
        i = int(i)
        assert 0 <= i < len(TB_FLY_START), '「妥」印的格子是 0..%d（storyboard/data.py 的 FLIGHTS 里登记过的）' % (len(TB_FLY_START) - 1)
        if not isinstance(where, str):
            where = tuple(float(x) for x in np.asarray(where, np.float64).ravel()[:3])
        self._seals.append(dict(i=i, f0=int(f_stamp) if self.s1 else float(f_stamp), where=where,
                                size=None if size is None else float(size), tilt=float(tilt), pop=int(pop), spot=spot))

    def _seal_target(self, where, f, spot=None):
        """「妥」印要贴的那一面第 f 帧在哪：(四个角, 中心, 编号)；这一帧找不到返回 None。"""
        r = self._props[f].get(where)
        if r is None or not r.get('shown') or r.get('face') is None:
            return None
        face = _arr(r['face'])
        c = face.mean(axis=0)
        if spot == 'badge':
            q = self._props[f][where]
            if q.get('badge_c') is not None:
                c = _arr(q['badge_c'])
            else:
                inf = dict(face=face, right=r['right'], avatar=r['avatar'])
                c = self.badge_spot(inf)
        return face, c, r.get('face_id')

    def _water_quad(self, c, s, tilt, f):
        """平躺在水面 c 处、边长 s 的印：上边朝着远离镜头的方向（从镜头看字是正的），tilt 度远端往上翘。"""
        if not self.s1:
            f = int(np.floor(f + 1e-6))
        cam = self._cam[f] if 0 <= f < self.N and self._cam[f] is not None else next(c_ for c_ in self._cam if c_ is not None)
        eye, tgt = cam[0], cam[1]
        fwd = np.array([tgt[0] - eye[0], tgt[1] - eye[1], 0.0])
        if np.linalg.norm(fwd) < 1e-6:
            fwd = np.array([0.0, 1.0, 0.0])
        fwd = G.norm(fwd)
        right = G.norm(np.cross(fwd, (0.0, 0.0, 1.0)))
        a = np.radians(tilt)
        up = fwd * np.cos(a) + np.array((0.0, 0.0, 1.0)) * np.sin(a)
        c = np.array([c[0], c[1], 0.004])
        cen = c - fwd * s / 2 + up * s / 2
        return DU.quad(cen, right, up, s, s)

    def _seal_track(self, s):
        F, i, w = self.N, s['i'], s['where']
        quads, oids, on = [None] * F, [None] * F, [None] * F
        side = s['size']
        water = None
        if not isinstance(w, str):
            water = (np.asarray(w, np.float64), side or SEAL_WATER, max(s['f0'], 0))
        frozen, last_c = None, None
        for f in range(F):
            g = self.ui(f)                 # 揭起、飞、「叮」按界面时间判，和 draw_ui 一帧不差
            if f < s['f0']:
                continue
            st = D2.seal_state(g, i)
            if st == D2.SEAL_GONE:
                continue
            if st == D2.SEAL_FLYING and frozen is not None:
                quads[f], oids[f], on[f] = frozen
                continue
            q, oid, who = None, None, None
            if water is None:
                tgt = self._seal_target(w, f, s.get('spot'))
                if tgt is not None:
                    face, c, fid = tgt
                    right, upv = face[1] - face[0], face[0] - face[3]
                    if side is None:
                        side = SEAL_FRAC * min(np.linalg.norm(right), np.linalg.norm(upv))
                    sq = DU.quad(c, right, upv, side, side)
                    if sq[:, 2].max() >= SEAL_SINK_Z:
                        q, oid, who = sq, (_ALL_IDS if s.get('spot') else fid), w
                        last_c = c
                    else:
                        water = (c, side, f)
                elif last_c is not None:
                    water = (last_c, side, f)
            if water is not None:
                q, oid, who = self._water_quad(water[0], water[1], s['tilt'], water[2]), ids.FLOOR, None
            if q is None:
                continue
            quads[f], oids[f], on[f] = q, oid, who
            if st == D2.SEAL_BEFORE:
                frozen = (q, oid, None)
        return dict(i=i, f0=s['f0'], gs=self.g0 + s['f0'] if self.s1 else self.gf(s['f0']), pop=s['pop'], where=_js(w),
                    quad=[_js(q) if q is not None else None for q in quads], oid=[_js(o) for o in oids], on=on)

    # ---------------------------------------------------------------- 卡点回填
    def cue(self, name, *frames):
        """登记卡点：name 是 plan.CUES 里的卡点名（= storyboard/data.py 里带 sound 的拍点名），frames 是本镜头帧
        （一个或几个，也可以给列表；可以带小数）。finish 时换成全片帧写进 work/cues/<镜头名>.json =
        {"seg": 段, "cues": {卡点名: [全片帧, …]}}。同一个卡点只能由一个镜头回填；个数要和分镜里的一样。"""
        if name not in PL.CUES:
            raise ValueError('卡点名 %r 不认识（storyboard/data.py 里带 sound 的拍点：%s）' % (name, '、'.join(PL.CUES)))
        want = PL.CUES[name]
        if want['seg'] != self.seg:
            raise ValueError('卡点 %s 属于第 %s 段，镜头 %s 在第 %s 段' % (name, want['seg'], self.shot, self.seg))
        vals = []
        for x in frames:
            vals.extend(list(x) if isinstance(x, (list, tuple, np.ndarray)) else [x])
        lo, hi = START[self.seg], START[self.seg] + SEG_FRAMES[self.seg]
        for x in vals:
            g = self.g0 + float(x) if self.s1 else self.gf(float(x))
            if not lo <= g <= hi:
                raise ValueError('卡点 %s 的本镜头第 %s 帧 = 全片 %.1f 帧，不在第 %s 段里（%d–%d）' % (name, x, g, self.seg, lo, hi))
            g = int(round(g)) if abs(g - round(g)) < 1e-6 else round(g, 2)
            self._cues.setdefault(name, []).append(g)
        if len(self._cues[name]) != len(want['frames']):
            raise ValueError('卡点 %s 分镜里有 %d 下，回填了 %d 下' % (name, len(want['frames']), len(self._cues[name])))

    def _write_cues(self):
        try:
            import shots
            official = self.shot in [s.upper() for s in shots.ORDER]
        except ImportError:
            official = False
        if not official:                           # 只有 shots.ORDER 里的正式镜头才回填（测试镜头不写）
            return None
        path = os.path.join(CUE_DIR, self.shot + '.json')
        if not self._cues:
            if os.path.exists(path):
                os.remove(path)
            return None
        os.makedirs(CUE_DIR, exist_ok=True)
        data = dict(seg=self.seg, cues={k: sorted(v) for k, v in sorted(self._cues.items())})
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        return path

    # ---------------------------------------------------------------- 收尾
    def _warn(self, msg):
        print('[common] %s：%s' % (self.shot, msg), file=sys.stderr)

    def finish(self):
        """补齐没摆的场地和灯、摆水花和特效、算「妥」印每帧的位置、写卡点、存 draw 要用的东西进 pk.extra，返回场景包。"""
        self._close()
        pk = self.pk
        for f in range(self.N):
            assert self._cam[f] is not None, '%s 第 %d 帧没放相机（kit.camera）' % (self.shot, f)
            if not self._staged[f]:
                self.stage(f)
            if not self._lit[f]:
                self.light(f)
        any_fill = any(fl[0] > 0 for fl in self._fill)
        if any_fill:
            pk.point('kit.fill')
        for f in range(self.N):
            eye, tgt, _ = self._cam[f]
            if any_fill:
                fe, fp = self._fill[f]
                if fp is None:
                    fwd = G.norm(tgt - eye)
                    right = G.norm(np.cross(fwd, (0, 0, 1)))
                    if self.hinfo[f] is not None:
                        hd = np.asarray(self.hinfo[f]['head'], np.float64)
                        fp = hd + G.norm(eye - hd) * 1.6 + np.array((0, 0, 0.55)) + right * 0.35
                    else:
                        fp = eye + np.array((0, 0, 0.8)) + right * 0.4
                pk.point_at(f, 'kit.fill', fp, fe)
            if self.sp is not None:
                self.sp.place(pk, f, t=self.wt(f), cam=eye)
            if self.fx is not None:
                self.fx.place(pk, f)
        g1 = self.g0 + self.F
        for b, what in ((self.g0, '开头'), (g1, '结尾')):
            i = cut_in_fly(b)
            if i is not None:
                self._warn('%s（全片第 %d 帧）切在第 %d 格「妥」印飞的 %d–%d 帧中间，揭起到「叮」要在同一个镜头里'
                           % (what, b, i + 1, TB_FLY_START[i], TB_DING[i]))
        for i, a, d in fly_windows():
            if self.g0 <= a < g1 and not any(s['i'] == i for s in self._seals):
                self._warn('第 %d 格的「妥」印在本镜头里起飞，但没登记印（kit.seal(%d, 盖下的帧, 贴在哪)）' % (i + 1, i))
        ex = pk.extra
        ex['heroes'] = self._heroes
        ex['eye'] = [_js(e) for e in self._eye]
        ex['bots'] = [{k: _js(v) for k, v in d.items()} for d in self._bots]
        ex['props'] = self._props
        ex['seals'] = [self._seal_track(s) for s in self._seals]
        ex['cams'] = [[_js(e), _js(t), l] for e, t, l in self._cam]
        if self.st is not None:
            ex['stage'] = self.st.dump()
        if self.sp is not None:
            ex['spray'] = self.sp.dump()
        if self.fx is not None:
            ex['fx'] = self.fx.dump()
        ex['cues'] = {k: sorted(v) for k, v in self._cues.items()}
        ex['kit'] = dict(shot=self.shot, seg=self.seg, off=self.off, F=self.N, g0=self.g0)
        if not self.s1:                    # 改速度：F 是成片帧数，FS 故事帧数，n0 第一帧是全片成片第几帧，spd 播放速度
            ex['kit'].update(FS=self.F, n0=self.n0, spd=[self.num, self.den])
        self._write_cues()
        return pk


# ================================================================ draw：帧号
def gf_of(ctx, f):
    """draw 里：本镜头第 f 帧 → 全片帧号（改速度以后是故事帧，可能带小数）。"""
    K = ctx.extra['kit']
    if 'spd' not in K:
        return int(K['g0']) + int(f)
    num, den = K['spd']
    return _snap((int(K['n0']) + int(f)) * num / den)


def _n_spd(ctx, f):
    """(全片成片帧号, 分子, 分母)；1 倍的包返回 (全片帧号, 1, 1)。"""
    K = ctx.extra['kit']
    if 'spd' not in K:
        return int(K['g0']) + int(f), 1, 1
    return int(K['n0']) + int(f), int(K['spd'][0]), int(K['spd'][1])


def ui_of(ctx, f):
    """draw 里：界面（任务栏、「妥」印、时间牌）用的故事帧（见 ui_story）。1 倍时 = gf_of。"""
    n, num, den = _n_spd(ctx, f)
    return n if num == den else ui_story(n, num, den)


def ev_of(ctx, f, e, w=8):
    """draw 里：对齐到事件 e（全片故事帧）的故事帧：e 以后头 w 个成片帧是 e, e+1, …（放大回弹、冲击那一帧一帧不丢）。"""
    n, num, den = _n_spd(ctx, f)
    return n if num == den else ev_story(n, e, w, num, den)


def cad_of(ctx, f, every=2):
    """draw 里：「每 every 帧抖一下」的第几拍，按成片帧数。1 倍的包返回 None（各部件照旧按自己的帧号数）。"""
    n, num, den = _n_spd(ctx, f)
    return None if num == den else n // int(every)


def _row(E, key, f, empty):
    rows = E.get(key)
    if not rows or f >= len(rows) or rows[f] is None:
        return empty
    return rows[f]


# ================================================================ 贴图（不预乘 RGBA，带缓存）
_TEX = {}


def _cached(key, make):
    if key not in _TEX:
        _TEX[key] = make()
    return _TEX[key]


def tex_title(text=None, size=180):
    """片名贴图：白底黑字（兰亭黑特粗），一粗一细两道黑框，边缘略毛糙（样式同 day_ui2.tex_title，字从 data.py 的片名来）。
    字少的时候两边多留白，整张宽高比和片头牌字面一样（props2.TB_TEX_ASPECT ≈ 4.65:1），贴上去不会两边露黑。"""
    text = PL.TITLE if text is None else text

    def make():
        ti = O.text(text, D2.TITLE_FONT, size, fill=O.BLACK, tracking=0.12, rough=size * 0.006, seed=61)
        th, tw = ti.shape[:2]
        m = size * 0.05
        pady = size * 0.36
        H_ = th + 2 * pady
        padx = max(size * 0.46, (P2.TB_TEX_ASPECT * (H_ + 2 * m) - 2 * m - tw) / 2)
        W_ = tw + 2 * padx
        sp = O.Sprite(W_ + 2 * m, H_ + 2 * m)
        rect = [(m, m), (W_ + m, m), (W_ + m, H_ + m), (m, H_ + m)]
        sp.poly(rect, O.WHITE, rough=size * 0.008, seed=62)
        sp.line(rect, size * 0.075, O.BLACK, rough=size * 0.008, seed=63, closed=True)
        q = size * 0.15
        inner = [(m + q, m + q), (W_ + m - q, m + q), (W_ + m - q, H_ + m - q), (m + q, H_ + m - q)]
        sp.line(inner, size * 0.026, O.BLACK, rough=size * 0.005, seed=64, closed=True)
        sp.stamp(ti, m + W_ / 2, m + H_ / 2)
        return sp.rgba()
    return _cached(('title', text, size), make)


def tex_count(s='1', d=240):
    """未读数徽章：品牌色实心圆、细白圈、外面一圈黑边，中间一个粗字 s（颜色 brand.ON_ACCENT：品牌色深就用白字、浅就用黑字）。"""
    def make():
        ow = d * 0.06
        S = d + 2 * ow + 8
        c = S / 2
        sp = O.Sprite(S, S)
        sp.poly(DU._circle(c, c, d / 2 + ow, 72), O.BLACK, seed=171)
        sp.poly(DU._circle(c, c, d / 2, 72), O.WHITE, rough=0.8, seed=172)
        sp.poly(DU._circle(c, c, d / 2 - d * 0.07, 72), brand.ACCENT, seed=173)
        ti = O.text(s, 'lanting', d * 0.74, fill=brand.ON_ACCENT, seed=174)
        sp.stamp(ti, c, c + d * 0.02)
        return sp.rgba()
    return _cached(('count', s, d, brand.ACCENT), make)


def fit_quad(face, aspect, fill=1.0):
    """四边形 face 里按宽高比 aspect（宽 / 高）居中放一块（不拉变形），fill 占多少。"""
    q = np.asarray(face, np.float64)
    wq = np.linalg.norm(q[1] - q[0])
    hq = np.linalg.norm(q[3] - q[0])
    if wq / max(hq, 1e-9) > aspect:
        fw, fh = aspect * hq / wq * fill, fill
    else:
        fw, fh = fill, wq / aspect / max(hq, 1e-9) * fill
    return DU.sub_quad(q, (0.5 - fw / 2, 0.5 - fh / 2, 0.5 + fw / 2, 0.5 + fh / 2))


# ================================================================ draw：道具贴字、水线圈、「妥」印
def seal_covered(ctx, f):
    """这一帧贴着「妥」印（还没揭）的道具名：它们的徽章这一帧不画（全画面只留一个品牌色焦点）。"""
    g = ui_of(ctx, f)
    out = set()
    for s in ctx.extra.get('seals') or []:
        who = s['on'][f] if f < len(s['on']) else None
        if who and s['quad'][f] is not None and D2.seal_state(g, s['i']) == D2.SEAL_BEFORE and g >= s['gs']:
            out.add(who)
    return out


def prop_marks(ctx, f, P, cv, hide=()):
    """这一帧在场道具的贴字：片头牌片名 + 下砸速度线、气泡「在吗」+ 右上角徽章（kit.prop(..., badge='1')）。
    hide 里的道具不画徽章；kit.prop(..., mark=False) 的不贴字。"""
    E = _row(ctx.extra, 'props', f, {})
    g = gf_of(ctx, f)
    for name, r in E.items():
        if not r.get('shown'):
            continue
        kind, mark = r['kind'], r.get('mark', True)
        if kind == 'title':
            if mark:
                tex = tex_title()
                DU.decal(cv, P, fit_quad(r['face'], tex.shape[1] / tex.shape[0], 0.98), r['face_id'], tex, inset=1.0)
            P2.title_speed_lines(cv, r, g, kb=cad_of(ctx, f, 2))
        elif kind == 'bubble':
            if mark:
                tex = D2.tex_zaima(bubble=False)
                DU.decal(cv, P, fit_quad(r['face'], tex.shape[1] / tex.shape[0], 0.92), r['face_id'], tex, inset=1.0)
            if r.get('badge') is not None and name not in hide:
                age = r.get('badge_age')
                sc = 1.0 if age is None else DU.pop(age, 5)
                d = float(r['badge_d'])
                q = DU.quad(r['badge_c'], r['right'], r['up'], d, d)
                DU.decal(cv, P, q, _ALL_IDS, tex_count(r['badge']), scale=sc, inset=0.5, glow=0.25)


def draw_waterlines(ctx, f, P, cv):
    """所有和水面相交的东西脚下的白色水线圈：柿子、小机器人（day_moves2.draw_waterline）、道具（压在水面上的贴着底边画
    跑道形 props2.waterline，其余画圆）。"""
    E = ctx.extra
    g = gf_of(ctx, f)
    kb = cad_of(ctx, f, 2)
    for a in _row(E, 'heroes', f, []):
        M2.draw_waterline(cv, a.get('water'), f=g)
    for b in _row(E, 'bots', f, {}).values():
        M2.draw_waterline(cv, b.get('water'), f=g)
    for name, r in _row(E, 'props', f, {}).items():
        if not r.get('shown') or not r.get('water', True):
            continue
        if r.get('waterline_seg') is not None:
            P2.waterline(cv, r['waterline_seg'], g, width=4.0, t=g / FPS, kb=kb)
        elif r.get('waterline') is not None and r.get('base') is not None and r['base'][2] <= 0.03:
            P2.waterline(cv, r['waterline'], g, seed=zlib.crc32(name.encode('utf-8')) % 997, kb=kb)


def draw_seals(ctx, f, P, cv):
    """还没揭下来的「妥」印贴在原处（day_ui.decal + day_ui2.tex_tuo，盖下时放大回弹）。"""
    g = gf_of(ctx, f)
    gu = ui_of(ctx, f)
    tex = D2.tex_tuo()
    for s in ctx.extra.get('seals') or []:
        q = s['quad'][f] if f < len(s['quad']) else None
        if q is None or g < s['gs'] or D2.seal_state(gu, s['i']) != D2.SEAL_BEFORE:
            continue
        ge = ev_of(ctx, f, s['gs'])                     # 盖下的放大回弹从第 0 帧起一帧不丢
        sc = DU.pop(ge - s['gs'], s['pop']) if s.get('pop', 0) > 0 else 1.0
        if sc <= 0:
            continue
        DU.decal(cv, P, np.asarray(q, np.float64), s['oid'][f], tex, scale=sc, inset=0.5, glow=0.2)


def fly_seals(ctx, f, cv):
    """正在飞的「妥」印（day_ui2.fly_seal，从原处揭起那一帧的位置和大小起飞）。返回第几格或 None。"""
    g = ui_of(ctx, f)
    i = D2.seal_flying(g)
    if i is None:
        return None
    quads = [np.asarray(s['quad'][f], np.float64) for s in ctx.extra.get('seals') or []
             if s['i'] == i and f < len(s['quad']) and s['quad'][f] is not None]
    if not quads:
        return None
    return D2.fly_seal(cv, g, None, n=len(quads), quads=quads)


# ================================================================ draw：左上 N 格任务栏
# 尺寸、图标、◇、砸进来的样子都照引擎 day_ui2 的六格任务栏（D2.TB6），只是格数按 data.py 的 TASKBAR['icons']。
# 每格的位置和六格版前几格一模一样，所以引擎的 fly_seal（印飞进第 i 格）终点照样对得上。
def tb_width(n=None):
    """n 格任务栏的整块宽（1080p 像素）。"""
    n = TB_N if n is None else n
    return 2 * D2.TB6['pad'] + D2.TB6['slant'] + n * D2.TB6['slot']


def hud_box(cv=None, margin=0):
    """任务栏占画面的像素框 (x0, y0, x1, y1)（cv=None 时按 1080p）。"""
    k = 1.0 if cv is None else cv.k
    T6 = D2.TB6
    return ((T6['x'] - margin) * k, (T6['y'] - margin) * k, (T6['x'] + tb_width() + margin) * k,
            (T6['y'] + T6['h'] + margin) * k)


def _tb_plate(k, n):
    def make():
        w, h, sl = tb_width(n) * k, D2.TB6['h'] * k, D2.TB6['slant'] * k
        sp = O.Sprite(w + 8 * k + 4, h + 8 * k + 4)
        pts = O.para(4 * k + 2, 4 * k + 2, w, h, sl)
        sp.poly(pts, O.WHITE, rough=0.9 * k, seed=121, grow=3.0 * k)
        sp.poly(pts, O.BLACK, rough=0.8 * k, seed=122)
        return sp.rgba()
    return _cached(('tbplate', round(k, 3), n), make)


def _slot_state(i, g):
    """第 i 格在全片第 g 帧的样子：lit 0..1（品牌色 ◆ 的量）、sc 放大倍数、flash 闪白、ring 光圈进度（None 不画）、glow 辉光。"""
    st = dict(lit=0.0, sc=1.0, flash=0.0, ring=None, glow=0.0)
    if i >= len(TB_DING):
        return st
    gd = g - TB_DING[i]
    if gd >= 0:
        st['lit'] = 1.0
        if gd < 8:
            st['sc'] = O._keys(gd, [(0, 1.42), (1, 1.24), (2, 0.93), (3, 1.05), (4, 0.985), (5, 1.0)])
            st['flash'] = (1.0, 0.55, 0.18)[int(gd)] if gd < 3 else 0.0
            st['ring'] = gd / 8.0
            st['glow'] = 1.4 * (1 - gd / 8.0)
    return st


def hud(cv, g, mute=False):
    """左上 N 格任务栏，只吃全片帧号 g（时间全在 plan 的 TB_*）：g < TB_SLAM 不画；TB_SLAM 那一帧「哐」地砸实，弹一下停稳；
    第 i 格在 TB_DING[i] 亮成品牌色 ◆：图标放大约 1.4 倍再弹回、闪白、外扩一圈光，辉光 8 帧内回落；之后是不发光的小 ◆。
    mute=True：亮着的 ◆ 画成白色（全画面只许一个品牌色焦点的那几帧用）。"""
    gs = g - TB_SLAM
    if gs < 0:
        return
    k = cv.k
    T6 = D2.TB6
    dy, sx, sy = D2._slam(gs) if gs < 5 else (0.0, 1.0, 1.0)
    X, Y = T6['x'] * k, T6['y'] * k
    w, h = tb_width() * k, T6['h'] * k
    base, cxp = Y + h, X + w / 2

    def tf(x, y):
        return cxp + (x - cxp) * sx, base + (y - base) * sy + dy * k
    px, py = tf(X - 4 * k - 2, Y - 4 * k - 2)
    D2._put2(cv, _tb_plate(k, TB_N), px, py, sx, sy, anchor=(0, 0))
    if gs < 6:
        D2._slam_lines(cv, X + (w - w * sx) / 2, Y + h - h * sy + dy * k, w * sx, h * sy, gs, k)
    for i, kind in enumerate(TB_ICONS):
        s = _slot_state(i, g)
        ix, iy = tf(*D2.tb_slot_xy(cv, i, 'icon'))
        dx_, dy_ = tf(*D2.tb_slot_xy(cv, i, 'dia'))
        if s['flash'] > 0:
            O.put(cv, D2._soft_disc(58 * k), ix, iy, scale=s['sc'], alpha=0.85 * s['flash'])
        D2._put2(cv, D2._tb6_icon(kind, k), ix, iy, sx * s['sc'], sy * s['sc'])
        if s['flash'] > 0:
            D2._put2(cv, D2._tb6_icon(kind, k, white=True), ix, iy, sx * s['sc'], sy * s['sc'], alpha=0.75 * s['flash'],
                     glow=0.6 * s['flash'], glow_color=O.WHITE)
        lit, dsc = s['lit'], s['sc']
        D2._put2(cv, D2._tb6_dia('hollow', k), dx_, dy_, sx * dsc, sy * dsc, alpha=1 - lit)
        if lit > 0:
            if mute:
                D2._put2(cv, D2._tb6_dia('white', k), dx_, dy_, sx * dsc, sy * dsc, alpha=lit)
            else:
                D2._put2(cv, D2._tb6_dia('full', k), dx_, dy_, sx * dsc, sy * dsc, alpha=lit, glow=s['glow'] * lit)
        if s['flash'] > 0:
            D2._put2(cv, D2._tb6_dia('white', k), dx_, dy_, sx * dsc, sy * dsc, alpha=0.95 * s['flash'])
        if s['ring'] is not None and s['ring'] < 1 and not mute:
            e = s['ring']
            rr = (58 + 80 * (1 - (1 - e) ** 2)) * k
            O.put(cv, DU._ring_img(rr, max(1.0, 8.0 * k * (1 - e))), ix, iy + 10 * k, alpha=(1 - e) ** 1.2, glow=1.8)


# ================================================================ draw：几样通用的二维效果
def fall_lines(cv, top_pts, speed, f, n=12, length=1.4, width=4.0, seed=0, ref=0.25, kb=None):
    """东西从天上往下砸时，从它顶上往上拖出 n 道白色速度线（世界里竖直的线，被它自己挡住的部分不画）。
    top_pts = 顶上一排点（世界坐标，从左到右，两个以上），speed = 往下落的速度（米/帧），≤ 0.01 不画；每 2 帧换一版。"""
    if speed <= 0.01:
        return
    pts = np.asarray(top_pts, np.float64)
    k = int(f) // 2 if kb is None else int(kb)
    rng = np.random.default_rng((int(seed) * 7919 + k * 104729) % (2 ** 32))
    L = length * min(speed / float(ref), 1.6)
    up = np.array((0.0, 0.0, 1.0))
    for i in range(n):
        u = (i + rng.uniform(0.15, 0.85)) / n * (len(pts) - 1)
        j = min(int(u), len(pts) - 2)
        p = pts[j] + (pts[j + 1] - pts[j]) * (u - j) + up * rng.uniform(0.05, 0.25)
        ln = L * rng.uniform(0.5, 1.0)
        cv.poly3d([p, p + up * ln * 0.55, p + up * ln], np.array([1.0, 0.75, 0.12]) * width * cv.k, layer='ink_white')


def bubble_outline(n=160, p=4.0, tail=((-0.50, -0.15), (-0.72, -1.60))):
    """对话气泡的轮廓（单位坐标，宽高都是 −1..1，+v 朝里、−v 朝镜头）：圆角方块（超椭圆，p 越大越方）+ 底边一个小尾巴。
    tail = ((尾巴根部在底边的左 x, 右 x), 尾尖 (x, v))。逆时针、首尾不重复，给 ground_shadow / dash_outline 的 shape 用。"""
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    cx, sy = np.cos(th), np.sin(th)
    x = np.sign(cx) * np.abs(cx) ** (2.0 / p)
    y = np.sign(sy) * np.abs(sy) ** (2.0 / p)
    (x0, x1), tip = tail
    out, put = [], False
    for xi, yi in zip(x, y):
        if yi < -0.5 and x0 < xi < x1:                     # 底边上尾巴根部之间的点：换成尾尖
            if not put:
                out.append(tip)
                put = True
            continue
        out.append((xi, yi))
    q = np.array(out + out[:1], np.float64)                # 按长度重新均匀取点：尾巴两条直边也能分出虚线
    s_ = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))])
    t_ = np.linspace(0.0, s_[-1], n, endpoint=False)
    return np.stack([np.interp(t_, s_, q[:, 0]), np.interp(t_, s_, q[:, 1])], 1)


def _ground_pts(center, rx, ry, yaw, shape):
    """单位坐标的轮廓 → 世界里 z≈0 的一圈点（半轴 rx / ry 米，转 yaw 度）。shape=None 是椭圆。"""
    c = np.asarray(center, np.float64)
    if shape is None:
        th = np.linspace(0, 2 * np.pi, 97)
        shape = np.stack([np.cos(th), np.sin(th)], 1)
    a = np.radians(yaw)
    ca, sa = np.cos(a), np.sin(a)
    ex, ey = rx * shape[:, 0], ry * shape[:, 1]
    return np.stack([c[0] + ex * ca - ey * sa, c[1] + ex * sa + ey * ca, np.full_like(ex, 0.002)], 1)


def dash_outline(cv, center, rx, ry, t, yaw=0.0, shape=None, width=5.0, dashes=30, spin=0.9, blink_from=None):
    """水面上一圈白色虚线（形状同 ground_shadow 的 shape，单位坐标 × rx / ry 米），虚线沿轮廓慢慢走；被挡在前面的东西挡住。
    t = 出现后第几帧；t ≥ blink_from 以后一闪一闪（快砸下来了）。width 是 1080p 像素线宽。画在白墨层。"""
    import cv2
    pts = _ground_pts(center, rx, ry, yaw, shape)
    pts = np.vstack([pts, pts[:1]])
    xy, d = cv.project(pts)
    if (d <= 0.05).any() or np.abs(xy).max() > 6 * max(cv.W, cv.H):
        return
    wpx = width * cv.k
    pad = int(wpx) + 4
    X0, Y0 = int(max(0, xy[:, 0].min() - pad)), int(max(0, xy[:, 1].min() - pad))
    X1, Y1 = int(min(cv.W, xy[:, 0].max() + pad + 1)), int(min(cv.H, xy[:, 1].max() + pad + 1))
    if X1 - X0 < 2 or Y1 - Y0 < 2:
        return
    seg = np.hypot(*np.diff(xy, axis=0).T)                 # 按屏幕上的弧长分虚线，透视远处不会挤成一团
    s = np.concatenate([[0.0], np.cumsum(seg)])
    L = max(s[-1], 1e-6)
    phase = spin * t / 24.0
    m = np.zeros((Y1 - Y0, X1 - X0), np.uint8)
    dep = np.full((Y1 - Y0, X1 - X0), 1e9, np.float32)
    lw = max(1, int(round(wpx)))
    for i in range(len(xy) - 1):
        if ((s[i] / L * dashes + phase) % 1.0) > 0.55:
            continue
        a, b = xy[i] - (X0, Y0), xy[i + 1] - (X0, Y0)
        cv2.line(m, (int(a[0] * 16), int(a[1] * 16)), (int(b[0] * 16), int(b[1] * 16)), 255, lw, cv2.LINE_AA, 4)
        sg = np.full_like(dep, 1e9)
        cv2.line(sg, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), float((d[i] + d[i + 1]) / 2), lw + 3)
        np.minimum(dep, sg, out=dep)
    vis = (m.astype(np.float32) / 255.0) * (np.asarray(cv.z, np.float32)[Y0:Y1, X0:X1] > dep - 0.06)
    al = 1.0 if blink_from is None or t < blink_from else (0.5 + 0.5 * ((int(t) // 2) % 2))
    cv.ink_white[Y0:Y1, X0:X1] = np.maximum(cv.ink_white[Y0:Y1, X0:X1], vis * al)


def ground_shadow(cv, P, center, rx, ry, k=1.0, yaw=0.0, soft=0.25, also_ids=(), also_k=0.0, shape=None):
    """水面上一块影子（世界里 z=0，半轴 rx / ry 米，yaw 度；shape=None 是椭圆，给单位坐标的轮廓就按它，比如 bubble_outline()），
    把画面压暗 k（0..1）：水面是黑的，压暗看到的是影子里的白网格、水纹被吃掉，像水面上开了一个黑洞——
    读成「头顶有个大东西把光挡住了」。also_ids 里的物体（比如柿子的编号）整个一起压暗 also_k（站在影子里的人变暗）。
    soft：边缘虚化占半径的比例（越近越清楚：东西越往下砸，影子边越硬）。画进 ink_black 层（墨稿乘 (1 − 它)），别的东西不压。"""
    if also_ids and also_k > 0.003:
        idm = np.asarray(P['id'])
        cv.blit(np.isin(idm, list(also_ids)).astype(np.float32) * float(also_k), layer='ink_black')
    if k <= 0.003:
        return
    ring = _ground_pts(center, rx, ry, yaw, shape)
    xy, d = cv.project(ring)
    if (d <= 0.05).any():
        return
    import cv2
    m = np.zeros((cv.H, cv.W), np.uint8)
    cv2.fillPoly(m, [np.round(xy * 4).astype(np.int32)], 255, cv2.LINE_AA, 2)
    mask = m.astype(np.float32) / 255.0
    if soft > 0:
        rpx = 0.5 * (np.ptp(xy[:, 0]) + np.ptp(xy[:, 1])) / 2
        sig = max(1.0, soft * rpx * 0.5)
        mask = cv2.GaussianBlur(mask, (0, 0), sig)
    on = np.asarray(P['id']) == ids.FLOOR
    cv.blit(np.clip(mask, 0, 1) * on * float(k), layer='ink_black')


# ================================================================ draw：公共底子 + 界面
def draw_base(ctx, f, P, cv, spray=True, fx=True, glow=True, marks=True, reflect=True, grain=0.03, glow_k=1.0,
              water=True, seals=True):
    """每个镜头 draw 里先调它。按顺序画：水面和地平线 → 水花 → 水线圈 → 柿子辉光 → 道具贴字（prop_marks）→ 还没揭的「妥」印
    → 特效二维部分 → 水面倒影。返回合成参数 dict（特效给的 flash / invert、grain），镜头可以往里加东西，最后从 draw 返回。"""
    E = ctx.extra
    cfg = dict(grain=grain)
    st = Stage.load(E['stage']) if 'stage' in E else None
    if st is not None:
        st.draw(cv, f, P, reflect=False)
    else:
        comp.floor_grid(cv, floor_id=ids.FLOOR, extent=60)
    if spray and 'spray' in E:
        Spray.load(E['spray']).draw(cv, f)
    if water:
        draw_waterlines(ctx, f, P, cv)
    if glow:
        for a in _row(E, 'heroes', f, []):
            H.draw_glow(cv, a, glow_k)
    hide = seal_covered(ctx, f) if seals else set()
    if marks:
        prop_marks(ctx, f, P, cv, hide=hide)
    if seals:
        draw_seals(ctx, f, P, cv)
    Fx = FXSet.load(E['fx']) if (fx and 'fx' in E) else None
    if st is not None and reflect and Fx is not None and Fx.reflect > 0:
        st.reflect(cv, f, P)
    if Fx is not None:
        Fx.draw(cv, f)
        cfg.update(Fx.cfg(f))
    if st is not None and reflect and (Fx is None or Fx.reflect <= 0):
        st.reflect(cv, f, P)
    return cfg


def draw_ui(ctx, f, P, cv, hud_on=True, hud_mute=False, seals=True, signs=True, late=None):
    """界面，按这个顺序（后画的盖在上面）：左上 N 格任务栏 → 正在飞的「妥」印 → 时间牌 → late(cv)（镜头自己的东西）。
    界面一律按 ui_of 的故事帧画：砸进来、揭起、「叮」、时间牌冒出那几帧改速度也一帧不丢。"""
    g = ui_of(ctx, f)
    if hud_on:
        hud(cv, g, mute=hud_mute)
    if seals:
        fly_seals(ctx, f, cv)
    if signs:
        D2.signs(cv, g)
    if late is not None:
        late(cv)


def draw_film(ctx, f, P, cv, late=None, hud_mute=False, **base):
    """最常用的一句：draw_base + draw_ui。base 里的开关原样给 draw_base。返回合成参数 dict。"""
    cfg = draw_base(ctx, f, P, cv, **base)
    draw_ui(ctx, f, P, cv, hud_mute=hud_mute, seals=base.get('seals', True), late=late)
    return cfg
