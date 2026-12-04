"""品牌色唯一入口。默认浮点值保持旧引擎精度，不从十六进制重算。"""
import colorsys
import json
import math
import os
import re
import sys

from paths import PROJECT, SKILL

DEFAULT_ACCENT = (1.0, 0.42, 0.08)


def parse(color):
    """接受 #RRGGBB、三个 0–1 数值，或表示该数组的 JSON 字符串。"""
    if isinstance(color, str):
        if re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            return tuple(int(color[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        try:
            color = json.loads(color)
        except (ValueError, TypeError):
            raise ValueError('品牌色请写成 #RRGGBB 或三个 0–1 数值的 JSON 数组。') from None
    if not isinstance(color, (list, tuple)) or len(color) != 3:
        raise ValueError('品牌色需要三个 0–1 数值。')
    if any(isinstance(c, bool) or not isinstance(c, (int, float)) or
           not math.isfinite(c) or not 0 <= c <= 1 for c in color):
        raise ValueError('品牌色的三个数值必须是有限的 0–1 数值。')
    return tuple(float(c) for c in color)


def check(color):
    """WCAG sRGB 相对亮度；saturation 为 HSB 饱和度（0–1）。"""
    rgb = parse(color)
    linear = tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
    luminance = sum(c * w for c, w in zip(linear, (0.2126, 0.7152, 0.0722)))
    contrast = (luminance + 0.05) / 0.05
    saturation = colorsys.rgb_to_hsv(*rgb)[1]
    messages = []
    if contrast < 4.5:
        messages.append('太暗')
    if contrast > 11 or saturation < 0.60:
        messages.append('太浅或太接近白')
    return dict(ok=not messages, contrast_black=contrast, saturation=saturation, messages=messages)


def _load():
    if 'INKLINE_ACCENT' in os.environ:
        return parse(os.environ['INKLINE_ACCENT'])
    for path in (PROJECT / 'brand.json', SKILL / 'brand.json'):
        if path.is_file():
            with path.open(encoding='utf-8') as stream:
                data = json.load(stream)
            if not isinstance(data, dict) or 'accent' not in data:
                raise ValueError('brand.json 需要 accent 字段。')
            return parse(data['accent'])
    return DEFAULT_ACCENT


ACCENT = _load()
_CHECK = check(ACCENT)
ON_ACCENT = (0.0, 0.0, 0.0) if _CHECK['contrast_black'] > 8.5 else (1.0, 1.0, 1.0)
if not _CHECK['ok']:
    print('[inkline] 品牌色警告：' + '；'.join(_CHECK['messages']), file=sys.stderr)


def _highlight(legacy):
    # 默认分支直接返回旧元组；不让颜色空间转换引入末位浮点误差。
    if ACCENT == DEFAULT_ACCENT:
        return legacy
    h0, s0, v0 = colorsys.rgb_to_hsv(*DEFAULT_ACCENT)
    h, s, v = colorsys.rgb_to_hsv(*ACCENT)
    ht, st, vt = colorsys.rgb_to_hsv(*legacy)
    return colorsys.hsv_to_rgb((h + ht - h0) % 1.0, min(1.0, s * st / s0), min(1.0, v * vt / v0))


GLOW_HOT = _highlight((1.0, 0.6, 0.22))
HOT = _highlight((1.0, 0.95, 0.86))
BOX_HOT = _highlight((1.0, 0.85, 0.6))
TITLE_HOT = _highlight((1.0, 0.93, 0.80))


def accent_mask(img):
    """不预乘 RGBA 贴图中品牌底的像素；默认严格沿用旧 R/B 判定。"""
    if ACCENT == DEFAULT_ACCENT:
        return (img[..., 3] > 0.5) & (img[..., 0] > 0.6) & (img[..., 2] < 0.45)
    import numpy as np
    return (img[..., 3] > 0.5) & (np.linalg.norm(img[..., :3] - np.asarray(ACCENT), axis=-1) < 0.35)


def suggest(color):
    """保留 HSV 色相，按 RGB 欧氏距离建议最近可用色。

    已可用的输入不动。先找对比度 4.8–10.5、饱和度至少 .62 的色；
    此色相无解才退到 4.5–11、.60。搜索在最佳距离平方与全局下界之差
    不超过 1e-9 时停止，另计浮点舍入。之后为通过精确边界检查，S
    向内移动及重新求解后的 V 额外修正各至多 1e-11；上述搜索精度
    不作为包含这些修正的全函数误差承诺。无可行色返回 None。无色相
    的灰色沿用 colorsys 的约定，按 hue=0 处理。
    """
    rgb = parse(color)
    if check(rgb)['ok']:
        return rgb
    import heapq

    hue, original_s, original_v = colorsys.rgb_to_hsv(*rgb)
    q = tuple(1.0 - c for c in colorsys.hsv_to_rgb(hue, 1.0, 1.0))
    weights = (0.2126, 0.7152, 0.0722)

    def luminance(channels):
        return sum(w * (c / 12.92 if c <= .04045 else
                        ((c + .055) / 1.055) ** 2.4)
                   for c, w in zip(channels, weights))

    def ray(s):
        return tuple(1.0 - s * k for k in q)

    for minimum_s, low, high in ((.62, .19, .475), (.60, .175, .50)):
        if luminance(ray(minimum_s)) < low:
            continue
        # V=1 是每个 S 的最亮点；可行 S 因而是一个连续区间。
        maximum_s = 1.0
        if luminance(ray(1.0)) < low:
            left, right = minimum_s, 1.0
            for _ in range(55):
                middle = (left + right) / 2
                if luminance(ray(middle)) >= low:
                    left = middle
                else:
                    right = middle
            maximum_s = left

        def evaluate(s):
            direction = ray(s)
            left, right = 0.0, 1.0
            for _ in range(55):
                middle = (left + right) / 2
                if luminance(tuple(middle * c for c in direction)) < low:
                    left = middle
                else:
                    right = middle
            lower_out, lower_in = left, right
            left, right = 0.0, 1.0
            if luminance(direction) <= high:
                left = 1.0
            else:
                for _ in range(55):
                    middle = (left + right) / 2
                    if luminance(tuple(middle * c for c in direction)) <= high:
                        left = middle
                    else:
                        right = middle
            upper_in, upper_out = left, right
            projection = sum(a * b for a, b in zip(rgb, direction)) / sum(c * c for c in direction)
            value = min(upper_in, max(lower_in, projection))
            candidate = tuple(value * c for c in direction)
            distance = sum((a - b) ** 2 for a, b in zip(candidate, rgb))
            return s, lower_out, upper_out, candidate, distance

        def clip(polygon, a, b, limit):
            # (V, V*S) 中的线性半平面；微量放宽只会降低搜索下界。
            limit += 2e-14 * max(1.0, abs(a), abs(b), abs(limit))
            result = []
            for start, end in zip(polygon, polygon[1:] + polygon[:1]):
                ds = a * start[0] + b * start[1] - limit
                de = a * end[0] + b * end[1] - limit
                if ds <= 0:
                    result.append(start)
                if (ds < 0 < de) or (de < 0 < ds):
                    fraction = ds / (ds - de)
                    result.append(tuple(x + fraction * (y - x) for x, y in zip(start, end)))
            return result

        def bound(first, last):
            a, va = first[:2]
            b, vb = last[:2]
            top = last[2]
            polygon = [(va, a * va), (top, a * top),
                       (top, b * top), (va, b * va)]
            lower_a = tuple(va * c for c in ray(a))
            lower_b = tuple(vb * c for c in ray(b))
            # 下亮度曲线的弦位于禁用的凸集内部；排除弦的原点侧。
            # WCAG 在 .04045 的微小跳变不严格凸，跨段时不使用弦。
            if all(max(x, y) <= .04045 or min(x, y) > .04045
                   for x, y in zip(lower_a, lower_b)):
                polygon[-1] = (vb, b * vb)
            bottom_rgb = tuple(va * c for c in ray(b))
            top_rgb = tuple(top * c for c in ray(a))
            if all(y <= .04045 or x > .04045 for x, y in zip(bottom_rgb, top_rgb)):
                # 上亮度曲线的切线半平面包住可行凸集。
                for edge in (first, last):
                    point = tuple(edge[2] * c for c in ray(edge[0]))
                    gradient = tuple(w * (1 / 12.92 if c <= .04045 else
                                         2.4 / 1.055 * ((c + .055) / 1.055) ** 1.4)
                                     for c, w in zip(point, weights))
                    av = sum(gradient)
                    at = -sum(g * k for g, k in zip(gradient, q))
                    limit = high - luminance(point) + sum(g * c for g, c in zip(gradient, point))
                    polygon = clip(polygon, av, at, limit)
            if not polygon:
                return 0.0  # 舍入导致的退化不用于排除区间。
            original = (original_v, original_v * original_s)
            edges = list(zip(polygon, polygon[1:] + polygon[:1]))
            origin = polygon[0]
            area = sum((start[0] - origin[0]) * (end[1] - origin[1]) -
                       (start[1] - origin[1]) * (end[0] - origin[0])
                       for start, end in edges)
            if area > 1e-24 and all(
                    (end[0] - start[0]) * (original[1] - start[1]) -
                    (end[1] - start[1]) * (original[0] - start[0]) >=
                    -1e-14 * math.hypot(end[0] - start[0], end[1] - start[1])
                    for start, end in edges):
                return 0.0
            result = float('inf')
            points = [tuple(v - t * k for k in q) for v, t in polygon]
            for start, end in zip(points, points[1:] + points[:1]):
                delta = tuple(y - x for x, y in zip(start, end))
                length = sum(c * c for c in delta)
                fraction = (sum((c - x) * d for c, x, d in zip(rgb, start, delta)) / length
                            if length else 0.0)
                fraction = min(1.0, max(0.0, fraction))
                result = min(result, sum((x + fraction * d - c) ** 2
                                         for x, d, c in zip(start, delta, rgb)))
            return max(0.0, result - 2e-13)

        first, last = evaluate(minimum_s), evaluate(maximum_s)
        best = min((first, last), key=lambda item: item[4])
        pending = [(bound(first, last), 0, first, last)]
        serial = 0
        while pending and best[4] - pending[0][0] > 1e-9:
            _, _, first, last = heapq.heappop(pending)
            middle_s = (first[0] + last[0]) / 2
            if middle_s in (first[0], last[0]):
                continue
            middle = evaluate(middle_s)
            if middle[4] < best[4]:
                best = middle
            for begin, end in ((first, middle), (middle, last)):
                lower = bound(begin, end)
                if lower < best[4]:
                    serial += 1
                    heapq.heappush(pending, (lower, serial, begin, end))
        candidate = best[3]
        def tier_ok(value):
            result = check(value)
            return (result['ok'] and result['saturation'] >= minimum_s and
                    low * 20 + 1 <= result['contrast_black'] <= high * 20 + 1)

        if tier_ok(candidate):
            return candidate
        # 先将 S 微移到可行区间内部并重新求 V，再修正对比度舍入。
        # 避免同时提高 S/V 时，饱和度增量反而把亮度推到下限之外。
        for epsilon in (1e-12, 1e-11):
            padding = min(epsilon, (maximum_s - minimum_s) / 4)
            s = min(maximum_s - padding, max(minimum_s + padding, best[0]))
            candidate = evaluate(s)[3]
            contrast = check(candidate)['contrast_black']
            v = max(candidate)
            if contrast < low * 20 + 1:
                v = min(1.0, v + epsilon)
            elif contrast > high * 20 + 1:
                v = max(0.0, v - epsilon)
            candidate = tuple(v * c for c in ray(s))
            if tier_ok(candidate):
                return candidate
        return None
    return None
