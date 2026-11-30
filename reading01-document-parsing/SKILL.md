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
| 无 PyMuPDF | 退到 pypdf，只保留页级文本，记 `backend=pypdf` 与"坐标缺失" |
| 扫描页无文字层 | 该页记 `no extractable text or OCR evidence`，在 `uncertainty` 给出页码，等人接 OCR |
| 加密 PDF | 记 `encrypted PDF requires a password`，不猜内容 |
| 合并单元格 | `merged_cell_geometry=unresolved`，行列数与 bbox 仍保留，逐表列缺口 |
| 页眉页脚/页码 | 计入 `discarded` 并写原因，不混进正文 |
| 超长文 | 只按页处理，不整篇重读 |

## 预算

脚本负责抽取与序列化，模型只在"顺序可疑、合并单元格、扫描页"三类缺口上做判断；单案例控制在 64 次请求 / 900 秒 / 单次 16384 token 内。`runtime.elapsed_s` 未测量时为 `null`，不编造数值。

## 依赖与已知限制

- Python 3.10+；PyMuPDF 提供坐标与表格，缺失时降级到 pypdf。
- **未接入 OCR**：扫描页当前只报缺口，不出伪造文本；需要 OCR 时由上层 Agent 用平台 ocr-tool 补。
- 合并单元格只报"未解出"，不做猜测性合并；跨页续表不做自动合并，逐表列缺口。
- 表格 HTML 为逐行渲染，不做样式美化。

## 示例

`examples/fixture.json` 与 `selftest/` 使用合成材料，**是示例，不是正式案例结果**。运行 `python -B selftest/run_selftest.py` 可复现 5 项断言（契约、产物、确定性、包体上限、fixture）。

## 版本

v1.1 · 2026-11-30 · 增加 Markdown 标题层级、合并单元格如实上报、失败即降级路径。
