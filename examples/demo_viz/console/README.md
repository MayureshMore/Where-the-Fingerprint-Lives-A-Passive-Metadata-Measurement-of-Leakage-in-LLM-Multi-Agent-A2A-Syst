# Demo console

`index.html` shows the paper 2 demo on one screen: on the left, the packets of the 40 padded example captures (`examples/c2_lan_padmax`, from `traces40.json`) as the upstream observer (V2) sees them, then their traces, the two verdicts and the CI gate; on the right, the terminal.
The terminal pane is a replay of a recorded run of `bash scripts/demo_paper2.sh` (64 s), with the report folder shown as `$OUT`; its step 0 (`ls`, `scripts/strip_payload.py --check`) is typed in from those commands' output and is not part of the script. Run the script to see it live.
Regenerate the packets with `python examples/demo_viz/console/extract_examples.py --repo . --out examples/demo_viz/console/traces40.json` (scapy; reads `examples/c2_lan` and `examples/c2_lan_padmax`, 80 captures). The verdict numbers are typed into `index.html` from `examples/expected/c2_lan_v2` and `c2_lan_padmax_v2`; regenerating does not change them.
Open it through a local server, since the page fetches `traces40.json`: `python -m http.server -d examples/demo_viz/console 8000`, then http://localhost:8000/ (opened as a file, the page cannot load the packets).
Keys: Enter or → next step, ← previous step, R replay the step, Space pause.
recorded_run.txt: the recorded output of scripts/demo_paper2.sh that the pane replays from step 1 on; the two input checks before it (ls, strip_payload.py --check) are typed in with their real output. The report folder is shown as $OUT.
