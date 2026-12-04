"""不能直接跑：53 秒版（依赖未分发的 shots/min_plan.py）旧片配乐编排，只读样板。

镜头帧表、配乐段落、卡点与导出设置仍绑定旧片；原片工程不随技能分发。
复用函数请 import engine/audio.py 或 engine/audio_day.py；新片另写自己的编排。
"""
if __name__ == "__main__":
    raise SystemExit("不能直接跑：这是旧片配乐的只读样板，请为新工程编写自己的时间线。")

import argparse
import json
import math
import subprocess
import sys
import tempfile
import zlib
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True           # 不往 engine/、shots/ 的 __pycache__ 里留缓存

import numpy as np                       # noqa: E402
from scipy import signal                 # noqa: E402
from scipy.io import wavfile             # noqa: E402

HERE = Path(__file__).resolve().parents[1] / "engine"
sys.path.insert(0, str(HERE))
from paths import PROJECT, WORK
ROOT = PROJECT
sys.path.insert(0, str(PROJECT / "shots"))
import audio as A                        # noqa: E402  旧片合成脚本：只借函数
import audio_day as D                    # noqa: E402  16 秒版音效：只借函数
import min_plan as P                     # noqa: E402  1 分钟版总表：帧号唯一来源

# ════════════════════════════════════════════════════════════════════════
# 基础常量
# ════════════════════════════════════════════════════════════════════════
FPS = P.FPS                              # 24：故事帧的帧率。卡点、配乐网格、镜头里的帧号都是故事帧，提速不改它们；
                                         # 「故事秒」（分镜里段内第几秒）换帧仍乘它
TOTAL_FRAMES = P.TOTAL                   # 1464 个故事帧
SR = 48000
# 12-03 提速 8/7：时间基换成成片——每个故事帧 1750 个采样点（原速 2000）。MIN_SPEED=1 时回到原速，逐采样点和提速前一样。
SPEED = P.SPEED                          # 8/7 ≈ 1.143（MIN_SPEED=1 时 1.0）
SPF = SR * P.SPEED_DEN // (FPS * P.SPEED_NUM)   # 每个故事帧几个采样点：1750（原速 2000）
assert SPF * FPS * P.SPEED_NUM == SR * P.SPEED_DEN
SFPS = SR / SPF                          # 成片里每秒走几个故事帧：27.43（原速 24.0）。「几帧 → 成片里几秒」一律除以它，「真实秒 → 几帧」乘它
OUT_SPF = SR // FPS                      # 成片仍是 24 帧每秒：每个成片帧 2000 个采样点
K_OUT = SPF / OUT_SPF                    # 1 个故事帧 = 几个成片帧：0.875 = 7/8（原速 1.0）
N = TOTAL_FRAMES * SPF                   # 2 562 000 个采样点 = 53.375 秒 = 1281 个成片帧（原速 2 928 000）
assert N == P.OUT_TOTAL * OUT_SPF, (N, P.OUT_TOTAL)


def NV(sec):
    """配乐里直接写成秒数的「音符时值」（按住多久：铜管、电钢琴、软低音、贝斯、方波……当初按 120 BPM 的拍长定的）：跟着拍子缩短。
    只缩「按住多久」；起音、释音、衰减这些包络常数，拨弦 / 音乐盒 / 鼓这类自己衰减的乐器的长度，都保持真实秒数。原速时原样返回。"""
    return sec * K_OUT
OUT = WORK / "audio_min"
SEED = 20261204
TARGET_LUFS = -14.0
CEILING_DBTP = -1.5                      # 限幅上限（真峰值）；交付线是 −1 dBFS
MUSIC_IN_SCORE = 0.5                     # 混音里配乐相对音效的比例
BOOM_SAT = 0.35                          # 连环爆软饱和的拐点（相对它自己的峰值）
BOOM_GAIN = 1.75                         # 饱和后的连环爆音量
BOOM_TAIL = 0.22                         # 第六声「叮」那一帧起，连环爆尾巴留多少（≈ −13 dB）
BOSS_MINOR = True                        # 第 7 段大怪：主旋律换成 C 小调（False = 和别段一样 C 大调，只换配器）
DONG_LAG = 0                             # 木头「咚」比时间牌冒出的那一帧晚几帧。原来是 1（「叮」「咚」只隔 1–2 帧，晚 1 帧好分开）；
                                         # 12-02 总表把第 2–5 格「叮」提前 5 帧、两声隔开约 0.25 秒以后改回 0，和总表「咚在牌子第 0 帧」一致
DING_NOTES = (84, 86, 88, 91, 93, 96)    # 六格「叮」：C6 D6 E6 G6 A6 C7，一格比一格高
DOMINO_PITCH = (1.25, 1.4, 1.55)         # 第 8 段三只倒下的「嗒」：一只比一只高（核对时按这个音高找）
WORK_BEAT = 12.0                         # 第 2 段配乐每拍几帧（120 BPM）；五连盖吸在它的 16 分音符格上
BEAT = 12.0                              # 12-03 起全片配乐只有一个网格：每拍 12 帧（120 BPM），原点 = 第 0 帧；1464 帧 = 122 拍
SEG_GAIN = {"scan": 2.0, "set": 1.5, "evening": 1.8}   # 这几段配乐整段抬多少（倍数）：拨奏 / 片场 / 爵士乐器本身轻

T, lp, hp, bp, vfilt = A.T, A.lp, A.hp, A.bp, A.vfilt
gsin, saw, pulse, modal = A.gsin, A.saw, A.pulse, A.modal
edge, st, balance, normalize, unit_rms, mtof = A.edge, A.st, A.balance, A.normalize, A.unit_rms, A.mtof


def R(name):
    """每个声音用自己名字派生的固定种子：和生成顺序无关，两次运行完全一致。"""
    return np.random.default_rng([SEED, zlib.crc32(("min:" + name).encode("utf-8"))])


def secs(f0, f1):
    """从第 f0 帧到第 f1 帧（故事帧）在成片里是几秒：跟画面绑的声音长度（「从这一帧响到那一帧」）都用它。"""
    return round((f1 - f0) / SFPS, 6)


# ════════════════════════════════════════════════════════════════════════
# 卡点表：全片帧号。全部从 min_plan 取；BEATS 只给区间的，按区间算（注释「我定的」）。
# ════════════════════════════════════════════════════════════════════════
def _beat(seg, off):
    """min_plan.BEATS 里第 seg 段、段内第 off 秒那一拍的全片帧号。off 照 BEATS 原样写：数 / (起, 止) / [几个]。"""
    hits = [b["gf"] for b in P.BEATS if b["seg"] == seg and b["off"] == off]
    if not hits:
        raise KeyError(f"min_plan.BEATS 里没有第 {seg} 段 {off!r} 这一拍")
    return hits[0]


def _snap(f, origin, step):
    return origin + step * round((f - origin) / step)


SIGN = {s: f for s, _txt, f, _sink, _pos in P.SIGNS}          # 段 → 时间牌冒出的帧（SIGNS）
SIGN_EYE = {s: pos == "eye" for s, _txt, _f, _sink, pos in P.SIGNS}

# 第 2 段五连盖：BEATS 给的是区间 (4.7, 7.0) 秒；第一下吸到配乐的 16 分音符格上，最后一下就是区间终点，
# 间隔 6、5、4、3 个 16 分音符（18、15、12、9 帧），越来越快
_RUN = _beat("2", (4.7, 7.0))
_RUN0 = int(_snap(_RUN[0], SIGN["2"], WORK_BEAT / 4))
STAMP_RUN = tuple(int(_RUN0 + WORK_BEAT / 4 * s) for s in np.cumsum((0, 6, 5, 4, 3)))
assert STAMP_RUN[-1] == _RUN[1] and STAMP_RUN[0] >= _RUN[0], (STAMP_RUN, _RUN)

_HEAD = _beat("6", 3.6)
_RAIN = tuple(int(f) for f in _beat("6", 2.6) + np.cumsum((0, 6, 5, 5, 4, 4, 3, 3, 3, 3, 3)) if f != _HEAD)
_STEP_A, _STEP_B = _beat("3", 3.9), _beat("3", 4.8)
_SHAKE = _beat("9", (2.8, 4.0))

CUE = {
    # ── 全片：时间牌、任务栏（左上）
    "signs": tuple(SIGN.values()),                                # 7 块时间牌冒出的帧 ← SIGNS
    "dongs": tuple(f + DONG_LAG for f in SIGN.values()),          # 木头「咚」（牌子冒出那一帧 + DONG_LAG）
    "tb_slam": P.TB_SLAM,                                         # 任务栏「哐」砸进来；四双眼睛同一帧睁开 ← TB_SLAM
    "fly": tuple(P.TB_FLY_START),                                 # 「妥」印起飞（很轻的一声「咻」）← TB_FLY_START
    "dings": tuple(P.TB_DING),                                    # 第 1–6 格亮起「叮」 ← TB_DING
    "tb_blink6": P.TB_BLINK6,                                     # 第六格闪两下：不出声（核对表里查「没有声音」）← TB_BLINK6
    "tb_flash_all": P.TB_FLASH_ALL,                               # 六格一起闪 ← TB_FLASH_ALL
    # ── T 片头牌
    "snore_first": _beat("T", 0.0) - 5,                           # 第一口呼噜从 −5 帧起：第 0 帧时已经吸到一半（片头之前那 5 帧不存在）
    "title_fall": _beat("T", 0.0),                                # 木牌已经在往下砸：风声
    "title_boom": _beat("T", 0.2),                                # 「轰」+ 水花
    "lip_smack": _beat("T", (0.6, 1.5))[0] + 3,                   # 咂咂嘴（我加的，很轻；区间起点 + 3 帧）
    "roll_over": sum(_beat("T", (0.6, 1.5))) / 2,                 # 翻身抱枕头：一点水声（区间中点）
    "alarm_off": _beat("T", 1.7),                                 # 闹钟铃先从画外进来（闷、远）
    "title_sink": _beat("T", 2.1),                                # 木牌沉回水里
    # ── 1 早上 7:00 · 闹钟
    "clock_pop1": _beat("1", 0.0),                                # 闹钟冒出来：铃声由闷变清楚
    "raise1": _beat("1", 0.5),                                    # 抬杖
    "smash1": _beat("1", 0.7),                                    # 一杖砸下：铃声戛然而止
    "quiet1": _beat("1", (0.8, 1.3)),                             # 安静：一口短呼噜
    "clock_pop2": _beat("1", 1.3),                                # 又冒出来：铃更响
    "smash2": _beat("1", 1.7),                                    # 两手重砸：铃声戛然而止 + 被弹坐起来
    "bots_fly": _beat("1", 1.8),                                  # 三只被震上半空
    "bots_land": tuple(_beat("1", 1.8) + 10 + 0.8 * k for k in range(3)),   # 落回来（我定的：起飞后 10 帧）
    "stand": _beat("1", 2.3),                                     # 闭着眼站起来
    "sleepwalk": _beat("1", 2.6),                                 # 三只梦游飘过来
    "staff_plant": _beat("1", 3.8),                               # 杖往水里一戳
    # ── 2 上午 9:00 · 回消息、改稿
    "phone_pop": _beat("2", 0.3),                                 # 手机冒出来，嗡嗡震到被盖
    "stamp_phone": _beat("2", 1.2),                               # 盖章「啪」
    "phones2": _beat("2", 1.8),                                   # 又冒两台
    "massage": _beat("2", 2.0),                                   # 两只扑上去，被震成按摩椅
    "stamps_pair": tuple(_beat("2", [3.1, 3.35])),                # 「啪」「啪」把手机从它俩屁股底下盖掉
    "paper_pop": _beat("2", 4.0),                                 # 一摞稿纸冒出来
    "stamp_run": STAMP_RUN,                                       # 五连盖（我定的，见上）
    "bigbot_pat": _beat("2", 7.1),                                # 大号拍拍胸脯
    "tower": (_beat("2", 7.4), _beat("2", 7.4) + round(0.5 * FPS)),   # 纸塔「嗖」把大号顶上天，0.5 秒后飞出画面
    "stamp_tower": _beat("2", 8.0),                               # 盖在纸塔脚下，纸塔哗啦塌回水里
    # ── 3 中午 12:00 · 本人扫码
    "qr_rise": _beat("3", 0.2),                                   # 二维码牌从水里升起
    "beep_small": _beat("3", 1.4),                                # 小号：「哔—」
    "beep_mid": _beat("3", 1.9),                                  # 中号：「哔—」
    "fall_whistle": (_beat("3", 2.2), _beat("3", 2.6)),           # 「咻——」下坠哨音
    "beep_big": _beat("3", 2.6),                                  # 大号砸中：「哔哔哔」
    "sit_row": _beat("3", 3.1),                                   # 一屁股坐成一排
    "look_back": _beat("3", (3.3, 3.9))[0],                       # 齐刷刷回头（一下很轻的「唰」，我加的）
    "music_stop3": _beat("3", 3.9),                               # 配乐停（他走过去）
    "steps3": (_STEP_A + (_STEP_B - _STEP_A) * 0.25, _STEP_A + (_STEP_B - _STEP_A) * 0.62),   # 两步（我定的：区间 1/4 和 5/8 处）
    "scan_ok": _beat("3", 4.8),                                   # 「滴」
    "stamp_qr": _beat("3", 5.1),                                  # 盖章「妥」，配乐接回
    # ── 4 下午 3:00 · 拍摄
    "cam_rise": _beat("4", 0.125),                                # 摄像机连三脚架从水里升起
    "clacks": (_beat("4", 1.0), _beat("4", 3.08), _beat("4", 5.08), _beat("4", 8.0)),   # 场记板「咔」四次（12-02 返修：每条前一个 0.5 秒近景）
    "bigbot_wave": _beat("4", 1.54),                              # 大号从他身后探出来
    "bonk": _beat("4", 2.08),                                     # 反手敲下去「梆」
    "gust": _beat("4", 3.62),                                     # 中号一吹，披风罩住脑袋
    "hero_music": _beat("4", 5.08),                               # 英雄配乐起
    "rec_off": _beat("4", 6.33),                                  # 录制灯灭「嘟——」，配乐降调拖停
    "turn_head": _beat("4", 7.0),                                 # 慢慢转头（一声很轻的「吱」，我加的）
    "stamp_cam": _beat("4", 7.5),                                 # 一章盖在摄像机上「啪」，配乐接回
    "stamp_board": _beat("4", 8.29),                              # 场记板也盖进水里「啪」
    # ── 5 傍晚 6:00 · 甲方「在吗」
    "yawns": tuple(_beat("5", 0.2) + 3 * k for k in range(3)),    # 三只打哈欠（电子「呜~」，我加的）
    "msg1": _beat("5", 0.8),                                      # 「嘀嘀」，气泡浮上来
    "sink5": _beat("5", (1.6, 2.2)),                              # 一起慢慢沉进水里（配乐跟着闷住）
    "tail_taps": tuple(_beat("5", 2.4) + 6 * k for k in range(3)),   # 尾巴点三根天线（我定的：每 6 帧一下）
    "msg2": _beat("5", 3.5),                                      # 「嘀嘀」，胀大一倍
    "msg3": _beat("5", 4.2),                                      # 「嘀嘀嘀嘀」，胀到半个画面
    "pop_big": _beat("5", 5.0),                                   # 蹿出来一章盖破：巨大的「啵」
    "drip": _beat("5", (5.6, 6.0)),                               # 浑身滴水，安静
    "msg_tiny": _beat("5", 6.0),                                  # 又尖又小的「嘀」
    "flick": _beat("5", 6.8),                                     # 一甩弹掉「啵」
    # ── 6 晚上 9:00 · AI 新工具学不完
    "ai_box": _beat("6", 0.3),                                    # AI 盒子从天上砸下来
    "lids": tuple(float(x) for x in np.linspace(*_beat("6", (0.7, 2.0)), 4)[:3]),   # 掀三层「嗒」（我定的：区间等分）
    "two_boxes": (_beat("6", 2.0), _beat("6", 2.0) + 3),          # 旁边又掉下两个
    "box_rain": _RAIN,                                            # 盒子雨落地，一声声叠起来（我定的）
    "head_bonk": _HEAD,                                           # 一个盒子砸在他头上
    "lid_again": _beat("6", 4.3),                                 # 手伸出去还在掀盖「嗒」
    "antenna": _beat("6", 4.8),                                   # 一根天线无力地摇了摇
    "pile_shake": _beat("6", (5.9, 6.9)),                         # 盒子堆开始抖，往上长
    # ── 7 合体大怪
    "pop_out": _beat("7", 0.0),                                   # 盒子堆把他顶出来
    "bots_pop": tuple(_beat("7", [0.1, 0.25, 0.4])),              # 三只「噗」「噗」「噗」
    "build": (_beat("7", 0.6), _beat("7", 1.0), _beat("7", 1.4), _beat("7", 1.8)),   # 拼装四下：嗡 / 哗 / 滴 / 嗡 + 哐
    "reveal": _beat("7", (2.2, 3.0)),                             # 亮相
    "roar": _beat("7", 3.0),                                      # 吼出满屏「在吗」
    "scramble": _beat("7", 3.7),                                  # 三只躲到披风后面
    "brow": _beat("7", 4.1),                                      # 眉毛一压
    "dash_out": _beat("7", 4.4),                                  # 他冲出画面（镜头停在三只身上）
    "bots_dive": _beat("7", 4.9) - 4,                             # 三只扎进水里（我定的：盖章前 4 帧）
    "stamp_boss": _beat("7", 4.9),                                # 一章盖在手机脸上，定 4 帧
    "crack": _beat("7", 4.9) + 4,                                 # 定完 4 帧：屏幕裂开、白闪
    "blasts": tuple(float(x) for x in np.linspace(*_beat("7", (5.2, 6.7)), 9)),   # 连环爆 9 下（我定的：区间等分）
    # ── 8 凌晨 1:00 · 升级，倒头就睡
    "level_up": _beat("8", 0.2),                                  # LEVEL UP + 光柱
    "bots_jump": tuple(_beat("8", 0.2) + 2 + 2 * k for k in range(3)),   # 三只从水里蹦出来（我定的）
    "blank": _beat("8", (1.2, 2.0)),                              # 面无表情站着
    "fall_back": _beat("8", 2.7),                                 # 直挺挺往后倒
    "pillow": _beat("8", 2.9),                                    # 枕头「噗」地冒出来（6 帧）
    "body_splash": _beat("8", 2.9) + 6,                           # 头落到枕头上、身子拍水（我定的：枕头冒完那一帧）
    "domino": tuple(_beat("8", [3.1, 3.2, 3.3])),                 # 三只多米诺倒下
    "z8": _beat("8", 3.5),                                        # 「z」：又打呼
    "dream": (_beat("8", 4.0), _beat("8", 4.5)),                  # 梦里盖章两下，很轻的「啪」
    # ── 9 又一天
    "calendar": _beat("9", 0.0),                                  # 日历占满画面（很轻的纸声）
    "corner": _beat("9", 0.2),                                    # 纸角抖一下
    "rip": _beat("9", 0.4),                                       # 撕下飞走「唰」
    "again_text": _beat("9", (0.5, 1.7)),                         # 「又一天」
    "back_sleep": _beat("9", 1.7),                                # 回到片头画面：又打呼
    "alarm3": _beat("9", 1.9),                                    # 闹钟冒出来狂响，一直响到片尾硬切
    "raise9": _beat("9", 2.4),                                    # 杖慢慢举过头顶（配乐开始往上顶）
    "vein": _beat("9", 2.8),                                      # 冒青筋「嘣」
    "shakes": tuple(_SHAKE[0] + (_SHAKE[1] - _SHAKE[0]) * (k + 0.5) / 3 for k in range(3)),   # 在头顶抖三下（我定的：区间三等分的中点）
    "cut": _beat("9", 4.0),                                       # 最后一帧：往下砸的第一帧，之后硬切
}
assert CUE["cut"] == TOTAL_FRAMES - 1
CUE_DEFAULT = dict(CUE)                  # 默认表（没有回填时，最终的 CUE 和它一模一样）
SIGN_DEFAULT = dict(SIGN)


# ════════════════════════════════════════════════════════════════════════
# 镜头回填卡点（12-02 加）
# 写镜头的人在烘焙时把真实事件帧写进 work/min_cues/<镜头名>.json：
#     {"seg": "2", "cues": {"stamp_run": [270, 288, 303, 315, 324], "phone_pop": [163]}}
# 某个卡点名在某一段有回填 → 默认表里落在这一段范围内的这个卡点全部换成回填的帧（排好序）；别的段照旧用默认值。
# 没有这个目录（或目录是空的）时，CUE 和默认表完全一样。配乐表 MUS、时间牌表 SIGN 都从最终的 CUE 重算。
# 有问题的条目（卡点名不认识、个数不对、帧不在这一段里、两个文件撞了……）不用，照旧用默认值，记进 CUE_PROBLEMS；
# 这时 generate() 不出声音、直接报错，--cues 会把问题列出来。
# ════════════════════════════════════════════════════════════════════════
CUE_DIR = WORK / "min_cues"
# 个数可以和默认不一样的卡点（代码里是一个一个遍历的）；其余卡点在这一段回填几个数，必须和默认在这一段有几个一样
CUE_FLEX = frozenset({"box_rain", "lids", "tail_taps", "shakes", "bots_jump", "bots_pop"})
CUE_FIXED = frozenset({"cut"})          # 不接受回填：片尾最后一帧固定是 1463
# 跟着别的卡点走的卡点：子卡点 → (跟着哪个, 怎么算)。只回填了后者、没回填子卡点时，子卡点按同样的差值跟着挪；
# 子卡点自己也回填了的，以它自己的回填为准
CUE_FOLLOW = {
    "dongs": ("signs", lambda c: tuple(f + DONG_LAG for f in c["signs"])),
    "dings": ("fly", lambda c: tuple(f + P.TB_FLY for f in c["fly"])),
    "snore_first": ("title_fall", lambda c: c["title_fall"] - 5),
    "bots_land": ("bots_fly", lambda c: tuple(c["bots_fly"] + 10 + 0.8 * k for k in range(3))),
    "bots_dive": ("stamp_boss", lambda c: c["stamp_boss"] - 4),
    "crack": ("stamp_boss", lambda c: c["stamp_boss"] + 4),
    "body_splash": ("pillow", lambda c: c["pillow"] + 6),
    "bots_jump": ("level_up", lambda c: tuple(c["level_up"] + 2 + 2 * k for k in range(3))),
}
for _k, (_p, _fn) in CUE_FOLLOW.items():
    assert _fn(CUE_DEFAULT) == CUE_DEFAULT[_k], (_k, _fn(CUE_DEFAULT), CUE_DEFAULT[_k])

CUE_SOURCE = {}      # 卡点名 → [(段, 回填文件名), ...]：哪几段用了回填
CUE_FOLLOWED = {}    # 卡点名 → 跟着哪个卡点挪了
CUE_PROBLEMS = []    # 回填里有问题、没用上的条目（中文说明）
CUE_FILES = []       # 读到的回填文件名
CUE_DIR_USED = None  # 这次读的是哪个目录


def cue_seg(f):
    """全片帧号 → 段名（片头之前的算 T，片尾之后的算 9）。"""
    if f < 0:
        return P.ORDER[0]
    if f >= TOTAL_FRAMES:
        return P.ORDER[-1]
    return P.seg_of(f)[0]


def cue_frames(v):
    """卡点的值 → 帧号列表（单个数也变成一项的列表）。"""
    return list(v) if isinstance(v, (tuple, list)) else [v]


def _seg_span(seg):
    """回填帧允许的范围：这一段的第一帧到最后一帧之后那一帧（区间的终点可以正好落在段尾）；片头段往前多放 1 秒。"""
    return P.START[seg] - (FPS if seg == P.ORDER[0] else 0), P.START[seg] + P.FRAMES[seg]


def _num_ok(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _read_backfills(cue_dir, problems, files):
    """读回填目录 → {(卡点名, 段): (帧列表, 文件名)}。有问题的条目记进 problems，不放进结果。"""
    out, clash = {}, set()
    d = Path(cue_dir) if cue_dir is not None else None
    if d is None or not d.is_dir():
        return out
    for p in sorted(d.glob("*.json")):
        files.append(p.name)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            problems.append(f"{p.name}：读不出来（{e}）")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("cues"), dict) or "seg" not in data:
            problems.append(f'{p.name}：格式不对，要写成 {{"seg": "2", "cues": {{"卡点名": [帧号, ...]}}}}')
            continue
        seg = str(data["seg"])
        if seg not in P.START:
            problems.append(f"{p.name}：段名 {data['seg']!r} 不认识（应该是 {'、'.join(P.ORDER)} 之一）")
            continue
        lo, hi = _seg_span(seg)
        for name, val in data["cues"].items():
            where = f"{p.name} 里的「{name}」"
            if name not in CUE_DEFAULT:
                problems.append(f"{where}：没有这个卡点名（卡点名见 work/min_notes/audio_min.md 的卡点表，或跑 --cues）")
                continue
            if name in CUE_FIXED:
                problems.append(f"{where}：这一项固定不变（片尾最后一帧），不接受回填")
                continue
            vals = val if isinstance(val, list) else [val]
            if not vals or not all(_num_ok(x) for x in vals):
                problems.append(f"{where}：要写一串帧号（数字），实际是 {val!r}")
                continue
            bad = [x for x in vals if not lo <= x <= hi]
            if bad:
                problems.append(f"{where}：{bad} 不在第 {seg} 段里（{lo}–{hi} 帧）")
                continue
            n_def = sum(cue_seg(f) == seg for f in cue_frames(CUE_DEFAULT[name]))
            if n_def == 0:
                problems.append(f"{where}：这个卡点默认不在第 {seg} 段（默认是 {CUE_DEFAULT[name]}），要回填请写在它所在那一段的文件里")
                continue
            if name not in CUE_FLEX and len(vals) != n_def:
                problems.append(f"{where}：第 {seg} 段要正好 {n_def} 个数（默认在这一段有 {n_def} 个），实际给了 {len(vals)} 个")
                continue
            key = (name, seg)
            if key in out or key in clash:
                first = out.pop(key, (None, "前面的文件"))[1]
                clash.add(key)
                problems.append(f"{where}：第 {seg} 段的这个卡点 {first} 也回填了，两个文件撞了，两边都不用（照旧用默认值）")
                continue
            out[key] = (list(vals), p.name)
    return out


def _merge(cur, seg, vals):
    """把 cur 里落在第 seg 段的帧换成 vals（排好序）；原来是单个数的还是单个数。"""
    keep = [f for f in cue_frames(cur) if cue_seg(f) != seg]
    merged = sorted(keep + list(vals))
    return tuple(merged) if isinstance(cur, tuple) else merged[0]


def load_cues(cue_dir=CUE_DIR):
    """读回填目录，原地重算 CUE、SIGN、MUS（以及 CUE_SOURCE / CUE_FOLLOWED / CUE_PROBLEMS / CUE_FILES）。返回问题列表。
    import 时自动跑一次（读 work/min_cues）；别的脚本在镜头烘焙完以后想刷新，可以再调一次。"""
    global CUE_DIR_USED
    problems, files = [], []
    fills = _read_backfills(cue_dir, problems, files)
    table = dict(CUE_DEFAULT)
    source = {}
    for kids in (False, True):                       # 先回填普通卡点 → 子卡点跟着挪 → 再回填子卡点（它自己的回填优先）
        if kids:
            followed = {}
            for child, (parent, fn) in CUE_FOLLOW.items():
                if parent in source:
                    table[child] = fn(table)
                    followed[child] = parent
        for (name, seg), (vals, fname) in sorted(fills.items()):
            if (name in CUE_FOLLOW) == kids:
                table[name] = _merge(table[name], seg, vals)
                source.setdefault(name, []).append((seg, fname))
    assert table["cut"] == TOTAL_FRAMES - 1
    CUE.clear()
    CUE.update(table)
    SIGN.clear()
    SIGN.update(zip(SIGN_DEFAULT, CUE["signs"]))
    MUS.clear()
    MUS.update(_mus_table())
    CUE_SOURCE.clear()
    CUE_SOURCE.update(source)
    CUE_FOLLOWED.clear()
    CUE_FOLLOWED.update(followed)
    CUE_PROBLEMS[:] = problems
    CUE_FILES[:] = files
    CUE_DIR_USED = Path(cue_dir) if cue_dir is not None else None
    for msg in problems:
        print(f"[audio_min] 回填卡点有问题，没用上：{msg}", file=sys.stderr)
    return problems

def _mus_table():
    """配乐表（帧号）：从最终卡点表 CUE 和 SIGN 算出来（回填之后重算）。12-03 起全片只有一个网格（每拍 BEAT 帧，原点第 0 帧），
    不再每段一个速度；这里记的是每一块配乐从哪一帧到哪一帧，和几个跟着画面走的点。"""
    s8 = BEAT / 2
    return {
        "grid": (0, BEAT),                                            # 全局网格：(原点帧, 每拍几帧)——全片只有这一个
        "lullaby": (0, CUE["tb_slam"]),                               # 片头 + 第 1 段前半：摇篮曲（半速），第 0 帧 = 主旋律第一拍
        "lullaby_end": CUE["tb_slam"],                                # 任务栏砸下：摇篮曲在这里交叉淡出，白天开始
        "work": (SIGN["2"], SIGN["3"]),                               # 第 2 段：加 8-bit 主奏
        "scan": (SIGN["3"], SIGN["4"]),                               # 第 3 段：换拨奏主奏
        "scan_walk": (CUE["music_stop3"], CUE["stamp_qr"]),           # 他走过去：主奏和底鼓撤掉、整体压低——不停
        "scan_back": CUE["stamp_qr"],                                 # 盖章那一下：「2 3 2 7 1」一串，配乐回到正常
        "set": (SIGN["4"], SIGN["5"]),                                # 第 4 段：片场
        "hero": (s8 * math.ceil(CUE["hero_music"] / s8 - 1e-9), BEAT),   # 英雄配乐：第三下「咔」之后的第一个 8 分音符格
        "tape_stop": (CUE["rec_off"], NV(0.7)),                       # (起点帧, 几秒拖停)：像没电一样降调——全片唯一一处停。
                                                                      # 12-03 提速：1.4 拍 = 0.6125 秒（原速 0.7 秒也是 1.4 拍），
                                                                      # 仍在 rec_off + 16.8 帧（他开始转头那一帧前后）停完
        "set_back": CUE["stamp_cam"],                                 # 盖掉摄像机那一帧接回（网格照走）
        "evening": (SIGN["5"], SIGN["6"], 0.62),                      # 第 5 段：摇摆爵士（后半拍挪到 0.62，正拍不动）
        "underwater": (CUE["sink5"][0], CUE["sink5"][1], CUE["pop_big"]),   # 沉水时整条配乐闷住，蹿出来那一下打开
        "night": (SIGN["6"], CUE["lids"][0]),                         # 第 6 段开头：夜里的长笛（半速）
        "sweet": (CUE["lids"][0], CUE["pop_out"]),                    # 第一下掀盖起突然变甜：钢片琴 + 竖琴
        "warp": CUE["pile_shake"],                                    # 盒子堆抖：甜的那块音高摇晃、往下走调（不变慢）
        "boss_hit": CUE["pop_out"],                                   # 第 7 段：一记重击（配乐不断）
        "boss": (CUE["pop_out"], CUE["level_up"]),                    # 大怪（小调）
        "victory": (CUE["level_up"], CUE["blank"][0]),                # LEVEL UP：「1 3 5 8」这次唱完了
        "blank": (CUE["blank"][0], CUE["fall_back"]),                 # 面无表情：只剩「嘀嗒」和很轻的低音
        "bed": (CUE["fall_back"], CUE["back_sleep"]),                 # 倒下以后：半速，很轻
        "again": CUE["again_text"][0],                                # 「又一天」：音乐盒「1 3 5」
        "lullaby2": (CUE["back_sleep"], CUE["raise9"]),               # 回到片头画面：摇篮曲（同一个网格接着弹，不从头起）
        "riser": (CUE["raise9"], TOTAL_FRAMES),                       # 举杖到片尾：属和弦往上顶，硬切回第 0 帧的 C
    }


MUS = {}
load_cues()                              # import 时读 work/min_cues；没有这个目录 → CUE 就是默认表

# 主旋律（16 拍）：(拍位置, 音级, 拍长)。音级 1 = do（主音）… 7 = si，8 = 高八度 do，0 = 低八度 si
THEME = (
    (0.0, 1, 0.5), (0.5, 3, 0.5), (1.0, 5, 1.0), (2.0, 6, 0.5), (2.5, 5, 0.5), (3.0, 3, 1.0),
    (4.0, 4, 0.5), (4.5, 4, 0.5), (5.0, 3, 0.5), (5.5, 2, 0.5), (6.0, 1, 2.0),
    (8.0, 1, 0.5), (8.5, 3, 0.5), (9.0, 5, 1.0), (10.0, 6, 0.5), (10.5, 5, 0.5), (11.0, 3, 1.0),
    (12.0, 2, 0.5), (12.5, 3, 0.5), (13.0, 2, 0.5), (13.5, 0, 0.5), (14.0, 1, 2.0),
)
THEME_CHORDS = ((0, 1), (4, 4), (6, 1), (8, 6), (12, 2), (13, 5), (14, 1))   # (拍位置, 和弦根音的音级)
MAJOR = (0, 2, 4, 5, 7, 9, 11)
MINOR = (0, 2, 3, 5, 7, 8, 10)


def dm(deg, tonic, minor=False):
    """音级 → MIDI 音高。小调用和声小调：si 升半音（导音）。"""
    o, s = divmod(deg - 1, 7)
    semi = (MINOR if minor else MAJOR)[s]
    if minor and s == 6:
        semi = 11
    return tonic + 12 * o + semi


def chord_root(pos):
    p = pos % 16
    root = THEME_CHORDS[0][1]
    for p0, r in THEME_CHORDS:
        if p >= p0:
            root = r
    return root


def chord_spans(frm, to):
    """主旋律第 frm–to 拍里每个和弦的 (起拍, 止拍, 根音)。"""
    bounds = [p for p, _ in THEME_CHORDS] + [16]
    out = []
    for (p0, r), p1 in zip(THEME_CHORDS, bounds[1:]):
        a, b = max(p0, frm), min(p1, to)
        if a < b:
            out.append((a, b, r))
    return out


def triad(root, ext=0):
    d = [root, root + 2, root + 4]
    if ext >= 7:
        d.append(root + 6)
    if ext >= 9:
        d.append(root + 8)
    return tuple(d)


class Grid:
    """主旋律第 pos 拍 → 全片帧号。swing：后半拍挪到 swing 的位置（0.5 = 不摇摆）。"""

    def __init__(self, start, beat, swing=0.5):
        self.start, self.beat, self.swing = start, beat, swing

    def f(self, pos):
        k = math.floor(pos + 1e-9)
        frac = pos - k
        if abs(frac - 0.5) < 1e-6:
            frac = self.swing
        return self.start + (k + frac) * self.beat


def theme_notes(grid, frm=0.0, to=16.0, cut=None, min_sec=0.06):
    """主旋律第 frm–to 拍的音 → [(帧, 音级, 秒数)]；cut = 到这一帧为止（之后的音不出，跨过去的音截短）。"""
    out = []
    for pos, deg, dur in THEME:
        if not (frm <= pos < to):
            continue
        f = grid.f(pos)
        end = grid.f(pos + dur)
        if cut is not None:
            if f >= cut:
                continue
            end = min(end, cut)
        sec = (end - f) / SFPS
        if sec >= min_sec:
            out.append((f, deg, sec))
    return out


# ════════════════════════════════════════════════════════════════════════
# 总线：直线时间（不环形），超出片尾直接切掉
# ════════════════════════════════════════════════════════════════════════
class LinBus:
    def __init__(self):
        self.dry = np.zeros((N, 2))
        self.wet = np.zeros((N, 2))

    def add(self, y, frame, gain=1.0, pan=0.0, send=0.0):
        y = np.asarray(y, float)
        if y.ndim == 1:
            y = st(y, pan)
        elif pan:
            y = balance(y, pan)
        s = int(round(frame * SPF))
        a, b = max(0, -s), min(len(y), N - s)
        if b <= a:
            return
        blk = y[a:b] * gain
        self.dry[s + a:s + b] += blk
        if send:
            self.wet[s + a:s + b] += blk * send

    def render(self, ir):
        out = self.dry.copy()
        if np.any(self.wet):
            for c in range(2):
                out[:, c] += signal.fftconvolve(self.wet[:, c], ir[:, c])[:N]
        return out


class Clip:
    """一段配乐的局部缓冲：从第 f0 帧开始，到 f1 帧收掉（fade 秒；before=True 表示在 f1 之前收完），尾巴最多留 tail 秒。
    fade=None：不收，让尾巴自然响（片尾的会被片尾切掉）。"""

    def __init__(self, f0, f1, tail=1.5, fade=0.03, before=False):
        self.f0, self.f1, self.fade, self.before = f0, f1, fade, before
        self.s0 = int(round(f0 * SPF))
        self.s1 = int(round(f1 * SPF))
        self.n = self.s1 - self.s0 + int(tail * SR)
        self.dry = np.zeros((self.n, 2))
        self.wet = np.zeros((self.n, 2))

    def add(self, y, frame, gain=1.0, pan=0.0, send=0.0):
        y = np.asarray(y, float)
        if y.ndim == 1:
            y = st(y, pan)
        elif pan:
            y = balance(y, pan)
        s = int(round(frame * SPF)) - self.s0
        a, b = max(0, -s), min(len(y), self.n - s)
        if b <= a:
            return
        blk = y[a:b] * gain
        self.dry[s + a:s + b] += blk
        if send:
            self.wet[s + a:s + b] += blk * send

    def render(self, ir):
        out = self.dry.copy()
        if np.any(self.wet):
            for c in range(2):
                out[:, c] += signal.fftconvolve(self.wet[:, c], ir[:, c])[:self.n]
        if self.fade is not None:
            k, m = self.s1 - self.s0, int(self.fade * SR)
            if self.before:
                k -= m
            k = max(0, k)
            seg = out[k:k + m]
            seg *= np.linspace(1, 0, len(seg))[:, None]
            out[k + m:] = 0
        return out

    def mix_into(self, bus, ir, post=None, gain=1.0):
        out = self.render(ir)
        if post is not None:
            out = post(out)
        e = min(N, self.s0 + self.n)
        bus[self.s0:e] += out[:e - self.s0] * gain


def gate(ranges, fade_out=0.008, fade_in=0.004, floor=0.0):
    """区间内压到 floor 的增益曲线：区间起点开始 fade_out 内降下去，到区间终点时刚好回到 1。"""
    g = np.ones(N)
    for f0, f1 in ranges:
        a, b = int(round(f0 * SPF)), min(N, int(round(f1 * SPF)))
        fo, fi = int(fade_out * SR), int(fade_in * SR)
        g[a:a + fo] = np.minimum(g[a:a + fo], np.linspace(1, floor, len(g[a:a + fo])))
        g[a + fo:max(a + fo, b - fi)] = floor
        if b < N:
            g[b - fi:b] = np.minimum(g[b - fi:b], np.linspace(floor, 1, fi))
        else:
            g[b - fi:b] = floor
    return g


def silence(ranges, fade_out=0.015, fade_in=0.001):
    """真静音：淡出在区间起点之前做完，区间里全是 0，区间终点之后才淡入（不碰终点那一帧的起音）。"""
    g = np.ones(N)
    for f0, f1 in ranges:
        a, b = int(round(f0 * SPF)), min(N, int(round(f1 * SPF)))
        fo, fi = int(fade_out * SR), int(fade_in * SR)
        g[a - fo:a] = np.minimum(g[a - fo:a], np.linspace(1, 0, fo))
        g[a:b] = 0
        if b + fi <= N:
            g[b:b + fi] = np.minimum(g[b:b + fi], np.linspace(0, 1, fi))
    return g


def duck(events=(), ranges=()):
    """混音里大音效出现时把配乐让开。events = [(帧, 深度 0..1, 恢复秒数)]；ranges = [(起帧, 止帧, 深度)] 整段压住。"""
    g = np.ones(N)
    for fr, depth, rel in events:
        t0 = fr / SFPS
        a, b = max(0, int((t0 - 0.012) * SR)), min(N, int((t0 + rel * 6) * SR))
        tt = np.arange(a, b) / SR - t0
        curve = np.where(tt < 0, 1 - depth * (1 + tt / 0.012), 1 - depth * np.exp(-np.maximum(tt, 0) / rel))
        g[a:b] = np.minimum(g[a:b], curve)
    for f0, f1, depth in ranges:
        a, b = int(round(f0 * SPF)), min(N, int(round(f1 * SPF)))
        r = int(0.03 * SR)
        seg = np.full(b - a, 1 - depth)
        seg[:r] = np.linspace(1, 1 - depth, len(seg[:r]))
        g[a:b] = np.minimum(g[a:b], seg)
        e = min(N, b + int(0.12 * SR))
        g[b:e] = np.minimum(g[b:e], np.linspace(1 - depth, 1, e - b))
    return g


def modal_safe(t, modes, phases=None):
    """一组衰减正弦；超过奈奎斯特附近的泛音直接不要（免得混叠）。"""
    y = np.zeros_like(t)
    for i, (f, a, d) in enumerate(modes):
        if f >= 0.45 * SR:
            continue
        y += a * np.sin(2 * np.pi * f * t + (0.0 if phases is None else phases[i])) * np.exp(-d * t)
    return y


# ════════════════════════════════════════════════════════════════════════
# 配乐乐器（新写的；鼓、贝斯、铺底借 audio.py）
# ════════════════════════════════════════════════════════════════════════
KICK = A.kick(f0=150.0, f1=55.0, click=0.25, adec=12.0, name="kick_day")
KICK_H = A.kick()
CLAP, HAT = A.clap(), A.hat()


@lru_cache(maxsize=None)
def mbox(m, sec=1.6):
    """音乐盒：金属簧片（基音 + 很弱的八度 + 簧片特有的 6.27 倍泛音），起音一下「叮」，慢慢衰减。"""
    t = T(sec)
    f = mtof(m)
    y = modal_safe(t, ((f, 1.0, 2.4), (2.0 * f, 0.12, 5.0), (6.27 * f, 0.12, 13.0), (17.55 * f, 0.03, 26.0)),
                   (0.0, 0.7, 1.3, 2.1))
    tick = hp(R(f"mbox{m}").standard_normal(len(t)), 5000) * np.exp(-t * 900) * 0.12
    return edge((y + tick) * np.minimum(1, t / 0.0008), 0, 0.04)


@lru_cache(maxsize=None)
def celesta(m, sec=1.8):
    """钢片琴：比音乐盒圆、更甜（基音 + 八度 + 一点三次）。"""
    t = T(sec)
    f = mtof(m)
    y = modal_safe(t, ((f, 1.0, 2.6), (2.0 * f, 0.3, 4.5), (3.0 * f, 0.08, 7.0), (5.93 * f, 0.05, 12.0)), (0, 0.5, 1.0, 1.7))
    y += hp(R(f"cel{m}").standard_normal(len(t)), 4000) * np.exp(-t * 1200) * 0.08
    return edge(y * np.minimum(1, t / 0.0008), 0, 0.04)


@lru_cache(maxsize=None)
def glock(m, sec=1.8):
    """钟琴：亮、长，泛音不和谐（2.76、5.40、8.93 倍）。"""
    t = T(sec)
    f = mtof(m)
    y = modal_safe(t, ((f, 1.0, 1.9), (2.76 * f, 0.35, 4.5), (5.40 * f, 0.15, 8.0), (8.93 * f, 0.06, 13.0)), (0, 0.4, 0.9, 1.6))
    return edge(y * np.minimum(1, t / 0.0005), 0, 0.04)


@lru_cache(maxsize=None)
def pluck(m, sec=0.5, bright=1.0, decay=4.0):
    """拨弦（加法合成）：每个泛音一条衰减正弦，高泛音衰减得快；bright 越大越亮，decay 越大越短。"""
    t = T(sec)
    f = mtof(m)
    y = np.zeros_like(t)
    for h in range(1, 25):
        fh = h * f
        if fh > 15000:
            break
        a = abs(math.sin(math.pi * h * 0.19)) / h ** (1.25 - 0.25 * bright)
        d = decay * (1 + 0.3 * h ** 1.3 / bright)
        y += a * np.sin(2 * np.pi * fh * t + 0.7 * h) * np.exp(-d * t)
    return edge(y / 1.5 * np.minimum(1, t / 0.0012), 0, 0.02)


def pizz(m, bright=1.0):
    """拨奏：很短的拨弦。"""
    return pluck(m, 0.4, bright, 8.0)


@lru_cache(maxsize=None)
def lead_sq(m, sec):
    """8-bit 方波主旋律（25% 占空比）：起音一顿，然后稳住。"""
    sec = max(0.04, sec)
    t = T(sec)
    y = lp(0.5 * pulse(mtof(m), len(t), 0.25), 5500, 2)
    env = np.minimum(1, t / 0.003) * (0.7 + 0.3 * np.exp(-t * 14)) * np.clip((sec - t) / 0.015, 0, 1)
    return y * env


@lru_cache(maxsize=None)
def brass(m, sec, bright=1.0, attack=0.035):
    """铜管：三路微失谐锯齿 + 随起音打开的低通（「噗啊」那一下），带一点晚到的颤音，尾巴 60 毫秒收。"""
    sec = max(0.05, sec)
    total = sec + 0.06
    t = T(total)
    n = len(t)
    f = mtof(m)
    v = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.2) / 0.3, 0, 1)
    y = saw(f * v, n) + 0.7 * saw(f * 1.004 * v, n, 0.31) + 0.5 * saw(f * 0.997 * v, n, 0.67)
    cut = (350 + 2600 * bright * np.minimum(1, t / max(attack * 1.4, 0.01))) * (0.72 + 0.28 * np.exp(-t * 3))
    y = vfilt(y / 2.2, np.minimum(cut, 15000))
    env = np.minimum(1, t / attack) * np.clip((total - t) / 0.06, 0, 1)
    return np.tanh(1.4 * y * env) / np.tanh(1.4)


@lru_cache(maxsize=None)
def epiano(m, sec=1.0, vel=0.8):
    """电钢琴（调频合成）：起音亮一下、很快变圆，带一点颤。"""
    t = T(sec)
    f = mtof(m)
    idx = (0.4 + 1.6 * vel) * np.exp(-t * 6) + 0.2
    y = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t)) * np.exp(-t * 1.6)
    y += modal_safe(t, ((4.0 * f * 1.002, 0.1 * vel, 9.0),))
    trem = 1 + 0.08 * np.sin(2 * np.pi * 4.6 * t)
    env = np.minimum(1, t / 0.0015) * np.clip((sec - t) / 0.08, 0, 1)
    return y * trem * env * 0.6


def flute(m, sec):
    """长笛：正弦 + 很弱的泛音 + 气声，长音才起颤音。"""
    sec = max(0.08, sec)
    total = sec + 0.08
    t = T(total)
    n = len(t)
    f = mtof(m)
    vib = 1 + 0.005 * np.sin(2 * np.pi * 5 * t) * np.clip((t - 0.15) / 0.2, 0, 1)
    y = gsin(f * vib) + 0.12 * gsin(2 * f * vib, ph0=0.3) + 0.04 * gsin(3 * f * vib, ph0=0.6)
    breath = bp(R(f"fl{m}").standard_normal(n), f * 0.8, min(f * 3, 15000)) * 0.08
    env = np.minimum(1, t / 0.05) * np.clip((total - t) / 0.08, 0, 1)
    return (y + breath) * env * 0.6


def reed(m, sec):
    """低音管似的短音（脉冲波 + 低通）：第 3 段拨弦底下垫一层，显得笨笨的。"""
    sec = max(0.05, sec)
    t = T(sec)
    y = lp(pulse(mtof(m), len(t), 0.38), 1100, 2)
    return y * np.minimum(1, t / 0.012) * np.clip((sec - t) / 0.03, 0, 1) * 0.5


@lru_cache(maxsize=None)
def soft_bass(m, sec):
    """很软的低音（正弦 + 一点二次谐波）。"""
    t = T(sec)
    f = mtof(m)
    y = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t + 0.3)
    env = np.minimum(1, t / 0.012) * (0.6 + 0.4 * np.exp(-t * 3)) * np.clip((sec - t) / 0.1, 0, 1)
    return y * env * 0.7


@lru_cache(maxsize=None)
def dist_bass(m, sec):
    """大怪的脏贝斯：锯齿 + 下八度方波，过一道硬饱和再低通。"""
    sec = max(0.05, sec)
    t = T(sec)
    n = len(t)
    f = mtof(m)
    y = saw(f, n) + 0.6 * pulse(f * 0.5, n, 0.5) + 0.5 * np.sin(2 * np.pi * f * t)
    y = lp(np.tanh(2.5 * y), 1100, 2)
    env = np.minimum(1, t / 0.004) * (0.75 + 0.25 * np.exp(-t * 10)) * np.clip((sec - t) / 0.02, 0, 1)
    return y * env * 0.6


@lru_cache(maxsize=None)
def timpani(m, sec=1.4):
    """定音鼓：音高一落 + 鼓皮的几个泛音 + 鼓槌的闷击。"""
    t = T(sec)
    n = len(t)
    f = mtof(m)
    fg = f * (1 + 0.05 * np.exp(-t * 25))
    y = (gsin(fg) * np.exp(-t * 2.6) + 0.5 * gsin(1.504 * fg, ph0=0.2) * np.exp(-t * 4)
         + 0.3 * gsin(1.98 * fg, ph0=0.5) * np.exp(-t * 5.5))
    thump = lp(R(f"timp{m}").standard_normal(n), 500) * np.exp(-t * 35) * 0.9
    stick = bp(R(f"timps{m}").standard_normal(n), 800, 5000) * np.exp(-t * 200) * 0.3
    return edge(np.tanh(1.2 * (y + thump + stick)) / np.tanh(1.2), 0.0003, 0.05)


@lru_cache(maxsize=None)
def tom(m, sec=0.45):
    t = T(sec)
    n = len(t)
    f = mtof(m)
    y = gsin(f * (1 + 0.35 * np.exp(-t * 30))) * np.exp(-t * 9)
    y += bp(R(f"tom{m}").standard_normal(n), 300, 3000) * np.exp(-t * 60) * 0.4
    return edge(np.tanh(1.3 * y) / np.tanh(1.3), 0.0003, 0.03)


@lru_cache(maxsize=None)
def snare(name="snare", tone=190.0):
    t = T(0.3)
    n = len(t)
    r = R(name)
    nz = bp(r.standard_normal(n), 1500, 8500) * np.exp(-t * 22)
    body = (np.sin(2 * np.pi * tone * t) + 0.5 * np.sin(2 * np.pi * tone * 1.7 * t)) * np.exp(-t * 35) * 0.6
    crack = hp(r.standard_normal(n), 4000) * np.exp(-t * 400) * 0.5
    return edge(normalize(nz + body + crack), 0.0003, 0.02)


@lru_cache(maxsize=None)
def brush(name="brush"):
    t = T(0.22)
    y = bp(R(name).standard_normal(len(t)), 2000, 9000) * np.minimum(1, t / 0.012) * np.exp(-t * 18)
    return edge(normalize(y), 0, 0.02)


@lru_cache(maxsize=None)
def woodtick(hi=True):
    """小木鱼「嘀嗒」：第 3 段像扫码机在走。"""
    t = T(0.12)
    s = 1.0 if hi else 0.75
    y = modal(t, ((1900 * s, 0.6, 70), (3100 * s, 0.3, 90)))
    y += bp(R(f"tick{hi}").standard_normal(len(t)), 2000, 8000) * np.exp(-t * 600) * 0.5
    return edge(y * np.minimum(1, t / 0.0003), 0, 0.01)


SNARE = snare()


# ════════════════════════════════════════════════════════════════════════
# 配乐（12-03 改版：一条从头到尾不断的配乐）
# 全片一个网格：第 b 拍 = 第 BEAT·b 帧（每拍 12 帧 = 成片 0.4375 秒 ≈ 137 BPM；原速 0.5 秒 = 120 BPM），原点 = 第 0 帧；1464 帧 = 122 拍，
# 片尾硬切回第 0 帧时，最后一拍（1452 帧）到第 0 拍正好隔一拍。
# 结构：一条「底」（低音，按全局网格）贯穿全片；每块配乐在底上叠自己的主奏、和声、鼓（也都在网格上）；
# 块和块之间交叉淡化（新的在块界前 XF 秒淡入、旧的在块界后 XF 秒淡出），不先收掉再重起、不换速度。
# 主旋律 THEME 按全局网格循环：白天全速（16 拍一轮）；睡觉的段落（片头、第 1 段前半、第 8 段倒下以后、第 9 段）和第 6 段开头的长笛
# 半速（32 拍一轮，同一个网格上「隔两拍一个」）。每块的主奏从当时那一拍接着弹，不从头起。
# 故意停只有一处：录制灯灭（rec_off 起像没电一样降调拖停，盖摄像机 stamp_cam 那一帧接回；接回时网格照走，像乐队一直在暗处数拍子）。
# 第 5 段沉水时整条配乐闷住（低通）、第 6 段盒子堆抖时甜的那块音高摇晃——都不停、不变慢。
# ════════════════════════════════════════════════════════════════════════
XF = 0.3                                 # 块和块之间换乐器：交叉淡化 0.3 秒（新的在块界前 0.3 秒淡入，旧的在块界后 0.3 秒淡出，等功率曲线）；
                                         # 混音过渡，提速后仍是真实 0.3 秒
XFF = XF * SFPS                          # 交叉淡化的长度（故事帧）= 8.23 帧（原速 7.2 帧）
HALF_SECS = frozenset({"sleep", "night", "bed", "lullaby"})   # 用半速主旋律、半速和声的几块


def gf(b):
    """全局第 b 拍 → 帧。"""
    return b * BEAT


def sw(b, swing=0.5):
    """第 b 拍（可以是半拍）→ 帧；swing：后半拍挪到这一拍的 swing 处（0.5 = 不摇摆，正拍永远不动）。"""
    k = math.floor(b + 1e-9)
    frac = b - k
    if abs(frac - 0.5) < 1e-6:
        frac = swing
    return gf(k + frac)


def beats(f0, f1, step=1.0):
    """[f0, f1) 帧里落在全局网格上的拍（步长 step 拍）。"""
    b = math.ceil(f0 / BEAT / step - 1e-9) * step
    out = []
    while gf(b) < f1 - 1e-9:
        out.append(b)
        b += step
    return out


def sections():
    """配乐分块（帧区间）：每块的底怎么弹、叠什么乐器。块界 = 段界（时间牌「咚」）或者故事里的那一下。"""
    C = CUE
    return (("sleep", -1e9, C["tb_slam"]), ("wake", C["tb_slam"], SIGN["2"]), ("work", SIGN["2"], SIGN["3"]),
            ("scan", SIGN["3"], SIGN["4"]), ("set", SIGN["4"], SIGN["5"]), ("evening", SIGN["5"], SIGN["6"]),
            ("night", SIGN["6"], C["lids"][0]), ("sweet", C["lids"][0], C["pop_out"]),
            ("boss", C["pop_out"], C["level_up"]), ("victory", C["level_up"], C["blank"][0]),
            ("blank", C["blank"][0], C["fall_back"]), ("bed", C["fall_back"], C["back_sleep"]),
            ("lullaby", C["back_sleep"], C["raise9"]), ("riser", C["raise9"], 1e9))


def sec_at(f):
    for name, a, b in sections():
        if a <= f < b:
            return name
    return "riser"


def harm_over():
    """改写和声的几处（帧区间 → 根音音级）：任务栏砸下是 C、杖戳水是 G；英雄配乐撑在 C 上；大怪拼装 C–E♭–F–G 往上顶；
    连环爆起一直是 C（最后一爆转大三，胜利、面无表情都停在 C 上）；举杖到片尾撑在属音 G 上——循环回第 0 帧的 C 正好解决。"""
    C = CUE
    bd = C["build"]
    return ((C["tb_slam"], C["staff_plant"], 1), (C["staff_plant"], SIGN["2"], 5),
            (MUS["hero"][0], MUS["set_back"], 1),
            (C["pop_out"], bd[1], 1), (bd[1], bd[2], 3), (bd[2], bd[3], 4), (bd[3], C["reveal"][0], 5),
            (C["blasts"][0], C["fall_back"], 1), (C["raise9"], 1e9, 5))


def root_at(f, half=None):
    """第 f 帧的和弦根音（音级）：先看改写的几处；否则跟着全局网格上主旋律的和弦走（半速的块按半速算）。"""
    for a, b, r in harm_over():
        if a <= f < b:
            return r
    if half is None:
        half = sec_at(f) in HALF_SECS
    b = f / BEAT
    return chord_root((b % 32) / 2 if half else b % 16)


def minor_at(f):
    """大怪那一段（盒子堆把他顶出来 → 最后一爆）用小调。"""
    return BOSS_MINOR and CUE["pop_out"] <= f < CUE["blasts"][-1]


def theme_at(f0, f1, half=False, swing=0.5):
    """[f0, f1) 帧里主旋律的音 → [(帧, 音级, 秒数)]。主旋律按全局网格循环（全速 16 拍一轮，半速 32 拍一轮），不从头起。"""
    span = 32 if half else 16
    out = []
    for k in range(math.floor(f0 / BEAT / span) - 1, math.ceil(f1 / BEAT / span) + 1):
        for pos, deg, dur in THEME:
            b = span * k + (2 * pos if half else pos)
            fr = sw(b, swing)
            if f0 - 1e-6 <= fr < f1 - 1e-6:
                out.append((fr, deg, dur * (2 if half else 1) * BEAT / SFPS))     # 音符时值按拍算 → 成片秒
    return sorted(out)


def chord_blocks(f0, f1, half=None):
    """[f0, f1) 帧里一块一块的和弦 → [(起帧, 止帧, 根音)]（按全局网格上的和弦变化和改写的几处切开）。"""
    pts = {f0} | {gf(b) for b in beats(f0, f1, 0.5)} | {x for a, b, _r in harm_over() for x in (a, b) if f0 < x < f1}
    out = []
    for p in sorted(pts):
        r = root_at(p, half)
        if not out or out[-1][2] != r:
            out.append([p, f1, r])
    for i in range(len(out) - 1):
        out[i][1] = out[i + 1][0]
    return [tuple(x) for x in out]


def det_warp(f):
    """盒子堆抖的时候（warp 区间）开始弹的音一个比一个往下走调：到区间末尾低 3 个半音。"""
    w0, w1 = MUS["warp"]
    if f < w0:
        return 0.0
    u = min(1.0, (f - w0) / max(1.0, w1 - w0))
    return -3.0 * u ** 1.4


def layer(a, b, tail=1.5):
    """一块配乐的局部缓冲：[a − 交叉淡化, b + 交叉淡化]，再留 tail 秒尾巴。缓冲本身不收，收由 mix() 的淡化曲线做。"""
    return Clip(a - XFF, b + XFF, tail=tail, fade=None)


def spans_env(c, spans):
    """局部增益曲线：spans = [(起帧, 止帧) 或 (起帧, 止帧, 淡入秒, 淡出秒), ...]；区间里是 1，起帧之前用淡入秒升上来、
    止帧之后用淡出秒降下去（等功率曲线）——所以块界那一帧新旧两块都是满的，块界上的音一个都不压，旧的在块界后慢慢让出来。
    起帧 / 止帧写 None = 那一头不淡（从缓冲开头就是 1 / 一直到缓冲末尾都是 1）。"""
    t = c.s0 + np.arange(c.n)
    g = np.zeros(c.n)
    for sp in spans:
        a, b = sp[0], sp[1]
        xin, xout = (sp[2], sp[3]) if len(sp) > 2 else (XF, XF)
        up = np.ones(c.n) if a is None else np.clip((t - (a * SPF - xin * SR)) / max(1.0, xin * SR), 0, 1)
        dn = np.ones(c.n) if b is None else np.clip(((b * SPF + xout * SR) - t) / max(1.0, xout * SR), 0, 1)
        g = np.maximum(g, np.sin(np.pi / 2 * up) * np.sin(np.pi / 2 * dn))
    return g


def mix(bus, c, ir, spans=((None, None),), post=None, gain=1.0):
    """把一块配乐按淡化曲线叠进总线（缓冲可以从负帧开始，超出片尾的直接切掉）。"""
    out = c.render(ir)
    if post is not None:
        out = post(out)
    out *= spans_env(c, spans)[:, None] * gain
    a, e = max(0, -c.s0), min(c.n, N - c.s0)
    if e > a:
        bus[c.s0 + a:c.s0 + e] += out[a:e]


def pads(c, f0, f1, tonic, gain, cutoff, ext=0, half=None, send=0.2, name="pad", attack=0.25, det=None, splits=()):
    """[f0, f1) 帧里按和弦块铺弦乐 / 铺底（A.pad），每块一个和弦；和弦和和弦之间以换和弦那一帧为中心等功率交叉 XF 秒（不凹下去）。
    第一块用 attack 秒淡入，最后一块在 f1 之后 0.3 秒收完（再往后的淡出由这一块配乐自己的淡化曲线管）。大怪那一段自动用小调。
    gain 可以是函数（块起点帧 → 音量）；splits 是另外要切开的帧（比如块界：同一个和弦也在这里换音量）。"""
    blocks = chord_blocks(f0, f1, half)
    if splits:
        cut = []
        for a, b, r in blocks:
            pts = [a] + [x for x in sorted(splits) if a < x < b] + [b]
            cut += [(p0, p1, r) for p0, p1 in zip(pts[:-1], pts[1:])]
        blocks = cut
    h = XF / 2
    for i, (a, b, root) in enumerate(blocks):
        first, last = i == 0, i == len(blocks) - 1
        t0 = a / SFPS - (0.0 if first else h)
        t1 = b / SFPS + (0.3 if last else h)
        sec = t1 - t0
        d = det(a) if det else 0.0
        notes = tuple(dm(x, tonic, minor_at(a)) + d for x in triad(root, ext))
        t = T(sec)
        env = (np.clip(t / max(attack, 1e-3), 0, 1) if first else np.sin(np.pi / 2 * np.clip(t / XF, 0, 1)))
        env = env * (np.clip((sec - t) / 0.3, 0, 1) if last else np.sin(np.pi / 2 * np.clip((sec - t) / XF, 0, 1)))
        g = gain(a) if callable(gain) else gain
        if g <= 0:
            continue
        y = A.pad(notes, sec, cutoff, attack=0.002, release=0.002, name=f"{name}{a:g}") * env[:, None]
        c.add(y, t0 * SFPS, g, send=send)


GLUE = {"wake": 0.13, "work": 0.11, "scan": 0.13, "set": 0.15, "evening": 0.11, "boss": 0.10, "blank": 0.14}
# 12-03 返修 2：提速版第 2 段（8-bit）的铺底抬 1.4 倍（+2.9 dB）；原速不动（逐采样点不变）。
# 原因：这段是全片最断奏的（低音按半拍的 80%、方波按 92%），断奏空当跟着拍子缩；别的空当靠鼓、拍手、拨弦的尾巴填，
# 尾巴按真实秒衰减，提速后每个故事帧里剩得更多，所以「平常的拍间低谷」高了约 0.7 dB，而只靠铺底和方波收尾填的空当没跟着高，
# 段界后第一个空当（161 帧）就比平常深了 6.8 dB（原速 5.8，门槛 6）。铺底的职责就是填断奏空当，所以提速版这一段铺底抬一点。
# 1.3 倍量出来 5.8（和原速一样贴着门槛），取 1.4 倍留余量；抬完铺底仍比这段配乐中位数低约 12 dB。
if K_OUT != 1:
    GLUE["work"] *= 1.4


def glue_clip():
    """白天一直垫着的一层很轻的弦乐铺底（GLUE：每块多重），跟着全局和弦走、一个和弦一个和弦等功率交叉（块界也一样，只换音量）：
    把拨奏、断奏之间的空当填上，让配乐听起来是一条线，不是一下一下的点。睡觉的段落、长笛、钢片琴、胜利、片尾举杖各有自己的铺底，
    这几块这里不垫（交叉 0.3 秒让出去）。"""
    c = Clip(0, TOTAL_FRAMES, tail=1.0, fade=None)
    sec = sections()
    a0, a1 = sec[1][1], sec[-1][1]                       # 任务栏砸下 → 举杖
    pads(c, a0, a1, 60, lambda f: GLUE.get(sec_at(f), 0.0), 1400, half=False, name="min_glue_", attack=XF,
         splits=[x for _n, x, _y in sec[2:]])
    return c


def near_stamp(f):
    """第 2 段五连盖：这一拍后面半拍之内有一下盖章重击 → 这一拍的底鼓 / 拍手 / 低音让给盖章（盖章那几下就是这一小节的鼓）。"""
    return any(f < x < f + BEAT / 2 for x in CUE["stamp_run"])


@lru_cache(maxsize=None)
def day_bass(m):
    """底的低音（白天）：圆的拨弦低音，每拍一个。"""
    return pluck(m, 0.5, 0.6, 5.0)


# ── 底：贯穿全片的低音 ───────────────────────────────────────────────────
def base_clip():
    """贯穿全片的底：低音，全部落在全局网格上。睡觉的段落半速（隔两拍一个很软的低音）；白天每拍一个圆的拨弦低音
    （第 5 段一步一步走、片尾举杖 8 分音符撑在 G 上）；任务栏砸下到第 2 段、大怪那一段的低音由那两块自己的重音和脏贝斯给。
    每块只换弹法和轻重，不停（拖停那一处在 build_music 里对整条配乐做）。"""
    C = CUE
    c = Clip(0, TOTAL_FRAMES, tail=1.5, fade=None)
    w0, w1 = MUS["scan_walk"]
    warp0 = MUS["warp"][0]
    a9 = C["raise9"]
    for b in beats(0, TOTAL_FRAMES, 0.5):
        f = gf(b)
        s = sec_at(f)
        k = int(math.floor(b + 1e-9))
        on = abs(b - k) < 1e-6
        root = root_at(f)
        if s in ("sleep", "bed", "lullaby"):
            if on and k % 2 == 0:                            # 隔两拍一个、按住两拍多一点（时值跟拍子缩：不缩的话前后两个同音高的正弦叠得更长，会互相抵掉）
                c.add(soft_bass(dm(root, 48), NV(1.15)), f, 0.20)
        elif s == "sweet":
            if on and k % 2 == 0:
                c.add(soft_bass(dm(root, 48) + det_warp(f), NV(1.15)), f, 0.22 * (0.7 if f >= warp0 else 1.0))
        elif s == "evening":
            if on:
                c.add(pluck(dm(root + (0, 2, 4, 5)[k % 4], 36), 0.55, 0.5, 4.5), f, 0.68)
        elif s == "riser":
            u = (f - a9) / max(1.0, TOTAL_FRAMES - a9)
            c.add(day_bass(dm(root, 36)), f, 0.25 + 0.2 * u)
        elif s in ("wake", "boss"):
            continue
        elif on:
            g = {"work": 0.15, "scan": 0.30, "set": 0.40, "night": 0.30, "victory": 0.35, "blank": 0.30}[s]
            m = dm(root, 36)
            if s == "scan" and w0 <= f < w1:
                g *= 0.5
            if s == "set" and f < C["clacks"][0]:
                m = dm(root if k % 2 == 0 else root + 4, 36)     # 等开机：一五一五
            if s == "blank" and k % 2:
                continue                                         # 冷场：隔一拍一个
            if s == "work" and near_stamp(f):
                continue
            c.add(day_bass(m), f, g)
    return c


# ── 片头 + 第 1 段前半、第 9 段回到片头画面：摇篮曲（半速）──────────────────
def lullaby_layer(a, b, mel_cut=None):
    """摇篮曲（半速）：音乐盒弹主旋律（音符隔两拍一个）+ 低一个八度的分解和弦（每拍一个）+ 很软的铺底；低音在底里。
    片头（第 0 帧 = 主旋律第一拍）和第 9 段回到片头画面以后是同一种织体，主旋律按全局网格接着弹，不从头起。"""
    c = layer(a, b, tail=2.0)
    f0, f1 = max(0.0, a), b
    for f, deg, sec in theme_at(f0, min(f1, mel_cut if mel_cut is not None else f1), half=True):
        c.add(mbox(dm(deg, 84)), f, 0.30, pan=0.15, send=0.25)
    for bb in beats(f0, f1):
        root = root_at(gf(bb), True)
        degs = (root, root + 4, root + 2, root + 4)
        c.add(mbox(dm(degs[int(bb) % 4], 72), 1.2), gf(bb), 0.10, pan=-0.25, send=0.2)
    pads(c, f0, f1 + XFF, 60, 0.18, 900, half=True, name=f"min_lull{a:g}_", attack=0.03 if a <= 0 else XF)
    return c


def wake_layer():
    """134 任务栏砸下：一记大三和弦（白天开始了）+ 低音一下；146 杖戳水：属音一下；8 分音符踩镲把拍子带起来，两下军鼓带进第 2 段。"""
    a, b = CUE["tb_slam"], SIGN["2"]
    c = layer(a, b, tail=0.8)
    for m in (48, 55, 60, 64, 67):
        c.add(brass(m, NV(0.45), 1.1), a, 0.09, send=0.2)
    c.add(A.bass(36, NV(0.4), 800.0), a, 0.3)
    c.add(KICK, a, 0.5)
    c.add(A.crash("min_wake_crash", 1.2, 3.0), a, 0.09)
    sp = CUE["staff_plant"]
    c.add(KICK, sp, 0.45)
    c.add(A.bass(43, round(max(NV(0.25), (b - sp - 3) / SFPS), 4), 800.0), sp, 0.28)
    for m in (55, 59, 62):
        c.add(pluck(m, 0.3, 1.0, 6.0), sp, 0.07, pan=-0.2)
    for bb in beats(a + 1, b, 0.5):
        c.add(HAT, gf(bb), 0.07, pan=0.25)
    for k, fr in enumerate((b - BEAT / 2, b - BEAT / 4, b - BEAT / 8)):
        c.add(SNARE, fr, 0.2 + 0.08 * k, pan=0.05, send=0.1)
    return c


def work_layer():
    """第 2 段：8-bit 小游戏味——方波主奏 + 8-bit 跳跳的贝斯 + 反拍拨弦 + 底鼓 / 拍手 / 踩镲。主奏从全局网格上当时那一拍接着弹。
    五连盖每一下鼓点加重、通鼓一下比一下高；纸塔塌下去之后「5 6 7 8」三连音爬上去，「8」落在第二声「叮」上（从「叮」往回排）。"""
    a, b = SIGN["2"], SIGN["3"]
    c = layer(a, b, tail=1.0)
    tonic = 72
    d2, s3 = CUE["dings"][1], BEAT / 3
    run0 = d2 - 3 * s3
    for f, deg, sec in theme_at(a, min(b, run0 - 1)):
        c.add(lead_sq(dm(deg, tonic), round(sec * 0.92, 4)), f, 0.15, pan=0.1, send=0.12)
    if a < run0 < b:
        for k, deg in enumerate((5, 6, 7, 8)):
            sec = s3 / SFPS * 0.9 if k < 3 else BEAT / 2 / SFPS * 0.9
            c.add(lead_sq(dm(deg, tonic), round(sec, 4)), run0 + s3 * k, 0.15, pan=0.1, send=0.12)
    for bb in beats(a, b):
        f = gf(bb)
        k = int(round(bb))
        root = root_at(f)
        crowd = near_stamp(f)
        if crowd:
            pass
        elif k % 4 in (0, 2):
            c.add(KICK, f, 0.5)
        else:
            c.add(CLAP, f, 0.24, pan=0.05, send=0.1)
        c.add(HAT, f + BEAT / 2, 0.2, pan=0.25)
        c.add(HAT, f, 0.07, pan=0.3)
        dur = round(BEAT / 2 / SFPS * 0.8, 4)
        if not crowd:
            c.add(A.bass(dm(root, 36), dur, 900.0), f, 0.27)
        c.add(A.bass(dm(root, 48), dur, 900.0), f + BEAT / 2, 0.19)
        for d in triad(root):
            c.add(pluck(dm(d, 60), 0.14, 1.2, 14.0), f + BEAT / 2, 0.05, pan=-0.25)
    c.add(A.bass(36, NV(0.2), 900.0), d2, 0.27)
    for k, fr in enumerate(CUE["stamp_run"]):            # 五连盖：底鼓 + 军鼓 + 一下比一下高的通鼓
        c.add(KICK_H, fr, 0.5)
        c.add(SNARE, fr, 0.2 + 0.03 * k, pan=0.05, send=0.12)
        c.add(tom(45 + (0, 2, 4, 7, 12)[k]), fr, 0.28, pan=-0.1 + 0.05 * k)
    c.add(A.crash("min_run_crash", 1.2, 3.0), CUE["stamp_run"][-1], 0.07)
    return c


def scan_layers():
    """第 3 段：拨奏主奏（底下垫一层笨笨的低音管）+ 拨奏低音 / 五度 + 小木鱼「嘀嗒」（像扫码机在走）+ 轻底鼓。
    他走过去（music_stop3 → stamp_qr）：主奏和底鼓撤掉，只剩「嘀嗒」和拨奏低音，整体压低——不停；
    盖章那一下「2 3 2 7 1」一串接回，「1」和第三声「叮」同一帧。返回 [(块, 淡化区间)]。"""
    a, b = SIGN["3"], SIGN["4"]
    w0, w1 = MUS["scan_walk"]
    g = SEG_GAIN["scan"]
    lead = layer(a, w0, tail=1.0)
    for f, deg, sec in theme_at(a, w0):
        lead.add(pizz(dm(deg, 72)), f, 0.34 * g, pan=0.1, send=0.12)
        lead.add(reed(dm(deg, 60), min(sec, BEAT / SFPS * 0.45)), f, 0.09 * g, pan=-0.15, send=0.08)
    d3 = CUE["dings"][2]
    run_end = d3 if w1 < d3 <= w1 + BEAT else w1 + BEAT
    comp = layer(a, b, tail=1.0)
    for bb in beats(a - XFF, b, 0.5):                    # 从交叉淡化开头就有「嘀嗒」，段界处不空
        f = gf(bb)
        k = int(math.floor(bb + 1e-9))
        on = abs(bb - k) < 1e-6
        walk = w0 <= f < w1
        kg = 0.55 if walk else 1.0
        root = root_at(f)
        comp.add(woodtick(on), f, (0.12 if on else 0.09) * g * kg, pan=0.35)
        if w1 <= f <= run_end:
            continue                                     # 盖章那一串自己带和声
        if on:
            comp.add(pizz(dm(root, 48), 0.6), f, 0.30 * g * kg)
            if not walk and k % 2 == 0:
                comp.add(KICK, f, 0.3)
        else:
            comp.add(pizz(dm(root + 4, 48), 0.6), f, 0.14 * g * kg)
    s16 = (run_end - w1) / 4
    for k, deg in enumerate((2, 3, 2, 0, 1)):
        comp.add(pizz(dm(deg, 72)), w1 + k * s16, 0.36 * g, pan=0.1, send=0.15)
    for k, root in zip((0, 2, 4), (2, 5, 1)):
        comp.add(pizz(dm(root, 48), 0.6), w1 + k * s16, 0.32 * g)
    comp.add(KICK, w1, 0.45)
    comp.add(KICK, w1 + 4 * s16, 0.3)
    for d in (1, 3, 5):
        comp.add(pluck(dm(d, 60), 0.7, 1.0, 3.5), w1 + 4 * s16, 0.07 * g, pan=-0.2, send=0.15)
    return [(lead, [(a, w0)]), (comp, [(a, b)])]


def set_layers():
    """第 4 段「片场」：等开机（拨奏低音一五、「嘀嗒」、轻底鼓、反拍踩镲、反拍电钢琴七和弦）→ 第一下「咔」起拨弦主奏 + 底鼓军鼓 →
    英雄配乐（「1 3 5——」铜管 + 弦乐 + 定音鼓滚奏，落在第三下「咔」之后的第一个 8 分音符上）→ 录制灯灭：整条配乐降调拖停
    （build_music 里做，全片唯一一处停）→ 盖掉摄像机那一帧接回，网格照走，拨弦主奏接着弹。返回 [(块, 淡化区间)]。"""
    C = CUE
    a, b = SIGN["4"], SIGN["5"]
    k1 = C["clacks"][0]
    h0 = MUS["hero"][0]
    ro, sc = C["rec_off"], MUS["set_back"]
    g = SEG_GAIN["set"]
    comp = layer(a, b, tail=1.0)
    for bb in beats(a - BEAT, b):                        # 从段界前一拍起算，段界后第一个反拍就有声音
        f = gf(bb)
        k = int(round(bb))
        root = root_at(f)
        if f < k1:                                       # 等开机：「嘀嗒」+ 轻底鼓 + 反拍踩镲 + 反拍拨奏和弦（一直在数拍子）
            if f >= a - XFF:
                comp.add(woodtick(k % 2 == 0), f, 0.15 * g, pan=0.3)
                comp.add(KICK, f, 0.32 if k % 2 == 0 else 0.18)
            comp.add(HAT, f + BEAT / 2, 0.12 * g, pan=0.25)
            for d in triad(root, 7):
                comp.add(epiano(dm(d, 60), NV(0.6), 0.7), f + BEAT / 2, 0.12 * g, pan=-0.2, send=0.15)
        elif h0 <= f < sc:
            continue                                     # 英雄配乐那几拍：鼓在 hero 那一块里
        else:
            comp.add(KICK if k % 2 == 0 else SNARE, f, (0.4 if k % 2 == 0 else 0.13) * g, pan=0.05)
            comp.add(HAT, f + BEAT / 2, 0.13 * g, pan=0.25)
    comp.add(A.crash("min_setback_crash", 1.0, 3.5), sc, 0.1 * g)       # 盖掉摄像机那一帧接回：镲 + 定音鼓一下，
    comp.add(timpani(36, 0.8), sc, 0.3)                                   # 再一串 16 分音符军鼓（网格上）带进下一拍
    nb = gf(math.ceil(sc / BEAT + 1e-9))
    for j, fr in enumerate(x for x in np.arange(nb - BEAT, nb, BEAT / 4) if x > sc + 2):   # 12-03：离接回那一帧至少 3 帧，免得和盖章叠成双响
        comp.add(SNARE, fr, (0.1 + 0.03 * j) * g, pan=0.05, send=0.1)
    eb = gf(round(b / BEAT))                                     # 段尾：鼓手一串 16 分音符军鼓 + 通鼓带进第 5 段的第一拍
    if abs(eb - b) <= 1:
        for j, fr in enumerate((eb - BEAT / 2, eb - BEAT / 4, eb - BEAT / 8)):
            comp.add(SNARE, fr, (0.09 + 0.03 * j) * g, pan=0.05, send=0.1)
            comp.add(tom(48 - 3 * j), fr, 0.12 * g, pan=-0.1)
    lead = layer(k1, b, tail=1.0)
    for f, deg, sec in theme_at(k1, b):
        if h0 - BEAT / 2 <= f < sc:
            continue
        if abs(f - C["clacks"][3]) <= 3:                 # 12-03：第 4 下「咔」前后让开，不盖音效
            continue
        lead.add(pluck(dm(deg, 72), 0.6, 1.3, 3.0), f, 0.26 * g, pan=0.1, send=0.15)
    hero = layer(h0, ro + BEAT, tail=0.5)
    hold_end = ro + MUS["tape_stop"][1] * SFPS + 2             # 「5」一直撑到拖停结束（拖停秒数 → 故事帧）
    g1 = h0 + BEAT
    for k, deg in enumerate((1, 3, 5)):
        fr = h0 + k * BEAT / 2
        sec = round((hold_end - fr) / SFPS if deg == 5 else BEAT / 2 / SFPS, 4)
        for tonic, gn in ((60, 0.17), (48, 0.13)):
            hero.add(brass(dm(deg, tonic), sec, 1.2), fr, gn, send=0.2)
    for m in (48, 55, 64):
        hero.add(brass(m, round((hold_end - g1) / SFPS, 4), 0.8, 0.12), g1, 0.06, send=0.25)
    hero.add(A.pad((48, 55, 60, 64, 67), (hold_end - C["hero_music"]) / SFPS, 2200, attack=0.12, release=0.2,
                   name="min_hero_str"), C["hero_music"], 0.3, send=0.25)
    rolls = np.arange(h0, g1, BEAT / 8)                        # 定音鼓 32 分音符滚奏（也在网格上）
    for i, fr in enumerate(rolls):
        hero.add(timpani(36, 0.5), fr, 0.06 + 0.14 * i / max(1, len(rolls) - 1))
    hero.add(timpani(36, 1.6), g1, 0.42)
    hero.add(KICK_H, h0, 0.5)
    hero.add(KICK_H, g1, 0.5)
    for bb in beats(g1 + 1, ro + BEAT):
        hero.add(KICK_H, gf(bb), 0.3)
    hero.add(A.crash("min_hero_crash", 1.6, 2.2), g1, 0.1)
    return [(comp, [(a, b)]), (lead, [(k1, h0), (sc, b)]), (hero, [(None, ro + BEAT)])]


def evening_layer():
    """第 5 段：傍晚的摇摆小爵士——弱音小号吹主旋律，电钢琴在 2、4 拍上垫七和弦，刷子鼓，后半拍挪到 0.62（摇摆）；
    低音（底）一步一步走。还在全局网格上：正拍一点不动，只是后半拍晚一点。沉水那几秒整条配乐闷住（build_music 里做）。"""
    a, b = SIGN["5"], SIGN["6"]
    swing = MUS["evening"][2]
    g = SEG_GAIN["evening"]
    c = layer(a, b, tail=1.0)
    for f, deg, sec in theme_at(a, b, swing=swing):
        c.add(brass(dm(deg, 72), round(sec * 0.9, 4), 0.45, 0.03), f, 0.15 * g, pan=0.1, send=0.2)
    for bb in beats(a, b):
        f = gf(bb)
        k = int(round(bb))
        root = root_at(f)
        if k % 4 in (1, 3):
            for d in triad(root, 7):
                c.add(epiano(dm(d, 60), NV(0.5), 0.7), f, 0.07 * g, pan=-0.2, send=0.15)
            c.add(brush("min_brush"), f, 0.12 * g, pan=0.2)
        else:
            c.add(KICK, f, 0.25 * g)
        c.add(HAT, f, 0.06 * g, pan=0.3)
        c.add(HAT, sw(bb + 0.5, swing), 0.05 * g, pan=0.3)
    return c


def night_layer():
    """第 6 段开头（时间牌 → 第一下掀盖）：夜里，长笛半速吹主旋律，底下一层暗的铺底。"""
    a, b = SIGN["6"], CUE["lids"][0]
    c = layer(a, b, tail=0.8)
    for f, deg, sec in theme_at(a, b, half=True):
        c.add(flute(dm(deg, 72), max(sec, NV(0.25))), f, 0.14, send=0.3)
    c.add(A.pad((48, 55, 62, 64), (b - a) / SFPS + XF + 0.3, 700, attack=0.08, release=0.2, name="min_night_pad"),
          a - XFF, 0.15, send=0.3)
    return c


def warp_post(c):
    """盒子堆抖（warp 区间）：甜的这一块音高上下摇晃（一条来回摆的短延迟，最多 6 毫秒，约 ±1.8 个半音），越来越闷、稍微变小（−2.5 dB）。
    摇晃是来回摆、平均只晚 3 毫秒，所以不变慢、音符还在网格上（旧版是整段放慢）。"""
    a = int(round(MUS["warp"][0] * SPF)) - c.s0
    b = int(round(MUS["warp"][1] * SPF)) - c.s0

    def post(x):
        n = len(x)
        if a >= n:
            return x
        L = n - a
        u = np.clip(np.arange(L) / max(1, b - a), 0, 1)
        t = np.arange(L) / SR
        d = 0.006 * u ** 1.2 * (1 - np.cos(2 * np.pi * 5.5 * t)) / 2 * SR
        out = x.copy()
        idx = np.arange(a, n) - d
        for ch in range(2):
            out[a:, ch] = np.interp(idx, np.arange(n), x[:, ch])
        fc = np.full(n, 20000.0)
        fc[a:] = 16000 * (1800 / 16000) ** u
        gn = np.ones(n)
        gn[a:] = 1 - 0.25 * u
        return vfilt(out, fc) * gn[:, None]
    return post


def sweet_layer():
    """第一下掀盖（lids[0]）突然变甜：竖琴往上一刮 + 钟琴一声；钢片琴弹主旋律（全速，从全局网格当时那一拍接着弹）、
    钟琴高八度跟着、竖琴 8 分音符分解和弦、弦乐铺加九和弦。盒子堆抖：开始弹的音一个比一个往下走调，整块音高摇晃（warp_post）。"""
    a, b = CUE["lids"][0], CUE["pop_out"]
    c = layer(a, b, tail=1.0)
    for k in range(12):
        c.add(pluck(dm(1 + k, 60), 1.2, 1.2, 2.5), a + k * 0.45, 0.12 * (0.7 + 0.3 * k / 11), pan=-0.4 + 0.07 * k,
              send=0.3)
    c.add(glock(96), a + 5.4, 0.14, pan=0.3, send=0.3)
    clear = [x for x in CUE["lids"][1:]]                 # 12-03：第 2、3 下「嗒」前后 2 帧不落音，不盖音效
    for f, deg, sec in theme_at(a + 1, b):
        if any(abs(f - x) <= 2 for x in clear):
            continue
        d = det_warp(f)
        c.add(celesta(dm(deg, 84) + d), f, 0.30, pan=0.1, send=0.3)
        c.add(glock(dm(deg, 96) + d), f, 0.06, pan=0.25, send=0.3)
    for bb in beats(a + 1, b, 0.5):
        f = gf(bb)
        if any(abs(f - x) <= 2 for x in clear):
            continue
        root = root_at(f)
        degs = (root, root + 4, root + 7, root + 9)
        c.add(pluck(dm(degs[int(round(bb * 2)) % 4], 60) + det_warp(f), 1.0, 1.0, 2.8), f, 0.09, pan=-0.3, send=0.25)
    pads(c, a, b + XFF, 60, 0.2, 2400, ext=9, half=False, name="min_sweet", attack=0.05, det=det_warp)
    return c


def boss_layer():
    """第 7 段（最重）：盒子堆把他顶出来（pop_out）一记管弦重击——照样打，但配乐不断（底和网格一直在走）→ 8 分音符踩镲数着拍、
    通鼓 16 分音符垫上去 → 拼装四下（C–E♭–F–G 往上顶，重音跟着拼装声那一帧）→ 主旋律接着全局网格（小调、低铜管、
    脏贝斯 8 分音符、重鼓）→ 他冲出画面：只剩低音脉冲 → 盖章一记 → 连环爆时大和弦铺着、鼓不停 → 最后一爆转 C 大调撑到 LEVEL UP。"""
    C = CUE
    hit, end = C["pop_out"], C["level_up"]
    rv = C["reveal"][0]
    bd = C["build"]
    minor = BOSS_MINOR
    c = layer(hit, end, tail=1.0)
    third = 51 if minor else 52
    for m in (36, 43, 48, third):
        c.add(brass(m, NV(0.9), 1.2), hit, 0.12, send=0.2)
    # 12-03 返修 2：定音鼓按真实秒衰减（基音每秒衰减常数 2.6，见 timpani()），提速后一拍只有 0.4375 秒，下一拍时余音比原速响 1.4 dB，
    # 重击后 12 帧里显得更响（段界凹坑第 7 段 ① 5.6 → 6.3）。提速版把这一下定音鼓压到「下一拍时的余音和原速一样响」：
    # 音量 × e^(−2.6 × 一拍在两种速度下差的秒数) = × 0.85（−1.4 dB）。衰减快慢不动；原速 × 1，逐采样点不变。
    c.add(timpani(36, 1.6), hit, 0.5 * math.exp(-2.6 * BEAT * (1 / FPS - 1 / SFPS)))
    c.add(A.crash("min_boss_crash0", 1.8, 2.4), hit, 0.12)
    c.add(KICK_H, hit, 0.6)
    c.add(A.drone((24, 36), (rv - hit) / SFPS + 0.3, 300, attack=0.2, release=0.1), hit, 0.35)
    for bb in beats(hit + 2, bd[-1] + 1, 0.5):          # 拼装之前和拼装中：8 分音符踩镲数着拍
        c.add(HAT, gf(bb), 0.1, pan=0.25)
    b0 = gf(round(bd[0] / BEAT))
    for i in range(4):                                   # 拼装第一下之前那一拍：通鼓 16 分音符
        fr = b0 - BEAT + i * BEAT / 4
        if fr > hit + 2:
            c.add(tom(43 + (0, 3, 5, 7)[i]), fr, 0.12 + 0.05 * i)
    climb = (36, 39, 41, 43) if minor else (36, 40, 41, 43)
    for i, fr in enumerate(bd):
        nxt = bd[i + 1] if i + 1 < len(bd) else gf(math.ceil(bd[-1] / BEAT - 1e-9))
        sec = round(max(NV(0.15), (nxt - fr) / SFPS * 0.9), 4)
        c.add(KICK_H, fr, 0.45)
        c.add(SNARE, fr, 0.22, send=0.12)
        c.add(dist_bass(climb[i], sec), fr, 0.42)
        for m in (climb[i] + 12, climb[i] + 19, climb[i] + 24):
            c.add(brass(m, round(min(sec, NV(0.35)), 4), 1.1), fr, 0.11, send=0.15)
    c.add(A.crash("min_boss_crash1", 1.6, 2.6), bd[3], 0.1)

    g_on = bd[-1] + 1                                    # 拼装完下一拍起：重鼓 + 脏贝斯 + 主旋律，全在全局网格上
    tA, tB, mel_end = C["dash_out"], C["blasts"][0], C["blasts"][-1]
    for f, deg, sec in theme_at(g_on, mel_end):
        if tA <= f < tB:
            continue
        if f < tA:
            sec = min(sec, (tA - f) / SFPS)
        for tonic, gn in ((60, 0.15), (48, 0.13)):
            c.add(brass(dm(deg, tonic, minor), round(sec * 0.95, 4), 1.2), f, gn, send=0.15)
    last = None
    for bb in beats(g_on, end - BEAT / 2):               # LEVEL UP 前半拍收住低音和鼓（只剩撑着的大三和弦），让 LEVEL UP 那一下干净
        f = gf(bb)
        k = int(round(bb))
        mn = minor_at(f)
        root = root_at(f)
        thin = tA <= f < tB
        dur = round(BEAT / 2 / SFPS * 0.85, 4)
        c.add(dist_bass(dm(root, 36, mn), dur), f, 0.3)
        if f + BEAT / 2 < end - BEAT / 2:
            c.add(dist_bass(dm(root, 36, mn), dur), f + BEAT / 2, 0.22)
        if thin:
            c.add(HAT, f + BEAT / 2, 0.08, pan=0.25)
        else:
            c.add(KICK_H, f, 0.55)
            if k % 2 == 1:
                c.add(SNARE, f, 0.26, pan=0.05, send=0.12)
            c.add(HAT, f + BEAT / 2, 0.16, pan=0.25)
            if root != last and f < mel_end:
                for d in (root, root + 4):
                    c.add(brass(dm(d, 48, mn), round(BEAT / SFPS * 1.6, 4), 1.0), f, 0.07, send=0.15)
        last = root
    br = C["brow"]
    c.add(timpani(31, 1.0), br, 0.4)
    c.add(brass(36, NV(0.4), 1.0), br, 0.14)
    sb = C["stamp_boss"]
    c.add(KICK_H, sb, 0.6)
    for m in (36, 43, 48, third):
        c.add(brass(m, NV(0.25), 1.3), sb, 0.1)
    c.add(timpani(36, 1.0), sb, 0.45)
    bl = C["blasts"]
    c.add(A.pad((36, 43, 48, third, 55), secs(bl[0], bl[-1]) + 0.15, 1800, attack=0.02, release=0.15, name="min_boss_chord"),
          bl[0], 0.25, send=0.2)
    c.add(A.crash("min_boss_crash2", 1.6, 2.4), bl[0], 0.1)
    c.add(A.crash("min_boss_crash3", 2.0, 1.6), bl[-1], 0.12)
    # 12-03 返修 1：最后一爆的和弦铜管（C3、C4 两层）和主旋律还撑着的那个「do」（也是 C3、C4 铜管）同音高，起音只隔 1 个故事帧。
    # 原速隔 2000 个采样点（41.7 毫秒），两条锯齿正好叠起来；提速后隔 1750 个（36.5 毫秒），相位差变了、互相抵掉，
    # 配乐分轨 1233–1238 帧低 4–6 dB（段界凹坑第 8 段 3.6 → 7.0 dB）。只在提速版把和弦铜管往后挪，让两者起音间隔回到原速的
    # 采样点数（隔 1 帧 → 晚 250 个采样点 ≈ 5 毫秒）；原速挪 0，逐采样点不变。只管隔 ≤ 2 帧的情况（再远就不是这个问题）。
    mel_on = [f for f, _d, _s in theme_at(g_on, mel_end) if not (tA <= f < tB) and f <= bl[-1]]
    gap = bl[-1] - mel_on[-1] if mel_on else None
    chord_at = bl[-1]
    if K_OUT != 1 and gap is not None and 0 < gap <= 2:
        chord_at = bl[-1] + gap * (OUT_SPF - SPF) / SPF
    for m in (48, 55, 60, 64):
        c.add(brass(m, round(secs(bl[-1], end) + 0.15, 4), 1.1), chord_at, 0.1, send=0.2)
    c.add(A.pad((48, 55, 60, 64, 67), secs(bl[-1], end) + 0.3, 2600, attack=0.01, release=0.1, name="min_boss_major"),
          bl[-1], 0.25, send=0.25)
    return c


def victory_layer():
    """LEVEL UP（level_up）：第 4 段没唱完的「1 3 5」这次唱到「8」（铜管 + 方波，16 分音符，「8」落在下一拍上），弦乐大三和弦，
    定音鼓 + 底鼓每拍；光收掉（blank[0]）以后只剩很轻的一层铺底，一直垫到他倒下。"""
    C = CUE
    f0, lo, end = C["level_up"], C["blank"][0], C["fall_back"]
    c = layer(f0, end, tail=1.5)
    s16 = BEAT / 4
    q0 = s16 * round(f0 / s16)
    for k, deg in enumerate((1, 3, 5, 8)):
        fr = f0 if k == 0 else q0 + k * s16
        sec = NV(0.16) if k < 3 else round(secs(fr, lo), 4)
        for tonic, gn in ((60, 0.17), (48, 0.13)):
            c.add(brass(dm(deg, tonic), sec, 1.3), fr, gn, send=0.25)
        c.add(lead_sq(dm(deg, 72), sec), fr, 0.07, pan=0.15)
    sec = secs(f0, lo) + 0.25
    tt = T(sec)
    c.add(A.pad((48, 55, 60, 64, 67, 72), sec, 3000, 900, attack=0.01, release=0.3, name="min_victory")
          * np.exp(-tt * 1.4)[:, None], f0, 0.35, send=0.25)
    c.add(timpani(36, 1.6), f0, 0.45)
    c.add(KICK_H, f0, 0.5)
    c.add(A.bass(36, NV(0.9), 700.0), f0, 0.3)
    for bb in beats(f0 + 2, lo):
        c.add(KICK, gf(bb), 0.35)
    c.add(A.pad((48, 55, 64), secs(lo, end) + 0.5, 800, attack=0.3, release=0.4, name="min_victory_after"), lo, 0.06)
    return c


def blank_layer():
    """光收掉、他面无表情站着（blank[0] → 倒下）：钟表似的「嘀嗒」每拍一下（一高一低），底上很轻的低音隔一拍一个——冷场，但不停。"""
    a, b = CUE["blank"][0], CUE["fall_back"]
    c = layer(a, b, tail=0.5)
    for bb in beats(a, b):
        c.add(woodtick(int(round(bb)) % 2 == 0), gf(bb), 0.14, pan=0.25)
    return c


def bed_layer():
    """倒下以后（fall_back → back_sleep）：半速。倒下那一下音乐盒「8 5 3 1」往下掉；很轻的铺底；睡着以后（z8 起）音乐盒很轻地接着弹主旋律（全局网格上的半速）；
    「又一天」三个字出来时音乐盒「1 3 5」（8 分音符），主旋律让开两拍。"""
    C = CUE
    a, b = C["fall_back"], C["back_sleep"]
    c = layer(a, b, tail=1.5)
    pads(c, a - XFF, b + XFF, 60, 0.18, 650, half=True, name="min_bed", attack=XF, send=0.2)
    q = BEAT / 4 * math.ceil(a / (BEAT / 4) - 1e-9)          # 直挺挺往后倒：音乐盒「8 5 3 1」16 分音符往下掉（落在网格上）
    for k, deg in enumerate((8, 5, 3, 1)):
        c.add(mbox(dm(deg, 84), 1.4), q + k * BEAT / 4, 0.13, pan=0.1, send=0.3)
    g2 = MUS["again"]
    for f, deg, sec in theme_at(C["z8"], b, half=True):
        if g2 - 1e-6 <= f < g2 + 2 * BEAT:
            continue
        c.add(mbox(dm(deg, 84)), f, 0.12, pan=0.15, send=0.3)
    for k, deg in enumerate((1, 3, 5)):
        c.add(mbox(dm(deg, 84), 2.2), g2 + k * BEAT / 2, 0.17, pan=0.1, send=0.3)
    c.add(glock(84, 2.5), g2 + 1.5 * BEAT, 0.05, send=0.3)
    return c


def riser_layer():
    """举杖（raise9）到片尾：撑在属和弦 G7 上往上顶——军鼓从 8 分音符滚到 16 分、最后一拍 32 分（都在网格上），底鼓每拍一下越来越重，
    G7 的锯齿和弦越来越响、越来越亮，噪声往上涌；抖三下各一记定音鼓 + 低铜管。最后一帧硬切，循环回第 0 帧落在 C 上（属到主）。"""
    a, b = CUE["raise9"], TOTAL_FRAMES
    c = layer(a, b, tail=0.0)
    sec = secs(a, b)
    B = beats(a, b)
    for i, bb in enumerate(B):
        sub = 8 if i == len(B) - 1 else (4 if i == len(B) - 2 else 2)
        for j in range(sub):
            f = gf(bb + j / sub)
            u = (f - a) / (b - a)
            c.add(SNARE, f, 0.05 + 0.2 * u ** 1.3, pan=0.05)
        c.add(KICK_H, gf(bb), 0.3 + 0.25 * (gf(bb) - a) / (b - a))
    c.add(A.noise_swell(sec, 400, 7000, "min_riser_nz", power=2.2), a, 0.18)
    t = T(sec)
    n = len(t)
    u = t / sec
    clus = np.zeros((n, 2))
    for m, pn in ((43, -0.4), (50, 0.4), (53, -0.1), (59, 0.1), (62, 0.25)):
        clus += st(saw(mtof(m), n, 0.11 * m % 1) + saw(mtof(m + 0.08), n, 0.37 * m % 1), pn) * 0.5
    clus = vfilt(clus / 5, 500 * (5000 / 500) ** u) * (0.2 + 0.8 * u ** 1.4)[:, None]
    c.add(clus, a, 0.2)
    for i, fr in enumerate(CUE["shakes"]):
        c.add(timpani(43, 0.8), fr, 0.3 + 0.1 * i)
        for m in (43, 50):
            c.add(brass(m, NV(0.22), 1.2), fr, 0.08 + 0.03 * i)
    return c


def underwater_bus(x):
    """第 5 段沉水：整条配乐像隔着水听（低通从 16 kHz 滑到 650 Hz、压 2.5 dB），蹿出水那一下（pop_big）打开。不停，只是闷。"""
    fa, fb, fo = MUS["underwater"]
    sa, sb, so = (int(round(f * SPF)) for f in (fa, fb, fo))
    pad = int(0.05 * SR)
    w0, w1 = max(0, sa - pad), min(N, so + pad)
    seg = x[w0:w1]
    n = len(seg)
    fc = np.full(n, 20000.0)
    gn = np.ones(n)
    i0, i1, i2 = sa - w0, sb - w0, so - w0
    fc[i0:i1] = 16000 * (650 / 16000) ** np.linspace(0, 1, i1 - i0)
    fc[i1:i2] = 650.0
    gn[i0:i1] = np.linspace(1, 0.75, i1 - i0)
    gn[i1:i2] = 0.75
    y = vfilt(seg, fc) * gn[:, None]
    m = int(0.01 * SR)                                   # 两头 10 毫秒和原来的交叉，免得滤波器起步出「咔」
    w = np.ones(n)
    w[:m] = np.linspace(0, 1, m)
    w[n - pad + m:] = 0
    w[n - pad:n - pad + m] = np.linspace(1, 0, m)
    x[w0:w1] = y * w[:, None] + seg * (1 - w)[:, None]


def tape_stop_bus(x):
    """全片唯一一处停：录制灯灭（rec_off）起，整条配乐的播放速度在 1.4 拍内（提速后 0.6125 秒，原速 0.7 秒）从 1 降到 0
    （音高一路往下掉、越拖越慢，像录音机没电），
    之后静音，到盖摄像机（stamp_cam）那一帧接回——接回时就是全局网格上这一帧本来的样子（乐队一直在暗处数拍子），3 毫秒淡入防爆音。"""
    f0, dur = MUS["tape_stop"]
    s, e = int(round(f0 * SPF)), int(round(MUS["set_back"] * SPF))
    L = min(int(dur * SR), e - s)
    u = np.arange(L) / L
    rate = (1 - u) ** 1.25
    pos = np.concatenate(([0.0], np.cumsum(rate)[:-1]))
    win = x[s:e].copy()
    seg = np.stack([np.interp(pos, np.arange(len(win)), win[:, ch]) for ch in range(2)], axis=1)
    x[s:s + L] = seg * ((1 - u) ** 0.5)[:, None]
    x[s + L:e] = 0
    m = int(0.003 * SR)
    x[e:e + m] *= np.linspace(0, 1, m)[:, None]


def build_music():
    """整条配乐：底 + 一块一块的配器（段界交叉淡化）→ 沉水闷住 → 录制灯灭那一处拖停。形状 (N, 2)。"""
    ir = A.reverb_ir("min_room_music", 1.0, 1.5, predelay=0.012)
    music = np.zeros((N, 2))
    C = CUE
    S2, S3, S4, S5, S6 = SIGN["2"], SIGN["3"], SIGN["4"], SIGN["5"], SIGN["6"]
    lids0, hit, lv, blank0, fb = C["lids"][0], C["pop_out"], C["level_up"], C["blank"][0], C["fall_back"]
    bs, r9 = C["back_sleep"], C["raise9"]
    mix(music, base_clip(), ir)
    mix(music, glue_clip(), ir)
    mix(music, lullaby_layer(0, C["tb_slam"]), ir, [(None, C["tb_slam"])])
    mix(music, wake_layer(), ir, [(None, S2)])
    mix(music, work_layer(), ir, [(S2, S3)])
    for c, sp in scan_layers():
        mix(music, c, ir, sp)
    for c, sp in set_layers():
        mix(music, c, ir, sp)
    mix(music, evening_layer(), ir, [(S5, S6)])
    mix(music, night_layer(), ir, [(S6, lids0)])
    sw_ = sweet_layer()
    mix(music, sw_, ir, [(None, hit)], post=warp_post(sw_))
    mix(music, boss_layer(), ir, [(None, lv)])
    mix(music, victory_layer(), ir, [(None, fb)])
    mix(music, blank_layer(), ir, [(blank0, fb)])
    mix(music, bed_layer(), ir, [(fb, bs)])
    mix(music, lullaby_layer(bs, r9 + 0.8 * SFPS, mel_cut=r9 + BEAT), ir, [(bs, r9, XF, 0.8)])   # 举杖后 0.8 秒（真实秒）淡出
    mix(music, riser_layer(), ir, [(r9, None)])
    underwater_bus(music)
    tape_stop_bus(music)
    return music


# ════════════════════════════════════════════════════════════════════════
# 音效（新写的；16 秒版有的直接借 audio_day.py）
# ════════════════════════════════════════════════════════════════════════
def snore(name, inhale=0.95, exhale=0.8, gap=0.08, pitch=1.0):
    """打呼：吸气是一串「呼噜噜」（每秒 30 来下的颤动 + 喉咙共鸣），停一下，呼气是一口气加一点卡通口哨。"""
    r = R(name)
    t = T(inhale)
    n = len(t)
    u = t / inhale
    env = np.sin(np.pi * np.clip(u, 0, 1)) ** 1.2 * np.minimum(1, t / 0.03)
    ph = np.cumsum(31 * pitch * (1 + 0.08 * np.sin(2 * np.pi * 1.3 * t))) / SR
    flutter = (0.5 + 0.5 * np.sin(2 * np.pi * ph)) ** 3
    src = (lp(saw(62 * pitch * (1 + 0.03 * u), n), 500) * 0.8 + 0.9 * bp(r.standard_normal(n), 120, 1500)) * (0.25 + 0.75 * flutter)
    y1 = normalize(bp(src, 250, 850) + 0.5 * bp(src, 900, 2000) + 0.4 * lp(src, 200)) * env
    t2 = T(exhale)
    u2 = t2 / exhale
    env2 = np.minimum(1, t2 / 0.05) * np.exp(-t2 / 0.3) * np.clip((exhale - t2) / 0.1, 0, 1)
    breath = normalize(bp(r.standard_normal(len(t2)), 900, 4500)) * 0.35
    whistle = gsin(1250 * pitch - 450 * pitch * u2) * 0.14 * np.minimum(1, t2 / 0.08)
    y2 = (breath + whistle) * env2
    return edge(np.concatenate([y1 * 0.9, np.zeros(int(gap * SR)), y2]), 0.0005, 0.02)


def wood_dong(name, f0=261.6):
    """时间牌的木头「咚」：空心木牌被敲一下（C4 上几个不和谐的木头泛音 + 一下敲击 + 低频一墩）。"""
    t = T(0.7)
    n = len(t)
    r = R(name)
    body = modal(t, ((f0, 1.0, 16), (2.57 * f0, 0.45, 30), (4.1 * f0, 0.22, 48), (6.3 * f0, 0.08, 70)), (0, 0.4, 0.9, 1.7))
    knock = bp(r.standard_normal(n), 700, 4500) * np.exp(-t * 260) * 0.55
    thump = gsin(95 + 60 * np.exp(-t * 50)) * np.exp(-t * 28) * 0.6
    y = np.tanh(1.4 * (body + knock + thump)) / np.tanh(1.4)
    return edge(y * np.minimum(1, t / 0.0006), 0, 0.03)


def kuang(name, weight=1.0, metal=1.0, sec=1.0):
    """「哐」：一记重击 + 一块铁皮的金属余振 + 一点哗啦。weight 越大越低。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    w = weight ** 0.3
    hit = A.heavy_hit("min_" + name, f_hi=105.0 / w, f_lo=42.0 / w, sub_dec=5.0, punch=0.9, crack=0.7, sec=sec)
    clang = modal(t, ((210 / w, 0.5, 9), (347 / w, 0.42, 11), (563 / w, 0.35, 13), (911 / w, 0.25, 16),
                      (1427 / w, 0.16, 20), (2213 / w, 0.1, 26)), r.random(6) * 6)
    rattle = bp(r.standard_normal(n), 1500, 6000) * np.exp(-t * 35) * 0.25
    y = hit * 0.9 + metal * (clang * 0.55 + rattle) * np.minimum(1, t / 0.0008)
    return edge(np.tanh(1.2 * y) / np.tanh(1.2), 0, 0.04)


def fall_air(name, sec, f0=700.0, f1=2400.0):
    """东西从高处砸下来：风声越来越响、越来越亮，到落点硬收。"""
    t = T(sec)
    u = t / sec
    y = normalize(vfilt(R(name).standard_normal(len(t)), f0 * (f1 / f0) ** u, "bandpass", width=1.8))
    return y * (0.35 + 0.65 * u ** 1.5) * np.clip((sec - t) / 0.01, 0, 1)


def boom_title():
    """片头大木牌落水「轰」：低频下潜 + 木牌拍水的木头身子；水花另给。"""
    hit = A.heavy_hit("min_title_boom", f_hi=95.0, f_lo=32.0, sub_dec=2.2, punch=1.0, crack=0.6, sec=1.8)
    t = T(1.8)
    wood = modal(t, ((118, 0.6, 9), (247, 0.4, 13), (402, 0.25, 18))) * np.minimum(1, t / 0.001)
    return hit + wood * 0.6, D.splash("min_title_sp", 2.2, spray_hi=4500.0, spray_g=0.7)


def lip_smack():
    """咂咂嘴：两下很轻的湿湿的小「吧」。"""
    t = T(0.25)
    n = len(t)
    r = R("smack")
    y = np.zeros(n)
    for d in (0.0, 0.11):
        s = int(d * SR)
        x = t[:n - s]
        y[s:] += bp(r.standard_normal(n - s), 900, 4000) * np.exp(-x * 120) + gsin(np.full(n - s, 420.0)) * np.exp(-x * 90) * 0.3
    return edge(y, 0, 0.02)


def clock_rattle(sec, name):
    """闹钟在水面上狂抖：钟脚磕水、钟壳发颤的「哒哒哒」（每秒约 11 下），垫在铃声底下；末尾 4 毫秒收。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    ph = np.cumsum(11.0 + 2.0 * np.sin(2 * np.pi * 0.7 * t)) / SR
    g = (0.5 + 0.5 * np.cos(2 * np.pi * ph)) ** 12
    y = bp(r.standard_normal(n), 300, 2200) * g * 0.8 + np.sin(2 * np.pi * 140 * t) * g * 0.3
    k = int(0.004 * SR)
    y[-k:] *= np.linspace(1, 0, k)
    return y


def whoop(name, f0, f1, sec=0.35):
    """被震上天的「咻~」：往上滑的卡通哨音。"""
    t = T(sec)
    u = t / sec
    f = f0 * (f1 / f0) ** (u ** 0.7)
    y = gsin(f) + 0.12 * normalize(bp(R(name).standard_normal(len(t)), 800, 4000))
    return y * np.minimum(1, t / 0.01) * np.clip((sec - t) / 0.08, 0, 1) * (1 - 0.4 * u)


def float_air(name, sec=0.9):
    """三只闭着眼飘过来：很轻的往上飘的滑音 + 一口气。"""
    t = T(sec)
    u = t / sec
    f = 620 * (1 + 0.35 * u) * (1 + 0.01 * np.sin(2 * np.pi * 6 * t))
    y = gsin(f) * 0.5 + 0.25 * gsin(1.5 * f, ph0=0.3) + bp(R(name).standard_normal(len(t)), 1500, 6000) * 0.15
    return y * np.sin(np.pi * u) ** 1.5


def plunk(name):
    """杖往水里一戳：低低的「咚」进水 + 小水花（不和时间牌的木头「咚」撞：这一声是水声）。"""
    t = T(0.4)
    thump = gsin(60 + 50 * np.exp(-t * 35)) * np.exp(-t * 18) * 0.7
    return thump, D.bloop(f"min_{name}", 120.0, 380.0, 1.4), D.splash(f"min_{name}_sp", 0.45, spray_hi=3500.0)


def buzz(segs, name, f=168.0):
    """手机嗡嗡震（照 16 秒版的做法，可以换名字和音高）。segs = 相对秒数的 [(起, 止), ...]，止处硬停。"""
    sec = segs[-1][1]
    t = T(sec)
    n = len(t)
    r = R(name)
    ff = f * (1 + 0.012 * np.sin(2 * np.pi * 7 * t))
    motor = lp(pulse(ff, n, 0.3), 900) * 0.8
    rattle = bp(r.standard_normal(n), 1000, 4000) * (0.5 + 0.5 * np.sin(2 * np.pi * np.cumsum(ff) / SR)) ** 4 * 0.5
    g = np.zeros(n)
    for a, b in segs:
        g[int(a * SR):int(b * SR)] = 1
    k = int(0.008 * SR)
    g = np.convolve(g, np.ones(k) / k, mode="same")
    g[-int(0.003 * SR):] *= np.linspace(1, 0, int(0.003 * SR))
    return (motor + rattle) * g


def bot_rattle(sec, name):
    """小机器人坐在震动的手机上被颠：外壳一下一下磕的「哒哒哒」（每秒 14 下左右，不太齐）。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    ph = np.cumsum(14 * (1 + 0.15 * normalize(lp(r.standard_normal(n), 3)))) / SR
    g = (0.5 + 0.5 * np.cos(2 * np.pi * ph)) ** 16
    y = (modal(t, ((1750, 0.5, 0.0), (2650, 0.3, 0.0))) * 0.6 + bp(r.standard_normal(n), 1200, 5000)) * g
    return y * np.minimum(1, t / 0.02) * np.clip((sec - t) / 0.01, 0, 1) * 0.6


def pat(name):
    """拍胸脯：空心铁壳的一声「砰」。"""
    t = T(0.25)
    y = modal(t, ((300, 0.5, 30), (520, 0.35, 38), (870, 0.2, 50))) + gsin(90 + 40 * np.exp(-t * 40)) * np.exp(-t * 30) * 0.5
    y += bp(R(name).standard_normal(len(t)), 800, 4000) * np.exp(-t * 200) * 0.4
    return edge(y * np.minimum(1, t / 0.0005), 0, 0.02)


def rise_whoosh(name, sec):
    """纸塔「嗖」地长上去：一股往上冲、越来越亮的风 + 纸页噼啪。"""
    t = T(sec)
    n = len(t)
    u = t / sec
    r = R(name)
    y = normalize(vfilt(r.standard_normal(n), 600 * (6000 / 600) ** u, "bandpass", width=1.7))
    crk = A.crackle(n, r, 0.12 * (1 - u), 1500, 8000) * 1.2
    return (y + crk) * np.minimum(1, t / 0.01) * np.exp(-u * 1.2) * np.clip((sec - t) / 0.05, 0, 1)


def sparkle(name, notes, step=0.045, ring=0.6):
    """亮晶晶的一串小铃（钟琴音色，很快）。notes = MIDI 音高。"""
    L = int((step * len(notes) + ring) * SR)
    y = np.zeros(L)
    for k, m in enumerate(notes):
        g = glock(m, ring)
        s = int(k * step * SR)
        e = min(L, s + len(g))
        y[s:e] += g[:e - s] * (0.8 ** k)
    return y


def paper_rush(name, sec=0.4, dens=0.25):
    """一大摞纸「哗」地飞起来 / 塌下去：密集的纸张噼啪 + 一股风。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    crk = A.crackle(n, r, dens * np.exp(-t * 4), 1500, 9000) * 1.3
    air = bp(r.standard_normal((n, 2)), 800, 5000) * (np.exp(-t * 6) * 0.4)[:, None]
    return edge(st(crk) + air, 0.003, 0.03)


def error_beep(n=1, sec=0.3, f=740.0, on=0.075, off=0.045):
    """扫错了：发闷的方波，两个音差半音一起响（听着就是「不对」）。n=1 是一声长的「哔—」，n=3 是急促的「哔哔哔」。"""
    segs = [(0.0, sec)] if n == 1 else [(k * (on + off), k * (on + off) + on) for k in range(n)]
    total = segs[-1][1]
    t = T(total)
    m = len(t)
    y = lp(0.5 * pulse(f, m, 0.5) + 0.35 * pulse(f * 1.059, m, 0.5), 3500)
    g = np.zeros(m)
    for a, b in segs:
        g[int(a * SR):int(b * SR)] = 1
    k = int(0.003 * SR)
    g = np.convolve(g, np.ones(k) / k, mode="same")
    return y * g * 0.7


def msg_beeps(n=2, f=1600.0, on=0.07, off=0.06):
    """手机消息「嘀嘀」：很短的纯音（正弦 + 一点三次谐波，像手机扬声器放出来的），一下一下分得很开，干，不带混响。"""
    total = n * on + (n - 1) * off
    t = T(total)
    y = np.sin(2 * np.pi * f * t) + (0.18 * np.sin(2 * np.pi * 3 * f * t) if 3 * f < 18000 else 0)
    g = np.zeros(len(t))
    for k in range(n):
        a, b = int(k * (on + off) * SR), int((k * (on + off) + on) * SR)
        e = np.ones(b - a)
        ra, rr = int(0.002 * SR), int(0.008 * SR)
        e[:ra] = np.linspace(0, 1, ra)
        e[-rr:] = np.linspace(1, 0, rr)
        g[a:b] = e
    return hp(y * g, 400) * 0.8


def clapper(name, soft=1.0):
    """场记板「咔」：两块木板拍在一起（硬起音 + 木头的几个泛音 + 一点板身）。"""
    t = T(0.25)
    n = len(t)
    r = R(name)
    slap = bp(r.standard_normal(n), 1500, 8000) * np.exp(-t * 220) * 1.2
    wood = modal(t, ((720, 0.3, 50), (1150, 0.5, 60), (1870, 0.4, 75), (2950, 0.3, 95)))
    body = gsin(220 + 80 * np.exp(-t * 80)) * np.exp(-t * 45) * 0.4
    return edge((slap + wood + body) * np.minimum(1, t / 0.0003) * soft, 0, 0.02)


def bonk(name, f0=523.0):
    """反手用杖敲脑袋的「梆」：空心木头的一声，音高往下掉一点，带点卡通味。"""
    t = T(0.45)
    r = R(name)
    f = f0 * (1 + 0.12 * np.exp(-t * 60))
    y = gsin(f) * np.exp(-t * 14) + 0.45 * gsin(2.7 * f, ph0=0.3) * np.exp(-t * 24) + 0.25 * gsin(4.6 * f) * np.exp(-t * 38)
    y += bp(r.standard_normal(len(t)), 1200, 6000) * np.exp(-t * 300) * 0.6
    return edge(y * np.minimum(1, t / 0.0005), 0, 0.02)


def gust(name, sec=0.6):
    """一阵风：带通噪声的中心频率鼓起来再落下。"""
    t = T(sec)
    u = t / sec
    y = normalize(vfilt(R(name).standard_normal((len(t), 2)), 500 * (2200 / 500) ** np.sin(np.pi * u), "bandpass", width=2.0))
    return y * (np.sin(np.pi * u) ** 1.5)[:, None]


def cape_flap(name):
    """披风「啪嗒」糊到脸上：两下布料拍打。"""
    t = T(0.3)
    n = len(t)
    r = R(name)
    y = np.zeros(n)
    for d, g in ((0.0, 1.0), (0.07, 0.6)):
        s = int(d * SR)
        x = t[:n - s]
        y[s:] += bp(r.standard_normal(n - s), 300, 3000) * np.exp(-x * 45) * g
    return edge(y, 0.001, 0.02)


def power_down(sec=0.8, f0=1000.0, f1=160.0):
    """录制灯灭「嘟——」：一声电子长音，先稳住再往下滑，越滑越弱。"""
    t = T(sec)
    u = t / sec
    f = f0 * (f1 / f0) ** (u ** 1.6)
    y = gsin(f) + 0.25 * gsin(2 * f, ph0=0.2)
    return y * np.minimum(1, t / 0.004) * (1 - 0.35 * u) * np.clip((sec - t) / 0.06, 0, 1)


def creak(name, sec=0.5):
    """慢慢转头的「吱——」：很密的摩擦（低频锯齿过两个共鸣），音高慢慢往下走。"""
    t = T(sec)
    u = t / sec
    rate = 58 - 22 * u + 6 * np.sin(2 * np.pi * 3 * t)
    y = bp(saw(rate, len(t)), 800, 3200) + 0.5 * bp(R(name).standard_normal(len(t)), 1500, 4000) * 0.2
    return y * np.sin(np.pi * u) ** 0.8


def robot_yawn(name, f0=900.0):
    """小机器人打哈欠：一声先往上、再往下耷拉的电子「呜~」（不是人声）。"""
    t = T(0.45)
    u = t / 0.45
    f = f0 * (1 + 0.25 * np.sin(np.pi * np.minimum(1, u * 1.6))) * 2 ** (-7 * u ** 1.5 / 12)
    y = lp(pulse(f, len(t), 0.4), 2500) * 0.4 + 0.3 * gsin(f)
    return y * np.sin(np.pi * u) ** 0.8


def gurgle(name, sec):
    """慢慢沉进水里：咕嘟咕嘟往上冒的气泡 + 低低的水声。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    y = lp(r.standard_normal(n), 500) * 0.25
    for _ in range(int(9 * sec)):
        t0 = r.random() * (sec - 0.08)
        f0 = 260 + 500 * r.random()
        s = int(t0 * SR)
        m = int(0.06 * SR)
        x = np.arange(m) / SR
        y[s:s + m] += np.sin(2 * np.pi * np.cumsum(f0 * (1 + 2.5 * x / 0.06)) / SR) * np.exp(-x * 50) * 0.5
    return y * np.minimum(1, t / 0.1) * np.clip((sec - t) / 0.15, 0, 1)


def tink(name, f=1900.0):
    """气泡尾巴点一下天线：「叮」一小下 + 天线弹一下的颤音。"""
    t = T(0.3)
    y = modal(t, ((f, 0.5, 25), (2.4 * f, 0.2, 40)))
    y += gsin(320 * (1 + 0.08 * np.sin(2 * np.pi * 18 * t))) * np.exp(-t * 12) * 0.35
    return edge(y * np.minimum(1, t / 0.0005), 0, 0.02)


def inflate(name, sec, f0, f1):
    """气泡胀大：橡皮拉伸的「吱——呜」（往上走的粗糙脉冲波 + 一点气流）。"""
    t = T(sec)
    u = t / sec
    f = f0 * (f1 / f0) ** u
    y = lp(pulse(f * (1 + 0.02 * np.sin(2 * np.pi * 18 * t)), len(t), 0.3), 1800) * 0.5
    y += bp(R(name).standard_normal(len(t)), 600, 3000) * 0.25
    return y * np.minimum(1, t / 0.03) * np.clip((sec - t) / 0.05, 0, 1) * (0.6 + 0.4 * u)


def big_pop(name, size=1.0):
    """气泡被盖破：低沉的「啵」（音高往上一弹）+ 一团气爆 + 低频一震。size 越大越低、越响、越长。"""
    t = T(0.6 * size ** 0.5)
    n = len(t)
    r = R(name)
    f = 140 / size ** 0.4 * (1 + 2.2 * np.minimum(1, t / 0.04) ** 0.6)
    tone = gsin(f) * np.exp(-t * 14 / size ** 0.3) * np.minimum(1, t / 0.001)
    burst = bp(r.standard_normal(n), 400, 6000) * np.exp(-t * 45) * 0.8
    sub = gsin(45 + 50 * np.exp(-t * 30)) * np.exp(-t * 8) * 0.7 * size
    return edge(np.tanh(1.3 * (tone + burst + sub)) / np.tanh(1.3), 0, 0.03)


def drop_plink(name):
    """一滴水落回水面：很短的往上滑的「叮」。"""
    t = T(0.08)
    f = (700 + 600 * R(name).random()) * (1 + 1.2 * t / 0.08)
    return gsin(f) * np.exp(-t * 60) * np.minimum(1, t / 0.0005)


def box_thud(name, pitch=1.0, weight=1.0, wet_g=1.0):
    """纸盒落地：空空的纸板「嘭」+ 一点水声。wet_g = 0 去掉那点水声（12-02 第二轮加的开关：盒子砸在盒子上用；
    默认 1，和原来逐采样点一样）。"""
    t = T(0.4)
    n = len(t)
    r = R(name)
    body = modal(t, ((150 * pitch, 0.7, 22), (260 * pitch, 0.5, 28), (410 * pitch, 0.3, 36), (690 * pitch, 0.15, 50)), r.random(4) * 6)
    slap = bp(r.standard_normal(n), 400, 3500) * np.exp(-t * 90) * 0.7
    thump = gsin(70 * pitch + 40 * np.exp(-t * 40)) * np.exp(-t * 25) * 0.5 * weight
    wet = bp(r.standard_normal(n), 1000, 6000) * np.exp(-t * 30) * 0.12 * wet_g
    return edge((body + slap + thump + wet) * np.minimum(1, t / 0.0008), 0, 0.02)


def lid_tap(name, pitch=1.0):
    """掀盒盖的「嗒」：纸板盖子弹开的一声脆响。"""
    t = T(0.15)
    y = modal(t, ((900 * pitch, 0.5, 70), (1450 * pitch, 0.4, 90), (2300 * pitch, 0.25, 120)))
    y += bp(R(name).standard_normal(len(t)), 1500, 7000) * np.exp(-t * 400) * 0.8
    return edge(y * np.minimum(1, t / 0.0003), 0, 0.01)


def pile_rumble(name, sec):
    """盒子堆开始抖、往上长：低频隆隆越来越响 + 盒子互相磕的零碎声。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    u = t / sec
    low = unit_rms(lp(r.standard_normal(n), 120, 4)) * 0.5 + 0.3 * np.sin(2 * np.pi * 41 * t)
    env = (0.2 + 0.8 * u ** 1.4) * np.minimum(1, t / 0.05)
    knocks = A.crackle(n, r, 0.0008 + 0.004 * u ** 2, 200, 1800) * 2.0
    return np.tanh(1.2 * low * env) + knocks * env


def hum_on(name, sec=0.35, f0=55.0):
    """「嗡」：盒子身子通电，低低的一声往上冲。"""
    t = T(sec)
    f = f0 * (1 + np.minimum(1, t / 0.12))
    y = lp(saw(f, len(t)) + 0.5 * pulse(f * 1.01, len(t), 0.5), 900)
    return y * np.minimum(1, t / 0.01) * np.exp(-t * 4) * np.clip((sec - t) / 0.05, 0, 1) * 0.7


def glass_crack(name):
    """屏幕裂开：一串很密的玻璃噼啪 + 几声高的「叮」。"""
    t = T(0.35)
    n = len(t)
    r = R(name)
    crk = A.crackle(n, r, 0.4 * np.exp(-t * 25), 2500, 12000) * 1.5
    ping = modal(t, ((3100, 0.3, 30), (4700, 0.2, 40), (6900, 0.12, 55)))
    snap = hp(r.standard_normal(n), 3000) * np.exp(-t * 500) * 0.8
    return edge(crk + ping + snap, 0, 0.02)


def giant_msg(on=0.22, gap=0.1, f=196.0):
    """大怪吼出来的「在吗」：把手机消息的「嘀嘀」压低三个八度、加粗加脏，像两声巨大的喇叭。"""
    total = 2 * on + gap
    t = T(total)
    n = len(t)
    y = saw(f, n) + 0.7 * pulse(f * 1.005, n, 0.4) + 0.5 * saw(f * 0.5, n)
    y = lp(np.tanh(2.2 * y), 1600)
    g = np.zeros(n)
    for a in (0.0, on + gap):
        g[int(a * SR):int((a + on) * SR)] = 1
    k = int(0.015 * SR)
    g = np.convolve(g, np.ones(k) / k, mode="same")
    return y * g * 0.6


def bell_arp(notes, step_frames):
    """一串往上的小铃（LEVEL UP 和六格一起闪用）：每 step_frames 帧一个音（按帧写的间隔，跟着画面变快）。"""
    step = step_frames / SFPS
    L = int((step * len(notes) + 1.5) * SR)
    y = np.zeros(L)
    for k, m in enumerate(notes):
        g = celesta(m, 1.5)
        s = int(k * step * SR)
        y[s:s + len(g)] += g
    return y


def paper_flap(name, sec=0.18):
    """纸角一抖 / 日历纸一翻：轻轻的纸声。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    y = bp(r.standard_normal(n), 1500, 7000) * np.exp(-t * 40) + A.crackle(n, r, 0.08 * np.exp(-t * 30), 2000, 8000)
    return edge(y * np.minimum(1, t / 0.002), 0, 0.02)


def vein_pop():
    """太阳穴冒青筋的「嘣」：很快往上弹的短音 + 一下弹簧颤。"""
    t = T(0.3)
    f = 300 * (1 + 2.5 * np.minimum(1, t / 0.03)) * (1 + 0.06 * np.sin(2 * np.pi * 22 * t) * np.exp(-t * 10))
    y = gsin(f) * np.exp(-t * 12) + 0.3 * gsin(2 * f) * np.exp(-t * 18)
    y += hp(R("vein").standard_normal(len(t)), 3000) * np.exp(-t * 800) * 0.5
    return edge(y * np.minimum(1, t / 0.0005), 0, 0.02)


def rattle(name, sec=0.28, rate=26.0):
    """杖在头顶抖：一串很快的「咯咯咯」（木头和金属互相磕）。"""
    t = T(sec)
    r = R(name)
    g = (0.5 + 0.5 * np.cos(2 * np.pi * rate * t)) ** 8
    y = (bp(r.standard_normal(len(t)), 600, 4000) + modal(t, ((1300, 0.4, 0.0), (2100, 0.25, 0.0)))) * g
    return y * np.sin(np.pi * t / sec) ** 0.7


def patter(name, sec, rate=16.0):
    """连滚带爬：一串乱的小脚步 + 小水花。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    y = np.zeros(n)
    tt = 0.0
    while tt < sec - 0.05:
        s = int(tt * SR)
        m = min(int(0.05 * SR), n - s)
        x = np.arange(m) / SR
        y[s:s + m] += (modal(x, ((1200 + 600 * r.random(), 0.4, 70),)) + bp(r.standard_normal(m), 900, 5000) * np.exp(-x * 80)) * 0.6
        tt += (1 + 0.5 * r.random()) / rate
    return y


def chalk(name, sec=0.25):
    """粉笔在场记板上添一笔的「吱」（12-02 第二轮，第 4 段修改用）：和转头的「吱」（creak）同一个做法——很密的锯齿摩擦
    过共鸣——只是摩擦更快、共鸣高一截，再带一丝尖的啸音；起音快，笔划完 40 毫秒收掉。"""
    t = T(sec)
    n = len(t)
    u = t / sec
    r = R(name)
    rate = 110 + 30 * np.sin(np.pi * u) + 10 * np.sin(2 * np.pi * 11 * t)
    y = bp(saw(rate, n), 1800, 5500) + 0.3 * bp(r.standard_normal(n), 2500, 8000)
    y += 0.2 * gsin(2900 * (1 + 0.015 * np.sin(2 * np.pi * 13 * t))) * np.sin(np.pi * u) ** 2
    return y * np.minimum(1, t / 0.008) * np.clip((sec - t) / 0.04, 0, 1)


def sizzle(name, sec):
    """摄像机短路冒烟的「滋滋」（12-02 第二轮，第 4 段修改用）：一层断断续续的电流声（120 Hz 锯齿只留 1.5–6 kHz，
    和旧片 zap 里那层电流同一个做法，一阵一阵忽强忽弱，最弱也留 1/4）+ 稀疏的小电火花（A.crackle）。止处 20 毫秒收掉。"""
    t = T(sec)
    n = len(t)
    r = R(name)
    hum = bp(saw(120 * (1 + 0.01 * np.sin(2 * np.pi * 2.3 * t)), n), 1500, 6000)
    flick = np.clip(0.55 + 0.6 * unit_rms(lp(r.standard_normal(n), 9)), 0.25, 1.0)
    sparks = A.crackle(n, r, 0.0015, 2500, 9000) * 1.6
    return (hum * flick + sparks) * np.minimum(1, t / 0.06) * np.clip((sec - t) / 0.02, 0, 1)


def stamp_big():
    """盖在大怪脸上的那一下：比平常的「啪」重得多，35 毫秒后突然收住（画面定 4 帧）。"""
    y = D.stamp_pa("min_stamp_boss", weight=1.6, tok=-5.0, sink=False)
    hit = D.stab_hit()
    n = max(len(y), len(hit))
    out = np.zeros(n)
    out[:len(y)] += y * np.where(np.arange(len(y)) / SR < 0.035, 1.0, 0.04)
    out[:len(hit)] += hit
    return out


def build_sfx():
    fx = LinBus()        # 普通音效
    held = LinBus()      # 盖在大怪脸上那一下：不受之后「定 4 帧」抽空影响
    zz = LinBus()        # 打呼：单独一路，醒着的时候关掉
    boom = LinBus()      # 连环爆：单独一路，过软饱和，全片最响
    C = CUE
    PAN_CLOCK, PAN_BOTS, PAN_ITEMS, PAN_TB, PAN_SIGN = -0.35, 0.3, 0.25, -0.45, -0.35

    # ── 全片：时间牌「咚」、任务栏「叮」、「妥」印起飞、六格一起闪
    for k, (seg, f) in enumerate(zip(SIGN, C["dongs"])):
        fx.add(wood_dong(f"dong{k}"), f, 0.42, pan=0.0 if SIGN_EYE[seg] else PAN_SIGN, send=0.1)
    for k, f in enumerate(C["fly"]):
        fx.add(D.swish(f"min_fly{k}", sec=P.TB_FLY / SFPS, f0=1200.0, f1=4200.0), f, 0.06, pan=-0.3)   # 飞 TB_FLY 帧
    for k, (f, m) in enumerate(zip(C["dings"], DING_NOTES)):
        fx.add(D.ding(mtof(m), f"min_ding{k}"), f, 0.26, pan=PAN_TB, send=0.12)
    fx.add(kuang("tb_slam"), C["tb_slam"], 0.42, pan=PAN_TB * 0.8, send=0.1)
    fx.add(bell_arp(DING_NOTES, 0.35), C["tb_flash_all"], 0.07, pan=PAN_TB, send=0.2)

    # ── 打呼（醒着的时候整路关掉，见最后的 snore_off）
    snores = ((C["snore_first"], {}), (C["alarm_off"] + 1, {}), (C["quiet1"][0], dict(inhale=0.42, exhale=0.32, gap=0.05)),
              (C["stand"] - 2, dict(pitch=1.06)), (C["z8"], {}), (C["z8"] + 46, {}), (C["back_sleep"], {}))
    for k, (f, kw) in enumerate(snores):
        zz.add(snore(f"snore{k}", **kw), f, 0.34, pan=-0.05, send=0.05)

    # ── T 片头牌
    a, b = C["title_fall"], C["title_boom"]
    fx.add(fall_air("title_air", secs(a, b) + 0.02), a, 0.22, send=0.05)
    hit, sp = boom_title()
    fx.add(hit, b, 0.55, send=0.15)
    fx.add(sp, b + 0.4, 0.5, send=0.15)
    fx.add(lip_smack(), C["lip_smack"], 0.1)
    fx.add(D.splash("min_roll", 0.45, spray_hi=3000.0, spray_g=0.35), C["roll_over"], 0.16, pan=-0.05)
    fx.add(D.gulp(), C["title_sink"], 0.32, send=0.06)
    fx.add(D.bloop("min_title_sink", 220.0, 90.0, 1.6), C["title_sink"], 0.2)

    # ── 闹钟（第 1 段两次，第二次更响；第 9 段狂响到片尾）
    a0, a1, a2 = C["alarm_off"], C["clock_pop1"], C["smash1"]
    ring = D.alarm_ring(secs(a0, a2), name="min_alarm1")
    tt = np.arange(len(ring)) / SR
    x = np.clip((tt - secs(a0, a1)) / 0.06, 0, 1)
    far = (0.35 + 0.15 * np.minimum(1, tt / secs(a0, a1))) * (1 - x)
    ring = lp(ring, 1400) * far[:, None] + ring * x[:, None]
    fx.add(ring, a0, 0.19, pan=PAN_CLOCK)
    for k, (pop, stop) in enumerate(((a1, a2), (C["clock_pop2"], C["smash2"]))):
        fx.add(D.bloop(f"min_clock_pop{k}", 150.0, 560.0), pop, 0.38, pan=PAN_CLOCK, send=0.05)
        fx.add(D.splash(f"min_clock_sp{k}", 0.35), pop, 0.16, pan=PAN_CLOCK)
        fx.add(clock_rattle(secs(pop, stop), f"min_clock_rattle{k}"), pop, 0.06 + 0.05 * k, pan=PAN_CLOCK)
    ring2 = D.alarm_ring(secs(C["clock_pop2"], C["smash2"]), name="min_alarm2")
    fx.add(ring2, C["clock_pop2"], 0.27, pan=PAN_CLOCK)
    fx.add(D.swish("min_raise1", 0.25, 500.0, 1800.0), C["raise1"], 0.12, pan=-0.1)
    fx.add(D.smash(), C["smash1"], 0.42, pan=PAN_CLOCK * 0.6, send=0.1)
    fx.add(D.splash("min_smash_sp1", 0.9, spray_hi=2000.0, spray_g=0.45), C["smash1"] + 0.3, 0.4, pan=PAN_CLOCK, send=0.12)
    fx.add(D.gulp(), C["smash1"] + 3, 0.22, pan=PAN_CLOCK)
    s2 = C["smash2"]
    fx.add(D.smash(), s2, 0.5, pan=PAN_CLOCK * 0.6, send=0.1)
    fx.add(A.heavy_hit("min_smash2", f_hi=90.0, f_lo=38.0, sub_dec=4.0, punch=0.7, crack=0.0, sec=0.8), s2, 0.32, pan=PAN_CLOCK * 0.5)
    fx.add(D.splash("min_smash_sp2", 1.2, spray_hi=2200.0, spray_g=0.5), s2 + 0.3, 0.45, pan=PAN_CLOCK, send=0.12)
    fx.add(D.boing("min_recoil", 120.0, 1.0), s2 + 0.5, 0.3, pan=0.0, send=0.08)
    fx.add(D.swish("min_situp", 0.2), s2 + 1.5, 0.14, pan=-0.1)
    for k in range(3):
        fx.add(whoop(f"min_fly_bot{k}", (520, 600, 700)[k], (1500, 1700, 1950)[k]), C["bots_fly"] + 0.7 * k, 0.12, pan=PAN_BOTS + 0.15 * k)
        fx.add(D.tap_land(f"min_land{k}", (0.85, 1.0, 1.2)[k]), C["bots_land"][k], 0.2, pan=PAN_BOTS + 0.15 * k, send=0.06)
    fx.add(D.swish("min_stand", 0.3, 400.0, 1500.0), C["stand"], 0.12, pan=-0.05)
    fx.add(float_air("min_float"), C["sleepwalk"], 0.07, pan=PAN_BOTS, send=0.15)
    a3 = C["alarm3"]
    fx.add(D.bloop("min_clock_pop3", 150.0, 560.0), a3, 0.4, pan=PAN_CLOCK, send=0.05)
    fx.add(D.splash("min_clock_sp3", 0.35), a3, 0.16, pan=PAN_CLOCK)
    sec3 = secs(a3, TOTAL_FRAMES)
    fx.add(D.alarm_ring(sec3, name="min_alarm3"), a3, 0.27, pan=PAN_CLOCK)
    fx.add(D.alarm_ring(sec3, name="min_alarm3b"), a3 + 0.55, 0.12, pan=PAN_CLOCK - 0.15)
    fx.add(clock_rattle(sec3, "min_clock_rattle3"), a3, 0.12, pan=PAN_CLOCK)

    # ── 1 段收尾：任务栏砸下（全片顶上已加「哐」），杖戳水
    th, bl, sp = plunk("plant")
    fx.add(th, C["staff_plant"], 0.35)
    fx.add(bl, C["staff_plant"], 0.25, send=0.05)
    fx.add(sp, C["staff_plant"] + 0.3, 0.22)

    # ── 2 上午 9:00
    pp, sp1 = C["phone_pop"], C["stamp_phone"]
    fx.add(D.bloop("min_phone_pop", 170.0, 620.0), pp, 0.36, pan=PAN_ITEMS, send=0.06)
    fx.add(D.splash("min_phone_sp", 0.3), pp, 0.14, pan=PAN_ITEMS)
    L = secs(pp, sp1)
    fx.add(buzz([(0.0, 0.38), (0.5, L)], "min_buzz0"), pp, 0.22, pan=PAN_ITEMS)
    p2 = C["phones2"]
    pa, pb = C["stamps_pair"]
    for k, (f, stop, pan) in enumerate(((p2, pa, 0.4), (p2 + 2, pb, 0.1))):
        fx.add(D.bloop(f"min_phone2_{k}", (180, 200)[k], (640, 700)[k]), f, 0.32, pan=pan, send=0.06)
        fx.add(buzz([(0.0, secs(f, stop))], f"min_buzz{k + 1}", 168.0 + 9 * k), f, 0.2, pan=pan)
        fx.add(D.tap_land(f"min_massage_land{k}", 1.0 + 0.2 * k), C["massage"] + 1.5 * k, 0.18, pan=pan)
        fx.add(bot_rattle(secs(C["massage"] + 1.5 * k, stop), f"min_massage{k}"), C["massage"] + 1.5 * k, 0.16, pan=pan)
    stamps = [sp1, pa, pb, *C["stamp_run"], C["stamp_tower"], C["stamp_qr"], C["stamp_cam"], C["stamp_board"], C["pop_big"]]
    for k, f in enumerate(stamps):
        run = f in C["stamp_run"]
        j = C["stamp_run"].index(f) if run else 0
        fx.add(D.stamp_pa(f"min_stamp{k}", weight=1.0, tok=(j * 0.8 if run else 0.0)), f, 0.36 if not run else 0.32 + 0.015 * j,
               pan=PAN_ITEMS * (0.4 + 0.3 * math.sin(k * 1.7)), send=0.08)
    for k, f in enumerate((pa, pb)):
        fx.add(D.splash(f"min_butt{k}", 0.4, attack=0.0015, spray_dec=18.0), f + 4, 0.22, pan=(0.4, 0.1)[k])
    fx.add(D.bloop("min_paper_pop", 200.0, 700.0), C["paper_pop"], 0.32, pan=PAN_ITEMS + 0.1, send=0.06)
    fx.add(paper_flap("min_paper_pop_f", 0.25), C["paper_pop"] + 1, 0.12, pan=PAN_ITEMS + 0.1)
    # （12-02 第二轮删掉：五连盖前三下 +5、+8 帧的 6 声 bloop「一摞冒出两摞」——画面上已经没有这件事，第 2 段修改提的）
    # ── 第 2 段修改（12-02 第二轮，改稿那一路提的）的帧：都从卡点表推，括号里是现在的全片帧
    fix2_paper_land = tuple(f + d for f, d in zip(C["stamp_run"][:4], (9, 8, 7, 6)))   # 纸摞落到纸堆上（279、296、310、321）
    fix2_fish = tuple(f + 1 for f in fix2_paper_land[:2])                              # 小机器人从水里捞纸（280、297）
    fix2_phone_sink = (sp1 + 11, pb + 8)                                               # 手机沉下去：第一台 / 后两台（196、244）
    for k, f in enumerate(fix2_paper_land):    # 【第 2 段修改】纸摞落到纸堆上的闷「啪嗒」，全片 279、296、310、321，第一下最轻、越往后越重
        fx.add(D.thud_soft(f"min_paper_land{k}", 95.0 - 8 * k), f, 0.13 + 0.06 * k, pan=0.3)              #   闷的身子
        fx.add(cape_flap(f"min_paper_land_c{k}"), f, 0.06 + 0.03 * k, pan=0.3)                             #   「啪嗒」（300–3000 Hz 两下拍打）
        fx.add(lp(paper_flap(f"min_paper_land_f{k}", 0.16), 4000), f, 0.04 + 0.02 * k, pan=0.3)           #   一点纸声，压在 4 kHz 以下
    for k, f in enumerate(fix2_fish):          # 【第 2 段修改】小机器人从水里捞纸的小水声，全片 280、297
        fx.add(D.splash(f"min_fish{k}", 0.25, attack=0.0015, spray_dec=20.0), f, 0.18, pan=PAN_BOTS)
    for k, f in enumerate(fix2_phone_sink):    # 【第 2 段修改·可选 O1】手机沉下去，很轻的「咕嘟」，全片 196、244（不用碎裂、压扁的声音）
        fx.add(D.gulp(), f, 0.09, pan=PAN_ITEMS)
    for k in range(2):
        fx.add(pat(f"min_pat{k}"), C["bigbot_pat"] + 3 * k, 0.24, pan=PAN_BOTS)
    t0, t1 = C["tower"]
    fx.add(rise_whoosh("min_tower", secs(t0, t1)), t0, 0.26, pan=0.3, send=0.08)
    fx.add(D.slide_whistle(secs(t0, t1)), t0, 0.13, pan=0.45, send=0.1)
    for k, pn in enumerate((-0.55, 0.65)):   # 【第 2 段修改·可选 O2】纸塔长高、两边飞散纸：rise_whoosh 上面一层很轻的纸哗哗声，全片 334–342
        fx.add(paper_rush(f"min_tower_paper{k}", secs(t0, t0 + 9), 0.12), t0 + 0.5 * k, 0.07, pan=pn)
    fx.add(paper_flap("min_kai_slap2", 0.12), t0 + 6, 0.16, pan=0.4)   # 【第 2 段修改·可选 O3】「改」糊到大号头上，纸拍上去的「啪嗒」，全片 340（纸塔「嗖」后 6 帧）
    fx.add(cape_flap("min_kai_slap2_b"), t0 + 6, 0.06, pan=0.4)        #   同一下的「啪」身子（布料拍打那一声，压得很小）
    fx.add(sparkle("min_twinkle", (96, 100, 103)), t1 + 1, 0.12, pan=0.7, send=0.25)
    fx.add(paper_rush("min_collapse", 0.7, 0.35), C["stamp_tower"] + 1, 0.3, pan=0.2, send=0.08)
    fx.add(D.splash("min_collapse_sp", 1.0, spray_hi=3500.0), C["stamp_tower"] + 4, 0.3, pan=0.2, send=0.1)

    # ── 3 中午 12:00
    fx.add(D.surge(), C["qr_rise"], 0.3, pan=0.3, send=0.08)
    for k, (f, n_, size, fb) in enumerate(((C["beep_small"], 1, 0.7, 330.0), (C["beep_mid"], 1, 0.85, 250.0),
                                           (C["beep_big"], 3, 1.3, 160.0))):
        fx.add(error_beep(n_), f, 0.2 + 0.04 * k, pan=0.3)
        fx.add(D.boing(f"min_boing{k}", fb, size), f + (5 if k < 2 else 1), 0.32 + 0.12 * k, pan=0.35, send=0.08)
    # （12-02 第二轮删掉：beep_mid + 5 帧那声 paper_flap「中号头上纸盒飞出去」——纸盒已经删了，第 3 段修改提的）
    a, b = C["fall_whistle"]
    fx.add(D.fall_whistle(secs(a, b)), a, 0.2, pan=0.3, send=0.06)
    fx.add(A.heavy_hit("min_bounce_big", f_hi=90.0, f_lo=45.0, sub_dec=8.0, punch=0.5, crack=0.3, sec=0.5), C["beep_big"], 0.3, pan=0.3)
    # ── 第 3 段修改（12-02 第二轮，扫码那一路提的）的帧：「改」从右上方飘进来、拍在水面、沉下去，都从大号砸中（beep_big）往后数
    fix2_kai_fall, fix2_kai_slap, fix2_kai_sink = C["beep_big"] + 7, C["beep_big"] + 11, C["beep_big"] + 14   # 436、440、443
    if False:   # 12-02 晚主会话：第 3 段那张「改」不出了（m3_world.SHEET_SHOW = False），配它的四声一起停；改 True 恢复
        fx.add(D.swish("min_kai_fall", 0.16, 3200.0, 1400.0), fix2_kai_fall, 0.1, pan=0.7)    # 【第 3 段修改】纸片飘落的轻「唰」，全片 436–437，偏右，比 429「哔哔哔」小得多
        fx.add(paper_flap("min_kai_fall_f", 0.2), fix2_kai_fall, 0.12, pan=0.7)               #   同一下的纸声
        fx.add(D.splash("min_kai_slap", 0.22, spray_hi=5000.0, attack=0.0015, spray_dec=22.0), fix2_kai_slap, 0.14, pan=0.7)   # 【第 3 段修改】纸拍在水面上的小「啪嗒」，全片 440，偏右
        fx.add(D.gulp(), fix2_kai_sink, 0.12, pan=0.7)                                         # 【第 3 段修改】纸沉下去，很轻的咕嘟，全片 443，偏右
    for k in range(3):
        fx.add(D.thud_soft(f"min_sit{k}", (62, 72, 84)[k]), C["sit_row"] + 0.6 * k, 0.4, pan=0.2 + 0.15 * k)
    fx.add(D.swish("min_look", 0.15, 900.0, 2400.0), C["look_back"], 0.08, pan=0.3)
    for k, f in enumerate(C["steps3"]):
        fx.add(D.step_wet(k), f, 0.42, pan=0.05 + 0.1 * k, send=0.02)
    fx.add(D.scan_beep(), C["scan_ok"], 0.26, pan=0.15)
    fx.add(D.gulp(), C["stamp_qr"] + 4, 0.34, pan=0.3, send=0.04)
    for k in range(3):
        fx.add(D.tap_land(f"min_hop{k}", (0.9, 1.05, 1.2)[k]), C["stamp_qr"] + 5 + 2 * k, 0.14, pan=PAN_BOTS + 0.1 * k)

    # ── 4 下午 3:00
    fx.add(D.surge()[:, ::-1], C["cam_rise"], 0.26, pan=0.3, send=0.08)
    for k in range(2):
        fx.add(D.click_ka(20 + k), C["cam_rise"] + 8 + 3 * k, 0.16, pan=0.35)
    for k, f in enumerate(C["clacks"]):
        fx.add(clapper(f"min_clack{k}", soft=0.6 if k == 3 else 1.0), f, 0.34, pan=0.15, send=0.1)
    fx.add(D.swish("min_pose", 0.3, 600.0, 2600.0), C["clacks"][0] + 1, 0.12)
    fx.add(D.bloop("min_wave", 260.0, 820.0, 0.8), C["bigbot_wave"], 0.2, pan=PAN_BOTS)
    fx.add(bonk("min_bonk"), C["bonk"], 0.4, pan=0.15, send=0.06)
    fx.add(D.splash("min_bonk_sp", 0.55, attack=0.0015), C["bonk"] + 4, 0.26, pan=0.2)
    fx.add(gust("min_gust"), C["gust"], 0.22, send=0.05)
    fx.add(cape_flap("min_cape"), C["gust"] + 4, 0.25, pan=-0.05)
    fx.add(D.swish("min_pose3", 0.3, 600.0, 2600.0), C["clacks"][2] + 1, 0.12)
    fx.add(power_down(), C["rec_off"], 0.17, pan=0.2, send=0.05)
    # 转头「吱」：原来写死 0.5 秒，正好是转头到盖摄像机的 12 帧；12-03 提速改成按这两帧算（原速下仍是 0.5 秒），免得拖过盖章
    fx.add(creak("min_neck", secs(C["turn_head"], C["stamp_cam"])), C["turn_head"], 0.06, pan=0.0)
    fx.add(D.splash("min_cam_sp", 1.2, spray_hi=3000.0), C["stamp_cam"] + 1, 0.36, pan=0.25, send=0.1)
    fx.add(kuang("cam_clatter", 0.7, 0.8, 0.5), C["stamp_cam"] + 2, 0.12, pan=0.25)
    fx.add(D.splash("min_board_sp", 0.6), C["stamp_board"] + 1, 0.26, pan=0.2, send=0.08)
    # ── 第 4 段修改（12-02 第二轮，拍摄那一路提的）的帧：粉笔四笔从四次「咔」往前数，扑腾从风往后数，咔哒、冒烟从录制灯灭往后数
    fix2_chalk = tuple((f - back, nf) for f, back, nf in zip(C["clacks"], (9, 9, 9, 8), (6, 6, 6, 5)))   # （起帧, 几帧）：(521, 6) (571, 6) (619, 6) (690, 5)
    fix2_flail = tuple(C["gust"] + d for d in (7, 10, 13))                                                # 600、603、606（597 那一声 cape_flap 不动）
    fix2_click = (C["rec_off"] + 2, C["rec_off"] + 4.5)                                                    # 660、662.5（658–664 机身往前一栽）
    fix2_smoke = (C["rec_off"] + 1, C["stamp_cam"])                                                        # 659 起，到 686 盖摄像机前收住（659–685）
    for k, (f, nf) in enumerate(fix2_chalk):   # 【第 4 段修改】小号给场记板添一笔：短促的粉笔划板「吱」，全片 521–526、571–576、619–624、690–694
        fx.add(chalk(f"min_chalk{k}", nf / SFPS), f, (0.14, 0.14, 0.14, 0.2)[k], pan=0.1)   # 最后一笔紧跟盖摄像机的水花，大一点才露得出来
    for k, f in enumerate(fix2_flail):         # 【第 4 段修改】他在披风底下乱扑腾：3 下短的布料扑腾声，全片 600、603、606
        fx.add(cape_flap(f"min_cape_flail{k}"), f, (0.28, 0.24, 0.2)[k], pan=(-0.15, 0.0, -0.1)[k])   # 风声 600 帧最响，前一下要大一点才露得出来
    fx.add(D.click_ka(22), fix2_click[0], 0.12, pan=0.3)               # 【第 4 段修改】机身往前一栽，零件松掉的「咔」，全片 660
    fx.add(D.click_ka(23, heavy=True), fix2_click[1], 0.07, pan=0.3)   #   紧跟着的「哒」，全片 662.5
    fx.add(sizzle("min_short", secs(*fix2_smoke)), fix2_smoke[0], 0.22, pan=0.3)   # 【第 4 段修改】摄像机冒烟：一层很轻的短路漏电「滋滋」，全片 659–685，顺带补上 677–685 那 0.38 秒

    # ── 5 傍晚 6:00
    for k, f in enumerate(C["yawns"]):
        fx.add(robot_yawn(f"min_yawn{k}", (980, 820, 700)[k]), f, 0.07, pan=PAN_BOTS + 0.1 * k, send=0.1)
    fx.add(msg_beeps(2), C["msg1"], 0.24, pan=0.1)
    a, b = C["sink5"]
    fx.add(gurgle("min_sink", secs(a, b) + 0.4), a, 0.32, pan=0.05)
    for k, f in enumerate(C["tail_taps"]):
        fx.add(tink(f"min_tink{k}", 1900.0 + 220 * k), f, 0.18, pan=0.0 + 0.2 * k, send=0.08)
    fx.add(msg_beeps(2), C["msg2"], 0.26, pan=0.1)
    fx.add(inflate("min_inflate1", 0.45, 160.0, 260.0), C["msg2"] + 1, 0.14, pan=0.1)
    fx.add(msg_beeps(4), C["msg3"], 0.28, pan=0.1)
    fx.add(inflate("min_inflate2", 0.6, 110.0, 200.0), C["msg3"] + 1, 0.2, pan=0.05)
    fx.add(gurgle("min_press", 0.6), C["msg3"] + 5, 0.22)
    pb_ = C["pop_big"]
    fx.add(D.splash("min_leap", 1.1, spray_hi=5000.0), pb_ - 2, 0.32, send=0.1)
    fx.add(big_pop("min_pop_big", 2.0), pb_, 0.5, send=0.15)
    r = R("foam")
    for k in range(16):
        f = pb_ + 3 + 26 * r.random() ** 1.3
        g, pn = 0.1 * (1 - 0.5 * (f - pb_) / 30), -0.6 + 1.2 * r.random()
        fx.add(A.pop(k % 6), f, 0.4 * g, pan=pn)
        fx.add(drop_plink(f"min_foam{k}"), f, 0.3 * g, pan=pn)
    d0, d1 = C["drip"]
    for k in range(5):
        fx.add(drop_plink(f"min_drip{k}"), d0 - 2 + (d1 - d0) * k / 4.5, 0.12, pan=-0.2 + 0.1 * k)
    fx.add(msg_beeps(1, f=3200.0, on=0.045), C["msg_tiny"], 0.2, pan=0.05)
    fx.add(A.pop(3), C["flick"], 0.24, pan=0.2, send=0.05)
    fx.add(D.swish("min_flick", 0.12, 1200.0, 3600.0), C["flick"], 0.1, pan=0.2)

    # ── 6 晚上 9:00
    ab = C["ai_box"]
    fx.add(fall_air("min_box_air", secs(SIGN["6"] + 2, ab), 1000.0, 3000.0), SIGN["6"] + 2, 0.08, pan=0.1)
    fx.add(box_thud("min_ai_box", 0.9, 1.2), ab, 0.45, pan=0.1, send=0.08)
    for k, f in enumerate(C["lids"]):
        fx.add(lid_tap(f"min_lid{k}", 1.0 + 0.15 * k), f, 0.3, pan=0.1, send=0.08)
    fx.add(sparkle("min_glow", (84, 88, 91, 96, 100), 0.06, 0.8), C["lids"][0] + 2, 0.06, pan=0.15, send=0.3)
    for k, f in enumerate(C["two_boxes"]):
        fx.add(box_thud(f"min_two{k}", 1.05 + 0.1 * k), f, 0.32, pan=(-0.3, 0.45)[k], send=0.06)
    for k, f in enumerate(C["box_rain"]):
        fx.add(box_thud(f"min_rain{k}", 0.95 + 0.04 * k, 0.8), f, 0.24 + 0.012 * k, pan=-0.6 + 1.2 * R(f"rp{k}").random(), send=0.08)
    hb = C["head_bonk"]
    fx.add(box_thud("min_head_box", 1.1), hb, 0.32, pan=0.05)
    fx.add(bonk("min_head_bonk", 440.0), hb, 0.2, pan=0.05)
    fx.add(lid_tap("min_lid_again", 1.2), C["lid_again"], 0.26, pan=0.2)
    fx.add(D.boing("min_antenna", 420.0, 0.45) * np.linspace(1, 0.5, len(D.boing("min_antenna", 420.0, 0.45))),
           C["antenna"], 0.12, pan=0.3)
    a, b = C["pile_shake"]
    fx.add(pile_rumble("min_pile", secs(a, b + 1)), a, 0.4, pan=0.05, send=0.08)
    # ── 第 6 段修改（12-02 第二轮，杂项那一路提的）的帧：6 号、10 号盒子挪到后面单独落，不在盒子雨回填里，卡点表里没有，写常数
    FIX2_BOX6, FIX2_BOX10 = 1018, 1031          # 6 号盒子砸进他右边的水里；10 号盒子砸在 6 号上面
    FIX2_PILE_SINK = (1043, 1052)               # 他两次往盒子堆里一沉
    fx.add(box_thud("min_box6", 0.85, 1.3), FIX2_BOX6, 0.26, pan=0.4, send=0.08)    # 【第 6 段修改】6 号盒子从天上砸进他右边的水里：「哐」，全片 1018
    fx.add(kuang("box6", 1.6, 0.3, 0.6), FIX2_BOX6, 0.08, pan=0.4, send=0.06)      #   「哐」的分量（铁皮味压得很低，和任务栏那声分开）
    fx.add(D.splash("min_box6_sp", 0.8, spray_hi=3500.0), FIX2_BOX6 + 0.3, 0.2, pan=0.4, send=0.08)    #   落水声
    fx.add(box_thud("min_box10", 0.95, 1.2, wet_g=0.0), FIX2_BOX10, 0.24, pan=0.4, send=0.08)   # 【第 6 段修改】10 号盒子砸在 6 号上面：木箱撞木箱的「哐」，不带水声，全片 1031
    fx.add(kuang("box10", 1.4, 0.25, 0.5), FIX2_BOX10, 0.07, pan=0.4, send=0.06)
    for k, f in enumerate(FIX2_PILE_SINK):     # 【第 6 段修改·可选 O4】他往盒子堆里一沉：盒子挤压的闷响，叠在 pile_shake 的隆隆声里，全片 1043、1052
        fx.add(lp(box_thud(f"min_pile_sink{k}", 0.75, 1.3, wet_g=0.0), 900), f, (0.2, 0.32)[k], pan=0.05)   # 第二下时隆隆声更响，大一点

    # ── 7 合体大怪
    po = C["pop_out"]
    fx.add(A.heavy_hit("min_pop_out", f_hi=100.0, f_lo=40.0, sub_dec=5.0, punch=0.9, crack=0.5, sec=0.8), po, 0.4)
    for k in range(3):                                  # 盒子堆崩开：三下 1 帧之内打完，给 2 帧后的「噗」让出位置
        fx.add(box_thud(f"min_burst{k}", 0.9 + 0.12 * k), po + 0.5 * k, 0.2, pan=-0.4 + 0.3 * k)
    fx.add(D.splash("min_roll7", 0.7), po + 3, 0.22, pan=-0.4)
    for k, f in enumerate(C["bots_pop"]):
        fx.add(D.bloop(f"min_botpop{k}", 420.0 + 60 * k, 1250.0 + 150 * k, 0.6), f, 0.28, pan=-0.2 + 0.1 * k, send=0.06)
        fx.add(D.splash(f"min_botpop_sp{k}", 0.3, attack=0.0015, spray_dec=22.0), f + 3, 0.16, pan=-0.2 + 0.1 * k)
    sig = (hum_on("min_hum_body"), paper_rush("min_arms", 0.35), D.scan_beep(), buzz([(0.0, 0.3)], "min_head_buzz", 150.0))
    sig_g = (0.3, 0.3, 0.24, 0.3)
    for k, (f, s, g) in enumerate(zip(C["build"], sig, sig_g)):
        fx.add(s, f, g, pan=0.15, send=0.08)
        fx.add(kuang(f"build{k}", 1.4 + 0.25 * k, 1.0), f, 0.36 + 0.03 * k, pan=0.15, send=0.12)
    rf = C["roar"]
    fx.add(A.roar(1.0), rf, 0.34, pan=0.15, send=0.15)
    fx.add(giant_msg(), rf + 1, 0.3, pan=0.15, send=0.15)
    fx.add(A.heavy_hit("min_roar_hit", f_hi=85.0, f_lo=36.0, sub_dec=4.0, punch=0.5, crack=0.2, sec=0.9), rf, 0.4, send=0.1)
    fx.add(A.shockwave(), rf, 0.28, send=0.1)
    fx.add(patter("min_scramble", 0.6), C["scramble"], 0.18, pan=-0.2)
    fx.add(A.whoosh_pass("min_dash_out", 0.12, 0.4, 2800.0, 700.0), C["dash_out"] - 3, 0.36, send=0.05)
    for k in range(3):
        fx.add(D.splash(f"min_dive{k}", 0.45, attack=0.0015, spray_dec=16.0), C["bots_dive"] + 0.7 * k, 0.24, pan=-0.1 + 0.15 * k)
    held.add(stamp_big(), C["stamp_boss"], 0.55, pan=0.1)
    fx.add(glass_crack("min_crack"), C["crack"], 0.3, pan=0.1, send=0.1)
    bl_ = C["blasts"]
    for k, f in enumerate(bl_):
        boom.add(balance(A.blast(k, len(bl_)), -0.15 + 0.5 * k / (len(bl_) - 1)), f, 0.62, send=0.18)
    boom.add(A.blast_rumble(secs(bl_[0], bl_[-1])), bl_[0], 0.5, send=0.1)
    boom.add(A.flash_hit(), bl_[0], 0.3)
    boom.add(A.flash_hit()[:, ::-1], bl_[-1], 0.3)
    fx.add(buzz([(0.0, 0.25)], "min_phone_fly", 140.0), bl_[0] + 1, 0.2, pan=0.0)
    fx.add(lp(paper_rush("min_paper_fly", 0.6, 0.18), 5000), bl_[1] + 1, 0.16, pan=0.2)   # 稿纸飘：压在 5 kHz 以下，不糊掉后面几爆的起音
    fx.add(D.scan_beep(), bl_[2] + 1, 0.2, pan=0.1)
    fx.add(D.gulp(), bl_[2] + 4, 0.25, pan=0.1)
    fx.add(D.splash("min_cam_fall", 1.0), bl_[3] + 2, 0.3, pan=0.3)
    for k in range(4, 8):
        fx.add(box_thud(f"min_box_burst{k}", 0.8 + 0.08 * k), bl_[k] + 0.5, 0.25, pan=-0.3 + 0.15 * k)
    fx.add(big_pop("min_pop_final", 1.6), bl_[-1], 0.4, send=0.15)

    # ── 8 凌晨 1:00
    lv = C["level_up"]
    fx.add(A.heavy_hit("min_lvl_hit", f_hi=120.0, f_lo=42.0, sub_dec=4.5, punch=0.6, crack=0.7), lv, 0.4, send=0.2)
    fx.add(A.pillar(), lv, 0.22, send=0.2)
    fx.add(D.levelup_arp(), lv, 0.2, send=0.15)                   # 升级音：借 16 秒版的方波胜利琶音（C 大调，和配乐同调）
    fx.add(A.crash("min_lvl_crash", 1.4, 3.2), lv, 0.12)
    for k, f in enumerate(C["bots_jump"]):
        fx.add(D.splash(f"min_jump{k}", 0.35, attack=0.0015, spray_dec=20.0), f, 0.18, pan=PAN_BOTS + 0.1 * k)
    fx.add(paper_flap("min_paper_off", 0.35), C["bots_jump"][-1] + 1, 0.12, pan=0.4)
    fb = C["fall_back"]
    fx.add(D.swish("min_fall", secs(fb, C["body_splash"]), 1500.0, 500.0), fb, 0.12, pan=0.0)
    fx.add(D.bloop("min_pillow", 130.0, 340.0, 1.5), C["pillow"], 0.3, send=0.05)
    fx.add(lp(R("pillow_puff").standard_normal(int(0.2 * SR)), 1200) * np.exp(-np.arange(int(0.2 * SR)) / SR * 25),
           C["pillow"], 0.18)
    thud, _ = D.body_fall()                                     # 倒地水声：背拍水的闷响 + 一大片偏闷的水花（高频压低，让三只的「嗒」露得出来）
    fx.add(thud, C["body_splash"], 0.42, pan=0.1)
    fx.add(D.splash("min_body_fall", 1.3, spray_hi=2600.0, spray_dec=14.0), C["body_splash"], 0.45, pan=0.1, send=0.1)
    for k, f in enumerate(C["domino"]):                         # 三只像多米诺：每只一下小小的金属「嗒」+ 小水花，一只比一只高
        fx.add(D.tap_land(f"min_domino_t{k}", DOMINO_PITCH[k]), f, 0.3, pan=0.25 + 0.15 * k, send=0.06)
        fx.add(D.splash(f"min_domino{k}", 0.3, spray_hi=5000.0, attack=0.0015, spray_dec=22.0), f + 0.5, 0.2,
               pan=0.25 + 0.15 * k)
    for k, f in enumerate(C["dream"]):        # 第二下（1342）12-02 第二轮从 0.22 调到 0.3（第 8 段修改：要比第一下明显响）
        fx.add(D.dream_stamp(k), f, (0.22, 0.3)[k], pan=0.05)
    fx.add(D.gulp(), C["dream"][1] + 3, 0.26, pan=0.1)   # 盒子压进水里的「咕咚」（全片 1345）；12-02 第二轮从 0.16 调到 0.26（第 8 段修改）
    # ── 第 8 段修改（12-02 第二轮，杂项那一路提的）的帧：都从第二下梦里盖章 dream[1]（1342）推
    fix2_d2 = C["dream"][1]
    fx.add(fall_air("min_dream_swing", secs(fix2_d2 - 2, fix2_d2), 900.0, 3200.0), fix2_d2 - 2, 0.12, pan=0.05)   # 【第 8 段修改】杖抡下来的「呼」破风声，全片 1340–1341，到 1342 硬收
    fx.add(D.stamp_pa("min_dream_hard", weight=1.3, tok=-3.0, sink=False), fix2_d2, 0.2, pan=0.05, send=0.06)     # 【第 8 段修改】第二下「啪」加重，全片 1342：比 1330 那一下明显响、重
    fx.add(A.heavy_hit("min_dream_hit", f_hi=90.0, f_lo=40.0, sub_dec=6.0, punch=0.6, crack=0.2, sec=0.5), fix2_d2, 0.18, pan=0.05)   #   同一下的低频分量
    fx.add(D.splash("min_dream_sp", 0.8, spray_hi=3000.0, spray_dec=14.0), fix2_d2 + 1, 0.26, pan=0.1, send=0.08)   # 【第 8 段修改】盒子压进水里的水花，全片 1343–1345（「咕咚」是上面那声 gulp）

    # ── 9 又一天
    fx.add(paper_flap("min_calendar", 0.25), C["calendar"], 0.12)
    fx.add(paper_flap("min_corner", 0.12), C["corner"], 0.12, pan=0.4)
    fx.add(D.rip(), C["rip"], 0.36, send=0.06)
    fx.add(D.swish("min_raise9", 0.6, 400.0, 1400.0), C["raise9"], 0.1)
    fx.add(vein_pop(), C["vein"], 0.26, pan=-0.15, send=0.08)
    for k, f in enumerate(C["shakes"]):
        fx.add(rattle(f"min_shake{k}"), f - 2, 0.16 + 0.05 * k, pan=-0.05)

    ir = A.reverb_ir("day_night_room", 0.9, 1.2, lo=200, hi=6000, predelay=0.012)
    sb = C["stamp_boss"]
    freeze = gate([(sb + 0.9, C["crack"])], fade_out=0.006)     # 盖完定 4 帧：别的声音全收住
    snore_off = gate([(C["tb_slam"], C["z8"]), (C["calendar"], C["back_sleep"]), (C["raise9"], TOTAL_FRAMES)],
                     fade_out=0.02, fade_in=0.01)
    cut = int(round(C["dings"][5] * SPF)) - int(0.004 * SR)      # 连环爆尾巴：第六声「叮」前 4 毫秒起 25 毫秒压下去
    tail_curve = np.ones(N)
    m = int(0.025 * SR)
    tail_curve[cut:cut + m] = np.linspace(1, BOOM_TAIL, m)
    tail_curve[cut + m:] = BOOM_TAIL
    bm = boom.render(ir)
    c = BOOM_SAT * float(np.max(np.abs(bm)))
    bm = np.tanh(bm / c) * c * BOOM_GAIN
    return (fx.render(ir) * freeze[:, None] + held.render(ir) + zz.render(ir) * snore_off[:, None]
            + bm * tail_curve[:, None])


def music_duck():
    """混音里配乐给音效让路。"""
    C = CUE
    ev = [(C["title_boom"], 0.5, 0.4), (C["smash1"], 0.3, 0.2), (C["smash2"], 0.4, 0.25), (C["tb_slam"], 0.2, 0.2),
          (C["roar"], 0.5, 0.35), (C["level_up"], 0.3, 0.3), (C["rip"], 0.2, 0.15), (C["pop_big"], 0.35, 0.25),
          (C["beep_big"], 0.2, 0.2), (C["pop_out"], 0.25, 0.2)]
    ev += [(f, 0.2, 0.1) for f in (C["stamp_phone"], *C["stamps_pair"], *C["stamp_run"], C["stamp_tower"],
                                   C["stamp_qr"], C["stamp_cam"], C["stamp_board"])]
    ev += [(f, 0.25, 0.12) for f in (C["msg1"], C["msg2"], C["msg3"], C["msg_tiny"])]
    ev += [(f, 0.2, 0.15) for f in C["build"]]
    ev += [(f, 0.35, 0.1) for f in (C["lids"][0], C["clacks"][3])]   # 12-03 配乐改连续后补的让位
    ev += [(f, 0.6, 0.12) for f in C["lids"][1:]]                    # 第 2、3 下「嗒」本身很轻（−25 dBFS），让得深一点
    rng = [(C["alarm_off"], C["smash1"], 0.3), (C["clock_pop2"], C["smash2"], 0.45), (C["alarm3"], TOTAL_FRAMES, 0.4),
           (C["stamp_boss"] + 0.9, C["crack"], 1.0), (C["blasts"][0], C["blasts"][-1] + 2, 0.5)]
    return duck(ev, rng)


# ════════════════════════════════════════════════════════════════════════
# 母带：响度归一 + 前瞻限幅（直线，不环形）+ 片尾硬切 + 16 位
# ════════════════════════════════════════════════════════════════════════
def finish_edges(y):
    """片头 1 毫秒淡入、片尾 2 毫秒淡出：只是为了循环接缝处不出「咔」的爆音，听感上仍然是硬切。"""
    y = y.copy()
    a, b = int(0.001 * SR), int(0.002 * SR)
    y[:a] *= np.linspace(0, 1, a)[:, None]
    y[-b:] *= np.linspace(1, 0, b)[:, None]
    return y


def _master_pass(x, gain_db, target):
    """按 target（内部近似响度计）把 x 推到目标响度，限幅到真峰值 ≤ CEILING_DBTP。"""
    ceiling = CEILING_DBTP
    for _ in range(12):
        y = finish_edges(A.limiter(x * 10 ** (gain_db / 20), ceiling))
        lufs = A.integrated_lufs(y)
        tp = 20 * math.log10(A.true_peak(y))
        if tp > CEILING_DBTP + 0.05:
            ceiling -= tp - CEILING_DBTP + 0.05
            continue
        if abs(lufs - target) < 0.05:
            break
        gain_db += target - lufs
    return y, gain_db, tp


def _ffmpeg_lufs(y):
    """用 ffmpeg 的 loudnorm（标准 BS.1770）量 16 位成品的响度；临时文件用完即删。"""
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "m.wav"
        wavfile.write(f, SR, A.to_int16(y))
        return D.loudnorm(f)


def master(x, label):
    """先用内部近似响度计推到 −14，再用 ffmpeg 实测校一到两次（两种计法差 0.3–0.5 dB，以 ffmpeg 为准）。"""
    gain_db = TARGET_LUFS - A.integrated_lufs(x)
    target = TARGET_LUFS
    for _ in range(4):
        y, gain_db, tp = _master_pass(x, gain_db, target)
        li, ltp = _ffmpeg_lufs(y)
        if abs(li - TARGET_LUFS) <= 0.1:
            break
        target += TARGET_LUFS - li
    print(f"  {label}: 增益 {gain_db:+.2f} dB，响度 {li:.2f} LUFS（ffmpeg 实测），真峰值 {tp:.2f} dBTP（内部 4 倍过采样）/ "
          f"{ltp:.2f} dBTP（ffmpeg）")
    return y


def cue_summary():
    """一行话：这次用的卡点表是默认的，还是用了哪些回填。"""
    if CUE_DIR_USED is None or not CUE_DIR_USED.is_dir():
        return f"卡点：全部用默认值（没有回填目录 {CUE_DIR_USED}）"
    if not CUE_SOURCE:
        return f"卡点：全部用默认值（回填目录 {CUE_DIR_USED} 里 {len(CUE_FILES)} 个文件，没有用上的条目）"
    used = sorted({fn for v in CUE_SOURCE.values() for _s, fn in v})
    return (f"卡点：用了 {len(used)} 个回填文件（{'、'.join(used)}），回填 {len(CUE_SOURCE)} 个卡点名"
            f"（{'、'.join(CUE_SOURCE)}）；跟着挪的 {len(CUE_FOLLOWED)} 个（{'、'.join(CUE_FOLLOWED) or '无'}）")


def generate():
    print(cue_summary())
    if CUE_PROBLEMS:
        raise SystemExit("回填卡点有问题，先改好再出声音（--cues 能看到全表）：\n  " + "\n  ".join(CUE_PROBLEMS))
    OUT.mkdir(parents=True, exist_ok=True)
    print("合成配乐 …")
    music = build_music()
    print("合成音效 …")
    sfx = build_sfx()
    score = music * (music_duck() * MUSIC_IN_SCORE)[:, None] + sfx
    print(f"母带（目标 {TARGET_LUFS} LUFS，真峰值 ≤ {CEILING_DBTP} dBTP）…")
    for name, x in (("score", score), ("sfx", sfx), ("music", music)):
        y = master(x, name)
        assert len(y) == N
        wavfile.write(OUT / f"{name}.wav", SR, A.to_int16(y))
    print(f"已写入 {OUT}/score.wav、sfx.wav、music.wav（各 {N} 个采样点 = {N / SR:.4f} 秒 = {TOTAL_FRAMES} 个故事帧"
          f" = {N // OUT_SPF} 个成片帧；播放速度 {P.SPEED_NUM}/{P.SPEED_DEN}，配乐每拍 {BEAT / SFPS:.4f} 秒 ≈ {60 * SFPS / BEAT:.1f} BPM）")


# ════════════════════════════════════════════════════════════════════════
# 自检：时长 / 峰值 / 响度 / 安静段 / 最响段 / 首尾接缝 / 卡点 / 图
# ════════════════════════════════════════════════════════════════════════
def cue_list():
    """（名称, 帧, 频带低, 频带高, 核对用的分轨, 方式）。方式：onset 起音 / tight 紧挨着的连串起音 /
    offset 戛然而止 / none 这里不该有声音（±2 帧里没有 ≥ 6 dB 的起音）/ present 这几帧里一直有声音（帧写成 (起, 止)）。"""
    C, M = CUE, MUS
    c = [("T 第 0 帧起配乐", (0, 1), 0, 0, "music", "present"), ("T 第 0 帧起打呼", (0, 1), 250, 850, "sfx", "present"),
         ("T 轰", C["title_boom"], 25, 150, "sfx", "onset"),
         ("T 闹钟铃从画外进来", C["alarm_off"], 2330, 2370, "sfx", "onset"),
         ("1 闹钟冒出：铃声变清楚", C["clock_pop1"], 8000, 12000, "sfx", "onset"),
         ("1 第一杖砸下", C["smash1"], 30, 200, "sfx", "onset"),
         ("1 第一次铃声戛然而止", C["smash1"], 8000, 12000, "sfx", "offset"),
         ("1 第二次铃响", C["clock_pop2"], 2330, 2370, "sfx", "onset"),
         ("1 第二杖砸下", C["smash2"], 30, 200, "sfx", "onset"),
         ("1 第二次铃声戛然而止", C["smash2"], 8000, 12000, "sfx", "offset"),
         ("1 任务栏「哐」", C["tb_slam"], 30, 200, "sfx", "onset")]
    for seg, f in SIGN.items():     # 偏差按牌子冒出的那一帧算（「咚」晚 DONG_LAG 帧，现在是 0）；在「咚」放的位置附近找起音
        c.append((f"{seg} 时间牌「咚」", f, 235, 290, "sfx", "onset", f + DONG_LAG))
    for k, (f, m) in enumerate(zip(C["dings"], DING_NOTES)):
        fq = mtof(m)
        c.append((f"任务栏第 {k + 1} 格「叮」", f, fq * 0.985, fq * 1.015, "sfx", "onset"))
    c += [("2 第 2 段第一拍：8-bit 低音 + 拍手（配乐）", M["work"][0], 30, 150, "music", "onset"),
          ("2 手机冒出", C["phone_pop"], 150, 900, "sfx", "onset"),
          ("2 手机嗡嗡震（冒出到被盖）", (C["phone_pop"] + 3, C["stamp_phone"]), 160, 176, "sfx", "present"),
          ("2 两台手机嗡嗡震", (C["phones2"] + 3, C["stamps_pair"][0]), 160, 190, "sfx", "present")]
    c += [(f"2 五连盖第 {k + 1} 下的鼓点（配乐）", f, 30, 150, "music", "onset") for k, f in enumerate(C["stamp_run"])]
    stamps = [("2 盖手机·啪", C["stamp_phone"]), ("2 屁股底下·啪 1", C["stamps_pair"][0]), ("2 屁股底下·啪 2", C["stamps_pair"][1])]
    stamps += [(f"2 五连盖·啪 {k + 1}", f) for k, f in enumerate(C["stamp_run"])]
    stamps += [("2 纸塔脚下·啪", C["stamp_tower"]), ("3 盖牌子·啪", C["stamp_qr"]), ("4 盖摄像机·啪", C["stamp_cam"]),
               ("4 盖场记板·啪", C["stamp_board"]), ("5 盖气泡·啪", C["pop_big"])]
    c += [(n, f, 3000, 10000, "sfx", "onset") for n, f in stamps]
    c += [("2 纸塔「嗖」", C["tower"][0], 600, 1500, "sfx", "onset"),
          ("3 二维码牌升起", C["qr_rise"], 2000, 6000, "sfx", "onset"),
          ("3 哔—（小号）", C["beep_small"], 720, 760, "sfx", "onset"),
          ("3 哔—（中号）", C["beep_mid"], 720, 760, "sfx", "onset"),
          ("3 咻——下坠哨音", C["fall_whistle"][0], 1500, 2100, "sfx", "onset"),
          ("3 哔哔哔（大号）", C["beep_big"], 720, 760, "sfx", "onset"),
          ("3 他走过去：配乐压低但不停（配乐分轨）", (C["music_stop3"], M["scan_back"]), 0, 0, "music", "present"),
          ("3 脚步 1", C["steps3"][0], 40, 300, "sfx", "onset"), ("3 脚步 2", C["steps3"][1], 40, 300, "sfx", "onset"),
          ("3 滴", C["scan_ok"], 1950, 2050, "sfx", "onset"),
          ("3 盖章：配乐回到正常（底鼓）", M["scan_back"], 30, 150, "music", "onset")]
    c += [("4 等开机到第一下「咔」：有配乐", (SIGN["4"], C["clacks"][0]), 0, 0, "music", "present")]
    c += [(f"4 场记板·咔 {k + 1}", f, 1800, 5000, "sfx", "onset") for k, f in enumerate(C["clacks"])]
    c += [("4 反手敲·梆", C["bonk"], 500, 560, "sfx", "onset"),
          ("4 英雄配乐起（第三下「咔」后第一个 8 分音符）", M["hero"][0], 30, 150, "music", "onset"),
          ("4 录制灯灭·嘟", C["rec_off"], 950, 1050, "sfx", "onset"),
          ("4 配乐降调拖停结束", M["tape_stop"][0] + M["tape_stop"][1] * SFPS, 30, 10000, "music", "offset"),
          ("4 配乐接回", M["set_back"], 30, 150, "music", "onset"),
          ("5 嘀嘀（气泡浮上来）", C["msg1"], 1580, 1620, "sfx", "onset"),
          ("5 嘀嘀（胀大一倍）", C["msg2"], 1580, 1620, "sfx", "onset"),
          ("5 嘀嘀嘀嘀（胀到半个画面）", C["msg3"], 1580, 1620, "sfx", "onset"),
          ("5 巨大的啵", C["pop_big"], 90, 350, "sfx", "onset"),
          ("5 又尖又小的嘀", C["msg_tiny"], 3150, 3250, "sfx", "onset"),
          ("5 一甩弹掉·啵", C["flick"], 200, 900, "sfx", "onset"),
          ("6 AI 盒子砸下来", C["ai_box"], 120, 450, "sfx", "onset")]
    c += [(f"6 掀盒子·嗒 {k + 1}", f, 850, 2500, "sfx", "onset") for k, f in enumerate(C["lids"])]
    c += [("6 手伸出去还在掀·嗒", C["lid_again"], 850, 2500, "sfx", "onset")]
    c += [(f"6 旁边又掉下一个 {k + 1}", f, 120, 450, "sfx", "onset") for k, f in enumerate(C["two_boxes"])]
    c += [("6 配乐突然变甜", M["sweet"][0], 2000, 7000, "music", "onset")]
    c += [(f"6 盒子落地 {k + 1}", f, 120, 450, "sfx", "tight") for k, f in enumerate(C["box_rain"])]
    c += [("6 盒子砸头", C["head_bonk"], 400, 480, "sfx", "onset"),
          ("6 第六格闪两下：没有声音", C["tb_blink6"], 300, 8000, "sfx", "none"),
          ("6→7 盒子堆抖完那一帧（大怪重击前一帧，旧版这里断）：配乐不断", (C["pile_shake"][1], M["boss_hit"]), 0, 0, "music", "present"),
          ("7 管弦重击（配乐）", M["boss_hit"], 30, 150, "music", "onset")]
    c += [(f"7 三只弹出·噗 {k + 1}", f, 700, 1800, "sfx", "onset") for k, f in enumerate(C["bots_pop"])]
    c += [(f"7 拼装·哐 {k + 1}", f, 30, 200, "sfx", "onset") for k, f in enumerate(C["build"])]
    c += [("7 拼装·哗（胳膊）", C["build"][1], 3000, 9000, "sfx", "onset"),
          ("7 拼装·滴（护心镜）", C["build"][2], 1950, 2050, "sfx", "onset"),
          ("7 大怪吼", C["roar"], 25, 150, "sfx", "onset"),
          ("7 盖在大怪脸上", C["stamp_boss"], 3000, 10000, "sfx", "onset"),
          ("7 屏幕裂开", C["crack"], 2500, 12000, "sfx", "onset")]
    c += [(f"7 连环爆 第{k + 1}下", f, 6000, 16000, "sfx", "tight") for k, f in enumerate(C["blasts"])]
    c += [("8 六格一起闪", C["tb_flash_all"], 1030, 1065, "sfx", "onset"),
          ("8 LEVEL UP 重音", C["level_up"], 25, 250, "sfx", "onset"),
          ("8 LEVEL UP 配乐", M["victory"][0], 30, 150, "music", "onset"),
          ("8 枕头·噗", C["pillow"], 120, 400, "sfx", "onset"),
          ("8 他倒进水里", C["body_splash"], 40, 120, "sfx", "onset")]
    c += [(f"8 小机器人倒下·嗒 {k + 1}", f, 1150 * DOMINO_PITCH[k] * 0.97, 1150 * DOMINO_PITCH[k] * 1.03, "sfx", "onset")
          for k, f in enumerate(C["domino"])]
    c += [(f"8 梦里盖章 {k + 1}", f, 300, 2000, "sfx", "onset") for k, f in enumerate(C["dream"])]
    c += [("9 撕日历·唰", C["rip"], 1500, 8000, "sfx", "onset"),
          ("9 回到片头画面：摇篮曲（音乐盒频带）在响", M["lullaby2"], 1000, 3000, "music", "present"),
          ("9 闹钟又响", C["alarm3"], 2330, 2370, "sfx", "onset"),
          ("9 冒青筋·嘣", C["vein"], 300, 1100, "sfx", "onset")]
    return c


def frame_rms_db(x):
    return 20 * np.log10(np.sqrt((x[:N] ** 2).reshape(TOTAL_FRAMES, SPF, 2).mean(axis=(1, 2))) + 1e-12)


def seg_momentary_max(starts, ml, a, b):
    s = starts / SPF                                     # 窗口起点（故事帧）
    sel = (s >= a) & (s + 0.4 * SFPS <= b)               # 400 毫秒（真实秒）的窗口整个落在 [a, b) 里
    return float(ml[sel].max()) if sel.any() else float("nan")


SEG_BOUNDS = [(s, P.START[s], P.START[s] + P.FRAMES[s]) for s in P.ORDER]


def draw_pictures(score_path):
    """频谱图、波形图：全片切成 4 行（每行 366 帧，每帧 4 像素），灰线 = 段分界，红色短线 = 卡点，
    青色条 = 配乐停的那一处（录制灯灭拖停 → 盖摄像机接回），黄色条 = 连环爆。接缝图：片尾最后 40 帧接片头前 40 帧。"""
    ff = D.ffmpeg_bin("ffmpeg")
    sr, raw = wavfile.read(score_path)
    rows, per, px, H = 4, TOTAL_FRAMES // 4, 4, 260
    W = per * px
    cue_frames = sorted({round(fr if not isinstance(fr, tuple) else fr[0], 1) for _, fr, *_ in cue_list()})
    hush = [(MUS["tape_stop"][0], MUS["set_back"])]
    yellow = [(CUE["blasts"][0], CUE["blasts"][-1] + 1)]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        outs = {"spectrum": [], "waveform": []}
        for r in range(rows):
            f0 = r * per
            wavfile.write(td / f"r{r}.wav", sr, raw[f0 * SPF:(f0 + per) * SPF])

            def X(f):
                return int(round((f - f0) * px))
            marks = [f"drawbox=x={X(f)}:y=0:w=2:h={H}:color=0x909090@0.9:t=fill" for _, f, _e in SEG_BOUNDS if f0 <= f < f0 + per]
            marks += [f"drawbox=x={X(f)}:y=0:w=1:h=22:color=red@0.95:t=fill" for f in cue_frames if f0 <= f < f0 + per]
            for (a, b), col in [(h, "0x00ffff") for h in hush] + [(y, "yellow") for y in yellow]:
                a2, b2 = max(a, f0), min(b, f0 + per)
                if a2 < b2:
                    marks.append(f"drawbox=x={X(a2)}:y={H - 10}:w={max(1, X(b2) - X(a2))}:h=10:color={col}@0.8:t=fill")
            mk = ",".join(marks)
            jobs = (("spectrum", f"[0:a]showspectrumpic=s={W}x{H}:legend=0:mode=combined:color=intensity:scale=log:"
                                 f"fscale=log,format=rgb24,{mk}[v]"),
                    ("waveform", f"color=c=0x12161c:s={W}x{H}[bg];[0:a]showwavespic=s={W}x{H}:split_channels=1:"
                                 f"colors=0x5fc4ff|0x7be0a8:scale=lin[w];[bg][w]overlay=format=auto,format=rgb24,{mk}[v]"))
            for name, graph in jobs:
                p = td / f"{name}{r}.png"
                subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(td / f"r{r}.wav"), "-filter_complex",
                                graph, "-map", "[v]", "-frames:v", "1", str(p)], check=True, timeout=300)
                outs[name].append(p)
        for name, ps in outs.items():
            args = [ff, "-hide_banner", "-loglevel", "error", "-y"]
            for p in ps:
                args += ["-i", str(p)]
            pads = ";".join(f"[{i}:v]pad=iw:ih+8:0:0:color=0x303030[p{i}]" for i in range(len(ps)))
            graph = pads + ";" + "".join(f"[p{i}]" for i in range(len(ps))) + f"vstack=inputs={len(ps)}[v]"
            subprocess.run(args + ["-filter_complex", graph, "-map", "[v]", "-frames:v", "1", str(OUT / f"{name}.png")],
                           check=True, timeout=300)
            print(f"  图：{OUT / f'{name}.png'}（4 行，每行 {per} 帧：第 0–365 / 366–731 / 732–1097 / 1098–1463 帧）")

        z, pxz = 40, 16
        roll = np.concatenate([raw[(TOTAL_FRAMES - z) * SPF:], raw[:z * SPF]])
        Wz = 2 * z * pxz
        wavfile.write(td / "seam.wav", sr, roll)
        xs = [(z, "white", 3), (z + CUE["title_boom"], "red", 1), (z - (TOTAL_FRAMES - CUE["alarm3"]), "red", 1)]
        zm = ",".join(f"drawbox=x={int(round(x * pxz))}:y=0:w={w}:h=600:color={col}@0.8:t=fill" for x, col, w in xs if 0 <= x < 2 * z)
        graph = (f"[0:a]asplit[a1][a2];[a1]showspectrumpic=s={Wz}x300:legend=0:mode=combined:color=intensity:"
                 f"scale=log:fscale=log,format=rgb24[s];color=c=0x12161c:s={Wz}x300[bg];[a2]showwavespic=s={Wz}x300:"
                 f"split_channels=1:colors=0x5fc4ff|0x7be0a8:scale=lin[w];[bg][w]overlay=format=auto,format=rgb24[wv];"
                 f"[s][wv]vstack,{zm}[v]")
        subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(td / "seam.wav"), "-filter_complex", graph,
                        "-map", "[v]", "-frames:v", "1", str(OUT / "seam.png")], check=True, timeout=300)
    print(f"  图：{OUT / 'seam.png'}（片尾 {TOTAL_FRAMES - z}–{TOTAL_FRAMES - 1} 帧 + 片头 0–{z - 1} 帧，白线 = 循环接缝，"
          f"红线 = 片尾闹钟起 / 片头「轰」）")
    draw_ding_dong()


def ding_dong_pairs():
    """[(第几格, 叮的帧, 下一块时间牌咚的帧)]：只列「叮」后面 1 秒（成片里的 1 秒）内有「咚」的。"""
    out = []
    for k, d in enumerate(CUE["dings"]):
        nxt = [s for s in CUE["dongs"] if 0 < s - d <= SFPS]
        if nxt:
            out.append((k + 1, d, min(nxt)))
    return out


def draw_ding_dong():
    """「叮—咚」放大图（音效分轨）：每一对一行，从「叮」前 12 帧到「叮」后 30 帧，每帧 24 像素；
    上半频谱、下半波形；白线 = 「叮」那一帧，橙线 = 「咚」那一帧。"""
    pairs = ding_dong_pairs()
    if not pairs:
        return
    ff = D.ffmpeg_bin("ffmpeg")
    sr, raw = wavfile.read(OUT / "sfx.wav")
    pre, post, px = 12, 30, 24
    W = (pre + post) * px
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        rows = []
        for i, (k, d, s) in enumerate(pairs):
            a = int(math.floor(d)) - pre
            wavfile.write(td / f"dd{i}.wav", sr, raw[max(0, a) * SPF:(a + pre + post) * SPF])
            mk = ",".join(f"drawbox=x={int(round((f - a) * px))}:y=0:w=3:h=300:color={col}@0.9:t=fill"
                          for f, col in ((d, "white"), (s, "0xff8a1f")))
            graph = (f"[0:a]asplit[a1][a2];[a1]showspectrumpic=s={W}x200:legend=0:mode=combined:color=intensity:"
                     f"scale=log:fscale=log,format=rgb24[s];color=c=0x12161c:s={W}x100[bg];[a2]showwavespic=s={W}x100:"
                     f"split_channels=0:colors=0x5fc4ff:scale=lin[w];[bg][w]overlay=format=auto,format=rgb24[wv];"
                     f"[s][wv]vstack,{mk},pad=iw:ih+8:0:0:color=0x303030[v]")
            p = td / f"dd{i}.png"
            subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(td / f"dd{i}.wav"), "-filter_complex",
                            graph, "-map", "[v]", "-frames:v", "1", str(p)], check=True, timeout=300)
            rows.append(p)
        args = [ff, "-hide_banner", "-loglevel", "error", "-y"]
        for p in rows:
            args += ["-i", str(p)]
        graph = "".join(f"[{i}:v]" for i in range(len(rows))) + f"vstack=inputs={len(rows)}[v]"
        subprocess.run(args + ["-filter_complex", graph, "-map", "[v]", "-frames:v", "1", str(OUT / "dingdong.png")],
                       check=True, timeout=300)
    desc = "；".join(f"第 {i + 1} 行 = 第 {k} 格 叮 {d:g} → 咚 {s:g}" for i, (k, d, s) in enumerate(pairs))
    print(f"  图：{OUT / 'dingdong.png'}（音效分轨放大，每行从叮前 {pre} 帧到叮后 {post} 帧，每帧 {px} 像素；"
          f"白线 = 叮，橙线 = 咚。{desc}）")


def _onset_story(power, hop, frame, **kw):
    """A.onset_near（旧片的起音判法，按 24 帧每秒、成片时间算）：故事帧换成成片帧传进去，结果换回故事帧。
    所以搜索半径、前后毫秒窗口都还是成片里的真实时间，和提速前一样。原速时 K_OUT = 1，结果逐位不变。"""
    g, v, lvl = A.onset_near(power, hop, frame * K_OUT, **kw)
    return (None if g is None else g / K_OUT), v, lvl


def _offset_story(power, hop, frame, **kw):
    """D.offset_near（「戛然而止」判法，按每帧 2000 个采样点算）：同上，进出都换算。"""
    g, v = D.offset_near(power, hop, frame * K_OUT, **kw)
    return g / K_OUT, v


def check():
    files = {k: OUT / f"{k}.wav" for k in ("score", "sfx", "music")}
    data = {}
    print(f"一、时长 / 峰值 / 响度（播放速度 {P.SPEED_NUM}/{P.SPEED_DEN}：每个故事帧 {SPF} 个采样点，每个成片帧 {OUT_SPF} 个；"
          f"下面所有帧号都是故事帧，1 故事帧 = {K_OUT:g} 成片帧 = {1000 / SFPS:.2f} 毫秒）")
    print("  文件 | 采样点 | 故事帧数 | 时长(秒) | 采样峰值 dBFS | 削波点数 | 响度 LUFS（ffmpeg loudnorm）| 真峰值 dBTP（loudnorm）")
    for k, p in files.items():
        sr, raw = wavfile.read(p)
        x = raw.astype(np.float64) / 32768.0
        data[k] = x
        clipped = int(np.sum(np.abs(raw.astype(np.int32)) >= 32767))
        li, ltp = D.loudnorm(p)
        print(f"  {k}.wav | {len(x)} | {len(x) / SPF:g} | {len(x) / sr:.6f} | {20 * math.log10(np.max(np.abs(x))):.2f} | "
              f"{clipped} | {li:.1f} | {ltp:.2f}   （{sr} Hz，{raw.shape[1]} 声道，{raw.dtype}"
              f"{'' if K_OUT == 1 else f'；= {len(x) / OUT_SPF:g} 个成片帧'}）")

    x = data["score"]
    print("二、安静段")
    ts_end = MUS["tape_stop"][0] + MUS["tape_stop"][1] * SFPS
    pre2 = 2 * SFPS                                      # 「前 2 秒」= 成片里的 2 秒
    for name, (a, b), src in ((f"他走过去 {CUE['music_stop3']}–{MUS['scan_back']} 帧（配乐分轨：压低、不停）", (CUE["music_stop3"], MUS["scan_back"]), "music"),
                              (f"他走过去之前 2 秒 {CUE['music_stop3'] - pre2:g}–{CUE['music_stop3']} 帧（配乐分轨：对照）", (CUE["music_stop3"] - pre2, CUE["music_stop3"]), "music"),
                              (f"他走过去 {CUE['music_stop3']}–{CUE['scan_ok']} 帧（混音：脚步 + 压低的配乐）", (CUE["music_stop3"], CUE["scan_ok"]), "score"),
                              ("「滴」之后、盖章之前 486–489 帧（混音）", (CUE["scan_ok"] + 4, CUE["stamp_qr"]), "score"),
                              (f"拖停之后 {ts_end:.1f}–{MUS['set_back']} 帧（配乐分轨）", (ts_end, MUS["set_back"]), "music"),
                              (f"他定在姿势里 {CUE['rec_off']}–{CUE['turn_head']} 帧（混音）", (CUE["rec_off"], CUE["turn_head"]), "score"),
                              (f"拖停之后到盖摄像机 {ts_end:.1f}–{CUE['stamp_cam']} 帧（混音）", (ts_end, CUE["stamp_cam"]), "score"),
                              ("盖完定 4 帧 1183.5–1186（混音；章声 35 毫秒 + 收尾 15 毫秒之后）", (CUE["stamp_boss"] + 1.5, CUE["crack"]), "score"),
                              ("第六格闪两下 1021–1026（音效分轨）", (CUE["tb_blink6"] - 2, CUE["tb_blink6"] + 3), "sfx"),
                              ("面无表情站着 1265–1282（混音）", (CUE["blank"][0] + 2, CUE["blank"][1]), "score")):
        seg = data[src][int(a * SPF):int(b * SPF)]
        rms = np.sqrt(np.mean(seg ** 2))
        pk = np.max(np.abs(seg))
        print(f"  {name}：RMS {20 * math.log10(rms + 1e-12):.1f} dBFS，峰值 {20 * math.log10(pk + 1e-12):.1f} dBFS"
              f"{'（全是 0，数字静音）' if pk == 0 else ''}")

    ma, mb = CUE["music_stop3"], MUS["scan_back"]
    walk = 20 * math.log10(np.sqrt(np.mean(data["music"][int(ma * SPF):int(mb * SPF)] ** 2)) + 1e-12)
    pre = 20 * math.log10(np.sqrt(np.mean(data["music"][int((ma - pre2) * SPF):int(ma * SPF)] ** 2)) + 1e-12)
    print(f"  他走过去时配乐比前 2 秒低 {pre - walk:.1f} dB（要求：不低于正常音量 −12 dB）→ {'通过' if pre - walk <= 12 else '未通过'}")
    print("二·五、配乐连续（12-03 起：除了录制灯灭拖停那一处，配乐不许断）"
          + ("" if K_OUT == 1 else f"（逐帧 = 逐故事帧，每帧 {1000 / SFPS:.1f} 毫秒；「连续 ≥ 3 帧」= {3000 / SFPS:.0f} 毫秒，"
                                   f"比原速的 125 毫秒更严；段界那几项的窗口按拍算：半拍 6 帧、一拍 12 帧，跟着拍子缩）"))
    frm = frame_rms_db(data["music"])
    ts0, sb = MUS["tape_stop"][0], MUS["set_back"]
    keep = np.ones(TOTAL_FRAMES, bool)
    keep[int(math.floor(ts0)):int(math.ceil(sb))] = False
    low = (frm < -40) & keep
    runs, i = [], 0
    while i < TOTAL_FRAMES:
        if low[i]:
            j = i
            while j < TOTAL_FRAMES and low[j]:
                j += 1
            runs.append((i, j - i))
            i = j
        else:
            i += 1
    long_runs = [r for r in runs if r[1] >= 3]
    print(f"  配乐分轨逐帧 RMS 低于 −40 dBFS 的帧（{ts0:g}–{sb:g} 除外）：{int(low.sum())} 帧；连续 ≥ 3 帧的 {len(long_runs)} 处"
          f"{'（' + '、'.join(f'{a}–{a + n - 1}' for a, n in long_runs) + '）' if long_runs else ''} → {'通过' if not long_runs else '未通过'}")
    order = [k for k in np.argsort(frm) if keep[k]][:10]
    print("  最低的 10 帧（拖停除外）：" + "、".join(f"第{k}帧 {frm[k]:.1f}" for k in sorted(order)))
    sm6 = 10 * np.log10(np.convolve(10 ** (frm / 10), np.ones(6) / 6, mode="same") + 1e-24)
    print("  段界前后各 12 帧（配乐分轨），两种量法都要 ≤ 6 dB：\n"
          "    ① 按半拍（6 帧）滑动平均的 RMS：前后 12 帧中位数 − 段界 ±6 帧里的最低值；\n"
          "    ② 逐帧 RMS：段界 ±6 帧里的最低帧 − 前后各 4 拍里本来就有的拍间低谷（逐帧 RMS 的 10% 分位，拖停那几帧不算），正数 = 比平常的拍间低谷还深")
    for seg, a, _b in SEG_BOUNDS[1:]:
        w = sm6[a - 12:a + 13]
        dip = float(np.median(w) - sm6[a - 6:a + 7].min())
        raw = frm[a - 6:a + 7]
        ref = frm[max(0, a - 48):a + 48][keep[max(0, a - 48):a + 48]]
        deep = float(np.percentile(ref, 10) - raw.min())
        print(f"    第 {seg} 段 {a}：① {dip:.1f} dB；② {deep:+.1f} dB（逐帧最低 {raw.min():.1f} dBFS，第 "
              f"{a - 6 + int(np.argmin(raw))} 帧；平常拍间低谷 {np.percentile(ref, 10):.1f}）→ {'通过' if dip <= 6 and deep <= 6 else '未通过'}")

    print("三、各段响度（瞬时响度 = 400 毫秒窗口的最大值；单帧 RMS 最大值）")
    sm = {k: A.momentary_lufs(v) for k, v in data.items()}
    fr = {k: frame_rms_db(v) for k, v in data.items()}
    print("  段 | 帧 | 混音 瞬时最大 LUFS | 混音 单帧 RMS 最大 | 配乐分轨 单帧 RMS 中位 | 音效分轨 单帧 RMS 最大")
    for s, a, b in SEG_BOUNDS:
        print(f"  {s} | {a}–{b - 1} | {seg_momentary_max(*sm['score'], a, b):.1f} | {fr['score'][a:b].max():.1f} | "
              f"{np.median(fr['music'][a:b]):.1f} | {fr['sfx'][a:b].max():.1f}")
    starts, ml = sm["score"]
    i = int(np.argmax(ml))
    print(f"  全片瞬时响度最大 {ml[i]:.1f} LUFS，窗口 {starts[i] / SPF:.1f}–{(starts[i] + 0.4 * SR) / SPF:.1f} 帧")
    for name, (a, b) in (("连环爆 1189–1233", (CUE["blasts"][0], CUE["dings"][5])), ("片头轰 0–30", (0, 30)),
                         ("第一段闹钟 41–96", (CUE["alarm_off"], CUE["smash2"] + 8)), ("大怪吼 1136–1160", (CUE["roar"], CUE["roar"] + 24)),
                         ("LEVEL UP 1234–1263", (CUE["tb_flash_all"], CUE["blank"][0])), ("片尾闹钟 1414–1463", (CUE["alarm3"], TOTAL_FRAMES))):
        print(f"  {name}：瞬时响度最大 {seg_momentary_max(starts, ml, a, b):.1f} LUFS")
    top = np.argsort(fr["score"])[::-1][:8]
    print("  单帧 RMS 最大的 8 帧：" + "、".join(f"第{t}帧 {fr['score'][t]:.1f}" for t in sorted(top)))
    bl0, bl1 = CUE["blasts"][0], CUE["dings"][5]
    out_max = max(seg_momentary_max(starts, ml, a, b) for a, b in ((0, bl0 - 10), (bl1 + 2, TOTAL_FRAMES)))
    in_max = seg_momentary_max(starts, ml, bl0, bl1)
    print(f"  连环爆是不是全片最响：连环爆里 {in_max:.1f} LUFS，其余地方最响 {out_max:.1f} LUFS → "
          f"{'是' if in_max > out_max else '不是'}（差 {in_max - out_max:+.1f} dB）")
    pw, hop = A.band_db(data["sfx"], 2330, 2370)
    k = SPF // hop

    def band_lv(a, b):
        return 10 * math.log10(float(pw[int(a * k):int(b * k)].mean()) + 1e-20)
    r1 = band_lv(CUE["clock_pop1"] + 2, CUE["smash1"] - 1)
    r2 = band_lv(CUE["clock_pop2"] + 2, CUE["smash2"] - 1)
    print(f"  第 1 段两次铃声（音效分轨，铃声频带平均能量）：第一次 {r1:.1f} dB，第二次 {r2:.1f} dB → 第二次"
          f"{'更响' if r2 > r1 + 1 else '没有明显更响'}（{r2 - r1:+.1f} dB）")
    print("  「叮—咚」：每一格「叮」到它后面 1 秒内的下一块时间牌「咚」。卡点表的间隔，以及音效分轨里实测的两个起音的间隔"
          "（「叮」在它自己音高 ±1.5% 的频带里找、「咚」在 235–290 Hz 里找，起音判法同下面卡点核对）")
    dong_pw = A.band_db(data["sfx"], 235, 290)
    for k, (d, m) in enumerate(zip(CUE["dings"], DING_NOTES)):
        nxt = [s for s in CUE["dongs"] if 0 < s - d <= SFPS]
        if not nxt:
            print(f"    第 {k + 1} 格「叮」{d:g} 帧：后面 1 秒内没有时间牌")
            continue
        s = min(nxt)
        fq = mtof(m)
        gd = _onset_story(*A.band_db(data["sfx"], fq * 0.985, fq * 1.015), d)[0]
        gs = _onset_story(*dong_pw, s)[0]
        meas = (f"实测 叮 {gd:.1f} → 咚 {gs:.1f}，隔 {gs - gd:.1f} 帧 = {(gs - gd) / SFPS * 1000:.0f} 毫秒"
                if gd is not None and gs is not None else "实测：没找到起音")
        print(f"    第 {k + 1} 格：叮 {d:g} → 咚 {s:g}，卡点表隔 {s - d:g} 帧 = {(s - d) / SFPS * 1000:.0f} 毫秒；{meas}")

    print("四、首尾接缝（循环播放时第 1463 帧接回第 0 帧；这一版是硬切）")
    pw, hop = A.band_db(data["sfx"], 2330, 2370)
    per = SPF // hop
    band = 10 * np.log10(pw[:len(pw) // per * per].reshape(-1, per).mean(axis=1) + 1e-20)
    print(f"  铃声频带（D7，2330–2370 Hz，音效分轨）逐帧能量：片尾 1459–1463 帧 {', '.join(f'{v:.1f}' for v in band[-5:])} dB | "
          f"片头 0–4 帧 {', '.join(f'{v:.1f}' for v in band[0:5])} dB")
    tail_ms = 10 * np.log10(np.mean(data["sfx"][-int(0.01 * SR) - int(0.002 * SR):-int(0.002 * SR)] ** 2) + 1e-20)
    print(f"  片尾最后 2 毫秒之前那 10 毫秒（音效分轨）：{tail_ms:.1f} dB（还在响 = 硬切）；"
          f"片尾最后一个采样点 {x[-1, 0]:.5f} / {x[-1, 1]:.5f}，片头第一个采样点 {x[0, 0]:.5f} / {x[0, 1]:.5f}")
    for k in ("music", "sfx"):
        f0db = 20 * math.log10(np.sqrt(np.mean(data[k][int(0.002 * SR):SPF] ** 2)) + 1e-12)
        print(f"  第 0 帧（{k} 分轨）RMS {f0db:.1f} dBFS")

    print("五、卡点核对（容差 ±2 帧，以分轨为准，混音里的结果只做参考；起音 = 该频带后 10 ms 比前 40 ms 能量突增 ≥ 6 dB、"
          "离卡点最近的一个；紧挨着的连串 = 搜 ±0.8 帧、前窗 25 ms；戛然而止 = 该频带第一次掉到之前 6 dB 以下、"
          "并且整整 1 帧没回来，且卡点后 1–2 帧比之前低 ≥ 12 dB；没有声音 = ±2 帧里没有 ≥ 6 dB 的起音；"
          "一直有声音 = 这几帧里该频带 RMS ≥ −50 dBFS。注意：频带很窄时（时间牌「咚」那种 55 Hz 宽），零相位滤波会在真起音前"
          "约 1 帧冒一个假起音，所以「咚」在它实际放的位置附近找）")
    if K_OUT != 1:
        print(f"  （12-03 提速：表里的帧号、偏差都是故事帧；容差和各种搜索窗口按成片里的真实时间算，和提速前一样——"
              f"容差 ±2 帧 = ±2 个成片帧 = ±83 毫秒 = ±{2 / K_OUT:.2f} 个故事帧；搜 ±0.8 帧、±2 帧同理）")
    print("  卡点 | 应在第几帧 | 分轨实测 | 混音实测 | 偏差（帧） | 结论")
    cache = {}
    ok_all, n_ok, rows = True, 0, 0
    for name, frm, lo, hi, stem, mode, *rest in cue_list():
        near = rest[0] if rest else frm             # 在哪一帧附近找（默认就是应在的那一帧）
        if mode == "present":
            a, b = (int(round(v)) for v in frm)              # 回填的帧可能是小数：按整帧量
            s0 = max(0, a - 24) * SPF
            seg = data[stem][s0:b * SPF]
            if lo:
                seg = np.stack([A.bp(seg[:, c], lo, hi) for c in range(2)], axis=1)
            seg = seg[a * SPF - s0 + (int(0.002 * SR) if a == 0 else 0):]
            v = 20 * math.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)
            ok = v >= -50
            band = f"{lo:g}–{hi:g} Hz" if lo else "全频"
            print(f"  {name} | {a}–{b - 1} | {stem} {band} RMS {v:.1f} dBFS | — | — | {'通过' if ok else '未通过'}")
            ok_all &= ok
            n_ok += ok
            rows += 1
            continue
        res = []
        for src in (stem, "score"):
            key = (src, round(lo, 1), round(hi, 1))
            if key not in cache:
                cache[key] = A.band_db(data[src], lo, hi)
            pw, hop = cache[key]
            if mode == "offset":
                g, v = _offset_story(pw, hop, near)
                res.append((g, v, v >= 12))
            elif mode == "tight":
                g, v, _ = _onset_story(pw, hop, near, radius=0.8, pre_ms=25, post_ms=5)
                res.append((g, v, g is not None and v >= 6))
            elif mode == "none":
                g, v, _ = _onset_story(pw, hop, near, radius=2.0)
                res.append((g, v, g is None or v < 6))
            else:
                g, v, _ = _onset_story(pw, hop, near)
                res.append((g, v, g is not None and v >= 6))
        g, v, good = res[0]
        if mode == "none":
            ok = good
        else:
            ok = g is not None and not math.isnan(g) and abs(g - frm) * K_OUT <= 2.0 and good   # ±2 个成片帧
        ok_all &= ok
        n_ok += ok
        rows += 1
        cells = []
        for (gg, vv, _), src in zip(res, (stem, "score")):
            if gg is None or (isinstance(gg, float) and math.isnan(gg)):
                cells.append(f"{src} 未检测到")
            else:
                sign = "−" if mode == "offset" else "+"
                cells.append(f"{src} {gg:.1f}（{sign}{vv:.0f} dB）")
        dev = g - frm if g is not None and not math.isnan(g) else float("nan")
        verdict = ("通过（没有声音）" if ok else "未通过（有声音）") if mode == "none" else ("通过" if ok else "未通过")
        print(f"  {name} | {frm:g} | {cells[0]} | {cells[1]} | {dev:+.1f} | {verdict}")
    print(f"  卡点总结论：{'全部通过' if ok_all else '有未通过项'}（{n_ok}/{rows} 项通过）")
    print("六、图")
    draw_pictures(files["score"])
    return ok_all


def print_cues():
    """把最终卡点表打印出来（回填之后的；核对用，不出声音）。每行「  名字: 最终帧」，后面方括号里是在哪一段、
    回填要几个数；用了回填 / 跟着别的卡点挪了的，再标出来源和默认值。"""
    print(cue_summary())
    for msg in CUE_PROBLEMS:
        print(f"  ！没用上：{msg}")
    for k, v in CUE.items():
        segs = []
        for f in cue_frames(CUE_DEFAULT[k]):
            s = cue_seg(f)
            if s not in segs:
                segs.append(s)
        if k in CUE_FIXED:
            need = "固定，不接受回填"
        else:
            cnt = [sum(cue_seg(f) == s for f in cue_frames(CUE_DEFAULT[k])) for s in segs]
            need = "回填几个都行" if k in CUE_FLEX else "回填要 " + " / ".join(f"第 {s} 段 {n} 个" for s, n in zip(segs, cnt))
        note = []
        if k in CUE_SOURCE:
            note.append("回填：" + "、".join(f"第 {s} 段 ← {fn}" for s, fn in CUE_SOURCE[k]))
        if k in CUE_FOLLOWED:
            note.append(f"跟着 {CUE_FOLLOWED[k]} 挪")
        if note:
            note.append(f"默认 {CUE_DEFAULT[k]}")
        print(f"  {k}: {v}    [第 {'、'.join(segs)} 段；{need}]" + ("    ← " + "；".join(note) if note else ""))


def main():
    global OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="只核对已生成的 wav，并出频谱图 / 波形图 / 接缝图")
    ap.add_argument("--cues", "--final-cues", dest="cues", action="store_true",
                    help="只打印最终卡点表（回填之后的，标出每项来源），不出声音")
    ap.add_argument("--cue-dir", help="换一个回填目录（默认 work/min_cues；测试用）")
    ap.add_argument("--out", help="换一个输出目录（默认 work/audio_min；测试用，--check 也从这里读）")
    args = ap.parse_args()
    if args.cue_dir:
        load_cues(Path(args.cue_dir))
    if args.out:
        OUT = Path(args.out)
    if args.cues:
        print_cues()
    elif args.check:
        check()
    else:
        generate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
