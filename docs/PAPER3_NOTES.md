# Paper 3: questions paper 2 leaves open

Noted during paper 2's last review (Nov 28, 2026), for paper 3 and not run for paper 2. None of
them changes a paper 2 number or verdict.

1. **A paired analysis on C2B1M's shared prompts.** C2B1M's padded control ran on 250 of the 625
   items per class, on the same prompts as their shaped traces (docs/PREREG_C2B1M.md, "Interleaving"),
   so 500 prompts have a padded and a shaped trace each. The registered analysis audits each arm on
   its own, and the held-out pair reads LEAK 0.672 against INCONCLUSIVE 0.520 (p 0.050). A paired
   analysis on those 500 prompts (the same prompt in both arms, a paired bootstrap of the difference)
   would measure what the shaping removes directly, with the prompt held fixed.
2. **(host, port) bookkeeping in the lower layers.** a2a-leakcheck keys endpoints by host and port
   since 0.3.1, but the trace features and the first request (`features/`) still match connections on
   (client port, agent port) (`a2a_leakcheck/endpoints.py`, module docstring), and the collector maps
   agents on two hosts that share a port to one "a+b" entry (`a2a_leakcheck/collect.py`,
   `port_role`). Carry the full (client host, client port, agent host, agent port) through
   `features/connections.py` and its callers, so that a deployment with several agents on port 443
   behind different addresses never merges them.
3. **A multiplexed front end.** In C2 each cloud agent has its own port and the edge opens one
   TCP+TLS connection per call, so `escalated` and `cloud_role` leak by construction (paper 2 reports
   them as structural checks; rules `hide-escalation` and `one-cloud-front-end`). Put the cloud agents
   behind one front end (one address and TLS server name, calls multiplexed over a long-lived HTTP/2
   or HTTP/3 connection) and audit again: does the shape alone still tell the agents apart, and does
   the per-call connection still give away the escalation?
4. **A real cloud path.** C2's cloud is emulated on the local network (dummynet, 6 ms each way, sized
   to the measured connect time to the nearest public cloud region); D4 (C2B2) tested jitter and
   server load together, once. Audit a deployment whose cloud agents run in a public cloud region, over
   the real path, with the same task set, and compare its verdicts with C2's and D4's.
