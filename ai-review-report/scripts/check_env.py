#!/usr/bin/env python3
"""环境自检：跑一次就知道这台机器能不能用这个技能，缺什么、下一步做什么。

用法：
    python check_env.py            # 快速检查（默认，约 1 秒）
    python check_env.py --deep     # 连 matplotlib 实际加载一起验（约 10~30 秒）

只依赖标准库，任何 Python 3.8+ 都能跑；不需要 lark-cli 也能跑（会报未安装）。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

OK, NO, WARN = "✓", "✗", "!"


def _run(cmd, timeout=25):
    """跑一个命令，返回 (returncode, stdout, stderr)，失败不抛。"""
    env = dict(os.environ)
    env.pop("HERMES_HOME", None)  # lark-cli 见到它会报 hermes context detected
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=env, shell=False, encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or ""), (p.stderr or "")
    except FileNotFoundError:
        return 127, "", "not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:  # noqa: BLE001
        return 1, "", str(e)


def _larkcli_candidates():
    """猜 lark-cli 的常见安装位置，**不写死盘符**——换机器、换安装盘都成立。

    顺序：%APPDATA%\\npm → `npm root -g` 推出来的全局目录 → 各平台的 bin 目录。
    """
    cands = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        cands += [os.path.join(appdata, "npm", n)
                  for n in ("lark-cli.cmd", "lark-cli.exe", "lark-cli")]
    rc, out, _ = _run(["npm", "root", "-g"], timeout=15)
    if rc == 0 and out.strip():
        root = out.strip().splitlines()[-1].strip()
        cands += [os.path.join(root, "@larksuite", "cli", "bin", n)
                  for n in ("lark-cli.cmd", "lark-cli")]
    cands += [
        os.path.expanduser("~/.npm-global/bin/lark-cli"),
        os.path.expanduser("~/.local/bin/lark-cli"),
        "/usr/local/bin/lark-cli",
        "/opt/homebrew/bin/lark-cli",
    ]
    return cands


def check_uv():
    exe = shutil.which("uv")
    if not exe:
        return NO, "未安装", "对 MegaBox 说「帮我装 uv」，装完重跑本检查"
    rc, out, err = _run([exe, "--version"])
    ver = (out or err).strip().splitlines()[0] if (out or err).strip() else "版本未知"
    return OK, f"{ver}（{exe}）", ""


def check_matplotlib(deep=False):
    try:
        import matplotlib  # noqa: F401
        ver = matplotlib.__version__
        major, minor = (int(x) for x in ver.split(".")[:2])
        if (major, minor) >= (3, 6):
            return OK, f"{ver}（当前解释器里可直接用）", ""
        return WARN, f"{ver}（低于 3.6，emoji 会被剥掉）", "用 uv run 跑脚本即可，会自动拉新版"
    except Exception:  # noqa: BLE001
        pass
    if not shutil.which("uv"):
        return WARN, "当前解释器没有 matplotlib，且没有 uv", "先装 uv，脚本会用 uv run 自动拉"
    if not deep:
        return WARN, "当前解释器没有（不一定是问题）", "脚本走 uv run 会自动拉；想当场验证加 --deep"
    rc, out, err = _run(["uv", "run", "--python", "3.11", "--with", "matplotlib", "python",
                         "-c", "import matplotlib;print(matplotlib.__version__)"], timeout=180)
    if rc == 0 and out.strip():
        return OK, f"{out.strip()}（uv 临时环境，可直接用）", ""
    return WARN, "uv run 拉取失败", (err or out).strip().splitlines()[-1][:120] if (err or out) else "查网络/代理"


def _larkcli_auth_state():
    """读本地凭据判断登录态：lark-cli v1.0.x 起已删掉 auth 子命令。

    返回 (已配置应用数, 已登录账号数)；读不到一律按 0 处理，不抛异常。
    """
    cfg = os.path.join(os.path.expanduser("~"), ".lark-cli", "config.json")
    if not os.path.exists(cfg):
        return 0, 0
    try:
        with open(cfg, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:  # noqa: BLE001
        return 0, 0
    apps = [a for a in (data.get("apps") or []) if isinstance(a, dict)]
    users = sum(len(a.get("users") or []) for a in apps)
    return len(apps), users


def check_larkcli():
    exe = shutil.which("lark-cli")
    if not exe:
        exe = next((p for p in _larkcli_candidates() if os.path.exists(p)), None)
    if not exe:
        # 不算 ✗：lark-cli 只影响读表 / 写飞书文档，CSV 模式完全不需要它
        return WARN, "未安装（不影响算数与出图）", ("对 MegaBox 说「帮我装 lark-cli」"
                              "（Mac 上要先有 Node.js，没有就一起装）；只用 CSV 模式可以不管")
    rc, out, err = _run([exe, "--version"], timeout=12)
    raw = (out or err).strip()
    ver = raw.splitlines()[0].strip() if raw else "版本读不出"
    apps, users = _larkcli_auth_state()
    # 注意：不能用 lark-cli auth status 判定——该子命令在 v1.0.86+ 已不存在
    if users > 0:
        return OK, f"{ver}，本地有授权账号 {users} 个（未校验是否过期）", ""
    if apps > 0:
        return WARN, f"{ver}，配过应用但没有登录凭据", \
            "对 MegaBox 说「lark-cli 重新登录」，会弹二维码，你自己扫"
    return WARN, f"{ver}，本地没有登录凭据", \
        "第一次跑任意 lark-cli 命令会触发扫码授权；只用 CSV 模式可以忽略"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deep", action="store_true", help="实际加载一次 matplotlib（慢但准）")
    ap.add_argument("--strict", action="store_true",
                    help="只卡 P0（uv）：缺 uv 时退出码 1，其余缺失不算失败——给 CI 用")
    ap.add_argument("--strict-all", dest="strict_all", action="store_true",
                    help="任何 ✗ 都退出码 1——给交付前的安装脚本用")
    args = ap.parse_args()

    print(f"Python {sys.version.split()[0]}｜{sys.platform}")
    # 打出真实路径：告诉用户「文件在哪」时直接引用这行，别凭印象拼盘符
    print(f"脚本：{os.path.abspath(__file__)}")
    rows = [("uv", *check_uv()),
            ("matplotlib", *check_matplotlib(args.deep)),
            ("lark-cli", *check_larkcli())]
    print()
    for name, flag, detail, advice in rows:
        print(f" {flag} {name:<11}{detail}")
        if advice:
            print(f"      → {advice}")

    flags = {name: flag for name, flag, *_ in rows}
    print()
    if flags["uv"] == OK and flags["lark-cli"] == OK:
        print("结论：全功能可用。按 SKILL.md 走，读表、算双优、出图、写飞书文档都能做。")
    elif flags["uv"] == OK:
        print("结论：脚本模式可用（算双优 / 出图 / 写飞书文档需要 lark-cli）。")
        print("     最简模式：让用户把底表导成 CSV 放到工作目录，只跑算数和出图，不碰飞书。")
    else:
        print("结论：还跑不了。先装 uv（唯一硬依赖），装完重跑 check_env.py。")
        print("     装 uv 之前连脚本都起不来；飞书那半可以完全没有，CSV 模式足够验证效果。")

    # --strict：只把 P0（uv）缺失判成失败——CI 上 lark-cli 装了但没登录是常态，
    #           把它算失败会让流水线永远红。
    # --strict-all：任何 ✗ 都判失败，给「要交给人用的安装脚本」用。
    has_fail = any(flag == NO for flag in flags.values())
    if args.strict or args.strict_all:
        if args.strict_all and has_fail:
            bad = [n for n, f, *_ in rows if f == NO]
            print(f"     （--strict-all：{('、'.join(bad))} 未就绪，退出码 1）")
            return 1
        if args.strict and flags["uv"] != OK:
            print("     （--strict：uv 是唯一硬依赖，缺失即判定未装好，退出码 1）")
            return 1
        if args.strict_all:
            print("     （--strict-all：全部 ✓，退出码 0）")
        else:
            print("     （--strict：P0 依赖齐全，退出码 0）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
