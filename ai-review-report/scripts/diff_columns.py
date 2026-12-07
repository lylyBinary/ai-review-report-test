# -*- coding: utf-8 -*-
"""列 + 行级 diff：把模板文档和生成文档的每张内嵌表逐表比对。

用法：
    python diff_columns.py --template <模板文档> --mine <生成文档>
    python diff_columns.py --template TPL --mine MINE --json out.json

比对两项：
  1) 列：表头逐列比，缺列 / 多列 / 顺序不同
  2) 行：末行是不是总计、有没有重复的分组名（旧数据残留）、有没有空行
任何 ✗ 退出码为 1。需要 lark-cli（PATH 里或环境变量 LARK_CLI 指定）。
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys

def cli_path():
    p = os.environ.get("LARK_CLI") or shutil.which("lark-cli")
    if not p:
        sys.exit("找不到 lark-cli：请装好并加入 PATH，或用 LARK_CLI 指定可执行文件路径")
    return p

CLI = cli_path()
ENV = dict(os.environ)
ENV.pop("HERMES_HOME", None)


def run(args, timeout=300):
    p = subprocess.run([CLI] + args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def doc_tables(doc):
    """[(小节标题, sheet_id, token), ...]，按文档顺序"""
    rc, out, err = run(["docs", "+fetch", "--doc", doc, "--doc-format", "xml", "--as", "user"])
    if rc != 0 or '"ok": true' not in out:
        sys.exit(f"读文档失败（{doc}）：{err[:200] or out[:200]}")
    content = json.loads(out)["data"]["document"]["content"]
    heads = [(m.start(), re.sub(r"<[^>]+>", "", m.group(2)).strip())
             for m in re.finditer(r'<(h[1-5])\b[^>]*>(.*?)</\1>', content, re.S)]
    tables = []
    for m in re.finditer(r'<sheet\b([^>]*)>', content):
        attrs = m.group(1)
        sid = re.search(r'sheet-id="([^"]+)"', attrs)
        tok = re.search(r'token="([^"]*)"', attrs)
        if not sid:
            continue
        cur = "(文档开头)"
        for pos, text in heads:
            if pos < m.start():
                cur = text
            else:
                break
        tables.append((cur, sid.group(1), tok.group(1) if tok else None))
    return tables


def grab(token, sid, rng):
    rc, out, _ = run(["sheets", "+cells-get", "--spreadsheet-token", token, "--sheet-id", sid,
                      "--range", rng, "--include", "value", "--as", "user"])
    if rc != 0 or '"ok": true' not in out:
        return []
    return json.loads(out)["data"]["ranges"][0]["cells"]


def header_row(token, sid):
    cells = grab(token, sid, "A1:AZ1")
    if not cells:
        return []
    vals = [str(c.get("value", "")).strip() for c in cells[0]]
    while vals and not vals[-1]:
        vals.pop()
    return vals


def ab_rows(token, sid):
    """读全表 A、B 两列，返回 [(A, B)]，去掉尾部全空行"""
    cells = grab(token, sid, "A1:B400")
    if not cells:
        return []
    rows = []
    for r in cells:
        a = str(r[0].get("value", "") or "").strip() if len(r) > 0 else ""
        b = str(r[1].get("value", "") or "").strip() if len(r) > 1 else ""
        rows.append((a, b))
    while rows and not rows[-1][0] and not rows[-1][1]:
        rows.pop()
    return rows


PERIOD = re.compile(r"^\d+(\.\d+)?-\d+(\.\d+)?-")


def norm(name):
    return re.sub(r"\s+", "", str(name))


def bare(name):
    return PERIOD.sub("", norm(name))


def key(heading):
    s = html.unescape(str(heading))
    s = re.sub(r"\s+", "", s).rstrip("：:")
    s = re.sub(r"\.(?=[^\d])", "", s)
    return s.replace("（", "(").replace("）", ")")


def row_issues(tpl_rows, my_rows):
    """行级检查，返回问题列表"""
    out = []
    if not my_rows:
        return ["读不到表内容"]
    body = my_rows[1:]                      # 去表头
    # 1) 空行（旧数据没清干净时的典型表现）
    blank = [i + 2 for i, (a, b) in enumerate(body) if not a and not b]
    if blank:
        out.append(f"有空行（行 {blank[:6]}），旧数据可能没清干净")
    # 2) 重复的分组名（同一类型出现两次＝旧行残留）
    groups = [a for a, b in body if a and not a.endswith("总计")]
    dup = sorted({g for g in groups if groups.count(g) > 1})
    if len(dup) > 1 or (dup and len(body) > 20):
        out.append(f"分组名重复 {dup[:5]}（同类没并在一起 / 旧行残留）")
    # 3) 末行是否总计 —— 以模板为准
    t_valid = [a for a, b in tpl_rows[1:] if a]
    m_valid = [a for a, b in body if a]
    if t_valid and m_valid:
        if t_valid[-1] == "总计" and m_valid[-1] != "总计":
            out.append(f"末行应是「总计」，现在末行是「{m_valid[-1]}」")
        if t_valid[-1].endswith("总计") and not m_valid[-1].endswith("总计"):
            out.append(f"末行应是分组总计，现在末行是「{m_valid[-1]}」")
    # 4) 总计行之后还有内容
    last_total = max([i for i, a in enumerate(m_valid) if a == "总计"], default=-1)
    if 0 <= last_total < len(m_valid) - 1:
        out.append(f"「总计」之后还有 {len(m_valid) - 1 - last_total} 行内容（旧行残留）")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--mine", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()

    tpl = doc_tables(a.template)
    mine = doc_tables(a.mine)
    pool = {}
    for h, sid, tok in mine:
        pool.setdefault(key(h), []).append((sid, tok))

    results, bad = [], 0
    for h, sid, tok in tpl:
        if not pool.get(key(h)):
            bad += 1
            print(f"✗ {h}: 我有这张表吗？模板有 {len(header_row(tok, sid))} 列")
            results.append(dict(section=h, status="missing_table"))
            continue
        msid, mtok = pool[key(h)].pop(0)
        t_cols, m_cols = header_row(tok, sid), header_row(mtok, msid)
        missing = [c for c in t_cols if bare(c) not in [bare(x) for x in m_cols]]
        extra = [c for c in m_cols if bare(c) not in [bare(x) for x in t_cols]]
        order_ok = [bare(c) for c in t_cols if bare(c) in [bare(x) for x in m_cols]] == \
                   [bare(c) for c in m_cols if bare(c) in [bare(x) for x in t_cols]]
        rissues = row_issues(ab_rows(tok, sid), ab_rows(mtok, msid))
        ok = not missing and not extra and order_ok and not rissues
        if ok:
            print(f"✔ {h}: 模{len(t_cols)}/我{len(m_cols)}")
        else:
            bad += 1
            print(f"✗ {h}: 模{len(t_cols)}/我{len(m_cols)}"
                  + (f" 缺{missing} 多{extra}" if (missing or extra) else "")
                  + (" 顺序不同" if not order_ok else ""))
            for x in rissues:
                print(f"    · {x}")
        results.append(dict(section=h, ok=ok, missing=missing, extra=extra,
                            order_ok=order_ok, row_issues=rissues))

    left = [f"{h}×{len(v)}" for h, v in pool.items() if v]
    if left:
        print(f"· 我多出来的表（模板没有对应小节）：{', '.join(left)}")
    print(f"\n共比对 {len(tpl)} 张表，不一致 {bad} 张")
    if a.json:
        json.dump(results, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
