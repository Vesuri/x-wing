#!/usr/bin/env python3
"""Compare the six intro cuts on DOS and Amiga using matched copy ordinals.

  intro_cuts.py record NAME
  intro_cuts.py report DOS_TRACE [AMIGA_DIR ...]
  intro_cuts.py shot-work DOS_TRACE AMIGA_DIR ...
  intro_cuts.py palette-work DOS_TRACE AMIGA_DIR ...
  intro_cuts.py files DOS_TRACE FRAME [--events]
  intro_cuts.py dac-record DOS_TRACE NAME
  intro_cuts.py dac-report DAC_TRACE AMIGA_DIR ...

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
WIDE_HANGAR = 1446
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
    ('fread', intro.FRONTEND, 0x11B2C, 0x11B31),
    ('input_clock', intro.FRONTEND, 0x11B43, 0x11B48),
    ('slot_table', intro.FRONTEND, 0x138CA, 0x138E8),
    ('slot_flags', intro.FRONTEND, 0x139EC, 0x13A1B),
    ('scene_setup', intro.FRONTEND, 0x0D908, 0x0D90D),
    ('interpolate', intro.FRONTEND, 0x10D3A, 0x10D3F),
)
POINTS = tuple((module, address, f'{name}_{edge}')
               for name, module, start, end in SPANS
               for address, edge in ((start, 'in'), (end, 'out')))
# The high-frequency reader and slot probes are priced in the wide hangar.
DETAIL_FIRST = next(i for i, (_, _, name) in enumerate(POINTS) if name == 'fread_in')
DETAIL_END = next(i for i, (_, _, name) in enumerate(POINTS) if name == 'scene_setup_in')
DAC_OUT = next(i for i, (_, _, name) in enumerate(POINTS) if name == 'dac_out')
PLATFORM_POINTS = tuple(f'{name}_{edge}'
                        for name in ('display_drain', 'io_handoff', 'os_window', 'raw_file')
                        for edge in ('in', 'out'))

SHOT_FRAMES = ((734, 1027), (1185, 1445), (1563, 1639), (1741, 1881))
SHOT_SPANS = (
    ('pit_wait', 0x0BA98, 0x0BAC3),
    ('sprite_draw_a', 0x0EB2C, 0x0EB31),
    ('sprite_decode_a', 0x0EB62, 0x0EB67),
    ('sprite_draw_b', 0x0EC37, 0x0EC3C),
    ('sprite_decode_b', 0x0EC97, 0x0EC9C),
    ('mirror_draw', 0x0F0E7, 0x0F0EC),
)
SHOT_POINTS = tuple((intro.FRONTEND, address, f'{name}_{edge}')
                    for name, start, end in SHOT_SPANS
                    for address, edge in ((start, 'in'), (end, 'out')))
PALETTE_FRAMES = ((881, 1027), (1316, 1445), (1802, 1811))
PALETTE_POINTS = SHOT_POINTS + tuple(
    (module, address, f'{name}_{edge}')
    for name, module, start, end in (
        ('palette_copy', intro.FRONTEND, 0x06104, 0x06209),
        ('palette_compare', intro.FRONTEND, 0x062B6, 0x063E4),
        *(span for span in SPANS if span[0] in {'read', 'open', 'seek', 'close'}),
    )
    for address, edge in ((start, 'in'), (end, 'out')))
LAUNCH_FRAMES = ((1641, 1740), (1742, 1881))
LAUNCH_BURST = (1802, 1811)
LAUNCH_SPANS = (
    ('animation', 0x0DA4A, 0x0DA4F),       # +073C4
    ('sprite_layer', 0x0EBA8, 0x0ECB8),
    ('aux_sprite', 0x0F08B, 0x0F090),      # +1724C
    ('rectangle_blit', 0x16792, 0x167ED),
    ('composition', 0x0DC20, 0x0DC77),
    ('composition_palette', 0x0DC51, 0x0DC56),  # +04AEC
    ('rectangle_update', 0x0DC19, 0x0DC1E),     # +0DDC2
    ('rectangle_clip', 0x11420, 0x11503),
    ('post_draw', 0x0DC78, 0x0DCF5),
    ('resource_lock', 0x131BC, 0x1328C),
    ('resource_unlock', 0x1328E, 0x132C1),
)
LAUNCH_POINTS = PALETTE_POINTS + tuple(
    (intro.FRONTEND, address, f'{name}_{edge}')
    for name, start, end in LAUNCH_SPANS
    for address, edge in ((start, 'in'), (end, 'out'))) + (
        (intro.FRONTEND, 0x114E3, 'rectangle_clip_out'),
    )


def shot_bounds(dos):
    """Copy counts at the first return of the first and last frames."""
    anchors = intro.anchors(dos)
    return [(anchors[first - 1] + 1, anchors[last - 1] + 1) for first, last in SHOT_FRAMES]


def interval_bounds(dos, frames):
    anchors = intro.anchors(dos)
    return [(anchors[first - 2] + 1, anchors[last - 1] + 1) for first, last in frames]


def palette_bounds(dos):
    return interval_bounds(dos, PALETTE_FRAMES)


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


def record_dac(trace, name):
    copies, rows = read_dos(trace)
    anchor = intro.anchors(copies)[WIDE_HANGAR - 1]
    first, last = copies[anchor - 1].ms, copies[anchor].ms
    returns = [float(row['ms']) for row in rows if row['name'] == 'dac_out']
    prior = bisect_left(returns, first)
    count = sum(first <= t <= last for t in returns)
    if count != 32:
        raise ValueError(f'{trace}: {count} DAC returns in the wide-hangar cut, expected 32')
    site = f'{intro.FRONTEND}+{SPANS[2][3]:05x}'
    shots = [f'dac-1@{site}#{prior + 1}', *(f'dac-{n}@{site}' for n in range(2, count + 1))]
    return subprocess.call([sys.executable, str(Path(__file__).with_name('pc_run.py')), name,
                            '--fastyes', '--time-limit', str(int(last / 1000) + 10),
                            '--snapshots', ','.join(shots), '--exit-after', f'dac-{count}'])


def report_dac(trace, directories):
    if (trace / 'exit.txt').read_text().strip() != 'snapshot dac-32':
        raise ValueError(f'{trace}: DOS DAC recording lacks its final snapshot')
    original = [(trace / f'snap-dac-{n}' / 'dac.bin').read_bytes() for n in range(1, 33)]
    if any(len(palette) != 768 for palette in original):
        raise ValueError(f'{trace}: incomplete DOS DAC data')
    for directory in directories:
        intro.read_amiga(directory)
        log = (directory / 'gdb.log').read_text()
        counts = re.findall(r'^INTRO_DAC_STEPS (\d+) (\d+)$', log, re.M)
        if len(counts) != 1 or not all(int(value) for value in counts[0]):
            raise ValueError(f'{directory}: no wide-hangar DAC or display trace')
        uploads, shows = (intro.records(directory, name, '>II768s', int(count))
                          for count, name in zip(counts[0], ('dac-uploads', 'dac-shown')))
        if [palette for _, _, palette in uploads] != original:
            raise ValueError(f'{directory}: shadow DAC bytes differ from the DOS uploads')
        # A palette can be published more than once when only the pixels change.
        # Equal successive DOS steps are indistinguishable on the display.
        distinct = [p for i, p in enumerate(original) if i == 0 or p != original[i - 1]]
        matched = [0] * (len(distinct) + 1)
        for _, _, palette in shows:
            previous = matched[:]
            for i, step in enumerate(distinct, 1):
                matched[i] = max(previous[i], matched[i - 1], previous[i - 1] + int(step == palette))
        shown = {palette for _, _, palette in shows}
        elapsed = lambda i, j: round(intro.beam_clocks(*uploads[i][:2], *uploads[j][:2]) / 3546.895, 3)
        print(json.dumps(dict(arm=directory.name, uploads=len(uploads), copper_handoffs=len(shows),
                              distinct_dos_steps=len(distinct), ordered_steps_shown=matched[-1],
                              palettes_outside_dos_steps=len(shown - set(original)),
                              fade_out_ms=elapsed(0, 15), fade_in_ms=elapsed(16, 31))), flush=True)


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
        details['loader_fread_without_dos_ms'] = round(
            sum(b - a - covered_ms(services, a, b) for a, b in spans['fread']), 3)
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
    detail = {name for _, _, name in POINTS[DETAIL_FIRST:DETAIL_END]}
    for frame in FRAMES:
        n = anchors[frame - 1]
        lo, hi = dos[n - 1].ms, dos[n].ms
        events = ((r['name'], float(r['ms']) - lo) for r in rows if r['name'].endswith(('_in', '_out'))
                  and lo <= float(r['ms']) <= hi and (frame == WIDE_HANGAR or r['name'] not in detail))
        show_report('DOS', frame, events, hi - lo)

    for directory in directories:
        _, amiga, shown, _, _ = intro.read_amiga(directory)
        intro.check_sequence(dos, amiga)
        copies = intro.records(directory, 'copies', '>IIIIHH', len(amiga))
        text = (directory / 'gdb.log').read_text()
        match = re.findall(r'^INTRO_PHASES (\d+)\n(?:INTRO_DAC_STEPS \d+ \d+\n)?INTRO_CUTS (\d+)$', text, re.M)
        if len(match) != 1:
            raise ValueError(f'{directory}: missing unique cut and display endpoints')
        conversion_count, event_count = map(int, match[0])
        conversions = intro.records(directory, 'conversions', '>IIIIII', conversion_count)
        events = intro.records(directory, 'cuts', '>IIII', event_count)
        names = tuple(name for _, _, name in POINTS) + PLATFORM_POINTS
        if any(copy not in bounds_set or tag >= len(names) for copy, _, _, tag in events):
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
            show_report(directory.name, frame, ((names[tag], to_ms(f, b)) for f, b, tag in section),
                        cut_ms, beam=True, conversions=inside, cut_conversions=len(inside),
                        cut_converted_pixels=cut_pixels, cut_conversion_ms=round(sum(b - a for a, b in inside), 3),
                        io_ms=io_ms, cut_outside_io_ms=round(cut_ms - io_ms, 3),
                        first_new_frame_shown=shown_copy == last,
                        last_copy_to_show_ms=displayed * 20 - amiga[last - 1].ms,
                        conversion_ms=round(intro.beam_clocks(f0, b0, f1, b1) / 3546.895, 3) if pixels else 0,
                        converted_pixels=pixels, queue_to_show_ms=(displayed - queued) * 20)


def work_capture(directory, dos):
    _, amiga, _, _, _ = intro.read_amiga(directory)
    intro.check_sequence(dos, amiga)
    copies = intro.records(directory, 'copies', '>IIIIHH', len(amiga))
    log = (directory / 'gdb.log').read_text()
    endpoints = re.findall(r'^INTRO_PHASES (\d+)\nINTRO_CUTS (\d+)$', log, re.M)
    if len(endpoints) != 1:
        raise ValueError(f'{directory}: missing unique work endpoint')
    n_conversions, n_events = map(int, endpoints[0])
    return (copies, intro.records(directory, 'conversions', '>IIIIII', n_conversions),
            intro.records(directory, 'cuts', '>IIII', n_events))


def report_shot_work(trace, directories):
    dos, dos_probes = read_dos(trace)
    ranges = shot_bounds(dos)
    for (first, last), (lo, hi) in zip(SHOT_FRAMES, ranges):
        begin, end = dos[lo - 1].ms, dos[hi - 1].ms
        pit = [(row['name'], float(row['ms']) - begin) for row in dos_probes
               if row['name'] in ('pit_wait_in', 'pit_wait_out') and begin <= float(row['ms']) <= end]
        counts, _, spans = summarize(pit, end - begin)
        if counts['pit_wait'] != last - first:
            raise ValueError(f'{trace}: incomplete PIT probes in {intro.SCENES[first]}')
        print(json.dumps(dict(arm='DOS', scene=intro.SCENES[first], intervals=last-first,
                              elapsed_ms=round(end-begin, 3), pit_wait_ms=round(
                                  sum(b-a for a, b in spans['pit_wait']), 3))), flush=True)

    names = tuple(name for _, _, name in SHOT_POINTS) + PLATFORM_POINTS
    for directory in directories:
        copies, conversions, events = work_capture(directory, dos)
        if any(tag >= len(names) or not any(lo <= copy < hi for lo, hi in ranges)
               for copy, _, _, tag in events):
            raise ValueError(f'{directory}: unexpected shot-work event')
        for (first, last), (lo, hi) in zip(SHOT_FRAMES, ranges):
            start, end = copies[lo - 1][2:4], copies[hi - 1][2:4]
            elapsed_ms = intro.beam_clocks(*start, *end) / 3546.895
            clocks = ((names[tag], intro.beam_clocks(*start, f, b) / 3546.895)
                      for copy, f, b, tag in events if lo <= copy < hi and tag < len(SHOT_POINTS))
            counts, rejects, spans = summarize(clocks, elapsed_ms, beam=True)
            decode = spans['sprite_decode_a'] + spans['sprite_decode_b']
            draw = spans['sprite_draw_a'] + spans['sprite_draw_b']
            if counts['pit_wait'] != last - first or not decode or (first == 1563 and not spans['mirror_draw']):
                raise ValueError(f'{directory}: missing pacing or draw probes in {intro.SCENES[first]}')
            converted, pixels = within_cut(conversions, start, end)
            copy_spans, bad_copies = [], 0
            for f0, b0, f1, b1, _, _ in copies[lo:hi]:
                try:
                    begin = intro.beam_clocks(*start, f0, b0) / 3546.895
                    finish = begin + intro.beam_clocks(f0, b0, f1, b1) / 3546.895
                except ValueError:
                    bad_copies += 1
                    continue
                copy_spans.append((begin, finish))
            measured = dict(pit_wait=spans['pit_wait'], sprite_decode=decode, sprite_draw=draw,
                            mirror_draw=spans['mirror_draw'], copy=copy_spans, conversion=converted)
            covered = covered_ms([p for group in measured.values() for p in group], 0, elapsed_ms)
            print(json.dumps(dict(arm=directory.name, scene=intro.SCENES[first], intervals=last-first,
                                  elapsed_ms=round(elapsed_ms, 3),
                                  spans_ms={k: round(sum(b-a for a, b in v), 3) for k, v in measured.items()},
                                  counts={k: len(v) for k, v in measured.items()},
                                  rejected_brackets=dict(rejects, copy=bad_copies), converted_pixels=pixels,
                                  conversion_inside_wait_ms=round(sum(covered_ms(converted, a, b)
                                                                     for a, b in spans['pit_wait']), 3),
                                  outside_brackets_ms=round(elapsed_ms-covered, 3))), flush=True)

def report_palette_work(trace, directories):
    dos, probes = read_dos(trace)
    anchors = intro.anchors(dos)
    ranges = palette_bounds(dos)
    names = tuple(name for _, _, name in PALETTE_POINTS) + PLATFORM_POINTS
    palette = ('palette_copy', 'palette_compare')
    file_ops = ('read', 'open', 'seek', 'close')
    file_entries = {name + '_in' for name in file_ops}
    dos_files = [(float(row['ms']), row['name'][:-3]) for row in probes if row['name'] in file_entries]
    if not dos_files:
        raise ValueError(f'{trace}: no DOS file probes for comparison')
    for directory in directories:
        copies, conversions, events = work_capture(directory, dos)
        if any(tag >= len(names) or not any(lo <= copy < hi for lo, hi in ranges)
               for copy, _, _, tag in events):
            raise ValueError(f'{directory}: unexpected palette-work event')
        for (first, last), (lo, hi) in zip(PALETTE_FRAMES, ranges):
            start, end = copies[lo - 1][2:4], copies[hi - 1][2:4]

            def clock(f, b):
                return intro.beam_clocks(*start, f, b) / 3546.895

            elapsed_ms = clock(*end)
            measured = ((names[tag], clock(f, b)) for copy, f, b, tag in events if lo <= copy < hi)
            counts, rejects, spans = summarize(measured, elapsed_ms, beam=True)
            if not all(spans[n] for n in palette) or counts['pit_wait'] != last - first + 1:
                raise ValueError(f'{directory}: incomplete palette or pacing probes at frames {first}–{last}')
            spans['conversion'], _ = within_cut(conversions, start, end)
            for f0, b0, f1, b1, _, _ in copies[lo:hi]:
                try:
                    begin = clock(f0, b0)
                    length = intro.beam_clocks(f0, b0, f1, b1) / 3546.895
                except ValueError:
                    rejects['copy'] += 1
                    continue
                spans['copy'].append((begin, begin + length))

            def cost(group, a=0, b=elapsed_ms):
                return round(covered_ms([pair for name in group for pair in spans[name]], a, b), 3)

            def frame_cost(frame):
                prev, cur = anchors[frame - 2:frame]
                a, b = clock(*copies[prev][2:4]), clock(*copies[cur][2:4])
                dos_ms = dos[cur].ms - dos[prev].ms
                amiga_ms = (copies[cur][2] - copies[prev][2]) * 20
                work = dict(palette=palette, decode=('sprite_decode_a', 'sprite_decode_b'),
                            sprites=('sprite_draw_a', 'sprite_draw_b'), conversion=('conversion',), copy=('copy',),
                            file=file_ops, raw_file=('raw_file',), os_window=('os_window',),
                            io_handoff=('io_handoff',), display_drain=('display_drain',), pacing=('pit_wait',))
                durations = {name: cost(group, a, b) for name, group in work.items()}
                covered = covered_ms([pair for group in work.values() for name in group for pair in spans[name]], a, b)
                return dict(frame=frame, dos_ms=round(dos_ms, 3), amiga_ms=amiga_ms,
                            excess_ms=round(amiga_ms - dos_ms, 3), beam_ms=round(b - a, 3),
                            io_ms=(copies[cur][4] - copies[prev][4]) * 20, spans_ms=durations,
                            dos_files=Counter(name for ms, name in dos_files if dos[prev].ms <= ms < dos[cur].ms),
                            outside_ms=round(b - a - covered, 3))

            frames = [frame_cost(frame) for frame in range(first, last + 1)]
            largest = sorted(frames, key=lambda row: row['excess_ms'], reverse=True)[:6]
            watched = [row for row in frames if row['frame'] in (
                981, 1423, 1424, 1427, 1428, 1429, 1430, 1433, 1802, 1805)]
            print(json.dumps(dict(arm=directory.name, frames=[first, last], elapsed_ms=round(elapsed_ms, 3),
                                  palette_copy_ms=cost(palette[:1]), palette_compare_ms=cost(palette[1:]),
                                  counts=counts, rejected_brackets=rejects, largest=largest, watched=watched)),
                  flush=True)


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
    dac_capture = sub.add_parser('dac-record')
    dac_capture.add_argument('dos', type=Path)
    dac_capture.add_argument('name')
    dac_check = sub.add_parser('dac-report')
    dac_check.add_argument('dos', type=Path)
    dac_check.add_argument('amiga', type=Path, nargs='+')
    check = sub.add_parser('report')
    check.add_argument('dos', type=Path)
    check.add_argument('amiga', type=Path, nargs='*')
    shots = sub.add_parser('shot-work')
    shots.add_argument('dos', type=Path)
    shots.add_argument('amiga', type=Path, nargs='+')
    palette = sub.add_parser('palette-work')
    palette.add_argument('dos', type=Path)
    palette.add_argument('amiga', type=Path, nargs='+')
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
        elif args.command == 'dac-record':
            return record_dac(args.dos, args.name)
        elif args.command == 'dac-report':
            report_dac(args.dos, args.amiga)
        elif args.command == 'shot-work':
            report_shot_work(args.dos, args.amiga)
        elif args.command == 'palette-work':
            report_palette_work(args.dos, args.amiga)
        else:
            report(args.dos, args.amiga)
    except (ValueError, OSError) as error:
        ap.exit(1, f'{error}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
