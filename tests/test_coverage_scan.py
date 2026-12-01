#!/usr/bin/env python3
"""FLIGHT's coverage scan (annotations/hle.csv service coverage_scan, FLIGHT.OVL+233B2,
src/runtime/compute_coverage.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to the
RET it reaches (+233B9, +2342A or +235FD: resumes 1 to 3), and the native in the 68k
harness under both EMS harness modes. A case the original takes to +235FD the native
must handle (resume 3): compute_oracle.compare over all RAM (the stack below SP
included), every register, the status flags, the code and VRAM write-address sets and
the video marks' coverage. A case it takes to an early RET, and each decline, must
leave every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py coverscan FLIGHT.OVL+23375
1,30,300,1500 --milestones m12-training-flight,m17-combat-film: the caller's CALL,
which the test executes, SP - 2 and the return word; missing ones fail), and
synthetic scenes built on the first m17 entry: runs at a row's ends and across it,
bytes 10h..1Fh remapped through the rectangle's own words, a row's offsets wrapping
past FFFFh, the clipping on each side, the last slot, list heads empty and set, a
full block, a chained block, the allocator at its cap, and each decline (TF, DF, DS
other than SS, DS above 9000h or below CS + 1000h, the slots full, the rectangle
clipped empty, the rows past 17F4h, either segment above 9000h or below CS + 1000h
or its 64K bytes meeting DS:4F10h..4F16h, DS:CEE0h or the music driver's DOS memory block).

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

SOURCE = ROOT / 'src/runtime/compute_coverage.s'
SERVICE = 'coverage_scan'
OFF = 0x1B830
CS = LOADSEG + 0x200E
CALL = (CS, 0x23375 - OFF)
ENTRY_IP = 0x233B2 - OFF
RETURN_IP = 0x23378 - OFF
RETS = (0x233B9, 0x2342A, 0x235FD)      # resumes 1..3
HITS = 4
MILESTONES = ('m12-training-flight', 'm17-combat-film')
ROWS = 0xAA40                           # CS: the rows' offsets
HEADS = 0xD016                          # DS: the rows' list heads

# plants: (name, the source text, its replacement); each must be caught
PLANTS = (
    ('each row\'s start re-read from the table', '\tadd.w\t($7ffe-$4f1d,a3),d7\t; DI\n',
     '\tmove.w\td5,d7\n\taddq.w\t#2,d7\n\tadd.w\t#$aa40,d7\n\teor.w\t#$7fff,d7\n\tmove.w\t(-1,a4,d7.w),d7\n'),
    ('the slot not advanced', '\taddq.w\t#1,($7ffe-$2d6a,a3)\n', '\n'),
    ('x0 not widened', '\tsubq.w\t#2,d0\t\t\t; x0\n', '\n'),
    ('x0 clipped signed to unsigned', '\tcmp.w\td4,d0\n\tbge\tcv_decline\n', '\tcmp.w\td4,d0\n\tbcc\tcv_decline\n'),
    ('x1 not clipped', '\tcmp.w\td4,d1\n\tblt.s\t.x1\n', '\tbra.s\t.x1\n\tcmp.w\td4,d1\n'),
    ('y0 not clipped at 0', '\ttst.w\td2\n\tbpl.s\t.y0\n', '\tbra.s\t.y0\n'),
    ('the rows not widened', '\taddq.w\t#2,d3\t\t\t; y1\n', '\taddq.w\t#1,d3\n'),
    ('the rows bound one past', '\tcmp.l\t#$17f4,d7\n', '\tcmp.l\t#$17f5,d7\n'),
    ('the rows bound one short', '\tcmp.l\t#$17f4,d7\n', '\tcmp.l\t#$17f3,d7\n'),
    ('the slot byte not cleared', '\tclr.b\t($7fff-$4764,a3,d4.w)\n', '\n'),
    ('the dword shifted logically', '\tmove.l\t($7ffc-$d7fe,a3),d7\n\tasr.l\t#5,d7\n',
     '\tmove.l\t($7ffc-$d7fe,a3),d7\n\tlsr.l\t#5,d7\n'),
    ('DX not the last dword\'s high word', '\tswap\td7\n\tmove.w\td7,d2\t\t\t; DX\n', '\n'),
    ('[2DBC] the slot', '\tadd.w\t#$80,d3\n\tmove.b\td3,($7fff-$2dbc,a3)\n', '\tmove.b\td3,($7fff-$2dbc,a3)\n'),
    ('the row\'s offset not stored', '\tmove.w\td7,($7ffe-$4f12,a3)\n', '\n'),
    ('the run test at 41h', '\tcmpi.b\t#$40,(0,a1,d7.w)\t; SCASB; JA\n', '\tcmpi.b\t#$41,(0,a1,d7.w)\n'),
    ('the remap end at 3Fh', '\tcmpi.b\t#$40,d3\n\tbcs.s\tcv_remap\n', '\tcmpi.b\t#$3f,d3\n\tbcs.s\tcv_remap\n'),
    ('BH not cleared', '\tandi.w\t#$00ff,d3\t\t; XOR BH,BH\n', '\n'),
    ('the remap byte not stored', '\tmove.b\td0,(0,a1,d7.w)\t\t; STOSB\n', '\n'),
    ('the position not halved', '\tror.w\t#1,d2\n\tror.w\t#8,d2\t\t\t; ROR DX,1; XCHG DH,DL\n',
     '\tror.w\t#8,d2\n'),
    ('the head not stored', '\tmove.w\td6,(-1,a3,d4.w)\t\t; the head (SS = DS)\n', '\n'),
    ('the allocator past its cap', '\tcmp.w\t#$9720,d6\n\tbeq.s\t.z\n', '\n'),
    ('a full block not chained', '\tcmpi.w\t#$7e,(-1,a0,d4.w)\n\tbcs.s\t.add\n\tbeq.s\t.full\n',
     '\tcmpi.w\t#$7e,(-1,a0,d4.w)\n\tbls.s\t.add\n\tbeq.s\t.full\n'),
    ('a chain not followed', '\tmove.w\t(-1,a0,d4.w),d6\t\t; the next block\n', '\tbra.s\t.add\n'),
    ('BX not the new block', '.full:\tmove.w\t($7ffe-$2dba,a3),d3', '.full:\tmove.w\t($7ffe-$2dba,a3),d6'),
    ('the record\'s flag bit kept', '\tand.b\t#$80,d2\n', '\n'),
    ('the record\'s slot byte not written', '\tmove.b\td2,(0,a0,d4.w)\t\t; ES:[SI + 1] = DL\n', '\n'),
    ('the counter not in memory', '\tsubq.w\t#1,($7ffe-$4f10,a3)\t; DEC WORD [4F10]\n\tbne\tcv_row\n',
     '\tcmpi.w\t#$7ffe,d5\n\tbcs\tcv_row\n'),
    ('DS other than SS taken', '\tcmp.w\tG_SS(a6),d7\n\tbne\tcv_no\n', '\n'),
    ('DF not declined', '\ttst.b\tG_DF(a6)\n\tbne\tcv_no\n', '\n'),
    ('a segment meeting 4F10h taken', '\tcmp.l\t#$10007,d4\n\tbcs.s\t.bad\n', '\n'),
    ('a segment meeting CEE0h taken', '\tcmp.l\t#$10002,d4\n\tbcs.s\t.bad\n', '\n'),
    ('a segment below CS + 1000h taken', '\tcmp.l\t#$1000,d4\n\tblt.s\t.bad\n', '\n'),
    ('a segment meeting the driver\'s block taken', '\tcmp.l\t#-$10001,d7\n\tbgt.s\t.bad\n', '\n'),
    ('the slots full not declined', '\tcmpi.w\t#$77,($7ffe-$2d6a,a3)\t; CMP [2D6A],77h; JB\n\tbcc\tcv_no\n', '\n'),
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


STOPS = tuple((CS, e - OFF) for e in RETS)


def case(binary: bytes, ram, regs: dict, label: str, want=None, handled=None) -> int:
    """`handled` None: as the original's RET says (the last: handled); False: a
    decline the original would take to the last RET too."""
    if handled is None:
        expected = O.run(ram, regs, STOPS[-1], limit=60_000_000, returns=STOPS[:-1])
        resume = STOPS.index(tuple(expected['at'])) + 1
        if want is not None:
            assert resume == want, (label, 'the original reached resume', resume, 'not', want)
        handled = resume == 3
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


def signed(v):
    v &= 0xffff
    return v - 0x10000 if v & 0x8000 else v


def put(ram, linear, value, size=2):
    for k in range(size):
        ram[linear + k] = value >> 8 * k & 0xff


def word(ram, linear):
    return ram[linear] | ram[linear + 1] << 8


def entered(ram: bytes, regs: dict):
    """The caller's CALL 233B2 executed: SP - 2, the return word, IP the routine."""
    ram, r = bytearray(ram), dict(regs)
    r['sp'] = (r['sp'] - 2) & 0xffff
    put(ram, r['ss'] * 16 + r['sp'], RETURN_IP)
    r['ip'] = ENTRY_IP
    return bytes(ram), r


class Scene:
    """A scene on an entered entry: the rectangle, the slot, the screen, the
    segments, the buffer's bytes in the rectangle's rows, the list heads and blocks."""

    def __init__(self, ram: bytes, regs: dict):
        self.ram, self.regs = ram, regs

    def build(self, rect, seed, slot=1, width=0x140, height=0x7B, top=0x7A, density=0.5,
              buf=None, lists=None, alloc=0x17A0, heads=(), blocks=(), regs=(), raw=None,
              table_seed=None, move_ds=None):
        ram, r = bytearray(self.ram), dict(self.regs, **dict(regs))
        ds = self.regs['ds'] * 16
        rng = random.Random(seed)
        put(ram, ds + 0x2D6A, slot)
        for k in range(0x78):           # the slots' bytes at 4764h, which the taken slot's clears
            ram[ds + 0x4764 + k] = rng.randrange(1, 0x100)
        for o, v in zip((0x4F0A, 0x4F0C, 0x4F0E, 0x4F10), rect):
            put(ram, ds + o, v & 0xffff)
        put(ram, ds + 0x4F1D, width)
        put(ram, ds + 0x4F29, height)
        put(ram, ds + 0x4F2B, top)
        if buf is not None:
            put(ram, ds + 0x4F15, buf)
        if lists is not None:
            put(ram, ds + 0xCEE0, lists)
        put(ram, ds + 0x2DBA, alloc)
        for o in (0x2AEF, 0x2B07, 0x2B0B):
            put(ram, ds + o, rng.randrange(0x10000))
        for o in (0xD7F6, 0xD7FA, 0xD7FE):
            put(ram, ds + o, rng.randrange(1 << 32), 4)
        if table_seed is not None:     # the remap table, but the words it holds
            t = random.Random(table_seed)
            for k in range(0x40):
                if not 0x10 <= k < 0x34:
                    ram[ds + 0x4EFA + k] = t.randrange(0x100)
        bseg = word(ram, ds + 0x4F15) * 16
        cs16 = r['cs'] * 16
        lo, hi = max(0, signed(rect[0]) - 4), min(width, signed(rect[2]) + 4)
        for y in range(height):
            row = word(ram, cs16 + ROWS + 2 * y)
            for x in range(lo, hi):
                if rng.random() < density:
                    v = rng.randrange(0x40)
                else:
                    v = rng.randrange(0x40, 0x100)
                ram[bseg + ((row + x) & 0xffff)] = v
        lseg = word(ram, ds + 0xCEE0) * 16
        for y in range(min(height, 0x17F4)):  # the heads a scan may read; past them DS's 64K ends
            put(ram, ds + HEADS + 2 * y, 0)
        for y, head in heads:
            put(ram, ds + HEADS + 2 * y, head)
        for at, count in blocks:
            put(ram, lseg + at, count)
        for a, (v, size) in (raw or {}).items():
            put(ram, a, v, size)
        if move_ds is not None:        # DS's 64K copied there, DS and SS with it (declines only:
            new = move_ds * 16         # what the copy covers is not the original's)
            ram[new:new + 0x10000] = bytes(ram[ds:ds + 0x10000])
            r.update(ds=move_ds, ss=move_ds)
        return bytes(ram), r


def scene_cases(base: Scene):
    ds = base.regs['ds'] * 16
    sq = dict(rect=(0x30, 0x60, 0x70, 0x40), seed=1)
    handled = [
        ('a rectangle inside', dict(sq), 3),
        ('dense runs, the remap through the rectangle\'s words', dict(sq, seed=2, density=0.9, table_seed=5), 3),
        ('sparse runs', dict(sq, seed=3, density=0.05), 3),
        ('a run across a whole row', dict(sq, seed=4, density=1.0), 3),
        ('no runs', dict(sq, seed=5, density=0.0), 3),
        ('clipped left and right', dict(rect=(-0x20, 0x60, 0x200, 0x58), seed=6), 3),
        ('clipped top and bottom', dict(rect=(0x10, 0x90, 0x30, -0x30), seed=7), 3),
        ('one column', dict(rect=(0x13F, 0x50, 0x13F, 0x4F), seed=8, density=0.9), 3),
        ('the last slot', dict(sq, seed=9, slot=0x76), 3),
        ('heads set, a full block, a chain', dict(sq, seed=10, heads=((0x1A, 0x2000), (0x1B, 0x2100), (0x1C, 0x2200)),
                                                   blocks=((0x2000, 0x10), (0x2100, 0x7E), (0x2200, 0x2300), (0x2300, 0x7B))), 3),
        ('the allocator at its cap', dict(sq, seed=11, alloc=0x9720, heads=((0x1C, 0x2200),), blocks=((0x2200, 0x7E),)), 3),
        ('no runs, the last dword negative: DX its high word', dict(sq, seed=14, density=0.0,
            raw={ds + 0xD7FE: (0x9234_5678, 4)}), 3),
        ('the rows to 17F4h', dict(rect=(0x10, 0x17F0, 0x20, 5), seed=13, width=0x40, height=0x1800, top=0x17F7), 3),
        ('a row\'s offsets past FFFFh', dict(rect=(0x7000, 0x08, 0x7100, 0x01), seed=12, width=0x7800,
            raw={ds + 0x2B0B: (0, 2)}), 3),   # [2DBE] 0: the halved x's high bits show in the record
    ]
    declined = [
        ('TF', dict(sq, regs=dict(flags=base.regs['flags'] | 0x100))),
        ('DF', dict(sq, regs=dict(flags=base.regs['flags'] | 0x400))),
        ('DS other than SS', dict(sq, regs=dict(ss=base.regs['ss'] + 1))),
        ('the rows to 17F5h', dict(rect=(0x10, 0x17F0, 0x20, 4), seed=1, width=0x40, height=0x1800, top=0x17F7)),
        ('the buffer above 9000h', dict(sq, buf=0x9001)),
        ('the buffer below CS + 1000h', dict(sq, buf=CS + 0xFFF)),
        ('the buffer below CS + 1000h, meeting nothing else', dict(sq, buf=CS + 0xED0)),
        ('the lists above 9000h', dict(sq, lists=0xA000)),
        ('the lists meeting DS:4F10h', dict(sq, lists=base.regs['ds'] + 0x4F1)),
        ('the buffer meeting DS:4F10h, not CEE0h', dict(sq, buf=base.regs['ds'] - 0x400)),
        ('the buffer meeting DS:4F16h', dict(sq, buf=base.regs['ds'] + 0x400)),
        ('the lists meeting DS:CEE0h', dict(sq, lists=base.regs['ds'] + 0xCEE)),
        ('the lists meeting DS:CEE0h only, DS moved', dict(sq, lists=base.regs['ds'], move_ds=base.regs['ds'] - 0x500)),
        ('the buffer meeting the driver\'s block', dict(sq, buf=0x5200)),
        ('the lists meeting the driver\'s block', dict(sq, lists=0x5220)),
    ]
    early = [
        ('the slots full', dict(sq, slot=0x77), 1),
        ('clipped empty on the right', dict(rect=(0x150, 0x60, 0x170, 0x40), seed=1), 2),
        ('clipped empty above', dict(rect=(0x30, 0x200, 0x70, 0x100), seed=1), 2),
        ('clipped empty: x1 below x0', dict(rect=(0x80, 0x60, 0x70, 0x40), seed=1), 2),
    ]
    return handled, declined, early


def recorded():
    out = []
    for milestone in MILESTONES:
        d = ROOT / f'ref/dosbox/runs/native-coverscan-{milestone}/trace'
        snaps = [d / f'snap-entry{k}' for k in range(HITS)]
        missing = [p for p in snaps if not (p / 'ram.bin').exists()]
        if missing:
            raise SystemExit(f'missing entries (tools/native_entries.py coverscan FLIGHT.OVL+23375 '
                             f'1,30,300,1500 --milestones {milestone}): {missing}')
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
    with tempfile.TemporaryDirectory(prefix='coverage-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs, original in entries:
            count += case(binary, with_holes(original, ram), regs, name)
        m17 = [e for e in entries if e[0].startswith('m17')][0]
        original = m17[3]
        base = Scene(m17[1], m17[2])
        handled, declined, early = scene_cases(base)
        for label, kw, want in handled + early:
            ram, regs = base.build(**kw)
            count += case(binary, with_holes(original, ram), regs, label, want)
        for label, kw in declined:
            ram, regs = base.build(**kw)
            count += case(binary, with_holes(original, ram), regs, label, None, False)
    return count


def main() -> int:
    code_set()
    entries = recorded()
    for name, ram, regs, _ in entries:
        ds = regs['ds'] * 16
        print('coverage scan:', name, f"slot {word(ram, ds + 0x2D6A):02X} rect "
              + ' '.join(f'{word(ram, ds + o):04X}' for o in (0x4F0A, 0x4F0C, 0x4F0E, 0x4F10)), flush=True)
    text = SOURCE.read_text()
    print('coverage scan:', check(text, entries), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        only = sys.argv[sys.argv.index('--plant') + 1:] if '--plant' in sys.argv else None
        for name, old, new in PLANTS:
            if only is not None and not any(o in name for o in only):
                continue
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
