---
name: writing02-academic-polish
description: "Academic editing / 学术润色。对论文、学位论文或基金申请书做句子级最小编辑，逐处给出原文/改文/类型/理由，并守住数字、引用与限定强度不被改坏；用户要润色、改语法、统一术语或去 AI 腔时使用。"
---

# 写作02｜学术语言润色

只做**句子级最小编辑**。整段重写等于把"没改坏"这一项送掉：本 Skill 的验收线是"改完的事实指纹与原文完全一致"。

## 何时触发 / 何时不触发

- 触发：粘来稿件（纯文本 / Markdown / LaTeX 片段）要求润色、改语法与搭配、统一术语、调整学术语气。
- 不触发：纯内容问答、要求改写观点或补数据；输入不是稿件时也不要擅自改写。

## 输入

| 路径 | 说明 |
|-|-|
| `/input/case.json` | 先读 `output_contract`；`register` 可指定 journal / thesis / grant / review-reply / abstract |
| `/input/(manuscript.md|*.txt|*.md)` | 原稿 |
| `/input/terminology.json`（可选） | `[{canonical, variants[], first_use_definition, section}]` |

## 输出（`/app/output`）

`result.json` + `revised.md`、`edits.csv`（start/end/原文/改文/类型/理由/是否必改/diff）、`term_table.csv`、`integrity_report.json`（事实与 hedge 是否守恒）、`manual_check.md`。

## 运行（两段式）

```bash
SKILL_DIR=/skills/weekly-skill
# 第一段：切句、标出可编辑区间、导出血库
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
cat /app/work/next_steps.md          # 逐句列出 [start:end] 与原文
cat /app/work/sentence_offsets.json  # 机器可读的偏移表

# 第二段：把编辑写进 /app/work/fill.json（数组）后复跑
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output --fill /app/work/fill.json
```

每条编辑：
```json
{"start": 12, "end": 36, "after": "改后的整句", "type": "grammar", "why": "主谓一致"}
```
`type` ∈ grammar / article / tense / collocation / terminology / register / concision / hedging。脚本逐条拒收：跨句边界、与已接受编辑重叠、事实指纹变化、非最小编辑（相似度 < 0.65）、无理由或类型越界。

## 四判据落点

| 判据 | 落在哪 |
|-|-|
| 改得对 | `edits.csv` 每条带原文、改文、受控类型与理由，可逐条采纳/驳回 |
| 说得像 | `case.register` 对应语域规则写入 `manual_check.md`；`term_table.csv` 全篇回扫变体 |
| 没改坏 | `integrity_report.json`：事实指纹（数字/单位/引用/图号）与 hedge 词表前后一致；任一变化则整篇回退 |
| 讲得清 | 每条给"建议改/必改/需作者确认"，并说明依据；拿不准的不硬改 |

## 异常处理

| 情况 | 处置 |
|-|-|
| 没有提供编辑 | `status=partial`，`review_notes` 写"逐句复核待补"，不假装改过 |
| 编辑跨句或重叠 | 拒收该条，指明偏移位置 |
| 数字/引用/图号被改 | 拒收该条；整篇指纹不符时全部回退 |
| hedge 被加强/削弱 | 拒收该条（例如 may→will、associated with→causes） |
| 术语表内部冲突 | 两条都留，标 `conflict` |
| 中英混排 / 编码混乱 | 按 UTF-8 读取，异常字符进 `uncertainty` |

## 预算

切句、指纹、差分与校验全脚本化；模型只做"逐句润色并给理由"一次批处理。单案例 64 次请求 / 900 秒 / 单次 16384 token。

## 依赖与已知限制

- 只用标准库；**不含语言模型**——语义改写由上层 Agent 完成，本 Skill 负责约束与验收（离线可用是刻意设计）。
- **自动机械修正层**：无需模型即修正重复词、句内多余空格、标点前空格、括号后空格、`et al .` 间距、逗号后缺空格六类排版硬错，每条带 `before/after` 与理由，写进同一条 `edits.csv`（`scope=mechanical`）。事实指纹按"忽略空白差异"比对，数字、引用、图号、hedge 强度仍逐条守恒。
- 只保证"不改坏 + 排掉排版硬错"，不保证每句都更像母语；语域判断需作者确认。
- 相似度阈值 0.65 是硬门槛，短句改写可能被误拒，需拆成更小的编辑重提。

## 示例

`examples/fixture.json`、`templates/fill.json` 是合成示例（**非正式案例结果**），演示"最小编辑 + 指纹守卫"。`selftest/run_selftest.py` 覆盖契约、产物、确定性、包体上限。

## 版本

v1.1 · 2026-11-30 · 增加 `sentence_offsets.json` 与 `next_steps.md`，无 `--fill` 时读 `work/fill.json`。

## 自查与验收

跑完主流程后按顺序做三件事，全过再交付：

```bash
python -B "$SKILL_DIR/scripts/validate_output.py" /app/output/result.json   # 回链/产物/状态自洽
python -B "$SKILL_DIR/selftest/run_selftest.py"                            # 契约/产物/确定性/包体
python -B "$SKILL_DIR/benchmark/run_compare.py"                            # 基线对照，产出 report.md
```

- `validate_output.py` 逐项打印 PASS/FAIL：顶层字段、`status` 合法性、证据是否悬空、产物文件是否真实存在、`partial` 是否配了不确定项。
- 自查不过时先修产物，不允许删检查项凑通过。

## 增益证据

同一份合成材料分别跑「无 Skill 朴素做法」与「本 Skill」，由 `benchmark/run_compare.py` 实测：

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 6 | 1 |
| 条目锚点率 | 0.5 | 0.0 |
| 证据条目数 | 1 | 0 |
| 上报的不确定项 | 1 | 0 |

- 重复运行一致：True
- 数字来自本机实测，非官方案例得分；复现命令同上。

## 与现有做法的边界

- **字符偏移级修改记录**：每条改动带 `start/end/before/after/type/why`，可按偏移回贴原文，不靠整段重写。
- **限定强度守护**：`may/might/suggest` 不得改成断言，数字、单位、引用编号、图表指向逐条比对，改动即进 `integrity_report`。
- **术语全篇一致**：`terminology.json` 给定 canonical 与 variants，全文替换为同一写法，漂移单独列出。
- **只改硬错**：语法、搭配、标点、时态语态为主，不做同义替换式“润色”掩盖原句问题。

以上改进都有对应产物可核对（结构化文件 + `coverage.md`/报告 + 自查输出），不靠文字自述。

## 交付核对清单

| 项 | 要求 |
|-|-|
| `result.json` | `case_id` / `status` / `product`（revised_text / integrity_report）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime` 齐全 |
| 回链 | 每条 evidence 的 `ref` 能在 `product` 中找到，不出现“见上文” |
| 边界 | 读不出的部分写 `null` 并进 `uncertainty`，不猜、不补 |
| 产物 | `artifacts` 列出的文件都真实存在 |
| 重复运行 | 同输入两次输出逐字节一致 |

## 版本

v2 · 2026-12-01 · 增加闭合自查脚本 `scripts/validate_output.py`、合成基准 `benchmark/`（基线对照实测）与判据边界说明；接口与字段不变。
