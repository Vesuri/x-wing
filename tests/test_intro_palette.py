#!/usr/bin/env python3
"""Check the palette span natives against the original x86 code."""

import argparse
from pathlib import Path
import tempfile

import m68k_diff as D
import test_sprite_decode as S
from test_mirror_span import amiga_row
from tools import compute_oracle as O
from translator.ir import FLAG_BIT, FLAGS, STATUS
from translator.lower import LOADSEG
from translator.support import equates

CS = LOADSEG + 0x09A9
TRACE = S.ROOT / 'ref/dosbox/runs/native-intro-palette/trace'
SOURCE = S.ROOT / 'src/runtime/compute_palette.s'
COPY, COMPARE = (CS, 0x07FD), (CS, 0x09D2)
END = {COPY: (CS, 0x0808), COMPARE: (CS, 0x09D8)}
NAMES = {COPY: 'palette_copy', COMPARE: 'palette_compare'}
PLANTS = (
    ('reverse copies expose the low index of the wrong colour', '\tbeq.s\t.store_indices', '\tnop'),
    ('intersecting payloads pass the copy guard',
     '\tadd.l\tP_BYTES(a2),d7\n\tPAL_APART', '\tadd.l\tP_BYTES(a2),d7'),
    ('the compare forgets to advance through a mismatch', '.different:\n\tsubq.w\t#1,d1', '.different:'),
    ('the compare misses the third byte', '\tcmp.b\t-(a5),d7', '\ttst.b\t-(a5)\n\tcmp.b\td7,d7'),
)


def assemble(text, at, output):
    body = [line for line in text.splitlines()
            if not line.strip().startswith(('include', 'xdef', 'section'))]
    stubs = [f'{name} equ ${address:x}' for name, address in D.STUB_AT.items()]
    return D.assemble('\n'.join([equates(), *stubs, f'\torg\t${D.CODE:x}',
                                 f'\tmove.l\t#${CS:x},d6', f'\tjsr\trt_hle_{NAMES[at]}',
                                 '\tjmp\tT_END', *body]), output)


def modified(entry, stack=(), patches=(), **registers):
    ram, regs = entry
    result = bytearray(ram)
    bp = regs['ss'] * 16 + regs['bp']
    for offset, value in stack:
        result[bp+offset:bp+offset+2] = S.w16(value & 0xffff)
    for address, data in patches:
        result[address:address+len(data)] = data
    return O.CapturedRAM(result, ram.captured_bytes, ram.holes), dict(regs, **registers)


def cases(entries):
    copy, terminal = entries['copy0'], entries['copy1']
    compare = entries['compare0']

    def stack(entry, offset):
        ram, regs = entry
        return S.word(ram, regs['ss'] * 16 + regs['bp'] + offset)

    def descriptor(entry, offset):
        return stack(entry, offset + 2) * 16 + stack(entry, offset)

    yield 'DOS copy', copy, False
    yield 'DOS copy exit', terminal, True
    yield 'DOS comparison', compare, False
    yield 'second DOS comparison', entries['compare1'], False
    for first in (0, 2):
        yield f'backwards copy starting at {first}', modified(
            copy, stack=((0xe, first), (0x10, 8), (-0xe, first + 7), (-2, first + 9), (-4, -1))), False
    for count in (1, 2, 3, 4, 255):
        yield f'{count} forwarded colours', modified(copy, stack=((0x10, count),)), False

    src = descriptor(copy, 0xa)
    dst = descriptor(copy, 6)
    yield 'source clipped at bottom', modified(copy, patches=((src+0x34, S.w16(1)),)), True
    yield 'target clipped at top', modified(copy, patches=((dst+0x36, S.w16(254)),)), True
    yield 'overlapping payloads', modified(copy, stack=((-0x16, stack(copy, -0x12) + 1),
                                                       (-0x14, stack(copy, -0x10)))), True
    yield 'wrapped source offset', modified(copy, stack=((-0x12, 0xfffc),)), True
    yield 'wrapped target offset', modified(copy, stack=((-0x16, 0xfffc),)), True
    yield 'reverse string direction', modified(copy, flags=copy[1]['flags'] | 0x400), True
    for offset in (-0x10, -0x14):
        frame = S.frame_segment(copy[0])
        assert frame is not None
        yield f'EMS copy operand {offset}', modified(copy, stack=((offset, frame),)), True

    ram, regs = compare
    source = stack(compare, -0x12) * 16 + regs['di']
    target = stack(compare, -0xe) * 16 + regs['si']
    equal = ram[target:target + 768]
    yield 'entire comparison equal', modified(compare, patches=((source, equal),)), False
    for index in (0, 1, 2, 3, 127, 767):
        data = bytearray(equal)
        data[index] ^= 0x5a
        yield f'first unequal byte at {index}', modified(compare, patches=((source, data),)), False
    yield 'comparison of identical addresses', modified(
        compare, stack=((-0x12, stack(compare, -0xe)),), di=regs['si']), False
    yield 'comparison clipped at top', modified(
        compare, patches=((descriptor(compare, 6)+0x36, S.w16(254)),)), True
    frame = S.frame_segment(ram)
    assert frame is not None
    yield 'EMS comparison', modified(compare, stack=((-0x12, frame),)), True


def check(text, entries):
    count = 0
    with tempfile.TemporaryDirectory(prefix='intro-palette-') as temp:
        binaries = {at: assemble(text, at, Path(temp) / 'palette.bin') for at in END}
        for label, (ram, regs), decline in cases(entries):
            at = (regs['cs'], regs['ip'])
            expected = O.run(ram, regs, END[at])
            for mode in ('live', 'store'):
                got, flags, writes, after, info, _ = S.native(binaries[at], ram, regs, mode)
                assert not info['err'] and info['stop'] == 'T_END', (label, mode, info)
                assert info['a7'] == D.STACK - 0x100, (label, mode, 'native stack')
                assert info['d7.l'] == int(not decline), (label, mode, info)
                if decline:
                    got.update(cs=at[0], ip=at[1])
                    assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, mode, got)
                    assert not writes and after == bytes(ram), (label, mode, 'decline writes')
                    mask = 0xf000 | sum(1 << FLAG_BIT[flag] for flag in FLAGS)
                    assert flags == regs['flags'] & mask, (label, mode, 'decline flags')
                else:
                    got.update(cs=END[at][0], ip=END[at][1])
                    actual = dict(registers=got, flags=flags, writes=writes, ram=after,
                                  marks=O.marked(info['ems']))
                    errors = O.compare(expected, actual, STATUS, S.CODE)
                    assert not errors, (label, mode, errors, S.first_difference(expected['ram'], after),
                                        got, expected['registers'])
                assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                           for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, (label, mode)
                count += 1
    return count


def amiga_fixture(directory):
    """Reuse the row capture and continue through the Turkana I/O interval."""
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    template = (S.ROOT / 'amiga/intro_bridge.gdb.in').read_text()
    fixture = (template.replace('@OUT@', str(directory))
               .replace('BRIDGE_', 'PALETTE_')
               .replace('tbreak *rt_hle_mirror_unpack if ($d3&0xffff) >= 32',
                        'tbreak *intro_cut_mark if intro_copy_count == 1881\n'
                        'continue\ntbreak *rt_hle_palette_copy')
               .replace('tbreak *rt_hle_mirror_span if ($d1&0xffff) >= 32',
                        'tbreak *rt_hle_palette_compare'))
    end = r'''
tbreak *amiga_io_begin if intro_copy_count >= 2081 && intro_copy_count < 2083
continue
printf "TURKANA_OS_BEGIN copy=%u speech_cache=%u\n", intro_copy_count, amiga_sb_cache_bytes
info symbol *(unsigned long *)$sp
tbreak *amiga_io_end
continue
printf "TURKANA_IO_OK speech_cache=%u\n", amiga_sb_cache_bytes
quit 0
'''
    (directory / 'fixture.gdb').write_text(fixture.removesuffix('quit 0\n') + end)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sabotage', action='store_true')
    ap.add_argument('--amiga', type=Path, help='compare the live Amiga palette row captures')
    ap.add_argument('--fixture', type=Path, help='write the live PAL palette and Turkana I/O fixture')
    args = ap.parse_args()
    if args.fixture:
        amiga_fixture(args.fixture)
        return
    if args.amiga:
        log = (args.amiga / 'gdb.log').read_text().splitlines()
        captures = [line for line in log if line.startswith('PALETTE_ROW ')]
        assert 'PALETTE_ROWS_OK' in log
        assert [line.split()[1] for line in captures] == list('0123')
        for i, at in enumerate((COPY, COMPARE)):
            regs, flags, ram, _ = amiga_row(args.amiga, captures[2 * i], at)
            got, after_flags, after, resume = amiga_row(args.amiga, captures[2 * i + 1], END[at])
            expected = O.run(ram, dict(regs, flags=flags), END[at])
            assert resume == 1 and expected['writes'], NAMES[at]
            actual = dict(registers=got, flags=after_flags, writes=(), ram=after, marks=())
            errors = O.compare(expected, actual, STATUS)
            assert not errors, (NAMES[at], errors, S.first_difference(expected['ram'], after))
            print(f'Amiga {NAMES[at]} replay: RAM, registers and flags match the original x86')
        return
    names = ('copy0', 'copy1', 'compare0', 'compare1')
    mappings = O.ems_mappings(TRACE, names)
    entries = {name: O.load_entry(TRACE / f'snap-{name}', pages=mappings[name]) for name in names}
    S.code_set()
    text = SOURCE.read_text()
    print('palette spans:', check(text, entries), 'comparisons', flush=True)
    if args.sabotage:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, name
            try:
                check(text.replace(old, new), entries)
            except AssertionError as error:
                print(f'caught {name} ({error})', flush=True)
            else:
                raise AssertionError(f'plant survived: {name}')


if __name__ == '__main__':
    main()
