#!/usr/bin/env python3
"""
Compare two a2a-leakcheck reports field by field: are the results the same?

Compared exactly (or within --tol for numbers): every attribute's verdict, reason, decision, classes,
sample counts, macro-F1 and interval, permutation test, severity, attribution, and the mitigation hints
(unless --ignore-hints); the collection and extraction summaries apart from folder paths; the
analysis parameters apart from --jobs and the rules path; the view's definition and the feature set.
Fields a later version added (0.3.1's empty-trace counts, 0.3.2's decision, view definition and feature
set) are compared when both reports have them, so a report can be checked against an earlier
version's. Not compared, but listed side by side:
runtime per stage, peak memory, workers, platform, commit and date.

Uses:
  - the same audit on two machines (the Pi against the Mac): everything must match;
  - the same audit at two commits that changed only the rules: --ignore-hints, and the hints that
    changed are listed.

Exit code 0 when everything compared matches, 1 otherwise.

Usage:
    python scripts/compare_reports.py PI/report.json MAC/report.json
    python scripts/compare_reports.py NEW/report.json OLD/report.json --ignore-hints
    python scripts/compare_reports.py NEW/report.json OLD/report.json --ignore-hints --json OUT.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

NOT_COMPARED = {"parameters": {"jobs", "rules"}, "collection": {"folder"}, "input": {"folder", "label", "features"}}
# counts added in 0.3.1: compared when both reports have them
ADDED_0_3_1 = {"collection": {"other_host_packets"},
               "extraction": {"empty_expected_silent", "empty_unexpected", "empty_unexpected_runs"}}
# added in 0.3.2, compared when both reports have them: the view's definition and the feature set, and per
# attribute its decision (what the interval alone says, which side vetoed)
ADDED_0_3_2 = {"collection": {"vantage_roles"}, "input": {"vantage_roles", "feature_set"}}
ADDED_0_3_2_ATTRIBUTE = {"decision"}
ADDED = {s: ADDED_0_3_1.get(s, set()) | ADDED_0_3_2.get(s, set()) for s in set(ADDED_0_3_1) | set(ADDED_0_3_2)}


def walk(a, b, path: str, tol: float, skip: set[str], out: list) -> None:
    if path.rsplit(".", 1)[-1] in skip:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                if k not in skip:
                    out.append({"field": f"{path}.{k}", "a": a.get(k, "<absent>"), "b": b.get(k, "<absent>")})
                continue
            walk(a[k], b[k], f"{path}.{k}", tol, skip, out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]", tol, skip, out)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if abs(a - b) > tol:
            out.append({"field": path, "a": a, "b": b})
    elif a != b:
        out.append({"field": path, "a": a, "b": b})


def _schema(r: dict) -> dict:
    """The extraction section with the feature schema version filled in for reports from before it was
    recorded (0.1.x: schema 1 when the vectors have the schema-1 sizes; a2a_leakcheck.report.feature_schema)."""
    e = dict(r.get("extraction", {}))
    if "schema_version" not in e and (e.get("trace_dims"), e.get("role_dims")) == (195, 35):
        e["schema_version"] = 1
    return e


def _is_legacy(r: dict) -> bool:
    """A report from before 0.3.0: no match rule in its attribution, no permutation unit."""
    return "perm_unit" not in r.get("parameters", {})


def _as_legacy(r: dict) -> dict:
    """A 0.3.0+ report in the form of an earlier one, to compare the two field by field: the attribution's
    matches fields hold 0.1.x's rule (no_detected_deficit), and the fields earlier reports lack are dropped.
    Only meaningful when the newer report used --perm-unit sample, as earlier reports did."""
    r = json.loads(json.dumps(r))
    for k in ("perm_unit", "perm_max", "perm_window", "match_margin"):
        r.get("parameters", {}).pop(k, None)
    for x in r.get("attributes", {}).values():
        perm = x.get("validation", {}).get("permutation") or {}
        for k in ("unit", "groups", "permutations_run", "p_value_first"):
            perm.pop(k, None)
        at = x.get("attribution")
        if not at:
            continue
        at.pop("match_rule", None)
        if "top_family_no_detected_deficit" in at:
            at["top_family_matches_all"] = at.pop("top_family_no_detected_deficit")
        for v in at.get("families", {}).values():
            v.pop("matches_all", None)
            v.pop("no_detected_deficit", None)
        single = at.get("single_request_size")
        if single and "no_detected_deficit" in single:
            single["matches_all"] = single.pop("no_detected_deficit")
    return r


def _drop_one_sided(x: dict, y: dict) -> tuple[dict, dict]:
    """Per attribute, the keys added in 0.3.2 dropped from both sides when only one report has them."""
    x, y = dict(x), dict(y)
    for name in set(x) & set(y):
        drop = {k for k in ADDED_0_3_2_ATTRIBUTE if (k in x[name]) != (k in y[name])}
        if drop:
            x[name] = {k: v for k, v in x[name].items() if k not in drop}
            y[name] = {k: v for k, v in y[name].items() if k not in drop}
    return x, y


def compare(a: dict, b: dict, tol: float = 0.0, ignore_hints: bool = False) -> dict:
    if _is_legacy(a) != _is_legacy(b):                 # one report predates 0.3.0
        a, b = (x if _is_legacy(x) else _as_legacy(x) for x in (a, b))
    diffs: list = []
    skip = {"mitigations"} if ignore_hints else set()
    for section in ("attributes", "summary", "extraction", "collection", "parameters", "input"):
        x, y = (_schema(a), _schema(b)) if section == "extraction" else (a.get(section, {}), b.get(section, {}))
        if section in NOT_COMPARED:
            x = {k: v for k, v in x.items() if k not in NOT_COMPARED[section]}
            y = {k: v for k, v in y.items() if k not in NOT_COMPARED[section]}
        one_sided = {k for k in ADDED.get(section, ()) if (k in x) != (k in y)}
        if one_sided:
            x = {k: v for k, v in x.items() if k not in one_sided}
            y = {k: v for k, v in y.items() if k not in one_sided}
        if section == "attributes":
            x, y = _drop_one_sided(x, y)
        walk(x, y, section, tol, skip, diffs)
    hints = {}
    for attr in sorted(set(a.get("attributes", {})) | set(b.get("attributes", {}))):
        ha = [m["id"] for m in a.get("attributes", {}).get(attr, {}).get("mitigations", [])]
        hb = [m["id"] for m in b.get("attributes", {}).get(attr, {}).get("mitigations", [])]
        if ha != hb:
            hints[attr] = {"a": ha, "b": hb}
    side = {}
    for name, r in (("a", a), ("b", b)):
        rt = r.get("runtime", {})
        side[name] = {"commit": r.get("git_commit"), "dirty": r.get("git_dirty"), "created": r.get("created"),
                      "total_s": rt.get("total_s"), "stages_s": rt.get("stages_s"),
                      "peak_rss_mb": rt.get("peak_rss_mb"), "peak_rss_children_mb": rt.get("peak_rss_children_mb"),
                      "workers": rt.get("workers"), "python": rt.get("python"), "platform": rt.get("platform")}
    rows = []
    for attr, r in a.get("attributes", {}).items():
        o = b.get("attributes", {}).get(attr, {})
        rows.append({"attribute": attr, "verdict": [r.get("verdict"), o.get("verdict")],
                     "macro_f1": [(r.get("analysis") or {}).get("macro_f1"), (o.get("analysis") or {}).get("macro_f1")],
                     "p": [(r["validation"].get("permutation") or {}).get("p_value"),
                           (o.get("validation", {}).get("permutation") or {}).get("p_value")]})
    return {"same": not diffs, "differences": diffs, "hints_changed": hints, "attributes": rows, "runtime": side}


def fmt(x) -> str:
    return "—" if x is None else f"{x:.4f}" if isinstance(x, float) else str(x)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("a", help="report.json (e.g. the new run, or the Pi's)")
    p.add_argument("b", help="report.json to compare against (e.g. the committed one, or the Mac's)")
    p.add_argument("--tol", type=float, default=0.0, help="allowed absolute difference for numbers (default 0)")
    p.add_argument("--ignore-hints", action="store_true", dest="ignore_hints",
                   help="do not count changed mitigation hints as a difference (they are still listed)")
    p.add_argument("--json", default=None, help="also write the comparison here")
    a = p.parse_args(argv)
    ra, rb = json.loads(Path(a.a).read_text()), json.loads(Path(a.b).read_text())
    c = compare(ra, rb, a.tol, a.ignore_hints)
    c["files"] = {"a": a.a, "b": a.b}
    print(f"a: {a.a}\nb: {a.b}\n")
    print("| attribute | verdict a | verdict b | macro-F1 a | macro-F1 b | p a | p b |")
    print("|---|---|---|---|---|---|---|")
    for r in c["attributes"]:
        print(f"| {r['attribute']} | {r['verdict'][0]} | {r['verdict'][1]} | {fmt(r['macro_f1'][0])} | "
              f"{fmt(r['macro_f1'][1])} | {fmt(r['p'][0])} | {fmt(r['p'][1])} |")
    print()
    if c["same"]:
        print("every compared field matches" + (" (hints not compared)" if a.ignore_hints else ""))
    else:
        print(f"{len(c['differences'])} fields differ:")
        for d in c["differences"][:40]:
            print(f"  {d['field']}: {json.dumps(d['a'])[:120]}  vs  {json.dumps(d['b'])[:120]}")
    for attr, h in c["hints_changed"].items():
        print(f"hints {attr}: {h['b']} → {h['a']}")
    print()
    for name in ("a", "b"):
        s = c["runtime"][name]
        st = ", ".join(f"{k} {v:.1f} s" for k, v in (s["stages_s"] or {}).items())
        print(f"runtime {name}: {fmt(s['total_s'])} s ({st}); peak memory main {fmt(s['peak_rss_mb'])} MB, "
              f"workers {fmt(s['peak_rss_children_mb'])} MB; {s['workers']} workers; Python {s['python']}; "
              f"{s['platform']}; commit {str(s['commit'])[:8]}{' (dirty)' if s['dirty'] else ''}")
    if a.json:
        Path(a.json).write_text(json.dumps(c, indent=2) + "\n")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    sys.exit(main())
