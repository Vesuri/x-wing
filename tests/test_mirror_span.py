#!/usr/bin/env python3
"""Ackbar's decoded spans and coded-row packets against the original x86."""

import argparse
from pathlib import Path
import tempfile

import test_sprite_decode as S
import m68k_diff as D
from tools import compute_oracle as O
from translator.ir import FLAG_BIT, FLAGS, STATUS
from translator.lower import LOADSEG
from translator.support import equates

CS = LOADSEG + 0x1B36
TRACE = S.ROOT / 'ref/dosbox/runs/native-ackbar-bridge/trace'
SPAN = (CS, 0x1F6)
UNPACK = (CS, 0x178)
END = {SPAN: (CS, 0x1FD), UNPACK: (CS, 0x1A0)}
ROUTINE = {SPAN: 'mirror_span', UNPACK: 'mirror_unpack'}
RETURN = (CS, 0xFB)
PLANTS = (
    ('the longword leaves its halves in source order',
     '\tror.w\t#8,d7\n\tswap\td7\n\tror.w\t#8,d7', '\tror.w\t#8,d7\n\tnop\n\tror.w\t#8,d7'),
    ('the last LODSB reads its preceding pixel', '\tmove.b\t(a0),d0\t\t\t; last LODSB',
     '\tmove.b\t1(a0),d0'),
    ('the destination can wrap', '\tsub.l\td5,d2\n\tbcs\tmirror_decline', '\tsub.l\td5,d2\n\tnop'),
    ('the destination can overlap the scratch row',
     '\tmove.l\t#SEGD*16+SCR+320,d7\n\tMIRROR_APART\td6,d7,mirror_decline',
     '\tmove.l\t#SEGD*16+SCR+320,d7'),
    ('the literal reads across a source chunk', '\tcmp.l\td7,d5\n\tbhi.s\t.boundary',
     '\tcmp.l\td7,d5\n\tnop'),
    ('the repeat loses AH', '\tmove.b\td4,MU_AX(a5)\n\tmove.b\td4,MU_AX+1(a5)',
     '\tmove.b\td4,MU_AX+1(a5)'),
)


def assemble(text, entry, output):
    body = [line for line in text.splitlines()
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    stubs = [f'{name} equ ${at:x}' for name, at in D.STUB_AT.items()]
    return D.assemble('\n'.join([equates(), *stubs, f'\torg\t${D.CODE:x}',
                                 f'\tmove.l\t#${CS:x},d6', f'\tjsr\trt_hle_{ROUTINE[entry]}',
                                 '\tjmp\tT_END', *body]), output)


def row(binary, ram, regs, *, partial=0, decline=False):
    entry = (regs['cs'], regs['ip'])
    stop = END[entry]
    expected = None if decline else O.run(ram, regs, stop, returns=(entry,) if partial else (),
                                          skip={entry: partial})
    for mode in ('live', 'store'):
        got, flags, writes, after, info, _ = S.native(binary, ram, regs, mode)
        assert not info['err'] and info['stop'] == 'T_END', (mode, info)
        assert info['a7'] == D.STACK - 0x100, (mode, 'native stack')
        got.update(cs=regs['cs'], ip=regs['ip'])
        if decline:
            assert info['d7.l'] == 0, (mode, 'decline', info)
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (mode, 'decline regs')
            mask = 0xf000 | sum(1 << FLAG_BIT[f] for f in FLAGS)
            assert flags == regs['flags'] & mask, (mode, 'decline flags')
            assert not writes and after == bytes(ram), (mode, 'decline stores')
        else:
            got.update(cs=expected['at'][0], ip=expected['at'][1])
            assert info['d7.l'] == (1 if expected['at'] == stop else 2), (mode, 'resume', info)
            actual = dict(registers=got, flags=flags, writes=writes, ram=after, marks=O.marked(info['ems']))
            errors = O.compare(expected, actual, STATUS, S.CODE)
            assert not errors, (mode, errors, S.first_difference(expected['ram'], after), got, expected['registers'])
        assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                   for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, \
            (mode, 'segment bases')
    return expected


def with_bytes(ram, linear, data):
    modified = bytearray(ram)
    modified[linear:linear + len(data)] = bytes(data)
    return O.CapturedRAM(bytes(modified), ram.captured_bytes, ram.holes)


def rows(entries):
    copy, regs = entries['copy0']
    copy = with_bytes(copy, S.SEGD * 16 + S.SCR, bytes(range(256)) + bytes(range(64)))
    base = dict(regs, cx=9)
    yield 'DOS copy 0', entries['copy0'], {}
    yield 'DOS copy 1', entries['copy1'], {}
    for n in (1, 2, 3, 4, 5, 8, 12, 320):
        yield f'{n} visible pixels including zero', (copy, dict(base, cx=n)), {}
    yield 'last DEC wraps at zero', (copy, dict(base, cx=1, di=0)), {}
    yield 'last DEC sets overflow', (copy, dict(base, cx=1, di=0x8000)), {}
    yield 'last DEC sets zero', (copy, dict(base, cx=1, di=1)), {}
    for name, override in (
        ('reverse source direction', dict(flags=base['flags'] | 0x400)),
        ('traced span', dict(flags=base['flags'] | 0x100)),
        ('wrapped destination', dict(di=3)),
        ('wrapped source', dict(si=0xfffd)),
        ('destination past conventional memory', dict(es=0xa000)),
        ('span overlapping scratch', dict(es=S.SEGD, ss=0x7200, di=S.SCR + 12)),
        ('span overlapping stack', dict(es=base['ss'])),
        ('span overlapping the executing code', dict(es=CS, di=0x200)),
        ('span overlapping driver memory', dict(es=S.word(copy, S.DRV_DS_SLOT))),
        ('source before scratch', dict(si=S.SCR - 1)),
        ('source after scratch', dict(si=S.SCR + 316)),
        ('zero LOOP count', dict(cx=0)),
    ):
        yield name, (copy, dict(base, **override)), dict(decline=True)

    ram, regs = entries['unpack0']
    yield 'DOS unpack 0', entries['unpack0'], {}
    yield 'DOS unpack 1', entries['unpack1'], {}

    def packet(data, width, ds=0x7000, si=0x70, **kw):
        r = dict(regs, ds=ds, si=si, bx=width)
        r.update(kw)
        return with_bytes(ram, ds * 16 + si, data), r

    yield 'literal and repeated zero', packet([4, 0, 9, 7, 0], 5), {}
    yield 'full scratch row', packet([255, 122, 255, 0, 133, 45], 320, di=S.SCR), {}
    yield 'last iteration with BX zero', packet([], 0, cx=0x1234), {}
    yield 'zero-length controls', packet([0, 1, 0, 2, 12], 1), {}
    yield 'literal overruns its row', packet([6, 1, 2, 3], 2), dict(decline=True)
    yield 'repeat overruns its row', packet([7, 3], 2), dict(decline=True)
    yield 'repeat then invalid literal', packet([5, 12, 6, 1, 2, 3], 4), dict(partial=1)
    yield 'scratch would wrap', packet([3, 6], 1, di=0xffff), dict(decline=True)
    yield 'scratch overlaps packet source', packet([3, 44], 1, ds=S.SEGD, si=regs['di']), dict(decline=True)
    yield 'scratch overlaps live stack', packet([3, 12], 1, sp=regs['di']), dict(decline=True)
    yield 'wrapped literal', packet([6, 7], 3, si=0xfffe), dict(decline=True)
    seg = S.frame_segment(ram)
    assert seg is not None, 'the recorded EMS frame needs two adjacent mapped pages'
    yield 'literal splits across EMS', packet([6, 1, 2, 3], 3, ds=seg, si=0x3ffe), dict(decline=True)
    yield 'repeat then split literal', packet([3, 8, 6, 1, 2, 3], 4, ds=seg, si=0x3ffc), dict(partial=1)


def synthetic_draw(ram, regs, flip_x, flip_y):
    sprite = (S.plain(-4, 0, [4, 0, 3]) + S.plain(4, 2, S.pixels(15, 8))
              + S.coded(-2, 3, [('run', 0, 5), ('lit', S.pixels(8, 9))])
              + S.plain(0, 6, [8, 7, 6]) + S.END)
    source = 0x7000
    sp = regs['ss'] * 16 + regs['sp']
    args = (0, source, 20, 20, 15, 6, flip_x, flip_y, 22, 21, 34, 25)
    ram = with_bytes(ram, sp + 4, b''.join(S.w16(x) for x in args))
    return with_bytes(ram, source * 16, sprite), regs


def draw(bins, ram, regs, mirrored):
    """Run the original coordinate/clip paths and compare each native handoff."""
    workers = {SPAN: 0, UNPACK: 0}
    for _ in range(40):
        entry = O.run(ram, regs, RETURN, returns=tuple(workers))
        at = entry['at']
        if at == RETURN:
            assert workers[UNPACK] and bool(workers[SPAN]) == mirrored, workers
            return sum(workers.values())
        workers[at] += 1
        work = O.CapturedRAM(entry['ram'], ram.captured_bytes, ram.holes)
        regs = dict(entry['registers'], flags=entry['flags'])
        after = row(bins[at], work, regs)
        ram = O.CapturedRAM(after['ram'], ram.captured_bytes, ram.holes)
        regs = dict(after['registers'], flags=after['flags'])
    raise AssertionError('draw did not reach its return')


def check(text, entries):
    count = 0
    with tempfile.TemporaryDirectory(prefix='mirror-span-') as work:
        bins = {at: assemble(text, at, Path(work) / 'row.bin') for at in ROUTINE}
        for label, (ram, regs), spec in rows(entries):
            at = (regs['cs'], regs['ip'])
            try:
                row(bins[at], ram, regs, **spec)
            except AssertionError as error:
                raise AssertionError(label, error) from error
            count += 2
        for x, y in ((0, 0), (0, 1), (1, 0), (1, 1)):
            count += 2 * draw(bins, *synthetic_draw(*entries['draw0'], x, y), mirrored=bool(x))
    return count


def amiga_row(directory, line, at):
    _, index, *fields = line.split()
    prefix = directory / f'row{index}'
    registers = dict(field.split('=') for field in fields)
    pages = [int(slot) for slot in registers.pop('pages').split(',')]
    resume = int(registers.pop('resume'))
    registers = {key: int(value, 16) for key, value in registers.items()}
    ram = bytearray(prefix.with_name(prefix.name + '-ram.bin').read_bytes()[::-1])
    state = prefix.with_name(prefix.name + '-state.bin').read_bytes()
    assert len(ram) == 0x100000 and len(state) == 16, line
    for i, slot in enumerate(pages):
        page = prefix.with_name(f'{prefix.name}-page{i}.bin')
        if slot and page.is_file():
            start = O.FRAME.start + i * O.EMS_PAGE
            data = page.read_bytes()
            assert len(data) == O.EMS_PAGE, page
            ram[start:start + O.EMS_PAGE] = data[::-1]
    es, ss, ds = [int.from_bytes(state[i:i + 2], 'big') for i in (4, 2, 0)]
    ccr = state[15]
    status = dict(zip(('CF', 'OF', 'ZF', 'SF'), ((ccr >> k) & 1 for k in range(4))))
    status.update(PF=state[13].bit_count() % 2 == 0, AF=bool(state[12] & 0x10),
                  DF=bool(state[11]), IF=bool(state[10]), TF=bool(state[9]))
    flags = (int.from_bytes(state[6:8], 'big') & 0xf000) | 2
    flags |= sum(int(value) << FLAG_BIT[name] for name, value in status.items())
    registers.update(cs=at[0], ip=at[1], es=es, ss=ss, ds=ds)
    holes = [O.MODE13_HOLE, *O.frame_holes([(0, slot) if slot else None for slot in pages])]
    image = bytes(ram) + bytes(D.X.RAM - len(ram))
    return registers, flags, O.CapturedRAM(image, len(ram), holes), resume


def amiga_replay(directory):
    lines = (directory / 'gdb.log').read_text().splitlines()
    captures = [line for line in lines if line.startswith('BRIDGE_ROW ')]
    assert 'BRIDGE_ROWS_OK' in lines and [line.split()[1] for line in captures] == list('0123')
    for i, at in enumerate((UNPACK, SPAN)):
        regs, flags, ram, _ = amiga_row(directory, captures[2 * i], at)
        got, after_flags, after, resume = amiga_row(directory, captures[2 * i + 1], END[at])
        expected = O.run(ram, dict(regs, flags=flags), END[at])
        assert resume == 1 and expected['writes'], ROUTINE[at]
        result = dict(registers=got, flags=after_flags, writes=(), ram=after, marks=())
        errors = O.compare(expected, result, STATUS)
        assert not errors, (ROUTINE[at], errors, S.first_difference(expected['ram'], after))
        print(f'Amiga {ROUTINE[at]} replay: RAM, registers and flags match the original x86')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sabotage', action='store_true')
    ap.add_argument('--amiga', type=Path, help='compare the captures from amiga/intro_bridge.gdb.in')
    args = ap.parse_args()
    if args.amiga:
        amiga_replay(args.amiga)
        return
    names = ('draw0', 'copy0', 'copy1', 'unpack0', 'unpack1')
    mappings = O.ems_mappings(TRACE, names)
    entries = {n: O.load_entry(TRACE / f'snap-{n}', pages=mappings[n]) for n in names}
    S.code_set()
    text = S.SOURCE.read_text()
    print('mirror span:', check(text, entries), 'original/native comparisons', flush=True)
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
