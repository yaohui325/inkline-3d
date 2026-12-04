#!/usr/bin/env python3
"""帧 + 声音 → mp4：逐镜头出帧（默认半尺寸），按 shots.ORDER 拼片，重新合成声音（audio_film.py）合上去。

在工程目录（本文件所在目录）跑，<python> 是装好依赖的工程 Python（见 README.md）：
    <python> assemble.py                     半尺寸：缺帧的、比源码旧的镜头重出，然后拼片合声 → work/film_half.mp4
    <python> assemble.py --full              1080p（精修阶段才用）→ work/film_full.mp4
    <python> assemble.py --only E1A,E1B      只重出这几个镜头（其余照旧用已有的帧）再拼
    <python> assemble.py --force             全部重出（换了品牌色、改了引擎以外的东西没被发现时用）
    <python> assemble.py --no-render         不出帧，只拼片合声
    <python> assemble.py --full --docs ../docs   另外往 ../docs 写 example.mp4（单独重编一份不超过 8 MB 的，1080p 不变；
                                                 work/film_full.mp4 不动）、example.gif（宽 480、每秒 12 帧）、
                                                 example-sheet.jpg（全片每半秒一格的拼图）
    <python> assemble.py --accent blue=<颜色> --docs ../docs
                                                 只做一件事：用这个颜色当品牌色出 SHOWCASE 三帧（1080p），
                                                 存成 ../docs/example-blue-badge.jpg / -stamp.jpg / -taskbar.jpg（JPEG 质量 92）
资源：镜头一个接一个出（同一时间只有一个 Blender，引擎自带排队锁），每个镜头上墨合成用 --workers 个进程（默认 2），
命令前自动加 nice -n 10。每个镜头失败自动再试一次。日志写在 work/assemble.log。
帧数一律按成片帧（shots/plan.py 的 out_first，改播放速度时自动跟着变）；声音长度对不上成片就只出无声版并报出来。
"""
import argparse
import os
import re
import shlex
import subprocess
import sys
import time
import wave
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def find_engine():
    """引擎目录：INKLINE_HOME（技能目录）→ 本工程上一级的 engine/ → ./ink 里记的技能目录。"""
    cands = []
    if os.environ.get('INKLINE_HOME'):
        cands.append(Path(os.environ['INKLINE_HOME']).expanduser() / 'engine')
    cands.append(HERE.parent / 'engine')
    ink = HERE / 'ink'
    if ink.is_file():
        m = re.search(r'SKILL="\$PROJECT"/(.+)', ink.read_text(encoding='utf-8'))
        if m:
            cands.append(HERE / shlex.split(m.group(1))[0] / 'engine')
    for c in cands:
        if (c / 'run.py').is_file():
            return c.resolve()
    raise SystemExit('找不到引擎：请设环境变量 INKLINE_HOME=<技能目录>')


ENGINE = find_engine()
sys.path.insert(0, str(HERE))
import shots                                       # noqa: E402
from shots import plan as P                        # noqa: E402

FPS = P.FPS
WORK = HERE / 'work'
ENV = dict(os.environ, INKLINE_PROJECT=str(HERE), PYTHONDONTWRITEBYTECODE='1')


def shot_rows():
    """[(镜头名, 段, 段内起始帧, 故事帧数, 全片起始故事帧, 成片起始帧, 成片帧数)]，按 shots.ORDER。"""
    rows = []
    for name in shots.ORDER:
        r = P.SHOT[name]
        g0 = P.START[r['seg']] + r['off']
        n0 = P.out_first(g0)
        rows.append((name, r['seg'], r['off'], r['frames'], g0, n0, P.out_first(g0 + r['frames']) - n0))
    return rows


def sources(name):
    """这个镜头的帧依赖哪些源文件：镜头文件、同段世界文件、公共件、帧表、分镜数据、引擎。"""
    sd = HERE / 'shots'
    fs = [sd / (name.lower() + '.py'), sd / (name[:2].lower() + '_world.py'), sd / 'common.py', sd / 'plan.py',
          HERE / 'storyboard' / 'data.py']
    fs += sorted(ENGINE.glob('*.py'))
    return [f for f in fs if f.is_file()]


def fresh(name, sub, nout):
    d = WORK / sub / name
    if not d.is_dir():
        return False
    pngs = list(d.glob('f_*.png'))
    if len(pngs) != nout:
        return False
    t = min(p.stat().st_mtime for p in pngs)
    return all(t >= s.stat().st_mtime for s in sources(name))


def render(name, nout, full, workers, log):
    sub = 'frames' if full else 'frames_half'
    for attempt in (1, 2):
        t0 = time.time()
        cmd = ['nice', '-n', '10', sys.executable, str(ENGINE / 'run.py'), 'shot', name, '--workers', str(workers)]
        if not full:
            cmd.append('--half')
        r = subprocess.run(cmd, cwd=HERE, env=ENV, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        log.write('==== %s 第 %d 次（返回 %d）\n%s\n%s\n' % (name, attempt, r.returncode, r.stdout[-4000:], r.stderr[-4000:]))
        log.flush()
        n = len(list((WORK / sub / name).glob('f_*.png'))) if (WORK / sub / name).is_dir() else 0
        if r.returncode == 0 and n == nout:
            print('出帧  %-5s %3d 帧  %4.0f 秒' % (name, n, time.time() - t0), flush=True)
            return True
    print('失败  %-5s（看 work/assemble.log）' % name, flush=True)
    return False


def aac_encoder():
    """有苹果的 AAC 编码器（aac_at）就用它（峰值过冲比 ffmpeg 自带的 aac 小），没有就用自带的。"""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-encoders'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return 'aac_at' if re.search(r'\saac_at\s', r.stdout) else 'aac'


def loudness(path):
    """用 ffmpeg 的 ebur128 滤镜量（ITU-R BS.1770 整体响度，带门限；peak=true 量真峰值），量不出来给 (None, None)。
    不用 loudnorm 的 input_i：这条片实测它比 ebur128 低 0.5 LU，两种量法一差就踩到 ±0.5 的边；统一用 ebur128。"""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'ebur128=peak=true',
                        '-f', 'null', '-'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    s = r.stderr[r.stderr.rfind('Summary:'):]
    i = re.search(r'I:\s*([-+\d.]+)\s*LUFS', s)
    t = re.search(r'Peak:\s*([-+\d.]+)\s*dBFS', s)
    return (float(i.group(1)) if i else None), (float(t.group(1)) if t else None)


def probe(path):
    """ffprobe：(时长秒, 视频帧数, 宽, 高)。"""
    r = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height,nb_read_frames:format=duration', '-of', 'default=nw=1', str(path)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    d = dict(x.split('=', 1) for x in r.stdout.split() if '=' in x)
    return float(d.get('duration', 0)), int(d.get('nb_read_frames', 0)), int(d.get('width', 0)), int(d.get('height', 0))


DOCS_MP4_MB = 8           # docs 里的 mp4 上限（仓库要公开，体积要小）
SHOWCASE = (('badge', 'E1A', 45), ('stamp', 'E1C', 12), ('taskbar', 'E1C', 34))   # 换品牌色看的三帧：徽章「1」、盖章、任务栏第 1 格亮


def small_mp4(src, dst):
    """docs 用的小 mp4：画面用 libx264（slow）重编，CRF 从 22 起每次加 1，直到不超过 DOCS_MP4_MB；声音原样拷贝（响度不变）。"""
    for crf in range(22, 33):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-map', '0:v', '-map', '0:a', '-c:v', 'libx264',
                        '-preset', 'slow', '-crf', str(crf), '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-movflags', '+faststart',
                        str(dst)], check=True, stdin=subprocess.DEVNULL)
        if dst.stat().st_size <= DOCS_MP4_MB * 1024 * 1024:
            break
    print('docs mp4 %.2f MB（CRF %d）' % (dst.stat().st_size / 1048576, crf))


def accent_frames(spec, docs):
    """spec = 名字=颜色：用这个颜色当品牌色（环境变量 INKLINE_ACCENT）出 SHOWCASE 三帧（1080p），
    存成 docs/example-<名字>-<哪一帧>.jpg（JPEG 质量 92）。原图留在 work/stills/<镜头>_<名字>_<帧>.png。"""
    from PIL import Image
    name, _, color = spec.partition('=')
    if not re.fullmatch(r'[a-z0-9-]+', name) or not color:
        raise SystemExit('--accent 要写成 名字=颜色（名字只用小写字母、数字、连字符）')
    docs.mkdir(parents=True, exist_ok=True)
    env = dict(ENV, INKLINE_ACCENT=color)
    for what, shot, f in SHOWCASE:
        png = WORK / 'stills' / ('%s_%s_%04d.png' % (shot, name, f))
        r = subprocess.run(['nice', '-n', '10', sys.executable, str(ENGINE / 'run.py'), 'still', shot, str(f), '--tag', '_' + name],
                           cwd=HERE, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if r.returncode or not png.exists():
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise SystemExit('出帧失败：%s 第 %d 帧' % (shot, f))
        out = docs / ('example-%s-%s.jpg' % (name, what))
        Image.open(png).convert('RGB').save(out, quality=92, optimize=True)
        print('OUT', out)


def make_docs(docs, mp4, rows, sub):
    """docs：小 mp4（见 small_mp4）、gif（宽 480、每秒 12 帧，超过 4 MB 自动减色再出）、全片拼图（每半秒一格，标秒数）。"""
    import cv2
    import numpy as np
    docs.mkdir(parents=True, exist_ok=True)
    small_mp4(mp4, docs / 'example.mp4')
    gif = docs / 'example.gif'
    for colors in (128, 64, 32):
        vf = ('fps=12,scale=480:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=%d:stats_mode=diff[p];'
              '[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle' % colors)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(mp4), '-vf', vf, '-loop', '0', str(gif)], check=True,
                       stdin=subprocess.DEVNULL)
        if gif.stat().st_size <= 4 * 1024 * 1024:
            break
    print('gif %.2f MB（%d 色）' % (gif.stat().st_size / 1048576, colors))
    tiles = []
    for name, _seg, _off, _F, _g0, n0, nout in rows:
        for f in range(nout):
            n = n0 + f
            if n % (FPS // 2) == 0 or n == P.OUT_TOTAL - 1:
                im = cv2.resize(cv2.imread(str(WORK / sub / name / ('f_%04d.png' % f))), (480, 270), interpolation=cv2.INTER_AREA)
                cv2.rectangle(im, (0, 0), (74, 24), (0, 0, 0), -1)
                cv2.putText(im, '%.1fs' % (n / FPS), (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
                tiles.append(im)
    cols = 5
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    sheet = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
    cv2.imwrite(str(docs / 'example-sheet.jpg'), sheet, [cv2.IMWRITE_JPEG_QUALITY, 86])
    print('OUT', docs / 'example.mp4')
    print('OUT', gif)
    print('OUT', docs / 'example-sheet.jpg')


def main():
    ap = argparse.ArgumentParser(description='帧 + 声音 → mp4')
    ap.add_argument('--full', action='store_true', help='1080p（默认半尺寸 960×540）')
    ap.add_argument('--only', default='', help='只重出这几个镜头，逗号隔开')
    ap.add_argument('--force', action='store_true', help='全部重出')
    ap.add_argument('--no-render', action='store_true', help='不出帧，只拼片合声')
    ap.add_argument('--workers', type=int, default=2, help='每个镜头上墨合成的进程数（16G 内存别超过 2）')
    ap.add_argument('--docs', default='', help='另外往这个目录写 example.mp4 / example.gif / example-sheet.jpg')
    ap.add_argument('--accent', default='', metavar='名字=颜色', help='只出换品牌色的三帧 → <--docs>/example-<名字>-*.jpg')
    a = ap.parse_args()
    if a.accent:
        if not a.docs:
            raise SystemExit('--accent 要和 --docs 一起用')
        accent_frames(a.accent, (HERE / a.docs).resolve())
        return 0
    sub = 'frames' if a.full else 'frames_half'
    out = WORK / ('film_full' if a.full else 'film_half')
    rows = shot_rows()
    WORK.mkdir(exist_ok=True)

    only = {x.strip().upper() for x in a.only.split(',') if x.strip()}
    todo = []
    if not a.no_render:
        for name, _seg, _off, _F, _g0, _n0, nout in rows:
            if (name in only) if only else (a.force or not fresh(name, sub, nout)):
                todo.append((name, nout))
    if todo:
        print('要出 %d 个镜头：%s' % (len(todo), ' '.join(n for n, _ in todo)), flush=True)
        with open(WORK / 'assemble.log', 'a', encoding='utf-8') as log:
            bad = [n for n, k in todo if not render(n, k, a.full, a.workers, log)]
        if bad:
            raise SystemExit('有镜头没出成：%s' % ' '.join(bad))

    # 拼片（无声）
    lst = WORK / (out.name + '_list.txt')
    total = 0
    with open(lst, 'w', encoding='utf-8') as fh:
        for name, _seg, _off, _F, _g0, _n0, nout in rows:
            for f in range(nout):
                p = WORK / sub / name / ('f_%04d.png' % f)
                if not p.exists():
                    raise SystemExit('缺帧：%s' % p.relative_to(HERE))
                fh.write("file '%s'\nduration %.10f\n" % (p.relative_to(WORK).as_posix(), 1 / FPS))
                total += 1
    print('拼 %d 帧（应为 %d）' % (total, P.OUT_TOTAL), flush=True)
    silent = out.with_name(out.name + '_silent.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst.name, '-vf', 'fps=%d,format=yuv420p' % FPS,
                    '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', '-movflags', '+faststart', silent.relative_to(WORK).as_posix()],
                   check=True, cwd=WORK, stdin=subprocess.DEVNULL)

    # 声音：每次都按最新的卡点回填重新合成（几秒钟）
    r = subprocess.run([sys.executable, str(HERE / 'audio_film.py')], cwd=HERE, env=ENV, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    print('\n'.join(x for x in r.stdout.splitlines() if x.startswith(('核对', 'ffmpeg', '  ★'))))
    if r.returncode not in (0, 1):
        print(r.stderr[-2000:])
    wav = WORK / 'audio' / 'score.wav'
    mp4 = out.with_suffix('.mp4')
    if not wav.exists():
        print('没有 work/audio/score.wav，只出了无声版')
        print('OUT', silent.relative_to(HERE))
        return 1
    with wave.open(str(wav)) as w:
        dur = w.getnframes() / float(w.getframerate())
    if abs(dur - P.OUT_TOTAL / FPS) > 0.01:
        print('score.wav 长 %.3f 秒，对不上成片 %.3f 秒，只出了无声版' % (dur, P.OUT_TOTAL / FPS))
        return 1
    enc = aac_encoder()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(silent), '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-c:a', enc, '-b:a', '256k', '-shortest', '-movflags', '+faststart', str(mp4)], check=True,
                   stdin=subprocess.DEVNULL)
    sec, nf, w_, h_ = probe(mp4)
    lufs, tp = loudness(mp4)
    print('成片 %s：%.3f 秒，%d 帧，%d×%d，声音（%s）%s LUFS，真峰值 %s dBTP%s' % (
        mp4.relative_to(HERE), sec, nf, w_, h_, enc, lufs, tp, '' if tp is None or tp <= -1.0 else '  ★ 超过 -1 dBTP'))
    print('OUT', mp4.relative_to(HERE))
    if a.docs:
        if not a.full:
            print('（--docs 只在 --full 时写，半尺寸不写）')
        else:
            make_docs((HERE / a.docs).resolve(), mp4, rows, sub)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
