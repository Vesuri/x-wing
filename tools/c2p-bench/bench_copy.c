/* The C2P bench's baseline copy (tools/c2p_bench.py): the runtime's present()
 * before the C2P read the VGA window itself (src/runtime/video.c at 0605741),
 * the changed rectangles of the reversed window copied into a guest-order
 * chunky frame, each long byte-swapped. window is the host address of the
 * frame's first pixel (platform.h, plat_present). */
#include <stdint.h>

struct bench_rect { uint16_t x0, y0, x1, y1; };

void bench_copy(const uint8_t *window, uint32_t *frame, const struct bench_rect *rects, int32_t n)
{
    for (int32_t k = 0; k < n; ++k) {
        uint32_t w = (uint32_t)(rects[k].x1 - rects[k].x0) / 4;
        for (uint16_t y = rects[k].y0; y < rects[k].y1; ++y) {
            uint32_t o = y * 320u + rects[k].x0;
            const uint32_t *s = (const uint32_t *)(window - o - w * 4 + 1);
            uint32_t *d = frame + o / 4 + w;
            for (uint32_t c = w; c; --c) {
                *--d = __builtin_bswap32(*s++);
            }
        }
    }
}
