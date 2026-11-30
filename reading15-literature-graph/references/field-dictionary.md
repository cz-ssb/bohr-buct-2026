# 阅读15｜文献知识图谱构建 · 字段字典

所有字段名以本表为准；`result.json` 顶层字段（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts`）另见 `schema/result_schema.json`。

| 字段 | 含义 | 类型 |
|-|-|-|
| `papers[].paper_id` | 论文标识；两篇各自独立，不互相套用元数据 | `string` |
| `nodes[].paper_id/para_id` | 实体出处，`para_id` 为 JATS 段落 ID（非页码） | `string` |
| `nodes[].surface` | 原文写法，必须出现在所属 `quote` 中 | `string` |
| `nodes[].type` | Researcher/Material/Method/Task/Metric/Conclusion | `enum` |
| `nodes[].aliases[]` | 已合并的等价写法 | `string[]` |
| `edges[].pred` | 受控谓词 uses/evaluates_on/measures/compares_with/outperforms/supports/limits/reports | `enum` |
| `edges[].evidence.strength` | direct/indirect/review-relayed；转述句强制降级 | `enum` |
| `alignments[].decision` | merge 或 negative；negative 必写理由 | `enum(merge,negative)` |
| `queries[].status` | found 或 insufficient_evidence | `enum` |

## 取值约定

- 无法确定的字段写 `null`，并在 `uncertainty` 里给 `where` 与 `reason`，不要用空字符串冒充。
- `evidence[].ref` 必须能独立定位（`file#p3.b12`、`file#L12`、`paper#PARA-7`），不允许只写“见上文”。
- 数值/DOI/页码一律来自材料，缺就 `null`。
