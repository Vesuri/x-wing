#!/usr/bin/env python3
"""Read the frame readiness and conversion stamps from --intro-phases.

  intro_display_phases.py DOS_TRACE AMIGA_DIR [AMIGA_DIR ...] [--window FIRST:LAST ...]

Join display conversions to the DOS frame's last copy ordinal. Count dropped
or intermediate presentations independently of the matched ready-to-show
intervals. Field counts here are for the PAL presets in the intro fixture.
"""

import argparse
from bisect import bisect_left
from collections import Counter
import json
from pathlib import Path
import re
from statistics import mean

import intro_timing as intro


def mean_ms(clocks):
    return round(mean(clocks) / 3546.895, 3) if clocks else None


def elapsed(start, end, durations):
    try:
        durations.append(intro.beam_clocks(*start, *end))
    except ValueError:
        return False
    return True


def report(directory, dos, indices, windows):
    text = (directory / 'gdb.log').read_text()
    match = re.findall(r'^INTRO_PHASES (\d+)$', text, re.M)
    if len(match) != 1:
        raise ValueError(f'{directory}: missing unique display observer endpoint')
    _, amiga, shown, _, _ = intro.read_amiga(directory)
    intro.check_sequence(dos, amiga)
    ready = intro.records(directory, 'ready', '>II', len(amiga))
    conversions = intro.records(directory, 'conversions', '>IIIIII', int(match[0]))
    shown_copies = [copy for _, _, _, copy in shown]
    converted_copies = [copy for *_, copy in conversions]
    if shown_copies != sorted(shown_copies) or converted_copies != sorted(converted_copies):
        raise ValueError(f'{directory}: display copy ordinals went backwards')
    if any(serial < 1 or serial > len(conversions) or converted_copies[serial - 1] != copy
           for serial, _, _, copy in shown):
        raise ValueError(f'{directory}: shown frames and conversion serials disagree')

    for first, stop, name in windows:
        lower = indices[first - 1]
        upper = indices[stop - 1] if stop <= len(indices) else len(amiga)
        all_conversions = [entry for entry in conversions if lower < entry[-1] <= upper and entry[-2]]
        by_copy = Counter(entry[-1] for entry in all_conversions)
        cadence = Counter()
        ready_intervals, copy_clocks, convert_clocks, waits, handoffs = [], [], [], [], []
        rejects = copy_rejects = 0
        matched = ready_frames = 0
        for frame in range(first, stop):
            last = indices[frame] if frame < len(indices) else len(amiga)
            copies = [copy.clocks for copy in amiga[indices[frame-1]:last]]
            if None in copies:
                copy_rejects += 1
            else:
                copy_clocks.append(sum(copies))
            prev = ready[indices[frame-1] - 1] if frame > first else (0, 0)
            if prev[0] and ready[last-1][0]:
                rejects += not elapsed(prev, ready[last-1], ready_intervals)
            ready_frames += bool(ready[last-1][0])
            i = bisect_left(shown_copies, last)
            if i == len(shown) or shown_copies[i] != last or not ready[last-1][0]:
                continue
            matched += 1
            serial, queued, field, _ = shown[i]
            start_field, start_beam, end_field, end_beam, pixels, _ = conversions[serial - 1]
            if pixels:
                rejects += not elapsed((start_field, start_beam), (end_field, end_beam), convert_clocks)
            # A palette-only handoff or the field task can precede the mouse
            # poll for the same copy. Count only queues from the ready frame.
            if ready[last-1][0] <= start_field:
                rejects += not elapsed(ready[last-1], (start_field, start_beam), waits)
            handoffs.append(field - queued)
            j = bisect_left(shown_copies, indices[frame-1])
            if frame > first and j < i and shown_copies[j] == indices[frame-1]:
                cadence[field - shown[j][2]] += 1
        if not matched or not convert_clocks or not all_conversions:
            raise ValueError(f'{directory}: no complete display phases in {name}')
        print(json.dumps(dict(arm=directory.name, scene=name, first=first, last=stop-1, frames=stop-first,
                              ready_frames=ready_frames, matched_ready_and_shown=matched,
                              ready_without_show=ready_frames-matched, ready_intervals_sampled=len(ready_intervals),
                              ready_interval_ms=mean_ms(ready_intervals), copy_ms=mean_ms(copy_clocks),
                              rejected_copy_frames=copy_rejects, conversion_ms=mean_ms(convert_clocks),
                              matched_conversions=len(convert_clocks), conversion_wait_ms=mean_ms(waits),
                              conversion_waits=len(waits), queue_to_show_fields=round(mean(handoffs), 3),
                              show_cadence_fields=dict(sorted(cadence.items())),
                              conversions=len(all_conversions), converted_pixels=sum(e[-2] for e in all_conversions),
                              full_screen_conversions=sum(e[-2] == 64000 for e in all_conversions),
                              repeated_copy_ordinal_conversions=sum(n-1 for n in by_copy.values()),
                              rejected_brackets=rejects)), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dos_trace', type=Path)
    ap.add_argument('amiga', type=Path, nargs='+')
    ap.add_argument('--window', metavar='FIRST:LAST', action='append', default=[],
                    help='report an inclusive range of DOS frame numbers')
    args = ap.parse_args()
    _, dos, _ = intro.read_dos(args.dos_trace)
    indices = intro.anchors(dos)
    if args.window:
        windows = []
        for spec in args.window:
            try:
                first, last = map(int, spec.split(':'))
            except ValueError:
                ap.error('--window expects FIRST:LAST')
            if not 1 <= first < last <= len(indices):
                ap.error(f'--window must contain at least two frames within 1–{len(indices)}')
            windows.append((first, last + 1, f'frames {first}–{last}'))
    else:
        stops = [*intro.SCENES, len(indices) + 1]
        windows = [(first, stop, intro.SCENES[first]) for first, stop in zip(stops, stops[1:])
                   if first in {734, 1185, 1563, 1640, 1741, 2332}]
    for directory in args.amiga:
        report(directory, dos, indices, windows)


if __name__ == '__main__':
    main()
