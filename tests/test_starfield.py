#!/usr/bin/env python3
"""FLIGHT's starfield (annotations/hle.csv service starfield, FLIGHT.OVL+1B0CF,
src/runtime/compute_stars.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to its
continuation (+1B79E), and the native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the status flags, the code and
VRAM write-address sets and the video marks' coverage. A declined case must leave
every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py starfield FLIGHT.OVL+1B0CF 1,5,20
--milestones m12-training-flight,m17-combat-film; missing ones fail), and synthetic
scenes built on the first m17 entry (its RAM holds the original code): random star
tables, grids and views at each step (2, 4, 8, 16), stars behind the view, at the
projection's bounds (|x| or |y| one below z's high byte and at it), at each screen
edge, over pixels at and below [4F14], brightness sums past 7 and wrapping, offsets
sharing a probe start, a star at offset 0, last frame's list with pixels erased and
kept and [D5EE] emptying it, the new list just below the cells and just below FFFFh,
and each decline (TF, DF, DS above 9000h or below CS + 1000h, the steps 0, 3 and 32,
ES other than A000h, the new list past FFFFh or meeting the cells, last frame's list
meeting them where [D5EE] empties it). The original's results are computed once and
kept for the plants.

--sabotage: plants in the native's source, each caught (--plant TEXT: only those whose
name holds it; --from TEXT: from the first such on).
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

SOURCE = ROOT / 'src/runtime/compute_stars.s'
SERVICE = 'starfield'
OFF = 0x1A240
CS = LOADSEG + 0x1EAF
ENTRY = (CS, 0x1B0CF - OFF)
RESUME = (CS, 0x1B79E - OFF)
HANDLED = 1                         # d7: the row's continuation
HITS = 3
MILESTONES = ('m12-training-flight', 'm17-combat-film')
CELLS = (0xA80D, 0xC023)            # the CS stores lower.code_store hooks
# at step 16 the new list's longest is three stars and its end: 6 bytes past its start

# plants: (name, the source text, its replacement); each must be caught
PLANTS = (
    ('the table not cleared', '\tclr.l\t(a0)+\n', '\taddq.l\t#4,a0\n'),
    ('the lists not swapped', '\tmove.w\td0,($7ffe-$2313,a3)\n', '\n'),
    ('[D5EE] ignored', '\tbeq.s\t.view\n', '\tbra.s\t.view\n'),
    ('a view term shifted logically', '\tasr.l\t#2,d2\n', '\tlsr.l\t#2,d2\n'),
    ('the view\'s low word', '\tdbf\td1,.term\n\tswap\td7\n', '\tdbf\td1,.term\n'),
    ('[262B] not written', '\tmove.w\td7,($7ffe-$262b,a3)\n', '\n'),
    ('DI reset per row', 'sf_outer:\n\tmoveq\t#$10,d0\n', 'sf_outer:\n\tmoveq\t#0,d6\n\tmoveq\t#$10,d0\n'),
    ('the inner index from the outer counter', '\tmoveq\t#$10,d3\n\tsub.w\t($7ffe-$2623,a3),d3\n',
     '\tmoveq\t#$10,d3\n\tsub.w\t($7ffe-$2621,a3),d3\n'),
    ('the star\'s byte signed', '\tmoveq\t#0,d3\n\tmove.b\t($7fff-$d1b8,a3,d7.w),d3',
     '\tmove.b\t($7fff-$d1b8,a3,d7.w),d3\n\text.w\td3'),
    ('z not negated behind', '\tbpl.s\t.front\n\tneg.w\td1\n', '\tbpl.s\t.front\n\tnop\n'),
    ('x not restored behind', '\tbsr\tsf_project\n\tneg.w\td1\n\tneg.w\td5\n\tneg.w\td4\n',
     '\tbsr\tsf_project\n\tneg.w\td1\n\tneg.w\td5\n'),
    ('the bound inclusive', '.x:\tcmp.w\td7,d3\t\t\t; CMP BH,CH; JAE\n\tbcc.s\t.no\n',
     '.x:\tcmp.w\td7,d3\n\tbhi.s\t.no\n'),
    ('CH not masked', '\tclr.b\td7\t\t\t; CH:00', '\tnop'),
    ('y\'s sign dropped', '\tbsr.s\tsf_div\n\tneg.w\td0\n\tbra.s\t.xq\n', '\tbsr.s\tsf_div\n\tbra.s\t.xq\n'),
    ('x\'s sign dropped', '\tmove.l\ta2,d7\n\tbeq.s\t.ok\n', '\tbra.s\t.ok\n'),
    ('the dividend\'s upper word kept', '\tand.l\t#$ffff,d0\n\tlsl.l\t#8,d0\n', '\tlsl.l\t#8,d0\n'),
    ('the remainder not in DX', '\tmove.l\td0,d2\n\tswap\td2\t\t\t; DX\n', '\n'),
    ('[2F04] not added', '\tadd.w\t($7ffe-$2f04,a3),d3\n', '\n'),
    ('the row bound inclusive', '\tcmp.w\t($7ffe-$4f29,a3),d3\n\tbcc\tsf_next\n',
     '\tcmp.w\t($7ffe-$4f29,a3),d3\n\tbhi\tsf_next\n'),
    ('the column bound signed', '\tcmp.w\t($7ffe-$4f1d,a3),d0\n\tbcc\tsf_next\n',
     '\tcmp.w\t($7ffe-$4f1d,a3),d0\n\tbge\tsf_next\n'),
    ('[4F1B] not added', '\tadd.w\t($7ffe-$4f1b,a3),d3\n', '\n'),
    ('a pixel at [4F14] skipped', '\tcmp.b\t(0,a1,d7.w),d0\t\t; CMP ES:[BX],AL; JB\n\tbhi.s\tsf_next\n',
     '\tcmp.b\t(0,a1,d7.w),d0\n\tbcc.s\tsf_next\n'),
    ('the brightness not clamped', '\tcmp.b\t#7,d0\n\tbls.s\t.c\n', '\tbra.s\t.c\n'),
    ('the brightness clamped signed', '\tcmp.b\t#7,d0\n\tbls.s\t.c\n', '\tcmp.b\t#7,d0\n\tble.s\t.c\n'),
    ('the hash start not doubled', '\tbsr\tsf_mark\n\tadd.w\td3,d3\t\t\t; SHL BX,1\n',
     '\tbsr\tsf_mark\n'),
    ('the hash masked to 1FFh', '\tand.w\t#$3ff,d3\n', '\tand.w\t#$1ff,d3\n'),
    ('a taken slot overwritten', '\ttst.w\t($7ffe-$35ec,a3,d7.w)\n\tbne.s\t.probe\n', '\n'),
    ('the list pointer not advanced', '\taddq.w\t#2,($7ffe-$230f,a3)\n', '\n'),
    ('the list not terminated', '\tmove.w\t($7ffe-$230f,a3),d3\t; BX\n\tmove.w\t#$7fff,d7\n'
     '\tsub.w\td3,d7\n\tmove.w\t#$ffff,(-1,a0,d7.w)\t; MOV WORD CS:[BX],FFFFh\n',
     '\tmove.w\t($7ffe-$230f,a3),d3\n'),
    ('a kept pixel erased', '\tbeq.s\tsf_erase\t\t; drawn again this frame\n', '\tbeq.s\t.clear\n'),
    ('a pixel at [4F14] erased', '\tcmp.b\t(0,a1,d7.w),d0\t\t; CMP ES:[DI],AL; JBE\n\tbcc.s\tsf_erase\n',
     '\tcmp.b\t(0,a1,d7.w),d0\n\tbhi.s\tsf_erase\n'),
    ('the pass 2 outer tables', '\tlea\t($7ffe-$2501,a3),a4\n\tlea\t($7ffe-$25c1,a3),a5\n',
     '\tlea\t($7ffe-$2501,a3),a4\n\tlea\t($7ffe-$2561,a3),a5\n'),
    ('the view reset after the last pass', '\tlea\t($7ffe-$25c1,a3),a5\n\tbsr\tsf_pass\n\n',
     '\tlea\t($7ffe-$25c1,a3),a5\n\tbsr\tsf_pass\n\tbsr\tsf_reset\n\n'),
    ('DI not FFFFh', '\tmovea.w\td6,a5\t\t\t; DI\n', '\tsuba.l\ta5,a5\n'),
    ('PF not set', '\tclr.b\tG_PF(a6)\t\t; the result byte 0: PF', '\tmove.b\t#1,G_PF(a6)'),
    ('the step 3 taken', '\tand.w\td7,d0\n\tbne\tsf_decline\n', '\n'),
    ('the step 0 taken', '\tmove.w\t($7ffe-$22f0,a3),d7\t; the step\n\tbeq\tsf_decline\n',
     '\tmove.w\t($7ffe-$22f0,a3),d7\n'),
    ('ES other than A000h taken', '\tcmpi.w\t#$a000,($7ffe-$22f2,a3)\t; ES: the screen\n\tbne\tsf_decline\n', '\n'),
    ('a drawn byte not marked', '\tmove.w\td3,d2\t\t\t; DX\n\tbsr\tsf_mark\n', '\tmove.w\td3,d2\n'),
    ('an erased byte not marked', '\tmove.b\td0,(0,a1,d7.w)\t\t; ES:[DI] = AL\n\tbsr\tsf_mark\n',
     '\tmove.b\td0,(0,a1,d7.w)\n'),
    ('DF not declined', '\ttst.b\tG_DF(a6)\n\tbne\tsf_no\n', '\n'),
    ('DS below CS + 1000h taken', '\tcmp.l\t#$1000,d7\n\tblt\tsf_no\n', '\n'),
    ('the new list\'s wrap taken', '\tcmp.l\t#$fffe,d2\n\tbhi\tsf_decline\n', '\n'),
    ('the new list over the cells taken', '\tcmp.w\t#CELLS_HI,d3\n\tbls\tsf_decline\n.new:',
     '\tcmp.w\t#CELLS_HI,d3\n.new:'),
    ('last frame\'s list over the cells taken', '\tcmp.w\t#CELLS_HI,d3\n\tbls\tsf_decline\n.old:',
     '\tcmp.w\t#CELLS_HI,d3\n.old:'),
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
    if handled and label not in EXPECTED:
        EXPECTED[label] = O.run(ram, regs, RESUME, limit=60_000_000)
    expected = EXPECTED.get(label)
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


def word(ram, linear):
    return ram[linear] | ram[linear + 1] << 8


def put(ram, linear, value):
    ram[linear] = value & 0xff
    ram[linear + 1] = value >> 8 & 0xff


class Scene:
    """A starfield on a recorded entry: the tables at DS, the lists in CS, the buffer
    at [22F2]."""

    def __init__(self, ram: bytes, regs: dict):
        self.ram, self.regs = ram, regs

    def build(self, seed, step=None, words=None, regs=None, old=None, d5ee=None, buf=None,
              lists=None, z=(0x0800, 0x7fff), xy=0x7fff, screen=None, tables=True, stars=None):
        """words: {DS offset: word}, applied last; old: last frame's list (offsets, then
        FFFFh), or None to keep the entry's; screen: (low, high) for the buffer's
        bytes; stars: (x, y, z) per star, the grids and the view 0, star k's byte
        k modulo their number."""
        ram, r = bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        rng = random.Random(seed)
        ds, cs = r['ds'] * 16, r['cs'] * 16
        if step is not None:
            put(ram, ds + 0x22F0, step)
        if buf is not None:
            put(ram, ds + 0x22F2, buf)
        if lists is not None:
            put(ram, ds + 0x2311, lists[0])
            put(ram, ds + 0x2313, lists[1])
        if d5ee is not None:
            put(ram, ds + 0xD5EE, d5ee)
        if tables:
            for k in range(0x200):                  # the stars: index, brightness
                ram[ds + 0xD1B8 + 2 * k] = rng.randrange(256)
                ram[ds + 0xD1B9 + 2 * k] = rng.choice((0, 1, 3, 5, 7, 8, 0x7f, 0xfe, 0xff))
            for t in (0x2315, 0x2395):              # x, y offsets per index
                for k in range(0x80):
                    put(ram, ds + t + 2 * k, rng.randrange(-xy, xy + 1) & 0xffff)
            for k in range(0x80):
                put(ram, ds + 0x2415 + 2 * k, rng.choice((1, 1, 1, -1)) * rng.randrange(*z) & 0xffff)
            for t in range(0x2501, 0x2621, 2):      # the grids
                put(ram, ds + t, rng.randrange(-0x400, 0x400) & 0xffff)
            for t in range(0x2EF2, 0x2F04, 2):      # the view
                put(ram, ds + t, rng.randrange(1 << 16))
            put(ram, ds + 0x2F04, rng.randrange(-8, 9) & 0xffff)
        if stars is not None:
            for t in range(0x2501, 0x2621, 2):
                put(ram, ds + t, 0)
            for t in range(0x2EF2, 0x2F04, 2):
                put(ram, ds + t, 0)
            for k in range(0x100):
                ram[ds + 0xD1B8 + 2 * k] = k % len(stars)
                ram[ds + 0xD1B9 + 2 * k] = 3
            for k, (x, y, zz) in enumerate(stars):
                put(ram, ds + 0x2315 + 2 * k, x & 0xffff)
                put(ram, ds + 0x2395 + 2 * k, y & 0xffff)
                put(ram, ds + 0x2415 + 2 * k, zz & 0xffff)
        if screen is not None:
            es = word(ram, ds + 0x22F2) * 16
            for k in range(0x10000):
                ram[es + k] = rng.randrange(*screen)
        if old is not None:
            o = word(ram, ds + 0x2311)
            for k, v in enumerate(list(old) + [0xFFFF]):
                put(ram, cs + ((o + 2 * k) & 0xffff), v)
        for o, v in (words or {}).items():
            put(ram, ds + o, v)
        return bytes(ram), r


def scene_cases(base: Scene):
    ram, regs = base.ram, base.regs
    ds = regs['ds'] * 16
    th = ram[ds + 0x4F14]
    rows = word(ram, ds + 0x4F29)
    rng = random.Random(1993)
    shown = (max(th - 4, 0), min(th + 12, 256))
    old = [rng.randrange(0x10000) for _ in range(60)]
    handled = []
    few = (max(th - 12, 0), min(th + 4, 256))     # step 1: well under 512 stars drawn
    for seed in range(2):
        handled.append((f'step 1 seed {seed}', dict(seed=seed, step=1, screen=few, old=old)))
    for step in (2, 4, 8, 16):
        for seed in range(3):
            handled.append((f'step {step} seed {seed}', dict(seed=seed, step=step, screen=shown, old=old)))
    handled += [
        ('far stars', dict(seed=10, step=2, z=(0x4000, 0x7fff), screen=shown)),
        ('near stars at the bounds', dict(seed=11, step=2, z=(0x0100, 0x0300), xy=0x0300, screen=shown)),
        ('every star behind', dict(seed=12, step=4, z=(0x8000, 0x8001), screen=shown)),
        ('the pixels all below [4F14]', dict(seed=13, step=2, screen=(0, max(th, 1)))),
        ('the pixels all at [4F14]', dict(seed=14, step=2, screen=(th, th + 1))),
        ('[D5EE] empties last frame\'s', dict(seed=15, step=2, d5ee=1, old=old, screen=shown)),
        ('last frame\'s list empty', dict(seed=16, step=4, old=[], screen=shown)),
        ('last frame\'s list all drawn', dict(seed=17, step=8, old=[0x1234] * 30, screen=shown)),
        ('[E735] wrapping the brightness', dict(seed=18, step=2, screen=shown, words={0xE735: 0xF9})),
        ('the edges', dict(seed=19, step=2, screen=shown, xy=0x4000, z=(0x4000, 0x4100))),
        ('the rows past the table', dict(seed=20, step=2, screen=shown, words={0x4F29: 0x7FFF})),
    ]
    # the projection's bounds: |x| or |y| at z's high byte (not projected) and one
    # below (projected to 255 or 254), in front and behind, drawn where they land
    z = 0x1234
    edge = [(0x1200, 0x10, z), (0x11FF, 0x10, z), (0x10, 0x1200, z), (0x10, 0x11FF, z),
            (0x10FF, 0x10, z), (0x10, 0x1100, z)]
    big = {0x4F21: 0, 0x4F2D: 0, 0x2F04: 0, 0x4F29: 0x200, 0x4F1D: 0x200}
    flip = {0x4F21: 0x100, 0x4F2D: 0x100, 0x2F04: 0, 0x4F29: 0x200, 0x4F1D: 0x200}
    full = (th, th + 1)
    for name, sign, words in (('positive', 1, big), ('negative', -1, flip)):
        stars = [(sign * x, sign * y, zz) for x, y, zz in edge]
        handled.append((f'the bounds, {name}', dict(seed=50, step=4, stars=stars, words=words,
                                                    screen=full, old=[])))
        behind = [(-x, -y, -zz) for x, y, zz in stars]
        handled.append((f'the bounds behind, {name}', dict(seed=51, step=4, stars=behind, words=words,
                                                           screen=full, old=[])))
    # z 100h: a star projects to its own x and y; the screen's bounds exactly, and
    # bounds above 8000h, where a signed compare would differ
    exact = [(9, 0, 0x100), (10, 0, 0x100), (0, 9, 0x100), (0, 10, 0x100), (0, 0, 0x100), (3, 4, 0x100)]
    small = {0x4F21: 0, 0x4F2D: 0, 0x2F04: 0, 0x4F29: 10, 0x4F1D: 10}
    high = {0x4F21: 0, 0x4F2D: 0, 0x2F04: 0, 0x4F29: 0x8001, 0x4F1D: 0x8001}
    handled.append(('the screen\'s bounds', dict(seed=53, step=4, stars=exact, words=small, screen=full, old=[])))
    handled.append(('the screen\'s bounds above 8000h', dict(seed=54, step=4, stars=[(0x7F, 0x7F, 0x100)] + exact,
                                                             words=high, screen=full, old=[])))
    # every star projected and none drawn: DX ends as the last star's remainder
    handled.append(('the last remainder in DX', dict(seed=52, step=4, stars=[(0x11FF, 0x10, z), (0x0123, 0x0456, 0x0789)],
                                                     words={**big, 0x4F1D: 1}, screen=full, old=[])))
    entry_lists = (word(ram, ds + 0x2311), word(ram, ds + 0x2313))
    handled += [
        ('the new list just below the cells', dict(seed=21, step=16, screen=shown,
                                                     lists=(entry_lists[0], CELLS[0] - 7))),
        ('the new list just above the cells', dict(seed=22, step=16, screen=shown,
                                                     lists=(entry_lists[0], CELLS[1] + 1))),
        ('the new list up to FFFFh', dict(seed=23, step=16, screen=shown,
                                          lists=(entry_lists[0], 0xFFFE - 6))),
        ('last frame\'s list over the cells, kept', dict(seed=24, step=16, screen=shown, d5ee=0,
                                                         lists=(CELLS[0], entry_lists[1]), old=None)),
    ]
    # a moved DS meeting no other bound: step 1, ES A000h, the entry's lists
    moved = {0x22F0: 1, 0x22F2: 0xA000, 0x2311: entry_lists[0], 0x2313: entry_lists[1], 0xD5EE: 0}
    tf = regs['flags'] | 1 << 8
    df = regs['flags'] | 1 << 10
    es = word(ram, ds + 0x22F2)
    declined = [
        ('TF set', dict(seed=30, regs=dict(flags=tf))),
        ('DF set', dict(seed=31, regs=dict(flags=df))),
        ('DS above 9000h', dict(seed=32, regs=dict(ds=0x9001), tables=False, words=moved)),
        ('DS below CS + 1000h', dict(seed=33, regs=dict(ds=CS + 0xFFF), tables=False, words=moved)),
        ('the step 0', dict(seed=35, step=0)),
        ('the step 3', dict(seed=36, step=3)),
        ('the step 32', dict(seed=37, step=32)),
        ('ES 9FFFh', dict(seed=38, buf=0x9FFF)),
        ('ES A001h', dict(seed=39, buf=0xA001)),
        ('ES 9000h', dict(seed=40, buf=0x9000)),
        ('ES in RAM', dict(seed=41, buf=0x6000)),
        ('the new list past FFFFh', dict(seed=43, step=16, lists=(entry_lists[0], 0xFFFE - 5))),
        ('the new list meeting the cells', dict(seed=44, step=16, lists=(entry_lists[0], CELLS[0] - 6))),
        ('the new list in the cells', dict(seed=45, step=16, lists=(entry_lists[0], CELLS[1]))),
        ('last frame\'s list in the cells, emptied', dict(seed=46, d5ee=1, lists=(CELLS[1], entry_lists[1]))),
    ]
    assert es == 0xA000
    return handled, declined


def recorded():
    out = []
    for milestone in MILESTONES:
        d = ROOT / f'ref/dosbox/runs/native-starfield-{milestone}/trace'
        snaps = [d / f'snap-entry{k}' for k in range(HITS)]
        missing = [p for p in snaps if not (p / 'ram.bin').exists()]
        if missing:
            raise SystemExit(f'missing entries (tools/native_entries.py starfield FLIGHT.OVL+1B0CF '
                             f'1,5,20 --milestones {milestone}): {missing}')
        for p in snaps:
            ram, regs = O.load_entry(p)
            if (regs['cs'], regs['ip']) != ENTRY:
                raise SystemExit(f'{p}: not at {ENTRY[0]:04X}:{ENTRY[1]:04X}')
            out.append((f'{milestone} {p.name}', ram, regs))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


EXPECTED: dict = {}                  # label: the original's result, kept for the plants


def cases(entries):
    """(label, RAM, registers, handled): the declines first, then the recorded entries,
    then the synthetic scenes."""
    m17 = [e for e in entries if e[0].startswith('m17')][0]
    base = Scene(m17[1], m17[2])
    handled, declined = scene_cases(base)
    out = [(label, *base.build(**kw), False) for label, kw in declined]
    out += [(name, ram, regs, True) for name, ram, regs in entries]
    out += [(label, *base.build(**kw), True) for label, kw in handled]
    return out


def check(text: str, runs) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='stars-') as d:
        binary = native_binary(Path(d), text)
        for label, ram, regs, handled in runs:
            count += case(binary, ram, regs, handled, label)
    return count


def main() -> int:
    code_set()
    entries = recorded()
    for name, ram, regs in entries:
        ds = regs['ds'] * 16
        print('starfield:', name, f"DS {regs['ds']:04X} ES {word(ram, ds + 0x22F2):04X} "
              f"step {word(ram, ds + 0x22F0)} lists {word(ram, ds + 0x2311):04X} "
              f"{word(ram, ds + 0x2313):04X} [D5EE] {word(ram, ds + 0xD5EE):04X}", flush=True)
    text = SOURCE.read_text()
    runs = cases(entries)
    print('starfield:', check(text, runs), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        only = sys.argv[sys.argv.index('--plant') + 1] if '--plant' in sys.argv else None
        start = sys.argv[sys.argv.index('--from') + 1] if '--from' in sys.argv else None
        for name, old, new in PLANTS:
            if only and only not in name:
                continue
            if start:
                if start not in name:
                    continue
                start = None
            assert text.count(old) == 1, f'plant {name}: its text is not in the source once'
            try:
                check(text.replace(old, new), runs)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
