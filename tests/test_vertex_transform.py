#!/usr/bin/env python3
"""FLIGHT's vertex transform (annotations/hle.csv service vertex_transform,
FLIGHT.OVL+20D60, src/runtime/compute_vertex.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to its
continuation (+20EA9), and the native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the status flags, the code and
VRAM write-address sets and the video marks' coverage. A declined case must leave
every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py vxform FLIGHT.OVL+20D60
1,40,400,3000 --milestones m12-training-flight,m17-combat-film; missing ones fail),
and synthetic vertex lists built on the first m17 entry (its RAM holds the original
code): one vertex up to 400, references to earlier slots (odd slots included, ones
reading past a cache into the next), extreme words and matrix entries, words with
high byte 7Eh and 80h, the input over the caches (a third word over a cache word the
first component writes) and over the counter, the output
next to the tables at either end, the input in the EMS frame where the entry has it,
and each decline (TF, no vertices, DS above 9000h or below CS + 1000h, the output
past FFFFh or meeting the tables at either end, the input past FFFFh, in A000h and
D000h, or past 9FFFFh).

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

SOURCE = ROOT / 'src/runtime/compute_vertex.s'
SERVICE = 'vertex_transform'
OFF = 0x1B830
CS = LOADSEG + 0x200E
ENTRY = (CS, 0x20D60 - OFF)
RESUME = (CS, 0x20EA9 - OFF)
HANDLED = 1                         # d7: the row's continuation
HITS = 4
MILESTONES = ('m12-training-flight', 'm17-combat-film')

# plants: (name, the source text, its replacement); each must be caught
PLANTS = (
    ('a reference slot without CL', '.r1:\tmove.w\td4,d7\n\tadd.w\td1,d7\n', '.r1:\tmove.w\td4,d7\n'),
    ('a reference slot masked to 0Fh', '.r0:\tmove.w\td4,d7\n\tadd.w\td1,d7\n\tand.w\t#$1f,d7',
     '.r0:\tmove.w\td4,d7\n\tadd.w\td1,d7\n\tand.w\t#$0f,d7'),
    ('the product\'s low word', '\tmuls.w\t($7ffe-$2efa,a3),d6\n\tswap\td6\n',
     '\tmuls.w\t($7ffe-$2efa,a3),d6\n'),
    ('the slot not masked', '\tand.w\t#$1f,d5\t\t\t; BP = CX & 1Fh\n', '\n'),
    ('a cache word not written', '\tmove.w\td6,($7ffe-$2e52,a0)\n\tadd.w\td6,d2\n\tmove.w\td4,d6\n',
     '\tadd.w\td6,d2\n\tmove.w\td4,d6\n'),
    ('the sum not sign-extended', '\text.l\td2\n', '\tand.l\t#$ffff,d2\n'),
    ('the counter on negatives too', '\tbmi.s\t.neg\n', '\n'),
    ('the counter not cleared', '\tclr.b\t($7fff-$2ad9,a3)\t; MOV BYTE [2AD9],0\n', '\n'),
    ('BX the input word after a reference', '\tmove.w\t($7ffe-$2ed2,a2),d4\t; BX: the last cache word\n'
     '\tmove.w\td4,($7ffe-$2ed2,a0)\n\tadd.w\td4,d3\n',
     '\tmove.w\t($7ffe-$2ed2,a2),d6\n\tmove.w\td6,($7ffe-$2ed2,a0)\n\tadd.w\td6,d3\n'),
    ('BP not 2', '\tmove.w\t#2^$7fff,d5\t\t; BP 2\n', '\n'),
    ('PF not set', '\tclr.b\tG_PF(a6)\t\t; the result byte 0: PF', '\tmove.b\t#1,G_PF(a6)'),
    ('SI not advanced', '\tmovea.w\td7,a4\n', '\tmove.w\t(4+28+2-4,sp),d7\n\tmovea.w\td7,a4\n'),
    ('the third word read before the first component\'s writes',
     (('.vertex:\n\tmove.w\td1,d5\n', '.vertex:\n\tmove.w\t-4(a4),-(sp)\n\tmove.w\td1,d5\n'),
      ('.c2:\tmove.w\t-4(a4),d4\n\tcmpi.b\t#$7f,-4(a4)\n',
       '.c2:\tmove.w\t(sp)+,d4\n\tmove.w\td4,d7\n\tlsr.w\t#8,d7\n\tcmp.b\t#$7f,d7\n')), None),
    ('the input read once per vertex', '\tsubq.l\t#6,a4\t\t\t; ADD SI,6\n', '\n'),
    ('no vertices not declined', '\tbeq\tvx_decline\n\tmoveq\t#0,d2\n', '\tmoveq\t#0,d2\n'),
    ('the output meeting the matrix not declined', '\tcmp.w\t#$2f04,d2\n', '\tcmp.w\t#$2efe,d2\n'),
    ('the output meeting the translation not declined', '\tcmp.l\t#$2ac6,d3\n', '\tcmp.l\t#$2ac8,d3\n'),
    ('the output wrap not declined', '\tcmp.l\t#$10000,d3\n\tbhi\tvx_decline\n', '\n'),
    ('the input past 9FFFFh not declined', '\tcmp.l\t#$a0000,d2\n\tbhi\tvx_decline4\n', '\n'),
    ('the EMS guard skipped', '.ems:\tjsr\trt_ems_es\t\t; a1: the base for these bytes\n', '.ems:\n'),
    ('DS below CS + 1000h not declined', '\tcmp.l\t#$1000,d7\n\tblt\tvx_no\n', '\n'),
)


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', f'\tjsr\trt_hle_{SERVICE}',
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


def first_difference(a: bytes, b: bytes):
    for k in range(len(a)):
        if a[k] != b[k]:
            return f'RAM {k:05x}: {a[k]:02x} {b[k]:02x}'
    return None


def case(binary: bytes, ram, regs: dict, handled: bool, label: str) -> int:
    expected = O.run(ram, regs, RESUME, limit=60_000_000) if handled else None
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info = native(binary, ram, regs, mode)
        where = (label, mode)
        assert not info['err'] and info['stop'] == 'T_END', (where, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (where, 'native stack')
        d7 = info['d7.l']
        if not handled:
            bases = {a: D.TOP - got[s] * 16 - 0x7fff for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
            assert info['segbase'] == bases, (where, 'segment bases')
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
        got.update(cs=RESUME[0], ip=RESUME[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (where, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                            for k, v in expected['registers'].items()
                                            if actual['registers'].get(k) != v},
                            first_difference(expected['ram'], after))
        count += 1
    return count


def put(ram, linear, value):
    ram[linear] = value & 0xff
    ram[linear + 1] = value >> 8 & 0xff


class Synthetic:
    """Vertex lists on a recorded entry: the tables at DS, the words at ES:SI."""

    def __init__(self, ram: bytes, regs: dict):
        self.ram, self.regs = ram, regs

    def build(self, words=(), n=None, regs=None, matrix=None, translation=None, rng=None):
        ram, r = bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        rng = rng or random.Random(5)
        ds, es = r['ds'] * 16, r['es'] * 16
        if es < 0xA0000 and r['es'] * 16 + r['si'] + len(words) * 2 <= 0xA0000:
            for k, w in enumerate(words):
                put(ram, es + ((r['si'] + 2 * k) & 0xffff), w)
        if matrix is not None:
            for k, v in enumerate(matrix):
                put(ram, ds + 0x2EF2 + 2 * k, v)
        if translation is not None:
            for k, v in enumerate(translation):
                put(ram, ds + 0x2AC6 + 4 * k, v & 0xffff)
                put(ram, ds + 0x2AC8 + 4 * k, v >> 16 & 0xffff)
        for k in range(0x2DD2, 0x2EF2, 2):          # the caches: anything
            put(ram, ds + k, rng.randrange(1 << 16))
        put(ram, ds + 0x2AFB, len(words) // 3 if n is None else n)
        return bytes(ram), r


def vertex_words(rng, n, refs=0.3, extreme=False):
    out = []
    for _ in range(n * 3):
        if rng.random() < refs:
            out.append(0x7F00 | rng.randrange(256))
        elif extreme:
            out.append(rng.choice((0x8000, 0x7FFF, 0x7EFF, 0x807F, 0xFFFF, 0, 1, 0x7E80)))
        else:
            out.append(rng.randrange(1 << 16))
    return out


def synthetic_cases(base: Synthetic):
    rng = random.Random(1993)
    ds = base.regs['ds']
    plain = dict(es=ds, si=0xA000, di=0x39DC)
    m = [rng.randrange(1 << 16) for _ in range(9)]
    t = [rng.randrange(1 << 32) for _ in range(3)]
    handled = []
    for n in (1, 2, 15, 16, 17, 40, 400):
        handled.append((f'{n} vertices', dict(words=vertex_words(rng, n), regs=plain, matrix=m, translation=t)))
    handled += [
        ('every word a reference', dict(words=[0x7F00 | rng.randrange(256) for _ in range(60)], regs=plain)),
        ('odd references reading past a cache', dict(words=[0x7F00 | (31 - 2 * (k % 3)) for k in range(48)], regs=plain)),
        ('extreme words and matrix', dict(words=vertex_words(rng, 33, 0.1, True), regs=plain,
                                          matrix=[0x8000, 0x7FFF, 0xFFFF, 0x8000, 1, 0, 0x8000, 0x8001, 0x7FFF],
                                          translation=[0x7FFFFFFF, 0x80000000, 0xFFFFFFFF])),
        ('negative and zero third dwords', dict(words=vertex_words(rng, 30), regs=plain,
                                                translation=[0, 0, 0])),
        ('more than 255 counted', dict(words=[0, 0, 0] * 300, regs=plain, translation=[0, 0, 5])),
        ('the input over the caches', dict(words=(), n=12, regs=dict(es=ds, si=0x2DD2, di=0x39DC))),
        ('the third word over the first component\'s caches', dict(words=(), n=1, regs=dict(es=ds, si=0x2DF0, di=0x39DC))),
        ('the input over the counter', dict(words=(), n=4, regs=dict(es=ds, si=0x2AD4, di=0x39DC))),
        ('the input over the output', dict(words=vertex_words(rng, 20), regs=dict(es=ds, si=0x3A00, di=0x39DC))),
        ('the output just past the matrix', dict(words=vertex_words(rng, 5), regs=dict(plain, di=0x2F04))),
        ('the output just below the translation', dict(words=vertex_words(rng, 2), regs=dict(plain, di=0x2AC6 - 24))),
        ('the output up to FFFFh', dict(words=vertex_words(rng, 2), regs=dict(plain, di=0x10000 - 24))),
        ('the input up to FFFFh', dict(words=vertex_words(rng, 3), regs=dict(plain, si=0x10000 - 18))),
        ('the input up to 9FFFFh', dict(words=vertex_words(rng, 2), regs=dict(es=0x9000, si=0xFFF4, di=0x39DC))),
    ]
    tf = base.regs['flags'] | 1 << 8
    declined = [
        ('TF set', dict(words=vertex_words(rng, 2), regs=dict(plain, flags=tf))),
        ('no vertices', dict(words=(), n=0, regs=plain)),
        ('DS above 9000h', dict(words=(), n=1, regs=dict(plain, ds=0x9001))),
        ('DS below CS + 1000h', dict(words=(), n=1, regs=dict(plain, ds=CS + 0xFFF))),
        ('the output past FFFFh', dict(words=vertex_words(rng, 2), regs=dict(plain, di=0x10000 - 23))),
        ('the output meeting the matrix', dict(words=vertex_words(rng, 1), regs=dict(plain, di=0x2F03))),
        ('the output meeting the translation', dict(words=vertex_words(rng, 1), regs=dict(plain, di=0x2AC6 - 11))),
        ('the output over the count', dict(words=vertex_words(rng, 1), regs=dict(plain, di=0x2AF8))),
        ('the input past FFFFh', dict(words=vertex_words(rng, 3), regs=dict(plain, si=0x10000 - 17))),
        ('the input in A000h', dict(words=(), n=1, regs=dict(plain, es=0xA000, si=0))),
        ('the input at D000h', dict(words=(), n=1, regs=dict(plain, es=0xD000, si=0))),
        ('the input past 9FFFFh', dict(words=(), n=2, regs=dict(plain, es=0x9000, si=0xFFF5))),
    ]
    return handled, declined


def recorded():
    out = []
    for milestone in MILESTONES:
        d = ROOT / f'ref/dosbox/runs/native-vxform-{milestone}/trace'
        snaps = [d / f'snap-entry{k}' for k in range(HITS)]
        missing = [p for p in snaps if not (p / 'ram.bin').exists()]
        if missing:
            raise SystemExit(f'missing entries (tools/native_entries.py vxform FLIGHT.OVL+20D60 '
                             f'1,40,400,3000 --milestones {milestone}): {missing}')
        for p in snaps:
            ram, regs = O.load_entry(p)
            if (regs['cs'], regs['ip']) != ENTRY:
                raise SystemExit(f'{p}: not at {ENTRY[0]:04X}:{ENTRY[1]:04X}')
            out.append((f'{milestone} {p.name}', ram, regs))
    return out


def ems_cases(entries):
    """Recorded entries whose input lies in the EMS frame, with SI moved within it."""
    out = []
    for name, ram, regs in entries:
        if regs['es'] >= 0xD001:
            n = ram[regs['ds'] * 16 + 0x2AFB] | ram[regs['ds'] * 16 + 0x2AFC] << 8
            for si in (regs['si'] + 6, regs['si'] ^ 0x10):
                if si + 6 * n <= 0x10000:
                    out.append((f'{name} SI {si:04x}', ram, dict(regs, si=si)))
            break
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries, quick=False) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='vertex-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs in entries + ems_cases(entries):
            count += case(binary, ram, regs, True, name)
        m17 = [e for e in entries if e[0].startswith('m17')][0]
        base = Synthetic(m17[1], m17[2])
        handled, declined = synthetic_cases(base)
        for kind, cases in ((True, handled), (False, declined)):
            for label, kw in cases:
                ram, regs = base.build(**kw)
                count += case(binary, ram, regs, kind, label)
    return count


def main() -> int:
    code_set()
    entries = recorded()
    for name, ram, regs in entries:
        ds = regs['ds'] * 16
        print('vertex transform:', name, f"ES {regs['es']:04X} SI {regs['si']:04X} DS {regs['ds']:04X} "
              f"DI {regs['di']:04X} vertices {ram[ds + 0x2AFB] | ram[ds + 0x2AFC] << 8}", flush=True)
    text = SOURCE.read_text()
    print('vertex transform:', check(text, entries), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            planted = text
            for o, n in (old if new is None else ((old, new),)):
                assert text.count(o) == 1, f'plant {name}: its text is not in the source once'
                planted = planted.replace(o, n)
            try:
                check(planted, entries)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
