#!/usr/bin/env python3
"""复制 example 为新工程；没有 example 时建立空骨架。
目标可不存在、为空目录或仅含 .venv；保留 .venv，不覆盖已有文件。
"""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import sys

SKILL = Path(__file__).resolve().parents[1]


def launcher(project):
    # 记录安装位置的相对路径，不把生成机器的私人目录写进脚本。
    relative_home = shlex.quote(os.path.relpath(SKILL, project))
    return '''#!/bin/sh
set -eu
PROJECT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -n "${INKLINE_HOME:-}" ]; then
    SKILL=$INKLINE_HOME
else
    SKILL="$PROJECT"/''' + relative_home + '''
fi
SKILL=$(CDPATH= cd -- "$SKILL" && pwd)
PY="$PROJECT/.venv/bin/python"
if [ ! -x "$PY" ]; then
    PY="$PROJECT/.venv/Scripts/python.exe"
fi
if [ ! -x "$PY" ]; then
    echo "工程尚未安装 Python 环境，请运行技能 tools/setup.sh 并传入工程目录。" >&2
    exit 1
fi
export INKLINE_PROJECT="$PROJECT"
cd -- "$PROJECT"
exec "$PY" "$SKILL/engine/run.py" "$@"
'''


def create(project):
    project = Path(project).expanduser().resolve()
    if project.exists() and (not project.is_dir() or any(p.name != '.venv' for p in project.iterdir())):
        raise FileExistsError('目录里已有文件，不会覆盖；请使用空目录或只有 .venv 的目录。')
    example = SKILL / 'example'
    if example.is_dir():
        shutil.copytree(example, project, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('.venv', '__pycache__', '*.pyc', 'work', '.git'))
    else:
        project.mkdir(parents=True, exist_ok=True)
    (project / 'shots').mkdir(exist_ok=True)
    init = project / 'shots' / '__init__.py'
    if not init.exists():
        init.write_text('ORDER = []\n', encoding='utf-8')
    (project / 'work').mkdir(exist_ok=True)
    (project / 'fonts').mkdir(exist_ok=True)
    if not (project / 'brand.json').exists():
        shutil.copyfile(SKILL / 'brand.json', project / 'brand.json')
    ink = project / 'ink'
    ink.write_text(launcher(project), encoding='utf-8')
    ink.chmod(0o755)
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    args = parser.parse_args()
    try:
        project = create(args.directory)
    except (OSError, ValueError) as ex:
        print('创建失败：' + str(ex), file=sys.stderr)
        return 1
    shots = sorted(p for p in (project / 'shots').glob('*.py') if p.name != '__init__.py')
    if shots:
        print('新工程已创建。安装环境后，在工程目录运行 ./ink still <镜头名> 0 --half。')
    else:
        print('空工程已创建（尚无 example）。请先在 shots/ 编写镜头，再安装环境并运行 ./ink。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
