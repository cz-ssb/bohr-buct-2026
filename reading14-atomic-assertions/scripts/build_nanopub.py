#!/usr/bin/env python3
"""Assemble nanopublication records from bound evidence plus a semantic layer.

The model fills `semantic_fill.json` with subject, relation, object, qualifiers,
confidence and rationale per candidate. It never supplies the evidence, the page
or the assertion text — those come from the deterministic passes, so the record
cannot claim support it does not have.

Usage:
  python scripts/build_nanopub.py --sentences work/sentences.json \
      --bound work/bound.json --out app/output --case-json case.json \
      --fill app/output/semantic_fill.json
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

CONTEXT = {
    "@context": {
        "np": "http://www.nanopub.org/nschema#",
        "prov": "http://www.w3.org/ns/prov#",
        "sio": "http://semanticscience.org/resource/",
        "dcterms": "http://purl.org/dc/terms/",
        "assertion": "np:hasAssertion",
        "provenance": "np:hasProvenance",
        "publicationinfo": "np:hasPublicationInfo",
        "subject": "sio:SIO_000233",
        "relation": "sio:SIO_000253",
        "object": "sio:SIO_000192",
        "quote": "sio:SIO_000300",
        "page": "dcterms:bibliographicCitation",
    }
}


def as_list(value) -> list:
    if not value:
        return []
    return [value] if isinstance(value, str) else list(value)


def contract_fields(case: dict) -> list[str]:
    oc = case.get("output_contract")
    if isinstance(oc, dict):
        return list(oc.keys())
    if isinstance(oc, list):
        out = []
        for item in oc:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                name = item.get("field") or item.get("name") or item.get("key")
                if name:
                    out.append(name)
        return out
    return []


def load_relations(path: Path) -> dict:
    if not path.exists():
        return {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc.get("relations", doc) if isinstance(doc, dict) else {}


# Ordered by specificity: `outperforms` must win over the generic `increases`
# when a sentence says one system beats another.
VERB_CUES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("outperform", "better than", "superior to", "beats", "wins over"), "outperforms"),
    (("underperform", "worse than"), "underperforms"),
    (("correlat", "associated with"), "correlates_with"),
    (("caus", "lead to", "leads to", "result in", "results in"), "causes"),
    (("reduc", "lower", "decreas", "drop", "decline"), "decreases"),
    (("increas", "improv", "raise", "gain", "boost"), "increases"),
    (("requir", "need", "depend"), "requires"),
    (("enabl", "allow", "permit"), "enables"),
    (("measur", "quantif", "report"), "measures"),
    (("achiev", "reach", "obtain", "attain"), "achieves"),
    (("contradict", "refute", "disput"), "contradicts"),
    (("support", "confirm", "corroborat"), "supports"),
    (("limit", "restrict", "only if", "fails when"), "limits"),
    (("replac", "substitut"), "replaces"),
    (("extend", "build on", "builds on"), "extends"),
    (("deriv", "stems from"), "derives_from"),
    (("use", "employ", "based on", "adopt"), "uses"),
)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def _phrase(words: list[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(words)).strip(" ,.;:()[]")


def heuristic_annotation(claim: dict, relations: dict) -> dict:
    """An annotation good enough to review, not a placeholder.

    Without a model pass there is no semantic layer, but an empty export is not a
    deliverable. The relation comes from a cue verb mapped onto the shipped
    vocabulary, the subject from the words before that cue, the object from the
    numeric span it must support. Everything is flagged `needs_review` so a reader
    knows a human has not signed it.
    """
    text = claim["assertion_text"]
    low = text.lower()
    rel, pos, pos_end = "uses", None, None
    for cues, name in VERB_CUES:
        for cue in cues:
            i = low.find(cue)
            if i > 0 and (pos is None or i < pos):
                end = i + len(cue)
                # a cue is a stem, so run to the end of the word it matched:
                # `measur` inside `re-measured`, `reduc` inside `reduces`
                while end < len(text) and text[end].isalpha():
                    end += 1
                rel, pos, pos_end = name, i, end
    head = text[:pos] if pos else text
    subj = _phrase(head.split()[:6]) or "not_reported"
    # a number is only a quantity when it does not sit inside a word: `CIFAR-10`
    # and `3e-4` would otherwise yield `10` and `3` as the measured value
    nums = []
    for mm in re.finditer(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?%?", text):
        prev = text[mm.start() - 1] if mm.start() else " "
        if prev.isalnum() or prev in "-_":
            continue
        nums.append(mm.group(0))
    if nums:
        # the object is the measured quantity and what it measures, in words — a
        # character slice would cut mid-word and produce `es inference cost`
        n = nums[0]
        m = re.search(re.escape(n), text)
        after = text[m.end():].split() if m else []
        if after and after[0].lower().strip(",.;:") in {"and", "or", "but", "with", "while"}:
            after = []
        obj = _phrase([n] + after[:3])
    elif pos is not None:
        # start after the cue verb, and stop at a subordinate clause so the object
        # does not absorb the rest of the sentence
        tail = text[pos_end:]
        tail = re.split(r"(?i)\b(?:while|whereas|but|although|though|which|that|because|"
                        r"when|if|unless|compared)\b", tail, maxsplit=1)[0]
        obj = _phrase(tail.split()[:7])
        obj = re.sub(r"\b(?:in|on|of|for|to|with|by|at|from|than|the|a|an)\s*$", "", obj).strip(" ,.;:")
    else:
        obj = _phrase(text.split()[-5:])
    if not obj or _norm(obj) == _norm(subj):
        obj = "not_reported"
    return {
        "cid": claim["cid"],
        "subject": subj,
        "relation": rel,
        "object": obj,
        "direction": "subject_to_object",
        "qualifiers": {},
        "confidence": 0.6,
        "confidence_rationale": "heuristic mapping from a cue verb and the numeric span; "
                                "no model annotation, so the mapping is flagged for review",
        "quality_flags": ["needs_review", "relation_heuristic"],
        "heuristic": True,
    }


CONTRACT_GROUPS = {
    "assertions": ("assert", "claim", "assertion", "断言"),
    "evidence": ("evidence", "source", "quote", "证据", "来源"),
    "gaps": ("gap", "question", "uncertain", "unmapp", "待确认", "缺口"),
    "jsonld": ("jsonld", "rdf", "nanopub", "manifest"),
}


def map_contract(contract: list[str], records: list[dict], ev_rows: list[dict],
                 gaps: list[dict], jsonld: dict, scalars: dict | None = None
                 ) -> tuple[dict, list[dict]]:
    scalars = scalars or {}
    filled, unmapped = {}, []
    for field in contract:
        low = str(field).lower()
        if low in scalars:
            filled[field] = scalars[low]
            continue
        for group, keys in CONTRACT_GROUPS.items():
            if any(k in low for k in keys):
                filled[field] = {"assertions": records, "evidence": ev_rows,
                                 "gaps": gaps, "jsonld": jsonld}[group]
                break
        else:
            filled[field] = ""
            unmapped.append({"kind": "contract_field_unmapped", "field": str(field),
                             "detail": "no semantic match; left empty rather than guessed"})
    return filled, unmapped


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sentences", required=True)
    ap.add_argument("--bound", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--case-json")
    ap.add_argument("--fill")
    ap.add_argument("--case-id")
    ap.add_argument("--relations", default="references/relations.json")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    sdoc = json.loads(Path(args.sentences).read_text(encoding="utf-8"))
    bdoc = json.loads(Path(args.bound).read_text(encoding="utf-8"))
    claims = bdoc.get("claims", [])
    if not claims:
        print(json.dumps({"status": "unable", "reason": "no_bound_claims"}, ensure_ascii=False), file=sys.stderr)
        return 2

    case = {}
    if args.case_json and Path(args.case_json).exists():
        case = json.loads(Path(args.case_json).read_text(encoding="utf-8"))
    case_id = args.case_id or case.get("case_id") or case.get("id") or "case"
    contract = contract_fields(case)

    relations = load_relations(Path(args.relations))
    fill = {}
    if args.fill and Path(args.fill).exists():
        fill = json.loads(Path(args.fill).read_text(encoding="utf-8"))

    # the model may only annotate candidates that exist
    claimed = {a.get("cid") for a in as_list(fill.get("assertions"))}
    known = {c["cid"] for c in claims}
    unknown = sorted(cid for cid in claimed if cid and cid not in known)
    if unknown:
        print(json.dumps({"status": "rejected", "errors": [
            {"type": "unknown_cid", "cid": cid} for cid in unknown]}, ensure_ascii=False, indent=2),
              file=sys.stderr)
        return 4

    annotations = {a["cid"]: a for a in as_list(fill.get("assertions")) if a.get("cid")}
    source = fill.get("source") or {}
    # No semantic layer means no annotations at all: annotate heuristically rather
    # than emit an export with zero records, which is not a deliverable.
    degraded = not annotations
    heuristic_cids: list[str] = []

    records: list[dict] = []
    recorded_claims: list[dict] = []
    flags_summary: list[dict] = []
    skipped = [c for c in claims if not annotations.get(c["cid"]) and not degraded]

    for c in claims:
        ann = annotations.get(c["cid"])
        if not ann and degraded:
            ann = heuristic_annotation(c, relations)
            heuristic_cids.append(c["cid"])
        if not ann:
            continue
        rel = (ann.get("relation") or "").strip()
        unmapped = bool(relations) and rel not in relations
        flags = sorted(set(as_list(ann.get("quality_flags")) +
                           (["relation_unmapped"] if unmapped else []) +
                           as_list(c.get("atomicity_flags"))))
        if flags:
            flags_summary.append({"cid": c["cid"], "flags": flags})
        records.append({
            "id": f"np-{case_id}-{len(records) + 1:03d}",
            "assertion": c["assertion_text"],
            "subject": ann.get("subject", ""),
            "relation": rel,
            "object": ann.get("object", ""),
            "direction": ann.get("direction", ""),
            "qualifiers": ann.get("qualifiers", {}) or {},
            "evidence": c["evidence"],
            "grounding": c.get("grounding", {}),
            "source": {
                "title": source.get("title", "not_reported"),
                "authors": source.get("authors", []),
                "year": source.get("year", "not_reported"),
                "venue": source.get("venue", "not_reported"),
                "doi": source.get("doi", "not_reported"),
                "version": source.get("version", "not_reported"),
                "identifier": source.get("identifier", source.get("doi", "not_reported")),
            },
            "confidence": ann.get("confidence"),
            "confidence_rationale": ann.get("confidence_rationale", ""),
            "quality_flags": flags,
            "section": c.get("section", ""),
        })
        recorded_claims.append(c)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    payload = {
        "case_id": case_id,
        "paper": bdoc.get("paper", {}),
        "assertion_count": len(records),
        "assertions": records,
        "sections": bdoc.get("sections", []),
        "generated_by": "scripts/build_nanopub.py",
    }
    (out / "assertions.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    node = lambda r: {
        "@id": f"{r['id']}-assertion",
        "@type": "np:Assertion",
        "subject": {"@value": r["subject"]},
        "relation": {"@id": relations.get(r["relation"], {}).get("uri", r["relation"]),
                     "@value": r["relation"]} if r["relation"] else {"@value": ""},
        "object": {"@value": r["object"]},
        "assertionText": {"@value": r["assertion"]},
        "prov:wasDerivedFrom": {
            "@type": "np:Evidence",
            "quote": {"@value": r["evidence"]["quote"]},
            "page": {"@value": r["evidence"]["page"]},
            "section": {"@value": r["section"]},
            "evidenceType": {"@value": r["evidence"]["type"]},
        },
    }
    manifest = {
        "@context": CONTEXT["@context"],
        "@id": f"np-{case_id}-manifest",
        "@type": "np:Nanopublication",
        "assertion": [node(r) for r in records],
        "publicationinfo": {
            "case_id": case_id,
            "assertion_count": len(records),
            "source": source,
        },
    }
    (out / "assertions.jsonld").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    with (out / "evidence.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "cid", "section", "page", "para", "sid", "evidence_type", "quote"])
        for r, c in zip(records, recorded_claims):
            w.writerow([r["id"], c["cid"], r["section"], r["evidence"]["page"], r["evidence"]["para"],
                        r["evidence"]["sid"], r["evidence"]["type"], r["evidence"]["quote"]])

    gaps = {
        "unannotated_claims": [{"cid": c["cid"], "text": c["assertion_text"][:120]} for c in skipped],
        "bind_failures": bdoc.get("failures", []),
        "source_metadata_missing": [k for k in ("title", "authors", "year", "doi", "identifier")
                                    if source.get(k) in (None, "", "not_reported")],
        "note": "an unannotated claim stays in the paper, not in the export; saying so is better than dropping it silently",
    }
    (out / "gaps.json").write_text(json.dumps(gaps, ensure_ascii=False, indent=2), encoding="utf-8")

    reasons: list[str] = []
    status = "success"
    if skipped:
        status = "partial"
        reasons.append(f"unannotated_claims: {len(skipped)}")
    if bdoc.get("failures"):
        status = "partial"
        reasons.append(f"bind_failures: {len(bdoc['failures'])}")
    if gaps["source_metadata_missing"]:
        if status == "success":
            status = "partial"
        reasons.append("source_metadata_missing: " + ",".join(gaps["source_metadata_missing"]))
    if not records:
        status = "unable"
        reasons.append("no_annotated_claims")
    if degraded:
        status = "partial" if records else status
        reasons.append(f"degraded_annotation: no semantic layer; {len(heuristic_cids)} records "
                       f"were annotated by cue-verb heuristics and flagged needs_review")

    mapped, unmapped = map_contract(
        contract, records,
        [{"record_id": r["id"], "quote": r["evidence"]["quote"], "page": r["evidence"]["page"]}
         for r in records],
        gaps, manifest,
        scalars={"status": status, "case_id": case_id, "assertion_count": len(records)})

    result = dict(mapped)
    result.update({
        "case_id": case_id,
        "output_contract": mapped,
        "assertion_count": len(records),
        "status": status,
        "status_reasons": reasons,
        "sources": [{"title": source.get("title", "not_reported"),
                     "year": source.get("year", "not_reported"),
                     "doi": source.get("doi", "not_reported"),
                     "extractor": sdoc.get("paper", {}).get("extractor", "unknown"),
                     "pages": sdoc.get("paper", {}).get("pages")}],
        "uncertainty": (
            [{"kind": "unannotated_claim", "detail": c["assertion_text"][:120],
              "evidence": f"{c['evidence']['page']}"} for c in skipped]
            + [{"kind": "bind_failure", "detail": f["reason"], "evidence": f.get("quote", "")[:100]}
               for f in bdoc.get("failures", [])]
            + [{"kind": "source_metadata_missing", "detail": k, "evidence": "not_reported"}
               for k in gaps["source_metadata_missing"]]
            + [{"kind": "quality_flag", "detail": ",".join(f["flags"]), "evidence": f["cid"]}
               for f in flags_summary]
            + unmapped
            + ([{"kind": "degraded_annotation",
                 "detail": f"no semantic layer supplied; {len(heuristic_cids)} of {len(records)} records "
                           f"are heuristic annotations flagged needs_review",
                 "evidence": ",".join(heuristic_cids[:10])}] if degraded else [])
        ),
        "change_log": [
            {"step": "paper_to_sentences", "detail": f"{sdoc.get('stats',{}).get('sentences',0)} sentences"},
            {"step": "split_claims", "detail": f"{bdoc.get('stats',{}).get('candidates_in',0)} candidates"},
            {"step": "bind_evidence", "detail": f"{bdoc.get('stats',{}).get('bound',0)} bound, "
                                               f"{bdoc.get('stats',{}).get('failed',0)} failed"},
            {"step": "build_nanopub", "detail": f"{len(records)} records"},
        ],
        "files": {"assertions": "assertions.json", "jsonld": "assertions.jsonld", "evidence": "evidence.csv"},
    })
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"status": status, "out": str(out), "records": len(records),
                      "reasons": reasons, "flagged": len(flags_summary)}, ensure_ascii=False))
    if args.strict and not records:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
