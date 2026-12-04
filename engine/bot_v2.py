"""三只小机器人「不像炸弹」的新造型（12-03）。精修阶段已接进 1 分钟版：shots/min_common.py 里 bot_v2.install(环境变量 BOT_V2，默认 'a')，
BOT_V2=v1 回到原样；第 6 段埋在盒子里那几帧的球色见 shots/m6_world.py 的 BURIED_TIP。说明 work/bot_v2/README.md「九、接进片子」。

毛病：两轮盲测 8 人次里，多数人第一眼把三只小机器人看成「带引线的小炸弹」——圆身子 + 顶上一根杆 + 杆头一颗发光的橙球
（= 引线头上的火星）。看到发光的眼睛、帮忙搬东西以后才认出是小机器人。所以三个候选都只动「头顶」这一处，身子、屏幕脸、
橙光眼、手脚、尺寸、动作一律不动；橙色只留在眼睛上（全画面一处橙色焦点的规矩反而更好守）。

  'v1'  现在的样子（= day_moves2.DayBot2 原样，回归对照用）
  'a'   白球天线：天线杆不动，杆头那颗发光橙球换成一颗不发光的白球（白色实心 + 墨线描边）
  'b'   两根耳朵天线：头顶左右各一根短天线、往外斜约 24 度，像两只耳朵 / 触角，杆头各一颗不发光的白球；原来那根中间的不画
  'c'   白球天线 + 耳朵圆盘：同 'a'，另在头两侧、眼睛那么高各加一个黑色圆盘（像耳机 / 机器人的耳朵螺栓）

用法
  import bot_v2
  Cls = bot_v2.make('b')                 # DayBot2 的子类（混入），接口和 DayBot2 完全一样
  bot = Cls('big', 0.95).add_to(pk)
  b.__class__ = bot_v2.make('b')         # 已经建好的 DayBot2 也能换（新零件第一次 place 时才登记进场景包）
  bot_v2.install('b')                    # 接进片子用：把 day_moves2.DayBot2 整个换成 'b'，要在各段 world 文件 import 之前调
                                         # （world 文件里的 Bot2 / Bot3 / … 都是 class BotN(M2.DayBot2)，定义那一刻就继承下来）

实现（不改 mobs / day_moves / day_moves2）：先让 DayBot2.place 照旧把整只摆好（身子、眼、手脚、原来那根天线连弹簧都算完），
再按方案改头顶：
  - 原来的橙球 '.ball'（发光件）这一帧藏起来；'a' / 'c' 在同一个位置摆白球 '.tip'；
  - 'b' 把原来那根天线这一帧的「转了多少」（弹簧甩、动作里的 ant 前后倒、ant_spin 打转全在里面）原样套到两根耳朵天线上，
    原来那根杆 '.stalk' 和球都藏起来；
  - 返回的 info['antenna'] 仍是「天线尖」：'b' 给两根耳朵尖的中点，另给 info['antenna_l'] / info['antenna_r']；
  - info['water']（水线圈）按新天线重算；sink='antenna' 沉多深不变（蛋身顶在水下 3 厘米）。
新编号：63 = 天线白球（mobs 的 50–89 段里空着的号，fill='white'）。'b' 的耳朵杆用各自的身体编号，'c' 的圆盘用各自的屏幕脸编号（实心黑）。
"""
import numpy as np
import geom as G
import ids
import mobs as _m
import day_moves2 as M2

VARIANTS = ('v1', 'a', 'b', 'c')
_BASE = M2.DayBot2                      # import 时的原版（install 换掉 M2.DayBot2 以后，make 仍从原版派生）

ID_TIP = 63
STYLES = {ID_TIP: dict(name='召唤兽·天线白球（试样）', fill='white', outline=1.0, crease=0.0)}

TIP_R = 0.050                           # 'a' / 'c' 白球半径（单位身高；原来橙球 0.046）
# 'b' 两根耳朵天线（左边那根；右边镜像 y）
EAR_ANT_BASE = np.array([-0.02, 0.11, 0.815])          # 根埋在蛋顶左上（那一圈蛋半径约 0.128）
EAR_ANT_DIR = G.norm(np.array([-0.20, 0.40, 1.0]))     # 往外斜约 24 度、往后约 11 度
EAR_ANT_LEN = 0.17
EAR_TIP_R = 0.042
# 'c' 耳朵圆盘（左边那个；右边镜像 y）
EAR_DISC_Z = 0.60                       # 和眼睛差不多高
EAR_DISC_R = 0.095
EAR_DISC_T = 0.060
EAR_DISC_C = np.array([-0.04, float(_m.egg_r(EAR_DISC_Z)) - 0.008, EAR_DISC_Z])   # 稍往后，不压屏幕脸的边


def _rot_between(a, b):
    """把单位向量 a 转到 b 的最小旋转（3x3）。"""
    a, b = G.norm(np.asarray(a, np.float64)), G.norm(np.asarray(b, np.float64))
    v = np.cross(a, b)
    c = float(a @ b)
    s = float(np.linalg.norm(v))
    if s < 1e-9:
        if c > 0:
            return np.eye(3)
        p = G.norm(np.cross(a, (1.0, 0, 0)) if abs(a[0]) < 0.9 else np.cross(a, (0, 1.0, 0)))
        return 2 * np.outer(p, p) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / (s * s))


_MESH = None


def _meshes():
    global _MESH
    if _MESH is None:
        T, R, b = EAR_DISC_T, EAR_DISC_R, 0.012
        prof = [(0.0, -T / 2), (R - b, -T / 2), (R, -T / 2 + b), (R, T / 2 - b), (R - b, T / 2),
                (0.42 * R, T / 2), (0.36 * R, T / 2 + 0.014), (0.0, T / 2 + 0.014)]     # 外面中间一颗小凸点（螺栓）
        _MESH = dict(tip=G.sphere(TIP_R, 16, 8), ear_tip=G.sphere(EAR_TIP_R, 14, 7),
                     disc=G.lathe(prof, seg=24, smooth=False))
    return _MESH


def ear_antennas(B, tip, kk):
    """'b'：由原来那根天线这一帧的梢（tip，世界坐标）推出两根耳朵天线 → [(根, 梢球心, 方向), 左, 右]。
    原来那根天线这一帧相对「身子里的静止方向 ANT_DIR」转了多少（动作里的 ant、弹簧、打转），两根耳朵就跟着转多少。"""
    B3 = np.asarray(B, np.float64)[:3, :3]
    base0 = G.xform(B, _m.ANT_BASE)
    tdir = G.norm(np.asarray(tip, np.float64) - base0)
    tl = G.norm(np.linalg.solve(B3, tdir))                 # 换回身子坐标（身子有压扁拉长，先除掉）
    Rd = _rot_between(_m.ANT_DIR, tl)
    out = []
    for sg in (1.0, -1.0):
        mir = np.array([1.0, sg, 1.0])
        base = G.xform(B, EAR_ANT_BASE * mir)
        d = G.norm(B3 @ (Rd @ (EAR_ANT_DIR * mir)))
        out.append((base, base + d * EAR_ANT_LEN * kk, d))
    return out


class _V2:
    """混入：放在 DayBot2（或它的子类）前面。VARIANT 由 make() 定。"""
    VARIANT = 'v1'

    def add_to(self, pk):
        super().add_to(pk)
        self._ensure_v2(pk)
        return self

    def _ensure_v2(self, pk):
        v = self.VARIANT
        if v == 'v1':
            return
        k = self.key
        M = _meshes()
        idb, idsc, idl = _m.bot_ids(self.slot)
        if ID_TIP not in pk.styles:
            ids.register(pk, STYLES)
        if v in ('a', 'c') and not pk.has(k + '.tip'):
            pk.add(k + '.tip', M['tip'], id=ID_TIP, mesh_key='mob.botv2.tip')
            pk.add(k + '.tip_k', M['tip'], id=idl, mesh_key='mob.botv2.tip')         # tip='black' 用：黑球（手脚编号）
        if v == 'b' and not pk.has(k + '.ear_ant_l'):
            st = _m._bot_meshes()['stalk']
            for s in 'lr':
                pk.add(k + '.ear_ant_' + s, st, id=idb, dyn=True)
                pk.add(k + '.ear_tip_' + s, M['ear_tip'], id=ID_TIP, mesh_key='mob.botv2.ear_tip')
        if v == 'c' and not pk.has(k + '.ear_disc_l'):
            for s in 'lr':
                pk.add(k + '.ear_disc_' + s, M['disc'], id=idsc, mesh_key='mob.botv2.disc')   # 用屏幕脸的编号：实心黑

    def place(self, pk, f, pos=(0, 0, 0), yaw=0.0, action='idle', t=0.0, frozen=False, **opt):
        """同 DayBot2.place，多一个参数（只 'a' / 'c' 认）：
          tip='white'（默认）白球 / 'black' 黑球（背景是白色盒子堆这类亮东西时用，白球会糊进去）/ 'glow' 这一帧照旧画原来的橙光球"""
        self._ensure_v2(pk)
        tip_mode = opt.pop('tip', None) or 'white'
        info = super().place(pk, f, pos=pos, yaw=yaw, action=action, t=t, frozen=frozen, **opt)
        v = self.VARIANT
        if v == 'v1':
            return info
        k, kk = self.key, self.k
        B = np.asarray(info['M'], np.float64)
        tip = np.asarray(info['antenna'], np.float64)
        if not (v in ('a', 'c') and tip_mode == 'glow'):
            pk.hide(f, k + '.ball')
        if v in ('a', 'c') and tip_mode != 'glow':
            pk.xf(f, k + ('.tip_k' if tip_mode == 'black' else '.tip'), _m._M(None, tip) @ G.S(kk))
        if v == 'b':
            pk.hide(f, k + '.stalk')
            ears = ear_antennas(B, tip, kk)
            for s, (base, ball, d) in zip('lr', ears):
                end = ball - d * EAR_TIP_R * kk * 0.5
                pts = base[None, :] + (end - base)[None, :] * np.linspace(0, 1, 6)[:, None]
                pk.dyn(f, k + '.ear_ant_' + s, _m._tube_v(pts, 0.016 * kk, 0.011 * kk, 8))
                pk.xf(f, k + '.ear_tip_' + s, _m._M(None, ball) @ G.S(kk))
            info['antenna_l'], info['antenna_r'] = ears[0][1], ears[1][1]
            info['antenna'] = (ears[0][1] + ears[1][1]) / 2
        if v == 'c':
            for s, sg in (('l', 1.0), ('r', -1.0)):
                c = EAR_DISC_C * np.array([1.0, sg, 1.0])
                pk.xf(f, k + '.ear_disc_' + s, B @ G.T(c) @ G.R('X', -90.0 * sg) @ G.S(1.0))
        info['water'] = self.water(B, info)
        return info

    def water(self, B, info=None):
        """水线圈：身子、手脚照 DayBot2.water；天线按本方案的天线（'b' 两根）算。"""
        if self.VARIANT == 'v1' or info is None:
            return super().water(B, info)
        rings = super().water(B, None)                      # 只有身子那一圈
        kk = self.k
        eps = 0.01
        th = np.linspace(0, 2 * np.pi, 16, endpoint=False)

        def circ(c, r):
            r = max(float(r), 0.03 * kk)
            rings.append(np.stack([c[0] + r * np.cos(th), c[1] + r * np.sin(th), np.full(len(th), 0.003)], 1))

        def ball(c, r, ring=None, tail=0.0):
            c = np.asarray(c, np.float64)
            if c[2] - r < -eps and c[2] + r > eps - tail:
                if ring is None:
                    circ(c, np.sqrt(max(r * r - c[2] * c[2], 0.0)) + 0.01 * kk)
                else:
                    circ(c, ring * np.sqrt(max(1.0 - (c[2] / r) ** 2, 0.25)) + 0.01 * kk)

        def rod(a, b, r):
            a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
            if (a[2] < -eps and b[2] > eps) or (b[2] < -eps and a[2] > eps):
                u = -a[2] / (b[2] - a[2])
                c = a + (b - a) * u
                dz = abs(G.norm(b - a)[2])
                circ(c, r / max(dz, 0.5) + 0.01 * kk)

        for s, sg in (('l', 1.0), ('r', -1.0)):             # 照抄 DayBot2.water 的手脚部分
            mir = np.array([1.0, sg, 1.0])
            hand = np.asarray(info['hand_' + s], np.float64)
            ball(hand, _m.HAND_R * kk)
            rod(G.xform(B, _m.SHOULDER * mir), hand, _m.ARM_R[0] * kk)
            sole = np.asarray(info['foot_' + s], np.float64)
            hip = G.xform(B, _m.HIP * mir)
            ank = sole + G.norm(hip - sole) * (_m.ANKLE * kk)
            ball(ank, _m.ANKLE * kk, ring=0.088 * kk, tail=0.04 * kk)
            rod(hip, ank, _m.LEG_R[0] * kk)
        if self.VARIANT == 'b':
            if 'antenna_l' in info:
                ants = [(G.xform(B, EAR_ANT_BASE * np.array([1.0, sg, 1.0])), np.asarray(info['antenna_' + s], np.float64))
                        for s, sg in (('l', 1.0), ('r', -1.0))]
            else:
                ants = [(a, b) for a, b, _ in ear_antennas(B, info['antenna'], kk)]
            r_tip = EAR_TIP_R
        else:
            ants = [(G.xform(B, _m.ANT_BASE), np.asarray(info['antenna'], np.float64))]
            r_tip = TIP_R
        for base, tipb in ants:
            rod(base, tipb, 0.03 * kk)
            ball(tipb, r_tip * kk)
        return rings


_CLS = {}


def make(variant='v1', base=None):
    """方案 variant（'v1' / 'a' / 'b' / 'c'）的小机器人类 = 混入 + base（默认原版 DayBot2；
    也可以给各段自己的子类，比如 m2_world.Bot2，就得到「Bot2 + 新造型」）。"""
    v = str(variant).lower()
    if v not in VARIANTS:
        raise ValueError('没有这个方案：%r（有 %s）' % (variant, ' / '.join(VARIANTS)))
    base = _BASE if base is None else base
    key = (v, base)
    if key not in _CLS:
        _CLS[key] = type('%s_%s' % (base.__name__, v), (_V2, base), dict(VARIANT=v, __module__=__name__))
    return _CLS[key]


def install(variant):
    """接进片子用：把 day_moves2.DayBot2 换成方案 variant 的类，返回它。
    要在任何 shots/m*_world.py import 之前调（最好写在 shots/min_common.py 里 import day_moves2 的下一行），
    之后 Kit 建的小机器人、各段 world 里 class BotN(M2.DayBot2) 的子类、m5 / m8 直接 new 的 DayBot2 替身，全是新造型。
    'v1' = 换回原版。"""
    cls = _BASE if str(variant).lower() == 'v1' else make(variant)
    M2.DayBot2 = cls
    return cls


# ================================================================ 自查（不出图）
def report():
    """每个方案摆几个常用动作：新零件在不在、天线尖离原来多远、沉到只剩天线时天线露出水面多高、水线圈几圈。"""
    from pack import Pack
    acts = [('idle', {}), ('run', {}), ('down', dict(ant_spin=1.6)), ('snorkel', dict(sink='antenna')),
            ('hold_breath', dict(sink='eyes')), ('sit', {}), ('cheer', {})]
    for size_key, size in (('big', 0.95), ('small', 0.62)):
        ref = {}
        for v in VARIANTS:
            pk = Pack(frames=len(acts))
            b = make(v)(size_key, size).add_to(pk)
            rows = []
            for i, (a, o) in enumerate(acts):
                info = b.place(pk, i, pos=(0, 0, 0), yaw=0, action=a, t=0.4, spring=False, **o)
                top = float(info['antenna'][2])
                if v == 'b':
                    top = float(max(info['antenna_l'][2], info['antenna_r'][2]))
                if v == 'v1':
                    ref[a] = np.asarray(info['antenna'], np.float64)
                d = float(np.linalg.norm(np.asarray(info['antenna'], np.float64) - ref[a]))
                rows.append('%s 尖高%.3f 离原尖%.3f 圈%d' % (a, top, d, len(info['water'])))
            vis = {n: int(pk._vis[n].sum()) for n in pk._vis if any(x in n for x in ('.ball', '.tip', '.ear_', '.stalk'))}
            print('[%s %s] ' % (size_key, v) + ' | '.join(rows))
            print('        可见帧数：' + ' '.join('%s=%d' % (n.split('.', 1)[1], c) for n, c in sorted(vis.items())))


if __name__ == '__main__':
    report()
