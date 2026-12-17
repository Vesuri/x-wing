#!/usr/bin/env python3
"""Compare the resource readers' chunk copies with the original x86.

FLIGHT.OVL+188A2..+188C3 continues at +188C6 and +03FE2..+04003 continues at
+04006. FRONTEND.OVL+11B51..+11B72 shares +188A2's native and continues at
+11B75. See annotations/hle.csv and src/runtime/compute_chunk.s.

Each case, for each row: the original under tools/compute_oracle.py from the row's
first instruction to its continuation, and the native in the 68k harness under both
EMS harness modes; compute_oracle.compare over all RAM, every register, the status
flags, the code and VRAM write-address sets and the video marks' coverage; the native's
d7 must be 1, the continuation. A declined case must leave every register, flag and
byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py chunk FLIGHT.OVL+188A2 1,1,100,1000,3000
and chunk4a FLIGHT.OVL+03FE2 1,1,100, --milestones m12-training-flight; the frontend
entries come from the FASTYES.CFG run in docs/perf-method.md; missing ones fail),
and synthetic ones on each row's first entry: counts 1, 2, 3Fh and 40h, the first byte
[BP-2] 0, 1 and one below the count, destinations ending at FFFFh, ES at 32D4h and
9000h, the destination ending at the buffer and starting at the frame's end; declined:
TF set, BP below the buffer, the frame past FFFFh, [BP-2] at the count and past it,
the count 41h, the destination wrapping, ES at 32D3h, 9001h and D000h, the destination
meeting the buffer, the frame's end and BX's word, and the music driver's block.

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

SOURCE = ROOT / 'src/runtime/compute_chunk.s'


class Layout:
    """A row: its entry, CS:IP, continuation, entries' tag and the frame of its reader:
the buffer SS:[BP-buffer], BX = [BP+bx], ES = [BP+es], SI = [BP-si], the frame
SS:[BP-buffer, BP+end)."""
    def __init__(self, symbol, offset, seg, ip, cont, tag, hits, buffer, bx, es, si, end,
                 milestone='m12-training-flight'):
        self.symbol, self.offset, self.tag, self.hits = symbol, offset, tag, hits
        self.milestone = milestone
        self.cs, self.ip, self.cont = LOADSEG + seg, ip, (LOADSEG + seg, cont)
        self.buffer, self.bx, self.es, self.si, self.end = buffer, bx, es, si, end


LAYOUTS = (
    Layout('rt_hle_chunk_copy', 'FLIGHT.OVL+188A2', 0x1CC8, 0x04D2, 0x04F6, 'chunk', '1,1,100,1000,3000',
           0x48, 8, 0xA, 8, 0xC),
    Layout('rt_hle_chunk_copy_4a', 'FLIGHT.OVL+03FE2', 0x077A, 0x10F2, 0x1116, 'chunk4a', '1,1,100',
           0x4A, 6, 8, 0xA, 0xA),
    Layout('rt_hle_chunk_copy', 'FRONTEND.OVL+11B51', 0x15B5, 0x0121, 0x0145, 'chunk-intro', '1,32,2000,6000',
           0x48, 8, 0xA, 8, 0xC, 'm02i-intro-played'),
)
DRVSEG = int(next(line.split()[2].lstrip('$') for line in equates().split('\n')
                  if line.startswith('DRVSEG')), 16)

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('the source one past', '\tlea\t(2+\\2,a0),a0', '\tlea\t(1+\\2,a0),a0'),
    ('no tail', '\tmove.b\t-(a0),-(a1)\n', '\tnop\n'),
    ('the tail one short', '\tand.w\t#3,d7\n\tbeq.s\t.done\n\tsubq.w\t#1,d7\n', '\tand.w\t#3,d7\n\tbeq.s\t.done\n\tsubq.w\t#2,d7\n'),
    ('no longs', '\tmove.l\t-(a0),-(a1)\t\t; four bytes, the same order on both sides\n', '\tnop\n'),
    ('[BP-4] kept', '\tmove.w\td1,(4,a0)\t\t; [BP-4] = the count\n', '\n'),
    ('SI\'s word kept', '\tmove.w\td5,(\\5,a0)\t\t; [BP-\\5] = SI\n', '\n'),
    ('AL kept', '\tmove.b\t(a1),3(sp)\t\t; AL\n', '\n'),
    ('CX kept', '\tmove.w\td1,6(sp)\t\t; CX\n', '\n'),
    ('BX kept', '\tmove.w\td4,14(sp)\t\t; BX\n', '\n'),
    ('SI kept', '\tmove.l\td5,28(sp)\t\t; SI\n', '\n'),
    ('ES not set', '\tmovem.l\t(sp)+,d0-d5/a1/a4\n\tmove.w\td7,G_ES(a6)\n', '\tmovem.l\t(sp)+,d0-d5/a1/a4\n'),
    ('the EMS offset', '\tmove.l\t#$8000,d7\n\tsub.l\td2,d7\n', '\tmove.l\t#$8001,d7\n\tsub.l\td2,d7\n'),
    ('ZF clear', '\tmove.b\t#$04,G_FL+1(a6)', '\tmove.b\t#$00,G_FL+1(a6)'),
    ('PF clear', '\tclr.b\tG_PF(a6)\n\tclr.b\tG_AF(a6)', '\tmove.b\t#1,G_PF(a6)\n\tclr.b\tG_AF(a6)'),
    ('TF not declined', '\ttst.b\tG_TF(a6)\n\tbne\tcc_no\n', '\n'),
    ('the first byte not checked', '\tcmp.l\td1,d2\n\tbcc\tcc_decline\t\t; not below the count\n', '\n'),
    ('the count not checked', '\tcmp.l\t#CC_CHUNK,d1\n\tbhi\tcc_decline\t\t; past the buffer\n', '\n'),
    ('BP below the buffer taken', '\tcmp.l\t#\\2,d0\n\tbcs\tcc_decline\n', '\n'),
    ('BP near FFFFh taken', '\tcmp.l\t#$ffff-\\6,d0\n\tbhi\tcc_decline\n', '\n'),
    ('the wrap not declined', '\tbhi\tcc_decline\t\t; the destination wraps\n', '\n'),
    ('ES below 32D4h taken', 'CC_ES_LO\tequ\t$32d4', 'CC_ES_LO\tequ\t$32d3'),
    ('ES at 9001h taken', 'CC_ES_HI\tequ\t$9000', 'CC_ES_HI\tequ\t$9001'),
    ('ES D000h taken', 'CC_ES_EMS\tequ\t$d001', 'CC_ES_EMS\tequ\t$d000'),
    ('the frame not checked', '\tbhi\tcc_decline\t\t; past it: they meet\n', '\n'),
    ('the frame\'s end short', '\tadda.w\t#\\6,a1\t\t\t; its end', '\tadda.w\t#\\6-2,a1\t\t\t; its end'),
    ('the driver\'s block not checked', '\tcmp.l\t#DRVSEG*16,d0\n\tbhi\tcc_decline', '\tcmp.l\t#DRVSEG*16,d0\n\tbra\t.g'),
)


def native_binary(work: Path, text: str, lay: Layout) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${lay.cs:x},d6', f'\tjsr\t{lay.symbol}',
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


def case(binary: bytes, ram, regs: dict, handled: bool, label: str, lay: Layout) -> int:
    expected = None
    if handled:
        expected = O.run(ram, regs, lay.cont, limit=200_000)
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
        assert d7 == 1, (where, 'declined', d7)
        got.update(cs=lay.cont[0], ip=lay.cont[1])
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
    """The base entry with the count (DI), the first byte [BP-2], the destination
[BP+0Ah]:[BP+8] + [BP-8] and registers changed; the chunk buffer random."""
    def __init__(self, ram: bytes, regs: dict, lay: Layout):
        self.ram, self.regs, self.lay = ram, regs, lay

    def build(self, count=None, first=None, es=None, bx=None, si=None, regs=None, seed=0):
        ram, r = bytearray(self.ram), dict(self.regs)
        r.update(regs or {})
        if count is not None:
            r['di'] = count
        ss, bp = r['ss'] * 16, r['bp']
        frame = lambda k: ss + ((bp + k) & 0xFFFF)
        lay = self.lay
        for k, v in ((-2, first), (lay.bx, bx), (lay.es, es), (-lay.si, si)):
            if v is not None:
                put16(ram, frame(k), v)
        rng = random.Random(seed)
        for k in range(0x40):
            ram[frame(k - lay.buffer)] = rng.randrange(256)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(base: Synthetic):
    r, lay = base.regs, base.lay
    ss, bp, buf, end = r['ss'], r['bp'], lay.buffer, lay.end
    handled = []
    for n, f in ((1, 0), (2, 0), (2, 1), (0x3F, 0), (0x40, 0), (0x40, 1), (0x40, 0x3F), (0x21, 0x20)):
        handled.append((f'count {n:x} first {f:x}', dict(count=n, first=f, seed=n * 64 + f)))
    one = dict(count=0x40, first=0)
    handled.append(('the destination to FFFFh', dict(one, bx=0xFF00, si=0xC0, es=0x7000)))
    handled.append(('BX + SI wrapping to 0', dict(one, bx=0xFF00, si=0x100, es=0x7000)))
    handled.append(('ES 32D4h', dict(one, bx=0, si=0, es=0x32D4)))
    handled.append(('ES 9000h', dict(one, bx=0xFF00, si=0xC0, es=0x9000)))
    # in SS, ending at the buffer and from the frame's end
    handled.append(('the destination ending at the buffer', dict(one, es=ss, bx=(bp - buf - 0x40) & 0xFFFF, si=0)))
    handled.append(('the destination from the frame\'s end', dict(one, es=ss, bx=(bp + end) & 0xFFFF, si=0)))
    handled.append(('the entry', dict()))
    tf = r['flags'] | 1 << 8
    declined = [
        ('TF set', dict(one, regs=dict(flags=tf))),
        ('BP below the buffer', dict(one, regs=dict(bp=buf - 2, sp=0x20))),
        ('the frame past FFFFh', dict(one, regs=dict(bp=0x10000 - end, sp=0xFF00))),
        ('[BP-2] at the count', dict(count=0x20, first=0x20)),
        ('[BP-2] past the count', dict(count=0x20, first=0x21)),
        ('the count 41h', dict(count=0x41, first=0)),
        ('the destination wrapping', dict(one, bx=0xFF00, si=0xC1, es=0x7000)),
        ('ES 32D3h', dict(one, bx=0, si=0, es=0x32D3)),
        ('ES 9001h', dict(one, bx=0, si=0, es=0x9001)),
        ('ES D000h', dict(one, bx=0, si=0, es=0xD000)),
        ('the destination meeting the buffer', dict(one, es=ss, bx=(bp - buf - 0x3F) & 0xFFFF, si=0)),
        ('the destination meeting the frame\'s end', dict(one, es=ss, bx=(bp + end - 1) & 0xFFFF, si=0)),
        ('the destination over BX\'s word', dict(one, es=ss, bx=(bp - 0x10) & 0xFFFF, si=0)),
    ]
    g = DRVSEG * 16
    if g - 0x20 >= 0x32D40:
        declined.append(('the destination meeting the driver\'s block',
                         dict(one, es=(g - 0x20) >> 4, bx=(g - 0x20) & 0xF, si=0)))
    return handled, declined


def recorded(lay: Layout):
    out = []
    d = ROOT / f'ref/dosbox/runs/native-{lay.tag}-{lay.milestone}/trace'
    snaps = [d / f'snap-entry{k}' for k in range(len(lay.hits.split(',')))]
    missing = [p for p in snaps if not (p / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries for {lay.tag} at {lay.offset} ({lay.hits}): {missing}; '
                         'see the recording commands in this fixture and docs/perf-method.md')
    mappings = O.ems_mappings(d, [p.name.removeprefix('snap-') for p in snaps])
    for p in snaps:
        ram, regs = O.load_entry(p, pages=mappings[p.name.removeprefix('snap-')])
        if (regs['cs'], regs['ip']) != (lay.cs, lay.ip):
            raise SystemExit(f'{p}: not at {lay.cs:04X}:{lay.ip:04X}')
        out.append((f'{lay.tag}/{lay.milestone}/{p.name}', ram, regs))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='chunk-') as d:
        for lay in LAYOUTS:
            binary = native_binary(Path(d), text, lay)
            for name, ram, regs in entries[lay.tag]:
                count += case(binary, ram, regs, True, name, lay)
            base = Synthetic(*next((ram, regs) for name, ram, regs in entries[lay.tag]), lay)
            handled, declined = synthetic_cases(base)
            for kind, cases in ((True, handled), (False, declined)):
                for label, kw in cases:
                    ram, regs = base.build(**kw)
                    count += case(binary, ram, regs, kind, f'{lay.tag}: {label}', lay)
    return count


def main() -> int:
    code_set()
    entries = {lay.tag: recorded(lay) for lay in LAYOUTS}
    text = SOURCE.read_text()
    print('chunk_copy:', check(text, entries), 'runs pass', flush=True)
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
