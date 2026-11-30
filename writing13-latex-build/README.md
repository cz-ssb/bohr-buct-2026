# 写作13｜LaTeX 写作与编译

入口是 `SKILL.md`（YAML `name`/`description` + 运行流程 + 四判据落点 + 异常矩阵）。

| 目录 | 内容 |
|-|-|
| `scripts/` | 可离线运行的执行脚本 |
| `schema/` | `result.json` 的 JSON Schema |
| `references/` | 字段字典与取值约定 |
| `examples/` | 合成示例（非正式结果） |
| `selftest/` | 一键自测 |

```bash
python -B selftest/run_selftest.py
```
