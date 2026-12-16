#!/usr/bin/env python3
"""The intro crawl's scaled row against the original x86 through both RETFs."""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import test_sprite_decode as S
import m68k_diff as D
from tools import compute_oracle as O
from translator.ir import FLAG_BIT, FLAGS, STATUS
from translator.lower import LOADSEG
from translator.support import equates

SOURCE = S.ROOT / 'src/runtime/compute_crawl.s'
ENTRIES = S.ROOT / 'ref/dosbox/runs/native-crawl-row-m02i-intro-played/trace'
CS = LOADSEG + 0x335C
RETURNS = ((CS, 0x5F), (CS, 0x6D))
PLANTS = (
    ('fraction carry ignored', 'subx.l\td3,d0', 'sub.l\td3,d0'),
    ('transparent samples painted', 'beq.s\t.transparent', 'bra.s\t.advance'),
    ('last paint omitted', 'move.b\td7,-(a3)\n\tmoveq\t#1,d1', 'moveq\t#1,d1'),
    ('input stride slot missing', 'move.w\tCR_WHOLE(sp),-9(a0)', 'nop'),
    ('auxiliary carry missing', 'move.b\td7,G_AF(a6)', 'clr.b\tG_AF(a6)'),
    ('wrapped source admitted', 'cmp.l\t#$10000,d2\n\tbhi\tcr_decline',
     'cmp.l\t#$10000,d2\n\tnop'),
)


def assemble(text, path):
    body = [line for line in text.splitlines()
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    stubs = [f'{name}\tequ\t${at:x}' for name, at in D.STUB_AT.items()]
    return D.assemble('\n'.join([equates(), *stubs, f'\torg\t${D.CODE:x}',
                                 '\tjsr\trt_hle_crawl_row', '\tjmp\tT_END', *body,
                                 'smc_expose: rts', 'smc_seg_limit: dc.w $32d4']), path)


def synthetic(base, *, src=(0x7000, 0), dest=(0x6900, 0x30), n=6, whole=0,
              frac=0, colour=0x127b, flags=None, pixels=b'\x00\x01\x00\x01\x01\x00'):
    original, regs = base
    ram, regs = bytearray(original), regs.copy()
    if flags is not None:
        regs['flags'] = flags
    stack = regs['ss'] * 16 + regs['sp']
    for slot, value in enumerate((*src[::-1], 0, 0, whole, frac, 0, 0, n, colour)):
        S.put(ram, stack + 4 + 2 * slot, value)
    S.put(ram, S.POINTER, dest[1])
    S.put(ram, S.POINTER + 2, dest[0])
    for i, value in enumerate(pixels):
        linear = src[0] * 16 + ((src[1] + i) & 0xffff)
        if linear < 0xa0000:
            ram[linear] = value
    return O.CapturedRAM(bytes(ram), original.captured_bytes, original.holes), regs


def case(binary, label, ram, regs, handled):
    expected = O.run(ram, regs, RETURNS[0], returns=RETURNS[1:]) if handled else None
    for mode in ('live', 'store'):
        got, flag_word, writes, after, info, _ = S.native(binary, ram, regs, mode)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info)
        assert info['a7'] == D.STACK - 0x100, (label, mode, 'native stack')
        if handled:
            stop = expected['at']
            assert info['d7.l'] == RETURNS.index(stop) + 1, (label, mode, 'resume', info['d7.l'], stop)
            assert not info['ems'], (label, mode, 'conventional-memory row called a guard', info['ems'])
            got.update(cs=stop[0], ip=stop[1])
            actual = dict(registers=got, flags=flag_word, writes=writes, ram=after,
                          marks=O.marked(info['ems']))
            errors = O.compare(expected, actual, STATUS, S.CODE)
            assert not errors, (label, mode, errors, S.first_difference(expected['ram'], after))
        else:
            assert info['d7.l'] == 0 and not info['ems'], (label, mode, 'decline', info)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, mode, got)
            mask = 0xf000 | sum(1 << FLAG_BIT[f] for f in FLAGS)
            assert flag_word == regs['flags'] & mask, (label, mode, 'flags changed')
            assert not writes and after == bytes(ram), (label, mode, 'memory changed')
        assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                   for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, \
            (label, mode, 'segment bases')


def check(text, entries):
    base = entries[0]
    cases = [(f'DOS crawl entry {i}', True, entry) for i, entry in enumerate(entries)]
    cases += [(name, handled, synthetic(base, **args)) for name, handled, args in (
        ('alternating samples', True, {}),
        ('fractional carry', True, dict(n=4, frac=0xaaa0, pixels=b'\1\0\0\1\0\1')),
        ('nonzero sample with colour zero', True, dict(n=1, pixels=b'\1', colour=0)),
        ('SI zero after LODSB', True, dict(n=1, src=(0x7000, 0xffff), pixels=b'\1')),
        ('SI zero after ADC', True, dict(n=1, src=(0x7000, 0xfffd), whole=2, pixels=b'\0')),
        ('signed overflow', True, dict(n=1, src=(0x7000, 0x7ffe), whole=1)),
        ('auxiliary carry', True, dict(n=1, src=(0x7000, 0x000e), whole=1)),
        ('span ending at 64 KiB', True, dict(n=1, dest=(0x6900, 0xffff), pixels=b'\1')),
        ('source wraps before the last sample', False, dict(n=2, src=(0x7000, 0xfffd), whole=2)),
        ('destination wraps', False, dict(n=2, dest=(0x6900, 0xffff))),
        ('overlapping buffers', False, dict(dest=(0x7000, 1))),
        ('EMS source', False, dict(src=(0xe000, 0))),
        ('VGA destination', False, dict(dest=(0xa000, 0))),
        ('zero count', False, dict(n=0)),
        ('direction flag', False, dict(flags=0x7646)),
        ('trap flag', False, dict(flags=0x7346)),
    )]
    with tempfile.TemporaryDirectory(prefix='crawl-row-') as work:
        binary = assemble(text, Path(work) / 'native.bin')
        for label, handled, (ram, regs) in cases:
            case(binary, label, ram, regs, handled)
    return 2 * len(cases)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sabotage', action='store_true')
    args = ap.parse_args()
    entries = [O.load_entry(ENTRIES / f'snap-entry{i}') for i in range(5)]
    S.code_set()
    text = SOURCE.read_text()
    if not args.sabotage:
        print(f'crawl row: {check(text, entries)} original/native comparisons')
        return
    for label, before, after in PLANTS:
        assert text.count(before) == 1, label
        try:
            check(text.replace(before, after), entries)
        except AssertionError as e:
            print(f'caught {label} ({e})')
        else:
            raise AssertionError(f'plant survived: {label}')


if __name__ == '__main__':
    main()
