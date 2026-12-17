#!/usr/bin/env python3
"""Read native sprite packet counters from perf_film.py --intro-sprite-census.

  intro_sprite_census.py DOS_TRACE AMIGA_DIR [AMIGA_DIR ...] [--launch]
"""

import argparse
import json
from pathlib import Path
import re

import intro_timing as intro
from intro_cuts import LAUNCH_BURST, LAUNCH_FRAMES

WINDOWS = ((881, 1027), (1361, 1368), (1401, 1408), (1428, 1444), (1802, 1811))
LAUNCH_WINDOWS = (LAUNCH_FRAMES[0], (LAUNCH_FRAMES[1][0], LAUNCH_BURST[0] - 1),
                  LAUNCH_BURST, (LAUNCH_BURST[1] + 1, LAUNCH_FRAMES[1][1]))
SCALARS = ('plain_rows', 'coded_rows', 'plain_pixels', 'coded_pixels', 'refills', 'ems_refills',
           'single_long_repeat_rows')
PACKETS = ('literal', 'repeat')
SIZES = 128
WORDS = len(SCALARS) + len(PACKETS) * SIZES


def headers(dos, windows=WINDOWS):
    anchors = intro.anchors(dos)
    bounds = ', '.join(f'{{{anchors[first-1]}, {anchors[last]}}}' for first, last in windows)
    c = (f'#define INTRO_SPRITE_WORDS {WORDS}u\n'
         f'static const uint32_t intro_sprite_windows[][2] = {{{bounds}}};\n')
    offsets = [(name, i) for i, name in enumerate(SCALARS)]
    offsets += [(name, len(SCALARS) + i * SIZES) for i, name in enumerate(PACKETS)]
    asm = ''.join(f'CENSUS_{name.upper()} equ {index * 4}\n' for name, index in offsets)
    return c, asm


def report(dos_trace, directory, windows=WINDOWS):
    _, dos, _ = intro.read_dos(dos_trace)
    _, copies, _, _, _ = intro.read_amiga(directory)
    intro.check_sequence(dos, copies)
    log = (directory / 'gdb.log').read_text()
    if re.findall(r'^INTRO_SPRITE_CENSUS (\d+)$', log, re.M) != [str(len(windows))]:
        raise ValueError(f'{directory}: missing sprite census endpoint')
    rows = intro.records(directory, 'sprite-census', '>' + 'I' * WORDS, 2 * len(windows))
    for (first, last), decode, draw in zip(windows, rows[::2], rows[1::2]):
        for name, row in (('decode', decode), ('draw', draw)):
            stats = dict(zip(SCALARS, row))
            hist = {}
            for i, kind in enumerate(PACKETS):
                start = len(SCALARS) + i * SIZES
                hist[kind] = {n: count for n, count in enumerate(row[start:start + SIZES]) if count}
            coded = sum(n * count for sizes in hist.values() for n, count in sizes.items())
            require_coded = windows == WINDOWS or (first, last) == LAUNCH_BURST
            if ((name == 'decode' and require_coded and not coded) or bool(stats['coded_rows']) != bool(coded)
                    or stats['ems_refills'] > stats['refills']
                    or (name == 'draw' and coded != stats['coded_pixels'])):
                raise ValueError(f'{directory}: inconsistent {name} counts at frame {first}')
            print(json.dumps(dict(arm=directory.name, first=first, last=last, native=name, **stats,
                                  scratch_pixels=coded if name == 'decode' else 0,
                                  visible_pixels=stats['plain_pixels'] + stats['coded_pixels'], **hist)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dos', type=Path)
    parser.add_argument('amiga', type=Path, nargs='+')
    parser.add_argument('--launch', action='store_true')
    args = parser.parse_args()
    for directory in args.amiga:
        report(args.dos, directory, LAUNCH_WINDOWS if args.launch else WINDOWS)


if __name__ == '__main__':
    main()
