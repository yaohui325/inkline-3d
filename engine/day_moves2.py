"""1 分钟版《超级个体的一天》用的新动作（moves2）：柿子和三只小机器人。
写法照 day_moves.py：姿势字典 POSES2 + 返回姿势的函数 + 继承类 DayHero2 / DayBot2。
不改 hero.py / mobs.py / day_moves.py：缺的都在这里继承补上；16 秒版原样可重渲。

坐标同 hero.py：角色局部 +X 正前、+Y 左手、+Z 上，单位米。躺姿的原点 = 骨盆正下方的水面点，
躺着时头朝 −X、脚朝 +X、脸朝天（和 day_moves 一样）。

━━ 柿子：姿势（POSES2，都能直接给 DayHero2.place / hero.place）
  lie_p        仰面躺着、后脑勺落在枕头窝上（枕头的尺寸、窝、摆法现读 engine/props2.py，见 PILLOW_*），杖顺着右手边、◆ 朝脚
  side_hug     侧躺抱枕头（要配 place(..., roll=SIDE_ROLL, roll_on='pillow')）：膝盖收、左手搭在枕头前沿、右手握杖贴着身前；
               翻身时骨盆原地不动，头翻到枕头上哪儿就枕在哪儿（12-02 起不再整个人横滑）
  smash2_raise / smash2_swing / smash2_hit       躺在枕头上抡杖砸闹钟（单手，同 day_moves 的三拍；砸点 SMASH2_AT 在枕头边外）
  sit_bolt     弹坐起来冲过头那一下（上身往前多冲约 8 度）
  plant        杖往右前方水里一戳、摆好架势（左手叉腰、挺胸）
  stretch      伸大懒腰：两臂上举、杖竖在右手、身子后仰、头仰（配 mouth=0.8、blink=1）
  hero_a       英雄姿势一：杖竖着高举过头、左手叉腰、两脚分开（配 HERO_WIND 让披风扬起）
  hero_b       英雄姿势二「最好看的」：弓步、杖往前上方 45 度指天、左手往后摊开（配 palm='l'）
  flick_a / flick_b   手掌一甩：左掌竖在脸前偏右 → 往左外侧甩出去（配 palm='l'）
  hide_sub     沉水用：立正，杖横着贴在身侧（沉到只露眼睛时 ◆ 不冒出水面）
  log          侧滚用：两手抱杖贴在胸口（滚的时候杖跟着身子转，不乱甩）
  air_tuck     半空里：膝盖收起、杖举在身后（跳起来以后、盖章之前）
  land         盖完章落回水面站好：杖竖着戳在身体右前方（12-02 起 Strike 落地用它，原来是杖往前平伸的警戒姿势）
━━ 柿子：返回姿势的函数
  lie_smash2(target=SMASH2_AT, h=0, base=lie_p) -> (抬杖, 抡过去, 砸实)      ◆ 尖落在 target（躺姿局部坐标，单手抡）
  bolt_up(u)         -> 躺 → 直挺挺弹坐起来（u 0..1，带 8% 过冲）
  rise_stiff(u)      -> 坐 → 闭眼直挺挺站起来（腿一直绷直、脚往身下滑，像被一根线从头顶提起来；最后脚离水 3 厘米再落下）
  plant_jab(u)       -> 站直（rise_stiff 的终点）→ 杖抬起 → 往水里一戳 → 摆架势
  back_bonk(target, rt, base=hero_a) -> (抡到一半, 敲实)：身子和头一点不动，只有右臂反手把 ◆ 尖敲在身后的 target 上
  reach_to(target, rt, hand='l', base=None, k=1)   -> 一只手伸向世界坐标 target（够不到就伸到最远），上身往那边倾一点
  lift_lid(u, lid, rt) -> 埋到胸口时伸手掀盒盖：u 0..0.5 伸过去按住盖子前沿，0.5..1 往上掀起 0.15 米
  lie_raise(u, gem=None, rt=None) -> 片尾躺着把杖慢慢举过头顶：◆ 中心停在世界坐标 gem（默认 RAISE_GEM）
  gem_for_title(eye, target, lens, rt) -> (gem, 像素)：片尾 ◆ 停在片头牌字面上（现读 props2 的 TITLE_*），给 lie_raise(gem=...)
  tremble(pose, f, f0, n=3, per=4, amp=0.035, swing=0, up=None, rt=None)  -> 举着的手抖：从 f0 起每 per 帧一下，抖 n 下；
                     片尾用 tremble(p, f, f0, up=机位画面上方向, rt=rt, **END_SHAKE)，SLEEP_CAM 1080p 下 ◆ 上下约 ±35 像素
  smack(t, t0, n=2, amp=0.3)  -> 咂嘴：嘴巴参数（0 → amp → 0 两下），直接给 place 的 mouth；只有近景读得出，
                     要更明显用 amp=SMACK_WIDE（俯拍 SLEEP_CAM 下侧躺的脸被头发和手挡住，看不见嘴）
  sink_depth(pose, keep='eyes') -> 整个人往下沉多少米，让眼睛正好露在水面上（keep='top' 只露柿子顶）
━━ 柿子：一段一段的组合动作（像 day_moves.Drop 一样，构造一次、每帧 at(f)）
  Strike(start, target, f_hit, style='down' | 'thrust', normal=被盖那一面朝外的方向, face_r=面多大, pre=冲刺步态...)
                     从水下 / 地面蹿到半空，一章盖在 target 上，定 hold 帧再往后弹开落下；只有盖实那几帧 ◆ 贴着面，
                     其余每一帧杖和身子都离那一面至少 1 厘米（杖自动收起来，身子不够就往后让），落地后杖竖着戳在身边
  Tumble(start, f0, away, roll_to, ...)      被顶出来往后飞、仰面落水、侧滚一整圈停在一边
  每帧：pose, rt, kw = obj.at(f)；hero.place(pk, f, pose, rt, **kw)
━━ 柿子：DayHero2(DayHero)，place 多这些参数（其余同 DayHero / Hero）
  roll=度            躺姿绕身体长轴侧翻（正 = 脸转向 −Y，压着自己右半边）；自动抬高让身子贴着水面不扎进去
  cape_sink=True     沉水 / 从水里蹿出来时用：披风不再被「水面」托住，跟着身子一截一截没进水里（水面以下被水挡住）
  gaze=(横, 竖)      眼珠往一边看：横 +1 = 往他自己的左边（+Y），−1 = 右边（主机位 −Y 那侧）；竖 +1 往上
  lid=0..1           上眼皮压下来（上沿削平），面无表情、死鱼眼用 0.35 左右
  cape_shape='wrap' | 'flag'、cape_k=0..1、cape_t=秒   把披风强行摆成「罩住脸」/「竖在头顶像旗」的形状（k 是混多少，
                     放开时把 k 慢慢降到 0，布从那个形状接着模拟落下来）。要配 cape='sim'。正片用罩脸版 'wrap'。
                     cape_t 要给世界时间（全片帧号 / 24），同一段拆成几个镜头文件时接缝处才不跳
  info 里多 water：和水面相交的那一圈（世界坐标的折线，z = 0.003），给 draw_waterline 画白色水线圈
  DayHero2.anchors(info)：同 Hero.anchors，另带 water

━━ 小机器人：DayBot2(DayBot)，新动作（action）
  'drift'      梦游：横线眼，离水飘着，两手往前平伸，身子慢慢晃
  'massage'    坐在震动的东西上被震得一颠一颠（hz 默认 8），眼睛眯成 ^ ^（新眼型 'caret'），手耷拉
  'yawn'       打哈欠（dur 默认 1.2 秒）：伸长、后仰、两手往上张、横线眼，屏幕上张出一个 o 形嘴，再缩回来
  'peek'       从别人身后探出来挥手：身子往一边歪（side=+1 往它自己的左边 +Y，−1 右边），那边的手举高左右挥
  'board'      双手夹着一块大板子（BOARD 尺寸，比身子宽）：run=1 边举边跑；mark=0..1 右手离开板边往板上添一笔
  'snorkel'    沉在水里只剩天线（配 sink='antenna'，天线左右轻轻晃）
  'hold_breath' 憋气：身子鼓成扁胖、发抖，眼睛鼓起来（配 sink='eyes' 让眼睛刚好露出水面）
  'dive'       一头扎进水里（dur 默认 0.5 秒）：小跳 → 往前翻 → 头朝下扎到水下
  'breach'     从水里蹦出来（dur 默认 0.6 秒，depth 起始深度）：拉长冲出 → 半空 → 落回水面压扁
  'topple'     像多米诺一样直挺挺往后倒平（dur 默认 0.125 秒 = 3 帧），落水压扁一下，之后就是 down
  'press'      趴在一个东西顶上用两手按住（pos 给那个东西的中心，肚子会落在它正上方；ground 给它顶面的高度；
               buzz=0..1 那东西在震：整只跟着横抖，并往上颠 PRESS_HOP×buzz 米，12 次/秒）
  'pounce'     扑上去：从 pos 沿抛物线扑到 to=(x, y, 顶面高)（to 也是那个东西的中心），dur 秒落上去以后接 'press'
  原来的动作（idle / run / … / sit / prone / fall）全照旧。
  place 多的参数：
    eye='caret'          新眼型 ^ ^（尖角，比 'happy' 的圆弧更像眯眼享受）
    bulge=0..1           眼睛鼓起来（变大 1.8 倍、往外凸）
    mouth=0..1           屏幕上 o 形嘴张多大（'yawn' 自带）
    ant_spin=圈/秒       天线绕着转圈（被摔晕时「天线打转」）
    sink=米 | 'antenna' | 'eyes'   整只往水下沉多少（自动把地面放低，不会被防穿地顶回来）
  返回的 info 多：water（水线圈折线：身子、手、脚、腿、胳膊、天线穿过水面的地方各一圈）、board（板子中心的 4×4，
  局部 +X 是板面朝向；12-02 起是纯旋转，不跟着机身伸缩）、board_size（恒定）、pen（添一笔时右手的球心，不在板面上：
  离板面小号 1.7–3.0 厘米、大号 2.7–4.6 厘米；画笔画用 pen_on_board(info) 投到板面上）
  board_corners(info) -> 板子正面四个角（从正面看左上、右上、右下、左下），直接给 day_ui.decal 贴字

━━ 画水线：draw_waterline(cv, rings, f, width=WATERLINE_W=6, ripple=True, t=None)（线宽 1080p 约 6.6 像素、半尺寸约 3.6 像素）
  在镜头的 draw 里，把 info['water']（存进 pk.extra 的那份）画成白色水线圈加两圈往外扩、慢慢变淡的涟漪。
  ★ f 要传全片帧号（min_plan.START[段] + 镜头在段里的起点 + 镜头内帧号），或者直接传世界秒 t=；
    只传镜头内帧号的话，同一段拆成几个镜头文件时涟漪在接缝处会跳。

━━ 自查：report() 打印手脚够没够到、零件最低点、杖离头多远、◆ 落点误差、盖章时扎进被盖的东西多深、片尾 ◆ 和片头牌 / 头的像素距离
  和手抖幅度、披风罩脸离头多远、机器人各动作最低点和手进没进身子、扎水时每一刻有没有水线圈、大板子宽高变没变。
  跑法：.venv/bin/python engine/day_moves2.py
"""
import copy
import numpy as np
import geom as G
import hero as H
import mobs
import day_moves as D
from rig import mix

SK = D.SK
L = H.STAFF_LEN
P1 = D.POSES                     # 16 秒版的姿势
_m = mobs
_ft = D._ft
_aim_tip = D._aim_tip
_with_staff = D._with_staff
_head_clear = D._head_clear
_local = D._local
_rt = D._rt


def _v(x):
    return np.asarray(x, np.float64)


def _snap(p):
    """手脚目标够不到时，把目标挪到实际够到的地方（杖跟着实际的手走，不会出现「手离开杖」）。"""
    J = SK.solve(p, np.eye(4))['J']
    q = copy.deepcopy(p)
    w = q.get('weapon') or {}
    other = ('l' if w.get('hand', 'r') == 'r' else 'r') if w.get('two') is not None else ''
    for s in 'lr':
        if s != other:
            q[s + '_hand'] = dict(q[s + '_hand'], at=tuple(np.round(J[s + '_wrist'], 5)))
        q[s + '_foot'] = dict(q[s + '_foot'], at=tuple(np.round(J[s + '_ankle'], 5)))
    return q


def _sm(u):
    return float(G.smooth(u))


# ================================================================ 零件最低点（缓存一份零件表，逐帧算也不慢）
_PARTS = None


def _parts():
    global _PARTS
    if _PARTS is None:
        h = H.Hero.__new__(H.Hero)
        h.name, h.idm, h.shade, h.sk = 'chk', H.IDS, False, SK
        h._build_parts()
        grp = {'head': '头', 'hair': '头发', 'fruit': '柿子', 'calyx': '柿子', 'tee_low': '躯干', 'tee_up': '躯干',
               'pants_hip': '屁股', 'stamp': '◆', 'staff': '杖', 'band': '杖'}
        out = []
        for name, seg, m, i in h.rigid:
            k = name.split('.', 1)[1]
            g = grp.get(k)
            if g is None:
                g = '鞋' if k.endswith(('_shoe', '_sole')) else ('手' if k.endswith(('_fist', '_farm')) else
                                                                ('腿' if k.endswith(('_thigh', '_shin')) else None))
            if g:
                out.append((g, seg, np.asarray(m['v'], np.float64)))
        _PARTS = out
    return _PARTS


def parts_low(pose, rt=None, turn=0.0):
    """各零件最低点（世界 z）：头、头发、柿子、躯干、屁股、腿、鞋、手、杖、◆。"""
    sol = H.Hero.solve(_HSOLVER, pose, rt, turn)
    out = {}
    for g, seg, v in _parts():
        if seg not in sol['M']:
            continue
        z = float(G.xform(sol['M'][seg], v)[:, 2].min())
        out[g] = min(out.get(g, 9.0), z)
    return out


_HSOLVER = H.Hero.__new__(H.Hero)     # 只用来解骨架（不建零件、不进场景包）
_HSOLVER.sk = SK


def _solve(pose, rt=None, turn=0.0, nod=0.0):
    return H.Hero.solve(_HSOLVER, pose, rt, turn, nod)


# ================================================================ 柿子：躺在枕头上
# 枕头的尺寸、窝、摆法一律现读道具二期 engine/props2.py（PIL_SIZE / PIL_DENT / PIL_DENT_R / PILLOW_LIE / pillow_top），
# 那边改了枕头，这里自动跟着变（12-02 改：原来是抄数）。props2 读不进来时才退回下面这几个旧数，自查会打印用的是哪份。
try:
    import props2 as _P2
    PILLOW_SRC = 'engine/props2.py'
    PILLOW_POS = tuple(_P2.PILLOW_LIE['pos'])          # 枕头底面中心（躺姿局部坐标）
    PILLOW_YAW = float(_P2.PILLOW_LIE['yaw'])          # 长边顺着 Y，横垫在头下
    PILLOW_SIZE = tuple(_P2.PIL_SIZE)                  # 长（枕头局部 X）、宽、厚
    PILLOW_DENT = (float(_P2.PIL_DENT), _P2.PIL_DENT_R)  # 窝深、窝半径（12-02 起半径是 (沿长边, 沿短边) 两个数）
    PILLOW_DENT_AT = tuple(_P2.PILLOW_LIE['dent_at'])   # 窝在枕头上的位置（枕头局部）：对准他后脑勺
    PILLOW_HEAD_LIFT = float(getattr(_P2, 'PILLOW_HEAD_LIFT', 0.0))   # 道具那一路给的「平躺时头该抬多高」（只拿来对数）
except Exception:                                      # pragma: no cover
    _P2 = None
    PILLOW_SRC = '旧抄数（props2 读不进来）'
    PILLOW_POS = (-0.72, 0.0)
    PILLOW_YAW = 90.0
    PILLOW_SIZE = (1.02, 0.52, 0.14)
    PILLOW_DENT = (0.08, 0.17)
    PILLOW_DENT_AT = (0.0, 0.0)
    PILLOW_HEAD_LIFT = 0.0
PILLOW_H = PILLOW_SIZE[2]        # 枕头最高处离水多高
_PN = 40


def pillow_root(rt=None, pos=PILLOW_POS, yaw=PILLOW_YAW):
    """枕头的根矩阵（世界）：躺姿原点 rt 下枕头摆在 pos、转 yaw。给道具 place 用的 pos / yaw 就是这两个数。"""
    return _rt(rt) @ G.T((pos[0], pos[1], 0.0)) @ G.R('Z', float(yaw))


def pillow_top(dent=1.0, dent_at=(0.0, 0.0)):
    """枕头顶面的点（枕头局部坐标，(N,3)）。12-02 起直接调 props2.pillow_top（和画出来的是同一个公式）。
    他躺在枕头上时窝的位置用 PILLOW_DENT_AT。"""
    if _P2 is not None:
        return _P2.pillow_top(dent, dent_at, n=_PN)
    s = np.linspace(-1, 1, _PN + 1)
    s = np.sign(s) * np.abs(s) ** 0.85
    S, T = [m.ravel() for m in np.meshgrid(s, s)]
    a, b, c = PILLOW_SIZE[0] / 2, PILLOW_SIZE[1] / 2, PILLOW_SIZE[2] / 2
    X = a * S * (1.0 - 0.09 * (1.0 - T ** 2))
    Y = b * T * (1.0 - 0.09 * (1.0 - S ** 2))
    h = c * np.clip(1.0 - S ** 2, 0, 1) ** 0.32 * np.clip(1.0 - T ** 2, 0, 1) ** 0.32
    zt, zb = c + h, c - h
    if dent > 0:
        r2 = ((X - dent_at[0]) ** 2 + (Y - dent_at[1]) ** 2) / PILLOW_DENT[1] ** 2
        zt = np.maximum(zt - float(dent) * PILLOW_DENT[0] * np.exp(-r2), zb + 0.15 * (zt - zb))
        g = 1.0 + 0.07 * float(dent) * np.exp(-r2 * 0.25)
        X = dent_at[0] + (X - dent_at[0]) * g
        Y = dent_at[1] + (Y - dent_at[1]) * g
    return np.stack([X, Y, zt], 1)


_PTOP = {}


def _ptop_world(prt, dent):
    key = (round(float(dent), 3), tuple(np.round(prt, 5).ravel()))
    if key not in _PTOP:
        from scipy.spatial import cKDTree
        P = G.xform(prt, pillow_top(dent, PILLOW_DENT_AT))
        if len(_PTOP) > 64:
            _PTOP.clear()
        _PTOP[key] = (P, cKDTree(P[:, :2]))
    return _PTOP[key]


def pillow_gap(pose, rt=None, prt=None, dent=1.0):
    """头（连头发、柿子）离枕头顶面最近多少米：正 = 悬着，负 = 扎进枕头；头不在枕头上方时返回 9。
    rt 柿子的根矩阵，prt 枕头的根矩阵（默认 = pillow_root()，躺姿原点在世界原点）。窝在 PILLOW_DENT_AT。"""
    prt = pillow_root() if prt is None else prt
    P, tree = _ptop_world(prt, dent)
    sol = _solve(pose, rt)
    V = np.concatenate([G.xform(sol['M'][seg], v) for g, seg, v in _parts() if g in _HEADS])
    d, i = tree.query(V[:, :2])
    m = d < 0.03
    if not m.any():
        return 9.0
    return float((V[m, 2] - P[i[m], 2]).min())


_HEADS = ('头', '头发', '柿子')
LIE_GAP = 0.004                  # 头离枕头留几毫米


def _lie_p_body(bend=None, **kw):
    b = LIE_BEND if bend is None else bend
    base = dict(spine=(0.0, b, 0.0), chest=(0.0, b, 0.0))
    base.update(kw)
    return H._P(P1['lie'], **base)


def _fit_bend():
    """腰、胸各往脸那边抬几度，后脑勺正好落在枕头窝上（离枕头 LIE_GAP）。二分法。"""
    lo, hi = -2.0, 30.0
    for _ in range(16):
        m = (lo + hi) / 2
        if pillow_gap(_lie_p_body(m)) < LIE_GAP:
            lo = m
        else:
            hi = m
    return round((lo + hi) / 2, 2)


LIE_BEND = 0.0
LIE_BEND = _fit_bend()           # 枕在枕头上：腰、胸各往脸那边抬几度（按 props2 的枕头现算，自查里打印）

POSES2 = {}
POSES2['lie_p'] = _lie_p_body()


# ---------------------------------------------------------------- 侧翻（place 的 roll）
SIDE_ROLL = 78.0                 # 侧躺抱枕头时翻多少度（脸转向 −Y 主机位那边）
_BODY = ('躯干', '屁股', '鞋', '腿', '手')
_BODY_P = ('躯干', '屁股', '鞋', '腿')         # 侧躺在枕头上：手另摆，不参与定高度
_HEADS = ('头', '头发', '柿子')
_PIV = np.array([0.0, 0.0, D.ZP])     # 绕过骨盆中心、顺着身子的那条水平线翻


def _min(low, parts):
    return min(v for k, v in low.items() if k in parts)


def _roll_mat(deg, pitch, lift):
    return G.T((0.0, 0.0, float(lift))) @ G.T(_PIV) @ G.R('Y', float(pitch)) @ G.R('X', float(deg)) @ G.T(-_PIV)


def roll_fit(pose, deg, on='water'):
    """侧翻 deg 度（正 = 脸转向 −Y，压着自己的右半边）以后怎么摆才贴住：返回 4×4（躺姿局部里的那一下变换）。
    先绕骨盆中心那条水平线翻；大头翻过去会比身子低（或高），就以骨盆为轴把头那一端抬起 / 放下，
    on='water'：头和身子一样贴水（打滚）；on='pillow'：身子贴水、头落在枕头顶上（离 LIE_GAP）。
    12-02 改：on='pillow' 不再整个人横着挪（原来为了让头留在枕头上原来那个窝里，整个身子横滑 0.26 米）；
    现在骨盆原地不动，只绕骨盆把头那一端抬到枕头面上，头翻到枕头上哪儿就枕在哪儿（枕头横着 1.02 米，够宽）。最后整体抬高让身子贴水。"""
    deg = float(deg)
    key = (id(pose), round(deg, 3), on)
    if key in _FIT and _FIT[key][0] is pose:
        return _FIT[key][1]
    BP = _BODY if on == 'water' else _BODY_P
    body0 = _min(parts_low(pose), BP)

    def mat(pt):
        low = parts_low(pose, _roll_mat(deg, pt, 0.0))
        return _roll_mat(deg, pt, body0 - _min(low, BP))

    def err(pt):
        Rm = mat(pt)
        if on == 'pillow':
            return LIE_GAP - pillow_gap(pose, Rm)
        low = parts_low(pose, Rm)
        return _min(low, BP) - _min(low, _HEADS)

    p0, e0 = 0.0, err(0.0)
    p1 = float(np.degrees(np.arcsin(np.clip(e0 / 0.52, -0.9, 0.9))))
    e1 = err(p1)
    for _ in range(12):
        if abs(e1) < 0.002 or abs(e1 - e0) < 1e-9:
            break
        p2 = p1 - e1 * (p1 - p0) / (e1 - e0)
        p2 = float(np.clip(p2, p1 - 25.0, p1 + 25.0))
        p0, e0 = p1, e1
        p1 = p2
        e1 = err(p1)
    out = mat(p1)
    if len(_FIT) > 4000:
        _FIT.clear()
    _FIT[key] = (pose, out)
    return out


_FIT = {}


def _head_c(pose, rt=None):
    sol = _solve(pose, rt)
    return G.xform(sol['M']['head'], (H.HEAD['cx'], 0.0, H.HEAD['h'] / 2))


def rolled(pose, deg, rt=None, on='water'):
    """侧翻好的根矩阵（直接当 rt 用）：on='water' 头和身子都贴着水（打滚）；
    'pillow' 身子贴水、骨盆原地不动、头落在枕头顶上（12-02 起不再整个人横滑）。"""
    if abs(float(deg)) < 1e-6 and on == 'pillow':
        return _rt(rt)
    return _rt(rt) @ roll_fit(pose, deg, on)


def _to_local(rt_roll, pts_world):
    return G.xform(np.linalg.inv(rt_roll), _v(pts_world))


def _side_hug():
    """侧躺抱枕头：在「翻好以后」的世界里定手的位置，再换回躺姿局部坐标（place 时给 roll=SIDE_ROLL, roll_on='pillow'）。
    膝盖往前收（侧睡的样子）；两只手都蜷在胸前下巴底下（上面那只左手往前耷拉、手心朝里搂着，配 palm='l'），
    压在下面的右手握杖，杖平放在身前水面上、◆ 朝脚。
    （他胳膊只有 0.34 米，侧躺时上面的肩膀离水 0.55 米，够不到枕头顶，所以「抱」是蜷在枕头前沿的样子，不是真搂住。）"""
    base = _lie_p_body(l_foot=dict(D._lie_foot(0.36, 0.08), knee=(0.0, 0.2, 1.0)),
                       r_foot=dict(D._lie_foot(0.40, -0.10), knee=(0.0, -0.1, 1.0)))
    R = rolled(base, SIDE_ROLL, None, 'pillow')
    inv = R[:3, :3].T
    J = _solve(base, R)['J']
    lw = J['l_shoulder'] + G.norm(_v((0.06, -0.275, -0.25))) * 0.33     # 上面那只：往前往下耷拉到胸前
    rw = J['r_shoulder'] + _v((0.11, -0.29, -0.08))                       # 压在下面那只：缩在胸前、贴着水
    rw[2] = max(rw[2], 0.07)
    aim_w = G.norm(_v((1.0, -0.12, -0.02)))
    p = copy.deepcopy(base)
    p['l_hand'] = dict(at=tuple(_to_local(R, lw)), elbow=tuple(inv @ _v((0.1, 0.2, 1.0))))
    p['r_hand'] = dict(at=tuple(_to_local(R, rw)), elbow=tuple(inv @ _v((0.3, -0.6, 0.3))))
    p['weapon'] = dict(hand='r', aim=tuple(inv @ aim_w), grip=0.10, roll=0.0)
    return p


POSES2['side_hug'] = _side_hug()


SMACK_WIDE = 0.6          # 想让咂嘴更明显时用：嘴高 1.7 → 8.5 厘米（默认 0.3 只到 5.1 厘米）。注意片头俯拍 SLEEP_CAM 下
                          # 侧躺时脸被头发和手挡住，嘴多大都看不见；要读出咂嘴得给近景（演示 wake 段 face 机位）


def smack(t, t0=0.0, n=2, per=0.22, amp=0.3):
    """咂嘴：从 t0（秒）起咂 n 下，每下 per 秒（嘴 0 → amp → 0）。返回给 place 的 mouth。
    嘴高 = 1.7 + 11.3 × amp 厘米。只有近景读得出（SLEEP_CAM 俯拍下侧躺的脸被挡住）；要更明显用 amp=SMACK_WIDE。"""
    u = (float(t) - t0) / per
    if u < 0 or u >= n:
        return 0.0
    return float(amp * np.sin(np.pi * (u % 1.0)) ** 2)


# ================================================================ 柿子：枕头上抡杖砸、弹坐、梦游站起、戳杖摆架势
SMASH2_AT = (-0.75, -0.66, 0.0)  # 枕头（照道具二期，横着 1.02 米）把 16 秒版的砸点 (−0.75, −0.45) 盖住了，挪到枕头边外面


def lie_smash2(target=SMASH2_AT, h=0.0, base=None):
    """躺在枕头上抡杖砸（单手，同 16 秒版三拍）：返回 (抬杖, 抡过去, 砸实)，◆ 尖落在 target + (0, 0, h)（躺姿局部坐标）。
    （试过两手抡：他胳膊只有 0.34 米，躺着左手够不到右手边的杖，放弃。）"""
    b = POSES2['lie_p'] if base is None else base
    up = _with_staff(b, (-0.05, -0.32, 0.36), (0.16, -0.08, 1.0), 0.30, elbow=(0.2, -1.0, 0.2))
    sw = _with_staff(b, (-0.12, -0.34, 0.44), (-0.7, -0.1, 0.7), 0.34, elbow=(0.3, -1.0, 0.0))
    hit = _with_staff(b, (-0.14, -0.40, 0.36), (-0.8, -0.1, -0.5), 0.5, elbow=(0.4, -1.0, -0.2))
    hit = _aim_tip(hit, _v(target) + (0, 0, h))
    return up, sw, hit


POSES2['smash2_raise'], POSES2['smash2_swing'], POSES2['smash2_hit'] = lie_smash2()

POSES2['sit_bolt'] = H._P(P1['sit'], hips=dict(loc=(0.0, 0.0, 0.11), rot=(0.0, 9.0, 0.0)), head=(0.0, -6.0, 0.0))


def bolt_up(u, src=None):
    """躺 → 直挺挺弹坐起来：u 0..1（建议 4 帧走完，ease 已含在里面）。上身像弹簧一样往前多冲一点（sit_bolt）再回到 sit。
    src 不给 = 砸实那一拍（smash2_hit）。"""
    u = float(np.clip(u, 0.0, 1.0))
    src = POSES2['smash2_hit'] if src is None else src
    if u < 0.7:
        return mix(src, POSES2['sit_bolt'], float(G.ease_out(u / 0.7, 2.4)))
    return mix(POSES2['sit_bolt'], P1['sit'], _sm((u - 0.7) / 0.3))


LEG = H.SKEL['thigh'] + H.SKEL['shin']


def rise_stiff(u):
    """坐 → 闭着眼直挺挺站起来（u 0..1，建议 10–14 帧）：上身一直竖直、两手垂着，骨盆直直往上升，
    腿一直绷直、脚跟贴着水往身下滑（像被一根线从头顶提起来）；最后 20% 整个人多提起 3 厘米（脚离水）再落下。
    头有点耷拉，往一边歪（12-02：低头从 0 渐入，u=0 和 sit 接得上，不再一帧跳 7.5 厘米）。"""
    u = float(np.clip(u, 0.0, 1.0))
    e = _sm(u / 0.8)
    z = 0.11 + (0.475 - 0.11) * e
    hop = 0.03 * np.sin(np.pi * np.clip((u - 0.78) / 0.22, 0, 1)) if u > 0.78 else 0.0
    hz = z - H.SKEL['hip_drop']
    az = 0.065 + 0.005 * e
    dx = float(np.sqrt(max(LEG ** 2 - (hz - az) ** 2, 0.0)))
    dx *= 1.0 - _sm((u - 0.55) / 0.4)
    pitch = -float(np.degrees(np.arctan2(dx, max(hz - az, 1e-3))))
    knee = (1.0, 0.15, 0.0)
    feet = {s: _ft(dx, sy * (0.11 - 0.02 * e), pitch=pitch, yaw=sy * 4 * e, knee=(knee[0], sy * knee[1], 0.0), lift=hop)
            for s, sy in (('l', 1.0), ('r', -1.0))}
    # 手和杖：从 sit 的位置混到 stiff 的位置（杖底一直点着水往前拖）
    sh = P1['sit']['r_hand']['at']
    st = P1['stiff']['r_hand']['at']
    fist = tuple(_v(sh) * (1 - e) + _v(st) * e + (0, 0, hop))
    aim = G.norm(_v(P1['sit']['weapon']['aim']) * (1 - e) + _v(P1['stiff']['weapon']['aim']) * e)
    grip = P1['sit']['weapon']['grip'] * (1 - e) + P1['stiff']['weapon']['grip'] * e
    lh = _v(P1['sit']['l_hand']['at']) * (1 - e) + _v(P1['stiff']['l_hand']['at']) * e + (0, 0, hop)
    p = H._P(H.BASE, staff=H.grip_at(fist, tuple(aim), grip), elbow=(-0.2, -1.0, 0.0),
             hips=dict(loc=(0.0, 0.0, z + hop), rot=(0.0, 0.0, 0.0)), spine=(0.0, 0.0, 0.0), chest=(0.0, 0.0, 0.0),
             head=(5.0 * e, 10.0 * e, 0.0), look=None, l_foot=feet['l'], r_foot=feet['r'],
             l_hand=dict(at=tuple(lh), elbow=(-0.3, 1.0, 0.0)))
    return _snap(p)


POSES2['plant'] = H._P(H.BASE, staff=H.hold((0.24, -0.33, 0.0), (-0.06, -0.03, 1.0), 0.82), elbow=(-0.1, -1.0, -0.3),
                       hips=dict(loc=(-0.01, 0.0, 0.455), rot=(0.0, -3.0, 0.0)), chest=(0.0, -6.0, 6.0),
                       look=(3.0, -0.25, 1.15),
                       l_foot=_ft(0.10, 0.17, yaw=18, knee=(1.0, 0.4, 0.0)), r_foot=_ft(-0.10, -0.16, yaw=-22, knee=(0.9, -0.5, 0.0)),
                       l_hand=dict(at=(-0.03, 0.29, 0.52), elbow=(0.1, 1.0, 0.1)))


def plant_jab(u):
    """站直（rise_stiff(1)）→ 杖抬起 → 往右前方水里一戳 → 摆好架势（plant）。u 0..1，建议 8–10 帧；戳到水那一下在 u=0.55。"""
    u = float(np.clip(u, 0.0, 1.0))
    s = rise_stiff(1.0)
    up = H._P(POSES2['plant'], staff=H.hold((0.24, -0.33, 0.22), (-0.06, -0.03, 1.0), 0.82), elbow=(-0.1, -1.0, -0.3))
    if u < 0.35:
        return mix(s, up, _sm(u / 0.35))
    if u < 0.55:
        return mix(up, POSES2['plant'], float(G.ease_in((u - 0.35) / 0.2, 2.0)))
    return POSES2['plant']


# ================================================================ 柿子：伸懒腰、英雄姿势、反手敲
POSES2['stretch'] = H._P(H.BASE, staff=H.grip_at((-0.03, -0.32, 1.05), (-0.08, -0.30, 1.0), 0.30), elbow=(0.0, -1.0, 0.1),
                         hips=dict(loc=(0.01, 0.0, 0.47), rot=(0.0, -6.0, 0.0)), spine=(0.0, -4.0, 0.0), chest=(0.0, -8.0, 0.0),
                         head=(0.0, -22.0, 0.0), look=None,
                         l_foot=_ft(0.02, 0.12, yaw=10), r_foot=_ft(-0.02, -0.12, yaw=-10),
                         l_hand=dict(at=(-0.03, 0.32, 1.05), elbow=(0.0, 1.0, 0.1)))

POSES2['hero_a'] = H._P(H.BASE, staff=H.grip_at((0.02, -0.33, 1.06), (0.04, -0.14, 1.0), 0.26), elbow=(0.0, -1.0, 0.1),
                        hips=dict(loc=(0.0, 0.0, 0.455), rot=(0.0, -3.0, 0.0)), chest=(0.0, -7.0, -6.0),
                        look=(3.0, -0.9, 1.35),
                        l_foot=_ft(0.06, 0.18, yaw=18, knee=(1.0, 0.45, 0.0)), r_foot=_ft(-0.06, -0.18, yaw=-18, knee=(1.0, -0.45, 0.0)),
                        l_hand=dict(at=(-0.03, 0.29, 0.52), elbow=(0.1, 1.0, 0.1)))

POSES2['hero_b'] = H._P(H.BASE, staff=H.grip_at((0.25, -0.20, 0.96), (0.72, 0.06, 0.70), 0.18), elbow=(-0.3, -0.8, -0.6),
                        hips=dict(loc=(0.02, 0.0, 0.39), rot=(0.0, 6.0, -14.0)), spine=(0.0, -2.0, 0.0), chest=(0.0, -6.0, 8.0),
                        look=(2.2, -0.6, 2.4),
                        l_foot=_ft(0.27, 0.15, yaw=8, knee=(1.0, 0.3, 0.2)), r_foot=_ft(-0.27, -0.14, pitch=24, yaw=-16, knee=(1.0, -0.3, 0.0)),
                        l_hand=dict(at=(-0.24, 0.34, 0.62), elbow=(0.2, 1.0, -0.5)))
HERO_WIND = dict(base=(-4.2, 1.6, 0.9), gust=0.5, turb=0.35)   # 英雄姿势披风扬起用的风：H.gusty(**HERO_WIND)


def back_bonk(target, rt=None, base=None):
    """姿势不动、看都不看，反手用杖往身后一敲：返回 (抡到一半, 敲实)。
    只改右手和杖：右拳挪到右耳后上方，杖从头顶往身后抡下来，◆ 尖正好落在世界坐标 target 上（握点自动算，够不着就握到最底）。
    target 建议在他身后 0.9–1.3 米、高 0.5–0.9 米（大号机器人头顶）。"""
    b = POSES2['hero_a'] if base is None else base
    t = _local(target, rt)
    fist = (-0.10, -0.42, 0.95)
    hit = _with_staff(b, fist, tuple(_v(t) - fist), 0.3, elbow=(0.3, -1.0, 0.2))
    hit = _aim_tip(hit, t)
    mid_aim = G.norm(_v(b['weapon']['aim']) + G.norm(_v(t) - fist) * 0.9 + (0, 0, 0.6))
    mid = _with_staff(b, (-0.05, -0.42, 1.00), tuple(mid_aim), 0.26, elbow=(0.2, -1.0, 0.2))
    mid, hit = _snap(mid), _snap(hit)
    return mid, hit


# ================================================================ 柿子：手掌一甩、沉水、掀盒盖、伸手
POSES2['flick_a'] = H._P(H.POSES['stand'], hips=dict(loc=(0.0, 0.0, 0.47), rot=(0.0, 0.0, 4.0)), chest=(0.0, 0.0, 10.0),
                         look=(3.0, 0.0, 1.0), l_hand=dict(at=(0.30, 0.05, 0.86), elbow=(-0.4, 0.6, -0.8)))
POSES2['flick_b'] = H._P(H.POSES['stand'], hips=dict(loc=(0.0, 0.0, 0.47), rot=(0.0, 0.0, -6.0)), chest=(0.0, 0.0, -10.0),
                         look=(3.0, 0.0, 1.0), l_hand=dict(at=(0.14, 0.44, 0.88), elbow=(-0.6, 0.4, -0.6)))

POSES2['hide_sub'] = H._P(P1['stiff'], staff=H.grip_at((0.02, -0.30, 0.42), (-1.0, -0.05, 0.02), 0.55), elbow=(-0.2, -1.0, 0.0))


def sink_depth(pose=None, keep='eyes', above=0.055, turn=0.0):
    """整个人要往水下沉多少米：keep='eyes' 眼睛中心露出水面 above 米（默认 0.055：水线正好贴着眼睛下沿，整只眼都在水上）；
    'top' 只露柿子顶。"""
    pose = POSES2['hide_sub'] if pose is None else pose
    sol = _solve(pose, None, turn)
    Mh = sol['M']['head']
    if keep == 'top':
        z = float(G.xform(sol['M']['fruit'], (0, 0, 0.19 * H.FRUIT_S))[2]) - 0.06
    else:
        z = float(G.xform(Mh, H._head_surf(H.FACE['eye']['y'], H.FACE['eye']['z'] - H.HEAD['h'] / 2, 0.0))[2])
    return z - above


def reach_to(target, rt=None, hand='l', base=None, k=1.0, palm=True):
    """一只手伸向世界坐标 target：手腕往那儿去（够不到就伸到最远），上身往那边倾 k×(最多 14 度)、胸口往那边拧。
    base 不给 = stand（杖斜靠在右后方）。返回姿势；手掌张开要在 place 里给 palm=hand。
    palm 参数不起作用（姿势里存不了手掌，留着只为不改接口）。"""
    b = H.POSES['stand'] if base is None else base
    t = _local(target, rt)
    d = float(np.hypot(t[0], t[1]))
    yaw = float(np.degrees(np.arctan2(t[1], max(t[0], 0.1))))
    lean = 14.0 * float(np.clip((d - 0.3) / 0.5, 0, 1)) * k
    sh = H._shoulders(dict(loc=(0.0, 0.0, 0.47), rot=(0.0, lean * 0.5, 0.25 * yaw)), (0.0, lean * 0.3, 0.0), (0.0, lean * 0.2, 0.35 * yaw))[hand]
    v = _v(t) - sh
    reach = H.SKEL['upper_arm'] + H.SKEL['forearm'] - 0.005
    wr = sh + v * min(1.0, reach / max(np.linalg.norm(v), 1e-6))
    sy = 1.0 if hand == 'l' else -1.0
    p = H._P(b, hips=dict(loc=(0.0, 0.0, 0.47), rot=(0.0, lean * 0.5, 0.25 * yaw)), spine=(0.0, lean * 0.3, 0.0),
             chest=(0.0, lean * 0.2, 0.35 * yaw), look=tuple(t))
    p[hand + '_hand'] = dict(at=tuple(wr), elbow=(-0.3, sy * 0.8, -0.6))
    return p


def lift_lid(u, lid, rt=None, base=None):
    """被埋到胸口时一只手（左手）伸出去掀盒盖：u 0..0.5 伸过去按住盖子前沿（世界坐标 lid），0.5..1 往上掀起 0.15 米、手腕往后翻。"""
    u = float(np.clip(u, 0.0, 1.0))
    lid = _v(lid)
    a = reach_to(lid, rt, 'l', base)
    b = reach_to(lid + (-0.04, 0.0, 0.15), rt, 'l', base)
    b['l_hand'] = dict(b['l_hand'], elbow=(-0.5, 0.8, -0.2))
    s = H.POSES['stand'] if base is None else base
    if u < 0.5:
        return mix(s, a, _sm(u / 0.5))
    return mix(a, b, _sm((u - 0.5) / 0.5))


# ================================================================ 柿子：片尾躺着举杖、手抖
RAISE_GEM = (-0.42, -0.34, 1.22)          # ◆ 中心默认停在哪（躺姿局部坐标：头那边上方，片头机位下在画面左上三分之一）


RAISE_GRIP = 0.15                         # 片尾举杖：握点离杖底至少多远（米）；◆ 远到默认拳头位置够不着时，手臂往 ◆ 那边伸直


def lie_raise(u, gem=None, rt=None, base=None):
    """片尾：躺在枕头上闭着眼把杖慢慢举过头顶，◆ 中心停在 gem（世界坐标；不给 = 躺姿局部 RAISE_GEM）。
    u 0..1（建议 0.4 秒以上，越慢越好）。右手举到胸口正上方，杖往头那边斜上去；◆ 远（比如对准片头牌，见 gem_for_title）时
    右臂顺着肩 → ◆ 的方向伸直、握在杖的下段（握点离杖底不少于 RAISE_GRIP）。"""
    u = float(np.clip(u, 0.0, 1.0))
    b = POSES2['lie_p'] if base is None else base
    g = _v(RAISE_GEM) if gem is None else _local(gem, rt)
    fist = _v((-0.20, -0.26, 0.48))
    reach = L - RAISE_GRIP - H.GEM_H / 2                    # 拳头到 ◆ 中心最远多远
    if np.linalg.norm(g - fist) > reach:
        sh = _solve(b)['J']['r_shoulder']
        arm = H.SKEL['upper_arm'] + H.SKEL['forearm'] - 0.02
        far = sh + G.norm(g - sh) * arm
        lo, hi = 0.0, 1.0                                   # 拳头从默认位置往「手臂伸直」那边挪，挪到刚好够得着
        for _ in range(16):
            mid = (lo + hi) / 2
            if np.linalg.norm(g - (fist + (far - fist) * mid)) > reach:
                lo = mid
            else:
                hi = mid
        fist = fist + (far - fist) * hi
    a = G.norm(g - fist)
    tip = g + a * (H.GEM_H / 2)
    top = _with_staff(b, tuple(fist), tuple(a), 0.2, elbow=(0.3, -1.0, -0.3))
    top = _aim_tip(top, tip)
    return mix(b, top, _sm(u))


def gem_on_screen(px, eye, target, lens, res=(1920, 1080), rt=None, prefer=None, reach=False):
    """片尾 ◆ 停在画面上哪个像素：给机位（eye / target / lens，同 pk.cam）和像素 px=(x, y)（1080p 坐标，比如画面上三分之一
    那条线 y=360），沿着这个像素的视线找一个离「自然举过头顶的位置」（prefer，躺姿局部，默认 RAISE_GEM）最近的点，
    返回世界坐标，直接给 lie_raise(gem=...)。
    reach=True（12-02 加）：只在他躺着伸直右臂、握杖下段能够着的那一段视线里找（够不着时取视线上离右肩最近的点）。"""
    cam = G.look_at(eye, target)
    W, Hh = res
    f = lens / 36.0 * W
    d_cam = G.norm(_v(((px[0] - W / 2) / f, -(px[1] - Hh / 2) / f, -1.0)))
    o = cam[:3, 3]
    d = cam[:3, :3] @ d_cam
    q = G.xform(_rt(rt), RAISE_GEM if prefer is None else prefer)
    t = float(max((q - o) @ d, 0.1))
    if reach:
        sh = G.xform(_rt(rt), _solve(POSES2['lie_p'])['J']['r_shoulder'])
        R = H.SKEL['upper_arm'] + H.SKEL['forearm'] - 0.03 + L - RAISE_GRIP - H.GEM_H / 2
        tc = float((sh - o) @ d)
        c2 = float(np.sum((sh - o - d * tc) ** 2))
        if c2 >= R * R:
            t = tc
        else:
            hw = float(np.sqrt(R * R - c2))
            t = float(np.clip(t, tc - hw, tc + hw))
    return o + d * t


def title_quad(eye, target, lens, res=(1920, 1080)):
    """片头大木牌的字面四个角落在画面哪里（(4,2) 像素：左上、右上、右下、左下）。现读 engine/props2.py 的
    TITLE_AT / TITLE_YAW / TITLE_TILT（牌子插好立住的样子），道具那一路重算了落点，这里自动跟着变。"""
    import props2 as P2
    q, _ = P2.TitleBoard('_moves2_probe').face((P2.TITLE_AT[0], P2.TITLE_AT[1], 0.0), yaw=P2.TITLE_YAW, tilt=P2.TITLE_TILT)
    xy, _ = G.project(G.look_at(eye, target), lens, res, q)
    return np.asarray(xy, np.float64)


def title_px(eye, target, lens, res=(1920, 1080)):
    """片头大木牌的字面中心落在画面哪个像素（见 title_quad）。"""
    return tuple(float(x) for x in title_quad(eye, target, lens, res).mean(axis=0))


def _sleep_cam():
    """工程帧表里的 SLEEP_CAM，仅供沿用该机位约定的自查。"""
    from paths import load_plan
    c = load_plan(required=True).SLEEP_CAM
    return c['eye'], c['target'], c['lens']


def _in_quad(p, quad):
    """像素 p 在不在四边形 quad（(4,2)，按顺序）里面。"""
    p = np.asarray(p, np.float64)
    sg = []
    for i in range(4):
        a, b = quad[i], quad[(i + 1) % 4]
        sg.append((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]))
    return all(x >= 0 for x in sg) or all(x <= 0 for x in sg)


def _reach_gap(px, eye, target, lens, res, rt):
    """这个像素的视线离他右肩最近多远，减去他够得着的距离（<0 = 够得着）。"""
    cam = G.look_at(eye, target)
    W, Hh = res
    f = lens / 36.0 * W
    d = cam[:3, :3] @ G.norm(_v(((px[0] - W / 2) / f, -(px[1] - Hh / 2) / f, -1.0)))
    o = cam[:3, 3]
    sh = G.xform(_rt(rt), _solve(POSES2['lie_p'])['J']['r_shoulder'])
    R = H.SKEL['upper_arm'] + H.SKEL['forearm'] - 0.03 + L - RAISE_GRIP - H.GEM_H / 2
    tc = float((sh - o) @ d)
    return float(np.linalg.norm(sh - o - d * tc)) - R


def gem_for_title(eye, target, lens, rt=None, res=(1920, 1080), pad=0.02):
    """片尾 ◆ 要停的世界坐标：让 ◆ 落在片头牌字面上（title_quad，现读 props2）。字面中心他够得着就停在中心；
    够不着（SLEEP_CAM 下就够不着：牌子在他身后远处）就在字面范围里找离中心最近、他伸直胳膊握杖下段够得着的那个像素
    （再往里留 pad 米的余量）。返回 (世界坐标, 1080p 像素)。
    用法：gem, px = M.gem_for_title(cam['eye'], cam['target'], cam['lens'], rt); pose = M.lie_raise(u, gem=gem, rt=rt)。"""
    quad = title_quad(eye, target, lens, res)
    c = quad.mean(axis=0)
    if _reach_gap(c, eye, target, lens, res, rt) > -pad:
        best = None
        for a in np.linspace(0, 1, 41):
            for b in np.linspace(0, 1, 13):
                top = quad[0] + (quad[1] - quad[0]) * a
                bot = quad[3] + (quad[2] - quad[3]) * a
                p = top + (bot - top) * b
                if _reach_gap(p, eye, target, lens, res, rt) <= -pad:
                    dd = float(np.linalg.norm(p - c))
                    if best is None or dd < best[0]:
                        best = (dd, p)
        if best is not None:
            c = best[1]
    px = (float(c[0]), float(c[1]))
    return gem_on_screen(px, eye, target, lens, res, rt, reach=True), px


END_SHAKE = dict(n=3, per=4, amp=0.03, swing=3.3)     # 片尾在头顶抖三下（配 up = 机位的画面上方向，见 tremble）


def tremble(pose, f, f0, n=3, per=4, amp=0.035, hand='r', swing=0.0, up=None, rt=None):
    """举着的手抖：从第 f0 帧起每 per 帧抖一下（先往上猛一抖再落回），抖 n 下；杖跟着手一起动。返回新姿势。
    12-02 加：swing（度）杖绕手腕往 up 那边甩，◆ 上下的幅度主要靠它；up = 「上」是哪个方向（世界坐标，比如机位的画面上方向
    G.look_at(eye, target)[:3, 1]，这样 ◆ 在画面上正好上下抖），rt 是他这一刻的根矩阵（把 up 换到他局部）。
    up 不给 = 他局部的 +Z（和旧版一样）。片尾用 tremble(p, f, f0, up=机位上方向, rt=rt, **END_SHAKE)：
    SLEEP_CAM 1080p 下 ◆ 中心上下 +35 / −34 像素（自查里有实测）。"""
    if f < f0 or f >= f0 + n * per:
        return pose
    u = ((f - f0) % per) / float(per)
    s = float(np.sin(2 * np.pi * u))
    p = copy.deepcopy(pose)
    h = p[hand + '_hand']
    if up is None and not swing:
        p[hand + '_hand'] = dict(h, at=tuple(_v(h['at']) + (0.0, 0.0, amp * s)))
        if p.get('weapon') and p['weapon'].get('two') is None:
            a = _v(p['weapon']['aim'])
            p['weapon'] = dict(p['weapon'], aim=tuple(G.norm(a + (0.0, 0.25 * amp * s, 0.0))))
        return p
    upl = _v((0.0, 0.0, 1.0)) if up is None else G.norm(_rt(rt)[:3, :3].T @ _v(up))
    p[hand + '_hand'] = dict(h, at=tuple(_v(h['at']) + upl * (amp * s)))
    if p.get('weapon') and p['weapon'].get('two') is None and swing:
        a = G.norm(_v(p['weapon']['aim']))
        perp = upl - a * float(upl @ a)
        if np.linalg.norm(perp) > 1e-6:
            ang = np.radians(swing * s)
            a2 = G.norm(a * np.cos(ang) + G.norm(perp) * np.sin(ang))
            p['weapon'] = dict(p['weapon'], aim=tuple(a2))
    return p


# ================================================================ 柿子：侧滚、半空
POSES2['log'] = _with_staff(D._lie_body(hips=dict(loc=(0.0, 0.0, D.ZP), rot=(0.0, -90.0, 0.0)),
                                         l_hand=dict(at=(-0.12, 0.10, 0.27), elbow=(0.0, 1.0, 0.3))),
                            (-0.06, -0.08, 0.27), (1.0, 0.03, 0.0), 0.08, elbow=(0.0, -1.0, 0.3))
POSES2['air_tuck'] = H._P(H.BASE, staff=H.grip_at((-0.12, -0.40, 0.92), (-0.55, -0.25, 0.80), 0.25), elbow=(0.2, -1.0, -0.2),
                          hips=dict(loc=(0.0, 0.0, 0.47), rot=(0.0, -8.0, 0.0)), chest=(0.0, -6.0, 0.0), look=(3.0, 0.0, 0.2),
                          l_foot=_ft(0.10, 0.12, pitch=30, knee=(1.0, 0.2, 0.3), lift=0.20),
                          r_foot=_ft(-0.02, -0.12, pitch=40, knee=(1.0, -0.2, 0.3), lift=0.14),
                          l_hand=dict(at=(0.10, 0.30, 0.95), elbow=(-0.3, 1.0, -0.4)))


def _stamp_down(target_local):
    """半空里两手握杖往下盖：◆ 尖落在 target_local（他局部坐标，在他身前下方），腿收着。"""
    t = _v(target_local)
    fist = (0.30, -0.10, 0.70)
    p = H._P(POSES2['air_tuck'], hips=dict(loc=(0.0, 0.0, 0.47), rot=(0.0, 22.0, 0.0)), spine=(0.0, 8.0, 0.0),
             chest=(0.0, 10.0, 0.0), look=tuple(t),
             l_hand=dict(at=(0.28, 0.06, 0.78), elbow=(-0.3, 1.0, -0.4)))
    p = _with_staff(p, fist, tuple(t - fist), 0.35, elbow=(-0.3, -1.0, -0.3))
    p = _aim_tip(p, t)
    p['weapon'] = dict(p['weapon'], two=float(p['weapon']['grip'] + 0.16))
    return p


def _thrust(target_local):
    """半空里两手把杖往前平捅：◆ 尖落在 target_local（他身前、胸口高度附近），身子前倾、两腿往后收（飞踢的样子）。"""
    t = _v(target_local)
    fist = (0.28, -0.12, 0.74)
    p = H._P(H.BASE, hips=dict(loc=(0.0, 0.0, 0.47), rot=(0.0, 18.0, 0.0)), spine=(0.0, 6.0, 0.0), chest=(0.0, 6.0, 0.0),
             look=tuple(t), l_foot=_ft(-0.12, 0.12, pitch=50, knee=(1.0, 0.2, 0.0), lift=0.18),
             r_foot=_ft(-0.26, -0.12, pitch=60, knee=(1.0, -0.2, 0.0), lift=0.10),
             l_hand=dict(at=(0.30, 0.04, 0.80), elbow=(-0.3, 1.0, -0.4)))
    p = _with_staff(p, fist, tuple(t - fist), 0.3, elbow=(-0.3, -1.0, -0.3))
    p = _aim_tip(p, t)
    p['weapon'] = dict(p['weapon'], two=float(p['weapon']['grip'] + 0.16))
    return p


def _land_pose():
    """落水那一下：蹲着、杖竖着戳在右前方水里（16 秒版的 crouch）。12-02 起不再用「警戒」那种杖往前平伸的姿势：
    杖平伸约 1.3 米，盖的是竖着的面（大怪的脸）时落地一定扎进去。"""
    return copy.deepcopy(P1['crouch'])


POSES2['land'] = _land_pose()         # 盖完落水那一下的蹲姿（杖竖着戳在右前方水里）


for _k in list(POSES2):
    POSES2[_k] = _snap(POSES2[_k])


# ================================================================ 盖章时杖不扎进被盖的东西
_STAFF_G = ('杖', '◆')
_SAFE_AIM = (-0.35, -0.30, 0.89)     # 杖收起来的方向（他局部坐标：往右后上方竖起来，像 air_tuck）


def hero_pts(pose, rt=None, groups=None, turn=0.0):
    """柿子零件的顶点（世界坐标，(N,3)）。groups 只要哪几组（'杖' '◆' '手' '头' '头发' '柿子' '躯干' '屁股' '腿' '鞋'），
    不给 = 全部。量穿插用。"""
    sol = _solve(pose, rt, turn)
    out = [G.xform(sol['M'][seg], v) for g, seg, v in _parts() if seg in sol['M'] and (groups is None or g in groups)]
    return np.concatenate(out) if out else np.zeros((0, 3))


def face_depth(P, target, normal, face_r=None, water=True):
    """点集 P 扎进「被盖的那个东西」多深（米）：>0 = 扎进去了，≤0 = 在外面（数值 = 离它多远的负数）。
    东西 = 过 target、外法向 normal 的那一面往里：face_r 不给 = 整个半空间（大怪的脸这种大面）；
    给了 = 以 target 为圆心、半径 face_r 的一根圆柱往里（小东西，比如气泡、手机的顶面），从侧面扎进去也算。
    water=True 时水面以下的点不算（水不透明，看不见）。"""
    P = np.asarray(P, np.float64).reshape(-1, 3)
    n = G.norm(_v(normal))
    t = _v(target)
    q = P - t
    d = -(q @ n)
    if face_r is not None:
        inpl = q - np.outer(q @ n, n)
        d = np.minimum(d, float(face_r) - np.linalg.norm(inpl, axis=1))
    if water:
        d = d[P[:, 2] > 0.0]
    return float(d.max()) if len(d) else -9.0


def staff_clear(pose, rt, target, normal, face_r=None, margin=0.01, safe=_SAFE_AIM):
    """杖和 ◆ 要是越过了「被盖的那一面」（或离它不到 margin 米），手不动、只把杖往 safe 方向（他局部坐标，默认往右后上方竖起）
    转回来，转到刚好离面 margin 米为止（转得越少越好）。返回 (新姿势, 处理后杖离面多深)：深度 ≤ 0 = 在外面。
    冲刺时端着的长枪离目标太近、盖完往下落的时候，都用它把杖收起来。"""
    w = pose.get('weapon')
    if not w:
        return pose, -9.0
    dep = lambda q: face_depth(hero_pts(q, rt, _STAFF_G), target, normal, face_r)
    d0 = dep(pose)
    if d0 <= -margin:
        return pose, d0
    a0, s = G.norm(_v(w['aim'])), G.norm(_v(safe))

    def turned(k):
        q = copy.deepcopy(pose)
        q['weapon'] = dict(w, aim=tuple(G.norm(a0 * (1 - k) + s * k)))
        return q

    q1 = turned(1.0)
    d1 = dep(q1)
    if d1 > -margin:
        return q1, d1
    lo, hi = 0.0, 1.0
    for _ in range(10):
        mid = (lo + hi) / 2
        if dep(turned(mid)) > -margin:
            lo = mid
        else:
            hi = mid
    q = turned(hi)
    return q, dep(q)


def _no_two(p, keep):
    """两手握杖（weapon 有 'two'）混到单手姿势时，'two' 会一直留着（rig.mix 只混两边都有的键）；keep=False 时去掉。"""
    if keep or not p.get('weapon') or p['weapon'].get('two') is None:
        return p
    q = copy.deepcopy(p)
    q['weapon'] = {k: v for k, v in q['weapon'].items() if k != 'two'}
    return q


# （12-03 播放速度）1 分钟版成片按 8/7 倍速出，每个成片帧落在小数故事帧上。shots/min_common.Kit 改速度时把它设成 True，
# Strike / Tumble 的 at(f) 就按小数帧算（不再取整，快动作不一顿一顿）；默认 False = 和以前一样取整。
FRAC_FRAMES = False


def _fr(f):
    return float(f) if FRAC_FRAMES else int(f)


class Strike:
    """从 start（世界 (x, y, z)，z<0 = 在水下）蹿到半空，在第 f_hit 帧一章盖到世界坐标 target 上，定 hold 帧，再落回水面站好。
    style='down'：在目标上方往下盖（气泡、东西顶面）；'thrust'：飞到目标跟前、两手往前平捅（大怪的脸，竖着的面）。
    f_go：开始往上蹿的那一帧（之前是 start 的姿势：pre 给一个姿势，默认 'down' 用 hide_sub、'thrust' 用冲刺步态；
      pre 也可以是函数 pre(f) -> (姿势, rt)，比如一路冲刺过来的步态）；
    over：盖之前身子往目标后上方多冲多高（米）；fall_to：落水点（世界 (x, y)，不给 = 自动按「盖的那一面」往外退够远，见下）。
    12-02 加「盖的那一面在哪」：
      normal   被盖那一面的外法向（世界，朝着他那一侧）。不给：'down' = 朝上 (0, 0, 1)；'thrust' = 从 target 水平指回 start。
               'thrust' 时他正对着这一面捅（yaw 不给就按 −normal 定），杖和面垂直，◆ 尖落在面上、杖身不穿过去。
      face_r   只把离 target（沿面量）face_r 米以内算作「东西」（顶面小的东西，比如气泡、手机）；不给：'down' = 0.35，
               'thrust' = 整个平面（大怪的脸）。
      end      落水站好以后的姿势（默认 plant：杖竖着戳在右前方水里）。
    除了盖实那 hold 帧，每一帧都用 staff_clear 把杖收在面外面：起跳前离面至少 APPROACH（0.3）米（冲刺时端着的长枪离得近了
    会先竖起来），往上蹿时从 0.3 米渐渐缩到 margin（1 厘米），盖完往回弹、往下落、落水站好都至少 margin；
    默认落点按 normal 往外退：'thrust' 离面 1.35 米，'down' 离 target 0.6 + face_r 米。
    at(f) -> (pose, rt, kw)：kw 里有 cape / blink 等建议值，直接 hero.place(pk, f, pose, rt, **kw)（给 DayHero2；
      start 在水下时 kw 带 cape_sink=True，披风跟着身子沉、被水面吞掉，蹿出来时一截截露出来）。
    f_land：落回水面那一帧；tip_err：盖实那一帧 ◆ 尖离 target 多远（米）；depth(f)：第 f 帧柿子全身（含杖）越过那一面多深。"""

    RECOIL = 3            # 盖完往回弹几帧（杖收到身后）
    APPROACH = 0.30       # 起跳前、往上蹿刚起步时杖离那一面至少多远（米），到盖实前一帧缩到 margin（免得杖一路贴着墙往上蹭）
    BACK = 0.25           # 往回弹多远（米，沿 normal 的水平分量）

    def __init__(self, start, target, f_hit, f_go=None, style='down', hold=4, over=0.25, fall_to=None, pre=None, yaw=None,
                 normal=None, face_r=None, end=None, margin=0.01):
        self.start = _v(start)
        self.target = _v(target)
        self.style = style
        self.f_hit, self.hold = int(f_hit), int(hold)
        self.f_go = int(f_hit - (7 if style == 'down' else 10)) if f_go is None else int(f_go)
        d = self.target[:2] - self.start[:2]
        if normal is None:
            if style == 'down':
                n = np.array([0.0, 0.0, 1.0])
            else:
                n = np.array([-d[0], -d[1], 0.0]) if np.linalg.norm(d) > 0.05 else np.array([-1.0, 0.0, 0.0])
        else:
            n = _v(normal)
        self.normal = G.norm(n)
        self.face_r = (0.35 if style == 'down' else None) if face_r is None else float(face_r)
        self.margin = float(margin)
        if yaw is not None:
            self.yaw = float(yaw)
        elif style != 'down' and normal is not None and np.hypot(self.normal[0], self.normal[1]) > 0.2:
            self.yaw = float(np.degrees(np.arctan2(-self.normal[1], -self.normal[0])))
        else:
            self.yaw = float(np.degrees(np.arctan2(d[1], d[0]))) if np.linalg.norm(d) > 0.05 else 0.0
        R0 = H.root((0, 0, 0), self.yaw)
        fwd = R0[:3, 0]
        if style == 'down':
            loc = np.array([0.55, -0.05, -0.55])               # 目标在他局部坐标里的位置（身前下方）
            self.hit_pose = _stamp_down(loc)
        else:
            loc = np.array([0.95, -0.05, 0.80])
            self.hit_pose = _thrust(loc)
        tip, _ = D.tip_of(self.hit_pose, np.eye(4))
        off = G.xform(R0, tip)                                  # 姿势原点 → ◆ 尖（世界方向）
        self.hit_root = self.target - off
        self._pre_fn = pre if callable(pre) else None
        if self._pre_fn is not None:
            self.pre = self._pre_fn(self.f_go)[0]
        else:
            self.pre = pre if pre is not None else (POSES2['hide_sub'] if style == 'down' else H.gait('dash', 0.0))
        self.end = POSES2['plant'] if end is None else end
        self.over = float(over)
        nh = np.array([self.normal[0], self.normal[1], 0.0])
        self.back = G.norm(nh) if np.linalg.norm(nh) > 0.2 else -fwd          # 往回弹、往外退的水平方向
        if fall_to is None:
            if style == 'down':
                fx = self.target[:2] + self.back[:2] * (0.6 + (self.face_r or 0.0))
            else:
                fx = self.target[:2] + self.back[:2] * 1.35
        else:
            fx = _v(fall_to)
        self.fall_to = np.array([fx[0], fx[1], 0.0])
        self.f_r0 = self.f_hit + self.hold                      # 开始往回弹那一帧
        self.rec_pos = self.hit_root + self.back * self.BACK + (0, 0, 0.10)
        self.t_fall = float((0.6 + np.sqrt(0.36 + 2 * 9.8 * max(self.rec_pos[2], 0.0))) / 9.8)
        self.f_fall0 = self.f_r0 + self.RECOIL
        self.f_land = self.f_fall0 + int(np.ceil(self.t_fall * 24))
        J = _solve(self.hit_pose, G.T(self.hit_root) @ R0)['J']
        tip_w = J['weapon_base'] + G.norm(J['weapon_tip'] - J['weapon_base']) * L
        self.tip_err = float(np.linalg.norm(tip_w - self.target))
        self._cache = {}

    def _rt(self, pos):
        return G.T(pos) @ H.root((0, 0, 0), self.yaw)

    def clear(self, pose, rt, margin=None):
        """把这一帧的杖收在被盖那一面的外面（staff_clear 的薄包装）；手离面也太近时，整个人沿 normal 往外挪。返回 (pose, rt)。"""
        mg = self.margin if margin is None else float(margin)
        p, d = staff_clear(pose, rt, self.target, self.normal, self.face_r, mg)
        for _ in range(4):
            dd = face_depth(hero_pts(p, rt), self.target, self.normal, self.face_r)
            if dd <= -mg or dd < -8:
                break
            rt = G.T(self.back * (dd + mg + 0.002)) @ rt
        return p, rt

    def _raw(self, f):
        kw = dict(cape='sim')
        if self.start[2] < 0 and f < self.f_hit:
            kw['cape_sink'] = True                            # 从水下蹿出来：披风跟着身子一截截出水，不一帧冒出来
        if f < self.f_go:
            if self._pre_fn is not None:
                p, rt = self._pre_fn(f)
                return p, rt, kw, True
            return self.pre, self._rt(self.start), kw, True
        if f < self.f_hit:
            u = (f - self.f_go) / float(self.f_hit - self.f_go)
            # 先蹿到目标后上方 over 米，最后两帧往下压到盖实的位置
            peak = self.hit_root + (0, 0, self.over)
            if u < 0.75:
                pos = self.start + (peak - self.start) * float(G.ease_out(u / 0.75, 2.0))
                pose = mix(self.pre, POSES2['air_tuck'], _sm(u / 0.5))
            else:
                w = (u - 0.75) / 0.25
                pos = peak + (self.hit_root - peak) * float(G.ease_in(w, 2.0))
                pose = mix(POSES2['air_tuck'], self.hit_pose, float(G.ease_in(w, 1.6)))
            return pose, self._rt(pos), kw, True
        if f < self.f_r0:
            return self.hit_pose, self._rt(self.hit_root), kw, False
        if f < self.f_fall0:                                  # 往回弹：杖收到身后，人沿 normal 往外弹一点
            u = float(G.ease_out((f - self.f_r0 + 1) / float(self.RECOIL), 2.0))
            pos = self.hit_root + (self.rec_pos - self.hit_root) * u
            pose = _no_two(mix(self.hit_pose, POSES2['air_tuck'], u), u < 0.5)
            return pose, self._rt(pos), kw, True
        if f < self.f_land:                                   # 往下落：抛物线落到 fall_to
            tl = (f - self.f_fall0 + 1) / 24.0
            z = self.rec_pos[2] + 0.6 * tl - 0.5 * 9.8 * tl * tl
            u = float(np.clip(tl / max(self.t_fall, 0.05), 0, 1))
            xy = self.rec_pos[:2] + (self.fall_to[:2] - self.rec_pos[:2]) * _sm(u)
            pose = _no_two(mix(POSES2['air_tuck'], POSES2['land'], _sm(u * 1.25)), False)
            return pose, self._rt((xy[0], xy[1], max(z, 0.0))), kw, True
        w = _sm((f - self.f_land) / 7.0)                      # 落水蹲一下，0.3 秒站好
        return _no_two(mix(POSES2['land'], self.end, w), False), self._rt(self.fall_to), kw, True

    def at(self, f):
        f = _fr(f)
        if f in self._cache:
            p, rt, kw = self._cache[f]
            return p, rt, dict(kw)
        p, rt, kw, keep_out = self._raw(f)
        if keep_out:
            mg = None
            if f < self.f_go:                                 # 起跳前（比如冲刺过来）：杖离面至少 APPROACH 米，离得近了先把杖抬起来
                mg = max(self.margin, self.APPROACH)
            elif f < self.f_hit:                              # 往上蹿那段：离面先多留一点，越接近盖实越贴近
                u = (f - self.f_go) / float(max(self.f_hit - self.f_go, 1))
                mg = max(self.margin, self.APPROACH * (1.0 - u) ** 1.5)
            p, rt = self.clear(p, rt, mg)                     # 除了盖实那几帧，杖和身子都离那一面至少 margin
        if len(self._cache) > 400:
            self._cache.clear()
        self._cache[f] = (p, rt, kw)
        return p, rt, dict(kw)

    def depth(self, f, groups=None):
        """第 f 帧柿子（groups 不给 = 全身连杖）越过被盖那一面多深（米，>0 = 扎进去；按 face_r 和水面算范围）。"""
        p, rt, _ = self.at(f)
        return face_depth(hero_pts(p, rt, groups), self.target, self.normal, self.face_r)


class Tumble:
    """被顶出来：从 start（世界 (x, y) 或 (x, y, z)，z<0 = 从水下 / 盒子堆里，站着）往后上方飞起（away = 水平飞多远 (dx, dy)，up = 飞多高），
    身子在空中往后倒成躺平；第 f_land 帧仰面落水；接着往 roll_dir（+1 = 往他自己的左边 +Y 滚，−1 = 往右 −Y）
    侧滚 roll_to 度（360 = 一整圈），滚完停住。f0 = 被顶起来那一帧。每帧 at(f) -> (pose, rt, kw)。
    rest：停下时的 (躺姿原点, 侧翻角)；f_rest：停下那一帧。滚的时候杖抱在胸口（log 姿势）。
    注意：和 Strike 不一样，start 在水下（z<0）时 at(f) 返回的 kw 里不会自动带 cape_sink。要自己在被顶出来的
    头几帧（演示用 f < f0 + 6）给 kw['cape_sink'] = True，不然披风会一帧从水里冒出来。"""

    def __init__(self, start, f0, away=(-1.0, 0.0), up=0.7, f_land=None, roll_to=360.0, roll_dir=-1, roll_frames=14, yaw=0.0):
        self.start = _v((start[0], start[1], start[2] if len(start) > 2 else 0.0))
        self.f0 = int(f0)
        self.f_land = int(f0 + 10) if f_land is None else int(f_land)
        self.away = _v((away[0], away[1], 0.0))
        self.up = float(up)
        self.yaw = float(yaw)
        self.roll_to, self.roll_dir, self.rf = float(roll_to), float(np.sign(roll_dir) or -1), int(roll_frames)
        self.r_eff = 0.16                                     # 滚一圈的等效半径（米）：滚 360 度往旁边挪 1 米
        R0 = H.root((0, 0, 0), self.yaw)
        self.lie0 = self.start * (1, 1, 0) + self.away
        self.f_rest = self.f_land + self.rf
        dist = np.radians(self.roll_to) * self.r_eff
        self.rest_pos = self.lie0 + R0[:3, 1] * (self.roll_dir * dist)
        self.rest = (self.rest_pos, self.roll_dir * -1 * (self.roll_to % 360.0))

    def at(self, f):
        f = _fr(f)
        R0 = H.root((0, 0, 0), self.yaw)
        kw = dict(cape='sim', blink=0.0)
        if f < self.f0:
            return P1['stand_up'], G.T(self.start) @ R0, kw
        if f < self.f_land:
            u = (f - self.f0) / float(self.f_land - self.f0)
            pos = self.start * (1, 1, 1 - u) + self.away * u + (0, 0, 4 * self.up * u * (1 - u))
            # 在空中往后倒：绕骨盆中心转（不是绕脚跟），最后 30% 混到躺姿
            pv = (0.0, 0.0, 0.47)
            p = D.turn_about(P1['stiff'], -90.0 * _sm(u), pv)
            p = D.shift(p, (0.0, 0.0, -0.47 * _sm(u) + D.ZP * _sm(u)))
            w = _sm((u - 0.6) / 0.4)
            if w > 0:
                p = mix(p, POSES2['log'], w)
            kw['blink'] = 1.0 if u > 0.3 else 0.0
            return p, G.T(pos) @ R0, kw
        if f < self.f_rest:
            u = (f - self.f_land) / float(self.rf)
            e = float(G.ease_out(u, 1.8))
            ang = self.roll_to * e
            dist = np.radians(ang) * self.r_eff
            pos = self.lie0 + R0[:3, 1] * (self.roll_dir * dist)
            deg = -self.roll_dir * ang
            kw.update(blink=1.0, cape='sim')
            return POSES2['log'], rolled(POSES2['log'], deg, G.T(pos) @ R0), kw
        kw.update(blink=1.0, cape='sim')
        return POSES2['log'], rolled(POSES2['log'], -self.roll_dir * self.roll_to, G.T(self.rest_pos) @ R0), kw


# ================================================================ 披风：强行摆形状（罩脸 / 竖成旗）
_HEAD_C = np.array([0.0, 0.0, 0.27])      # 罩脸壳的中心（头坐标）
_WRAP_R = (0.36, 0.44, 0.44)              # 壳的半径：前后、左右、上下
_WRAP_PHI = (235.0, -40.0)                # 每一列布从后颈下面（235°）绕过头顶到下巴前面（−40°）


def _wrap_local(t=0.0):
    """罩脸形状（头坐标，(NV, NU, 3)，第 0 行不用：第 0 行永远是领口钉点）。每一列布在自己那个横截面（y 固定）里，
    沿一个椭圆从后颈往上、绕过头顶（柿子那里多鼓起一块盖住）、从前面盖下来到下巴；两边的列落在脸颊外侧，像兜帽的边。"""
    NU, NV = H.NU, H.NV
    u = np.linspace(0, 1, NU)
    y = 0.37 * np.cos(np.pi * u)
    s = np.sqrt(np.clip(1 - (y / _WRAP_R[1]) ** 2, 0.25, 1.0))
    out = np.zeros((NV, NU, 3))
    for i, v in enumerate(np.linspace(0, 1, NV)):
        if i == 0:
            continue
        w = (i - 1) / float(NV - 2)
        phi = np.radians(_WRAP_PHI[0] + (_WRAP_PHI[1] - _WRAP_PHI[0]) * w)
        bump = 0.09 * np.exp(-(y / 0.17) ** 2) * max(np.sin(phi), 0.0) ** 3
        a = _WRAP_R[0] * s
        b = (_WRAP_R[2] + bump) * s
        x = _HEAD_C[0] + a * np.cos(phi)
        z = _HEAD_C[2] + b * np.sin(phi)
        n = G.norm(np.stack([np.cos(phi) / np.maximum(a, 1e-3) * np.ones_like(y), np.zeros_like(y),
                             np.sin(phi) / np.maximum(b, 1e-3)], 1))
        fold = 0.022 * np.sin(2 * np.pi * 4.5 * u + 0.6) * v ** 0.8 + 0.018 * np.sin(2 * np.pi * (1.6 * t + 2.5 * u)) * v ** 2
        out[i] = np.stack([x, y, z], 1) + n * fold[:, None]
    return out


def _flag_local(t=0.0, height=0.85):
    """竖成旗（胸坐标，(NV, NU, 3)）：布从领口往上竖起来，一出领口就往后、往两边让开头，到头顶上方展开成一面旗，
    一道道浪从下往上走、左右晃。"""
    NU, NV = H.NU, H.NV
    col = H._collar_local()
    u = np.linspace(0, 1, NU)
    out = np.zeros((NV, NU, 3))
    for i, v in enumerate(np.linspace(0, 1, NV)):
        e = _sm(v * 5.0)
        x = col[:, 0] * (1 - e) + (-0.46) * e
        y = col[:, 1] * (1 + 1.25 * e)
        z = col[:, 2] + height * v
        wave = 0.07 * v ** 1.4 * np.sin(2 * np.pi * 2.3 * t - 5.0 * v + 2.2 * u)
        sway = 0.04 * v * np.sin(2 * np.pi * 0.9 * t + 1.0)
        out[i] = np.stack([x + wave, y + sway, z - 0.03 * np.abs(np.sin(np.pi * u)) * v], 1)
    return out


def cape_shape(kind, sol, t=0.0):
    """披风强行摆的形状（世界坐标，(NU*NV, 3)，第 0 行 = 领口钉点）。kind='wrap' 罩住脸，'flag' 竖在头顶像旗。"""
    Mc, Mh = sol['M']['chest'], sol['M']['head']
    if kind == 'wrap':
        X = G.xform(Mh, _wrap_local(t).reshape(-1, 3)).reshape(H.NV, H.NU, 3)
    elif kind == 'flag':
        X = G.xform(Mc, _flag_local(t).reshape(-1, 3)).reshape(H.NV, H.NU, 3)
    else:
        raise ValueError("cape_shape 只认 'wrap' / 'flag'")
    X[0] = G.xform(Mc, H._collar_local())
    return X.reshape(-1, 3)


# ================================================================ 水线圈
def _plane_ring(V, F, z0=0.0, lift=0.003):
    """网格（世界坐标）和水平面 z=z0 的交线 → 水平面上的凸包折线（闭合，(N,3)）；不相交返回 None。"""
    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64)
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    a, b = V[E[:, 0], 2] - z0, V[E[:, 1], 2] - z0
    m = (a * b) < 0
    if m.sum() < 3:
        return None
    t = a[m] / (a[m] - b[m])
    P = V[E[m, 0]] + (V[E[m, 1]] - V[E[m, 0]]) * t[:, None]
    xy = P[:, :2]
    try:
        from scipy.spatial import ConvexHull
        hv = ConvexHull(xy).vertices
    except Exception:
        return None
    ring = np.concatenate([xy[hv], np.full((len(hv), 1), z0 + lift)], 1)
    return ring


_HMESH = None


def _hero_meshes():
    global _HMESH
    if _HMESH is None:
        h = H.Hero.__new__(H.Hero)
        h.name, h.idm, h.shade, h.sk = 'w', H.IDS, False, SK
        h._build_parts()
        keep = {}
        for name, seg, m, i in h.rigid:
            k = name.split('.', 1)[1]
            keep.setdefault(seg, []).append(m)
        _HMESH = {seg: G.merge(*ms) if len(ms) > 1 else ms[0] for seg, ms in keep.items()}
    return _HMESH


_WATER_GROUPS = (('head',), ('chest', 'spine', 'pelvis', 'l_upper_arm', 'r_upper_arm'),
                 ('l_thigh', 'l_shin', 'l_foot'), ('r_thigh', 'r_shin', 'r_foot'))
_WATER_DEEP = 0.03        # 腿那两组：最低点在水下超过 3 厘米才算（站在水面上鞋底贴着水，不出圈）


def hero_water(sol, segs=('head', 'chest', 'spine', 'pelvis', 'l_upper_arm', 'r_upper_arm')):
    """柿子和水面相交的那一圈（只在身子穿过水面时才有，比如沉水、从水里蹿出来）：返回 [折线, ...]（世界坐标，可能为空）。
    头、躯干、左腿、右腿分开算各自的凸包（头那一圈最要紧）；腿只在真泡进水里（最低点在水下 3 厘米以下）时才算，
    站在水面上不出圈。segs 参数留着兼容，不起作用。"""
    M = sol['M']
    HM = _hero_meshes()
    rings = []
    for gi, grp in enumerate(_WATER_GROUPS):
        Vs, Fs, n = [], [], 0
        for seg in grp:
            if seg not in M or seg not in HM:
                continue
            m = HM[seg]
            V = G.xform(M[seg], np.asarray(m['v'], np.float64))
            if V[:, 2].min() > 0 or V[:, 2].max() < 0:
                continue
            if gi >= 2 and V[:, 2].min() > -_WATER_DEEP:
                continue
            Vs.append(V)
            Fs.append(np.asarray(m['f'], np.int64) + n)
            n += len(V)
        if Vs:
            r = _plane_ring(np.concatenate(Vs), np.concatenate(Fs))
            if r is not None:
                rings.append(r)
    return rings


WATERLINE_W = 6.0         # 水线圈线宽参数：实际画 WATERLINE_W × k + 0.6 像素（k = 画面高 / 1080），1080p 约 6.6 像素、半尺寸约 3.6 像素
RIPPLE_PERIOD = 18        # 涟漪多少帧扩一轮


def draw_waterline(cv, rings, f=0, width=WATERLINE_W, ripple=True, power=1.0, t=None, period=RIPPLE_PERIOD):
    """在 draw 里画白色水线圈（rings = info['water'] 存下来的那份），外面再画一圈往外扩、慢慢变淡的涟漪。
    线宽按 1080p 像素给（默认 6，12-02 从 2.4 加粗；实际画 width × k + 0.6，1080p 约 6.6 像素、半尺寸约 3.6 像素）；
    水线圈本身亮度拉满（纯白，复验实测朝镜头那半圈最亮处中位 255、全部 ≥ 220/255）。
    涟漪的相位：f 给全片帧号（min_plan.START[段] + 镜头文件的 OFF + 镜头内帧号），或者 t 给世界时间（秒，优先用 t）。
    同一段拆成几个镜头文件时，只要传的是全片帧号 / 世界时间，接缝处涟漪不跳；传镜头内帧号就会跳。"""
    if not rings:
        return
    k = cv.k
    ph0 = (float(t) * 24.0 if t is not None else float(f)) / float(period)
    for r in rings:
        r = np.asarray(r, np.float64)
        if len(r) < 3:
            continue
        pts = np.concatenate([r, r[:1]])
        cv.poly3d(pts, width * k + 0.6, layer='ink_white', power=power)
        if ripple:
            c = r.mean(0)
            for j, ph in enumerate((0.0, 0.5)):
                u = (ph0 + ph) % 1.0
                s = 1.12 + 0.6 * u
                q = c + (r - c) * np.array([s, s, 1.0])
                q = np.concatenate([q, q[:1]])
                cv.poly3d(q, (width * (0.75 - 0.35 * u)) * k + 0.5, layer='ink_white', power=power * (1 - u) ** 0.8)


# ================================================================ 柿子：DayHero2
class DayHero2(D.DayHero):
    """DayHero 再加：roll 侧翻、gaze 眼珠往一边看、lid 上眼皮、cape_shape 强行摆披风、info['water'] 水线圈。其余用法完全一样。"""

    def _face_local(self, brow, mouth, blink):
        e, br, m = H.FACE['eye'], H.FACE['brow'], H.FACE['mouth']
        gx, gz = getattr(self, '_gaze', (0.0, 0.0))
        lid = float(getattr(self, '_lid', 0.0))
        eh = e['h'] * (1 - 0.88 * blink)
        parts = []
        for sy in (1.0, -1.0):
            ol = H._outline('ell', e['w'] / 2, eh / 2)
            if lid > 0:
                top = eh / 2 * (1 - 1.6 * lid)
                ol = np.stack([ol[:, 0], np.minimum(ol[:, 1], top)], 1)
            parts.append(H._decal(ol, sy * e['y'] + 0.034 * gx, e['z'] + 0.02 * gz, 0.0, 0.0025))
        b2 = getattr(self, '_brow2', None)
        for i, sy in enumerate((1.0, -1.0)):
            b = brow if b2 is None else b2[i]
            parts.append(H._decal(H._outline('sq', br['len'] / 2, br['th'] / 2), sy * br['y'],
                                  br['z'] - br['drop'] * b, sy * (5.0 + 13.0 * b), 0.003))
        w = m['w'] + (m['w_open'] - m['w']) * mouth
        h = m['h'] + (m['h_open'] - m['h']) * mouth
        z = m['z'] + (m['z_open'] - m['z']) * mouth
        parts.append(H._decal(H._outline('mouth', w / 2, h / 2), 0.0, z, 0.0, 0.0032))
        return np.concatenate(parts)

    def _eye_glow_local(self, blink, k=0.64):
        e = H.FACE['eye']
        gx, gz = getattr(self, '_gaze', (0.0, 0.0))
        eh = e['h'] * (1 - 0.88 * blink)
        return np.concatenate([H._decal(H._outline('ell', e['w'] / 2 * k, eh / 2 * k), sy * e['y'] + 0.034 * gx,
                                        e['z'] + 0.02 * gz, 0.0, 0.0058) for sy in (1.0, -1.0)])

    CAPE_GROUND = 0.01        # 披风布料默认的「地面」（hero.py 的 sim.Cloth ground）：布不会低于水面 1 厘米

    def place(self, pk, f, pose, rt=None, brow=0.0, cape='sim', roll=0.0, roll_on='water', gaze=(0.0, 0.0), lid=0.0,
              cape_shape=None, cape_k=0.0, cape_t=None, water=True, cape_sink=False, **kw):
        """同 DayHero.place，多：roll 侧翻（度）、roll_on='water' 打滚（整个人不扎水）/ 'pillow' 侧躺在枕头上（只管身子贴水）、
        gaze=(横, 竖) 眼珠、lid 上眼皮、cape_shape / cape_k / cape_t 强行摆披风、water=False 不算水线圈。
        cape_t：披风强行摆形状时布纹飘动的时间，给世界时间（秒，= 全片帧号 / 24）；不给 = f / 24（镜头内帧号，拆镜头时接缝会跳）。
        cape_sink=True（12-02 加）：沉水 / 从水里蹿出来时给。布料不再被托在水面上，跟着身子一起往下、被水面一截截吞掉
          （水面不透明，水下那截看不见）；之后换回 False 时，泡在水下的布不会一帧弹回水面，而是跟着身子慢慢出水。"""
        X = getattr(self, '_X', None)
        if cape_sink:
            self.cloth.ground = None
        else:
            low = float(np.asarray(X, np.float64)[H.NU:, 2].min()) if X is not None else self.CAPE_GROUND
            self.cloth.ground = min(self.CAPE_GROUND, low)
        if roll:
            rt = rolled(pose, roll, rt, roll_on)
        g = (0.0, 0.0) if gaze is None else gaze
        self._gaze = (float(g[0]), float(g[1])) if np.ndim(g) else (float(g), 0.0)
        self._lid = float(np.clip(lid, 0.0, 0.6))
        info = super().place(pk, f, pose, rt, brow=brow, cape=cape, **kw)
        k = float(np.clip(cape_k, 0.0, 1.0))
        if cape_shape and k > 0 and cape != 'hide':
            t = f / 24.0 if cape_t is None else float(cape_t)
            sol = dict(M=info['M'], J=info['J'])
            Xt = cape_shape_fn(cape_shape, sol, t)
            X = np.asarray(self._X, np.float64) * (1 - k) + Xt * k
            self._X = X
            self.cloth.reset(pos=X)
            pk.dyn(f, self.n('cape'), self.cloth.render(H.SUB, X))
            info['cape'] = X.copy()
        info['water'] = hero_water(info) if water else []
        info['roll_rt'] = H.Hero._root(rt)
        return info

    @staticmethod
    def anchors(info):
        a = H.Hero.anchors(info)
        a['water'] = [np.round(np.asarray(r, np.float64), 4).tolist() for r in info.get('water', [])]
        return a


cape_shape_fn = cape_shape


# ================================================================ 小机器人：DayBot2
BOARD = dict(w=1.10, h=0.62, x=0.40, z=0.30, t=0.035)   # 大板子（单位身高）：宽、高、板心离身子多前、板心多高、厚
_SUB = ('snorkel', 'hold_breath', 'dive', 'breach')
_SEAT = ('massage', 'press')
PRESS_FWD = 0.49          # 'press' 趴下时肚子中心在脚前面多远（单位身高，实测）
PRESS_HOP = 0.02          # 'press' 时 buzz=1 整只跟着往上颠多高（米，12 次/秒）
_EYE_DEF = dict(massage='caret', drift='line', yawn='line', snorkel='line', topple='line', dive='line')
_NEW = ('drift', 'massage', 'yawn', 'peek', 'board', 'snorkel', 'hold_breath', 'dive', 'breach', 'topple', 'press',
        'pounce_air')
_EXTRA = dict(mouth=0.0, bulge=0.0)


CARET_LIFT = 0.014        # ^ ^ 眼离屏幕面抬多高（单位身高）。12-02：原来贴着屏幕，屏幕中间鼓起来把靠里那一笔吃掉半截，斜看像「^ 7」


def _caret_mesh():
    """^ 尖角眼：两笔直线在上面碰成一个尖（比 happy 的圆弧更像眯着眼享受）。"""
    pts = np.array([(-0.050, -0.024, 0.0), (-0.024, 0.004, 0.0), (0.0, 0.030, 0.0), (0.024, 0.004, 0.0), (0.050, -0.024, 0.0)])
    return G.tube(pts, 0.0145, seg=8)


def _ring_mesh():
    th = np.linspace(0, 2 * np.pi, 25)
    pts = np.stack([np.cos(th), np.sin(th) * 1.2, np.zeros_like(th)], 1) * 0.05
    return G.tube(pts, 0.013, seg=8)


_MOUTH_F = None


def _mouth_frame():
    global _MOUTH_F
    if _MOUTH_F is None:
        p, n = _m._egg_surface(0.0, 0.515, _m.SCREEN_LIP + 0.004)
        up = G.norm(np.array([0, 0, 1.0]) - n * n[2])
        hz = np.cross(up, n)
        _MOUTH_F = _m._M(np.stack([hz, up, n], axis=1), p)
    return _MOUTH_F


class DayBot2(D.DayBot):
    """DayBot 加新动作（见文件头）和新眼型 'caret'、鼓眼 bulge、o 形嘴 mouth、天线打转 ant_spin、沉水 sink。
    用 class 替换（kit.b[k].__class__ = DayBot2）也行：新零件第一次用到时才登记进场景包。"""

    def add_to(self, pk):
        super().add_to(pk)
        self._ensure2(pk)
        return self

    def _ensure2(self, pk):
        k = self.key
        if pk.has(k + '.caret_l'):
            return
        cm, rm = _caret_mesh(), _ring_mesh()
        for s in 'lr':
            pk.add(k + '.caret_' + s, cm, id=_m.ID_GLOW, glow=True, mesh_key='mob.bot2.caret')
        pk.add(k + '.mouth', rm, id=_m.ID_GLOW, glow=True, mesh_key='mob.bot2.mouth')

    # ---- 一个动作在时间 t 的姿势（单位身高、度、秒）
    def pose(self, action, t, **o):
        t = float(t)
        p = None
        if action == 'drift':
            p = _m._rest()
            w = 2 * np.pi * t / 1.7 + self._seed
            p.update(lift=o.get('hover', 0.17) + 0.03 * np.sin(w), plant=0.0, lean=7.0 + 3.0 * np.sin(0.5 * w),
                     roll=6.0 * np.sin(0.5 * w + 1.0), line=1.0, glow=_m.EYE_GLOW * 0.5, ball=_m.BALL_GLOW * 0.6,
                     ant=-28.0 + 8.0 * np.sin(w), sq=1.0 + 0.02 * np.sin(w))
            p['fb_l'] = np.array([0.03, 0.11, 0.03 - 0.025 * np.sin(w)])
            p['fb_r'] = np.array([0.03, -0.11, 0.03 - 0.025 * np.sin(w + 1.3)])
            p['h_l'] = np.array([0.40, 0.20, 0.50 + 0.02 * np.sin(w + 1)])
            p['h_r'] = np.array([0.40, -0.20, 0.50 + 0.02 * np.sin(w + 2)])
        elif action == 'massage':
            p = super().pose('sit', 30.0 + t)
            hz = o.get('hz', 8.0)
            ph = 2 * np.pi * hz * t + self._seed
            j = max(0.0, np.sin(ph))
            p.update(lift=p['lift'] + 0.035 * j, sq=p['sq'] * (1 - 0.05 * np.cos(2 * ph)), roll=4.0 * np.sin(0.5 * ph),
                     lean=-20.0 + 3.0 * np.sin(ph), ant=-10.0 + 25.0 * np.sin(ph + 1.0), blink=0.0,
                     glow=_m.EYE_GLOW * 1.15)
            p['h_l'] = np.array([-0.06, 0.40, 0.20 + 0.03 * j])
            p['h_r'] = _m._mirror(p['h_l'])
            p['fb_l'] = np.array([0.34, 0.13, 0.02 * j])
            p['fb_r'] = _m._mirror(p['fb_l'])
        elif action == 'yawn':
            p = _m._rest()
            dur = o.get('dur', 1.2)
            u = t / max(dur, 0.2)
            if u < 0.4:
                e = _sm(u / 0.4)
            elif u < 0.72:
                e = 1.0
            else:
                e = 1.0 - _sm((u - 0.72) / 0.28)
            tr = 0.01 * np.sin(2 * np.pi * 11 * t) * (1.0 if 0.4 <= u < 0.72 else 0.0)
            p.update(sq=1.0 + 0.14 * e + tr, lean=-14.0 * e, ant=-20.0 * e, line=1.0 if e > 0.15 else 0.0)
            up = np.array([-0.06, 0.48, 0.80])
            p['h_l'] = _m.HAND_REST * (1 - e) + up * e
            p['h_r'] = _m._mirror(p['h_l'])
            p['mouth'] = float(e)
        elif action == 'peek':
            p = _m._rest()
            side = float(o.get('side', 1.0))
            out = float(np.clip(o.get('out', 1.0), 0.0, 1.0))
            wv = np.sin(2 * np.pi * o.get('wave_hz', 2.6) * t)
            b = np.sin(2 * np.pi * t / 1.4 + self._seed)
            p.update(roll=-side * 24.0 * out, lean=8.0 * out, sq=1.0 + 0.02 * b, glow=_m.EYE_GLOW * 1.2, blink=1.0)
            hw = np.array([0.10, side * (0.44 + 0.07 * wv), 0.98 + 0.03 * abs(wv)])
            hr = _m.HAND_REST * np.array([1.0, -side, 1.0])
            if side > 0:
                p['h_l'], p['h_r'] = _m.HAND_REST * (1 - out) + hw * out, hr
            else:
                p['h_r'], p['h_l'] = _m._mirror(_m.HAND_REST) * (1 - out) + hw * out, _m.HAND_REST.copy()
        elif action == 'board':
            if o.get('run', 0):
                p = super().pose('run', t, cadence=o.get('cadence', 4.2), stride=0.11)
                p['lean'] = 6.0 + 2.0 * np.sin(2 * np.pi * 4.2 * t)
            else:
                p = super().pose('idle', t)
            hl = np.array([BOARD['x'], BOARD['w'] / 2 + 0.01, BOARD['z'] + 0.02])
            p['h_l'] = hl
            p['h_r'] = _m._mirror(hl)
            mk = o.get('mark')
            if mk is not None:
                mk = float(np.clip(mk, 0.0, 1.0))
                a = np.array([BOARD['x'] + BOARD['t'] / 2 + 0.05, -0.10, BOARD['z'] + 0.14])
                b = np.array([BOARD['x'] + BOARD['t'] / 2 + 0.03, -0.02, BOARD['z'] - 0.02])
                if mk < 0.3:
                    q = p['h_r'] + (a - p['h_r']) * _sm(mk / 0.3)
                elif mk < 0.7:
                    q = a + (b - a) * _sm((mk - 0.3) / 0.4)
                else:
                    q = b + (_m._mirror(hl) - b) * _sm((mk - 0.7) / 0.3)
                p['h_r'] = q
                p['pen'] = float(0.3 <= mk < 0.7)
        elif action == 'snorkel':
            p = _m._rest()
            w = 2 * np.pi * t / 1.3 + self._seed
            p.update(line=1.0, ant=10.0 * np.sin(w), sq=1.0 + 0.01 * np.sin(w), glow=_m.EYE_GLOW * 0.6)
            p['h_l'] = np.array([0.05, 0.36, 0.40])
            p['h_r'] = _m._mirror(p['h_l'])
        elif action == 'hold_breath':
            p = _m._rest()
            b = float(np.clip(o.get('bulge', 1.0), 0.0, 1.0))
            sh = np.sin(2 * np.pi * 9.0 * t)
            p.update(sq=1.0 - 0.13 * b + 0.015 * sh, roll=2.5 * b * np.sin(2 * np.pi * 7.0 * t), side=0.006 * b * sh,
                     ant=25.0 * b, glow=_m.EYE_GLOW * (1 + 0.4 * b))
            p['h_l'] = np.array([0.24, 0.30, 0.52])
            p['h_r'] = _m._mirror(p['h_l'])
            p['bulge'] = b
        elif action == 'dive':
            p = _m._rest()
            dur = o.get('dur', 0.5)
            u = float(np.clip(t / max(dur, 0.1), 0.0, 1.0))
            hop = 0.45 * np.sin(np.pi * min(u / 0.55, 1.0)) if u < 0.55 else 0.0
            spin = -190.0 * float(G.smooth(min(u / 0.6, 1.0)))
            down = -1.8 * float(G.ease_in(np.clip((u - 0.45) / 0.55, 0, 1), 1.6))
            p.update(lift=hop + down, spin=spin, plant=0.0, sq=1.08, line=1.0, ant=-40.0)
            p['h_l'] = np.array([0.06, 0.16, 1.02])
            p['h_r'] = _m._mirror(p['h_l'])
            p['fb_l'] = np.array([-0.04, 0.08, 0.02])
            p['fb_r'] = _m._mirror(p['fb_l'])
        elif action == 'breach':
            p = _m._rest()
            dur = o.get('dur', 0.6)
            dep = float(o.get('depth', 1.0)) / self.k
            u = float(np.clip(t / max(dur, 0.1), 0.0, 1.0))
            if u < 0.2:
                e = float(G.ease_out(u / 0.2, 2.0))
                p.update(lift=-dep * (1 - e) + 0.25 * e, sq=1.0 + 0.25 * e, plant=0.0, glow=_m.EYE_GLOW * 1.3, ant=-35.0)
                p['h_l'] = np.array([0.05, 0.30, 0.95])
            elif u < 0.78:
                w = (u - 0.2) / 0.58
                p.update(lift=0.25 + 0.55 * 4 * w * (1 - w) * (1 - 0.45 * w), sq=1.25 - 0.27 * w, plant=0.0,
                         glow=_m.EYE_GLOW * 1.3, ant=-35.0 + 50.0 * w, happy=1.0)
                p['h_l'] = np.array([0.05, 0.30, 0.95]) * (1 - w) + np.array([0.04, 0.42, 0.62]) * w
            else:
                w = (u - 0.78) / 0.22
                p.update(sq=1.0 - 0.3 * np.exp(-6 * w) * np.cos(2 * np.pi * 1.6 * w), lift=0.0, happy=1.0,
                         ant=15.0 * np.exp(-4 * w))
                p['h_l'] = np.array([0.04, 0.42, 0.62]) * (1 - w) + _m.HAND_REST * w
            p['h_r'] = _m._mirror(p['h_l'])
            p['fb_l'] = np.array([0.0, 0.11, 0.0])
            p['fb_r'] = _m._mirror(p['fb_l'])
        elif action == 'topple':
            dur = o.get('dur', 0.125)
            if t < dur:
                w = float(G.ease_in(t / dur, 2.0))
                a = super().pose('idle', o.get('t_idle', 0.0))
                b = super().pose('down', 0.0)
                p = _m._blend([(a, 1 - w), (b, w)])
            else:
                tl = t - dur
                p = super().pose('down', tl)
                p['sq'] = p['sq'] - 0.12 * np.exp(-14.0 * tl) * np.cos(2 * np.pi * 4.0 * tl)
            p['line'] = 1.0
        elif action == 'press':
            p = super().pose('prone', t, kick=o.get('kick', 3.2))
            bz = float(o.get('buzz', 0.0))
            sh = np.sin(2 * np.pi * 12.0 * t)
            p.update(line=0.0, glow=_m.EYE_GLOW * 1.2, lift=p['lift'] + 0.03 * bz * max(sh, 0.0), side=0.012 * bz * sh,
                     roll=3.0 * bz * np.sin(2 * np.pi * 6.0 * t))
            p['h_l'] = np.array([0.28, 0.24, 0.70])     # 两手和肚子一起贴在顶面上（实测都在 2 毫米内）
            p['h_r'] = _m._mirror(p['h_l'])
        elif action == 'pounce_air':
            p = _m._rest()
            u = float(np.clip(o.get('u', 0.5), 0, 1))
            p.update(lean=20.0 + 50.0 * u, plant=0.0, sq=1.0 + 0.15 * np.sin(np.pi * u), glow=_m.EYE_GLOW * 1.3,
                     ant=40.0 * u)
            p['h_l'] = np.array([0.32, 0.30, 0.70])
            p['h_r'] = _m._mirror(p['h_l'])
            p['fb_l'] = np.array([-0.12, 0.11, 0.10])
            p['fb_r'] = _m._mirror(p['fb_l'])
        if p is None:
            p = super().pose(action, t, **o)
        for kk, vv in _EXTRA.items():
            p.setdefault(kk, vv)
        p.setdefault('pen', 0.0)
        return p

    def sink_depth(self, keep='antenna', above=0.03, sq=1.0, lift=0.0):
        """沉多深（米）：'antenna' 蛋身顶在水下 3 厘米、只剩天线；'eyes' 眼睛中心刚好露出水面 above 米（sq 身子压扁多少，
        lift 姿势里离地多高，都按动作自己的姿势算）。"""
        if keep == 'eyes':
            return float((_m.EGG_ZB + (_m.EYE_Z - _m.EGG_ZB) * sq + lift) * self.k - above)
        return float(_m.EGG_ZT * self.k + above)

    def place(self, pk, f, pos=(0, 0, 0), yaw=0.0, action='idle', t=0.0, frozen=False, **opt):
        self._ensure2(pk)
        opt = dict(opt)
        pos = np.array(pos, np.float64)
        main = action if isinstance(action, str) else max(action, key=lambda a: a[2])[0]
        acts = [action] if isinstance(action, str) else [a[0] for a in action]
        # 扑上去：沿抛物线扑到 to，落上去以后接 press
        if main == 'pounce':
            to = _v(opt.pop('to')).copy()
            to[:2] -= PRESS_FWD * self.k * np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw))])
            dur = float(opt.pop('dur', 0.45))
            hgt = float(opt.pop('height', 0.35))
            u = float(t) / max(dur, 0.05)
            if u < 1.0:
                xy = pos[:2] + (to[:2] - pos[:2]) * u
                z = pos[2] + (to[2] - pos[2]) * u + 4 * hgt * u * (1 - u)
                pos = np.array([xy[0], xy[1], z])
                action, main, acts = 'pounce_air', 'pounce_air', ['pounce_air']
                opt['u'] = u
                opt.setdefault('ground', min(pos[2], to[2]) - 0.5)
            else:
                pos = to.copy()
                t = float(t) - dur
                action, main, acts = 'press', 'press', ['press']
                opt['ground'] = float(to[2])
        elif main == 'press':                 # pos 给的是被按住那个东西的中心：往回挪，让肚子落在它正上方
            pos[:2] -= PRESS_FWD * self.k * np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw))])
        # 沉水：把地面放低，整只往下挪
        sink = opt.pop('sink', None)
        if sink is not None:
            if isinstance(sink, str):
                p0 = self.pose(main, float(t) if isinstance(action, str) else 0.0, **{kk: vv for kk, vv in opt.items() if kk != 'ground'})
                dz = self.sink_depth(sink, sq=float(p0['sq']), lift=float(p0['lift']))
            else:
                dz = float(sink)
            pos[2] -= dz
            opt['ground'] = min(float(opt.get('ground', 0.0)), pos[2] - 2.0)
        elif any(a in _SUB for a in acts):
            opt['ground'] = min(float(opt.get('ground', 0.0)), pos[2] - 3.0)
        if main == 'press' and float(opt.get('buzz', 0.0)) > 0:      # 12-02：被按住的东西在震，整只跟着上下颠（之前被防穿地吃掉）
            opt['ground'] = float(opt.get('ground', 0.0)) + PRESS_HOP * float(opt['buzz']) * max(
                float(np.sin(2 * np.pi * 12.0 * float(t))), 0.0)
        if any(a in _SEAT for a in acts):
            g = float(opt.get('ground', 0.0))
            if pos[2] < g:
                pos[2] = g
        eye = opt.get('eye') or _EYE_DEF.get(main)
        bulge = opt.pop('bulge', None)
        mouth = opt.pop('mouth', None)
        spin = float(opt.pop('ant_spin', 0.0))
        o2 = dict(opt)
        if eye == 'caret':
            o2['eye'] = 'line'
        elif eye is not None:
            o2['eye'] = eye
        info = super().place(pk, f, pos=pos, yaw=yaw, action=action, t=t, frozen=frozen, **o2)
        # 姿势里的新键（嘴、鼓眼、笔）重新混一遍
        oo = dict(opt)
        oo['_z0'] = float(pos[2]) - float(opt.get('ground', 0.0))
        items = [(action, t, 1.0)] if isinstance(action, str) else [tuple(a) for a in action]
        ps = [(self.pose(a, tt, **oo), w) for a, tt, w in items]
        ws = np.array([max(float(w), 0.0) for _, w in ps])
        ws = ws / max(ws.sum(), 1e-9)
        ex = {kk: float(sum(p[kk] * w for (p, _), w in zip(ps, ws))) for kk in ('mouth', 'bulge', 'pen', 'ant')}
        if bulge is None:
            bulge = ex['bulge']
        if mouth is None:
            mouth = ex['mouth']
        B = info['M']
        k = self.key
        gl = float(self._eye_last[2]) if self._eye_last else _m.EYE_GLOW
        for s in 'lr':
            E = B @ _m._EYE_F[s]
            if eye == 'caret':
                pk.hide(f, k + '.eye_' + s)
                pk.hide(f, k + '.joy_' + s)
                pk.xf(f, k + '.caret_' + s, E @ G.T((0, 0, CARET_LIFT)) @ G.S(1.05))   # 抬出屏幕面：屏幕中间鼓，贴着会被吃掉半截
                pk.glow(f, k + '.caret_' + s, _m.ACCENT, gl)
            elif bulge > 0.01 and (eye in (None, 'dot')):
                sc = 1.0 + 0.8 * bulge
                shp = np.array([0.044, 0.066, 0.020]) * np.array([sc, sc, 1.0 + 1.5 * bulge])
                pk.xf(f, k + '.eye_' + s, E @ G.T((0, 0, 0.012 * bulge)) @ G.S(shp))
                pk.glow(f, k + '.eye_' + s, _m.ACCENT, gl * (1 + 0.3 * bulge))
        if mouth > 0.02:
            pk.xf(f, k + '.mouth', B @ _mouth_frame() @ G.S((0.4 + 0.8 * mouth, 0.3 + 1.0 * mouth, 1.0)))
            pk.glow(f, k + '.mouth', _m.ACCENT, gl * 0.9)
        # 天线打转
        if spin:
            base = G.xform(B, _m.ANT_BASE)
            rest = G.norm(B[:3, :3] @ (G.R('Y', -ex['ant'])[:3, :3] @ _m.ANT_DIR))
            perp = G.norm(np.cross(rest, B[:3, 0]) if np.linalg.norm(np.cross(rest, B[:3, 0])) > 1e-3 else np.cross(rest, (0, 0, 1.0)))
            perp2 = np.cross(rest, perp)
            a = 2 * np.pi * spin * float(t)
            cone = np.radians(38.0)
            tdir = G.norm(rest * np.cos(cone) + (perp * np.cos(a) + perp2 * np.sin(a)) * np.sin(cone))
            Lk = _m.ANT_LEN * self.k
            ball = base + tdir * Lk
            stalk = _m._bezier([base, base + rest * Lk * 0.55, ball - tdir * _m.BALL_R * self.k * 0.5], 6)
            pk.dyn(f, k + '.stalk', _m._tube_v(stalk, 0.016 * self.k, 0.011 * self.k, 8))
            pk.xf(f, k + '.ball', _m._M(None, ball) @ G.S(self.k))
            info['antenna'] = ball
        # 大板子：位置跟着身子（两手中间），朝向只取身子的转动，不带身子的压扁拉长（12-02：之前板子会跟着机身伸缩 ±8%）
        if main == 'board':
            sq = float(sum(p['sq'] * w for (p, _), w in zip(ps, ws)))
            sqf = float(sum(p.get('sqf', 1.0) * w for (p, _), w in zip(ps, ws)))
            a_ = 1 / np.sqrt(max(sq, 0.2))
            b_ = 1 / np.sqrt(max(sqf, 0.2))
            c_ = np.array([0.0, 0.0, _m.CENTER])
            SQ = (G.T((0, 0, _m.EGG_ZB)) @ G.S((a_, a_, sq)) @ G.T((0, 0, -_m.EGG_ZB)) @
                  G.T(c_) @ G.S((sqf, b_, b_)) @ G.T(-c_))
            Rb = (B @ np.linalg.inv(SQ))[:3, :3]
            Rb = Rb / np.cbrt(max(abs(np.linalg.det(Rb)), 1e-12))
            U, _, Vt = np.linalg.svd(Rb)
            Mb = np.eye(4)
            Mb[:3, :3] = U @ Vt
            Mb[:3, 3] = G.xform(B, (BOARD['x'], 0.0, BOARD['z']))
            info['board'] = Mb
            info['board_size'] = (BOARD['w'] * self.k, BOARD['h'] * self.k, BOARD['t'] * self.k)
            info['pen'] = info['hand_r'] if ex['pen'] > 0.5 else None
        info['water'] = self.water(B, info)
        return info

    def water(self, B, info=None):
        """机器人和水面相交的那一圈（世界坐标折线的列表）：蛋身穿过水面 → 身子那一圈；
        手、脚、腿、胳膊、天线（杆和球）穿过水面 → 各自一小圈（12-02 加：一头扎进水里时，从手和天线刚碰水到脚没进水，每一帧都有圈）。
        刚好踩在 / 坐在水面上（最低点离水不到 1 厘米）不出圈。"""
        eps = 0.01
        k = self.k
        rings = []
        V = G.xform(B, np.asarray(_m._bot_meshes()['body']['v'], np.float64))
        if V[:, 2].min() < -eps and V[:, 2].max() > eps:
            r = _plane_ring(V, _m._bot_meshes()['body']['f'])
            if r is not None:
                rings.append(r)
        if info is None:
            return rings
        th = np.linspace(0, 2 * np.pi, 16, endpoint=False)

        def circ(c, r):
            r = max(float(r), 0.03 * k)
            rings.append(np.stack([c[0] + r * np.cos(th), c[1] + r * np.sin(th), np.full(len(th), 0.003)], 1))

        def ball(c, r, ring=None, tail=0.0):
            # r = 上下半高；ring = 圈的半径（不给 = 按球截面算）；tail = 顶刚没进水 tail 米以内还留一个小圈（溅起来那一下）
            c = np.asarray(c, np.float64)
            if c[2] - r < -eps and c[2] + r > eps - tail:
                if ring is None:
                    circ(c, np.sqrt(max(r * r - c[2] * c[2], 0.0)) + 0.01 * k)
                else:
                    circ(c, ring * np.sqrt(max(1.0 - (c[2] / r) ** 2, 0.25)) + 0.01 * k)

        def rod(a, b, r):
            a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
            if (a[2] < -eps and b[2] > eps) or (b[2] < -eps and a[2] > eps):
                u = -a[2] / (b[2] - a[2])
                c = a + (b - a) * u
                dz = abs(G.norm(b - a)[2])
                circ(c, r / max(dz, 0.5) + 0.01 * k)

        for s, sg in (('l', 1.0), ('r', -1.0)):
            mir = np.array([1.0, sg, 1.0])
            hand = np.asarray(info['hand_' + s], np.float64)
            ball(hand, _m.HAND_R * k)
            rod(G.xform(B, _m.SHOULDER * mir), hand, _m.ARM_R[0] * k)
            sole = np.asarray(info['foot_' + s], np.float64)
            hip = G.xform(B, _m.HIP * mir)
            ank = sole + G.norm(hip - sole) * (_m.ANKLE * k)       # 鞋是扁球：上下半高 ANKLE、前后半长约 0.088（单位身高）
            ball(ank, _m.ANKLE * k, ring=0.088 * k, tail=0.04 * k)
            rod(hip, ank, _m.LEG_R[0] * k)
        base = G.xform(B, _m.ANT_BASE)
        tipb = np.asarray(info['antenna'], np.float64)
        rod(base, tipb, 0.03 * k)
        ball(tipb, _m.BALL_R * k)
        return rings


def board_corners(info):
    """'board' 动作时大板子正面四个角（世界坐标，从正面看左上、右上、右下、左下），给 day_ui.decal 贴字用。
    板子局部 +X 是板面朝外、+Y 是机器人自己的左手：站在板子正面看，机器人的左手在你的右边，所以「左上」是局部 −Y。
    12-02 第二轮：原来给的顺序是右上、左上、左下、右下（左右反了），decal 会把它当成背面整张不画，关掉剔除字又是镜像。"""
    M = np.asarray(info['board'], np.float64)
    w, h, th = info['board_size']
    x = th / 2 + 0.002
    return np.array([G.xform(M, (x, sy * w / 2, sz * h / 2)) for sy, sz in ((-1, 1), (1, 1), (1, -1), (-1, -1))])


def pen_on_board(info, lift=0.002):
    """info['pen'] 是右手球心（离板面小号 1.7–3.0 厘米、大号 2.7–4.6 厘米），这里把它投到板子正面上（再往外抬 lift 米），
    界面那一路画笔画用这个点。没在写（info['pen'] 是 None）或没拿板子时返回 None。"""
    if info.get('pen') is None or info.get('board') is None:
        return None
    M = np.asarray(info['board'], np.float64)
    q = np.linalg.inv(M) @ np.append(np.asarray(info['pen'], np.float64), 1.0)
    q[0] = info['board_size'][2] / 2 + lift
    return (M @ q)[:3]


# ================================================================ 自查（不出图）
def _hand_err(p):
    J = SK.solve(p, np.eye(4))['J']
    out = {}
    w = p.get('weapon') or {}
    skip = ('l' if w.get('hand', 'r') == 'r' else 'r') if w.get('two') is not None else ''
    for s in 'lr':
        if s != skip:
            out[s + '手'] = float(np.linalg.norm(J[s + '_wrist'] - _v(p[s + '_hand']['at'])))
        out[s + '脚'] = float(np.linalg.norm(J[s + '_ankle'] - _v(p[s + '_foot']['at'])))
    if p.get('weapon') and p['weapon'].get('two') is not None:
        w = p['weapon']
        other = 'l' if w.get('hand', 'r') == 'r' else 'r'
        out['副手离杖'] = float(np.linalg.norm(J[other + '_wrist'] - (J['weapon_base'] + G.norm(J['weapon_tip'] - J['weapon_base']) * w['two'])))
    return out


def _fmt_low(low, n=5):
    return ' '.join('%s%+.3f' % (k, z) for k, z in sorted(low.items(), key=lambda x: x[1])[:n])


def _hand_in_head(p, rt=None):
    """手（拳头中心）进没进头 + 头发那个椭球：<1 = 进去了。"""
    sol = _solve(p, rt)
    Mh = sol['M']['head']
    inv = np.linalg.inv(Mh)
    out = 9.0
    for s in 'lr':
        q = G.xform(inv, sol['J'][s + '_wrist']) - (0.02, 0, 0.26)
        out = min(out, float(((q / (0.29, 0.33, 0.33)) ** 2).sum()))
    return out


def report(quiet=False):
    """打印：新姿势的手脚误差、零件最低点、杖离头、手进头；侧翻、抡砸、反手敲、片尾举杖、Strike 的 ◆ 落点误差；
    披风罩脸离头多远；机器人各新动作的最低点、手进没进身子。返回有问题的项。"""
    bad = []
    pr = (lambda *a: None) if quiet else print
    pr('━━ 柿子新姿势（手脚差 > 6 毫米才列出来；杖离头 < 1 = 穿头；手进头 < 1 = 手扎进头里）')
    for k, p in POSES2.items():
        err = _hand_err(p)
        bad_e = ' '.join('%s差%.3f' % (n, e) for n, e in err.items() if e > 0.006)
        rt = None
        if k == 'side_hug':
            rt = rolled(p, SIDE_ROLL, None, 'pillow')
        low = parts_low(p, rt)
        c = _head_clear(p) if p.get('weapon') else 9
        hh = _hand_in_head(p, rt)
        pr('%-13s %s  杖离头%.2f%s  手进头%.2f%s' % (k, bad_e or '都够到', c, '' if c > 1 else ' 穿头!', hh, '' if hh > 1 else ' 进头!'))
        pr('              最低点 ' + _fmt_low(low, 6))
        if c <= 1:
            bad.append((k, '杖穿头', c))
        if hh <= 1:
            bad.append((k, '手进头', hh))
    pr('枕头（数据来自 %s）：摆在 %s、转 %.0f 度、%.2f×%.2f×%.2f 米、窝深 %.2f、窝在 %s；lie_p 腰胸各抬 %.2f 度，'
       '头离枕头 %.3f 米（负 = 扎进去）；头比平躺抬高 %.3f 米（道具那一路给的数 %.3f）' % (
        PILLOW_SRC, PILLOW_POS, PILLOW_YAW, PILLOW_SIZE[0], PILLOW_SIZE[1], PILLOW_SIZE[2], PILLOW_DENT[0], PILLOW_DENT_AT,
        LIE_BEND, pillow_gap(POSES2['lie_p']), float(_head_c(POSES2['lie_p'])[2] - _head_c(_lie_p_body(0.0))[2]),
        PILLOW_HEAD_LIFT))
    for nm in ('smash2_raise', 'smash2_swing', 'smash2_hit'):
        pr('  %s 头离枕头 %.3f' % (nm, pillow_gap(POSES2[nm])))
    side = POSES2['side_hug']
    Rs = rolled(side, SIDE_ROLL, None, 'pillow')
    lowS = parts_low(side, Rs)
    pv = G.xform(Rs, _PIV) - _PIV
    pr('侧躺抱枕头：翻 %.0f 度；头离枕头 %.3f；身子 %s；手 %.3f；骨盆中心横着挪了 %.3f 米、抬高 %.3f 米' % (
        SIDE_ROLL, pillow_gap(side, Rs), _fmt_low({k: lowS[k] for k in _BODY_P}, 4), lowS['手'],
        float(np.hypot(pv[0], pv[1])), pv[2]))
    for dg in (20, 40, 60):
        pr('  翻到 %d 度时头离枕头 %.3f' % (dg, pillow_gap(side, rolled(side, dg, None, 'pillow'))))
    if pillow_gap(side, Rs) < -0.01:
        bad.append(('side_hug', '头扎进枕头', pillow_gap(side, Rs)))
    for nm in ('smash2_hit',):
        tip, _ = D.tip_of(POSES2[nm])
        e = float(np.linalg.norm(tip - _v(SMASH2_AT)))
        pr('%s ◆尖误差 %.3f' % (nm, e))
        if e > 0.01:
            bad.append((nm, '◆落点', e))
    O = H.root((0, 0, 0))
    for tg in ((-1.0, -0.35, 0.76), (-1.1, 0.2, 0.6), (-0.9, -0.55, 0.85)):
        mid, hit = back_bonk(tg, O)
        tip, _ = D.tip_of(hit, O)
        e = float(np.linalg.norm(tip - _v(tg)))
        pr('反手敲 目标', tg, '◆尖误差 %.3f 握点 %.2f 杖离头 %.2f / 抡到一半 %.2f' % (e, hit['weapon']['grip'], _head_clear(hit), _head_clear(mid)))
        if e > 0.01:
            bad.append(('back_bonk', tg, e))
    p = lie_raise(1.0)
    _, gem = D.tip_of(p)
    pr('片尾举杖（默认落点）◆中心', np.round(gem, 3), '目标', RAISE_GEM, '误差 %.3f' % np.linalg.norm(gem - _v(RAISE_GEM)),
       '杖离头 %.2f' % _head_clear(p), '最低', _fmt_low(parts_low(p), 3))
    # 片尾对准片头牌（SLEEP_CAM，1080p）：◆ 落在牌子字面上、离头够远、手抖幅度够大
    try:
        e_, t_, l_ = _sleep_cam()
        gw, gpx = gem_for_title(e_, t_, l_)
        quad = title_quad(e_, t_, l_)
        Cm = G.look_at(e_, t_)
        prj = lambda x: G.project(Cm, l_, (1920, 1080), np.atleast_2d(x))[0][0]
        pe = lie_raise(1.0, gem=gw)
        _, g2 = D.tip_of(pe)
        hc = _head_c(pe)
        gp, hp = prj(g2), prj(hc)
        inside = _in_quad(gp, quad)
        ys = []
        for ff in range(12):
            _, g3 = D.tip_of(tremble(pe, ff, 0, up=Cm[:3, 1], **END_SHAKE))
            ys.append(prj(g3)[1])
        amp = (max(ys) - gp[1], min(ys) - gp[1])
        pr('片尾对准片头牌：牌字面中心 (%.0f, %.0f)，◆ 停在 (%.0f, %.0f)%s；◆ 离头中心 %.0f 像素；握点离杖底 %.2f 米；'
           '杖离头 %.2f；手抖 ◆ 上下 %+.0f / %+.0f 像素（1080p）' % (
               *quad.mean(0), *gp, '（在字面上）' if inside else '（不在字面上!）', np.linalg.norm(gp - hp),
               pe['weapon']['grip'], _head_clear(pe), amp[0], amp[1]))
        if not inside:
            bad.append(('片尾', '◆ 不在片头牌字面上', tuple(np.round(gp))))
        if np.linalg.norm(gp - hp) < 150:
            bad.append(('片尾', '◆ 离头不到 150 像素', float(np.linalg.norm(gp - hp))))
        if min(amp[0], -amp[1]) < 25:
            bad.append(('片尾', '手抖不到 ±25 像素', amp))
    except Exception as ex:
        bad.append(('片尾', '对准片头牌算不出来', repr(ex)))
    for u in (0.0, 0.3, 0.6, 0.8, 0.9, 1.0):
        q = rise_stiff(u)
        pr('梦游站起 u=%.1f 最低 %s  %s' % (u, _fmt_low(parts_low(q), 3), ' '.join('%s差%.3f' % (n, e) for n, e in _hand_err(q).items() if e > 0.006)))
    for u in (0.3, 0.5, 0.7, 1.0):
        q = bolt_up(u)
        pr('弹坐 u=%.1f 最低 %s' % (u, _fmt_low(parts_low(q), 3)))
    for u in (0.25, 0.75):
        q = lift_lid(u, (0.55, 0.30, 0.62), O)
        pr('掀盒盖 u=%.2f 左手差 %.3f' % (u, _hand_err(q)['l手']))
    pr('沉水只露眼睛：往下沉 %.3f 米；只露柿子顶：%.3f 米' % (sink_depth(), sink_depth(keep='top')))
    for st, sty, tg in (((0.0, 0.0, -0.9), 'down', (0.9, 0.0, 1.1)), ((-2.0, 0.0, 0.0), 'thrust', (1.0, 0.0, 4.1)),
                        ((-1.2, -0.9, 0.0), 'thrust', (0.6, 0.4, 3.4))):
        s = Strike(st, tg, 30, style=sty)
        dep = [s.depth(ff) for ff in range(0, s.f_land + 12)]
        dst = [s.depth(ff, _STAFF_G) for ff in range(s.f_r0, s.f_land + 12)]
        pr('Strike %s 目标 %s ◆尖误差 %.3f 盖实时脚底高 %.2f 落水第 %d 帧；全程扎进被盖那一面最深 %.3f 米，'
           '盖完以后杖离那一面最近 %.3f 米' % (sty, tg, s.tip_err, s.hit_root[2], s.f_land, max(dep), -max(dst)))
        if s.tip_err > 0.01:
            bad.append(('Strike', sty, s.tip_err))
        if max(dep) > 0.01:
            bad.append(('Strike', sty, '扎进被盖的东西', max(dep)))
    tb = Tumble((0.15, 0.05), 0, away=(-1.1, 0.0), roll_to=360.0, roll_dir=-1)
    pr('Tumble 停在', np.round(tb.rest_pos, 3), '第 %d 帧' % tb.f_rest)
    for deg in (0, 45, 90, 135, 180, 225, 270, 315):
        Rm = roll_fit(POSES2['log'], deg)
        lw = parts_low(POSES2['log'], Rm)
        pr('  侧滚 %3d 度 骨盆高 %.3f 最低 %s' % (deg, Rm[2, 3] + D.ZP * Rm[2, 2], _fmt_low(lw, 4)))
    # 披风罩脸：每个布点离头 + 头发椭球多远（< 1 = 扎进头里）
    sol = _solve(P1['stand_up'])
    for kind in ('wrap', 'flag'):
        X = cape_shape(kind, sol, 0.3)[H.NU:]                 # 第 0 行是领口钉点（贴着脖子），不算
        q = G.xform(np.linalg.inv(sol['M']['head']), X) - (0.02, 0, 0.26)
        r = ((q / (0.29, 0.33, 0.33)) ** 2).sum(1)
        fq = G.xform(np.linalg.inv(sol['M']['fruit']), X) - (0, 0, 0.09)
        fr = ((fq / (0.15, 0.15, 0.11)) ** 2).sum(1)
        pr('披风 %s：布（不含领口那一行）离头椭球最近 %.2f（<1 = 扎进头）、离柿子最近 %.2f、最高点 %.2f 米' % (
            kind, r.min(), fr.min(), X[:, 2].max()))
        if r.min() < 1.0 or fr.min() < 1.0:
            bad.append(('披风', kind, '扎进头 / 柿子', round(float(min(r.min(), fr.min())), 2)))
        if kind == 'wrap':
            Xa = cape_shape(kind, sol, 0.3).reshape(H.NV, H.NU, 3)
            pr('  罩脸时布离领口最远 %.2f 米（原来披风长约 %.2f）' % (np.linalg.norm(Xa[-1] - Xa[0], axis=1).max(), H.CAPE_LEN))
    # 小机器人
    pr('━━ 小机器人新动作（最低点 = 身子、手、脚里最低的那一点离它的地面多高；手进身 < 1 = 手扎进蛋里）')
    from pack import Pack
    for size in (0.95, 0.62):
        b = DayBot2('chk%d' % int(size * 100), size)
        pk = Pack(frames=1)
        b.add_to(pk)
        for act, ts, kw in (('drift', (0.0, 0.5, 1.0), {}), ('massage', (0.0, 0.06, 0.12), dict(ground=0.3)),
                            ('yawn', (0.3, 0.6, 1.0), {}), ('peek', (0.2, 0.4), dict(side=1)), ('board', (0.1, 0.3), dict(run=1)),
                            ('board', (0.0,), dict(mark=0.5)), ('snorkel', (0.3,), dict(sink='antenna')),
                            ('hold_breath', (0.3,), dict(sink='eyes')), ('dive', (0.1, 0.25, 0.4, 0.5), {}),
                            ('breach', (0.05, 0.3, 0.55), dict(depth=0.8)), ('topple', (0.0, 0.06, 0.125, 0.3), {}),
                            ('press', (0.2, 0.25), dict(ground=0.45, buzz=1)),
                            ('pounce', (0.1, 0.3, 0.6), dict(to=(0.6, 0.0, 0.45), dur=0.45))):
            for tt in ts:
                b._hist = {}
                info = b.place(pk, 0, pos=(0, 0, 0), action=act, t=tt, spring=False, **kw)
                B = info['M']
                g = float(kw.get('ground', 0.0)) if act not in ('press', 'pounce') else 0.0
                if 'sink' in kw:
                    g = -b.sink_depth(kw['sink']) if isinstance(kw['sink'], str) else -kw['sink']
                low = min(G.xform(B, _m._EGG_PTS)[:, 2].min(), info['hand_l'][2] - _m.HAND_R * b.k,
                          info['hand_r'][2] - _m.HAND_R * b.k, info['foot_l'][2], info['foot_r'][2])
                inv = np.linalg.inv(B)
                hin = 9.0
                for hh in (info['hand_l'], info['hand_r']):
                    q = G.xform(inv, hh)
                    rr = float(_m.egg_r(np.clip(q[2], _m.EGG_ZB, _m.EGG_ZT)))
                    if _m.EGG_ZB < q[2] < _m.EGG_ZT:
                        hin = min(hin, float(np.hypot(q[0], q[1]) / max(rr, 1e-3)))
                wtr = len(info.get('water', []))
                pr('%-6s %-11s t=%.2f 最低 %+.3f（相对 %+.2f）手进身 %.2f%s 水线 %d 圈 眼睛高 %+.2f' % (
                    'big' if size > 0.9 else 'small', act + ('/' + str(kw.get('mark')) if 'mark' in kw else ''), tt,
                    low - g, g, hin, ' 进身!' if hin < 1 else '', wtr, info['eyes'][2]))
                if hin < 1:
                    bad.append((act, tt, '手进身', hin))
        # 一头扎进水里：从手 / 天线刚碰水到脚没进水，每一帧都要有水线圈
        miss, first, last = [], None, None
        for i in range(61):
            tt = i / 60.0
            b._hist = {}
            info = b.place(pk, 0, pos=(0, 0, 0), action='dive', t=tt, spring=False)
            V = G.xform(info['M'], np.asarray(_m._bot_meshes()['body']['v'], np.float64))
            zs = [V[:, 2].min(), info['hand_l'][2] - _m.HAND_R * b.k, info['hand_r'][2] - _m.HAND_R * b.k,
                  info['antenna'][2] - _m.BALL_R * b.k, info['foot_l'][2], info['foot_r'][2]]
            hipz = [G.xform(info['M'], _m.HIP * (1, sg, 1)) for sg in (1, -1)]
            tops = [V[:, 2].max()] + [max(info['foot_' + s_][2], (info['foot_' + s_] + G.norm(hp - info['foot_' + s_])
                                                                 * (2 * _m.ANKLE * b.k))[2]) for s_, hp in zip('lr', hipz)]
            wet = min(zs) < -0.01 and max(tops) > 0.01           # 有东西在水下、也有东西还在水上 = 正在扎进去
            if wet:
                first = tt if first is None else first
                last = tt
                if not info['water']:
                    miss.append(round(tt, 3))
        pr('%-6s 扎进水里（t 每 1/60 秒查一次）：有东西在水下、也有东西还露在水上的时刻 t=%.2f–%.2f，其中没有水线圈的 %d 个%s' % (
            'big' if size > 0.9 else 'small', -1 if first is None else first, -1 if last is None else last, len(miss),
            (' ' + str(miss)) if miss else ''))
        if miss:
            bad.append(('dive', size, '入水那几帧没有水线圈', miss))
        # 大板子：跑、转身、停、抬手时宽高不变
        ws = set()
        for tt in np.linspace(0, 1.2, 25):
            for kw in (dict(run=1), dict(run=0), dict(mark=0.5)):
                b._hist = {}
                info = b.place(pk, 0, pos=(0, 0, 0), action='board', t=float(tt), spring=False, **kw)
                M = np.asarray(info['board'], np.float64)
                cs = board_corners(info)
                ws.add((round(float(np.linalg.norm(cs[0] - cs[1])), 4), round(float(np.linalg.norm(cs[1] - cs[2])), 4),
                        round(float(abs(np.linalg.det(M[:3, :3]))), 4)))
        pr('%-6s 大板子：25 个时刻 × 3 种动作，正面宽×高（米）只有这几种 %s' % ('big' if size > 0.9 else 'small', sorted(ws)))
        if len({(a, b2) for a, b2, _ in ws}) > 1:
            bad.append(('board', size, '板子宽高在变', sorted(ws)))
        # 大板子四个角的顺序（12-02 第二轮加）：站在板子正面、稍高一点往板子看，四个角投到画面上，
        # 第一个角要在左上、顺序是左上 → 右上 → 右下 → 左下，并且按 day_ui.decal 的背面剔除公式算是「正面朝镜头」
        nbad, culls, pend = 0, [], []
        for yaw in (-150.0, -90.0, -30.0, 45.0, 120.0):
            for tt in np.linspace(0, 1.2, 9):
                for kw in (dict(run=1), dict(run=0), dict(mark=0.5)):
                    b._hist = {}
                    info = b.place(pk, 0, pos=(0.3, -0.2, 0), yaw=yaw, action='board', t=float(tt), spring=False, **kw)
                    M = np.asarray(info['board'], np.float64)
                    cs = board_corners(info)
                    c0 = cs.mean(axis=0)
                    eye = c0 + M[:3, 0] * 2.5 + np.array([0.0, 0.0, 0.4])
                    xy, _ = G.project(G.look_at(eye, c0), 30.0, (960, 540), cs)
                    ok = (xy[0, 0] < xy[1, 0] and xy[3, 0] < xy[2, 0] and xy[0, 1] < xy[3, 1] and xy[1, 1] < xy[2, 1])
                    cull = float(np.cross(cs[3] - cs[0], cs[1] - cs[0]) @ (eye - c0))
                    culls.append(cull)
                    if not ok or cull <= 0:
                        nbad += 1
                    if info.get('pen') is not None:
                        pen = np.asarray(info['pen'], np.float64)
                        pend.append(float((pen - M[:3, 3]) @ M[:3, 0] - info['board_size'][2] / 2))
                        q = pen_on_board(info)
                        if abs(float((q - M[:3, 3]) @ M[:3, 0]) - info['board_size'][2] / 2 - 0.002) > 1e-6:
                            nbad += 1
        pr('%-6s 大板子四个角：5 个朝向 × 9 个时刻 × 3 种动作，从正面看第一个角不在左上 / 顺序不对 / 被 decal 当背面的 %d 次'
           '（decal 剔除值最小 %+.3f，>0 = 正面）；添一笔时 pen（右手球心）离板面 %.3f–%.3f 米，pen_on_board 投到板面上' % (
               'big' if size > 0.9 else 'small', nbad, min(culls), min(pend), max(pend)))
        if nbad:
            bad.append(('board', size, '四个角顺序不对或被当成背面', nbad))
    if not quiet:
        pr('有问题的项：%d' % len(bad) + ('' if not bad else '  ' + '; '.join(str(b) for b in bad)))
    return bad


if __name__ == '__main__':
    report()
