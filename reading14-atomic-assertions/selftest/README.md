# Self-test — what it covers and why

`python selftest/run_selftest.py` walks the whole pipeline on the synthetic paper,
breaks the export four ways, breaks one input on purpose, then runs the one-command
entry point with no semantic layer at all. Thirty-one checks; the run prints
`31/31 checks behaved as expected` and exits 0 when everything holds.

## Checks on the happy path

| Check | Why it exists |
|---|---|
| fixture built | the test itself must be reproducible |
| sentences: ok, ≥15 | an extractor that yields three sentences cannot support an export |
| sections: ≥5 | section labels are part of the structure the reader navigates |
| three pages kept | page numbers are an address; losing them loses the trail |
| section pages are right | Method on p.1, Results on p.2 — page drift is a silent address error |
| candidates ≥15 | the split pass must actually produce judgeable units |
| split_sentences ≥4 | at least some sentences must genuinely separate into two claims |
| no dangling conjunction | no candidate ends in `and`, `but`, `whereas`, `while`, or a comma |
| no verbless fragment | no candidate starts lowercase without a subject |
| everything bound, 0 failures | candidates without evidence are not records |
| direct evidence ≥8 | numeric claims must be anchored directly, not inferred |
| every quote occurs on its page | verbatim evidence is the whole point |
| export: ≥15 records | the assembled deliverable has substance |
| JSON-LD mirrors records | a manifest whose node count disagrees cannot be consumed downstream |
| contract fields flattened to top level | the contract must be readable without knowing the nested object |
| clean export: 0 violations | the validator must not cry wolf on a good package |

## Injected faults

| Fault | Expected violation |
|---|---|
| assertion rewritten into a claim the paper never makes | `assertion_not_in_source` |
| relation `somewhat_relates_to` with no flag | `relation_not_controlled` |
| one character changed in a quote (`71.8` → `71.9`) | `quote_not_on_page` |
| the same record exported twice | `duplicate_assertion` |
| stub PDF with no text layer | extractor exits non-zero with `unable` |

The quote fault is deliberately tiny. A one-character change is exactly the size of error that survives eyeballing, and it must fail the gate.

## Runtime, degradation and input format

| Check | Why it exists |
|---|---|
| run_case: one command writes an export | the platform runs one command from `/app/work`, not four from the skill dir |
| run_case: picks the readable paper, not the scan | a scanned stub in the input dir must not become the case's paper |
| degraded records flagged `needs_review` | an export with no model pass is still usable, but a reader must know it |
| degraded run reports `partial` with `degraded_annotation` | the status has to say why it is partial |
| textnorm: line-break hyphen is not a mismatch | PDF text layers break words; that is not tampering |
| textnorm: curly quotes are not a mismatch | typographic quotes are not a different quote |
| textnorm: one changed digit is still a mismatch | normalisation must not become toleration |
| docx input: read as paragraphs | a docx paper is a legitimate input, not `unsupported input type` |
| contract: unseen names mapped by meaning or reported empty | a guessed field value is worse than an empty field with a reason |
| examples: out-of-vocabulary relations carry a flag | the shipped example must obey the shipped validator |

## What it does not cover

- Real journals, real two-column layouts, figure-only evidence. Those become `bind_failure` or `column_order_suspect` at runtime; this test proves the reporting path, not the layout handling.
- Claims that span two sentences. The binder keeps a claim inside one source sentence by design.
- Heuristic annotation quality: the cue-verb mapping is measured by spot checks in `examples/worked_example.md`, not asserted here, because a fixed threshold would hide regressions in readability.
- Anything about contest scoring. The platform runs the fixed cases; this proves the machinery and its tripwires work.
