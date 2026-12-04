"""工程目录与安装目录分开；导入本模块不创建任何文件。"""
import importlib
import os
from pathlib import Path
import shutil
import sys

ENGINE = Path(__file__).resolve().parent
SKILL = ENGINE.parent
PROJECT = Path(os.environ.get('INKLINE_PROJECT') or Path.cwd()).expanduser().resolve()
WORK = PROJECT / 'work'


def blender_bin():
    """按环境变量、macOS 安装位置、PATH 的顺序寻找 Blender。"""
    candidates = [os.environ.get('BLENDER_BIN'),
                  '/Applications/Blender.app/Contents/MacOS/Blender',
                  shutil.which('blender')]
    for candidate in candidates:
        if not candidate:
            continue
        resolved = shutil.which(os.path.expanduser(candidate))
        if resolved:
            return resolved
    raise RuntimeError('找不到 Blender：请安装 Blender（原引擎在 5.2 验证），或用 BLENDER_BIN 指定可执行文件。')


def load_plan(required=False):
    """优先读工程 shots/plan.py；兼容旧工程 shots/min_plan.py。

    只有文件不存在才回退，帧表内部导入错误原样报出。
    """
    for name in ('plan', 'min_plan'):
        if (PROJECT / 'shots' / (name + '.py')).is_file():
            if str(PROJECT) not in sys.path:
                sys.path.insert(0, str(PROJECT))
            return importlib.import_module('shots.' + name)
    if required:
        raise FileNotFoundError('这个功能需要工程内的 shots/plan.py（兼容 shots/min_plan.py）。')
    return None
