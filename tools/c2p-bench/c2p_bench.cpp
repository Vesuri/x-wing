// The C2P bench (tools/c2p_bench.py, docs/perf-method.md): the display's
// conversion alone on the shared a1200-030 preset, outside the game. It shows the
// game's display (two 8-plane 320x200 Chip bitmaps, FMODE 3, the fetch window at
// $38-$b0) and converts into the bitmap not shown, as the game does, so Chip
// writes meet the same bitplane DMA. The system's own interrupts stay on (the game
// runs its own instead); task switching is off.
//
// Workload (c2p_bench.dat in the current directory, big-endian 16-bit words,
// tools/c2p_bench.py record): a present, 1 then its rectangle count n and n times
// x0 y0 x1 y1, and a conversion, 2 then x y width rows; 0 ends it. Variants, each
// over the whole workload:
//   0  the runtime's copy at each present (bench_copy.c) and c2p1x1_8_c5_bm with
//      the chunky modulo (src/platform/amiga/c2p1x1_8_c5_bm.s at 0605741);
//   1  the copy and Kalms' c2p1x1_8_c5_030_2 through AmigaXDev's rectangle adapter;
//   2  c2p_vga_030 (src/platform/amiga/c2p_vga_030.s) from the window, no copy.
// The workload's passes interleave the variants (pass 1 of each, then pass 2), and
// a full-screen conversion (320x200 in one call, its copy for 0 and 1) is timed
// FULL times per variant. Time: timer.device's E-clock (ReadEClock; CIA-B's TOD counted
// fields here, not lines). The results are bench_results[] at bench_done, which the
// fixture prints.
#include <stdint.h>
#include <proto/exec.h>
#include <proto/graphics.h>
#include <proto/dos.h>
#include <proto/timer.h>
#include <devices/timer.h>
#include <exec/execbase.h>
#include <exec/memory.h>
#include <graphics/gfx.h>
#include <graphics/gfxbase.h>
#include <hardware/dmabits.h>
#include <hardware/intbits.h>
#include "AmigaHardware.h"
#include "Bitmap.h"
#include "CopperList.h"

extern struct ExecBase* SysBase;
extern struct GfxBase* GfxBase;          // GCCRuntime.cpp
struct DosLibrary* DOSBase;
struct Device* TimerBase;

#define W 320
#define H 200
#define PLANES 8
#define PLANE_BYTES (W / 8 * H)
#define SCREEN_BYTES (PLANE_BYTES * PLANES)
#define COPPER_LONGS 64
#define PASSES 5
#define FULL 20
#define VARIANTS 3
#define WORKLOAD_MAX (256 * 1024)

extern "C" {
struct bench_rect { uint16_t x0, y0, x1, y1; };
void bench_copy(const uint8_t* window, uint32_t* frame, const struct bench_rect* rects, int32_t n);
void amigaxdevKalmsC2PRect(const uint8_t* source, uint8_t* destination, uint32_t width, uint32_t rows);
void c2p_vga_030(const uint8_t* top, uint8_t* destination, uint32_t width, uint32_t rows);

// [variant][pass] E-clock ticks for the workload, then [variant] ticks for FULL full
// screens, then the workload's presents, conversions and pixels converted, then the
// E-clock's rate (Hz); bench_status 1 when complete, otherwise the failing step.
volatile uint32_t bench_results[VARIANTS * PASSES + VARIANTS + 4];
volatile uint32_t bench_status;
void __attribute__((noinline)) bench_done(void) { __asm volatile("" ::: "memory"); }
}

static uint32_t ticks(void)
{
    struct EClockVal e;
    ReadEClock(&e);
    return e.ev_lo;                 // differences wrap at 2^32, after 100 minutes
}

// c2p1x1_8_c5_bm: d0/d1 width and rows, d2/d3 x and y, d6 the chunky modulo, a0 the
// chunky pixels, a1 the BitMap; saves d2-d7/a2-a6 (XWing.cpp at 0605741).
static void c2p_bm(const void* chunky, int32_t w, int32_t h, int32_t x, int32_t y, int32_t modulo,
                   struct BitMap* bitmap)
{
    register int32_t d0 __asm("d0") = w;
    register int32_t d1 __asm("d1") = h;
    register int32_t d2 __asm("d2") = x;
    register int32_t d3 __asm("d3") = y;
    register int32_t d6 __asm("d6") = modulo;
    register const void* a0 __asm("a0") = chunky;
    register struct BitMap* a1 __asm("a1") = bitmap;
    __asm volatile("jsr c2p1x1_8_c5_bm" : "+r"(d0), "+r"(d1), "+r"(a0), "+r"(a1)
                   : "r"(d2), "r"(d3), "r"(d6) : "cc", "memory");
}

static uint8_t* screen[2];
static struct BitMap bm;
static uint8_t* window;          // the host address of pixel 0 (platform.h)
static uint32_t* frame;          // the guest-order copy, plus the kernels' lookahead
static uint16_t* workload;

static void convert(int variant, uint16_t x, uint16_t y, uint16_t w, uint16_t h)
{
    uint8_t* dest = screen[1] + y * (W / 8) + x / 8;
    const uint8_t* chunky = (const uint8_t*)frame + y * W + x;
    switch (variant) {
    case 0: c2p_bm(chunky, w, h, x, y, W - w, &bm); break;
    case 1: amigaxdevKalmsC2PRect(chunky, dest, w, h); break;
    default: c2p_vga_030(window - (y * W + x) + 1, dest, w, h); break;
    }
}

static void __attribute__((noinline)) pass(int variant)
{
    const uint16_t* p = workload;
    for (;;) {
        uint16_t kind = *p++;
        if (kind == 1) {
            uint16_t n = *p++;
            if (variant != 2) bench_copy(window, frame, (const struct bench_rect*)p, n);
            p += 4 * n;
        } else if (kind == 2) {
            convert(variant, p[0], p[1], p[2], p[3]);
            p += 4;
        } else {
            return;
        }
    }
}

static void __attribute__((noinline)) full(int variant)
{
    static const struct bench_rect all = {0, 0, W, H};
    if (variant != 2) bench_copy(window, frame, &all, 1);
    convert(variant, 0, 0, W, H);
}

static bool load(void)
{
    workload = (uint16_t*)AllocMem(WORKLOAD_MAX, MEMF_FAST | MEMF_CLEAR);
    if (!workload) return false;
    BPTR f = Open((CONST_STRPTR)"c2p_bench.dat", MODE_OLDFILE);
    if (!f) return false;
    LONG n = Read(f, workload, WORKLOAD_MAX - 2);
    Close(f);
    if (n <= 0 || n >= WORKLOAD_MAX - 2) return false;
    uint32_t presents = 0, calls = 0, pixels = 0;
    for (const uint16_t* p = workload; *p;) {
        if (*p == 1) { ++presents; p += 2 + 4 * p[1]; }
        else if (*p == 2) { ++calls; pixels += (uint32_t)p[3] * p[4]; p += 5; }
        else return false;
    }
    bench_results[VARIANTS * PASSES + VARIANTS] = presents;
    bench_results[VARIANTS * PASSES + VARIANTS + 1] = calls;
    bench_results[VARIANTS * PASSES + VARIANTS + 2] = pixels;
    return true;
}

int main(int, char**)
{
    bench_status = 2;
    GfxBase = (struct GfxBase*)OpenLibrary((CONST_STRPTR)"graphics.library", 39);
    DOSBase = (struct DosLibrary*)OpenLibrary((CONST_STRPTR)"dos.library", 37);
    if (!GfxBase || !DOSBase || !(GfxBase->ChipRevBits0 & GFXF_AA_LISA)) { bench_done(); return 20; }
    AmigaHardware::hasAGAChipSet = true;
    bench_status = 3;
    if (!load()) { bench_done(); return 20; }
    bench_status = 4;
    static struct timerequest timer;
    if (OpenDevice((CONST_STRPTR)TIMERNAME, UNIT_ECLOCK, (struct IORequest*)&timer, 0)) {
        bench_done();
        return 20;
    }
    TimerBase = timer.tr_node.io_Device;
    {
        struct EClockVal e;
        bench_results[VARIANTS * PASSES + VARIANTS + 3] = ReadEClock(&e);
    }
    bench_status = 5;
    uint8_t* source = (uint8_t*)AllocMem(0x10004, MEMF_FAST);
    frame = (uint32_t*)AllocMem(W * H + 32, MEMF_FAST | MEMF_CLEAR);
    uint32_t* copper = (uint32_t*)AllocMem(COPPER_LONGS * 4, MEMF_CHIP | MEMF_CLEAR);
    for (int b = 0; b < 2; ++b) screen[b] = (uint8_t*)AllocMem(SCREEN_BYTES, MEMF_CHIP | MEMF_CLEAR);
    if (!source || !frame || !copper || !screen[0] || !screen[1]) { bench_done(); return 20; }
    // The window: 64K of guest memory reversed, its first pixel at the top; pixel
    // values do not change the routines' timing.
    uint32_t seed = 1;
    for (uint32_t k = 0; k < 0x10004; ++k) { seed = seed * 1103515245u + 12345u; source[k] = seed >> 24; }
    window = source + 0xffff;
    InitBitMap(&bm, PLANES, W, H);
    for (int k = 0; k < PLANES; ++k) bm.Planes[k] = screen[1] + k * PLANE_BYTES;

    Bitmap shown(screen[0], W, H, PLANES, false);
    CopperList list(copper, COPPER_LONGS);
    uint32_t at = list.setPlayfield(1, W, H, PLANES, false, false, false, false, false, true,
                                    ((GfxBase->DisplayFlags & NTSC) ? 0x2c : 0x38) + H / 2);
    copper[at++] = copperMove(ddfstrt, 0x38);
    copper[at++] = copperMove(ddfstop, 0xb0);
    list.showBitmap(at, shown);
    at += PLANES * 2;
    copper[at] = 0xfffffffe;

    struct View* oldView = GfxBase->ActiView;
    LoadView(0);
    WaitTOF();
    WaitTOF();
    AmigaHardware::setCopperList(list, true);
    AmigaHardware::setDMAChannels(DMAF_MASTER | DMAF_COPPER | DMAF_RASTER, true);
    WaitTOF();
    Forbid();
    for (int r = 0; r < PASSES; ++r) {
        for (int v = 0; v < VARIANTS; ++v) {
            uint32_t t = ticks();
            pass(v);
            bench_results[v * PASSES + r] = ticks() - t;
        }
    }
    for (int v = 0; v < VARIANTS; ++v) {
        uint32_t t = ticks();
        for (int k = 0; k < FULL; ++k) full(v);
        bench_results[VARIANTS * PASSES + v] = ticks() - t;
    }
    Permit();
    bench_status = 1;
    bench_done();
    CloseDevice((struct IORequest*)&timer);
    AmigaHardware::setCopperList(CopperList((uint32_t*)GfxBase->copinit), true);
    LoadView(oldView);
    WaitTOF();
    WaitTOF();
    return 0;
}
