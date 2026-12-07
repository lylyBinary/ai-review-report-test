#!/usr/bin/env python3
"""从复盘 CSV 出三张图：四象限、CPUV 排名条、消费环形。

用法（本机没有 matplotlib 就让 uv 临时拉一份；Windows 把 python 换成 python 即可，macOS 上就是 python3）：
    uv run --python 3.11 --with matplotlib python make_charts.py 数据.csv --out ./out
    uv run --python 3.11 --with matplotlib python make_charts.py 数据.csv --out ./out --top 10

参数只有位置参数 csv 加 --out / --top / --min-spend / --title-min-pct，**没有 --sheet**
（工作表名由导出的 CSV 内容决定，不是命令行参数）。

规则（与 SKILL.md 一致）：
- 一表一图，标题写结论不写目录，标题里的名单和数字全部由数据现算，不许手写。
- 双优 = CPC 与 CPUV 同时优于总计行；绿=双优、蓝=单优、灰=未达标，不加第四色。
- 全篇最多 3 色：绿 #6FA86F / 蓝 #6E9BC4 / 灰 #C9CDD2。
- 成本轴可不从 0 起，但要在轴标签注明；消费跨度超 50 倍改对数横轴。
- 输出 PNG 200dpi，文件名固定（01/02/03），重跑覆盖，不产出 v2/final。

数值一致性只能靠这里 print 出来的数和标题核，不要用看图工具读数字。
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

try:  # 与 chart_extra.py 共用标签避让/标题折行
    from chartlib import check_overlap, clean_label as _cl, fit_labels, wrap_title
except Exception:  # 单独拷走脚本时降级
    fit_labels = None

    def wrap_title(ax, text, width=30, fontsize=10.5):
        ax.set_title(text, fontsize=fontsize, loc="left")


SUM_PREFIX = re.compile(r"^(求和项|求和|sum\s*of)\s*[:：]\s*", re.I)
ROW_PREFIX = re.compile(r"^\[row=(\d+)\]")
TOTAL_LABEL = ("总计", "合计", "小计", "总数")

GREEN, BLUE, GREY = "#6FA86F", "#6E9BC4", "#C9CDD2"

# 笔记名里的 🏠 这类 emoji 要保留（是她的真实命名），但雅黑/黑体没有 emoji 字形。
# matplotlib ≥3.6 支持按字形回退，配 Segoe UI Emoji 就能中英 emoji 混排；
# 更老的版本只能把 emoji 剥掉，并在输出里提示。
# 中文字体不写死（Mac 上没有雅黑，写死就整张图变方框）：chartlib 已经按平台挑好了，
# 这里优先复用它；单独拷走本脚本时用同一套候选自己挑一遍。
_VER = tuple(int(x) for x in matplotlib.__version__.split(".")[:2])
HAS_FALLBACK = _VER >= (3, 6)

try:
    from chartlib import FONTS as _FONTS  # noqa: E402
except Exception:  # 单独拷走脚本时降级
    _FONTS = None

if not _FONTS:
    try:
        from matplotlib import font_manager as _fm
        _avail = {f.name for f in _fm.fontManager.ttflist}
    except Exception:  # noqa: BLE001
        _avail = set()
    _CAND = [
        "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Heiti SC",
        "Songti SC", "Arial Unicode MS", "Noto Sans CJK SC", "Source Han Sans SC",
        "WenQuanYi Micro Hei", "SimHei",
    ]
    _FONTS = [n for n in _CAND if n in _avail] or ["sans-serif"]

_EMOJI = ["Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji"] if HAS_FALLBACK else []
plt.rcParams["font.family"] = ["sans-serif"]
plt.rcParams["font.sans-serif"] = list(_FONTS) + _EMOJI + ["sans-serif"]
plt.rcParams["axes.unicode_minus"] = False


EMOJI = re.compile(
    "[" "\U0001F000-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF"
    "\U0000FE00-\U0000FE0F" "\U00002B00-\U00002BFF" "\U00002190-\U000021FF" "]+")


def clean_label(s: str, n: int = 16) -> str:
    """emoji 能保留就保留（她的笔记名里 🏠 是有意义的）；老版 matplotlib 缺字形才剥掉。"""
    s = (s or "").strip()
    if not HAS_FALLBACK:
        s = EMOJI.sub("", s).strip()
    return s[:n]


def norm_header(s: str) -> str:
    s = SUM_PREFIX.sub("", (s or "").strip().replace("　", " "))
    return re.sub(r"\s+", "", s).upper()


def parse_num(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s or s in ("-", "--", "—"):
        return None
    if any(k in s.upper() for k in ("#DIV/0", "#VALUE", "#N/A", "NAN", "NONE", "INF")):
        return None
    pct = s.endswith("%")
    s = s.replace("¥", "").replace("￥", "").replace(",", "").replace("，", "").replace("%", "").replace(" ", "")
    try:
        x = float(s)
    except ValueError:
        return None
    return x / 100.0 if pct else x


def pick(headers, cands, exclude=()):
    nh = [norm_header(h) for h in headers]
    for c in cands:
        c = norm_header(c)
        if c in nh and not any(e in nh[nh.index(c)] for e in exclude):
            return nh.index(c)
    for c in cands:
        c = norm_header(c)
        for i, h in enumerate(nh):
            if c in h and not any(e in h for e in exclude):
                return i
    return None


def load(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        sys.exit("CSV 是空的")
    return rows[0], rows[1:]


def build(path, min_spend=0.0):
    headers, body = load(path)
    i_spend = pick(headers, ["消费", "消耗", "花费", "消费金额"])
    i_click = pick(headers, ["点击量", "点击数", "点击"])
    i_uv = pick(headers, ["进店UV", "站外活跃UV", "活跃UV", "UV"], exclude=("成本", "率", "CPUV", "CPU"))
    i_cpc = pick(headers, ["CPC", "平均点击成本", "点击成本"])
    i_cpuv = pick(headers, ["CPUV", "单次成本", "UV成本"])
    i_task = pick(headers, ["任务期消费", "小红星任务期消费", "任务期花费"], exclude=("成本",))
    if i_spend is None:
        sys.exit("找不到消费列")
    if i_task is None:
        print("⚠ 没找到「任务期消费」列：CPUV 退回用「消费」算，与口径差约 0.9%（信息流）")

    def metrics(row):
        spend = parse_num(row[i_spend]) if i_spend < len(row) else None
        task = parse_num(row[i_task]) if i_task is not None and i_task < len(row) else None
        click = parse_num(row[i_click]) if i_click is not None and i_click < len(row) else None
        uv = parse_num(row[i_uv]) if i_uv is not None and i_uv < len(row) else None
        cpc = parse_num(row[i_cpc]) if i_cpc is not None and i_cpc < len(row) else None
        cpuv = parse_num(row[i_cpuv]) if i_cpuv is not None and i_cpuv < len(row) else None
        if cpc is None and spend is not None and click:
            cpc = spend / click
        if cpuv is None and uv:
            # 口径：CPUV 分子＝任务期消费（有就用），没有才退回消费
            cpuv = (task if task is not None else spend) / uv
        return spend, click, uv, cpc, cpuv

    total, data = None, []
    for row in body:
        if not row:
            continue
        label = ROW_PREFIX.sub("", row[0]).strip()
        if not label:
            continue
        if any(t in label for t in TOTAL_LABEL):
            if total is None and "总计" in label:
                total = row
            continue
        data.append((label, row))

    if total is not None:
        s, c, u, cpc_b, cpuv_b = metrics(total)
    else:
        s = sum((metrics(r)[0] or 0) for _, r in data)
        c = sum((metrics(r)[1] or 0) for _, r in data)
        u = sum((metrics(r)[2] or 0) for _, r in data)
        cpc_b = s / c if c else None
        cpuv_b = s / u if u else None

    pts = []
    for label, row in data:
        spend, click, uv, cpc, cpuv = metrics(row)
        if spend is None or cpc is None or cpuv is None or spend < min_spend:
            continue
        pts.append({"label": label, "spend": spend, "cpc": cpc, "cpuv": cpuv,
                    "double": (cpc_b is not None and cpuv_b is not None and cpc <= cpc_b and cpuv <= cpuv_b),
                    "single": (cpc_b is not None and cpuv_b is not None and (cpc <= cpc_b or cpuv <= cpuv_b))})
    if not pts:
        sys.exit("没有可用数据行（检查分母为 0 的行是否全被跳过）")
    return pts, cpc_b, cpuv_b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out", default="./out")
    ap.add_argument("--top", type=int, default=10, help="排名条取前 N 项")
    ap.add_argument("--min-spend", type=float, default=0.0)
    ap.add_argument("--title-min-pct", type=float, default=1.0,
                    help="消费低于全表该百分比的行走势图照画，但不参与标题的最值选取（默认 1%%）")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    if not HAS_FALLBACK:
        print(f"⚠ matplotlib {matplotlib.__version__} 太老，不支持字形回退，图里会把 emoji 剥掉。"
              f"要保留 emoji 就用：uv run --python 3.11 --with matplotlib python {os.path.basename(__file__)} ...")
    pts, cpc_b, cpuv_b = build(args.csv, args.min_spend)
    n = len(pts)
    doubles = [p for p in pts if p["double"]]
    total_spend = sum(p["spend"] for p in pts)
    mean_spend = total_spend / n
    # 标题里的「最低/最高」只从有量的行里选：消费不到全表 1% 的长尾照画，但不进标题，
    # 否则会出现「真皮床 ¥2 CPUV 2.00 最低」这种看着像发现的假结论。
    floor = total_spend * args.title_min_pct / 100.0
    eligible = [p for p in pts if p["spend"] >= floor] or pts
    thin = [p for p in pts if p["spend"] < floor]
    by_cpuv = sorted(eligible, key=lambda p: p["cpuv"])
    cheapest, priciest = by_cpuv[0], by_cpuv[-1]

    print(f"有效行 {n}，双优 {len(doubles)}")
    print(f"基准：CPC {cpc_b:.4f} / CPUV {cpuv_b:.4f}｜消费均值 {mean_spend:,.0f}")
    print(f"CPUV 最低：{cheapest['label']} {cheapest['cpuv']:.2f}｜最高：{priciest['label']} {priciest['cpuv']:.2f}")
    print("双优名单：" + ("、".join(p["label"] for p in sorted(doubles, key=lambda x: -x['spend'])) or "无"))
    if thin:
        print(f"⚠ 长尾行 {len(thin)} 个（消费 < 全表 {args.title_min_pct}%），图里照画但不进标题："
              + "、".join(f"{p['label']} ¥{p['spend']:,.0f}" for p in thin))

    # 图1 四象限
    use_log = max(p["spend"] for p in pts) / max(min(p["spend"] for p in pts), 1) > 50
    fig, ax = plt.subplots(figsize=(7.2, 4.6), dpi=200)
    for p in pts:
        color = GREEN if p["double"] else (BLUE if p["single"] else GREY)
        ax.scatter(p["spend"], p["cpuv"], s=46, color=color, edgecolor="white", linewidth=0.6, zorder=3)
    ax.axhline(cpuv_b, color="#999999", ls="--", lw=0.9, zorder=2)
    ax.axvline(mean_spend, color="#999999", ls="--", lw=0.9, zorder=2)
    if use_log:
        ax.set_xscale("log")
    ax.margins(x=0.14, y=0.12)
    focus = sorted(pts, key=lambda p: -p["spend"])[:6] + doubles
    seen, labels_pt, labels_tx = set(), [], []
    for p in sorted(focus, key=lambda x: -x["spend"]):
        if p["label"] in seen or len(labels_pt) >= 9:
            continue
        seen.add(p["label"])
        labels_pt.append((p["spend"], p["cpuv"]))
        labels_tx.append(clean_label(p["label"], 8))

    ax.set_xlabel("消费（元）" + ("　对数刻度" if use_log else ""), fontsize=9)
    ax.set_ylabel("CPUV（元）", fontsize=9)
    ax.tick_params(labelsize=8)
    ax.set_title(f"{clean_label(cheapest['label'], 14)} CPUV {cheapest['cpuv']:.2f} 最低，"
                 f"{clean_label(priciest['label'], 14)} {priciest['cpuv']:.2f} 最高",
                 fontsize=10.5, loc="left")
    ax.grid(axis="y", color="#EEEEEE", lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.text(0.01, 0.01,
             f"虚线＝CPC {cpc_b:.2f} / CPUV {cpuv_b:.2f}（总计行）、消费均值 {mean_spend:,.0f}；绿=双优，蓝=单优，灰=未达标",
             fontsize=7, color="#777777")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    # 标签必须等布局定稿后再放，否则 tight_layout 一压缩点位，字就撞一起
    if fit_labels is not None:
        fit_labels(ax, labels_pt, labels_tx, fontsize=7.2)
    else:
        for (x, y), t in zip(labels_pt, labels_tx):
            ax.annotate(t, (x, y), textcoords="offset points", xytext=(5, 4), fontsize=7.2, color="#444444")
    if fit_labels is not None:
        check_overlap(ax)
    f1 = os.path.join(args.out, "01_quadrant.png")
    fig.savefig(f1, dpi=200)
    plt.close(fig)

    # 图2 CPUV 排名条
    top = by_cpuv[:args.top]
    fig, ax = plt.subplots(figsize=(7.2, 0.42 * len(top) + 1.2), dpi=200)
    labels = [clean_label(p["label"]) for p in top][::-1]
    vals = [p["cpuv"] for p in top][::-1]
    cols = [(GREEN if p["double"] else (BLUE if p["single"] else GREY)) for p in top][::-1]
    ax.barh(labels, vals, color=cols, height=0.62)
    for y, v in enumerate(vals):
        ax.text(v, y, f" CPUV {v:.2f}", va="center", fontsize=8, color="#333333")
    ax.set_xlabel("CPUV（元，越低越好）", fontsize=9)
    ax.tick_params(labelsize=8)
    ax.set_xlim(0, max(vals) * 1.22)
    ax.set_title(f"CPUV 最低 {clean_label(cheapest['label'], 14)} {cheapest['cpuv']:.2f}，"
                 f"最高 {clean_label(priciest['label'], 14)} {priciest['cpuv']:.2f}",
                 fontsize=10.5, loc="left")
    ax.grid(axis="x", color="#EEEEEE", lw=0.8)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    f2 = os.path.join(args.out, "02_rank_bar.png")
    fig.savefig(f2, dpi=200)
    plt.close(fig)

    # 图3 消费环形
    by_spend = sorted(pts, key=lambda p: -p["spend"])
    head, rest = by_spend[:5], by_spend[5:]
    names = [clean_label(p["label"], 12) for p in head]
    vals = [p["spend"] for p in head]
    if rest:
        names.append(f"其他 {len(rest)} 项")
        vals.append(sum(p["spend"] for p in rest))
    fig, ax = plt.subplots(figsize=(7.0, 4.4), dpi=200)
    palette = [GREEN, BLUE, GREY, "#B7C9A8", "#9FB6CE", "#D9DDE3"]
    tot = sum(vals)
    # 只在 ≥5% 的扇区写百分比，其余靠右侧图例，避免字压字
    def _pct(p):
        return f"{p:.1f}%" if p >= 5 else ""
    wedges, _t, autotexts = ax.pie(
        vals, labels=None, autopct=_pct, startangle=90, counterclock=False,
        colors=palette[:len(vals)], textprops={"fontsize": 8, "color": "#333333"},
        wedgeprops={"width": 0.42, "edgecolor": "white", "linewidth": 1})
    ax.legend(wedges, [f"{n}　{v / tot * 100:.1f}%" for n, v in zip(names, vals)],
              loc="center left", bbox_to_anchor=(0.98, 0.5), fontsize=8, frameon=False)

    share = vals[0] / sum(vals) * 100
    ax.set_title(f"{names[0]} 占消费 {share:.1f}%，前 5 项合计 {sum(vals[:5]) / sum(vals) * 100:.1f}%",
                 fontsize=10.5, loc="center")
    fig.tight_layout()
    f3 = os.path.join(args.out, "03_donut.png")
    fig.savefig(f3, dpi=200)
    plt.close(fig)

    for f in (f1, f2, f3):
        print("图：", f, os.path.getsize(f), "bytes")


if __name__ == "__main__":
    main()
