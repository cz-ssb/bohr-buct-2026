# 写作13｜LaTeX 写作与编译

把 LaTeX 稿件修到能编译：定位错误到文件行号、做可逆修复、留真实 diff 与可复现构建记录。

平台按本题固定的 3 个案例运行本 Skill 并评分，判据为 **编译得通、改得对、交得可用、复现得了**；本目录只提交 Skill 与其运行资源，不含预先写好的正式答案。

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
- 输出：`/app/output/result.json`，字段为 `case_id` / `status` / `product`（build_manifest / pdf）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime`。

## 方法要点

- **可逆修复**：只做 `label-name-normalised`（标签写法归一）与 `append-end-document`（补 `\end{document}`），每条改动带 before/after。
- **真实 unified diff**：`diff.patch` 由实际改动生成，没有改动就是空文件，不虚构修复。
- **错误定位到行**：`errors_triage.md` 逐条给 `文件:行号` 与根因，不只在第一条错误上停住。
- **数值指纹**：编译前后抽取数字串比对，防止“改版式顺手改了数据”。
- **无引擎如实说明**：环境没有 TeX 时 `pdf=null`、`distribution=null`，并给 `build.sh` 供他人复现。

## 基准对照（合成材料，可本地复现）

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 0.5 | 0.0 |
| 结构化条目数 | 5 | 1 |
| 条目锚点率 | 0.2 | 0.0 |
| 证据条目数 | 1 | 0 |
| 上报的不确定项 | 2 | 0 |

重复运行一致：True；自查：validator: 9/9 passed

数字为本机实测，**不是官方案例得分**，也不替代平台评测；重跑 `python -B benchmark/run_compare.py` 可复现。

## 自测

```bash
python -B selftest/run_selftest.py      # 契约、产物、确定性、包体上限
python -B benchmark/run_compare.py      # 基线对照 + 独立自查
```

## 限制与失败处理

- 不自动下载宏包、不联网；缺宏包只报缺，不替换等价包。
- 不做版式缩放掩盖溢出，宽表问题如实列出。
- 无 TeX 引擎时不出伪造 PDF，`pdf_verified=false`。

材料缺失、无法判断、运行失败三者在 `result.json` 的 `status` 与 `uncertainty` 中分别标明，并给出可人工接管的位置。

## 维护

- 版本 v2 · 2026-12-01：补独立自查脚本、合成基准对照与异常处置说明；脚本逻辑与 v1 保持同一接口。
- 修改字段前先改 `schema/result_schema.json` 与 `references/field-dictionary.md`，再跑 `selftest` 与 `benchmark`。
- 仓库：{REPO}（本目录 `{meta['gh']}`）
