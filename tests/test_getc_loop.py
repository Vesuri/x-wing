#!/usr/bin/env python3
"""FLIGHT's file loader's byte loop (annotations/hle.csv service getc_loop,
FLIGHT.OVL+30FE5 to +3101C and the exit +30FF7, src/runtime/compute_getc.s) against the
original x86.

Each case: the original under tools/compute_oracle.py from the loop head to the endpoint
it reaches (+30FF7 when getc must refill, run through as many passes as getc's buffer
serves; +3101C, the block done), and the native in the 68k harness under both EMS
harness modes; compute_oracle.compare over all RAM (the words below SP included), every
register, the status flags, the code and VRAM write-address sets and the video marks'
coverage; the native's d7 must name the endpoint the original reached. A declined case
must leave every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py getc FLIGHT.OVL+30FE5 HITS
--milestones m12-training-flight; missing ones fail; their destination is in the EMS
frame), and synthetic ones on the first entry: counts of 0, 1 and about the stream's bytes, the stream's count
0, 1, 8000h and 8001h (JS: a refill), with and without the shift, sources and
destinations ending at FFFFh, ES at 32D4h and 9000h; declined: TF set, DS other than SS,
DS at 9001h, SP other than BP - 20h, BP below 28h, the stream past FFFCh, the source and
the destination wrapping, ES at 32D3h and 9001h, the destination meeting the stream, the
window, [DC80], [D84C], the source and the music driver's block, the source meeting the
window, [DC80] and the stream, the stream meeting the window and [D84C].

--sabotage: plants in the native's source, each caught; and the admission's
(translator/compute.py stops), each a LowerError from emit.Program: the row without its
stop (the walk reaches getc's refill and its INT 21h), its exit not run through (a stop
needs one), and a stop the walk never reaches.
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

SOURCE = ROOT / 'src/runtime/compute_getc.s'
CS = LOADSEG + 0x3300
ENTRY = 0x25C5                      # FLIGHT.OVL+30FE5
REFILL, DONE = (CS, 0x25D7), (CS, 0x25FC)   # +30FF7, +3101C
ENDS = {REFILL: 1, DONE: 2}         # d7: the endpoints in ascending order
MILESTONES = ('m12-training-flight',)
HITS = '1,1,255,512,4000'
STREAM, DEST = 0xD84C, 0xDC80
DRVSEG = int(next(line.split()[2].lstrip('$') for line in equates().split('\n')
                  if line.startswith('DRVSEG')), 16)

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('no shift', '\tlsr.b\t#2,d6\t\t\t; SAR SI,1 twice of a byte AH = 0 holds\n', '\n'),
    ('the shift arithmetic', '\tlsr.b\t#2,d6', '\tasr.b\t#2,d6'),
    ('n the stream\'s count only', '\tbls.s\t.n\n\tmove.l\td2,d3\t\t\t; n = min(C, its count)\n', '\n'),
    ('a refill at count 1', '\tsubq.w\t#1,d7\n\tbmi\tgl_head', '\tsubq.w\t#2,d7\n\tbmi\tgl_head'),
    ('the stream\'s pointer kept', '\tadd.w\td3,(0,a3,d7.w)\n', '\n'),
    ('the stream\'s count kept', '\tsub.w\td3,(0,a3,d7.w)\n', '\n'),
    ('[DC80] kept', '\tadd.w\td3,($7ffe-GL_DEST,a3)\n', '\n'),
    ('the loop\'s count not less 1', '\tsubq.l\t#1,d2\n\tlea\t(-1,a2),a0', '\tlea\t(-1,a2),a0'),
    ('DX not OR AX', '\tor.w\td0,d2\t\t\t; OR DX,AX', '\tand.w\td0,d2\t\t\t; OR DX,AX'),
    ('no PF', '\tmove.b\td2,G_PF(a6)\n', '\n'),
    ('BX one past', '\tsubq.w\t#1,d3\t\t\t; BX: the last store\'s offset ([DC80] + n - 1)\n', '\n'),
    ('SI not the byte', '\tmovea.w\ta0,a4\t\t\t; SI\n', '\n'),
    ('ES not set', '\tmove.w\t($7ffe-(GL_DEST+2),a3),G_ES(a6)\n', '\n'),
    ('the return word', 'GL_RET\t\tequ\t$25e0', 'GL_RET\t\tequ\t$25e1'),
    ('no BP below SP', '\tmove.w\td0,($28,a0)\t\t; BP\n', '\n'),
    ('no stream below SP', '\tmove.w\td4,($22,a0)\n', '\n'),
    ('TF not declined', '\ttst.b\tG_TF(a6)\n\tbne\tgl_no\n', '\n'),
    ('SS other than DS not declined', '\tcmp.w\tG_SS(a6),d7\n\tbne\tgl_no\n', '\n'),
    ('SP not checked', '\tcmp.l\t#$20,d7\n\tbne\tgl_decline\n', '\n'),
    ('ES below 32D4h taken', 'GL_ES_LO\tequ\t$32d4', 'GL_ES_LO\tequ\t$32d3'),
    ('ES at 9001h taken', 'GL_ES_HI\tequ\t$9000', 'GL_ES_HI\tequ\t$9001'),
    ('the EMS guard skipped', '\tjsr\trt_ems_es\t\t; a1: the base for these bytes (d0, a4 kept)\n', '\n'),
    ('ES D000h taken', 'GL_ES_EMS\tequ\t$d001', 'GL_ES_EMS\tequ\t$d000'),
    ('the source\'s wrap not declined', '\tbhi\tgl_decline\t\t; the source wraps\n', '\n'),
    ('the meeting not declined', '\tcmp.l\t4(a1),d4\t\t; s >= e\': apart\n\tbcs\tgl_decline\n', '\n'),
    ('the driver\'s block not checked', '\tcmp.l\t#DRVSEG*16,d5\n\tbhi\tgl_decline', '\tcmp.l\t#DRVSEG*16,d5\n\tbra\t.g'),
)


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', '\tjsr\trt_hle_getc_loop',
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


def word(ram, a):
    return ram[a] | ram[a + 1] << 8


def put16(ram, a, v):
    ram[a] = v & 0xFF
    ram[a + 1] = v >> 8 & 0xFF


def passes(ram, regs) -> int:
    """getc's fast passes before the endpoint: the count or the stream's bytes, the
fewer; none when the count is 0 or getc refills (its JS). The original decides the
endpoint: a wrong count here stops it elsewhere, and the comparison fails."""
    ds, ss, bp = regs['ds'] * 16, regs['ss'] * 16, regs['bp']
    count = word(ram, ss + ((bp - 4) & 0xFFFF)) | word(ram, ss + ((bp - 2) & 0xFFFF)) << 16
    fp = word(ram, ds + STREAM)
    cnt = word(ram, ds + ((fp + 2) & 0xFFFF))
    if not count or (cnt - 1) & 0x8000:
        return 0
    return min(count, cnt)


def case(binary: bytes, ram, regs: dict, handled: bool, label: str, want=None) -> int:
    expected = None
    if handled:
        expected = O.run(ram, regs, REFILL, limit=2_000_000, returns=(DONE,),
                         skip={REFILL: passes(ram, regs)})
        if want is not None:
            assert tuple(expected['at']) == want, (label, 'the case does not reach', want, expected['at'])
    count = 0
    for mode in ('live', 'store'):
        got, flagword, writes, after, info = native(binary, ram, regs, mode)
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
            assert flagword == entry, (where, 'flags changed', hex(flagword), hex(entry))
            assert not writes and after == bytes(ram), (where, 'memory changed')
            assert not info['ems'], (where, 'runtime called', info['ems'])
            count += 1
            continue
        at = tuple(expected['at'])
        assert d7 == ENDS[at], (where, 'declined or the wrong endpoint', d7, at)
        got.update(cs=at[0], ip=at[1])
        actual = dict(registers=got, flags=flagword, writes=writes, ram=after,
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


class Synthetic:
    """The base entry with its count, the stream's pointer and count, the
destination's far pointer, the shift (DI) and registers changed; the source bytes
random."""
    def __init__(self, ram: bytes, regs: dict):
        self.ram, self.regs = ram, regs

    def build(self, count=None, ptr=None, cnt=None, off=None, es=None, fp=None, di=None,
              regs=None, seed=0):
        ram, r = bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        if di is not None:
            r['di'] = di
        ds, ss, bp = r['ds'] * 16, r['ss'] * 16, r['bp']
        if count is not None:
            put16(ram, ss + ((bp - 4) & 0xFFFF), count & 0xFFFF)
            put16(ram, ss + ((bp - 2) & 0xFFFF), count >> 16)
        if fp is not None:
            old = word(ram, ds + STREAM)
            for k in range(8):
                ram[ds + ((fp + k) & 0xFFFF)] = ram[ds + ((old + k) & 0xFFFF)]
            put16(ram, ds + STREAM, fp)
        fp = word(ram, ds + STREAM)
        if ptr is not None:
            put16(ram, ds + fp, ptr)
        if cnt is not None:
            put16(ram, ds + ((fp + 2) & 0xFFFF), cnt)
        if off is not None:
            put16(ram, ds + DEST, off)
        if es is not None:
            put16(ram, ds + DEST + 2, es)
        rng = random.Random(seed)
        p, c = word(ram, ds + fp), word(ram, ds + ((fp + 2) & 0xFFFF))
        for k in range(min(c, 0x800)):
            a = ds + ((p + k) & 0xFFFF)
            if not (ds + STREAM <= a < ds + STREAM + 2 or ds + DEST <= a < ds + DEST + 4
                    or ds + fp <= a < ds + fp + 8 or ss + bp - 0x28 <= a < ss + bp):
                ram[a] = rng.randrange(256)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(base: Synthetic):
    r, ram = base.regs, base.ram
    ds, bp = r['ds'] * 16, r['bp']
    fp = word(ram, ds + STREAM)
    ptr, cnt = word(ram, ds + fp), word(ram, ds + ((fp + 2) & 0xFFFF))
    off, es = word(ram, ds + DEST), word(ram, ds + DEST + 2)
    buf = word(ram, ds + ((fp + 4) & 0xFFFF))      # the stream's buffer
    handled = []
    for di in (0, 1):
        for c, k in ((0, 0x200), (1, 0x200), (0x1FF, 0x200), (0x200, 0x200), (0x201, 0x200),
                     (0x12345, 0x200), (5, 1), (1, 1), (7, 0), (7, 0x8001), (7, 0xFFFF)):
            handled.append((f'count {c:x} stream {k:x} di {di}',
                            dict(count=c, ptr=buf, cnt=k, di=di, seed=c ^ k)))
    handled.append(('stream 8000h', dict(count=0x9000, ptr=0x4000, cnt=0x8000, off=0, es=0x7000, fp=0xE000)))
    handled.append(('the source to FFFFh', dict(count=0x100, ptr=0xFF00, cnt=0x100, off=0x100, es=0x7000)))
    handled.append(('the destination to FFFFh', dict(count=0x100, ptr=buf, cnt=0x200, off=0xFF00)))
    handled.append(('ES 32D4h', dict(count=0x40, ptr=buf, cnt=0x40, es=0x32D4)))
    handled.append(('ES 9000h', dict(count=0x40, ptr=buf, cnt=0x40, es=0x9000, off=0xFF00)))
    handled.append(('the entry', dict()))
    tf = r['flags'] | 1 << 8
    one = dict(count=0x40, ptr=buf, cnt=0x80)
    dseg = lambda o: dict(es=r['ds'], off=o)      # a destination in DS at offset o
    declined = [
        ('TF set', dict(one, regs=dict(flags=tf))),
        # the stream, the source and the destination valid in that DS: SS = DS the one check
        ('DS other than SS', dict(one, fp=fp, es=0x7000, off=0,
                                  regs=dict(ds=r['ds'] - 0x1000))),
        ('DS at 9001h', dict(one, regs=dict(ds=0x9001, ss=0x9001))),
        ('SP other than BP - 20h', dict(one, regs=dict(sp=r['sp'] - 2))),
        ('BP below 28h', dict(one, regs=dict(bp=0x26, sp=0x06))),
        ('the stream past FFFCh', dict(one, fp=0xFFFD)),
        ('the source wrapping', dict(count=0x100, ptr=0xFF01, cnt=0x100)),
        ('the destination wrapping', dict(count=0x100, ptr=buf, cnt=0x100, off=0xFF01)),
        ('ES 32D3h', dict(one, es=0x32D3)),
        ('ES 9001h', dict(one, es=0x9001, off=0)),
        ('ES D000h', dict(one, es=0xD000, off=0)),
        ('the destination meeting the stream', dict(one, **dseg((fp - 0x3F) & 0xFFFF))),
        ('the destination meeting the window', dict(one, **dseg((bp - 0x10) & 0xFFFF))),
        ('the destination meeting [DC80]', dict(one, **dseg(DEST - 0x30))),
        ('the destination meeting [D84C]', dict(one, **dseg(STREAM + 1))),
        ('the destination meeting the source', dict(one, **dseg(buf + 0x3F))),
        ('the source meeting the window', dict(count=0x40, ptr=(bp - 0x30) & 0xFFFF, cnt=0x80)),
        ('the source meeting [DC80]', dict(count=0x40, ptr=DEST - 0x3C, cnt=0x80)),
        ('the source meeting the stream', dict(count=0x40, ptr=(fp - 0x20) & 0xFFFF, cnt=0x80)),
        ('the stream meeting the window', dict(one, fp=(bp - 0x2A) & 0xFFFF)),
        # the count word's high byte at D84C is the pointer's low byte, 49h, so the count
        # stays positive and bytes are to be copied; at fp = D84Ah the pointer's store
        # would make the count D84Ah, negative: a run of no bytes, which needs no check
        ('the stream meeting [D84C]', dict(count=0x40, ptr=buf, fp=STREAM - 3)),
    ]
    g = DRVSEG * 16
    if g - 0x20 >= 0x32D40:
        declined.append(('the destination meeting the driver\'s block',
                         dict(one, es=(g - 0x20) >> 4, off=(g - 0x20) & 0xF)))
    return handled, declined


def recorded():
    out = []
    for m in MILESTONES:
        d = ROOT / f'ref/dosbox/runs/native-getc-{m}/trace'
        snaps = [d / f'snap-entry{k}' for k in range(len(HITS.split(',')))]
        missing = [p for p in snaps if not (p / 'ram.bin').exists()]
        if missing:
            raise SystemExit(f'missing entries (tools/native_entries.py getc FLIGHT.OVL+30FE5 '
                             f'{HITS} --milestones {",".join(MILESTONES)}): {missing}')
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


def check(text: str, entries) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='getc-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs in entries:
            count += case(binary, ram, regs, True, name)
        base = Synthetic(*next((ram, regs) for name, ram, regs in entries))
        handled, declined = synthetic_cases(base)
        for label, kw in declined:      # a decline case copies bytes, else it shows nothing
            ram, regs = base.build(**kw)
            assert passes(ram, regs), (label, 'a run of no bytes')
        for kind, cases in ((True, handled), (False, declined)):
            for label, kw in cases:
                ram, regs = base.build(**kw)
                count += case(binary, ram, regs, kind, label)
    return count


ADMISSION = (
    ('the stop dropped', dict(stops=''), 'external effect'),
    ('the exit not run through', dict(exits='0x30ff7'), 'stops need a run-through exit'),
    ('an unreachable stop', dict(stops='XWING.EXE+02686 XWING.EXE+0265B'), 'stop is unreachable'),
)


def admission_plants() -> int:
    from translator import emit, image
    from translator.lower import LowerError
    rows = image.rows
    for name, change, message in ADMISSION:
        def planted(file, change=change):
            out = rows(file)
            if file == 'hle.csv':
                out = [dict(r, **change) if r['service'] == 'getc_loop' else r for r in out]
            return out
        image.rows = planted
        try:
            emit.Program()
        except LowerError as e:
            assert message in str(e), (name, 'another error', str(e))
            print(f'admission plant {name} caught: {e}', flush=True)
        else:
            raise AssertionError(f'admission plant {name} escaped')
        finally:
            image.rows = rows
    return len(ADMISSION)


def main() -> int:
    code_set()
    entries = recorded()
    text = SOURCE.read_text()
    print('getc_loop:', check(text, entries), 'runs pass', flush=True)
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
        print(f'{admission_plants()} admission plants caught', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
