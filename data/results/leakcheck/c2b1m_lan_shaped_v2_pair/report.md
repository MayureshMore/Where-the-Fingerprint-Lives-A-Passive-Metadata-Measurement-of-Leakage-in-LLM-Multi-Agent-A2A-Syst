# Leak check: C2B1M lan_shaped, view v2, pair

1250 traces from 1250 captures in `data/subsets/c2b1m_lan_shaped_pair` (0 skipped, 1250 analysed as stripped copies). a2a-leakcheck 0.3.2, 2026-11-28T13:11:25-0800.

**Audit completed**: 1 attributes, 0 LEAK, 0 NO LEAK, 1 INCONCLUSIVE.

**Release policy satisfied** (baseline); exit 0.

**For review**: task_type (INCONCLUSIVE, vetoed by the permutation test; LEAK in the baseline).

Vantage `v2`: only the flows of the endpoints this observer sees (the sidecars' `vantages`). 0 of 1250 traces show no flow there (0 expected: not escalated, per the sidecar, and this view sees only cloud agents; 0 unexpectedly empty); they stay in the analysis with all-zero features, since seeing nothing is what this observer sees for them.

Verdict: LEAK if the 95% CI lower bound of macro-F1 is above chance + 0.05 and the label-permutation test, when run, finds a signal (p <= 0.05); NO LEAK if the upper bound is at most chance + 0.05 and the test finds none; otherwise INCONCLUSIVE, vetoed by the interval (it straddles chance + 0.05), by the permutation test (it contradicts what the interval alone says), or by both, or set by the minimum-sample check (99 permutations scored with RF-LIGHT). 5-fold grouped CV, GBT, 1000 cluster-bootstrap resamples, seed 42.

Visible agents per topology: traces in which each agent listed in `agent_endpoints` carries traffic. An agent never seen gives no role samples.

| Topology | Traces | diagnostics | knowledge |
|---|---|---|---|
| edge_cloud | 1250 | 1250 | 0 |

| Attribute | Verdict | Severity | macro-F1 [95% CI] | Chance + margin | Permutation p | CI-only LEAKs of the shuffled rf-light | Leak carried by |
|---|---|---|---|---|---|---|---|
| task_type | **INCONCLUSIVE** | none | 0.520 [0.494, 0.547] | 0.550 | 0.050 | 0.00 | — |

## task_type

**INCONCLUSIVE** (vetoed by the permutation test): CI upper bound 0.547 <= chance + margin 0.550, but the permutation test finds a signal (p = 0.050 <= 0.05): the two models disagree.

1250 samples in 1250 groups; classes fault_diagnosis 625, sensor_analysis 625.

| Features | Dims | macro-F1 [95% CI] | All − this | Matches all |
|---|---|---|---|---|
| all | 195 | 0.520 [0.494, 0.547] | — | — |
| sizes only | 139 | 0.509 [0.480, 0.537] | +0.011 [-0.018, +0.042] | yes |
| timing only | 30 | 0.512 [0.486, 0.538] | +0.008 [-0.021, +0.036] | yes |
| counts and direction only | 26 | 0.509 [0.480, 0.536] | +0.011 [-0.022, +0.046] | yes |
| first_request_bytes only | 1 | 0.333 [0.321, 0.345] | +0.187 [+0.158, +0.216] | no |

A feature set matches all features when the upper bound of all − this is at most 0.05 (it is shown to be no more than that below all features).

Effect size 0.04 (share of the way from chance to perfect); severity none.

Permutation test (rf-light, 99 permutations, labels permuted by prompt group (1250 groups): macro-F1 0.525 on the real labels): p = 0.050; permuted-label macro-F1 mean 0.498, max 0.535; CI-only verdicts of the shuffled rf-light (its interval alone, without a permutation test of its own): 0 LEAK, 94 NO LEAK, 5 INCONCLUSIVE.

- **permutation-veto-no-leak**: The interval alone is at or below chance + margin, but the permutation test finds a signal (p at most alpha): the two models disagree. The main model's interval puts any leak within the margin, while the permutation test's model scores the real labels better than shuffled ones, so this is not a NO LEAK. Do not treat this attribute as safe. More traces narrow the interval; when p is close to alpha, --perm-max (e.g. 999) gives a finer p-value. Re-run before deciding.

## Against the baseline

Baseline: `data/results/leakcheck/c2b1m_lan_padmax_v2_pair/report.json`.

- task_type: LEAK → INCONCLUSIVE

**Needs review**: task_type (LEAK in the baseline, INCONCLUSIVE now: the leak is not shown to be gone).

## Runtime

56.6 s in all (collection 0.8 s, extraction 9.5 s, analysis 46.3 s); peak memory 299 MB in the main process, up to 332 MB in each of 14 worker processes.

| Stage | Time (s) | Peak so far, main (MB) | Peak so far, one worker (MB) |
|---|---|---|---|
| collection | 0.8 | 171 | — |
| extraction | 9.5 | 247 | — |
| analysis:task_type | 46.1 | 299 | 332 |
