#!/usr/bin/env python3
"""打包发布 zip：只白名单压 ai-review-report/，并在出包前体检。

用法：
    python tools/package.py                  # 体检 + 出包到 dist/
    python tools/package.py --allow-dirty    # 体检不通过也硬出（仅本地调试）

体检三条（任一不过即中止）：
    1. 文件数 == 12（SKILL.md 1 + references 5 + scripts 6）
    2. 没有 __pycache__ / .DS_Store / .pyc / tests / .github 等研发文件
    3. SKILL.md 的 front-matter 能读出 name 与 version

只依赖标准库，任何 Python 3.8+ 都能跑。
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

SKILL_DIR = "ai-review-report"
EXPECTED_FILES = 12
DIRTY_MARKS = ("__pycache__", ".DS_Store", ".pyc", ".pytest_cache", "/tests/", "/.github/")


def read_meta(skill: Path) -> dict:
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    meta = {}
    if not m:
        return meta
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta


def check(files: list[Path], skill: Path) -> list[str]:
    problems = []
    if len(files) != EXPECTED_FILES:
        problems.append(f"文件数 {len(files)}，期望 {EXPECTED_FILES}")
    for p in files:
        rel = "/" + p.relative_to(skill).as_posix()
        hit = [d for d in DIRTY_MARKS if d in rel]
        if hit:
            problems.append(f"脏文件：{rel.strip('/')}（命中 {hit[0]}）")
    if not (skill / "SKILL.md").exists():
        problems.append("缺少 SKILL.md")
    meta = read_meta(skill)
    for key in ("name", "version"):
        if not meta.get(key):
            problems.append(f"SKILL.md front-matter 缺 {key}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dist", help="输出目录（默认 dist/）")
    ap.add_argument("--allow-dirty", action="store_true", help="体检不通过也出包")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    skill = root / SKILL_DIR
    if not skill.is_dir():
        print(f"✗ 找不到技能目录：{skill}")
        return 1

    meta = read_meta(skill)
    name = meta.get("name", SKILL_DIR)
    version = meta.get("version", "0.0.0")
    files = sorted(p for p in skill.rglob("*") if p.is_file())

    problems = check(files, skill)
    if problems:
        print("打包前体检：")
        for p in problems:
            print("  ✗", p)
        if not args.allow_dirty:
            print("\n已中止。确认这些文件该进包后，再加 --allow-dirty。")
            return 1
        print("\n--allow-dirty：继续出包（此包不应对外发布）\n")
    else:
        print("打包前体检：✓ 全部通过")

    out_dir = root / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{name}-v{version}.zip"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            arc = Path(SKILL_DIR, p.relative_to(skill)).as_posix()
            z.write(p, arc)

    # 回读校验：zip 里必须正好是这些文件
    with zipfile.ZipFile(zip_path) as z:
        names = sorted(z.namelist())
    expected = sorted(Path(SKILL_DIR, p.relative_to(skill)).as_posix() for p in files)
    if names != expected:
        print("✗ 回读校验失败：zip 内容与源目录不一致")
        return 1

    print(f"\n✓ {zip_path.relative_to(root)}  ({zip_path.stat().st_size / 1024:.1f} KB)")
    print(f"  {name} v{version}｜{len(files)} 个文件｜回读校验通过")
    for n in names:
        print("   ", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())