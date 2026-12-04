"""搬运静态验收；不装包、不调用 Blender，临时文件只写技能目录并清理。

用已有依赖的 Python 执行：python <技能>/selftest/verify_port.py [privacy|colors|imports|config|tools|suggestions|readme|all]
第二轮用 suggestions/readme/config/imports/colors；不运行会遍历整个技能目录的 privacy/all 或读取样片的 tools。
"""
import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SKILL = Path(__file__).resolve().parents[1]
ENGINE = SKILL / 'engine'
ENV = {k: v for k, v in os.environ.items() if k not in ('INKLINE_ACCENT', 'INKLINE_PROJECT', 'PYTHONPATH')}
ENV.update(PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(ENGINE))
GOOD = '#FF6B14 #FF2B2B #8B5CF6 #2F9BFF #FF2E93 #00C2D1 #22B14C #FFA800'.split()
BAD = '#9E1B32 #FFB3CF #B794FF #0052D9 #2EE59D #0B5D3B #C6FF00 #FFD60A'.split()


def run(code, cwd, **env):
    r = subprocess.run([sys.executable, '-c', code], cwd=cwd, env=dict(ENV, **env),
                       capture_output=True, text=True, timeout=45)
    assert r.returncode == 0, r.stderr
    return r


def privacy():
    forbidden = ['/' + 'Users' + '/', 'self' + ' ' + 'grow']
    hits = []
    for p in SKILL.rglob('*'):
        if not p.is_file() or p.is_symlink():
            continue
        data = p.read_bytes()
        if any(s.encode() in data for s in forbidden):
            hits.append(str(p.relative_to(SKILL)))
    assert not hits, hits
    print('PASS 1: 私人目录字符串 0 命中')
    color_pattern = re.compile(r'0\.42, *0?\.08|\(1, *\.42, *\.08\)')
    matches = []
    for p in ENGINE.glob('*'):
        if p.is_file():
            for n, line in enumerate(p.read_text().splitlines(), 1):
                if color_pattern.search(line):
                    matches.append((p.name, n))
    assert matches == [('brand.py', 11)], matches
    print('PASS 2: 默认橙色字面量仅 engine/brand.py:11；brand.json 保留浮点数组')
    for p in SKILL.rglob('*.py'):
        tree = ast.parse(p.read_text(), filename=str(p.relative_to(SKILL)))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or '']
            else:
                continue
            if 'bpy' in names:
                assert p == ENGINE / 'bl_render.py', p
    assert not list(SKILL.rglob('*.ttf')) and not list(SKILL.rglob('*.ttc'))
    print('PASS: Python 语法、bpy 单入口、无字体文件')


def imports(project):
    names = [p.stem for p in sorted(ENGINE.glob('*.py')) if p.stem != 'bl_render']
    for name in names:
        run('import ' + name, project)
    assert not list(project.iterdir()), 'import 在空工程创建了文件'
    print('PASS 3: %d/%d 非 Blender 模块可在空工程逐个 import；没有创建文件' % (len(names), len(names)))


def config(project):
    code = '''import json,brand,comp,over,ink
values=[brand.ACCENT,comp.ACCENT,over.ACC,ink.CFG_DEFAULT['accent']]
assert all(v == values[0] for v in values)
print(json.dumps(values[0]))
'''
    default = tuple(json.loads(run(code, project).stdout))
    assert default == (1., .42, .08)
    blue = tuple(json.loads(run(code, project, INKLINE_ACCENT='#2F9BFF').stdout))
    assert blue == tuple(c / 255 for c in (47, 155, 255))
    print('PASS 4: 默认四入口一致 =', default)
    print('PASS 4: 蓝色四入口一致 =', blue)
    (project / 'brand.json').write_text('{"accent":"#FF2B2B"}')
    assert json.loads(run(code, project).stdout) == [1., 43 / 255, 43 / 255]
    assert tuple(json.loads(run(code, project, INKLINE_ACCENT='#2F9BFF').stdout)) == blue
    assert json.loads(run(code, project, INKLINE_ACCENT='[1.0, 0.42, 0.08]').stdout) == list(default)
    warning = run('import brand; print(brand.ACCENT)', project, INKLINE_ACCENT='#000000')
    assert len(warning.stderr.splitlines()) == 1 and '(0.0, 0.0, 0.0)' in warning.stdout
    (project / 'brand.json').unlink()
    run('''import brand,numpy as np
img=np.random.default_rng(42).random((1000,1000,4)).astype(np.float32)
assert np.array_equal(brand.accent_mask(img),(img[...,3]>.5)&(img[...,0]>.6)&(img[...,2]<.45))
assert brand.ON_ACCENT == (1.,1.,1.)
''', project)
    run('''import brand,numpy as np
img=np.array([[(*brand.ACCENT,1.), (1.,1.,1.,1.), (0.,0.,0.,1.)]],np.float32)
assert brand.accent_mask(img).tolist() == [[True,False,False]]
assert brand.ON_ACCENT == (0.,0.,0.)
''', project, INKLINE_ACCENT='#00C2D1')
    print('PASS: 环境/工程/技能优先级、JSON 数组、单行警告；1000000 像素默认判定相同；高亮色黑字')


def colors(project):
    for color in GOOD + BAD:
        r = subprocess.run([sys.executable, str(SKILL / 'tools/check_color.py'), color], cwd=project,
                           env=ENV, capture_output=True, text=True, timeout=10)
        assert r.returncode == (0 if color in GOOD else 1), (color, r.stdout, r.stderr)
        print(color, 'exit=%d' % r.returncode, r.stdout.strip())
    print('PASS 5: 16/16 色号结论、退出码一致')


def tools_check(project):
    shots = project / 'shots'; shots.mkdir()
    (shots / '__init__.py').write_text('ORDER=[]\n')
    (shots / 's01.py').write_text("FRAMES=24\nSEG='A'\nOFF=3\n")
    run('import run; assert run.frames_of("S01")==24', project)
    (shots / 'min_plan.py').write_text("START={'A':12}\ndef out_first(n): return (n*7+7)//8\n")
    run('import run; assert run.frames_of("S01")==21', project)
    (shots / 'plan.py').write_text("START={'A':12}\ndef out_first(n): return n//2\n")
    run('import run; assert run.frames_of("S01")==12', project)
    run('''from paths import load_plan
import day_ui2
assert day_ui2.plan() is load_plan()
''', project)
    print('PASS: 无帧表/旧 min_plan/新 plan；SEG/OFF 换算与 plan 优先')
    run('''from pathlib import Path
from unittest.mock import patch
import paths
with patch.dict(paths.os.environ, {'BLENDER_BIN':'explicit'}), patch.object(paths.shutil,'which',side_effect=lambda s: {'explicit':'chosen','blender':'path-blender'}.get(s)):
 assert paths.blender_bin()=='chosen'
with patch.dict(paths.os.environ, {}, clear=True), patch.object(paths.shutil,'which',return_value=None):
 try: paths.blender_bin()
 except RuntimeError as e: assert '找不到 Blender' in str(e)
 else: raise AssertionError('missing Blender must fail')
''', project)
    new = project / 'new film'
    r = subprocess.run([sys.executable, str(SKILL / 'tools/new_film.py'), str(new)], env=ENV,
                       capture_output=True, text=True, timeout=15)
    assert r.returncode == 0, r.stderr
    assert (new / 'ink').stat().st_mode & 0o111
    assert all((new / p).exists() for p in ['shots/__init__.py', 'work', 'fonts', 'brand.json'])
    # 借用当前解释器所在 .venv（相对链接，清理时不触碰链接指向的环境）。
    venv = Path(sys.executable).parent.parent
    (new / '.venv').symlink_to(os.path.relpath(venv, new), target_is_directory=True)
    r = subprocess.run([str(new / 'ink'), '--help'], cwd=project, env=dict(ENV, INKLINE_HOME=str(SKILL)),
                       capture_output=True, text=True, timeout=20)
    assert r.returncode == 0 and 'still' in r.stdout, r.stderr
    r = subprocess.run([str(new / 'ink'), '--help'], cwd=project, env=ENV,
                       capture_output=True, text=True, timeout=20)
    assert r.returncode == 0 and 'still' in r.stdout, r.stderr
    r = subprocess.run([sys.executable, str(SKILL / 'tools/new_film.py'), str(new)], env=ENV,
                       capture_output=True, text=True, timeout=15)
    assert r.returncode == 1 and '目录里已有文件，不会覆盖' in r.stderr
    # 允许先 setup：空目录及仅有 .venv 的目录均可填入起步件，环境文件保持原样。
    for label in ('empty', 'venv-only'):
        dest = project / label; dest.mkdir()
        keep = dest / '.venv/bin/python'
        if label == 'venv-only':
            keep.parent.mkdir(parents=True)
            keep.write_bytes(b'preserve existing environment\n')
            keep.chmod(0o751)
            before = (keep.read_bytes(), keep.stat().st_mode, keep.stat().st_mtime_ns)
        r = subprocess.run([sys.executable, str(SKILL / 'tools/new_film.py'), str(dest)], env=ENV,
                           capture_output=True, text=True, timeout=15)
        assert r.returncode == 0, r.stderr
        assert all((dest / p).exists() for p in ['ink', 'shots/__init__.py', 'work', 'fonts', 'brand.json'])
        if label == 'venv-only':
            assert (keep.read_bytes(), keep.stat().st_mode, keep.stat().st_mtime_ns) == before
            assert sorted(str(p.relative_to(dest / '.venv')) for p in (dest / '.venv').rglob('*')) == ['bin', 'bin/python']
    occupied = project / 'occupied'; occupied.mkdir()
    sentinel = occupied / 'keep.txt'; sentinel.write_bytes(b'do not overwrite\n')
    r = subprocess.run([sys.executable, str(SKILL / 'tools/new_film.py'), str(occupied)], env=ENV,
                       capture_output=True, text=True, timeout=15)
    assert r.returncode == 1 and '目录里已有文件，不会覆盖' in r.stderr
    assert list(occupied.iterdir()) == [sentinel] and sentinel.read_bytes() == b'do not overwrite\n'
    # 独立模拟技能安装位置，测 example 已存在时的复制分支。
    mock = project / 'mock-skill'; (mock / 'tools').mkdir(parents=True)
    shutil.copyfile(SKILL / 'tools/new_film.py', mock / 'tools/new_film.py')
    shutil.copyfile(SKILL / 'brand.json', mock / 'brand.json')
    (mock / 'example/shots').mkdir(parents=True)
    (mock / 'example/shots/s01.py').write_text('FRAMES=1\n')
    r = subprocess.run([sys.executable, str(mock / 'tools/new_film.py'), str(project / 'example-copy')],
                       env=ENV, capture_output=True, text=True, timeout=15)
    assert r.returncode == 0 and (project / 'example-copy/shots/s01.py').read_text() == 'FRAMES=1\n'
    subprocess.run(['sh', '-n', str(SKILL / 'tools/setup.sh')], check=True)
    print('PASS: Blender 查找/错误；新工程空骨架/example 复制/空目录/仅 .venv 且原样保留/拒绝覆盖/空格目录/可执行 ink/环境覆盖；setup.sh 语法')


def suggestions(project):
    code = '''import colorsys,json,brand,numpy as np
good = %r
bad = %r
for color in good:
    assert brand.suggest(color) == brand.parse(color), color
assert brand.suggest(brand.DEFAULT_ACCENT) == brand.DEFAULT_ACCENT
# 已通过 check、但未达到第一级余量的色，也必须原样保留。
edge = colorsys.hsv_to_rgb(2/3, .62, 1.)
assert brand.check(edge)['ok'] and brand.suggest(edge) == edge
for color in bad + ['#0000FF', '#000000', '#FFFFFF', '#000033',
                    [0.7200000000000001,0.8850000000000001,0.9],
                    [.11666666666666661,0.,.2],
                    [0.0600499173398964,0.8935094299991524,0.9637527497272197]]:
    original = brand.parse(color)
    answer = brand.suggest(color)
    assert isinstance(answer, tuple) and len(answer) == 3, (color, answer)
    info = brand.check(answer)
    assert info['ok'], (color, answer, info)
    h,s,v = colorsys.rgb_to_hsv(*original)
    ah,as_,av = colorsys.rgb_to_hsv(*answer)
    assert abs((ah-h+.5) %% 1. - .5) < 1e-10, (color, h, ah)
    first = brand.check(colorsys.hsv_to_rgb(h,.62,1.))['contrast_black'] >= 4.8
    low,high,min_s = (4.8,10.5,.62) if first else (4.5,11.,.60)
    assert low-1e-10 <= info['contrast_black'] <= high+1e-10
    assert info['saturation'] >= min_s-1e-10
    if color == '#0000FF':
        assert not first and answer[0] > 0 and answer[1] > 0
    if color == '#FFD60A': assert av < v
    if color == '#FFB3CF': assert as_ > s
    assert brand.suggest(answer) == answer
    # 独立二维密集网格作距离上界，不复用 suggest 的求解步骤。
    ss=np.linspace(min_s,1.,257)
    vv=np.linspace(0.,1.,1025)
    rays=np.array([colorsys.hsv_to_rgb(h,float(sv),1.) for sv in ss])
    grid=vv[:,None,None]*rays[None,:,:]
    linear=np.where(grid<=.04045,grid/12.92,((grid+.055)/1.055)**2.4)
    contrast=(linear @ np.array([.2126,.7152,.0722])+.05)/.05
    allowed=(contrast>=low)&(contrast<=high)
    distances=np.sum((grid-np.asarray(original))**2,axis=-1)
    if allowed.any():
        assert sum((a-b)**2 for a,b in zip(answer,original)) <= distances[allowed].min()+1e-10,color
fallback=[]
minimum=(float('inf'),None)
for degree in range(361):
    h = (degree %% 360) / 360.
    maximum = brand.check(colorsys.hsv_to_rgb(h,.60,1.))['contrast_black']
    minimum = min(minimum,(maximum,degree))
    assert maximum >= 4.5, degree
    if brand.check(colorsys.hsv_to_rgb(h,.62,1.))['contrast_black'] < 4.8:
        fallback.append(degree)
    color=colorsys.hsv_to_rgb(h,1.,1.)
    answer=brand.suggest(color)
    assert answer is not None and brand.check(answer)['ok'], degree
    ah=colorsys.rgb_to_hsv(*answer)[0]
    assert abs((ah-h+.5) %% 1.-.5)<1e-10,degree
print('PASS: 8 个可用色原样返回；8 个不可用色及纯蓝/黑/白均有同色相可用建议')
print('PASS: 两级门槛、默认橙原样返回、建议幂等、蓝变亮/黄压暗/粉变艳')
print('PASS: 15 个不合格样本（含深蓝/边界/亮青）的距离不大于独立 257×1025 候选网格的最小距离')
print('PASS: 0–360° 共 361 点全部有解；第一级无解的整数色相 =',fallback)
print('第二级最大可达对比度的全色相最小值 = %%.12f，色相 = %%d°' %% minimum)
''' % (GOOD, BAD)
    print(run(code, project).stdout.strip())
    cli = SKILL / 'tools/check_color.py'
    validate = '''import sys,brand,json
data=json.loads(sys.argv[1])
assert data['suggest'] is not None and brand.check(data['suggest'])['ok']
'''
    extra = ['#0000FF', '#000033', '[0.7200000000000001,0.8850000000000001,0.9]',
             '[0.11666666666666661,0.0,0.2]']
    for color in GOOD + BAD + extra:
        r = subprocess.run([sys.executable, str(cli), color, '--json'], cwd=project,
                           env=ENV, capture_output=True, text=True, timeout=15)
        assert r.returncode == (0 if color in GOOD else 1), r.stderr
        assert len(r.stdout.splitlines()) == 1 and not r.stderr, r.stderr
        data = json.loads(r.stdout)
        assert set(data) == {'contrast_black', 'saturation', 'ok', 'verdict', 'suggest'}
        assert data['ok'] == (color in GOOD)
        valid = subprocess.run([sys.executable, '-c', validate, r.stdout], cwd=project,
                               env=ENV, capture_output=True, text=True, timeout=10)
        assert valid.returncode == 0, valid.stderr
        if color in GOOD:
            assert data['suggest'] == [int(color[i:i+2],16)/255 for i in (1,3,5)]
        text = subprocess.run([sys.executable, str(cli), color], cwd=project,
                              env=ENV, capture_output=True, text=True, timeout=15)
        assert text.returncode == r.returncode and not text.stderr
        lines = text.stdout.splitlines()
        assert len(lines) == (1 if color in GOOD else 2), lines
        if color not in GOOD:
            match = re.fullmatch(r'建议改用：(#[0-9A-F]{6})（对黑对比度 [0-9.]+，饱和度 [0-9]+%）', lines[1])
            assert match, lines
            rerun = subprocess.run([sys.executable,str(cli),match[1],'--json'],cwd=project,
                                   env=ENV,capture_output=True,text=True,timeout=10)
            assert rerun.returncode == 0, rerun.stdout
            # 浮点建议属于第一级时，显示出的十六进制也保留该余量。
            tier = run('import brand; print(brand.check(%r))' % data['suggest'], project)
            info = ast.literal_eval(tier.stdout)
            displayed = json.loads(rerun.stdout)
            if 4.8 <= info['contrast_black'] <= 10.5 and info['saturation'] >= .62:
                assert 4.8 <= displayed['contrast_black'] <= 10.5 and displayed['saturation'] >= .62
    print('PASS: JSON 单行/字段/浮点建议；文字建议行；量化后的 12 个建议色保留对应级门槛；退出码不变')
    invalid = subprocess.run([sys.executable,str(cli),'invalid','--json'],cwd=project,
                             env=ENV,capture_output=True,text=True,timeout=10)
    assert invalid.returncode == 1 and len(invalid.stdout.splitlines()) == 1 and not invalid.stderr
    assert json.loads(invalid.stdout)['suggest'] is None
    # 当前标准对全部色相都有解；注入 None，验证未来无解时的 CLI 分支。
    for option in ([], ['--json']):
        code = '''import brand,runpy,sys
brand.suggest=lambda color: None
sys.argv=[%r,'#0000FF']+%r
runpy.run_path(%r,run_name='__main__')
''' % (str(cli),option,str(cli))
        absent = subprocess.run([sys.executable,'-c',code],cwd=project,
                                env=ENV,capture_output=True,text=True,timeout=10)
        assert absent.returncode == 1 and not absent.stderr
        if option:
            assert json.loads(absent.stdout)['suggest'] is None
        else:
            assert absent.stdout.splitlines()[-1] == '这个色相在可用范围内没有对应的颜色'
    print('PASS: 非法输入 JSON 与无解 None 分支')


def readme(project):
    names = ('props.py','props2.py','boss2.py','bot_v2.py',
             'day_ui.py','day_ui2.py','day_moves.py','day_moves2.py')
    lines = (ENGINE / 'README.md').read_text().splitlines()
    for name in names:
        rows = [(i,line) for i,line in enumerate(lines,1) if line.startswith('| `%s` |' % name)]
        assert len(rows)==1 and '可直接用，也可照着写新的' in rows[0][1],name
        assert rows[0][1].count('|')==3,name
        print('%s:%d %s' % ('README.md',rows[0][0],rows[0][1]))
    print('PASS: README 8 个模块各一行，均注明可直接用，也可照着写新的')


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'
    assert mode in ('all', 'privacy', 'imports', 'config', 'colors', 'tools', 'suggestions', 'readme')
    if mode in ('all', 'privacy'):
        privacy()
    if mode == 'privacy':
        return
    with tempfile.TemporaryDirectory(prefix='.port-test-', dir=SKILL / 'selftest') as tmp:
        base = Path(tmp)
        for name, fn in [('imports', imports), ('config', config), ('colors', colors), ('tools', tools_check),
                         ('suggestions', suggestions), ('readme', readme)]:
            if mode in ('all', name):
                project = base / name; project.mkdir()
                fn(project)


if __name__ == '__main__':
    main()
