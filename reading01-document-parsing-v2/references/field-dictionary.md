# 阅读01｜文献文档解析 · 字段字典

所有字段名以本表为准；`result.json` 顶层字段（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts`）另见 `schema/result_schema.json`。

| 字段 | 含义 | 类型 |
|-|-|-|
| `blocks[].ref` | 块地址 `file#p3.b12`，全篇唯一，用于回链 | `string` |
| `blocks[].page` | PDF 页码，从 1 起 | `integer` |
| `blocks[].bbox` | 该块在本页的坐标 `[x0,y0,x1,y1]`，PDF 点单位 | `number[4]|null` |
| `blocks[].reading_order` | 全局单调序号，跨栏/跨页按此排序 | `integer` |
| `blocks[].type` | title/abstract/section/para/caption/footnote/reference/header-footer/page-number | `enum` |
| `blocks[].lines[].spans[].size` | 字号（pt），用于判标题层级 | `number` |
| `sections[].parent` | 上级章节的 `ref`，顶级为 null | `string|null` |
| `tables[].cells[].rowspan/colspan` | 合并跨度；几何未解出时为 null 并标 `merged_cell_geometry=unresolved` | `integer|null` |
| `coverage.discarded[]` | 被剔除的块及原因（页眉页脚/页码/空块） | `object[]` |
| `blocks[].ocr_confidence` | OCR 块置信度；后端未提供时为 null | `number|null` |
| `tables[].merged_from` | 跨页合并来源页码及判定依据 | `integer[]` |
| `tables[].not_merged` | 跨页表未合并的可读原因 | `string` |

## 取值约定

- 无法确定的字段写 `null`，并在 `uncertainty` 里给 `where` 与 `reason`，不要用空字符串冒充。
- `evidence[].ref` 必须能独立定位（`file#p3.b12`、`file#L12`、`paper#PARA-7`），不允许只写“见上文”。
- 数值/DOI/页码一律来自材料，缺就 `null`。
