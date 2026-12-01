# 阅读03｜文献翻译

把科研原文按段落切分、锁定术语后翻译，并输出双语对照与译文核验清单。

平台按本题固定的 3 个案例运行本 Skill 并评分，判据为 **术语稳、段落全、关系准、可核验**；本目录只提交 Skill 与其运行资源，不含预先写好的正式答案。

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
- 输出：`/app/output/result.json`，字段为 `case_id` / `status` / `product`（translation / qc_report）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime`。

## 方法要点

- **术语表硬锁**：`glossary.json` 中 `lock=hard` 的条目在译文中以 `⟦Tn⟧` 占位，落笔前统一替换，术语漂移进 `qc_report.term_violations`。
- **段号一一对应**：每段带 `p001-s001` 形式的段/句号，跨页跨栏只做顺序搬运，不重排不合并，漏段与重复可数。
- **关系与数值核验**：否定、限定、数字、单位、公式与文献编号逐段比对，`negation_or_hedge_mismatch` 与数字不一致单独列出。
- **译不准就标出**：拿不准的段落 `translation` 写 `null` 并在 qc 里给原因，不用模糊措辞掩盖。

## 基准对照（合成材料，可本地复现）

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 9 | 1 |
| 条目锚点率 | 0.778 | 0.0 |
| 证据条目数 | 2 | 0 |
| 上报的不确定项 | 1 | 0 |

重复运行一致：True；独立自查通过项以 `benchmark/report.md` 的本机实测结果为准。

数字为本机实测，**不是官方案例得分**，也不替代平台评测；重跑 `python -B benchmark/run_compare.py` 可复现。

## 自测

```bash
python -B selftest/run_selftest.py      # 契约、产物、确定性、包体上限
python -B benchmark/run_compare.py      # 基线对照 + 独立自查
```

## 限制与失败处理

- 术语表未覆盖的新术语按上下文意译，并在 qc 中列为待确认，不擅自造词。
- 不联网，不调用外部翻译服务；译文由上层模型按模板填充，脚本负责对齐与校验。
- 原文如果是扫描件无文字层，先报缺口再翻译，不猜原文。

材料缺失、无法判断、运行失败三者在 `result.json` 的 `status` 与 `uncertainty` 中分别标明，并给出可人工接管的位置。

## 维护

- 版本 v2 · 2026-12-01：补独立自查脚本、合成基准对照与异常处置说明；脚本逻辑与 v1 保持同一接口。
- 修改字段前先改 `schema/result_schema.json` 与 `references/field-dictionary.md`，再跑 `selftest` 与 `benchmark`。
- 仓库：{REPO}（本目录 `{meta['gh']}`）
