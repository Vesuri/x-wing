#!/usr/bin/env python3
"""DOSBox-X entry snapshots for a native row's oracle (tools/compute_oracle.py).

  native_entries.py TAG MODULE+HEX HITS [--milestones m02i-intro-played,...] [--bypass]

Copied from Secret Weapons of the Luftwaffe's tools/native_entries.py (commit pinned in
manifest/references.tsv) and adapted to X-Wing's milestone table: one tools/pc_run.py run
per milestone of reference/milestones.csv, with its keys (those of the milestones it
follows), seeds, time limit and machine (the Sound Blaster's) as tools/reference.py runs it, the services log
(the oracle's EMS frame mapping comes from its INT 67h calls) and the translator's poll
points (build/gen/poll-points.csv, make gen). It snapshots entry0, entry1, ... at
MODULE+HEX (HITS: comma-separated execution counts, each counted as pc_run.py counts
snapshot triggers: after the key script, then after the previous snapshot); the run ends
at the last. Output: ref/dosbox/runs/native-TAG-MILESTONE/trace/snap-entryK
(tools/compute_oracle.py load_entry). A milestone that never reaches a hit fails the run.
--bypass: the port's copy-protection bypass (tools/reference.py --bypass); the milestones
past the protection screen (the column `bypass`) always run bypassed, as the Sound Blaster
references do, and those that answer the AdLib machine's question (tools/reference.py
SB_SKIP) are refused.
--host: the entries from host lockstep instead (tests/host_run.py --entries --resume
--bypass, owner decision 2026-12-04): from the milestone's save at the flight's start
where this image may resume (else from boot, saving), the same hits counted the same way,
the same output directory (--out: another), in tools/compute_oracle.py's host entry
format. A milestone
whose key script ends before its save is refused there; run without --host.
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path

import reference as R
import seeds

REPO = Path(__file__).resolve().parent.parent
POLLS = REPO / "build/gen/poll-points.csv"  # make gen


def capture(tag: str, target: str, hits: list[int], rows: dict[str, dict], name: str,
            bypass: bool) -> int:
    m = rows[name]
    names = [f"entry{k}" for k in range(len(hits))]
    cmd = [sys.executable, str(REPO / "tools/pc_run.py"), f"native-{tag}-{name}", "--services",
           "--time-limit", m["time_limit"],
           "--snapshots", ",".join(f"{n}@{target}#{h}" for n, h in zip(names, hits)),
           "--exit-after", names[-1], "--keys", ",".join(R.keys(rows, name, bypass)),
           "--polls", str(POLLS)]
    if bypass:
        cmd += ["--bypass", R.bypass_spec()]
    for path in seeds.files(name):
        cmd += ["--seed", str(path)]
    return subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode


def host_capture(tag: str, target: str, hits: list[int], name: str, timeout: str,
                 out: Path) -> int:
    cmd = [sys.executable, str(REPO / "tests/host_run.py"), "--milestone", name, "--bypass",
           "--resume", "--timeout", timeout, "--entries", tag, target, ",".join(map(str, hits)),
           "--entries-out", str(out)]
    return subprocess.run(cmd).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tag")
    ap.add_argument("target", help="MODULE+HEX")
    ap.add_argument("hits", help="comma-separated execution counts")
    ap.add_argument("--milestones", default="m02i-intro-played")
    ap.add_argument("--bypass", action="store_true")
    ap.add_argument("--host", action="store_true", help="from host lockstep, resumed (see above)")
    ap.add_argument("--timeout", default="40000", help="--host: the host run's emulated seconds")
    ap.add_argument("--out", type=Path, default=REPO / "ref/dosbox/runs",
                    help="--host: where native-TAG-MILESTONE/trace goes (default the DOSBox entries')")
    args = ap.parse_args()
    hits = [int(h) for h in args.hits.split(",")]
    if min(hits) < 1:
        ap.error("hits are 1-based")
    if not POLLS.exists():
        ap.error(f"{POLLS.relative_to(REPO)} missing: make gen")
    with R.TABLE.open() as f:
        rows = {r["name"]: r for r in csv.DictReader(f)}
    failed = 0
    for name in args.milestones.split(","):
        if name not in rows:
            raise SystemExit(f"no milestone {name}")
        if name in R.SB_SKIP:
            raise SystemExit(f"{name} answers the AdLib machine's question")
        if args.host:
            status = host_capture(args.tag, args.target, hits, name, args.timeout, args.out)
        else:
            status = capture(args.tag, args.target, hits, rows, name,
                             args.bypass or bool(rows[name]["bypass"]))
        print(f"native-{args.tag}-{name}: {'ok' if status == 0 else f'run status {status}'}", flush=True)
        failed |= status != 0
    return failed


if __name__ == "__main__":
    sys.exit(main())
