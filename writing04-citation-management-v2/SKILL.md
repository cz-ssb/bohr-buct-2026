---
name: writing04-citation-management
description: "Citation management / 参考文献与引用管理。对稿件与文献库做双向对账：解析引用标记、按首次出现重排数字引用、可解释地去重合并、按 GB/T 7714 或 APA 常用字段顺序排版，并逐条标出悬空引用与元数据疑点。"
---

# 写作04｜参考文献与引用管理

做的是**双向对账**：把识别出的正文标记与给定库中的条目关联，列出无法匹配的引用；未被引条目保留在参考文献表中，其 ID 不出现在 `number_map`。

## 何时触发 / 何时不触发

- 触发：给了稿件和文献库（BibTeX / RIS / CSL-JSON），要求重排编号、去重、换格式或核对条目字段。
- 不触发：只要"随便给几篇文献"；或要求伪造/补写不存在的条目——本 Skill 一律拒绝。

## 输入

| 路径 | 说明 |
|-|-|
| `/input/case.json` | 先读 `output_contract`；`style` 以 `apa` 开头则按 APA 7，否则顺序编码制 |
| `/input/` 下的 `.md`、`.txt` 或 `.tex` | 稿件正文，优先使用 `manuscript.md` |
| `/input/*.bib` `*.ris` `*.json` | 文献库；JSON 支持 CSL-JSON 数组或 `{items:[...]}` |

## 输出（`/app/output`）

`result.json` + `manuscript_revised.md`（正文引用已重排 + 新参考文献表）、`references.csl.json`（统一中间层）、`references_formatted.md`、`citation_map.csv`（偏移/段落/原标记/新标记/条目/状态）、`dedupe_report.md`（合并与不合并的判据）、`unresolved.md`（悬空引用、元数据疑点、缺失条目）。

## 运行（单段式，脚本可直接出成品）

```bash
SKILL_DIR=/skills/weekly-skill
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
```

读 `unresolved.md`：里面每条是"脚本不敢替你决定"的项（缺条目、DOI 冲突、同名作者不同文献）。需要你裁决时改输入文献库再跑一次，不要在成品里手改序号。

## 四判据落点

| 判据 | 落在哪 |
|-|-|
| 挂得对 | `citation_map.csv` 每处标记带字符偏移、所在段落、命中条目、状态 |
| 编得顺 | 顺序编码制下，识别出的数字标记按首次出现重排，与文末列表共用 `number_map`；悬空引用单列 |
| 收得净 | `dedupe_report.md` 每条给 decision、confidence、匹配字段（DOI / 标题+作者+年份+卷期页）；同名作者不同文献判"不合并" |
| 对得上 | 条目字段统一到 CSL-JSON；DOI 做词法校验；正文断言与条目主题只做"可定位匹配"，不做语义夸奖 |

## 异常处理

| 情况 | 处置 |
|-|-|
| 条目缺失 | 该标记 `status=unresolved`，进 `unresolved.md`，**不编造条目** |
| DOI 非法/冲突 | 报 `DOI syntax invalid` 或 `same DOI with conflicting publication metadata` |
| 疑似重复但字段冲突 | 判 `keep separate`，写明冲突字段 |
| 编码不支持或材料缺失 | 在 `result.json` 记录异常，状态为 `unable` |
| 作者-年制标记 | 尝试匹配唯一条目并保留标记；匹配失败标为 `unresolved` |

## 预算

脚本完成解析、去重、重排与格式化，模型请求数为 0。单案例上限为 64 次请求 / 900 秒 / 单次 16384 token。

## 依赖与已知限制

- 只用标准库；**不联网**，所以 DOI 只做词法校验与同库比对，不做在线真伪核验；查不到就标 `unresolved`。
- 支持 GB/T 7714—2015 与 APA 7 的常用字段顺序，不覆盖全部冷门文献类型。
- 只处理 `.md/.txt/.tex` 正文；Word/PDF 稿件需先转文本。
- 正文语义与文献是否"真的支持该论断"只能给可定位匹配与人工复核清单，不做自动判定。

## 示例

`examples/fixture.json` 是合成稿件与文献库示例（**非正式案例结果**），含一组重复条目和一处指向缺失条目的引用。`selftest/run_selftest.py` 覆盖契约、产物、确定性和包体上限。

## 版本

v1.1 · 2026-11-30 · 明确"不联网核验"的边界与 unresolved 口径。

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
| 结构化条目数 | 11 | 1 |
| 条目锚点率 | 0.545 | 0.0 |
| 证据条目数 | 4 | 0 |
| 上报的不确定项 | 1 | 0 |

- 重复运行一致：True
- 数字来自本机实测，非官方案例得分；复现命令同上。

## 与现有做法的边界

- **编号重排可追溯**：`number_map` 记录文献 ID 对应的首次出现编号，`citation_map` 记录原标记和新标记。
- **去重有判据**：按有效 DOI 与出版字段的相容性，或按规范化题名、作者、年份和相容的出版字段判断，`dedupe_report` 记录依据。
- **断链必报**：正文引用但列表缺失（如 `[9]`）单独进 `unresolved`，不静默补条。
- **逐句定位**：每条引用带 `offset` 与上下文，能说清“这句为什么挂这条”。

以上改进可通过结构化产物、基准报告和自查输出核对。

## 交付核对清单

| 项 | 要求 |
|-|-|
| `result.json` | `case_id` / `status` / `product`（citation_map / references）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime` 齐全 |
| 回链 | 每条 evidence 的 `ref` 能在 `product` 中找到，不出现“见上文” |
| 边界 | 读不出的部分写 `null` 并进 `uncertainty`，不猜、不补 |
| 产物 | `artifacts` 列出的文件都真实存在 |
| 重复运行 | 同输入两次输出逐字节一致 |

## 版本

v2 · 2026-12-01 · 增加自查脚本 `scripts/validate_output.py`、合成基准 `benchmark/` 与判据边界说明，并在引用映射中补齐证据回链字段 `ref`。
