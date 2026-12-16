#!/usr/bin/env python3
"""The DOS reference's own frame interval: a milestone's tools/pc_run.py run on the Sound
Blaster machine (386, fixed cycles; reference/dosbox-x-sb.conf), with the milestone's keys,
snapshots and bypass as tools/reference.py runs it, no poll points, and a call probe at a
site entered once a frame (probe.csv: the entry's emulated ms). Entries less than --merge ms
apart are one frame; a gap over --gap ms ends a stretch (a scene load). Prints every
stretch's frame count, median and mean interval and the median over all of them.

    tools/frame_interval.py m17-combat-film [--site frame] [--from SNAPSHOT]
    tools/frame_interval.py --trace ref/dosbox/runs/NAME/trace   (a run already made)
    tools/frame_interval.py --intro [--trace TRACE] [--amiga OUT ...]

--site: a MODULE+HEX or a tools/reference.py site alias (frame: FLIGHT's frame label);
--from 0: only the frames from the milestone's first snapshot to its last (its meter
window), the snapshots' ms found by replaying the run's steps over probes of their sites. The intro's figure in
docs/perf-method.md used the compare-and-copy, FRONTEND.OVL+165D9, over m02i."""
import argparse
import csv
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))
import reference  # noqa: E402
import seeds  # noqa: E402
import intro_timing  # noqa: E402


def run(name: str, site: str, rows: dict) -> Path:
    m = rows[name]
    triggers = [reference.site(t) for t in m['snapshots'].split()]
    snaps = [f'{name}-{i}' for i in range(len(triggers))]
    bypass = bool(m['bypass'])
    probes = [f'{reference.site(site)}:0=frame'] + [
        f'{a}:0=site{k}' for k, a in enumerate(step_sites(rows, name))]
    run_name = f"interval-{time.strftime('%Y%m%d-%H%M%S')}-{name}"
    cmd = [sys.executable, str(REPO / 'tools/pc_run.py'), run_name,
           '--time-limit', m['time_limit'],
           '--snapshots', ','.join(f'{n}@{t}' for n, t in zip(snaps, triggers)),
           '--exit-after', snaps[-1], '--keys', ','.join(reference.keys(rows, name, bypass)),
           '--probes', ','.join(probes)]
    if bypass:
        cmd += ['--bypass', reference.bypass_spec()]
    for path in seeds.files(name):
        cmd += ['--seed', str(path)]
    subprocess.run(cmd, check=True)
    return REPO / 'ref/dosbox/runs' / run_name / 'trace'


def run_intro() -> Path:
    run_name = f"intro-{time.strftime('%Y%m%d-%H%M%S')}"
    subprocess.run([sys.executable, str(REPO / 'tools/pc_run.py'), run_name,
                    '--fastyes', '--time-limit', '600', '--snapshots', intro_timing.snapshot_spec(),
                    '--exit-after', 'end', '--probes', intro_timing.PROBES], check=True)
    return REPO / 'ref/dosbox/runs' / run_name / 'trace'


def steps(rows: dict, name: str) -> list[tuple[str, int]]:
    """The run's steps in order, (MODULE+HEX, N): the keys of its chain, then its
    snapshots; each fires at the N-th entry of its site after the step before."""
    out = []
    for token in reference.keys(rows, name, bool(rows[name]['bypass'])) + \
            [reference.site(t) for t in rows[name]['snapshots'].split()]:
        trigger = token.rsplit('=', 1)[0] if '=' in token else token
        at, _, n = trigger.partition('#')
        out.append((at, int(n) if n else 1))
    return out


def step_sites(rows: dict, name: str) -> list[str]:
    return sorted({at for at, _ in steps(rows, name)})


def snapshot_ms(probes: dict, rows: dict, name: str) -> list[float]:
    """The emulated ms each snapshot fired at, replaying the steps over the probes."""
    sites = step_sites(rows, name)
    t, fired = -1.0, []
    for at, n in steps(rows, name):
        after = [x for x in probes[f'site{sites.index(at)}'] if x > t]
        t = after[n - 1]
        fired.append(t)
    return fired[-len(rows[name]['snapshots'].split()):]


def entries(trace: Path) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    with (trace / 'probe.csv').open() as f:
        for row in csv.reader(f):
            if row and row[0][:1].isdigit():
                out.setdefault(row[1], []).append(float(row[0]))
    return out


def stretches(times: list[float], merge: float, gap: float) -> list[list[float]]:
    frames = []
    for t in times:
        if not frames or t - frames[-1] >= merge:
            frames.append(t)
    runs, cur = [], [frames[0]] if frames else []
    for a, b in zip(frames, frames[1:]):
        if b - a > gap:
            runs.append(cur)
            cur = []
        cur.append(b)
    if cur:
        runs.append(cur)
    return [[b - a for a, b in zip(r, r[1:])] for r in runs if len(r) > 1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('milestone', nargs='?')
    ap.add_argument('--trace', type=Path)
    ap.add_argument('--intro', action='store_true', help='compare the complete intro at both copy sites')
    ap.add_argument('--amiga', type=Path, action='append', default=[], help='intro survey output directory')
    ap.add_argument('--site', default='frame')
    ap.add_argument('--from', dest='start', help='snapshot index the frames count from')
    ap.add_argument('--merge', type=float, default=5.0)
    ap.add_argument('--gap', type=float, default=300.0)
    args = ap.parse_args()
    if args.intro:
        if args.milestone or args.start is not None or (args.site, args.merge, args.gap) != ('frame', 5.0, 300.0):
            ap.error('--intro uses the m02i endpoint and its own matched copy anchors')
        trace = args.trace or run_intro()
        try:
            intro_timing.report(trace, args.amiga)
        except (OSError, ValueError) as error:
            sys.exit(str(error))
        return 0
    if args.amiga:
        ap.error('--amiga requires --intro')
    with reference.TABLE.open() as f:
        rows = {r['name']: r for r in csv.DictReader(f)}
    if not args.trace and not args.milestone:
        ap.error('a milestone or --trace')
    trace = args.trace or run(args.milestone, args.site, rows)
    probes = entries(trace)
    times = probes.get('frame', [])
    if args.start is not None:
        # the window: from that snapshot to the last (tools/cost_meter.py)
        name = args.milestone or trace.parent.name.split('-', 3)[-1]
        fired = snapshot_ms(probes, rows, name)
        times = [t for t in times if fired[int(args.start)] <= t <= fired[-1]]
        print(f'snapshots at {", ".join(f"{t:.1f}" for t in fired)} ms')
    print(f'{trace}: {len(times)} entries of {args.site}')
    every = []
    for k, iv in enumerate(stretches(times, args.merge, args.gap)):
        every += iv
        print(f'stretch {k}: {len(iv) + 1} frames, median {statistics.median(iv):.1f} ms, '
              f'mean {statistics.fmean(iv):.1f} ms, range {min(iv):.1f}-{max(iv):.1f} ms')
    if not every:
        raise SystemExit('no frame intervals')
    print(f'all: {len(every)} intervals, median {statistics.median(every):.1f} ms, '
          f'mean {statistics.fmean(every):.1f} ms')
    return 0


if __name__ == '__main__':
    sys.exit(main())
