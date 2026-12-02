/* The Chip cache of converted Sound Blaster blocks (sb_cache.h). */
#include "sb_cache.h"

#define ENTRIES SB_CACHE_PAGES_MAX  /* every entry takes a page at least: never full */

static struct entry {
    uint32_t linear, length;        /* length 0: free, or no key (a stale last block) */
    uint32_t check[2];
    uint32_t stamp;                 /* the use count at its last use; 0 free */
    uint16_t first, pages;
} e[ENTRIES];
static int16_t owner[SB_CACHE_PAGES_MAX];   /* the entry a page holds, -1 none */
static int8_t *arena;
static uint32_t pages, uses;
static int32_t last = -1;           /* the last block returned (Paula may have it latched) */
uint32_t sb_cache_hits, sb_cache_misses, sb_cache_stale;

/* The guest's long whose last byte (in guest order) is at p: p - 3 up to p. The
 * 68020 and later read it unaligned in one MOVE.L (GCC makes a packed access
 * four byte loads); elsewhere (the host test) through memcpy. */
#ifdef __m68k__
typedef uint32_t __attribute__((may_alias)) any32;
static inline uint32_t load(const uint8_t *p)
{
    return *(const any32 *)(const void *)(p - 3);
}
#else
#include <string.h>
static inline uint32_t load(const uint8_t *p)
{
    uint32_t x;
    memcpy(&x, p - 3, 4);
    return x;
}
#endif

static inline uint32_t rol(uint32_t x, unsigned n)
{
    return x << n | x >> (32 - n);
}

/* chip[k] = src[-k] ^ 80h for k < length, a zero after an odd length; the
 * check of the bytes in two longs. */
void sb_convert(int8_t *chip, const uint8_t *src, uint32_t length, uint32_t check[2])
{
    uint32_t h1 = length, h2 = 0x9E3779B9u, n = length >> 2, k;
    uint32_t *out = (uint32_t *)(void *)chip;
    for (k = 0; k < n; ++k, src -= 4) {
        uint32_t x = load(src);
        h1 = rol(h1, 5) + x;
        h2 = rol(h2, 1) ^ x;
        /* the bytes in guest order, from src down: the long reversed */
        out[k] = __builtin_bswap32(x) ^ 0x80808080u;
    }
    for (k <<= 2; k < length; ++k, --src) {
        h1 = rol(h1, 5) + *src;
        h2 = rol(h2, 1) ^ *src;
        chip[k] = (int8_t)(*src ^ 0x80);
    }
    if (length & 1) {
        chip[length] = 0;
    }
    check[0] = h1;
    check[1] = h2;
}

/* sb_convert's check alone (a hit reads the guest bytes, no Chip). */
static void check_of(const uint8_t *src, uint32_t length, uint32_t check[2])
{
    uint32_t h1 = length, h2 = 0x9E3779B9u, n = length >> 2, k;
    for (k = 0; k < n; ++k, src -= 4) {
        uint32_t x = load(src);
        h1 = rol(h1, 5) + x;
        h2 = rol(h2, 1) ^ x;
    }
    for (k <<= 2; k < length; ++k, --src) {
        h1 = rol(h1, 5) + *src;
        h2 = rol(h2, 1) ^ *src;
    }
    check[0] = h1;
    check[1] = h2;
}

void sb_cache_clear(void)
{
    uint32_t k;
    for (k = 0; k < ENTRIES; ++k) {
        e[k].length = 0;
        e[k].stamp = 0;
    }
    for (k = 0; k < SB_CACHE_PAGES_MAX; ++k) {
        owner[k] = -1;
    }
    last = -1;
    uses = 0;
}

int sb_cache_init(int8_t *chip, uint32_t bytes)
{
    sb_cache_clear();
    sb_cache_hits = sb_cache_misses = sb_cache_stale = 0;
    arena = 0;
    pages = bytes / SB_CACHE_PAGE;
    if (pages > SB_CACHE_PAGES_MAX) {
        pages = SB_CACHE_PAGES_MAX;
    }
    if (!chip || pages * SB_CACHE_PAGE < SB_CACHE_MIN_BYTES) {
        pages = 0;
        return 0;
    }
    arena = chip;
    return 1;
}

static void drop(uint32_t k)
{
    uint32_t p;
    for (p = e[k].first; p < (uint32_t)e[k].first + e[k].pages; ++p) {
        owner[p] = -1;
    }
    e[k].length = 0;
    e[k].stamp = 0;
}

const int8_t *sb_cache_block(const uint8_t *src, uint32_t linear, uint32_t length)
{
    uint32_t k, s, best = 0, cost = 0xFFFFFFFFu, need, check[2];
    int32_t slot = -1;
    if (!arena) {
        return 0;
    }
    ++uses;
    for (k = 0; k < ENTRIES; ++k) {
        if (e[k].length != length || e[k].linear != linear) {
            continue;
        }
        check_of(src, length, check);
        if (check[0] == e[k].check[0] && check[1] == e[k].check[1]) {
            e[k].stamp = uses;
            last = (int32_t)k;
            ++sb_cache_hits;
            return arena + e[k].first * SB_CACHE_PAGE;
        }
        /* Stale: the game put other bytes there. The last block keeps its
         * pages (Paula may have them latched) but loses its key. */
        ++sb_cache_stale;
        if ((int32_t)k == last) {
            e[k].length = 0;
        } else {
            drop(k);
        }
        break;
    }
    ++sb_cache_misses;
    /* The run of pages whose newest use is the oldest. The last block's use is
     * the newest of all, and SB_CACHE_MIN_BYTES leaves a run beside it, so it
     * stays. */
    need = (length + SB_CACHE_PAGE - 1) / SB_CACHE_PAGE;   /* an odd length's pad fits */
    for (s = 0; s + need <= pages && cost; ++s) {
        uint32_t newest = 0;
        for (k = s; k < s + need; ++k) {
            int16_t o = owner[k];
            if (o >= 0 && e[o].stamp > newest) {
                newest = e[o].stamp;
            }
        }
        if (newest < cost) {
            cost = newest;
            best = s;
        }
    }
    for (k = best; k < best + need; ++k) {
        if (owner[k] >= 0) {
            drop((uint32_t)owner[k]);
        }
    }
    /* a free entry exists, as every entry holds a page */
    for (k = 0; k < ENTRIES && slot < 0; ++k) {
        if (!e[k].stamp) {
            slot = (int32_t)k;
        }
    }
    e[slot].linear = linear;
    e[slot].length = length;
    e[slot].first = (uint16_t)best;
    e[slot].pages = (uint16_t)need;
    e[slot].stamp = uses;
    for (k = best; k < best + need; ++k) {
        owner[k] = (int16_t)slot;
    }
    sb_convert(arena + best * SB_CACHE_PAGE, src, length, e[slot].check);
    last = slot;
    return arena + best * SB_CACHE_PAGE;
}
