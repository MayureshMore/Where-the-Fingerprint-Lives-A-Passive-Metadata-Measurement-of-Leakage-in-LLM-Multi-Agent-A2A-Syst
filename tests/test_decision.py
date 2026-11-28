"""a2a-leakcheck 0.3.2: which side vetoed an INCONCLUSIVE (the decision, its hints and the review line), the
feature set and the view's definition in the baseline check, and traces unexpectedly empty at the view."""

import json
from pathlib import Path

import pytest

from a2a_leakcheck.analyze import INCONCLUSIVE, LEAK, NO_LEAK, decision, decision_of
from a2a_leakcheck.cli import main
from a2a_leakcheck.collect import collect
from a2a_leakcheck.report import compatibility, release_policy, status_lines, write_markdown
from a2a_leakcheck.rules import facts, hints, load_rules
from scripts.compare_reports import compare

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "data" / "results" / "leakcheck"
EX = ROOT / "examples"
FAST = ["--model", "rf", "--permutations", "9", "--alpha", "0.1", "--n-boot", "200"]
V2 = {"vantage": "v2", "padded": True, "unpadded_in_view": False}
V1 = {"vantage": "v1", "padded": True, "unpadded_in_view": True}


def _load(name: str) -> dict:
    f = REPORTS / name / "report.json"
    if not f.exists():
        pytest.skip(f"no committed report {name}")
    return json.loads(f.read_text())


def _ids(attribute, result, ctx=None):
    return [h["id"] for h in hints(facts(attribute, result, ctx), load_rules())]


def _result(verdict, ci, p, alpha=0.05):
    """A pair (chance 0.5, margin 0.05) with this verdict, interval and permutation p-value."""
    return {"verdict": verdict, "chance": 0.5, "margin": 0.05, "prioritization": {"severity": "none"},
            "analysis": {"macro_f1": sum(ci) / 2, "ci_lo": ci[0], "ci_hi": ci[1]},
            "validation": {"min_samples": {"ok": True},
                           "permutation": {"p_value": p, "alpha": alpha} if p is not None else {}},
            "attribution": {"top_family": "timing", "top_family_matches_all": True, "families": {}}}


def test_the_decision_names_the_side_that_vetoed():
    held_out = {"ci_lo": 0.494, "ci_hi": 0.547}
    d = decision(NO_LEAK, INCONCLUSIVE, {"p_value": 0.05}, held_out, 0.55, 0.05)
    assert (d["interval"], d["permutation"], d["vetoed_by"]) == (NO_LEAK, "signal", "permutation test")
    assert d["summary"] == ("INCONCLUSIVE, vetoed by the permutation test: the interval alone says NO LEAK "
                            "(upper bound 0.547 <= 0.550), but the permutation test finds a signal (p = 0.050 <= 0.05)")
    d = decision(LEAK, INCONCLUSIVE, {"p_value": 0.2}, {"ci_lo": 0.56, "ci_hi": 0.6}, 0.55, 0.05)
    assert (d["interval"], d["permutation"], d["vetoed_by"]) == (LEAK, "no signal", "permutation test")
    assert "the interval alone says LEAK (lower bound 0.560 > 0.550)" in d["summary"]
    straddles = {"ci_lo": 0.53, "ci_hi": 0.57}
    assert decision(INCONCLUSIVE, INCONCLUSIVE, {"p_value": 0.3}, straddles, 0.55, 0.05)["vetoed_by"] == "interval"
    assert decision(INCONCLUSIVE, INCONCLUSIVE, None, straddles, 0.55, 0.05)["vetoed_by"] == "interval"
    assert decision(INCONCLUSIVE, INCONCLUSIVE, None, straddles, 0.55, 0.05)["permutation"] == "not run"
    d = decision(INCONCLUSIVE, INCONCLUSIVE, {"p_value": 0.01}, straddles, 0.55, 0.05)
    assert d["vetoed_by"] == "both" and d["summary"].startswith("INCONCLUSIVE, vetoed by both sides: [0.530, 0.570]")
    for v, ci, p in ((LEAK, (0.6, 0.7), 0.01), (NO_LEAK, (0.45, 0.54), 0.4)):
        d = decision(v, v, {"p_value": p}, {"ci_lo": ci[0], "ci_hi": ci[1]}, 0.55, 0.05)
        assert d["vetoed_by"] is None and d["summary"].startswith(f"{v}: the interval is")


def test_a_result_from_before_0_3_2_gets_its_decision_from_its_numbers():
    for verdict, ci, p, want in ((INCONCLUSIVE, (0.494, 0.547), 0.05, "permutation test"),
                                 (INCONCLUSIVE, (0.56, 0.60), 0.20, "permutation test"),
                                 (INCONCLUSIVE, (0.53, 0.57), 0.30, "interval"),
                                 (INCONCLUSIVE, (0.53, 0.57), None, "interval"),
                                 (INCONCLUSIVE, (0.53, 0.57), 0.01, "both"),
                                 (LEAK, (0.60, 0.70), 0.01, None), (NO_LEAK, (0.45, 0.54), 0.40, None)):
        assert decision_of(_result(verdict, ci, p))["vetoed_by"] == want, (verdict, ci, p)
    few = {"verdict": INCONCLUSIVE, "analysis": None, "validation": {"min_samples": {"ok": False}}}
    assert decision_of(few)["vetoed_by"] == "minimum-sample check"


def test_a_permutation_veto_gets_its_own_hint_not_the_interval_one():
    assert _ids("task_type", _result(INCONCLUSIVE, (0.494, 0.547), 0.05), V2) == ["permutation-veto-no-leak"]
    assert _ids("task_type", _result(INCONCLUSIVE, (0.56, 0.60), 0.20), V2) == ["permutation-veto-leak"]
    assert _ids("task_type", _result(INCONCLUSIVE, (0.53, 0.57), 0.30), V2) == ["inconclusive"]
    assert _ids("task_type", _result(INCONCLUSIVE, (0.53, 0.57), 0.01), V2) == ["inconclusive"]
    assert _ids("task_type", _result(INCONCLUSIVE, (0.53, 0.57), 0.01), V1) == ["inconclusive-unpadded-in-view",
                                                                               "inconclusive"]
    hint = {h["id"]: h["hint"] for h in load_rules()["rules"]}
    assert "straddles" not in hint["permutation-veto-no-leak"] and "straddles" not in hint["permutation-veto-leak"]


def test_the_c2b1m_held_out_pair_gets_the_permutation_veto_hint():
    """C2B1M's primary (the shaped pair at V2): upper bound 0.547 <= 0.550, p = 0.050. The permutation test
    vetoes the NO LEAK; the interval does not straddle, so the interval's hint must not appear."""
    r = _load("c2b1m_lan_shaped_v2_pair")["attributes"]["task_type"]
    assert r["verdict"] == INCONCLUSIVE and r["analysis"]["ci_hi"] <= r["threshold"]
    assert r["validation"]["permutation"]["p_value"] == 0.05
    assert decision_of(r)["vetoed_by"] == "permutation test"
    assert _ids("task_type", r, V2) == ["permutation-veto-no-leak"]
    v1 = _load("c2b1m_lan_shaped_v1_pair")["attributes"]["task_type"]          # 0.571 [0.542, 0.598], p 0.01
    assert decision_of(v1)["vetoed_by"] == "both"
    assert _ids("task_type", v1, V1) == ["inconclusive-unpadded-in-view", "inconclusive"]


def test_the_report_names_the_vetoing_side_and_the_ci_only_column(tmp_path):
    rep = _load("c2b1m_lan_shaped_v2_pair")
    rep["status"] = release_policy(rep, rep["diff"])
    write_markdown(rep, tmp_path / "report.md")
    md = (tmp_path / "report.md").read_text()
    assert ("**INCONCLUSIVE** (vetoed by the permutation test): CI upper bound 0.547 <= chance + margin 0.550, "
            "but the permutation test finds a signal") in md
    assert "**For review**: task_type (INCONCLUSIVE, vetoed by the permutation test; LEAK in the baseline)." in md
    assert "CI-only LEAKs of the shuffled rf-light" in md and "CI-only verdicts of the shuffled rf-light" in md
    assert "False positives" not in md and "verdicts on permuted labels" not in md
    assert "by the permutation test (it contradicts what the interval alone says)" in md


def test_d4_timing_alone_is_not_comparable_with_all_features(tmp_path):
    """C2B2's V2 pair, all features and timing alone. Their 0.3.1 reports do not record the feature set, so
    they passed as comparable; as 0.3.2 records it, the gate refuses the pair (exit 4) in either direction
    and still compares timing alone with timing alone (the gate b1_audits uses between arms)."""
    allf, timing = _load("c2b2_lan_padmax_v2_pair"), _load("c2b2_lan_padmax_v2_pair_timing")
    other_arm = _load("c2b2_lan_padmax_jl_v2_pair_timing")
    if "feature_set" not in timing["input"]:
        assert compatibility(timing, allf) == []                                 # the gap 0.3.2 closes
        fs = {"family": "timing", "trace_columns": 30, "role_columns": 5}           # as 0.3.2 records it
        timing["input"]["feature_set"], other_arm["input"]["feature_set"] = fs, dict(fs)
    assert compatibility(timing, allf) == [{"field": "input.feature_set", "new": "timing", "baseline": "all"}]
    assert compatibility(other_arm, timing) == []
    paths = {}
    for name, r in (("all", allf), ("timing", timing), ("other", other_arm)):
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(r))
    assert main(["diff", str(paths["timing"]), str(paths["all"])]) == 4
    assert main(["diff", str(paths["all"]), str(paths["timing"])]) == 4
    assert main(["diff", str(paths["other"]), str(paths["timing"])]) == 0


def test_the_view_definition_is_compared_when_both_reports_record_it():
    a = _load("c2b2_lan_padmax_v2_pair")
    b = json.loads(json.dumps(a))
    a["input"]["vantage_roles"] = [["diagnostics", "knowledge"]]
    b["input"]["vantage_roles"] = [["diagnostics", "knowledge", "ticket"]]          # same name, another view
    assert [x["field"] for x in compatibility(a, b)] == ["input.vantage_roles"]
    b["input"]["vantage_roles"] = None                                               # not recorded: not compared
    assert compatibility(a, b) == []


def test_a_run_records_the_feature_set_and_the_view_and_the_gate_refuses_the_mix(tmp_path):
    from scripts.b1_audits import only_family
    if not (EX / "c2_lan").exists():
        pytest.skip("no examples/c2_lan")
    view = collect(EX / "c2_lan", ["task_type"], vantage="v2", filter_dir=tmp_path / "filtered")["summary"]
    assert view["vantage_roles"] == [["diagnostics", "knowledge"]]
    assert main(["extract", str(EX / "c2_lan"), "--out", str(tmp_path / "f"), "--vantage", "v2",
                 "--attributes", "task_type"]) == 0
    only_family(tmp_path / "f", tmp_path / "f_timing", "timing")
    assert main(["run", str(tmp_path / "f"), "--out", str(tmp_path / "all"), *FAST]) == 0
    r = json.loads((tmp_path / "all" / "report.json").read_text())
    assert r["input"]["feature_set"] == {"family": "all"}
    assert r["input"]["vantage_roles"] == [["diagnostics", "knowledge"]]
    assert r["attributes"]["task_type"]["decision"]["interval"] in (LEAK, NO_LEAK, INCONCLUSIVE)
    base = str(tmp_path / "all" / "report.json")
    assert main(["run", str(tmp_path / "f_timing"), "--out", str(tmp_path / "timing"), *FAST, "--baseline", base]) == 4
    t = json.loads((tmp_path / "timing" / "report.json").read_text())
    assert t["input"]["feature_set"]["family"] == "timing" and "source" not in t["input"]["feature_set"]
    assert "input.feature_set: timing vs all" in t["status"]["release_policy"]["failures"][0]["reason"]
    assert main(["run", str(tmp_path / "f_timing"), "--out", str(tmp_path / "timing2"), *FAST,
                 "--baseline", str(tmp_path / "timing" / "report.json")]) == 0


def _minimal(empty_unexpected: int, silent: int = 0) -> dict:
    return {"attributes": {"a": {"verdict": NO_LEAK}}, "summary": {LEAK: [], NO_LEAK: ["a"], INCONCLUSIVE: []},
            "input": {"vantage": "v2"},
            "extraction": {"traces": 40, "empty_traces": empty_unexpected + silent, "empty_expected_silent": silent,
                           "empty_unexpected": empty_unexpected,
                           "empty_unexpected_runs": [f"r{i}" for i in range(empty_unexpected)]}}


def test_unexpected_empty_traces_go_to_review_and_fail_strict():
    rep = _minimal(2, silent=3)
    st = release_policy(rep)
    why = "2 traces unexpectedly empty at view v2: check the capture (first: r0, r1)"
    assert st["release_policy"]["exit_code"] == 0
    assert st["for_review"] == [{"attribute": None, "check": "capture", "reason": why}]
    strict = release_policy(rep, strict=True)["release_policy"]
    assert strict["exit_code"] == 5 and strict["failures"] == [{"check": "strict", "exit": 5, "reason": why}]
    rep["status"] = st
    assert f"**For review**: {why}." in status_lines(rep)


def test_expected_silence_is_not_for_review():
    rep = _minimal(0, silent=3)
    assert release_policy(rep)["for_review"] == []
    assert release_policy(rep, strict=True)["release_policy"]["exit_code"] == 0


def test_a_0_3_2_report_compares_with_its_0_3_1_record():
    new = _load("c2b1m_lan_shaped_v2_pair")
    new["input"].update(vantage_roles=[["diagnostics", "knowledge"]], feature_set={"family": "all"})
    new["collection"]["vantage_roles"] = [["diagnostics", "knowledge"]]
    new["attributes"]["task_type"]["decision"] = {"interval": NO_LEAK, "permutation": "signal",
                                                  "vetoed_by": "permutation test", "summary": "..."}
    old = json.loads(json.dumps(new))                                 # the same report as 0.3.1 wrote it
    for k in ("vantage_roles", "feature_set"):
        old["input"].pop(k)
    old["collection"].pop("vantage_roles")
    old["attributes"]["task_type"].pop("decision")
    assert compare(new, old)["same"] and compare(old, new)["same"]
    new["attributes"]["task_type"]["analysis"]["macro_f1"] += 1e-9                   # a number still counts
    assert not compare(new, old)["same"]
