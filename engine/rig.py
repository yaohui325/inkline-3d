"""人形骨架：一个姿势只写几行数字，膝盖手肘靠反推；两个姿势之间每一帧都重新反推一遍。

照参考片：「全靠代码里的这七行数字——它们只定义骨盆的位置和朝向、躯干的扭转角度，以及手、脚和武器的目标位置。
膝盖和手肘弯多少，代码里没有写，程序根据手脚的落点把它们反推出来。」

坐标：角色局部 +X 正前、+Y 左、+Z 上，脚底在 z=0，单位米。角度全用度。

一个姿势（P(...) 造出来的 dict），没写的项用默认站姿：
  hips   = dict(loc=(x, y, z), rot=(rx, ry, rz))   骨盆中心的位置和朝向。ry>0 向前俯身，rz>0 向左转，rx>0 向右歪
  spine  = (rx, ry, rz)        腰相对骨盆再转多少
  chest  = (rx, ry, rz)        胸相对腰再转多少（扭转主要写这里）
  head   = (rx, ry, rz)        头相对胸；或 look=(x, y, z) 让脸朝向角色空间里的一个点
  l_foot / r_foot = dict(at=(x, y, z) 脚踝位置, yaw=脚尖朝向（绕 Z，0 = 正前）, pitch=脚尖下压角度, knee=(x, y, z) 膝盖大致朝哪边顶)
  l_hand / r_hand = dict(at=(x, y, z) 手腕位置, elbow=(x, y, z) 手肘大致朝哪边顶)
  weapon = dict(hand='r', aim=(x, y, z) 武器指向, roll=绕自身转多少, grip=握点离武器根部多远（米）, two=另一只手握在离根部多远处（米，不写就是单手）)

用法
  sk = Skeleton(height=1.75)
  tr = Track()
  tr.key(0, P(hips=dict(loc=(0, 0, .9))))                    # 第 0 帧的姿势
  tr.key(8, P(...), ease='out')                               # 到第 8 帧变成这个姿势；ease: lin / in / out / io / snap / over
  tr.root(0, pos=(0, 0, 0), yaw=0); tr.root(12, pos=(6, 0, 0), yaw=0, ease='out')   # 角色整体在世界里怎么走
  sol = sk.solve(tr.pose(f), tr.root_at(f))                   # sol['M'][段名] 是 4x4 世界矩阵，sol['J'][关节名] 是世界坐标
  sk.capsules(sol)                                            # 给布料碰撞用的胶囊列表 [(p0, p1, r), ...]

每段骨头的矩阵：原点在靠近身体的那个关节，局部 +Z 沿骨头指向远端。
  躯干和头（pelvis / spine / chest / neck / head）：局部 +X 是身体正前，+Y 是左。
  腿（thigh / shin）：局部 +X 是膝盖顶出去的方向；脚（foot）：原点在脚踝，局部 +X 指向脚尖、+Z 朝上。
  手臂（upper_arm / forearm / hand）：局部 +X 背对手肘顶出去的方向（即手肘内侧那面）。
  武器（weapon）：原点在武器根部，局部 +Z 沿武器指向尖端。
"""
import copy
import numpy as np
import geom as G

SIDES = ('l', 'r')
SEGMENTS = ['pelvis', 'spine', 'chest', 'neck', 'head',
            'l_upper_arm', 'l_forearm', 'l_hand', 'r_upper_arm', 'r_forearm', 'r_hand',
            'l_thigh', 'l_shin', 'l_foot', 'r_thigh', 'r_shin', 'r_foot', 'weapon']


def _v(x):
    return np.asarray(x, dtype=np.float64)


def two_bone(a, c, l1, l2, pole):
    """两段骨头的反推：根关节 a、目标 c、两段长度、中间关节大致朝 pole 方向顶。返回 (中间关节, 实际到达的末端)。"""
    a, c = _v(a), _v(c)
    d = c - a
    dist = float(np.linalg.norm(d))
    if dist < 1e-6:
        d, dist = np.array([0, 0, -1.0]), 1e-6
    dirn = d / dist
    dd = float(np.clip(dist, abs(l1 - l2) + 1e-4, l1 + l2 - 1e-4))
    end = a + dirn * dd
    cos_a = (l1 * l1 + dd * dd - l2 * l2) / (2 * l1 * dd)
    cos_a = float(np.clip(cos_a, -1, 1))
    sin_a = np.sqrt(max(0.0, 1 - cos_a * cos_a))
    p = _v(pole)
    p = p - dirn * (p @ dirn)
    n = np.linalg.norm(p)
    if n < 1e-6:
        p = np.cross(dirn, [0, 1, 0.0])
        n = np.linalg.norm(p)
        if n < 1e-6:
            p, n = np.array([1.0, 0, 0]), 1.0
    p = p / n
    mid = a + dirn * (l1 * cos_a) + p * (l1 * sin_a)
    return mid, end


DEFAULT = dict(
    hips=dict(loc=(0.0, 0.0, 0.93), rot=(0.0, 0.0, 0.0)),
    spine=(0.0, 0.0, 0.0), chest=(0.0, 0.0, 0.0), head=(0.0, 0.0, 0.0), look=None,
    l_foot=dict(at=(0.0, 0.11, 0.08), yaw=8.0, pitch=0.0, knee=(1.0, 0.15, 0.0)),
    r_foot=dict(at=(0.0, -0.11, 0.08), yaw=-8.0, pitch=0.0, knee=(1.0, -0.15, 0.0)),
    l_hand=dict(at=(0.02, 0.30, 0.86), elbow=(-0.6, 0.5, -0.2)),
    r_hand=dict(at=(0.02, -0.30, 0.86), elbow=(-0.6, -0.5, -0.2)),
    weapon=None,
)


def P(base=None, **ch):
    """造一个姿势。base 给另一个姿势就在它上面改；dict 类型的项只写要改的键。"""
    p = copy.deepcopy(base if base is not None else DEFAULT)
    for k, v in ch.items():
        if k not in DEFAULT:
            raise KeyError('姿势里没有这一项：' + k)
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k] = dict(p[k])
            p[k].update(v)
        else:
            p[k] = v
    return p


def mirror(pose):
    """左右镜像一个姿势。"""
    def my(v):
        return (v[0], -v[1], v[2])
    q = copy.deepcopy(pose)
    q['hips'] = dict(loc=my(pose['hips']['loc']), rot=(-pose['hips']['rot'][0], pose['hips']['rot'][1], -pose['hips']['rot'][2]))
    for k in ('spine', 'chest', 'head'):
        q[k] = (-pose[k][0], pose[k][1], -pose[k][2])
    if pose.get('look') is not None:
        q['look'] = my(pose['look'])
    for a, b in (('l', 'r'), ('r', 'l')):
        f = pose[a + '_foot']
        q[b + '_foot'] = dict(at=my(f['at']), yaw=-f['yaw'], pitch=f['pitch'], knee=my(f['knee']))
        h = pose[a + '_hand']
        q[b + '_hand'] = dict(at=my(h['at']), elbow=my(h['elbow']))
    if pose.get('weapon'):
        w = dict(pose['weapon'])
        w['hand'] = 'l' if w.get('hand', 'r') == 'r' else 'r'
        w['aim'] = my(w['aim'])
        w['roll'] = -w.get('roll', 0.0)
        q['weapon'] = w
    return q


def _mix(a, b, t):
    if a is None or b is None:
        return copy.deepcopy(b if t >= 0.5 else a)
    if isinstance(a, dict):
        out = {}
        for k in set(a) | set(b):
            if k in a and k in b:
                out[k] = _mix(a[k], b[k], t)
            else:
                out[k] = copy.deepcopy(b.get(k, a.get(k)))
        return out
    if isinstance(a, str):
        return b if t >= 0.5 else a
    return tuple(np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t) if np.ndim(a) else float(a) * (1 - t) + float(b) * t


def mix(a, b, t):
    """两个姿势按 t（0..1）混合：混的是那几行数字，关节之后重新反推。"""
    return _mix(a, b, float(t))


EASE = {
    'lin': lambda t: t,
    'in': lambda t: t ** 2.4,
    'out': lambda t: 1 - (1 - t) ** 2.4,
    'io': lambda t: t * t * (3 - 2 * t),
    'snap': lambda t: 0.0 if t < 0.6 else 1 - (1 - (t - 0.6) / 0.4) ** 3,                      # 先定住，最后一截猛地到位
    'over': lambda t: 1 + 0.16 * np.exp(-5.5 * t) * np.sin(-3.6 * np.pi * t) if t >= 1 else  # 冲过头再弹回
            1 - np.exp(-5.5 * t) * np.cos(2.2 * np.pi * t),
    'hold': lambda t: 0.0 if t < 1 else 1.0,
}


class Track:
    """一个角色的动作：姿势关键帧 + 整体位移关键帧。"""

    def __init__(self):
        self.keys = []      # (frame, pose, ease)
        self.roots = []     # (frame, pos, (yaw, pitch, roll), ease)

    def key(self, frame, pose, ease='io'):
        self.keys.append((float(frame), pose, ease))
        self.keys.sort(key=lambda k: k[0])
        return self

    def root(self, frame, pos=(0, 0, 0), yaw=0.0, pitch=0.0, roll=0.0, ease='io'):
        self.roots.append((float(frame), _v(pos), _v((yaw, pitch, roll)), ease))
        self.roots.sort(key=lambda k: k[0])
        return self

    @staticmethod
    def _seg(keys, f):
        if f <= keys[0][0]:
            return keys[0], keys[0], 0.0
        if f >= keys[-1][0]:
            return keys[-1], keys[-1], 1.0
        for i in range(len(keys) - 1):
            if keys[i][0] <= f <= keys[i + 1][0]:
                span = keys[i + 1][0] - keys[i][0]
                return keys[i], keys[i + 1], (f - keys[i][0]) / max(span, 1e-9)
        return keys[-1], keys[-1], 1.0

    def pose(self, f):
        a, b, u = self._seg(self.keys, float(f))
        if a is b:
            return copy.deepcopy(a[1])
        return mix(a[1], b[1], float(EASE[b[2]](u)))

    def root_at(self, f):
        """这一帧角色整体在世界里的矩阵。"""
        if not self.roots:
            return np.eye(4)
        a, b, u = self._seg(self.roots, float(f))
        e = 0.0 if a is b else float(EASE[b[3]](u))
        pos = a[1] * (1 - e) + b[1] * e
        ang = a[2] * (1 - e) + b[2] * e
        return G.T(pos) @ G.R('Z', ang[0]) @ G.R('Y', ang[1]) @ G.R('X', ang[2])


class Skeleton:
    """比例按身高算。props 可覆盖任何一项（单位米）。"""

    def __init__(self, height=1.75, **props):
        H = float(height)
        self.H = H
        d = dict(
            pelvis_up=0.055 * H,        # 骨盆中心到腰
            spine=0.115 * H,            # 腰到胸底
            chest=0.150 * H,            # 胸底到脖根
            neck=0.050 * H, head=0.130 * H,
            shoulder_w=0.112 * H,       # 脖根到肩关节的横向距离
            shoulder_drop=0.022 * H,
            upper_arm=0.162 * H, forearm=0.150 * H, hand=0.055 * H,
            hip_w=0.052 * H, hip_drop=0.030 * H,
            thigh=0.250 * H, shin=0.250 * H, ankle=0.045 * H, foot=0.135 * H,
            weapon_len=1.5,
            # 碰撞胶囊半径
            r_torso=0.135, r_head=0.115, r_arm=0.05, r_leg=0.075,
        )
        d.update(props)
        self.d = d

    def solve(self, pose, root=None):
        d = self.d
        root = np.eye(4) if root is None else np.asarray(root, float)
        M, J = {}, {}
        hp = pose['hips']
        pel = root @ G.T(hp['loc']) @ G.euler(*hp['rot'])
        M['pelvis'] = pel
        sp = pel @ G.T((0, 0, d['pelvis_up'])) @ G.euler(*pose['spine'])
        M['spine'] = sp
        ch = sp @ G.T((0, 0, d['spine'])) @ G.euler(*pose['chest'])
        M['chest'] = ch
        nk = ch @ G.T((0, 0, d['chest']))
        if pose.get('look') is not None:
            head_base = G.xform(nk, (0, 0, d['neck']))
            tgt = G.xform(root, pose['look'])
            fwd = G.norm(tgt - head_base)
            up = nk[:3, 2]
            left = np.cross(up, fwd)
            if np.linalg.norm(left) < 1e-6:
                left = nk[:3, 1]
            left = G.norm(left)
            up2 = np.cross(fwd, left)
            hd = np.eye(4)
            hd[:3, 0], hd[:3, 1], hd[:3, 2], hd[:3, 3] = fwd, left, up2, head_base
            nkm = np.eye(4)
            mid_up = G.norm(up + up2)
            nkm[:3, :3] = G.frame((0, 0, 0), mid_up, nk[:3, 0])[:3, :3]
            nkm[:3, 3] = nk[:3, 3]
            M['neck'], M['head'] = nkm, hd
        else:
            hr = pose['head']
            nkm = nk @ G.euler(hr[0] * 0.4, hr[1] * 0.4, hr[2] * 0.4)
            M['neck'] = nkm
            M['head'] = nkm @ G.T((0, 0, d['neck'])) @ G.euler(hr[0] * 0.6, hr[1] * 0.6, hr[2] * 0.6)
        J['pelvis'], J['waist'], J['chest'], J['neck'] = pel[:3, 3], sp[:3, 3], ch[:3, 3], nk[:3, 3]
        J['head'] = M['head'][:3, 3]
        J['head_top'] = G.xform(M['head'], (0, 0, d['head']))
        J['head_center'] = G.xform(M['head'], (0, 0, d['head'] * 0.5))

        # 腿：髋 → 膝 → 踝
        for s, sy in (('l', 1.0), ('r', -1.0)):
            hip = G.xform(pel, (0, sy * d['hip_w'], -d['hip_drop']))
            ft = pose[s + '_foot']
            ankle_t = G.xform(root, ft['at'])
            pole = root[:3, :3] @ _v(ft['knee'])
            knee, ankle = two_bone(hip, ankle_t, d['thigh'], d['shin'], pole)
            kdir = G.norm(knee - (hip + ankle) / 2) if np.linalg.norm(knee - (hip + ankle) / 2) > 1e-5 else G.norm(pole)
            M[s + '_thigh'] = G.frame(hip, knee - hip, kdir)
            M[s + '_shin'] = G.frame(knee, ankle - knee, kdir)
            M[s + '_foot'] = root @ np.block([[np.eye(3), np.zeros((3, 1))], [np.zeros((1, 3)), np.ones((1, 1))]])
            fm = G.R('Z', ft.get('yaw', 0.0)) @ G.R('Y', ft.get('pitch', 0.0))
            fm = root @ fm
            fm[:3, 3] = ankle
            M[s + '_foot'] = fm
            J[s + '_hip'], J[s + '_knee'], J[s + '_ankle'] = hip, knee, ankle
            J[s + '_toe'] = G.xform(fm, (d['foot'] * 0.75, 0, -d['ankle'] * 0.6))

        # 武器先定（握它的手要对上去），再解手臂
        wp = pose.get('weapon')
        hand_t = {}
        for s in SIDES:
            hand_t[s] = G.xform(root, pose[s + '_hand']['at'])
        wm = None
        if wp:
            hs = wp.get('hand', 'r')
            aim = G.norm(root[:3, :3] @ _v(wp['aim']))
            grip = float(wp.get('grip', 0.12))
            base = hand_t[hs] - aim * grip
            wm = G.frame(base, aim, root[:3, :3] @ np.array([0, 0, 1.0])) @ G.R('Z', wp.get('roll', 0.0))
            if wp.get('two') is not None:
                other = 'l' if hs == 'r' else 'r'
                hand_t[other] = base + aim * float(wp['two'])
        for s, sy in (('l', 1.0), ('r', -1.0)):
            sh = G.xform(ch, (0, sy * d['shoulder_w'], d['chest'] - d['shoulder_drop']))
            pole = root[:3, :3] @ _v(pose[s + '_hand']['elbow'])
            elbow, wrist = two_bone(sh, hand_t[s], d['upper_arm'], d['forearm'], pole)
            edir = elbow - (sh + wrist) / 2
            xh = -G.norm(edir) if np.linalg.norm(edir) > 1e-5 else -G.norm(pole)
            M[s + '_upper_arm'] = G.frame(sh, elbow - sh, xh)
            M[s + '_forearm'] = G.frame(elbow, wrist - elbow, xh)
            M[s + '_hand'] = G.frame(wrist, wrist - elbow, xh)
            J[s + '_shoulder'], J[s + '_elbow'], J[s + '_wrist'] = sh, elbow, wrist
        if wp:
            hs = wp.get('hand', 'r')
            aim = wm[:3, 2]
            base = J[hs + '_wrist'] - aim * float(wp.get('grip', 0.12))     # 手够不到目标时武器跟着实际的手走
            wm = wm.copy()
            wm[:3, 3] = base
            M['weapon'] = wm
            J['weapon_base'] = base
            J['weapon_tip'] = base + aim * d['weapon_len']
        return dict(M=M, J=J, root=root)

    def capsules(self, sol):
        """给布料碰撞用：[(p0, p1, r), ...]。"""
        J, d = sol['J'], self.d
        c = [(J['pelvis'], J['chest'], d['r_torso']), (J['chest'], J['neck'], d['r_torso'] * 1.05),
             (J['head_center'], J['head_center'] + 1e-3, d['r_head'])]
        for s in SIDES:
            c += [(J[s + '_shoulder'], J[s + '_elbow'], d['r_arm']), (J[s + '_elbow'], J[s + '_wrist'], d['r_arm'] * 0.9),
                  (J[s + '_hip'], J[s + '_knee'], d['r_leg']), (J[s + '_knee'], J[s + '_ankle'], d['r_leg'] * 0.8)]
        return [(np.asarray(a, float), np.asarray(b, float), float(r)) for a, b, r in c]
