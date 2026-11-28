#!/usr/bin/env python3
"""The intro's sprite decoder native (annotations/hle.csv service sprite_decode,
FRONTEND 1B58:007A, src/runtime/compute_sprite.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to its resume
(the RETF at 1B58:00AB, +1750B), and the native in the 68k harness under both EMS
harness modes; compute_oracle.compare over all RAM, every register, the status
flags (stricter than the resume's liveness, which holds none), the code and VRAM
write-address sets and the video marks' coverage. A declined case must leave every
register, flag and byte untouched (d7 = 0); its only runtime calls may be the EMS
guard's (rt_ems_ds), which change no guest state, and an entry check declines
before any.

Entries: the recorded ones (tools/native_entries.py sprite FRONTEND.OVL+174DA
1,100,500,1000 --milestones m02i-intro-played; missing ones fail), and synthetic
sprites built on the first of them (its RAM holds the original code, the pointers
and the EMS mapping): plain and coded lines, drawn, clipped at either side, skipped
above the top or ended below the bottom (both ends' flags), runs and literals, a
first count 0, a line not drawn whose controls are skipped, the source across an
EMS page boundary and wrapping at FFFFh, the destination's offset wrapping and its
span ending at A0000h, and each decline.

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
from translator.irq import GAME_DS_SLOT  # noqa: E402
from translator.lower import DRVSEG, LOADSEG  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = ROOT / 'src/runtime/compute_sprite.s'
ENTRIES = ROOT / 'ref/dosbox/runs/native-sprite-m02i-intro-played/trace'
HITS = 4
CS = LOADSEG + 0x1B58
ENTRY, RESUME = (CS, 0x7A), (CS, 0xAB)
SEGD = LOADSEG + 0x3A07
POINTER = SEGD * 16 + 0x5DAA        # the destination's far pointer
HANDLED = 1                         # d7: the row's resume (+1750B)
DRV_DS_SLOT = (DRVSEG + GAME_DS_SLOT[1]) * 16 + GAME_DS_SLOT[2]

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('a literal one byte short', '.b:\tand.w\t#3,d5\n\tbeq.s\t.e\n\tsubq.w\t#1,d5\n.y:\tmove.b\t-(a0),-(a1)',
     '.b:\tand.w\t#3,d5\n\tbeq.s\t.e\n\tsubq.w\t#2,d5\n\tbmi.s\t.e\n.y:\tmove.b\t-(a0),-(a1)'),
    ('a run one byte short', '.b:\tand.w\t#3,d5\n\tbeq.s\t.e\n\tsubq.w\t#1,d5\n.y:\tmove.b\td0,-(a1)',
     '.b:\tand.w\t#3,d5\n\tbeq.s\t.e\n\tsubq.w\t#2,d5\n\tbmi.s\t.e\n.y:\tmove.b\td0,-(a1)'),
    ('the right clip one pixel wide', '\tblt\t.rs\\@\n\taddq.w\t#1,d0\n', '\tblt\t.rs\\@\n'),
    ('[bp-4] not left', '\tmove.w\tL_LSI(a5),5(a0)\t\t; [bp-4]\n', '\n'),
    ('the call\'s return word always', '\tbne.s\t.p\n\tmove.w\t#RETW', '\tbra.s\t.q\n\tmove.w\t#RETW'),
    ('the end\'s AF not computed', '\tmove.b\td7,G_AF(a6)\n', '\tclr.b\tG_AF(a6)\n'),
    ('the source unguarded', '\tjsr\trt_ems_ds\t\t; a3', '\tnop\t\t\t; a3'),
    ('an overshoot not declined', '\tIFEQ\t\\1\n\tcmp.w\td3,d1\n\tbhi\twalk_decline\n\tENDC\n\tsub.w\td1,d3\n\tGETB',
     '\tsub.w\td1,d3\n\tGETB'),
    ('the driver\'s DS not kept apart', '\tadd.l\t#$10000,d3\n\tAPART\td0,d1,d2,d3\n\tmove.l\tL_S(a5),d2', '\tmove.l\tL_S(a5),d2'),
    ('a decline after a write', 'walk_decline:\n', 'walk_decline:\n\tmovea.l\tL_HS(a5),a0\n\tclr.w\t1(a0)\n'),
)


def native_binary(work: Path, text: str) -> bytes:
    """The native's source as the build assembles it, on the test equates and the
    harness's stubs, after a two-line caller: d6 = CS, the hook's call."""
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', '\tjsr\trt_hle_sprite_decode',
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
        return got, word, writes, m.gread(0, D.X.RAM), info, harness
    finally:
        D.U.uc.uc_close(m.e.h)


def case(binary: bytes, ram, regs: dict, handled: bool | str, label: str) -> int:
    """One entry under both EMS modes; returns the runs checked. handled: True, False
    (declined at the entry checks) or 'walk' (declined by the first pass)."""
    expected = O.run(ram, regs, RESUME, limit=30_000_000) if handled is True else None
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info, harness = native(binary, ram, regs, mode)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (label, 'native stack')
        d7 = info['d7.l']
        if handled is not True:
            assert d7 == 0, (label, mode, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry, (label, 'flags changed', hex(word), hex(entry))
            assert not writes and after == bytes(ram), (label, 'memory changed')
            calls = {c[0] for c in info['ems']}
            if handled is False:
                assert not calls, (label, 'runtime called', info['ems'])
            else:
                assert calls <= {'rt_ems_ds'}, (label, 'runtime called', info['ems'])
            assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                       for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, \
                (label, mode, 'segment bases')
            count += 1
            continue
        assert d7 == HANDLED, (label, mode, 'declined or wrong resume', d7)
        got.update(cs=RESUME[0], ip=RESUME[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (label, mode, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                                  for k, v in expected['registers'].items()
                                                  if actual['registers'].get(k) != v},
                            first_difference(expected['ram'], after))
        assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                   for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, \
            (label, mode, 'segment bases')
        count += 1
    return count


def first_difference(a: bytes, b: bytes):
    for k in range(len(a)):
        if a[k] != b[k]:
            return f'RAM {k:05x}: {a[k]:02x} {b[k]:02x}'
    return None


def word(ram, linear):
    return ram[linear] | ram[linear + 1] << 8


def put(ram, linear, value):
    ram[linear] = value & 0xff
    ram[linear + 1] = value >> 8 & 0xff


def w16(v):
    return (v & 0xffff).to_bytes(2, 'little')


def plain(x, y, pixels):
    return w16(len(pixels) * 2) + w16(x) + w16(y) + bytes(pixels)


def coded(x, y, parts, length=None):
    """parts: ('run', value, n) or ('lit', bytes); length: the decoded length the
    count claims (default the parts')."""
    body, n = b'', 0
    for p in parts:
        if p[0] == 'run':
            body += bytes([(p[2] << 1) | 1, p[1]])
            n += p[2]
        else:
            body += bytes([len(p[1]) << 1]) + bytes(p[1])
            n += len(p[1])
    return w16((length if length is not None else n) * 2 + 1) + w16(x) + w16(y) + body


END = w16(0)


def pixels(n, seed):
    rng = random.Random(seed)
    return [rng.randrange(256) for _ in range(n)]


class Synthetic:
    """Cases on the first recorded entry: its arguments, the destination's pointer and
    the sprite replaced."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs
        sp = regs['sp']
        self.args = {k: word(ram, regs['ss'] * 16 + ((sp - 2 + k) & 0xffff))
                     for k in range(6, 0x18, 2)}
        self.dest = (word(ram, POINTER + 2), word(ram, POINTER))
        self.drv_ds = word(ram, DRV_DS_SLOT)   # the driver's DS: the IRQ0 footprint's class G

    def build(self, sprite, *, src=(0x7000, 0), dest=None, x=40, y=20, xmin=0, ymin=0,
              xmax=319, ymax=199, stride=320, regs=None, fill=None):
        ram = bytearray(self.ram)
        r = dict(self.regs, **(regs or {}))
        arg = lambda k: r['ss'] * 16 + ((r['sp'] - 2 + k) & 0xffff)
        for k, v in ((6, src[1]), (8, src[0]), (0xa, x), (0xc, y), (0xe, xmin), (0x10, ymin),
                     (0x12, xmax), (0x14, ymax), (0x16, stride)):
            put(ram, arg(k), v)
        dseg, doff = dest or self.dest
        put(ram, POINTER, doff)
        put(ram, POINTER + 2, dseg)
        for k, b in enumerate(sprite):
            ram[src[0] * 16 + ((src[1] + k) & 0xffff)] = b
        if fill:
            fill(ram)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def frame_segment(ram) -> int | None:
    """A frame segment whose first two pages are captured (mapped)."""
    for seg in range(0xE000, 0xEC01, 0x400):
        if O.memory_known(seg * 16, 0x8000, ram.captured_bytes, ram.holes):
            return seg
    return None


def synthetic_cases(base: Synthetic):
    ss, sp = base.regs['ss'], base.regs['sp']
    p = pixels
    two = plain(0, 0, p(9, 1)) + plain(3, 1, p(4, 2))
    code = coded(0, 2, [('run', 7, 5), ('lit', p(3, 3)), ('run', 9, 2), ('lit', p(6, 4))])
    handled = [
        ('plain lines', dict(sprite=two + END)),
        ('a plain line clipped left', dict(sprite=plain(-5, 0, p(12, 5)) + END, x=2, xmin=0)),
        ('a plain line clipped right', dict(sprite=plain(310, 0, p(16, 6)) + END, x=0)),
        ('a plain line clipped both sides', dict(sprite=plain(0, 0, p(40, 7)) + END, x=0,
                                                 xmin=10, xmax=20)),
        ('a plain line wholly left', dict(sprite=plain(0, 0, p(5, 8)) + two + END, x=0, xmin=10)),
        ('a plain line wholly right', dict(sprite=plain(330, 0, p(5, 8)) + two + END, x=0)),
        ('a coded line', dict(sprite=code + END)),
        ('coded lines clipped left', dict(sprite=code + code + END, x=-4, xmin=0)),
        ('a coded line clipped right', dict(sprite=code + END, x=310)),
        ('a coded line clipped both sides', dict(sprite=code + END, x=0, xmin=3, xmax=11)),
        ('a coded line wholly left', dict(sprite=code + two + END, x=-40, xmin=0)),
        ('a coded line wholly right', dict(sprite=code + two + END, x=400)),
        ('a coded then a plain line', dict(sprite=code + plain(1, 3, p(7, 9)) + END)),
        ('lines above the top skipped', dict(sprite=plain(0, 0, p(6, 10)) + code + plain(0, 9, p(5, 11)) + END,
                                             y=0, ymin=5)),
        ('every line above the top', dict(sprite=code + plain(0, 1, p(3, 12)) + END, y=0, ymin=50)),
        ('the end past the bottom', dict(sprite=two + plain(0, 30, p(4, 13)) + END, y=0, ymax=10)),
        ('the end past the bottom, y negative', dict(sprite=plain(0, -3, p(4, 13)) + END,
                                                     y=0, ymin=-10, ymax=-5)),
        ('the first line past the bottom (AF set)', dict(sprite=plain(0, 5, p(4, 14)) + END, y=100, ymax=91)),
        ('a first count 0', dict(sprite=END)),
        ('zero-length controls', dict(sprite=coded(0, 0, [('lit', []), ('run', 3, 0), ('lit', p(2, 15))]) + END)),
        ('a long run and literal', dict(sprite=coded(0, 0, [('run', 0x5a, 127), ('lit', p(127, 16))]) + END)),
        ('the destination offset wrapping', dict(sprite=two + END, dest=(0x9000, 0xFFF0), x=0, y=1)),
        ('the span ending at A0000h', dict(sprite=plain(0, 0, p(16, 17)) + END,
                                           dest=(0x9F00, 0x0FF0), x=0, y=0)),
        ('the source wrapping at FFFFh', dict(sprite=two + code + END, src=(0x7000, 0xFFF0))),
        ('stride 0', dict(sprite=two + code + END, stride=0)),
    ]
    seg = frame_segment(base.ram)
    if seg is not None:
        handled += [
            ('the source in the EMS frame', dict(sprite=two + code + END, src=(seg, 0x100))),
            ('the source across a frame page', dict(sprite=two + code + two + END, src=(seg, 0x3FF0))),
        ]
    declined = [
        ('DF set', dict(sprite=two + END, regs=dict(flags=0x7682))),
        ('TF set', dict(sprite=two + END, regs=dict(flags=0x7382))),
        ('SP below 18h', dict(sprite=two + END, regs=dict(sp=0x16))),
        ('SP above FFE8h', dict(sprite=two + END, regs=dict(sp=0xFFEA))),
        ('the destination over the scratch buffer', dict(sprite=two + END, dest=(SEGD + 0x800, 0))),
        ('the destination\'s window reaching the driver\'s DS', dict(sprite=two + END, dest=(base.drv_ds + 1, 0))),
        ('the destination over the stack', dict(sprite=two + END, dest=(0x3300, 0), regs=dict(sp=0x100))),
        ('the destination at A000h', dict(sprite=two + END, dest=(0xA000, 0))),
        ('the source window over the destination', dict(sprite=two + END, src=(base.dest[0] - 0x800, 0))),
        ('the source window over the scratch buffer', dict(sprite=two + END, src=(SEGD, 0x8000))),
        ('the source window over the stack', dict(sprite=two + END, src=(ss, (sp + 0x40) & 0xffff))),
    ]
    walk = [
        ('a run past its line', dict(sprite=coded(0, 0, [('run', 1, 4)], length=3) + END)),
        ('a literal past its line', dict(sprite=coded(0, 0, [('lit', p(4, 18))], length=3) + END)),
        ('a skipped control past its line', dict(sprite=coded(0, 0, [('run', 1, 4)], length=3) + END,
                                                 y=0, ymin=5)),
        ('a not drawn control past its line', dict(sprite=coded(0, 0, [('lit', p(4, 18))], length=3) + END,
                                                   x=400)),
        ('a coded line past the scratch buffer', dict(sprite=coded(0, 0, [('run', 1, 127)] * 5) + END,
                                                      regs=dict(sp=0x6000))),
        ('a span past A0000h', dict(sprite=plain(0, 0, p(17, 19)) + END, dest=(0x9F00, 0x0FF0), x=0, y=0)),
        ('a span past the offset FFFFh', dict(sprite=plain(0, 0, p(8, 20)) + END,
                                              dest=(0x9000, 0xFFFC), x=0, y=0)),
    ]
    return handled, declined, walk


def recorded():
    snaps = [ENTRIES / f'snap-entry{k}' for k in range(HITS)]
    missing = [s for s in snaps if not (s / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries (tools/native_entries.py sprite FRONTEND.OVL+174DA '
                         f'1,100,500,1000 --milestones m02i-intro-played): {missing}')
    out = []
    for s in snaps:
        ram, regs = O.load_entry(s)
        if (regs['cs'], regs['ip']) != ENTRY:
            raise SystemExit(f'{s}: not at 1B58:007A')
        out.append((s.name, ram, regs))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries, base: Synthetic) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='sprite-decode-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs in entries:
            count += case(binary, ram, regs, True, name)
        handled, declined, walk = synthetic_cases(base)
        for kind, cases in ((True, handled), (False, declined), ('walk', walk)):
            for label, kw in cases:
                ram, regs = base.build(**kw)
                count += case(binary, ram, regs, kind, label)
    return count


def main() -> int:
    code_set()
    entries = recorded()
    base = Synthetic(entries[0][1], entries[0][2])
    text = SOURCE.read_text()
    print('sprite decode:', check(text, entries, base), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), entries, base)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
