# 写作02｜学术语言润色 · 字段字典

所有字段名以本表为准；`result.json` 顶层字段（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts`）另见 `schema/result_schema.json`。

| 字段 | 含义 | 类型 |
|-|-|-|
| `edits[].start/end` | 被替换文本的字符偏移（左闭右开），不得跨句 | `integer` |
| `edits[].before/after` | 原文与改文 | `string` |
| `edits[].type` | grammar/article/tense/collocation/terminology/register/concision/hedging | `enum` |
| `edits[].why` | 一句话理由；缺理由拒收 | `string` |
| `edits[].priority` | 必改 / 建议改 / 需作者确认 | `enum` |
| `integrity.fact_check` | 数字/单位/引用/图号前后比对结果 | `object` |
| `integrity.hedge_check` | 限定强度变化，任一变化则整篇回退 | `object` |

## 取值约定

- 无法确定的字段写 `null`，并在 `uncertainty` 里给 `where` 与 `reason`，不要用空字符串冒充。
- `evidence[].ref` 必须能独立定位（`file#p3.b12`、`file#L12`、`paper#PARA-7`），不允许只写“见上文”。
- 数值/DOI/页码一律来自材料，缺就 `null`。
