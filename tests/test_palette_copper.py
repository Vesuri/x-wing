#!/usr/bin/env python3
"""The copper palette's incremental update (src/platform/amiga/palette_copper.c)
against the full build it replaces, on synthetic DAC sequences, no game bytes.

  python3 tests/test_palette_copper.py [--sabotage]

The model is XWing::buildPalette's first build: the LoadRGB32 table of
(v & 3Fh) * 04104104h words and CopperList::setPalette24Bit with forceWrite at
fade 255 (the colours unfaded): BPLCON3, the high nibbles in banks of 32, a
BPLCON3 move before each later bank, then the same with LOCT for the low
nibbles. Two lists alternate as the display queue's back buffers do; each one,
built once in full, then takes only palette_copper's updates from its own last
DAC. After every update the list's moves and table must equal the full build
of the current DAC: no change, one entry, one component of the first and last
entry of each bank, a run, every entry, random sequences and a list left
behind by several DAC changes.
"""
import ctypes as C
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'src/platform/amiga/palette_copper.c'
BPLCON3, COLOR00 = 0x106, 0x180
BASE = 0x0c00 | 0x0020 | 0x0010     # AmigaHardware::bplcon3BaseValue (BRDNBLNK, BRDNTRAN)
MOVES = 2 * (1 + 256 + 7)
TABLE = 1 + 256 * 3 + 1


def move(reg, data):
    return (reg << 16 | data & 0xffff) & 0xffffffff


def eight(v):
    return ((v & 0x3f) * 0x04104104 & 0xffffffff) >> 24


def full(dac):
    """The moves and the table of a full build of `dac`."""
    rgb = [eight(dac[3 * k]) << 16 | eight(dac[3 * k + 1]) << 8 | eight(dac[3 * k + 2]) for k in range(256)]
    out = []
    for loct, nib in ((0, lambda c: (c & 0xf00000) >> 12 | (c & 0xf000) >> 8 | (c & 0xf0) >> 4),
                      (0x200, lambda c: (c & 0x0f0000) >> 8 | (c & 0x0f00) >> 4 | c & 0x0f)):
        out.append(move(BPLCON3, BASE | loct))
        reg = COLOR00
        for k in range(256):
            if k and k % 32 == 0:
                out.append(move(BPLCON3, BASE | (k & 0xe0) << 8 | loct))
                reg = COLOR00
            out.append(move(reg, nib(rgb[k])))
            reg += 2
    table = [256 << 16] + [(v & 0x3f) * 0x04104104 & 0xffffffff for v in dac] + [0]
    assert len(out) == MOVES and len(table) == TABLE
    return out, table


def library(d: Path, text: str):
    src, lib = d / 'palette_copper.c', d / 'palette_copper.so'
    src.write_text(text)
    subprocess.run(['cc', '-O2', '-std=c99', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC',
                    f'-I{SOURCE.parent}', '-o', str(lib), str(src)], check=True)
    f = C.CDLL(str(lib)).palette_copper
    f.argtypes = [C.c_void_p] * 4
    f.restype = None
    return f


class List:
    """One back buffer: its moves (with words around them), table and built DAC."""
    PAD = 3

    def __init__(self, f, dac):
        self.f = f
        moves, table = full(dac)
        self.copper = (C.c_uint32 * (MOVES + 2 * self.PAD))(*([0xdead0001] * self.PAD + moves + [0xdead0002] * self.PAD))
        self.table = (C.c_uint32 * TABLE)(*table)
        self.built = (C.c_uint8 * 768)(*dac)

    def update(self, dac):
        f = (C.c_uint8 * 768)(*dac)
        self.f(C.byref(self.copper, 4 * self.PAD), self.table, self.built, f)
        assert list(f) == list(dac), 'the DAC changed'

    def check(self, dac, where):
        moves, table = full(dac)
        got = list(self.copper)
        assert got[:self.PAD] == [0xdead0001] * self.PAD and got[-self.PAD:] == [0xdead0002] * self.PAD, \
            (where, 'moves outside the palette written')
        got = got[self.PAD:-self.PAD]
        bad = [k for k in range(MOVES) if got[k] != moves[k]]
        assert not bad, (where, 'move', bad[0], hex(got[bad[0]]), hex(moves[bad[0]]))
        bad = [k for k in range(TABLE) if self.table[k] != table[k]]
        assert not bad, (where, 'table word', bad[0], hex(self.table[bad[0]]), hex(table[bad[0]]))
        assert list(self.built) == list(dac), (where, 'built DAC')


def sequences():
    rng = random.Random(1)
    dac = [rng.randrange(64) for _ in range(768)]
    yield 'the first DAC', list(dac)
    yield 'no change', list(dac)
    for k in (0, 31, 32, 63, 64, 127, 128, 200, 224, 255):
        for c in range(3):
            dac[3 * k + c] = (dac[3 * k + c] + 1 + c) % 64
            yield f'entry {k} component {c}', list(dac)
    for k in range(20, 70):
        dac[3 * k:3 * k + 3] = [63 - v for v in dac[3 * k:3 * k + 3]]
    yield 'a run over a bank boundary', list(dac)
    dac = [63 - v for v in dac]
    yield 'every entry', list(dac)
    dac = [0] * 768
    yield 'black', list(dac)
    dac = [63] * 768
    yield 'white', list(dac)
    for n in range(40):
        for _ in range(rng.choice((1, 3, 16, 300))):
            dac[rng.randrange(768)] = rng.randrange(64)
        yield f'random {n}', list(dac)


def check(text: str) -> int:
    with tempfile.TemporaryDirectory(prefix='palette-') as d:
        f = library(Path(d), text)
        steps = list(sequences())
        lists = [List(f, steps[0][1]), List(f, steps[0][1])]
        count = 0
        for n, (where, dac) in enumerate(steps[1:]):
            back = lists[n % 2]
            back.update(dac)
            back.check(dac, where)
            count += 1
        lag = List(f, steps[0][1])          # a list behind by every change
        lag.update(steps[-1][1])
        lag.check(steps[-1][1], 'a list behind by every change')
        return count + 1


PLANTS = [
    ('the bank stride', 'at = (uint16_t)(k + (k >> 5));', 'at = (uint16_t)(k + (k >> 4));'),
    ('the low moves one bank early', '#include "palette_copper.h"',
     '#include "palette_copper.h"\n#undef PALETTE_COPPER_LO\n#define PALETTE_COPPER_LO (PALETTE_COPPER_HI + 256 + 7)'),
    ('blue not compared', '&& dac[2] == built[2]', ''),
    ('the built DAC not kept', 'built[1] = dac[1];', ''),
    ('the high nibbles swapped', '(r >> 4) << 8 | (g >> 4) << 4 | b >> 4;', '(g >> 4) << 8 | (r >> 4) << 4 | b >> 4;'),
    ('the low nibble of red dropped', '(r & 15) << 8 |', ''),
    ('the register word replaced', '(copper[PALETTE_COPPER_LO + at] & 0xffff0000u) |', ''),
    ('the table not written', 'table[2 + k * 3] = g;', ''),
    ('the level unexpanded', 'b = (dac[2] & 0x3fu) * 0x04104104u;', 'b = (dac[2] & 0x3fu) * 0x04000000u;'),
    ('the last entry skipped', 'for (k = 0; k < 256;', 'for (k = 0; k < 255;'),
]


def main() -> int:
    text = SOURCE.read_text()
    print('palette copper:', check(text), 'updates pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its text is not in the source once'
            try:
                check(text.replace(old, new))
            except (AssertionError, subprocess.CalledProcessError) as e:
                print(f'plant {name} caught: {str(e)[:120]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
