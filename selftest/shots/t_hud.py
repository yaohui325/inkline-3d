"""演示镜头：把 over.py（界面和上屏的字）的每一种元素按时间演一遍，96 帧。
场景直接借 t00（定格冲刺 + 一只怪，镜头缓慢横移），只用来看界面，不进正片。字都是占位内容。

时间表（帧）——同一块画面上的东西错开，不叠在一起
  0–20   片名卡「柿子闯关」（画面下部）          21–42  关卡牌「第 1 关 · 选题荒原」（画面下部，片名退完才进）
  22–    玩家状态牌（带「当前/上限」血量；52 挨打掉血，81 经验涨满，86 升到 8 级）
  26–68  打字机任务说明                        40–62  Boss 登场大字「空白页」（画面中段）
  44–    Boss 血条（61 / 64 / 67 / 70 四下掉血）
  58–78  技能横幅「/daily-create」（画面最下）   60–77  拟声字「斩」
  61–83  伤害数字（67 暴击，每个停 14 帧）、连击数（最后一击后停 10 帧）
  68–87  「+120 EXP」飞进状态牌                 84–    LEVEL UP（86 砸下；放射线绕开主角）
"""
import numpy as np
import over as O
import shots.t00 as T0

FRAMES = 96
MON = np.array((2.7, .25, 1.0))                     # t00 里怪的中心
HIT = MON + np.array((-.35, -.85, .10))             # 怪朝镜头那一面：伤害数字钉在这里
HITS = [61, 64, 67, 70]
LV = 84                                             # LEVEL UP 出现的帧（第 2 帧砸下）


def build(ctx):
    # 借 t00 的场景：临时把它的帧数改成 96 再搭（t00.py 本身不动）
    old = T0.FRAMES
    T0.FRAMES = FRAMES
    try:
        pk = T0.build(ctx)
    finally:
        T0.FRAMES = old
    assert pk.F == FRAMES, 't00.build 没有按 FRAMES 搭帧数'
    return pk


def draw(ctx, f, P, cv):
    cfg = dict(T0.draw(ctx, f, P, cv) or {})
    O.corners(cv, f)
    # 开场：片名 → 关卡牌，都放在画面下部的空地面上（主角的头和身子在左上，t00 里头在 (0.32, 0.20)）
    O.title_card(cv, f + 2, '柿子闯关', sub='SHIZI QUEST', xy=(0.5, 0.66), stagger=2, sweep_at=8, hold=14)
    O.stage_card(cv, f - 21, '第 1 关', '选题荒原', sub='STAGE 01', hold=6, y=0.70)
    # 常驻：玩家状态牌、任务说明、Boss 血条
    c0 = 22
    O.status_card(cv, f - c0, name='柿子', level=[(0, 7), (LV + 2 - c0, 8)], hp=[(0, .92), (30, .64)], hp_max=1200,
                  exp=[(0, .35), (81 - c0, 1.0, 4), (LV + 2 - c0, 0.0, 0), (LV + 4 - c0, .18)])
    O.typewriter(cv, f - 26, '任务：写出今天的第一篇稿子', xy=(0.022, 0.215), cps=1.0, hold=36)
    O.boss_intro(cv, f - 40, '空白页', title='第 1 关 · 守关者', side='right', hold=8, y=0.48)
    O.boss_bar(cv, f - 44, '空白页', title='选题荒原 · 守关者',
               hp=[(0, 1.0)] + [(h - 44, v) for h, v in zip(HITS, (.86, .74, .47, .38))])
    # 战斗：技能 → 斩 → 伤害数字 + 连击 → 经验
    O.skill_banner(cv, f - 58, '/daily-create', label='SKILL', side='left', y=0.81, hold=8)
    tip = np.array(ctx.extra['tip'][f])
    O.sfx(cv, f - 60, '斩', pos=tip + np.array((-.57, 0, -.35)), size=240, angle=-12, hold=12)
    for i, h in enumerate(HITS):
        crit = (h == 67)
        O.damage(cv, f - h, (512 if crit else (128, 96, 0, 77)[i]), pos=HIT, crit=crit, offset=O.scatter(i, seed=2), life=14)
    O.combo(cv, f - HITS[0], [h - HITS[0] for h in HITS], xy=(0.90, 0.70), linger=10)
    O.exp_gain(cv, f - 68, 120, pos=MON + np.array((-1.0, -.9, -.3)), fly_at=4, fly_dur=9)
    # 升级：字放在主角右上方（压在枪和怪身上，不压主角的头和身子），放射线和冲击环绕开主角
    cfg.update(O.level_up(cv, f - LV, sub='Lv.7 → Lv.8', xy=(0.66, 0.31), size=250, hold=30))
    return cfg
