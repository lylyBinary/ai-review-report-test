# ai-review-report-test

「AI 一键复盘」技能的仓库层。**发布包里只有 `ai-review-report/`，其余都是研发基建。**

```
.
├─ ai-review-report/            ← 唯一进发布包的部分
│  ├─ SKILL.md
│  ├─ references/   (5)
│  └─ scripts/      (6)
├─ tests/
│  └─ sample.csv                ← 冒烟样本（4 行明细 + 总计行）
├─ tools/
│  └─ package.py                ← 白名单打包 + 出包体检
├─ .github/workflows/
│  └─ install-check.yml         ← 三平台安装回归
└─ dist/                        ← 出包产物（不进 git）
```

## 本地验证（Windows / macOS 通用）

```bash
# 1. 环境自检：默认看三行结论；--strict 缺 uv 时退出码 1
uv run --python 3.11 python ai-review-report/scripts/check_env.py --deep --strict

# 2. 双优计算
uv run python ai-review-report/scripts/compute_hits.py tests/sample.csv --sheet 内容类型表

# 3. 出图（裸 python 没有 matplotlib，必须走 uv run）
uv run --python 3.11 --with matplotlib python ai-review-report/scripts/make_charts.py \
  tests/sample.csv --out ./out
```

## 出包

```bash
python tools/package.py
```

体检三条：文件数 == 12、无 `__pycache__` / `.DS_Store` / tests 等研发文件、SKILL.md 能读出 `name` 与 `version`。
产出 `dist/ai-review-report-v0.0.1.zip`，并回读 zip 校验内容与源目录一致。

## CI 覆盖什么

| 能测 | 测不了（要真机） |
|---|---|
| 干净机装 uv、PATH 生效 | 扫码授权、真实登录态 |
| `python` vs `python3` 的命令差异 | 访达/启动台拉起进程的 PATH |
| npm 全局装 lark-cli、EACCES 回退 | Gatekeeper / quarantine 弹窗 |
| 命令面探测（`lark-cli sheets --help`） | 公司代理、内网证书 |
| 字体（雅黑 / 苹方）、中文豆腐块 | 中文用户名、OneDrive 重定向 |
| CSV 模式端到端、3 张 PNG、数值 | 安装器 GUI 点击流程 |

`macos-13` 为 Intel 镜像，若 GitHub 下线该标签，改用 `macos-15-intel`。

## macOS 验证通道

GitHub Actions 的 macOS runner 拿不到（秒取消 / 长时间 `Waiting for a runner`）时，用 Cirrus CI 这条备用通道：

1. https://cirrus-ci.com 用 GitHub 登录，授权本仓库；
2. push 一次，或在页面点 Trigger；
3. 看 `macOS install check` 任务的 `smoke_script` 与 `charts_artifacts`。

配置见 `.cirrus.yml`。它只覆盖「装得上 + 跑得通 + 字体正常」；**扫码授权必须真机**，任何托管 CI 都做不了。

## 版本号

唯一来源是 `ai-review-report/SKILL.md` 的 front-matter：

```yaml
name: ai-review-report
version: 0.0.1
```

打包脚本从那里读，不要再在别处写第二份。