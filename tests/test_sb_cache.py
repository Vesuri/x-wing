#!/usr/bin/env python3
"""The Chip cache of converted Sound Blaster blocks (src/platform/amiga/sb_cache.c) with
synthetic guest bytes, no game bytes; the shape of tests/test_sb_play.py.

  python3 tests/test_sb_cache.py [--sabotage]

Every block the cache returns must hold what Audio.cpp's byte loop made of it: byte k
the guest byte at linear + k (guest RAM byte-reversed) with its top bit flipped, and a
zero after an odd length; at every start address modulo 4, lengths 1 to 65,536. The
same block again is a hit at the same place; one guest byte changed anywhere in it
(the first, a middle one, the last long's, the tail's) is stale and converted again;
the block returned last (Paula may have it latched) keeps its bytes through the next
block, a stale one included; a miss evicts the least recently used blocks; and a
random run of 3,000 blocks over a few dozen clips and rewrites keeps every returned
block and the one before it equal to the conversion. The arena starts as garbage.
"""
import ctypes as C
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src/platform/amiga'
AUDIO = ROOT / 'src/audio'           # AmigaXDev's shared audio, vendored
PAGE, MIN = 4096, 3 * 65536
GUEST = 1 << 20


class Rig:
    def __init__(self, lib, arena_bytes=512 * 1024):
        self.lib = lib
        lib.sb_cache_init.argtypes = [C.c_void_p, C.c_uint32]
        lib.sb_cache_init.restype = C.c_int
        lib.sb_cache_block.argtypes = [C.c_void_p, C.c_uint32, C.c_uint32]
        lib.sb_cache_block.restype = C.c_void_p
        lib.sb_convert.argtypes = [C.c_void_p, C.c_void_p, C.c_uint32, C.c_void_p]
        self.guest = (C.c_uint8 * GUEST)()
        rng = random.Random(17)
        for k in range(GUEST):
            self.guest[k] = rng.randrange(256)
        self.top = C.addressof(self.guest) + GUEST - 1      # runtime.h rt_guest: linear 0
        self.arena = (C.c_uint8 * arena_bytes)(*([0x55] * arena_bytes))
        self.bytes = arena_bytes
        assert lib.sb_cache_init(self.arena, arena_bytes) == 1, 'a full arena refused'

    def counts(self):
        return tuple(C.c_uint32.in_dll(self.lib, n).value
                     for n in ('sb_cache_hits', 'sb_cache_misses', 'sb_cache_stale'))

    def want(self, linear, n):
        g = self.guest
        out = bytes(g[GUEST - 1 - (linear + k)] ^ 0x80 for k in range(n))
        return out + (b'\0' if n & 1 else b'')

    def poke(self, linear, value):
        self.guest[GUEST - 1 - linear] = value

    def block(self, linear, n):
        p = self.lib.sb_cache_block(self.top - linear, linear, n)
        a = C.addressof(self.arena)
        assert p and a <= p and p + n + (n & 1) <= a + self.bytes, f'block {linear:x} {n}: outside the arena'
        assert p % 4 == 0, f'block {linear:x} {n}: not long aligned'
        return p

    def held(self, p, linear, n):
        return C.string_at(p, n + (n & 1)) == self.want(linear, n)


def checks(lib):
    small = (C.c_uint8 * (MIN - PAGE))()
    lib.sb_cache_init.argtypes = [C.c_void_p, C.c_uint32]
    assert lib.sb_cache_init(small, MIN - PAGE) == 0, 'an arena under the minimum taken'
    r = Rig(lib)
    # The conversion: every start modulo 4, short and long lengths.
    n0 = 0
    for linear in (0x10000, 0x10001, 0x10002, 0x10003):
        for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 1000, 1001, 23168, 65535, 65536):
            p = r.block(linear + 70000 * (n % 5), n)
            assert r.held(p, linear + 70000 * (n % 5), n), f'block {linear:x} {n}: bytes differ'
            n0 += 1
    assert r.counts() == (0, n0, 0), f'distinct blocks: {r.counts()}'
    # The conversion alone, as the fallback calls it.
    chip = (C.c_uint8 * 8)(*([0x55] * 8))
    check = (C.c_uint32 * 2)()
    lib.sb_convert(chip, r.top - 0x20001, 5, check)
    assert bytes(chip)[:6] == r.want(0x20001, 5), 'sb_convert: bytes differ'
    # A hit: the same place, the same bytes.
    r = Rig(lib)
    p = r.block(0x30001, 5001)
    assert r.block(0x30001, 5001) == p and r.counts() == (1, 1, 0), f'no hit: {r.counts()}'
    # Stale: one byte changed at the first, a middle, the last long's and the tail's.
    for k, at in enumerate((0, 2500, 4996, 5000)):
        r.poke(0x30001 + at, r.guest[GUEST - 1 - (0x30001 + at)] ^ 0x01)
        q = r.block(0x30001, 5001)
        assert r.held(q, 0x30001, 5001), f'byte {at} changed: the old bytes played'
        assert r.counts()[2] == k + 1, f'byte {at} changed: not stale ({r.counts()})'
    # The last block keeps its bytes when it goes stale and the next one comes.
    r = Rig(lib, MIN)
    a = r.block(0x40000, 65536)
    keep = C.string_at(a, 65536)
    r.block(0x50000, 65536)
    b = r.block(0x60000, 65536)
    keep_b = C.string_at(b, 65536)
    r.poke(0x60000 + 7, 0)
    c = r.block(0x60000, 65536)
    assert c != b and C.string_at(b, 65536) == keep_b, 'a stale last block overwritten while latched'
    assert r.held(c, 0x60000, 65536), 'the stale block again: bytes differ'
    # LRU: A, B, C fill three runs, A used again; D evicts B, not A.
    r = Rig(lib, MIN)
    a = r.block(0x10000, 65536)
    r.block(0x20000, 65536)
    r.block(0x30000, 65536)
    r.block(0x10000, 65536)
    r.block(0x40000, 65536)
    h = r.counts()[0]
    assert r.block(0x10000, 65536) == a and r.counts()[0] == h + 1, 'the recently used block evicted'
    del keep
    # Random clips, reuses and rewrites.
    r = Rig(lib)
    rng = random.Random(5)
    clips = [(rng.randrange(0, GUEST - 70000), rng.choice((1, 3, 640, 5129, 12054, 23168, 65535, rng.randrange(1, 65537))))
             for _ in range(40)]
    prev = None
    for step in range(3000):
        linear, n = rng.choice(clips)
        if rng.random() < 0.05:
            r.poke(linear + rng.randrange(n), rng.randrange(256))
        p = r.block(linear, n)
        assert r.held(p, linear, n), f'step {step}: block {linear:x} {n}: bytes differ'
        if prev and prev[1:] != (linear, n):
            assert C.string_at(prev[0], prev[2] + (prev[2] & 1)) == prev[3], f'step {step}: the last block changed'
        prev = (p, linear, n, C.string_at(p, n + (n & 1)))
    hits, misses, stale = r.counts()
    assert hits > 1000 and misses > 100 and stale > 10, f'random run: {r.counts()}'
    print(f'speech cache: conversion, hits, stale bytes, the latched block, LRU, random run '
          f'({hits} hits, {misses} misses, {stale} stale): ok')


def main():
    plants = {'no-check': ('if (check[0] == e[k].check[0] && check[1] == e[k].check[1]) {', 'if (1) {'),
              'tail-check': ('        h1 = rol(h1, 5) + *src;\n        h2 = rol(h2, 1) ^ *src;\n        chip[k]',
                             '        chip[k]'),
              'long-order': ('out[k] = __builtin_bswap32(x) ^ 0x80808080u;', 'out[k] = x ^ 0x80808080u;'),
              'sign': ('out[k] = __builtin_bswap32(x) ^ 0x80808080u;', 'out[k] = __builtin_bswap32(x);'),
              'pad': ('        chip[length] = 0;', '        ;'),
              'stale-last': ('        if ((int32_t)k == last) {', '        if (0) {'),
              'lru': ('if (newest < cost) {', 'if (newest < cost && !s) {'),
              'page-count': ('need = (length + SB_CACHE_PAGE - 1) / SB_CACHE_PAGE;',
                             'need = length / SB_CACHE_PAGE;'),
              'minimum': ('pages * SB_CACHE_PAGE < SB_CACHE_MIN_BYTES', 'pages < 1')}
    cases = plants.items() if '--sabotage' in sys.argv else [('normal', None)]
    missed = []
    (ROOT / 'tmp').mkdir(exist_ok=True)
    for name, plant in cases:
        with tempfile.TemporaryDirectory(prefix='sb-cache-', dir=ROOT / 'tmp') as tmp:
            text = (SRC / 'sb_cache.c').read_text()
            if plant:
                assert plant[0] in text, name
                text = text.replace(plant[0], plant[1])
            path = Path(tmp) / 'sb_cache.c'
            path.write_text(text)
            dll = Path(tmp) / 'sbc.so'
            subprocess.run(['cc', '-shared', '-fPIC', '-O2', '-std=c99', '-Wall', '-Wextra', '-Werror',
                            '-I', str(SRC), '-I', str(AUDIO), str(path), '-o', str(dll)], check=True)
            try:
                checks(C.CDLL(str(dll)))
            except AssertionError as e:
                if not plant:
                    raise
                print(f'plant {name}: caught ({e})')
            else:
                if plant:
                    print(f'plant {name}: MISSED')
                    missed.append(name)
    if missed:
        print('FAIL: plants missed:', ', '.join(missed))
        return 1
    print('PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
