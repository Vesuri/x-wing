#ifndef PALETTE_COPPER_H
#define PALETTE_COPPER_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The moves of a 256-colour AGA palette that CopperList::setPalette24Bit
 * (forceWrite) builds at `copper`: BPLCON3, then the colours' high nibbles
 * in eight banks of 32 (a BPLCON3 move before each bank after the first);
 * BPLCON3 with LOCT, then the low nibbles the same way. */
#define PALETTE_COPPER_HI 1
#define PALETTE_COPPER_LO (PALETTE_COPPER_HI + 256 + 7 + 1)
#define PALETTE_COPPER_MOVES (2 * (1 + 256 + 7))

/* Rewrite, for each of the 256 DAC entries (6-bit R, G, B) whose bytes differ
 * from `built`, its two colour moves' data words at `copper` and its three
 * LoadRGB32 words at `table` (after the count word), and copy it to `built`.
 * The moves' register words stay as built. */
void palette_copper(uint32_t *copper, uint32_t *table, uint8_t *built, const uint8_t *dac);

#ifdef __cplusplus
}
#endif

#endif
