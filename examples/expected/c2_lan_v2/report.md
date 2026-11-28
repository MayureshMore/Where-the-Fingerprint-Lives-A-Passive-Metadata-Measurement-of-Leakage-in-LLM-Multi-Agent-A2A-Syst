# Leak check: example: c2_lan, view v2

40 traces from 40 captures in `examples/c2_lan` (0 skipped, 0 analysed as stripped copies). a2a-leakcheck 0.3.2, 2026-11-28T13:11:43-0800.

**Audit completed**: 1 attributes, 1 LEAK, 0 NO LEAK, 0 INCONCLUSIVE.

**Release policy**: none configured, so the run exits 0 whatever the verdicts (gate a release with --baseline, --fail-on-leak, --strict or --require).

Vantage `v2`: only the flows of the endpoints this observer sees (the sidecars' `vantages`). 0 of 40 traces show no flow there (0 expected: not escalated, per the sidecar, and this view sees only cloud agents; 0 unexpectedly empty); they stay in the analysis with all-zero features, since seeing nothing is what this observer sees for them.

Verdict: LEAK if the 95% CI lower bound of macro-F1 is above chance + 0.05 and the label-permutation test, when run, finds a signal (p <= 0.05); NO LEAK if the upper bound is at most chance + 0.05 and the test finds none; otherwise INCONCLUSIVE, vetoed by the interval (it straddles chance + 0.05), by the permutation test (it contradicts what the interval alone says), or by both, or set by the minimum-sample check (99 permutations scored with RF-LIGHT). 5-fold grouped CV, GBT, 1000 cluster-bootstrap resamples, seed 42.

Visible agents per topology: traces in which each agent listed in `agent_endpoints` carries traffic. An agent never seen gives no role samples.

| Topology | Traces | diagnostics | knowledge |
|---|---|---|---|
| edge_cloud | 40 | 40 | 0 |

| Attribute | Verdict | Severity | macro-F1 [95% CI] | Chance + margin | Permutation p | CI-only LEAKs of the shuffled rf-light | Leak carried by |
|---|---|---|---|---|---|---|---|
| task_type | **LEAK** | medium | 0.774 [0.642, 0.900] | 0.550 | 0.010 | 0.01 | sizes |

## task_type

**LEAK**: CI lower bound 0.642 > chance + margin 0.550.

40 samples in 40 groups; classes fault_diagnosis 20, sensor_analysis 20.

| Features | Dims | macro-F1 [95% CI] | All − this | Matches all |
|---|---|---|---|---|
| all | 195 | 0.774 [0.642, 0.900] | — | — |
| sizes only | 139 | 0.799 [0.670, 0.909] | -0.026 [-0.122, +0.064] | no |
| timing only | 30 | 0.522 [0.365, 0.680] | +0.251 [+0.101, +0.412] | no |
| counts and direction only | 26 | 0.723 [0.573, 0.849] | +0.050 [-0.106, +0.222] | no |
| first_request_bytes only | 1 | 0.472 [0.314, 0.613] | +0.302 [+0.081, +0.505] | no |

A feature set matches all features when the upper bound of all − this is at most 0.05 (it is shown to be no more than that below all features).

Effect size 0.55 (share of the way from chance to perfect); severity medium.

Permutation test (rf-light, 99 permutations, labels permuted by prompt group (40 groups): macro-F1 0.875 on the real labels): p = 0.010; permuted-label macro-F1 mean 0.504, max 0.700; CI-only verdicts of the shuffled rf-light (its interval alone, without a permutation test of its own): 1 LEAK, 18 NO LEAK, 80 INCONCLUSIVE.

- **pad-messages**: Message sizes carry the leak, beyond any single request. Pad streamed response events to fixed cells (defense=pad) as well as request bodies to buckets.

## Runtime

16.8 s in all (collection 0.0 s, extraction 1.5 s, analysis 15.2 s); peak memory 240 MB in the main process, up to 192 MB in each of 14 worker processes.

| Stage | Time (s) | Peak so far, main (MB) | Peak so far, one worker (MB) |
|---|---|---|---|
| collection | 0.0 | 168 | — |
| extraction | 1.5 | 238 | — |
| analysis:task_type | 15.0 | 240 | 192 |
