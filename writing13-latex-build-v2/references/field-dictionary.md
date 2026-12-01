# 写作13｜LaTeX 写作与编译 · 字段字典

所有字段名以本表为准；`result.json` 顶层字段（`case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts`）另见 `schema/result_schema.json`。

| 字段 | 含义 | 类型 |
|-|-|-|
| `manifest.engine` | 实际使用的引擎（xelatex/pdflatex/lualatex） | `string` |
| `manifest.rounds[]` | 逐轮 returncode / errors / warnings | `object[]` |
| `manifest.numeric_fingerprint` | 各 .tex 数值快照，修复不得改变 | `object` |
| `manifest.pdf_verified` | PDF 头校验通过才为 true | `boolean` |
| `changes[].rule` | 修复规则：label-name-normalised / append-end-document | `enum` |
| `diff.patch` | unified diff，可 `git apply` 复核 | `text` |

## 取值约定

- 无法确定的字段写 `null`，并在 `uncertainty` 里给 `where` 与 `reason`，不要用空字符串冒充。
- `evidence[].ref` 必须能独立定位（`file#p3.b12`、`file#L12`、`paper#PARA-7`），不允许只写“见上文”。
- 数值/DOI/页码一律来自材料，缺就 `null`。
