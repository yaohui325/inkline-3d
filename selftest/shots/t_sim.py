"""物理测试镜头（72 帧）：胶囊假人站定 → 第 12 帧起半秒向 +X 冲 6 米 → 8 帧急停（身体前倾，照分镜 S09 的节奏）
→ 原地转身 180 度。披风钉在两肩（领口从左肩绕过后颈到右肩一整排），头上 6 根头发；相机在侧面跟拍。
只用来验 sim.py，不进正片。
看点：冲刺时披风在肩背高度往后拉直、有波浪；急停时往前甩、绕到身侧再落回，脸始终露着
（急停开始后第 8 帧 = 第 32 帧，对应 S09 第 24 帧张嘴大喊）；转身时带起来；全程不穿身体、不炸、落定后不抖。

急停不盖头的做法（写镜头的人照抄，sim.py 开头的说明里也有）：
  1. 披风和头发都给 inertia（惯性比例）：披风 0.35、头发 0.25
  2. 披风的碰撞体里多给一个头部挡板（头半径 + 12 厘米），只给披风，不给头发
  3. 急停给 6 到 8 帧减速，不要 1 到 2 帧砍到 0；身体往前倾，头往前让开
"""
import numpy as np
import geom as G
from pack import Pack
import comp
import ids
import sim

FRAMES = 72
FPS = 24
DASH0, DASH_N, ACC_N, DIST = 12, 12, 3, 6.0  # 第 12 帧起，12 帧（半秒）冲 6 米，前 3 帧起步
BRAKE_N = 8                                  # 第 24 帧起 8 帧刹停（S09：第 16–24 帧急停）
STOP = DASH0 + DASH_N                        # = 24，开始刹车
FACE_CHECK = STOP + BRAKE_N                  # = 32，这一帧脸必须完全露出来
TURN0, TURN_N = 40, 9                        # 第 40 帧起，9 帧转身 180 度
NU, NV = 16, 22                              # 披风网格
N_HAIR, HAIR_PTS, HAIR_LEN = 6, 8, 0.30
ID_BODY, ID_CAPE, ID_HAIR = 91, 92, 93       # 镜头临时编号段 90–99
STYLES = {
    ID_BODY: dict(name='假人', fill='tone', hatch=40),
    ID_CAPE: dict(name='披风', fill='accent', hatch=64),
    ID_HAIR: dict(name='头发', fill='black', hatch=50),
}
# 风从角色右后上方斜着往镜头这边吹（相机在 -Y）：朝 +X 和转身朝 -X 时都把披风往镜头这侧带一点，
# 不会出现「转身后风从背后压，披风贴在腿后成一条窄带」
WIND = dict(base=(-0.45, -0.85, 0.0), gust=0.4, turb=0.3, scale=1.2, period=2.2, seed=7)
COLLAR_DEG = (90, 270)                       # 领口从左肩顶到右肩顶的角度范围（180 = 正后方）
HEAD_GUARD = 0.12                            # 披风专用的头部挡板：头半径再加 12 厘米
CLOTH_KW = dict(density=0.25, stretch=1.0, shear=0.9, bend=0.3, damping=0.3, air=(0.05, 0.6), skin=0.03,
                lift=0.3, thickness=0.018, friction=0.15, inertia=0.35,
                wake=0.7, flutter=0.5, flutter_len=(0.9, 0.5), flutter_hz=3.5)   # 尾流 + 慢一点的大浪：冲刺时不是一块木板
HAIR_KW = dict(stiff=(350.0, 12.0), damping=1.0, drag=3.0, radius=0.012, inertia=0.25)


# ---------------------------------------------------------------- 动作（几行数字）

def _keys(keys, f):
    """关键帧之间用 smoothstep 过渡。keys = [(帧, 值), ...]。"""
    fs = [k[0] for k in keys]
    if f <= fs[0]:
        return keys[0][1]
    if f >= fs[-1]:
        return keys[-1][1]
    i = int(np.searchsorted(fs, f, side='right')) - 1
    (f0, a), (f1, b) = keys[i], keys[i + 1]
    return a + (b - a) * float(G.smooth((f - f0) / (f1 - f0)))


V_RUN = DIST * FPS / (DASH_N - ACC_N / 2)    # 巡航速度（米/秒）：起步 3 帧线性加速，第 24 帧正好跑满 6 米


def root_x(f):
    """速度：3 帧加速到 V_RUN → 巡航到第 24 帧（共 6 米）→ 8 帧匀减速到 0（再滑 V_RUN×8/48 米）。"""
    v = V_RUN / FPS                          # 每帧米数
    t = f - DASH0
    if t <= 0:
        return 0.0
    if t <= ACC_N:
        return v * t * t / (2 * ACC_N)
    if t <= DASH_N:
        return v * ACC_N / 2 + v * (t - ACC_N)
    x1 = DIST
    s = min(t - DASH_N, BRAKE_N)
    return x1 + v * (s - s * s / (2 * BRAKE_N))


def yaw(f):
    return _keys([(TURN0, 0.0), (TURN0 + TURN_N, 180.0)], f)


def lean(f):
    """上身前倾（度）。跑的时候 20 度；刹车时再往前扑到 34 度（S09：急停、身体前倾），然后直起来。"""
    return _keys([(DASH0, 0.0), (DASH0 + 3, 20.0), (STOP, 20.0), (STOP + 5, 34.0), (FACE_CHECK, 30.0),
                  (FACE_CHECK + 7, 0.0)], f)


def crouch(f):
    """急停是一个刹车下蹲：骨盆往下沉多少米。"""
    return _keys([(STOP, 0.0), (STOP + 4, 0.2), (FACE_CHECK, 0.17), (FACE_CHECK + 8, 0.0)], f)


def run_amt(f):
    return _keys([(DASH0, 0.0), (DASH0 + 2, 1.0), (STOP, 1.0), (STOP + 4, 0.0)], f)


def phase(f):
    return 2 * np.pi * 3.6 * max(min(f, STOP + 4) - DASH0, 0) / FPS


def body(f):
    """这一帧假人的每段胶囊（世界坐标）。返回 dict(segs=[(名, p0, p1, r0, r1)], head=(中心, 半径), Mup=上身矩阵)。"""
    ra, ph, cr = run_amt(f), phase(f), crouch(f)
    bob = 0.03 * ra * abs(np.sin(ph))
    bend = np.arccos(np.clip((0.88 - cr) / 0.88, -1, 1))                  # 下蹲多少 → 膝盖弯多少（大腿前、小腿后）
    Mroot = G.T((root_x(f), 0, 0)) @ G.R('Z', yaw(f))
    Mpel = Mroot @ G.T((0, 0, 0.95 + bob - cr))
    Mup = Mpel @ G.R('Y', lean(f))
    up = lambda p: G.xform(Mup, p)
    lo = lambda p: G.xform(Mpel, p)
    segs = [('l_torso', up((0, 0.065, 0)), up((0, 0.065, 0.40)), 0.10, 0.115),      # 躯干用左右两根并排的胶囊：宽 36 厘米、厚 23 厘米，背是平的
            ('r_torso', up((0, -0.065, 0)), up((0, -0.065, 0.40)), 0.10, 0.115),
            ('shoulders', up((0, 0.17, 0.40)), up((0, -0.17, 0.40)), 0.07, 0.07),
            ('neck', up((0.01, 0, 0.50)), up((0.02, 0, 0.60)), 0.05, 0.05)]
    for side, sg in (('l', 1.0), ('r', -1.0)):
        sw = np.sin(ph) * sg
        a = np.radians(5 - 45 * ra * sw)                                  # 手臂和同侧腿反着摆
        b = np.radians(15 + 70 * ra)                                      # 跑起来手肘弯
        sh = np.array((0.0, 0.215 * sg, 0.40))
        el = sh + G.norm((np.sin(a), 0.12 * sg, -np.cos(a))) * 0.28
        wr = el + G.norm((np.sin(a + b), 0.08 * sg, -np.cos(a + b))) * 0.26
        segs += [(side + '_uarm', up(sh), up(el), 0.05, 0.045), (side + '_farm', up(el), up(wr), 0.042, 0.036)]
        th = np.radians(40 * ra * sw + 14 * sg * cr / 0.2) + bend           # 刹车时左脚在前、右脚在后
        kn = np.radians(6 + ra * (25 + 40 * max(0.0, np.cos(ph + (0 if sg > 0 else np.pi))))) + 2 * bend
        hip = np.array((0.0, 0.10 * sg, -0.02))
        knee = hip + np.array((np.sin(th), 0.0, -np.cos(th))) * 0.44
        ank = knee + np.array((np.sin(th - kn), 0.0, -np.cos(th - kn))) * 0.44
        segs += [(side + '_thigh', lo(hip), lo(knee), 0.075, 0.06), (side + '_shin', lo(knee), lo(ank), 0.055, 0.045),
                 (side + '_foot', lo(ank), lo(ank + (0.16, 0, -0.03)), 0.045, 0.04)]
    return dict(segs=segs, head=(up((0.03, 0, 0.71)), 0.115), Mup=Mup)


def caps_cape(B):
    """披风碰撞用：除了脚以外所有段 + 头。个数、顺序每帧一样。这些胶囊也挡风（披风在它们的尾流里）。"""
    c = [(p0, p1, r0, r1) for n, p0, p1, r0, r1 in B['segs'] if not n.endswith('foot')]
    hc, hr = B['head']
    return c + [(hc, hc, hr, hr)]


def guard_cape(B):
    """披风专用的头部挡板（头半径 + 12 厘米）：只把布推开、不挡风，传给 Cloth.step 的 keepout。"""
    hc, hr = B['head']
    return [(hc, hc, hr + HEAD_GUARD)]


def caps_hair(B):
    """头发碰撞用：头、脖子、躯干、肩（不要头部挡板，不然头发被推离头皮）。"""
    c = [(p0, p1, r0, r1) for n, p0, p1, r0, r1 in B['segs'] if n in ('l_torso', 'r_torso', 'shoulders', 'neck')]
    hc, hr = B['head']
    return c + [(hc, hc, hr, hr)]


def collar(B, nu=NU, scale=1.0, drop=0.0, back=0.0):
    """领口：从左肩前面绕过后颈到右肩前面的一排点（上身坐标里的一段椭圆弧）。"""
    th = np.radians(np.linspace(COLLAR_DEG[0], COLLAR_DEG[1], nu))
    p = np.stack([0.13 * scale * np.cos(th) - back, 0.235 * scale * np.sin(th), np.full(nu, 0.47 - drop)], 1)
    return G.xform(B['Mup'], p)


def cape_rest(B, nu=NU, nv=NV):
    """披风静止形状：领口往下 1.05 米，越往下越宽（底边是领口的 1.5 倍宽），稍往后，底部自带三道半褶。"""
    neck = G.xform(B['Mup'], (0, 0, 0.47))
    down = G.norm(B['Mup'][:3, :3] @ np.array((-0.05, 0, -1.0)))
    return sim.drape(collar(B, nu), nv, 1.05, center=neck, down=down, flare=0.5, pleat=0.15, waves=3.5)


def hair_roots(B):
    """6 根头发的根部（后脑勺上半圈）和静止朝向（往后往下），都跟着上身转。"""
    hc, hr = B['head']
    R = B['Mup'][:3, :3]
    az = np.radians(np.linspace(125, 235, N_HAIR))
    el = np.radians(np.where(np.arange(N_HAIR) % 2 == 0, 30.0, 8.0))
    out = np.stack([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)], 1)
    roots = hc + (out * (hr - 0.01)) @ R.T
    dirs = G.norm(out * 0.45 + np.array((-0.5, 0.0, -0.75))) @ R.T
    return roots, dirs, np.broadcast_to(R[:, 1], (N_HAIR, 3))


def make_sims(cloth_kw=None, hair_kw=None):
    cl = sim.Cloth(cape_rest(body(0)), NU, NV, pins=np.arange(NU), **dict(CLOTH_KW, **(cloth_kw or {})))
    hair = sim.Chain(n=HAIR_PTS, length=HAIR_LEN, count=N_HAIR, **dict(HAIR_KW, **(hair_kw or {})))
    return cl, hair


def simulate(F=FRAMES, cloth_kw=None, hair_kw=None, wind_kw=None):
    """整段跑一遍物理。返回 (披风模拟, 每帧 (身体, 披风质点 (N,3), 头发 (6,8,3), 头发朝向提示))。
    cloth_kw / hair_kw / wind_kw 只给调参对比用，镜头本身不传。"""
    wind = sim.gusty_wind(**dict(WIND, **(wind_kw or {})))
    cl, hair = make_sims(cloth_kw, hair_kw)
    B0 = body(0)
    cl.settle(collar(B0), caps_cape(B0), wind, frames=36, keepout=guard_cape(B0))
    r0, d0, _ = hair_roots(B0)
    hair.settle(r0, d0, caps_hair(B0), wind, frames=24)
    out = []
    for f in range(F):
        B = body(f)
        X = cl.step(1 / FPS, collar(B), caps_cape(B), wind, keepout=guard_cape(B))
        r, d, sd = hair_roots(B)
        H = hair.step(1 / FPS, r, d, caps_hair(B), wind)
        out.append((B, X, H, sd))
    return cl, out


def camera_x(F=FRAMES):
    """侧面跟拍：相机 x 每帧往角色追 30%，冲刺时会落后一点，看得出快；急停时带一点过冲感。"""
    xs, xc = [], root_x(0)
    for f in range(F):
        xc += (root_x(f) + 0.2 - xc) * 0.3
        xs.append(xc)
    return xs


def camera(f, xs=None):
    xc = (xs or camera_x())[f]
    return G.look_at((xc, -4.3, 2.3), (xc, 0, 0.9)), 30


# ---------------------------------------------------------------- 镜头

def build(ctx):
    F = FRAMES
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=F)
    ids.apply_base(pk)
    ids.register(pk, STYLES)
    cl, frames = simulate(F)
    pk.add('floor', G.plane(80, 80), id=ids.FLOOR)
    B0 = frames[0][0]
    for n, p0, p1, r0, r1 in B0['segs']:
        pk.add('body.' + n, G.capsule(float(np.linalg.norm(p1 - p0)), r0, r1, seg=16), id=ID_BODY)
    pk.add('body.head', G.sphere(B0['head'][1], 20, 12), id=ID_BODY)
    pk.add('cape', cl.template(sub=2), id=ID_CAPE, dyn=True)
    sm = sim.StrandMesh(HAIR_PTS, count=N_HAIR, kind='tube', radius=(0.024, 0.005), seg=6)
    pk.add('hair', sm.template(), id=ID_HAIR, dyn=True)
    pk.sun('key')
    cxs = camera_x(F)
    for f, (B, X, H, sd) in enumerate(frames):
        pk.xf(f, 'floor', np.eye(4))
        for n, p0, p1, r0, r1 in B['segs']:
            pk.xf(f, 'body.' + n, G.frame(p0, p1 - p0))
        pk.xf(f, 'body.head', G.T(B['head'][0]))
        pk.dyn(f, 'cape', cl.render(2, X))
        pk.dyn(f, 'hair', sm.verts(H, side=sd))
        pk.sun_at(f, 'key', G.norm((-0.35, -0.75, 0.55)), 1.0)
        M, lens = camera(f, cxs)
        pk.cam(f, M, lens)
    return pk


def draw(ctx, f, P, cv):
    comp.floor_grid(cv, floor_id=ids.FLOOR)
    return dict(grain=0.03)
