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
# 1. 环境自检：看三行结论（! 是提示不是失败）
uv run --python 3.11 python ai-review-report/scripts/check_env.py --deep

#   包里的 --strict 语义是「任何 ✗ 就退出码 1」，所以 CI 不启用它：
#   托管机器能装 lark-cli 却无法登录，必然留一个 ✗，会把好机器判成装坏。
#   安装是否成功，看「安装 uv」「安装 lark-cli」这两步自己的退出码。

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

GitHub Actions 的 macOS runner 拿不到（秒取消 / 长时间 `Waiting for a runner`）时，用外部 CI 兜底。**按当前网络实测选择**：

| 通道 | 可访问性 | 配置 |
|---|---|---|
| Codemagic | ✅ 可直连（301，1.4s） | `codemagic.yaml` |
| Cirrus CI | ❌ 当前网络被阻断（http=000） | `.cirrus.yml`（需代理） |

Codemagic 用法：

1. https://codemagic.io 用 GitHub 登录，Add application 选本仓库；
2. 自动识别 `codemagic.yaml`，点 Start new build；
3. 看 `冒烟｜双优计算 + 出图` 的日志与 artifacts 里的三张图。

它只覆盖「装得上 + 跑得通 + 字体正常」；**扫码授权必须真机**，任何托管 CI 都做不了。

## 版本号

唯一来源是 `ai-review-report/SKILL.md` 的 front-matter：

```yaml
name: ai-review-report
version: 0.0.1
```

打包脚本从那里读，不要再在别处写第二份。