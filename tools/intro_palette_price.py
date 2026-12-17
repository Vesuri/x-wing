#!/usr/bin/env python3
"""Instruction price of the two intro palette interpolation loops.

Use the first wide-hangar DAC snapshot from intro_cuts.py dac-record. The
fixture keeps its original code and palette bytes, and sets conventional,
disjoint source, destination and stack ranges for each loop. The native
kernel is priced from ready pointers. A production row also needs checks and
guest register, flag and scratch-stack state at the mapper continuation.
"""

import argparse
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import m68k_blocks as blocks  # noqa: E402
import m68k_diff as m68k  # noqa: E402
from tools import compute_oracle as oracle  # noqa: E402
from translator import emit  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS  # noqa: E402

MODULE = 'FRONTEND.OVL'
COMPONENTS = (12, 34, 56)


def entry(ram, initial, palette, unit, toward_source, count, weight):
    row, end = (0x06FA5, 0x07076) if toward_source else (0x06E51, 0x06F21)
    seg = unit.cs[row] + blocks.SEG0[MODULE]
    regs = dict(initial, cs=seg, ip=unit.ip_of(row), ss=0x7000, sp=0xe00, bp=0xe40,
                si=0x400 if toward_source else 0x201, di=0x201 if toward_source else 0x400)
    data = bytearray(ram)
    src, dst = 0x60200, 0x61400
    data[src:src + len(palette)] = palette
    locals_ = {-0x1a: count, 10: weight, 12: COMPONENTS[0], 14: COMPONENTS[1],
               16: COMPONENTS[2], -0x16: 0x6000 if toward_source else 0x6100,
               -0x12: 0x6100, -6: 0x6000}
    for at, value in locals_.items():
        address = regs['ss'] * 16 + regs['bp'] + at
        data[address:address + 2] = value.to_bytes(2, 'little')
    return oracle.CapturedRAM(bytes(data), ram.captured_bytes, ram.holes), regs, row, end, src, dst


def price(machine, binary, start, endpoint, regs, dst, count):
    machine.load(binary)
    machine.extra_stops = {endpoint: 'done'}
    env = machine.e
    instructions = 0

    @m68k.U.CODE_CB
    def tally(handle, address, size, user):
        nonlocal instructions
        instructions += 1

    env.hook(m68k.U.HOOK_CODE, tally)
    try:
        flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
        case = (regs, flags, regs['flags'] & 0xf000, regs['ip'], [])
        _, _, _, _, outs, _, info = machine.run(start, case, random.Random(3), irq=False)
        if info['err'] or info['stop'] not in ('done', 'T_END') or outs or not instructions:
            raise ValueError(f'interpolation did not reach its endpoint: {info}')
        return instructions, machine.gread(dst, count * 3)
    finally:
        m68k.U.uc.uc_close(env.h)


def kernel(out, toward_source, count, weight, src, dst):
    source = [f'\torg ${m68k.CODE:x}', f'\tlea ${m68k.TOP - src + 1:x},a0',
              f'\tlea ${m68k.TOP - dst + 1:x},a1', f'\tmove.w #{count - 1},d7',
              f'\tmove.w #{weight},d1', 'again:']
    for k, component in enumerate(COMPONENTS):
        source += ['\tmoveq #0,d0', '\tmove.b -(a0),d0', f'\tmoveq #{component},d6',
                   '\tsub.l d0,d6', '\tmuls.w d1,d6', f'\tbpl.s positive{k}',
                   '\tadd.l #255,d6', f'positive{k}:', '\tasr.l #8,d6']
        if toward_source:
            source += [f'\tmoveq #{component},d0', '\tsub.b d6,d0']
        else:
            source += ['\tadd.b d6,d0']
        source += ['\tmove.b d0,-(a1)']
    source += ['\tdbra d7,again', f'\tjmp ${m68k.STUB_AT["T_END"]:x}']
    return m68k.assemble('\n'.join(source), out / 'candidate.bin')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path, help='snap-dac-1 from intro_cuts.py dac-record')
    args = parser.parse_args()
    palette = (args.snapshot / 'dac.bin').read_bytes()
    if len(palette) != 768:
        parser.error('the DOS snapshot needs 256 DAC entries')
    ram, initial = oracle.load_entry(args.snapshot, pages=[None] * 4)
    program = emit.Program()
    unit = program.units[MODULE]
    out = ROOT / 'tmp' / 'intro-palette-price'
    out.mkdir(exist_ok=True)
    image, symbols = blocks.program_image(program, out)
    hooks = {program.hle[node][1] for node in program.compute_rows}

    for toward_source in (False, True):
        for count, weight in ((1, 0), (8, 73), (64, 127), (256, 239)):
            data, regs, row, end, src, dst = entry(ram, initial, palette, unit, toward_source, count, weight)
            x86 = oracle.run(data, regs, (regs['cs'], unit.ip_of(end)), limit=250_000)
            original = x86['ram'][dst:dst + count * 3]
            start, stop = (symbols[emit.label(MODULE, offset)] for offset in (row, end))
            generated = m68k.M68k(data, blocks.STUB_AT, hooks)
            ng, translated = price(generated, image, start, stop, regs, dst, count)
            native = kernel(out, toward_source, count, weight, src, dst)
            nn, candidate = price(m68k.M68k(data), native, m68k.CODE, m68k.STUB_AT['T_END'], regs, dst, count)
            if translated != original or candidate != original:
                raise ValueError(f'{MODULE}+{row:05X}: palette differs at count {count}, weight {weight}')
            print(f'{row:05X} colours={count} weight={weight} x86={x86["instructions"]} '
                  f'generated={ng} kernel={nn}', flush=True)


if __name__ == '__main__':
    main()
