"""镜头运行器。所有命令都在项目的 .venv 里跑：

  ./ink still S03 12            # 只出第 12 帧，看一眼（开发时最常用）→ work/stills/S03_0012.png
  ./ink sheet S03 --n 8         # 均匀抽 8 帧拼一张总览图 → work/sheets/S03.jpg
  ./ink shot S03                # 整个镜头全部帧 → work/frames/S03/f_0000.png …
  ./ink film                    # 按 shots/__init__.py 里 ORDER 的顺序全片出 mp4 → work/film.mp4
  常用开关：--half 半尺寸（960x540，快四倍，开发用） / --spp 8 / --cpu / --keep 留着中间数据 / --workers 3

一个镜头 = shots/<名字小写>.py，里面要有：
  FRAMES = 48                               # 这个镜头多少帧（24 帧每秒）
  def build(ctx) -> Pack                    # 搭场景、摆每一帧（见 pack.py）；ctx.res / ctx.fps / ctx.name
  def draw(ctx, f, P, cv) -> dict | None    # 可选：这一帧的二维特效和界面字画到 cv（见 comp.Canvas）；
                                            # 返回值可带合成参数 {flash, invert, glow, tint, vignette, grain} 和上墨参数 {'ink': {...}}
  build 里要传给 draw 的东西（比如每帧刀尖位置）放进 pk.extra（要能存成 JSON）。draw 里用 ctx.extra 取，ctx.fr 是 frames.npz。
"""
import sys, os, json, time, subprocess, importlib, shutil, argparse
import numpy as np

from paths import ENGINE, PROJECT, WORK, blender_bin, load_plan

HERE = str(ENGINE)
ROOT = str(PROJECT)                    # 兼容借用 run.ROOT 的工程
sys.path.insert(0, str(PROJECT))
FULL = (1920, 1080)


class Ctx:
    pass


def load_shot(name):
    return importlib.import_module('shots.' + name.lower())


def make_ctx(name, res):
    c = Ctx()
    c.name, c.res, c.fps = name, res, 24
    c.extra, c.fr = {}, None
    return c


def bake(name, res):
    mod = load_shot(name)
    ctx = make_ctx(name, res)
    t = time.time()
    pk = mod.build(ctx)
    d = os.path.join(WORK, 'bake', name)
    pk.save(d)
    print('[bake] %s  %d 帧  %d 个物体  %.1fs' % (name, pk.F, len(pk.objects), time.time() - t))
    return d


def passes(name, frames, res, spp=8, cpu=False):
    bd = os.path.join(WORK, 'bake', name)
    pd = os.path.join(WORK, 'passes', name + ('' if res == FULL else '_%d' % res[1]))
    os.makedirs(pd, exist_ok=True)
    spec = ','.join(str(f) for f in frames)
    try:
        executable = blender_bin()
    except RuntimeError as ex:
        raise SystemExit(str(ex)) from None
    cmd = ([shutil.which('nice'), '-n', '10'] if shutil.which('nice') else []) + [executable, '-b', '-noaudio', '--factory-startup', '-P', os.path.join(HERE, 'bl_render.py'), '--',
           bd, pd, spec + ',', '--res', '%dx%d' % res, '--spp', str(spp)] + (['--cpu'] if cpu else [])
    t = time.time()
    # 12-02 加：全机同一时间只跑一个 Blender（几路并行写镜头时，只有这一步排队；烘焙、上墨合成照常并行）
    from contextlib import contextmanager
    @contextmanager
    def render_lock():
        with open(os.path.join(WORK, '.blender.lock'), 'a+b') as lk:
            if os.name == 'nt':
                import msvcrt
                lk.seek(0, os.SEEK_END)
                if lk.tell() == 0:
                    lk.write(b'0')
                    lk.flush()
                lk.seek(0)
                while True:
                    try:
                        msvcrt.locking(lk.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        time.sleep(0.1)
                try:
                    yield
                finally:
                    lk.seek(0)
                    msvcrt.locking(lk.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lk, fcntl.LOCK_EX)
                yield
    with render_lock():
        waited = time.time() - t
        r = subprocess.run(cmd, capture_output=True, text=True)
    if waited > 1:
        print('[passes] 排队等 Blender %.0fs' % waited)
    if r.returncode != 0 or 'DONE' not in r.stdout:
        print(r.stdout[-2500:])
        print(r.stderr[-2500:])
        raise SystemExit('[passes] Blender 渲染失败：' + name)
    dev = [l for l in r.stdout.splitlines() if l.startswith('DEVICE')]
    print('[passes] %s  %d 帧  %.1fs  %s' % (name, len(frames), time.time() - t, dev[0] if dev else ''))
    return pd


def _comp_one(args):
    name, f, res, pd, out = args
    import cv2
    import ink, comp
    mod = load_shot(name)
    bd = os.path.join(WORK, 'bake', name)
    meta = json.load(open(os.path.join(bd, 'meta.json')))
    fr = np.load(os.path.join(bd, 'frames.npz'))
    P = dict(np.load(os.path.join(pd, 'p_%04d.npz' % f)))
    ctx = make_ctx(name, res)
    ctx.extra, ctx.fr, ctx.meta = meta.get('extra', {}), fr, meta
    cvs = comp.Canvas(P, fr['cam'][f], float(fr['lens'][f]))
    cfg = None
    if hasattr(mod, 'draw'):
        cfg = mod.draw(ctx, f, P, cvs)
    cfg = dict(cfg or {})
    try:                                             # 默认把排线钉在物体上（物体动、推拉镜头时排线跟着走）
        ink_cfg = dict(ink.scene_anchors(ctx, f, cvs) or {})
    except Exception as ex:
        print('[ink] scene_anchors 失败，退回不钉：', ex)
        ink_cfg = {}
    ink_cfg.update(getattr(mod, 'INK', {}) or {})
    ink_cfg.update(cfg.pop('ink', {}) or {})
    r = ink.ink_frame(P, meta['styles'], f, ink_cfg)
    cfg.setdefault('seed', f)
    img = comp.compose(r['rgb'], P, cvs, cfg)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cv2.imwrite(out, img)
    return out


def comp_frames(name, frames, res, pd, out_dir, workers=3, pattern='f_%04d.png'):
    jobs = [(name, f, res, pd, os.path.join(out_dir, pattern % f)) for f in frames]
    t = time.time()
    if workers <= 1 or len(jobs) <= 2:
        outs = [_comp_one(j) for j in jobs]
    else:
        import multiprocessing as mp
        with mp.get_context('spawn').Pool(workers) as pool:
            outs = pool.map(_comp_one, jobs, chunksize=2)
    print('[comp] %s  %d 帧  %.1fs' % (name, len(frames), time.time() - t))
    return outs


def frames_of(name):
    """SEG/OFF 镜头按工程 shots/plan.py 换算成片帧；兼容 min_plan。"""
    mod = load_shot(name)
    F = int(mod.FRAMES)
    if getattr(mod, 'SEG', None) is not None and getattr(mod, 'OFF', None) is not None:
        plan = load_plan()
        if plan is not None:
            g0 = plan.START[str(mod.SEG).upper()] + int(mod.OFF)
            return plan.out_first(g0 + F) - plan.out_first(g0)
    return F


def do_frames(name, frames, res, out_dir, a, pattern='f_%04d.png'):
    bake(name, res)
    pd = passes(name, frames, res, a.spp, a.cpu)
    outs = comp_frames(name, frames, res, pd, out_dir, a.workers, pattern)
    if not a.keep:
        shutil.rmtree(pd, ignore_errors=True)
    return outs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['still', 'sheet', 'shot', 'film', 'bake'])
    ap.add_argument('shot', nargs='?')
    ap.add_argument('frame', nargs='?', type=int, default=0)
    ap.add_argument('--n', type=int, default=8)
    ap.add_argument('--half', action='store_true')
    ap.add_argument('--spp', type=int, default=8)
    ap.add_argument('--cpu', action='store_true')
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--only', default='')
    ap.add_argument('--tag', default='', help='出图文件名后缀：同一个镜头不同模式的图不互相覆盖')
    a = ap.parse_args()
    res = (960, 540) if a.half else FULL

    if a.cmd == 'bake':
        bake(a.shot, res)
    elif a.cmd == 'still':
        out = do_frames(a.shot, [a.frame], res, os.path.join(WORK, 'stills'), a, pattern=a.shot + a.tag + '_%04d.png')
        print('OUT', out[0])
    elif a.cmd == 'sheet':
        import cv2
        F = frames_of(a.shot)
        fs = sorted(set(int(round(x)) for x in np.linspace(0, F - 1, a.n)))
        res2 = (960, 540)
        tmp = os.path.join(WORK, 'sheets', '_' + a.shot + a.tag)
        outs = do_frames(a.shot, fs, res2, tmp, a)
        cols = 4 if len(outs) > 4 else len(outs)
        tiles = []
        for f, p in zip(fs, outs):
            im = cv2.resize(cv2.imread(p), (640, 360), interpolation=cv2.INTER_AREA)
            cv2.putText(im, '%s f%d' % (a.shot, f), (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
            tiles.append(im)
        while len(tiles) % cols:
            tiles.append(np.zeros_like(tiles[0]))
        rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
        out = os.path.join(WORK, 'sheets', a.shot + a.tag + '.jpg')
        cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
        shutil.rmtree(tmp, ignore_errors=True)
        print('OUT', out)
    elif a.cmd == 'shot':
        F = frames_of(a.shot)
        out_dir = os.path.join(WORK, 'frames' + ('_half' if a.half else ''), a.shot)
        shutil.rmtree(out_dir, ignore_errors=True)
        do_frames(a.shot, list(range(F)), res, out_dir, a)
        print('OUT', out_dir)
    elif a.cmd == 'film':
        import shots
        order = [s for s in shots.ORDER if (not a.only or s in a.only.split(','))]
        sub = 'frames' + ('_half' if a.half else '')
        lst = os.path.join(WORK, 'film_list.txt')
        os.makedirs(WORK, exist_ok=True)
        with open(lst, 'w') as fh:
            for s in order:
                d = os.path.join(WORK, sub, s)
                F = frames_of(s)
                have = os.path.isdir(d) and len([x for x in os.listdir(d) if x.endswith('.png')]) == F
                if not have:
                    shutil.rmtree(d, ignore_errors=True)
                    do_frames(s, list(range(F)), res, d, a)
                for f in range(F):
                    fh.write("file '%s'\nduration %.6f\n" % (os.path.join(d, 'f_%04d.png' % f), 1 / 24))
        out = os.path.join(WORK, 'film_half.mp4' if a.half else 'film.mp4')
        cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-vf', 'fps=24,format=yuv420p',
               '-c:v', 'libx264', '-crf', '15', '-preset', 'slow', '-movflags', '+faststart', out]
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
        print('OUT', out)


if __name__ == '__main__':
    main()
