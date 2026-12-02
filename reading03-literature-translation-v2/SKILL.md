---
name: reading03-literature-translation
description: "Academic translation / 文献翻译。把英文科研摘要、方法段或全文逐段译成中文并给出段落级双语对照；锁定术语、保护数字与公式、回填引用编号，输出可直接核对的译文自检表。"
---

# 阅读03｜文献翻译

翻完要能**逐段核对**，不是"看起来通顺"。三段式：脚本切段并打保护令牌 → 模型逐段翻（不可翻的令牌原样保留）→ 脚本回填并自检术语、段落与关系。

## 何时触发 / 何时不触发

- 触发：给了英文（或中英混排）论文段落，要求译成中文、统一术语、做双语对照、检查译文遗漏或数字公式错位。
- 不触发：只要摘要大意（不需要逐段对照）；或材料根本不是文献（邮件、说明书、闲聊）。

## 输入

| 路径 | 说明 |
|-|-|
| `/input/case.json` | 先读 `output_contract`，字段名照抄 |
| `/input/(source.txt|source.md|*.pdf)` | 原文，PDF 走 `PyMuPDF → pymupdf → pdfplumber → pypdf → pdftotext → 平台 pdf-text-tool` 探测链，用哪个记 `runtime.backend` |
| `/input/glossary.json`（可选） | `[{src,tgt,lock:hard|soft,source}]`，hard 术语全篇强制 |

## 输出（`/app/output`）

`result.json` + `translation.json`（段号、原文、译文、`src_span`、`basis`）、`bilingual.md`（段落对照表）、`glossary.csv`（含锁定级别与来源）、`qc_report.md`（译/未译数、hard 术语通过率、问题清单）。

## 运行（两段式，第二段必须带 `--fill`）

```bash
SKILL_DIR=/skills/weekly-skill
# 第一段：切段、打令牌、导出血库
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
cat /app/work/next_steps.md          # 每段的原文、受保护文本、已锁定术语
cat /app/work/fill_template.json     # 键=段 ID，值=译文——照抄结构填

# 第二段：把译文写进 /app/work/fill.json 后复跑（不传 --fill 也会读 work/fill.json）
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output --fill /app/work/fill.json
```

填写规则：每条值是**该段的完整译文**；`⟦T1⟧ ⟦T2⟧` 令牌必须原样保留、顺序与数量不变；hard 术语必须用词表译名。脚本会拒收：令牌丢失/顺序错、译文里出现未保护的数字或引用、hard 术语漂移。

## 四判据落点

| 判据 | 落在哪 |
|-|-|
| 术语稳 | `glossary.csv` 锁定级别 + `qc_report.md` 的 hard 术语通过率与逐条违例（含段号） |
| 段落全 | `translation.json` 段号 `p001-s003` 与原文一一对应；未译段单独列，不混进正文 |
| 关系准 | 令牌回填校验（数字、单位、公式、`\cite`、图号）+ 否定词/限定词前后是否等量出现，不等即报人工复核 |
| 可核验 | 每段带 `src_span`（文件 + 段号）与 `basis`（译法依据：术语表/段落对照） |

## 异常处理

| 情况 | 处置 |
|-|-|
| 无译文或译文缺段 | 该段 `translation=null`、`basis=untranslated`，进 `qc_report` 与 `uncertainty` |
| 令牌被改/被删 | 拒收该段，回退原文并标"需人工复核" |
| 数字或引用少了/多了 | 拒收该段；不自动"修正"译文 |
| PDF 无文字层 | 记页级缺口，要求先 OCR，不猜原文 |
| 公式/表格为图片 | 令牌保留占位，译文中标注"公式见图" |
| 术语表内部冲突 | 两条都留，标 `conflict`，不静默择一 |

## 预算

切段、令牌、术语与校验全部脚本化；模型只做"逐段翻译"一次批处理（每批 3–5 段，带上文摘要与已锁定术语），再跑一次自检。单案例 64 次请求 / 900 秒 / 单次 16384 token 内。

## 依赖与已知限制

- Python 3.10+；无内置机器翻译模型——**译文由上层 Agent 产出**，本 Skill 负责切段、约束与验收，这是刻意的分工（避免离线环境不可用）。
- 只保证术语、数字、引用、否定范围不被破坏；译文的学术语感需人工抽检。
- 段落切分按空行与句末标点，双栏 PDF 的跨栏断句仍可能切错，脚本会标"顺序可疑"。

## 示例

`examples/fixture.json` 与 `templates/fill.json` 是合成示例（**非正式案例结果**），用一条假摘要演示"令牌保留 + 术语锁定"。`selftest/run_selftest.py` 覆盖契约、产物、确定性、包体上限。

## 版本

v1.1 · 2026-11-30 · 补上一段式导出 `next_steps.md` / `fill_template.json`，支持无 `--fill` 时读取 `work/fill.json`。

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
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 9 | 1 |
| 条目锚点率 | 0.778 | 0.0 |
| 证据条目数 | 2 | 0 |
| 上报的不确定项 | 1 | 0 |

- 重复运行一致：True
- 数字来自本机实测，非官方案例得分；复现命令同上。

## 与现有做法的边界

- **术语表硬锁**：`glossary.json` 中 `lock=hard` 的条目在译文中以 `⟦Tn⟧` 占位，落笔前统一替换，术语漂移进 `qc_report.term_violations`。
- **段号一一对应**：每段带 `p001-s001` 形式的段/句号，跨页跨栏只做顺序搬运，不重排不合并，漏段与重复可数。
- **关系与数值核验**：否定、限定、数字、单位、公式与文献编号逐段比对，`negation_or_hedge_mismatch` 与数字不一致单独列出。
- **译不准就标出**：拿不准的段落 `translation` 写 `null` 并在 qc 里给原因，不用模糊措辞掩盖。

以上改进都有对应产物可核对（结构化文件 + `coverage.md`/报告 + 自查输出），不靠文字自述。

## 交付核对清单

| 项 | 要求 |
|-|-|
| `result.json` | `case_id` / `status` / `product`（translation / qc_report）/ `evidence` / `uncertainty` / `changes` / `artifacts` / `runtime` 齐全 |
| 回链 | 每条 evidence 的 `ref` 能在 `product` 中找到，不出现“见上文” |
| 边界 | 读不出的部分写 `null` 并进 `uncertainty`，不猜、不补 |
| 产物 | `artifacts` 列出的文件都真实存在 |
| 重复运行 | 同输入两次输出逐字节一致 |

## 版本

v2 · 2026-12-01 · 增加闭合自查脚本 `scripts/validate_output.py`、合成基准 `benchmark/`（基线对照实测）与判据边界说明；接口与字段不变。
