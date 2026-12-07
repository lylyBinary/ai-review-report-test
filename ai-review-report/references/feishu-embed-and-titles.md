# 飞书 docx：内嵌表刷底色 与 文档标题

## 1 底色只能靠内嵌电子表格

原生 docx 表格留不住底色：`<td background-color>`、`<span background-color>`、`<span text-color>` 三种写法写完读回都被剥成无色（表头 `<th>`、callout 的背景能留）。要彩色单元格，就把表做成内嵌电子表格。已跑通的五步：

1. **插占位**：XML 里写 `<sheet token="<任一同租户 sheet token>" sheet-id="<任一 sheet-id>"></sheet>`，`docs +update --command overwrite` 后，每个占位会变成一张**空的**内嵌表（不会复制源表数据）；再 `docs +fetch --doc-format xml` 按顺序取回新的 `sheet-id` 与 `token`（同一篇文档的多个 sheet 块共用一个 token）。
   **两个属性都不能省**：只写 `<sheet></sheet>`（`+create` 或 `overwrite` 都试过）只会落下一个没有 `sheet-id` 的空块，写数无从下手。**占位源自己建**：`sheets +workbook-create --title <临时表>` 拿一个 200×20 的空 workbook 当占位源，别借模板文档的 token——新表会建进那个 workbook，模板那次就凭空多出一堆空子表，用户翻开就看到。回读时每个 sheet 块自带 `sheet-id`+`token`（例：`<sheet id="doxcn…" sheet-id="5yTXOW" token="M7Njs…">`），按块自己带的 id 写数，不依赖顺序推测。
2. **写数**：用 `+cells-set --spreadsheet-token <tok> --sheet-id <sid> --range A2:M40 --cells @cells.json`，数组每格形如 `{"value": 22866.05}`。**不要用 `+table-put` 写数**：它落地的单元格 `number_format` 是 `@`（文本），千分位、两位小数、求和全部失效，用户一眼就说「数据格式有问题」。
3. **刷色**：`+cells-batch-set-style --spreadsheet-token <tok> --background-color "#D9EAD3" --ranges @ranges.json`，ranges 写 `"<子表显示名>!H2"`——前缀是子表显示名，不是文档 block id。
4. **收尾**：按模板的配色与字号刷表头（规格见 `default-template-blocks.md`：维度列 `#F0F4FF`、指标列 `#1C4CBA` 白字），`+dim-freeze --sheet-id <sid> --rows 1` 冻结首行，再逐列设 `--number-format` 与居中。
5. **削成实际尺寸**：内嵌子表默认 200 行 × 20 列，不处理就是一大片空格子（用户会直接说「没数据就不要这么多空格子」）。用 `+dim-delete --spreadsheet-token <tok> --sheet-id <sid> --range "<列>"|"<行>" --yes` 删到「数据行数+1 × 列数」（这条是 high-risk-write，必须带 `--yes`）。**网格线保持默认显示，不要隐藏**——用户明确说不需要隐藏。删完 `+workbook-info` 核 `row_count/column_count` 是否等于目标，并重跑一次按坐标的底色核验——删行列不会动已有底色，但要确认没删到数据。

**回读必须按坐标核，不能只数个数。** 用 `+cells-get --range A1:M40 --include value,style` 逐格看 `background_color`。数量算对但整列错位是发生过的（色刷到了「展现量／点击量」列），只比较「色块数 = 命中 ×2」查不出来。生成 ranges 时列字母按该表**模板列序下标 +1** 现算，不要凭记忆写死列位。

## 1.7 插图片与调块顺序

**插图**：`block_insert_after --block-id <锚点> --content` 里写 `<img path="@./out/xx.png" caption="图1 …" width="640"/>`，`path` 相对 CLI 进程 cwd，所以 `subprocess` 调用要显式传 `cwd=<项目目录>`；`caption` 要写（可为空串），不写会丢图注。图片块会真的上传成文档资源，返回 `block_type: image`。

**`path` 报 `file does not exist or its path is unsafe` 时，九成是文件名写错，不是路径格式错。** 合法写法只有一种：`@` 开头、相对 CLI 进程 cwd（`@./out/fig1.png`）。脚本产出的名字常带描述后缀（`fig1_cpc_cpuv.png`），手写短名 `fig1.png` 就必然报这个错——先 `ls out/` 核一遍，别去改格式。把 `out/x.png`、`@out/x.png`、`./x.png`、`out\x.png` 逐个试一遍只会白烧三轮：不写 `@` 报的是 `path must start with @`，那是另一回事。

**别拿同一张图反复试参数。** `block_insert_after` 插一次就真上传并落块，试错的每一次都留在文档里（重复图、错图注、空图注），只能事后 `block_delete` 收拾。稳妥顺序：先在本地 `os.path.exists` 确认文件名，再拿真图 + 真图注一次插；11 张图的循环里也只跑一遍，失败的那张单独重试，不整批重发。

**图落在哪一块：锚点这么选。** 已有文档要把 22 张图逐张落到自己的表下面，不必重建文档:扫一遍成文 XML，按出现顺序取每个 `<sheet>` 块之后的第一个 `<p>`，若那段含「用图建议 / 〔说明 / 高亮依据」就拿它当锚点，否则直接用 **sheet 块自身的 id**（图就紧贴表）。一次 `block_insert_after` 一张，二十几张跑一轮就完；`block_insert_after` 不改变已有块的 id，所以顺序插倒序插都行。

**只有 `path` 能落图，`img_key` 走不通。** `+media-upload` 拿到的 `file_token` 填进 `<img img_key="…">` 会报 `degrade_code=2102 Image resource resolve failed`；不带 `@` 的 `path` 报的是 `Required attribute group on <img> is missing; require at least one of: href, img_key, path, src`。跑得通的只有 `<img path="@./out/fig1.png" width="640"/>` 这一种，别再为 token 那条路烧调用。

**插完回读验证「表 → 图」配对**：按顺序抽出全部 `<sheet>` 与 `<img>`，把序列压成 `S/I` 串，应当读到 `SISISI…`（每张表后紧跟一张图）、且 `img` 计数 == `sheet` 计数。这一步专治「同一张图插了两次」「某节漏插」，比逐张看图快得多。

**图插进文档后能不能看清，由「画布英寸宽」决定，不是由 dpi 决定。** 文档里 `width="640"` 只是上限（再宽也会被缩回正文列宽），所以屏幕上的字号只跟 `figsize` 和 `fontsize` 的比值有关：`屏幕像素 ≈ fontsize ÷ 72 × 200 × 640 ÷ (figsize宽 × 200) = fontsize × 8.89 ÷ figsize宽`。按 8.8in 宽出图，8pt 落到屏幕上只有 8px——能看但要凑近；**画布宽度压到 6.0–6.6in**（8pt 约 11px），或同比例放大所有 `fontsize`。`bbox_inches="tight"` 会把溢出部分裁掉、不改变这个比值，别指望它救字号。出完图先用 PIL 算一遍 `8/72*200*640/宽` 再插文档，低于 10px 就重画。

**重画换图只能删旧块重插**：改图内容而 caption 不变时，`block_replace` 也不接资源替换——先取全部 `<img id="…">` 的块 id 逐个 `block_delete`，再按原锚点 `block_insert_after` 重插。删完 fetch 一次确认 6 个 `sheet` 块 id 没变（图块和表块是两套 id），再插。

**图插完，把「用图建议」段删掉**（它是给用户确认用的脚手架，图落地后重复）：`docs +update --command block_delete --block-id <建议段 id> --as user`，一条一次，别用逗号拼；删完 fetch 核 `用图建议` 计数为 0，且每节顺序是「h2 → 结论 → 表 → 图」。

**注意插入顺序**：同一個锚点连续插两次，后插的会排在前面。所以要「图在前、说明在后」时，先把图插在表格块后，再把说明文字插在同一个表格块后（它就落在图前面）；反之则先插文字。

**调块顺序（把结论段移到表格前）**：`block_move_after --block-id <h2 的 id> --src-block-ids "<p1>,<p2>,…"` 一次性多个块按给定顺序重排；完成后重 fetch 验证「h2 → 结论 → 表」的顺序真落地了，不要靠推测。

## 1.8 补表 / 改图 / 改格式时最容易踩的四个坑

**① 一次插两个以上 `<sheet>` 占位，新 `sheet-id` 与文档位置的对应关系会错位。** 连着两次 `block_insert_after` 插占位后，workbook 里新建的子表编号不一定按插入先后分配——出现过「文档第一节的块拿到了第二张表的 sheet-id」，写数写反、内容整块错位。规矩：插完占位先 fetch 一次，把 `block id ↔ sheet-id` 按文档顺序列出来，逐个核对「这个位置该放哪张表」，再写数；发现反了就**交换两边数据**（`+cells-set` 覆盖写 + 重刷底色），不要删块重插。

**② 占位继承源子表的尺寸，通常比需要的行数小。** 用 `<sheet token=… sheet-id=EYpVZ0>` 这类小表当占位，新表可能只有 4 行 13 列；`+cells-set --range A1:G13` 写超出会被自动扩行，不用先插行列。反过来 `+dim-delete` 删超出当前尺寸的行会报 `900015206 invalid range`，这不是错误——用 `+workbook-info` 看 `row_count/column_count`，已经等于目标就跳过。

**③ `str_replace` 的 `--content` 会把 HTML 标签转义成字面文本。** 想把一句改成加粗的 `1. 优质词包（双优）：`，传 `<p><b>1. …</b></p>`，文档里出现的是 `&lt;b&gt;1. …`，加粗没生效还多了乱码。要带格式（加粗、斜体、换段）就用 `block_replace` 整块重写；`str_replace` 只用来改纯文本。

**④ 图片 caption 是块属性，`str_replace` 改不到。** 中途补表会把后面的图号顶掉，重编号唯一可行的办法是 `block_delete` 掉旧图、按新 caption 重新 `block_insert_after`；编号按文档出现顺序连续，交付前整篇过一遍，别留下两个「图5」。

另：`+cells-batch-set-style` **没有 `--sheet-id`**，sheet 由 ranges 前缀（子表显示名）指定，带上 `--sheet-id` 会直接报 unknown flag。单列 `+csv-get` 也有行上限（36,000 行请求只回 20,000 行且无警告），一列一次也按 ≤9,000 行分段读。

## 1.11 值 + 样式一次写完（cells-set 带 cell_styles）

上面五步可以压成两步：`+cells-set` 的每格除了 `value`，还能带 `cell_styles`，写数的同时把表头深蓝、维度列浅灰、总计行浅蓝、命中行标黄、数字格式一起落地，**不必再调 `+cells-batch-set-style`，也不必逐列设 `--number-format`**。

```json
[[{"value":"消费","cell_styles":{"background_color":"#1C4CBA","font_color":"#FFFFFF","font_size":10,"font_weight":"bold","horizontal_alignment":"center","vertical_alignment":"middle"}},
  {"value":436045.55,"cell_styles":{"font_size":10,"horizontal_alignment":"center","vertical_alignment":"middle","number_format":"#,##0.00"}}]]
```

要点：

- `cell_styles` 可用键：`background_color` / `font_color` / `font_size` / `font_weight` / `font_style` / `font_family` / `horizontal_alignment` / `vertical_alignment` / `number_format` / `word_wrap`。**加粗是 `font_weight: "bold"`，不是 `font_style`**（后者只有 `normal` / `italic`）。
- **每一格都要带 `number_format`**，否则整表回到文本 `@`，千分位和百分比全失效；百分比存小数配 `0.00%`，金额配 `#,##0.00`，计数配 `#,##0`。
- 清格写 `{"value": ""}`，别写 `{}`（那是「不改动」）。分组表组内留空的维度格、小计行的第二列都用空串。
- 数组维度必须与 `--range` 严格一致（`A1:M10` 就是 10 行 × 13 列），少一格就整段错位；先用 `string.ascii_uppercase[列数-1]` 算末列字母，别手写。
- **笔记 / 文档链接列用 `rich_text` 写超链接**，不要落裸长 URL：`{"rich_text":[{"type":"link","text":"看笔记","link":"https://…"}]}`。达人表每个达人取消费最高那条笔记的链接填进去。
- 写完 `+dim-delete --yes` 削到实际尺寸，再 `+dim-freeze --rows 1 --cols 0` 冻结首行（这条是**全量设置**，不写 `--cols 0` 会把已冻的列解除）。

**回读的返回结构和写不一样，别按写的样子去解析**：`+cells-get` 是 `data.ranges[0].cells`（二维数组，每格带 `value` + `cell_styles`），不是 `data.values`、也不是 `annotated_csv`；`+csv-get` 回 stdout 才是 `data.annotated_csv`，而它 **`--output-path` 落盘的 JSON 是顶层 `{actual_range, annotated_csv}`，没有 `data` 这层**——照 `d["data"]` 取会 KeyError。落盘后先 `json.loads(...)["annotated_csv"]` 再按 `[row=N]` 切。

## 1.12 整篇一次建（create + 全部占位）的五个实测点

**① 回读到的内嵌表 token 不是占位源的 token。** 用自己 `+workbook-create` 的 workbook 占位、`docs +create` 之后，文档会另建一个 workbook，所有 sheet 块共用这个**新** token，sheet-id 也全是新号；写数一律用 fetch 里每个 `<sheet>` 块自己带的 `token` + `sheet-id`，别拿占位源的 token 去调 `+cells-set`。`+create` 返回的 `new_blocks[].block_token` 形如 `<新token>_<sheet_id>`，可以先用它认一遍对应关系。

**由此定下写数顺序，不能反：先建文档 → fetch 取新 token/sheet-id → 再写数。** 占位只生成空表，不会把源 workbook 里填好的数据带过去（`+command block_replace` 是唯一会复制源表内容的路径，见 §1.6）。反过来先在自己 `+workbook-create` 的 workbook 里把二十几张表连值带样式写完、再插占位建文档，结果是文档里二十几张全空表，前面那轮写数整体白做——判断依据很好认：拿占位源的 spreadsheet token 去 `+workbook-info` 查，它还是原来那批 sheet-id，而文档里 sheet 块的 id 一个都对不上。

**② 一次 create 写入全部占位时，子表顺序与文档顺序一致**（§1.8① 的错位只在多次 `block_insert_after` 逐个插占位时出现）；但**「文档顺序」是正文里 `<sheet>` 的先后，不是你建 workbook 时的建表顺序**——两者可以完全不同（正文第一节放的是第 12 张表）。可靠写法：读回成文 XML 按出现顺序抽出全部新 `sheet-id`；再读自己写的 body.xml 按顺序抽出占位 sheet-id → 表名；两者按位置 zip 就是正确映射（`zip(old_ids, new_ids)`）。照建表顺序硬配会整体错一位，症状好认：`diff_columns.py` 报「2.1投流端整体数据 缺['投放位置'] 多['内容类型']」——每节都拿了邻居的位置，改数据没用，得重排映射后整篇重写。

**③ 成本/比率列给 3 位小数（`#,##0.000`）。** 结论正文引用的是同一批数字，2 位会让表里显示 0.64、正文写 0.639，用户逐项核对时当成数据错。分工：消费与 CPM/CPE 用 `#,##0.00`，CPC/CPUV/CPI/CPTI 用 `#,##0.000`，ROI `#,##0.00`，均单价 `#,##0`，计数 `#,##0`，CTR `0.00%`，无值格写文本「—」配 `@`。

**④ 削尺寸（`+dim-delete`）和核色（`+cells-get` 逐格看 `background_color`）都要做，但别把核色永远排在最后。** 每张表要 3 次调用（删行、删列、冻结首行），十几张表就是三四十秒，跑完很容易在「还没核色」的地方被截断。稳的做法：写数 + 削尺寸按批次跑完，**核色与写数交替做**（写完一批就回读一批），不要留成收尾时的一次性大扫。

**⑤ 重写整套表前先清空，清空范围按实际网格给；写入会自动扩行扩列。** `+cells-clear --spreadsheet-token <tok> --sheet-id <sid> --range A1:<末列><row_count> --scope all --yes`——内嵌表削过后可能只剩 4 行 11 列，写死 `A1:T200` 会报范围超界；范围一律取自 `+workbook-info`。反过来 `+cells-set` 写超出当前尺寸时**行和列都会自动扩**（实测 14 列的表写 `A1:Y36` 直接变成 25 列，不用先 `+dim-insert`）；写完再统一 `+dim-delete --yes` 削回目标尺寸，并回读末行首格必须是「总计」。

## 1.9 段落里想让一段字“看着不一样”，只剩斜体

飞书 docx 对段落内的 span 一样会剥样式：`font_color`、`font_size`、`text-color` 三种写法读回都没了，只有 `<em>`（斜体）能留。所以「数据来源 / 依据」这种要**一眼能认出、一键能删掉**的旁注，统一写成 `<em>〔来源：信息流汇总 · CPUV 列〕</em>`：斜体负责区分，全角括号负责能搜到（搜「〔来源」批量删）。

别浪费时间去试颜色和字号——试完也是回到斜体，多花两轮。若真需要整段视觉区分（大段提示、注意事项），用 callout 块，它的底色是能留住的（表头 `<th>`、callout 例外，见 §1）。

## 1.10 模板实测样式（照抄用）

从一篇已交付复盘的内嵌表回读出来的真实规格（不是推测值）。换项目时以当次模板回读为准，下面只是常见的一套：

| 位置 | 背景 | 字色 | 字号 |
|---|---|---|---|
| 表头行 | `#1C4CBA`（深蓝） | `#FFFFFF` 白色加粗 | 10 |
| 维度列数据格（第 1 列 / 分类列） | `#F8F9FA`（浅灰） | 黑 | 10 |
| 命中格 | `#FFF6A8`（灯黄） | 黑 | 10 |
| 总计行 | 维度列仍是 `#F8F9FA`，其余无色 | 黑 | 10 |

**标黄不是整行，是「维度列 + 命中的指标格」**：前端优（CTR 高于基准 且 CPC 低于基准）标 CTR、CPC 两格，站外优（CPUV 低于基准）标 CPUV 格，两个都优就把三格都标上；长尾/无量的行照标不设消费门槛。整行涂黄是另一类模板的写法，别套到「单格标黄」这种模板上。

**数字格式跟列绑定，别整表套一种**：

| 列型 | number_format |
|---|---|
| 消费 / CPC / CPE / CPTI / CPUV / 任何成本 | `¥#,##0.00;[Red](¥#,##0.00)` |
| 费用占比 / CTR / 引流率 / 店铺访问率 | `0.00%` |
| 展现量 / 点击量 / 阅读量 / 互动量 / UV | `#,##0` |
| 有值但口径不可用的格 | 写文本「—」，不要写 0（0 会被当成真数去比大小） |

百分比列底表常是 `"7.51%"` 字符串，先 `float(s.replace("%",""))/100` 再配 `0.00%`，别拿 7.51 直接配。

## 2 文档标题

- XML 覆盖时标题由 `<title>` 决定，content 必须带。
- markdown 覆盖（`--doc-format markdown`）时，正文第一个 `# 标题` 会被当成文档标题；下次覆盖换个 H1，名字就被改回去。
- 单独改名：`lark-cli drive files patch --file-token <docx token> --type docx --data '{"new_title":"新名字"}'`。body 字段是 `new_title`，写 `name` 会报 `981002 params error`。

## 1.5 写数写成文本的补数写法

具体参数与百分比坑见上一步（第 2 步）。另记两点：百分比列底表常是 `"35.35%"` 字符串，先 `float(s.replace("%",""))` 再写，配 `0.00"%"`；直接把 `35.35` 配 `0.00%` 会显示成 3535%。表头行可以留文本，别对整表套 `@`。

## 1.6 把已有的原生表换成内嵌表

用 `docs +update --command block_replace --block-id <原生表 id> --content @sheet.xml`（内容就是 `<sheet token="…" sheet-id="…"></sheet>`）。两种写入路径行为不一样，别搞混：

- `--command append` / `overwrite` 遇到占位 → 建一张**空表**。
- `--command block_replace` 遇到占位 → **复制源表的数值和格式**（尺寸也一样）。所以换完必须：① 用 `+cells-set` 重写成本次的数据；② 把复制过来的残留底色清掉（旧表里的优质行黄 `#FFF258`、总计行浅蓝都会带过来），再刷新样式；③ `+dim-delete --yes` 削到实际尺寸；④ 按坐标回读核一遍。
