#!/usr/bin/env python3
"""FLIGHT's span sorts (annotations/hle.csv services span_sort4 and span_sort3,
FLIGHT.OVL+2269C and +2274E, src/runtime/compute_spans.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to its
continuation (+226CE, +22780), and the native in the 68k harness under both EMS
harness modes; compute_oracle.compare over all RAM, every register, the status flags,
the code and VRAM write-address sets and the video marks' coverage. A declined case
must leave every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py spansortA FLIGHT.OVL+2269C
1,20,300,3000 --milestones m17-combat-film, and spansortB FLIGHT.OVL+2274E with the
same hits; missing ones fail), and synthetic lists built on the first of each (its
RAM holds the original code): none, one and two records, reversed, random with
repeated keys (the sort's stability), the most records the sorts hold, and each
decline (TF, the key segment in the EMS frame, DS at A000h, the end below the first
record or not whole records past it, too many records, a pointer FFFFh, a key word
at 9FFFFh or meeting the records at either end).

--sabotage: plants in the native's source, each caught.
"""
from __future__ import annotations

import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
import m68k_diff as D  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.lower import LOADSEG  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = ROOT / 'src/runtime/compute_spans.s'
HITS = 4
CS = LOADSEG + 0x200E
HANDLED = 1                         # d7: the row's continuation
NMAX = 448


class Sort:
    def __init__(self, tag, service, entry, resume, first, size, disp, end_reg):
        self.tag, self.service = tag, service
        self.entry, self.resume = (CS, entry), (CS, resume)
        self.first, self.size, self.disp, self.end_reg = first, size, disp, end_reg
        self.dir = ROOT / f'ref/dosbox/runs/native-{tag}-m17-combat-film/trace'


SORTS = (Sort('spansortA', 'span_sort4', 0x6E6C, 0x6E9E, 0x3F1C, 4, 2, 'bp'),
         Sort('spansortB', 'span_sort3', 0x6F1E, 0x6F50, 0x39DC, 3, 1, 'si'))

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('equal keys moved (unstable)', '\tbcc.s\t.s2\t\t\t; key j - 1 not above key i',
     '\tbhi.s\t.s2\t\t\t; key j - 1 not above key i'),
    ('AX not the next to last key', '\tmove.w\t(a0,d7.w),d0\n', '\n'),
    ('BX without the first step', '\tbne.s\t.a2\n\tmoveq\t#1,d7\n', '\tbra.s\t.a2\n\tmoveq\t#1,d7\n'),
    ('DI one record early', '\tsub.w\td3,d2\t\t\t; DI', '\tsub.w\td3,d2\n\tsub.w\td3,d2\t\t\t; DI'),
    ('DH not cleared', '\tand.w\t#$00ff,d2\t\t; DH 0\n', '\n'),
    ('PF not set', '\tclr.b\tG_PF(a6)\t\t; the result byte 0: PF', '\tmove.b\t#1,G_PF(a6)'),
    ('a short record\'s byte not moved', '.m3:\tmove.b\t(a0),-3(a0)\n', '.m3:\n'),
    ('a key in the records not declined', '\tbcs\t.kn\t\t\t; and starts below their end', '\tnop'),
    ('a pointer FFFFh not declined', '\tcmp.w\t#$ffff,d0\n\tbeq\t.kn\n', '\n'),
    ('a key word at 9FFFFh not declined', '\tcmp.l\t#$9ffff,d0\n\tbcc\t.kn\n', '\n'),
)


def native_binary(work: Path, text: str, service: str) -> bytes:
    """The native's source as the build assembles it, on the test equates and the
    harness's stubs, after a two-line caller: d6 = CS, the hook's call."""
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', f'\tjsr\trt_hle_{service}',
            '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'native.bin')


def native(binary: bytes, ram, regs: dict, mode: str):
    m = D.M68k(ram)
    try:
        m.load(binary)
        O.watch_native(m)
        harness = O.EMSHarness(m, mode, O.entry_live(regs, False))
        flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
        got, fl, fx, mem, outs, writes, info = m.run(D.CODE,
            (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(7), irq=False)
        harness.fold()
        word = fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS)
        return got, word, writes, m.gread(0, D.X.RAM), info
    finally:
        D.U.uc.uc_close(m.e.h)


def case(sort: Sort, binary: bytes, ram, regs: dict, handled: bool, label: str) -> int:
    expected = O.run(ram, regs, sort.resume, limit=60_000_000) if handled else None
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info = native(binary, ram, regs, mode)
        where = (sort.service, label, mode)
        assert not info['err'] and info['stop'] == 'T_END', (where, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (where, 'native stack')
        d7 = info['d7.l']
        bases = {a: D.TOP - got[s] * 16 - 0x7fff for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
        assert info['segbase'] == bases, (where, 'segment bases')
        if not handled:
            assert d7 == 0, (where, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (where, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry, (where, 'flags changed', hex(word), hex(entry))
            assert not writes and after == bytes(ram), (where, 'memory changed')
            assert not info['ems'], (where, 'runtime called', info['ems'])
            count += 1
            continue
        assert d7 == HANDLED, (where, 'declined or wrong resume', d7)
        got.update(cs=sort.resume[0], ip=sort.resume[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (where, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                            for k, v in expected['registers'].items()
                                            if actual['registers'].get(k) != v},
                            first_difference(expected['ram'], after))
        count += 1
    return count


def first_difference(a: bytes, b: bytes):
    for k in range(len(a)):
        if a[k] != b[k]:
            return f'RAM {k:05x}: {a[k]:02x} {b[k]:02x}'
    return None


def put(ram, linear, value):
    ram[linear] = value & 0xff
    ram[linear + 1] = value >> 8 & 0xff


class Synthetic:
    """Lists on a recorded entry: records at DS:first, keys in a table at ES:KEYS."""
    KEYS = 0x8000

    def __init__(self, sort: Sort, ram: bytes, regs: dict):
        self.sort, self.ram, self.regs = sort, ram, regs

    def build(self, keys=(), ptrs=None, end=None, regs=None, raw=None):
        s, ram, r = self.sort, bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        ds, es = r['ds'], r['es']
        n = len(keys)
        if ptrs is None:
            ptrs = [self.KEYS + 2 * i for i in range(n)]
        lo, hi = ds * 16 + s.first, ds * 16 + s.first + s.size * n
        for i, (k, p) in enumerate(zip(keys, ptrs)):
            rec = ds * 16 + s.first + s.size * i
            if s.size == 4:
                put(ram, rec, 0x1000 + i * 7)
            else:
                ram[rec] = (i * 5 + 1) & 0xff
            put(ram, rec + s.disp, p)
        for k, p in zip(keys, ptrs):    # a key word meeting the records is their bytes
            if p != 0xFFFF and es * 16 + p + 1 < len(ram) and not lo - 1 <= es * 16 + p < hi:
                put(ram, es * 16 + p, k)
        for linear, v in (raw or {}).items():
            put(ram, linear, v)
        r[s.end_reg] = s.first + s.size * n if end is None else end
        return bytes(ram), r


def synthetic_cases(base: Synthetic):
    s = base.sort
    rng = random.Random(1997)
    biggest = NMAX if s.size == 3 else 300     # A: 300 records end at 43CCh, below its variables' page
    handled = [
        ('no records', dict(keys=())),
        ('one record', dict(keys=(5,))),
        ('two in order', dict(keys=(5, 9))),
        ('two swapped', dict(keys=(9, 5))),
        ('two equal', dict(keys=(7, 7))),
        ('eighteen reversed', dict(keys=tuple(range(18, 0, -1)))),
        ('forty random with repeats', dict(keys=tuple(rng.randrange(6) for _ in range(40)))),
        ('keys at both ends of the range', dict(keys=(0xFFFF, 0, 0x8000, 0xFFFF, 0))),
        ('one key shared by every pointer', dict(keys=(3,) * 6, ptrs=[0x8000] * 6)),
        ('the most records, random', dict(keys=tuple(rng.randrange(1 << 16) for _ in range(biggest)))),
    ]
    tf = base.regs['flags'] | 1 << 8
    declined = [
        ('TF set', dict(keys=(9, 5), regs=dict(flags=tf))),
        ('the keys in the EMS frame', dict(keys=(9, 5), regs=dict(es=0xD000 + 0x20))),
        ('DS at A000h', dict(keys=(), regs=dict(ds=0xA000))),
        ('the end below the first record', dict(keys=(), end=s.first - s.size)),
        ('not whole records', dict(keys=(9, 5), end=s.first + 2 * s.size - 1)),
        ('more records than the native holds', dict(keys=(), end=s.first + s.size * (NMAX + 1))),
        ('a pointer FFFFh', dict(keys=(9, 5), ptrs=[0x8000, 0xFFFF])),
        ('a key word at 9FFFFh', dict(keys=(9, 5), ptrs=[0x8000, 0xFFEF], regs=dict(es=0x9001))),
        ('a key word ending in the first record', dict(keys=(9, 5), ptrs=[0x8000, s.first - 1],
                                                        regs=dict(es=base.regs['ds']))),
        ('a key word starting in the last record', dict(keys=(9, 5), ptrs=[0x8000, s.first + 2 * s.size - 1],
                                                         regs=dict(es=base.regs['ds']))),
    ]
    return handled, declined


def recorded(sort: Sort):
    snaps = [sort.dir / f'snap-entry{k}' for k in range(HITS)]
    missing = [p for p in snaps if not (p / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries (tools/native_entries.py {sort.tag} FLIGHT.OVL+... '
                         f'1,20,300,3000 --milestones m17-combat-film): {missing}')
    out = []
    for p in snaps:
        ram, regs = O.load_entry(p)
        if (regs['cs'], regs['ip']) != sort.entry:
            raise SystemExit(f'{p}: not at {sort.entry[0]:04X}:{sort.entry[1]:04X}')
        out.append((p.name, ram, regs))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='span-sort-') as d:
        for sort in SORTS:
            binary = native_binary(Path(d), text, sort.service)
            for name, ram, regs in entries[sort.tag]:
                count += case(sort, binary, ram, regs, True, name)
            base = Synthetic(sort, entries[sort.tag][0][1], entries[sort.tag][0][2])
            handled, declined = synthetic_cases(base)
            for kind, cases in ((True, handled), (False, declined)):
                for label, kw in cases:
                    ram, regs = base.build(**kw)
                    count += case(sort, binary, ram, regs, kind, label)
    return count


def main() -> int:
    code_set()
    entries = {s.tag: recorded(s) for s in SORTS}
    text = SOURCE.read_text()
    print('span sorts:', check(text, entries), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), entries)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
