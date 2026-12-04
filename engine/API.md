# 各模块对外接口（由各模块作者交付时写的说明汇总；以源码为准）

以下命令在片子工程目录运行；测试镜头随技能放在 `selftest/shots/`。`./ink` 调用独立技能引擎。
品牌色读取 `INKLINE_ACCENT` → 工程 `brand.json` → 技能 `brand.json`；`comp.ACCENT`、`over.ACC` 均来自 `brand.ACCENT`。


---

## 主角

文件：hero.py、t_hero.py

重出演示图：
```
# 先进入包含这些测试镜头的工程目录（技能自带 selftest/）
# sheet 的输出名固定是 work/sheets/T_HERO.jpg，still 固定是 work/stills/T_HERO_<帧号>.png，每跑完一个先改名
./ink sheet T_HERO --n 12 --workers 1
for v in 34 side front back; do HERO_MODE=poses HERO_VIEW=$v ./ink sheet T_HERO --n 16 --workers 1; mv work/sheets/T_HERO.jpg work/sheets/T_HERO_poses_$v.jpg; done
HERO_MODE=face  ./ink sheet T_HERO --n 6 --workers 1   # 跑完改名 T_HERO_face.jpg
HERO_MODE=glow  ./ink sheet T_HERO --n 6 --workers 1   # → T_HERO_glow.jpg
HERO_MODE=dash  ./ink sheet T_HERO --n 4 --workers 1   # → T_HERO_dash.jpg
HERO_MODE=shots ./ink sheet T_HERO --n 8 --workers 1   # → T_HERO_shots.jpg
HERO_MODE=fruit ./ink sheet T_HERO --n 4 --workers 1   # → T_HERO_fruit.jpg
HERO_MODE=views ./ink still T_HERO 1 --half            # 0 全身 3/4 / 1 脸部近景 / 2 冲刺侧面 / 3 背影
HERO_MODE=shots ./ink still T_HERO 2 --half            # S09 侧面大喊
PYTHONPATH="<技能目录>/engine" .venv/bin/python -c "import hero; hero.reach_report()"
```

【engine/hero.py】（import hero as H；只用 numpy / scipy / cv2，不碰 bpy）

class Hero(name='hero', shade=False, fruit_light=0.0, cape=None)
  主角一个实例。name 是物体名前缀，同一镜头两个实例要不同名。
  shade=True：黑影版，全身涂黑、白色外轮廓、只有双眼发品牌色光；编号 17/18（正常版 2–16、19），两版能同框。
  fruit_light>0：头顶柿子发光时加一盏点光，强度 = fruit × fruit_light，把发顶和叶子照亮一点（建议 2–3；默认 0 = 不加）。
  cape：覆盖布料参数的 dict（CAPE_KW 的键，或 sim.Cloth 认的其他键）。例：S02 站着让披风边在小风里抖，用 cape=dict(rest_damping=2, internal=20)，再配 H.gusty(base=(-1.2,0.4,0), flicker=1.5)。

  .add_to(pk)
    登记全部零件和样式（STYLES 通过 ids.register 登记）：约 37 个刚体；五官贴片、发光眼两个变形体；披风、叶子、翘发三个变形体。每个实例调一次。

  .reset(pose, rt=None, wind=None, frames=40, turn=0, nod=0) -> sol
    镜头开头调一次：按这个姿势把披风、叶子、那撮头发预跑到静止。有风就是被吹着的样子。

  .place(pk, f, pose, rt=None, brow=0, mouth=0, eyes=None, fruit=0, blink=0, wind=None, dt=1/24, staff=True, turn=0, nod=0, palm=None) -> info
    解骨架、推进物理一步、摆进第 f 帧。每帧都要调，物理才连续。
    brow  0..1：眉毛下压，眉头往里压（1 = 凶）
    mouth 0..1：0 = 一条短横线；1 = 大黑洞嘴，约占脸宽四成，下沿包到下巴。头侧转 40 度以上时，侧面机位也看得清
    eyes  0..1：眼睛发光，从 0 连续变亮（黑点眼中间出品牌色光）。None 时正常版 0、黑影版 1
    fruit 0..1：头顶柿子发光，从 0 连续变亮，没有跳变。柿子本身一直是上过墨的品牌色实体（描边、明暗、柿蒂都在）。光要在镜头的 draw 里调 H.draw_glow 叠上去；不调 draw_glow，fruit 就只是记个数，柿子不亮
    blink 0..1：眨眼
    wind  None / 向量（米/秒）/ 函数 wind(points, t)
    dt    1/24 = 正常；身体定格但照常给 1/24，披风和叶子还在动；0 = 披风叶子也定住；1/96 之类 = 慢动作
    staff False = 不摆杖
    turn  头在姿势之上再绕脖子转多少度。负数转向 -Y，也就是主机位那一侧；-30 到 -50 能让侧面机位看到脸
    nod   再低头多少度（负 = 抬头）
    palm  None / 'l' / 'r' / 'lr'：哪只手换成张开的手掌（拳头隐藏）。握杖的那只手不要给
    info 里的点都是世界坐标：head（头中心）、head_top、mouth（张嘴时的嘴中心，字从这里喷）、eye_l、eye_r、fruit（柿子中心）、fruit_top、chest（胸口芯片）、feet（两脚鞋底中心）、hand_l、hand_r（给了 palm 时是掌心中心，界面字对准它）、staff_tip、staff_base、stamp（◆ 中心）、face_dir（脸朝向）、glow=(柿子, 眼睛) 发光值、shade；另有 M（各段 4×4 矩阵）、J（rig 关节）、cape（披风质点）

  Hero.anchors(info) -> dict
    只留上面那些点（转成列表），另带 glow、fruit_r、shade。能直接存进 pk.extra，draw 里给 draw_glow 用

  .simulate(pose, rt, wind, dt, turn=0, nod=0)
    只推进物理、不出图。用于开拍前预跑（比如先冲 20 帧再开拍），或他不在画面里的帧
  .solve(pose, rt, turn=0, nod=0) / .capsules(sol)
    solve 解骨架（含转头、柿子、杖、手掌矩阵）；capsules 返回披风碰撞用的 14 根胶囊
  .n(part) -> 物体名
    例：h.n('cape')、h.n('fruit')、h.n('face')

draw_glow(cv, a, k=1.0)
  在镜头 draw(ctx, f, P, cv) 里调，a = 这一帧的 anchors。按 place 时给的 fruit / eyes 画光。
  柿子：①贴着果身的一圈亮边 + 一圈淡的大光晕（画在柿子背后，被果身挡住中心）；②果身本身变亮（只加在柿子像素上，中心偏亮黄，有封顶，亮到 1 还看得出是一颗柿子）。
  眼睛：眼睛小到 3 像素以下时补一个光点（S12 远处的黑影要靠它）。
  k 是整体强度倍数。fruit=0 且 eyes=0 时什么都不画。
  一帧多个角色就对每个 anchors 各调一次。

root(pos, yaw) -> 4×4
  角色在世界里的位置和朝向。yaw 是度数，0 = 面朝 +X。rt 参数也接受 rig.Track.root_at(f) 的矩阵，或 (位置, 度数)。

mirror(pose)
  整个姿势左右镜像：杖换到左手，走位、扭身、看向全部跟着镜像。主机位在 -Y 侧时，要让杖藏到身体另一边就用它。

POSES：姿势库，16 个，都是 rig.P 的几行数字。中文名在 POSE_NAMES，顺序在 POSE_ORDER，配手掌的在 POSE_PALM（press → 'l'）。
  stand   站定：杖斜靠在右侧、往后倒约 30 度，◆ 在后脑勺后面
  guard   警戒：杖像长枪端平、略上挑，◆ 在身前胸口高度
  raise   举杖：右手举到耳后，杖往右后上方斜举，◆ 高过柿子
  slam    戳地：杖底砸在右前方 0.4 米的地面，杖身往后斜靠过右肩，◆ 在后脑勺后下方，脸朝前下方
  point   杖尖前指：杖平端指向正前方
  walk_a / walk_b、run_a / run_b   走、跑各两拍：杖斜拖在身后，◆ 贴近地面
  dash_a / dash_b   冲刺两拍：躯干前倾约 54 度、头跟着低约 20 度，杖像长枪平端在身前；后腿蹬直、脚尖点地，前腿膝盖高抬
  brake   急停：◆ 扎进前方 1.35 米处的地面
  shout   张嘴大喊：身子往 -Y 拧，脸转向 -Y 约 50 度、下巴抬起，两手后摆，杖斜拖在身后
  victory 胜利：杖往右后上方高举，左手叉腰
  back    背影站定：杖换到左手，立在左侧（过右肩拍时不挡视线）
  press   出掌：弓步，左臂伸直，张开的手掌平推到肩高；配 place(..., palm='l')。要推向镜头，把 root 转到 yaw=-60 左右（-90 = 正对镜头）
  16 个姿势都过了 reach_report：手脚都够到；鞋底最低点 0 到 0.007 米；杖不穿头；在正侧面、3/4 正面、正面三个机位下 ◆ 不压柿子和脸、杖身不切嘴（杖直指镜头的姿势在正面机位不判）。

gait(kind, dist, phase=0) -> pose
  kind 取 'walk' / 'run' / 'dash'；dist = 角色已前进多少米（整体位移由镜头自己给 root）。
  按相位直接算两只脚：支撑期鞋底贴地，相对身体往后扫，速度和前进一样，脚不打滑；摆动期先踢后腿，再把膝盖往前送。骨盆随步子起伏、扭动，另一只手反着甩。
  每个循环前进：walk 0.52 米、run 1.2 米、dash 2.0 米。
  冲刺时每半个循环有 22% 的时间支撑脚贴地：按 7 米/秒算，每步约 3.4 帧，其中约 1.5 帧着地。
  参数都在 GAITS 里（duty、lift、lean、look、hand 等，含义见代码注释）。

造姿势的小工具：
  ft(x, y, pitch=0, yaw=0, knee=None, lift=0)
    一只脚。按脚尖下压角度自动算踝高，让鞋底最低点正好贴地；pitch 负数 = 脚跟着地
  hold(base, aim, grip, hand='r')
    给杖底位置、杖的朝向、握点离杖底多少米
  grip_at(fist, aim, grip, hand='r')
    给拳头位置、杖的朝向、握点
  _P(BASE 或别的姿势, staff=hold(...)/grip_at(...), elbow=握杖手的手肘朝向, **rig.P 的项)
    组装成一个姿势；hand='l' 时左手握杖
  DRAG / LANCE
    两种拿杖法的朝向和握点：拖在身后 / 长枪平端
  reach_report(quiet=False) -> 没过门槛的列表
    打印每个姿势：手脚差多少米、鞋底最低点、杖穿没穿头，以及三个机位下 ◆ 与柿子、◆ 与脸、杖身与嘴在画面上的净空（负 = 重叠，没过门槛标「挡」）
  clearance(sol, az)
    任意机位方位角下量上面那几项净空

gusty(base=(-1.2, 0.4, 0), gust=0.4, turb=0.3, seed=5, **kw)
  sim.gusty_wind 的薄包装，flicker 等参数原样传过去。
  默认是微风。定格镜头要让人看得出「只有他的披风在动」，用 base=(-3, 1, 0)。

常量：SKEL（骨架段长）、HEAD、FACE（眼、眉、嘴的位置和尺寸）、FRUIT_AT（柿子底心在头坐标 (-0.01, -0.03, 0.535)）、FRUIT_R、CAPE_KW、LEAF、TUFT、STYLES、IDS（杖箍单独 19 号）、SHADE_IDS、STAFF_LEN=1.45、GAITS、VIEWS、GATE。
尺寸：发顶 1.382 米（2.48 头身）；柿子底 1.355 米、顶 1.551 米，整颗坐在发团上。

最小用法：
  import hero as H
  h = H.Hero('hero', fruit_light=2.5); h.add_to(pk)
  w = H.gusty(base=(-3, 1, 0))
  h.reset(H.POSES['stand'], H.root((0, 0, 0)), w)
  for f in range(F):
      p = rig.mix(H.POSES['stand'], H.POSES['raise'], t(f))      # 或 H.gait('walk', 已走距离)
      info = h.place(pk, f, p, H.root((x[f], 0, 0)), brow=.6, fruit=g(f), wind=w)
      pk.extra.setdefault('hero', []).append(H.Hero.anchors(info))
  def draw(ctx, f, P, cv):
      H.draw_glow(cv, ctx.extra['hero'][f])
  黑影版：s = H.Hero('shade', shade=True); s.add_to(pk); s.reset(H.POSES['stand'], H.root((60, 0, 0), 180))；每帧调 s.place(...)，它的 anchors 也传给 draw_glow（远处的眼睛光点靠它补）。

机位参考（主角在原点、面朝 +X）：
  脸部近景（S02 / S08）：look_at((1.62, -0.26, 0.95), (0.05, 0, 1.17))，35 毫米；主光用 (0.6, -0.55, 0.6)，脸才不黑。
  侧面看大喊（S09）：look_at((0.3, -2.4, 1.0), (0.2, 0, 0.9))，35 毫米。
  冲刺侧面：相机高 0.7 米平视、1.35 米略俯都读得出。
  S03 戳地：3/4 正面绕到 -80 度都干净。
  S07 出掌：root yaw=-60。
  S11 低机位仰拍：分镜主光从角色背后来，脸会是黑的，要补一盏正面灯。

【shots/t_hero.py】演示镜头 + 调姿势工具。用环境变量 HERO_MODE 切模式：
  demo（默认，96 帧）：站定 → 举杖 → 戳地 → 杖尖前指 → 冲刺 4 米 → 急停 → 大喊（柿子和眼睛亮起来）；后 24 帧拉开镜头，远处 x=11.5 站着黑影版
  poses（16 帧，左下角写姿势名）：HERO_VIEW = 34 / side / front / back 换机位
  views（4 帧）：全身 3/4 正面、脸部近景、冲刺侧面、背影
  face（6 帧）：表情和发光分 4 档，另加侧面大喊、黑影版近看
  glow（6 帧）：fruit 0 / 0.1 / 0.3 / 0.6 / 1，最后一帧再加眼睛全亮
  dash（4 帧）：冲刺两个相位 × 两种相机高度
  shots（8 帧，按分镜机位）：S10 强风警戒、S07 走路、S09 大喊、S12 过肩、S11 低机位胜利、S03 戳地两个角度、S07 出掌
  fruit（4 帧）：柿子和叶子从正面、侧面、背后、低机位看
  draw 里对每个角色调 H.draw_glow。


---

## 召唤兽与Boss

文件：mobs.py、t_mobs.py

重出演示图：
```
./ink sheet T_MOBS --n 12   # 全景总览（156 帧，−Y 侧远机位）
# 四张静帧（run.py 输出的名字是 T_MOBS_<帧>.png，我改名成 T_MOBS_<机位>_<帧>.png）：
MOBS_CAM=s05 ./ink still T_MOBS 32 --half    # 分镜 S05 机位：Boss 立起来张嘴
MOBS_CAM=head ./ink still T_MOBS 96 --half   # 头部低机位仰拍
MOBS_CAM=side ./ink still T_MOBS 92 --half   # 7 节全长侧面
MOBS_CAM=bot ./ink still T_MOBS 10 --half    # 召唤兽中景（MOBS_BOT=big|mid|small）
# 三张组合图的每一格都是同一条管线出的半尺寸帧，单格可以这样重出：
MOBS_CAM=fall ./ink still T_MOBS 128 --half                   # 被掀飞 / 躺倒 / 爬起：84–154 帧
MOBS_CAM=botside MOBS_BOT=big ./ink still T_MOBS 70 --half    # 大号顶出去的侧面：60–74 帧
```

模块 engine/mobs.py（import mobs；只用 numpy + scipy，不碰 Blender）。
编号段 50–89：
- 50–61：召唤兽，每只 3 个号（身体 / 屏幕脸 / 手脚），按 add_to 的先后自动分槽，最多 4 只。
- 62：发光件（眼、天线球），glow=True，只进光层。
- 70–77：Boss（身体 / 头 / 空白脸 / 嘴里 / 角 / 文字行 / 背刺 / 关节）。
样式都在 mobs.STYLES 里，add_to 时自动用 ids.register 登记。和 ink 的接口只有 _ink_has() 一处：深色件用 mobs.DARK，现在等于 'black'。

══ 召唤兽 ══
mobs.Bot(name, size=0.80, slot=None)：蛋形机器人。
  size = 站直时天线球顶的高度（米）。三只用 0.95 / 0.80 / 0.62，也可以写 'big' / 'mid' / 'small'。实测球顶 0.955 / 0.795 / 0.632（原来高约 6%，已修）。
  name 每只必须不同，物体名前缀是 mob.<name>.。
.add_to(pk) -> self：登记网格和样式。
.place(pk, f, pos=(x,y,z), yaw=度, action='idle', t=秒, frozen=False, **opt) -> dict：摆第 f 帧。
  pos 是脚底中点（世界坐标）；yaw=0 时面朝 +X。
  action（ACTIONS 里全有）：
  - 'idle'：站着起伏，自动眨眼。
  - 'run'：小短腿倒腾，前倾、上下颠。
  - 'dash'：前倾 38°，手往后甩，离地贴飞。
  - 'duck'：压扁到 0.68，天线往后折（钻栏杆用；正式栏杆底 z≈0.88，三只都能过）。
  - 'leap'：蓄 0.14 秒 → 腾空拉长往前扑 → 落地压扁回弹。
  - 'attack'：蓄力（后仰、发抖，眼最亮到平时 1.65 倍）→ 0.1 秒往前顶（拉长，眼最亮 ATTACK_GLOW=1.9 倍；原来 4.6 倍会糊成黄白，已降）→ 0.45 秒收回。
  - 'tumble'：被掀飞翻滚，横线眼。
  - 'down'（新）：仰面躺倒、晕。横线眼，眼光暗到 0.55 倍，两脚翘起抽两下（越抽越少）。
  - 'getup'（新）：从 down 爬起来，默认 0.85 秒。前 30% 撑地，30%–62% 翻身蹦起，之后落地压扁、甩甩头。结束时站在 pos 上，之后接 'idle'。
  - 'cheer'：原地蹦、举手，开心弧眼（^ ^）。
  也可以给混合列表 [(动作名, t, 权重), ...]，换动作时做过渡。进出 tumble 不要混：物理轨迹自己接得上。
  t 是这个动作自己的时间（秒）。定格镜头传固定的 t，再加 frozen=True，天线弹簧和眨眼一起冻住。
  opt（都可以不给）：
  - eye='dot' | 'line' | 'happy'：强制眼型。blink=0..1：强制闭眼。glow=倍数：眼和天线球一起乘。
  - spring=False：天线不走弹簧，直接停在静止方向。不按帧序调 place 时用。
  - ground：地面高度，默认 0。所有动作都自动防穿地，实测最低点 ≥ −0.0001 米，包括原地翻滚和 duck。
  - run / duck：cadence 步频（次/秒，默认 3.6 / 3.0）；stride 步幅（身高倍数，默认 0.13）。
  - leap：dur 全程秒数（默认 0.75）；height 跳多高（米，默认 0.6×身高）；dist 往前扑多远（米，默认 0：水平位移你自己挪 pos，用 leap_progress）。
  - attack：charge 蓄力秒数（默认 0.5）。
  - tumble：spin 角速度（度/秒，默认 720）；axis 世界旋转轴（默认身体 −Y，往后翻）；g 重力（默认 9.8）。
    vel 初速度（世界，米/秒）：给了就走物理——抛物线 → 碰地弹 1–2 下（反弹系数 0.40，每次碰地水平速度剩 0.55、自转剩 0.45）→ 贴地滑（减速度 7.5 米/秒²，自转按指数变慢）→ 停成仰面躺平（自转总角度自动凑成 90°+360°×k）。
    实测 vel=(-4.6,-0.9,4.4)、spin=780：0.92 秒第一次碰地，1.29 秒第二次，1.76 秒停下，往后挪了 (−5.28, −1.03) 米。
    不给 vel 就原地一直转（也不穿地）。
  - down / getup：也认 axis，要和前面 tumble 用的一致才接得上（默认值就一致）；getup 还认 dur。
  - cheer：period 蹦一次多少秒（默认 0.52）；height 蹦多高（米，默认 0.24×身高）。
  返回 dict（世界坐标，米，numpy 数组；传给 draw 就 .tolist() 放进 pk.extra）：
  - center 身体中心；eyes 两眼中点；antenna 天线球；feet 两脚底中点。
  - foot_l / foot_r：左右脚底（新）。contact_l / contact_r：左右脚着地程度 0..1（新）；从 <0.5 变到 ≥0.5 的那一帧就是踩下去，在那只脚的位置放水花。
  - hand_l / hand_r：左右手（新）。
  - front：脸正前方表面一点，光束、撞击从这里出。top：头顶。M：身体矩阵。
  - grounded（新）：身体是否贴地躺着。
  - landed / rest（新）：被掀飞时第一次碰地、停下的时刻（tumble 自己的时间；没给 vel 时为 None）。
  - rest_pos（新）：停下后接 'down' 该传的 pos（z=0）。tumble 停下那帧和 down 第 0 帧身体矩阵差 6e-6，没有跳。
.pose(action, t, **opt)：只算姿势、不摆。
.footfalls(action, t0, t1, **opt) -> [(t, 'l'|'r'|'both'), ...]（新）：这段动作时间里每次脚踩下去的时刻。run / duck 分左右脚，leap 是落地那一下，cheer 是每次蹦完落地。
.tumble_info(vel, g=9.8, spin=720, z0=0) -> dict(landed, bounces, rest, offset)（新）：不摆就能先算出什么时候停、停在哪（pos + offset），排 down / getup 的帧用。
.state() -> dict（可以存 JSON）/ .set_state(st, f0=0)（新）：跨镜头接天线弹簧和眼型。上一镜最后一帧之后调 state()；下一镜第一次 place 之前调 set_state(st, f0)，第 f0 帧紧接上一镜最后一帧。实测 S03 定格 → S04 第 0 帧 frozen，天线球差 0.0 米。
mobs.leap_progress(t, dur=0.75) -> 0..1：leap 水平方向走完几成，自己挪 pos 时 x = x0 + 距离 × 它。
注意：天线弹簧按 place 调过的历史帧算，镜头里要照帧序逐帧调（build 本来就是）。不按顺序调就传 spring=False。
常量：EYE_GLOW=2.6，BALL_GLOW=2.4，ATTACK_GLOW=1.9，R_LIE（躺地时中心高度 = 0.3076×缩放），UNIT_H。
最小用法：
  bots = {k: mobs.Bot(k, s).add_to(pk) for k, s in (('big', .95), ('mid', .8), ('small', .62))}
  info = bots['small'].tumble_info(vel=(-4.6, -0.9, 4.4), spin=780)
  f_rest = F0 + int(np.ceil(info['rest'] * 24)); P1 = np.array(P0) + info['offset']
  for f in range(F):
      r = bots['big'].place(pk, f, pos=(x[f], 0.9, 0), action='run', t=f / 24)        # r['contact_l'] 等放水花
      if f < f_rest: bots['small'].place(pk, f, pos=P0, action='tumble', t=(f - F0) / 24, vel=(-4.6, -0.9, 4.4), spin=780)
      elif f < f_rest + 6: bots['small'].place(pk, f, pos=P1, action='down', t=(f - f_rest) / 24)
      else: bots['small'].place(pk, f, pos=P1, action='getup', t=(f - f_rest - 6) / 24)

══ Boss「AI 味」══
mobs.Boss(n_max=7, seg_len=3.2, name='boss')
  头在世界 x=12，头朝 −X。rear=0 时第 k 节中心在 x = 12 + 3.2k（实测 12 / 15.2 / … / 31.2），7 节时尾巴尖 x = 34.42。
  造型：
  - 头 2.4 深 × 2.4 宽 × 2.6 高。正面一张白色空白脸，压低的一道锯齿嘴缝。两只粗角往外张开、再往前弯（尖在头局部 y=±2.3、高 +1.9）。
  - 每节是一块上两角圆弧的「碑」，长 2.9（节距 3.2，节间留 0.3 米缝），截面 1.8×2.2，往尾巴截面缩到 0.8 倍。
  - 关节是最粗半径 0.8 米的黑鼓，几乎和节一样粗，连成一条。
  - 背上每节两根往后弯的黑尖刺，往尾巴变小，替掉了原来像斜屋顶的背鳍。两侧是白色文字行（段首缩进、段尾短行、段间空行）。
  上墨：深色身体加白字。身体和头 fill='black'（DARK），门槛 t_lit 0.66 / t_mid 0.40（头 0.62 / 0.36）：受光面（0.50–0.54）只出稀疏白排线，背光面全黑，朝尾巴那侧圆角的排线渐渐变没。文字行 'white'，描边 0.5。空白脸 'white'。嘴里、角、背刺、关节 'black'。不用 'stone'。
.add_to(pk) -> self
.place(pk, f, t=0, rise=1, n=4, mouth=0, destroyed=0, hit=0, head_pitch=0, wave=1, neck=1, rear=0, rear_h=4.6, curl_y=0, look=None, root=None) -> dict
  - t：只管缓慢波浪蠕动（上下 0.28、左右 0.16 米），定格就传固定值。
  - rise 0..1：从水下升出来，头先、一节节跟上，略冲过头再落回。rise=0 时整条连角尖和背刺都在水下。
  - n：1..n_max，可以是小数。最后一节从前一节后面滑出来、「啵」地弹到位（0 → 过冲 1.26 → 1），尾巴尖跟着被顶出去。建议 9 帧一节：n = 4 + clip((f-s)/9, 0, 1)。
  - mouth 0..1：下颚往下掉 42°，上颚抬 8°，整颗头往下压 9°，里面全黑。下颚碰到水面时头自动抬高，不扎水：neck=0、mouth=1 时头中心抬到 2.65，嘴约 1.42 米。
  - destroyed=k：从头数炸掉 k 节（含头），不再显示；k = 节数时尾巴也消失。
  - hit 0..1：一个数，或逐节列表；列表不够长的自动补 0（修了按当前节数给列表会报错的问题）。
  - head_pitch：头额外抬多少度（正 = 抬头）。wave：蠕动倍数。neck：平躺时昂头程度（1 → 头中心 2.65 米，0 → 1.8 米）。
  - rear 0..1（新）：像眼镜蛇一样立起来。头中心抬到 rear_h（默认 4.6 米，嘴约 3.8 米），头往前探；第一节接在头后面约 2.7 米、和竖直方向夹 34° 撑成脖子，到水面转平；头往下压 12° 盯着底下。立起时整条往头这边收（7 节尾巴尖从 34.4 挪到约 32）。按 rear 线性混，镜头里自己加缓动。下颚张满时不会扎进脖子：rear_h 4.6 / 5.5 / 6.5 下，下颚前半截 336 个采样点重叠都是 0。
  - rear_h（新）：S05 分镜机位下，门楣挡住头所在深度 6.5 米以上；超过约 4.8，角尖开始被挡，到 6 米脸也会被挡住大半。
  - curl_y（新）：身子往一侧甩开多少米（+ = 往 +Y，从主角身后看是画面左边），头不动；从水面那一节开始甩，只弯不拉长（节距保持 3.0–3.2）。S05 正面看时，身子才不会全被头挡住；演示用 4.5。
  - look（新）：世界坐标一点。只转头（偏航 + 俯仰）让脸对准它，实测夹角 0°。不给就朝 −X。
  - root：4x4，Boss 坐标 → 世界；不给时头在 (12,0,0)。
  返回（世界坐标）：
  - head 头中心；mouth 嘴缝中间（脸前）；face 空白脸中心。
  - nodes 每节中心（[0] 是头，放七连爆用）；tops 每节顶面中心（放「+1」用）；tail 尾巴尖。
  - visible 每节是否显示；n_nodes 现在几节。
  - mats 每节世界矩阵：局部 +X 朝尾巴、+Z 朝背，碎块按它摆。
  - emerge（新）：每节出水进度 0..1。
  - breach（新）：每节最高点是否已出水；从 False 变 True 的那帧放水花。
  - surface（新）：每节正下方的水面点。
最小用法（S05 那种）：
  boss = mobs.Boss().add_to(pk)
  for f in range(F):
      rb = boss.place(pk, f, t=f / 24, rise=min(f / 30, 1), n=4, rear=1.0, curl_y=4.5, mouth=G.smooth((f - 24) / 5))
      for k, (b0, b1) in enumerate(zip(prev_breach, rb['breach'])):   # 出水那帧在 rb['surface'][k] 放水花
          ...
S06 / S10 用 rear=0（默认），各节回到 x = 12 + 3.2k：
  rb = boss.place(pk, f, t=f / 24, n=4 + sum(np.clip((f - s) / 9, 0, 1) for s in (8, 28, 48)), hit=..., mouth=...)

光照提醒（没变）：分镜主光 (−0.55, −0.6, 0.58)，召唤兽面朝 +X 时脸在背光面。要看清脸，机位放在它右前方（−Y 侧），演示用偏移 (+1.75, −2.05, +0.22)；或者镜头里加一盏补光。


---

## 场地

文件：stage.py、t_stage.py

重出演示图：
```
./ink sheet T_STAGE --n 12 && ./ink still T_STAGE 0 --half && ./ink still T_STAGE 28 --half
```

模块：engine/stage.py
  from stage import Stage, Spray, light_rig, aim_moon, floor_map, GATE_X, PILLAR_Y, BAR_Z, SUN_DIR

坐标照全片约定：Z 朝上、单位米。关卡门中心在 x=6，柱子在 y=±3.2。从主角身后（−X 侧）往 +X 看，+Y 是左手边。
编号只用 30–49，地面用 ids.FLOOR；样式写在 STYLES / SPRAY_STYLES 里，add_to 时自动 ids.register。

━━ 编号
  30 门柱正面和背面（stone 风格，粗排线约占三成）
  39 门柱两个侧面（受光时几乎留白）
  31 深色门石：两层台座、腰箍、柱顶、檐口（整体涂黑，受光面出白排线）
  32 门楣（少量排线）
  33 / 34 栏杆白段 / 黑段
  35 轴鼓、配重、轴头
  36 ◆灯芯（发光）
  37 灯座
  38 柱上凸起的 ◆ 徽记（四个斜面受光不同，读成刻出来的宝石）
  40 远景方碑
  41 悬浮方块
  45 水珠
  46 水冠
  47 水面鼓包
  背光面不管哪个编号都涂黑。

━━ 常量
  GATE_X=6.0  PILLAR_Y=3.2  BAR_Z=1.0  SUN_DIR=(-0.55,-0.6,0.58) 归一  SUN_E=0.9  LAMP_POWER=5.5（灯亮度为 1 时的发光强度）

━━ 门的尺寸（米）
  台座顶 0.30 / 0.62；柱身 0.62→4.30，下粗 1.24、上细 0.96；腰箍 3.22–3.48；柱顶 4.30–4.64，往上张开
  门楣 4.64–5.22（半长 4.05）
  檐口：中间 5.22–5.56；两端起翘，端头顶到 6.27；半长 5.15，最外端再挑出去 0.24
  ◆灯芯中心：中间那盏 z≈6.40，两边 z≈6.45，半高 0.6

━━ light_rig(pk, f, energy=0.9, name='sun')
  按分镜的主光方向放一盏太阳光。每帧调一次；第一次调用时自动 pk.sun 登记。

━━ aim_moon(eye, point, r=4.5, el=None, **kw) → dict
  给 Stage(moon=...) 算月亮参数：从 eye 看过去，point 正好落在月亮和它那条水面反光路的正下方。
  el 不给时 = 0.55×r（月亮下沿略沉进地平线）。
  S12 用法：Stage(moon=aim_moon((8.4,-0.7,1.45), (60,0,1.0), r=4.5))，实测得到 az≈0.78°、el≈2.5°。
  注意：镜头比黑影的头高时，黑影整个在地平线以下，它是站在月亮的反光路上，不会叠在月亮上。

━━ class Stage(seed=0, gate_x=6.0, moon=True, far=True, stars=80, grid=None, lanes=(-3.2,3.2), reflect=True, glints=1.0, haze=0.07, clouds=1.0, auto_flare=True)
  moon：True 默认；False 不要；dict 只改其中几项——
    az 方位角°（0=+X，正值往 +Y，默认 6）
    el 仰角°（默认 3.6）
    r 角半径°（默认 8；长焦建议 4–5）
    power 0..1（默认 1）
    halo 光晕 0..0.1（默认 0）
    light 月面受光方向
  grid：dict 改水面网格——
    step 格子边长（默认 1.6 米）
    major 每几格一条粗线（5）
    power / major_power 远处亮度（0.42 / 0.62）
    near_power / near_major 近处亮度（0.78 / 0.95，8 米内渐变）
    near_boost 近处加粗（1.3）
    fade 多远淡没（46 米）
    lane_power / lane_w 长亮线亮度、宽（0.9 / 0.075 米）
  lanes：沿 X 的长亮线的 y 坐标，() 不要。
  glints：水纹反光多少，0 关，2 加倍。
  haze：远处水面泛灰 0..0.15。
  clouds：地平线上方横向墨线云 0..2（0 关；跟世界时间慢慢飘，定格时不动，压过月亮的那几道是黑线）。
  far：远景方碑 / 悬浮方块。
  stars：星星颗数。
  reflect：水面倒影总开关。
  auto_flare：灯「从全灭到亮」时自动出 ◆ 扩散框。

  .bulge(t0, pos, radius=3.0, height=1.4, rise=0.9, hold=0.8, fall=0.6, ripples=True) → 序号
    水面拱起一个鼓包（S05 用）。t0 是世界时间（秒）。
    radius 可以给 (rx, ry) 拉成椭圆，Boss 沿 +X 排开建议 (6.5, 2.6)。
    rise 涨起几秒、hold 停几秒、fall 落下几秒；fall=0 表示不落。
    鼓包是纯黑的，网格线顺着表面弯过去，上沿一道白轮廓，表面有和水面一样的水平白色短反光，脚下一圈圈椭圆水波。
    必须在 add_to 之前调，否则报错。
  .flare(i, f0)：手动指定第 i 盏灯在镜头第 f0 帧出一次 ◆ 扩散框；这盏灯一旦手动登记过，就不再自动判断。
  .add_to(pk)：登记水面（1800×1800）、门的各部件、两根栏杆、三盏灯、远景、鼓包和上墨样式。
  .place(pk, f, gate_open=0.0, lamps=(0,0,0), t=None, gate=True, far=True, lamp_power=5.5)：每帧调。
    gate_open：一个数 = 两根栏杆一起；(右, 左) = 分开。0 放下，1 抬起 82°，允许 -0.05..1.12 做过冲。
    lamps：三盏灯（右 y=-1.8、中、左 y=+1.8）各自亮度 0..1，到 1.5 截断，颜色固定 comp.ACCENT。
    t：世界时间（秒），默认 f/24；定格时传固定值。
    gate=False：这一帧不出门。far=False：不出远景。
    place 每帧会把地面样式改回 crease=0（镜头在 add_to 之后再调 ids.apply_base 也不怕）。
  .draw(cv, f, P, t=None, reflect=True)：镜头 draw 里最先调。
    画：水面网格、长亮线、薄雾、水纹反光、门脚水圈、鼓包、地平线、月亮、云、星星、灯的十字小光芒和点亮 ◆ 框，
    以及（reflect=True 时）Blender 发光体的倒影。
    点亮 ◆ 框的规则：前一帧没 place 过，就当成和这一帧一样，不算点亮；灯值 ≤0.02 时不画。
    光芒和扩散框会被挡在灯前面的角色遮住。
  .reflect(cv, f, P, t=None, power=0.5, depth=None)：在 fx 画完之后最后调；这时 draw 要传 reflect=False。
    倒影包括 Blender 发光体（draw 已画过就不再画）和光层里 fx 后画上去的光：光束、爆炸、光柱、拖尾。
    二维光的距离这样估：压在物体上的 = 那个物体的距离；压在天上的 = 附近最近的物体的距离；
    压在水面上的默认不出倒影，因为分不清它是贴水的冲击环还是悬空的光。
    depth=米数（或一张 (H,W) 的距离图）时，压在水面和天上的二维光都按这个距离算。例：S06 光束传光束中点到镜头的距离。
    注意：fx 的 FXSet(reflect>0) 自己也画火球倒影，同一个镜头二选一。
  .dump() / Stage.load(d)：放进 pk.extra，在 draw 里取回。
  .lamp_pos(i) → 第 i 盏灯芯中心（i=0 右 / 1 中 / 2 左）
  .bar_pivot(side=0) → (6-1.02, ∓2.85, 1.0)；side 0 = 右边那根（y<0），1 = 左边那根
  .bar_matrix(open, side) → 4×4
  .bar_tip(open) → (2,3) [右杆尖, 左杆尖]
    放下时两杆尖在 y=±0.06 对上，杆底边 z≈0.88，杆在门前约 1 米（x≈4.98）
    全开时杆尖 z≈3.76（低于门楣底 4.64），配重最低 z≈0.58（碰不到台座）
  .gate_matrix()

━━ class Spray(seed=0, grav=1.6)
  水花。时间一律是世界时间（秒）；t 不走，水珠和水冠就悬停。grav = 真实重力的几倍。
  所有登记都要在 add_to 之前，之后再登记会直接报错。
  .emit(t0, pos, direction=(0,0,1), n=24, speed=5.0, spread=30.0, size=1.0, ring=True) → 事件序号
    一小簇水珠：白色水滴，圆头在前、尖尾在后，顺速度拉长。
    speed 常用 4–8 米/秒；spread 散开半角，15° 很集中、45° 很散；size 0.6–1.5；ring 出水点同时出涟漪。
  .splash(t0, pos, scale=1.0, radius=None, height=None, n=None, size=None, crown=True, ring=True) → (水冠序号, 水珠事件序号)
    大溅水 = 水冠 + 外圈稀疏飞散的水珠 + 每根尖指甩出一颗大水珠 + 三圈涟漪。
    scale 1 ≈ 重物砸水（水冠半径 0.9 米、高 1.3 米）；0.8 适合命中；2.5 ≈ Boss 出水。
    radius 可以是 (rx, ry)。大溅水用它，别用一把大 emit 去堆。
  .crown(t0, pos, radius=0.9, height=1.3, life=None, spikes=14) → 序号
    单独一圈水冠：白色外壁、黑色内侧，边缘尖指；life 默认按重力算，先升到顶再塌回水里。
  .trail(t0, t1, path, rate=6.0, n=9, speed=3.4, spread=26.0, size=0.7, side=0.14, back=0.55) → 事件序号列表
    一路踩水。path(t) 返回奔跑者脚下的 (x, y)；每秒 rate 步，左右脚交替偏开 side 米。
    水往上、略往身后甩（back 越大越往后）；跑得越快溅得越高；每步带一圈淡涟漪。
  .ripple(t0, pos, r_max=1.5, life=0.9, power=0.8, rings=2)：水面扩散圆环。
  .add_to(pk)：每颗水珠一个物体（名字 spray.<事件>.<序号>）；每圈水冠一个变形物体（spray.crown<序号>）。
  .place(pk, f, t=None, cam=None, near=0.45, near_fade=1.5)：每帧调。
    cam 传相机位置时，离镜头 1.5 米以内的水珠按距离渐渐缩小，到 0.45 米缩没，不会一刀切。
  .draw(cv, f, t=None)：画涟漪和落点小水圈。
  .dump() / Spray.load(d)。

━━ floor_map(cv)
  这一帧每像素看到的水面点 X/Y、深度 t、是否是水面像素 floor（鼓包上不算）、每像素世界尺度 fwX/fwY。
  结果缓存在画布上。

━━ 最小用法
  from stage import Stage, Spray, light_rig
  def build(ctx):
      pk = Pack(res=ctx.res, fps=ctx.fps, frames=F); ids.apply_base(pk)
      st = Stage(seed=3); sp = Spray(seed=5)
      sp.trail(0.0, 1.3, lambda t: (-5 + 7*t, -1.0))           # 一路踩水
      sp.splash(30/24, pos=(8.7, 1.5), scale=1.2)              # 大溅水
      st.bulge(0.9, pos=(16.8, 0), radius=(6.5, 2.6), height=1.6, rise=1.0, hold=0.6, fall=0.3)
      st.add_to(pk); sp.add_to(pk)
      for f in range(F):
          t = 世界时间(f)                                       # 定格段返回固定值
          st.place(pk, f, gate_open=g(f), lamps=(a(f), b(f), c(f)), t=t)
          sp.place(pk, f, t, cam=eye(f))
          light_rig(pk, f)
          pk.cam(f, G.look_at(eye(f), tgt(f)), lens)
      pk.extra['stage'] = st.dump(); pk.extra['spray'] = sp.dump()
      return pk
  def draw(ctx, f, P, cv):
      st = Stage.load(ctx.extra['stage']); st.draw(cv, f, P, reflect=False)
      Spray.load(ctx.extra['spray']).draw(cv, f)
      ...（fx / 界面）
      st.reflect(cv, f, P)                                      # 最后调；光束类二维光再传 depth=

━━ 给各镜头的提示
  S01：召唤兽冲刺用 trail；要传 cam，近处水珠才会缩小。
  S03：定格时 place 传固定的 t，水珠和水冠就悬停；相机可以从水珠里穿过。
  S04：栏杆用 gate_open，可以两根分开抬。
  S05：用 bulge 做水面拱起；Boss 身体从 z<0 升上来，破水那一刻 sp.splash(..., radius=(5.2,2.4), height=3, scale=2.5)；
       鼓包 hold 停到破水那一刻、fall 设 0.3 秒左右。
       默认月亮正好在门洞后面，白水冠压在白月亮上会看不清，S05 建议把月亮挪开（moon=dict(az=25)）或 moon=False。
  S06 / S10：命中和残骸砸水用 splash(scale≈0.8–0.9)；光束倒影用 reflect(depth=…)。
  S09：主角穿门时近侧柱子会挡他一下，可以选机位，或这几帧 gate=False。
  S11：灯开场就亮着时，不会凭空出扩散框；要出就用 flare(i, f0) 指定。
  S12：月亮用 aim_moon。


---

## 物理

文件：sim.py、t_sim.py

重出演示图：
```
./ink sheet T_SIM --n 16 && for f in 19 32 47; do ./ink still T_SIM $f --half; done
```

sim.py 的用法（只依赖 numpy / scipy / geom，不 import bpy）。文件开头的说明里有完整例子、主角披风推荐参数、「急停不罩脸」三条做法、S02「站着边缘抖」的写法，写镜头前先读那一段。

【披风】
- `Cloth(rest, nu, nv, pins, density=0.25, stretch=1.0, shear=0.9, bend=0.3, damping=0.3, internal=40, rest_damping=10, rest_speed=0.2, air=(0.05,0.6), lift=0, skin=0.03, flutter=0, flutter_onset=(2,4), flutter_len=(0.55,0.33), flutter_hz=None, wake=0, wake_len=2.5, inertia=1.0, thickness=0.018, friction=0.3, tether=1.08, step_len=0.025, min_sub=12, max_sub=32, iters=2, teleport=3.0, ground=0.01, seed=0)`
  一块 nu×nv 的质点网格，拓扑用 geom.grid_faces，顶点编号 = iv*nu+iu。rest 是 (nv,nu,3) 或 (N,3) 的世界坐标静止形状，pins 是钉住的顶点编号。默认值和上一版行为一致，下面这些是新加的，都要自己打开：
  · inertia：线性惯性比例 0 到 1。钉点整体加速或刹车时，布只感受这个比例，剩下的部分当场跟身体一起变速。主角用 0.35。
  · wake：身体挡风 0 到 1。布在身体背后的尾流里，吹到的风打折，乱流照样拍布。主角用 0.7。
  · flutter_len / flutter_hz：颤振的波长和频率上限。主角用 (0.9,0.5) 和 3.5，冲刺时一个浪约 7 帧，看得出一节一节往后走。
  · flutter_onset：起颤风速，原来写死在代码里，现在可以调。
- `Cloth.step(dt, pin_pos, capsules=None, wind=None, t=None, keepout=None) -> (N,3)`：推进一帧。pin_pos 按 pins 的顺序给 (P,3)。keepout 是只给布用的挡板胶囊，只推开布、不挡风，比如头部挡板 [(头心, 头心, 头半径+0.12)]。capsules 和 keepout 每帧的个数、顺序都要一样。
- `Cloth.settle(pin_pos, capsules, wind, frames=36, keepout=None)`：开拍前预跑，跑完速度清零、时间回到 0。
- `Cloth.template(sub=2)`：给 pk.add(..., dyn=True) 的网格。
- `Cloth.render(sub=2, x=None)`：每帧给 pk.dyn 的顶点，顶点数固定。
- `Cloth.reset(pos=None)`：回到静止形状（或给定位置），速度清零。
- 第一帧会按钉点做刚体对齐（平移加旋转），静止形状的朝向和开场姿势对不上也不会被猛拽一下。
- `drape(top, nv, length, center=None, down=(0,0,-1), flare=0.5, pleat=0.15, waves=3.5) -> (nv,nu,3)`：从领口一排点往下长出静止形状。

【主角披风推荐参数】（在 t_sim 里冲刺、8 帧急停、转身都看过图）
CAPE = dict(density=0.25, stretch=1.0, shear=0.9, bend=0.3, damping=0.3, air=(0.05,0.6), skin=0.03, lift=0.3, thickness=0.018, friction=0.15, inertia=0.35, wake=0.7, flutter=0.5, flutter_len=(0.9,0.5), flutter_hz=3.5)

【急停不罩脸】（S09 照抄这三条）
1. 披风 inertia=0.35，头发 inertia=0.25。
2. 披风加头部挡板，走 keepout=[(头心, 头心, 头半径+0.12)]。只给披风，不给头发。
3. 刹车用 6 到 8 帧减速，不要 1 到 2 帧直接停；刹车时上身往前倾（t_sim 里从 20 度到 34 度），头往前让开。
不要做的：躯干碰撞体用一根圆胶囊；1 到 2 帧刹停。

【站着披风边缘在小风里抖】（S02）
wind = gusty_wind(base=(-1.2,0.4,0), flicker=1.5)，再给 Cloth(..., rest_damping=2, internal=20)。

【头发 / 链条】
- `Chain(n=8, length=0.3, count=1, rest=None, stiff=(300,10), damping=1.0, drag=3.0, radius=0.012, dftl=0.85, step_len=0.03, min_sub=3, max_sub=16, teleport=3.0, x_hint=(1,0,0), inertia=1.0)`：弹簧骨骼链，一个对象一次算 count 根（向量化）。inertia 是根部加速度传给链条的比例，主角头发用 0.25：起跑不翘成鸡冠，急停不竖成扫帚。
- `Chain.step(dt, root_pos, root_dir=None, capsules=None, wind=None, t=None, root_rot=None)`：
  · root_pos：(3,) 或 (count,3)。
  · root_dir 只当方向用：(3,) 是所有根共用，(count,3) 是逐根。
  · root_rot 只当矩阵用：(3,3) 或 (4,4) 是共用，(count,3,3) 或 (count,4,4) 是逐根。头骨矩阵直接传这里。
  · 旧写法兼容：root_dir 传矩阵也认，但只认没有歧义的形状。count=3 时 (3,3) 一律当逐根方向。
  · 形状对不上直接报 ValueError，不猜。
  · 返回值：count=1 且 root_pos 是 (3,) 时为 (n,3)，否则为 (count,n,3)。
- `Chain.settle(root_pos, root_dir=None, capsules, wind, frames=24, root_rot=None)`：开拍前预跑。

【链条变成网格】
- `StrandMesh(n, count=1, kind='tube'|'ribbon', radius=(根,梢), width=(根,梢), seg=6)`：拓扑只建一次。
- `.template()`：给 pk.add(..., dyn=True)。
- `.verts(pts, side=None) -> (V,3)`：每帧给 pk.dyn。扁带顺着 side 方向走时不再塌成一条线，会接着用上一点的横向。

【风和碰撞】
- `gusty_wind(base, gust=0.35, turb=0.25, scale=1.2, period=2.0, seed=0, flicker=0, flicker_hz=(3,6), flicker_scale=0.3) -> fn(points, t)`：主风加阵风加湍流。flicker 是新加的一层快变小乱风，默认 0；为 0 时和旧版同种子同值，逐位相同。
- `wind_at(wind, pts, t)`、`caps_array(capsules)`、`push_out(P, C, margin)`：同前。
- 胶囊格式是 [(p0,p1,r)] 或 [(p0,p1,r0,r1)]，和 rig.py 的 sk.capsules(sol) 一样，可以直接传。

【演示镜头 shots/t_sim.py】
- 72 帧：f12 起半秒冲 6 米，f24 到 f32 用 8 帧刹停（同时前倾、下蹲），f40 到 f49 转身 180 度。
- 第 32 帧对应 S09 第 24 帧（张嘴大喊）。
- 函数 body / caps_cape / guard_cape / collar / cape_rest / hair_roots 可以照抄。
- simulate(cloth_kw=, hair_kw=, wind_kw=) 可以传参数做对比。


---

## 上墨

文件：ink.py、selftest/shots/t00.py

在自检工程目录重出演示图：
```
./ink still T00 0 --half
./ink sheet T00 --n 4
```

旧工程的一次性比较脚本和参考截图不随技能分发。

【写镜头的人只需要记一件事】
在 draw 的返回值里带上一行：
  return dict(..., ink=ink.scene_anchors(ctx, f, cv))
- 效果：排线钉在每个物体自己身上。物体动、被挡、出入画框、推拉镜头时，排线都跟着物体走。
- 要再加别的上墨参数：ink=dict(ink.scene_anchors(ctx, f, cv), boil=3)
- 不带这一行也能出图，但排线位置只能靠画面自己猜，会慢慢滑（见下面「排线钉在哪」）。

【函数】
- ink_frame(P, styles, frame_no=0, cfg=None) -> dict(rgb, tone, line, line_white)
  - 签名和返回值都没变，run.py 照常调用。
  - 同一帧出几次结果都一样（已逐位比对过）。
- scene_anchors(ctx, f, cv, zoom=1.0) -> {'anchors': {编号: [(x, y, z, r, s), ...]}, 'fpx': 焦距像素}
  - 读烘焙目录：先找 ctx.bake_dir，没有就用 work/bake/<镜头名>。
  - 按物体算钉点：同编号、整个镜头里相对位置不变、而且挨着的几个物体焊成一组。
  - 每组的钉点：物体正面表面上一个固定点投到画面上的位置，外加深度、物体半径、推拉缩放。
  - 布料、弹簧件（dyn 物体）用顶点平均位置。
  - zoom=0：关掉推拉镜头时的图样缩放。
  - 读不到烘焙数据时返回 {}，不报错。
  - 第一次调用建分组约 0.01–0.08 秒（之后缓存），每帧本身几乎不花时间。
- anchors_px(cv, {编号: 世界坐标点 或 点的列表}, radius=0.3)
  - 自己指定钉点，返回值格式同上。
  - 一个编号给多个点时，每一块按三维距离归到最近的点上。
- cfg['anchors'] 认的写法：
  - {编号: (x, y)}、(x, y, z)、[(x, y, z, r, s), ...]
  - cv.project 的原样返回值（坐标, 深度），之前会报 TypeError，现在能用
  - 写错的条目直接跳过，不让整帧出错
- hatch_layer(...)：第一版的屏幕排线函数，原样保留，上墨本身已不用。

【样式（pk.style / 各模块的 STYLES）】
FILLS = ('tone', 'black', 'accent', 'white', 'floor', 'none', 'smoke', 'stone')

字段：fill / outline / crease / hatch（排线角度）/ t_lit / t_mid / t_dark / line_k（线宽倍数）/ hatch_k（排线密度倍数）。
- 暗度 D 的定义：受光在 t_lit 时 D=0，在 t_mid 时 D=0.5，在 t_dark 时 D=1。

各填充方式：
- tone（覆盖率随暗度连续上升，均匀暗度实测）：
  - D=0.02→0.47：主排线一根根出现。t_mid 处主排线全部出齐、满宽，覆盖率 29%。
  - D=0.48→0.79：第二层交叉排线。
  - D=0.74→0.93：第三层。
  - D=0.88→1.0：所有线逐渐加粗、合上线之间的缝。
  - D≥1（也就是 t_dark）：直接涂黑。
  - 覆盖率实测：D 0.5 时 29%，0.7 时 48%，0.85 时 64%，0.9 时 72%，0.94 时 83%，0.98 时 99%，1.0 时 100%。
- black：整体涂黑，亮处出白排线。白线顺着排线方向往暗处多伸一段（只在自己那一块里伸），排成贯穿的长线。
- accent：比 tone 晚一档变暗（D≥1.2 才全黑），品牌色留得多。受光比 t_lit 高出 0.12 以后出白线。
- stone（语义变了）：
  - 受光面：白底压粗黑线，稀，不交叉。
  - 暗过 t_mid：整面翻成黑底，拉白色长线，越暗越少越细。
  - 暗过 t_dark：全黑。
  - 没写门槛时的默认值：t_lit .80 / t_mid .55 / t_dark .25 / hatch_k .6。
- smoke：整团涂黑、白色粗轮廓。受光高于 t_mid 的地方出三圈断开的白弧线。默认 line_k 1.2、t_mid .30。
- white / floor / none：行为不变。

【CFG_DEFAULT（镜头用 INK 或 draw 返回的 {'ink': {...}} 覆盖）】
沿用的参数：w_sil、w_depth、w_crease、back_k、press、taper、crease_deg、depth_k、depth_ratio、hatch_gap、hatch_w、hatch_len、cross、cross3、bend、boil、anchors、accent。

新增的参数：
- w_min=1.5：最细线宽，按实际像素计，只影响半尺寸预览。
- gap=1.1：白物体亮面贴黑底时，物体边和白轮廓之间那道黑缝的半宽。
- black_ext=0.35：黑衣服白线往暗处伸多长（× hatch_len）。
- speck=45：清掉多小的碎墨点（面积，像素，按 1080p）。
- fpx：焦距像素，scene_anchors 会自动带上。
- group_px=20：自动钉点时，相距多近的块合并。
- zref_sigma=0.15：没有钉点深度时，弯排线参照的「附近平均深度」取多大范围（× 画高）。



---

## 特效

文件：fx.py、t_fx.py

重出演示图：
```
FX_CAM=side ./ink still T_FX 13 --half && mv work/stills/T_FX_0013.png work/stills/T_FX_side_0013.png && FX_CAM=side ./ink still T_FX 22 --half && mv work/stills/T_FX_0022.png work/stills/T_FX_side_0022.png && FX_CAM=side FX_REFLECT=0.5 ./ink still T_FX 22 --half && mv work/stills/T_FX_0022.png work/stills/T_FX_sideR_0022.png && ./ink sheet T_FX --n 12 && for f in 4 7 38 64 78; do ./ink still T_FX $f --half; done
（侧面那三张先出、默认机位最后出，这样 work/bake/T_FX 留下的是默认演示。每条命令跑之前先确认没有别的 Blender 在跑。）
```

模块 engine/fx.py（镜头里 `from fx import FXSet`）。时间单位是帧，可以是小数；长度单位是米；世界 Z 朝上。同一组事件参数加同一个种子，画出来永远一样。

【常量】
- GRAV ≈ 0.0494 米/帧²：真实重力的 2.9 倍，残骸和火花默认用它。
- BLAST_R = 4.2：scale=1 时大火球的半径（米）。
- STYLES：特效编号段 20–22 的上墨样式。20 黑烟、21 亮残骸（tone）、22 暗残骸（black）。add_to 时自动登记。
- SMOKE_FILL = 'smoke'：已经换成上墨模块新加的烟团画法。改回 'black' 也能用，只改这一处常量。黑烟样式另外带 crease=0，t_lit/t_mid 抬到 1.6/1.2：不出子球分界线，太阳照到的一面也不出白弧线，看上去是实心黑团加一圈扇贝形白边。
- FIRE / HOT / WHITE：光层用的颜色。FIRE 叠回画面后正好是品牌色（默认柿子橙）。
- FB_EXT = 3.0：火球绘制框的半宽（倍半径）。框边以内 0.94 倍处强制收成 0，火舌永远不会被框截出直边。

【公用函数：抛物线 + 落地弹一下 + 停住（Boss 碎块也能直接用）】
- toss_plan(p0, v, ground=0, hr=0, grav=GRAV, bounce=0.32, slide=0.45) -> dict：只算一次。返回值里 t1 = 几帧落地，t2 = 弹那一下用几帧，p2 = 最后停在哪。hr 是物体中心离它底面的高度。
- toss_at(plan, a) -> (位置, 阶段, 本段帧数)：a 是起飞后第几帧。阶段 0 = 在飞，1 = 弹起，2 = 停住。
- toss_xf(plan, a, axis=(1,0,0), spin=0.3, q0=None, qf=None) -> 4×4 矩阵（位置 + 朝向，不含缩放）。飞的时候绕 axis 每帧转 spin 弧度；弹起时慢慢摆到 qf；停住后就是 qf。
- quat(axis, deg) -> 四元数，给 toss_xf 的 q0 / qf 用。

【FXSet(seed=0, name='fx', reflect=0.0)】特效集。build() 里加事件；三维部分进 Blender，二维部分在 draw() 里画。
- name：三维物体名和点光名的前缀。同一个场景包里放两套特效时，各起一个名字（比如 'fx'、'fx_boss'），否则会撞名。
- reflect：火球在水面上的倒影有多亮。0 = 不画（地面网格场景用 0）；水面场景建议 0.5，S10 要开。倒影只画在水面像素（ids.FLOOR）上，切成水平断纹，每两帧换一次，压在火的后面。注意 stage 模块的倒影只认 Blender 发光层，二维的火要靠这个参数自己出倒影。
- dump() -> dict：能存进 JSON 的数据（含 seed、name、reflect），放进 pk.extra['fx']。
- FXSet.load(d)：在 draw() 里从 ctx.extra['fx'] 还原，不依赖 build 时内存里的东西。
- add_to(pk, light=True)：所有事件加完之后调一次。登记黑烟和残骸（同类共用网格：4 种烟团，盒子和楔子各 1 种）和上墨样式；light=True 再加一盏点光 '<name>.light'。
- place(pk, f)：每帧调一次。摆黑烟和残骸的位置（没出现的帧不摆，等于不可见），并把点光放到这一帧最亮的火球、白闪或光柱上。
- draw(cv, f)：把二维特效画到 comp.Canvas 上。火球是不透明的：远的先画、近的盖上去，叠在一起不会冲成一块白；火身还会把它后面的墨稿涂黑（写进 cv.ink_black），所以烟和物体只有在火前面时才露出来。特效自己的白色速度线照样压在火上面。注意：别的模块在 fx.draw 之后、火的范围里画的 ink_white 白线会被涂黑；要盖在火上面的东西请先画，或者画到 'ui' 层。
- cfg(f) -> {'flash', 'invert'}：这一帧的合成参数，直接从镜头的 draw() 返回（可以再往里加 grain 等）。
- shake(f) -> np.array(3)：这一帧相机该抖的位移（米），摆相机时 eye 和 target 都加上。

【组合事件】
- blast(t, pos, scale=1, flash=0.25, smoke=True, debris=True, shake=True, ground=None, debris_speed=1.0, linger=7.0)：一次爆炸。pos 是地面上的爆点。零件是：1 道白闪、1 大 2 小共 3 团火球（带 ground，会贴地铺开）、56+30 条火花、10 团黑烟（7 团在火的上半边，3 团贴地围着火脚，挡住火和地面的交界）、9 块残骸、相机抖动。
  - debris_speed：残骸飞多高、多久停稳。1.0 时第 31–48 帧停稳，0.8 时第 27–40 帧停稳（从起爆算）。S10 要「第 50 帧后残骸落尽」，用 0.8。
  - linger：黑烟停多久。默认 7，和火差不多同时散；想要「黑烟未散」就调大，但火灭了以后剩下的烟在黑底上只剩白边。
- chain_blast(t0, start, step=(9.2,0,0), n=7, dt=1.7, scale=1.0, **kw)：连环爆，每一次晚 dt 帧、往后挪 step 米。kw 原样传给 blast（ground、debris_speed、linger、smoke、debris、shake）。S10 的写法：chain_blast(t0, start, step=(3.2,0,0), debris_speed=0.8)，再加 FXSet(..., reflect=0.5)。
- hit(t, pos, dir=(0,0,1), scale=1, invert=2, lines=6, ring=True, ground=0)：重击。包含白闪、迸火花、冲击帧（黑白反转）、lines 帧的冲击集中线、地面冲击环、相机抖动。

【单个零件】
- flare(t, pos, size=1, life=3, flash=0, power=1)：白闪，一团强光加十字星芒；地面不会把它切出直边。flash>0 时整屏也白一下。
- fireball(t, pos, radius, attack=3, life=24, burn=(.28,1), r0=.25, grow=3, rise=0, power=1, ground=None)：火球。
  - 先在 attack 帧内从 r0 倍猛涨到满，再按寿命比例 burn 从边缘烧穿。
  - 样子：白热的芯（刚炸开时一大团，外面留一圈品牌色边）；暗边、品牌色（默认柿子橙）、亮斑三档火色；顶上有又高又尖的火舌；后段里面烧出大洞和越来越密的小黑点。
  - ground：地面高度（米）。给了的话，贴地的下半团往两边铺开，和地面的交界从底边往上啃出大大小小的缺口，火脚还比上面烧得快；不给就只按深度图遮挡，而且对地面用的是球的前表面，切口是弧线。
- sparks(t, pos, dir, spread=120, n=56, speed=(.3,1.2), life=10, width=2.8, drag=.08, grav=GRAV, power=1)：三维弹道火花（带空气阻力和重力），投到画面上是一头粗一头尖的白芯短线，外面裹一层品牌色光。
- smoke(t, pos, radius, n=10, size=1, rise=1, linger=10, ground=0, low=0)：三维黑烟，疙瘩球捏成的团。从小涨大、上升，停 linger 帧左右后缩没。其中 low 团贴着地面，围着火脚均匀一圈。
- debris(t, pos, radius, n=9, size=1, speed=1, rest=10, ground=0)：三维残骸（盒子和楔子）。用 toss_plan 走抛物线、翻滚，落地弹一下并摆平，停 rest 帧后贴着地面缩没。
- ring(t, pos, r0=.3, r1=4, life=10, width=.35, power=1.2, white=.8, color=None)：地面冲击环，从 r0 扩到 r1，越扩越细越淡。pos 的 z 就是地面高度。
- slash(t, center, axis, start, radius=2, arc=150, width=.45, sweep=3, fade=5, ghosts=2, power=1)：斩击弧光。月牙形，白芯加强调色外沿；sweep 帧内扫过，再 fade 帧淡出，带 ghosts 道残影。axis 是弧面法线，从 start 方向转 arc 度（右手定则）。
- trail(f0, tips, roots, length=6, width=1, power=1)：武器拖尾。tips / roots 是从第 f0 帧起每帧的刀尖、刀根世界坐标（N×3）。画成月牙形的带子：刀尖一侧一道白芯，往刀根是三档越来越淡的饱和品牌色（默认柿子橙）；越老的部分越窄越淡。width 是带子占刀身的比例。
- pillar(t, pos, radius=.8, height=40, life=30, dots=40, power=1)：升级光柱。柱身带往上流的条纹，周围有上升的光点，地面有一圈常亮光环，每 7 帧再往外扩一圈。
- charge(t, pos, radius=3, dur=12, n=44, width=1, power=1)：聚气。光点拖着能量线绕着往 pos 吸，dur 帧后吸完。width=1 时能量线约 4 厘米粗，随远近缩放，最细不少于 1 像素。中心光球半径是 0.3×radius。
- lines(t0, t1, mode='radial'|'parallel', focus=(.5,.5), focus3d=None, angle=0, n=90, inner=.3, width=1, layer='ink_white', power=1, boil=2)：漫画速度线。
  - radial：朝焦点收尖的放射集中线。焦点可以是屏幕坐标（0..1），也可以是世界点 focus3d（每帧投影）。
  - parallel：朝 angle 度的平行线（0 = 向右，90 = 向上）。
  - 长短粗细随机，每 boil 帧换一次（一拍二）；快结束时线变少，但不变灰。
- impact(t, invert=2, flash=0)：冲击帧，从第 t 帧起 invert 帧黑白反转。
- rumble(t, amp=.1, decay=5)：相机抖动，幅度 amp 米，按 decay 帧指数衰减，由 shake(f) 取值。

【镜头里的标准写法】
build():
  fx = FXSet(7, reflect=0.5)    # 水面场景开倒影
  fx.chain_blast(30, (4,0,0)); fx.hit(...)
  fx.add_to(pk)
  for f: fx.place(pk, f); sh = fx.shake(f); pk.cam(f, G.look_at(eye+sh, tgt+sh), lens)
  pk.extra['fx'] = fx.dump()
draw():
  stage.draw(...)    # 别的东西先画
  F = FXSet.load(ctx.extra['fx']); F.draw(cv, f); return F.cfg(f)

演示镜头 shots/t_fx.py：默认是 96 帧的特效演示。环境变量 FX_CAM=side 换成照 S10 摆的侧面大全景（相机在 −Y 看 +Y，七连爆每次挪 3.2 米，debris_speed=0.8）；FX_REFLECT=0.5 打开水面倒影。


---

## 界面字

文件：over.py、t_hud.py

重出演示图：
```
./ink sheet T_HUD --n 12 && ./ink still T_HUD 87 --half && ./ink still T_HUD 72 --half
```

import over as O（只在镜头的 draw 里用，cv = comp.Canvas）。

【通用约定】
- t = 元素出现后过了几帧（24 帧每秒）。t<0 或演完了就不画；所有时长参数都按帧算。
- 尺寸一律按 1080p 像素写，内部乘 cv.k。屏幕位置 xy 是画面比例 (0..1, 0..1)。世界位置 pos 是三维点（米），内部用 cv.project 换算。
- 数值轨（hp / exp / level）可以是一个数，也可以是 [(帧, 值)] 或 [(帧, 值, 过渡帧数)]。过渡帧数 0 = 瞬间跳。帧和 t 用同一个起点。
- 颜色只有三种：O.BLACK / O.WHITE / O.ACC（= comp.ACCENT）。
- 随机数全用固定种子，同一帧出两次逐字节一样。
- 摆位要镜头自己挑：大字（片名、关卡牌、Boss 登场、LEVEL UP、拟声字）放在主体的头和身子以外；同一块画面上的元素在时间上错开。

【字体】
- O.FONTS：保留原字体表，名字 → (原文件, ttc 序号, 用途)。
- O.FONT_CANDIDATES：名字 → ((候选文件, ttc 序号), ...)，按原 macOS 路径、其他 macOS 位置、工程 `fonts/`、`INKLINE_FONT_DIR`、Linux Noto CJK、Windows 微软雅黑顺序查找。
  - 可用：xingkai / xingkai_light / weibei（繁体）/ weibei_sc（魏碑简体，新增）/ pingfang / pingfang_medium / hiragino / lanting / impact / din / menlo。
  - 按各字体的候选列表查找；都不存在时回退到可用中文字体并打印一行提示。若没有任何中文字体，则使用 Pillow 默认字体保证不崩，并提示中文可能显示方框。字体文件不随技能分发。
- 缺字处理：weibei 缺的字先退到 weibei_sc，再退到苹方和冬青黑。
- O.has_glyph(font, ch)：这个字体有没有这个字的字形。
- O.missing(s, font)：这串字里，这个字体缺哪些字。
- O.check_fonts(s)：打印每个字体在不在、缺哪些字。

【基础排字和贴图】
- O.text(s, font, size, fill, stroke, stroke_color, stroke2, stroke2_color, hatch=dict(color, gap, width, angle, fade=(a,b), broken), skew, rotate, tracking, line_gap, align, rough, dry, dry_angle, spatter, spatter_color=None, latin=None, whole=False, seed)
  → 返回 RGBA（float32，不预乘）。图的中心就是字（含描边）的中心，溅墨点不会把中心带偏。
  - latin：英文数字单独用的字体（如 'impact'）。
  - whole=True：整串换字体。font 里只要缺一个字，整串换链上下一个字体，不混排。
  - spatter：溅墨点。不描边、形状不规则、大小悬殊，只落在字的正下方（不会被读成笔画或「·」）。颜色默认同字身。
- O.stack([(img, dx, dy), ...], glow_layer=None) → (合成图, anchor, glow 图)：几张 RGBA 先合成一张再整体淡出，阴影不会从字里透出来。anchor 和 glow 图直接传给 put。
- O.put(cv, img, x, y, anchor=(.5,.5), scale, angle, alpha, glow, glow_color, glow_img)：按像素贴进 cv.ui（正确的半透明叠加）；glow>0 时同形状另加一份进 cv.light 发光。返回贴上去的像素框。
- O.wipe(img, frac, mode='lr'|'rl'|'tb'|'bt'|'c', soft, rag, seed, out=False)：笔刷式刷出；out=True 为刷掉。
- O.recolor(img, color)：同形状换一种颜色。
- O.ui_mask(cv, mask, color, alpha)：把一张整屏蒙版盖进界面层。
- O.light_mask(cv, mask, color, power)：把一张整屏蒙版加进光层。
- O.clear_mask(cv, ids='hero'|[编号]|None, pad=20, pos=(世界点, 半径米) 或它的列表, near=米) → 整屏 0..1 蒙版（1 = 主体加外面一圈）。给「别压在主体上」的东西用；什么都没盖到返回 None。

【画框工具】
- O.Sprite(w, h)：小画板，有 .poly / .line / .hatch / .mask / .paint / .stamp / .rgba。
- O.para(x, y, w, h, slant)：斜切平行四边形的四个点。
- O.tag(s, size, fill, color, font)：斜切色块小标签。
- O.brush_band(w, h, seed, dry, color, tail)：一笔刷过去的墨带。
- O.bar_image(..., segs, segs_upto=1.0)：一根斜切条。segs_upto 让分格只切到这个比例为止（条上要压数字时用）。

【11 种界面元素】
- O.status_card(cv, t, name, level, hp, exp, x=.022, y=.032, title=None, hp_max=None, hp_fmt='{}/{}', labels=None, out_at=None)
  左上玩家状态牌。
  - hp_max：「当前/上限」压在血条上靠右，数字底下不切格，不伸出牌子，不会撞 Boss 血条。
  - labels：dict(lv='LV', hp='HP', exp='EXP')，只给要改的；值为 None 就不画。中文最多两个字，放不下会自动缩小。
  - 掉血留一截品牌色残血；涨经验先出白色排线段；level 变的那一帧徽章闪白。
- O.card_xy(cv, which='exp'|'hp'|'emblem'|'name'|'right', x, y)：状态牌部件的屏幕比例坐标。'right' 是牌子右下角，用来量跟 Boss 血条的距离。
- O.boss_bar(cv, t, name, hp, title=None, pos='top'|'bottom', width=620, x=.5, label='BOSS', out_at=None)
  Boss 血条。掉血那一帧闪、抖，白色残血约 10 帧后缩回。label 可换成「精英」或 None。
  安全距离：状态牌在默认位置时右端约 x=610（1080p），血条左端（x·1920 − width/2）要 ≥ 640。
- O.boss_intro(cv, t, name, title=None, side, hold=26, y=.5, size=230, label='BOSS', max_width=0.80)
  Boss 登场：黑墨带加行楷大名字。名字太长自动缩小；阴影和字合成一张再淡出；标签行跟着名字转的 4 度走。总长 hold+14 帧。
- O.stage_card(cv, t, stage, name=None, sub=None, hold=30, y=.40, max_width=0.94)
  关卡牌：白墨带 + 品牌色方印 + 行楷关卡名。方印里的数字用 Impact；名字太长整块按比例缩小；传带「·」的一串会自动拆成两半。总长 hold+16 帧。
- O.skill_banner(cv, t, name, label='SKILL', side='left'|'right', y=.70, hold=16)
  技能横幅。「//」切口总在冲进来的那一头，字总是从左往右刷出。总长 hold+12 帧。
- O.damage(cv, t, value, pos/xy, crit=False, offset=(0,0), life=26, crit_label='暴击', seed=None)
  伤害数字。不给 seed 时按数值和偏移算，不同数字的倾角、漂移各不相同。
- O.scatter(i, r=110, seed)：第 i 个伤害数字的偏移，直接传给 damage 的 offset。
- O.combo(cv, t, hits, xy, label='连击', linger=34)：连击数。
- O.exp_gain(cv, t, amount, pos/xy, to=None, fmt='+{} EXP', fly_at=8, fly_dur=12, card=None)：「+N EXP」弹出后飞进状态牌的经验条。
- O.level_up(cv, t, word='LEVEL UP', sub=None, xy=(.5,.42), hold=40, size=290, font='impact', rays=None, clear='hero', clear_pad=20, clear_pos=None, clear_near=None)
  → 返回 {'flash': ...}，镜头里用 cfg.update(...) 并进返回值。
  - 第 0 帧字就是实的（1.55 倍），后面拖两圈品牌色轮廓残影；第 2 帧砸到原大，放射线和冲击环同时炸开。
  - rays 只给要改的（默认见 O.RAYS）：n 根数、length=(短, 长)、width=(细, 粗)、gap、skip、alpha、rest=0.3（衰减完剩多少）、decay=10（炸开后几帧降到 rest）、light、layer='ink_white'|'ui'。rays=False 不画。
  - 放射线和冲击环默认绕开主角（编号 2–19，外留 20 像素）。clear 可传编号列表或 None；clear_pos / clear_near 另加留空区。
- O.sfx(cv, t, s, pos/xy, size=230, angle=-10, style='white'|'black', font='weibei_sc', hold=12, shadow=True, rough=2.4, dry=0.35, spatter=8)
  拟声字。默认魏碑简体，整串换字体不混排；阴影和字先合成一张再淡出。
  传 'xingkai' 也行，但行楷单字「斩」像「新」，用前先出 1080p 原大看一眼。总长 hold+5 帧。
- O.title_card(cv, t, title, sub=None, xy=(.5,.45), size=230, stagger=3, sweep_at=None, hold=None, font='xingkai', latin='impact', spacing=0.07)
  片名卡。题字按真实字宽排、有疏有密；英文自动走 Impact，支持空格。扫光是一条品牌色高光带直接划过字面，光层只给外圈晕。hold 那一帧开始刷掉。
- O.typewriter(cv, t, s, xy, size=38, cps=1.0, font='hiragino', plate=True, cursor=True, hold=None)：打字机小字。光标抗锯齿、按半透明正确叠加，淡出不会抠洞。
- O.corners(cv, t, inset=34, length=70, width=5, ticks=True)：屏幕四角的手绘角标。
