# 玻尔产品周赛 · 北化分站赛第一期 参赛作品

本仓库收录「玻尔产品周赛·北化分站赛第一期」（2026-11-23 至 2026-11-29）的参赛 Skill 作品。每个目录是一份可独立加载的 Agent Skill，包含入口说明、字段规范、示例与校验脚本。

| 目录 | 对应赛题 | 作品定位 |
|-|-|-|
| [`reading10-evidence-anchored-notes/`](reading10-evidence-anchored-notes/) | 阅读10｜文献总结与结构化笔记 | **最终提交版。** 版面分块抽取 + 章节对齐 + 锚点白名单校验 + 证据表，附一键自测（8 项，含故意注入的伪造锚点与伪造引文） |
| [`writing09-evidence-methods/`](writing09-evidence-methods/) | 写作09｜方法与实验章节写作 | **最终提交版。** 从配置、日志、代码抽取带 `path#line` 地址的参数表，渲染八节章节，正文数值与参数表双向对齐，冲突只上报不静默择一；附一键自测（16 项，含 4 类注入故障） |
| [`reading14-atomic-assertions/`](reading14-atomic-assertions/) | 阅读14｜Nanopublication | **最终提交版。** 论文→带页码的句子→原子断言候选→最小逐字证据→`assertions.json` + JSON-LD；断言改写、引文篡改、关系越界、重复记录四类故障均被拦下；附一键自测（20 项） |
| [`reading10-structured-notes/`](reading10-structured-notes/) | 阅读10｜文献总结与结构化笔记 | 早期提示驱动版，保留作为对照 |
| [`writing09-method-experiment/`](writing09-method-experiment/) | 写作09｜方法与实验章节写作 | 早期提示驱动版，保留作为对照 |
| [`reading14-nanopublication/`](reading14-nanopublication/) | 阅读14｜Nanopublication | 早期提示驱动版，保留作为对照 |
| [`reading01-document-parsing/`](reading01-document-parsing/) | 阅读01｜文献文档解析 | 版面块模型（page→block→span）+ 双栏阅读顺序 + 章节树 + 表格单元格；合并单元格与无文字层如实标缺口 |
| [`reading03-literature-translation/`](reading03-literature-translation/) | 阅读03｜文献翻译 | 切段打令牌 → 逐段译 → 回填自检；hard 术语全篇锁定，令牌丢失或数字被改即拒收该段 |
| [`reading15-literature-graph/`](reading15-literature-graph/) | 阅读15｜文献知识图谱构建 | 两篇论文、JATS 段落 ID、逐字证据建边；跨篇对齐分 `merge` / `negative` 两类并写理由 |
| [`writing02-academic-polish/`](writing02-academic-polish/) | 写作02｜学术语言润色 | 句子级最小编辑 + 逐条 diff；事实指纹与 hedge 强度守卫，改动即整篇回退 |
| [`writing04-citation-management/`](writing04-citation-management/) | 写作04｜参考文献与引用管理 | 正文与文献库双向对账、首次出现重排编号、可解释去重（含"不合并"）、GB/T 7714 与 APA 7 |
| [`writing08-introduction/`](writing08-introduction/) | 写作08｜引言与相关工作写作 | 证据矩阵 → 维度分组 → 缺口推导 → 贡献对齐；引文逐字校验，无出处即拒收 |
| [`writing13-latex-build/`](writing13-latex-build/) | 写作13｜LaTeX 写作与编译 | 多轮编译收敛 + file:line 根因 + 可逆修复（标签归一、补 `\end{document}`）+ 真实 `diff.patch` |

## 使用方式

每个目录都是完整的 Skill 单元，把目录整体放到 Agent 的 skills 路径下即可被识别（入口为各自目录内的 `SKILL.md`，含 `name` / `description` YAML frontmatter）。

```bash
# 以阅读14 加强版为例
cp -r reading14-atomic-assertions/ ~/.claude/skills/
```

三份加强版各自带一条命令的端到端自测，脚本只依赖 Python 标准库（PDF 抽取器 `pymupdf` / `pdfplumber` / `pypdf` / `pdftotext` 可选，全部缺失时如实报告 `no_pdf_extractor`）：

```bash
# 阅读10：8/8
python reading10-evidence-anchored-notes/selftest/run_selftest.py

# 写作09：24/24
python writing09-evidence-methods/selftest/run_selftest.py

# 阅读14：31/31
python reading14-atomic-assertions/selftest/run_selftest.py
```

每份 Skill 还有一个单命令运行时入口，装在平台里也能从任意目录调用：

```bash
SKILL_DIR=./writing09-evidence-methods
python "$SKILL_DIR/scripts/run_case.py" --input <case_dir> --work work --out out
# {"case_id":"...","status":"partial","contract_fields":5,"failed_step":null,"validation":"ok"}
```

`run_case.py` 在任何一步失败时仍会写出 `result.json`（`status: partial` 或 `unable`）并以 0 退出——先把诚实的部分结果落盘，再谈改进。没有语义层时它会自动渲染：写作09 八节全写满、缺项变成待确认问题，阅读14 按动词启发式标注、每条记录带 `needs_review`。空的交付物永远不会被写出来。


自测不只会跑通主干，还会故意注入故障并确认校验真的报错：阅读10 注入虚构锚点与伪造引文；写作09 注入不存在的参数引用、无来源数字、指向空文件的地址、非法 gap 类型；阅读14 注入改写后的断言、越界关系、改动一个字符的引文、重复记录。自测产物写在系统临时目录，不会进入 Skill 资源包。

## 三份加强版的共同设计

同一套取舍贯穿三份作品，这也是它们与提示驱动版的区别：

- **确定性优先。** 结构、页码、地址、证据表由脚本产出；模型只写短语义字段，且必须引用已存在的 id（`anchor_id` / `param_id` / `cid`），引用不存在的 id 一律 exit 4 当场拒绝。
- **没有模型也能交付。** 语义层缺省时自动渲染：写作09 八节全部写满、自动书写的行标 `[auto]`；阅读14 按动词启发式标注、每条带 `needs_review`。状态如实标 `partial`，绝不留空白产物。
- **脚本路径不靠运气。** 所有命令锚定在 `$SKILL_DIR`，单命令入口 `run_case.py` 从 `__file__` 定位自己，装在 `/skills/weekly-skill`、在 `/app/work` 下运行都能找到脚本。
- **冲突与缺口只上报，不消解。** 参数表里 `status: conflict` 同时留两个来源，章节里变成给作者的问题；断言导出里未标注的候选留在 `gaps.json`，不会悄悄消失。
- **`not_reported` 是一等答案。** 缺项写成缺项，不是从典型默认值补一个数字。
- **失败必须说出来。** 扫描版无文本层、二进制材料、指向空文件的地址、越界关系词，全部落进 `uncertainty` 或 `sources.skipped`，不会伪装成已读。

## 边界与已知限制

- 分析对象限于材料里真实写下的内容：不做版面复原，不替作者补实验条件，不从图注反推图中数值。
- 写作09 的参数词表覆盖 31 个常见训练/评测参数名，带中英双语别名（`学习率` / `批大小` / `随机种子` …），吃 YAML、JSON、CLI、日志四种写法与中文全角冒号；遇到 Hydra composition、argparse 分组这类方言仍需扩展 `scripts/extract_params.py::SCHEMA`。
- 材料形态覆盖文本、PDF、DOCX、XLSX/CSV、HTML 与 notebook；PDF 按页给出 `#pN` 地址。扫描件无文本层记 `skipped`（`no_text_layer`），不会用 OCR 猜出文字。
- 阅读14 的断言切分在同一句内完成，跨句合并的断言会被保留为整句而非硬拆，宁可宽一点也不要不可判断的碎片。
- 示例与自测中的论文、实验与数据全部为合成示例，用于说明接口与输出格式，**不是正式案例结果**，也不对应任何真实研究。

## 剩余七题的两段式设计（2026-11-30）

需要语义判断的环节（翻译、提关系、润色、写引言）都拆成两段：脚本先切分、校验并导出 `next_steps.md` 与 `fill_template.json`，模型只填语义字段，脚本再复跑并逐条验收。这样离线环境也有确定产物，也不会把示例答案当成正式结果（示例文件统一命名为 `fill.example.json`）。

- `run_case.py` 只依赖 Python 标准库；阅读01 额外需要 PyMuPDF，缺失时退到 pypdf。
- 写作13 需要 TeX 引擎；没有时用平台 `latex-compiler` 编译后跑 `scripts/attach_preview.py` 接上 PDF，并标注"由平台编译器产出"。
- 阅读15 遵守两篇论文的输入修订：位置用 JATS 段落 ID，第一篇的 DOI/作者不得套到第二篇。

## 许可

内容以 MIT 许可发布，可自由复用与改写；示例数据不涉及任何受版权保护的原文。
