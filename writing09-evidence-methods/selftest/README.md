# Self-test — what it covers and why

`python selftest/run_selftest.py` builds a synthetic project, runs the whole
pipeline, then breaks four things on purpose. Twenty-four checks; the run prints
`24/24 checks behaved as expected` and exits 0 when everything is as intended.

## The fixture

`make_fixture.py` writes a small vision project: a training config, an evaluation
config, a training log, two Python files, a dataset README, pinned requirements,
a run script, and one binary PDF stub.

Two properties are planted on purpose, because they are the two situations a
methods chapter actually has to survive:

- a **conflict** — `train_split: 0.8` in the config, `train_split=0.9` in the log
- an **absence** — the number of runs that back the reported accuracy is never stated

## Checks

| # | Check | Why it exists |
|---|---|---|
| 1 | fixture built | the test itself must be reproducible |
| 2 | collect: ok (≥5 files) | a materials walk that finds nothing is a silent failure |
| 3 | binary PDF skipped, not faked | unreadable material must be reported, never summarised |
| 4 | extract: ≥8 parameters | a table with three rows is not a methods section |
| 5 | extract: conflict detected | the planted contradiction must not disappear |
| 6 | every parameter carries `path#L` | a value without an address is an assertion without evidence |
| 7 | build ran | render path works with a realistic fill |
| 8 | six element groups covered | the coverage criterion is the scoring criterion |
| 9 | conflict forces `partial` | a conflict must not sit behind `status: success` |
| 10 | chapter table carries addresses | the prose must show where values came from |
| 11 | clean run has zero violations | the validator must not cry wolf on a good package |
| 12 | **fault A** invented `P999` → exit 4 | citations must resolve against the register |
| 13 | **fault B** `0.0009` near a parameter name is caught | a number the table cannot support must not pass |
| 14 | fault B surfaced in `uncertainty` | catching it silently is the same as missing it |
| 15 | **fault C** address pointing at a missing file → violation | a plausible-looking address is not a real one |
| 16 | **fault D** illegal gap kind → violation | `kind` is an enum, not free text |

## Runtime, degradation and input format

| Check | Why it exists |
|---|---|
| auto: one command, no fill, exit 0 | the platform runs one command from `/app/work`; a missing fill must not end in an empty output |
| auto: eight sections and none left blank | degraded rendering still has to produce a readable chapter |
| auto: degraded render declared, not hidden | a chapter written without a semantic layer says so in `uncertainty` |
| contract: unknown names map to real content | `output_contract` field names are not known in advance |
| contract: unmapped field reported, not silently blank | an empty field with a reason beats a guessed value |
| docx: paragraphs read, not skipped | a docx materials file is a legitimate input, not `skipped` |
| chinese config: 学习率 / 批大小 / 随机种子 recognised | config files in Chinese were previously invisible to the extractor |
| values: no operator or bracket residue | `weight_decay = weight_decay)` was exported as a value; this holds the fix |

## What it does not cover

- Real-world config dialects (Hydra composition, argparse groups, `wandb` config dumps). The vocabulary in `extract_params.py` is the extension point.
- Papers whose methods live in a PDF rather than in code. That is the reading skill's territory, not this one.
- Any claim about contest scoring. The platform runs the fixed cases; this test only proves the machinery and its tripwires work.
