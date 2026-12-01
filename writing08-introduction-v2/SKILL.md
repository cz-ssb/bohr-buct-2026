---
name: writing08-introduction
description: "Introduction and related work / 引言与相关工作写作。先用逐字原文证据建矩阵，再按维度分组比较、从已引文献的缺口推研究空白，并把每条贡献对回方法/图表/结果；输出可直接进论文的四段。"
---

# 写作08｜引言与相关工作

顺序不能反：**先证据矩阵，再成文**。反过来就是"逐篇摘要拼接 + 空转铺垫"，这两样都是本题的失分点。

## 何时触发 / 何时不触发

- 触发：给了若干篇文献 + 本文结果/图表，要求写引言、整理相关工作、找研究空白、核对贡献表述。
- 不触发：只要求单篇摘要；或材料里没有任何可引用的原文（此时只能给缺口清单，不能编文献）。

## 输入

| 路径 | 说明 |
|-|-|
| `/input/case.json` | 先读 `output_contract` |
| `/input/*.txt` `*.md` | 文献正文（每条引用要能逐字命中） |
| `/input/*.json`（可选） | 结构化结果/图表清单，用于贡献对齐 |
| `/input/analysis.json`（可选） | 已建好的证据矩阵，等价于 `--fill` |

## 输出（`/app/output`）

`result.json` + `intro.md`（背景/相关工作/研究空白/贡献四段散文，句末挂引用）、`evidence_matrix.csv`、`gap_evidence.json`、`contribution_map.csv`、`citation_coverage.md`、`review_notes.md`。

## 运行（两段式）

```bash
SKILL_DIR=/skills/weekly-skill
# 第一段：盘点材料、给出填写模板
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
cat /app/work/next_steps.md          # 模板字段与可用材料
cat /app/work/fill_template.json     # papers / background / gaps / contributions

# 第二段：填好 /app/work/fill.json 后复跑
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output --fill /app/work/fill.json
```

要点：
- 每条 `evidence` 是 `{"file": 材料相对路径, "quote": 逐字原文}`，`quote` 在该文件里找不到就整条拒收——**这是防"编文献"的唯一闸门**。
- `gaps` 必须给 `papers`（已纳入的 paper_id），缺口只能从这些文献的局限/未覆盖场景/冲突结论推出。
- `contributions` 的 `kind` 标 `evidence`（有图/表/数值支撑）或 `author-judgement`（作者判断）。不写"首次""显著优于"除非有对应结果。

## 四判据落点

| 判据 | 落在哪 |
|-|-|
| 立得住 | `background` 每条 claim 都带引用；无引用的句子脚本拒收 |
| 分得清 | `evidence_matrix.csv` 的 group 字段 + `intro.md` 按维度成段比较，不按时间罗列 |
| 说得实 | `gap_evidence.json` 每条 gap 指向具体文献与原文；`review_notes.md` 列未证实项 |
| 对得上 | `contribution_map.csv` 每条贡献对回证据位置；`kind` 区分有证据与作者判断 |

## 异常处理

| 情况 | 处置 |
|-|-|
| 文献与主题无关 | `relevant=false`，不进矩阵、不进比较 |
| 引文对不上原文 | 拒收该条 claim，标 `claim lacks verifiable evidence` |
| 没有任何结构化材料 | `status=partial`，只输出缺口清单与模板，不编内容 |
| 矩阵字段缺项 | 逐篇标 `evidence matrix fields need review`，不替作者补 |
| 覆盖不足 | `citation_coverage.md` 写明"仅检查提供的材料"，列缺口建议补 |
| 材料冲突 | 两条都写进 `review_notes.md`，标 conflict，不静默择一 |

## 预算

矩阵、校验、成文组装由脚本完成；模型只做"读材料 → 填矩阵与 claim"一次批处理。单案例 64 次请求 / 900 秒 / 单次 16384 token。

## 依赖与已知限制

- 只用标准库；**不检索外部文献**——覆盖范围只能等于给定材料，缺什么在 `citation_coverage.md` 里说清。
- 只支持纯文本/Markdown 材料；PDF 需先转文本。
- 成文是"证据驱动的散文"，学术语感仍需作者润色；不生成参考文献格式（交给写作04）。

## 示例

`examples/fixture.json`、`templates/fill.json` 为合成示例（**非正式案例结果**），含一条"无关文献应被排除"的用例。`selftest/run_selftest.py` 覆盖契约、产物、确定性、包体上限。

## 版本

v1.1 · 2026-11-30 · 改为四段散文输出，补 `next_steps.md` / `fill_template.json`，无 `--fill` 时读 `work/fill.json`。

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
| 结构化条目数 | 7 | 1 |
| 条目锚点率 | 0.857 | 0.0 |
| 证据条目数 | 4 | 0 |
| 上报的不确定项 | 1 | 0 |

- 重复运行一致：True
- 数字来自本机实测，非官方案例得分；复现命令同上。

## 与现有做法的边界

- **按维度成句比较**：相关工作按“问题设定/方法路线/数据与评价”分组，同一维度上写取舍，不逐篇摘要拼接。
- **空白由缺口推出**：`gap_evidence` 把每条空白绑到已引工作的具体限制（如仅室内场景），再对应本文做法。
- **贡献可核对**：每条贡献指向方法/图表/结果中的具体位置，超出证据范围的表述降级为作者判断。
- **引用覆盖检查**：关键工作、代表工作、近期进展是否覆盖，缺哪类在报告里点名。

以上改进都有对应产物可核对（结构化文件 + `coverage.md`/报告 + 自查输出），不靠文字自述。

## 交付核对清单

| 项 | 要求 |
|-|-|
| `result.json` | `case_id` / `status` / `product`（intro / gap_evidence）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime` 齐全 |
| 回链 | 每条 evidence 的 `ref` 能在 `product` 中找到，不出现“见上文” |
| 边界 | 读不出的部分写 `null` 并进 `uncertainty`，不猜、不补 |
| 产物 | `artifacts` 列出的文件都真实存在 |
| 重复运行 | 同输入两次输出逐字节一致 |

## 版本

v2 · 2026-12-01 · 增加闭合自查脚本 `scripts/validate_output.py`、合成基准 `benchmark/`（基线对照实测）与判据边界说明；接口与字段不变。
