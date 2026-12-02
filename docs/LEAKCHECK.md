# a2a-leakcheck

Does the encrypted traffic of a multi-agent system reveal which agent does what (role), which
task is running (workflow), or how the agents are wired (topology)? `a2a_leakcheck` answers per
attribute with LEAK, NO LEAK or INCONCLUSIVE, from packet headers alone.

```bash
python -m a2a_leakcheck run CAPTURE_DIR --out REPORT_DIR [--html]
python -m a2a_leakcheck run CAPTURE_DIR --out REPORT_DIR --baseline LAST/report.json   # CI
python -m a2a_leakcheck run CAPTURE_DIR --out REPORT_DIR --baseline LAST/report.json --strict
python -m a2a_leakcheck diff NEW/report.json OLD/report.json
python -m a2a_leakcheck extract CAPTURE_DIR --out FEATURES_DIR      # stage 2 only: check and features
python -m a2a_leakcheck run FEATURES_DIR --out REPORT_DIR           # stage 3 on saved features
```

## Pipeline

| Stage | What it does | Code |
|---|---|---|
| Collection | reads a folder of header-only pcaps, each with a JSON label sidecar; refuses captures that still hold payload bytes (`--strip` analyses header-only copies instead) | `collect.py` |
| Extraction | the repository's header-only features: a 195-dim vector per trace, a 35-dim vector per agent per trace, and the size of the first request that reaches an agent; only from the TCP connections each capture opens itself (the tail of an earlier trace's connections is dropped; `--legacy-all-connections` keeps it) | `extract.py`, `features/` |
| Analysis | per attribute, out-of-fold predictions from 5-fold `StratifiedGroupKFold` (a group of traces sharing a prompt is never split), GBT by default (the repository's, with the leaf size lowered on training folds under 2 × 20 samples per class, where 20 per leaf allows no split); macro-F1 with a 95% cluster-bootstrap CI over groups | `analyze.py` |
| Detection | chance = 1/k classes. **LEAK** if the CI lower bound is above chance + margin; **NO LEAK** if the CI upper bound is at most chance + margin; **INCONCLUSIVE** otherwise. `--margin`, default 0.05 | `analyze.py` |
| Validation | minimum-sample check (each class needs `--min-per-class` samples, default 20, in at least as many groups as folds; else INCONCLUSIVE). Label-permutation test: the same CV on `--permutations` permutations of the labels (default 99, so p can reach 0.01). `--perm-unit group` (default since 0.3.0) respects the prompt groups: where each group has one label, the groups' labels are permuted across the groups (every group keeps one label and each class its number of groups); where labels vary inside a group (role samples), they are permuted within the group, since swapping whole label sequences between groups would leave every agent's role in place. Permutation i has its own seed (seed, 7, i). `--perm-unit sample` permutes over the samples from one stream, as 0.1.x did (to reproduce earlier reports). `--perm-max N` adds permutations up to N when p after the first R is in [0.02, 0.20] (off by default). The permutations are scored with `--null-model` (default `rf-light`, a 100-tree random forest); that model also scores the real labels, so the p-value is exact for it, and a weaker null model only makes the test more conservative. A LEAK whose p-value exceeds `--alpha` (0.05) becomes INCONCLUSIVE, and so does a NO LEAK whose p-value is at most `--alpha` (the two models disagree). Each attribute's `decision` (from 0.3.2) records what the interval alone says, what the permutation test says (signal, no signal, not run) and, for an INCONCLUSIVE, which side vetoed it (`vetoed_by`: `interval` when the interval straddles chance + margin and the test finds no signal, `permutation test` when the test contradicts what the interval alone says, `both` when the interval straddles and the test finds a signal, or `minimum-sample check`). Each permuted run also gets a CI-only verdict, the null model's interval alone without a permutation test of its own; the share of those that read LEAK is `false_positive_rate`, shown as "CI-only LEAKs of the shuffled rf-light". It is not the tool's false-positive rate: a tool LEAK also needs the permutation test | `analyze.py` |
| Prioritization | effect size = (macro-F1 − chance) / (1 − chance); severity high ≥ 0.6, medium ≥ 0.3, else low (thresholds in `rules.yaml`) | `analyze.py` |
| Attribution | the same CV on each feature family alone (sizes; timing; counts and direction) and on one request-size feature alone, each paired against all features over the same folds and bootstrap resamples. A family **matches all features** when the upper bound of the paired 95% CI of macro-F1(all) − macro-F1(family) is at most `--match-margin` (default 0.05): it is shown to be at most that much below all features (non-inferiority). `no_detected_deficit` keeps 0.1.x's weaker rule (lower bound ≤ 0: no deficit detected, which an imprecise estimate passes) | `analyze.py` |
| Report | `report.json` (everything), `report.md`, `report.html` with `--html`; mitigation hints from `rules.yaml`; runtime per stage and peak memory | `report.py`, `rules.py` |
| Repeat | `--baseline` (or `diff`) first checks that the two reports are comparable, then compares verdicts: `new_leaks` (LEAK now, not LEAK before), `needs_review` (LEAK before, INCONCLUSIVE or missing now), `resolved` (LEAK before, NO LEAK now) and every change | `report.py` |
| Policy | the report's `status` keeps "audit completed" apart from "release policy satisfied": which checks were asked for (`--baseline`, `--fail-on-leak`, `--strict`, `--require`), which failed, the exit code, and what is left for review | `report.py` |

All cross-validations of an attribute (the model on all features, on each family, on the single
feature, and the permutations) run in parallel worker processes: `--jobs` (default one per core).

`leakcheck extract` runs collection and extraction alone and writes `features.npz` (the feature arrays)
and `features.json` (per trace its group, labels and topology; the collection and extraction
summaries; the feature schema version). `leakcheck run` on that folder analyses it and gives the same
report as a run on the captures; it refuses options that would need another extraction (another
`--vantage`, `--keep-retransmissions`, ...) or attributes that were not extracted.

### Exit codes and the release policy

| Code | Meaning |
|---|---|
| 0 | the audit completed and the release policy, if one was given, is satisfied |
| 1 | error (no usable capture, a capture with payload bytes without `--strip`, bad options) |
| 2 | any LEAK, with `--fail-on-leak` |
| 3 | an attribute that is LEAK now and was not LEAK in the baseline (`--baseline`, `diff`) |
| 4 | the baseline is not comparable, so no verdict was compared (`--baseline`, `diff`) |
| 5 | `--strict`: an attribute is INCONCLUSIVE, or traces are unexpectedly empty at the view (0.3.2 on); `--require A,B`: A or B is missing or INCONCLUSIVE |

When several apply, the run exits with the first of 4, 3, 2, 5. Codes 0 to 3 mean what they meant in
0.1.x; 4 and 5 are new in 0.2.0. In 0.3.2, exit 4 also checks the feature set and the view's
definition, and `--strict` also fails on traces unexpectedly empty at the view. Without any of these options the run exits 0 whatever the verdicts:
the report's header then says "Release policy: none configured". With options, it says whether the
policy is satisfied and, if not, why. Either way it lists what is left for review: every
INCONCLUSIVE, with the side that vetoed it ("INCONCLUSIVE, vetoed by the permutation test"); a LEAK
in the baseline that is now INCONCLUSIVE or missing; and, from 0.3.2, traces unexpectedly empty at
the view (an entry with `check: capture` and no attribute). Expected silence is not listed.

**Comparable reports.** Before comparing verdicts, `--baseline` and `diff` check that both reports use
the same verdict rule (`margin`, `alpha`, `permutations`, `null_model`, `model`, `folds`, `n_boot`,
`min_per_class`), the same observer view (`--vantage`, and from 0.3.2 its definition: the agents the
sidecars' `vantages` list for it, `input.vantage_roles`, compared when both reports record it), the
same features (schema version, vector sizes, own-connection measurement, retransmissions, cleartext,
and from 0.3.2 the feature set: `input.feature_set`, all features or one family alone as
`scripts/b1_audits.py --feature-sets timing` writes it; a report that does not record it used all
features) and, for every attribute in both, the same class set and topology (`--role-within`). If any differs, nothing is compared: the run exits 4
and the report and the terminal name each differing field with both values. The seed, `--jobs` and
the rules file are not compared, as they do not change what a verdict means. Reports from 0.1.x,
which do not record the feature schema, count as schema 1 when their vectors have its sizes (195
trace, 35 role dimensions).

**Review, not failure.** By default INCONCLUSIVE never fails a run, with or without a baseline.
Against a baseline, a LEAK that is now INCONCLUSIVE, or that is missing from the new report, is
listed under `needs_review` (reason `inconclusive` or `missing`), with a "Needs review" line in
`report.md` and on the terminal. It does not count as resolved: the audit no longer shows the leak
but has not shown it gone. Only a LEAK that is now NO LEAK is listed under `resolved`. A missing
attribute that was not LEAK is listed among the changes (after: `absent`). To make an INCONCLUSIVE
fail a release, add `--strict` (every attribute) or `--require ATTR,...` (the listed ones, which must
also be present).

## Input

One `NAME.pcap` and one `NAME.json` per trace. The sidecar fields read:

| Field | Use |
|---|---|
| `agent_endpoints` | `{"executor": "10.0.0.2:8101", ...}`: each agent's host and port (required; see below) |
| `escalated`, `cloud_role` | edge-cloud sidecars: whether the edge called a cloud agent (`yes`/`no`) and which one; with `--vantage`, they tell an expected empty trace from an unexpected one (below) |
| `workflow_class` or `workflow`, `topology` | labels for those attributes |
| any other key | a label, if named in `--attributes` |
| `prompt_group`, else `input_prompt` | grouping key (the prompt's hash); without either, every trace is its own group, and the report says so under `collection.group_source` |
| `success: false` | the trace is skipped |
| `tls: false` | a capture without TLS: the first request is measured from the first client byte (or `--cleartext` for every trace) |

Captures are classic pcap (not pcapng) with link type BSD loopback, Ethernet, raw IP or Linux
cooked. A packet *to* an agent port is a request, one *from* it a response; ports are never
features.

An endpoint is a host and a port (since 0.3.1; before, the port alone). A packet on an agent port
counts only if its server side, the destination of a request or the source of a response, is that
agent's host; another host's traffic on the same port is dropped before feature extraction, into a
filtered copy, and the report's collection section counts it (`other_host_packets`). Two agents on
different hosts may share a port, such as 443: each keeps its own role samples. Loopback is one
host (127.0.0.1, ::1 and `localhost` match each other), and a host that is not an IP address is
matched by its port alone. A sidecar that gives two agents one address, or a port both with and
without a host, is skipped with the reason. On every collection of papers 1 and 2 (16,691 traces with
sidecars) no packet is dropped, and on paper 2's (C2, C2B1, C2B1X and C2B3 at both views, the TLS
control, the examples: 21 feature sets) the features are those of 0.3.0, bit for bit.

### Agents the capture does not see

A vantage point may see only some agents. At a gateway between the orchestrator's host and the
specialists' host only the orchestrator's calls cross the link (star: three agents; chain: the
executor; mesh: executor and retriever), and calls between specialists never appear. Keep every
agent in `agent_endpoints`: an agent with no traffic in a capture gives no role sample there, so
the role classes follow what the capture shows and can be unbalanced. The minimum-sample check
applies to each class. The report's collection section lists, per topology, in how many traces
each agent carries traffic (`collection.visible_agents`).

When the agents seen differ by topology, the pooled role score can partly reflect the topology:
at the gateway the validator appears only in star traces, so "validator" can be predicted from
"this is a star trace". The report says so under role. `--role-within star` also scores role on
the star traces alone (attribute `role_within_star`, with its own verdict, permutation test and
hints), next to the pooled score; within one topology the score cannot come from telling the
topologies apart. Give several topologies comma-separated. On the gateway view of the TLS
control's TLS arm (`scripts/make_gateway_view.py`), pooled role reads LEAK at 0.955 [0.939,
0.969] and role within star LEAK at 0.988 [0.976, 0.998], p = 0.01 for both.

### Observer views (`--vantage`)

One capture can stand for several observers. A sidecar may list, per view, the endpoints that
observer sees (`"vantages": {"v1": ["diagnostics", "knowledge", "ticket"], "v2": ["diagnostics",
"knowledge"]}`, written by `scripts/collect_session.py --placement edge-cloud`), and
`--vantage v2` keeps only those endpoints' flows before feature extraction. A trace in which the
view sees nothing stays in the analysis with all-zero features and a first-request size of 0:
at C2's upstream view every task answered on the gateway looks like that, and that the observer
sees no traffic is what it learns. The report says how many traces were empty, in two counts:
*expected silent*, when the sidecar says the task was not escalated and the view sees only cloud
agents (the agents the collection's sidecars name as `cloud_role`), and *unexpectedly empty*, when
it says the task called the cloud or says nothing either way, so the capture or its filter may have
missed the traffic (`extraction.empty_expected_silent`, `.empty_unexpected` and the first 20 run ids
in `.empty_unexpected_runs`). Any unexpectedly empty trace is listed for review in the report's
header with the first run ids, and fails the run under `--strict` (exit 5); expected silence is
neither. Trace attributes
missing from some sidecars (C2's `cloud_role`, set only for escalated tasks) are scored on the
traces that have them.

## Reading a verdict

- **LEAK** says an observer does better than chance + margin, with 95% confidence, and the
  permutation test agrees. "Carried by" names what is enough on its own: one request-size
  feature, or a family that alone matches all features (at most `--match-margin` below them, with
  95% confidence). Without "(alone matches all)" the top family is the best single family but is
  not shown to carry the leak alone.
- **NO LEAK** says the observer, with these features and this much data, stays within the margin
  of chance. It is not a proof that no other attack would work.
- **INCONCLUSIVE** says to collect more data, or that the two sides disagree. The report names the
  side that vetoed it. *The interval*: the CI straddles chance + margin. *The permutation test*: the
  interval alone says LEAK and the test finds no signal, or the interval alone says NO LEAK and the
  test finds one (C2B1M's held-out pair at V2: upper bound 0.547 <= 0.550, p = 0.050), so the
  report's hint is `permutation-veto-no-leak` or `permutation-veto-leak`, not the interval's. *Both*:
  the interval straddles and the test finds a signal. Most INCONCLUSIVEs on attributes that do not
  leak come from the interval: the CI's upper bound crosses chance + margin. Its half-width shrinks as 1/√n, so an attribute labelled on fewer
  samples draws more of them (C2's cloud_role, labelled on the 750 escalated traces only: 28 of
  120 permuted draws against 9–13 for the attributes with 1,000; paper 2 round 2, A11).

Two settings of the permutation test are worth changing for a purpose; the defaults (`rf-light`,
99 permutations) stay:

- `--null-model gbt` when reports from different machines are compared (a `--baseline` made on
  another platform, or the Pi against the Mac): the light forest's fit differs across platforms and
  moves p with it (C2 lan V1 audit_null: 0.20 on the Pi, 0.08 on the Mac with 0.3.2, `cost_v0.3.2.md`;
  0.22 and 0.07 with 0.1.0), while the GBT gave the same value at every stage on both. Each test
  takes 6 to 10 times as long on the Mac and 40 times on a Pi.
- `--perm-max 999` when the exact p near 0.05 matters: it extends only p-values in [0.02, 0.20]
  after the first 99. In round 2 it extended 10 of 42 tests, changed no verdict, and made the tests
  it extended 5 to 9 times as long.

A p-value also moves with the seed (C2 lan V1 audit_null: 0.07 to 0.89 over seeds 42–51 with one
data set), so compare reports made with the same `--seed`.

The verdict only covers what the captures contain: one deployment, one vantage point, one
period. Re-run when any of them changes; `--baseline` makes that a CI step. A role verdict holds
for the topologies in the captures; a role profile need not transfer to another topology. After a
mitigation (padding, timing shaping), re-run the audit on the changed deployment: other features
can still carry the leak.

## On a Raspberry Pi

The audit needs only `requirements-leakcheck.txt` (Python 3.11+): numpy, SciPy, scikit-learn,
joblib, threadpoolctl, PyYAML and scapy, at the versions in `requirements-lock.txt`. PyTorch is
not needed (`models/` and `evaluation/` import their deep-model code lazily).

### Measuring the cost

Paper 2's cost figures come from `scripts/measure_cost.py`, run the same way on the laptop and the
Pi. It times the paper's four-attribute audit of D2's stored unpadded traces at V1 (C2's lan arm,
`data/raw_c2`, 1,000 traces; nothing is captured) from a clean checkout at the release tag:

- `run` stops (exit 2) unless the a2a-leakcheck it runs is 0.3.2 and is that checkout's own package.
  It then writes `cost.json` beside the audit's report: the wall-clock time of the whole process, CPU
  time, the largest single process, the host (machine, CPU, RAM, OS, Python, the analysis packages
  and their BLAS, the load before the run; on the Pi the SoC temperature and throttling before and
  after), the checkout's commit, tag and cleanliness, and hashes of the package, the traces and the
  script.
- `compare` checks each run's verdicts against the stored D2 report and sets the runs against each
  other: every field `scripts/compare_reports.py` compares, the verdicts and p-values that differ, and
  whether every difference lies in the permutation test's null model.

The script uses only the standard library, so the Pi's leakcheck venv runs it. With the Pi's agents
and model server stopped:

```bash
# on the Mac: a clean worktree at the tag, with the stored traces linked into it
git worktree add --detach ../p2-cost v0.3.2-safeiot
ln -s "../../$(basename "$PWD")/data/raw_c2" ../p2-cost/data/raw_c2
venv/bin/python scripts/measure_cost.py run --code ../p2-cost --jobs 14 --label laptop \
    --out data/results/cost_v0.3.2/mac

# on the Pi: a clean clone at the tag (REPO is this repository's URL), so the report records its commit
git clone --depth 1 --branch v0.3.2-safeiot "$REPO" ~/a2a-v032

# on the Mac: the stored traces and the script to the Pi (address and login in configs/c2_network.conf)
. configs/c2_network.conf
rsync -a data/raw_c2 "$C2_PI_USER@${C2_PI}:a2a-v032/data/"
scp scripts/measure_cost.py "$C2_PI_USER@${C2_PI}:measure_cost.py"

# on the Pi, in tmux, with the agents and Ollama stopped (sudo systemctl stop ollama); --check first
cd ~/a2a-v032 && ~/a2a/venv-leakcheck/bin/python ~/measure_cost.py run --code . --jobs 4 \
    --label "Raspberry Pi 5" --out data/results/cost_v0.3.2/pi

# on the Mac: the Pi's results back, then the comparison (writes cost_v0.3.2.json and .md)
scp -r "$C2_PI_USER@${C2_PI}:a2a-v032/data/results/cost_v0.3.2/pi" data/results/cost_v0.3.2/
venv/bin/python scripts/measure_cost.py compare --stored data/results/leakcheck/c2_lan_v1/report.json \
    data/results/cost_v0.3.2/mac data/results/cost_v0.3.2/pi --out data/results/cost_v0.3.2.md
```

The result (Dec 1, 2026), in [`cost_v0.3.2.md`](../data/results/cost_v0.3.2.md): 3 min 39 s
(219.4 s) on the laptop (M3 Max, 14 workers) and 23 min 55 s (1,435.4 s) on the Raspberry Pi 5
(4 workers, not throttled). Both runs used a2a-leakcheck 0.3.2 from a clean checkout at
`v0.3.2-safeiot`, with the same package hash, traces and script. Both give the stored report's
verdicts (LEAK, LEAK, LEAK, NO LEAK) and the same macro-F1 on all four attributes. They differ
only in the permutation test's null model: 17 fields, 16 under `validation.permutation` and one
decision summary that quotes p. Among them, one p moves: audit_null's, 0.08 on the laptop and 0.20
on the Pi.

### Earlier records

Before Dec 1 the cost came from two other runs, which stay in the repository. The laptop's 230 s
was a2a-leakcheck 0.3.0's own total (`data/results/leakcheck/c2_lan_v1_v030_cost/report.json`,
`runtime.total_s`).
The Pi's 26 min 38 s was 0.1.0 under GNU time (`data/results/leakcheck_pi/`), from an rsync copy of the
code with the Pi's agents stopped:

```bash
# on the Mac: code (as in LAN_SETUP.md), the commit it is, and the captures; the Pi's address and
# login user come from configs/c2_network.conf
. configs/c2_network.conf
git rev-parse HEAD > COMMIT
rsync -a --exclude data --exclude venv --exclude 'venv-*' --exclude .git --exclude dist ./ "$C2_PI_USER@${C2_PI}:a2a/"
rm COMMIT
rsync -a data/raw_c2 "$C2_PI_USER@${C2_PI}:a2a/data/"
rsync -aR data/results/leakcheck/c2_lan_v1 "$C2_PI_USER@${C2_PI}:a2a/"      # the Mac's report

# on the Pi
sudo apt install -y time                        # GNU time, for -v
cd ~/a2a && python3 -m venv venv-leakcheck && venv-leakcheck/bin/pip install -r requirements-leakcheck.txt
mkdir -p data/results/leakcheck_pi
{ cat /proc/device-tree/model; echo; nproc; free -m; python3 --version; du -sh venv-leakcheck; } \
    > data/results/leakcheck_pi/machine_c2.txt
/usr/bin/time -v -o data/results/leakcheck_pi/time_c2_lan_v1.txt \
    venv-leakcheck/bin/python -m a2a_leakcheck run data/raw_c2 --strip --vantage v1 \
    --attributes task_type,escalated,cloud_role,audit_null --jobs 4 --out data/results/leakcheck_pi/c2_lan_v1
```

`time_c2_lan_v1.txt` gives the wall-clock time, CPU time and the maximum resident set size of the
largest single process, main or worker (GNU time does not add the workers up); the report's runtime
section gives the time per stage and the peak memory of the main process and of one worker after each
stage. `scripts/compare_reports.py` sets the Pi's report against the Mac's
(`compare_c2_lan_v1.txt`): every GBT number agreed; the permutation test's p-values did not (audit_null
0.22 on the Pi, 0.07 on the Mac, permuting by trace as 0.1.0 does). The light random forest that scores
the test already differs on the real labels (macro-F1 0.2616 on the Pi, 0.2704 on the Mac);
`scripts/pvalue_diagnostics.py` traces it stage by stage (paper 2 round 2).
The rsync copy has no `.git`, so its reports say `git_commit: null`; `COMMIT` names the commit for the
diagnostics.

## Extending

Another agent framework, protocol, capture source, rule or attribute: [EXTENDING.md](EXTENDING.md).
