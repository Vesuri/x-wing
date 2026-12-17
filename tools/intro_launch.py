#!/usr/bin/env python3
"""Compare launch cadence, caller costs and original input shapes by DOS frame."""

import argparse
from collections import Counter, defaultdict
import json
from math import ceil
from pathlib import Path
from statistics import mean, median

import intro_cuts as cuts
from intro_sprite_census import LAUNCH_WINDOWS
import intro_timing as intro

CONTROL, BEFORE, BURST, AFTER = LAUNCH_WINDOWS
WINDOWS = (
    ('hangar prep', (CONTROL,)),
    ('launch', (cuts.LAUNCH_FRAMES[1],)),
    ('burst', (BURST,)),
    ('rest of launch', (BEFORE, AFTER)),
)
SHAPE_WORDS = dict(decode_a=7, decode_b=7, rectangle_blit=9, rectangle_clip=3,
                   resource_lock=1, resource_unlock=1, aux_sprite=6)
COPY_CALLERS = ('rectangle_update', 'rectangle_clip')


def quantiles(values):
    return dict(mean_ms=round(mean(values), 3), median_ms=round(median(values), 3),
                p95_ms=round(sorted(values)[ceil(.95 * len(values)) - 1], 3))


def cadence(dos, directories):
    anchors = intro.anchors(dos)
    for directory in (None, *directories):
        arm = 'DOS'
        copies = dos
        ready = None
        if directory is not None:
            arm = directory.name
            _, copies, _, _, _ = intro.read_amiga(directory)
            intro.check_sequence(dos, copies)
            if (directory / 'ready.bin').is_file():
                ready = intro.records(directory, 'ready', '>II', len(copies))
        for name, windows in WINDOWS:
            frames = [f for first, last in windows for f in range(first, last + 1)]
            durations = [copies[anchors[f-1]].ms - copies[anchors[f-2]].ms for f in frames]
            row = dict(arm=arm, window=name, intervals=len(frames), elapsed_ms=round(sum(durations), 3),
                       **quantiles(durations))
            if ready is not None:
                clocks = []
                for f in frames:
                    prev, cur = ready[anchors[f-1]-1], ready[anchors[f]-1]
                    if prev[0] and cur[0]:
                        clocks.append(intro.beam_clocks(*prev, *cur) / 3546.895)
                if len(clocks) != len(frames):
                    raise ValueError(f'{directory}: missing ready stamps in {name}')
                row['ready_ms'] = round(mean(clocks), 3)
            print(json.dumps(row))


def complete_brackets(window, first_end, last_start, directory):
    indices = defaultdict(list)
    for i, (_, _, _, name) in enumerate(window):
        kind, _ = name.rsplit('_', 1)
        if kind in COPY_CALLERS:
            indices[kind].append(i)

    discard = set()
    partial = Counter()
    # At the copy fences, only the enclosing callers can have a partial bracket.
    for kind, tagged in indices.items():
        first, last = tagged[0], tagged[-1]
        if window[first][3] == kind + '_out':
            if window[first][0] > first_end:
                raise ValueError(f'{directory}: missing {kind} entry after the first interval')
            discard.add(first)
            partial[kind] += 1
        if window[last][3] == kind + '_in':
            if window[last][0] <= last_start:
                raise ValueError(f'{directory}: missing {kind} return before the last interval')
            discard.add(last)
            partial[kind] += 1
    return [event for i, event in enumerate(window) if i not in discard], partial


def work(dos, directory):
    copies, conversions, events = cuts.work_capture(directory, dos)
    anchors = intro.anchors(dos)
    names = tuple(name for _, _, name in cuts.LAUNCH_POINTS) + cuts.PLATFORM_POINTS
    ranges = cuts.interval_bounds(dos, cuts.LAUNCH_FRAMES)
    if any(tag >= len(names) or not any(lo <= copy < hi for lo, hi in ranges)
           for copy, _, _, tag in events):
        raise ValueError(f'{directory}: unexpected launch probe')
    groups = dict(decode=('sprite_decode_a', 'sprite_decode_b'),
                  draw=('sprite_draw_a', 'sprite_draw_b', 'mirror_draw'),
                  palette=('palette_copy', 'palette_compare'),
                  file=('read', 'close', 'open', 'seek', 'raw_file', 'os_window', 'io_handoff', 'display_drain'),
                  c2p=('conversion',), copy=('copy',), pacing=('pit_wait',),
                  **{name: (name,) for name, _, _ in cuts.LAUNCH_SPANS})
    frames = []
    for (first, last), (lo, hi) in zip(cuts.LAUNCH_FRAMES, ranges):
        start, end = copies[lo-1][2:4], copies[hi-1][2:4]

        def clock(f, b):
            return intro.beam_clocks(*start, f, b) / 3546.895

        window = [(copy, f, b, names[tag]) for copy, f, b, tag in events if lo <= copy < hi]
        complete, partial = complete_brackets(window, anchors[first - 1], anchors[last - 2], directory)
        measured = [(name, clock(f, b)) for _, f, b, name in complete]
        counts, rejects, spans = cuts.summarize(measured, clock(*end), beam=True)
        once_per_frame = ('pit_wait', 'animation', 'rectangle_blit', 'composition', 'post_draw')
        missing = [name for name in once_per_frame if counts[name] != last - first + 1]
        missing += [name for name in ('sprite_decode_b', 'sprite_layer', 'rectangle_clip', 'rectangle_update')
                    if not counts[name]]
        if missing:
            raise ValueError(f'{directory}: incomplete probes at frames {first}–{last}: {missing}')
        spans['conversion'], _ = cuts.within_cut(conversions, start, end)
        for f0, b0, f1, b1, _, _ in copies[lo:hi]:
            try:
                start_ms = clock(f0, b0)
                length = intro.beam_clocks(f0, b0, f1, b1) / 3546.895
            except ValueError:
                rejects['copy'] += 1
                continue
            spans['copy'].append((start_ms, start_ms + length))
        intervals = {key: [pair for n in group for pair in spans[n]] for key, group in groups.items()}
        union = [pair for group in intervals.values() for pair in group]
        for f in range(first, last + 1):
            prev, cur = anchors[f-2:f]
            a, b = clock(*copies[prev][2:4]), clock(*copies[cur][2:4])
            costs = {key: round(cuts.covered_ms(pairs, a, b), 3) for key, pairs in intervals.items()}
            hits = {n: sum(a <= s < b for s, _ in spans[n]) for n, _, _ in cuts.LAUNCH_SPANS}
            dos_ms = dos[cur].ms - dos[prev].ms
            amiga_ms = (copies[cur][2] - copies[prev][2]) * 20
            frames.append(dict(frame=f, dos_ms=round(dos_ms, 3), amiga_ms=amiga_ms,
                               excess_ms=round(amiga_ms - dos_ms, 3), beam_ms=round(b - a, 3),
                               outside_ms=round(b - a - cuts.covered_ms(union, a, b), 3),
                               calls=hits, spans_ms=costs))
        print(json.dumps(dict(arm=directory.name, first=first, last=last, counts=counts, rejected=rejects,
                              partial=partial)))

    for name, windows in WINDOWS:
        selected = [row for row in frames if any(lo <= row['frame'] <= hi for lo, hi in windows)]
        costs = {key: round(mean(row['spans_ms'][key] for row in selected), 3) for key in groups}
        medians = {key: round(median(row['spans_ms'][key] for row in selected), 3) for key in groups}
        hits = {key: sum(row['calls'][key] for row in selected) for key, _, _ in cuts.LAUNCH_SPANS}
        largest = sorted(selected, key=lambda row: row['excess_ms'], reverse=True)[:6]
        row = dict(arm=directory.name, window=name, intervals=len(selected), calls=hits, mean_spans_ms=costs,
                   median_spans_ms=medians, mean_outside_ms=round(mean(row['outside_ms'] for row in selected), 3),
                   largest=largest)
        if name == 'burst':
            row['frames'] = selected
        print(json.dumps(row))


def signed(value):
    return (value ^ 0x8000) - 0x8000


def shapes(trace, reference_trace):
    dos, events = cuts.read_dos(trace)
    reference, _ = cuts.read_dos(reference_trace)
    intro.check_sequence(reference, dos)
    anchors = intro.anchors(dos)
    if anchors != intro.anchors(reference):
        raise ValueError(f'{trace}: DOS frame anchors differ from the timing tape')
    for name, windows in WINDOWS:
        calls = Counter()
        shape = defaultdict(Counter)
        ranges = [(dos[anchors[first-2]].ms, dos[anchors[last-1]].ms) for first, last in windows]
        for event in events:
            kind = event['name']
            if kind not in SHAPE_WORDS or not any(lo <= float(event['ms']) < hi for lo, hi in ranges):
                continue
            args = [int(s, 16) for s in event['args'].split()]
            if len(args) < SHAPE_WORDS[kind]:
                raise ValueError(f'{trace}: incomplete DOS stack sample for {kind}')
            calls[kind] += 1
            if kind in ('decode_a', 'decode_b'):
                # These probes are on CALL FAR, before the return pair is pushed.
                # X and Y are the first two sampled words.
                _, _, left, top, right, bottom, stride = args[:7]
                shape[kind + '_clip'].update([(signed(left), signed(top), signed(right), signed(bottom), stride)])
            elif kind == 'rectangle_blit':
                shape[kind].update([tuple(args[6:9])])
            elif kind == 'rectangle_clip':
                shape[kind + '_operation'].update([args[2]])
            elif kind in ('resource_lock', 'resource_unlock'):
                shape[kind + '_handle'].update([args[0]])
            elif kind == 'aux_sprite':
                # At the call site the tracer skips the source pointer.
                shape[kind + '_xywh_flip'].update([(signed(args[0]), signed(args[1]), *args[2:6])])
        missing = [kind for kind in SHAPE_WORDS if kind != 'decode_a' and not calls[kind]]
        if missing:
            raise ValueError(f'{trace}: missing input-shape probes in {name}: {missing}')
        print(json.dumps(dict(window=name, calls=calls,
                              shape={k: dict(distinct=len(c), most_common=c.most_common(12))
                                     for k, c in shape.items()})))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command', choices=('cadence', 'work', 'shapes'))
    ap.add_argument('trace', type=Path)
    ap.add_argument('directories', type=Path, nargs='+')
    args = ap.parse_args()
    if args.command == 'shapes':
        if len(args.directories) != 1:
            ap.error('shapes needs one DOS timing trace to check the anchor tape')
        shapes(args.trace, args.directories[0])
        return
    dos, _ = cuts.read_dos(args.trace)
    if args.command == 'cadence':
        cadence(dos, args.directories)
    else:
        for directory in args.directories:
            work(dos, directory)


if __name__ == '__main__':
    main()
