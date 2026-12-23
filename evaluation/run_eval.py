"""Evaluate the eligibility engine (and optionally the extractor) on test profiles.

Usage:
    python evaluation/run_eval.py                    # engine on ground-truth profiles
    python evaluation/run_eval.py --via-extractor    # end-to-end: description -> extractor -> engine
    python evaluation/run_eval.py --demo             # use example- placeholder data (dev only)
    python evaluation/run_eval.py --json results.json

How it is scored
----------------
For every labelled profile (expected_schemes is not null) and every scheme in
the dataset, we have one yes/no decision:
    predicted YES  = engine says "Likely eligible"
    expected  YES  = scheme id is in expected_schemes
("Need more info" counts as a NO prediction.)

    precision = TP / (TP + FP)   - of the schemes we suggested, how many were right
    recall    = TP / (TP + FN)   - of the right schemes, how many we suggested
    pair accuracy  = correct decisions / all decisions
    exact-match    = profiles whose predicted set equals the expected set exactly
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.engine import CORE_FIELDS, LIKELY, PROFILE_FIELDS, evaluate_all  # noqa: E402
from src.extractor import extract_regex  # noqa: E402
from src.loader import load_schemes  # noqa: E402

DEFAULT_PROFILES = Path(__file__).resolve().parent / "test_profiles.json"


def load_profiles(path) -> list:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["profiles"] if isinstance(data, dict) else data


def evaluate(profiles: list, schemes: list, via_extractor: bool = False) -> dict:
    scheme_ids = {s["id"] for s in schemes}
    tp = fp = fn = tn = exact = 0
    failures, unknown_expected = [], set()
    field_total = field_correct = 0
    field_errors = []
    labelled = [p for p in profiles if p.get("expected_schemes") is not None]

    # Extractor field accuracy (does not need labels, only the ground-truth profile).
    if via_extractor:
        for p in profiles:
            got = extract_regex(p["description"]).profile
            # Scored on the core fields; the yes/no facts are mostly absent from
            # descriptions, and counting "None == None" would inflate the score.
            for f in CORE_FIELDS:
                field_total += 1
                if got.get(f) == p["profile"].get(f):
                    field_correct += 1
                else:
                    field_errors.append({"id": p["id"], "field": f,
                                         "expected": p["profile"].get(f), "got": got.get(f)})

    for p in labelled:
        profile = extract_regex(p["description"]).profile if via_extractor else p["profile"]
        results = evaluate_all(profile, schemes)
        predicted = {r.scheme_id for r in results if r.status == LIKELY}
        expected = set(p["expected_schemes"])
        unknown_expected |= expected - scheme_ids
        expected &= scheme_ids
        tp += len(predicted & expected)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
        tn += len(scheme_ids - predicted - expected)
        if predicted == expected:
            exact += 1
        else:
            failures.append({
                "id": p["id"], "notes": p.get("notes", ""),
                "false_positives": sorted(predicted - expected),
                "false_negatives": sorted(expected - predicted),
                "reasons": {r.scheme_id: [x.text for x in r.reasons]
                            for r in results if r.scheme_id in (predicted ^ expected)},
            })

    decisions = tp + fp + fn + tn
    return {
        "profiles_total": len(profiles),
        "profiles_labelled": len(labelled),
        "schemes": len(schemes),
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "pair_accuracy": (tp + tn) / decisions if decisions else None,
        "exact_match": exact / len(labelled) if labelled else None,
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "failures": failures,
        "unknown_expected_ids": sorted(unknown_expected),
        "extractor_field_accuracy": field_correct / field_total if field_total else None,
        "extractor_field_errors": field_errors,
    }


def _pct(x):
    return "n/a" if x is None else f"{x:.1%}"


def print_report(r: dict, via_extractor: bool) -> None:
    print(f"Profiles: {r['profiles_total']} total, {r['profiles_labelled']} labelled | Schemes: {r['schemes']}")
    if via_extractor:
        print(f"\nExtractor field accuracy (regex mode): {_pct(r['extractor_field_accuracy'])}")
        for e in r["extractor_field_errors"]:
            print(f"  {e['id']} {e['field']}: expected {e['expected']!r}, got {e['got']!r}")
    print("\n| Metric | Value |\n|---|---|")
    print(f"| Precision | {_pct(r['precision'])} |")
    print(f"| Recall | {_pct(r['recall'])} |")
    print(f"| Pair accuracy | {_pct(r['pair_accuracy'])} |")
    print(f"| Exact-match (per profile) | {_pct(r['exact_match'])} |")
    c = r["confusion"]
    print(f"\nConfusion: TP={c['tp']} FP={c['fp']} FN={c['fn']} TN={c['tn']}")
    if r["profiles_labelled"] == 0:
        print("\nNo profiles are labelled yet. Fill in expected_schemes in evaluation/test_profiles.json.")
    if r["unknown_expected_ids"]:
        print(f"\nWARNING: expected ids not in the validated dataset (ignored): {r['unknown_expected_ids']}")
    if r["failures"]:
        print(f"\nFailures ({len(r['failures'])}):")
        for f in r["failures"]:
            print(f"  {f['id']} ({f['notes']}): FP={f['false_positives']} FN={f['false_negatives']}")
            for sid, reasons in f["reasons"].items():
                for line in reasons:
                    print(f"      {sid}: {line}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profiles", default=str(DEFAULT_PROFILES))
    ap.add_argument("--via-extractor", action="store_true")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--mode", choices=["dev", "production"], default=None)
    ap.add_argument("--json", help="also write the full report to this file")
    args = ap.parse_args(argv)

    report = load_schemes(mode=args.mode, demo=args.demo)
    result = evaluate(load_profiles(args.profiles), report.valid, args.via_extractor)
    print_report(result, args.via_extractor)
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
