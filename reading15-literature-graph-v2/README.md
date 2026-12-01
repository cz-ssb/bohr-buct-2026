# 阅读15｜文献知识图谱构建

从多篇论文抽取实体与关系，绑到段落级证据，输出可查询的知识图谱。

平台按本题固定的 3 个案例运行本 Skill 并评分，判据为 **抽得准、连得对、对得齐、查得到回得去**；本目录只提交 Skill 与其运行资源，不含预先写好的正式答案。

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
- 输出：`/app/output/result.json`，字段为 `case_id` / `status` / `product`（graph / queries）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime`。

## 方法要点

- **段落级定位**：节点与边一律绑 `paper#PARA-n`（JATS 段号），不绑页码，跨版式仍可回查。
- **别名合并有依据**：缩写、大小写、全称简称按显式规则归一，合并写 `merged_from` 与依据，同名不同对象不合并。
- **只建有证据的边**：关系必须带原文引句，转述/共现/推测不升级为事实边，证据强度单列。
- **查询可验证**：给出至少 3 个真实查询，返回子图 + 支撑证据 + 查不到的部分。

## 基准对照（合成材料，可本地复现）

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 38 | 1 |
| 条目锚点率 | 0.737 | 0.0 |
| 证据条目数 | 2 | 0 |
| 上报的不确定项 | 0 | 0 |

重复运行一致：True；自查：validator: 9/9 passed

数字为本机实测，**不是官方案例得分**，也不替代平台评测；重跑 `python -B benchmark/run_compare.py` 可复现。

## 自测

```bash
python -B selftest/run_selftest.py      # 契约、产物、确定性、包体上限
python -B benchmark/run_compare.py      # 基线对照 + 独立自查
```

## 限制与失败处理

- 两篇论文材料分离，第一篇的 DOI/作者不得套到第二篇；材料缺失时按 `corpus-manifest` 如实标注。
- 公式已线性化，不推断图中数值；图里没写的量不补。
- 别名规则覆盖不到的写法进 `uncertainty`，不做静默合并。

材料缺失、无法判断、运行失败三者在 `result.json` 的 `status` 与 `uncertainty` 中分别标明，并给出可人工接管的位置。

## 维护

- 版本 v2 · 2026-12-01：补独立自查脚本、合成基准对照与异常处置说明；脚本逻辑与 v1 保持同一接口。
- 修改字段前先改 `schema/result_schema.json` 与 `references/field-dictionary.md`，再跑 `selftest` 与 `benchmark`。
- 仓库：{REPO}（本目录 `{meta['gh']}`）
