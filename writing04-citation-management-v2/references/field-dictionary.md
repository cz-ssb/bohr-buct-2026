# 写作04｜参考文献与引用管理 · 字段字典

所有字段名以本表为准；`result.json` 顶层字段（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts`）另见 `schema/result_schema.json`。

| 字段 | 含义 | 类型 |
|-|-|-|
| `citation_map[].offset` | 正文标记的字符偏移 | `integer` |
| `citation_map[].ref` | 与 `evidence[].ref` 对应的正文定位 | `string` |
| `citation_map[].marker` | 原标记，如 `[12]`、`\cite{knuth}`、(Smith, 2020) | `string` |
| `citation_map[].keys` | 命中的文献 ID 列表，未命中位置为 null | `array<string|null>` |
| `citation_map[].status` | resolved / unresolved | `enum` |
| `references[]` | 统一 CSL-JSON 中间层，缺失字段置 null | `object[]` |
| `number_map` | 文献 id → 新编号（按首次出现） | `object` |
| `dedupe_report[].decision` | merge 或 keep separate，附判断依据 | `enum` |

## 取值约定

- 无法确定的字段写 `null`，并在 `uncertainty` 里给 `where` 与 `reason`，不要用空字符串冒充。
- `evidence[].ref` 使用文件名和字符偏移定位，例如 `manuscript.md#8`，并回链至 `citation_map[].ref`。
- 数值/DOI/页码一律来自材料，缺就 `null`。
