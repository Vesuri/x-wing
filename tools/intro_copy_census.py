#!/usr/bin/env python3
"""Count copy work and converted pixels in the 030 intro instruction profiles.

  tools/intro_copy_census.py DOS_TRACE PROFILE_DIR ELF [--animation | --credits]

The profile starts after the spot-check frame in perf_film.py's intro survey.
Count the next eight complete, matched frames, stopping before the next copy.
The resulting counts are workload measurements, not 040 time estimates.
"""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

from amigaxdev import barto
import intro_timing as intro
from profile_report import symbols

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from port import LOADSEG


class SpriteWork:
    """Count the decoder and draw's native scopes, including their shared helpers."""

    def __init__(self, elf, names, sym):
        self.entries = {sym['rt_hle_sprite_decode']: 'sprite_decode', sym['rt_hle_sprite_draw']: 'sprite_draw'}
        self.refill, self.guard = min(pc for pc, name in names if name == 'refill'), sym['rt_ems_ds']
        end = sym['rt_hle_crawl_row']
        disasm = subprocess.check_output(['m68k-amiga-elf-objdump', '-d', '--no-show-raw-insn',
                                         f'--start-address={min(self.entries)}', f'--stop-address={end}', elf],
                                        text=True)
        self.stores = {int(pc, 16): {'b': 1, 'w': 2, 'l': 4}[size] for pc, size in re.findall(
            r'^\s*([a-f0-9]+):\s+move\.([bwl]) (?:-\(a0\)|d[04]),-\(a1\)$', disasm, re.M)}
        if not self.stores:
            raise ValueError('could not identify sprite stores')
        self.scratch = (LOADSEG + 0x3a07) * 16 + 0x5dae
        self.scratch_end = (LOADSEG + 0x3a07) * 16 + 0x10000
        self.active = None
        self.sp = 0

    def instruction(self, pc, cycles, regs, stats):
        sp = regs[15]
        if 0x200000 <= sp < 0x210000:
            return
        if self.active and sp > self.sp:
            kind = {0: 'declines', 1: 'returns', 2: 'continues', 3: 'continues', 4: 'continues'}[regs[7]]
            stats[f'{self.active}_{kind}'] += 1
            self.active = None
        if pc in self.entries:
            self.active, self.sp = self.entries[pc], sp
            stats[f'{self.active}_calls'] += 1
        if self.active:
            stats[f'{self.active}_cycles'] += cycles
            if pc == self.refill:
                stats[f'{self.active}_refills'] += 1
            if pc == self.guard:
                stats[f'{self.active}_ems_guards'] += 1
            if pc in self.stores:
                dest = regs[14] - regs[9] + 1
                target = 'scratch' if self.scratch <= dest < self.scratch_end else 'visible'
                stats[f'{self.active}_{target}_pixels'] += self.stores[pc]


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


def count(path, elf, expected, next_site, animation=False, credits=False):
    names = symbols('m68k-amiga-elf-objdump', elf)
    sym = {name: pc for pc, name in names}
    sprites = SpriteWork(elf, names, sym) if animation else None
    rejected, guards, native_words, width_check = sites(elf, sym)
    generated_words = {sym['FE_1666D'], sym['FE_166A4']}
    generated_byte = sym['FE_16652']
    call = {sym[f'FE_{offset:05X}']: site for site, offset in enumerate(intro.CALL)}
    returned = {sym[f'FE_{offset:05X}']: site for site, offset in enumerate(intro.COPY)}
    c2p = sym['c2p_vga_030_k_init']
    mark = {sym['rt_vram_mark'], sym['rt_vram_mark_short']}
    glyph = {sym['FE_17BA8']: 'glyph_calls', sym['FE_17C6F']: 'glyph_pixels'} if credits else {}
    stats = Counter()
    declines = Counter()
    widths = Counter()
    fallback_sites = Counter()
    pcs = [pc for pc, _ in names]
    trace = barto.load(path)
    base = trace.sections[0]
    active = None
    previous = None
    started = False
    for field in trace.fields:
        for absolute, cycles, regs in trace.instructions(field):
            if absolute is None:
                continue
            pc = absolute - base
            if pc in call:
                n = stats['copy_returns']
                if n == len(expected) and call[pc] == next_site:
                    result = dict(stats)
                    if fallback_sites:
                        result['vram_ds_sites'] = dict(fallback_sites)
                    return result, dict(declines), dict(widths)
                if active is not None or n >= len(expected) or call[pc] != expected[n]:
                    raise ValueError(f'{path}: copy start mismatch at call {n + 1}')
                active = call[pc]
                started = True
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
            if (sprites or credits) and started:
                stats['cycle_units'] += cycles
                if sprites:
                    sprites.instruction(pc, cycles, regs, stats)
                if pc in glyph:
                    stats[glyph[pc]] += 1
                if active is not None:
                    stats['screen_copy_cycles'] += cycles
                if pc in mark:
                    stats['vram_marks'] += 1
                if pc == sym['rt_vram_ds']:
                    stats['vram_ds_fallbacks'] += 1
                    fallback_sites[names[bisect_right(pcs, previous) - 1][1]] += 1
            previous = pc
    raise ValueError(f'{path}: capture ended before the next matched frame')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dos_trace', type=Path)
    ap.add_argument('profiles', type=Path)
    ap.add_argument('elf', type=Path)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--animation', action='store_true', help='count sprite work at the five animation anchors')
    mode.add_argument('--credits', action='store_true', help='count glyph work and fallbacks at the credits anchors')
    ap.add_argument('--laser-profile', type=Path, help='also count the window from --scene laser --frames 0')
    args = ap.parse_args()
    _, dos, samples = intro.read_dos(args.dos_trace)
    indices = intro.anchors(dos)
    spots = (800, 1400, 1580, 1690, 1810) if args.animation else (1580, 1690, 2700)
    if args.credits:
        windows = [(frame, args.profiles / f'profile-{i}.bin')
                   for i, frame in enumerate(intro.CREDIT_PROFILES, 1)]
    else:
        windows = [(frame, args.profiles / f'profile-{i}.bin')
                   for i, (frame, _, _, _) in enumerate(intro.SHOTS, 1) if frame in spots]
    if args.laser_profile:
        laser = [sample for sample in samples if sample.size == 12540][2]
        frame = bisect_right([dos[i].ms for i in indices], laser.ms)
        windows.append((frame, args.laser_profile))
    for frame, profile in windows:
        ordinal = indices[frame]
        end = indices[frame + 8]
        stats, declines, widths = count(profile, args.elf,
                                        [event.site for event in dos[ordinal:end]], dos[end].site,
                                        animation=args.animation, credits=args.credits)
        if stats.get('native_entries') != end - ordinal or not stats.get('converted_pixels'):
            raise ValueError(f'frame {frame}: incomplete workload counts')
        print(json.dumps(dict(first_frame=frame+1, last_frame=frame+8, widths=widths, declines=declines, **stats)),
              flush=True)


if __name__ == '__main__':
    main()
