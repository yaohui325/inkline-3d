"""新片《超级个体的一天》用的新动作：柿子躺、坐、抡杖砸、起身、盖章、凑脸、直挺挺后倒、梦里盖章，
以及小机器人坐、趴、从天上掉下来砸中东西被弹开。全部是「几行数字」的姿势（基于 hero.BASE 改），或返回姿势的函数。
不改 hero.py / mobs.py：缺的功能在这里继承补上（DayHero、DayBot）。

坐标同 hero.py：角色局部 +X 正前、+Y 左手、+Z 上，单位米。躺姿的原点 = 他骨盆正下方的水面点；
躺着时头朝 −X、脚朝 +X，脸朝天；坐起、站起后面朝 +X（root 都不用转）。

━━ 柿子：姿势（POSES，都能直接给 hero.place / DayHero.place）
  lie        仰面直挺挺躺着，◆ 朝脚那头，杖顺着右手边放在水面上（D1 开场）
  lie_b      同样躺着，但杖朝头那头（◆ 在头顶外侧）——直挺挺后倒（fall）落地的样子，D5 梦里盖章从它开始
  sit        直挺挺坐着，腿前伸，杖竖在右手边。lie → sit 只差骨盆角度：rig.mix(lie, sit, u) 就是弹坐起来
  crouch     坐 → 站之间的蹲（脚收到屁股底下、身子前倾）
  stand_up   起身摆好架势（= hero 的 guard 警戒）。坐 → 蹲 → 站：mix(sit, crouch) 再 mix(crouch, stand_up)
  stiff      立正：两手贴裤缝，杖竖在右手边（后倒之前站成这样）
  sleep_up   躺着（lie_b），右手把杖举在半空、◆ 朝天
  sleep_down 梦里盖章「盖下去」那一拍：杖往右手外侧往下一压
  smash_raise / smash_swing / smash_hit   躺着抡杖砸闹钟三拍（砸点 = SMASH_AT），由 lie_smash() 算出
━━ 柿子：返回姿势的函数
  lie_smash(target=SMASH_AT, h=0)      -> (抬杖, 抡过去, 砸实)：◆ 尖落在 target + (0,0,h)（躺姿原点的局部坐标）
  stamp_at(target, rt)                 -> (举起, 盖下)：站着 ◆ 朝下盖章，◆ 尖正好落在世界坐标 target 上
  lean_to(target, rt, k=1)             -> 凑脸：上身前倾，脸对准世界坐标 target（k 0..1 前倾多少）
  fall(u, src=stiff)                   -> 直挺挺向后倒：u 0..1，0 = 站着，1 = 躺平（= lie_b 往 −X 挪 FALL_DX）。
                                          姿势都在站着那个 root 下；倒完后可以继续用 shift(POSES['lie_b'], (FALL_DX,0,0))，
                                          或者把 root 往 x 方向挪 FALL_DX 再用 lie_b
  sleep_stamp(u)                       -> 梦里盖一下的一个循环（u 0..1：快速压下 → 慢慢抬回 sleep_up）
  shift(pose, d) / turn_about(pose, deg, pivot)   把一个姿势整体平移 / 绕横轴（Y）转
  tip_of(pose, rt=None) -> (◆ 尖, ◆ 中心)          不出图先算 ◆ 在哪
━━ 柿子：类
  DayHero(Hero)   多两个参数：
    place(..., brow=0.6 或 (左, 右))   只压一边眉毛：brow=(0, 0.8) 只压右眉（他自己的右边，主机位 −Y 那侧）
    place(..., cape='sim' | 'hold' | 'hide')
        'sim'   正常布料模拟
        'hold'  冻住披风：第一帧先就地把布垂好（贴着身体和水面跑 12 帧），之后整块布跟着胸口刚体走，不再抖。
                躺下就用它（躺平那一帧起给 'hold'，起身那一帧给回 'sim'，布接着模拟、不会跳）
        'hide'  同 'hold'，但这几帧不画披风
━━ 小机器人：DayBot(Bot)
  新动作：'sit'（坐地上，身子后仰、腿前伸、手往后撑地，开头 0.25 秒一屁股坐下压扁回弹）、
          'prone'（脸朝下趴着，脚在 pos、身子往 yaw 方向趴，手脚扑腾；ground 给多高它就趴在多高，跟着升）、
          'fall'（从天上直直掉下来：手举过头、腿耷拉）
  回头看 = 整只转 yaw，配 eye='line' → 'dot'（mobs 现成的）
  drop(hit, away, f_hit, ...) -> Drop：从高处直线落下撞到 hit 点 → 接 mobs 现成的 tumble 被弹开 → 停下接 down。
      d.at(f) 返回这一帧 bot.place 的参数 dict：bot.place(pk, f, **d.at(f))
"""
import copy
import numpy as np
import geom as G
import hero as H
import mobs
from rig import Skeleton, mix

SK = Skeleton(H.HEIGHT, **H.SKEL)
L = H.STAFF_LEN
TIP_IN = H.GEM_H / 2            # ◆ 中心离杖尖多远

SMASH_AT = (-0.75, -0.45, 0.0)  # 躺着砸闹钟的砸点（躺姿原点的局部坐标，分镜：闹钟在他头边）
ZP = 0.12                       # 躺着时骨盆中心离水面多高
LIE_TILT = 6.0                  # 躺着时上身比水平再抬几度（头大，后脑勺不往水里扎）
LIE_NOD = 22.0                  # 躺着时下巴往胸口收几度（同上）


# ================================================================ 小工具
def _v(x):
    return np.asarray(x, np.float64)


def _ft(x, y, pitch=0.0, yaw=0.0, knee=None, lift=0.0):
    return H.ft(x, y, pitch, yaw, knee, lift)


def _lie_foot(x, y):
    """躺 / 坐着腿伸直时的脚：脚尖朝天、脚跟着水，膝盖朝上。"""
    f = H.ft(x, y, -90.0, 0.0, (0.0, 0.25 if y > 0 else -0.25, 1.0))
    return f


def shift(pose, d):
    """整个姿势平移 d（角色局部坐标，米）。"""
    d = _v(d)
    p = copy.deepcopy(pose)
    p['hips'] = dict(p['hips'], loc=tuple(_v(p['hips']['loc']) + d))
    for k in ('l_foot', 'r_foot', 'l_hand', 'r_hand'):
        p[k] = dict(p[k], at=tuple(_v(p[k]['at']) + d))
    if p.get('look') is not None:
        p['look'] = tuple(_v(p['look']) + d)
    return p


def _ry(deg):
    return G.R('Y', deg)[:3, :3]


def turn_about(pose, deg, pivot=(0.0, 0.0, 0.0)):
    """整个姿势绕过 pivot、沿 Y 轴的横轴转 deg 度（负 = 往后仰，−90 = 仰面躺平）。只给骨盆没有侧歪 / 扭转的姿势用。"""
    R = _ry(deg)
    pv = _v(pivot)
    rot = lambda q: tuple(R @ (_v(q) - pv) + pv)
    vec = lambda q: tuple(R @ _v(q))
    p = copy.deepcopy(pose)
    hr = p['hips']['rot']
    p['hips'] = dict(loc=rot(p['hips']['loc']), rot=(hr[0], hr[1] + deg, hr[2]))
    for k in ('l_foot', 'r_foot'):
        f = p[k]
        p[k] = dict(f, at=rot(f['at']), pitch=f['pitch'] + deg, knee=vec(f['knee']))
    for k in ('l_hand', 'r_hand'):
        p[k] = dict(p[k], at=rot(p[k]['at']), elbow=vec(p[k]['elbow']))
    if p.get('look') is not None:
        p['look'] = rot(p['look'])
    if p.get('weapon'):
        p['weapon'] = dict(p['weapon'], aim=vec(p['weapon']['aim']))
    return p


def _rt(rt):
    return H.Hero._root(rt)


def _solve(pose, rt=None):
    return SK.solve(pose, _rt(rt))


def tip_of(pose, rt=None):
    """不出图先算 ◆：返回 (杖尖 = ◆ 最外那个尖, ◆ 中心)，世界坐标。"""
    J = _solve(pose, rt)['J']
    a = G.norm(J['weapon_tip'] - J['weapon_base'])
    tip = J['weapon_base'] + a * L
    return tip, tip - a * TIP_IN


def _aim_tip(pose, target, hand='r', two=None, roll=0.0):
    """手按姿势里写的位置握杖，杖的朝向和握点按「实际够到的手腕」重新算，让 ◆ 尖正好落在 target（局部坐标）。
    手够不到时 rig 会让杖跟着实际的手走，所以这里解两遍对齐。返回新姿势。"""
    p = copy.deepcopy(pose)
    tgt = _v(target)
    for _ in range(3):
        J = SK.solve(p, np.eye(4))['J']
        w = J[hand + '_wrist']
        d = tgt - w
        dist = float(np.linalg.norm(d))
        grip = float(np.clip(L - dist, 0.04, L - 0.2))
        wp = dict(hand=hand, aim=tuple(G.norm(d)), grip=grip, roll=float(roll))
        if two is not None:
            wp['two'] = float(two)
        p['weapon'] = wp
        p[hand + '_hand'] = dict(p[hand + '_hand'], at=tuple(w))
    return p


# ================================================================ 柿子：躺 / 坐 / 起身
def _lie_body(**kw):
    """躺姿的身体（杖另配）：骨盆在原点正上方 ZP，上身往 −X 躺、抬 LIE_TILT 度，下巴收 LIE_NOD 度，腿伸直脚跟着水。"""
    base = dict(hips=dict(loc=(0.0, 0.0, ZP), rot=(0.0, -90.0 + LIE_TILT, 0.0)),
                spine=(0.0, 0.0, 0.0), chest=(0.0, 0.0, 0.0), head=(0.0, LIE_NOD, 0.0), look=None,
                l_foot=_lie_foot(0.40, 0.11), r_foot=_lie_foot(0.40, -0.11),
                l_hand=dict(at=(0.03, 0.31, 0.07), elbow=(0.0, 1.0, 0.3)),
                r_hand=dict(at=(0.03, -0.31, 0.07), elbow=(0.0, -1.0, 0.3)))
    base.update(kw)
    return H._P(H.BASE, **base)


def _with_staff(pose, fist, aim, grip, elbow=(0.0, -1.0, 0.3), roll=0.0):
    p = copy.deepcopy(pose)
    at, w = H.grip_at(fist, aim, grip, roll=roll)
    p['r_hand'] = dict(at=at, elbow=elbow)
    p['weapon'] = w
    return p


POSES = {}
# 躺：杖顺着右手边放在水面上，◆ 朝脚那头（◆ 那个尖斜着点在水面上）
POSES['lie'] = _with_staff(_lie_body(), (0.03, -0.31, 0.07), (1.0, -0.06, 0.055), 0.32)
# 躺（杖朝头）：直挺挺后倒落地时杖跟着身子倒下，◆ 落在头顶外侧
POSES['lie_b'] = _with_staff(_lie_body(), (0.03, -0.31, 0.07), (-1.0, -0.13, 0.06), 0.36)

# 坐：骨盆竖起来，腿照旧前伸，杖竖在右手边（杖底点在水面上）
POSES['sit'] = H._P(POSES['lie'], staff=H.hold((0.12, -0.36, 0.0), (0.0, -0.04, 1.0), 0.30), elbow=(-0.3, -1.0, -0.2),
                    hips=dict(loc=(0.0, 0.0, 0.11), rot=(0.0, 0.0, 0.0)), head=(0.0, 0.0, 0.0),
                    l_hand=dict(at=(0.06, 0.30, 0.09), elbow=(-0.3, 1.0, 0.0)))
# 蹲：脚收到屁股底下、身子前倾，杖竖着撑地（站起来借力）
POSES['crouch'] = H._P(H.BASE, staff=H.hold((0.30, -0.34, 0.0), (0.06, -0.04, 1.0), 0.42), elbow=(-0.3, -1.0, -0.2),
                       hips=dict(loc=(0.0, 0.0, 0.25), rot=(0.0, 28.0, 0.0)), chest=(0.0, 8.0, 0.0), look=(3.0, 0.0, 0.7),
                       l_foot=_ft(0.13, 0.13, yaw=12, knee=(1.0, 0.35, 0.3)), r_foot=_ft(0.06, -0.15, yaw=-12, knee=(1.0, -0.35, 0.3)),
                       l_hand=dict(at=(0.30, 0.20, 0.16), elbow=(-0.3, 1.0, 0.2)))
# 起身摆架势 = 警戒
POSES['stand_up'] = copy.deepcopy(H.POSES['guard'])
# 立正：两手贴裤缝，杖竖在右手边（后倒之前）
POSES['stiff'] = H._P(H.BASE, staff=H.hold((0.03, -0.33, 0.0), (0.0, -0.02, 1.0), 0.42), elbow=(-0.2, -1.0, 0.0),
                      l_foot=_ft(0.0, 0.085, yaw=4), r_foot=_ft(0.0, -0.085, yaw=-4),
                      l_hand=dict(at=(0.02, 0.27, 0.45), elbow=(-0.3, 1.0, 0.0)))

# 梦里盖章：躺着（lie_b），右手举在胸口上方握杖，杖朝天略往外斜；盖下去 = 杖往右手外侧一压
_SLEEP_FIST = (-0.16, -0.30, 0.40)
POSES['sleep_up'] = _with_staff(POSES['lie_b'], _SLEEP_FIST, (0.12, -0.32, 1.0), 0.32, elbow=(0.3, -1.0, -0.4))
POSES['sleep_down'] = _with_staff(POSES['lie_b'], (-0.12, -0.37, 0.30), (0.10, -0.95, 0.42), 0.32, elbow=(0.3, -1.0, -0.4))


def lie_smash(target=SMASH_AT, h=0.0, base='lie'):
    """躺着抡杖砸：返回 (抬杖, 抡过去, 砸实) 三个姿势（躺姿原点的局部坐标）。
    抬杖：杖竖起来、◆ 朝天；抡过去：杖往头那边斜 45 度；砸实：◆ 尖落在 target + (0, 0, h)。手肘都往外顶。"""
    b = POSES[base]
    up = _with_staff(b, (-0.08, -0.34, 0.24), (0.18, -0.10, 1.0), 0.30, elbow=(0.2, -1.0, 0.2))
    sw = _with_staff(b, (-0.14, -0.36, 0.33), (-0.7, -0.1, 0.7), 0.34, elbow=(0.3, -1.0, 0.0))
    hit = _aim_tip(_with_staff(b, (-0.14, -0.40, 0.30), (-0.8, -0.1, -0.5), 0.5, elbow=(0.4, -1.0, -0.2)),
                   _v(target) + (0, 0, h))
    return up, sw, hit


POSES['smash_raise'], POSES['smash_swing'], POSES['smash_hit'] = lie_smash()


# ================================================================ 柿子：直挺挺向后倒
_PIVOT = (H.SOLE['heel'], 0.0, 0.0)          # 绕脚后跟那条线往后倒
_ANK = _v(POSES['stiff']['r_foot']['at'])
_ANK_FALLEN = _ry(-90.0) @ (_ANK - _v(_PIVOT)) + _v(_PIVOT)
FALL_DX = float(_ANK_FALLEN[0] - POSES['lie_b']['r_foot']['at'][0])   # 倒完后躺姿原点相对站着的 root 在 x 上挪多少（负）


def fall(u, src=None):
    """直挺挺向后倒：u 0 = 站着（src，默认 stiff 立正），1 = 躺平。像一块木板绕脚后跟往后倒（越倒越快），
    最后 30% 和躺姿（lie_b 往 x 挪 FALL_DX）混合：身子落到水面上、下巴收、杖贴着右手边。姿势都在站着那个 root 下。"""
    u = float(np.clip(u, 0.0, 1.0))
    src = POSES['stiff'] if src is None else src
    a = -90.0 * u ** 1.7
    p = turn_about(src, a, _PIVOT)
    w = float(G.smooth((u - 0.7) / 0.3))
    if w > 0:
        p = mix(p, shift(POSES['lie_b'], (FALL_DX, 0.0, 0.0)), w)
    return p


def fallen():
    """倒完那一刻的姿势（在站着那个 root 下）。"""
    return shift(POSES['lie_b'], (FALL_DX, 0.0, 0.0))


def sleep_stamp(u):
    """梦里盖一下（一个循环）：u 0..0.3 快速压下，0.3..1 慢慢抬回 sleep_up。之前先 mix(lie_b, sleep_up) 举起手，
    之后 mix(sleep_up, lie_b) 就是手垂下。"""
    u = float(np.clip(u, 0.0, 1.0))
    if u < 0.3:
        w = float(G.ease_in(u / 0.3, 2.0))
    else:
        w = 1.0 - float(G.smooth((u - 0.3) / 0.7))
    return mix(POSES['sleep_up'], POSES['sleep_down'], w)


# ================================================================ 柿子：站着盖章、凑脸
def _local(target, rt):
    R = _rt(rt)
    return G.xform(np.linalg.inv(R), _v(target))


def _head_clear(pose):
    """杖身离头（头 + 头发近似椭球）有多远：<1 = 穿头。"""
    sol = SK.solve(pose, np.eye(4))
    Mh = sol['M']['head']
    w = sol['M']['weapon']
    pts = w[:3, 3] + np.outer(np.linspace(0, L, 60), w[:3, 2])
    loc = G.xform(np.linalg.inv(Mh), pts) - (0.02, 0, 0.26)
    return float(((loc / (0.29, 0.33, 0.33)) ** 2).sum(1).min())


def stamp_at(target, rt=None):
    """站着用杖头 ◆ 朝下盖章。target = 世界坐标（他身前 0.6 到 1.4 米的水面或物体顶面），rt = 他这一刻的 root。
    返回 (举起, 盖下)：盖下时 ◆ 尖正好落在 target 上；举起时 ◆ 在 target 正上方约 0.45 米。
    右手单手握杖，杖从右肩外侧斜下来（杖尾不扫脸）；身子按远近前倾，胸口往目标那边拧。"""
    t = _local(target, rt)
    d = float(np.hypot(t[0], t[1]))
    k = float(np.clip((d - 0.6) / 0.8, 0.0, 1.0))
    yaw = float(np.degrees(np.arctan2(t[1], max(t[0], 0.2))))
    lean = 10.0 + 8.0 * k
    body = dict(hips=dict(loc=(0.03 + 0.03 * k, 0.0, 0.43), rot=(0.0, lean * 0.6, 0.35 * yaw)),
                spine=(0.0, lean * 0.3, 0.0), chest=(0.0, lean * 0.5, 0.45 * yaw), look=tuple(t),
                l_foot=_ft(0.15, 0.14, yaw=14, knee=(1.0, 0.35, 0.0)), r_foot=_ft(-0.14, -0.15, yaw=-24, knee=(0.8, -0.5, 0.0)),
                l_hand=dict(at=(0.16, 0.24, 0.62), elbow=(-0.3, 1.0, -0.4)))
    best = None
    for fy in (-0.24, -0.30, -0.36, -0.42):            # 握拳的位置往右挪，直到杖尾不扫头
        for fz in (0.62, 0.70, 0.55):
            fist = (0.26 + 0.10 * k, fy, fz)
            p = H._P(H.BASE, staff=H.grip_at(fist, tuple(t - _v(fist)), 0.3), elbow=(-0.2, -1.0, -0.4), **body)
            p = _aim_tip(p, t)
            c = _head_clear(p)
            if best is None or c > best[0]:
                best = (c, p)
            if c > 1.25:
                break
        if best[0] > 1.25:
            break
    down = best[1]
    up_t = t + (-0.08, 0.0, 0.45)
    up = H._P(H.BASE, **dict(body, hips=dict(loc=(0.0, 0.0, 0.46), rot=(0.0, -3.0, 0.3 * yaw)), spine=(0, 0, 0),
                              chest=(0.0, -4.0, 0.4 * yaw), look=tuple(t + (0, 0, 0.2))))
    fu = _v(down['r_hand']['at']) + (-0.10, 0.0, 0.30)
    up = _with_staff(up, tuple(fu), tuple(up_t - fu), 0.3, elbow=(-0.2, -1.0, -0.3))
    up = _aim_tip(up, up_t)
    return up, down


def lean_to(target, rt=None, k=1.0):
    """凑脸：上身前倾、脸对准 target（世界坐标，比如二维码牌面中心）。k 0..1 前倾多少。杖照 stand 斜靠在右后方。"""
    t = _local(target, rt)
    k = float(np.clip(k, 0.0, 1.0))
    p = H._P(H.POSES['stand'], hips=dict(loc=(0.03 * k, 0.0, 0.475 - 0.02 * k), rot=(0.0, 14.0 * k, 0.0)),
             spine=(0.0, 8.0 * k, 0.0), chest=(0.0, 16.0 * k, 0.0), look=tuple(t),
             l_foot=_ft(0.10 * k, 0.11, yaw=8), r_foot=_ft(-0.06 * k, -0.11, yaw=-8),
             l_hand=dict(at=(-0.06, 0.26, 0.48), elbow=(-0.5, 0.6, -0.2)))
    return p


def face_of(pose, rt=None):
    """这个姿势下脸（正面中心）在世界里的位置，凑脸时量离牌子多远用。"""
    sol = _solve(pose, rt)
    return G.xform(sol['M']['head'], H._head_surf(0.0, 0.0, 0.0))


# ================================================================ 柿子：DayHero（一边眉毛、披风冻住）
class DayHero(H.Hero):
    """在 Hero 上加两件事（其余用法完全一样）：
    brow 可以给 (左, 右)：只压一边眉毛；cape='sim' | 'hold' | 'hide'：躺下时冻住 / 藏起披风，不抖。"""

    HOLD_SETTLE = 12              # 进入 'hold' 那一帧先就地把布垂好跑几帧

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._cape_mode = 'sim'
        self._hold = None
        self._brow2 = None

    def _face_local(self, brow, mouth, blink):
        if self._brow2 is None:
            return H.Hero._face_local(brow, mouth, blink)
        e, br, m = H.FACE['eye'], H.FACE['brow'], H.FACE['mouth']
        eh = e['h'] * (1 - 0.88 * blink)
        parts = [H._decal(H._outline('ell', e['w'] / 2, eh / 2), sy * e['y'], e['z'], 0.0, 0.0025) for sy in (1.0, -1.0)]
        for sy, b in ((1.0, self._brow2[0]), (-1.0, self._brow2[1])):
            parts.append(H._decal(H._outline('sq', br['len'] / 2, br['th'] / 2), sy * br['y'],
                                  br['z'] - br['drop'] * b, sy * (5.0 + 13.0 * b), 0.003))
        w = m['w'] + (m['w_open'] - m['w']) * mouth
        h = m['h'] + (m['h_open'] - m['h']) * mouth
        z = m['z'] + (m['z_open'] - m['z']) * mouth
        parts.append(H._decal(H._outline('mouth', w / 2, h / 2), 0.0, z, 0.0, 0.0032))
        return np.concatenate(parts)

    def simulate(self, pose, rt=None, wind=None, dt=1 / 24, turn=0.0, nod=0.0):
        if self._cape_mode == 'sim':
            self._hold = None
            return super().simulate(pose, rt, wind, dt, turn, nod)
        fresh = not self._ready
        sol = self.reset(pose, rt, wind, turn=turn, nod=nod) if fresh else self.solve(pose, rt, turn, nod)
        Mc = sol['M']['chest']
        if self._hold is None:
            if not fresh and self.HOLD_SETTLE > 0:
                self._X = H._cloth_settle(self.cloth, self._pins(sol), self.capsules(sol), wind, self.HOLD_SETTLE,
                                          self._keepout(sol))
            self._hold = (Mc.copy(), np.array(self._X, np.float64).copy())
        Mc0, X0 = self._hold
        X = G.xform(Mc @ np.linalg.inv(Mc0), X0)
        self._X = X
        self.cloth.reset(pos=X)               # 布的内部状态跟上，之后切回 'sim' 从这里接着算、速度为 0
        if dt > 0 and not fresh:
            lr, lR, tr, tR = self._chain_roots(sol)
            self._L = self.leaves.step(dt, lr, None, None, wind, root_rot=lR)
            self._T = self.tuft.step(dt, tr, None, None, wind, root_rot=tR)
        return sol

    def place(self, pk, f, pose, rt=None, brow=0.0, cape='sim', **kw):
        """同 Hero.place，多两个参数：brow=(左, 右) 分开压眉；cape='sim' / 'hold' / 'hide'。"""
        if isinstance(brow, (tuple, list)):
            self._brow2 = (float(np.clip(brow[0], 0, 1)), float(np.clip(brow[1], 0, 1)))
            b = max(self._brow2)
        else:
            self._brow2 = None
            b = brow
        if cape not in ('sim', 'hold', 'hide'):
            raise ValueError("cape 只认 'sim' / 'hold' / 'hide'")
        self._cape_mode = cape
        info = super().place(pk, f, pose, rt, brow=b, **kw)
        if cape == 'hide':
            pk.hide(f, self.n('cape'))
        return info


# ================================================================ 小机器人：坐、趴、掉下来
SIT_PLOP = 0.25                 # 一屁股坐下：开头多少秒压扁回弹
PRONE_KICK = 2.2                # 趴着手脚扑腾的频率（次/秒）
_m = mobs


class DayBot(mobs.Bot):
    """mobs.Bot 加三个动作：'sit' 坐、'prone' 趴、'fall' 直直掉下来。其余全照旧。
    sit / prone 时 pos 的 z 自动抬到 ground（给 ground 就趴 / 坐在那个高度上，跟着升）。"""

    def pose(self, action, t, **o):
        t = float(t)
        if action == 'sit':
            p = _m._rest()
            sway = np.sin(2 * np.pi * t / 2.1 + self._seed)
            plop = 0.0
            if t < SIT_PLOP:
                plop = np.sin(np.pi * t / SIT_PLOP)
            p.update(lean=-24.0 + 1.5 * sway, lift=-0.4, plant=0.0, sq=1 - 0.2 * plop + 0.015 * sway, sqf=1.0,
                     blink=1.0, ant=-12.0 + 25.0 * plop)
            p['fb_l'] = np.array([0.34, 0.13, 0.0])            # 屁股、两手、两脚同时着地（实测离地都在 5 毫米内）
            p['fb_r'] = _m._mirror(p['fb_l'])
            p['h_l'] = np.array([-0.22, 0.36, 0.26])
            p['h_r'] = _m._mirror(p['h_l'])
            return p
        if action == 'prone':
            p = _m._rest()
            w = 2 * np.pi * o.get('kick', PRONE_KICK) * t + self._seed
            p.update(lean=84.0, lift=-0.6, plant=0.0, line=1.0, glow=mobs.EYE_GLOW * 0.8, ant=40.0 + 8 * np.sin(w),
                     sq=1 + 0.02 * np.sin(2 * w))
            p['fb_l'] = np.array([-0.06, 0.13, 0.10 + 0.07 * np.sin(w)])
            p['fb_r'] = np.array([-0.06, -0.13, 0.10 + 0.07 * np.sin(w + np.pi)])
            p['h_l'] = np.array([0.16, 0.43, 0.66 + 0.04 * np.sin(w + 1)])
            p['h_r'] = np.array([0.16, -0.43, 0.66 + 0.04 * np.sin(w + 1 + np.pi)])
            return p
        if action == 'fall':
            p = _m._rest()
            w = 2 * np.pi * 4.5 * t + self._seed
            p.update(lean=-6.0 + 4 * np.sin(w * 0.5), roll=5 * np.sin(w * 0.7), plant=0.0, sq=1.06, ant=-60.0,
                     glow=mobs.EYE_GLOW * 1.2)
            p['fb_l'] = np.array([0.02, 0.10, 0.0 + 0.03 * np.sin(w)])
            p['fb_r'] = np.array([0.02, -0.10, 0.0 - 0.03 * np.sin(w)])
            p['h_l'] = np.array([0.04 + 0.05 * np.sin(w + 1), 0.30, 1.02])
            p['h_r'] = np.array([0.04 - 0.05 * np.sin(w + 1), -0.30, 1.02])
            return p
        return super().pose(action, t, **o)

    def place(self, pk, f, pos=(0, 0, 0), yaw=0.0, action='idle', t=0.0, frozen=False, **opt):
        acts = [action] if isinstance(action, str) else [a[0] for a in action]
        pos = np.array(pos, np.float64)
        g = float(opt.get('ground', 0.0))
        if any(a in ('sit', 'prone') for a in acts) and pos[2] < g:
            pos[2] = g
        return super().place(pk, f, pos=pos, yaw=yaw, action=action, t=t, frozen=frozen, **opt)


class Drop:
    """从高处直线落下 → 撞在 hit 点（世界坐标，比如牌子顶）→ 接 mobs 的 tumble 被弹开 → 停下接 'down'。
    away：弹开的水平方向；speed / up：弹开的水平速度和往上的速度（米/秒）；fall_h：从 hit 上方多高开始掉；
    f_hit：撞上那一帧（镜头帧号）。d.at(f) 返回 bot.place 的参数：bot.place(pk, f, **d.at(f))。
    f < f_hit - 掉落用时 的帧它还在 fall_h 以上（一般在画外），照样返回位置，镜头自己决定藏不藏。"""

    def __init__(self, bot, hit, away=(-1.0, -0.3), f_hit=0, fall_h=2.6, speed=2.4, up=3.0, spin=720.0, g=9.8, yaw=None):
        self.bot = bot
        self.hit = _v(hit)
        a = G.norm(np.array([away[0], away[1], 0.0]))
        self.vel = (float(a[0] * speed), float(a[1] * speed), float(up))
        self.spin, self.g, self.f_hit = float(spin), float(g), int(f_hit)
        self.fall_h = float(fall_h)
        self.t_fall = float(np.sqrt(2 * self.fall_h / self.g))
        self.yaw = float(np.degrees(np.arctan2(-a[1], -a[0]))) if yaw is None else float(yaw)   # 默认背朝弹开方向
        info = bot.tumble_info(self.vel, g=self.g, spin=self.spin, z0=float(self.hit[2]))
        self.rest_t = float(info['rest'])
        self.f_rest = self.f_hit + int(np.ceil(self.rest_t * 24))
        self.rest_pos = np.array([self.hit[0], self.hit[1], 0.0]) + info['offset']
        self.f_start = self.f_hit - int(np.ceil(self.t_fall * 24))     # 从 fall_h 高处开始掉的那一帧

    def at(self, f):
        f = int(f)
        if f < self.f_hit:
            tl = (self.f_hit - f) / 24.0
            z = self.hit[2] + 0.5 * self.g * tl * tl
            return dict(pos=(self.hit[0], self.hit[1], z), yaw=self.yaw, action='fall', t=f / 24.0)
        if f < self.f_rest:
            return dict(pos=tuple(self.hit), yaw=self.yaw, action='tumble', t=(f - self.f_hit) / 24.0,
                        vel=self.vel, spin=self.spin, g=self.g)
        return dict(pos=tuple(self.rest_pos), yaw=self.yaw, action='down', t=(f - self.f_rest) / 24.0)


def drop(bot, hit, away=(-1.0, -0.3), f_hit=0, **kw):
    """Drop 的简写：d = drop(bots['big'], (2.9, 0.1, 1.2), away=(-1, -0.4), f_hit=36)；bot.place(pk, f, **d.at(f))。"""
    return Drop(bot, hit, away, f_hit, **kw)


# ================================================================ 自查（不出图）
def _parts_low(pose, rt=None):
    """各零件最低点（世界 z）：头、头发、柿子、躯干、裤子、鞋、杖、◆。"""
    h = H.Hero.__new__(H.Hero)
    h.name, h.idm, h.shade, h.sk = 'chk', H.IDS, False, SK
    h._build_parts()
    sol = H.Hero.solve(h, pose, rt)
    out = {}
    for name, seg, m, i in h.rigid:
        if seg not in sol['M']:
            continue
        z = G.xform(sol['M'][seg], m['v'])[:, 2].min()
        k = name.split('.', 1)[1]
        grp = {'head': '头', 'hair': '头发', 'fruit': '柿子', 'calyx': '柿子', 'tee_low': '躯干', 'tee_up': '躯干',
               'pants_hip': '屁股', 'stamp': '◆', 'staff': '杖', 'band': '杖'}.get(k)
        if grp is None:
            grp = '鞋' if k.endswith(('_shoe', '_sole')) else ('手' if k.endswith(('_fist', '_farm')) else None)
        if grp:
            out[grp] = min(out.get(grp, 9.0), float(z))
    return out


def report(quiet=False):
    """打印新姿势：手脚够没够到、各零件最低点（躺着时头和头发不能扎进水太深）、杖穿没穿头、◆ 尖落点误差。"""
    rows = []
    for k, p in POSES.items():
        sol = SK.solve(p, np.eye(4))
        J = sol['J']
        err = {s + h: float(np.linalg.norm(J[s + '_' + jn] - _v(p[s + '_' + h2]['at'])))
               for s in 'lr' for h, jn, h2 in (('手', 'wrist', 'hand'), ('脚', 'ankle', 'foot'))}
        bad = ' '.join('%s差%.3f' % (n, e) for n, e in err.items() if e > 0.006)
        low = _parts_low(p)
        c = _head_clear(p) if p.get('weapon') else 9
        rows.append((k, bad, low, c))
        if not quiet:
            print('%-12s %s  杖离头%.2f%s' % (k, bad or '都够到', c, '' if c > 1 else ' 穿头!'))
            print('             最低点 ' + ' '.join('%s%+.3f' % (n, z) for n, z in sorted(low.items(), key=lambda x: x[1])))
    tip, _ = tip_of(POSES['smash_hit'])
    if not quiet:
        print('砸闹钟 ◆尖', np.round(tip, 3), '目标', SMASH_AT, '误差 %.3f' % np.linalg.norm(tip - _v(SMASH_AT)))
    for tg in ((0.6, 0.0, 0.0), (1.0, -0.3, 0.0), (1.4, 0.3, 0.0), (0.9, 0.4, 0.3)):
        up, dn = stamp_at(tg, H.root((0, 0, 0)))
        t1, _ = tip_of(dn)
        t0, _ = tip_of(up)
        J = SK.solve(dn, np.eye(4))['J']
        if not quiet:
            print('盖章 目标', tg, '盖下◆尖误差 %.3f' % np.linalg.norm(t1 - _v(tg)), '举起◆尖', np.round(t0, 2),
                  '握点 %.2f' % dn['weapon']['grip'], '手差 %.3f' % np.linalg.norm(J['r_wrist'] - _v(dn['r_hand']['at'])),
                  '杖离头 %.2f' % _head_clear(dn), '最低', {k: round(v, 3) for k, v in _parts_low(dn).items() if v < 0.03})
    for u in (0.25, 0.5, 0.75, 0.9, 1.0):
        p = fall(u)
        low = _parts_low(p)
        if not quiet:
            print('后倒 u=%.2f 最低点 ' % u + ' '.join('%s%+.3f' % (n, z) for n, z in sorted(low.items(), key=lambda x: x[1])[:4]))
    if not quiet:
        print('FALL_DX = %.3f' % FALL_DX)
    return rows


if __name__ == '__main__':
    report()
