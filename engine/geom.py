"""几何内核：纯 numpy 造三角网格和变换。Blender 只负责把这些三角形渲成四样数据。

约定
- 世界坐标：Z 朝上，单位米。
- 网格 = dict(v=(N,3) float32, f=(M,3) int32, smooth=bool)。
- 矩阵 = 4x4 float64，列向量约定（M @ [x,y,z,1]）。
- 本文件不 import bpy，Blender 自带的 Python 和项目 .venv 都能用。
"""
import numpy as np

# ---------------------------------------------------------------- 变换

def V(*a):
    return np.array(a if len(a) != 1 else a[0], dtype=np.float64)


def norm(v, eps=1e-9):
    v = np.asarray(v, dtype=np.float64)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, eps)


def T(p):
    m = np.eye(4)
    m[:3, 3] = p
    return m


def S(s):
    m = np.eye(4)
    s = np.broadcast_to(np.asarray(s, dtype=np.float64), (3,))
    m[0, 0], m[1, 1], m[2, 2] = s
    return m


def R(axis, deg):
    """绕 X / Y / Z 轴转 deg 度。"""
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    m = np.eye(4)
    if axis in ('X', 'x'):
        m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    elif axis in ('Y', 'y'):
        m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    else:
        m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c
    return m


def R_axis(axis, deg):
    """绕任意轴转。"""
    x, y, z = norm(axis)
    a = np.radians(deg)
    c, s, C = np.cos(a), np.sin(a), 1 - np.cos(a)
    m = np.eye(4)
    m[:3, :3] = [[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                 [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                 [z * x * C - y * s, z * y * C + x * s, c + z * z * C]]
    return m


def euler(rx=0.0, ry=0.0, rz=0.0):
    """先 X 再 Y 再 Z（世界轴顺序），度。"""
    return R('Z', rz) @ R('Y', ry) @ R('X', rx)


def frame(origin, z_axis, x_hint=(1, 0, 0)):
    """造一个局部坐标系：原点 origin，局部 +Z 指向 z_axis，局部 +X 尽量贴近 x_hint。"""
    z = norm(z_axis)
    x = np.asarray(x_hint, dtype=np.float64)
    x = x - z * np.dot(x, z)
    if np.linalg.norm(x) < 1e-6:
        x = np.array([0, 1, 0.0]) - z * z[1]
        if np.linalg.norm(x) < 1e-6:
            x = np.array([1, 0, 0.0])
    x = norm(x)
    y = np.cross(z, x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, origin
    return m


def look_at(eye, target, up=(0, 0, 1), roll=0.0):
    """相机矩阵（Blender 相机看向局部 -Z，局部 +Y 是上）。"""
    eye = np.asarray(eye, dtype=np.float64)
    f = norm(np.asarray(target, dtype=np.float64) - eye)
    r = np.cross(f, up)
    if np.linalg.norm(r) < 1e-6:
        r = np.array([1, 0, 0.0])
    r = norm(r)
    u = np.cross(r, f)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = r, u, -f, eye
    if roll:
        m = m @ R('Z', roll)
    return m


def xform(m, p):
    p = np.asarray(p, dtype=np.float64)
    return p @ m[:3, :3].T + m[:3, 3]


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ease_out(t, p=3.0):
    t = np.clip(t, 0.0, 1.0)
    return 1 - (1 - t) ** p


def ease_in(t, p=3.0):
    t = np.clip(t, 0.0, 1.0)
    return t ** p


# ---------------------------------------------------------------- 网格

def mesh(v, f, smooth=True):
    return dict(v=np.asarray(v, dtype=np.float32).reshape(-1, 3),
                f=np.asarray(f, dtype=np.int32).reshape(-1, 3), smooth=bool(smooth))


def merge(*meshes, smooth=None):
    vs, fs, off = [], [], 0
    for m in meshes:
        vs.append(m['v'])
        fs.append(m['f'] + off)
        off += len(m['v'])
    sm = meshes[0]['smooth'] if smooth is None else smooth
    return mesh(np.concatenate(vs), np.concatenate(fs), sm)


def moved(m, mat):
    return dict(v=xform(mat, m['v']).astype(np.float32), f=m['f'].copy(), smooth=m['smooth'])


def _rings_to_mesh(rings, cap_start=True, cap_end=True):
    """rings: (K, S, 3) 一圈圈顶点，相邻两圈缝成侧面，两头各加一个扇形盖。"""
    K, Sg, _ = rings.shape
    v = rings.reshape(-1, 3)
    f = []
    for k in range(K - 1):
        for s in range(Sg):
            a, b = k * Sg + s, k * Sg + (s + 1) % Sg
            c, d = a + Sg, b + Sg
            f += [(a, b, d), (a, d, c)]
    v = list(v)
    if cap_start:
        ci = len(v)
        v.append(rings[0].mean(axis=0))
        f += [(ci, (s + 1) % Sg, s) for s in range(Sg)]
    if cap_end:
        ci = len(v)
        v.append(rings[-1].mean(axis=0))
        base = (K - 1) * Sg
        f += [(ci, base + s, base + (s + 1) % Sg) for s in range(Sg)]
    return np.array(v), np.array(f)


def lathe(profile, seg=20, smooth=True):
    """旋转体：profile = [(半径, z), ...] 自下而上，绕 Z 轴转一圈。半径为 0 的端点自动收成尖。"""
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    rings = np.array([[(r * np.cos(a), r * np.sin(a), z) for a in ang] for r, z in profile])
    v, f = _rings_to_mesh(rings, cap_start=True, cap_end=True)
    return mesh(v, f, smooth)


def capsule(length, r0, r1=None, seg=14, cap=4):
    """沿局部 +Z 的胶囊：从原点到 (0,0,length)，起点半径 r0、终点半径 r1（可以一头粗一头细）。"""
    r1 = r0 if r1 is None else r1
    prof = []
    for i in range(cap, 0, -1):          # 下半球
        a = np.pi / 2 * i / cap
        prof.append((r0 * np.cos(a), -r0 * np.sin(a)))
    prof.append((r0, 0.0))
    prof.append((r1, length))
    for i in range(1, cap + 1):          # 上半球
        a = np.pi / 2 * i / cap
        prof.append((r1 * np.cos(a), length + r1 * np.sin(a)))
    return lathe(prof, seg, True)


def sphere(r=1.0, seg=20, rings=10):
    prof = [(r * np.sin(np.pi * i / rings), -r * np.cos(np.pi * i / rings)) for i in range(rings + 1)]
    return lathe(prof, seg, True)


def cone(r, h, seg=16, smooth=False):
    return lathe([(r, 0.0), (0.0, h)], seg, smooth)


def cylinder(r, h, seg=16, smooth=True):
    return lathe([(r, 0.0), (r, h)], seg, smooth)


def box(sx, sy, sz, center=(0, 0, 0)):
    """硬边盒子（每个面独立顶点，渲出来是平面着色）。尺寸是全长。"""
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    c = np.array([[-hx, -hy, -hz], [hx, -hy, -hz], [hx, hy, -hz], [-hx, hy, -hz],
                  [-hx, -hy, hz], [hx, -hy, hz], [hx, hy, hz], [-hx, hy, hz]]) + np.asarray(center)
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    v, f = [], []
    for q in quads:
        b = len(v)
        v += [c[i] for i in q]
        f += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
    return mesh(v, f, False)


def prism(poly_xy, z0, z1, smooth=False):
    """把一个 XY 平面上的凸多边形沿 Z 拉成柱体（硬边）。"""
    poly = np.asarray(poly_xy, dtype=np.float64)
    n = len(poly)
    v, f = [], []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        base = len(v)
        v += [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)]
        f += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
    for z, flip in ((z0, True), (z1, False)):
        base = len(v)
        v += [(p[0], p[1], z) for p in poly]
        for i in range(1, n - 1):
            f.append((base, base + i + 1, base + i) if flip else (base, base + i, base + i + 1))
    return mesh(v, f, smooth)


def tube(points, radii, seg=8, smooth=True):
    """沿折线的管子（头发、触手、链条、刀光骨架）。radii 可以是标量或逐点半径，0 即收尖。"""
    P = np.asarray(points, dtype=np.float64)
    n = len(P)
    rad = np.broadcast_to(np.asarray(radii, dtype=np.float64), (n,))
    tang = np.gradient(P, axis=0)
    tang = norm(tang)
    up = np.array([0, 0, 1.0])
    if abs(tang[0] @ up) > 0.95:
        up = np.array([1.0, 0, 0])
    x = norm(np.cross(up, tang[0]))
    rings = []
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    for i in range(n):
        t = tang[i]
        x = x - t * (x @ t)
        x = norm(x) if np.linalg.norm(x) > 1e-6 else norm(np.cross(t, [0.3, 0.7, 0.1]))
        y = np.cross(t, x)
        rings.append([P[i] + rad[i] * (np.cos(a) * x + np.sin(a) * y) for a in ang])
    v, f = _rings_to_mesh(np.array(rings), True, True)
    return mesh(v, f, smooth)


def ribbon(points, widths, side=(0, 0, 1)):
    """沿折线的扁带（披带、刀光、拖尾）。side 是带子横向展开的方向提示。"""
    P = np.asarray(points, dtype=np.float64)
    n = len(P)
    w = np.broadcast_to(np.asarray(widths, dtype=np.float64), (n,))
    tang = norm(np.gradient(P, axis=0))
    sd = np.asarray(side, dtype=np.float64)
    across = np.cross(tang, np.cross(sd, tang))
    across = norm(across)
    a = P + across * w[:, None] / 2
    b = P - across * w[:, None] / 2
    v = np.concatenate([a, b])
    f = []
    for i in range(n - 1):
        f += [(i, i + 1, n + i + 1), (i, n + i + 1, n + i)]
    return mesh(v, f, True)


def grid_faces(nu, nv):
    """nu x nv 个顶点的布料网格拓扑（顶点编号 = iv * nu + iu）。"""
    f = []
    for j in range(nv - 1):
        for i in range(nu - 1):
            a = j * nu + i
            b, c, d = a + 1, a + nu, a + nu + 1
            f += [(a, b, d), (a, d, c)] if (i + j) % 2 == 0 else [(a, b, c), (b, d, c)]
    return np.array(f, dtype=np.int32)


def plane(sx, sy, z=0.0):
    hx, hy = sx / 2, sy / 2
    return mesh([(-hx, -hy, z), (hx, -hy, z), (hx, hy, z), (-hx, hy, z)], [(0, 1, 2), (0, 2, 3)], False)


def icosphere_lumpy(r, seed=0, amp=0.18, seg=14, rings=8):
    """疙瘩球：给烟团、石块、怪物躯干用的不规则球。"""
    m = sphere(r, seg, rings)
    rng = np.random.default_rng(seed)
    d = norm(m['v'])
    k = rng.normal(size=(4, 3))
    ph = rng.uniform(0, 6.28, 4)
    bump = sum(np.sin(d @ k[i] * 2.2 + ph[i]) for i in range(4)) / 4
    m['v'] = (m['v'] * (1 + amp * bump[:, None])).astype(np.float32)
    return m


# ---------------------------------------------------------------- 相机投影（合成阶段把三维点落到像素上用）

def project(cam_mat, lens, res, pts, sensor=36.0):
    """世界点 → 像素坐标和深度。返回 (xy (N,2) 像素, depth (N,) 沿视轴的距离，<=0 表示在相机背后)。
    约定和 Blender 一致：横向传感器 36 毫米，按宽度适配。"""
    W, H = res
    inv = np.linalg.inv(cam_mat)
    p = xform(inv, np.asarray(pts, dtype=np.float64).reshape(-1, 3))
    depth = -p[:, 2]
    d = np.where(np.abs(depth) < 1e-9, 1e-9, depth)
    fpx = lens / sensor * W
    x = W / 2 + fpx * p[:, 0] / d
    y = H / 2 - fpx * p[:, 1] / d
    return np.stack([x, y], axis=1), depth
