"""第 1 段「上午 9:00 · 在吗」的世界时间线。镜头 e1a–e1d 共用这一份。

写法：这一段里谁在哪一帧干什么，全部按全片帧号写在这里（帧号一律从 storyboard/data.py 的拍点取，C.B('1', 名字)）；
镜头文件 e1a.py … 只写 SEG / OFF / FRAMES 和机位 CAM(全片帧) → (eye, target, lens)，build / draw 直接转到这里。
改了这个文件，几个镜头都要重渲。

这一段的戏（拍点名 → 发生什么，帧号见 data.py）：
  sign        「上午 9:00」从左下水里顶上来（公共件画），左上三格任务栏同一帧砸进来。他站在水面上，三只排在他身后
  yawn        他伸个大懒腰、打哈欠（张大嘴、闭眼）；bots_yawn 三只依次打哈欠
  ring        他左前方水面上一圈白色虚线圈往里缩：有东西要砸下来
  bubble_fall 白色大气泡「在吗」从画面上方砸下来（背后拖速度线）
  land        砸进水里：压扁回弹、水冠、白色冲击环、镜头抖；startle 他吓一跳往后一仰，三只瞪圆眼
  badge       气泡右上角冒出品牌色小圆徽章「1」（这一段唯一的品牌色焦点）
  rush        三只抢着冲到气泡正面前排成一排；leap 一起往前一顶，气泡被顶得一颤
  press       气泡往回一弹、往前扑过来整个压在三只身上；plunge 三只依次被压进水里（噗噗噗）；气泡退回原处，水面上只剩三根天线
  hop / stamp 他往上一蹿，一章盖在气泡顶上：「妥」印贴在徽章那儿、徽章没了；气泡被盖得一瘪
  fly / ding  「妥」印揭起来飞进左上任务栏第 1 格（公共件画），「叮」，那一格亮成品牌色 ◆
  sink        气泡瘪下去、沉进水里；staff_down 他落回原地站好，杖戳在水里，转过来脸朝镜头
  shadow      水面上又罩下第二个气泡的影子（越来越大、越来越黑，他也被罩暗），白色虚线沿影子边走；三只探出脑袋
  bots_shake  三只依次甩一甩头上的水，之后露着脑袋留在那儿（不再缩回去，只会因为镜头推近出画）
  look_up     他一激灵抬头：往后一仰、身子往左转、仰头看左上，头周围一圈放射线
  second      第二个「在吗」从画面顶上压下来（镜头同时往后拉、往上抬，见 e1d.py）
  second_land 压到位（咚，轻）：一压一弹，他往下一缩，三只瞪圆眼；之后停住半秒（还在往下蹭一点）；cut 最后一帧硬切
"""
import numpy as np
import geom as G
import hero as H
import props2 as P2
import day_moves2 as M2
import day_ui2 as D2
from rig import mix
from shots import common as C

SEG = '1'
S0 = C.START[SEG]                          # 这一段第一帧（全片帧号）
S1 = S0 + C.SEG_FRAMES[SEG]                # 下一段第一帧
FPS = float(C.FPS)
POSE2 = M2.POSES2


def _b(key):
    return C.B(SEG, key)


def _bs(key):
    return C.beat_frames(SEG, key)


# ================================================================ 时间（全片帧，全部来自 data.py 的拍点）
YAWN = (_bs('yawn')[0], _bs('yawn')[-1])                   # 伸懒腰起止
BOT_YAWN = dict(zip(C.BOTS, _bs('bots_yawn')))             # 三只各自打哈欠那一帧
RING = _b('ring')                                         # 水面虚线圈出现
FALL = _b('bubble_fall')                                  # 气泡开始往下砸（这一帧还在画面上方外面）
LAND = _b('land')                                         # 气泡砸进水里
STARTLE = (_bs('startle')[0], _bs('startle')[-1])
BADGE = _b('badge')                                       # 徽章冒出来
RUSH = _b('rush')                                         # 三只开始冲
THRUST = _b('leap')                                       # 三只一起往前顶的那一下
PRESS = _b('press')                                       # 气泡往回一弹、跳起来
PLUNGE = _bs('plunge')                                    # 三只依次入水（噗），顺序同 C.BOTS
HOP = _b('hop')                                           # 他起跳
STAMP = _b('stamp')                                       # 盖实（单帧事件）
FLY = _b('fly')                                           # 「妥」印起飞（= C.TB_FLY_START[0]）
DING = _b('ding')                                         # 任务栏第 1 格亮（= C.TB_DING[0]）
SINK = (_bs('sink')[0], _bs('sink')[-1])                  # 气泡沉
STAFF_DOWN = (_bs('staff_down')[0], _bs('staff_down')[-1])
SHADOW = _b('shadow')                                     # 第二个气泡的影子开始罩下来
LOOK_UP = _b('look_up')                                   # 抬头
SECOND = _b('second')                                     # 第二个气泡开始从画面顶上压下来
LAND2 = _b('second_land')                                 # 第二个气泡压到位（之后停住到硬切）
SHAKE = dict(zip(C.BOTS, _bs('bots_shake')))              # 三只各自甩水那一帧
CUT = _b('cut')                                           # 最后一帧
assert FLY == C.TB_FLY_START[0] and DING == C.TB_DING[0], 'data.py 里 fly / ding 两拍要和 FLIGHTS 对得上'

# ================================================================ 位置（米；主机位在 −Y 往 +Y 看，画面右边 = +X）
HERO = (1.15, -0.50)                        # 他站的地方（气泡右边、比三只靠镜头：三只冲过去时从他身后露出来）
YAW_HERO = -128.0                           # 脸朝左前方（朝镜头、偏向气泡那边）
YAW_FACE = -100.0                           # 落回来站好以后脸朝镜头
BOT_HOME = dict(big=(1.80, 0.50), mid=(2.35, 0.62), small=(2.85, 0.72))     # 三只排在他身后（离镜头更远、偏右）
BOT_YAW0 = dict(big=-112.0, mid=-108.0, small=-104.0)
BOT_PUSH = dict(big=(-0.70, -0.74), mid=(-0.30, -0.68), small=(0.05, -0.60))  # 冲到气泡正面右半边前面站成一排、准备往前顶的位置
BOT_PUSH_YAW = 90.0                         # 往前顶的方向：朝 +Y（顶气泡正面）
BOT_SQUEEZE = 0.36                          # 被压进水里时往镜头这边滑出来多远：天线露在黑水上，不贴着白气泡
BOT_VIA = dict(big=None, mid=None, small=None)                               # 冲过去的路上要不要绕一个点（None = 直线）
SIZE = C.BOT_SIZE

BB_AT = np.array((-1.05, 0.15))             # 气泡落点（底面中心）
BB_SC = 2.4                                 # 气泡放大倍数：宽 2.16、高 1.25、厚 0.72 米
BB_Z0 = 3.6                                 # 开始往下砸时底面离水多高（在画面上方外面）
BB_REST = 0.25                              # 停在水面上时压扁多少（底面压平贴住水面）
BB_SLAM = np.array((0.15, -0.58))           # 往回一弹、跳起来压到三只身上时往哪挪（往镜头这边扑）
BB_HOP_Z = 0.55                             # 那一跳多高
BADGE_D = 0.62                              # 徽章直径（米）：主机位下圆圈约 150 像素、「1」字高约 90 像素（1080p）
CAM_MAIN_EYE = (0.00, -4.60)                # 主机位眼睛的水平位置：气泡字面正对它
YAW_BB = C.yaw_to(BB_AT, CAM_MAIN_EYE)

SEAL_SIZE = 0.66                            # 「妥」印边长（米）：盖住徽章
FALL_TO = (1.10, -0.50)                     # 盖完落回来站的地方

SHADOW_C = (0.25, -0.35)                     # 第二个气泡的影子中心：罩住他和三根天线
# 影子半轴（米，左右, 前后）：出现 → 抬头 → 第二个气泡压到位，越砸越近、越来越大
SHADOW_R = ((0.95, 0.85), (1.30, 1.10), (1.65, 1.40))   # 抬头之前整块（连尾巴）都在主机位画面里
SHADOW_K = (0.75, 1.00)                     # 影子把水面压暗多少：开始 → 压到位（1 = 网格全吃掉）
SHADOW_SOFT = (0.30, 0.05)                  # 影子边缘虚多少：开始 → 压到位（越近越清楚）
SHADOW_SHAPE = C.bubble_outline(tail=((-0.50, -0.10), (-0.75, -1.35)))   # 对话气泡的形状，小尾巴朝镜头：又一个气泡要砸下来
HERO_DIM = 0.30                             # 压到位时他整个人被压暗多少（压太多会读成「变灰、变石头」）
HERO_IDS = tuple(range(2, 20))              # 柿子的物体编号段（engine/ids.py：2–19），影子也把他压暗

# 第二个气泡：从画面顶上压下来，压到位以后悬在他和三只头顶（「在吗」整个在画面里，尾巴尖正对他的头）
BB2_AT = np.array((0.65, 0.00))              # 底面中心的水平位置：他身后偏左，盖住他和三只
BB2_SC = 2.4                                # 和第一个一样大：结尾机位下「在吗」字高约 140 像素（1080p，要 ≥ 90）
BB2_Z = (2.85, 1.98, 1.92)                  # 底面离水多高：开始压（刚在画面上沿外，约 8.5 秒露出尾巴尖）→ 压到位 → 最后一帧（还在往下蹭）
BB2_EYE = (1.90, -4.80)                     # 结尾机位眼睛的水平位置（e1d.py 的 END_EYE）：气泡字面正对它
BB2_TAIL = dict(tail_dir=30.0, tail_fwd=18.0, tail_len=0.9)   # 尾巴朝下偏右，尖指着他的头，往镜头翘一点


# ================================================================ 大气泡
_BB = P2.Bubble('_probe')


def bubble_top(cx, cy, scale, press, x_off=0.0, yaw=-90.0):
    """气泡（底面中心在 (cx, cy)、压在水面上）顶面上「沿字面往右 x_off 米」那一点的世界坐标（按变形后的网格找最高点）。"""
    V = _BB._deform(P2._BB_V, press, 0.0) * scale          # 局部：x 厚度（+X = 正面）、y 宽（+Y = 字面的右）、z 高
    sel = (np.abs(V[:, 1] - x_off) < 0.10 * scale) & (np.abs(V[:, 0]) < 0.10 * scale)
    z = float(V[sel, 2].max()) if sel.any() else float(V[:, 2].max())
    a = np.radians(yaw)
    right = np.array((-np.sin(a), np.cos(a)))              # 局部 +Y 在世界里的方向
    xy = np.array((cx, cy)) + right * x_off
    return np.array([xy[0], xy[1], z])


BADGE_OFF = abs(P2.BB_AVATAR[0]) * BB_SC                   # 徽章中心沿字面往右多少米（头像牌挂点左右对称过来）
HIT_T = bubble_top(BB_AT[0], BB_AT[1], BB_SC, BB_REST, BADGE_OFF * 0.80, YAW_BB)   # 盖章目标点：徽章正上方偏里一点的顶面


def bubble_state(g):
    """全片帧 g → 大气泡这一帧的摆法 dict(pos, yaw, rise, scale, press, squash, kw, speed, badge)；不在场返回 None。"""
    if g < FALL or g > SINK[1]:
        return None
    t = g / FPS
    kw = dict(tail_dir=38.0, tail_fwd=12.0, tail_len=1.0, poke=0.0)
    badge = '1' if BADGE <= g < STAMP else None
    if g < LAND:                                           # 往下砸：越砸越快，身子略拉长
        u = (g - FALL) / float(LAND - FALL)
        z = BB_Z0 * (1.0 - u * u)
        v = 2.0 * BB_Z0 * u / float(LAND - FALL)
        return dict(pos=(BB_AT[0], BB_AT[1], z), yaw=YAW_BB, rise=1.0, scale=BB_SC, press=0.0, squash=1.07, kw=kw,
                    speed=v, badge=None)
    x = float(BB_AT[0])
    z = 0.0
    press = BB_REST
    sq = C.keys(g, [(LAND, 0.68), (LAND + 2, 1.10), (LAND + 4, 0.95), (LAND + 6, 1.02), (LAND + 8, 1.0)])
    sc = BB_SC * (1.0 + 0.012 * np.sin(2 * np.pi * 0.8 * t) * C.ramp(g, LAND + 8, LAND + 14))   # 停稳以后轻轻「呼吸」
    y = float(BB_AT[1])
    if g >= THRUST:                                        # 被三只顶了一下：一颤、往后让一点
        kw['poke'] = P2.Bubble.poke(g - THRUST, 8)
        y += 0.10 * C.ramp(g, THRUST, THRUST + 3, 'out') * (1.0 - C.ramp(g, PRESS, PRESS + 2))
    if g >= PRESS:                                         # 往回一弹：跳起来往前扑、压到三只身上，压扁；停一会儿再退回原处
        k = C.keys(g, [(PRESS, 0.0), (PRESS + 2, 0.85, 'out'), (PRESS + 4, 1.0, 'out'), (PLUNGE[-1] + 3, 1.0),
                       (PLUNGE[-1] + 12, 0.0, 'io')])
        x += BB_SLAM[0] * k
        y += BB_SLAM[1] * k
        z = BB_HOP_Z * float(np.sin(np.pi * np.clip((g - PRESS) / 2.0, 0.0, 1.0)))
        press = C.keys(g, [(PRESS, BB_REST), (PRESS + 1, 0.05), (PRESS + 2, 0.90), (PLUNGE[1], 0.62), (PLUNGE[2], 0.78),
                           (PLUNGE[-1] + 3, 0.55), (PLUNGE[-1] + 12, BB_REST)])
        sq *= C.keys(g, [(PRESS, 1.0), (PRESS + 1, 1.14), (PRESS + 2, 0.80), (PRESS + 4, 1.06), (PRESS + 6, 0.97),
                         (PRESS + 8, 1.0)])
    if g >= STAMP - 1:                                     # 盖中：往下一瘪
        sq *= 1.0 - 0.09 * C.ramp(g, STAMP - 1, STAMP + 1) * (1.0 - C.ramp(g, STAMP + 3, STAMP + 7))
    rise = 1.0
    if g >= SINK[0]:                                       # 瘪下去、沉进水里
        u = C.ramp(g, SINK[0], SINK[1], 'lin')
        press = press + (1.0 - press) * C.ramp(g, SINK[0], SINK[0] + 4)
        sc *= 1.0 - 0.28 * float(G.ease_in(u, 1.4))
        rise = 1.0 - float(G.ease_in(u, 1.7))
        if rise <= 0.002:
            return None
    return dict(pos=(x, y, z), yaw=YAW_BB, rise=rise, scale=sc, press=press, squash=sq, kw=kw, speed=0.0,
                badge=badge)


# ================================================================ 柿子
P_PLANT = POSE2['plant']
P_STRETCH = POSE2['stretch']
class Strike1(M2.Strike):
    """盖章（day_moves2.Strike 的子类，引擎不动）：盖完往回弹以后 N_FALL 帧落回水面（原版按真重力从 1.8 米高落要 17 帧，
    人在半空挂太久，显得飘）。"""
    N_FALL = 9

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.f_land = self.f_fall0 + self.N_FALL

    def _raw(self, f):
        if self.f_fall0 <= f < self.f_land:
            w = (f - self.f_fall0 + 1) / float(self.N_FALL)
            z = self.rec_pos[2] * (1.0 - w * w)
            xy = self.rec_pos[:2] + (self.fall_to[:2] - self.rec_pos[:2]) * float(G.smooth(w))
            pose = M2._no_two(mix(POSE2['air_tuck'], POSE2['land'], float(G.smooth(min(w * 1.25, 1.0)))), False)
            return pose, self._rt((xy[0], xy[1], max(z, 0.0))), dict(cape='sim'), True
        if self.f_land <= f < self.f_land + 8:            # 落水蹲一下，站好（原版在 f_land 之后接着算）
            w = float(G.smooth((f - self.f_land) / 7.0))
            return M2._no_two(mix(POSE2['land'], self.end, w), False), self._rt(self.fall_to), dict(cape='sim'), True
        return super()._raw(f)


STRIKE = Strike1((HERO[0], HERO[1], 0.0), tuple(HIT_T), STAMP, f_go=HOP, style='down', hold=2, over=0.30,
                 fall_to=FALL_TO, pre=P_PLANT)
TURN = (STRIKE.f_land + 2, STRIKE.f_land + 10)             # 落回来站好以后转过来脸朝镜头


def hero_at(g):
    """他这一帧的 (姿势, rt, place 参数)。"""
    kw = dict(brow=0.25, cape='sim')
    rt0 = H.root((HERO[0], HERO[1], 0.0), YAW_HERO)
    if g < HOP:
        pose = P_PLANT
        if g < YAWN[1] + 4:                                # 伸懒腰、打哈欠：抬手、后仰、张大嘴、闭眼，再放下来
            a, b = YAWN
            up = C.ramp(g, a, a + 12)
            down = C.ramp(g, b - 4, b + 4)
            u = up * (1.0 - down)
            pose = mix(P_PLANT, P_STRETCH, u)
            kw.update(mouth=0.9 * C.ramp(g, a + 3, a + 12) * (1.0 - C.ramp(g, b - 6, b - 1)),
                      blink=C.ramp(g, a + 3, a + 7) * (1.0 - C.ramp(g, b - 3, b)), brow=0.25 * (1 - u))
            return pose, rt0, kw
        if g < LAND:                                       # 睡眼惺忪（虚线圈、气泡砸下来他都没察觉）
            kw.update(lid=0.32, brow=0.1, gaze=(-0.3, 0.0))
            return pose, rt0, kw
        # 吓一跳：眼睛瞪圆、往后一仰（往右后方一跳），之后眼珠跟着三只和气泡走
        a, b = STARTLE
        jump = 0.10 * float(np.sin(np.pi * np.clip((g - a) / 5.0, 0.0, 1.0)))
        back = 0.18 * C.ramp(g, a, a + 4, 'out') * (1.0 - C.ramp(g, b, b + 10))
        flinch = 0.10 * float(np.sin(np.pi * np.clip((g - PRESS) / 6.0, 0.0, 1.0))) if g >= PRESS else 0.0
        rt = G.T((back + flinch, 0.05 * (back + flinch), jump)) @ rt0
        gz = C.keys(g, [(a, (-0.7, 0.2)), (RUSH, (-0.7, 0.2)), (RUSH + 4, (0.4, 0.0)), (THRUST - 2, (-0.6, -0.1)),
                        (PLUNGE[-1] + 6, (-0.6, -0.3)), (HOP - 2, (-0.8, 0.2))])
        kw.update(blink=0.0, lid=0.0, brow=-0.15 * (1 - C.ramp(g, b, b + 8)) + 0.45 * C.ramp(g, PLUNGE[0], PLUNGE[-1]),
                  mouth=0.35 * C.ramp(g, a, a + 2) * (1 - C.ramp(g, a + 8, b)), gaze=tuple(gz))
        return pose, rt, kw
    p, rt, k2 = STRIKE.at(g)                               # 蹿起来盖章 → 往回弹 → 落回来
    kw.update(k2)
    kw.update(brow=0.6, blink=0.0)
    if g >= STRIKE.f_land:                                 # 站好，转过来脸朝镜头；有点得意
        u = C.ramp(g, TURN[0], TURN[1])
        y = STRIKE.yaw + (YAW_FACE - STRIKE.yaw) * u
        rt = H.root((FALL_TO[0], FALL_TO[1], 0.0), y)
        kw.update(brow=0.6 * (1 - u), lid=0.22 * C.ramp(g, TURN[1], TURN[1] + 4))
        if g >= SHADOW:                                    # 影子罩下来：先发觉（眼睛睁开），再一激灵抬头；第二个气泡压到位时往下一缩
            n = C.ramp(g, SHADOW + 4, SHADOW + 8)
            up = C.ramp(g, LOOK_UP, LOOK_UP + 5, 'out')
            jolt = 0.08 * float(np.sin(np.pi * np.clip((g - LOOK_UP) / 6.0, 0.0, 1.0)))
            back = 0.14 * C.ramp(g, LOOK_UP, LOOK_UP + 3, 'out') * (1.0 - 0.5 * C.ramp(g, LOOK_UP + 8, LOOK_UP + 16))   # 往后一仰
            cower = -0.07 * float(np.sin(np.pi * np.clip((g - LAND2) / 6.0, 0.0, 1.0))) if g >= LAND2 else 0.0
            rt = H.root((FALL_TO[0], FALL_TO[1], 0.0), y - 30.0 * up)        # 抬头时身子往左转 30 度、仰头看左上（第二个气泡来的方向）：正脸仰头会读成看镜头
            rt = G.T((back, -0.3 * back, jolt + cower)) @ rt
            kw.update(lid=0.22 * (1 - n), gaze=(0.0, 0.8 * up), nod=-45.0 * up, mouth=0.0, brow=-0.35 * max(n, up), blink=0.0)   # 嘴不张：引擎的嘴上平下圆，张开读成笑
    return p, rt, kw


# ================================================================ 小机器人
def _turn(a, b, u):
    """朝向从 a 度转到 b 度（走近的那一边），u 0..1。"""
    d = (b - a + 180.0) % 360.0 - 180.0
    return a + d * float(u)


class Bots:
    """三只这一段每一帧的 place 参数（全片帧 → dict）。"""

    def __init__(self):
        tw = {k: M2.DayBot2('t', SIZE[k]) for k in C.BOTS}
        self.d_ant = {k: tw[k].sink_depth('antenna') for k in C.BOTS}
        self.d_eye = {k: tw[k].sink_depth('eyes') for k in C.BOTS}
        self.plunge = dict(zip(C.BOTS, PLUNGE))

    def at(self, key, g):
        home, push = np.asarray(BOT_HOME[key]), np.asarray(BOT_PUSH[key])
        y0 = BOT_YAW0[key]
        gy = BOT_YAWN[key]
        if g < LAND:
            if gy <= g < gy + 26:                              # 打哈欠
                return dict(pos=home, yaw=y0, action='yawn', t=(g - gy) / FPS, dur=1.0)
            return dict(pos=home, yaw=y0, action='idle')
        if g < RUSH:                                           # 吓一跳：瞪圆眼，转过去看气泡
            yaw = y0 + (C.yaw_to(home, BB_AT) - y0) * C.ramp(g, LAND + 1, LAND + 6)
            return dict(pos=home, yaw=yaw, action='idle', eye='dot')
        arrive = THRUST - 6
        y_run = C.yaw_to(home, push)
        if g < arrive:                                         # 抢着冲过去
            u = C.ramp(g, RUSH, arrive, 'io')
            p = home + (push - home) * u
            return dict(pos=p, yaw=y_run, action='dash', t=(g - RUSH) / FPS, eye='dot')
        if g < PRESS + 2:                                      # 一起往前一顶（attack：蓄 5 帧，THRUST 那一帧顶出去，再收回）
            yaw = _turn(y_run, BOT_PUSH_YAW, C.ramp(g, arrive, arrive + 3))
            return dict(pos=push, yaw=yaw, action='attack', t=max(g - (THRUST - 5), 0) / FPS, charge=5.0 / FPS,
                        eye='dot')
        d = self.d_ant[key]                                    # 被压进水里：只剩天线
        gp = self.plunge[key]
        u = C.ramp(g, PRESS + 2, gp + 1, 'in')
        sink = d * u + 0.06 * float(np.sin(np.pi * np.clip((g - gp) / 6.0, 0.0, 1.0)))
        pos = push + np.array((0.0, -BOT_SQUEEZE)) * C.ramp(g, PRESS + 2, gp + 4, 'out')   # 被气泡挤得往镜头这边滑出来
        o = dict(pos=pos, yaw=BOT_PUSH_YAW - 180.0 * C.ramp(g, PRESS + 2, gp + 2), action='snorkel', sink=float(sink))
        if g >= SHADOW:                                        # 影子罩下来：探出脑袋（露到眼睛），甩一甩水，之后就留在那儿盯着
            peek = C.ramp(g, SHADOW + 2, SHADOW + 6, 'out')
            o['sink'] = float(d + (self.d_eye[key] - d) * peek)
            o['eye'] = 'dot'
            gs = SHAKE[key]
            if gs <= g < gs + 8:                               # 甩水：左右摆两下，越摆越小
                o['yaw'] += 16.0 * float(np.sin(2 * np.pi * (g - gs) / 4.0)) * (1.0 - (g - gs) / 8.0)
            if g >= SECOND:                                    # 第二个气泡压下来：憋住气发抖、眼睛瞪圆
                o.update(action='hold_breath', bulge=C.ramp(g, SECOND, SECOND + 4))
                o['sink'] += 0.05 * float(np.sin(np.pi * np.clip((g - LAND2) / 5.0, 0.0, 1.0))) if g >= LAND2 else 0.0
        return o


def _bb2_z(g):
    """第二个气泡底面的高度：SECOND → LAND2 越压越快（一半匀速一半加速），之后慢慢往下蹭到最后一帧。"""
    if g < LAND2:
        u = C.ramp(g, SECOND, LAND2, 'lin')
        e = 0.4 * u + 0.6 * u * u
        return BB2_Z[0] + (BB2_Z[1] - BB2_Z[0]) * e
    return BB2_Z[1] + (BB2_Z[2] - BB2_Z[1]) * C.ramp(g, LAND2, CUT, 'out')


def bubble2_state(g):
    """全片帧 g → 第二个气泡这一帧的摆法（同 bubble_state 的键）；开始压之前返回 None。
    压到位那一下：压扁 → 回弹 → 稳住，尾巴尖「点一下」；之后停住，轻轻「呼吸」、还在往下蹭，不死静。"""
    if g < SECOND - 1:
        return None
    z = _bb2_z(g)
    kw = dict(BB2_TAIL, poke=P2.Bubble.poke(g - LAND2, 8) if g >= LAND2 else 0.0)
    sq = C.keys(g, [(LAND2 - 1, 1.06), (LAND2, 0.86), (LAND2 + 2, 1.07), (LAND2 + 4, 0.97), (LAND2 + 6, 1.0)])
    sc = BB2_SC * (1.0 + 0.012 * np.sin(2 * np.pi * 0.9 * g / FPS) * C.ramp(g, LAND2 + 4, LAND2 + 8))
    return dict(pos=(BB2_AT[0], BB2_AT[1], z), yaw=C.yaw_to(BB2_AT, BB2_EYE), rise=1.0, scale=sc, press=0.0,
                squash=sq, kw=kw, speed=float(max(z - _bb2_z(g + 1), 0.0)), badge=None)   # speed：米/帧


# ================================================================ 卡点（名字 = data.py 里带 sound 的拍点）
def cue_frames():
    """{卡点名: [全片帧, …]}：这一段里每个音效卡在哪一帧（画面真实事件帧）。"""
    return dict(sign=[S0], land=[LAND], plunge=list(PLUNGE), stamp=[STAMP], ding=[DING], second_land=[LAND2])


# ================================================================ 搭场景
PROPS = {'bubble': {'bb': {}, 'bb2': {}}}                  # bb：「在吗」那个；bb2：结尾从画面顶上压下来的第二个


def build(ctx, CAM, off, frames, fill=2.0):
    """镜头文件的 build：CAM(全片帧) → (eye, target, lens)；off / frames = 镜头文件的 OFF / FRAMES。"""
    kit = C.Kit(ctx, SEG, off, frames, props=PROPS)
    g0, F = kit.g0, kit.F
    at = kit.at
    bots = Bots()
    for key in kit.b:
        kit.bot_plan(key, (lambda k_: (lambda f: bots.at(k_, kit.gf(f))))(key))
    if g0 <= STAMP < g0 + F:                               # 盖章在这个镜头里：登记「妥」印（贴在徽章那儿）
        kit.seal(0, at(STAMP - 1), 'bb', size=SEAL_SIZE, spot='badge', pop=4)   # 登记早 1 帧：盖实那一帧放大回弹已经看得见
    for name, gs in cue_frames().items():                  # 卡点：整组都在本镜头里才回填
        inside = [g0 <= x < g0 + F for x in gs]
        if all(inside):
            kit.cue(name, [at(x) for x in gs])
        elif any(inside):
            raise ValueError('卡点 %s 的几帧 %s 跨了镜头 %s 的边' % (name, gs, kit.shot))
    sp, fx, wt = kit.sp, kit.fx, kit.wt
    bx, by = float(BB_AT[0]), float(BB_AT[1])
    # 气泡砸进水里：水冠、水珠、几圈涟漪、白色冲击环、放射线、镜头抖
    sp.splash(wt(at(LAND)), (bx, by, 0.0), scale=0.8, radius=(1.30, 0.55), height=0.42)
    sp.ripple(wt(at(LAND)) + 0.05, (bx, by, 0.0), r_max=3.2, life=1.1, power=0.75, rings=2)
    fx.ring(at(LAND), (bx, by, 0.0), r0=0.6, r1=3.6, life=9, width=0.12, power=0.9, white=1.0, color=(1.0, 1.0, 1.0))
    fx.lines(at(LAND), at(LAND + 3), 'radial', focus3d=(bx, by, 0.6), n=60, inner=0.36, width=1.0)
    fx.rumble(at(LAND), 0.05, 3.0)
    # 三只入水：每只一小簇水珠 + 一圈涟漪（从气泡边上溅出来）
    for key, gp in zip(C.BOTS, PLUNGE):
        p = BOT_PUSH[key]
        sp.emit(wt(at(gp)), (p[0], p[1] - 0.35, 0.0), direction=(0.0, -0.6, 1.0), n=8, speed=2.6, spread=30,
                size=0.55, ring=False)
        sp.ripple(wt(at(gp)), (p[0], p[1] - 0.2, 0.0), r_max=0.9, life=0.8, power=0.6, rings=1)
    # 气泡压下来那一下：底下一圈水往外翻
    sp.splash(wt(at(PRESS + 2)), (bx + BB_SLAM[0], by + BB_SLAM[1], 0.0), scale=0.5, radius=(1.3, 0.5), height=0.35, crown=False)
    fx.rumble(at(PRESS + 2), 0.035, 2.5)
    # 气泡滑回去以后：三根天线周围各一圈涟漪
    for key in C.BOTS:
        p = BOT_PUSH[key]
        sp.ripple(wt(at(PLUNGE[-1] + 12)), (p[0], p[1] - BOT_SQUEEZE, 0.0), r_max=0.45, life=0.9, power=0.5, rings=1)
    # 蹿起来、盖章、落回来
    sp.splash(wt(at(HOP + 1)), (HERO[0], HERO[1], 0.0), scale=0.35, crown=False)
    hit = np.asarray(HIT_T, float)
    fx.ring(at(STAMP), tuple(hit), r0=0.15, r1=1.4, life=7, width=0.08, power=0.8, white=1.0, color=(1.0, 1.0, 1.0))
    fx.lines(at(STAMP), at(STAMP + 2), 'radial', focus3d=tuple(hit), n=40, inner=0.30, width=0.9)
    fx.rumble(at(STAMP), 0.03, 2.0)
    sp.splash(wt(at(STRIKE.f_land)), (FALL_TO[0], FALL_TO[1], 0.0), scale=0.35, crown=False)
    # 影子罩下来：三只探出脑袋（各一圈涟漪），甩水（往两边甩出一小簇水珠）
    for key in C.BOTS:
        p = np.asarray(BOT_PUSH[key]) + (0.0, -BOT_SQUEEZE)
        sp.ripple(wt(at(SHADOW + 3)), (p[0], p[1], 0.0), r_max=0.5, life=0.7, power=0.5, rings=1)
        gs = SHAKE[key]
        for side in (-1.0, 1.0):
            sp.emit(wt(at(gs + 1)), (p[0], p[1], 0.25 * SIZE[key]), direction=(side, 0.0, 0.6), n=5, speed=1.6, spread=30,
                    size=0.35, ring=False)
        sp.ripple(wt(at(gs + 2)), (p[0], p[1], 0.0), r_max=0.6, life=0.8, power=0.5, rings=1)
    # 第二个气泡压到位：镜头轻轻一抖，三只脚下各一圈涟漪（吓得一缩）
    fx.rumble(at(LAND2), 0.025, 2.0)
    for key in C.BOTS:
        p = np.asarray(BOT_PUSH[key]) + (0.0, -BOT_SQUEEZE)
        sp.ripple(wt(at(LAND2 + 1)), (p[0], p[1], 0.0), r_max=0.5, life=0.7, power=0.5, rings=1)
    # 他一激灵抬头：头周围一圈放射线（漫画里「吓一跳」的记号；引擎的眉毛只能往下压，光靠脸读不出「惊」）
    fx.lines(at(LOOK_UP), at(LOOK_UP + 4), 'radial', focus3d=(FALL_TO[0], FALL_TO[1], 1.05), n=36, inner=0.45, width=0.9)
    # 气泡沉下去：两圈涟漪
    sp.ripple(wt(at(SINK[0] + 3)), (bx, by, 0.0), r_max=2.6, life=1.0, power=0.6, rings=2)
    sp.ripple(wt(at(SINK[1])), (bx, by, 0.0), r_max=1.4, life=0.8, power=0.5, rings=1)
    for f in kit.frames():
        g = kit.gf(f)
        kit.stage(f)
        pose, rt, kw = hero_at(g)
        kit.hero(f, pose, rt=rt, **kw)
        kit.bots(f)
        st = bubble_state(g)
        if st is None:
            kit.prop(f, 'bb', pos=None, rise=0.0)
        else:
            kit.prop(f, 'bb', pos=st['pos'], yaw=st['yaw'], rise=st['rise'], squash=st['squash'], scale=st['scale'],
                     press=st['press'], water=st['pos'][2] < 0.02, badge=st['badge'], badge_t0=at(BADGE),
                     badge_d=BADGE_D, note=dict(speed=st['speed']), **st['kw'])
        st2 = bubble2_state(g)
        if st2 is None:
            kit.prop(f, 'bb2', pos=None, rise=0.0)
        else:
            kit.prop(f, 'bb2', pos=st2['pos'], yaw=st2['yaw'], rise=1.0, squash=st2['squash'], scale=st2['scale'],
                     press=0.0, water=False, note=dict(speed=st2['speed']), **st2['kw'])
        e, t, l = CAM(g)
        kit.light(f, fill=fill)
        kit.camera(f, e, t, l)
    return kit.finish()


# ================================================================ draw
def draw(ctx, f, P, cv):
    g = C.gf_of(ctx, f)
    cfg = C.draw_base(ctx, f, P, cv)
    rows = C._row(ctx.extra, 'props', f, {})
    if RING <= g < LAND:                                   # 落点白色虚线圈：气泡还在天上时就标出要砸哪
        D2.dash_ring(cv, (BB_AT[0], BB_AT[1], 0.0), g - RING, dur=10, hold=LAND - RING - 10, r0=2.3, r1=1.3, width=5.0)
    for name in ('bb', 'bb2'):                             # 往下砸：顶上拖出速度线
        r = rows.get(name)
        if r and r.get('shown') and r.get('speed', 0) > 0.01:
            q = np.asarray(r['face'], float)
            up = np.asarray(r['up'], float)
            top = [q[0] + up * 0.35, (q[0] + q[1]) / 2 + up * 0.5, q[1] + up * 0.35]
            C.fall_lines(cv, top, r['speed'], g, n=14, length=1.6, width=4.0, seed=7, ref=0.4, kb=C.cad_of(ctx, f, 2))
    if g >= SHADOW:                                        # 第二个气泡的影子（气泡形状）+ 沿影子边的白色虚线
        u = C.ramp(g, SHADOW, LAND2, 'in')
        lerp = lambda ab: ab[0] + (ab[1] - ab[0]) * u
        rx, ry = C.keys(g, [(SHADOW, SHADOW_R[0]), (LOOK_UP, SHADOW_R[1], 'out'), (LAND2, SHADOW_R[2], 'in')])
        c = (SHADOW_C[0], SHADOW_C[1], 0.0)
        C.ground_shadow(cv, P, c, rx, ry, k=lerp(SHADOW_K) * C.ramp(g, SHADOW, SHADOW + 3), soft=lerp(SHADOW_SOFT),
                        shape=SHADOW_SHAPE, also_ids=HERO_IDS, also_k=HERO_DIM * u)
        C.dash_outline(cv, c, rx * 1.03, ry * 1.03, g - SHADOW, shape=SHADOW_SHAPE, width=6.0, dashes=36,
                       blink_from=LOOK_UP - SHADOW)
    C.draw_ui(ctx, f, P, cv)
    return cfg
