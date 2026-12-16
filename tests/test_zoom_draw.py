#!/usr/bin/env python3
"""The intro's bitmap zoomer's draw native (annotations/hle.csv service zoom_draw,
FRONTEND 1A9F:0172, src/runtime/compute_sprite.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to the resume
the native's rule takes (`exit_point`, a model of the draw): the RETF at 1A9F:0186
(+16A56, d7 1), or for a line whose checks fail the line loop's head 1A9F:017A
(d7 2, that visit of it); and the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM, every register, the code and VRAM
write-address sets and the video marks' coverage, and at the RETF the status
flags (at the loop head the next instruction sets them all). A declined case must
leave every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py zoom FRONTEND.OVL+16A42 1,10,30
--milestones m02i-intro-played; missing ones fail), and synthetic sprites and
tables built on the first of them (its RAM holds the original code, the pointers,
the EMS mapping and the zoomer's tables): plain and coded lines at counts 0, 1, 2
and 3 per column and row, rows skipped (plain and coded), a plain line of more
than 255 pixels (the REP's CX keeps the pixels' high byte), runs and literals
over zero columns, the source in and across an EMS frame page and wrapping at
FFFFh, the destination's extent ending at the offset 10000h and at A0000h, each
exit after each kind of line before it and on the first line (a row past 199, a
column past 519, the columns past CS:088Bh, a control of no pixels or past its
line, drawn or skipped, an extent past FFFFh or A0000h), and each decline.

--sabotage: plants in the native's source, each caught. --source FILE: another
copy of the native.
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
import test_sprite_decode as S  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.lower import LOADSEG  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = S.SOURCE
ENTRIES = ROOT / 'ref/dosbox/runs/native-zoom-m02i-intro-played/trace'
HITS = 3
CS = LOADSEG + 0x1A9F
ENTRY, RESUME, LINE = (CS, 0x172), (CS, 0x186), (CS, 0x17A)   # LINE: d7 2
D7 = {RESUME: 1, LINE: 2}
COLN, COLO, ROWN, ROWO = 0x274, 0x47C, 0x3B4, 0x6FC              # the zoomer's tables in CS
POINTER, DRV_DS_SLOT, SEGD = S.POINTER, S.DRV_DS_SLOT, S.SEGD
word, put, plain, coded, END, pixels = S.word, S.put, S.plain, S.coded, S.END, S.pixels

# plants: (name, the source text, its replacement); each must be caught
PLANTS = (
    ('the row\'s offset\'s high byte kept', '\tadd.w\tZ_Y(a5),d4\n\tlsl.w\t#8,d4\n',
     '\tadd.w\tZ_Y(a5),d4\n\tror.w\t#8,d4\n'),
    ('the column\'s offset not added', '\tTABW\td4,d3\n\tadd.w\td4,d5\n\tadd.w\tZ_X(a5),d5\n',
     '\tTABW\td4,d3\n\tadd.w\tZ_X(a5),d5\n'),
    ('the REP\'s CH ignored', '\tmove.w\td2,d0\n\tand.w\t#$ff00,d0\n\tor.w\td3,d0\n\tsubq.w\t#1,d0\n',
     '\tmove.w\td3,d0\n\tsubq.w\t#1,d0\n'),
    ('the span without the REP\'s CH', '\tmove.w\td4,d2\n\tand.w\t#$ff00,d2\n\tor.w\td2,d0\n', '\n'),
    ('a zero column\'s pixel not skipped', '.pz:\tmoveq\t#1,d0\n\tSKIP\td0\n', '.pz:\n'),
    ('a repeat not 320 bytes on', '.re:\tadd.w\t#320,Z_DIK(a5)', '.re:\tadd.w\t#319,Z_DIK(a5)'),
    ('the source not re-read per repeat', '\tmove.w\tZ_LSI(a5),d6\t\t; MOV SI,DX: the line again\n\tmoveq\t#0,d7\n', '\n'),
    ('the extent one repeat short', '\tsubq.w\t#1,d0\n\tmulu.w\t#320,d0\n', '\tsubq.w\t#2,d0\n\tmulu.w\t#320,d0\n'),
    ('a literal of no pixels not caught', '\tbeq\tzoom_fail\t\t; a literal: no pixels (its LOOP from 0), or past its line\n', '\n'),
    ('a skipped control past its line not caught', '.sr:\tcmp.w\td2,d0\n\tbhi\tzoom_fail\n', '.sr:\n'),
    ('a row past 199 not caught', '\tcmp.w\t#199,d4', '\tcmp.w\t#200,d4'),
    ('the far call\'s IP', '\tmove.w\t#$01cb,13(a2)', '\tmove.w\t#$01cc,13(a2)'),
    ('the skipped line\'s DX', '\tSKIP\td4\t\t\t; a plain line: ADD SI,CX\n\tmove.w\tZ_LX(a5),d2\n',
     '\tSKIP\td4\t\t\t; a plain line: ADD SI,CX\n\tmoveq\t#0,d2\n'),
    ('the last PUSH CX not left', '.pe:\tmove.w\t#1,21(a2)\t\t; the last PUSH CX\n', '.pe:\n'),
    ('the pushed DX', '\tmove.w\tZ_LSI(a5),19(a2)\n', '\n'),
    ('the line end\'s AL', '\tmove.w\tZ_AH(a5),d0\n\tclr.b\td0\n\tmove.w\td0,Z_AX(a5)\n\tmove.w\tZ_CNT(a5),d1\n',
     '\tmove.w\tZ_AH(a5),d0\n\tmove.w\td0,Z_AX(a5)\n\tmove.w\tZ_CNT(a5),d1\n'),
    ('the end\'s BP', '\tmove.w\t-1(a2),d5\n\teori.w\t#$7fff,d5\t\t; BP: POP BP\n',
     '\tmove.w\tZ_BP(a5),d5\n\teori.w\t#$7fff,d5\t\t; BP: POP BP\n'),
    ('the tables not kept apart', '\tadd.l\t#$88c,d3\n\tAPART\td0,d1,d2,d3\n', '\tadd.l\t#$88c,d3\n'),
    ('the stack not kept apart', '\tadd.l\t#$10,d3\n\tAPART\td0,d1,d2,d3\n', '\tadd.l\t#$10,d3\n'),
    ('a line exit\'s DI', '\tmove.w\tZ_HDI(a5),d7\n\tmovea.l\tLOC+28(a5),a2', '\tmove.w\tZ_LDI(a5),d7\n\tmovea.l\tLOC+28(a5),a2'),
    ('the contiguous repeat starts at the next line', '.repeat:\n\tmovea.l\ta3,a0', '.repeat:\n\tnop'),
    ('the contiguous repeat uses the wrong stride', '\tlea\t-320(a2),a2', '\tlea\t-319(a2),a2'),
    ('the contiguous literal skips no source byte', '.literal_skip:\n\tsubq.l\t#1,a0', '.literal_skip:\n\tnop'),
    ('the contiguous line leaves the wrong last DI', '\tsub.w\t#320,d5\n\tmove.w\td5,13(a2)',
     '\tmove.w\td5,13(a2)'),
    ('the contiguous line loses the high part of REP CX', '\tand.w\t#$ff00,d0\n\tor.w\td0,d3',
     '\tmoveq\t#0,d0\n\tor.w\td0,d3'),
)


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', '\tjsr\trt_hle_zoom_draw',
            '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'native.bin')


def exit_point(ram, regs):
    """The native's rule from the entry's sprite, arguments and tables: None (the
    RETF) or (LINE, k), the k-th visit (from 0) of the line loop's head."""
    ss16, bp = regs['ss'] * 16, regs['bp']
    arg = lambda k: word(ram, ss16 + ((bp + k) & 0xffff))
    seg, pos, x0, y0 = arg(8), [arg(6)], arg(0xa), arg(0xc)
    cs16 = regs['cs'] * 16
    tb = lambda off: ram[cs16 + (off & 0xffff)]
    tw = lambda off: tb(off) | tb(off + 1) << 8
    di0, es = word(ram, POINTER), word(ram, POINTER + 2)
    olim = min(0xA0000 - es * 16, 0x10000)

    def byte():
        b = ram[seg * 16 + (pos[0] & 0xffff)]
        pos[0] += 1
        return b

    def wrd():
        lo = byte()
        return lo | byte() << 8

    line = 0
    while True:
        cx = wrd()
        if not cx:
            return None
        dx, bx = wrd(), wrd()
        if bx > 199 or dx > 519:
            return LINE, line
        low = (tw(ROWO + 2 * bx) + y0) & 0xff
        di = (di0 + low * 320 + tw(COLO + 2 * dx) + x0) & 0xffff
        reps, n = tb(ROWN + bx), cx >> 1
        if not reps:
            if cx & 1:
                left = n
                while left:
                    c = byte()
                    if c >> 1 > left:
                        return LINE, line
                    left -= c >> 1
                    pos[0] += 1 if c & 1 else c >> 1
            else:
                pos[0] += n
            line += 1
            continue
        if COLN + dx + n > 0x88C:
            return LINE, line
        col, span = COLN + dx, 0
        if cx & 1 == 0:
            for i in range(n):
                c = tb(col + i)
                span += ((n - i) & 0xff00 | c) if c else 0
            pos[0] += n
        else:
            left = n
            while left:
                c = byte()
                k = c >> 1
                if not k or k > left:
                    return LINE, line
                left -= k
                span += sum(tb(col + j) for j in range(k))
                col += k
                pos[0] += 1 if c & 1 else k
        if di + 320 * (reps - 1) + span > olim:
            return LINE, line
        line += 1


def original(ram, regs, label, want):
    stop, passes = exit_point(ram, regs) or (RESUME, 0)
    skip = {LINE: 1 << 30, stop: passes}
    expected = O.run(ram, regs, RESUME, limit=60_000_000, returns=(LINE,), skip=skip)
    assert tuple(expected.get('at', RESUME)) == stop, (label, 'the original stopped at', expected.get('at'))
    if want is not None:
        assert D7[stop] == want, (label, 'the rule resumes with', D7[stop], 'not', want)
    return stop, expected


def case(binary: bytes, ram, regs: dict, label: str, reference) -> int:
    count = 0
    for mode in ('live', 'store'):
        got, word_, writes, after, info, harness = S.native(binary, ram, regs, mode)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (label, 'native stack')
        d7 = info['d7.l']
        bases = {a: D.TOP - got[s] * 16 - 0x7fff for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
        if reference is None:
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
        stop, expected = reference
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
    """Cases on the first recorded entry: its arguments, the destination's pointer,
    the sprite and (cols, rows: counts per source column and row, offsets their
    prefix sums) the tables replaced."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs
        self.dest = (word(ram, POINTER + 2), word(ram, POINTER))
        self.drv_ds = word(ram, DRV_DS_SLOT)

    def build(self, sprite, *, src=(0x7000, 0), dest=None, x=0, y=0, cols=None, rows=None,
              regs=None):
        ram = bytearray(self.ram)
        r = dict(self.regs, **(regs or {}))
        arg = lambda k: r['ss'] * 16 + ((r['bp'] + k) & 0xffff)
        for k, v in ((6, src[1]), (8, src[0]), (0xa, x), (0xc, y)):
            put(ram, arg(k), v)
        dseg, doff = dest or self.dest
        put(ram, POINTER, doff)
        put(ram, POINTER + 2, dseg)
        cs16 = CS * 16
        for counts, nb, ob, size in ((cols, COLN, COLO, 320), (rows, ROWN, ROWO, 200)):
            if counts is None:
                continue
            counts = (list(counts) + [1] * size)[:size]
            at = 0
            for k, c in enumerate(counts):
                ram[cs16 + nb + k] = c
                put(ram, cs16 + ob + 2 * k, at)
                at += c
        for k, b in enumerate(sprite):
            ram[src[0] * 16 + ((src[1] + k) & 0xffff)] = b
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(base: Synthetic):
    ss, bp = base.regs['ss'], base.regs['bp']
    p = pixels
    rng = random.Random(5)
    ones, twos = [1] * 320, [2] * 320
    mixed = [rng.choice((0, 1, 1, 2, 3)) for _ in range(320)]
    rmixed = [rng.choice((0, 1, 1, 2, 3)) for _ in range(200)]
    two = plain(0, 0, p(9, 1)) + plain(3, 1, p(4, 2))
    code = coded(2, 2, [('run', 7, 5), ('lit', p(3, 3)), ('run', 9, 2), ('lit', p(6, 4))])
    handled = [
        ('plain lines, counts 1', dict(sprite=two + END, cols=ones, rows=[1] * 200)),
        ('plain lines, counts 2', dict(sprite=two + END, cols=twos, rows=[2] * 200)),
        ('plain lines, mixed counts', dict(sprite=two + plain(5, 7, p(40, 5)) + END, cols=mixed, rows=rmixed)),
        ('a coded line, counts 1', dict(sprite=code + END, cols=ones, rows=[1] * 200)),
        ('coded lines, mixed counts', dict(sprite=code + coded(0, 9, [('lit', p(20, 6)), ('run', 3, 30)]) + END,
                                           cols=mixed, rows=rmixed)),
        ('a coded then a plain line', dict(sprite=code + plain(1, 3, p(7, 9)) + END, cols=mixed, rows=rmixed)),
        ('rows skipped', dict(sprite=two + code + plain(0, 4, p(5, 10)) + END, cols=mixed,
                              rows=[0, 2, 0, 1, 3] + [1] * 195)),
        ('a skipped plain line last (DX its x)', dict(sprite=two + plain(5, 2, p(4, 38)) + END,
                                                      cols=ones, rows=[1, 1, 0] + [1] * 197)),
        ('three repeats', dict(sprite=code + two + END, cols=twos, rows=[3] * 200)),
        ('a plain line of 300 pixels (the REP\'s CH)', dict(sprite=plain(0, 0, p(300, 11)) + END,
                                                           cols=[1, 0, 2] * 107, rows=[1] * 200)),
        ('columns of count 0 under runs and literals', dict(
            sprite=coded(0, 0, [('run', 4, 6), ('lit', p(6, 12))]) + END, cols=[0, 1] * 160, rows=[1] * 200)),
        ('a first count 0', dict(sprite=END)),
        ('the recorded tables', dict(sprite=two + code + END)),
        ('negative offsets', dict(sprite=two + code + END, x=-3, y=-1, cols=ones, rows=[1] * 200)),
        ('the extent ending at the offset 10000h', dict(sprite=plain(0, 0, p(16, 13)) + END,
                                                        dest=(0x8000, 0xFFF0), cols=ones, rows=[1] * 200)),
        ('the extent ending at A0000h', dict(sprite=plain(0, 0, p(16, 14)) + END,
                                             dest=(0x9F00, 0x0FF0), cols=ones, rows=[1] * 200)),
        ('the source wrapping at FFFFh', dict(sprite=two + code + END, src=(0x7000, 0xFFF0),
                                              cols=mixed, rows=rmixed)),
        ('a wide plain repeat splits across the source wrap', dict(
            sprite=plain(0, 0, p(300, 41)) + END, src=(0x7000, 0xFFF0),
            cols=[1, 0, 2] * 107, rows=[2] * 200)),
    ]
    seg = S.frame_segment(base.ram)
    if seg is not None:
        handled += [
            ('the source in the EMS frame', dict(sprite=two + code + END, src=(seg, 0x100), cols=mixed, rows=rmixed)),
            ('the source across a frame page', dict(sprite=two + code + two + END, src=(seg, 0x3FF0),
                                                    cols=twos, rows=[2] * 200)),
        ]
    declined = [
        ('DF set', dict(sprite=two + END, regs=dict(flags=0x7682))),
        ('TF set', dict(sprite=two + END, regs=dict(flags=0x7382))),
        ('DS not DGROUP', dict(sprite=two + END, regs=dict(ds=0x1234))),
        ('SP not BP - 8', dict(sprite=two + END, regs=dict(sp=(base.regs['bp'] - 10) & 0xffff))),
        ('BP below 16h', dict(sprite=two + END, regs=dict(bp=0x14, sp=0x0C))),
        ('the destination at A000h', dict(sprite=two + END, dest=(0xA000, 0))),
        ('the destination over the tables', dict(sprite=two + END, dest=(CS, 0))),
        ('the destination\'s window reaching the driver\'s DS', dict(sprite=two + END, dest=(base.drv_ds + 1, 0))),
        ('the destination over the stack', dict(sprite=two + END, dest=(ss + (bp >> 4) - 0xC00, 0))),       # the window short of the driver's DS
        ('the source window over the destination', dict(sprite=two + END, src=(base.dest[0] - 0x800, 0))),
        ('the source window over the stack', dict(sprite=two + END, src=(ss, (bp + 0x40) & 0xffff))),
    ]
    far = plain(0, 199, p(16, 19))              # row 199 at 198 * 320: from 0878h, offset FFF8h
    before = [
        ('a plain line', plain(0, 0, p(9, 21))),
        ('a coded line', coded(1, 0, [('lit', p(3, 25)), ('run', 0x4c, 3)])),
        ('a skipped plain line', plain(0, 2, p(5, 22))),
        ('a skipped coded line', coded(0, 2, [('run', 1, 3), ('lit', p(2, 23))])),
    ]
    rows3 = [1, 1, 0] + [1] * 197
    exits = [
        ('a row past 199 on the first line', dict(sprite=plain(0, 200, p(4, 30)) + END, cols=ones, rows=rows3), 2),
        ('a column past 519', dict(sprite=two + plain(520, 0, p(4, 31)) + END, cols=ones, rows=rows3), 2),
        ('the columns past CS:088Bh', dict(sprite=two + plain(500, 1, p(1100, 32)) + END, cols=ones, rows=rows3), 2),
        ('a literal of no pixels', dict(sprite=two + coded(0, 1, [('lit', []), ('lit', p(2, 33))]) + END,
                                        cols=ones, rows=rows3), 2),
        ('a run of no pixels', dict(sprite=coded(0, 1, [('run', 5, 0), ('lit', p(2, 34))]) + END,
                                    cols=ones, rows=rows3), 2),
        ('a run past its line', dict(sprite=coded(0, 0, [('run', 1, 4)], length=3) + END,
                                     cols=ones, rows=rows3), 2),
        ('a skipped control past its line', dict(sprite=two + coded(0, 2, [('lit', p(4, 35))], length=3) + END,
                                                 cols=ones, rows=rows3), 2),
        ('a plain line of 300 pixels, its REP counts past the offset FFFFh', dict(
            sprite=plain(0, 0, p(300, 37)) + END, dest=(0x8000, 0xFC18), cols=[1, 0, 2] * 107,
            rows=[1] * 200), 2),
        ('a skipped run past its line', dict(sprite=two + coded(0, 2, [('run', 1, 4)], length=3) + END,
                                             cols=ones, rows=rows3), 2),
        ('an extent past A0000h', dict(sprite=plain(0, 0, p(17, 36)) + END, dest=(0x9F00, 0x0FF0),
                                       cols=ones, rows=rows3), 2),
    ]
    for what, line in before:
        exits += [(f'{what}, then an extent past the offset FFFFh', dict(
            sprite=line + far + END, dest=(0x8000, 0x0878), cols=ones, rows=rows3), 2)]
    if seg is not None:
        exits += [('a control past its line, the source across a frame page', dict(
            sprite=two + code + coded(0, 3, [('run', 3, 2), ('lit', p(3, 40))], length=4) + END,
            src=(seg, 0x3FF0), cols=ones, rows=[1] * 200), 2)]
    return handled + exits, declined


def recorded():
    snaps = [ENTRIES / f'snap-entry{k}' for k in range(HITS)]
    missing = [s for s in snaps if not (s / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries (tools/native_entries.py zoom FRONTEND.OVL+16A42 '
                         f'1,10,30 --milestones m02i-intro-played): {missing}')
    out = []
    for s in snaps:
        ram, regs = O.load_entry(s)
        if (regs['cs'], regs['ip']) != ENTRY:
            raise SystemExit(f'{s}: not at 1A9F:0172')
        out.append((s.name, ram, regs))
    return out


def cases(entries, base: Synthetic):
    for label, ram, regs in entries:
        yield ram, regs, label, original(ram, regs, label, None)
    handled, declined = synthetic_cases(base)
    for label, kw, *want in handled:
        ram, regs = base.build(**kw)
        yield ram, regs, label, original(ram, regs, label, want[0] if want else None)
    for label, kw in declined:
        ram, regs = base.build(**kw)
        yield ram, regs, label, None


def check(text: str, fixtures) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='zoom-draw-') as d:
        binary = native_binary(Path(d), text)
        for ram, regs, label, reference in fixtures:
            count += case(binary, ram, regs, label, reference)
    return count


def main() -> int:
    S.code_set()
    entries = recorded()
    base = Synthetic(entries[0][1], entries[0][2])
    source = Path(sys.argv[sys.argv.index('--source') + 1]) if '--source' in sys.argv else SOURCE
    text = source.read_text()
    # Every plant sees the same original results as the unmodified native.
    fixtures = list(cases(entries, base)) if '--sabotage' in sys.argv else cases(entries, base)
    print('zoom draw:', check(text, fixtures), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), fixtures)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
