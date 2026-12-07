# 出图：CSV 形状、命令、标签自检

SKILL.md 方法 6 讲「什么时候用哪种图、字不能压字」；这篇讲**怎么跑**和**怎么验**。

## 1 两个脚本的分工

| 脚本 | 负责 | 输入 |
|---|---|---|
| `make_charts.py` | 四象限 / CPUV 排名条 / 消费环形，**自己从 CSV 算基准和双优** | 明细 CSV（有消费、点击量、UV 或 CPC、CPUV 列，可带总计行） |
| `chart_extra.py` | 10 种图型，**只画不算** | 已算好指标的 CSV，`--kind` 选图型 |
| `chartlib.py` | 配色、字体、`fit_labels`、`wrap_title`、`check_overlap`、`tidy` | 被上面两个 import，**必须一起拷走** |

**CSV 里带上「任务期消费」列**：`make_charts.py` 和 `compute_hits.py` 认到它就用它算 CPUV（口径：只有 CPUV 用任务期消费，其余指标用消费）；没有这列会退回用消费算并打印警告，数值约高 0.9%。同一批数据对比：带列 CPUV 0.967、不带 0.978，双优名单不变。

跑法统一：`uv run --python 3.11 --with matplotlib python <script> <csv> ...`（3.11 + matplotlib ≥3.6 才保得住笔记名里的 🏠）。

## 2 各图型的 CSV 形状

首列一律是标签。第一个图是示例，其余照这个规律。
| kind | 列 | 示例 |
|---|---|---|
| `compare` | 首列标签，其余每列一个指标 | `场域,CPC,CPUV` + 信息流/搜索 两行 |
| `line` | 首列时间，其余每列一条线 | `周度,新增种草,深度种草` |
| `stacked` | 同上，画堆叠量 | `周度,A类,B类` |
| `stacked100` | 同上，折算成占比 | 同上 |
| `bubble` | 必须含 `消费`、`CPUV`，可选第三列当气泡大小（点击/UV） | `人群,消费,CPUV,站外活跃UV` |
| `pareto` | 首列标签 + 第二列规模值 | `词包,消费` |
| `treemap` | 同上 | `词包,消费` |
| `heatmap` | 首列行标签，表头其余是列标签，格内是值 | `人群,W37,W38,W39` |
| `funnel` | 首列环节名 + 第二列量 | `环节,人数` |
| `waterfall` | 首列项名 + 第二列增减值；**首行=起点、末行=终点** | `项目,金额` |

`pareto` / `treemap` / `funnel` / `stacked*` 会自动跳过标签里含「总计 / 小计 / 合计 / 总数」的行，CSV 里带着总计也不会把它画成最大一块；跳过时打印「（跳过 N 行总计/小计）」。

```bash
# 例：词包消费结构
uv run --python 3.11 --with matplotlib python scripts/chart_extra.py kw.csv \
  --kind treemap --out out_kw --title "词包消费结构：品类词占 36.5%，前两类吃掉六成"
```

## 3 脚本认列的两个坑（改口径时最容易漏在这）

1. **模糊匹配「UV」会把 `CPUV` 列抢走。** 列名按包含关系找时，`UV` 是 `CPUV` 的子串，`ΣUV` 变成「各对象 CPUV 之和」（几十），基准 CPUV 被算成 4,238 这种鬼数、双优一下子冒出 17 个。UV 列的排除词必须写全：`成本 / 率 / CPUV / CPU`。改完拿一份「只有消费、CPC、CPUV 三列」的 CSV 跑一次，基准应当落在合理量级（个位数），不是几百上千。
2. **基准一律按 `Σ分子 ÷ Σ分母` 重算，不直接信总计行。** 总计行可能缺、可能手填、可能字段错位；只有表里根本没有点击量 / UV 列（直接给了 CPC/CPUV）时，才退回总计行，再没有就按消费加权并打印提示。

**改口径时，脚本也是一份实现，必须跟文档一起改。** 文档那边统一了、`scripts/*.py` 里还按旧分子算，表格和图就会各是一套（实测发生在 CPUV 上：文档写任务期消费，两个脚本仍用消费）。做法：① grep `Σ`、`÷`、指标名，把 `scripts/` 也扫进去；② 拿同一份 CSV 分别跑「带目标列 / 不带目标列」两遍，看基准是否符合同比例缩放（例如 0.978 → 0.967，约 −0.9%）；③ 名单进出为 0 才算改一致。

## 4 标签不能压字：三个根因（都踩过）

1. **顺序**：`fit_labels` 必须放在 `tight_layout()` **之后**。先放标签再压缩布局，点位一挤，标签就叠一起。
2. **对数轴**：有 `ax.set_xscale("log")` 时，必须在放标签**之前**设好刻度；否则标签按线性变换算位置，全都飘走。
3. **单位**：位置来自 `transData`（像素），而字号、偏移是 pt。200dpi 下差 2.78 倍，混着算就永远判不出碰撞。`fit_labels` 内部统一换成 pt 再比。

其他规则（已固化在 `fit_labels` 里）：右侧放不下时自动翻到点的左侧（`ha="right"`）；依次试 0、上一格、下一格、上两格……；移动超过一格画浅灰引线；标签宽度按「中文 1.3 字宽、英文 0.6 字宽」估算。

## 5 出图后必须自检

```python
from chartlib import check_overlap
check_overlap(ax)   # ✓ 标签自检通过：9 个标签，0 重叠 ／ ⚠ 标签重叠 3 处：A×B；…
```

**不要靠看图和 AI 视觉判断是否重叠。** 视觉对细小文字会漏报，对带引线的标注会误报（把引线当成字的一部分，报出一堆并不存在的重叠）——本轮就被误报过 16 处。一律以渲染后的包围盒为准，且必须用 `Text.get_window_extent(t, renderer=r)`；`Annotation.get_window_extent` 会把箭头算进去，包围盒高得离谱。

排查时把实际情况打出来最省时间：

```python
t = [t for t in ax.texts if t.get_text().strip()][0]
b = Text.get_window_extent(t, renderer=r)      # x0/x1/y0/y1 用像素
print(t.get_text(), b.x0, b.x1, b.y0, b.y1)    # 高度应≈字号×1.2×dpi/72
```

## 6 字号与画布宽度

文档里图宽上限 640px，再宽也被缩回正文列宽，所以屏幕字号只取决于 `fontsize ÷ figsize宽`：

```
屏幕像素 ≈ 8.89 × fontsize ÷ figsize宽(inch)
```

8.8in 宽把 8pt 压成 8px（要凑近看），压到 6.0–6.6in 才落到 11px 左右。`bbox_inches="tight"` 不改变这个比值。出完可以先用 PIL 量一遍，低于 10px 就缩画布或同比例放大字号。

## 7 配色与图注

- 3 色为限：绿 `#6FA86F`（达标/增长）、蓝 `#6E9BC4`（次优/下降）、灰 `#C9CDD2`（未达标/其他）。第 4 类起用 `EXTRA` 里的浅色，别引入新色系。
- 不用 3D。**双 Y 轴只给量级差 10 倍以上的互补指标**（周度履约量 vs 单位成本：活动 UV 23–38 万 对 CPUV 0.4–2.0），左右轴各自标单位、柱与线分色、只留一个图例；同量级的两三个指标仍画两张图，别硬塞一张。
- 标题写结论不写目录，名单和数字由数据现算；超 30 字用 `wrap_title` 折行。
- 缺值的行不进图，但图注要写「画了 N 个，另 M 个因 UV 为 0 未画」，否则用户会拿图上点数去对表里的行数。

## 8 十几张图、形状各不相同：写一个自绘脚本

十个板块十种形状时，别一张张凑 `chart_extra.py` 的 CSV（一个 CSV 只出一种 kind，形状还得现对）。写一个脚本一次出全：

- 输入一份 json，按表名分 key（`{"T1": [...], "T6": [...], "week": [...]}`），**数据从线上内嵌表现回读现拼**，不读本地旧中间产物。
- 一张图一个函数 + 一句 `save(fig, "out/figN_<slug>")`，文件名带序号、重跑覆盖；`out/` 放项目工作目录，不进技能包。
- 图上规矩照 §5 / §6：`figsize` 宽 6.4in、字号 8–9、三色、条形值标签放条端且 `xlim` 留 30–50% 给字、散点只标 ≤8 个点（消费 Top N + 指标最差 2–3）、标题写成结论句。
- **自绘也必须跑标签自检**：`from chartlib import check_overlap`，每个 `ax` 都 `check_overlap(ax)` 打一遍（§4），不要靠看图判断。
- 中文字体**不要写死**：`chartlib` 启动时已按平台挑好（Windows 落雅黑、Mac 落苹方、Linux 落思源/文泉驿），自绘脚本直接 `from chartlib import FONTS` 复用，或照 `chartlib._pick_fonts()` 的候选列表挑——写死 `Microsoft YaHei` 在 Mac 上整张图会变方框。`axes.unicode_minus=False` 照设；达人名 / 人群包名先剥 emoji 与非 BMP 字符再进标签。

- **`chartlib.annotate_bar` 只服务纵向柱状**：签名是 `(ax, xs, ys)`，`xs` 传位置、`ys` 传值，内部用 `fmt.format(y)` 格式化——横向条形传 `(names, vals)` 会报 `ValueError: Unknown format code 'f' for object of type 'str'`。横向条形的值标签自己写三行：`ax.text(v, name, " " + fmt.format(v), va="center", ha="left", zorder=6)`，再 `set_xlim(0, max*1.3)` 留出文字位。
- **`fit_labels(ax, points, texts)` 的 `texts` 是字符串列表**，它内部自己 `ax.annotate` 建文本；先 `ax.text(...)` 再把 `Text` 对象列表传进去会报 `TypeError: 'Text' object is not iterable`。
- **`ax.pie()` 不要按三个返回值解包**：部分版本只回 `(wedges, texts)`，`w, _, at = ax.pie(...)` 直接报 `not enough values to unpack`。取 `wedges = ax.pie(...)[0]`，扇区角度从 `wedges[i].theta1 / .theta2` 算。

**从内嵌表回读的数是格式化字符串，不能直接 float。** `+cells-get --include value` 返回 `data.ranges[0].cells`，格值形如 `"947,275.85"`、`"9.10%"`、`"0.639"`、`"—"`。统一走一个 `to_num()`：去千分位、`%` 结尾的先 `float(s[:-1])/100`、`—`/空串 → `None`；否则要么 `float()` 报错，要么把 9.10% 当 9.1 画出去。
