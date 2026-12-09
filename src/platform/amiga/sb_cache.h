/* The Chip cache of converted Sound Blaster blocks (open work step 17, Audio.cpp
 * amiga_audio_sb_block). A block's guest bytes (unsigned, guest RAM byte-reversed as
 * runtime.h rd8 reads it) are converted once to signed samples in an arena in Chip
 * RAM, padded with a zero to an even length, and played from there by Paula's DMA.
 * The key is the block's linear address and length; a hit also needs the guest
 * bytes' 64-bit check to equal the one taken at the conversion, as the game can load
 * another clip at the same place (a stale entry is converted again in place). The
 * arena is in pages; a miss takes the run of pages whose newest use is the oldest,
 * never one holding the last block returned (Paula may still have it latched).
 * Plain C, no Amiga headers, as sb_play.c. */
#ifndef XWING_SB_CACHE_H
#define XWING_SB_CACHE_H

#include <stdint.h>

#define SB_CACHE_PAGE 4096u
#define SB_CACHE_PAGES_MAX 512u   /* 2 MiB: all the Chip there is */
#define SB_CACHE_ENTRIES 128u

/* The arena: `bytes` of Chip (a whole number of pages, at least
 * SB_CACHE_MIN_BYTES, long aligned); 0 if it is too small. */
#define SB_CACHE_MIN_BYTES (3u * 65536u)
int sb_cache_init(int8_t *arena, uint32_t bytes);
/* The converted samples of the block at guest bytes `src` (its byte at linear
 * address `linear`; the next byte at src - 1) of `length` (1 to 65536) bytes. */
const int8_t *sb_cache_block(const uint8_t *src, uint32_t linear, uint32_t length);
/* Every entry dropped (the arena freed, or a new game state). */
void sb_cache_clear(void);
/* Diagnostics: hits, misses (stale entries included) and stale entries. */
extern uint32_t sb_cache_hits, sb_cache_misses, sb_cache_stale;

/* The block's conversion alone, as the two-block fallback uses it: `chip`
 * long aligned, length + 1 bytes when odd. Returns the bytes' check (two longs). */
void sb_convert(int8_t *chip, const uint8_t *src, uint32_t length, uint32_t check[2]);

#endif
