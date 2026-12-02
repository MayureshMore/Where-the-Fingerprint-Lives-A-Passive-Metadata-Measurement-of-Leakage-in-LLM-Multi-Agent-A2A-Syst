# Leak check: Raspberry Pi 5

1000 traces from 1000 captures in `data/raw_c2` (0 skipped, 1000 analysed as stripped copies). a2a-leakcheck 0.3.2, 2026-12-01T19:28:21-0800.

**Audit completed**: 4 attributes, 3 LEAK, 1 NO LEAK, 0 INCONCLUSIVE.

**Release policy**: none configured, so the run exits 0 whatever the verdicts (gate a release with --baseline, --fail-on-leak, --strict or --require).

Vantage `v1`: only the flows of the endpoints this observer sees (the sidecars' `vantages`). 0 of 1000 traces show no flow there (0 expected: not escalated, per the sidecar, and this view sees only cloud agents; 0 unexpectedly empty); they stay in the analysis with all-zero features, since seeing nothing is what this observer sees for them.

Verdict: LEAK if the 95% CI lower bound of macro-F1 is above chance + 0.05 and the label-permutation test, when run, finds a signal (p <= 0.05); NO LEAK if the upper bound is at most chance + 0.05 and the test finds none; otherwise INCONCLUSIVE, vetoed by the interval (it straddles chance + 0.05), by the permutation test (it contradicts what the interval alone says), or by both, or set by the minimum-sample check (99 permutations scored with RF-LIGHT). 5-fold grouped CV, GBT, 1000 cluster-bootstrap resamples, seed 42.

Visible agents per topology: traces in which each agent listed in `agent_endpoints` carries traffic. An agent never seen gives no role samples.

| Topology | Traces | diagnostics | knowledge | ticket |
|---|---|---|---|---|
| edge_cloud | 1000 | 500 | 250 | 1000 |

| Attribute | Verdict | Severity | macro-F1 [95% CI] | Chance + margin | Permutation p | CI-only LEAKs of the shuffled rf-light | Leak carried by |
|---|---|---|---|---|---|---|---|
| task_type | **LEAK** | high | 0.967 [0.955, 0.977] | 0.300 | 0.010 | 0.00 | sizes (alone matches all) |
| escalated | **LEAK** | high | 1.000 [1.000, 1.000] | 0.550 | 0.010 | 0.00 | sizes (alone matches all) |
| cloud_role | **LEAK** | high | 0.998 [0.995, 1.000] | 0.550 | 0.010 | 0.00 | first_request_bytes alone |
| audit_null | **NO LEAK** | none | 0.250 [0.222, 0.275] | 0.300 | 0.200 | 0.00 | — |

## task_type

**LEAK**: CI lower bound 0.955 > chance + margin 0.300.

1000 samples in 982 groups; classes alert_triage 250, fault_diagnosis 250, procedure_lookup 250, sensor_analysis 250.

| Features | Dims | macro-F1 [95% CI] | All − this | Matches all |
|---|---|---|---|---|
| all | 195 | 0.967 [0.955, 0.977] | — | — |
| sizes only | 139 | 0.962 [0.950, 0.974] | +0.005 [-0.002, +0.013] | yes |
| timing only | 30 | 0.901 [0.883, 0.918] | +0.066 [+0.049, +0.083] | no |
| counts and direction only | 26 | 0.732 [0.708, 0.757] | +0.235 [+0.208, +0.262] | no |
| first_request_bytes only | 1 | 0.739 [0.713, 0.765] | +0.228 [+0.201, +0.257] | no |

A feature set matches all features when the upper bound of all − this is at most 0.05 (it is shown to be no more than that below all features).

Effect size 0.96 (share of the way from chance to perfect); severity high.

Permutation test (rf-light, 99 permutations, labels permuted by prompt group (982 groups): macro-F1 0.970 on the real labels): p = 0.010; permuted-label macro-F1 mean 0.248, max 0.303; CI-only verdicts of the shuffled rf-light (its interval alone, without a permutation test of its own): 0 LEAK, 92 NO LEAK, 7 INCONCLUSIVE.

- **pad-messages**: Message sizes carry the leak, beyond any single request. Pad streamed response events to fixed cells (defense=pad) as well as request bodies to buckets.

## escalated

**LEAK**: CI lower bound 1.000 > chance + margin 0.550.

1000 samples in 982 groups; classes no 250, yes 750.

| Features | Dims | macro-F1 [95% CI] | All − this | Matches all |
|---|---|---|---|---|
| all | 195 | 1.000 [1.000, 1.000] | — | — |
| sizes only | 139 | 1.000 [1.000, 1.000] | +0.000 [+0.000, +0.000] | yes |
| timing only | 30 | 0.999 [0.996, 1.000] | +0.001 [+0.000, +0.004] | yes |
| counts and direction only | 26 | 1.000 [1.000, 1.000] | +0.000 [+0.000, +0.000] | yes |
| first_request_bytes only | 1 | 0.888 [0.863, 0.910] | +0.112 [+0.090, +0.137] | no |

A feature set matches all features when the upper bound of all − this is at most 0.05 (it is shown to be no more than that below all features).

Effect size 1.00 (share of the way from chance to perfect); severity high.

Permutation test (rf-light, 99 permutations, labels permuted by prompt group (982 groups): macro-F1 1.000 on the real labels): p = 0.010; permuted-label macro-F1 mean 0.500, max 0.548; CI-only verdicts of the shuffled rf-light (its interval alone, without a permutation test of its own): 0 LEAK, 80 NO LEAK, 19 INCONCLUSIVE.

- **hide-escalation**: Whether the edge called the cloud is visible from the connections themselves, and padding cannot hide a call that did or did not happen. Make every task look alike upstream: dummy cloud calls at a fixed rate (cover traffic), or send every task to the cloud. Then re-run the audit.

## cloud_role

**LEAK**: CI lower bound 0.995 > chance + margin 0.550.

750 samples in 736 groups; classes diagnostics 500, knowledge 250.

| Features | Dims | macro-F1 [95% CI] | All − this | Matches all |
|---|---|---|---|---|
| all | 195 | 0.998 [0.995, 1.000] | — | — |
| sizes only | 139 | 0.997 [0.993, 1.000] | +0.001 [-0.003, +0.006] | yes |
| timing only | 30 | 0.998 [0.995, 1.000] | +0.000 [+0.000, +0.000] | yes |
| counts and direction only | 26 | 0.897 [0.875, 0.919] | +0.102 [+0.079, +0.124] | no |
| first_request_bytes only | 1 | 1.000 [1.000, 1.000] | -0.002 [-0.005, +0.000] | yes |

A feature set matches all features when the upper bound of all − this is at most 0.05 (it is shown to be no more than that below all features).

Effect size 1.00 (share of the way from chance to perfect); severity high.

Permutation test (rf-light, 99 permutations, labels permuted by prompt group (736 groups): macro-F1 0.997 on the real labels): p = 0.010; permuted-label macro-F1 mean 0.499, max 0.561; CI-only verdicts of the shuffled rf-light (its interval alone, without a permutation test of its own): 0 LEAK, 71 NO LEAK, 28 INCONCLUSIVE.

- **one-cloud-front-end**: Each cloud agent has its own address and TLS server name, which tell an observer which agent served the task whatever the traffic's shape (this audit scores the shape alone). Put the cloud agents behind one front end, one address and server name, then re-run the audit to see whether the shape still gives the agent away.

## audit_null

**NO LEAK**: CI upper bound 0.275 <= chance + margin 0.300.

1000 samples in 982 groups; classes a 251, b 252, c 244, d 253.

| Features | Dims | macro-F1 [95% CI] | All − this | Matches all |
|---|---|---|---|---|
| all | 195 | 0.250 [0.222, 0.275] | — | — |
| sizes only | 139 | 0.266 [0.238, 0.292] | -0.016 [-0.041, +0.011] | yes |
| timing only | 30 | 0.251 [0.224, 0.277] | -0.001 [-0.036, +0.032] | yes |
| counts and direction only | 26 | 0.259 [0.230, 0.286] | -0.009 [-0.043, +0.027] | yes |
| first_request_bytes only | 1 | 0.222 [0.197, 0.247] | +0.028 [-0.008, +0.063] | no |

A feature set matches all features when the upper bound of all − this is at most 0.05 (it is shown to be no more than that below all features).

Effect size 0.00 (share of the way from chance to perfect); severity none.

Permutation test (rf-light, 99 permutations, labels permuted by prompt group (982 groups): macro-F1 0.262 on the real labels): p = 0.200; permuted-label macro-F1 mean 0.247, max 0.285; CI-only verdicts of the shuffled rf-light (its interval alone, without a permutation test of its own): 0 LEAK, 94 NO LEAK, 5 INCONCLUSIVE.

## Runtime

1432.6 s in all (collection 2.7 s, extraction 62.4 s, analysis 1367.5 s); peak memory 204 MB in the main process, up to 204 MB in each of 4 worker processes.

| Stage | Time (s) | Peak so far, main (MB) | Peak so far, one worker (MB) |
|---|---|---|---|
| collection | 2.7 | 133 | — |
| extraction | 62.4 | 195 | — |
| analysis:task_type | 384.7 | 204 | 202 |
| analysis:escalated | 265.6 | 204 | 204 |
| analysis:cloud_role | 256.4 | 204 | 204 |
| analysis:audit_null | 459.0 | 204 | 204 |
