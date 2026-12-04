#!/usr/bin/env python3
"""检查品牌色：输出对比度、饱和度与结论，返回 0（可用）/1（不可用）。"""
import argparse
import contextlib
import io
import itertools
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))


def _suggest_hex(rgb, check):
    """就近量化为仍可用的 8 位颜色，避免边界值四舍五入后跌出范围。"""
    if rgb is None:
        return None
    info = check(rgb)
    first_tier = 4.8 <= info['contrast_black'] <= 10.5 and info['saturation'] >= 0.62

    def usable(candidate):
        value = check(tuple(c / 255.0 for c in candidate))
        if first_tier:
            return 4.8 <= value['contrast_black'] <= 10.5 and value['saturation'] >= 0.62
        return value['ok']

    rounded = tuple(round(c * 255) for c in rgb)
    if usable(rounded):
        return '#%02X%02X%02X' % rounded
    # 两级边界离散化时，先看每通道相邻一个字节，再按需扩大。
    for radius in (1, 2, 4):
        choices = [range(max(0, c - radius), min(255, c + radius) + 1) for c in rounded]
        candidates = [c for c in itertools.product(*choices) if usable(c)]
        if candidates:
            nearest = min(candidates, key=lambda c: sum((v / 255.0 - r) ** 2 for v, r in zip(c, rgb)))
            return '#%02X%02X%02X' % nearest
    raise ValueError('建议色无法转换成可用的十六进制颜色，请使用 --json 的浮点建议值。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('color', help='#RRGGBB，或三个 0–1 数值的 JSON 数组')
    parser.add_argument('--json', action='store_true', help='输出一行 JSON；suggest 为 RGB 浮点数组或 null')
    args = parser.parse_args()
    try:
        # 检查的是命令行候选色，不读取当前工程里可能尚未修好的配置。
        os.environ['INKLINE_ACCENT'] = args.color
        with contextlib.redirect_stderr(io.StringIO()):
            from brand import check, suggest
        result = check(args.color)
        recommended = suggest(args.color)
    except ValueError as ex:
        if args.json:
            print(json.dumps(dict(contrast_black=None, saturation=None, ok=False,
                                  verdict=str(ex), suggest=None), ensure_ascii=False))
        else:
            print(str(ex), file=sys.stderr)
        return 1
    if result['ok']:
        verdict = '可用但徽章字换黑' if result['contrast_black'] > 8.5 else '可用'
    else:
        verdict = '；'.join(result['messages'])
    if args.json:
        print(json.dumps(dict(contrast_black=result['contrast_black'], saturation=result['saturation'],
                              ok=result['ok'], verdict=verdict, suggest=recommended), ensure_ascii=False))
    else:
        print('对黑对比度：%.4f | 饱和度：%.2f%% | %s' %
              (result['contrast_black'], result['saturation'] * 100, verdict))
        if not result['ok']:
            if recommended is None:
                print('这个色相在可用范围内没有对应的颜色')
            else:
                color_hex = _suggest_hex(recommended, check)
                suggested = check(color_hex)
                print('建议改用：%s（对黑对比度 %.2f，饱和度 %.0f%%）' %
                      (color_hex, suggested['contrast_black'], suggested['saturation'] * 100))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
