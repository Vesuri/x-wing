/* The copper palette's changed entries (palette_copper.h). A 6-bit DAC level v
 * is the 8-bit v << 2 | v >> 4, as (v & 3Fh) * 04104104h's top byte, the
 * LoadRGB32 word XWing::buildPalette stores. */
#include "palette_copper.h"

void palette_copper(uint32_t *copper, uint32_t *table, uint8_t *built, const uint8_t *dac)
{
    uint16_t k;
    for (k = 0; k < 256; ++k, dac += 3, built += 3) {
        uint32_t r, g, b;
        uint16_t at;
        if (dac[0] == built[0] && dac[1] == built[1] && dac[2] == built[2]) {
            continue;
        }
        built[0] = dac[0];
        built[1] = dac[1];
        built[2] = dac[2];
        r = (dac[0] & 0x3fu) * 0x04104104u;
        g = (dac[1] & 0x3fu) * 0x04104104u;
        b = (dac[2] & 0x3fu) * 0x04104104u;
        table[1 + k * 3] = r;
        table[2 + k * 3] = g;
        table[3 + k * 3] = b;
        r >>= 24;
        g >>= 24;
        b >>= 24;
        at = (uint16_t)(k + (k >> 5));
        copper[PALETTE_COPPER_HI + at] = (copper[PALETTE_COPPER_HI + at] & 0xffff0000u) |
                                         (r >> 4) << 8 | (g >> 4) << 4 | b >> 4;
        copper[PALETTE_COPPER_LO + at] = (copper[PALETTE_COPPER_LO + at] & 0xffff0000u) |
                                         (r & 15) << 8 | (g & 15) << 4 | (b & 15);
    }
}
