#!/usr/bin/env python3
"""Compare the six intro cuts on DOS and Amiga using matched copy ordinals.

  intro_cuts.py record NAME
  intro_cuts.py report DOS_TRACE [AMIGA_DIR ...]
  intro_cuts.py files DOS_TRACE FRAME [--events]

The Amiga trace comes from perf_film.py --scene intro-full --intro-cuts DOS_TRACE.
File, EMS and palette brackets use the same guest addresses on both machines.
With --events, files emits the matched DOS file service rows as CSV.
"""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import csv
import gzip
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
    return counts, rejects, spans


def covered_ms(intervals, start, end):
    """Duration of the union clipped to a window, including nested intervals once."""
    total, last = 0, start
    for lo, hi in sorted(intervals):
        lo, hi = max(lo, last), min(hi, end)
        if hi > lo:
            total += hi - lo
            last = hi
    return total


def show_report(arm, frame, events, cut_ms, beam=False, conversions=(), **details):
    events = list(events)
    counts, rejects, spans = summarize(events, cut_ms, beam)
    timed = [pair for pairs in spans.values() for pair in pairs]
    timed_with_conversions = timed + list(conversions)
    durations = {k: sum(b - a for a, b in pairs) for k, pairs in spans.items()}
    durations['outside_brackets'] = cut_ms - covered_ms(timed, 0, cut_ms)
    timeline = [('last_old_copy', 0), *events, ('first_new_copy', cut_ms)]
    gaps = sorted(((end - start, before, after)
                   for (before, start), (after, end) in zip(timeline, timeline[1:])), reverse=True)
    opened = [ms for name, ms in events if name == 'open_in']
    closed = [ms for name, ms in events if name == 'close_out']
    dac = [ms for name, ms in events if name == 'dac_in']
    if not opened or not closed or len(dac) < 2:
        raise ValueError(f'{arm}: incomplete file or DAC probes at {intro.SCENES[frame]}')
    retrace = spans['retrace']
    if len(dac) == len(spans['dac']) == len(retrace) and all(
            end <= write <= retrace[n + 1][0]
            for n, ((_, end), write) in enumerate(zip(retrace[:-1], dac))):
        details['median_dac_start_to_next_retrace_ms'] = round(
            median(wait - write for write, (wait, _) in zip(dac, retrace[1:])), 3)
    fade = spans['fade']
    if not fade:
        raise ValueError(f'{arm}: no consistent palette step at {intro.SCENES[frame]}')
    edges = [0, fade[0][0], opened[0], closed[-1], fade[-1][1], cut_ms]
    if edges == sorted(edges):
        windows = ('before_first_palette_step', 'first_step_to_first_open', 'first_open_to_last_close',
                   'last_close_to_last_step', 'last_step_to_first_copy')
        phase_windows = {}
        for name, a, b in zip(windows, edges, edges[1:]):
            covered = covered_ms(timed, a, b)
            window = dict(elapsed=round(b - a, 3), outside_brackets=round(b - a - covered, 3))
            if beam:
                window['conversion_outside_brackets'] = round(covered_ms(timed_with_conversions, a, b) - covered, 3)
            phase_windows[name] = window
        details['phase_windows_ms'] = phase_windows
    if spans['loader']:
        services = [p for name in ('read', 'open', 'seek', 'close', 'ems', 'ems_other') for p in spans[name]]
        details['loader_outside_file_and_ems_ms'] = round(
            sum(b - a - covered_ms(services, a, b) for a, b in spans['loader']), 3)
    if beam:
        details['dac_conversion_overlap_ms'] = round(sum(covered_ms(conversions, a, b)
                                                           for a, b in spans['dac']), 3)
        details['conversion_outside_brackets_ms'] = round(
            covered_ms(timed_with_conversions, 0, cut_ms) - covered_ms(timed, 0, cut_ms), 3)
    print(json.dumps(dict(arm=arm, scene=intro.SCENES[frame], cut_ms=round(cut_ms, 3),
                          spans_ms={k: round(v, 3) for k, v in durations.items()},
                          counts=counts, rejected_brackets=rejects,
                          first_open_to_last_close_ms=round(closed[-1] - opened[0], 3),
                          median_dac_interval_ms=round(median(b - a for a, b in zip(dac, dac[1:])), 3),
                          longest_between_probes=[(round(ms, 3), start, end) for ms, start, end in gaps[:3]],
                          **details)), flush=True)


def within_cut(conversions, start, end):
    # Restrict the price to complete conversions inside the copy brackets.
    spans, pixels = [], 0
    for f0, b0, f1, b1, n, _ in conversions:
        if not n or not start[0] <= f0 <= f1 <= end[0]:
            continue
        try:
            offset = intro.beam_clocks(*start, f0, b0)
            intro.beam_clocks(f1, b1, *end)
            clocks = intro.beam_clocks(f0, b0, f1, b1)
        except ValueError:
            continue
        spans.append((offset / 3546.895, (offset + clocks) / 3546.895))
        pixels += n
    return spans, pixels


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
            inside, cut_pixels = within_cut(conversions, start, end)
            show_report(directory.name, frame, ((POINTS[tag][2], to_ms(f, b)) for f, b, tag in section),
                        cut_ms, beam=True, conversions=inside, cut_conversions=len(inside),
                        cut_converted_pixels=cut_pixels, cut_conversion_ms=round(sum(b - a for a, b in inside), 3),
                        io_ms=io_ms, cut_outside_io_ms=round(cut_ms - io_ms, 3),
                        first_new_frame_shown=shown_copy == last,
                        last_copy_to_show_ms=displayed * 20 - amiga[last - 1].ms,
                        conversion_ms=round(intro.beam_clocks(f0, b0, f1, b1) / 3546.895, 3) if pixels else 0,
                        converted_pixels=pixels, queue_to_show_ms=(displayed - queued) * 20)


def files(trace, frame, csv_output):
    dos, probes = read_dos(trace)
    cut = intro.anchors(dos)[frame - 1]
    start, end = dos[cut - 1].ms, dos[cut].ms
    returns = {name: f'0x{resume:05x}' for name, module, _, resume in SPANS
               if module == 'XWING.EXE' and name in {'open', 'close', 'seek', 'read'}}
    entry = {f'{name}_in': name for name in returns}
    first, last = Counter(), Counter()
    for row in probes:
        if row['name'] in entry:
            ms, kind = float(row['ms']), entry[row['name']]
            if ms < start:
                first[kind] += 1
            if ms <= end:
                last[kind] += 1

    hits, selected = Counter(), []
    with gzip.open(trace / 'events.csv.gz', 'rt') as stream:
        header = next(stream).rstrip('\n')
        for line in stream:
            row = line.rstrip('\n').split(',', 4)
            _, kind, module, pc, _ = row
            # Service events name the PC after INT 21h. Join by service ordinal.
            if module != 'XWING.EXE' or returns.get(kind) != pc:
                continue
            hits[kind] += 1
            if first[kind] < hits[kind] <= last[kind]:
                selected.append(row)
            if all(hits[k] >= last[k] for k in returns):
                break
    counts = Counter(row[1] for row in selected)
    if counts != last - first or not counts:
        raise ValueError(f'{trace}: file events do not match the cut probe counts')
    if csv_output:
        print(header)
        for row in selected:
            print(','.join(row))
        return

    opened, reads, repeated = Counter(), Counter(), Counter()
    for _, kind, _, _, detail in selected:
        name, *fields = detail.split()
        values = dict(part.split('=', 1) for part in fields if '=' in part)
        if kind == 'open':
            opened[name] += 1
        elif kind == 'read':
            size, offset = int(values['got']), int(values['pos'], 16)
            reads[name] += size
            repeated[name, offset, size] += 1
    print(json.dumps(dict(scene=intro.SCENES[frame], counts=counts, opens=opened, bytes_read=reads,
                          repeated_reads=sum(n - 1 for n in repeated.values()))))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    sub.add_parser('record').add_argument('name')
    check = sub.add_parser('report')
    check.add_argument('dos', type=Path)
    check.add_argument('amiga', type=Path, nargs='*')
    census = sub.add_parser('files')
    census.add_argument('dos', type=Path)
    census.add_argument('frame', type=int, choices=FRAMES)
    census.add_argument('--events', action='store_true', help='emit the matched file events as CSV')
    args = ap.parse_args()
    if args.command == 'record':
        return record(args.name)
    try:
        if args.command == 'files':
            files(args.dos, args.frame, args.events)
        else:
            report(args.dos, args.amiga)
    except (ValueError, OSError) as error:
        ap.exit(1, f'{error}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
