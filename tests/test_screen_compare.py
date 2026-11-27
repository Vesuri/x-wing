#!/usr/bin/env python3
"""The screen compare-and-copy native (annotations/hle.csv service screen_compare,
FRONTEND 1A5E:0119, src/runtime/compute_screen.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the entry to its resume
(the RETF at 1A5E:01F2, +166B2; the other return 1A5E:01C5 is a stop that must not
be reached), and the native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the status flags (stricter
than the resume's liveness, which holds none), the code and VRAM write-address
sets and the video marks' coverage. A declined case must leave every register,
flag, byte and the runtime untouched (d7 = 0, no runtime call).

Entries: the recorded ones (tools/native_entries.py ccopy FRONTEND.OVL+165D9
1,50,200,500 --milestones m02i-intro-played; missing ones fail), and synthetic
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
CS = LOADSEG + 0x1A5E
RESUME, OTHER = (CS, 0x1F2), (CS, 0x1C5)
POINTER = (LOADSEG + 0x3A07) * 16 + 0x5DAA     # the source's far pointer
HANDLED = 2                                     # d7: the second resume (+166B2)

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('last word skipped', '\tsubq.l\t#1,d1\t\t\t; longs - 1', '\tsubq.l\t#2,d1'),
    ('wrong AX', '\tmove.w\td6,d0\n\tmovea.l\ta1,a5', '\tmovea.l\ta1,a5'),
    ('no mark', '\tjsr\trt_vram_mark\n', '\n'),
    ('mark one byte short', '\taddq.l\t#2,d6\n', '\taddq.l\t#1,d6\n'),
    ('CS:[6] not stored', '\tWRW\td6,d7\t\t\t; CS:[6]\n', '\n'),
    ('a stack word missing', '\tmove.l\tLOC+24(sp),d7\n\tWRW\td6,d7\n', '\tmove.l\tLOC+24(sp),d7\n'),
    ('copy written without its guard', '\tjsr\trt_ems_es\n', '\n'),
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


def case(binary: bytes, ram, regs: dict, handled: bool, label: str) -> int:
    """One entry under both EMS modes; returns the runs checked."""
    expected = O.run(ram, regs, RESUME, limit=3_000_000, returns=[OTHER]) if handled else None
    if handled:
        assert expected['at'] == RESUME, (label, 'the original took the other return')
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info, harness = native(binary, ram, regs, mode)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (label, 'native stack')
        d7 = info['d7.l']
        if not handled:
            assert d7 == 0, (label, mode, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry, (label, 'flags changed', hex(word), hex(entry))
            assert not writes and after == bytes(ram), (label, 'memory changed')
            assert not info['ems'], (label, 'runtime called', info['ems'])
            count += 1
            continue
        assert d7 == HANDLED, (label, mode, 'declined or wrong resume', d7)
        got.update(cs=RESUME[0], ip=RESUME[1])
        at_frame = regs['ss'] in O.VGA_SEGS     # listed code (vram-ds.csv): DS stores are marked
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], at_frame))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (label, mode, errors)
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
        n = 320 * h if 0 < h <= 204 and w == 320 else 0
        si = (src[1] + x2 + 320 * (y2 & 0xff)) & 0xffff
        di = (copy[1] + x + 320 * (y & 0xff)) & 0xffff
        s, c = src[0] * 16 + si, copy[0] * 16 + di
        rng = random.Random(n ^ c)
        if n and s + n <= len(ram) and c + n <= len(ram):
            for k in range(n):
                ram[s + k] = rng.randrange(256)
            ram[c:c + n] = ram[s:s + n]
            words = n // 2
            pick = {'none': (), 'all': range(words), 'first': (0,), 'last': (words - 1,),
                    'low half': (4,), 'high half': (5,), 'some': range(3, words, 37)}[diff]
            for k in pick:
                ram[c + 2 * k] ^= 0x5a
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
        ('a word in a long\'s low half', dict(diff='low half')),
        ('a word in a long\'s high half', dict(diff='high half')),
        ('the copy across an EMS page boundary', dict(copy=(0xE3F0, 0), diff='some', h=40)),
        ('the copy at the frame\'s last page', dict(copy=(0xEC00, 0x100), h=50, diff='some')),
        ('one row at an offset', dict(copy=(0xE030, 0x0010), x=3, y=7, x2=5, y2=1, h=1)),
        ('the largest height', dict(copy=(0xE000, 0), h=204, diff='some')),
        ('the screen from 9001h', dict(cs4=0x9001, diff='some', h=10)),
        ('the screen at AF9Fh', dict(vseg=0xF9F0, diff='all', h=4, copy=(0xE000, 0))),
        ('y wraps at 256 rows', dict(y=0x101, h=2, diff='all')),
    ]
    declined = [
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
        ('the source over the copy', dict(src=(0xD000, 0x0010), copy=(0xD001, 0))),
        ('the source over the screen', dict(src=(0xA000, 0x0100))),
        ('the source over the stack words', dict(src=(ss, (sp - 8) & 0xffff), h=1)),
        ('the source over CS:0002', dict(src=(CS, 0), h=1)),
        ('SP below 8', dict(regs=dict(sp=6))),
        ('SP above FFE8h', dict(regs=dict(sp=0xffea))),
    ]
    return handled, declined


def recorded():
    snaps = [ENTRIES / f'snap-entry{k}' for k in range(4)]
    missing = [s for s in snaps if not (s / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries (tools/native_entries.py ccopy FRONTEND.OVL+165D9 '
                         f'1,50,200,500 --milestones m02i-intro-played): {missing}')
    out = []
    for s in snaps:
        ram, regs = O.load_entry(s)
        if (regs['cs'], regs['ip']) != (CS, 0x119):
            raise SystemExit(f'{s}: not at 1A5E:0119')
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
    with tempfile.TemporaryDirectory(prefix='screen-compare-') as d:
        binary = native_binary(Path(d), text)
        for name, ram, regs in entries:
            count += case(binary, ram, regs, True, name)
        handled, declined = synthetic_cases(base)
        for label, kw in handled:
            ram, regs = base.build(**kw)
            count += case(binary, ram, regs, True, label)
        for label, kw in declined:
            ram, regs = base.build(**kw)
            count += case(binary, ram, regs, False, label)
    return count


def main() -> int:
    code_set()
    entries = recorded()
    base = Synthetic(entries[0][1], entries[0][2])
    text = SOURCE.read_text()
    print('screen compare:', check(text, entries, base), 'runs pass', flush=True)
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
