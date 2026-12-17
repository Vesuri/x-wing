/* INT 10h video BIOS and the VGA DAC ports as the reference machine answers
 * them: chained mode 13h at A000:0000 (guest RAM) and the DAC
 * (docs/external-surface.md). Copied from Secret Weapons of the Luftwaffe's
 * (manifest/references.tsv) and adapted. Display (D9): every store of
 * FRONTEND and FLIGHT to A000h through ES, and through DS in listed code
 * (annotations/vram-ds.csv), marks changed rows (rt_vram_mark; X-Wing has no
 * graphics driver to bracket them); DS at the frame elsewhere, and SS at the
 * frame anywhere (owner decision 2026-11-25), marks the whole frame
 * (rt_vram_ds_on). The game's mouse poll (INT 33h AX=3) is
 * the frame boundary: the changed rows are presented there if a vertical
 * blank is due, else at the next poll after one. While the game does not
 * poll (none within a second of IRQ0 ticks, or none yet), a blank presents
 * the rows as they are. DAC changes, by INT 10h block sets or by ports
 * 3C8h/3C9h, reach the platform at the next present or blank. The vertical
 * blank's work runs at a poll point or in the platform's field task (an
 * interrupt, Secret Weapons of the Luftwaffe's docs/irq-plan.md I5); `busy` keeps it off the main thread's
 * display path. */
#include "runtime.h"
#include "platform.h"
#ifdef XWING_INTRO_TIMING
#include "observer.h"
#endif

uint8_t rt_dac[768];            /* 6-bit R, G, B per entry */

/* IBM VGA BIOS default 256-colour palette, entries 0-247; mode 13h set leaves
 * 248-255 as they were (zero from power-on). Checked against the reference
 * DAC after the mode set. */
static const uint8_t default_palette[248 * 3] = {
    0x00,0x00,0x00,0x00,0x00,0x2a,0x00,0x2a,0x00,0x00,0x2a,0x2a,0x2a,0x00,0x00,0x2a,0x00,0x2a,0x2a,0x15,0x00,0x2a,0x2a,0x2a,
    0x15,0x15,0x15,0x15,0x15,0x3f,0x15,0x3f,0x15,0x15,0x3f,0x3f,0x3f,0x15,0x15,0x3f,0x15,0x3f,0x3f,0x3f,0x15,0x3f,0x3f,0x3f,
    0x00,0x00,0x00,0x05,0x05,0x05,0x08,0x08,0x08,0x0b,0x0b,0x0b,0x0e,0x0e,0x0e,0x11,0x11,0x11,0x14,0x14,0x14,0x18,0x18,0x18,
    0x1c,0x1c,0x1c,0x20,0x20,0x20,0x24,0x24,0x24,0x28,0x28,0x28,0x2d,0x2d,0x2d,0x32,0x32,0x32,0x38,0x38,0x38,0x3f,0x3f,0x3f,
    0x00,0x00,0x3f,0x10,0x00,0x3f,0x1f,0x00,0x3f,0x2f,0x00,0x3f,0x3f,0x00,0x3f,0x3f,0x00,0x2f,0x3f,0x00,0x1f,0x3f,0x00,0x10,
    0x3f,0x00,0x00,0x3f,0x10,0x00,0x3f,0x1f,0x00,0x3f,0x2f,0x00,0x3f,0x3f,0x00,0x2f,0x3f,0x00,0x1f,0x3f,0x00,0x10,0x3f,0x00,
    0x00,0x3f,0x00,0x00,0x3f,0x10,0x00,0x3f,0x1f,0x00,0x3f,0x2f,0x00,0x3f,0x3f,0x00,0x2f,0x3f,0x00,0x1f,0x3f,0x00,0x10,0x3f,
    0x1f,0x1f,0x3f,0x27,0x1f,0x3f,0x2f,0x1f,0x3f,0x37,0x1f,0x3f,0x3f,0x1f,0x3f,0x3f,0x1f,0x37,0x3f,0x1f,0x2f,0x3f,0x1f,0x27,
    0x3f,0x1f,0x1f,0x3f,0x27,0x1f,0x3f,0x2f,0x1f,0x3f,0x37,0x1f,0x3f,0x3f,0x1f,0x37,0x3f,0x1f,0x2f,0x3f,0x1f,0x27,0x3f,0x1f,
    0x1f,0x3f,0x1f,0x1f,0x3f,0x27,0x1f,0x3f,0x2f,0x1f,0x3f,0x37,0x1f,0x3f,0x3f,0x1f,0x37,0x3f,0x1f,0x2f,0x3f,0x1f,0x27,0x3f,
    0x2d,0x2d,0x3f,0x31,0x2d,0x3f,0x36,0x2d,0x3f,0x3a,0x2d,0x3f,0x3f,0x2d,0x3f,0x3f,0x2d,0x3a,0x3f,0x2d,0x36,0x3f,0x2d,0x31,
    0x3f,0x2d,0x2d,0x3f,0x31,0x2d,0x3f,0x36,0x2d,0x3f,0x3a,0x2d,0x3f,0x3f,0x2d,0x3a,0x3f,0x2d,0x36,0x3f,0x2d,0x31,0x3f,0x2d,
    0x2d,0x3f,0x2d,0x2d,0x3f,0x31,0x2d,0x3f,0x36,0x2d,0x3f,0x3a,0x2d,0x3f,0x3f,0x2d,0x3a,0x3f,0x2d,0x36,0x3f,0x2d,0x31,0x3f,
    0x00,0x00,0x1c,0x07,0x00,0x1c,0x0e,0x00,0x1c,0x15,0x00,0x1c,0x1c,0x00,0x1c,0x1c,0x00,0x15,0x1c,0x00,0x0e,0x1c,0x00,0x07,
    0x1c,0x00,0x00,0x1c,0x07,0x00,0x1c,0x0e,0x00,0x1c,0x15,0x00,0x1c,0x1c,0x00,0x15,0x1c,0x00,0x0e,0x1c,0x00,0x07,0x1c,0x00,
    0x00,0x1c,0x00,0x00,0x1c,0x07,0x00,0x1c,0x0e,0x00,0x1c,0x15,0x00,0x1c,0x1c,0x00,0x15,0x1c,0x00,0x0e,0x1c,0x00,0x07,0x1c,
    0x0e,0x0e,0x1c,0x11,0x0e,0x1c,0x15,0x0e,0x1c,0x18,0x0e,0x1c,0x1c,0x0e,0x1c,0x1c,0x0e,0x18,0x1c,0x0e,0x15,0x1c,0x0e,0x11,
    0x1c,0x0e,0x0e,0x1c,0x11,0x0e,0x1c,0x15,0x0e,0x1c,0x18,0x0e,0x1c,0x1c,0x0e,0x18,0x1c,0x0e,0x15,0x1c,0x0e,0x11,0x1c,0x0e,
    0x0e,0x1c,0x0e,0x0e,0x1c,0x11,0x0e,0x1c,0x15,0x0e,0x1c,0x18,0x0e,0x1c,0x1c,0x0e,0x18,0x1c,0x0e,0x15,0x1c,0x0e,0x11,0x1c,
    0x14,0x14,0x1c,0x16,0x14,0x1c,0x18,0x14,0x1c,0x1a,0x14,0x1c,0x1c,0x14,0x1c,0x1c,0x14,0x1a,0x1c,0x14,0x18,0x1c,0x14,0x16,
    0x1c,0x14,0x14,0x1c,0x16,0x14,0x1c,0x18,0x14,0x1c,0x1a,0x14,0x1c,0x1c,0x14,0x1a,0x1c,0x14,0x18,0x1c,0x14,0x16,0x1c,0x14,
    0x14,0x1c,0x14,0x14,0x1c,0x16,0x14,0x1c,0x18,0x14,0x1c,0x1a,0x14,0x1c,0x1c,0x14,0x1a,0x1c,0x14,0x18,0x1c,0x14,0x16,0x1c,
    0x00,0x00,0x10,0x04,0x00,0x10,0x08,0x00,0x10,0x0c,0x00,0x10,0x10,0x00,0x10,0x10,0x00,0x0c,0x10,0x00,0x08,0x10,0x00,0x04,
    0x10,0x00,0x00,0x10,0x04,0x00,0x10,0x08,0x00,0x10,0x0c,0x00,0x10,0x10,0x00,0x0c,0x10,0x00,0x08,0x10,0x00,0x04,0x10,0x00,
    0x00,0x10,0x00,0x00,0x10,0x04,0x00,0x10,0x08,0x00,0x10,0x0c,0x00,0x10,0x10,0x00,0x0c,0x10,0x00,0x08,0x10,0x00,0x04,0x10,
    0x08,0x08,0x10,0x0a,0x08,0x10,0x0c,0x08,0x10,0x0e,0x08,0x10,0x10,0x08,0x10,0x10,0x08,0x0e,0x10,0x08,0x0c,0x10,0x08,0x0a,
    0x10,0x08,0x08,0x10,0x0a,0x08,0x10,0x0c,0x08,0x10,0x0e,0x08,0x10,0x10,0x08,0x0e,0x10,0x08,0x0c,0x10,0x08,0x0a,0x10,0x08,
    0x08,0x10,0x08,0x08,0x10,0x0a,0x08,0x10,0x0c,0x08,0x10,0x0e,0x08,0x10,0x10,0x08,0x0e,0x10,0x08,0x0c,0x10,0x08,0x0a,0x10,
    0x0b,0x0b,0x10,0x0c,0x0b,0x10,0x0d,0x0b,0x10,0x0f,0x0b,0x10,0x10,0x0b,0x10,0x10,0x0b,0x0f,0x10,0x0b,0x0d,0x10,0x0b,0x0c,
    0x10,0x0b,0x0b,0x10,0x0c,0x0b,0x10,0x0d,0x0b,0x10,0x0f,0x0b,0x10,0x10,0x0b,0x0f,0x10,0x0b,0x0d,0x10,0x0b,0x0c,0x10,0x0b,
    0x0b,0x10,0x0b,0x0b,0x10,0x0c,0x0b,0x10,0x0d,0x0b,0x10,0x0f,0x0b,0x10,0x10,0x0b,0x0f,0x10,0x0b,0x0d,0x10,0x0b,0x0c,0x10,
};

/* BIOS data area */
#define BDA_MODE      0x449
#define BDA_COLUMNS   0x44a
#define BDA_PAGE_SIZE 0x44c
#define BDA_PAGE_OFF  0x44e
#define BDA_CURSOR    0x450
#define BDA_PAGE      0x462
#define BDA_ROWS      0x484
#define BDA_CHAR_H    0x485

static void bda_mode(uint8_t mode, uint16_t columns, uint16_t page_size, uint16_t char_h)
{
    wr8(BDA_MODE, mode);
    wr16(BDA_COLUMNS, columns);
    wr16(BDA_PAGE_SIZE, page_size);
    wr16(BDA_PAGE_OFF, 0);
    for (uint32_t a = BDA_CURSOR; a < BDA_CURSOR + 16; ++a) {
        wr8(a, 0);
    }
    wr8(BDA_PAGE, 0);
    wr8(BDA_ROWS, 24);
    wr16(BDA_CHAR_H, char_h);
}

static void set_mode(void)
{
    if (AL(rt_r.ax) != 0x13) {
        rt_unsupported("video mode", 0x10, 0, 0);
    }
    bda_mode(0x13, 40, 0x2000, 8);
    for (uint32_t a = 0xa0000; a < 0xb0000; ++a) {
        wr8(a, 0);
    }
    for (int k = 0; k < 248 * 3; ++k) {
        rt_dac[k] = default_palette[k];
    }
}

/* Changed columns [lo, hi) per row (hi 0: none) over rows [top, bottom);
 * written by rt_vram_mark (rt_entry.s) */
struct vram_row { uint16_t lo, hi; };
struct vram_row rt_vram_rows[200];
uint16_t rt_vram_top = 200, rt_vram_bottom = 0;
/* Video stores through DS (owner decision 2026-11-23): DS was loaded at the
 * frame outside listed code, or listed code was left with DS there
 * (rt_vram_ds, rt_entry.s; annotations/vram-ds.csv), so stores through DS go
 * unmarked: the whole frame is changed at each present until one finds DS off
 * the frame. Counted. */
volatile uint8_t rt_vram_ds_on;
uint32_t rt_vram_ds_falls;
/* tests/host_run.py's plant (translator/lower.py VRAM_PLANT): ES is unmarked
 * as DS, so a present keeps the flag while either is at the frame. */
uint8_t rt_vram_plant_es;

static int at_frame(uint16_t seg)
{
    return seg >= 0x9001 && seg <= 0xaf9f;     /* lower.py vram_segment */
}
uint16_t rt_vdrv_depth;          /* graphics driver calls (none in X-Wing; the contract's) */
static uint8_t polled;           /* the game polls the mouse: frames end there */
static uint8_t dac_changed;      /* the DAC changed since the platform last saw it */
static uint8_t ready;            /* rows unchanged since the poll's frame */
/* A DAC write while no rows are pending goes with the rows shown, as the VGA shows it at
 * once: a fade's last steps before the next picture's rows. dac_free: the DAC changed so
 * and is not shown yet; dac_held: rows became pending and the DAC changed again, the free
 * DAC kept in dac_kept. A frame the refresh holds back still shows that DAC. Display
 * state only, not in the snapshot. */
static uint8_t dac_free, dac_held;
static uint8_t dac_kept[768];
static uint32_t poll_irq0;       /* IRQ0 deliveries at the last poll */
volatile uint8_t rt_present_due;
volatile uint32_t rt_fields;
static volatile uint8_t busy;    /* the main thread presents or sets the video mode or DAC */
static struct plat_rect rects[200];

/* The display path's memory accesses stay inside busy (a compiler barrier on
 * each side). */
static inline void set_busy(uint8_t on)
{
    __asm__ volatile("" ::: "memory");
    busy = on;
    __asm__ volatile("" ::: "memory");
}

void rt_vram_stray(void)
{
    rt_stop("video memory store outside a graphics driver call", 0, 0);
}

/* rt_vdrv_return (rt_entry.s): no graphics driver thunk in X-Wing. */
void rt_video_publish(void)
{
    rt_stop("graphics driver return", 0, 0);
}

static void palette(int with_frame)
{
    dac_free = dac_held = 0;
    if (dac_changed) {
        dac_changed = 0;
        if (with_frame) plat_palette_next(rt_dac);
        else plat_palette(rt_dac);
    }
}

/* Before a DAC entry changes (dac_free above). */
static void dac_write(void)
{
    if (!rt_vram_bottom) {
        dac_free = 1;
        dac_held = 0;
    } else if (dac_free) {
        for (int k = 0; k < 768; ++k) {
            dac_kept[k] = rt_dac[k];
        }
        dac_free = 0;
        dac_held = 1;
    }
}

/* VGA DAC write ports: 3C8h the write index (component 0), 3C9h the next
 * component, the index advancing after blue. */
static uint8_t dac_index, dac_component;
void rt_dac_out(uint16_t port, uint8_t v)
{
    if (port == 0x3c8) {
        dac_index = v;
        dac_component = 0;
        return;
    }
    dac_write();
    rt_dac[dac_index * 3 + dac_component] = v & 0x3f;
    dac_changed = 1;
    if (++dac_component == 3) {
        dac_component = 0;
        ++dac_index;
    }
}

/* The caller guards the guest span and DAC index. The last RGB trip stays
 * in the translated uploader, which also establishes its exit registers. */
void rt_dac_upload(uint32_t first, uint32_t offset, uint32_t bytes)
{
    const uint8_t *src = rt_guest - lin(G_DS, (uint16_t)offset);
    uint8_t *dst = rt_dac + first * 3;
    bytes -= 3;
    dac_write();
    for (uint32_t n = bytes; n; --n) {
        *dst++ = *src-- & 0x3f;
    }
    dac_index = first + bytes / 3;
    dac_component = 0;
    dac_changed = 1;
}

static void vram_all(void)
{
    for (int r = 0; r < 200; ++r) {
        rt_vram_rows[r].lo = 0;
        rt_vram_rows[r].hi = 320;
    }
    rt_vram_top = 0;
    rt_vram_bottom = 200;
}

/* The changed rows as rectangles of whole 32-pixel groups (the c2p's
 * unit), rows with equal columns merged; the marks are cleared. */
static void present(void)
{
    int32_t n = 0;
    if (rt_vram_ds_on) {
        vram_all();
    }
    for (int r = rt_vram_top; r < rt_vram_bottom; ++r) {
        RT_FIELD_POINT();
        struct vram_row *row = &rt_vram_rows[r];
        if (!row->hi) {
            continue;
        }
        uint16_t x0 = row->lo & ~31, x1 = (row->hi + 31) & ~31;
        row->hi = 0;
        if (n && rects[n - 1].y1 == r && rects[n - 1].x0 == x0 && rects[n - 1].x1 == x1) {
            rects[n - 1].y1 = (uint16_t)(r + 1);
        } else {
            rects[n++] = (struct plat_rect){x0, (uint16_t)r, x1, (uint16_t)(r + 1)};
        }
    }
    rt_vram_top = 200;
    rt_vram_bottom = 0;
    if (rt_vram_ds_on) {
        /* The music ISR temporarily uses its own DS and stack. Keep an
         * existing fallback until the interrupted renderer resumes. */
        if (rt_irq0_running || at_frame(G_DS) || at_frame(G_SS) || (rt_vram_plant_es && at_frame(G_ES))) {
            vram_all();
        } else {
            rt_vram_ds_on = 0;
        }
    }
    ready = 0;
    rt_present_due = 0;
    int with_frame = n && rd8(BDA_MODE) == 0x13;
    palette(with_frame);
    if (with_frame) {
        /* The window as it is: guest memory is reversed (runtime.h), pixel o
         * at the window's first pixel's host address minus o. */
        plat_present(rt_span(0xa0000, 320u * 200u) + 320u * 200u - 1u, rects, n);
    }
}

/* Frames end at the game's mouse poll: polled within the last second of
 * IRQ0 deliveries at the programmed rate. */
static int framed(void)
{
    return polled && rt_irq0_runs + rt_irq0_bios - poll_irq0 < 1193182u / rt_pit_divisor;
}

/* After a vertical blank, at a poll point (rt_present_due 1) or in the field
 * task: the platform's own work once, then, off the main thread's display
 * path, the changed rows if the last poll's frame is ready or the game does
 * not poll, else the DAC alone; otherwise it stays due (2). */
void rt_video_refresh(void)
{
    plat_service();
    rt_present_due = 2;
    if (busy) {
        return;
    }
    if (rt_vram_bottom && (ready || !framed())) {
        present();
    } else if (!rt_vram_bottom || !framed()) {
        palette(0);
#ifndef XWING_PLANT_FADE      /* the fades' plant (make t-sab-amiga-fade) */
    } else if (dac_held) {
        dac_held = 0;               /* the frame held back: the DAC set before its rows */
        plat_palette(dac_kept);
    } else if (dac_free) {
        palette(0);                 /* no DAC write since its rows became pending */
#endif
    }
}

/* INT 33h AX=3: the frame the game drew since its last poll is finished. */
void rt_video_frame(void)
{
    polled = 1;
    poll_irq0 = rt_irq0_runs + rt_irq0_bios;
    set_busy(1);
    if (rt_vram_bottom) {
#ifdef XWING_INTRO_TIMING
        intro_ready();
#endif
        if (rt_present_due) {
            present();
        } else {
            ready = 1;
        }
    } else if (rt_present_due) {
        palette(0);
    }
    set_busy(0);
}

/* Before a platform's field task stops for a while (the Amiga's I/O windows,
 * where Exec owns the vertical blank): what the VGA would show at once, the DAC
 * and the changed rows, frame or not; a fade's last DAC writes before a load
 * would otherwise stay unseen through it. Not inside the display path. */
void rt_video_flush(void)
{
    if (busy) {
        return;
    }
    set_busy(1);
    if (rt_vram_bottom) {
        present();
    } else {
        palette(0);
    }
    set_busy(0);
}

static void dac_block(int set)
{
    uint32_t first = rt_r.bx, n = rt_r.cx, a = lin(G_ES, rt_r.dx);
    if (first + n > 256) {
        rt_unsupported("DAC block past entry 255", 0x10, 0, 0);
    }
    if (set && n) {
        dac_write();
    }
    for (uint32_t k = first * 3; k < (first + n) * 3; ++k, ++a) {
        if (set) {
            rt_dac[k] = rd8(a) & 0x3f;
            dac_changed = 1;
        } else {
            wr8(a, rt_dac[k]);
        }
    }
}

void rt_int10(void)
{
    set_busy(1);
    switch (AH(rt_r.ax)) {
    case 0x00:
        if (AL(rt_r.ax) == 0x03) {
            /* The exit (XWING.EXE+11F1) restores mode 3: the BIOS fields as
             * DOSBox-X sets them; text memory and the display are not
             * modelled, nothing reads them after. */
            bda_mode(0x03, 80, 0x1000, 16);
            break;
        }
        set_mode();
        vram_all();
        dac_changed = 1;
        break;
    case 0x0f:  /* current mode, columns, page */
        rt_r.ax = (uint16_t)(rd8(BDA_COLUMNS) << 8 | rd8(BDA_MODE));
        SET_AH(rt_r.bx, rd8(BDA_PAGE));
        break;
    case 0x10:
        if (AL(rt_r.ax) == 0x12) {
            dac_block(1);
        } else if (AL(rt_r.ax) == 0x17) {
            dac_block(0);
        } else {
            rt_unsupported("video BIOS palette function", 0x10, 0, 0);
        }
        break;
    default:
        rt_unsupported("video BIOS function", 0x10, 0, 0);
    }
    set_busy(0);
}

#ifdef XWING_RESUME
int rt_video_fields(rt_field_fn *f, void *ctx, int saving)
{
    if (saving && busy) {
        return RT_UNSAVED_HANDLER;
    }
    f(ctx, "video.dac", rt_dac, sizeof rt_dac);
    f(ctx, "video.dac_index", &dac_index, sizeof dac_index);
    f(ctx, "video.dac_component", &dac_component, sizeof dac_component);
    f(ctx, "video.dac_changed", &dac_changed, sizeof dac_changed);
    f(ctx, "video.vram_rows", rt_vram_rows, sizeof rt_vram_rows);
    f(ctx, "video.vram_top", &rt_vram_top, sizeof rt_vram_top);
    f(ctx, "video.vram_bottom", &rt_vram_bottom, sizeof rt_vram_bottom);
    f(ctx, "video.vram_ds_on", (void *)&rt_vram_ds_on, sizeof rt_vram_ds_on);
    f(ctx, "video.vram_ds_falls", &rt_vram_ds_falls, sizeof rt_vram_ds_falls);
    f(ctx, "video.vdrv_depth", &rt_vdrv_depth, sizeof rt_vdrv_depth);
    f(ctx, "video.polled", &polled, sizeof polled);
    f(ctx, "video.ready", &ready, sizeof ready);
    f(ctx, "video.poll_irq0", &poll_irq0, sizeof poll_irq0);
    f(ctx, "video.present_due", &rt_present_due, sizeof rt_present_due);
    f(ctx, "video.fields", &rt_fields, sizeof rt_fields);
    return 0;
}
#endif
