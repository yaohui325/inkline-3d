"""ET（片头 T · 片头牌「先回个消息」；29 帧 = 全片第 0–28 帧）。只有一个镜头，时间线也写在这里。

这一段的戏（拍点名见 storyboard/data.py 的 BEATS['T']）：
  board_fall  第 0 帧牌子还在画面上方往下砸（背后拖着白色速度线），水面上落点有一圈缩小的白色虚线圈
  board_hit   柱尖插进水里：「哐」、水冠、水珠、几圈涟漪、白色冲击环、镜头抖一下
  board_read  插住以后往后晃两下停稳，片名整排能读，一直到这一段最后一帧
机位固定（略俯的中景，对着落点）；牌子的落点用 props2.TitleBoard.fit 反算：让字面中心落在画面 SCREEN 那一点、牌面对着镜头。
"""
import numpy as np
import geom as G
import props2 as P2
import day_ui2 as D2
from shots import common as C

SEG = 'T'
OFF = 0
FRAMES = 29
G0 = C.START[SEG] + OFF
FPS = float(C.FPS)

HIT = C.B(SEG, 'board_hit')                 # 柱尖入水那一帧
FALL = C.B(SEG, 'board_fall')               # 开始往下砸（第 0 帧就已经在动）
EYE = np.array((0.0, -4.6, 1.60))           # 机位：略俯的中景（牌子落在镜头前约 6 米，字面占画面宽六成）
TGT = np.array((0.0, 0.0, 0.80))
LENS = 40.0
SCREEN = (0.5, 0.45)                        # 字面中心落在画面哪儿（比例坐标）
FALL_START = 2.4                            # 第 0 帧柱尖离水多高（沿柱子量，米）：牌子上半截还在画面外
TARGET_RING = dict(r0=1.8, r1=0.45, width=5.0)
_TB = P2.TitleBoard('_probe')


def _ink():
    """片名贴图里字的墨迹高占整张贴图高的比例（量最矮的那个字；给 fit 估字高用）。"""
    each = P2.title_ink(C.tex_title())['each']
    return min(each) if each else None


FIT = _TB.fit(EYE, TGT, LENS, screen=SCREEN, res=(960, 540), k=0.85, ink=_ink())


def motion(g):
    return P2.TitleBoard.motion(g - G0, HIT - G0, fall=HIT - FALL, start=FALL_START, kick=0.6, wob=7.0, settle=12)


def CAM(g):
    return EYE, TGT, LENS


def build(ctx):
    kit = C.Kit(ctx, SEG, OFF, FRAMES, hero=False, bots=(), props={'title': {'tb': {}}})
    at = kit.at
    pos = (FIT['at'][0], FIT['at'][1], 0.0)
    m_hit = dict(motion(HIT))
    rise_hit = m_hit.pop('rise')
    info0 = kit.p['tb'].info(pos, FIT['yaw'], rise_hit, 1.0, t=kit.wt(at(HIT)), tilt=FIT['tilt'], **m_hit)
    # 「哐」：水冠 + 水珠 + 几圈涟漪 + 白冲击环 + 镜头抖（props2.title_splash）；再往牌子左右两边外侧高高甩两簇水珠（不挡字）
    P2.title_splash(kit.sp, kit.fx, at(HIT), kit.wt(at(HIT)), info0, crown_h=0.30, crown_r=0.42)   # 水冠压矮：不挡字
    imp = np.asarray(info0['impact'], float)
    for ang in (-160.0, -20.0):
        a = np.radians(FIT['yaw'] + ang)
        kit.sp.emit(kit.wt(at(HIT)) + 0.01, (imp[0], imp[1], 0.0),
                    direction=G.norm(np.array((np.cos(a) * 0.55, np.sin(a) * 0.55, 1.0))), n=12, speed=5.2, spread=16,
                    size=0.7, ring=False)
    for k_, (r_, l_) in enumerate(((1.4, 0.8), (2.2, 1.1), (3.0, 1.4))):
        kit.sp.ripple(kit.wt(at(HIT)) + 0.06 * k_, (imp[0], imp[1], 0.0), r_max=r_, life=l_, power=0.75, rings=1)
    kit.cue('board_hit', at(HIT))
    for f in kit.frames():
        g = kit.gf(f)
        kit.stage(f)
        m = dict(motion(g))
        rise = m.pop('rise')
        kit.prop(f, 'tb', pos=pos, yaw=FIT['yaw'], rise=rise, tilt=FIT['tilt'], water=bool(m['stuck']), **m)
        e, t, l = CAM(g)
        kit.light(f)
        kit.camera(f, e, t, l)
    pk = kit.finish()
    pk.extra['title_fit'] = C._js(FIT)
    return pk


def draw(ctx, f, P, cv):
    cfg = C.draw_base(ctx, f, P, cv)
    g = C.gf_of(ctx, f)
    r = C._row(ctx.extra, 'props', f, {}).get('tb')
    if g < HIT and r and r.get('impact') is not None:      # 落点白色虚线圈：牌子还在天上时就标出要砸哪
        D2.dash_ring(cv, (r['impact'][0], r['impact'][1], 0.0), g - FALL, dur=HIT - FALL - 1, hold=0, **TARGET_RING)
    C.draw_ui(ctx, f, P, cv)
    return cfg
