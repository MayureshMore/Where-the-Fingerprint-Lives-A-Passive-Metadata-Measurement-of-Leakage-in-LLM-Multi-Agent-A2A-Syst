#!/usr/bin/env python3
"""
The packets of the 80 C2 example captures (examples/c2_lan and examples/c2_lan_padmax, 40 tasks each), in
the compact form the demo console (index.html) replays: traces40.json.

One entry per capture: arm ("plain" for c2_lan, "padded" for c2_lan_padmax), task type, the last six
characters of the run id, and every TCP packet to or from an agent endpoint its sidecar names, as
[t, agent, up, payload]:
  t        seconds from the capture's first such packet, 4 decimals
  agent    the first letter of the agent: "d" diagnostics, "k" knowledge, "t" ticket
  up       1 toward the agent, 0 from it
  payload  TCP payload bytes, from the IP and TCP headers (header-only captures give the same)
Then a summary per arm and task type at V2 (the ticket flows left out): bytes and data packets up and
down, and the duration, as (min, median, max).

    python examples/demo_viz/console/extract_examples.py --repo . --out examples/demo_viz/console/traces40.json
"""

from __future__ import annotations

import argparse
import glob
import json
from collections import Counter
from pathlib import Path

from scapy.all import IP, TCP, rdpcap

HERE = Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=str(HERE.parents[2]), help="repository root (default: this checkout)")
    ap.add_argument("--out", default=str(HERE / "traces40.json"), help="output JSON (default: next to this script)")
    a = ap.parse_args(argv)
    repo, out = a.repo, a.out
    res = []
    for arm in ['c2_lan', 'c2_lan_padmax']:
        for js in sorted(glob.glob(f'{repo}/examples/{arm}/*.json')):
            d = json.load(open(js)); ep = {v: k for k, v in d['agent_endpoints'].items()}
            pk = []
            for p in rdpcap(js[:-5] + '.pcap'):
                if IP not in p or TCP not in p: continue
                ip, t = p[IP], p[TCP]
                a_, b = f"{ip.src}:{t.sport}", f"{ip.dst}:{t.dport}"
                if a_ in ep: ag, up = ep[a_], 0
                elif b in ep: ag, up = ep[b], 1
                else: continue
                pk.append([float(p.time), ag[0], up, int(ip.len - ip.ihl*4 - t.dataofs*4)])
            if not pk: continue
            t0 = pk[0][0]
            res.append({'arm': 'padded' if arm.endswith('padmax') else 'plain', 'task': d['task_type'], 'id': d['run_id'][-6:],
                        'p': [[round(x[0]-t0, 4), x[1], x[2], x[3]] for x in pk]})
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    print(len(res), Counter((r['arm'], r['task']) for r in res))
    for arm in ['plain', 'padded']:
        for task in ['fault_diagnosis', 'sensor_analysis']:
            rs = [r for r in res if r['arm'] == arm and r['task'] == task]
            def stat(f): v = sorted(f(r) for r in rs); return (v[0], v[len(v)//2], v[-1])
            v2 = lambda r: [x for x in r['p'] if x[1] != 't']  # noqa: E731
            print(arm, task, 'upB', stat(lambda r: sum(x[3] for x in v2(r) if x[2])), 'dnB', stat(lambda r: sum(x[3] for x in v2(r) if not x[2])),
                  'upN', stat(lambda r: sum(1 for x in v2(r) if x[2] and x[3] > 0)), 'dnN', stat(lambda r: sum(1 for x in v2(r) if not x[2] and x[3] > 0)),
                  'dur', stat(lambda r: round(v2(r)[-1][0]-v2(r)[0][0], 2)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
