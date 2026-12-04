"""物体编号和上墨样式的总登记表。编号相同的物体之间不画分界线。

编号段（各模块只在自己的段里取号，样式写在各自模块的 STYLES 里，用 ids.register(pk, STYLES) 登记）：
   1        地面
   2 – 19   主角（hero.py）
  20 – 29   特效里要上墨的东西：烟团、碎块（fx.py）
  30 – 49   场地（stage.py）
  50 – 89   怪物和同伴（mobs.py）
  90 – 99   镜头里临时用的
样式字段见 ink.py 的 STYLE_DEFAULT：fill（tone / black / accent / white / floor / none / smoke 烟团 / stone 石头建筑）、
outline、crease、hatch（排线角度）、t_lit / t_mid（到这里主排线铺满、开始交叉）/ t_dark、line_k（线宽倍数）、hatch_k（排线密度倍数）。
"""
FLOOR = 1
BASE = {FLOOR: dict(name='地面', fill='floor', outline=0, crease=0)}


def register(pk, styles):
    for i, s in styles.items():
        pk.style(i, **s)


def apply_base(pk):
    register(pk, BASE)
