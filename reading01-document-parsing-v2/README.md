# 阅读01｜文献文档解析

把 PDF 或文本稿解析成可回原文的结构：版面块、阅读顺序、章节树、表格单元格、公式锚点。

平台按本题固定的 3 个案例运行本 Skill 并评分，判据为 **提得全、排得对、拆得清、核得回**；本目录只提交 Skill 与其运行资源，不含预先写好的正式答案。

## 目录

| 路径 | 内容 |
|-|-|
| `SKILL.md` | 入口：触发条件、输入输出、执行流程、判据落点、异常矩阵、自查清单 |
| `scripts/run_case.py` | 主流程：读取 `/input`，产出 `/app/output/result.json` 与结构化产物 |
| `scripts/runtime.py` | 公共运行时：参数、契约字段映射、证据哈希、异常兜底 |
| `scripts/validate_output.py` | 独立自查：回链是否悬空、产物是否齐全、状态与不确定项是否自洽 |
| `schema/result_schema.json` | `result.json` 的 JSON Schema |
| `references/field-dictionary.md` | 字段字典与取值约定（判不准就 `null` + 原因） |
| `examples/` | 合成示例与使用说明（**非正式案例结果**） |
| `benchmark/` | 合成材料上的基线对照，`report.md` 为实测数字 |
| `selftest/` | 一键自测（契约、产物、确定性、包体上限） |

## 安装与调用

```bash
SKILL_DIR=/skills/weekly-skill
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
python -B "$SKILL_DIR/scripts/validate_output.py" /app/output/result.json
```

依赖仅 Python 3.10+ 与镜像内已有库；不联网、不装包、不调用外部服务。`--fill` 为可选的语义填充文件，未提供时按规则自动生成待填骨架。

## 输入与输出

- 输入：`/input/case.json`（含 `case_id` 与 `output_contract`，字段名照抄）、`/input/task.md`、材料文件。
- 输出：`/app/output/result.json`，字段为 `case_id` / `status` / `product`（blocks / sections / tables / formulas / coverage）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime`。

## 方法要点

- **栏序带分组**：按跨栏块把页面切成若干横带，带内左栏先行、右栏后行，跨栏块单独成带不下沉到栏内，避免双栏串行。
- **合并单元格如实上报**：几何判不出时 `rowspan/colspan` 写 `null` 并标 `merged_cell_geometry=unresolved`，不硬写 1，逐表列缺口。
- **页眉页脚剔除留痕**：只剔除“页边区域内且全文重复”的文本与页码，其余保留，丢弃项进 `coverage.discarded` 带原因。
- **块级回链**：`ref=file#p3.b12` + `bbox` + `locator_hash`，任何一段都能回到页码与坐标。

## 基准对照（合成材料，可本地复现）

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 13 | 0 |
| 条目锚点率 | 1.0 | 0.0 |
| 证据条目数 | 11 | 0 |
| 上报的不确定项 | 1 | 0 |

重复运行一致：True；自查：

数字为本机实测，**不是官方案例得分**，也不替代平台评测；重跑 `python -B benchmark/run_compare.py` 可复现。

## 自测

```bash
python -B selftest/run_selftest.py      # 契约、产物、确定性、包体上限
python -B benchmark/run_compare.py      # 基线对照 + 独立自查
```

## 限制与失败处理

- OCR 已接通：无文字层页渲染 200dpi PNG 后调 `tesseract` 或平台 `ocr-tool`，成功则出块并标 `ocr=true`，失败才记缺口（写入 `uncertainty`），不出伪造文本。
- 合并单元格只报“未解出”，不做猜测性合并；跨页续表逐表列缺口，不自动合并。
- 公式只做结构识别（编号 + 线性化文本），不还原数学语义。

材料缺失、无法判断、运行失败三者在 `result.json` 的 `status` 与 `uncertainty` 中分别标明，并给出可人工接管的位置。

## 维护

- 版本 v2 · 2026-12-01：补独立自查脚本、合成基准对照与异常处置说明；脚本逻辑与 v1 保持同一接口。
- 修改字段前先改 `schema/result_schema.json` 与 `references/field-dictionary.md`，再跑 `selftest` 与 `benchmark`。
- 仓库：{REPO}（本目录 `{meta['gh']}`）
