#!/usr/bin/env python3
"""Compare the six intro cuts on DOS and Amiga using matched copy ordinals.

  intro_cuts.py record NAME
  intro_cuts.py report DOS_TRACE [AMIGA_DIR ...]

The Amiga trace comes from perf_film.py --scene intro-full --intro-cuts DOS_TRACE.
File, EMS and palette brackets use the same guest addresses on both machines.
"""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

import intro_timing as intro

FRAMES = (1028, 1446, 1563, 1640, 2145, 2332)
SPANS = (
    ('fade', intro.FRONTEND, 0x067EA, 0x06967),
    ('retrace', intro.FRONTEND, 0x17905, 0x17912),
    ('dac', intro.FRONTEND, 0x17917, 0x17929),
    ('ems', intro.FRONTEND, 0x13F85, 0x13F87),
    ('ems_other', intro.FRONTEND, 0x130BE, 0x130C0),
    ('read', 'XWING.EXE', 0x0291B, 0x0291D),
    ('open', 'XWING.EXE', 0x02774, 0x02776),
    ('seek', 'XWING.EXE', 0x0271C, 0x0271E),
    ('close', 'XWING.EXE', 0x026A2, 0x026A4),
    ('loader', intro.FRONTEND, 0x11AFE, 0x11B85),
    ('pit_wait', intro.FRONTEND, 0x0BA98, 0x0BAC3),
)
POINTS = tuple((module, address, f'{name}_{edge}')
               for name, module, start, end in SPANS
               for address, edge in ((start, 'in'), (end, 'out')))


def read_dos(trace):
    if (trace / 'exit.txt').read_text().strip() != 'snapshot end':
        raise ValueError(f'{trace}: DOS did not reach the end snapshot')
    with (trace / 'probe.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    copies = [intro.Copy('ab'.index(r['name'][-1]), float(r['ms'])) for r in rows
              if r['name'] in {'frame_a', 'frame_b'}]
    if len(copies) != 7608 or rows[-1]['name'] != 'end':
        raise ValueError(f'{trace}: incomplete DOS copy stream')
    return copies, rows


def bounds(trace):
    copies, _ = read_dos(trace)
    return tuple(intro.anchors(copies)[frame - 1] for frame in FRAMES)


def record(name):
    probes = ','.join(f'{module}+{address:05x}:0={label}' for module, address, label in POINTS)
    copies = ','.join(f'{intro.FRONTEND}+{address:05x}:0=frame_{label}'
                      for address, label in zip(intro.COPY, 'ab'))
    return subprocess.call([sys.executable, str(Path(__file__).with_name('pc_run.py')), name,
                            '--fastyes', '--time-limit', '600', '--deadline', '7200',
                            '--probes', f'{copies},{probes},'
                            f'{intro.FRONTEND}+{intro.END:05x}:0=end', '--snapshots',
                            f'end@{intro.FRONTEND}+{intro.END:05x}', '--exit-after', 'end'])


def summarize(events, cut_ms, beam=False):
    active = {}
    spans = defaultdict(list)
    counts, rejects = Counter(), Counter()
    for name, clock in events:
        kind, edge = name.rsplit('_', 1)
        if edge == 'in':
            if kind in active:
                raise ValueError(f'nested {kind} bracket')
            active[kind] = clock
        elif kind in active:
            start = active.pop(kind)
            counts[kind] += 1
            if 0 <= start <= clock <= cut_ms:
                spans[kind].append((start, clock))
            elif beam:
                # VPOSR and VHPOSR can straddle a scanline or field rollover.
                rejects[kind] += 1
            else:
                raise ValueError(f'inconsistent {kind} bracket')
        elif kind != 'dac':   # the zero-colour entry also reaches the DAC return
            raise ValueError(f'unpaired {kind} end')
    if active:
        raise ValueError(f'unpaired starts: {sorted(active)}')
    durations = {k: sum(end - start for start, end in pairs) for k, pairs in spans.items()}
    # A fade includes the retrace and DAC brackets. Subtract the union of
    # all spans once, even when an event is nested within another phase.
    covered, last = 0, 0
    for start, end in sorted(pair for pairs in spans.values() for pair in pairs):
        if end > last:
            covered += end - max(start, last)
            last = end
    durations['outside_brackets'] = cut_ms - covered
    return dict(counts), dict(rejects), {k: round(v, 3) for k, v in durations.items()}


def show_report(arm, frame, events, cut_ms, beam=False, **details):
    events = list(events)
    counts, rejects, spans = summarize(events, cut_ms, beam)
    timeline = [('last_old_copy', 0), *events, ('first_new_copy', cut_ms)]
    gaps = sorted(((end - start, before, after)
                   for (before, start), (after, end) in zip(timeline, timeline[1:])), reverse=True)
    opened = [ms for name, ms in events if name == 'open_in']
    closed = [ms for name, ms in events if name == 'close_out']
    dac = [ms for name, ms in events if name == 'dac_in']
    if not opened or not closed or len(dac) < 2:
        raise ValueError(f'{arm}: incomplete file or DAC probes at {intro.SCENES[frame]}')
    print(json.dumps(dict(arm=arm, scene=intro.SCENES[frame], cut_ms=round(cut_ms, 3),
                          spans_ms=spans, counts=counts, rejected_brackets=rejects,
                          first_open_to_last_close_ms=round(closed[-1] - opened[0], 3),
                          median_dac_interval_ms=round(median(b - a for a, b in zip(dac, dac[1:])), 3),
                          longest_between_probes=[(round(ms, 3), start, end) for ms, start, end in gaps[:3]],
                          **details)), flush=True)


def within_cut(conversions, start, end):
    # Restrict the price to complete conversions inside the copy brackets.
    count = pixels = clocks = 0
    for f0, b0, f1, b1, n, _ in conversions:
        if not n or not start[0] <= f0 <= f1 <= end[0]:
            continue
        try:
            intro.beam_clocks(*start, f0, b0)
            intro.beam_clocks(f1, b1, *end)
            clocks += intro.beam_clocks(f0, b0, f1, b1)
        except ValueError:
            continue
        count += 1
        pixels += n
    return dict(cut_conversions=count, cut_converted_pixels=pixels,
                cut_conversion_ms=round(clocks / 3546.895, 3))


def report(trace, directories):
    dos, rows = read_dos(trace)
    anchors = intro.anchors(dos)
    bounds_set = {anchors[frame - 1] for frame in FRAMES}
    for frame in FRAMES:
        n = anchors[frame - 1]
        lo, hi = dos[n - 1].ms, dos[n].ms
        events = ((r['name'], float(r['ms']) - lo) for r in rows if r['name'].endswith(('_in', '_out'))
                  and lo <= float(r['ms']) <= hi)
        show_report('DOS', frame, events, hi - lo)

    for directory in directories:
        _, amiga, shown, _, _ = intro.read_amiga(directory)
        intro.check_sequence(dos, amiga)
        copies = intro.records(directory, 'copies', '>IIIIHH', len(amiga))
        text = (directory / 'gdb.log').read_text()
        match = re.findall(r'^INTRO_PHASES (\d+)\nINTRO_CUTS (\d+)$', text, re.M)
        if len(match) != 1:
            raise ValueError(f'{directory}: missing unique cut and display endpoints')
        conversion_count, event_count = map(int, match[0])
        conversions = intro.records(directory, 'conversions', '>IIIIII', conversion_count)
        events = intro.records(directory, 'cuts', '>IIII', event_count)
        if any(copy not in bounds_set or tag >= len(POINTS) for copy, _, _, tag in events):
            raise ValueError(f'{directory}: unexpected cut event')
        shown_copies = [row[3] for row in shown]
        if shown_copies != sorted(shown_copies):
            raise ValueError(f'{directory}: display copy ordinals went backwards')
        for frame in FRAMES:
            n = anchors[frame - 1]
            start = copies[n - 1][2:4]
            end = copies[n][2:4]
            to_ms = lambda f, b: intro.beam_clocks(*start, f, b) / 3546.895
            section = [(f, b, tag) for copy, f, b, tag in events if copy == n]
            if not section:
                raise ValueError(f'{directory}: no cut records at {intro.SCENES[frame]}')
            last = anchors[frame]
            queue = bisect_left(shown_copies, last)
            if queue == len(shown):
                raise ValueError(f'{directory}: no display handoff after {intro.SCENES[frame]}')
            serial, queued, displayed, shown_copy = shown[queue]
            if not 1 <= serial <= conversion_count:
                raise ValueError(f'{directory}: display serial outside the conversion buffer')
            f0, b0, f1, b1, pixels, converted_copy = conversions[serial - 1]
            if converted_copy != shown_copy:
                raise ValueError(f'{directory}: displayed and converted copy ordinals disagree')
            cut_ms = to_ms(*end)
            io_ms = (copies[n][4] - copies[n - 1][4]) * 20
            show_report(directory.name, frame, ((POINTS[tag][2], to_ms(f, b)) for f, b, tag in section),
                        cut_ms, beam=True, io_ms=io_ms, cut_outside_io_ms=round(cut_ms - io_ms, 3),
                        first_new_frame_shown=shown_copy == last,
                        last_copy_to_show_ms=displayed * 20 - amiga[last - 1].ms,
                        conversion_ms=round(intro.beam_clocks(f0, b0, f1, b1) / 3546.895, 3) if pixels else 0,
                        converted_pixels=pixels, queue_to_show_ms=(displayed - queued) * 20,
                        **within_cut(conversions, start, end))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    sub.add_parser('record').add_argument('name')
    check = sub.add_parser('report')
    check.add_argument('dos', type=Path)
    check.add_argument('amiga', type=Path, nargs='*')
    args = ap.parse_args()
    if args.command == 'record':
        return record(args.name)
    try:
        report(args.dos, args.amiga)
    except (ValueError, OSError) as error:
        ap.exit(1, f'{error}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
