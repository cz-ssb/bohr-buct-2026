---
name: reading15-literature-graph
description: "Literature knowledge graph / 文献知识图谱。从两篇（或多篇）论文的 JATS 段落抽取实体与有证据支持的关系，做跨篇别名对齐并给出可执行查询；每个节点和边都能回到段落 ID 与原文短引。"
---

# 阅读15｜文献知识图谱构建

建的是**带证据的图**，不是概念联想图。每条边都要能在指定段落里逐字找到谓词与两个端点；对齐不了就写"不合并"并给理由。

## 本题输入的特殊性（务必先看）

- 输入是**两篇独立论文**：`corpus-manifest.json`（DOI / 作者 / 来源哈希 / 许可证）、`material.json`（两篇段落汇总索引）、`primary-material.json`（原论文）、`secondary-material.json`（新增论文）。
- 根目录的 DOI / title / authors 属于**第一篇**，不得套到第二篇。
- 位置用 **JATS 段落 ID**（如 `PARA-12`），包里没有 PDF 页码；**不许把自建页序当原 PDF 页码**。
- 公式与上下标已线性化，可回查 `secondary-publisher.xml`；不提供图像像素与补充附件，**不推断图中数值**。
- 同一篇论文的多种文件格式**不算跨篇证据**。

## 何时触发 / 何时不触发

- 触发：给了论文或多篇论文集合，要求抽实体关系、建图、跨篇对齐、做图谱查询。
- 不触发：只要单篇摘要；或要求"凭领域知识补全"关系——本 Skill 拒收无原文证据的边。

## 输出（`/app/output`）

`result.json` + `graph.json`（papers / nodes / edges / alignments / queries）、`nodes.csv`、`edges.csv`、`alignment_log.json`、`queries.md`（查询、结果子图、证据、`insufficient_evidence`）。

## 运行（两段式）

```bash
SKILL_DIR=/skills/weekly-skill
# 第一段：装载材料、导出可引用段落与填写规范
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
cat /app/work/relation_schema.md     # 关系字段与校验规则
cat /app/work/paragraphs.md          # 两篇论文的段落 ID 与正文

# 第二段：把关系写进 /app/work/fill.json 后复跑
python -B "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output --fill /app/work/fill.json
```

填写规则（脚本逐条校验，不合格的边直接拒收并进 `uncertainty`）：

| 字段 | 要求 |
|-|-|
| `paper_id` / `para_id` | 必须来自材料里的真实段落 ID |
| `quote` | **逐字**出现在该段落；不允许改写、拼接、跨段 |
| `cue` | 谓词在 `quote` 里的原文写法（英文用原词，中文用原词） |
| `subject` / `object` | `surface` 必须出现在 `quote` 里，`type` ∈ Researcher / Material / Method / Task / Metric / Conclusion |
| `pred` | ∈ uses / evaluates_on / measures / compares_with / outperforms / supports / limits / reports |
| `condition` | 若填，必须逐字出现在 `quote` |
| `strength` | direct / indirect / review-relayed；"prior work / according to" 一律判 review-relayed |

## 四判据落点

| 判据 | 落在哪 |
|-|-|
| 抽得准 | 节点带 `paper_id + para_id + quote + surface`，材料外概念无法入图 |
| 连得对 | 谓词走受控词表；方向由 subj/obj 固定；共现不建边；转述降级为 review-relayed |
| 对得齐 | `alignment_log.json` 分 `merge` 与 `negative` 两类，后者写"类型不同/无共同定义"的理由；同缩写不同含义默认不合并 |
| 查得到、回得去 | `queries.md` 三条真实执行查询（含一条 `insufficient_evidence`），每条带子图、证据与不确定 |

## 异常处理

| 情况 | 处置 |
|-|-|
| `quote` 找不到 | 拒收该边，标段落 ID，不改写原文 |
| 端点不在 `quote` 内 | 拒收，提示"实体未在证据片段出现" |
| 跨篇同名不同义 | 记 `negative`，理由写类型差异或定义不同 |
| 两篇条件不同 | 各自保留 `condition`，**不合成一个结论** |
| 无关系可建 | `status=partial`，`queries` 全部 `insufficient_evidence`，不编造边 |
| 段落缺 ID | 记 `no JATS paragraph records found`，要求补材料 |

## 预算

装载、校验、序列化全脚本化；模型只做"读段落 → 提关系候选"一批。单案例 64 次请求 / 900 秒 / 单次 16384 token。

## 依赖与已知限制

- Python 3.10+，只用标准库。
- **不做实体自动识别**：实体与关系由上层 Agent 依据 `paragraphs.md` 提出，本 Skill 负责逐字校验与建图——避免离线 NER 不可靠。
- 跨篇对齐只支持"同类型 + 同一定义句"的强证据合并；弱证据一律 `negative`，宁缺不滥。
- 不推断图中数值，不做 PDF 页码映射。

## 示例

`examples/fixture.json` 与 `templates/fill.json` 为合成双篇示例（**非正式案例结果**）。`selftest/run_selftest.py` 覆盖契约、产物、确定性、包体上限。

## 版本

v1.1 · 2026-11-30 · 固化两篇输入与 JATS 段落 ID 约定，导出 `relation_schema.md` / `paragraphs.md`。
