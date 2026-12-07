#!/usr/bin/env python3
"""复盘图库：10 种图型，统一配色与标签避让。

用法（需要 matplotlib 的 python，建议 uv run --python 3.11 --with matplotlib）：
    python chart_extra.py 数据.csv --kind <类型> --out ./out --title "标题写结论"

类型：
  compare     分组条形（2–3 个场域 × 多个指标）
  line        折线（周度/月度趋势，一列一条线）
  stacked     堆叠柱（结构随时间的量）
  stacked100  百分比堆叠（看结构占比变化）
  bubble      气泡散点（x=消费、y=CPUV、气泡=规模）
  pareto      帕累托（降序横条 + 累计占比，单轴）
  treemap     矩形树图（占比构成，块内标名称+金额+百分比）
  heatmap     热力图（二维交叉，颜色深浅看高低）
  funnel      漏斗（各环节量 + 环比转化率）
  waterfall   瀑布（从起点到终点的增减拆解）

CSV 约定：首列是标签；其余列按图型取
  compare/bubble/funnel        指标列（bubble 需含「消费」「CPUV」）
  line/stacked/stacked100      系列列
  pareto/treemap               第二列是规模值
  heatmap                      首列行标签，表头其余是列标签
  waterfall                    第二列是增减值（首行起点、末行终点）

规则：最多 3 色（绿 #6FA86F / 蓝 #6E9BC4 / 灰 #C9CDD2），不用 3D、不用双 Y 轴；
标题由调用方现算传入；散点/气泡标签用 chartlib.fit_labels 自动避让，字不叠字。
"""
from __future__ import annotations

import argparse
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from chartlib import (BLUE, EXTRA, GREEN, GREY, PALETTE, check_overlap,  # noqa: E402
                      clean_label, fit_labels, tidy, wrap_title)


def read(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.reader(f) if any(str(c).strip() for c in r)]
    if len(rows) < 2:
        sys.exit("CSV 至少要有表头和一行数据")
    head = [h.strip() for h in rows[0]]
    body = rows[1:]
    TOTAL = ("总计", "合计", "小计", "总数")
    keep = [r for r in body if not any(k in r[0] for k in TOTAL)]
    dropped = len(body) - len(keep)
    body = keep
    labels = [r[0].strip() for r in body]
    if dropped:
        print(f"  （跳过 {dropped} 行总计/小计，图里只画明细）")

    def num(v):
        s = str(v).strip().replace(",", "").replace("¥", "").replace("%", "")
        if s in ("", "-", "--", "—", "#N/A", "#DIV/0!"):
            return None
        try:
            return float(s)
        except ValueError:
            return None

    series = {h: [] for h in head[1:]}
    for r in body:
        for i, h in enumerate(head[1:], start=1):
            series[h].append(num(r[i]) if i < len(r) else None)
    return labels, series


def draw_compare(labels, s, out, title):
    names = list(s)
    fig, ax = plt.subplots(figsize=(7.4, 3.8), dpi=200)
    w = 0.8 / max(len(names), 1)
    for i, n in enumerate(names):
        pos = [x - 0.4 + w * (i + 0.5) for x in range(len(labels))]
        ax.bar(pos, s[n], width=w * 0.9, label=n, color=PALETTE[i % len(PALETTE)])
        for p, v in zip(pos, s[n]):
            if v is not None:
                ax.text(p, v, f"{v:.2f}", ha="center", va="bottom", fontsize=8, color="#333")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([clean_label(x, 10) for x in labels], fontsize=9)
    tidy(ax); wrap_title(ax, title)
    vals = [v for arr in s.values() for v in arr if v is not None]
    if vals:
        ax.set_ylim(0, max(vals) * 1.2)
    fig.tight_layout(); p = os.path.join(out, "01_compare.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def draw_line(labels, s, out, title):
    fig, ax = plt.subplots(figsize=(7.6, 3.9), dpi=200)
    for i, (n, vals) in enumerate(s.items()):
        xs = [j for j, v in enumerate(vals) if v is not None]
        ys = [v for v in vals if v is not None]
        if not xs:
            continue
        ax.plot(xs, ys, color=PALETTE[i % len(PALETTE)], lw=1.8, marker="o", ms=3.2, label=n)
        ax.annotate(f"{ys[-1]:,.0f}", (xs[-1], ys[-1]), textcoords="offset points",
                    xytext=(5, 3), fontsize=8, color=PALETTE[i % len(PALETTE)])
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([clean_label(x, 8) for x in labels], fontsize=7.5)
    tidy(ax, legend_n=len(s)); wrap_title(ax, title)
    fig.tight_layout(); p = os.path.join(out, "02_line.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def draw_stacked(labels, s, out, title, pct=False):
    fig, ax = plt.subplots(figsize=(7.8, 3.9), dpi=200)
    totals = [sum((s[k][j] or 0) for k in s) for j in range(len(labels))]
    bottom = [0.0] * len(labels)
    for i, (n, vals) in enumerate(s.items()):
        safe = [v if v is not None else 0 for v in vals]
        if pct:
            safe = [(v / totals[j] * 100) if totals[j] else 0 for j, v in enumerate(safe)]
        ax.bar(range(len(labels)), safe, bottom=bottom, width=0.62,
               label=n, color=PALETTE[i % len(PALETTE)])
        bottom = [b + v for b, v in zip(bottom, safe)]
    if pct:
        ax.set_ylim(0, 100); ax.set_ylabel("占比 %", fontsize=8.5)
    else:
        for j, tot in enumerate(bottom):
            ax.text(j, tot, f"{tot:,.0f}", ha="center", va="bottom", fontsize=8, color="#333")
        ax.set_ylim(0, (max(bottom) * 1.16) if max(bottom) else 1)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([clean_label(x, 8) for x in labels], fontsize=7.5)
    tidy(ax, legend_n=len(s)); wrap_title(ax, title)
    fig.tight_layout()
    name = "07_stacked_pct.png" if pct else "03_stacked.png"
    p = os.path.join(out, name); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def draw_bubble(labels, s, out, title):
    xs, ys = s.get("消费"), s.get("CPUV")
    if xs is None or ys is None:
        sys.exit("bubble 需要「消费」和「CPUV」两列")
    size_key = next((k for k in s if k not in ("消费", "CPUV")), None)
    raw = s.get(size_key) if size_key else None
    mx = max([v for v in raw if v] or [1]) if raw else 1
    sizes = [180 + 1500 * (v / mx) if v else 180 for v in raw] if raw else [280] * len(labels)
    valid = [(l, x, y, z) for l, x, y, z in zip(labels, xs, ys, sizes) if x and y]
    if not valid:
        sys.exit("没有可用数据")
    ymean = sum(v[2] for v in valid) / len(valid)
    fig, ax = plt.subplots(figsize=(7.6, 4.3), dpi=200)
    for _l, x, y, z in valid:
        ax.scatter(x, y, s=z, color=GREEN if y <= ymean else BLUE,
                   alpha=0.75, edgecolors="white", linewidths=0.8, zorder=3)
    ax.axhline(ymean, color=GREY, lw=1.0, ls="--")
    ax.text(max(v[1] for v in valid), ymean, f" 均值 {ymean:.2f}", fontsize=7.5,
            color="#777", va="bottom", ha="right")
    ax.margins(x=0.16, y=0.2)
    ax.set_xlabel("消费（折后）", fontsize=8.5); ax.set_ylabel("CPUV", fontsize=8.5)
    tidy(ax); wrap_title(ax, title)
    fig.tight_layout()
    # 布局定稿后再放标签
    fit_labels(ax, [(v[1], v[2]) for v in valid], [clean_label(v[0], 12) for v in valid])
    check_overlap(ax)
    p = os.path.join(out, "04_bubble.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def draw_pareto(labels, s, out, title):
    key = list(s)[0]
    pairs = sorted([(v, l) for v, l in zip(s[key], labels) if v], reverse=True)
    if not pairs:
        sys.exit("没有可用数据")
    total = sum(v for v, _ in pairs)
    ys = list(range(len(pairs)))[::-1]
    fig, ax = plt.subplots(figsize=(7.8, max(3.2, 0.36 * len(pairs) + 1.2)), dpi=200)
    ax.barh(ys, [v for v, _ in pairs], height=0.62, color=BLUE)
    cum = 0.0
    for y, (v, _n) in zip(ys, pairs):
        cum += v
        ax.text(v, y, f"  {v:,.0f}　累计 {cum / total * 100:.1f}%", va="center", fontsize=7.8, color="#333")
    ax.set_yticks(ys)
    ax.set_yticklabels([clean_label(n, 16) for _, n in pairs], fontsize=8)
    ax.set_xlabel(key, fontsize=8.5)
    ax.set_xlim(0, max(v for v, _ in pairs) * 1.42)
    tidy(ax, grid_axis="x"); wrap_title(ax, title)
    fig.tight_layout(); p = os.path.join(out, "05_pareto.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def _squarify(pairs, x, y, w, h, out):
    """简易树图切分：每次按面积对半，沿长边切。"""
    if not pairs:
        return
    if len(pairs) == 1:
        out.append((x, y, w, h, pairs[0][1], pairs[0][0])); return
    total = sum(v for v, _ in pairs)
    acc, cut = 0.0, 1
    for i, (v, _) in enumerate(pairs):
        acc += v
        if acc >= total / 2:
            cut = max(i, 1); break
    a, b = pairs[:cut], pairs[cut:]
    ratio = sum(v for v, _ in a) / total
    if w >= h:
        _squarify(a, x, y, w * ratio, h, out)
        _squarify(b, x + w * ratio, y, w * (1 - ratio), h, out)
    else:
        _squarify(a, x, y, w, h * ratio, out)
        _squarify(b, x, y + h * ratio, w, h * (1 - ratio), out)


def draw_treemap(labels, s, out, title):
    key = list(s)[0]
    pairs = sorted([(v, l) for v, l in zip(s[key], labels) if v], reverse=True)
    if not pairs:
        sys.exit("没有可用数据")
    total = sum(v for v, _ in pairs)
    fig, ax = plt.subplots(figsize=(7.8, 4.4), dpi=200)
    rects = []
    _squarify(pairs, 0, 0, 100, 100, rects)
    for i, (x, y, w, h, lab, v) in enumerate(rects):
        color = (PALETTE + EXTRA)[i % (len(PALETTE) + len(EXTRA))]
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor="white", lw=1.4))
        area = w * h
        if area > 120:
            fs = 8.5 if area > 700 else 7.2
            ax.text(x + w / 2, y + h / 2,
                    f"{clean_label(lab, 10)}\n{v:,.0f}｜{v / total * 100:.1f}%",
                    ha="center", va="center", fontsize=fs, color="white", linespacing=1.35)
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    wrap_title(ax, title)
    fig.tight_layout(); p = os.path.join(out, "06_treemap.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def draw_heatmap(labels, s, out, title):
    cols = list(s)
    mat = [[(s[c][i] if s[c][i] is not None else float("nan")) for c in cols] for i in range(len(labels))]
    vals = [v for row in mat for v in row if v == v]
    if not vals:
        sys.exit("没有可用数据")
    fig, ax = plt.subplots(figsize=(min(9.8, 1.05 * len(cols) + 2.4), 0.42 * len(labels) + 1.7), dpi=200)
    ax.imshow(mat, aspect="auto", cmap="Blues")
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels([clean_label(c, 8) for c in cols], fontsize=7.5)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels([clean_label(l, 14) for l in labels], fontsize=8)
    mid = (min(vals) + max(vals)) / 2
    for i in range(len(labels)):
        for j in range(len(cols)):
            v = mat[i][j]
            if v != v:
                continue
            ax.text(j, i, f"{v:,.0f}", ha="center", va="center", fontsize=7,
                    color="white" if v > mid else "#333")
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    wrap_title(ax, title)
    fig.tight_layout(); p = os.path.join(out, "08_heatmap.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def draw_funnel(labels, s, out, title):
    key = list(s)[0]
    vals = [v or 0 for v in s[key]]
    if not any(vals):
        sys.exit("没有可用数据")
    top = max(vals)
    fig, ax = plt.subplots(figsize=(7.4, 0.62 * len(labels) + 1.4), dpi=200)
    for i, (lab, v) in enumerate(zip(labels, vals)):
        w = v / top * 100 if top else 0
        y = len(labels) - i - 1
        ax.barh(y, w, height=0.56, color=GREEN if i == 0 else (BLUE if i < len(labels) - 1 else GREY))
        ax.text(w + 1.5, y, f"{v:,.0f}", va="center", fontsize=8, color="#333")
        if i > 0 and vals[i - 1]:
            ax.text(1.5, y, f"转化 {v / vals[i - 1] * 100:.1f}%", va="center", fontsize=7.5, color="white")
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels([clean_label(l, 14) for l in labels][::-1], fontsize=8)
    ax.set_xlim(0, 118)
    ax.set_xlabel(key + "（首行=100%）", fontsize=8.5)
    tidy(ax, grid_axis="x"); wrap_title(ax, title)
    fig.tight_layout(); p = os.path.join(out, "09_funnel.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


def draw_waterfall(labels, s, out, title):
    key = list(s)[0]
    vals = [v or 0 for v in s[key]]
    if len(vals) < 3:
        sys.exit("waterfall 至少需要 3 行（起点 / 增减项 / 终点）")
    fig, ax = plt.subplots(figsize=(7.8, 3.9), dpi=200)
    cum = vals[0]
    ax.bar(0, vals[0], width=0.6, color=GREY)
    ax.text(0, vals[0], f"{vals[0]:,.0f}", ha="center", va="bottom", fontsize=8)
    for i, v in enumerate(vals[1:-1], start=1):
        bottom = cum if v >= 0 else cum + v
        ax.bar(i, abs(v), bottom=bottom, width=0.6, color=GREEN if v >= 0 else BLUE)
        ax.text(i, bottom + abs(v), f"{v:+,.0f}", ha="center", va="bottom", fontsize=8)
        cum += v
    ax.bar(len(vals) - 1, cum, width=0.6, color=GREY)
    ax.text(len(vals) - 1, cum, f"{cum:,.0f}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(range(len(vals)))
    ax.set_xticklabels([clean_label(l, 10) for l in labels], fontsize=8)
    tidy(ax); wrap_title(ax, title)
    fig.tight_layout(); p = os.path.join(out, "10_waterfall.png"); fig.savefig(p, dpi=200); plt.close(fig)
    return p


DRAW = {
    "compare": draw_compare, "line": draw_line,
    "stacked": lambda l, s, o, t: draw_stacked(l, s, o, t, pct=False),
    "stacked100": lambda l, s, o, t: draw_stacked(l, s, o, t, pct=True),
    "bubble": draw_bubble, "pareto": draw_pareto, "treemap": draw_treemap,
    "heatmap": draw_heatmap, "funnel": draw_funnel, "waterfall": draw_waterfall,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--kind", choices=list(DRAW), required=True)
    ap.add_argument("--out", default="./out")
    ap.add_argument("--title", default="")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    labels, series = read(args.csv)
    p = DRAW[args.kind](labels, series, args.out, args.title or "（未给标题）")
    print("图：", p, os.path.getsize(p), "bytes")
    for name, vals in series.items():
        clean = [v for v in vals if v is not None]
        if clean:
            print(f"  {name}: 最低 {min(clean):,.2f} / 最高 {max(clean):,.2f}")


if __name__ == "__main__":
    main()
