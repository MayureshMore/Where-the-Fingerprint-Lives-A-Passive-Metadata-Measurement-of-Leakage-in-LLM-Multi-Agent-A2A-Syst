# Leak check: example: c2_ci_baseline, view v2

20 traces from 20 captures in `examples/c2_ci_baseline` (0 skipped, 0 analysed as stripped copies). a2a-leakcheck 0.3.2, 2026-11-28T13:12:03-0800.

**Audit completed**: 1 attributes, 0 LEAK, 0 NO LEAK, 1 INCONCLUSIVE.

**Release policy**: none configured, so the run exits 0 whatever the verdicts (gate a release with --baseline, --fail-on-leak, --strict or --require).

**For review**: task_type (INCONCLUSIVE, too few samples).

Vantage `v2`: only the flows of the endpoints this observer sees (the sidecars' `vantages`). 0 of 20 traces show no flow there (0 expected: not escalated, per the sidecar, and this view sees only cloud agents; 0 unexpectedly empty); they stay in the analysis with all-zero features, since seeing nothing is what this observer sees for them.

Verdict: LEAK if the 95% CI lower bound of macro-F1 is above chance + 0.05 and the label-permutation test, when run, finds a signal (p <= 0.05); NO LEAK if the upper bound is at most chance + 0.05 and the test finds none; otherwise INCONCLUSIVE, vetoed by the interval (it straddles chance + 0.05), by the permutation test (it contradicts what the interval alone says), or by both, or set by the minimum-sample check (99 permutations scored with RF-LIGHT). 5-fold grouped CV, GBT, 1000 cluster-bootstrap resamples, seed 42.

Visible agents per topology: traces in which each agent listed in `agent_endpoints` carries traffic. An agent never seen gives no role samples.

| Topology | Traces | diagnostics | knowledge |
|---|---|---|---|
| edge_cloud | 20 | 20 | 0 |

| Attribute | Verdict | Severity | macro-F1 [95% CI] | Chance + margin | Permutation p | CI-only LEAKs of the shuffled rf-light | Leak carried by |
|---|---|---|---|---|---|---|---|
| task_type | **INCONCLUSIVE** | none | — | 0.550 | — | — | — |

## task_type

**INCONCLUSIVE**: too few samples: fault_diagnosis: 10 samples < 20; sensor_analysis: 10 samples < 20.

20 samples in 20 groups; classes fault_diagnosis 10, sensor_analysis 10.

- **collect-more**: Too few samples per class for a verdict: collect more traces (at least min_per_class per class, from at least as many prompt groups as folds).

## Runtime

1.0 s in all (collection 0.0 s, extraction 0.9 s, analysis 0.0 s); peak memory 239 MB in the main process, up to 6 MB in each of 14 worker processes.

| Stage | Time (s) | Peak so far, main (MB) | Peak so far, one worker (MB) |
|---|---|---|---|
| collection | 0.0 | 168 | — |
| extraction | 0.9 | 239 | — |
| analysis:task_type | 0.0 | 239 | 0 |
