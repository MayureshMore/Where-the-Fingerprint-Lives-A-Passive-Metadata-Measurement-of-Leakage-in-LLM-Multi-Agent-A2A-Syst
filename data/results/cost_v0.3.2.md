# a2a-leakcheck 0.3.2: the audit's cost on the laptop and the Pi

Written by `scripts/measure_cost.py compare` from each run's `cost.json` and `report.json`. The audit: four attributes (task_type, escalated, cloud_role, audit_null) of D2's stored unpadded traces at V1 (C2's lan arm, 1,000 traces); stored traces only, nothing captured.

## Times

| Run | Workers | Wall clock | a2a-leakcheck's own total | CPU user + system | Largest process | Exit | Clean |
|---|---|---|---|---|---|---|---|
| laptop | 14 | **3 min 39.4 s** (219.4 s) | 218.1 s | 1518 + 30 s | 319 MiB | 0 | True |
| Raspberry Pi 5 | 4 | **23 min 55.4 s** (1435.4 s) | 1432.6 s | 4905 + 42 s | 204 MiB | 0 | True |

Wall clock: from the interpreter's start to its exit, a monotonic clock around the whole process. a2a-leakcheck's own total (`runtime.total_s`) starts after Python and the imports are up.

## Commands

laptop, with the checkout `p2-cost` at v0.3.2-safeiot (ae412600, clean True):

```
venv/bin/python scripts/measure_cost.py run --code ../p2-cost --jobs 14 --label laptop --out data/results/cost_v0.3.2/mac
```

which runs, in that checkout (OUT is the --out folder):

```
python -m a2a_leakcheck run data/raw_c2 --strip --vantage v1 --attributes task_type,escalated,cloud_role,audit_null --jobs 14 --label laptop --out OUT
```

Raspberry Pi 5, with the checkout `a2a-v032` at v0.3.2-safeiot (ae412600, clean True):

```
'~/a2a/venv-leakcheck/bin/python' '~/measure_cost.py' run --code . --jobs 4 --label 'Raspberry Pi 5' --out data/results/cost_v0.3.2/pi
```

which runs, in that checkout (OUT is the --out folder):

```
python -m a2a_leakcheck run data/raw_c2 --strip --vantage v1 --attributes task_type,escalated,cloud_role,audit_null --jobs 4 --label 'Raspberry Pi 5' --out OUT
```

## Hosts

| | laptop | Raspberry Pi 5 |
|---|---|---|
| Machine | Mac15,11 | Raspberry Pi 5 Model B Rev 1.1 |
| CPU | Apple M3 Max | Cortex-A76 |
| Cores | 14 (10 performance, 4 efficiency) | 4 |
| RAM | 36.0 GiB | 15.8 GiB |
| OS | macOS 27.0.1 (26A434), kernel 27.0.0, arm64 | Debian GNU/Linux 13 (trixie), kernel 6.18.60+rpt-rpi-2712, aarch64 |
| Python | 3.12.1 | 3.13.5 |
| numpy | 2.4.6 | 2.4.6 |
| scipy | 1.17.1 | 1.17.1 |
| scikit-learn | 1.9.0 | 1.9.0 |
| joblib | 1.5.3 | 1.5.3 |
| threadpoolctl | 3.6.0 | 3.6.0 |
| PyYAML | 6.0.3 | 6.0.3 |
| scapy | 2.7.0 | 2.7.0 |
| BLAS (numpy's build; loaded) | accelerate unknown | scipy-openblas 0.3.31.188.0 ; openblas 0.3.31.188.0 |
| Load average before (1, 5, 15 min) | 3.77, 8.01, 6.64 | 0.09, 0.06, 0.01 |
| Power | AC Power | — |
| SoC before → after | — | 51.6'C, throttled 0x0 → 64.2'C, throttled 0x0 |
| Started | 2026-12-01T15:47:09-0800 | 2026-12-01T19:04:25-0800 |
| Code | a2a-leakcheck 0.3.2, v0.3.2-safeiot = ae412600, clean True | a2a-leakcheck 0.3.2, v0.3.2-safeiot = ae412600, clean True |
| Package hash | `54f14870b1db02ed` | `54f14870b1db02ed` |
| Traces | 1000 pcaps, `95290c032716ae8b` | 1000 pcaps, `95290c032716ae8b` |
| measure_cost.py | `89d60bcea27c13c9` | `89d60bcea27c13c9` |

## Verdicts against the stored D2 report

Stored: `data/results/leakcheck/c2_lan_v1/report.json` (a2a-leakcheck 0.1.0, permutation by sample (before 0.3.0)). Its p-values come from the per-trace permutation of 0.1.0; 0.3.0 on permutes by prompt group, so the p-values are listed but are not expected to match it.

| Attribute | Stored | laptop | Raspberry Pi 5 | macro-F1 stored | macro-F1 laptop | macro-F1 Raspberry Pi 5 | p stored | p laptop | p Raspberry Pi 5 |
|---|---|---|---|---|---|---|---|---|---|
| task_type | LEAK | LEAK ✓ | LEAK ✓ | 0.9670 | 0.9670 | 0.9670 | 0.01 | 0.01 | 0.01 |
| escalated | LEAK | LEAK ✓ | LEAK ✓ | 1.0000 | 1.0000 | 1.0000 | 0.01 | 0.01 | 0.01 |
| cloud_role | LEAK | LEAK ✓ | LEAK ✓ | 0.9985 | 0.9985 | 0.9985 | 0.01 | 0.01 | 0.01 |
| audit_null | NO LEAK | NO LEAK ✓ | NO LEAK ✓ | 0.2500 | 0.2500 | 0.2500 | 0.07 | 0.08 | 0.20 |

- laptop: every verdict matches the stored report.
- Raspberry Pi 5: every verdict matches the stored report.

## laptop against Raspberry Pi 5

- Same tool code (package hash): True; same traces (hash): True; same measure_cost.py: True.
- Verdicts that differ: none.
- macro-F1 that differ: none.
- p-values that differ: audit_null 0.08 (laptop) against 0.20 (Raspberry Pi 5).
- Fields that differ: 17, every one in the permutation test's null model (16 under `validation.permutation`, 1 text fields that differ only in their numbers, 0 other).

| Field | laptop | Raspberry Pi 5 |
|---|---|---|
| `attributes.audit_null.decision.summary` | NO LEAK: the interval is at most chance + margin (upper bound 0.275 <= 0.300), and the permutation test finds no signal (p = 0.080 > 0.05) | NO LEAK: the interval is at most chance + margin (upper bound 0.275 <= 0.300), and the permutation test finds no signal (p = 0.200 > 0.05) |
| `attributes.audit_null.validation.permutation.null_max` | 0.2789 | 0.2850 |
| `attributes.audit_null.validation.permutation.null_mean` | 0.2469 | 0.2469 |
| `attributes.audit_null.validation.permutation.null_verdicts.INCONCLUSIVE` | 4 | 5 |
| `attributes.audit_null.validation.permutation.null_verdicts.NO LEAK` | 95 | 94 |
| `attributes.audit_null.validation.permutation.observed_macro_f1` | 0.2704 | 0.2616 |
| `attributes.audit_null.validation.permutation.p_value` | 0.0800 | 0.2000 |
| `attributes.cloud_role.validation.permutation.null_max` | 0.5692 | 0.5608 |
| `attributes.cloud_role.validation.permutation.null_mean` | 0.4993 | 0.4992 |
| `attributes.cloud_role.validation.permutation.null_verdicts.INCONCLUSIVE` | 30 | 28 |
| `attributes.cloud_role.validation.permutation.null_verdicts.NO LEAK` | 69 | 71 |
| `attributes.escalated.validation.permutation.null_max` | 0.5432 | 0.5480 |
| `attributes.escalated.validation.permutation.null_mean` | 0.4997 | 0.5002 |
| `attributes.task_type.validation.permutation.null_max` | 0.3033 | 0.3034 |
| `attributes.task_type.validation.permutation.null_mean` | 0.2490 | 0.2482 |
| `attributes.task_type.validation.permutation.null_verdicts.INCONCLUSIVE` | 6 | 7 |
| `attributes.task_type.validation.permutation.null_verdicts.NO LEAK` | 93 | 92 |

Package versions that differ: none.
