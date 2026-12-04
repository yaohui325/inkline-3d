"""场地演示镜头（72 帧）：只用来验证 stage.py，不进正片。

  相机从主角身后的低机位出发（第 0 帧 = S01 那种低机位大全景），升起来看栏杆和灯的中景（第 28 帧，28mm），
  再推向并穿过关卡门，最后望向门后远处拱起的水面（S05 那种鼓包）。
  第 0–31 帧：一路踩水（像召唤兽从镜头左前方冲向门），近处的水珠按距离缩小，不糊屏
  第 10 帧一小簇水花；第 30 帧门后一次大溅水（水冠 + 外圈水珠），定格时相机从悬停的水珠旁边穿过去
  第 4 / 10 / 16 帧三盏灯依次点亮（右、中、左）；第 20–40 帧两根栏杆对开抬起
  第 22 帧起门后远处水面拱起一个鼓包（世界时间 0.9 秒开始，涨 1.2 秒）
  第 44–60 帧定格：世界时间不走，水珠和水冠悬停、水纹不闪、远处方块不转、鼓包不动；相机照常走；之后恢复
  原点那个黑色小人只是比例参照（编号 90，镜头临时用），不是主角的造型。
"""
import numpy as np
from scipy.interpolate import CubicSpline
import geom as G
from pack import Pack
import comp
import ids
from stage import Stage, Spray, light_rig

FRAMES = 72
FREEZE = (44, 60)
LAMP_ON = (4, 10, 16)

# 相机关键帧：帧号、眼睛、看向、焦距
KEYS = [
    (0, (-4.9, -1.9, 0.58), (6.0, 0.3, 2.85), 19.0),
    (28, (-4.6, -3.9, 2.9), (6.0, -0.6, 3.3), 28.0),
    (54, (5.3, -0.7, 1.7), (16.0, 0.3, 1.9), 20.0),
    (71, (9.4, -0.4, 1.65), (22.0, 0.6, 1.0), 22.0),
]
_fk = np.array([k[0] for k in KEYS], float)
_eye = CubicSpline(_fk, np.array([k[1] for k in KEYS]), bc_type='clamped')
_tgt = CubicSpline(_fk, np.array([k[2] for k in KEYS]), bc_type='clamped')
_lens = CubicSpline(_fk, np.array([k[3] for k in KEYS]), bc_type='clamped')


def world_t(f):
    """世界时间（秒）：定格那几帧停住，之后从停住的地方接着走。"""
    a, b = FREEZE
    if f < a:
        return f / 24.0
    if f <= b:
        return a / 24.0
    return (f - (b - a)) / 24.0


def lamp_value(f, on):
    """点亮：先猛闪一下、暗一拍、再稳住。"""
    a = f - on
    if a < 0:
        return 0.0
    seq = (1.0, 0.25, 0.85, 0.45, 1.0)
    return seq[a] if a < len(seq) else 1.0


def gate_value(f):
    u = (f - 20) / 20.0
    if u <= 0:
        return 0.0
    if u >= 1:
        return 1.0 + 0.04 * np.exp(-(f - 40) / 2.0) * np.sin((f - 40) * 1.6)
    return float(G.smooth(u)) * 1.03 - 0.03 * u ** 6


def runner(t):
    """一路踩水的路线：从镜头左前方斜着冲向门（世界时间 t 秒时脚下的位置）。"""
    a, b = np.array((-5.0, -1.05)), np.array((4.4, -0.25))
    return a + (b - a) * np.clip(t / 1.3, 0, 1)


def build(ctx):
    F = FRAMES
    pk = Pack(res=ctx.res, fps=ctx.fps, frames=F)
    ids.apply_base(pk)
    st = Stage(seed=3)
    sp = Spray(seed=5)
    sp.trail(0.0, 1.3, runner, rate=6.0, n=9, speed=3.6, size=0.75)
    sp.emit(10 / 24, pos=(1.3, 0.9, 0.0), direction=(0.55, 0.15, 1.0), n=26, speed=5.0, spread=30, size=1.0)
    sp.splash(30 / 24, pos=(8.7, 1.5), scale=1.25)
    st.bulge(0.9, pos=(15.5, 0.4), radius=(3.8, 2.5), height=1.5, rise=1.2, hold=10.0, fall=0.0)
    st.add_to(pk)
    sp.add_to(pk)

    # 比例参照：1.35 米高的黑色小人 + 头顶一颗发光的球（编号 90，只在这个演示镜头里用）
    pk.style(90, name='比例参照', fill='black', outline=1.0, crease=0.6, t_lit=2.0)
    dummy = G.merge(G.capsule(0.55, 0.2, 0.17), G.moved(G.sphere(0.24, 16, 8), G.T((0, 0, 0.95))))
    pk.add('dummy', G.moved(dummy, G.T((0, 0, 0.2))), id=90)
    pk.add('dummy_fruit', G.sphere(0.11, 14, 7), id=0, glow=True)

    for f in range(F):
        t = world_t(f)
        lamps = [lamp_value(f, on) for on in LAMP_ON]
        st.place(pk, f, gate_open=gate_value(f), lamps=lamps, t=t)
        sp.place(pk, f, t, cam=_eye(f))
        light_rig(pk, f)
        pk.xf(f, 'dummy', np.eye(4))
        pk.xf(f, 'dummy_fruit', G.T((0, 0, 1.55)))
        pk.glow(f, 'dummy_fruit', comp.ACCENT, 4.0)
        pk.cam(f, G.look_at(_eye(f), _tgt(f)), float(_lens(f)))
    pk.extra['stage'] = st.dump()
    pk.extra['spray'] = sp.dump()
    return pk


def draw(ctx, f, P, cv):
    st = Stage.load(ctx.extra['stage'])
    st.draw(cv, f, P, reflect=False)
    Spray.load(ctx.extra['spray']).draw(cv, f)
    st.reflect(cv, f, P)                    # 最后调：发光体 + 光层里后画的光一起出倒影
    return dict(grain=0.03)
