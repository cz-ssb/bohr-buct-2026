# 阅读03｜文献翻译 · 字段字典

所有字段名以本表为准；`result.json` 顶层字段（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts`）另见 `schema/result_schema.json`。

| 字段 | 含义 | 类型 |
|-|-|-|
| `segments[].id` | 段 ID `p001-s003`，原文与译文共用 | `string` |
| `segments[].source` | 原文该段文本 | `string` |
| `segments[].protected` | 打令牌后的文本，`⟦T1⟧` 为占位 | `string` |
| `segments[].translation` | 译文；未译为 null 且 `basis=untranslated` | `string|null` |
| `segments[].basis` | 译法依据：glossary / paragraph / untranslated | `string` |
| `glossary[].lock` | hard 表示全篇强制使用词表译名 | `enum(hard,soft)` |
| `qc.untranslated` | 未译段 ID 列表 | `string[]` |
| `qc.term_violations[]` | 术语漂移：段 ID、期望译名、实际文本 | `object[]` |

## 取值约定

- 无法确定的字段写 `null`，并在 `uncertainty` 里给 `where` 与 `reason`，不要用空字符串冒充。
- `evidence[].ref` 必须能独立定位（`file#p3.b12`、`file#L12`、`paper#PARA-7`），不允许只写“见上文”。
- 数值/DOI/页码一律来自材料，缺就 `null`。
