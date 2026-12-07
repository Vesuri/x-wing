#!/usr/bin/env python3
"""FLIGHT's object scan (annotations/hle.csv service object_scan, FLIGHT.OVL+06B1D and
the re-entry +06B54 to +06B39 and the exit +06C44, src/runtime/compute_objscan.s)
against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to the endpoint
it reaches (+06B39: the scan done, +06C44: a candidate), and the native in the 68k
harness under both EMS harness modes, entered with the entry's d7 (0 at +06B1D, 1 at
+06B54); compute_oracle.compare over all RAM, every register, the endpoint's live
flags (none of the status flags: checked), the code and VRAM write-address sets and
the video marks' coverage; the native's d7 must name the endpoint the original
reached. A declined case must leave every register, flag and byte untouched (d7 = 0)
and call no runtime.

Entries: the recorded ones (tools/native_entries.py objscan FLIGHT.OVL+06B1D
1,40,400 --milestones m14-tour-battle,m17-combat-film; the scan does not run in the
m13 reference; missing ones fail), each
also re-entered at +06B54 with [BP-18h] at 0 and the limit less one; synthetic records
on the first m14 entry: random tables from each filter's edge values (types 0, 18h,
19h and others; target words, classes and sides equal to the frame's and not; j = i,
j = [BP-6], j the player's with [464] set and clear), both limits, the re-entry with
no pass, at FFFFh, and the last record a candidate; declined: TF set, DS other than
SS, DS at 9001h, DS below CS + 1000h, the limit at 4Dh, BP at D5BFh.

--sabotage: plants in the native's source, each caught.
"""
from __future__ import annotations

import random
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
import m68k_diff as D  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.lower import LOADSEG  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = ROOT / 'src/runtime/compute_objscan.s'
MODULE = 'FLIGHT.OVL'
OFF = 0x6340                        # module offset - IP in CS
CS = LOADSEG + 0x0ABF
ENTRIES = {0x07DD: 0, 0x0814: 1}    # +06B1D, +06B54: d7 at entry
DONE, FOUND = (CS, 0x07F9), (CS, 0x0904)   # +06B39, +06C44
ENDS = {DONE: 1, FOUND: 2}
MILESTONES = ('m14-tour-battle', 'm17-combat-film')
HITS = 3
REC, TABLE = 0x54, 0x9810

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('type 0 not skipped', '\tmove.b\t(a1),d0\t\t\t; the type\n\tbeq.s\t.next\n',
     '\tmove.b\t(a1),d0\t\t\t; the type\n'),
    ('the high range from 1Dh', '\tcmp.w\t#$1c,d7\n', '\tcmp.w\t#$1d,d7\n'),
    ('j = i not skipped', '\tcmp.w\ta4,d7\t\t\t; j = i\n\tbeq.s\t.next\n', '\n'),
    ('type 19h not admitted', '\tcmp.b\t#$19,d0\n\tbeq.s\t.ship\n', '\n'),
    ('type 18h not admitted', '\tcmp.b\t#$18,d0\n', '\tcmp.b\t#$17,d0\n'),
    ('the target word one byte off', '\tcmp.w\t(-$2d,a1),a5', '\tcmp.w\t(-$2c,a1),a5'),
    ('j = [BP-6] not skipped', '\tcmp.w\ta5,d7\t\t\t; j = [BP-6]\n\tbeq.s\t.next\n', '\n'),
    ('class 0Ch skipped', '\tcmp.b\t#$0d,(1,a1)', '\tcmp.b\t#$0c,(1,a1)'),
    ('[464] ignored', '\ttst.b\t($7fff-$464,a3)\t\t; the player\'s, with [464] set\n\tbne.s\t.next\n', '\n'),
    ('the side byte one off', '\tmove.b\t(-$2f,a1),d1', '\tmove.b\t(-$2e,a1),d1'),
    ('the player\'s [BP-6] not admitted', '\tcmp.w\ta5,d6\n\tbeq.s\tos_found\n', '\n'),
    ('the limit inclusive', '\tcmp.w\td4,d7\n\tbcc\tos_done\n', '\tcmp.w\td4,d7\n\tbhi\tos_done\n'),
    ('the re-entry not past [BP-18h]', '\taddq.w\t#1,d7\n.j:', '\n.j:'),
    ('the record stride', '\tlea\t(-OS_REC,a1),a1', '\tlea\t(-OS_REC+1,a1),a1'),
    ('a position word swapped', '\tmove.w\t(-7,a1),($7ffe-$d59c,a3)', '\tmove.w\t(-9,a1),($7ffe-$d59c,a3)'),
    ('DX not the last high word', '\tmove.w\t(-$19,a1),d2\n', '\tmoveq\t#0,d2\n'),
    ('[BP-0Ch] not the candidate\'s type', '\tmove.w\td0,($0c,a0)\t\t; [BP-0Ch] = the type\n', '\n'),
    ('[BP-0Ch] not the last pass\'s type', '\tmove.b\t(OS_REC,a1),d0\n', '\tmove.b\t(a1),d0\n'),
    ('BX not the last pass\'s', '\tsubq.w\t#1,d3\n', '\n'),
    ('DX not cleared by a pass', '\tmoveq\t#0,d2\t\t\t; DX\n', '\n'),
    ('[BP-18h] not j at the end', '\tmove.w\td7,($18,a0)\t\t; [BP-18h] = j\n\tmoveq\t#OS_DONE,d7\n',
     '\tmoveq\t#OS_DONE,d7\n'),
    ('TF not declined', '\ttst.b\tG_TF(a6)\n\tbne\tos_no\n', '\n'),
    ('SS other than DS not declined', '\tcmp.w\tG_SS(a6),d7\n\tbne\tos_no\n', '\n'),
    ('the limit not checked', '\tcmp.w\t#OS_LIMIT,($10,a0)\n\tbhi\tos_no\n', '\n'),
    ('BP one too low', 'OS_VARS_END\tequ\t$d5a8', 'OS_VARS_END\tequ\t$d5a7'),
)


def native_binary(work: Path, text: str, entry: int) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', f'\tmoveq\t#{entry},d7',
            '\tjsr\trt_hle_object_scan', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / f'native{entry}.bin')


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


@lru_cache(maxsize=1)
def program():
    from translator import emit
    p = emit.Program()
    first = (MODULE, 0x06B1D)
    assert first in p.compute_rows, 'object_scan row missing from hle.csv'
    live = {at: p.live_in[(MODULE, at[1] + OFF)] for at in ENDS}
    assert not set().union(*live.values()) & set(STATUS), live
    return p, live


@lru_cache(maxsize=1)
def code():
    import m68k_blocks as B
    return O.code_addresses(program()[0], B.SEG0)


def case(binaries, ram, regs: dict, handled: bool, label: str, want=None) -> int:
    expected = None
    if handled:
        expected = O.run(ram, regs, DONE, limit=200_000, returns=(FOUND,))
        if want is not None:
            assert tuple(expected['at']) == want, (label, 'the case does not reach', want, expected['at'])
    binary = binaries[ENTRIES[regs['ip']]]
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
        errors = O.compare(expected, actual, program()[1][at], code())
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


def word(ram, a):
    return ram[a] | ram[a + 1] << 8


def put16(ram, a, v):
    ram[a] = v & 0xFF
    ram[a + 1] = v >> 8 & 0xFF


class Synthetic:
    def __init__(self, ram: bytes, regs: dict):
        self.ram, self.regs = ram, regs

    def build(self, records=None, frame=None, player=None, flag464=None, regs=None, ip=None):
        """records: j -> dict(type, class_, side, target); the rest as recorded.
        frame: k -> the word at BP-k."""
        ram, r = bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        if ip is not None:
            r['ip'] = ip
        ds, ss = r['ds'] * 16, r['ss'] * 16
        for j, rec in (records or {}).items():
            a = ds + TABLE + REC * j
            for key, at in (('type', 0), ('class_', -1), ('side', 0x2F)):
                if key in rec:
                    ram[a + at] = rec[key]
            if 'target' in rec:
                put16(ram, a + 0x2C, rec['target'])
            for k, v in enumerate(rec.get('position', ())):
                put16(ram, a + 2 + 2 * k, v)
        for k, v in (frame or {}).items():
            put16(ram, ss + ((r['bp'] - k) & 0xFFFF), v)
        if player is not None:
            put16(ram, ds + 0xBE56, player)
        if flag464 is not None:
            ram[ds + 0x464] = flag464
        return bytes(ram), r


def synthetic_cases(base: Synthetic):
    rng = random.Random(1997)
    handled = []
    types = (0, 0, 0x18, 0x19, 0x17, 0x1A, 1, 0x0D)
    for k in range(120):
        limit = rng.choice((0x1C, 0x4C))
        i, me, side = rng.randrange(limit), rng.randrange(0x50), rng.randrange(4)
        player = rng.choice((me, rng.randrange(limit), 0x7FFF))
        recs = {}
        for j in range(0x4C):
            recs[j] = dict(type=rng.choice(types) if rng.random() < 0.7 else 0,
                           class_=rng.choice((0x0D, 0x0C, 0, 5)),
                           side=rng.choice((side, side ^ 1, side + 0x100 & 0xFF)),
                           target=rng.choice((me, me + 1, 0)),
                           position=[rng.randrange(0x10000) for _ in range(12)])
        frame = {0x10: limit, 0x16: i, 6: me, 0x0E: side, 0x18: rng.randrange(limit)}
        ip = rng.choice(tuple(ENTRIES))
        handled.append((f'random {k} limit {limit:x} entry {ip:04x}',
                        dict(records=recs, frame=frame, player=player, flag464=rng.choice((0, 1)), ip=ip)))
    # each filter alone: only record j present, its edges
    for j in (0, 0x1B, 0x1C, 0x4B):
        for type_ in (0x18, 0x19, 0x17, 1):
            for variant in ('plain', 'i', 'me', 'target', 'class', 'player', 'player464', 'side', 'side-me-player'):
                recs = {n: dict(type=0) for n in range(0x4C)}
                rec = dict(type=type_, class_=0, side=1, target=0x30, position=list(range(0x1111, 0x1111 + 12)))
                frame = {0x10: 0x4C, 0x16: 0x40, 6: 0x31, 0x0E: 2}
                player, f464 = 0x45, 0
                if variant == 'i':
                    frame[0x16] = j
                if variant == 'me':
                    frame[6] = j
                if variant == 'target':
                    rec['target'] = 0x31
                if variant == 'class':
                    rec['class_'] = 0x0D
                if variant in ('player', 'player464'):
                    player, f464 = j, int(variant == 'player464')
                if variant == 'side':
                    rec['side'] = 2
                if variant == 'side-me-player':
                    rec['side'], player = 2, 0x31
                recs[j] = rec
                handled.append((f'record {j:x} type {type_:x} {variant}',
                                dict(records=recs, frame=frame, player=player, flag464=f464)))
    full = {n: dict(type=0) for n in range(0x4C)}
    handled += [
        ('no record', dict(records=full, frame={0x10: 0x4C})),
        ('the small limit', dict(records={**full, 0x20: dict(type=0x19, class_=0, target=0)},
                                 frame={0x10: 0x1C, 6: 5}), DONE),
        ('the last record a candidate', dict(records={**full, 0x4B: dict(type=0x19, class_=0, side=9, target=0)},
                                             frame={0x10: 0x4C, 6: 5, 0x16: 0, 0x0E: 1}), FOUND),
        ('re-entry, no pass', dict(frame={0x10: 0x1C, 0x18: 0x1B}, ip=0x0814), DONE),
        ('re-entry past the limit', dict(frame={0x10: 0x1C, 0x18: 0x30}, ip=0x0814), DONE),
        ('re-entry at FFFFh', dict(frame={0x10: 0x1C, 0x18: 0xFFFF}, ip=0x0814)),
        ('a limit of 0', dict(frame={0x10: 0}), DONE),
    ]
    r = base.regs
    tf = r['flags'] | 1 << 8
    declined = [
        ('TF set', dict(regs=dict(flags=tf))),
        ('DS other than SS', dict(regs=dict(ds=r['ds'] + 1))),
        ('DS at 9001h', dict(regs=dict(ds=0x9001, ss=0x9001))),
        ('DS below CS + 1000h', dict(regs=dict(ds=CS + 0xFFF, ss=CS + 0xFFF))),
        ('the limit at 4Dh', dict(frame={0x10: 0x4D})),
        ('BP at D5BFh', dict(regs=dict(bp=0xD5BF))),
        ('re-entry, TF set', dict(regs=dict(flags=tf), ip=0x0814)),
    ]
    return handled, declined


def recorded():
    out = []
    for m in MILESTONES:
        d = ROOT / f'ref/dosbox/runs/native-objscan-{m}/trace'
        snaps = [d / f'snap-entry{k}' for k in range(HITS)]
        missing = [p for p in snaps if not (p / 'ram.bin').exists()]
        if missing:
            raise SystemExit(f'missing entries (tools/native_entries.py objscan FLIGHT.OVL+06B1D '
                             f'1,40,400 --milestones {",".join(MILESTONES)}): {missing}')
        for p in snaps:
            ram, regs = O.load_entry(p)
            if (regs['cs'], regs['ip']) != (CS, 0x07DD):
                raise SystemExit(f'{p}: not at {CS:04X}:07DD')
            out.append((f'{m}/{p.name}', ram, regs))
    return out


def reentries(entries):
    """Each recorded entry re-entered at +06B54 with [BP-18h] at 0 and at the limit less one."""
    out = []
    for name, ram, regs in entries:
        ss = regs['ss'] * 16
        limit = word(ram, ss + regs['bp'] - 0x10)
        for j in (0, limit - 1):
            b = bytearray(ram)
            put16(b, ss + regs['bp'] - 0x18, j & 0xFFFF)
            out.append((f'{name} re-entry {j:x}', bytes(b), dict(regs, ip=0x0814)))
    return out


def check(text: str, entries) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='object-scan-') as d:
        binaries = {e: native_binary(Path(d), text, e) for e in ENTRIES.values()}
        for name, ram, regs in entries + reentries(entries):
            count += case(binaries, ram, regs, True, name)
        base = Synthetic(*next((ram, regs) for name, ram, regs in entries if 'm14' in name))
        handled, declined = synthetic_cases(base)
        for kind, cases in ((True, handled), (False, declined)):
            for label, kw, *want in cases:
                ram, regs = base.build(**kw)
                count += case(binaries, ram, regs, kind, label, *want)
    return count


def main() -> int:
    program()
    entries = recorded()
    text = SOURCE.read_text()
    print('object_scan:', check(text, entries), 'runs pass', flush=True)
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
