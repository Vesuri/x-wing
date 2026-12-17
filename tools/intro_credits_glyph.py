#!/usr/bin/env python3
"""Price a five-pixel, unshadowed glyph span in the credits on DOS entry states.

Compare the generated row loop and an isolated 68k span painter against the
original x86 through the same return. The host checks the trial's entry
conditions. The 68k instruction count covers the span painter and its guest
writeback, and excludes the host guard. It is an instruction count, without
emulated beam time or a production native hook.
"""

import argparse
from itertools import combinations, groupby
from pathlib import Path
import random
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
import compute_oracle as oracle
import intro_timing
import m68k_blocks as blocks
import m68k_diff as m68k
from reference import frame
from test_sprite_decode import DRV_DS_SLOT
from translator import emit
from translator.ir import FLAG_BIT, FLAGS
from translator.support import equates

FIRST, RESUME = 0x17c5c, 0x17cae


def check_span(ram, r):
    def word(at):
        return int.from_bytes(ram[at:at + 2], 'little')

    ss, src, dst = (r[s] * 16 for s in ('ss', 'ds', 'es'))
    if (r['flags'] & 0x500 or r['bx'] != 5 or r['cx'] != 8 or word(ss + r['bp'] - 12) != 1
            or word(ss + r['bp'] - 2) or not 6 <= r['sp'] <= r['bp'] - 12
            or r['bp'] + 0x1a > 0x10000 or r['si'] + 8 > 0x10000 or r['di'] + 2560 > 0x10000):
        raise ValueError('entry is outside the unshadowed, five-pixel span')
    source = (src + r['si'], src + r['si'] + 8)
    dest = (dst + r['di'], dst + r['di'] + 2245)
    stack = (ss + r['sp'] - 6, ss + r['bp'] + 0x1a)
    code = (r['cs'] * 16 + r['ip'], r['cs'] * 16 + 0x10e)
    driver = word(DRV_DS_SLOT) * 16
    if any(lo < 0 or hi > 0xa0000 for lo, hi in (source, dest, stack, code)) or any(
            a < d and c < b for (a, b), (c, d) in combinations((source, dest, stack, code), 2)) or (
            dest[0] < driver + 0x10000 and driver < dest[1]):
        raise ValueError('span touches overlapping or unsupported guest memory')


def painter(directory):
    body = [equates(), f'T_END equ ${m68k.STUB_AT["T_END"]:x}', f'\torg ${m68k.CODE:x}', '''
    move.l a1,-(sp)
    move.w a4,d7
    eori.w #$7fff,d7
    lea (a3,d7.w),a0
    move.w a5,d7
    eori.w #$7fff,d7
    lea (a1,d7.w),a1
    moveq #0,d0
    move.b d2,d0
    mulu.l #$01010101,d0
    moveq #7,d1
row:
    moveq #0,d7
    move.b (a0),d7
    lsr.b #3,d7
    move.w (table,pc,d7.w*2),d7
    jmp (table,pc,d7.w)
next_row:
    subq.l #1,a0
    lea -320(a1),a1
    dbra d1,row
    movea.l (sp)+,a1
    lea (a2,d4.w),a0
    move.w a4,d0
    addq.w #7,d0
    move.w d0,1(a0)
    addq.w #1,d0
    movea.w d0,a4
    move.w a5,d0
    add.w #2240,d0
    move.w d0,3(a0)
    move.w #1,5(a0)
    add.w #320,d0
    move.w ccr,G_FL(a6)
    move.b d0,G_PF(a6)
    clr.b G_AF(a6)
    movea.w d0,a5
    moveq #1,d0
    moveq #0,d1
    jmp T_END
table:
''']
    body.extend(f'    dc.w mask{mask}-table' for mask in range(32))
    for mask in range(32):
        body.append(f'mask{mask}:')
        for opaque, run in groupby(range(5), lambda i: bool(mask & (16 >> i))):
            pixels = list(run)
            if opaque:
                for width, size in ((4, 'l'), (2, 'w'), (1, 'b')):
                    if len(pixels) >= width:
                        body.append(f'    move.{size} d0,{-pixels[width - 1]}(a1)')
                        pixels = pixels[width:]
        body.append('    bra next_row')
    return m68k.assemble('\n'.join(body), directory / 'span.bin')


def compare(image, entry, stop, stubs, ram, r, expected, live):
    machine = m68k.M68k(ram, stubs)
    executed = 0

    @m68k.U.CODE_CB
    def count(_, address, _size, _context):
        nonlocal executed
        executed += address != stop

    try:
        machine.load(image)
        machine.extra_stops[stop] = 'resume'
        machine.e.hook(m68k.U.HOOK_CODE, count)
        flags = {f: r['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
        got, fl, fx, _, outs, writes, info = machine.run(
            entry, (r, flags, r['flags'] & 0xf000, r['ip'], []), random.Random(7), irq=False)
        if info['err'] or info['stop'] not in ('resume', 'T_END') or outs or info['ems']:
            raise ValueError(info)
        got.update(cs=expected['at'][0], ip=expected['at'][1])
        actual = dict(registers=got, flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                      writes=writes, ram=machine.gread(0, m68k.X.RAM), marks=set())
        errors = oracle.compare(expected, actual, live)
        if errors or writes != expected['writes']:
            raise ValueError(f'{errors}, unequal write coverage: {writes != expected["writes"]}')
        return executed
    finally:
        m68k.U.uc.uc_close(machine.e.h)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('trace', type=Path, help='DOS trace with snap-entry0 through snap-entry2')
    ap.add_argument('--amiga', type=Path, help='compare its handoff run’s credits VRAM and DAC to DOS')
    args = ap.parse_args()
    if args.amiga:
        _, _, _, _, screens = intro_timing.read_amiga(args.amiga)
        start = (args.amiga / 'credit-1.vram').read_bytes()[::-1] + (args.amiga / 'credit-1.dac').read_bytes()
        end = (args.amiga / 'credit-2.vram').read_bytes()[::-1] + (args.amiga / 'credit-2.dac').read_bytes()
        for tag, capture in (('start', start), ('mid', screens[-64768:]), ('late', end)):
            if capture != frame(args.trace / f'snap-{tag}'):
                raise ValueError(f'credits {tag}: VRAM or DAC differs from DOS')
        print('Three credits VRAM and DAC samples match DOS', flush=True)
    program = emit.Program()
    unit = program.units['FRONTEND.OVL']
    live = program.live_in['FRONTEND.OVL', RESUME]
    cache = ROOT / 'tmp/m68k'
    cache.mkdir(parents=True, exist_ok=True)
    generated, addresses = blocks.program_image(program, cache)
    with tempfile.TemporaryDirectory() as work:
        span = painter(Path(work))
        for i in range(3):
            ram, r = oracle.load_entry(args.trace / f'snap-entry{i}', pages=[None] * 4)
            if (r['cs'], r['ip']) != (unit.cs[FIRST] + blocks.LOADSEG, unit.ip_of(FIRST)):
                raise ValueError(f'entry{i}: not the glyph row loop')
            check_span(ram, r)
            expected = oracle.run(ram, r, (r['cs'], unit.ip_of(RESUME)))
            before = compare(generated, addresses['FE_17C5C'], addresses['FE_17CAE'],
                             blocks.STUB_AT, ram, r, expected, live)
            after = compare(span, m68k.CODE, m68k.STUB_AT['T_END'], m68k.STUB_AT, ram, r, expected, live)
            print(f'entry{i}: {before} generated instructions, {after} span instructions', flush=True)


if __name__ == '__main__':
    main()
