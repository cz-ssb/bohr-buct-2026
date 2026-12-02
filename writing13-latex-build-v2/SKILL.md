---
name: writing13-latex-build
description: "LaTeX build & repair / LaTeX 写作与编译。对 .tex 工程做多轮编译、按 file:line 定位报错根因、只做可解释的修复并输出 diff 与可复现构建清单；用户遇到编译不过、模板迁移、宽表溢出、引用未定义时使用。"
---

# 写作13｜LaTeX 写作与编译

核心是**闭环**：编译 → 按行号定位根因 → 只做可逆、可解释的修复 → 再编译到收敛 → 出 diff 与构建清单。不做"贴第一条报错就停"，也不做"缩小字号把溢出盖住"。

## 何时触发 / 何时不触发

- 触发：给了 .tex 工程（含 cls/bst/图/bib），要求编译出 PDF、修报错、迁模板、查未定义引用、处理跨页宽表。
- 不触发：只要写作内容、不需要编译；或要求改科学结论/数值——本 Skill 拒绝。

## 输入

| 路径 | 说明 |
|-|-|
| `/input/case.json` | 先读 `output_contract`；`main_file` 可指定主文件 |
| `/input/**/*.tex` `.bib` `.cls` `.sty` `.bst` 图 | 完整工程；子文件用 `\input/\include` 组织 |

## 输出（`/app/output`）

`result.json` + `preview.pdf`（编译产物）、`source/`（可编辑源码树）、`build_manifest.json`（引擎、发行版、宏包、字体、命令、逐轮 error/warning）、`errors_triage.md`（根因与级联）、`changes.json` + `diff.patch`（每一处修复）、`build.sh`（可复现构建）。

## 运行

```bash
SKILL_DIR=/skills/weekly-skill
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
```

脚本会自动做：识别主文件与工程结构 → 复制到 `output/source` → **只做两类可逆修复**（标签写法归一、补 `\end{document}`）并记 `diff.patch` → 最多 4 轮编译到 .aux/.bbl 收敛 → 抽日志根因。

**若环境没有 TeX 引擎**（`xelatex/pdflatex/lualatex` 都不在 PATH）：脚本会自动探测平台 `latex-compiler`，编译 `output/source` 下的主文件并把产物接成 `preview.pdf`（`build_manifest.command` 记实际用的编译器）。只有连编译器都没有时才如实报 `TeX engine unavailable` 并交付源码、清单与排错报告。

如果编译器是你在容器里手工跑的（脚本探测不到），用下面这条把现成 PDF 接进交付目录：

```bash
python -B "$SKILL_DIR/scripts/attach_preview.py" --pdf /app/work/engine-output.pdf --out /app/output
```

`attach_preview.py` 会校验 PDF 头、复制为 `output/preview.pdf`、把 `build_manifest.pdf_verified` 置 true，并注明"由平台编译器产出"。

## 四判据落点

| 判据 | 落在哪 |
|-|-|
| 编译得通 | `build_manifest.rounds` 逐轮 returncode / error / warning；收敛即停，4 轮不收敛如实报 |
| 改得对 | `diff.patch` 只含可解释修复；`build_manifest.numeric_fingerprint` 保留各文件数值快照，修复不得改数值 |
| 交得可用 | `source/` 完整可编辑 + `preview.pdf`；不是截图、不是片段 |
| 复现得了 | 引擎名、发行版首行、宏包/字体清单、`build.sh`、轮次全部落盘 |

## 异常处理

| 情况 | 处置 |
|-|-|
| 主文件缺失/多个 `\documentclass` 无法判定 | 报 `main file missing or ambiguous`，列出候选 |
| 缺宏包/缺字体 | 报根因与文件名，不静默改用其它字体（避免版式漂移） |
| 未定义 `\ref` | 先做标签写法归一（大小写、`-`/`_` 差异）修复；仍无对应标签则保留并报行号 |
| 报错级联 | 只报首个根因，其余按"由前者引起"归并 |
| 宽表溢出 | 报告 + 建议 tabularx/longtable；**不缩放掩盖** |
| 4 轮不收敛 | 报 `auxiliary files did not converge`，保留中间 .aux/.log |
| 引擎缺失 | 见上，改用平台编译器 + `attach_preview.py` |

## 预算

编译与日志诊断是本地子进程，不占模型请求；模型只在"根因归类、修复策略选择"上判断。单案例 64 次请求 / 900 秒 / 单次 16384 token。

## 依赖与已知限制

- 需要 TeX 发行版（TeX Live / MiKTeX）；缺失时走平台编译器路径。
- 只做两类自动修复；其余（缺宏包、字体、模板类文件缺失）如实报告，不猜、不装。
- `diff.patch` 为 unified diff，可 `git apply` 复核；不保证对所有自定义模板的版式约束都合规。

## 示例

`examples/fixture.json` 为合成长文档示例（**非正式案例结果**）。`selftest/run_selftest.py` 覆盖契约、产物、确定性、包体上限。

## 版本

v1.2 · 2026-11-30 · 加入修复回路、真实 `diff.patch`、`changes.json` 与无引擎时的 `attach_preview.py` 兜底。

## 自查与验收

跑完主流程后按顺序做三件事，全过再交付：

```bash
python -B "$SKILL_DIR/scripts/validate_output.py" /app/output/result.json   # 回链/产物/状态自洽
python -B "$SKILL_DIR/selftest/run_selftest.py"                            # 契约/产物/确定性/包体
python -B "$SKILL_DIR/benchmark/run_compare.py"                            # 基线对照，产出 report.md
```

- `validate_output.py` 逐项打印 PASS/FAIL：顶层字段、`status` 合法性、证据是否悬空、产物文件是否真实存在、`partial` 是否配了不确定项。
- 自查不过时先修产物，不允许删检查项凑通过。

## 增益证据

同一份合成材料分别跑「无 Skill 朴素做法」与「本 Skill」，由 `benchmark/run_compare.py` 实测：

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 0.5 | 0.0 |
| 结构化条目数 | 5 | 1 |
| 条目锚点率 | 0.2 | 0.0 |
| 证据条目数 | 1 | 0 |
| 上报的不确定项 | 2 | 0 |

- 重复运行一致：True
- 数字来自本机实测，非官方案例得分；复现命令同上。

## 与现有做法的边界

- **可逆修复**：只做 `label-name-normalised`（标签写法归一）与 `append-end-document`（补 `\end{document}`），每条改动带 before/after。
- **真实 unified diff**：`diff.patch` 由实际改动生成，没有改动就是空文件，不虚构修复。
- **错误定位到行**：`errors_triage.md` 逐条给 `文件:行号` 与根因，不只在第一条错误上停住。
- **数值指纹**：编译前后抽取数字串比对，防止“改版式顺手改了数据”。
- **无引擎仍出 PDF**：先探测 `latex-compiler`，成功则 `pdf_verified=true`；只有确实没有编译器时才 `pdf=null`、`distribution=null`，并给 `build.sh` 供他人复现。

以上改进都有对应产物可核对（结构化文件 + `coverage.md`/报告 + 自查输出），不靠文字自述。

## 交付核对清单

| 项 | 要求 |
|-|-|
| `result.json` | `case_id` / `status` / `product`（build_manifest / pdf）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime` 齐全 |
| 回链 | 每条 evidence 的 `ref` 能在 `product` 中找到，不出现“见上文” |
| 边界 | 读不出的部分写 `null` 并进 `uncertainty`，不猜、不补 |
| 产物 | `artifacts` 列出的文件都真实存在 |
| 重复运行 | 同输入两次输出逐字节一致 |

## 版本

v2 · 2026-12-01 · 增加闭合自查脚本 `scripts/validate_output.py`、合成基准 `benchmark/`（基线对照实测）与判据边界说明；接口与字段不变。
