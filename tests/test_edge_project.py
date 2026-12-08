#!/usr/bin/env python3
"""FLIGHT's edge projection (annotations/hle.csv service edge_project, FLIGHT.OVL+21E61,
src/runtime/compute_edges.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to the
first of its endpoints it reaches (+21EB5, +21ED5, +21EF8 and the exits +21F0F,
+21FC9: resumes 1 to 5), and the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM (the stack below SP included), every
register, the status flags, the code and VRAM write-address sets and the video marks'
coverage, and the native's resume the endpoint the original reached. A declined case
must leave every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py edgeproj FLIGHT.OVL+21E19
1,40,400,3000 --milestones m12-training-flight,m17-combat-film: the caller's CALL,
which the test executes, SP - 2 and the return word; missing ones fail), and
synthetic polygons built on the first m17 entry (its list in the EMS frame): every
class, cached and new vertices, both signs, z 0, 1 and small (the divide's 32-bit
quotient, the clamp), rounding at half, the counters reaching 0 (the XOR AX,AX
endpoints), the exits (z negative, z or |x| or |y| too large, a record the stores
before its y read meet), and each decline (TF, DS above 9000h or below CS + 1000h,
the list below D001h or past FFFFh, the records' room past FFFFh or meeting the
vertex table, [2ADB], [2AE9] or [2AF3], the calls' words meeting the vertex table).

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

SOURCE = ROOT / 'src/runtime/compute_edges.s'
SERVICE = 'edge_project'
OFF = 0x1B830
CS = LOADSEG + 0x200E
CALL = (CS, 0x21E19 - OFF)
ENTRY_IP = 0x21E61 - OFF
RETURN_IP = 0x21E1C - OFF
ENDPOINTS = (0x21EB5, 0x21ED5, 0x21EF8, 0x21F0F, 0x21FC9)     # resumes 1..5
HITS = 4
MILESTONES = ('m12-training-flight', 'm17-combat-film')
VTAB, CACHE, CLASS, ALLOC = 0x26C2, 0x28C6, 0x354C, 0x2AF3

# plants: (name, the source text, its replacement); each must be caught
PLANTS = (
    ('the swap without its word', '\tmove.w\td6,(-$100,a0)\n', '\n'),
    ('the class bits in the wrong order', '\tbcs\tep_21eb9\n\tlsr.b\t#1,d0\n\tbcs\tep_21edc\n',
     '\tbcs\tep_21edc\n\tlsr.b\t#1,d0\n\tbcs\tep_21eb9\n'),
    ('the 80h class computed', '\tcmp.b\t#$80,d0\n\tbeq\tep_21ea8\n', '\n'),
    ('the record pointer not advanced', '\tmovea.l\td7,a5\t\t\t; DI = [2AF3]\n\taddq.w\t#8,($7ffe-$2af3,a3)\n',
     '\tmovea.l\td7,a5\n'),
    ('the projection not cached', '\tmove.w\ta5,(0,a3,d6.w)\t\t; [28C6 + vertex * 2]: its projection\n', '\n'),
    ('the divide not rounded', '\tcmp.w\td1,d7\n\tbls.s\t.dr\\@\n', '\tbra.s\t.dr\\@\n'),
    ('rounding at half up', '\tcmp.w\td1,d7\n\tbls.s\t.dr\\@\n', '\tcmp.w\td1,d7\n\tbcs.s\t.dr\\@\n'),
    ('BX 0 divided', '\tcmp.w\t#1,d3\n\tbls.s\t.dr\\@\n', '\n'),
    ('no clamp', '\tbpl.s\t.sc\\@\n\tswap\td6\n\tmove.w\t#$7fff,d6\t\t; DX 7FFFh, AX kept\n',
     '\tbra.s\t.sc\\@\n\tswap\td6\n\tmove.w\t#$7fff,d6\n'),
    ('x not recentred', '\tmove.w\t($7ffe-$4f21,a3),d7\n', '\tmoveq\t#0,d7\n'),
    ('y\'s scale not rounded', '\tadd.l\t#$8000,d7\n', '\n'),
    ('the sign bytes not written', '\tst\t($7fff-\\1,a3)\n', '\n'),
    ('the sign applied before y\'s scale', '.sc\\@:\n\tendm\n',
     '.sc\\@:\n\ttst.b\t($7fff-\\1,a3)\n\tbpl.s\t.ss\\@\n\tneg.l\td6\n.ss\\@:\n\tendm\n'),
    ('the y offset\'s high word dropped', '\tadd.l\t($7ffc-$2f04,a3),d6\n', '\tadd.w\t($7ffe-$2f04,a3),d6\n'),
    ('the return word of the y divide', '\tmove.w\t#RET_DY,(-1,a2,d7.w)\t; CALL 2867B\n', '\n'),
    ('the z span unsigned', '\tsub.l\t(-6,a1),d2\t\t; SUB AX; SBB DX: - [BP+4]\n\tbge.s\t.z\n',
     '\tsub.l\t(-6,a1),d2\n\tbcc.s\t.z\n'),
    ('the x span from y', '\tsub.l\t(-2,a1),d2\t\t; - [BP]\n', '\tsub.l\t(-6,a1),d2\n'),
    ('CX not the z span\'s high word', '\tmove.w\td2,d1\t\t\t; CX = DX\n', '\n'),
    ('the screen bound signed', '\tcmp.w\t($7ffe-$4f1d,a3),d5\n\tbcs.s\tep_2218e\n',
     '\tcmp.w\t($7ffe-$4f1d,a3),d5\n\tblt.s\tep_2218e\n'),
    ('class bit 2 for bit 8', '\tori.b\t#8,(a0)\n', '\tori.b\t#2,(a0)\n'),
    ('AF at the zero endpoint', '\tmove.b\t#$10,G_AF(a6)\t\t; INC to 0: AF; CF 0 (the SHL or the OR)\n',
     '\tclr.b\tG_AF(a6)\n'),
    ('SI not advanced', '\tsubq.l\t#2,a4\t\t\t; ADD SI,2\n', '\n'),
    ('z 10000h projected', '\ttst.w\t(-10,a0)\t\t; z\'s high word\n\tbne\t\\1\n', '\n'),
    ('|x| 1000000h projected', '; x: -FFFFFFh to FFFFFFh\n\tadd.l\t#$ffffff,d6\n\tcmp.l\t#$1ffffff,d6\n',
     '; x\n\tadd.l\t#$1000000,d6\n\tcmp.l\t#$2000001,d6\n'),
    ('a record meeting the room projected', '\tcmp.l\tep_rhi,d7\n\tblt\t\\1\n', '\n'),
    ('ES\'s base not restored', '\tmovea.l\tep_a1,a1\t\t; ES\'s base\n', '\n'),
    ('the list below D001h not declined', '\tcmpi.w\t#$d001,($7ffe-$2b0f,a3)\t; the list\'s segment\n\tbcs\tep_no\n', '\n'),
    ('the room meeting the table not declined', '\tcmp.l\tep_alo,d5\n\tbhi\tep_decline\n', '\n'),
    ('the list wrap not declined', '\tadd.l\td2,d3\n\tcmp.l\t#$10000,d3\n\tbhi\tep_decline\n', '\n'),
    ('the EMS guard skipped', '\tjsr\trt_ems_es\t\t; a1: the base for the list\'s bytes\n', '\n'),
)


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref'))]
    body = [line for line in body if not line.strip().startswith('section')]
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


STOPS = tuple((CS, e - OFF) for e in ENDPOINTS)


def signed32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def leaves(ram, regs, entry_ram, entry_regs) -> bool:
    """The native's exit rule at +21F0F or +21FC9 (src/runtime/compute_edges.s
    ep_check), on the original's state there: the vertex's record (BP the vertex * 2)
    wrapping, its y and z meeting 28C6h..2F08h, the records' room or the calls' words,
    z at 10000h or above or negative, |x| or |y| at 1000000h or above."""
    ds16 = regs['ds'] * 16
    r = (word(ram, ds16 + VTAB + regs['bp']) + word(ram, ds16 + 0x2ADB)) & 0xffff
    if r > 0xFFF0:
        return True
    lo, hi = ds16 + r + 4, ds16 + r + 12
    eds = entry_regs['ds'] * 16
    n = entry_ram[eds + 0x2AE9] or 256
    room = eds + word(entry_ram, eds + ALLOC)
    calls = entry_regs['ss'] * 16 + entry_regs['sp']
    for a, b in ((ds16 + 0x28C6, ds16 + 0x2F09), (room, room + 16 * n), (calls - 4, calls)):
        if lo < b and a < hi:
            return True
    dword = lambda a: ram[a] | ram[a + 1] << 8 | ram[a + 2] << 16 | ram[a + 3] << 24
    if word(ram, ds16 + r + 10):
        return True
    return any(abs(signed32(dword(ds16 + r + k))) >= 1 << 24 for k in (0, 4))


def expected_run(ram, regs):
    """The original to the endpoint the native's rule stops at: an exit endpoint
    reached where the rule continues is run through."""
    skip = {}
    while True:
        e = O.run(ram, regs, STOPS[0], limit=60_000_000, returns=STOPS[1:], skip=skip)
        at = tuple(e['at'])
        if at in STOPS[3:] and not leaves(e['ram'], e['registers'], ram, regs):
            skip[at] = skip.get(at, 0) + 1
            continue
        return e


def case(binary: bytes, ram, regs: dict, handled: bool, label: str, want=None) -> int:
    expected = expected_run(ram, regs) if handled else None
    if handled:
        at = expected.get('at', STOPS[0])
        resume = STOPS.index(tuple(at)) + 1
        if want is not None:
            assert resume == want, (label, 'the original reached resume', resume, 'not', want)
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
        assert d7 == resume, (where, 'resume', d7, 'the original', resume)
        # ES's base as the list's guard returned it: plain, or (mode 'store') on the store
        bases = {a: D.TOP - got[s] * 16 - 0x7fff for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
        es = info['segbase']['a1']
        assert es in (bases['a1'], bases['a1'] + O.STORE_DELTA), (where, 'ES base', hex(es))
        assert {a: info['segbase'][a] for a in ('a2', 'a3')} == {a: bases[a] for a in ('a2', 'a3')}, \
            (where, 'segment bases')
        got.update(cs=CS, ip=STOPS[resume - 1][1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (where, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                            for k, v in expected['registers'].items()
                                            if actual['registers'].get(k) != v},
                            hex(expected['flags']), hex(word),
                            first_difference(expected['ram'], after))
        count += 1
    return count


def put(ram, linear, value, size=2):
    for k in range(size):
        ram[linear + k] = value >> 8 * k & 0xff


def word(ram, linear):
    return ram[linear] | ram[linear + 1] << 8


def entered(ram: bytes, regs: dict):
    """The caller's CALL 21E61 executed: SP - 2, the return word, IP the routine."""
    ram, r = bytearray(ram), dict(regs)
    r['sp'] = (r['sp'] - 2) & 0xffff
    put(ram, r['ss'] * 16 + r['sp'], RETURN_IP)
    r['ip'] = ENTRY_IP
    return bytes(ram), r


class Polygon:
    """A polygon on a recorded entry: the list at its ES:SI (in the EMS frame), the
    vertex records at DS:[2ADB] + 12 v, the classes, caches and counters."""
    REC = 0x39DC

    def __init__(self, ram: bytes, regs: dict):
        self.ram, self.regs = ram, regs

    def build(self, verts, classes, records, cached=(), counters=(0, 0, 0, 0), alloc=0xF000,
              regs=None, raw=None, n=None, list_seg=None, list_off=None):
        ram, r = bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        ds = r['ds'] * 16
        es = word(ram, ds + 0x2B0F) if list_seg is None else list_seg
        si = word(ram, ds + 0x2B0D) if list_off is None else list_off
        put(ram, ds + 0x2B0F, es)
        put(ram, ds + 0x2B0D, si)
        edges = len(verts) - 1
        put(ram, ds + 0x2AE9, edges if n is None else n)
        if es >= 0xD001 and es * 16 + si + 2 * len(verts) <= 0xF0000:
            for k, v in enumerate(verts):
                ram[es * 16 + si + 2 * k] = v
                ram[es * 16 + si + 2 * k + 1] = k if k < edges else 0
        put(ram, ds + 0x2ADB, self.REC)
        for v, (x, y, z) in records.items():
            put(ram, ds + VTAB + 2 * v, 12 * v)
            rec = ds + self.REC + 12 * v
            put(ram, rec, x & 0xffffffff, 4)
            put(ram, rec + 4, y & 0xffffffff, 4)
            put(ram, rec + 8, z & 0xffffffff, 4)
        for v in range(256):
            put(ram, ds + CACHE + 2 * v, 0)
        for k, (v, ptr, px, py) in enumerate(cached):
            put(ram, ds + CACHE + 2 * v, ptr)
            put(ram, ds + ptr, px & 0xffffffff, 4)
            put(ram, ds + ptr + 4, py & 0xffffffff, 4)
        for e, c in enumerate(classes):
            ram[ds + CLASS + e] = c
        for k, c in enumerate(counters):
            ram[ds + 0x2F0E + k] = c
        put(ram, ds + ALLOC, alloc)
        for linear, (v, size) in (raw or {}).items():
            put(ram, linear, v, size)
        return entered(bytes(ram), r)


def polygon_cases(base: Polygon):
    rng = random.Random(2023)
    ds = base.regs['ds'] * 16

    def rec(span=1 << 20, zlo=1, zhi=0xFFFF):
        return (rng.randrange(-span, span), rng.randrange(-span, span), rng.randrange(zlo, zhi + 1))

    def square(classes=(0, 0, 0, 0), **kw):
        verts = [1, 2, 3, 4, 1]
        records = {v: rec() for v in (1, 2, 3, 4)}
        return dict(verts=verts, classes=classes, records=records, **kw)

    handled = [
        ('a square, all new', square(), 1),
        ('a square, two cached', square(cached=((2, 0xE000, 0x1234, -0x99), (4, 0xE010, -5, 7))), 1),
        ('every class', dict(verts=[1, 2, 3, 4, 5, 6, 7, 1], classes=(0x80, 1, 2, 4, 8, 0, 0x03),
                             records={v: rec() for v in range(1, 8)}), None),
        ('a triangle with negative spans', dict(verts=[5, 6, 7, 5], classes=(0, 0, 0),
                                                records={5: (-900000, -800000, 300), 6: (900000, 800000, 300),
                                                         7: (0, 0, 40000)}), 1),
        ('z 0 and 1', dict(verts=[1, 2, 3, 1], classes=(0, 0, 0),
                           records={1: (12345, -54321, 0), 2: (-99, 98, 1), 3: (0, 0, 5)}), 1),
        ('the 32-bit quotient and the clamp', dict(verts=[1, 2, 3, 1], classes=(0, 0, 0),
                                                   records={1: (0xFFFFFF, -0xFFFFFF, 2), 2: (0x400000, 0x10000, 3),
                                                            3: (-0x7FFFFF, 0x7FFFFF, 0xFF)}), 1),
        ('the clamp: z 0 and 1, |x| and |y| 800000h and above', dict(verts=[1, 2, 3, 1], classes=(0, 0, 0),
                                                                     records={1: (0x900000, -0xFFFFFF, 1), 2: (-0x800000, 0xABCDEF, 0),
                                                                              3: (0x7FFFFF, 0x800001, 1)}), 1),
        ('rounding at half', dict(verts=[1, 2, 3, 1], classes=(0, 0, 0),
                                  records={1: (3, 5, 0x200), 2: (1, -1, 0x200), 3: (2, 6, 0x300)}), 1),
        ('the screen bounds', square(raw={ds + 0x4F1D: (0, 2), ds + 0x4F29: (0xFFFF, 2)}), 1),
        ('x at 8000h and above against a bound below it', dict(
            verts=[1, 2, 3, 4, 1], classes=(0, 0, 0, 0),
            records={1: (100, 50, 1000), 2: (-100, 50, 1000), 3: (-100, -50, 1000), 4: (100, -50, 1000)},
            raw={ds + 0x4F21: (0x9000, 2), ds + 0x4F1D: (0x100, 2)}), 1),
        ('the centre and the y offset with a high word', square(raw={ds + 0x2F04: (0x0001FFF0, 4), ds + 0x4F21: (0xFFF0, 2),
                                                                     ds + 0x4F2D: (0x8001, 2)}), 1),
        ('the counter at 2F0Fh reaching 0', square(counters=(0, 0xFF, 0, 0)), None),
        ('the counter at 2F11h reaching 0', dict(verts=[1, 2, 3, 1], classes=(2, 2, 2),
                                                  records={v: rec() for v in (1, 2, 3)}, counters=(0, 0, 0, 0xFE)), 2),
        ('a long polygon', dict(verts=[*range(1, 21), 1], classes=tuple(rng.choice((0, 0, 0, 0x80, 1, 2, 4, 8)) for _ in range(20)),
                                records={v: rec() for v in range(1, 21)}), None),
        ('the first vertex: z negative (the clipper)', dict(verts=[1, 2, 1], classes=(0, 0),
                                                           records={1: (5, 5, -40), 2: rec()}), 4),
        ('the second vertex: z 10000h', dict(verts=[1, 2, 1], classes=(0, 0),
                                             records={1: rec(), 2: (5, 5, 0x10000)}), 5),
        ('the first vertex: |x| 1000000h', dict(verts=[1, 2, 1], classes=(0, 0),
                                                records={1: (-0x1000000, 5, 9), 2: rec()}), 4),
        ('the second vertex: |y| 1000000h', dict(verts=[1, 2, 1], classes=(0, 0),
                                                 records={1: rec(), 2: (5, 0x1000000, 9)}), 5),
        ('a record in the records\' room', dict(verts=[1, 2, 1], classes=(0, 0),
                                                records={1: rec(), 2: rec()}, alloc=Polygon.REC + 24 - 8), 4),
        ('the second record in the records\' room', dict(verts=[1, 2, 1], classes=(0, 0),
                                                         records={1: rec(), 2: rec()}, alloc=Polygon.REC + 28), 5),
    ]
    tf = base.regs['flags'] | 1 << 8
    sq = square()
    declined = [
        ('TF set', dict(sq, regs=dict(flags=tf))),
        ('DS above 9000h', dict(sq, regs=dict(ds=0x9001))),
        ('DS below CS + 1000h', dict(sq, regs=dict(ds=CS + 0xFFF))),
        ('the list below D001h', dict(sq, list_seg=0x9000)),
        ('the list past FFFFh', dict(sq, list_off=0xFFF8)),
        ('the records\' room past FFFFh', dict(sq, alloc=0x10000 - 63)),
        ('the room meeting the vertex table', dict(sq, alloc=0x28C6 - 60)),
        ('the room meeting [2ADB]', dict(sq, alloc=0x2ADB - 4)),
        ('the room meeting [2AE9]', dict(sq, alloc=0x2AE9 - 40)),
        ('the room meeting [2AF3]', dict(sq, alloc=0x2AF3 - 2)),
        ('the calls\' words meeting the vertex table', dict(sq, regs=dict(ss=base.regs['ds'], sp=0x26C8))),
    ]
    return handled, declined


def recorded():
    out = []
    for milestone in MILESTONES:
        d = ROOT / f'ref/dosbox/runs/native-edgeproj-{milestone}/trace'
        snaps = [d / f'snap-entry{k}' for k in range(HITS)]
        missing = [p for p in snaps if not (p / 'ram.bin').exists()]
        if missing:
            raise SystemExit(f'missing entries (tools/native_entries.py edgeproj FLIGHT.OVL+21E19 '
                             f'1,40,400,3000 --milestones {milestone}): {missing}')
        for p in snaps:
            ram, regs = O.load_entry(p)
            if (regs['cs'], regs['ip']) != CALL:
                raise SystemExit(f'{p}: not at {CALL[0]:04X}:{CALL[1]:04X}')
            ram2, regs2 = entered(ram, regs)
            out.append((f'{milestone} {p.name}', ram2, regs2, ram))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def with_holes(original, data):
    """The snapshot's bytes with its capture metadata (the EMS frame's mapping)."""
    return O.CapturedRAM(bytes(data), original.captured_bytes, original.holes)


def check(text: str, entries) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='edges-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs, original in entries:
            count += case(binary, with_holes(original, ram), regs, True, name)
        m17 = [e for e in entries if e[0].startswith('m17')][0]
        original = m17[3]
        call_regs = dict(m17[2], sp=(m17[2]['sp'] + 2) & 0xffff, ip=CALL[1])
        base = Polygon(original, call_regs)
        handled, declined = polygon_cases(base)
        for label, kw, want in handled:
            ram, regs = base.build(**kw)
            count += case(binary, with_holes(original, ram), regs, True, label, want)
        for label, kw in declined:
            ram, regs = base.build(**kw)
            count += case(binary, with_holes(original, ram), regs, False, label)
    return count


def main() -> int:
    code_set()
    entries = recorded()
    for name, ram, regs, _ in entries:
        ds = regs['ds'] * 16
        print('edge projection:', name, f"ES {word(ram, ds + 0x2B0F):04X} SI {word(ram, ds + 0x2B0D):04X} "
              f"edges {ram[ds + 0x2AE9]} room {word(ram, ds + ALLOC):04X} SP {regs['sp']:04X}", flush=True)
    text = SOURCE.read_text()
    print('edge projection:', check(text, entries), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its text is not in the source once'
            try:
                check(text.replace(old, new), entries)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
