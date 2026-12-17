#!/usr/bin/env python3
"""Exercise bitmap ownership as palette and picture updates share a Copper list."""

from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# The dirty-row and interrupt exercise follows Ultima Underworld's display queue test.
HARNESS = r'''
#include "DisplayQueue.h"

#include <cassert>
#include <cstring>
#include <random>

static unsigned char desired[200][320];
static unsigned char bitmaps[2][200][320];

int main()
{
    DisplayQueue queue;
    std::mt19937 random(14);
    unsigned flips = 0, paletteOverPicture = 0, aliasedRenders = 0;
    for (unsigned step = 1; step <= 2000; ++step) {
        if (queue.pending >= 0 && (random() & 1)) {
            unsigned pixels = queue.bitmap[queue.flip()];
            assert(!std::memcmp(bitmaps[pixels], desired, sizeof desired));
            ++flips;
        }
        bool picture = step % 3 != 0;
        unsigned shown = queue.bitmap[queue.shown];
        unsigned latest = queue.pending >= 0 ? queue.bitmap[queue.pending] : shown;
        uint16_t pixels;
        unsigned list = queue.begin(picture, pixels);
        assert(list != queue.shown && queue.flip() == -1);
        if (picture) {
            assert(pixels != shown);
            if (queue.bitmap[list] == shown) ++aliasedRenders;
            unsigned x = (random() % 10) * 32;
            unsigned start = random() % 200, end = start + 1 + random() % (200 - start);
            queue.mark(x, start, x + 32, end);
            for (unsigned y = start; y < end; ++y) {
                for (unsigned i = x; i < x + 32; ++i) desired[y][i] = random();
            }
            for (unsigned y = 0; y < 200; ++y) {
                auto row = queue.rows[pixels][y];
                if (row.hi) {
                    std::memcpy(&bitmaps[pixels][y][row.lo], &desired[y][row.lo], row.hi - row.lo);
                    queue.clear(pixels, y);
                }
                assert(queue.flip() == -1);
            }
        } else {
            assert(pixels == latest);
            if (latest != shown) ++paletteOverPicture;
        }
        assert(!std::memcmp(bitmaps[pixels], desired, sizeof desired));
        queue.queue(list, pixels);
    }
    assert(!std::memcmp(bitmaps[queue.bitmap[queue.flip()]], desired, sizeof desired));
    assert(flips > 100 && paletteOverPicture > 100 && aliasedRenders > 100);
}
'''


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / 'display_queue.cpp'
        exe = Path(tmp) / 'display_queue'
        source.write_text(HARNESS)
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                        '-I', ROOT / 'src/platform/amiga', source, '-o', exe], check=True)
        subprocess.run([exe], check=True)
    print('display queue: picture and palette replacements retain the correct bitmap and dirty rows')
