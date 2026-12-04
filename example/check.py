#!/usr/bin/env python3
"""机检 + 两种拼图。在工程目录（本文件所在目录）跑，<python> 是装好依赖的工程 Python（见 README.md）：
    <python> check.py           查半尺寸的帧（work/frames_half/）和 work/film_half.mp4
    <python> check.py full      查 1080p 的帧（work/frames/）和 work/film_full.mp4
    <python> check.py -h        只显示用法，不跑检查、不写文件（也可用 --help）
查什么（每一项都只从 shots/plan.py、shots/__init__.py、storyboard/data.py 取数，换一条片不用改这个文件）：
  1. 镜头覆盖：ORDER 里的镜头文件写的 SEG / OFF / FRAMES 和 data.py 一致、同一段首尾相接铺满
  2. 帧数：每个镜头出了几帧（成片帧）、全片合计
  3. 定格：同一镜头里连续 4 帧以上几乎不动
  4. 每半秒的画面变化量（每一秒都要有东西在动；< 0.6 标「偏静」）
  5. 切点：镜头交界处的变化量
  6. 「妥」印飞进任务栏的那几帧里不许切镜头
  7. 首尾接缝（片尾硬切接回片头）
  8. 颜色：只许黑、白、品牌色（brand.ACCENT 的色相）；品牌色在画面上分成几块（一个画面一处焦点）
  9. 上屏的字：片名、时间牌、道具上的字都在 data.py 的 TEXTS 里
 10. 声音和成片：score.wav 长度；mp4 用 ffprobe 量时长、帧数、尺寸，ffmpeg 量响度和真峰值
产出（半尺寸放 work/check/；1080p 放 work/check/full/，两种模式互不覆盖）：
    report.txt            上面这些的结果原文
    seam.jpg              最后一帧和第一帧并排（帧完整时生成）
    sheet_<段>_<n>.jpg    自己看的：每段每 3 帧一格，标镜头名、镜头内帧、段内帧、秒
    blind_<n>.jpg         给没背景的人看的（盲测用）：全片每 7 帧一格，只标秒数
"""
import argparse
import colorsys
import os
import re
import shlex
import subprocess
import sys
import wave
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent

# 先处理参数；帮助和参数错误不需要引擎、依赖或已渲染的帧。
parser = argparse.ArgumentParser(
    description='检查工程的帧、声音和成片，并生成拼图与报告。',
    epilog=('不带参数：查 work/frames_half/ 和 work/film_half.mp4；产物放 work/check/。\n'
            'full：查 1080p 的 work/frames/ 和 work/film_full.mp4；产物放 work/check/full/。\n'
            '产物：report.txt、sheet_<段>_<n>.jpg、blind_<n>.jpg，以及帧完整时的 seam.jpg。'),
    formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('mode', nargs='?', choices=('full',), metavar='full',
                    help='不带参数查半尺寸；full 查 1080p')
args = parser.parse_args()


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
os.environ.setdefault('INKLINE_PROJECT', str(HERE))
sys.path[:0] = [str(HERE), str(ENGINE)]

import cv2                                         # noqa: E402
import numpy as np                                 # noqa: E402

import brand                                       # noqa: E402  引擎：品牌色（工程 brand.json / INKLINE_ACCENT）
import shots                                       # noqa: E402
from shots import plan as P                        # noqa: E402

MODE = args.mode or 'half'
SUB = 'frames' if MODE == 'full' else 'frames_half'
FPS = P.FPS
OUT = HERE / 'work' / 'check'
if MODE == 'full':
    OUT = OUT / 'full'
OUT.mkdir(parents=True, exist_ok=True)
FREEZE = 0.12                                      # 相邻两帧平均灰度差低于它算「几乎不动」
QUIET = 0.6                                        # 半秒平均变化量低于它标「偏静」
lines = []


def say(s=''):
    print(s)
    lines.append(s)


def load(shot, f):
    return cv2.imread(str(HERE / 'work' / SUB / shot / ('f_%04d.png' % f)))


def small(img):
    return cv2.cvtColor(cv2.resize(img, (320, 180), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)


def load_shot_module(name):
    import importlib
    return importlib.import_module('shots.' + name.lower())


ok = True
# ---------------------------------------------------------------- 1. 覆盖
say('== 1. 镜头覆盖')
probs = []
want = [r['name'] for r in P.SHOTS]
if list(shots.ORDER) != want:
    probs.append('shots/__init__.py 的 ORDER %s 和 data.py 的镜头顺序 %s 不一样' % (list(shots.ORDER), want))
for name in shots.ORDER:
    try:
        src = (HERE / 'shots' / (name.lower() + '.py')).read_text(encoding='utf-8')
    except OSError:
        probs.append('%s：找不到 shots/%s.py' % (name, name.lower()))
        continue
    r = P.SHOT.get(name)
    vals = {k: re.search(r'^%s\s*=\s*(.+)$' % k, src, re.M) for k in ('SEG', 'OFF', 'FRAMES')}
    got = {k: (v.group(1).split('#')[0].strip().strip('\'"') if v else None) for k, v in vals.items()}
    if r is None:
        probs.append('%s 不在 data.py 的镜头表里' % name)
    elif got != {'SEG': r['seg'], 'OFF': str(r['off']), 'FRAMES': str(r['frames'])}:
        probs.append('%s 文件里写的 %s，data.py 里是 SEG=%s OFF=%d FRAMES=%d' % (name, got, r['seg'], r['off'], r['frames']))
for p in probs:
    say(p)
say('完整：%d 个镜头铺满 %d 段（plan.py 导入时已核对首尾相接）' % (len(shots.ORDER), len(P.ORDER)) if not probs else '共 %d 处' % len(probs))
ok &= not probs

# ---------------------------------------------------------------- 2. 帧数
say()
say('== 2. 帧数（%s，播放速度 %d/%d：故事 %d 帧 → 成片 %d 帧）' % (SUB, P.SPEED_NUM, P.SPEED_DEN, P.TOTAL, P.OUT_TOTAL))
frames = []                                        # (镜头, 镜头内帧, 成片帧, 段)
rows = []
for name in shots.ORDER:
    r = P.SHOT[name]
    g0 = P.START[r['seg']] + r['off']
    n0 = P.out_first(g0)
    F = P.out_first(g0 + r['frames']) - n0
    rows.append((name, r['seg'], g0, n0, F))
    d = HERE / 'work' / SUB / name
    n = len(list(d.glob('f_*.png'))) if d.is_dir() else 0
    say('%-5s 段 %-2s %3d 帧（应为 %3d）成片 %3d–%3d（故事 %3d–%3d）%s' % (name, r['seg'], n, F, n0, n0 + F - 1, g0,
                                                                   g0 + r['frames'] - 1, '' if n == F else '  ← 不对'))
    ok &= (n == F)
    for f in range(min(n, F)):
        frames.append((name, f, n0 + f, r['seg']))
say('合计 %d 帧 = %.3f 秒（应为 %d 帧 = %.3f 秒）' % (len(frames), len(frames) / FPS, P.OUT_TOTAL, P.OUT_TOTAL / FPS))
ok &= (len(frames) == P.OUT_TOTAL)

# ---------------------------------------------------------------- 读帧：缩略灰度图 + 颜色
acc_h = colorsys.rgb_to_hsv(*brand.ACCENT)[0] * 180.0           # 品牌色的色相（OpenCV 的 0–180 刻度）
# 品牌色一家：品牌色本身 + 引擎按它推出来的几种发光高光色（brand.GLOW_HOT / HOT / BOX_HOT / TITLE_HOT，比品牌色偏亮偏黄一点）
_fam = [((colorsys.rgb_to_hsv(*c)[0] * 180.0 - acc_h + 90.0) % 180.0) - 90.0
        for c in (brand.ACCENT, brand.GLOW_HOT, brand.HOT, brand.BOX_HOT, brand.TITLE_HOT)]
HUE_TOL = 9.0                                                    # 再往两边各放宽多少（辉光叠加时色相还会再偏一点）
HUE_LO, HUE_HI = min(_fam) - HUE_TOL, max(_fam) + HUE_TOL


def in_family(h):
    """色相 h（OpenCV 刻度）是不是品牌色一家。"""
    off = ((h.astype(np.float32) - acc_h + 90.0) % 180.0) - 90.0
    return (off >= HUE_LO) & (off <= HUE_HI)


sm, col_bad, focus, size = [], [], [], None
for (s, f, n, seg) in frames:
    im = load(s, f)
    if im is None:
        say('读不到 %s f%d' % (s, f))
        ok = False
        sm.append(None)
        continue
    size = im.shape[:2]
    sm.append(small(im))
    if f % 3 == 0:
        hsv = cv2.cvtColor(cv2.resize(im, (480, 270), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        sat = (S > 140) & (V > 110)                              # 明显有颜色的像素
        acc = sat & in_family(H)
        other = sat & ~acc
        if other.mean() > 0.0005:
            col_bad.append((s, f, n, other.mean() * 100, acc.mean() * 100))
        # 品牌色分成几块：膨胀 12 像素把同一个东西上挨着的几处连起来，面积 ≥ 画面 0.03% 的算一块
        m = cv2.dilate(acc.astype(np.uint8), np.ones((25, 25), np.uint8))
        k, lab, stats, _ = cv2.connectedComponentsWithStats(m)
        blobs = int((stats[1:, cv2.CC_STAT_AREA] >= 0.0003 * m.size).sum()) if k > 1 else 0
        focus.append((s, f, n, blobs))
want_size = (P.SIZE[1] // 2, P.SIZE[0] // 2) if MODE == 'half' else (P.SIZE[1], P.SIZE[0])
say('画面尺寸 %s（应为 %s）%s' % (size, want_size, '' if size == want_size else '  ← 不对'))
ok &= size == want_size
diff = [None]
for i in range(1, len(sm)):
    contig = frames[i][2] == frames[i - 1][2] + 1
    diff.append(None if (sm[i] is None or sm[i - 1] is None or not contig) else float(np.abs(sm[i] - sm[i - 1]).mean()))

# ---------------------------------------------------------------- 3. 定格
say()
say('== 3. 定格（同一镜头里连续 4 帧以上几乎不动，阈值 %.2f）' % FREEZE)
run, found = [], False
for i in range(1, len(diff) + 1):
    low = i < len(diff) and diff[i] is not None and diff[i] < FREEZE and frames[i][0] == frames[i - 1][0]
    if low:
        run.append(i)
    else:
        if len(run) >= 4:
            a, b = run[0] - 1, run[-1]
            say('%s f%d–f%d（%.2f–%.2f 秒，%d 帧）' % (frames[a][0], frames[a][1], frames[b][1], frames[a][2] / FPS,
                                                  (frames[b][2] + 1) / FPS, b - a + 1))
            found = True
        run = []
say('没有' if not found else '（有定格，见上）')
ok &= not found

# ---------------------------------------------------------------- 4. 每半秒
say()
say('== 4. 每半秒的画面变化量（越小越接近静止；< %.1f 标「偏静」）' % QUIET)
quiet = 0
for t0 in range(0, len(frames), FPS // 2):
    seg = [d for d in diff[t0 + 1:t0 + FPS // 2] if d is not None]
    if not seg:
        continue
    m = float(np.mean(seg))
    quiet += m < QUIET
    say('%5.2f 秒 段 %-2s %-5s f%-3d %5.2f %s%s' % (frames[t0][2] / FPS, frames[t0][3], frames[t0][0], frames[t0][1], m,
                                                '#' * int(min(m, 30)), '   ← 偏静' if m < QUIET else ''))
say('偏静的半秒：%d 个' % quiet)
ok &= quiet == 0

# ---------------------------------------------------------------- 5. 切点
say()
say('== 5. 切点（镜头交界处的变化量，应明显大于镜头内；同一段接着拍的切点小一点属正常）')
for i in range(1, len(frames)):
    if frames[i][0] != frames[i - 1][0] and sm[i] is not None and sm[i - 1] is not None:
        d = float(np.abs(sm[i] - sm[i - 1]).mean())
        inner = [x for x in diff[max(1, i - 6):i] if x is not None]
        say('%5.2f 秒  %-5s → %-5s  %.2f（切前 6 帧平均 %.2f）' % (frames[i][2] / FPS, frames[i - 1][0], frames[i][0], d,
                                                       float(np.mean(inner)) if inner else -1))

# ---------------------------------------------------------------- 6. 印飞的时候不许切
say()
say('== 6. 「妥」印飞进任务栏的那几帧里不许切镜头（起飞帧到「叮」那一帧，故事帧）')
wins = list(zip(P.TB_FLY_START, P.TB_DING))
say('窗口：' + '  '.join('第 %d 格 %d–%d' % (i + 1, a, d) for i, (a, d) in enumerate(wins)))
bad = []
for name, seg, g0, n0, F in rows[1:]:
    for i, (a, d) in enumerate(wins):
        if a < g0 <= d:
            bad.append('第 %d 格：镜头 %s 从故事帧 %d 开始，切在 %d–%d 中间' % (i + 1, name, g0, a, d))
for x in bad:
    say(x)
say('没有' if not bad else '共 %d 处' % len(bad))
ok &= not bad

# ---------------------------------------------------------------- 7. 首尾
say()
say('== 7. 首尾接缝（最后一帧 → 第一帧，片尾硬切接回片头；硬切应该是一个大变化）')
if sm and sm[0] is not None and sm[-1] is not None and len(frames) == P.OUT_TOTAL:
    say('首尾差 %.2f' % float(np.abs(sm[-1] - sm[0]).mean()))
    a, b = load(frames[-1][0], frames[-1][1]), load(frames[0][0], frames[0][1])
    cv2.imwrite(str(OUT / 'seam.jpg'), np.hstack([a, b]), [cv2.IMWRITE_JPEG_QUALITY, 88])
else:
    say('帧不全，没查')

# ---------------------------------------------------------------- 8. 颜色
say()
say('== 8. 颜色（品牌色 %s，色相 %.0f°，连同发光高光算品牌色一家的色相 %.0f° 到 %.0f°；每 3 帧查一帧）' % (
    '#%02X%02X%02X' % tuple(int(round(c * 255)) for c in brand.ACCENT), acc_h * 2, (acc_h + HUE_LO) * 2 % 360,
    (acc_h + HUE_HI) * 2 % 360))
if col_bad:
    for (s, f, n, fo, fa) in col_bad[:30]:
        say('  其他颜色：%s f%d（%.2f 秒）其他色 %.2f%%，品牌色 %.2f%%' % (s, f, n / FPS, fo, fa))
    say('  有其他颜色的帧：%d 个' % len(col_bad))
else:
    say('  只有黑、白、品牌色：通过')
ok &= not col_bad
multi = [x for x in focus if x[3] > 1]
say('  品牌色分成几块（一个画面一处焦点）：查了 %d 帧，0 块 %d 帧、1 块 %d 帧、2 块以上 %d 帧' % (
    len(focus), sum(x[3] == 0 for x in focus), sum(x[3] == 1 for x in focus), len(multi)))
if multi:
    say('  ★ 提示（不计入通过与否）：2 块以上的帧按镜头数：' + '  '.join(
        '%s %d 帧（最多 %d 块）' % (s, sum(1 for x in multi if x[0] == s), max(x[3] for x in multi if x[0] == s))
        for s in shots.ORDER if any(x[0] == s for x in multi)))
    say('    引擎默认把主角披风、头顶果子、小机器人眼睛也画成品牌色；要严格一处焦点，得在引擎那边给这几处换白色。')

# ---------------------------------------------------------------- 9. 上屏的字
say()
say('== 9. 上屏的字（静态核对：片名、时间牌、道具上的字、印章，都要在 data.py 的 TEXTS 里）')
allowed = set(P.SB.TEXTS)
used = {P.TITLE: '片名（data.py FILM）'}
for _seg, txt, *_ in P.SIGNS:
    used[txt] = '时间牌（data.py SEGS）'
for fp in sorted((HERE / 'shots').glob('*.py')):
    for m in re.finditer(r"badge\s*=\s*'([^']+)'", fp.read_text(encoding='utf-8')):
        used[m.group(1)] = '徽章（shots/%s）' % fp.name
src = (HERE / 'shots' / 'common.py').read_text(encoding='utf-8')
if 'tex_zaima' in src:
    used['在吗'] = '气泡贴字（引擎 day_ui2.tex_zaima）'
if 'draw_seals' in src or 'fly_seals' in src:
    used['妥'] = '印章（引擎 day_ui2 的「妥」印）'
extra = {t: w for t, w in used.items() if t not in allowed}
for t, w in sorted(used.items()):
    say('  %-8s %s%s' % (t, w, '' if t in allowed else '  ← 不在 TEXTS 里'))
say('  通过' if not extra else '  有 %d 处不在 TEXTS 里' % len(extra))
ok &= not extra
say('  （字的大小「至少占画面高 1/12」没有机检，要看拼图）')

# ---------------------------------------------------------------- 10. 声音和成片
say()
say('== 10. 声音和成片')
wav = HERE / 'work' / 'audio' / 'score.wav'
if wav.exists():
    with wave.open(str(wav)) as w:
        n, sr = w.getnframes(), w.getframerate()
    good = abs(n / sr - P.OUT_TOTAL / FPS) < 0.01
    say('score.wav %d 采样 @ %d = %.3f 秒（画面 %.3f 秒）%s' % (n, sr, n / sr, P.OUT_TOTAL / FPS, '' if good else '  ← 长度对不上'))
    ok &= good
else:
    say('还没有 work/audio/score.wav')
    ok = False
mp4 = HERE / 'work' / ('film_full.mp4' if MODE == 'full' else 'film_half.mp4')
if mp4.exists():
    r = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-show_entries',
                        'stream=codec_type,width,height,nb_read_frames,r_frame_rate:format=duration', '-of', 'default=nw=1',
                        str(mp4)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    say('ffprobe %s：' % mp4.relative_to(HERE) + ' '.join(r.stdout.split()))
    nf = re.findall(r'nb_read_frames=(\d+)', r.stdout)
    du = re.search(r'duration=([\d.]+)', r.stdout)
    good = bool(nf) and int(nf[0]) == P.OUT_TOTAL and du and abs(float(du.group(1)) - P.OUT_TOTAL / FPS) < 0.05
    r2 = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(mp4), '-vn', '-af', 'ebur128=peak=true',
                         '-f', 'null', '-'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    s2 = r2.stderr[r2.stderr.rfind('Summary:'):]                       # ebur128 滤镜：BS.1770 整体响度 + 真峰值
    li = re.search(r'I:\s*([-+\d.]+)\s*LUFS', s2)
    lt = re.search(r'Peak:\s*([-+\d.]+)\s*dBFS', s2)
    if li and lt:
        lufs, tp = float(li.group(1)), float(lt.group(1))
        target, peak = float(P.SB.FILM['loudness']), float(P.SB.FILM['peak'])
        say('响度 %.2f LUFS（目标 %.1f ± 0.5），真峰值 %.2f dBTP（上限 %.1f）' % (lufs, target, tp, peak))
        good = good and abs(lufs - target) <= 0.5 and tp <= peak
    else:
        say('量不出响度')
        good = False
    say('成片：%s' % ('通过' if good else '不通过'))
    ok &= bool(good)
else:
    say('还没有 %s（先跑 assemble.py）' % mp4.relative_to(HERE))


# ---------------------------------------------------------------- 拼图
def tile(img, text, w, h):
    t = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
    cv2.rectangle(t, (0, 0), (len(text) * 11 + 14, 26), (0, 0, 0), -1)
    cv2.putText(t, text, (7, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 230, 255), 2, cv2.LINE_AA)
    return t


def sheet(items, cols, w, h, path):
    rs = []
    for r in range(0, len(items), cols):
        row = items[r:r + cols]
        while len(row) < cols:
            row.append(np.zeros((h, w, 3), np.uint8))
        rs.append(np.hstack(row))
    cv2.imwrite(str(path), np.vstack(rs), [cv2.IMWRITE_JPEG_QUALITY, 86])


for old in list(OUT.glob('sheet_*.jpg')) + list(OUT.glob('blind_*.jpg')):
    old.unlink()
for s in P.ORDER:                                  # 自己看的：每段每 3 帧一格
    base = [x for x in frames if x[3] == s]
    s0 = P.out_first(P.START[s])
    items = []
    for k, (name, f, n, seg) in enumerate(base):
        if (n - s0) % 3 == 0 or k == len(base) - 1:
            im = load(name, f)
            if im is not None:
                items.append(tile(im, '%s f%d  seg%s+%d  %.2fs' % (name, f, s, n - s0, n / FPS), 640, 360))
    for k in range(0, len(items), 16):
        sheet(items[k:k + 16], 4, 640, 360, OUT / ('sheet_%s_%d.jpg' % (s, k // 16 + 1)))
items = []                                         # 给没背景的人看的：全片每 7 帧一格，只标秒数
for (name, f, n, seg) in frames:
    if n % 7 == 0:
        im = load(name, f)
        if im is not None:
            items.append(tile(im, '%.2fs' % (n / FPS), 640, 360))
for k in range(0, len(items), 16):
    sheet(items[k:k + 16], 4, 640, 360, OUT / ('blind_%02d.jpg' % (k // 16 + 1)))

say()
say('拼图在 %s/（sheet_* 自己看，blind_* 给盲测）' % OUT.relative_to(HERE))
say('机检结论：%s' % ('全部通过' if ok else '有不通过的项（见上）'))
(OUT / 'report.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
raise SystemExit(0 if ok else 1)
