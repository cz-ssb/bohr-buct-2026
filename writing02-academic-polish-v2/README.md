# 写作02｜学术语言润色

在不改变事实与结论强度的前提下修掉语法硬错、统一术语、匹配学术语域，并逐条记录改了什么、为什么。

平台按本题固定的 3 个案例运行本 Skill 并评分，判据为 **改得对、说得像、没改坏、讲得清**；本目录只提交 Skill 与其运行资源，不含预先写好的正式答案。

## 目录

| 路径 | 内容 |
|-|-|
| `SKILL.md` | 入口：触发条件、输入输出、执行流程、判据落点、异常矩阵、自查清单 |
| `scripts/run_case.py` | 主流程：读取 `/input`，产出 `/app/output/result.json` 与结构化产物 |
| `scripts/runtime.py` | 公共运行时：参数、契约字段映射、证据哈希、异常兜底 |
| `scripts/validate_output.py` | 独立自查：回链是否悬空、产物是否齐全、状态与不确定项是否自洽 |
| `schema/result_schema.json` | `result.json` 的 JSON Schema |
| `references/field-dictionary.md` | 字段字典与取值约定（判不准就 `null` + 原因） |
| `examples/` | 合成示例与使用说明（**非正式案例结果**） |
| `benchmark/` | 合成材料上的基线对照，`report.md` 为实测数字 |
| `selftest/` | 一键自测（契约、产物、确定性、包体上限） |

## 安装与调用

```bash
SKILL_DIR=/skills/weekly-skill
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
python -B "$SKILL_DIR/scripts/validate_output.py" /app/output/result.json
```

依赖仅 Python 3.10+ 与镜像内已有库；不联网、不装包、不调用外部服务。`--fill` 为可选的语义填充文件，未提供时按规则自动生成待填骨架。

## 输入与输出

- 输入：`/input/case.json`（含 `case_id` 与 `output_contract`，字段名照抄）、`/input/task.md`、材料文件。
- 输出：`/app/output/result.json`，字段为 `case_id` / `status` / `product`（revised_text / integrity_report）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime`。

## 方法要点

- **字符偏移级修改记录**：每条改动带 `start/end/before/after/type/why`，可按偏移回贴原文，不靠整段重写。
- **限定强度守护**：`may/might/suggest` 不得改成断言，数字、单位、引用编号、图表指向逐条比对，改动即进 `integrity_report`。
- **术语全篇一致**：`terminology.json` 给定 canonical 与 variants，全文替换为同一写法，漂移单独列出。
- **只改硬错**：语法、搭配、标点、时态语态为主，不做同义替换式“润色”掩盖原句问题。

## 基准对照（合成材料，可本地复现）

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 5 | 1 |
| 条目锚点率 | 0.4 | 0.0 |
| 证据条目数 | 1 | 0 |
| 上报的不确定项 | 1 | 0 |

重复运行一致：True；自查：validator: 8/9 passed

数字为本机实测，**不是官方案例得分**，也不替代平台评测；重跑 `python -B benchmark/run_compare.py` 可复现。

## 自测

```bash
python -B selftest/run_selftest.py      # 契约、产物、确定性、包体上限
python -B benchmark/run_compare.py      # 基线对照 + 独立自查
```

## 限制与失败处理

- 不重写论证结构，不新增未给出的数据与引用。
- 作者原意与期刊风格冲突时保留原意，在 `integrity_report` 里标注建议而非直接改。
- 中文稿件只做语言层修改，不做翻译。

材料缺失、无法判断、运行失败三者在 `result.json` 的 `status` 与 `uncertainty` 中分别标明，并给出可人工接管的位置。

## 维护

- 版本 v2 · 2026-12-01：补独立自查脚本、合成基准对照与异常处置说明；脚本逻辑与 v1 保持同一接口。
- 修改字段前先改 `schema/result_schema.json` 与 `references/field-dictionary.md`，再跑 `selftest` 与 `benchmark`。
- 仓库：{REPO}（本目录 `{meta['gh']}`）
