# Extending a2a-leakcheck

How to point [a2a-leakcheck](LEAKCHECK.md) at another agent framework, protocol, capture source or
vantage point, rule or attribute, and the test to add for each.

## A new agent framework

leakcheck needs only captures and sidecars, so any framework works if:

1. Each agent listens on its own port (or address). With one shared endpoint for all agents,
   role cannot be told apart by port, and the role attribute is meaningless.
2. Traces are captured one task at a time, with a filter on the agent ports and hosts, at a
   96-byte snaplen or less (`capture/recorder.py` does this), then stripped with
   `scripts/strip_payload.py` (or use `--strip`).
3. Each capture gets a sidecar with `agent_endpoints` and the labels. In this repo the
   collectors write them (`capture/automation.py`); for another framework, write the same JSON
   from its run log.

Then `python -m a2a_leakcheck run DIR --out OUT`. Nothing in the tool knows about A2A.

Test: a handful of its stripped captures with sidecars as a fixture, audited end to end as
`tests/test_examples.py` does for the examples.

## A new protocol

The features read packet sizes, times and direction from TCP headers. What to change for:

- **Another protocol over TCP+TLS** (HTTP/2, gRPC, WebSocket, MCP over HTTP): nothing for the
  features. If calls are multiplexed on one connection, the per-flow vectors describe connections
  rather than calls, which is still what an observer sees. Check that the first-request measure
  still picks out one request. leakcheck uses `first_request_seq` in `features/first_request.py`:
  in TCP sequence space, after the TLS handshake (ClientHello, then a client segment of at most
  100 B as the Finished), a request ends at the acknowledgment number of the first server data
  that acknowledges every client byte sent so far. That holds for any request–response protocol
  in which the server answers only once it has the whole request. A protocol that streams the
  request while the server already answers (bidirectional gRPC streams, WebSocket) needs its own
  end-of-request rule there.
- **Without TLS on TCP**: run with `--cleartext`, or put `"tls": false` in the sidecars. The first
  request is then measured from the first client byte (`first_request_seq(..., tls=False)`); with
  TLS assumed on a cleartext capture, the request itself would be skipped as the handshake and
  the first request would read 0 B. `scripts/evaluate_leakcheck.py` takes `--cleartext-arms`
  (the TLS control's cleartext arm by default).
- **QUIC or other UDP transports**: extend the packet readers to UDP
  (`FeatureExtractor._read_with_scapy` in `features/extractor.py` and `tcp_packets` in
  `features/kfp.py`), and give `first_request.py` a QUIC-aware handshake skip.

Add a fixture for the new case to `tests/test_leakcheck.py` (see `_trace`).

## A new capture source or vantage point

- **pcapng** (Wireshark's default): convert first, `editcap -F pcap in.pcapng out.pcap`.
- **Another link type**: add its link-header length to `_LINK_HDR` in `scripts/strip_payload.py`;
  the stripper, the header parser and the checks all use that table.
- **Ethernet or Wi-Fi captures** hold the hardware (MAC) addresses of the hosts on the link. No
  feature reads them, but they identify devices: before sharing captures, replace them with
  `python scripts/strip_payload.py --out STAGE --placeholder-macs DIR` (one placeholder per address,
  02:00:00:00:00:01, :02, ..., consistent across all files of one run), and check with
  `--check --placeholder-macs STAGE/DIR`.
- **Another capture point** (a mirrored switch port, a router): only the filter and the interface
  change. Limit the capture to the agent hosts and ports, as `PacketRecorder(hosts=...)` does.
- **Several observers on one capture.** An observer further out sees fewer agents: in C2 the
  building network (V1) sees the edge host's calls to the cloud agents and to the local ticket
  service, the upstream observer (V2) only the cloud calls. Rather than capture twice, list per
  view the agents it sees in every sidecar,

  ```json
  "agent_endpoints": {"diagnostics": "172.30.0.100:8101", "knowledge": "172.30.0.100:8102",
                      "ticket": "10.0.0.228:8105"},
  "vantages": {"v1": ["diagnostics", "knowledge", "ticket"], "v2": ["diagnostics", "knowledge"]}
  ```

  and run once per view with `--vantage v1` and `--vantage v2`. Only the flows of the endpoints in
  view are kept, before extraction. A trace with nothing in view stays in, with all-zero features
  and a first request of 0 B: a task the observer never sees is an observation too (in C2, a task
  answered on the edge host). The collector writes `vantages` (`scripts/collect_session.py
  --placement edge-cloud`); for another setup write it with the sidecars. A view needs no code.

Test: a fixture capture for the new source in `tests/test_leakcheck.py` (see `_trace`); for a
view, a case next to `test_upstream_view_keeps_tasks_it_cannot_see` in `tests/test_edge_cloud.py`.

## A new rule

Rules live in `a2a_leakcheck/rules.yaml`; pass another file with `--rules`. Each rule has an
`id`, a `when` mapping and a `hint`. Every rule whose `when` matches an attribute's facts adds
its hint, in file order; a matching rule with `final: true` ends the list for that attribute (use
it when the other hints would mislead, as padding advice would for whether a call happened at
all). A `when` value must equal the fact, or be a list containing it; dotted keys reach nested
facts.

```yaml
rules:
  - id: pad-task-inputs
    when: {verdict: LEAK, request_size_single_matches_all: true}
    hint: One request-size feature alone matches all features ... pad request bodies to buckets.
  - id: timing-on-workflow
    when: {verdict: LEAK, attribute: workflow, family_matches_all.timing: true}
    hint: ...
```

C2's rules key on the attribute, the observer view and the deployment's padding:

```yaml
  - id: hide-escalation
    when: {verdict: LEAK, attribute: escalated}
    final: true
    hint: Whether the edge called the cloud is visible ... cover traffic, or send every task to the cloud.
  - id: padding-not-enough-timing
    when: {verdict: LEAK, padded: true, top_family: timing}
    hint: The requests are padded, yet ... timing carries it: padding is not enough. Shape the response timing ...
```

A hint about an INCONCLUSIVE should say which side vetoed it, since the advice differs: more traces
narrow an interval that straddles, but do not by themselves settle a permutation test that contradicts
the interval:

```yaml
  - id: permutation-veto-no-leak
    when: {verdict: INCONCLUSIVE, vetoed_by: permutation test, interval_verdict: NO LEAK}
    hint: The interval alone is at or below chance + margin, but the permutation test finds a signal ...
  - id: inconclusive
    when: {verdict: INCONCLUSIVE, too_few_samples: false, vetoed_by: [interval, both]}
    hint: The interval straddles chance + margin: more traces will narrow it ...
```

Facts: `attribute`, `verdict`, `severity`, `top_family`, `top_family_matches_all`,
`request_size_single_matches_all`, `family_matches_all.<sizes|timing|counts_direction>`,
`too_few_samples`, `permutation_rejects` (the permutation test ran and p ≤ alpha), `interval_verdict`
(what the interval alone says), `vetoed_by` (for an INCONCLUSIVE, the side that kept it from LEAK or NO
LEAK: `interval`, `permutation test`, `both` or `minimum-sample check`; from the attribute's `decision`),
and three about the audit as a whole:
- `vantage`: the view audited;
- `padded`: every trace's sidecar has `pad_buckets`;
- `unpadded_in_view`: padded, and the view also sees endpoints missing from `padded_endpoints`.

These three come from the sidecars, and the report does not store them. A fact about an attribute
goes in `facts()` in `a2a_leakcheck/rules.py`; one about the audit as a whole goes in `context()`
there, which the `run` command fills from the traces. Add a test next to
`test_rules_file_is_configurable` or `test_c2_rules_timing_after_padding_and_local_posts`.

## A new attribute

A trace-level attribute is a sidecar key: `--attributes role,workflow,topology,model` reads
`model` from every sidecar. Traces without the key (or with an empty value) are left out of that
attribute only. C2 audits `task_type`, `escalated` (did the edge host call the cloud) and
`cloud_role` (which cloud agent served an escalated task; empty for tasks answered on the edge, so
it is scored on escalated tasks only).

A known non-leak makes a useful companion: a label drawn at random per prompt group, which no
traffic can predict. C2's sidecars carry one, `audit_null`
(`random.Random(f"{seed}:{prompt_group}").choice("abcd")`); audit it next to the real attributes
and it must not read LEAK.

To score a new attribute in the tool evaluation (`scripts/evaluate_leakcheck.py`), give it a fixed
random stream in `STREAMS` there, so adding it leaves the draws of the other attributes unchanged.

Test: a sidecar with the new key in a fixture (`tests/test_leakcheck.py`).
