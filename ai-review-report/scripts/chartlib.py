#!/usr/bin/env python3
"""图表公共库：配色、字体、标签避让。make_charts.py 与 chart_extra.py 共用。

核心是 fit_labels()：散点/气泡/折线末端的中文标签经常互相压住，
这里按屏幕像素做一次竖向贪心推开，超过阈值才画引线，保证字不叠字。
"""
from __future__ import annotations

import re
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager as _fm  # noqa: E402

GREEN, BLUE, GREY = "#6FA86F", "#6E9BC4", "#C9CDD2"
# 需要多于 3 类时才用后面几个（浅一号，不抢前三个色的注意力）
EXTRA = ["#B7C9A8", "#9FB6CE", "#D9DDE3"]
PALETTE = [GREEN, BLUE, GREY]

_VER = tuple(int(x) for x in matplotlib.__version__.split(".")[:2])
HAS_FALLBACK = _VER >= (3, 6)

# 中文字体不写死：Windows 是雅黑、macOS 是苹方、Linux 常见思源/文泉驿。
# 机器上没有那个名字，整张图的中文就会变方框（豆腐块），所以按候选顺序
# 挑第一个系统里真装了的；一个都没有才退回 sans-serif（并靠 clean_label 去 emoji）。
CJK_CANDIDATES = [
    "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Heiti SC",
    "Songti SC", "Arial Unicode MS", "Noto Sans CJK SC", "Source Han Sans SC",
    "WenQuanYi Micro Hei", "SimHei",
]
EMOJI_CANDIDATES = ["Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji"]


def _pick_fonts(candidates):
    """按候选顺序挑出系统里真有的字体；一个都没有就返回 sans-serif。"""
    try:
        available = {f.name for f in _fm.fontManager.ttflist}
    except Exception:  # noqa: BLE001
        available = set()
    return [n for n in candidates if n in available] or ["sans-serif"]


FONTS = _pick_fonts(CJK_CANDIDATES)
plt.rcParams["font.family"] = ["sans-serif"]
plt.rcParams["font.sans-serif"] = (
    FONTS + (_pick_fonts(EMOJI_CANDIDATES) if HAS_FALLBACK else []) + ["sans-serif"]
)
plt.rcParams["axes.unicode_minus"] = False

EMOJI = re.compile(
    "[" "\U0001F000-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF"
    "\U0000FE00-\U0000FE0F" "\U00002B00-\U00002BFF" "\U00002190-\U000021FF" "]+")


def clean_label(s, n: int = 16) -> str:
    s = (s or "").strip()
    if not HAS_FALLBACK:
        s = EMOJI.sub("", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def fit_labels(ax, points, texts, fontsize=7.5, gap_factor=1.55, max_shift=150,
               color="#333333", arrows=True):
    """在散点旁放文字，自动避让，字不压字。

    做三件事：
    1. 用屏幕像素判断碰撞（文字的左边缘在点位右侧 6pt 处，按这个算包围盒）；
    2. 依次尝试 0、上一格、下一格、上两格… 直到不撞已放标签，或超出画布；
    3. 移动超过一格就画引线，读者知道这行字属于哪个点。

    **必须在所有坐标轴设置（含 set_xscale('log')）之后再调用**，
    否则变换变了、标签会飘。
    """
    if not points:
        return []
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ppp = fig.dpi / 72.0                     # 1 pt = 多少像素（200dpi 下约 2.78）
    gap = max(fontsize * 1.55, 9)            # 两行标签的最小间隔（pt）
    trans = ax.transData.transform
    bbox = ax.get_window_extent(renderer=renderer)
    # 统一用 pt 计算：位置除以 ppp，宽度和间隔本身就是 pt，避免单位混算导致判不出撞车
    placed = []                              # (left_pt, center_y_pt, width_pt)
    order = sorted(range(len(points)), key=lambda i: -trans(points[i])[1])
    for i in order:
        x, y = points[i]
        xd, yd = trans((x, y))
        xd_pt, yd_pt = xd / ppp, yd / ppp
        txt = texts[i] or ""
        w = sum(1.3 if ord(c) > 127 else 0.6 for c in txt) * fontsize
        left = xd_pt + 6
        side = 1
        if left + w > bbox.x1 / ppp - 4:     # 右侧放不下就翻到左边
            side = -1
            left = xd_pt - 6 - w
        top_pt, bottom_pt = bbox.y1 / ppp - 6, bbox.y0 / ppp + 6
        steps = int(max_shift / gap)
        candidates = [0]
        for k in range(1, steps + 1):
            candidates += [k * gap, -k * gap]
        chosen = None
        for off in candidates:
            ny = yd_pt + off
            if ny < bottom_pt or ny > top_pt:
                continue
            clash = any(left < px + pw + 3 and px < left + w + 3 and abs(ny - py) < gap
                        for px, py, pw in placed)
            if not clash:
                chosen = ny
                break
        if chosen is None:
            chosen = yd_pt
        placed.append((left, chosen, w))
        dy = chosen - yd_pt
        kw = dict(fontsize=fontsize, color=color, textcoords="offset points",
                  xytext=(6 * side, dy), va="center",
                  ha="left" if side > 0 else "right", zorder=6)
        if arrows and abs(dy) > gap * 0.9:
            kw["arrowprops"] = dict(arrowstyle="-", color="#C8C8C8", lw=0.6,
                                    shrinkA=0, shrinkB=2)
        ax.annotate(txt, (x, y), **kw)
    return placed


def wrap_title(ax, text, width=30, fontsize=10.5):
    """长标题按字数折行，避免标题被裁或压到副标题。"""
    lines = textwrap.wrap(text, width=width) or [text]
    ax.set_title("\n".join(lines), fontsize=fontsize, loc="left")


def tidy(ax, grid_axis="y", legend_n=None, legend_font=8):
    ax.grid(axis=grid_axis, color="#EEEEEE", lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(fontsize=legend_font, frameon=False,
                  ncol=min(len(handles), legend_n or 3))


def annotate_bar(ax, xs, ys, fmt="{:.0f}", fontsize=8, color="#333333", inside=False):
    for x, y in zip(xs, ys):
        if y is None:
            continue
        if inside:
            ax.text(x, y, fmt.format(y), va="center", ha="right", fontsize=fontsize,
                    color="white", zorder=6)
        else:
            ax.text(x, y, " " + fmt.format(y), va="center", ha="left", fontsize=fontsize,
                    color=color, zorder=6)


def check_overlap(ax, verbose=True):
    """自检：图上任意两段文字是否重叠。返回重叠对数（0 = 干净）。

    注意必须用 Text.get_window_extent 量，Annotation.get_window_extent 会把引线也算进去，
    量出来一大片，看着像重叠、其实只是箭头。
    """
    import itertools
    from matplotlib.text import Text
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = []
    for t in ax.texts:
        if not t.get_text().strip():
            continue
        boxes.append((t.get_text()[:14], Text.get_window_extent(t, renderer=renderer)))
    bad = [(a, b) for (a, ba), (b, bb) in itertools.combinations(boxes, 2) if ba.overlaps(bb)]
    if verbose:
        if bad:
            print(f"⚠ 标签重叠 {len(bad)} 处：" + "；".join(f"{a}×{b}" for a, b in bad[:5]))
        else:
            print(f"✓ 标签自检通过：{len(boxes)} 个标签，0 重叠")
    return len(bad)
