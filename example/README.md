# 样片《先回个消息》

一条 9 秒多的墨线风 3D 小片，也是新片的起步件（`tools/new_film.py` 复制的就是这个目录）。

上午 9 点，柿子刚打完哈欠，一个巨大的「在吗」砸到他面前；三只小机器人冲上去顶，全被压进水里只剩天线；他跳起来一章「妥」盖下去，印飞进任务栏、亮了一格——刚把杖放下，头顶又罩下第二个气泡的影子，第二个「在吗」紧跟着压了下来。

| 项 | 值 |
|---|---|
| 时长 | 9.5 秒，228 帧（19 拍整，循环时拍子接得上），24 帧每秒，横屏 1920×1080 |
| 结构 | 片头牌（1.2 秒）+ 一段「上午 9:00」（8.3 秒），5 个镜头；片尾硬切，能接回片头循环 |
| 上屏的字 | 先回个消息、上午 9:00、在吗、1、妥 |
| 声音 | 一条不断的小曲（120 BPM）+ 咚、哐、噗、啪、叮五种音效卡帧；整片 −16 LUFS，真峰值不超过 −1 dBTP |
| 成品 | `../docs/example.mp4`（单独重编的小文件，不超过 8 MB，1080p）、`../docs/example.gif`、`../docs/example-sheet.jpg`；高码率的成片在 `work/film_full.mp4` |

## 目录

```
example/
├── storyboard/data.py     分镜数据，全片唯一来源：片名、段、镜头切分、拍点、卡点、任务栏格数、上屏的字
├── storyboard/make.py     从 data.py 生成 storyboard/分镜表.html（人读）和 shots/STORYBOARD.md（制作用）
├── shots/__init__.py      ORDER：全片镜头顺序
├── shots/plan.py          帧表 + 变速旋钮：把 data.py 的段内帧号换成全片帧号
├── shots/common.py        公共件：舞台、灯、主角和三只小机器人、道具、任务栏、时间牌、「妥」印、卡点回填
├── shots/e1_world.py      第 1 段的时间线（谁在哪一帧做什么），四个镜头共用
├── shots/et.py            片头牌镜头（时间线也写在里面）
├── shots/e1a.py … e1d.py  第 1 段按机位拆成的四个镜头，每个只放机位
├── audio_film.py          配乐 + 音效，按镜头回填的卡点对齐，出核对表
├── assemble.py            逐镜头出帧 → 拼片 → 合声音 → mp4（--docs 另出小 mp4、gif、拼图；--accent 出换色三帧）
└── check.py               机检 + 两种拼图（自己看的每 3 帧一格，盲测用的每 7 帧一格）
```

`work/` 是中间文件（帧、烘焙数据、声音、拼图），不进版本库，删了可以从头再出。

## 从零到 mp4

先按技能根目录 `SKILL.md` 的「开工三步」装好环境（Python 3.10 以上，numpy、opencv-python、pillow、scipy；Blender；ffmpeg）。
下面的命令都在本目录（工程目录）里跑，引擎在上一级的 `engine/`；`PY` 换成装好依赖的那个 Python。

```sh
cd example
PY=.venv/bin/python                # ../tools/setup.sh . 建的环境；用别的环境就换成那个 Python
export PYTHONDONTWRITEBYTECODE=1

# 1. 分镜表页和制作用分镜（改了 data.py 就重跑）
$PY storyboard/make.py                                        # → storyboard/分镜表.html、shots/STORYBOARD.md

# 2. 写镜头时：出一帧、出一个镜头的总览，亲眼看
nice -n 10 $PY ../engine/run.py still E1C 12 --half           # 盖章那一帧 → work/stills/E1C_0012.png
nice -n 10 $PY ../engine/run.py sheet E1A --n 12 --workers 2  # 12 帧总览 → work/sheets/E1A.jpg

# 3. 声音（assemble.py 每次也会自动重跑这一步）
$PY audio_film.py                                             # → work/audio/score.wav、cue_table.txt

# 4. 半尺寸动态分镜（带声音），机检，看拼图
$PY assemble.py                                               # → work/film_half.mp4
$PY check.py                                                  # → work/check/report.txt、sheet_*.jpg、blind_*.jpg

# 5. 1080p 成片，机检
$PY assemble.py --full                                        # → work/film_full.mp4
$PY check.py full                                             # → work/check/full/（和半尺寸那遍分开放）
```

技能仓库里的 `../docs/example.*` 是第 5 步加了 `--docs ../docs` 出的（mp4 另外重编到 8 MB 以内）。复制出去的新工程不要照抄这个参数，它会写到工程目录外面；要另存小 mp4、gif 和拼图，就写 `--docs <你自己的目录>`。

用时参考（16G 内存的笔记本，`--workers 2`；有区间的，大的那头是从空的 `work/` 开始）：出一帧约 7 秒，12 帧总览约 12 秒，声音约 2 秒，
半尺寸全片约 2.2 到 2.6 分钟，1080p 全片（连 docs 的小 mp4、gif 和拼图）约 8 到 11 分钟，换色三帧约 25 秒，机检约 10 秒。

用 `tools/new_film.py` 复制出去的新工程，把 `$PY ../engine/run.py` 换成 `./ink`；`audio_film.py`、`assemble.py`、`check.py`
会按「环境变量 `INKLINE_HOME`（技能目录）→ 上一级的 `engine/` → `./ink` 里记的位置」的顺序找引擎。

## 换品牌色看一眼

颜色全部来自品牌色（工程或技能目录的 `brand.json`，或环境变量 `INKLINE_ACCENT`），镜头里没有写死的色值。临时换一个颜色出一帧：

```sh
INKLINE_ACCENT="#2F9BFF" nice -n 10 $PY ../engine/run.py still E1C 12 --tag _blue   # 盖章 → work/stills/E1C_blue_0012.png
```

徽章「1」、盖章、任务栏第 1 格亮这三帧一起出、存进 docs：

```sh
$PY assemble.py --accent blue=#2F9BFF --docs ../docs
# → ../docs/example-blue-badge.jpg、example-blue-stamp.jpg、example-blue-taskbar.jpg（1080p，JPEG 质量 92）
#   原图在 work/stills/E1A_blue_0045.png、E1C_blue_0012.png、E1C_blue_0034.png
```

`../docs/example-blue-*.jpg` 就是这样出的。

## 已知弱点（盲测记录）

做完后找了没看过片子的读者，只看拼图盲测。结尾「刚回完一条，又来一条在吗」都读得出来；他们指出的弱点没有再改，留在这里当练手题：

- 「妥」盖完之后的 6.5 到 7 秒没有新看点，节奏掉下来，有人说会在这里划走。
- 7 到 8 秒冒出水面的三只小机器人，有人没认出就是前面被压下去的那三只。
- 他被第二个气泡的影子罩暗，有人读成「变灰、石化」。

## 改成你自己的片

1. 改 `storyboard/data.py`：片名、段、每段的时间牌、镜头切分、拍点（谁在第几帧做什么）、哪些拍点带音效、任务栏几格、上屏的字。
2. 跑 `storyboard/make.py`，看分镜表页。
3. 照 `shots/e1_world.py` 给每段写一个世界文件（时间线全按拍点名取帧号），照 `shots/e1a.py` 拆镜头文件（只放机位），
   在 `shots/__init__.py` 的 ORDER 里按顺序列出来。镜头文件里的 SEG / OFF / FRAMES 要和 data.py 一致，`check.py` 会核对。
4. 新的音效种类：在 data.py 的 SOUNDS 里加名字，在 `audio_film.py` 的 SFX 表里给它写一个合成函数。
5. 每写完一个镜头就出 sheet 亲眼看；全片先出半尺寸，机检、看拼图、盲测过了再出 1080p。

资源：同一时间只开一个 Blender（引擎自带排队锁），每个镜头的上墨合成最多 2 个进程（`--workers 2`），命令前加 `nice -n 10`。
