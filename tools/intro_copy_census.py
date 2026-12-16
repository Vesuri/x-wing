#!/usr/bin/env python3
"""Count copy work and converted pixels in the 030 intro instruction profiles.

  tools/intro_copy_census.py DOS_TRACE PROFILE_DIR ELF

The profile starts after the spot-check frame in perf_film.py's intro survey.
Count the next eight complete, matched frames, stopping before the next copy.
The resulting counts are workload measurements, not 040 time estimates.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

from amigaxdev import barto
import intro_timing as intro
from profile_report import symbols


def sites(elf, sym):
    """Locate native stores and the guard branches from this image's disassembly."""
    lo, hi = sym['rt_hle_screen_compare'], sym['rt_hle_sprite_decode']
    disasm = subprocess.check_output(['m68k-amiga-elf-objdump', '-d', '--no-show-raw-insn',
                                     f'--start-address={lo}', f'--stop-address={hi}', elf], text=True)
    code = [(int(addr, 16), insn) for addr, insn in re.findall(r'^\s*([a-f0-9]+):\s+(.+)$', disasm, re.M)]
    decline = next(i for i, (_, op) in enumerate(code) if op == 'moveq #0,d7' and code[i+1][1] == 'rts')
    rejected = {code[decline][0], code[decline-2][0]}
    guards = {}
    native_words = set()
    for i, (pc, op) in enumerate(code):
        target = re.match(r'b\w+\.\w ([a-f0-9]+) ', op)
        if target and int(target[1], 16) in rejected:
            guards[pc] = code[i-1][1]
        if re.fullmatch(r'move\.w d6,\((?:0|2),a1,d2\.l\)', op):
            native_words.add(pc)
    if len(native_words) < 2 or not guards:
        raise ValueError('could not identify copy stores and decline branches')
    width_check = next(pc for pc, op in code if op == 'cmp.w #320,d7')
    return rejected, guards, native_words, width_check


def count(path, elf, expected, next_site):
    sym = {name: pc for pc, name in symbols('m68k-amiga-elf-objdump', elf)}
    rejected, guards, native_words, width_check = sites(elf, sym)
    generated_words = {sym['FE_1666D'], sym['FE_166A4']}
    generated_byte = sym['FE_16652']
    call = {sym[f'FE_{offset:05X}']: site for site, offset in enumerate(intro.CALL)}
    returned = {sym[f'FE_{offset:05X}']: site for site, offset in enumerate(intro.COPY)}
    c2p = sym['c2p_vga_030_k_init']
    mark = {sym['rt_vram_mark'], sym['rt_vram_mark_short']}
    stats = Counter()
    declines = Counter()
    widths = Counter()
    trace = barto.load(path)
    base = trace.sections[0]
    active = None
    previous = None
    for field in trace.fields:
        for absolute, _, regs in trace.instructions(field):
            if absolute is None:
                continue
            pc = absolute - base
            if pc in call:
                n = stats['copy_returns']
                if n == len(expected) and call[pc] == next_site:
                    return dict(stats), dict(declines), dict(widths)
                if active is not None or n >= len(expected) or call[pc] != expected[n]:
                    raise ValueError(f'{path}: copy start mismatch at call {n + 1}')
                active = call[pc]
            elif pc in returned:
                if active is None and not stats['copy_returns']:
                    continue  # the spot-check return's hook may still be running
                if returned[pc] != active:
                    raise ValueError(f'{path}: unmatched copy return')
                active = None
                stats['copy_returns'] += 1
            elif active is not None:
                if pc == sym['rt_hle_screen_compare']:
                    stats['native_entries'] += 1
                if pc == width_check:
                    widths[regs[7] & 0xffff] += 1
                if pc in rejected and previous in guards:
                    declines[guards[previous]] += 1
                if pc in native_words or pc in generated_words:
                    stats['changed_words'] += 1
                if pc == generated_byte:
                    stats['changed_bytes'] += 1
                if pc in mark:
                    stats['copy_mark_calls'] += 1
            if pc == c2p and (active is not None or stats['copy_returns']):
                width, rows = regs[0], regs[2]
                if width % 32 or not 32 <= width <= 320 or not 1 <= rows <= 200:
                    raise ValueError(f'{path}: invalid C2P rectangle {width}×{rows}')
                stats['converted_pixels'] += width * rows
            previous = pc
    raise ValueError(f'{path}: capture ended before the next matched frame')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dos_trace', type=Path)
    ap.add_argument('profiles', type=Path)
    ap.add_argument('elf', type=Path)
    args = ap.parse_args()
    _, dos, _ = intro.read_dos(args.dos_trace)
    indices = intro.anchors(dos)
    for i, (frame, ordinal, _, _) in enumerate(intro.SHOTS, 1):
        if frame not in (1580, 1690, 2700):
            continue
        end = indices[frame + 8]
        stats, declines, widths = count(args.profiles / f'profile-{i}.bin', args.elf,
                                        [event.site for event in dos[ordinal:end]], dos[end].site)
        if stats.get('native_entries') != end - ordinal or not stats.get('converted_pixels'):
            raise ValueError(f'frame {frame}: incomplete workload counts')
        print(json.dumps(dict(first_frame=frame+1, last_frame=frame+8, widths=widths, declines=declines, **stats)),
              flush=True)


if __name__ == '__main__':
    main()
