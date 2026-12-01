#!/usr/bin/env python3
"""The C2P routine's chunky modulo (src/platform/amiga/c2p1x1_8_c5_bm.s) against
the routine as committed before it, on the Unicorn 68020 core; synthetic pixels.

  python3 tests/test_c2p.py [--sabotage]

XWing::finishDisplayUpdate converts a run of rows with the same columns in one
call, the chunky rows SCREEN_WIDTH apart. Each case converts a rectangle of a
320x200 chunky buffer (columns on the 32-pixel grid, any rows) into an 8-plane
320x200 BitMap whose planes start random: the routine with the modulo in one call
must leave every plane byte as the routine before it does called once per row
(contiguous, as finishDisplayUpdate called it), keep d2-d7 and a2-a6 and the
stack. Cases: every width at a few places, one row, two rows, the full height,
full-width runs with modulo 0 and from a 384-wide chunky buffer, rows reaching the buffer's last row, random
rectangles. Plants (the assembly):

  read       the read pointer not moved to the next chunky row
  end        the line's end not moved with it
  slot       the upper planes' read pointer stepped by the bitplane modulo
  group      the jump one group early
  onegroup   the upper planes' row step not checking a row of one group
  contiguous a modulo with bitplane rows of the chunky width ignored
"""
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import uc as U  # noqa: E402

SOURCE = ROOT / 'src/platform/amiga/c2p1x1_8_c5_bm.s'
BASE_COMMIT = '845f18a'            # the routine before the chunky modulo
W, H, PLANES = 320, 200, 8
WIDE = 384                          # a chunky buffer wider than the BitMap
BPR = W // 8
CODE, CHUNKY, BITMAP, PLANE0, STACK, HALT = 0x10000, 0x40000, 0x60000, 0x80000, 0xF00000, 0xE00000
PLANTS = {
    'read': ('\tadd.l\tC2P1X1_8_C5_BM_CHUNKYMOD+20(sp),a0\n', ''),
    'end': ('\tadd.l\tC2P1X1_8_C5_BM_CHUNKYMOD(sp),a2\n', ''),
    'slot': ('\tadd.l\tC2P1X1_8_C5_BM_CHUNKYMOD(sp),a0\n', '\tadd.l\tC2P1X1_8_C5_BM_ROWMOD(sp),a0\n'),
    'group': ('\tcmp.w\t#32,d0\n\tbne.s\t.modx1n\n', '\tcmp.w\t#64,d0\n\tbne.s\t.modx1n\n'),
    'onegroup': ('\tbra.w\t.modx2c\t\t\t; a row of one group: its last group read\n', ''),
    'contiguous': ('\ttst.l\tC2P1X1_8_C5_BM_CHUNKYMOD(sp)\t; Chunky modulo: the modulo routines\n\tbne\t.c2p_mod\n', ''),
}


def include_dir() -> Path:
    import os
    tools = Path(os.environ.get('AMIGA_TOOLCHAIN') or Path.home() / '.local/opt')
    return tools / 'm68k-amiga-elf/sys-include'


def assemble(text: str, d: Path, name: str) -> bytes:
    src, out = d / f'{name}.s', d / f'{name}.bin'
    src.write_text(text)
    subprocess.run(['vasmm68k_mot', '-m68020', '-Fbin', '-quiet', '-x', '-no-opt', '-nowarn=62',
                    f'-I{include_dir()}', '-o', str(out), str(src)], check=True)
    return out.read_bytes()


class Machine:
    def __init__(self, code: bytes):
        self.e = U.Engine(U.ARCH_M68K, U.MODE_BIG_ENDIAN, U.CPU_M68K_M68020)
        self.e.map(0, 0x1000000)
        self.e.write(CODE, code)

    def run(self, chunky: bytes, planes: bytes, x, y, w, h, start, modulo):
        self.e.write(CHUNKY, chunky + bytes(0x18000 - len(chunky)))
        self.e.write(PLANE0, planes)
        bm = struct.pack('>HHBBH', BPR, H, 0, PLANES, 0) + b''.join(
            struct.pack('>I', PLANE0 + k * BPR * H) for k in range(PLANES))
        self.e.write(BITMAP, bm)
        keep = {r: 0x1000 * (k + 1) + 0x55 for k, r in enumerate(('d4', 'd5', 'd7', 'a2', 'a3', 'a4', 'a5', 'a6'))}
        regs = dict(d0=w, d1=h, d2=x, d3=y, d6=modulo & 0xffffffff, a0=CHUNKY + start, a1=BITMAP)
        for r, v in {**keep, **regs}.items():
            self.e.reg_write(U.M68K[r], v)
        self.e.reg_write(U.M68K['a7'], STACK - 4)
        self.e.write(STACK - 4, struct.pack('>I', HALT))
        U.check(self.e.start(CODE, HALT), 'c2p')
        for r, v in {**keep, 'd2': x, 'd3': y, 'd6': modulo & 0xffffffff}.items():
            assert self.e.reg_read(U.M68K[r]) == v, f'register {r} not kept'
        assert self.e.reg_read(U.M68K['a7']) == STACK, 'stack'
        return self.e.read(PLANE0, PLANES * BPR * H)


def cases():
    out = []
    for w in range(32, W + 1, 32):
        for x in sorted({0, W - w, (W - w) // 64 * 32}):
            for y, h in ((0, 1), (7, 2), (0, H), (150, 50), (63, 17)):
                out.append((x, y, w, h))
    rng = random.Random(1)
    for _ in range(60):
        w = 32 * rng.randrange(1, W // 32 + 1)
        x = 32 * rng.randrange(0, (W - w) // 32 + 1)
        y = rng.randrange(H)
        out.append((x, y, w, rng.randrange(1, H - y + 1)))
    return out


def check(text: str) -> int:
    rng = random.Random(2)
    with tempfile.TemporaryDirectory(prefix='c2p-') as t:
        d = Path(t)
        base = subprocess.run(['git', '-C', str(ROOT), 'show', f'{BASE_COMMIT}:src/platform/amiga/c2p1x1_8_c5_bm.s'],
                              check=True, capture_output=True, text=True).stdout
        old, new = Machine(assemble(base, d, 'old')), Machine(assemble(text, d, 'new'))
        n = 0
        for x, y, w, h in cases():
            chunky = bytes(rng.randrange(256) for _ in range(W * H))
            planes = bytes(rng.randrange(256) for _ in range(PLANES * BPR * H))
            want = planes
            for row in range(y, y + h):
                want = old.run(chunky, want, x, row, w, 1, row * W + x, 0)
            got = new.run(chunky, planes, x, y, w, h, y * W + x, W - w)
            assert got == want, ('rectangle', x, y, w, h, 'first plane byte differing',
                                 next(k for k in range(len(got)) if got[k] != want[k]))
            if w == W:              # a full-width run: contiguous, and from a wider chunky buffer
                got = new.run(chunky, planes, x, y, w, h, y * W, 0)
                assert got == want, ('full width, modulo 0', y, h)
                wide = b''.join(chunky[r * W:(r + 1) * W] + bytes(rng.randrange(256) for _ in range(WIDE - W))
                                for r in range(H))
                got = new.run(wide, planes, x, y, w, h, y * WIDE, WIDE - W)
                assert got == want, ('full width, a wider chunky buffer', y, h)
            n += 1
        return n


def main() -> int:
    text = SOURCE.read_text()
    print('c2p:', check(text), 'rectangles equal the per-row conversion', flush=True)
    if '--sabotage' in sys.argv:
        for name, (old, new) in PLANTS.items():
            assert text.count(old) == 1, f'plant {name}: its text is not in the source once'
            try:
                check(text.replace(old, new))
            except (AssertionError, U.UcError) as e:
                print(f'plant {name} caught: {str(e)[:120]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
