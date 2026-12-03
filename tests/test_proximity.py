#!/usr/bin/env python3
"""FLIGHT's proximity test with its distance estimate (annotations/hle.csv service
proximity, FLIGHT.OVL+06D44 to +06D81 and the exit +06FBB, src/runtime/compute_proximity.s)
against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to the endpoint
it reaches (+06D81: no contact, +06FBB: contact), and the native in the 68k harness
under both EMS harness modes; compute_oracle.compare over all RAM (the words below SP
included), every register, the status flags, the code and VRAM write-address sets and
the video marks' coverage; the native's d7 must name the endpoint the original
reached. A declined case must leave every register, flag and byte untouched (d7 = 0)
and call no runtime.

Entries: the recorded ones (tools/native_entries.py proximity FLIGHT.OVL+06D44
1,40,400,3000 --milestones m13-mission-flight,m17-combat-film; missing ones fail), and
synthetic positions on the first m17 entry: each axis at, above and below 4.0 in both
signs (80000000h among them), the first estimate at and past 4.0 and its ties, each
size class (types 10h and 0Dh shifted left, classes 6 and 5 right, others as read)
with contact and none on both compare paths (the high words apart, equal), random
positions near the limits, the frame window just above the variables; declined: TF
set, DS other than SS, DS at 9001h, SP other than BP - 1Eh, BP below 30h, the frame
window meeting a variable (one byte into the highest among them), an object byte in
the window or in [D5E6..D5E9], ES at A000h, the table word past 9FFFFh or in the
window.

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

SOURCE = ROOT / 'src/runtime/compute_proximity.s'
CS = LOADSEG + 0x0ABF
ENTRY = 0x0A04                      # FLIGHT.OVL+06D44
MISS, HIT = (CS, 0x0A41), (CS, 0x0C7B)   # +06D81, +06FBB
ENDS = {MISS: 1, HIT: 2}            # d7: the endpoints in ascending order
MILESTONES = ('m13-mission-flight', 'm17-combat-film')
HITS = 4

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('a limit as unsigned', '\tblt.s\t.on\n\tbgt.s\t.hi\n', '\tbcs.s\t.on\n\tbhi.s\t.hi\n'),
    ('a limit with its low word ignored', '\ttst.w\td7\n\tbeq.s\t.on\n', '\tbra.s\t.on\n'),
    ('an absolute value not taken', '\tbpl.s\t.p\\@\n\tneg.l\td7\n', '\tbra.s\t.p\\@\n\tneg.l\td7\n'),
    ('the estimate\'s ties the other way', '\tbcc.s\t.ge\t\t\t; b >= a\n', '\tbhi.s\t.ge\t\t\t; b >= a\n'),
    ('the estimate\'s quarter not shifted', '\tmove.l\td2,d7\n\tlsr.l\t#2,d7\n', '\tmove.l\td2,d7\n'),
    ('[D5E8] not 4', '\tmove.w\t#4,($7ffe-$d5e8,a3)', '\tmove.w\t#5,($7ffe-$d5e8,a3)'),
    ('[D5E6] not the estimate', '\tmove.w\td6,($7ffe-$d5e6,a3)\n', '\n'),
    ('the estimate\'s return word', 'RET_EST1\tequ\t$0ac2', 'RET_EST1\tequ\t$0ac3'),
    ('the second estimate\'s return word', 'RET_EST2\tequ\t$0c66', 'RET_EST2\tequ\t$0c65'),
    ('no BP below SP', '\tmove.w\tpx_bp,($30,a0)\n', '\n'),
    ('type 0Dh not shifted', '\tcmpi.b\t#$0d,px_type\n\tbeq.s\t.shl\n', '\n'),
    ('class 5 not shifted', '\tcmpi.b\t#5,px_class\n\tbne.s\t.size\n', '\tbra.s\t.size\n'),
    ('the right shift logical', '\tasr.l\t#4,d1', '\tlsr.l\t#3,d1'),
    ('[BP-1Ah] not BX', '\tmove.w\td7,($1a,a0)\t\t; [BP-1Ah] = BX\n', '\n'),
    ('contact on equal high words only', '\tbne.s\t.cmp\n\tswap\td4\n\tswap\td5\n', '\tbra.s\t.cmp\n'),
    ('contact when below', '\tscc\tpx_hit', '\tscs\tpx_hit'),
    ('no AF from a compare', '\tmove.b\td6,G_AF(a6)\n', '\n'),
    ('no PF from a compare', '\tmove.b\td0,G_PF(a6)\n', '\n'),
    ('SI not [BP+8]', '\tmovea.w\td7,a4\t\t\t; SI = [BP+8]\n', '\n'),
    ('ES not set', '\tmove.w\td7,G_ES(a6)\n', '\n'),
    ('TF not declined', '\ttst.b\tG_TF(a6)\n\tbne\tpx_no\n', '\n'),
    ('SS other than DS not declined', '\tcmp.w\tG_SS(a6),d7\n\tbne\tpx_no\n', '\n'),
    ('SP not checked', '\tcmp.l\t#$1e,d7\n\tbne\tpx_decline\n', '\n'),
    ('the variables\' end one too low', 'PX_VARS_END\tequ\t$d5ea', 'PX_VARS_END\tequ\t$d5e9'),
    ('the window not checked', '\tbls.s\t.v\t\t\t; ends at or below the window\n\tbra\tpx_decline\n',
     '\tbra.s\t.v\n'),
    ('the table word past 9FFFFh not declined', '\tcmp.l\t#$a0000,d2\n\tbhi\tpx_decline\n', '\n'),
)


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', '\tjsr\trt_hle_proximity',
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


def case(binary: bytes, ram, regs: dict, handled: bool, label: str, want=None) -> int:
    expected = None
    if handled:
        expected = O.run(ram, regs, MISS, limit=200_000, returns=(HIT,))
        if want is not None:
            assert tuple(expected['at']) == want, (label, 'the case does not reach', want, expected['at'])
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info = native(binary, ram, regs, mode)
        where = (label, mode)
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
        at = tuple(expected['at'])
        assert d7 == ENDS[at], (where, 'declined or the wrong endpoint', d7, at)
        got.update(cs=at[0], ip=at[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (where, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                            for k, v in expected['registers'].items()
                                            if actual['registers'].get(k) != v},
                            first_difference(expected['ram'], after))
        assert not info['ems'], (where, 'runtime called', info['ems'])
        count += 1
    return count


def first_difference(a: bytes, b: bytes):
    for k in range(len(a)):
        if a[k] != b[k]:
            return f'RAM {k:05x}: {a[k]:02x} {b[k]:02x}'
    return None


P = (0xD3C0, 0xD3C8, 0xD562)        # the viewer's x, y, z
Q1 = (0xD56C, 0xD59C, 0xD5A4)       # the first stage's point
Q2 = (0xCFEC, 0xCFF8, 0xD004)       # the second stage's
Q3 = (0xD010, 0xD1AE, 0xD3B8)       # and the second point it adds


class Synthetic:
    def __init__(self, ram: bytes, regs: dict):
        self.ram, self.regs = ram, regs

    def build(self, p=(0, 0, 0), q1=(0, 0, 0), q2=(0, 0, 0), q3=(0, 0, 0), type_=4, class_=0,
              size=0x100, index=None, regs=None, raw=None, es=None):
        ram, r = bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        ds = r['ds'] * 16
        for offs, vals in ((P, p), (Q1, q1), (Q2, q2), (Q3, q3)):
            for o, v in zip(offs, vals):
                put32(ram, ds + o, v)
        ss = r['ss'] * 16
        idx = word(ram, ss + r['bp'] + 8) if index is None else index
        put16(ram, ss + r['bp'] + 8, idx)
        bx = idx * 0x54 & 0xFFFF
        ram[ds + ((bx + 0x9810) & 0xFFFF)] = type_
        ram[ds + ((bx + 0x980F) & 0xFFFF)] = class_
        if es is not None:
            put16(ram, ds + 0x65BE, es)
        seg = word(ram, ds + 0x65BE)
        put16(ram, seg * 16 + ((0x12 * type_ + 0x469) & 0xFFFF), size)
        for linear, v in (raw or {}).items():
            ram[linear] = v
        return bytes(ram), r


def word(ram, a):
    return ram[a] | ram[a + 1] << 8


def put16(ram, a, v):
    ram[a] = v & 0xFF
    ram[a + 1] = v >> 8 & 0xFF


def put32(ram, a, v):
    put16(ram, a, v & 0xFFFF)
    put16(ram, a + 2, v >> 16 & 0xFFFF)


M = 0xFFFFFFFF
LIM = 0x40000


def axes(x, y, z):
    """Positions whose first-stage differences are x, y, z (P - Q1)."""
    p = (0x01234567, 0x00ABCDEF, 0x7654321)
    return dict(p=p, q1=tuple((a - d) & M for a, d in zip(p, (x, y, z))))


def synthetic_cases(base: Synthetic):
    rng = random.Random(1997)
    handled = []
    near = (0, 1, LIM - 1, LIM, LIM + 1, LIM + 0x10000, 0x7FFFFFFF, 0x80000000)
    for axis in range(3):
        for v in near:
            for sign in (1, -1):
                d = [0x100, 0x200, 0x300]
                d[axis] = (v * sign) & M
                handled.append((f'axis {axis} at {sign * v:x}', dict(axes(*d))))
    # the first estimate: the largest plus a quarter of the others, at and past 4.0
    for x, y, z in ((LIM, 0, 0), (LIM, 4, 0), (LIM, 3, 3), (LIM - 8, 16, 16), (0x30000, 0x30000, 0x30000),
                    (0x20000, 0x20000, 0x20000), (0x30000, 0x30000, 0), (0, 0x30000, 0x30000),
                    (0x10000, 0x30000, 0x30000), (0x30000, 0x10000, 0x30000), (0x30000, 0x30000, 0x10000),
                    (LIM, LIM, LIM), (0, 0, 0)):
        handled.append((f'estimate {x:x} {y:x} {z:x}', dict(axes(x, y, z))))
    # the second stage: size classes, contact and none
    p = (0x01000000, 0x02000000, 0x03000000)
    for type_, class_ in ((4, 0), (0x10, 0), (0x0D, 0), (4, 6), (4, 5), (0x10, 6), (7, 1)):
        for size in (0, 0x10, 0x400, 0xFFFF):
            for q2d, q3d in (((0, 0, 0), (0, 0, 0)), ((0x8000, 0x8000, 0x8000), (0x100, 0x100, 0x100)),
                             ((0x20000, 0, 0), (0, 0x1000, 0)), ((0x7FFFFFFF, 1, 2), (3, 4, 5))):
                q1 = tuple((a - d) & M for a, d in zip(p, (0x8000, 0x4000, 0x2000)))
                q2 = tuple((a - d) & M for a, d in zip(p, q2d))
                q3 = tuple((a - d) & M for a, d in zip(q1, q3d))
                handled.append((f'stage 2 type {type_:x} class {class_} size {size:x} {q2d[0]:x}',
                                dict(p=p, q1=q1, q2=q2, q3=q3, type_=type_, class_=class_, size=size)))
    for k in range(60):
        p = tuple(rng.randrange(1 << 32) for _ in range(3))
        q1 = tuple((a - rng.choice((1, -1)) * rng.randrange(0x60000)) & M for a in p)
        q2 = tuple((a - rng.choice((1, -1)) * rng.randrange(0x60000)) & M for a in p)
        q3 = tuple((a - rng.choice((1, -1)) * rng.randrange(0x60000)) & M for a in q1)
        handled.append((f'random {k}', dict(p=p, q1=q1, q2=q2, q3=q3, type_=rng.choice((4, 0x10, 0x0D, 9)),
                                            class_=rng.choice((0, 5, 6)), size=rng.randrange(0x10000))))
    # the window just above the variables (the walk skipped)
    handled.append(('the window above [D5E9]', dict(axes(0x100, 0x200, 0x300),
                                                    regs=dict(bp=0xD61A, sp=0xD61A - 0x1E))))
    r = base.regs
    ss, bp = r['ss'], r['bp']
    tf = r['flags'] | 1 << 8
    near1 = axes(0x100, 0x200, 0x300)
    declined = [
        ('TF set', dict(near1, regs=dict(flags=tf))),
        ('DS other than SS', dict(near1, regs=dict(ds=r['ds'] + 1))),
        ('DS at 9001h', dict(near1, regs=dict(ds=0x9001, ss=0x9001))),
        ('SP other than BP - 1Eh', dict(near1, regs=dict(sp=r['sp'] - 2))),
        ('BP below 30h', dict(near1, regs=dict(bp=0x2E, sp=0x10))),
        ('the window meeting [D3C0]', dict(near1, regs=dict(bp=0xD3E0, sp=0xD3E0 - 0x1E))),
        ('the window meeting [D5E6]', dict(near1, regs=dict(bp=0xD5F0, sp=0xD5F0 - 0x1E))),
        ('the window meeting [D5E9]', dict(near1, regs=dict(bp=0xD619, sp=0xD619 - 0x1E))),
        ('ES at A000h', dict(near1, es=0xA000)),
        ('the table word past 9FFFFh', dict(near1, es=0x9FFF, type_=0x10)),
    ]
    # an object byte in the window: an index whose BX + 9810h lands at BP - 20h
    for k in range(0x10000):
        if (k * 0x54 + 0x9810) & 0xFFFF == (bp - 0x20) & 0xFFFF:
            declined.append(('an object byte in the window', dict(near1, index=k)))
            break
    return handled, declined


def recorded():
    out = []
    for m in MILESTONES:
        d = ROOT / f'ref/dosbox/runs/native-proximity-{m}/trace'
        snaps = [d / f'snap-entry{k}' for k in range(HITS)]
        missing = [p for p in snaps if not (p / 'ram.bin').exists()]
        if missing:
            raise SystemExit(f'missing entries (tools/native_entries.py proximity FLIGHT.OVL+06D44 '
                             f'1,40,400,3000 --milestones {",".join(MILESTONES)}): {missing}')
        for p in snaps:
            ram, regs = O.load_entry(p)
            if (regs['cs'], regs['ip']) != (CS, ENTRY):
                raise SystemExit(f'{p}: not at {CS:04X}:{ENTRY:04X}')
            out.append((f'{m}/{p.name}', ram, regs))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries, quick=False) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='proximity-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs in entries:
            count += case(binary, ram, regs, True, name)
        base = Synthetic(*next((ram, regs) for name, ram, regs in entries if 'm17' in name))
        handled, declined = synthetic_cases(base)
        for kind, cases in ((True, handled), (False, declined)):
            for label, kw in cases:
                ram, regs = base.build(**kw)
                count += case(binary, ram, regs, kind, label)
    return count


def main() -> int:
    code_set()
    entries = recorded()
    text = SOURCE.read_text()
    print('proximity:', check(text, entries), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), entries)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
        print(f'{len(PLANTS)} plants caught', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
