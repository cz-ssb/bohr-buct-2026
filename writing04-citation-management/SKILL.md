---
name: writing04-citation-management
description: "Citation management / 参考文献与引用管理。对稿件与文献库做双向对账：解析引用标记、按首次出现重排编号、可解释地去重合并、按 GB/T 7714 或 APA 重新排版，并逐条标出悬空引用与元数据疑点。"
---

# 写作04｜参考文献与引用管理

做的是**双向对账**：正文每一处标记都要落到一条真实条目，文末每一条都要被正文用到（或明确标"未被引用"）。改完必须能说清每一处为什么改。

## 何时触发 / 何时不触发

- 触发：给了稿件 + 文献库（bib / ris / csl-json / EndNote / CNKI 文本），要求插引用、重排编号、去重、换格式、核对条目真实性。
- 不触发：只要"随便给几篇文献"；或要求伪造/补写不存在的条目——本 Skill 一律拒绝。

## 输入

| 路径 | 说明 |
|-|-|
| `/input/case.json` | 先读 `output_contract`；`style` 以 `apa` 开头则按 APA 7，否则顺序编码制 |
| `/input/(manuscript.md|*.md|*.tex)` | 稿件正文，参考文献表可在文末或单独文件 |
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
| 编得顺 | 编号按首次出现重排；正文、图注、附录、文末列表同一 `number_map`；悬空引用单列 |
| 收得净 | `dedupe_report.md` 每条给 decision、confidence、匹配字段（DOI / 标题+作者+年份+卷期页）；同名作者不同文献判"不合并" |
| 对得上 | 条目字段统一到 CSL-JSON；DOI 做词法校验；正文断言与条目主题只做"可定位匹配"，不做语义夸奖 |

## 异常处理

| 情况 | 处置 |
|-|-|
| 条目缺失 | 该标记 `status=unresolved`，进 `unresolved.md`，**不编造条目** |
| DOI 非法/冲突 | 报 `DOI syntax invalid` 或 `same DOI with conflicting publication metadata` |
| 疑似重复但字段冲突 | 判 `keep separate`，写明冲突字段 |
| 编码/格式不支持 | 记异常并保留原稿副本 |
| 作者-年制转顺序制 | 按首次出现编号；作者或年份缺失时保留原标记并标 unresolved |

## 预算

解析、去重、重排、格式化全部脚本完成，模型只在"条目歧义、断言与文献是否匹配"上做判断。单案例 64 次请求 / 900 秒 / 单次 16384 token。

## 依赖与已知限制

- 只用标准库；**不联网**，所以 DOI 只做词法校验与同库比对，不做在线真伪核验；查不到就标 `unresolved`。
- 支持 GB/T 7714—2015 与 APA 7 的常用字段顺序，不覆盖全部冷门文献类型。
- 只处理 `.md/.txt/.tex` 正文；Word/PDF 稿件需先转文本。
- 正文语义与文献是否"真的支持该论断"只能给可定位匹配与人工复核清单，不做自动判定。

## 示例

`examples/fixture.json` 是合成稿件 + 文献库示例（**非正式案例结果**），含重复条目、缺失条目与悬空引用各一。`selftest/run_selftest.py` 覆盖契约、产物、确定性、包体上限。

## 版本

v1.1 · 2026-11-30 · 明确"不联网核验"的边界与 unresolved 口径。
