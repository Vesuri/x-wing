#!/usr/bin/env python3
"""FLIGHT's cell operand patcher (annotations/hle.csv service cell_patch, FLIGHT.OVL+24927
to its RETs +249F0 and +24A4E, src/runtime/compute_sprite_row.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to the RET it
reaches (resumes 1 and 2), its stores into the D16 cells admitted (compute_oracle.run
cells=), and the native linked against the generated program (its cell cache and store
hooks) under both EMS harness modes; compare over all RAM, registers, live flags, the
code, cell and VRAM write addresses and the video marks' coverage, and the cell cache
(`_cov` through `_plant`) after it equal to the generated body's from the same cache:
dropped (`_plant` 0), valid and empty, valid with the patched cells covered, and with
a RET planted. A declined case leaves every register, flag and byte untouched (d7 = 0)
and calls no runtime.

Cases: the entries recorded by tools/native_entries.py cellpatch FLIGHT.OVL+24927
1,10,100,1000 --milestones m12-training-flight,m17-combat-film (missing ones fail), and
synthetic ones: both variants ([5712h] 0 and set), the orientation words, points below
and above the origin, counts 1 to 160 cells a loop, the cells' and the points' bounds
exactly, and each decline (TF, DS above 9000h or below CS + 1000h, a count of 0, a cell
word below or past the cells, the points past FFFFh).

--generated: the declined generated body against the original first (S4), which records
the cell cache per case. --predecessors: the native entered through every kind of
predecessor. --sabotage [--plant NAME...]: plants in the native's source, each caught.
"""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
import m68k_blocks as B  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator import emit, image  # noqa: E402
from translator.ir import FLAGS, FLAG_BIT, STATUS  # noqa: E402
from translator.support import equates  # noqa: E402

MODULE = 'FLIGHT.OVL'
FIRST = (MODULE, 0x24927)
OFF = 0x1b830                           # module offset - IP in CS
CS = B.LOADSEG + 0x200e
BASE = CS * 16 - OFF                    # FLIGHT.OVL's offset 0, linear
RETS = (0x249f0, 0x24a4e)               # resumes 1, 2
HEADS = (0x24943, 0x2499e, 0x249fc)     # the root loop heads: resumes 3 to 5 (unused)
CELLS = (0x921f, 0xaa34)                # the cells' bytes in CS (smc.py span)
WALK = ('smc_walk', 'smc_walk_wb', 'smc_walk_plant', 'smc_walk_cov', 'smc_expose')
SOURCE = ROOT / 'src/runtime/compute_sprite_row.s'
OTHERS = ('rt_hle_sprite_row', 'rt_hle_cell_patch')     # the file's natives
PREDECESSORS = ('direct', 'jump', 'call', 'taken', 'fall', 'indirect', 'return')
CACHES = ('dropped', 'valid', 'covered', 'planted', 'straddled', 'raised')
TAG = 'cellpatch'
LIMIT = 4000000
PLANTS = {
    'tf': ('tst.b\tG_TF(a6)\n\tbne\tcp_no', 'nop'),
    'code-window': ('cmp.l\t#$1000,d7\n\tblt\tcp_no', 'nop'),
    'ds-high': ('cmp.w\t#$9000,d7\n\tbhi\tcp_no', 'nop'),
    'count-zero': ('lsr.w\t#1,d6\n\tbeq\tcp_no', 'lsr.w\t#1,d6'),
    'count-one': ('.one:\ttst.w\td6\n\tbeq\tcp_no', '.one:'),
    'cells-low': ('cmp.l\t#CP_FIRST,d7\n\tbcs\tcp_no\n\tlsl.l\t#3,d6', 'lsl.l\t#3,d6'),
    'cells-high': ('.end:\tcmp.l\t#CP_END,d7\n\tbhi\tcp_no', '.end:'),
    'cells-span': ('add.l\td6,d7\n\taddq.l\t#8,d7', 'add.l\td6,d7\n\taddq.l\t#6,d7'),
    'points': ('cmp.l\t#$10000,d7\n\tbhi\tcp_no', 'nop'),
    'x0': ('move.w\t($7ffe-$573e,a3),d4', 'move.w\t($7ffe-$5736,a3),d4'),
    'y0': ('move.w\t($7ffe-$573c,a3),d5', 'move.w\t($7ffe-$5738,a3),d5'),
    'gap': ('adda.w\t#$a,a4', 'adda.w\t#$8,a4'),
    'half': ('lsr.w\t#1,d1\n\tmove.w\t($7ffe-$573e,a3),d4', 'move.w\t($7ffe-$573e,a3),d4'),
    'sign': ('bpl.s\t.pos', 'bcc.s\t.pos'),
    'neg-flag': ('neg.w\td2\n\tbra.s\t.sum', 'bra.s\t.sum'),
    'pos-flag': ('bne.s\t.sum\n\tneg.w\td2', 'beq.s\t.sum\n\tneg.w\td2'),
    'sub': ('sub.w\td0,d2\t\t\t; SUB DX,AX', 'add.w\td0,d2'),
    'store': ('move.w\td2,(a2)\t\t\t; MOV CS:[SI],DX', 'move.b\td2,(a2)'),
    'hook': ('tst.w\tsmc_walk_plant\t\t; the store hook (lower.code_store)\n\tbne.s\t.hook',
             'nop'),
    'hook-byte': ('subq.w\t#1,d6\t\t\t; the first byte\n\tjsr\tsmc_walk_wb', 'nop'),
    'hook-offset': ('sub.w\t#CP_FIRST-2,d6', 'sub.w\t#CP_FIRST-1,d6'),
    'bx': ('lsl.w\t#2,d6\n\tadd.w\td6,d3', 'lsl.w\t#1,d6\n\tadd.w\td6,d3'),
    'di': ('movea.w\td7,a5\t\t\t; DI', 'nop'),
    'flags': ('move.w\tccr,G_FL(a6)', 'nop'),
    'parity': ('move.b\td7,G_PF(a6)', 'nop'),
    'resume': ('moveq\t#2,d1\t\t\t; RET +24A4E', 'moveq\t#1,d1'),
}


class PatchMismatch(AssertionError):
    def __init__(self, cases, detail):
        super().__init__(detail)
        self.cases = cases


def wordat(ram, at):
    return ram[at] | ram[at + 1] << 8


def word(ram, at, value):
    ram[at:at + 2] = (value & 0xffff).to_bytes(2, 'little')


def layout(ram, regs):
    """The cells' first word, the loops and cells a loop, as the native reads them."""
    ds = regs['ds'] * 16
    one = wordat(ram, ds + 0x5712) != 0
    count = wordat(ram, ds + 0x5708)
    if not one:
        count >>= 1
    si = wordat(ram, ds + (0x49be if one else 0x49bc)) + 2
    return si, 1 if one else 2, count


def admitted(regs, ram):
    if regs['flags'] & 0x100 or not regs['cs'] + 0x1000 <= regs['ds'] <= 0x9000:
        return False
    si, loops, count = layout(ram, regs)
    if not count or si < CELLS[0]:
        return False
    end = si + 8 * count + 8 if loops == 2 else si + 4 * count - 2
    bx = wordat(ram, regs['ds'] * 16 + 0x5704)
    return end <= CELLS[1] and bx + 0x1e + 4 * loops * count <= 0x10000


@lru_cache(maxsize=1)
def synthetic():
    return tuple(synthetic_cases())


def synthetic_cases():
    rng = random.Random(4927)
    raw = B.relocated(image.load()[MODULE])
    settings = []
    for one in (0, 1):
        for count in ((1, 2, 3, 0x29, 0x140, 0x141) if not one else (1, 2, 0x29, 0x140)):
            for orient in ((0, 0), (1, 0), (0, 1), (0x8000, 0x100)):
                settings.append((one, count, orient, {}))
    a = (0, 0x140, (0, 1))
    settings += [(*a, extra) for extra in (
        {'ds': CS + 0xfff}, {'ds': CS + 0x1000}, {'ds': 0x9000}, {'ds': 0x9001}, {'tf': 1},
        {'si': CELLS[0] - 1}, {'si': CELLS[0]}, {'si': CELLS[1] - 0x508},
        {'si': CELLS[1] - 0x507}, {'bx': 0x10000 - 0x1e - 0x500}, {'bx': 0x10000 - 0x1e - 0x4fc},
        {'near': 1}, {'far': 1})]
    settings += [(0, 0, (0, 0), {}), (0, 1, (0, 0), {}), (1, 0, (0, 0), {}),
                 (1, 0x140, (1, 1), {'si': CELLS[1] - 0x4fe}), (1, 0x140, (1, 1), {'si': CELLS[1] - 0x4fd})]
    for index, (one, count, (neg, sub), extra) in enumerate(settings):
        ram = bytearray(B.X.RAM)
        ram[BASE:BASE + len(raw)] = raw
        regs = dict(ax=rng.randrange(0x10000), bx=rng.randrange(0x10000), cx=rng.randrange(0x10000),
                    dx=rng.randrange(0x10000), si=rng.randrange(0x10000), di=rng.randrange(0x10000),
                    sp=0xec00, bp=0xf000, cs=CS, ip=FIRST[1] - OFF, ds=extra.get('ds', 0x5000),
                    ss=0x7000, es=0x6000, flags=0x7202 | (index & 1) * 0x400 | extra.get('tf', 0) * 0x100)
        ds = regs['ds'] * 16
        if ds + 65536 <= len(ram):
            ram[ds:ds + 65536] = rng.randbytes(65536)
        cs = CS * 16
        for k in range(0x200):      # the rows' offsets: 320 a row, some random
            word(ram, cs + 0xaa40 + 2 * k, 320 * k if k % 5 else rng.randrange(0x10000))
        word(ram, ds + 0x5712, one * rng.randrange(1, 0x10000))
        word(ram, ds + 0x5708, count)
        cells = 2 * (count >> 1) if not one else count
        si = extra.get('si', 0xa229)
        word(ram, ds + (0x49be if one else 0x49bc), si - 2)
        word(ram, ds + (0x49bc if one else 0x49be), rng.randrange(0x10000))
        bx = extra.get('bx', rng.randrange(0x5800, 0xf000))     # clear of the variables
        word(ram, ds + 0x5704, bx)
        x0, y0 = rng.randrange(0x40, 0x100), rng.randrange(0x40, 0x100)
        for o, v in ((0x5736, x0), (0x5738, y0), (0x573e, x0 + 3), (0x5740, y0 - 5),
                     (0x573a, x0 - 7), (0x573c, y0 + 2)):
            word(ram, ds + o, v)
        word(ram, ds + 0x570e, neg)
        word(ram, ds + 0x570c, sub)
        span = 0x40 if 'near' in extra else 0x8000 if 'far' in extra else 0x200
        for k in range(max(cells, 1)):     # the points around the origin
            at = (bx + 0x1e + 4 * k) & 0xffff
            if at <= 0xfffc:
                word(ram, ds + at, x0 + rng.randrange(-span, span))
                word(ram, ds + at + 2, y0 + rng.randrange(-span, span))
        yield f'synthetic-{index}-{"one" if one else "two"}-{count:x}', O.CapturedRAM(bytes(ram), len(ram)), regs


def captured():
    found = 0
    for m in ('m12-training-flight', 'm17-combat-film'):
        for k in range(4):
            path = ROOT / f'ref/dosbox/runs/native-{TAG}-{m}/trace/snap-entry{k}'
            if not path.exists():
                raise AssertionError(f'missing recorded entry {path} (tools/native_entries.py)')
            ram, regs = O.load_entry(path)
            found += 1
            yield str(path), ram, regs
    assert found


@lru_cache(maxsize=1)
def program():
    p = emit.Program()
    assert FIRST in p.compute_rows, 'cell_patch row missing from hle.csv'
    assert not (p.live_in[FIRST] | set().union(*(p.live_in[(MODULE, e)] for e in RETS))) & set(STATUS)
    assert p.compute_resumes[FIRST] == [(MODULE, e) for e in (*RETS, *HEADS)], p.compute_resumes[FIRST]
    return p


@lru_cache(maxsize=1)
def cell_bytes():
    return O.cell_addresses(program(), B.LOADSEG)


@lru_cache(maxsize=None)
def code(p):
    return O.code_addresses(p, B.SEG0) | cell_bytes()


EXPECTED = {}
CACHE = {}      # (case, cache) -> the cell cache after the generated body


def expected_for(name, ram, regs):
    if name not in EXPECTED:
        stops = tuple((regs['cs'], e - OFF) for e in RETS)
        EXPECTED[name] = O.run(ram, regs, stops[1], limit=LIMIT, returns=stops[:1], cells=cell_bytes())
    return EXPECTED[name]


@lru_cache(maxsize=1)
def program_image():
    """The generated program (every compute hook declines) with the cache's labels."""
    p = program()
    work = ROOT / 'tmp/cell-patch-generated'
    work.mkdir(parents=True, exist_ok=True)
    stubs = dict(B.STUB_AT)
    for service in sorted({p.hle[n][1] for n in p.compute_rows} - set(stubs)):
        stubs[service] = max(a for n, a in stubs.items() if n != 'rt_irq_pending'
                             and not n.startswith('rt_ems_cache_')) + 4
    with patch.dict(B.STUB_AT, stubs):
        binary, addresses = B.program_image(p, work, WALK)
    return binary, addresses, stubs


def warm(m, addresses, ram, regs, kind, after=None):
    """The cell cache before the run: dropped (as loaded), valid and empty, valid with
    the cells the case patches covered (a cell's first byte at its start, 1 inside),
    with a RET planted at the first of them as well, or with cells a byte lower, so
    each word's first byte is a cell's last and its second the next cell's start, there
    the byte the original stores (`after`, its RAM at the RET): only the first byte's
    hook drops the cache; or with cells two bytes higher, each word a cell's first two
    bytes, its start the byte stored: only the second byte's hook drops it."""
    if kind == 'dropped':
        return
    plant = addresses['smc_walk_plant']
    cov = addresses['smc_walk_cov']
    if kind in ('covered', 'planted', 'straddled', 'raised'):
        si, loops, count = layout(ram, regs)
        start = si - 2 - CELLS[0] + {'straddled': -1, 'raised': 2}.get(kind, 0)
        cells = [start + 4 * k for k in range(count)]
        if loops == 2:
            cells += [start + 4 * count + 10 + 4 * k for k in range(count)]
        out = bytearray(m.e.read(cov, CELLS[1] - CELLS[0]))
        for c in cells:
            if 0 <= c and c + 4 <= len(out):
                out[c:c + 4] = bytes((ram[CS * 16 + CELLS[0] + c], 1, 1, 1))
        for c in cells if kind == 'straddled' else ():
            if 0 <= c and c + 5 <= len(out):
                out[c + 4] = after[CS * 16 + CELLS[0] + c + 4]
        for c in cells if kind == 'raised' else ():
            if 0 <= c and c + 4 <= len(out):
                out[c] = after[CS * 16 + CELLS[0] + c]
        m.e.write(cov, bytes(out))
        if kind == 'planted' and cells and cells[0] >= 0:
            m.e.write(plant, (1 + cells[0]).to_bytes(2, 'big'))
            return
    m.e.write(plant, b'\xff\xff')


def cache(m, addresses):
    first = addresses['smc_walk_cov']
    return bytes(m.e.read(first, addresses['smc_walk_plant'] + 2 - first))


@lru_cache(maxsize=None)
def native(plant=None, predecessor='direct'):
    binary, addresses, stubs = program_image()
    work = ROOT / 'tmp/cell-patch-differential' / str(os.getpid())
    work.mkdir(parents=True, exist_ok=True)
    implementation = SOURCE.read_text()
    if plant:
        old, new = PLANTS[plant]
        if implementation.count(old) != 1:
            raise ValueError(f'missing {plant} plant template')
        implementation = implementation.replace(old, new)
    implementation = '\n'.join(line for line in implementation.split('\n')
                               if not line.strip().startswith(('include', 'xdef', 'xref', 'section')))
    prefix = {'direct': [], 'jump': ['\tbra entry'],
              'call': ['\tbsr entry', '\tbra native_done'],
              'taken': ['\tcmp.w d0,d0', '\tbeq entry', '\tillegal'],
              'fall': ['\tcmp.w d0,d0', '\tbne native_done'],
              'indirect': ['\tlea entry,a0', '\tjmp (a0)'],
              'return': ['\tpea entry', '\trts']}[predecessor]
    source = [equates(), *(f'{n}\tequ\t${a:x}' for n, a in stubs.items()
                           if n not in WALK and n not in OTHERS),
              *(f'{n}\tequ\t${addresses[n]:x}' for n in WALK),
              f'\torg ${B.SNIP:x}', '\tdc.l native_done', *prefix, 'entry:',
              f'\tmove.l #${CS:x},d6',
              '\tjsr rt_hle_cell_patch',
              '\trts' if predecessor == 'call' else '\tbra native_done',
              'native_done:', '\tnop', implementation]
    return B.D.assemble('\n'.join(source), work / f'native-{predecessor}-{plant}.bin')


def cases(entries):
    return list(synthetic()) + (list(captured()) if entries else [])


def run(entries=False, plant=None, predecessor='direct'):
    p = program()
    prog, addresses, stubs = program_image()
    binary = native(plant, predecessor)
    count = 0
    for name, ram, regs in cases(entries):
        expected = expected_for(name, ram, regs) if admitted(regs, ram) else None
        for kind in CACHES if expected is not None else CACHES[:4] if predecessor == 'direct' else CACHES[:1]:
            for mode in ('live', 'store'):
                def check(ok, detail):
                    if not ok:
                        raise PatchMismatch(count + 1, (name, kind, mode, detail))
                m = B.D.M68k(ram, stubs, {p.hle[n][1] for n in p.compute_rows})
                try:
                    m.load(prog)
                    m.e.write(B.SNIP, binary)
                    warm(m, addresses, ram, regs, kind, expected and expected['ram'])
                    before = cache(m, addresses)
                    m.extra_stops = {int.from_bytes(binary[:4], 'big'): 'native_done'}
                    O.watch_native(m)
                    harness = O.EMSHarness(m, mode, O.entry_live(regs, False))
                    flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
                    got, fl, fx, mem, outs, writes, info = m.run(B.SNIP + 4,
                        (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(41), irq=False)
                    harness.fold()
                    check(not info['err'] and not outs and not info['irq'], info)
                    check(info['stop'] == 'native_done' and info['a7'] == B.D.STACK - 0x100, info)
                    if expected is None:
                        check(m.r('d7') == 0, 'guard accepted')
                        check(all(got[k] == v for k, v in regs.items() if k in got), got)
                        check(not writes and m.gread(0, B.X.RAM) == bytes(ram), 'decline mutated')
                        check(not info['ems'], ('runtime called', info['ems']))
                        check(2 | fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS) == regs['flags'],
                              'decline flags')
                        check(cache(m, addresses) == before, 'decline changed the cell cache')
                    else:
                        at = expected['at'][1] + OFF
                        check(m.r('d7') == RETS.index(at) + 1, ('resume', m.r('d7'), hex(at)))
                        got.update(cs=expected['at'][0], ip=expected['at'][1])
                        actual = dict(registers=got, flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                                      writes=writes, ram=m.gread(0, B.X.RAM),
                                      marks=O.marked(info['ems'], False))
                        errors = O.compare(expected, actual, p.live_in[(MODULE, at)] | set(STATUS), code(p))
                        check(not errors, errors)
                        check((name, kind) not in CACHE or cache(m, addresses) == CACHE[(name, kind)],
                              'cell cache')
                    count += 1
                finally:
                    B.U.uc.uc_close(m.e.h)
    return count


def generated(entries=False):
    """S4: the declined generated body from the entry to the RET reached, from each
    cache; records the cache after it."""
    p = program()
    binary, addresses, stubs = program_image()
    count = 0
    for index, (name, ram, regs) in enumerate(cases(entries)):
        if not admitted(regs, ram):
            continue
        expected = expected_for(name, ram, regs)
        at = expected['at'][1] + OFF
        for kind in CACHES:
            m = B.D.M68k(ram, stubs, {p.hle[n][1] for n in p.compute_rows})
            try:
                m.load(binary)
                warm(m, addresses, ram, regs, kind, expected['ram'])
                m.extra_stops = {addresses[emit.label(MODULE, e)]: f'endpoint {e:x}' for e in RETS}
                O.watch_native(m)
                flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
                got, fl, fx, mem, outs, writes, info = m.run(addresses[emit.label(*FIRST)],
                    (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(41), irq=False)
                if info['err'] or outs or info['irq'] or info['stop'] != f'endpoint {at:x}':
                    raise PatchMismatch(index + 1, (name, kind, info))
                got.update(cs=expected['at'][0], ip=expected['at'][1])
                actual = dict(registers=got, flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                              writes=writes, ram=m.gread(0, B.X.RAM), marks=O.marked(info['ems'], False))
                if errors := O.compare(expected, actual, p.live_in[(MODULE, at)], code(p)):
                    raise PatchMismatch(index + 1, (name, kind, errors))
                CACHE[(name, kind)] = cache(m, addresses)
                count += 1
            finally:
                B.U.uc.uc_close(m.e.h)
    return count


def paths(entries=False):
    """Both resumes reached, a cache dropped by the patch and one kept (the cells
    not covered), and a decline of each kind present."""
    reached = {expected_for(n, r, g)['at'][1] + OFF for n, r, g in cases(entries) if admitted(g, r)}
    assert reached == set(RETS), sorted(map(hex, reached))
    assert sum(not admitted(g, r) for n, r, g in cases(entries)) >= 10, 'too few declines'


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--entries', action='store_true')
    ap.add_argument('--sabotage', action='store_true')
    ap.add_argument('--plant', nargs='*')
    ap.add_argument('--predecessors', action='store_true')
    ap.add_argument('--generated', action='store_true')
    args = ap.parse_args()
    paths(args.entries)
    if args.generated or args.sabotage:
        print('cell patch:', generated(args.entries), 'generated original cases pass', flush=True)
        dropped = sum(CACHE[(n, 'covered')][-2:] == b'\0\0' for n, r, g in cases(args.entries)
                      if (n, 'covered') in CACHE)
        kept = sum(CACHE[(n, 'valid')][-2:] == b'\xff\xff' for n, r, g in cases(args.entries)
                   if (n, 'valid') in CACHE)
        assert dropped and kept, ('the hooks: covered caches dropped', dropped, 'valid ones kept', kept)
    for predecessor in PREDECESSORS if args.predecessors else ('direct',):
        print('cell patch:', predecessor, run(args.entries, predecessor=predecessor),
              'original/guard cases pass', flush=True)
    if args.sabotage:
        for plant in PLANTS:
            if args.plant and plant not in args.plant:
                continue
            try:
                run(plant=plant)
            except PatchMismatch as error:
                print('cell patch:', plant, 'caught:', str(error)[:300], flush=True)
            else:
                raise AssertionError(plant + ' escaped')
