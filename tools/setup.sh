#!/bin/sh
# 本脚本会联网安装 requirements；执行前由使用者确认网络和安装环境。
set -eu
SKILL=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PROJECT=''
RUN_TEST=0
for arg in "$@"; do
    case "$arg" in
        --test) RUN_TEST=1 ;;
        --help|-h) echo '用法：setup.sh [工程目录] [--test]'; exit 0 ;;
        --*) echo "未知选项：$arg" >&2; exit 1 ;;
        *)
            if [ -n "$PROJECT" ]; then echo '只接受一个工程目录。' >&2; exit 1; fi
            PROJECT=$arg ;;
    esac
done
PROJECT=${PROJECT:-.}
mkdir -p "$PROJECT"
PROJECT=$(CDPATH= cd -- "$PROJECT" && pwd)
"${PYTHON:-python3}" -m venv "$PROJECT/.venv"
PY="$PROJECT/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="$PROJECT/.venv/Scripts/python.exe"; fi
"$PY" -m pip install -r "$SKILL/requirements.txt"
export INKLINE_PROJECT="$PROJECT"
"$PY" - "$SKILL" <<'PY'
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(sys.argv[1]) / 'engine'))
from paths import blender_bin
try:
    blender_bin()
except RuntimeError as ex:
    raise SystemExit(str(ex)) from None
if not shutil.which('ffmpeg'):
    raise SystemExit('找不到 ffmpeg：请安装并加入 PATH，再重新运行 setup.sh。')
print('Blender、ffmpeg 检查通过；原引擎验证版本为 Blender 5.2。')
PY
if [ "$RUN_TEST" = 1 ]; then
    # 用工程的 Python 跑技能自检，缓存放工程 work 下，不污染技能安装目录。
    "$PY" - "$SKILL" "$PROJECT" <<'PY'
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
skill, project = map(Path, sys.argv[1:])
work = project / 'work'
work.mkdir(exist_ok=True)
probe = Path(tempfile.mkdtemp(prefix='inkline-selftest-', dir=work))
shutil.copytree(skill / 'selftest' / 'shots', probe / 'shots')
env = dict(os.environ, INKLINE_PROJECT=str(probe), PYTHONDONTWRITEBYTECODE='1')
subprocess.run([sys.executable, str(skill / 'engine' / 'run.py'), 'still', 'T00', '0', '--half'],
               cwd=probe, env=env, check=True)
print('自检 PNG：', probe / 'work' / 'stills' / 'T00_0000.png')
PY
fi
echo '环境准备完成。'
