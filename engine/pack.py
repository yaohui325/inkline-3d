"""场景包：把一个镜头要渲的东西（网格、每帧的位置、相机、灯）攒起来，存成 bl_render.py 认的格式。

用法
  pk = Pack(res=(1920, 1080), fps=24, frames=48)
  pk.style(3, name='大衣', fill='black')                 # 登记这个编号怎么上墨（见 ink.py 的 STYLE_DEFAULT）
  pk.add('hero.torso', geom.capsule(0.5, 0.16), id=3)    # 加一个刚体，之后逐帧 pk.xf(f, 'hero.torso', M)
  pk.add('hero.cloak', mesh, id=5, dyn=True)             # 变形体，逐帧 pk.dyn(f, 'hero.cloak', verts_world)
  pk.add('fx.ball0', geom.sphere(1), id=0, glow=True)    # 发光体：只进光层，不进上墨；逐帧 pk.glow(f, name, rgb, strength)
  pk.sun('key'); pk.point('rim')                         # 灯要先登记，再逐帧 pk.sun_at / pk.point_at
  pk.cam(f, geom.look_at(eye, target), lens=35)
  pk.save(dir)
没调过 xf / dyn 的帧，该物体在那一帧不可见。
"""
import json, os
import numpy as np


class Pack:
    def __init__(self, res=(1920, 1080), fps=24, frames=1):
        self.res, self.fps, self.F = tuple(res), fps, int(frames)
        self.meshes, self.objects, self.lights, self.styles = {}, [], [], {}
        self._idx, self._lidx = {}, {}
        self._xf, self._vis, self._col, self._dyn = {}, {}, {}, {}
        self._cam = np.tile(np.eye(4), (self.F, 1, 1))
        self._lens = np.full(self.F, 35.0)
        self._ldir, self._lpos, self._le = {}, {}, {}
        self.extra = {}          # 给合成阶段用的附带数据（三维锚点、事件等），存进 meta.json

    # ---- 登记
    def style(self, id, **kw):
        self.styles[int(id)] = kw

    def add(self, name, mesh, id=0, glow=False, shadow=True, dyn=False, mesh_key=None):
        """mesh_key 相同的物体共用一份网格数据（烟团、火花这类成批的东西）。"""
        assert name not in self._idx, 'duplicate object ' + name
        key = mesh_key or name
        if key not in self.meshes:
            self.meshes[key] = mesh
        self._idx[name] = len(self.objects)
        self.objects.append(dict(name=name, mesh=key, id=int(id), glow=bool(glow), shadow=bool(shadow), dyn=bool(dyn)))
        self._xf[name] = np.tile(np.eye(4), (self.F, 1, 1))
        self._vis[name] = np.zeros(self.F, dtype=bool)
        self._col[name] = np.zeros((self.F, 4))
        if dyn:
            self._dyn[name] = np.zeros((self.F, len(mesh['v']), 3), dtype=np.float32)
        return name

    def has(self, name):
        return name in self._idx

    def sun(self, name):
        self._lidx[name] = len(self.lights)
        self.lights.append(dict(name=name, type='sun'))
        self._ldir[name] = np.tile(np.array([0, 0, 1.0]), (self.F, 1))
        self._lpos[name] = np.zeros((self.F, 3))
        self._le[name] = np.zeros(self.F)

    def point(self, name):
        self._lidx[name] = len(self.lights)
        self.lights.append(dict(name=name, type='point'))
        self._ldir[name] = np.tile(np.array([0, 0, 1.0]), (self.F, 1))
        self._lpos[name] = np.zeros((self.F, 3))
        self._le[name] = np.zeros(self.F)

    # ---- 逐帧
    def xf(self, f, name, M):
        self._xf[name][f] = M
        self._vis[name][f] = True

    def hide(self, f, name):
        self._vis[name][f] = False

    def dyn(self, f, name, verts):
        self._dyn[name][f] = verts
        self._vis[name][f] = True

    def glow(self, f, name, rgb, strength=1.0):
        self._col[name][f] = (rgb[0], rgb[1], rgb[2], strength)

    def cam(self, f, M, lens=35.0):
        self._cam[f] = M
        self._lens[f] = lens

    def sun_at(self, f, name, direction, energy=1.0):
        """direction：从物体指向太阳的方向。energy=1 时白色面正对太阳受光 1。"""
        self._ldir[name][f] = direction
        self._le[name][f] = energy

    def point_at(self, f, name, pos, energy=1.0):
        """energy=1：距离 1 米正对时受光 1，按距离平方衰减。"""
        self._lpos[name][f] = pos
        self._le[name][f] = energy

    # ---- 存
    def save(self, d):
        os.makedirs(d, exist_ok=True)
        st = {}
        for k, m in self.meshes.items():
            st[k + '__v'] = np.asarray(m['v'], dtype=np.float32)
            st[k + '__f'] = np.asarray(m['f'], dtype=np.int32)
            st[k + '__smooth'] = np.array(bool(m.get('smooth', True)))
        np.savez_compressed(os.path.join(d, 'static.npz'), **st)
        names = [o['name'] for o in self.objects]
        N = len(names)
        fr = dict(
            xf=np.stack([self._xf[n] for n in names], axis=1) if N else np.zeros((self.F, 0, 4, 4)),
            vis=np.stack([self._vis[n] for n in names], axis=1) if N else np.zeros((self.F, 0), bool),
            col=np.stack([self._col[n] for n in names], axis=1) if N else np.zeros((self.F, 0, 4)),
            cam=self._cam, lens=self._lens,
        )
        ln = [l['name'] for l in self.lights]
        L = len(ln)
        fr['light_dir'] = np.stack([self._ldir[n] for n in ln], axis=1) if L else np.zeros((self.F, 0, 3))
        fr['light_pos'] = np.stack([self._lpos[n] for n in ln], axis=1) if L else np.zeros((self.F, 0, 3))
        fr['light_e'] = np.stack([self._le[n] for n in ln], axis=1) if L else np.zeros((self.F, 0))
        for n, a in self._dyn.items():
            fr['dyn__' + n] = a
        np.savez_compressed(os.path.join(d, 'frames.npz'), **fr)
        meta = dict(res=list(self.res), fps=self.fps, frames=self.F, objects=self.objects, lights=self.lights,
                    styles={str(k): v for k, v in self.styles.items()}, extra=self.extra)
        json.dump(meta, open(os.path.join(d, 'meta.json'), 'w'), ensure_ascii=False, indent=1)
        return d
