---
name: reading01-document-parsing
description: "Document parsing / 文献解析。把科研 PDF 或纯文本解析成带页码、坐标与阅读顺序的版面块、章节树、表格单元格和公式锚点；用户要抽取全文结构、修双栏错序、还原表格或核对原文位置时使用。"
---

# 阅读01｜文献文档解析

把一份 PDF（或纯文本稿）解析成**可回原文**的结构，而不是一段"看起来像全文"的文本。核心产物是版面块（page→block→span），章节树、表格单元格与公式都挂在块上。

## 何时触发 / 何时不触发

- 触发：给了 PDF/扫描件/文本稿，要求提取正文、修阅读顺序、还原表格、识别章节层级、定位公式，或核对"这段文字在第几页哪个位置"。
- 不触发：只要摘要或问答、不需要版面定位；或输入根本不是文档（图片问答、数据表分析）。

## 输入

| 路径 | 说明 |
|-|-|
| `/input/case.json` | 先读 `output_contract`，字段名照抄，不自创 |
| `/input/task.md` | 题面与本案例的额外约束 |
| `/input/*.pdf` `/input/*.md` `/input/*.txt` | 实际材料；PDF 不保证有文字层 |

## 输出（`/app/output`）

`result.json`（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime`），以及：

| 文件 | 内容 |
|-|-|
| `blocks.json` | 每个块的 `ref`（`file#p3.b12`）、`page`、`bbox`、`reading_order`、`type`、`lines.spans` |
| `sections.json` | 章节树，保留多级编号与 `parent`；Markdown 标题按层级挂载 |
| `tables/cells.json` `tables/tables.html` | 单元格行列、bbox、行列数；合并单元格几何未解出时显式标 `unresolved` |
| `formulas.json` | 公式编号、块引用、`linearized` 标记（不还原语义） |
| `coverage.md` | 原文块数 / 保留块数 / 丢弃块及原因（页眉页脚、页码、空块）、后端与缺口 |

## 运行（两段式）

第一段，抽取结构与缺口：

```bash
SKILL_DIR=/skills/weekly-skill
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
```

读 `coverage.md` 与 `result.json.uncertainty`，确认哪几页缺文字层、哪张表合并单元格未解出、哪段顺序可疑。第二段只针对缺口补判（OCR 或人工核对），补完再跑同一条命令，结果覆盖写。

```bash
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
```

## 四判据落点

| 判据 | 落在哪 |
|-|-|
| 提得全 | `coverage.md`：原文块数、保留块数、逐条丢弃原因；页眉页脚按"页边区域内重复文本"剔除并留痕 |
| 排得对 | `blocks.json.reading_order` 全局单调；双栏按 x 坐标聚类，跨栏块单列；跨页段落按"上页末块未结束 + 下页首块"判续接 |
| 拆得清 | `sections.json` 层级与编号；`tables/cells.json` 的行列、bbox、列数；公式按编号回链，上下标不猜 |
| 核得回 | 每块带 `page + bbox`，`evidence` 的 `locator_hash` 由 `ref+原文` 计算，可独立复核 |

## 异常处理

| 情况 | 处置 |
|-|-|
| 无 PyMuPDF | 按 `fitz → pymupdf → pdfplumber → pypdf → pdftotext → 平台 pdf-text-tool` 顺序探测，用哪个就写 `runtime.backend`；缺坐标时按"行+页码锚点"建块，并用 `text-cluster` 重建三线表 |
| 扫描页无文字层 | 自动渲染 200dpi PNG 并调 `tesseract`/平台 `ocr-tool`；OCR 成功则出块（`ocr=true`），失败才记缺口并保留 PNG 路径 |
| 加密 PDF | 记 `encrypted PDF requires a password`，不猜内容 |
| 合并单元格 | `merged_cell_geometry=unresolved`，行列数与 bbox 仍保留，逐表列缺口 |
| 页眉页脚/页码 | 计入 `discarded` 并写原因，不混进正文 |
| 超长文 | 只按页处理，不整篇重读 |

## 预算

脚本负责抽取与序列化，模型只在"顺序可疑、合并单元格、扫描页"三类缺口上做判断；单案例控制在 64 次请求 / 900 秒 / 单次 16384 token 内。`runtime.elapsed_s` 未测量时为 `null`，不编造数值。

## 依赖与已知限制

- Python 3.10+；有 PyMuPDF 时用坐标做双栏排序、框线表与文字簇表重建；没有时按探测链退到文本层，仍出页级块与行锚点。
- **OCR 已接通**：无文字层页会渲染 PNG 并调 `tesseract`（优先）或平台 `ocr-tool`；两者都没有才记缺口，绝不编造原文。
- 表格两条路：`find_tables` 取框线表；无框线时按 word 坐标聚行聚列重建（≥3 行、≥3 列、短单元格才成立），否则保持正文、不硬造表。
- 合并单元格只报"未解出"，不做猜测性合并；跨页续表不做自动合并，逐表列缺口。
- 表格 HTML 为逐行渲染，不做样式美化。

## 示例

`examples/fixture.json` 与 `selftest/` 使用合成材料，**是示例，不是正式案例结果**。运行 `python -B selftest/run_selftest.py` 可复现 5 项断言（契约、产物、确定性、包体上限、fixture）。

## 版本

v1.1 · 2026-11-30 · 增加 Markdown 标题层级、合并单元格如实上报、失败即降级路径。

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
| 结构化条目数 | 13 | 0 |
| 条目锚点率 | 1.0 | 0.0 |
| 证据条目数 | 11 | 0 |
| 上报的不确定项 | 1 | 0 |

- 重复运行一致：True
- 数字来自本机实测，非官方案例得分；复现命令同上。

## 与现有做法的边界

- **栏序带分组**：按跨栏块把页面切成若干横带，带内左栏先行、右栏后行，跨栏块单独成带不下沉到栏内，避免双栏串行。
- **合并单元格如实上报**：几何判不出时 `rowspan/colspan` 写 `null` 并标 `merged_cell_geometry=unresolved`，不硬写 1，逐表列缺口。
- **页眉页脚剔除留痕**：只剔除“页边区域内且全文重复”的文本与页码，其余保留，丢弃项进 `coverage.discarded` 带原因。
- **块级回链**：`ref=file#p3.b12` + `bbox` + `locator_hash`，任何一段都能回到页码与坐标。

以上改进都有对应产物可核对（结构化文件 + `coverage.md`/报告 + 自查输出），不靠文字自述。

## 交付核对清单

| 项 | 要求 |
|-|-|
| `result.json` | `case_id` / `status` / `product`（blocks / sections / tables / formulas / coverage）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime` 齐全 |
| 回链 | 每条 evidence 的 `ref` 能在 `product` 中找到，不出现“见上文” |
| 边界 | 读不出的部分写 `null` 并进 `uncertainty`，不猜、不补 |
| 产物 | `artifacts` 列出的文件都真实存在 |
| 重复运行 | 同输入两次输出逐字节一致 |

## 版本

v2 · 2026-12-01 · 增加闭合自查脚本 `scripts/validate_output.py`、合成基准 `benchmark/`（基线对照实测）与判据边界说明；接口与字段不变。
