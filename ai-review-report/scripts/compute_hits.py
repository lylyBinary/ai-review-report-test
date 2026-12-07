#!/usr/bin/env python3
"""算出「双优」命中的行，并输出可直接喂给 cells-batch-set-style 的 ranges。

用法：
    python compute_hits.py 数据.csv --sheet 内容类型表
    python compute_hits.py 数据.csv --sheet 内容类型表 --cpc 0.45 --cpuv 1.36
    python compute_hits.py 数据.csv --min-spend 100 --out ranges.json

只能标准库，任何 python3 都能跑。

规则（与 SKILL.md 一致）：
- CPC 与 CPUV 同时优于基准才算双优；只优一个不算。
- 基准默认取「总计」行的加权值（Σ消费÷Σ点击、Σ消费÷Σ进店UV），可用 --cpc/--cpuv 覆盖。
- 跳过表头、含 总计/小计/合计 的行、#DIV/0! 或分母为 0 的行。
- 长尾行默认照标（--min-spend 0）；要设门槛就传 --min-spend。

输入兼容：
- 首列可能是 annotated_csv 的 [row=N] 前缀，行号以它为准。
- 金额带 ¥ 、千分位；比率带 %；空值/#DIV/0!/nan 当缺失。
- 表头带「求和项:」「求和:」前缀会先归一化。
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys

SUM_PREFIX = re.compile(r"^(求和项|求和|sum\s*of)\s*[:：]\s*", re.I)
ROW_PREFIX = re.compile(r"^\[row=(\d+)\]")
TOTAL_LABEL = ("总计", "合计", "小计", "总数")


def norm_header(s: str) -> str:
    s = (s or "").strip().replace("　", " ")
    s = SUM_PREFIX.sub("", s)
    return re.sub(r"\s+", "", s).upper()


def parse_num(v) -> float | None:
    if v is None:
        return None
    s = str(v).strip()
    if not s or s in ("-", "--", "—"):
        return None
    if any(k in s.upper() for k in ("#DIV/0", "#VALUE", "#N/A", "NAN", "NONE", "INF")):
        return None
    pct = s.endswith("%")
    s = s.replace("¥", "").replace("￥", "").replace(",", "").replace("，", "")
    s = s.replace("%", "").replace(" ", "")
    try:
        x = float(s)
    except ValueError:
        return None
    return x / 100.0 if pct else x


def col_letter(n: int) -> str:
    out = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def pick(headers: list[str], cands: list[str], exclude: tuple[str, ...] = ()) -> int | None:
    """按候选名找列，先精确匹配再包含匹配。"""
    nh = [norm_header(h) for h in headers]
    for c in cands:
        c = norm_header(c)
        if c in nh:
            i = nh.index(c)
            if not any(e in nh[i] for e in exclude):
                return i
    for c in cands:
        c = norm_header(c)
        for i, h in enumerate(nh):
            if c in h and not any(e in h for e in exclude):
                return i
    return None


def load(path: str):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        sys.exit("CSV 是空的")
    headers = rows[0]
    return headers, rows[1:]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--sheet", default="Sheet1", help="写进 range 前缀的 sheet 显示名")
    ap.add_argument("--cpc", type=float, default=None, help="CPC 基准，缺省取总计行")
    ap.add_argument("--cpuv", type=float, default=None, help="CPUV 基准，缺省取总计行")
    ap.add_argument("--min-spend", type=float, default=0.0, help="消耗低于此值不参与（默认 0=不设门槛）")
    ap.add_argument("--out", default="", help="把 ranges 写成 json 文件")
    args = ap.parse_args()

    headers, body = load(args.csv)
    c_spend = pick(headers, ["消费", "消耗", "花费", "消费金额"])
    c_click = pick(headers, ["点击量", "点击数", "点击"])
    c_show = pick(headers, ["展现量", "曝光量", "展现", "曝光"])
    c_uv = pick(headers, ["进店UV", "站外活跃UV", "活跃UV", "UV"], exclude=("成本", "率", "CPUV", "CPU"))
    c_cpc = pick(headers, ["CPC", "平均点击成本", "点击成本"])
    c_cpuv = pick(headers, ["CPUV", "单次成本", "UV成本"], exclude=())
    # CPUV 的分子按口径要用「任务期消费」，其余指标仍用「消费」
    c_task = pick(headers, ["任务期消费", "小红星任务期消费", "任务期花费"], exclude=("成本", "成本"))

    if c_spend is None:
        sys.exit("找不到消费列（消费/消耗/花费）—— 没有这列算不出成本")
    if c_task is None:
        print("⚠ 没找到「任务期消费」列：CPUV 退回用「消费」算，与口径差约 0.9%（信息流）。"
              "要严格按口径，导出时把「小红星任务期消费」一起带上。")

    def num(row, i):
        return parse_num(row[i]) if i is not None and i < len(row) else None

    def metrics(row):
        spend = num(row, c_spend)
        task = num(row, c_task)          # 任务期消费，只给 CPUV 用
        click = num(row, c_click)
        uv = num(row, c_uv)
        cpc = num(row, c_cpc)
        cpuv = num(row, c_cpuv)
        if cpc is None and spend is not None and click:
            cpc = spend / click
        if cpuv is None and spend is not None and uv:
            cpuv = spend / uv
        return spend, click, uv, cpc, cpuv

    total_row, data = None, []
    for idx, row in enumerate(body, start=2):
        label = (row[0] if row else "").strip()
        m = ROW_PREFIX.match(label)
        rownum = int(m.group(1)) if m else idx
        label = ROW_PREFIX.sub("", label).strip()
        if not label:
            continue
        if any(t in label for t in TOTAL_LABEL):
            if total_row is None and "总计" in label:
                total_row = (label, rownum, row)
            continue
        data.append({"label": label, "row": rownum, "cells": row})

    # 基准一律用「全表合计」重算（数学上等于加权总计行）：比率不能平均，也不能只信总试行里手填的数
    spend_sum = sum((metrics(d["cells"])[0] or 0) for d in data)
    click_sum = sum((metrics(d["cells"])[1] or 0) for d in data)
    uv_sum = sum((metrics(d["cells"])[2] or 0) for d in data)
    task_sum = sum((num(d["cells"], c_task) or 0) for d in data) if c_task is not None else None
    cpc = (spend_sum / click_sum) if click_sum else None
    # CPUV 分子按口径：有「任务期消费」就用它，否则退回消费
    cnum = task_sum if (c_task is not None and task_sum) else spend_sum
    cpuv = (cnum / uv_sum) if uv_sum else None
    # 没有点击量/UV 列（表里直接给了 CPC/CPUV）时，退回总计行；再没有就按消费加权
    if cpc is None or cpuv is None:
        if total_row is not None:
            _s, _c, _u, cpc_t, cpuv_t = metrics(total_row[2])
            cpc = cpc or cpc_t
            cpuv = cpuv or cpuv_t
        if cpc is None or cpuv is None:
            picked = [(metrics(d["cells"]), (metrics(d["cells"])[0] or 0)) for d in data]
            w = sum(wt for _m, wt in picked) or 1
            if cpc is None:
                cpc = sum(m[3] * wt for m, wt in picked if m[3]) / w or None
            if cpuv is None:
                cpuv = sum(m[4] * wt for m, wt in picked if m[4]) / w or None
            if cpc is not None and cpuv is not None:
                print("⚠ 表里没有点击量/UV 列，基准按「消费加权」从 CPC/CPUV 列估的，最好补上原始列")

    base_cpc = args.cpc if args.cpc is not None else cpc
    base_cpuv = args.cpuv if args.cpuv is not None else cpuv
    src = "参数" if (args.cpc is not None or args.cpuv is not None) else "全表合计（=总计行）"
    if base_cpc is None or base_cpuv is None:
        sys.exit("基准算不出来：CPC/CPUV 都缺。检查是否有 点击量/UV 列，或手动传 --cpc/--cpuv")

    hits, skipped = [], 0
    for d in data:
        spend, click, uv, cpc_v, cpuv_v = metrics(d["cells"])
        if spend is None or cpc_v is None or cpuv_v is None or spend < args.min_spend:
            skipped += 1
            continue
        if cpc_v <= base_cpc and cpuv_v <= base_cpuv:
            rngs = []
            if c_cpc is not None:
                rngs.append(f"{args.sheet}!{col_letter(c_cpc + 1)}{d['row']}")
            if c_cpuv is not None:
                rngs.append(f"{args.sheet}!{col_letter(c_cpuv + 1)}{d['row']}")
            hits.append({"label": d["label"], "row": d["row"], "spend": round(spend, 2),
                         "cpc": round(cpc_v, 4), "cpuv": round(cpuv_v, 4), "ranges": rngs})

    hits.sort(key=lambda x: -x["spend"])
    result = {
        "base": {"cpc": round(base_cpc, 4), "cpuv": round(base_cpuv, 4), "source": src},
        "rows": len(data),
        "skipped": skipped,
        "hit_count": len(hits),
        "hits": hits,
        "ranges": [r for h in hits for r in h["ranges"]],
    }

    print(f"基准（{src}）：CPC ≤ {base_cpc:.4f} 且 CPUV ≤ {base_cpuv:.4f}")
    print(f"参与判定 {len(data) - skipped} 行，跳过 {skipped} 行，双优命中 {len(hits)} 行")
    if hits:
        print(f"{'项目':<24}{'消费':>12}{'CPC':>8}{'CPUV':>8}{'行号':>6}")
        for h in hits:
            print(f"{h['label'][:24]:<24}{h['spend']:>12,.2f}{h['cpc']:>8.2f}{h['cpuv']:>8.2f}{h['row']:>6}")
        if len(result["ranges"]) != len(hits) * 2 and c_cpc is not None and c_cpuv is not None:
            print("⚠ ranges 数不等于 命中数×2，检查 CPC/CPUV 列是否都定位到了")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result["ranges"], f, ensure_ascii=False, indent=1)
        print(f"ranges 已写到 {args.out}（{len(result['ranges'])} 个，一次传 ≤90 个）")


if __name__ == "__main__":
    main()
