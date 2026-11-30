---
name: methods-experiment-chapter
description: Turn a research project's code, configuration files, training logs and dataset notes into a reproducible Methods and Experiments chapter, where every numeric value carries a `path#line` source, every parameter is aligned between table and prose, and missing or conflicting material is handed back to the author as explicit questions instead of being filled in. Use when writing, rewriting or auditing a methods section from raw experimental material.
metadata:
  short-description: Evidence-addressed methods chapters from code, configs and logs
---

# Methods and Experiments Chapter

> **中文速览**：把散落的配置文件、训练日志、代码、数据说明整理成一份可复做的方法与实验章节。参数表里每个值都带 `路径#行/页` 地址，正文里出现的数字必须能在参数表里找到；材料自己矛盾时同时保留两个值并交给作者确认，绝不挑一个更像对的填上。一条命令即可产出八节成稿：`python "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output`。未提供语义层时自动渲染，八节不留空、缺项一律写成待确认问题，状态标 `partial`。扫描件无文本层只报"读不出"，不猜内容。

A methods chapter is not prose about an experiment; it is a claim that someone else can repeat the experiment. That claim fails for a small number of very specific reasons — a learning rate with no source, a batch size that disagrees between the config and the log, a split ratio nobody wrote down, a "baseline" that was never described — and this skill is organised around blocking those reasons rather than around writing smoothly.

Extract first. Draft second. Invent nothing.

## Contract of this skill

- **Input**: a case directory with `case.json` and `task.md`, plus the project material — configuration files (`*.yaml`, `*.json`, `*.toml`, `*.ini`), training and evaluation logs, source code, dataset documentation, environment files and the commands actually used. Material is read by extension, so a PDF, a DOCX, an XLSX or a notebook in that directory is extracted with its own parser instead of being skipped; a format that cannot be read is named in `sources.skipped` with a reason.
- **Outputs** (write to the output dir, default `/app/output`): `methods.md`, `parameters.csv`, `evidence.csv`, `gaps.json`, `result.json` carrying every field of `case.json → output_contract` plus `case_id`, `status`, `sources`, `uncertainty`, `change_log`. Contract fields are also flattened onto `result.json` itself, because a field the contract names must be reachable at the top level, not only inside a sub-object.
- **Division of labour**: scripts supply addresses, the parameter register, the evidence table and the gate. **You write the chapter.** An auto-rendered chapter is a fallback for when there is no time to write, not the product — it is formatted correctly and reads like a form.

## How to work (primary path)

1. Read `case.json → output_contract` first and write down the field names you must fill. They decide the shape of `result.json`, not the prose.
2. Read the material yourself before running anything. A log line tells you a stage; a config tells you a value; a code default tells you nothing about what was actually run. Notice the formats present — PDF, DOCX, XLSX and notebooks included.
3. Build the parameter register. `extract_params.py` can draft it, but you are responsible for what ends in it: every row needs a value, a unit, a target and an address (`path#L12`, `path#p3`, `Sheet1!B4`). Where two sources disagree, keep both and mark `conflict`.
4. **Write the eight sections.** Steps as input → operation → output → decision condition, never four operations compressed into one sentence. Setup split by train / eval / test, with hardware, software versions, seed and run count. Parameters referenced to the register by id. Datasets with name, version, scale, preprocessing and split, and what each subset is for. Controls with baseline version, budget parity and statistic. Reproducibility as a checklist a stranger can execute. Limitations naming a failure scenario and a scope. Open items as questions for the author.
5. Run the gate. `validate_submission.py --strict` reports a number in the prose that the register cannot support, a dangling address, an empty section, an invented limit. Fix until it is clean — a violation is not a warning to ship.
6. Write `result.json`: every contract field, `case_id`, `status`, `sources`, `uncertainty`, `change_log`.

The chapter that scores is the one you actually wrote from the material. Skipping step 2 and calling `run_case.py` produces something structurally complete and semantically thin — a form, not a chapter. Only take that route when the budget is short or the material is plain text you have already read.

## Fallback: one-command draft

When you need a deliverable on disk before you have written anything, or when the material is plain-text and you have no time left:

```bash
python "$SKILL_DIR/scripts/run_case.py" --input /input --work /app/work --out /app/output
# SKILL_DIR=/skills/weekly-skill when the skill is installed by the platform
```

It writes `result.json` even when a step fails, with `status: partial` or `unable` and the failing step named in `status_reasons`; it returns 0 whenever a result file exists, so a broken case never looks like a missing deliverable.

`build_methods.py` is a renderer: it fills eight sections from material facts, marks every auto-written line `[auto]`, keeps `status: partial` and moves each unresolved element into section 8 as a question. That is the fallback shape. If you wrote the chapter yourself, skip the renderer and run only the gate — `validate_submission.py` reads the `methods.md` you produced.

## Manual stages (optional)

Only when a pass needs inspecting. The primary path above does not require these.

```bash
SKILL_DIR=${SKILL_DIR:-/skills/weekly-skill}

# 1. snapshot the material into addressable blocks (format-aware)
python "$SKILL_DIR/scripts/collect_materials.py" --materials /input --out work/blocks.json

# 2. pull every parameter out with its address; conflicts are reported, not resolved
python "$SKILL_DIR/scripts/extract_params.py" --blocks work/blocks.json --out work/params.json

# 3. optional: let the renderer draft the eight sections instead of writing them yourself
python "$SKILL_DIR/scripts/build_methods.py" --blocks work/blocks.json --params work/params.json \
    --out /app/output --case-json /input/case.json [--fill /app/output/semantic_fill.json]

# 4. gate: a violation is something to fix, not something to ship
python "$SKILL_DIR/scripts/validate_submission.py" --dir /app/output --strict --skill-root "$SKILL_DIR"
```

`--fill` is optional in either case. Without it, `build_methods.py` renders all eight sections from material facts, marks each auto line `[auto]`, keeps `status: partial`, records `degraded_render` in `uncertainty`, and turns every unresolved element into a question in section 8. An empty section is worse than an auto-written one: a reader cannot tell "the materials are silent" from "the author forgot".

If you write `methods.md` yourself, `semantic_fill.json` is not needed. Keep the eight `## ` headings from `schema/result_schema.json` and run `build_methods.py --keep-chapter`: the file is left untouched, `coverage_from_text` measures whether each required element group actually has content, the parameter and evidence tables are derived from the materials, and `result.json` is written against the contract. `uncertainty` records `caller_written_chapter` so a reader knows the prose was not machine-assembled.

The model writes `semantic_fill.json` between steps 2 and 3:

```json
{
  "steps":      [{"name","input","operation","output","decision","param_refs":["P008"],"evidence":["logs/train.log#L1-L9"]}],
  "settings":   [{"aspect","text","source","param_refs":[]}],
  "datasets":   [{"name","version","scale","preprocess","split","uses","param_refs":[],"evidence":[]}],
  "controls":   [{"baseline","baseline_version","budget_parity","metric","statistics","evidence":[]}],
  "repro":      [{"item","value","evidence"}],
  "limitations":[{"claim","failure_scenario","scope","evidence":[]}],
  "gaps":       [{"kind":"missing|conflict|needs_confirmation","item","question","evidence"}],
  "result":     {"<output_contract field>": "value"}
}
```

A `param_refs` id that does not exist is rejected with exit 4; so is an `evidence` reference that is neither a block id, a file path, nor the literal `derived`.

## What the output contains

- `methods.md` — eight numbered sections: steps, setup, parameters, datasets, controls, reproducibility, limitations, open items. Each step states input, operation, output and decision condition; step and dataset lines end with `[P0xx path#Lstart-Lend]`.
- `parameters.csv` — `param_id, name, value, unit, target, source, status`. `status` is `confirmed` (found under a known name), `candidate` (numeric-looking key outside the vocabulary) or `conflict` (same name, same stage, different values). `scope` separates training from evaluation, because `batch_size 64` for training and `batch_size 32` for evaluation is not a contradiction.
- `evidence.csv` — every material block with `block_id, path, line_start, line_end, kind, chars, cited_in_chapter`. Rows marked `cited_in_chapter = no` say which material went unused, which is itself reviewable information.
- `gaps.json` — the questions, plus `conflicts_from_materials` and `schema_names_absent` (`num_runs`, code version, GPU model and the like were simply never recorded).
- `result.json` — the delivery contract, with `status` downgraded to `partial` whenever a required element group is empty, a conflict exists, or an unsupported number slipped into the prose.

## Failure handling (explicit, never silent)

| Situation | Action |
|---|---|
| No configuration file at all | still emit the chapter, leave the parameter table empty, and say in `gaps.json` that settings are unverifiable; never transcribe typical defaults |
| No semantic layer supplied | auto-render all eight sections from material facts, mark them `[auto]`, `status: partial`, `degraded_render` in `uncertainty` |
| Scripts are not in the working directory | every command uses `$SKILL_DIR`; `run_case.py` locates itself from `__file__` |
| `output_contract` fields not recognised | map by meaning (chapter / table / evidence / gaps), fill scalars such as `status` and `case_id` directly, and report the rest as `contract_field_unmapped` instead of leaving a silent null |
| a PDF, DOCX, XLSX or notebook among the material | extracted with a real parser (page address `#p3`, row address `Sheet1!r4`, cell address `#c12`); an unreadable one is listed in `sources.skipped` with `no_text_layer` or `no_pdf_extractor` |
| Config and log disagree | keep both values, mark the parameter `conflict`, mark the chapter `partial`, ask the author which one produced the reported number |
| Value only in code as a variable (`lr=lr`) | skipped by design; the effective value must come from config or log, otherwise it is a gap |
| Binary or unreadable material (`attention.pdf`, `.ckpt`) | listed in `sources.skipped`, not pretended to be read |
| Materials exceed the block budget | `stats.truncated = true` and `status: partial`; state which files were covered |
| Multi-stage project (train / eval / inference) | parameters are kept per stage; a cross-stage comparison is written only when both stages are documented |
| A number the table cannot support | flagged as `unsupported_number` in `uncertainty`, never silently rewritten |

## Rules

1. A value in the chapter that is not in `parameters.csv` is a defect. The checker scans prose for numbers adjacent to parameter names and reports the ones the register cannot support.
2. A conflict is never resolved by choosing the more plausible value. It goes to section 8 as a question with both sources.
3. `not reported` is a legitimate value in a table cell; an invented number is not.
4. Limitations must name a failure scenario and a scope: "may not generalise" is rejected, "a second seed can move accuracy by more than one point" is accepted.
5. A comparison may only be described if the materials describe a baseline. No baseline in the materials means section 5 says so.
6. Resources stay inside the platform limits: ≤50 UTF-8 text files, ≤500 KB each, ≤2 MB total, no symlinks.

## Files

- `scripts/run_case.py` — one-command runtime: case in, contract-shaped output out, partial on failure.
- `scripts/doc_extract.py` — PDF (pymupdf → pdfplumber → pypdf → pdftotext), DOCX, XLSX, HTML and notebook extraction; a PDF is never decoded as bytes and filtered for printable characters.
- `scripts/collect_materials.py` — material → addressable evidence blocks (`#L`, `#p`, `#c`, `Sheet!r`); unreadable and binary files are skipped with a reason.
- `scripts/extract_params.py` — parameter vocabulary (≈31 names, English and Chinese aliases), four syntaxes (YAML/JSON/CLI/log), Chinese `：` and `=`, conflict detection per stage.
- `scripts/build_methods.py` — eight-section render, auto-render without a semantic layer, contract mapping, parameter/evidence CSV export, prose-vs-register check, `result.json`.
- `scripts/validate_submission.py` — contract fields, section coverage, addresses of any form, illegal gap kinds, resource limits.
- `schema/param_schema.json` — parameter vocabulary and field dictionary; `schema/result_schema.json` — `result.json` contract.
- `references/checklist.md` — the six element groups as a checklist, plus the author question bank.
- `templates/gaps.json` — empty gap file to fill in when starting from scratch.
- `examples/worked_example.md` — one worked example on a synthetic project, explicitly labelled example.
- `selftest/run_selftest.py` — one command, 24 checks, four injected faults; `selftest/README.md` — what it covers.

Requires Python 3.9+ and the standard library only; a PDF extractor is optional and its absence is reported, not guessed. No network, no model calls, deterministic output for the same materials.

## Changelog

- **r3 (2026-11-30)** — Added `run_case.py` and `doc_extract.py`; PDF/DOCX/XLSX/HTML/notebook material is now read instead of skipped; `--fill` became optional with an auto-render that never leaves a blank section; `output_contract` is mapped by meaning and flattened onto `result.json`; Chinese parameter aliases and Chinese `：` syntax added; `weight_decay)` and `learning_rate`→`earning_rate` value/parse defects fixed; parameter addresses may be `#pN` / `Sheet!rN` / `#cN`. Self-test 16 → 24 checks.
- **r2 (2026-11-26)** — First deterministic pipeline: blocks with line addresses, parameter register with conflict detection, eight-section render, contract validator, 16-check self-test.
- **r1 (2026-11-25)** — Prompt-driven checklist version.
