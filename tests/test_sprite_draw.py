#!/usr/bin/env python3
"""The intro's unclipped sprite draw native (annotations/hle.csv service
sprite_draw, FRONTEND 1B58:000D, src/runtime/compute_sprite.s) against the
original x86.

Each case: the original under tools/compute_oracle.py from the entry to the resume
the native's rule takes (`exit_point`, a model of the sprite's walk): the RETF at
1B58:0079 (+174D9, d7 1), or for a line whose destination span fails its check
the line loop's head 1B58:0022 (d7 2, that visit of it), for a control past its
line's bytes the control loop's head 1B58:004C (d7 3); and the native in the 68k
harness under both EMS harness modes; compute_oracle.compare over all RAM, every
register, the code and VRAM write-address sets and the video marks' coverage, and
at the RETF the status flags (at the loop heads the next instruction sets them
all). A declined case (the entry's checks) must leave every register, flag and
byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py sdraw FRONTEND.OVL+1746D
1,20,100,400 --milestones m02i-intro-played; missing ones fail), and synthetic
sprites built on the first of them (its RAM holds the original code, the pointer
and the EMS mapping): plain and coded lines, runs and literals, zero-length
controls and lines, a first count 0, a product past FFFFh (DX), negative
positions, stride 0, the source in and across an EMS frame page and wrapping at
FFFFh, the destination's offset wrapping and its span ending at the offset 10000h
and at A0000h, each exit after each kind of line before it and on the first line,
and each decline.

--sabotage: plants in the native's source, each caught. --source FILE: another
copy of the native.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
import m68k_diff as D  # noqa: E402
import test_sprite_decode as S  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = S.SOURCE
ENTRIES = ROOT / 'ref/dosbox/runs/native-sdraw-m02i-intro-played/trace'
HITS = 4
CS = S.CS
ENTRY, RESUME = (CS, 0x0D), (CS, 0x79)
LINE, CTRL = (CS, 0x22), (CS, 0x4C)     # root loop heads: d7 2 and 3
D7 = {RESUME: 1, LINE: 2, CTRL: 3}
POINTER, DRV_DS_SLOT = S.POINTER, S.DRV_DS_SLOT
word, put, plain, coded, END, pixels = S.word, S.put, S.plain, S.coded, S.END, S.pixels

# plants: (name, the source text, its replacement); each must be caught
PLANTS = (
    ('a sprite terminator clobbers CX', '\tmove.w\tD_HCX(a5),d1\t\t; the terminator only changes AX\n',
     '\tmoveq\t#0,d1\n'),
    ('a span check one byte late', '\tcmp.l\tD_OLIM(a5),d0\n\tbhi\tdraw_line_fail',
     '\tcmp.l\tD_OLIM(a5),d0\n\tbcc\tdraw_line_fail'),
    ('a line head\'s AX not kept', '\tmove.w\tD_AX(a5),D_HAX(a5)\n', '\n'),
    ('DX not the product\'s high word', '\tswap\td2\t\t\t; DX\n', '\tmoveq\t#0,d2\n'),
    ('a run\'s AH not set', '\tmove.b\td4,D_AX(a5)\n\tmove.b\td4,D_AX+1(a5)\n\tCENSUS_PACKET',
     '\tmove.b\td4,D_AX+1(a5)\n\tCENSUS_PACKET'),
    ('a literal\'s AL not set', '\tmove.b\td4,D_AX+1(a5)\t\t; AL: the control\n', '\n'),
    ('a run past its line not caught', '.kr:\tcmp.w\td3,d0\t\t\t; a run\n\tbhi\tdraw_ctrl_fail\n', '.kr:\n'),
    ('a literal past its line not caught', '\tcmp.w\td3,d0\t\t\t; a literal\n\tbhi\tdraw_ctrl_fail\n', '\n'),
    ('the control head\'s SI past the control', '\tsubq.w\t#1,d6\n\tmove.w\td6,D_RSI(a5)', '\tmove.w\td6,D_RSI(a5)'),
    ('the destination\'s offset word not left', '\tmove.w\tD_DI0(a5),9(a0)\t\t; PUSH DI: the destination\'s offset\n', '\n'),
    ('the source unguarded', '\tjsr\trt_ems_ds\t\t; a3', '\tnop\t\t\t; a3'),
    ('the driver\'s DS not kept apart', '\tadd.l\t#$10000,d3\n\tAPART\td0,d1,d2,d3\n\tmove.l\tD_S(a5),d2',
     '\tmove.l\tD_S(a5),d2'),
    ('the stack not kept apart', '\tadd.l\t#$1a,d3\n\tAPART\td0,d1,d2,d3\t\t; the stack words', '\tadd.l\t#$1a,d3'),
    ('CX at the end not kept', '\tand.l\t#$ffff,d1\t\t; CX\n\tand.l\t#$ffff,d2\t\t; DX\n\tand.l\t#$ffff,d3\t\t; BX\n\tlea\tLOC(a5),sp',
     '\tmoveq\t#0,d1\n\tand.l\t#$ffff,d2\t\t; DX\n\tand.l\t#$ffff,d3\t\t; BX\n\tlea\tLOC(a5),sp'),
    ('the line exit\'s DI one past', '\tmove.w\tD_HDI(a5),D_RDI(a5)\n',
     '\tmove.w\tD_HDI(a5),D_RDI(a5)\n\taddq.w\t#1,D_RDI(a5)\n'),
    ('a coded line\'s DI one short', '\tsub.l\ta1,d5\n\taddq.l\t#1,d5\n', '\tsub.l\ta1,d5\n'),
    ('the first AX not DGROUP', '\tmove.w\t#SEGD,D_AX(a5)', '\tmove.w\t#SEGD+1,D_AX(a5)'),
)


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', '\tjsr\trt_hle_sprite_draw',
            '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'native.bin')


def exit_point(ram, regs):
    """The native's rule from the entry's sprite and arguments: None (the RETF) or
    (LINE, k) / (CTRL, k): the k-th visit (from 0) of that loop head. Its checks: a
    line's destination span (offset [5DAAh] + y * stride + x, its bytes) past
    min(A0000h - ES * 16, 10000h); a control past the bytes its line has left."""
    ss16, sp = regs['ss'] * 16, regs['sp']
    arg = lambda k: word(ram, ss16 + ((sp - 2 + k) & 0xffff))
    x0, y0, stride = arg(0xa), arg(0xc), arg(0xe)
    seg, pos = arg(8), [arg(6)]
    di0, es = word(ram, POINTER), word(ram, POINTER + 2)
    olim = min(0xA0000 - es * 16, 0x10000)

    def byte(peek=False):
        b = ram[seg * 16 + (pos[0] & 0xffff)]
        if not peek:
            pos[0] += 1
        return b

    def wrd():
        lo = byte()
        return lo | byte() << 8

    line, ctrl = 0, 0
    while True:
        cx = wrd()
        if not cx:
            return None
        bx, ax = (wrd() + x0) & 0xffff, (wrd() + y0) & 0xffff
        di = (di0 + ax * stride + bx) & 0xffff
        n = cx >> 1
        if cx & 1 == 0:
            if di + n > olim:
                return LINE, line
            pos[0] += n
        else:
            if n and di + n > olim:
                return LINE, line
            left = n
            while left:
                c = byte(peek=True)
                if c >> 1 > left:
                    return CTRL, ctrl
                ctrl += 1
                byte()
                left -= c >> 1
                pos[0] += 1 if c & 1 else c >> 1
            ctrl += 1
        line += 1


def case(binary: bytes, ram, regs: dict, handled: bool, label: str, want=None) -> int:
    if handled:
        stop, passes = exit_point(ram, regs) or (RESUME, 0)
        skip = {LINE: 1 << 30, CTRL: 1 << 30, stop: passes}
        expected = O.run(ram, regs, RESUME, limit=30_000_000, returns=(LINE, CTRL), skip=skip)
        assert tuple(expected.get('at', RESUME)) == stop, (label, 'the original stopped at', expected.get('at'))
        if want is not None:
            assert D7[stop] == want, (label, 'the rule resumes with', D7[stop], 'not', want)
    count = 0
    for mode in ('live', 'store'):
        got, word_, writes, after, info, harness = S.native(binary, ram, regs, mode)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (label, 'native stack')
        d7 = info['d7.l']
        bases = {a: D.TOP - got[s] * 16 - 0x7fff for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
        if not handled:
            assert d7 == 0, (label, mode, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word_ == entry, (label, 'flags changed', hex(word_), hex(entry))
            assert not writes and after == bytes(ram), (label, 'memory changed')
            assert not info['ems'], (label, 'runtime called', info['ems'])
            assert info['segbase'] == bases, (label, mode, 'segment bases')
            count += 1
            continue
        assert d7 == D7[stop], (label, mode, 'declined or wrong resume', d7, 'the rule', D7[stop])
        got.update(cs=stop[0], ip=stop[1])
        actual = dict(registers=got, flags=word_, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS if stop == RESUME else (), S.CODE)
        assert not errors, (label, mode, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                                  for k, v in expected['registers'].items()
                                                  if actual['registers'].get(k) != v},
                            S.first_difference(expected['ram'], after))
        assert info['segbase'] == bases, (label, mode, 'segment bases')
        count += 1
    return count


class Synthetic:
    """Cases on the first recorded entry: its arguments, the destination's pointer and
    the sprite replaced."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs
        self.dest = (word(ram, POINTER + 2), word(ram, POINTER))
        self.drv_ds = word(ram, DRV_DS_SLOT)

    def build(self, sprite, *, src=(0x7000, 0), dest=None, x=40, y=20, stride=320, regs=None):
        ram = bytearray(self.ram)
        r = dict(self.regs, **(regs or {}))
        arg = lambda k: r['ss'] * 16 + ((r['sp'] - 2 + k) & 0xffff)
        for k, v in ((6, src[1]), (8, src[0]), (0xa, x), (0xc, y), (0xe, stride)):
            put(ram, arg(k), v)
        dseg, doff = dest or self.dest
        put(ram, POINTER, doff)
        put(ram, POINTER + 2, dseg)
        for k, b in enumerate(sprite):
            ram[src[0] * 16 + ((src[1] + k) & 0xffff)] = b
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(base: Synthetic):
    ss, sp = base.regs['ss'], base.regs['sp']
    p = pixels
    two = plain(0, 0, p(9, 1)) + plain(3, 1, p(4, 2))
    code = coded(0, 2, [('run', 7, 5), ('lit', p(3, 3)), ('run', 9, 2), ('lit', p(6, 4))])
    short = coded(0, 0, [('lit', p(3, 3)), ('run', 0x22, 1), ('lit', p(2, 4)),
                          ('run', 0x81, 2), ('lit', p(1, 5)), ('run', 0x64, 3)])
    handled = [
        ('plain lines', dict(sprite=two + END)),
        ('a coded line', dict(sprite=code + END)),
        ('each short literal and repeat size', dict(sprite=short + END)),
        ('a coded then a plain line', dict(sprite=code + plain(1, 3, p(7, 9)) + END)),
        ('a plain then a coded line', dict(sprite=two + code + END)),
        ('zero-length controls', dict(sprite=coded(0, 0, [('lit', []), ('run', 3, 0), ('lit', p(2, 15))]) + END)),
        ('a coded line of length 0', dict(sprite=coded(0, 0, []) + two + END)),
        ('a coded line of length 0 last', dict(sprite=two + coded(0, 0, []) + END)),
        ('a long run and literal', dict(sprite=coded(0, 0, [('run', 0x5a, 127), ('lit', p(127, 16))]) + END)),
        ('a long plain line', dict(sprite=plain(0, 0, p(301, 41)) + END, x=0)),
        ('a first count 0', dict(sprite=END)),
        ('a product past FFFFh', dict(sprite=two + END, dest=(0x2000, 0), y=250, x=0)),
        ('negative positions', dict(sprite=plain(-30, -2, p(5, 42)) + code + END, x=10, y=5)),
        ('stride 0', dict(sprite=two + code + END, stride=0)),
        ('the destination offset wrapping', dict(sprite=two + END, dest=(0x9000, 0xFFF0), x=0, y=1)),
        ('the span ending at the offset 10000h', dict(sprite=plain(0, 0, p(16, 43)) + END,
                                                      dest=(0x8000, 0xFFF0), x=0, y=0)),
        ('a coded span ending at the offset 10000h', dict(sprite=coded(0, 0, [('run', 4, 6), ('lit', p(10, 44))]) + END,
                                                          dest=(0x8000, 0xFFF0), x=0, y=0)),
        ('the span ending at A0000h', dict(sprite=plain(0, 0, p(16, 17)) + END,
                                           dest=(0x9F00, 0x0FF0), x=0, y=0)),
        ('the source wrapping at FFFFh', dict(sprite=two + code + END, src=(0x7000, 0xFFF0))),
    ]
    seg = S.frame_segment(base.ram)
    if seg is not None:
        handled += [
            ('the source in the EMS frame', dict(sprite=two + code + END, src=(seg, 0x100))),
            ('the source across a frame page', dict(sprite=two + code + two + END, src=(seg, 0x3FF0))),
            ('a short literal split by a frame page', dict(sprite=short + END, src=(seg, 0x3ff8))),
        ]
    declined = [
        ('DF set', dict(sprite=two + END, regs=dict(flags=0x7682))),
        ('TF set', dict(sprite=two + END, regs=dict(flags=0x7382))),
        ('SP below 0Ah', dict(sprite=two + END, regs=dict(sp=0x8))),
        ('SP above FFF0h', dict(sprite=two + END, regs=dict(sp=0xFFF2))),
        ('the destination\'s window reaching the driver\'s DS', dict(sprite=two + END, dest=(base.drv_ds + 1, 0))),
        ('the destination over the stack', dict(sprite=two + END, dest=(0x3300, 0), regs=dict(sp=0x100))),
        ('the destination at A000h', dict(sprite=two + END, dest=(0xA000, 0))),
        ('the source window over the destination', dict(sprite=two + END, src=(base.dest[0] - 0x800, 0))),
        ('the source window over the stack', dict(sprite=two + END, src=(ss, (sp + 0x40) & 0xffff))),
    ]
    # the exits: a span past its window (1B58:0022, d7 2), a control past its line
    # (1B58:004C, d7 3), after each kind of line before it
    bad_span = plain(208, 204, p(16, 19))           # x 40: offset FFF8h, past FFFFh at dest 9000h:0
    before = [
        ('a plain line', plain(0, 0, p(9, 21))),
        ('a coded line ending in a run', coded(1, 0, [('lit', p(3, 25)), ('run', 0x4c, 3)])),
        ('a coded line ending in a literal', coded(1, 0, [('run', 0x4c, 3), ('lit', p(3, 26))])),
        ('a coded line of literals', coded(1, 0, [('lit', p(4, 27))])),
        ('a coded line of length 0', coded(1, 0, [])),
    ]
    exits = [
        ('a span past the offset FFFFh on the first line', dict(sprite=bad_span + END, dest=(0x9000, 0), y=0), 2),
        ('a coded span past the offset FFFFh on the first line', dict(
            sprite=coded(208, 204, [('run', 3, 16)]) + END, dest=(0x9000, 0), y=0), 2),
        ('a span past A0000h on the first line', dict(sprite=plain(0, 0, p(17, 19)) + END,
                                                       dest=(0x9F00, 0x0FF0), x=0, y=0), 2),
        ('a run past its line', dict(sprite=coded(0, 0, [('run', 1, 4)], length=3) + END), 3),
        ('a literal past its line', dict(sprite=coded(0, 0, [('lit', p(4, 18))], length=3) + END), 3),
    ]
    for what, line in before:
        exits += [
            (f'{what}, then a span past the offset FFFFh', dict(sprite=line + bad_span + END,
                                                                dest=(0x9000, 0), y=0), 2),
            (f'{what}, then a control past its line', dict(
                sprite=line + coded(0, 1, [('run', 9, 2), ('lit', p(3, 30))], length=4) + END), 3),
        ]
    exits += [
        ('a control past its line after a run', dict(sprite=coded(0, 0, [('run', 7, 2), ('run', 1, 4)],
                                                                    length=5) + END), 3),
        ('a control past its line after a literal', dict(sprite=coded(0, 0, [('lit', p(2, 31)), ('lit', p(4, 32))],
                                                                        length=5) + END), 3),
        ('a control past its line on the third line', dict(
            sprite=code + plain(0, 1, p(5, 34)) + coded(0, 2, [('lit', p(3, 35))], length=2) + END), 3),
    ]
    if seg is not None:
        exits += [('a control past its line, the source across a frame page', dict(
            sprite=two + code + coded(0, 3, [('run', 3, 2), ('lit', p(3, 40))], length=4) + END,
            src=(seg, 0x3FF0)), 3)]
    return handled + exits, declined


def recorded():
    snaps = [ENTRIES / f'snap-entry{k}' for k in range(HITS)]
    missing = [s for s in snaps if not (s / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries (tools/native_entries.py sdraw FRONTEND.OVL+1746D '
                         f'1,20,100,400 --milestones m02i-intro-played): {missing}')
    out = []
    for s in snaps:
        ram, regs = O.load_entry(s)
        if (regs['cs'], regs['ip']) != ENTRY:
            raise SystemExit(f'{s}: not at 1B58:000D')
        out.append((s.name, ram, regs))
    return out


def check(text: str, entries, base: Synthetic) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='sprite-draw-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs in entries:
            count += case(binary, ram, regs, True, name)
        handled, declined = synthetic_cases(base)
        for kind, cases in ((True, handled), (False, declined)):
            for label, kw, *want in cases:
                ram, regs = base.build(**kw)
                count += case(binary, ram, regs, kind, label, *want)
    return count


def main() -> int:
    S.code_set()
    entries = recorded()
    base = Synthetic(entries[0][1], entries[0][2])
    source = Path(sys.argv[sys.argv.index('--source') + 1]) if '--source' in sys.argv else SOURCE
    text = source.read_text()
    print('sprite draw:', check(text, entries, base), 'runs pass', flush=True)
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
