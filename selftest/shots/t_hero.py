"""主角演示镜头 + 调姿势工具（不进正片）。用环境变量 HERO_MODE 切模式：

  默认 demo（96 帧）：站定 → 举杖 → 戳地 → 杖尖前指 → 冲刺 4 米 → 急停 → 张嘴大喊（柿子和眼睛亮起来）；
                     后 24 帧镜头拉开，远处站着黑影版。相机在侧前方跟拍。
  poses（每帧一个姿势，按 hero.POSE_ORDER）：左下角写姿势名，披风按这个姿势垂好。
                     HERO_VIEW=34（默认 3/4 正面）/ side（正侧面）/ front / back 换机位。
  views（4 帧细看）：0 全身 3/4 正面 / 1 脸部近景（S02、S08 机位）/ 2 冲刺侧面 / 3 背影。
  face（6 帧表情和发光）：0–3 脸部近景，眉 / 嘴 / 眼光 / 柿子光从 0 加到 1；4 侧面看大喊；5 黑影版近看。
  glow（6 帧）：脸部近景，柿子发光 0 / 0.1 / 0.3 / 0.6 / 1，最后一帧 1 加眼睛全亮——看从 0 到 1 是连续的。
  dash（4 帧）：冲刺两个相位 × 侧面平视（相机高 0.7 米）/ 侧面略俯（1.35 米）。
  shots（8 帧，按分镜机位摆）：S10 迎面强风警戒 / S07 正侧面走路柿子亮 / S09 侧面大喊 / S12 过右肩看远处黑影 /
                     S11 低机位仰拍胜利 / S03 戳地 3/4 正面 / S03 绕到偏侧面 / S07 出掌（面朝镜头）。
  fruit（4 帧）：头顶柿子和叶子从正面、正侧面、背后、低机位看。

跑法（在 片子工程目录（自检时为 selftest/） 下；sheet / still 的输出名只认镜头名，换模式前把上一张改个名，免得被覆盖）：
  ./ink sheet T_HERO --n 12 --workers 1
  HERO_MODE=poses HERO_VIEW=side ./ink sheet T_HERO --n 16 --workers 1
  HERO_MODE=views ./ink still T_HERO 1 --half
"""
import os
import numpy as np
import geom as G
from pack import Pack
import comp
import ids
from rig import Track, mix
import hero as H

MODE = os.environ.get('HERO_MODE', 'demo')
VIEW = os.environ.get('HERO_VIEW', '34')
FRAMES = {'demo': 96, 'poses': len(H.POSE_ORDER), 'views': 4, 'face': 6, 'glow': 6, 'dash': 4,
          'shots': 8, 'fruit': 4}[MODE]
SUN = G.norm((-0.55, -0.6, 0.58))          # 分镜里的主光方向
FACE_CAM = ((1.62, -0.26, 0.95), (0.05, 0, 1.17), 35)       # S02 / S08 脸部近景机位
FACE_SUN = G.norm((0.6, -0.55, 0.6))


def _ramp(f, a, b):
    return float(G.smooth((f - a) / max(b - a, 1e-6)))


def _keys(f, pts):
    """[(帧, 值), ...] 之间 smoothstep 过渡。"""
    if f <= pts[0][0]:
        return pts[0][1]
    for (f0, v0), (f1, v1) in zip(pts[:-1], pts[1:]):
        if f <= f1:
            return v0 + (v1 - v0) * _ramp(f, f0, f1)
    return pts[-1][1]


def _keep(pk, f, *infos):
    """把这一帧各个角色的锚点存进 pk.extra['heroes'][f]，draw 里画光用。"""
    hs = pk.extra.setdefault('heroes', [[] for _ in range(FRAMES)])
    hs[f] += [H.Hero.anchors(i) for i in infos]


# ---------------------------------------------------------------- demo：动作（几行数字）
DASH0, DASH1, STOP1 = 40, 56, 61            # 冲刺起止帧、急停滑行结束帧
DIST = 4.0


def _speed_table():
    """每帧往前走多少：4 帧加速到全速、全速冲到第 56 帧正好 4 米，再 5 帧滑停。"""
    v = np.zeros(FRAMES + 1)
    for f in range(FRAMES + 1):
        if DASH0 <= f < DASH0 + 4:
            v[f] = (f - DASH0 + 0.5) / 4
        elif DASH0 + 4 <= f < DASH1:
            v[f] = 1.0
        elif DASH1 <= f < STOP1:
            v[f] = 1 - (f - DASH1 + 0.5) / (STOP1 - DASH1)
    vmax = DIST / v[DASH0:DASH1].sum()
    return np.concatenate([[0.0], np.cumsum(v * vmax)])[:FRAMES + 1]


def demo_track():
    P = H.POSES
    tr = Track()
    tr.key(0, P['stand']).key(7, P['stand']).key(16, P['raise'], 'io').key(21, P['slam'], 'in').key(28, P['slam'])
    tr.key(36, P['point'], 'out').key(40, P['point']).key(58, P['brake'], 'out').key(63, P['brake'])
    tr.key(69, P['shout'], 'out').key(95, P['shout'])
    return tr


def demo_pose(tr, xs, f):
    p = tr.pose(f)
    w = _ramp(f, DASH0 - 2, DASH0 + 2) * (1 - _ramp(f, DASH1 - 1, DASH1 + 3))
    if w > 0:
        p = mix(p, H.gait('dash', xs[f] - xs[DASH0]), w)
    return p


def demo_face(f):
    return dict(brow=_keys(f, [(17, 0.0), (21, 0.7), (34, 0.45), (62, 0.45), (66, 1.0)]),
                mouth=_keys(f, [(64, 0.0), (67, 1.0)]),
                eyes=_keys(f, [(63, 0.0), (70, 1.0)]),
                fruit=_keys(f, [(61, 0.0), (71, 1.0)]),
                blink=max(0.0, 1 - abs(f - 5) / 1.5))


def build_demo(pk):
    hero, shade = H.Hero('hero', fruit_light=2.5), H.Hero('shade', shade=True)
    hero.add_to(pk)
    shade.add_to(pk)
    wind = H.gusty(base=(-1.1, 0.35, 0.0), seed=5)
    tr, xs = demo_track(), _speed_table()
    hero.reset(demo_pose(tr, xs, 0), H.root((0, 0, 0)), wind)
    SH_AT, SH0 = (11.5, 1.4, 0.0), 72
    cx = xs[0]
    for f in range(FRAMES):
        info = hero.place(pk, f, demo_pose(tr, xs, f), H.root((xs[f], 0, 0)), wind=wind, **demo_face(f))
        infos = [info]
        if f == SH0:
            shade.reset(H.POSES['stand'], H.root(SH_AT, 180), wind=(0.9, 0.3, 0))
        if f >= SH0:
            infos.append(shade.place(pk, f, H.POSES['stand'], H.root(SH_AT, 180), wind=(0.9, 0.3, 0)))
        _keep(pk, f, *infos)
        cx += (xs[f] - cx) * 0.3                               # 跟拍：相机每帧往他追 30%，冲刺时落后一点
        e = _ramp(f, 72, 86)
        eye = G.lerp(np.array((cx + 2.0, -3.3, 1.0)), np.array((cx - 1.6, -4.6, 1.35)), e)
        tgt = G.lerp(np.array((cx + 0.3, 0.0, 0.72)), np.array((cx + 2.6, 0.4, 0.8)), e)
        pk.cam(f, G.look_at(eye, tgt), 32 - 6 * e)
        pk.sun_at(f, 'key', SUN, 0.9)
        pk.point_at(f, 'fill', (cx + 3.2, -2.4, 1.9), 5.0)


# ---------------------------------------------------------------- poses：姿势总览
CAMS = {'34': ((2.1, -2.2, 1.1), (0.08, 0.0, 0.86), 32, (0.45, -0.7, 0.55)),
        'side': ((0.1, -3.0, 0.95), (0.08, 0.0, 0.86), 32, (0.1, -0.8, 0.6)),
        'front': ((3.0, -0.2, 1.0), (0.0, 0.0, 0.86), 32, (0.75, -0.35, 0.55)),
        'back': ((-2.3, -1.2, 1.2), (0.1, 0.0, 0.86), 32, (-0.6, -0.5, 0.6))}


def build_poses(pk):
    hero = H.Hero('hero')
    hero.add_to(pk)
    eye, tgt, lens, sun = CAMS[VIEW]
    for f, k in enumerate(H.POSE_ORDER):
        p = H.POSES[k]
        hero.reset(p, H.root((0, 0, 0)))
        info = hero.place(pk, f, p, H.root((0, 0, 0)), brow=0.4, mouth=1.0 if k == 'shout' else 0.0,
                          palm=H.POSE_PALM.get(k))
        _keep(pk, f, info)
        pk.cam(f, G.look_at(eye, tgt), lens)
        pk.sun_at(f, 'key', G.norm(sun), 0.95)
        pk.point_at(f, 'fill', (2.0, -3.0, 2.0), 2.0)
    pk.extra['labels'] = ['%s  %s' % (k, H.POSE_NAMES[k]) for k in H.POSE_ORDER]


# ---------------------------------------------------------------- views：4 张细看
def _dash_run(hero, n_pre=20, v=6.5 / 24):
    """先预跑 n_pre 帧冲刺（披风被拉直），返回最后的 (姿势, root, 已跑距离)。"""
    for i in range(n_pre):
        x = i * v
        hero.simulate(H.gait('dash', x), H.root((x, 0, 0)))
    x = n_pre * v
    return H.gait('dash', x), H.root((x, 0, 0)), x


def build_views(pk):
    hero = H.Hero('hero')
    hero.add_to(pk)
    O = H.root((0, 0, 0))
    # 0 全身 3/4 正面
    hero.reset(H.POSES['stand'], O)
    _keep(pk, 0, hero.place(pk, 0, H.POSES['stand'], O, brow=0.3))
    pk.cam(0, G.look_at((2.4, -2.3, 1.0), (0.05, 0, 0.78)), 32)
    pk.sun_at(0, 'key', G.norm((0.5, -0.65, 0.6)), 0.95)
    # 1 脸部近景：正面略仰，头、卷发、柿子都在画里（S02 / S08 机位）
    hero.reset(H.POSES['stand'], O, wind=(-0.6, 0.2, 0))
    _keep(pk, 1, hero.place(pk, 1, H.POSES['stand'], O, brow=0.6, fruit=0.3, wind=(-0.6, 0.2, 0)))
    pk.cam(1, G.look_at(*FACE_CAM[:2]), FACE_CAM[2])
    pk.sun_at(1, 'key', FACE_SUN, 0.95)
    # 2 冲刺侧面：先预跑 20 帧冲刺，披风被拉直
    hero.reset(H.gait('dash', 0.0), O)
    p, rt, x = _dash_run(hero)
    _keep(pk, 2, hero.place(pk, 2, p, rt, brow=0.7))
    pk.cam(2, G.look_at((x + 0.3, -3.3, 1.2), (x + 0.15, 0, 0.62)), 35)
    pk.sun_at(2, 'key', SUN, 0.95)
    # 3 背影：披风垂着
    hero.reset(H.POSES['back'], O, wind=(0.35, 0.15, 0))
    _keep(pk, 3, hero.place(pk, 3, H.POSES['back'], O, wind=(0.35, 0.15, 0)))
    pk.cam(3, G.look_at((-2.5, -1.0, 1.15), (0.2, 0, 0.82)), 32)
    pk.sun_at(3, 'key', G.norm((-0.5, -0.45, 0.7)), 0.95)
    for f in range(4):
        pk.point_at(f, 'fill', (2.0, -3.0, 2.0), 0.0)


# ---------------------------------------------------------------- face：表情和发光
FACE_STEPS = [dict(brow=0.0, mouth=0.0, eyes=0.0, fruit=0.0), dict(brow=0.4, mouth=0.25, eyes=0.15, fruit=0.12),
              dict(brow=0.75, mouth=0.6, eyes=0.5, fruit=0.5), dict(brow=1.0, mouth=1.0, eyes=1.0, fruit=1.0)]


def build_face(pk):
    hero, shade = H.Hero('hero', fruit_light=2.5), H.Hero('shade', shade=True)
    hero.add_to(pk)
    shade.add_to(pk)
    O = H.root((0, 0, 0))
    for f, kw in enumerate(FACE_STEPS):
        hero.reset(H.POSES['stand'], O)
        _keep(pk, f, hero.place(pk, f, H.POSES['stand'], O, **kw))
        pk.cam(f, G.look_at(*FACE_CAM[:2]), FACE_CAM[2])
        pk.sun_at(f, 'key', FACE_SUN, 0.95)
    hero.reset(H.POSES['shout'], O)                       # 侧面机位看大喊：嘴要看得见
    _keep(pk, 4, hero.place(pk, 4, H.POSES['shout'], O, brow=1, mouth=1, eyes=1, fruit=1))
    pk.cam(4, G.look_at((0.3, -2.4, 1.0), (0.15, 0, 0.92)), 35)
    pk.sun_at(4, 'key', SUN, 0.95)
    pk.point_at(4, 'fill', (1.5, -2.0, 1.6), 3.0)
    shade.reset(H.POSES['stand'], H.root((0, 0, 0), 180), wind=(0.8, 0.2, 0))
    _keep(pk, 5, shade.place(pk, 5, H.POSES['stand'], H.root((0, 0, 0), 180), wind=(0.8, 0.2, 0)))
    pk.cam(5, G.look_at((-2.2, -2.0, 1.05), (0.0, 0, 0.8)), 32)
    pk.sun_at(5, 'key', SUN, 0.95)


# ---------------------------------------------------------------- glow：柿子发光 0 → 1 连续
GLOW_STEPS = [0.0, 0.1, 0.3, 0.6, 1.0, 1.0]


def build_glow(pk):
    hero = H.Hero('hero', fruit_light=2.5)
    hero.add_to(pk)
    O = H.root((0, 0, 0))
    for f, g in enumerate(GLOW_STEPS):
        hero.reset(H.POSES['stand'], O)
        e = 1.0 if f == len(GLOW_STEPS) - 1 else 0.0
        _keep(pk, f, hero.place(pk, f, H.POSES['stand'], O, brow=0.5, fruit=g, eyes=e))
        pk.cam(f, G.look_at(*FACE_CAM[:2]), FACE_CAM[2])
        pk.sun_at(f, 'key', FACE_SUN, 0.95)
    pk.extra['labels'] = ['fruit %.1f' % g + (' + eyes 1' if f == len(GLOW_STEPS) - 1 else '')
                          for f, g in enumerate(GLOW_STEPS)]


# ---------------------------------------------------------------- dash：冲刺侧面两种机位
def build_dash(pk):
    hero = H.Hero('hero')
    hero.add_to(pk)
    for f, (pre, cam_h) in enumerate(((20, 0.7), (22, 0.7), (20, 1.35), (22, 1.35))):
        hero.reset(H.gait('dash', 0.0), H.root((0, 0, 0)))
        p, rt, x = _dash_run(hero, pre)
        _keep(pk, f, hero.place(pk, f, p, rt, brow=0.7))
        pk.cam(f, G.look_at((x + 0.25, -3.4, cam_h), (x + 0.15, 0, 0.6)), 35)
        pk.sun_at(f, 'key', SUN, 0.95)
        pk.point_at(f, 'fill', (x + 2.0, -3.0, 2.0), 2.0)
    pk.extra['labels'] = ['dash  cam h=0.7', 'dash  cam h=0.7', 'dash  cam h=1.35', 'dash  cam h=1.35']


# ---------------------------------------------------------------- shots：按分镜机位摆
def build_shots(pk):
    h = H.Hero('hero', fruit_light=2.5)
    h.add_to(pk)
    s = H.Hero('shade', shade=True)
    s.add_to(pk)
    O = H.root((0, 0, 0))
    labels = []
    # 0  S10：侧面大全景里主角在左下，爆炸气浪从 +X 迎面吹来，披风被掀起
    w = H.gusty(base=(-14.0, 0.0, 4.0), gust=0.6, turb=0.4, seed=7)
    h.reset(H.POSES['guard'], O, w, frames=40)
    for _ in range(6):
        h.simulate(H.POSES['guard'], O, w)
    _keep(pk, 0, h.place(pk, 0, H.POSES['guard'], O, brow=0.6, wind=w))
    pk.cam(0, G.look_at((0.6, -4.2, 1.0), (0.1, 0, 0.75)), 35)
    labels.append('S10 guard + 14m/s wind')
    # 1  S07：正侧面中景走路，头顶柿子亮
    d = 0.52 * 0.5
    h.reset(H.gait('walk', 0.0), O)
    for i in range(12):
        x = d * i / 12
        h.simulate(H.gait('walk', x), H.root((x, 0, 0)))
    _keep(pk, 1, h.place(pk, 1, H.gait('walk', d), H.root((d, 0, 0)), fruit=0.8))
    pk.cam(1, G.look_at((d + 0.1, -3.0, 0.9), (d + 0.1, 0, 0.75)), 35)
    labels.append('S07 walk side, fruit 0.8')
    # 2  S09：侧面中景大喊（嘴要看得见、字从嘴里喷出）
    h.reset(H.POSES['shout'], O)
    _keep(pk, 2, h.place(pk, 2, H.POSES['shout'], O, brow=1, mouth=1, eyes=1, fruit=1))
    pk.cam(2, G.look_at((0.3, -2.4, 1.0), (0.2, 0, 0.9)), 35)
    labels.append('S09 shout side')
    # 3  S12：背后过右肩望向远处的黑影（x≈60），黑影眼睛亮
    h.reset(H.POSES['back'], O, (0.35, 0.15, 0))
    s.reset(H.POSES['stand'], H.root((60, 0, 0), 180))
    _keep(pk, 3, h.place(pk, 3, H.POSES['back'], O, wind=(0.35, 0.15, 0)),
          s.place(pk, 3, H.POSES['stand'], H.root((60, 0, 0), 180), eyes=1))
    pk.cam(3, G.look_at((-1.3, -0.45, 1.45), (60, 0.0, 1.0)), 50)
    labels.append('S12 over right shoulder')
    # 4  S11：低机位仰拍胜利
    h.reset(H.POSES['victory'], O)
    _keep(pk, 4, h.place(pk, 4, H.POSES['victory'], O, fruit=0.6))
    pk.cam(4, G.look_at((2.2, -1.2, 0.25), (0.0, 0, 0.95)), 28)
    labels.append('S11 low angle victory')
    # 5 / 6  S03：戳地，3/4 正面起，绕 35 度到偏侧面
    for f, a in ((5, -45.0), (6, -80.0)):
        h.reset(H.POSES['slam'], O)
        _keep(pk, f, h.place(pk, f, H.POSES['slam'], O, brow=0.7))
        r = np.radians(a)
        pk.cam(f, G.look_at((3.0 * np.cos(r), 3.0 * np.sin(r), 1.1), (0.1, 0, 0.7)), 32)
        labels.append('S03 slam az %d' % a)
    # 7  S07：出掌，转身面朝镜头（-Y），左掌推向画面右下
    rt = H.root((0, 0, 0), -70)
    h.reset(H.POSES['press'], rt)
    _keep(pk, 7, h.place(pk, 7, H.POSES['press'], rt, brow=0.8, palm='l', fruit=0.5))
    pk.cam(7, G.look_at((0.3, -3.0, 0.95), (0.25, 0, 0.75)), 35)
    labels.append('S07 press palm')
    for f in range(FRAMES):
        pk.sun_at(f, 'key', SUN, 0.9)
        pk.point_at(f, 'fill', (2.0, -3.0, 2.0), 2.0)
    pk.extra['labels'] = labels


# ---------------------------------------------------------------- fruit：柿子和叶子四个角度
def build_fruit(pk):
    hero = H.Hero('hero')
    hero.add_to(pk)
    O = H.root((0, 0, 0))
    cams = [((1.9, -0.15, 1.3), (0.0, 0, 1.3), 35, 'front'), ((0.05, -1.9, 1.3), (0.0, 0, 1.3), 35, 'side'),
            ((-1.9, -0.25, 1.4), (0.0, 0, 1.3), 35, 'back'), ((1.4, -0.9, 0.45), (0.0, 0, 1.25), 30, 'low')]
    for f, (eye, tgt, lens, nm) in enumerate(cams):
        hero.reset(H.POSES['stand'], O)
        _keep(pk, f, hero.place(pk, f, H.POSES['stand'], O))
        pk.cam(f, G.look_at(eye, tgt), lens)
        pk.sun_at(f, 'key', SUN, 0.95)
        pk.point_at(f, 'fill', (2.0, -3.0, 2.0), 2.0)
    pk.extra['labels'] = [c[3] for c in cams]


def build(ctx):
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=FRAMES)
    ids.apply_base(pk)
    pk.add('floor', G.plane(400, 400), id=ids.FLOOR)
    pk.sun('key')
    pk.point('fill')
    for f in range(FRAMES):
        pk.xf(f, 'floor', np.eye(4))
    {'demo': build_demo, 'poses': build_poses, 'views': build_views, 'face': build_face, 'glow': build_glow,
     'dash': build_dash, 'shots': build_shots, 'fruit': build_fruit}[MODE](pk)
    return pk


def _label(cv, s):
    """左下角写字（over.py 的接口变了就不写，不影响出图）。"""
    try:
        import over as O
        img = O.tag(s, size=int(round(34 * cv.k)), font=['hiragino', 'pingfang'])
        O.put(cv, img, int(24 * cv.k), int(cv.H - 24 * cv.k), anchor=(0, 1))
    except Exception:
        pass


def draw(ctx, f, P, cv):
    comp.floor_grid(cv, floor_id=ids.FLOOR)
    for a in (ctx.extra.get('heroes') or [[]] * FRAMES)[f]:
        H.draw_glow(cv, a)
    labels = ctx.extra.get('labels')
    if labels:
        _label(cv, labels[f])
    return dict(grain=0.03)
