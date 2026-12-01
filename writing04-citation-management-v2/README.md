# 写作04｜参考文献与引用管理

把正文引用与文末列表对齐：编号重排、去重归并、断链检出、逐句定位。

平台按本题固定的 3 个案例运行本 Skill 并评分，判据为 **挂得对、编得顺、收得净、对得上**；本目录只提交 Skill 与其运行资源，不含预先写好的正式答案。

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

依赖仅 Python 3.10+ 标准库；不联网、不装包、不调用外部服务。

## 输入与输出

- 输入：`/input/case.json`（含 `case_id` 与 `output_contract`，字段名照抄）、`/input/task.md`、材料文件。
- 输出：`/app/output/result.json`，含 `case_id` / `status` / `product` / `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime`；示例契约中的 `citation_map` 和 `references` 同时出现在顶层与 `product` 中。

## 方法要点

- **编号重排可追溯**：`number_map` 记录文献 ID 对应的首次出现编号，`citation_map` 记录原标记和新标记。
- **去重有判据**：按有效 DOI 与出版字段的相容性，或按规范化题名、作者、年份和相容的出版字段判断，`dedupe_report` 记录依据。
- **断链必报**：正文引用但列表缺失（如 `[9]`）单独进 `unresolved`，不静默补条。
- **逐句定位**：每条引用带 `offset` 与上下文，能说清“这句为什么挂这条”。

## 基准对照（合成材料，可本地复现）

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 11 | 1 |
| 条目锚点率 | 0.545 | 0.0 |
| 证据条目数 | 4 | 0 |
| 上报的不确定项 | 1 | 0 |

重复运行一致：True；自查：validator: 9/9 passed

数字为本机实测，**不是官方案例得分**，也不替代平台评测；重跑 `python -B benchmark/run_compare.py` 可复现。

## 自测

```bash
python -B selftest/run_selftest.py      # 契约、产物、确定性、包体上限
python -B benchmark/run_compare.py      # 基线对照 + 独立自查
```

## 限制与失败处理

- 不联网核验 DOI 真伪；元数据只做字段级一致性检查，真实性标注为待核。
- 不猜测缺失文献的内容，缺失即 `unresolved`。
- 只处理给定稿件与给定文献库，不扩充作者未提供的条目。

材料缺失、无法判断、运行失败三者在 `result.json` 的 `status` 与 `uncertainty` 中分别标明，并给出可人工接管的位置。

## 维护

- 版本 v2 · 2026-12-01：补独立自查脚本、合成基准对照与异常处置说明；脚本逻辑与 v1 保持同一接口。
- 修改字段前先改 `schema/result_schema.json` 与 `references/field-dictionary.md`，再跑 `selftest` 与 `benchmark`。
- 仓库地址见 `GITHUB_URL.txt`。
