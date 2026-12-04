"""测试镜头（156 帧）：三只召唤兽 + Boss「AI 味」，配正式场地（stage.py 的水面和关卡门）。只用来验 mobs.py，不进正片。

看点：
  召唤兽  从左边跑进来 → 蹦 → 从放下的栏杆底下钻过去（栏杆在 x≈5.0，底边 z≈0.88）→ 第 56–76 帧栏杆抬起 →
          大的蓄力顶一下、中的冲刺后蹦着欢呼、小的发呆；第 84 帧 Boss 一吼，小的被掀飞：弹两下、滑停、仰面躺倒（down），
          躺一会儿再爬起来（getup）；大、中两只缩头。
  Boss    第 0–30 帧从水下立着升出来（rear=1，头抬到 4.6 米、身子往 +Y 甩开 4.5 米），第 24–40 帧张嘴吼（S05 那一下）；
          第 36–50 帧放平；第 54、66、78 帧各「啵」地长一节到 7 节；第 84 帧起张嘴吼。
机位：默认 −Y 侧全景。环境变量 MOBS_CAM 换机位（只出静帧 / 小总览用）：
  bot   召唤兽中景（跟着 MOBS_BOT=big / mid / small 那只，默认 mid）     botside  同一只的正侧面
  fall  跟着小号看被掀飞、躺倒、爬起
  s05   分镜 S05 机位（主角身后、广角、略仰）看 Boss 立起来              head  Boss 头部低机位仰拍
  side  Boss 全长侧面
"""
import os
import numpy as np
import geom as G
from pack import Pack
import comp
import ids
import mobs

try:                                            # 场地归 stage.py 管；它的接口只在这里碰，改了只改这几行
    from stage import Stage, light_rig
except Exception:                               # 没有场地模块时退回一块地面 + 一盏主光
    Stage = None

FRAMES = 156
CAM = os.environ.get('MOBS_CAM', 'wide')
SUN = (-0.55, -0.6, 0.58)
BOT = os.environ.get('MOBS_BOT', 'mid')        # MOBS_CAM=bot 时跟哪一只
BLEND = 3                                      # 换动作时混几帧（进出 tumble 不混：物理轨迹自己接得上）
LEAP = dict(dur=0.75)
KNOCK = dict(vel=(-4.6, -0.9, 4.4), spin=780.0)
F_KNOCK = 84

# 动作表：(起始帧, 动作, 起点 x, 终点 x, 参数)；一段走到下一段起始帧为止。leap 的 x 按 mobs.leap_progress 走。
COMMON = [(0, 'run', -2.0, 1.4, {}), (14, 'leap', 1.4, 3.4, LEAP), (32, 'run', 3.4, 4.0, {}), (36, 'duck', 4.0, 6.4, {})]
PLANS = {
    'big': dict(size=0.95, lane=0.9, dly=0, tail=[(50, 'run', 6.4, 7.6, {}), (58, 'attack', 7.6, 7.6, dict(charge=0.45)),
                                                  (86, 'duck', 7.6, 7.6, {})]),
    'mid': dict(size=0.80, lane=0.0, dly=2, tail=[(50, 'dash', 6.4, 9.4, {}), (56, 'cheer', 9.4, 9.4, {}),
                                                  (86, 'duck', 9.4, 9.4, {})]),
    'small': dict(size=0.62, lane=-1.0, dly=4, tail=[(50, 'run', 6.4, 6.8, {}), (56, 'idle', 6.8, 6.8, {}),
                                                     (F_KNOCK, 'tumble', 6.8, 6.8, KNOCK)]),
}
POPS = (54, 66, 78)


def _small_after(bot):
    """小号被掀飞之后：停下那一帧接 down，躺 6 帧再 getup。位置用模块算好的 rest_pos。"""
    info = bot.tumble_info(**KNOCK)
    f_rest = F_KNOCK + int(np.ceil(info['rest'] * 24))
    rp = np.array((6.8, PLANS['small']['lane'], 0.0)) + info['offset']
    return [(f_rest, 'down', rp, {}), (f_rest + 6, 'getup', rp, {})]


def segs_of(name, bot):
    pl = PLANS[name]
    ln = pl['lane']
    out = [(f0 + pl['dly'], a, (x0, ln), (x1, ln), o) for f0, a, x0, x1, o in COMMON]
    out += [(f0 if a == 'tumble' else f0 + pl['dly'], a, (x0, ln), (x1, ln), o) for f0, a, x0, x1, o in pl['tail']]
    if name == 'small':
        out += [(f0, a, tuple(p[:2]), tuple(p[:2]), o) for f0, a, p, o in _small_after(bot)]
    return out


def seg_state(segs, i, f):
    """第 i 段在帧 f 时的 (动作, 这段动作自己的时间 t, (x, y), 参数)。"""
    f0, a, p0, p1, o = segs[i]
    f1 = segs[i + 1][0] if i + 1 < len(segs) else FRAMES
    t = max(f - f0, 0) / 24.0
    u = mobs.leap_progress(t, o.get('dur', 0.75)) if a == 'leap' else np.clip((f - f0) / max(f1 - f0, 1), 0, 1)
    return a, t, np.array(p0) + (np.array(p1) - np.array(p0)) * u, o


def bot_at(segs, f):
    """这一帧的 (动作, t, (x, y), 参数)。换段的头几帧和上一段混着过渡（动作给成 [(名, t, 权重), ...]）。"""
    i = max([j for j, s in enumerate(segs) if s[0] <= f] or [0])
    a, t, p, o = seg_state(segs, i, f)
    if i > 0 and f - segs[i][0] < BLEND and 'tumble' not in (a, segs[i - 1][1]):
        w = float(G.smooth((f - segs[i][0] + 1) / (BLEND + 1)))
        ap, tp, pp, op = seg_state(segs, i - 1, f)
        opts = dict(op)
        opts.update(o)
        return [(ap, tp, 1 - w), (a, t, w)], t, pp * (1 - w) + p * w, opts
    return a, t, p, o


def boss_at(f):
    n = 4 + sum(np.clip((f - s) / 9.0, 0, 1) for s in POPS)
    hit = max([0.0] + [0.65 * np.exp(-(f - s) / 5.0) for s in POPS if f >= s])
    roar1 = float(G.smooth((f - 24) / 5.0)) * (1 - float(G.smooth((f - 37) / 5.0)))
    roar2 = float(G.smooth((f - 84) / 5.0)) * (1 - 0.35 * float(G.smooth((f - 100) / 6.0)))
    mouth = max(roar1, roar2)
    hit = max(hit, 0.18 * mouth)
    down = float(G.smooth((f - 36) / 14.0))
    return dict(rise=float(np.clip(f / 30.0, 0, 1)), n=float(n), hit=hit, mouth=mouth, rear=1 - down, curl_y=4.5 * (1 - down))


def gate_at(f):
    return float(G.smooth((f - 56) / 20.0))


def camera(f, R):
    if CAM == 'bot':
        c = R[BOT]['center']
        return G.look_at(c + (1.75, -2.05, 0.22), c + (0.05, 0, 0.0)), 50.0   # 右前方：主光从它右后方来，脸和受光面都看得到
    if CAM == 'botside':
        c = R[BOT]['center']
        return G.look_at(c + (-0.30, -2.8, 0.30), c + (0.25, 0, 0.0)), 42.0   # 正侧面：看往前顶、往前扑这类动作的轮廓
    if CAM == 'fall':                                  # 跟着小号，从它左后下方看（机位避开 y=-3.2 那根门柱）
        c = R['small']['center']
        return G.look_at(c + (-2.2, -2.2, 0.8), c + (0.0, 0.0, -0.05)), 34.0
    if CAM == 's05':
        return G.look_at((-2.4, -0.9, 0.85), (12.0, 0.4, 3.0)), 20.0
    if CAM == 'head':
        return G.look_at((6.4, -2.0, 0.30), (11.8, 0.4, 2.7)), 19.0
    if CAM == 'side':
        return G.look_at((22.4, -31.0, 2.3), (22.4, 0.0, 1.9)), 38.0
    return G.look_at((13.0, -21.0, 3.0), (13.0, 0.0, 1.4)), 17.0       # 退到 −Y 侧远处：门柱不挡 Boss，x −9 到 35 都在画里


def build(ctx):
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=FRAMES)
    ids.apply_base(pk)
    st = None
    if Stage is not None:
        st = Stage(seed=3)
        st.bulge(0.0, pos=(15.0, 1.2), radius=(5.5, 3.2), height=1.1, rise=0.35, hold=0.25, fall=0.4)
        st.add_to(pk)
    else:
        pk.add('floor', G.plane(240, 240), id=ids.FLOOR)
        pk.sun('key')
    bots = {k: mobs.Bot(k, PLANS[k]['size']).add_to(pk) for k in ('big', 'mid', 'small')}
    boss = mobs.Boss().add_to(pk)
    segs = {k: segs_of(k, b) for k, b in bots.items()}
    for f in range(FRAMES):
        if st is not None:
            st.place(pk, f, gate_open=(1.0 if CAM == 's05' else gate_at(f)), lamps=(0.0, 0.0, 0.0))
            light_rig(pk, f)
        else:
            pk.xf(f, 'floor', np.eye(4))
            pk.sun_at(f, 'key', G.norm(SUN), 0.9)
        R = {}
        for k, b in bots.items():
            act, t, p, o = bot_at(segs[k], f)
            R[k] = b.place(pk, f, pos=(p[0], p[1], 0.0), yaw=0.0, action=act, t=t, **o)
        R['boss'] = boss.place(pk, f, t=f / 24.0, **boss_at(f))
        cm, lens = camera(f, R)
        pk.cam(f, cm, lens)
    if st is not None:
        pk.extra['stage'] = st.dump()
    return pk


def draw(ctx, f, P, cv):
    if Stage is not None and 'stage' in ctx.extra:
        Stage.load(ctx.extra['stage']).draw(cv, f, P)
    else:
        comp.floor_grid(cv, floor_id=ids.FLOOR)
    return dict(grain=0.03)
