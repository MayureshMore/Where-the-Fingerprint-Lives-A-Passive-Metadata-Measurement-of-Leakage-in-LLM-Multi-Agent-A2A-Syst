#!/usr/bin/env python3
"""
The audit's cost (paper 2, section 6), measured the same way on every machine: the four-attribute
a2a-leakcheck audit of D2's stored unpadded traces at V1 (C2's lan arm, data/raw_c2, 1,000 traces),
with a given number of workers. It reads stored traces only; nothing is captured.

run      Times one audit and writes OUT/cost.json beside the audit's own report (OUT/report.*).
         - The a2a_leakcheck that CODE imports must be --expect-version (default 0.3.2) and must be
           CODE's own package, or nothing runs (exit 2).
         - The code: CODE's commit and tag, whether it is clean (as a2a-leakcheck decides: changes
           under data/ and examples/expected/ do not count), and a hash of the package's files, so
           two machines can be shown to have run the same code.
         - The traces: how many captures, and a hash over every file's name and contents.
         - The host: machine, CPU and cores, RAM, OS, Python, the analysis packages and their BLAS,
           and the load average before the run; on macOS the power source; on a Raspberry Pi the SoC
           temperature and throttling flags before and after.
         - The audit, run from CODE with this interpreter:
               python -m a2a_leakcheck run TRACES --strip --vantage v1 \\
                   --attributes task_type,escalated,cloud_role,audit_null --jobs N --label L --out OUT
           TRACES is passed as given and read from CODE, so keep it relative (data/raw_c2, a link to
           the stored traces): the report then holds no home path.
         - Wall-clock time from the interpreter's start to its exit (a monotonic clock), CPU time and
           the largest resident set of any one process (main or worker).
         --check stops after the checks and prints them, without running the audit.
         An existing OUT is never written over.
compare  Checks the runs against the stored D2 report (the paper's record of this audit) and against
         each other, and writes OUT.json and OUT.md:
         - each run's verdict per attribute against the stored report's;
         - the first run against each other run: every field scripts/compare_reports.py compares, the
           verdicts and p-values that differ, and whether every difference lies in the permutation
           test's null model (validation.permutation, and text that differs only in its numbers);
         - both times, the exact commands, the hosts, and the code and trace hashes.

    python scripts/measure_cost.py run --code ../p2-cost --traces data/raw_c2 --jobs 14 \\
        --label "laptop" --out data/results/cost_v0.3.2/mac
    python scripts/measure_cost.py compare --stored data/results/leakcheck/c2_lan_v1/report.json \\
        data/results/cost_v0.3.2/mac data/results/cost_v0.3.2/pi --out data/results/cost_v0.3.2

Standard library only; Python 3.11 or later; macOS and Linux.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import resource
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATTRIBUTES = "task_type,escalated,cloud_role,audit_null"
PACKAGES = ("numpy", "scipy", "scikit-learn", "joblib", "threadpoolctl", "PyYAML", "scapy")
HOME = str(Path.home())


def _home(s: str) -> str:
    """A recorded string with the home folder written as ~ (no home paths in committed files)."""
    return s.replace(HOME, "~") if HOME and HOME != "/" else s


def _where(p: str) -> str:
    """A path as typed from the current folder when it lies below it, else with the home folder as ~."""
    rel = os.path.relpath(p)
    return rel if not rel.startswith("..") else _home(os.path.abspath(p))


def _out(*cmd: str, cwd: str | None = None) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def tree_hash(root: Path, skip=lambda p: False) -> dict:
    """sha256 over every file's path (relative to root) and contents, in sorted order."""
    h, n = hashlib.sha256(), 0
    files = sorted(p for p in root.rglob("*") if p.is_file() and not skip(p))
    for p in files:
        rel = p.relative_to(root).as_posix()
        h.update(rel.encode() + b"\0" + hashlib.sha256(p.read_bytes()).hexdigest().encode() + b"\n")
        n += 1
    return {"files": n, "sha256": h.hexdigest()}


def code_info(code: Path, expect: str) -> dict:
    probe = _out(sys.executable, "-c", "import a2a_leakcheck as m, json; "
                 "print(json.dumps({'version': m.__version__, 'file': m.__file__}))", cwd=str(code))
    info = json.loads(probe) if probe.startswith("{") else {"version": None, "file": None}
    pkg = (code / "a2a_leakcheck").resolve()
    info["own_package"] = bool(info["file"]) and Path(info["file"]).resolve().parent == pkg
    info["file"] = (Path(info["file"]).resolve().relative_to(code).as_posix() if info["own_package"]
                    else _home(info["file"] or ""))
    info["checkout"] = code.name                       # the folder's name only: no home path is recorded
    info["expected_version"] = expect
    info["package_hash"] = tree_hash(pkg, lambda p: "__pycache__" in p.parts or p.suffix == ".pyc") if pkg.is_dir() else None
    commit = _out("git", "rev-parse", "HEAD", cwd=str(code)) if (code / ".git").exists() else ""
    info["commit"] = commit or None
    info["tag"] = (_out("git", "describe", "--tags", "--exact-match", cwd=str(code)) or None) if commit else None
    if commit:   # the same rule as a2a_leakcheck.cli._git()
        dirty = _out("git", "status", "--porcelain", "--", ".", ":(exclude)data", ":(exclude)examples/expected",
                     cwd=str(code))
        info["clean"] = not dirty
    else:
        info["clean"] = None
    return info


def _sysctl(name: str) -> str:
    return _out("sysctl", "-n", name)


def _pi_state() -> dict | None:
    if not Path("/proc/device-tree/model").exists() or not _out("sh", "-c", "command -v vcgencmd"):
        return None
    return {"temp": _out("vcgencmd", "measure_temp").replace("temp=", ""),
            "throttled": _out("vcgencmd", "get_throttled").replace("throttled=", "")}


def host_info() -> dict:
    h: dict = {"system": platform.system(), "kernel": platform.release(), "arch": platform.machine(),
               "python": platform.python_version(), "python_implementation": platform.python_implementation(),
               "logical_cpus": os.cpu_count(), "load_average_before": [round(x, 2) for x in os.getloadavg()]}
    if sys.platform == "darwin":
        h["machine"] = _sysctl("hw.model")
        h["cpu"] = _sysctl("machdep.cpu.brand_string")
        h["physical_cores"] = int(_sysctl("hw.physicalcpu") or 0)
        perf, eff = _sysctl("hw.perflevel0.physicalcpu"), _sysctl("hw.perflevel1.physicalcpu")
        if perf:
            h["performance_cores"], h["efficiency_cores"] = int(perf), int(eff or 0)
        h["ram_bytes"] = int(_sysctl("hw.memsize") or 0)
        h["os"] = f"macOS {_out('sw_vers', '-productVersion')} ({_out('sw_vers', '-buildVersion')})"
        batt = _out("pmset", "-g", "batt")
        h["power"] = batt.splitlines()[0].replace("Now drawing from ", "").strip("'") if batt else None
        lpm = re.search(r"lowpowermode\s+(\d)", _out("pmset", "-g"))
        h["low_power_mode"] = None if lpm is None else lpm.group(1) == "1"
    else:
        model = Path("/proc/device-tree/model")
        h["machine"] = model.read_text().strip("\0\n ") if model.exists() else None
        lscpu = _out("lscpu")
        m = re.search(r"^Model name:\s*(.+)$", lscpu, re.M)
        h["cpu"] = m.group(1).strip() if m else platform.processor() or None
        h["physical_cores"] = os.cpu_count()
        mem = re.search(r"^MemTotal:\s*(\d+) kB", Path("/proc/meminfo").read_text(), re.M)
        h["ram_bytes"] = int(mem.group(1)) * 1024 if mem else None
        osr = Path("/etc/os-release")
        m = re.search(r'^PRETTY_NAME="?([^"\n]+)', osr.read_text(), re.M) if osr.exists() else None
        h["os"] = m.group(1) if m else platform.platform()
        h["pi_before"] = _pi_state()
    h["ram_gib"] = round(h["ram_bytes"] / 2**30, 1) if h.get("ram_bytes") else None
    probe = _out(sys.executable, "-c", (
        "import json, importlib.metadata as md\n"
        f"v = {{}}\nfor p in {list(PACKAGES)!r}:\n"
        "    try: v[p] = md.version(p)\n    except Exception: v[p] = None\n"
        "try:\n    import numpy, threadpoolctl\n"
        "    b = [{k: i.get(k) for k in ('user_api', 'internal_api', 'version', 'num_threads')} "
        "for i in threadpoolctl.threadpool_info()]\nexcept Exception:\n    b = None\n"
        "try:\n    import numpy\n    nb = numpy.show_config(mode='dicts')['Build Dependencies']['blas']\n"
        "    nb = {k: nb.get(k) for k in ('name', 'version')}\nexcept Exception:\n    nb = None\n"
        "print(json.dumps({'packages': v, 'threadpools': b, 'numpy_blas': nb}))"))
    h.update(json.loads(probe) if probe.startswith("{") else {"packages": None, "threadpools": None})
    return h


def run(a: argparse.Namespace) -> int:
    code, out = Path(a.code).resolve(), Path(a.out).resolve()
    traces = code / a.traces
    if out.exists() and not a.check:
        print(f"stop: {out} exists; an earlier measurement is never written over", file=sys.stderr)
        return 2
    info = code_info(code, a.expect_version)
    problems = []
    if info["version"] != a.expect_version:
        problems.append(f"a2a_leakcheck in {_home(str(code))} is {info['version']}, not {a.expect_version}")
    if not info["own_package"]:
        problems.append(f"the a2a_leakcheck this interpreter imports from {_home(str(code))} is {info['file']}, "
                        "not that checkout's own package")
    if not traces.is_dir():
        problems.append(f"no traces at {_home(str(traces))}")
    tr = tree_hash(traces) if traces.is_dir() else None
    if tr:
        tr["pcaps"] = sum(1 for _ in traces.glob("*.pcap"))
        tr["path"] = a.traces
    cmd = [sys.executable, "-m", "a2a_leakcheck", "run", a.traces, "--strip", "--vantage", "v1",
           "--attributes", ATTRIBUTES, "--jobs", str(a.jobs), "--label", a.label, "--out", str(out)]
    shown = ["python", *cmd[1:-1], "OUT"]             # OUT: the --out folder
    print(f"code      {_home(str(code))}: a2a_leakcheck {info['version']} ({'its own' if info['own_package'] else 'NOT its own'}"
          f" package), commit {info['commit'] or '-'}, tag {info['tag'] or '-'}, clean {info['clean']}")
    print(f"          package hash {info['package_hash']['sha256'] if info['package_hash'] else '-'}")
    if tr:
        print(f"traces    {a.traces}: {tr['pcaps']} pcaps, {tr['files']} files, sha256 {tr['sha256']}")
    print(f"command   (in {_home(str(code))}) {shlex.join(shown)}")
    if problems:
        for p in problems:
            print(f"stop: {p}", file=sys.stderr)
        return 2
    if info["clean"] is not True:
        print("note: the checkout is not a clean git checkout; the report will not say clean: true")
    if a.check:
        print("checks passed; --check: the audit was not run")
        return 0
    host = host_info()
    print(f"host      {host.get('machine')}, {host.get('cpu')}, {host.get('logical_cpus')} CPUs, "
          f"{host.get('ram_gib')} GiB, {host.get('os')}, Python {host['python']}")
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(code))
    wall = time.perf_counter() - t0
    ended = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    maxrss_kib = ru.ru_maxrss / 1024 if sys.platform == "darwin" else ru.ru_maxrss   # bytes on macOS, KiB on Linux
    if sys.platform != "darwin":
        host["pi_after"] = _pi_state()
    report = out / "report.json"
    r = json.loads(report.read_text()) if report.exists() else {}
    rt = r.get("runtime", {})
    rec = {
        "what": "a2a-leakcheck cost: the four-attribute audit of D2's stored lan traces at V1",
        "script": "scripts/measure_cost.py", "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "argv": [_where(sys.executable), _home(sys.argv[0]), *(_home(x) for x in sys.argv[1:])],
        "code": info, "traces": tr, "host": host,
        "command": {"cwd": f"the checkout ({code.name})", "argv": shown, "out": "OUT is --out", "jobs": a.jobs},
        "started": started, "ended": ended, "exit_code": proc.returncode,
        "wall_clock_s": round(wall, 3),
        "cpu_user_s": round(ru.ru_utime, 2), "cpu_system_s": round(ru.ru_stime, 2),
        "max_rss_one_process_mib": round(maxrss_kib / 1024, 1),
        "report": {"version": r.get("version"), "git_commit": r.get("git_commit"), "git_dirty": r.get("git_dirty"),
                   "total_s": rt.get("total_s"), "stages_s": rt.get("stages_s"), "workers": rt.get("workers"),
                   "peak_rss_children_mb": rt.get("peak_rss_children_mb"),
                   "verdicts": {k: v.get("verdict") for k, v in r.get("attributes", {}).items()},
                   "p": {k: (v.get("validation", {}).get("permutation") or {}).get("p_value")
                         for k, v in r.get("attributes", {}).items()}},
    }
    rec["clean"] = bool(info["clean"]) and r.get("git_dirty") is False and r.get("git_commit") == info["commit"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "cost.json").write_text(json.dumps(rec, indent=2) + "\n")
    print(f"wall clock {wall:.1f} s ({_mmss(wall)}); exit {proc.returncode}; report total {rt.get('total_s')}; "
          f"clean {rec['clean']}; wrote {_home(str(out / 'cost.json'))}")
    return 0 if proc.returncode == 0 else 1


def _mmss(s: float) -> str:
    m, s = divmod(s, 60)
    return f"{int(m)} min {s:04.1f} s" if m else f"{s:.1f} s"


_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def compare(a: argparse.Namespace) -> int:
    sys.path.insert(0, str(HERE))
    from compare_reports import compare as compare_reports   # noqa: E402
    stored = json.loads(Path(a.stored).read_text())
    runs = []
    for d in a.runs:
        d = Path(d)
        runs.append({"dir": d.as_posix(), "cost": json.loads((d / "cost.json").read_text()),
                     "report": json.loads((d / "report.json").read_text())})
    res: dict = {"stored": {"path": a.stored, "version": stored.get("version"),
                            "perm_unit": stored.get("parameters", {}).get("perm_unit", "sample (before 0.3.0)")},
                 "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "runs": [], "pairs": []}
    for r in runs:
        c, rep = r["cost"], r["report"]
        rows = []
        for attr, s in stored.get("attributes", {}).items():
            o = rep.get("attributes", {}).get(attr, {})
            rows.append({"attribute": attr, "stored": s.get("verdict"), "run": o.get("verdict"),
                         "same": s.get("verdict") == o.get("verdict"),
                         "macro_f1": [(s.get("analysis") or {}).get("macro_f1"), (o.get("analysis") or {}).get("macro_f1")],
                         "p": [(s.get("validation", {}).get("permutation") or {}).get("p_value"),
                               (o.get("validation", {}).get("permutation") or {}).get("p_value")]})
        res["runs"].append({"dir": r["dir"], "label": rep.get("input", {}).get("label"), "host": c["host"],
                            "code": c["code"], "traces": c["traces"], "command": c["command"], "argv": c["argv"],
                            "script_sha256": c["script_sha256"], "started": c["started"], "exit_code": c["exit_code"],
                            "wall_clock_s": c["wall_clock_s"], "report_total_s": c["report"]["total_s"],
                            "workers": c["report"]["workers"], "cpu_user_s": c["cpu_user_s"],
                            "cpu_system_s": c["cpu_system_s"], "max_rss_one_process_mib": c["max_rss_one_process_mib"],
                            "clean": c["clean"], "verdicts_vs_stored": rows,
                            "verdicts_match_stored": all(x["same"] for x in rows)})
    base = runs[0]
    for other in runs[1:]:
        cmp = compare_reports(base["report"], other["report"])
        kinds = []
        for d in cmp["differences"]:
            path, va, vb = d["field"], d["a"], d["b"]
            null_model = ".validation.permutation." in f".{path}."
            numbers_only = isinstance(va, str) and isinstance(vb, str) and _NUM.sub("#", va) == _NUM.sub("#", vb)
            kinds.append({"path": path, "a": va, "b": vb,
                          "kind": "null model" if null_model else "text, numbers only" if numbers_only else "other"})
        verdict_diff = [x for x in cmp["attributes"] if x["verdict"][0] != x["verdict"][1]]
        p_diff = [x for x in cmp["attributes"] if x["p"][0] != x["p"][1]]
        f1_diff = [x for x in cmp["attributes"] if x["macro_f1"][0] != x["macro_f1"][1]]
        pk = [(p, base["cost"]["host"].get("packages", {}).get(p), other["cost"]["host"].get("packages", {}).get(p))
              for p in PACKAGES]
        res["pairs"].append({
            "a": base["dir"], "b": other["dir"], "same": cmp["same"], "differences": kinds,
            "verdicts_differ": verdict_diff, "p_differ": p_diff, "macro_f1_differ": f1_diff,
            "only_null_model": all(k["kind"] != "other" for k in kinds),
            "same_code": base["cost"]["code"]["package_hash"] == other["cost"]["code"]["package_hash"],
            "same_traces": (base["cost"]["traces"] or {}).get("sha256") == (other["cost"]["traces"] or {}).get("sha256"),
            "same_script": base["cost"]["script_sha256"] == other["cost"]["script_sha256"],
            "packages": [{"package": p, "a": x, "b": y} for p, x, y in pk], "attributes": cmp["attributes"]})
    out = Path(a.out)
    if out.suffix in (".json", ".md"):                 # OUT given with either extension
        out = out.with_suffix("")
    js, md = out.with_name(out.name + ".json"), out.with_name(out.name + ".md")   # not with_suffix: v0.3.2
    js.write_text(json.dumps(res, indent=2) + "\n")
    md.write_text(_markdown(res) + "\n")
    ok = all(r["verdicts_match_stored"] and r["clean"] and r["exit_code"] == 0 for r in res["runs"]) and \
        all(p["only_null_model"] and not p["verdicts_differ"] for p in res["pairs"])
    print(f"wrote {js} and {md}; "
          f"{'every check passed' if ok else 'a check FAILED: see the file'}")
    return 0 if ok else 1


def _f(x, nd=4) -> str:
    return "—" if x is None else f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def _markdown(res: dict) -> str:
    L = ["# a2a-leakcheck 0.3.2: the audit's cost on the laptop and the Pi", "",
         "Written by `scripts/measure_cost.py compare` from each run's `cost.json` and `report.json`. "
         "The audit: four attributes (task_type, escalated, cloud_role, audit_null) of D2's stored unpadded "
         "traces at V1 (C2's lan arm, 1,000 traces); stored traces only, nothing captured.", "",
         "## Times", "",
         "| Run | Workers | Wall clock | a2a-leakcheck's own total | CPU user + system | Largest process | Exit | Clean |",
         "|---|---|---|---|---|---|---|---|"]
    for r in res["runs"]:
        L.append(f"| {r['label']} | {r['workers']} | **{_mmss(r['wall_clock_s'])}** ({r['wall_clock_s']:.1f} s) | "
                 f"{r['report_total_s']:.1f} s | {r['cpu_user_s']:.0f} + {r['cpu_system_s']:.0f} s | "
                 f"{r['max_rss_one_process_mib']:.0f} MiB | {r['exit_code']} | {r['clean']} |")
    L += ["", "Wall clock: from the interpreter's start to its exit, a monotonic clock around the whole process. "
          "a2a-leakcheck's own total (`runtime.total_s`) starts after Python and the imports are up.", "",
          "## Commands", ""]
    for r in res["runs"]:
        L += [f"{r['label']}, with the checkout `{r['code'].get('checkout')}` at "
              f"{r['code']['tag'] or '-'} ({(r['code']['commit'] or '-')[:8]}, clean {r['code']['clean']}):", "", "```",
              shlex.join(r["argv"]), "```", "", "which runs, in that checkout (OUT is the --out folder):", "",
              "```", shlex.join(r["command"]["argv"]), "```", ""]
    L += ["## Hosts", "", "| | " + " | ".join(r["label"] for r in res["runs"]) + " |",
          "|---|" + "---|" * len(res["runs"])]
    def row(name, f):
        L.append(f"| {name} | " + " | ".join(str(f(r)) for r in res["runs"]) + " |")
    row("Machine", lambda r: r["host"].get("machine"))
    row("CPU", lambda r: r["host"].get("cpu"))
    row("Cores", lambda r: f"{r['host'].get('logical_cpus')}" + (f" ({r['host']['performance_cores']} performance, "
        f"{r['host']['efficiency_cores']} efficiency)" if r["host"].get("performance_cores") else ""))
    row("RAM", lambda r: f"{r['host'].get('ram_gib')} GiB")
    row("OS", lambda r: f"{r['host'].get('os')}, kernel {r['host'].get('kernel')}, {r['host'].get('arch')}")
    row("Python", lambda r: r["host"].get("python"))
    for p in PACKAGES:
        row(p, lambda r, p=p: (r["host"].get("packages") or {}).get(p))
    row("BLAS (numpy's build; loaded)", lambda r: " ; ".join(x for x in (
        " ".join(str(v) for v in (r["host"].get("numpy_blas") or {}).values() if v),
        ", ".join(f"{t.get('internal_api')} {t.get('version')}" for t in (r["host"].get("threadpools") or [])
                  if t.get("user_api") == "blas")) if x) or "—")
    row("Load average before (1, 5, 15 min)", lambda r: ", ".join(str(x) for x in r["host"].get("load_average_before", [])))
    row("Power", lambda r: r["host"].get("power") or "—")
    row("SoC before → after", lambda r: (f"{r['host']['pi_before']['temp']}, throttled {r['host']['pi_before']['throttled']} → "
        f"{r['host']['pi_after']['temp']}, throttled {r['host']['pi_after']['throttled']}")
        if r["host"].get("pi_before") and r["host"].get("pi_after") else "—")
    row("Started", lambda r: r["started"])
    row("Code", lambda r: f"a2a-leakcheck {r['code']['version']}, {r['code']['tag'] or '-'} = {(r['code']['commit'] or '-')[:8]}, "
        f"clean {r['code']['clean']}")
    row("Package hash", lambda r: f"`{(r['code']['package_hash'] or {}).get('sha256', '-')[:16]}`")
    row("Traces", lambda r: f"{r['traces']['pcaps']} pcaps, `{r['traces']['sha256'][:16]}`")
    row("measure_cost.py", lambda r: f"`{r['script_sha256'][:16]}`")
    st = res["stored"]
    L += ["", "## Verdicts against the stored D2 report", "",
          f"Stored: `{st['path']}` (a2a-leakcheck {st['version']}, permutation by {st['perm_unit']}). "
          "Its p-values come from the per-trace permutation of 0.1.0; 0.3.0 on permutes by prompt group, so "
          "the p-values are listed but are not expected to match it.", "",
          "| Attribute | Stored | " + " | ".join(r["label"] for r in res["runs"]) + " | macro-F1 stored | "
          + " | ".join(f"macro-F1 {r['label']}" for r in res["runs"]) + " | p stored | " + " | ".join(f"p {r['label']}" for r in res["runs"]) + " |",
          "|---|---|" + "---|" * (3 * len(res["runs"]) + 2)]
    for i, x in enumerate(res["runs"][0]["verdicts_vs_stored"]):
        rs = [r["verdicts_vs_stored"][i] for r in res["runs"]]
        L.append(f"| {x['attribute']} | {x['stored']} | " + " | ".join(f"{y['run']} {'✓' if y['same'] else '✗'}" for y in rs)
                 + f" | {_f(x['macro_f1'][0])} | " + " | ".join(_f(y["macro_f1"][1]) for y in rs)
                 + f" | {_f(x['p'][0], 2)} | " + " | ".join(_f(y["p"][1], 2) for y in rs) + " |")
    L += [""] + [f"- {r['label']}: every verdict {'matches' if r['verdicts_match_stored'] else 'does NOT match'} the stored report."
                 for r in res["runs"]]
    for p in res["pairs"]:
        la = next(r["label"] for r in res["runs"] if r["dir"] == p["a"])
        lb = next(r["label"] for r in res["runs"] if r["dir"] == p["b"])
        L += ["", f"## {la} against {lb}", "",
              f"- Same tool code (package hash): {p['same_code']}; same traces (hash): {p['same_traces']}; "
              f"same measure_cost.py: {p['same_script']}.",
              f"- Verdicts that differ: {', '.join(x['attribute'] for x in p['verdicts_differ']) or 'none'}.",
              f"- macro-F1 that differ: {', '.join(x['attribute'] for x in p['macro_f1_differ']) or 'none'}.",
              "- p-values that differ: " + ("; ".join(f"{x['attribute']} {_f(x['p'][0], 2)} ({la}) against {_f(x['p'][1], 2)} ({lb})"
                                                 for x in p["p_differ"]) or "none") + ".",
              f"- Fields that differ: {len(p['differences'])}, "
              f"{'every one in the permutation test' + chr(39) + 's null model' if p['only_null_model'] else 'NOT all in the null model'} "
              f"({sum(k['kind'] == 'null model' for k in p['differences'])} under `validation.permutation`, "
              f"{sum(k['kind'] == 'text, numbers only' for k in p['differences'])} text fields that differ only in their numbers, "
              f"{sum(k['kind'] == 'other' for k in p['differences'])} other).", "",
              "| Field | " + la + " | " + lb + " |", "|---|---|---|"]
        for k in p["differences"]:
            L.append(f"| `{k['path']}` | {_f(k['a'])} | {_f(k['b'])} |")
        diff_pk = [x for x in p["packages"] if x["a"] != x["b"]]
        L += ["", "Package versions that differ: " + (", ".join(f"{x['package']} {x['a']} against {x['b']}" for x in diff_pk) or "none") + "."]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("run", help="time one audit on this machine")
    r.add_argument("--code", required=True, help="the a2a-leakcheck checkout to run (a clean checkout at the tag)")
    r.add_argument("--traces", default="data/raw_c2", help="the stored traces, relative to --code (default data/raw_c2)")
    r.add_argument("--jobs", type=int, required=True, help="worker processes")
    r.add_argument("--label", required=True, help="the run's name in the report and the comparison")
    r.add_argument("--out", required=True, help="output folder (must not exist)")
    r.add_argument("--expect-version", default="0.3.2", help="stop unless a2a_leakcheck is this version (default 0.3.2)")
    r.add_argument("--check", action="store_true", help="the checks only; do not run the audit")
    c = sub.add_parser("compare", help="check the runs against the stored report and each other")
    c.add_argument("--stored", required=True, help="the stored D2 report.json")
    c.add_argument("runs", nargs="+", help="run folders (each with cost.json and report.json); the first is compared with each other")
    c.add_argument("--out", required=True,
                   help="output path, with or without .md or .json: writes OUT.json and OUT.md")
    a = ap.parse_args(argv)
    return run(a) if a.mode == "run" else compare(a)


if __name__ == "__main__":
    raise SystemExit(main())
