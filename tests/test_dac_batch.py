#!/usr/bin/env python3
"""Run the indexed palette upload on x86 and the Amiga DAC batch image."""

import argparse
from pathlib import Path
import struct

import host_run
import m68k_diff as m68k
import uc as U
import x86_diff as x86
from translator.ir import FLAG_BIT, FLAGS

GUEST = 0x02000000
TOP = GUEST + x86.RAM - 1
STACK = 0x02200000
DAC = 0x3c9


def expected(ram, regs, palette):
    engine = x86.Oracle(ram)
    flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
    count = regs['cx']
    try:
        err, end, _, _, interrupts, ports, writes = engine.run(
            (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), 2 + count * 8)
    finally:
        U.uc.uc_close(engine.e.h)
    assert err == 0 and not interrupts and not writes and end['ip'] == 0x49
    assert len(ports) == 1 + count * 3 and ports[0] == (0x3c8, 8, regs['ax'] & 0xff), ports[:3]
    palette = bytearray(palette)
    first = ports[0][2] * 3
    for k, (port, width, value) in enumerate(ports[1:]):
        assert port == DAC and width == 8
        palette[(first + k) % 768] = value & 0x3f
    return end, bytes(palette)


def machine(elf):
    _, segments, symbols = host_run.elf_load(elf)
    engine = U.Engine(U.ARCH_M68K, U.MODE_BIG_ENDIAN, U.CPU_M68K_M68020)
    limit = max(start + memsz for start, _, memsz in segments)
    assert limit < GUEST
    engine.map(0, (limit + 4095) & ~4095)
    for start, data, memsz in segments:
        engine.write(start, data + bytes(memsz - len(data)))
    engine.map(GUEST, x86.RAM + 0x1000)
    engine.map(STACK, 0x1000)
    return engine, symbols


def actual(engine, syms, ram, regs, palette, handled, plant=False):
    def write(name, data):
        engine.write(syms[name], data)

    def set_reg(name, value):
        engine.reg_write(U.M68K[name], value)

    engine.write(GUEST, ram[::-1])
    engine.write(TOP + 1, struct.pack('>HHHH8B', regs['ds'], regs['ss'], regs['es'], 0,
                                     0, regs['flags'] >> 8 & 1, regs['flags'] >> 9 & 1,
                                     regs['flags'] >> 10 & 1, 0, 0, 0, 0))
    write('rt_guest', TOP.to_bytes(4, 'big'))
    write('rt_dac', palette)
    for symbol in ('dac_index', 'dac_component', 'dac_changed', 'rt_irq_mask'):
        write(symbol, bytes(1))
    set_reg('sr', 0x2000)
    set_reg('a7', STACK + 0x800)
    set_reg('a6', TOP)
    for name, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3')):
        set_reg(a, TOP - regs[name] * 16 - 0x7fff)
    for name, r in m68k.M68.items():
        set_reg(r, regs[name] ^ m68k.MIRROR.get(name, 0))

    translated_index_write = []

    @U.CODE_CB
    def decision(handle, address, size, user):
        translated_index_write.append(address)

    token = engine.hook_range(U.HOOK_CODE, decision, syms['FE_17918'], syms['FE_17918'])
    planted = []
    if plant:
        @U.CODE_CB
        def shift_source(handle, address, size, user):
            argument = engine.reg_read(U.M68K['a7']) + 8
            offset = int.from_bytes(engine.read(argument, 4), 'big')
            engine.write(argument, (offset + 1).to_bytes(4, 'big'))
            planted.append(offset)

        addr = syms['rt_dac_upload']
        plant_hook = engine.hook_range(U.HOOK_CODE, shift_source, addr, addr)
    try:
        err = engine.start(syms['FE_17917'], syms['FE_17929'], count=25_000)
    finally:
        engine.unhook(token)
        if plant:
            engine.unhook(plant_hook)
            assert planted == [regs['si']]
    assert err == 0 and engine.reg_read(U.M68K['pc']) == syms['FE_17929']
    got = {name: (engine.reg_read(U.M68K[r]) & 0xffff) ^ m68k.MIRROR.get(name, 0)
           for name, r in m68k.M68.items()}
    assert len(translated_index_write) == int(not handled), (translated_index_write, handled)
    assert engine.read(GUEST, x86.RAM) == ram[::-1]
    cursor = tuple(engine.read(syms[key], 1)[0] for key in ('dac_index', 'dac_component', 'dac_changed'))
    assert cursor == ((regs['ax'] + regs['cx']) & 0xff, 0, 1), cursor
    assert engine.reg_read(U.M68K['a7']) == STACK + 0x800
    assert engine.read(syms['rt_irq_mask'], 1) == bytes(1)
    return got, engine.read(syms['rt_dac'], 768)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('snapshot', type=Path, help='a DOS snap-dac-1 with the uploader code')
    ap.add_argument('elf', type=Path, help='built timing image with the DAC batch enabled')
    ap.add_argument('--sabotage', action='store_true', help='advance the batch source by one byte')
    args = ap.parse_args()
    bg = (args.snapshot / 'ram.bin').read_bytes()
    palette = (args.snapshot / 'dac.bin').read_bytes()
    recorded = dict(kv.split('=') for kv in (args.snapshot / 'regs.txt').read_text().split())
    regs = {r: int(recorded[r], 16) for r in x86.REGS + x86.SEGS + ('ip', 'flags')}
    assert regs['ip'] == 0x49 and len(bg) == 0x100000 and len(palette) == 768
    engine, syms = machine(args.elf)
    cases = ((1, 7, 0x400, False), (2, 4, 0x400, True), (17, 17, 0x400, True),
             (255, 1, 0x400, True), (256, 0, 0x400, True), (2, 254, 0xfffa, True),
             (2, 255, 0x400, False), (2, 0, 0xfffc, False))
    try:
        for count, index, si, handled in cases:
            ram = bytearray(bg + bytes(x86.RAM - len(bg)))
            for k in range(count * 3):
                component = (si + k) & 0xffff
                ram[0x60000 + component] = (k * 47 + index * 51) & 0xff
            entry = dict(regs, ds=0x6000, si=si, ax=0x9900 | index, cx=count, dx=0x3c8, ip=0x37)
            end, shadow = expected(bytes(ram), entry, palette)
            actual_regs, dac = actual(engine, syms, bytes(ram), entry, palette, handled)
            assert all(actual_regs[k] == end[k] for k in m68k.M68), (entry, actual_regs, end)
            assert dac == shadow, (count, index, si)
            if args.sabotage and count == 17:
                _, wrong = actual(engine, syms, bytes(ram), entry, palette, handled, plant=True)
                assert wrong != shadow, 'DAC source-offset plant went undetected'
    finally:
        U.uc.uc_close(engine.h)
    print(f'DAC batch: {len(cases)} positive x86 endpoints, shadow DAC and cursor agree')
    if args.sabotage:
        print('DAC batch: source-offset plant caught')


if __name__ == '__main__':
    main()
