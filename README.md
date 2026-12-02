# shiny-octo-disco

玻尔 AI 产品周赛·北化分站赛｜写作 02：学术语言润色。

本仓库公开本次参赛 Skill 的完整作品与必要资源，无需登录即可查看或下载。

## 作品入口

- [`SKILL.md`](SKILL.md)：用途、触发条件、调用方式、输入输出、异常处理与限制。
- [`scripts/`](scripts/)：润色、事实保持审计、结果检查与自测脚本。
- [`references/`](references/)：方法、输出结构、质量检查、限制与最小示例说明。
- [`examples/minimal/`](examples/minimal/)：明确标注为合成示例的输入与预期输出，不是平台正式案例结果。

## 最小调用

```bash
python3 scripts/polish.py run \
  --case /input/case.json --input /input --work /app/work --out /app/output
python3 scripts/polish.py check --out /app/output
python3 scripts/selftest.py --skill .
```

默认规则通道仅依赖 Python 标准库，不需要网络或额外 Python 包。完整约束与边界见 `SKILL.md` 和 `references/LIMITS.md`。
