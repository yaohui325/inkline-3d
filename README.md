# inkline-3d · 墨线风 3D 动画

> 一个 Claude Code 技能：**用代码做「墨线风 3D 动画」短片**。黑底、白色墨线和排线、一个品牌色做唯一焦点，带游戏化的界面层。画面、配乐、音效全部代码生成，没有手绘素材，也没有 AI 生图。

![样片](docs/example.gif)

上面是技能自带的样片《先回个消息》（约 10 秒，工程在 `example/`），下面是用同一套引擎做的第一条成片《超级个体的一天》（53 秒）里的四帧：

![成片截图](docs/film-stills.jpg)

---

## 它是怎么出片的

```
姿势写成几行数字 ──► Blender 每帧只导数据 ──► Python 上墨 ──► 光单独一层叠回去 ──► ffmpeg 拼片
（反推关节、自写的          （哪个物体 / 朝向 /        （外轮廓、折痕、        （辉光、二维特效、
  披风头发物理）              距离 / 受光）              排线、涂黑）            界面和字）
```

- Blender 只当渲染器用，不做任何美术。角色、道具、场地都是代码拼的几何体。
- 物体编号决定怎么上墨，所以同一个东西每一帧的线条都稳定；线条每 2 帧抖一次，是手绘的「沸腾」感。
- 配乐和音效也是代码合成的，音效按画面回填的帧号对齐。
- 所有随机数用固定种子：同一帧渲两次，结果逐字节相同。

## 品牌色

强调色只在工程的 `brand.json` 里设一次，披风、发光、徽章、任务栏全部跟着变。默认是柿子橙。

![同一帧换三种品牌色](docs/brand-colors.jpg)

色相任选，但要同时满足两条：

| 条件 | 范围 | 不满足会怎样 |
|---|---|---|
| 在黑底上的对比度 | 4.5 到 11 | 太暗的沉进黑里；太亮的一发光就被白光吃掉 |
| 饱和度（HSB 的 S） | 不低于 60% | 发灰发粉，和白线分不开 |

这个范围是测出来的：同一批画面换成 16 个颜色，请 3 个没看过片子的评委盲评，范围内的 8 个都能用，范围外的 8 个都有问题。下图是其中一帧的 16 色对比。

![16 色测试](docs/brand-test-16.jpg)

查一个颜色能不能用：

```bash
python tools/check_color.py "#2F9BFF"     # 可用
python tools/check_color.py "#0052D9"     # 太暗，并给出同色相里最近的可用色
```

对比度高于 8.5 的颜色（琥珀、青这一类），压在品牌色上的字引擎会自动换成黑字。

---

## 需要什么

- Claude Code
- Blender（在 5.2 上验证过）
- ffmpeg
- Python 3.10 以上（依赖只有 numpy、opencv-python、pillow、scipy）

目前只在 macOS 上用过。

## 安装

```bash
git clone https://github.com/yaohui325/inkline-3d.git ~/.claude/skills/inkline-3d
```

重启 Claude Code 后，技能列表里会出现 `inkline-3d`。

## 使用

在 Claude Code 里直接说：

```
用 inkline-3d 做一条 30 秒的动画，讲「周一早上被五个群同时 @」，品牌色 #2F9BFF
```

Claude 会按 [SKILL.md](./SKILL.md) 走四关，每一关停下来等你确认：

```
故事 ─◆─► 分镜表页 ─◆─► 动态分镜（半尺寸，带声音）─◆─► 精修 1080p ─◆─► 交付
```

每一关交给你之前，它要先自己机检、亲眼看图，并找几个没有上下文的「观众」盲测。

## 先手动跑一遍样片

不经过 Claude 也能跑。下面的命令从装环境到出 1080p 成片：

```bash
cd ~/.claude/skills/inkline-3d
tools/setup.sh example --test                # 在 example/ 里建 .venv、装依赖、检查 Blender 和 ffmpeg，并出一帧自检
cd example
PY=.venv/bin/python

$PY storyboard/make.py                       # 分镜表页 → storyboard/分镜表.html
$PY ../engine/run.py still E1C 12 --half     # 出一帧（盖章那一下）→ work/stills/E1C_0012.png
$PY assemble.py                              # 半尺寸全片，带声音 → work/film_half.mp4（约 3 分钟）
$PY check.py                                 # 机检和拼图 → work/check/
$PY assemble.py --full                       # 1080p 成片 → work/film_full.mp4（约 11 分钟）
```

每个文件是干什么的、怎么改成自己的片，见 [example/README.md](./example/README.md)。

## 目录

```
inkline-3d/
├── SKILL.md         做片流程和规矩（Claude 读这个）
├── brand.json       默认品牌色
├── engine/          引擎：README.md 讲流程和约定，API.md 讲每个模块怎么调
├── example/         约 10 秒的样片工程，新片从它复制起步
├── tools/           setup.sh 装环境 / new_film.py 起新工程 / check_color.py 查品牌色
├── selftest/        各模块的测试镜头，装完环境可以跑一帧自检
├── reference/       第一条成片的配乐脚本，只读参考
└── docs/            本页用的图
```

## 已知限制

- **只在 macOS 验证过。** 字体用的是 macOS 系统字体，不随仓库分发；别的系统会退到能找到的中文字体，字形会不一样。也可以把字体放进工程的 `fonts/` 目录。
- **渲染速度**：作者的机器（16G 内存）上，半尺寸出一帧约 5 秒；53 秒的 1080p 成片（1281 帧）整片渲了 38 分钟。
- **默认主角「柿子」是作者自己的形象。** 做你自己的片，建议照 `engine/hero.py` 的写法换成你的角色。
- 文档和代码注释都是中文。

## 致谢

「Blender 只出数据，再用代码上墨」这个做法，最早是照着抖音博主 @Vincent 的一条拆解视频学的。

## License

MIT — see [LICENSE](./LICENSE).
