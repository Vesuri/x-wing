#!/usr/bin/env python3
"""The screen compare-and-copy native (annotations/hle.csv service screen_compare,
FRONTEND 1A5E:0119, src/runtime/compute_screen.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to the
rectangle's RETF (+16685 for strided rows, +166B2 for full width), and the
native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the status flags (stricter
than the resume's liveness, which holds none), the code and VRAM write-address
sets and the video marks' coverage. A declined case must leave every register,
flag, byte and the runtime untouched (d7 = 0, no runtime call).

Entries: the recorded full-width and strided calls (docs/perf-method.md), and synthetic
cases built on the first of them (its RAM holds the original code, CS:[4] and
the EMS mapping): no word differs, every word differs, only the first or the last
word, one word in either half of a long, the copy across an EMS page boundary,
the largest height, the screen at both ends of its window, and each decline.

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

SOURCE = ROOT / 'src/runtime/compute_screen.s'
ENTRIES = ROOT / 'ref/dosbox/runs/native-ccopy-m02i-intro-played/trace'
STRIDED = ROOT / 'ref/dosbox/runs/native-ccopy-strided-m02i-intro-played/trace'
CS = LOADSEG + 0x1A5E
RETURNS = {1: (CS, 0x1C5), 2: (CS, 0x1F2)}
POINTER = (LOADSEG + 0x3A07) * 16 + 0x5DAA     # the source's far pointer

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('full-width row ends one long early', '\tmoveq\t#79,d1', '\tmoveq\t#78,d1'),
    ('full-width row reuses the last row\'s first mark',
     '\tmoveq\t#79,d1\t\t\t; 320 bytes at this stride\n\tsuba.l\ta4,a4',
     '\tmoveq\t#79,d1\t\t\t; 320 bytes at this stride'),
    ('wrong AX', '\tmove.w\td6,d0\n\tmovea.l\ta1,a5\n\tcmpa.w\t#0,a4\n\tbne.s\t.next',
     '\tmovea.l\ta1,a5\n\tcmpa.w\t#0,a4\n\tbne.s\t.next'),
    ('no mark', '\tjsr\trt_vram_mark\n', '\n'),
    ('mark one byte short', '\taddq.l\t#2,d6\n', '\taddq.l\t#1,d6\n'),
    ('CS:[6] not stored', '\tWRW\td6,d7\t\t\t; CS:[6]\n', '\n'),
    ('a stack word missing', '\tmove.l\tLOC+24(sp),d7\n\tWRW\td6,d7\n', '\tmove.l\tLOC+24(sp),d7\n'),
    ('copy written without its guard', '\tjsr\trt_ems_es\n', '\n'),
    ('strided source steps into the row padding', '\tsuba.l\td3,a0\n', '\n'),
    ('strided final word skipped', '\tbtst\t#1,L_WIDTH+1(sp)\n', '\tbtst\t#0,L_WIDTH+1(sp)\n'),
    ('strided exit loses the final carry', '\tadd.l\td3,d7\t\t\t; carry out of the guest\'s final word add\n', '\tnop\n'),
    ('decline after a mutation', '.decline:\n',
     '.decline:\n\tmove.l\tL_CS16(sp),d6\n\taddq.l\t#6,d6\n\tWRW\td6,d1\n'),
)


def native_binary(work: Path, text: str) -> bytes:
    """The native's source as the build assembles it, on the test equates and the
    harness's stubs, after a two-line caller: d6 = CS, the hook's call."""
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', '\tjsr\trt_hle_screen_compare',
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


def width(ram, regs):
    return word(ram, regs['ss'] * 16 + ((regs['sp'] + 0x10) & 0xffff))


def case(binary: bytes, ram, regs: dict, selector: int, expected, label: str) -> int:
    """One entry under both EMS modes; returns the runs checked."""
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info, harness = native(binary, ram, regs, mode)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (label, 'native stack')
        d7 = info['d7.l']
        if expected is None:
            assert d7 == 0, (label, mode, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry, (label, 'flags changed', hex(word), hex(entry))
            assert not writes and after == bytes(ram), (label, 'memory changed')
            assert not info['ems'], (label, 'runtime called', info['ems'])
            count += 1
            continue
        assert d7 == selector, (label, mode, 'declined or wrong resume', d7)
        resume = RETURNS[selector]
        got.update(cs=resume[0], ip=resume[1])
        at_frame = regs['ss'] in O.VGA_SEGS     # listed code (vram-ds.csv): DS stores are marked
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], at_frame))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (label, mode, errors)
        if label == 'distant writes on full-width rows':
            assert actual['marks'] == set(expected['writes']).intersection(O.VGA), (label, mode, 'row mark too wide')
        assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                   for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, \
            (label, mode, 'segment bases')
        if mode == 'store' and any(0xE0000 <= a < 0xF0000 for a in writes):
            assert harness.guards, (label, 'copy written without a guard')
        count += 1
    return count


def word(ram, linear):
    return ram[linear] | ram[linear + 1] << 8


def put(ram, linear, value):
    ram[linear] = value & 0xff
    ram[linear + 1] = value >> 8 & 0xff


class Synthetic:
    """Cases on the first recorded entry: its stack frame's arguments replaced."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, *, copy=(0xE030, 0), src=(0x6000, 0), x=0, y=0, x2=0, y2=0, w=320, h=30,
              vseg=0, cs4=0xA000, regs=None, diff='all', fill=None):
        ram = bytearray(self.ram)
        r = dict(self.regs, **(regs or {}))
        arg = lambda k: r['ss'] * 16 + ((r['sp'] - 2 + k) & 0xffff)
        for k, v in ((6, copy[1]), (8, copy[0]), (0xa, x), (0xc, y), (0xe, x2), (0x10, y2),
                     (0x12, w), (0x14, h), (0x16, vseg)):
            put(ram, arg(k), v)
        put(ram, CS * 16 + 4, cs4)
        put(ram, POINTER, src[1])
        put(ram, POINTER + 2, src[0])
        n = 320 * (h - 1) + w if 0 < h <= 204 and 0 < w <= 320 else 0
        si = (src[1] + x2 + 320 * (y2 & 0xff)) & 0xffff
        di = (copy[1] + x + 320 * (y & 0xff)) & 0xffff
        s, c = src[0] * 16 + si, copy[0] * 16 + di
        rng = random.Random(n ^ c)
        if n and s + n <= len(ram) and c + n <= len(ram):
            for k in range(n):
                ram[s + k] = rng.randrange(256)
            ram[c:c + n] = ram[s:s + n]
            words = (w // 2) * h
            pick = {'none': (), 'all': range(words), 'first': (0,), 'last': (words - 1,),
                    'low half': (4,), 'high half': (5,), 'some': range(3, words, 37),
                    'distant': (1, words - 2)}[diff]
            for k in pick:
                row, col = divmod(k, w // 2)
                ram[c + 320 * row + 2 * col] ^= 0x5a
        if fill:
            fill(ram)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(base: Synthetic):
    sp = base.regs['sp']
    ss = base.regs['ss']
    handled = [
        ('no word differs', dict(diff='none')),
        ('every word differs', dict(diff='all')),
        ('only the first word', dict(diff='first')),
        ('only the last word', dict(diff='last')),
        ('distant writes on full-width rows', dict(h=3, diff='distant')),
        ('a word in a long\'s low half', dict(diff='low half')),
        ('a word in a long\'s high half', dict(diff='high half')),
        ('the copy across an EMS page boundary', dict(copy=(0xE3F0, 0), diff='some', h=40)),
        ('the copy at the frame\'s last page', dict(copy=(0xEC00, 0x100), h=50, diff='some')),
        ('one row at an offset', dict(copy=(0xE030, 0x0010), x=3, y=7, x2=5, y2=1, h=1)),
        ('the largest height', dict(copy=(0xE000, 0), h=204, diff='some')),
        ('the screen from 9001h', dict(cs4=0x9001, diff='some', h=10)),
        ('the screen at AF9Fh', dict(vseg=0xF9F0, diff='all', h=4, copy=(0xE000, 0))),
        ('y wraps at 256 rows', dict(y=0x101, h=2, diff='all')),
        ('credits with unchanged final row', dict(w=200, h=100, x=60, x2=60, diff='first')),
        ('Ackbar strip', dict(w=292, h=19, x=12, x2=12, y=5, y2=5, diff='some')),
        ('even hangar rectangle', dict(w=220, h=100, x=100, x2=100)),
        ('a tail word after a long', dict(w=6, h=3, diff='last')),
        ('one word per row at an odd address', dict(w=2, h=3, x=3, x2=5, diff='all')),
        ('strided across an EMS page boundary', dict(w=200, copy=(0xE3F0, 5), diff='some')),
        ('strided last ADD SI sets carry', dict(w=2, h=1, src=(0x6000, 0xff00), diff='none')),
        ('strided last compare wraps before ADD SI', dict(w=2, h=1, src=(0x6000, 0xfffe))),
    ]
    declined = [
        ('zero width', dict(w=0)),
        ('odd hangar width', dict(w=219)),
        ('width 319', dict(w=319)),
        ('width 321', dict(w=321)),
        ('height 0', dict(h=0)),
        ('height 205', dict(h=205)),
        ('DF set', dict(regs=dict(flags=0x7682))),
        ('TF set', dict(regs=dict(flags=0x7382))),
        ('the copy below D001h', dict(copy=(0xD000, 0))),
        ('the source at D001h', dict(src=(0xD001, 0))),
        ('the screen at 9000h', dict(cs4=0x9000)),
        ('the screen at AFA0h', dict(vseg=0xFA00)),
        ('the copy offset wraps', dict(copy=(0xE030, 0x8000), h=150)),
        ('the source offset wraps', dict(src=(0x6000, 0xC000), h=60)),
        ('the strided source offset wraps', dict(src=(0x6000, 0xC000), w=200, h=60)),
        ('the strided copy offset wraps', dict(copy=(0xE030, 0x8000), w=200, h=150)),
        ('the source over the copy', dict(src=(0xD000, 0x0010), copy=(0xD001, 0))),
        ('strided source and copy alias', dict(src=(0xD000, 0x0010), copy=(0xD001, 0), w=200)),
        ('the source over the screen', dict(src=(0xA000, 0x0100))),
        ('the source over the stack words', dict(src=(ss, (sp - 8) & 0xffff), h=1)),
        ('the source over CS:0002', dict(src=(CS, 0), h=1)),
        ('SP below 8', dict(regs=dict(sp=6))),
        ('SP above FFE8h', dict(regs=dict(sp=0xffea))),
    ]
    return handled, declined


def copy_view(ram, regs, pages):
    """Open the EMS frame views used by this recorded copy.

    A copy may use only one view of each logical page. Accesses to its sibling
    still stop both emulators. The siblings start equal, so the common writes
    also determine the implicit update to the unobserved alias in DOSBox-X.
    """
    bp = regs['ss'] * 16 + regs['sp'] - 2
    off, seg, x, y, _, _, w, h = (word(ram, bp + a) for a in range(6, 22, 2))
    first = seg * 16 + ((off + x + 320 * (y & 0xff)) & 0xffff)
    last = first + 320 * (h - 1) + w
    starts = list(range(O.FRAME.start, O.FRAME.stop, O.EMS_PAGE))
    opened = set()
    for lo, page in zip(starts, pages):
        if not (first < lo + O.EMS_PAGE and lo < last and isinstance(page, tuple)):
            continue
        for peer, alias in zip(starts, pages):
            if peer == lo or alias != page:
                continue
            assert last <= peer or peer + O.EMS_PAGE <= first, (page, 'copy touches both views')
            assert ram[lo:lo + O.EMS_PAGE] == ram[peer:peer + O.EMS_PAGE], (page, 'alias contents differ')
            opened.add(lo)
    holes = [hole for hole in ram.holes if hole[0] not in opened]
    return O.CapturedRAM(ram, ram.captured_bytes, holes)


def recorded(directory, widths):
    snaps = [directory / f'snap-entry{k}' for k in range(len(widths))]
    missing = [s for s in snaps if not (s / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries ({directory}; see docs/perf-method.md): {missing}')
    mappings = O.ems_mappings(directory, [f'entry{k}' for k in range(len(widths))])
    out = []
    for k, (s, w) in enumerate(zip(snaps, widths)):
        pages = mappings[f'entry{k}']
        ram, regs = O.load_entry(s, pages=pages)
        if (regs['cs'], regs['ip']) != (CS, 0x119):
            raise SystemExit(f'{s}: not at 1A5E:0119')
        assert width(ram, regs) == w, (s, 'unexpected rectangle width', width(ram, regs), w)
        handled = w % 2 == 0
        if handled:
            ram = copy_view(ram, regs, pages)
        out.append((f'{s.name}, width {w}', ram, regs, handled))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries, expected) -> int:
    with tempfile.TemporaryDirectory(prefix='screen-compare-') as d:
        binary = native_binary(Path(d), text)
        count = 0
        for i, (label, ram, regs, handled) in enumerate(entries):
            selector = 2 if width(ram, regs) == 320 else 1
            if handled and i not in expected:
                resume = RETURNS[selector]
                result = O.run(ram, regs, resume, limit=3_000_000, returns=[RETURNS[3 - selector]])
                assert result['at'] == resume, (label, 'the original took the other return')
                expected[i] = result
            count += case(binary, ram, regs, selector, expected.get(i), label)
        return count


def main() -> int:
    code_set()
    entries = recorded(ENTRIES, (320,) * 4) + recorded(STRIDED, (292, 219, 220, 220, 200, 200))
    base = Synthetic(entries[0][1], entries[0][2])
    accepted, declined = synthetic_cases(base)
    entries.extend((label, *base.build(**kw), handled)
                   for cases, handled in ((accepted, True), (declined, False)) for label, kw in cases)
    text = SOURCE.read_text()
    expected = {}
    print('screen compare:', check(text, entries, expected), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), entries, expected)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
