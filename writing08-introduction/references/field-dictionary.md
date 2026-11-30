# 写作08｜引言与相关工作写作 · 字段字典

所有字段名以本表为准；`result.json` 顶层字段（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts`）另见 `schema/result_schema.json`。

| 字段 | 含义 | 类型 |
|-|-|-|
| `evidence_matrix[].paper_id` | 被引文献标识 | `string` |
| `evidence_matrix[].group` | 比较维度（按问题或方法聚类） | `string` |
| `evidence_matrix[].limitation` | 原文给出的局限，用于推研究空白 | `string` |
| `gap_evidence[].papers[]` | 支撑该 gap 的 paper_id，必须在矩阵内 | `string[]` |
| `gap_evidence[].evidence[].quote` | 逐字原文；找不到即整条拒收 | `string` |
| `contribution_map[].kind` | evidence（有图/表/数值）或 author-judgement | `enum` |

## 取值约定

- 无法确定的字段写 `null`，并在 `uncertainty` 里给 `where` 与 `reason`，不要用空字符串冒充。
- `evidence[].ref` 必须能独立定位（`file#p3.b12`、`file#L12`、`paper#PARA-7`），不允许只写“见上文”。
- 数值/DOI/页码一律来自材料，缺就 `null`。
