/* Diagnostic buffers dumped at m02i. No host calls while the intro runs. */
#include "observer.h"
#include "intro_shots.h"
#include "amiga_platform.h"
#include "runtime.h"

#define MAX_COPIES 8192
#define MAX_SHOWS 8192
#define MAX_SAMPLES 128
#define PIXELS 64000
#define PALETTE 768

struct stamp { uint32_t field, beam; };
struct copy { struct stamp begin, end; uint16_t io, site; };
struct shown { uint32_t serial, queued, field, copy; };
struct sample { uint32_t field, bytes, rate, replaced, hash_hi, hash_lo; };
struct conversion { struct stamp begin, end; uint32_t pixels, copy; };

volatile uint32_t intro_copy_count, intro_show_count, intro_sample_count, intro_shot_count;
volatile uint32_t intro_observer_error;
struct copy intro_copies[MAX_COPIES];
struct shown intro_shows[MAX_SHOWS];
struct sample intro_samples[MAX_SAMPLES];
uint8_t intro_screens[sizeof intro_shot_calls / sizeof *intro_shot_calls][PIXELS + PALETTE];
struct stamp intro_ready_stamps[MAX_COPIES];
struct conversion intro_conversions[MAX_SHOWS];
uint32_t intro_conversion_count;

#ifdef XWING_INTRO_SPRITE_CENSUS
#include "intro_sprite.h"
#define SPRITE_WINDOWS (sizeof intro_sprite_windows / sizeof *intro_sprite_windows)
uint32_t intro_sprite_window;
uint32_t intro_sprite_rows[SPRITE_WINDOWS][2][INTRO_SPRITE_WORDS];
static uint32_t sprite_discard[INTRO_SPRITE_WORDS];
uint32_t *intro_sprite_targets[] = {sprite_discard, sprite_discard, sprite_discard};
uint32_t *intro_sprite_scope = sprite_discard;

static void sprite_window(uint32_t copy)
{
    uint32_t i = intro_sprite_window;
    if (i == SPRITE_WINDOWS) return;
    if (copy == intro_sprite_windows[i][1]) {
        intro_sprite_targets[0] = sprite_discard;
        intro_sprite_targets[1] = sprite_discard;
        intro_sprite_window = ++i;
    }
    if (i < SPRITE_WINDOWS && copy == intro_sprite_windows[i][0]) {
        intro_sprite_targets[0] = intro_sprite_rows[i][0];
        intro_sprite_targets[1] = intro_sprite_rows[i][1];
    }
}
#endif

static struct stamp copy_begin;
static struct conversion conversion;
static uint32_t pending_site, queued_field, queued_copy, queued_serial;
static uint32_t last_ready;

static struct stamp stamp(void)
{
    struct stamp s;
    do {
        s.field = amiga_frames;
        s.beam = *(volatile const uint32_t *)0xdff004;
    } while (s.field != amiga_frames);
    return s;
}

#ifdef XWING_INTRO_CUTS
#include "intro_cuts.h"
#define CUT_COUNT (sizeof intro_cut_calls / sizeof *intro_cut_calls)
uint32_t intro_cut_index;

void __attribute__((noinline)) intro_cut_mark(void)
{
    __asm__ volatile("" : : : "memory");
}

#ifndef XWING_INTRO_CUT_PROFILE
#define MAX_CUT_EVENTS 90000
#define MAX_DAC_STEPS 256
struct cut_event { uint32_t copy; struct stamp when; uint32_t point; };
struct dac_step { struct stamp when; uint8_t dac[PALETTE]; };
struct cut_event intro_cuts[MAX_CUT_EVENTS];
struct dac_step intro_dac_steps[2][MAX_DAC_STEPS];
uint32_t intro_cut_count;
uint32_t intro_dac_count[2];
extern uint32_t amiga_colours[1 + PALETTE + 1];

static void dac_step(uint32_t shown)
{
    if (intro_cut_index != INTRO_WIDE_HANGAR ||
        intro_copy_count != intro_cut_calls[INTRO_WIDE_HANGAR]) return;
    uint32_t n = intro_dac_count[shown];
    if (n == MAX_DAC_STEPS) {
        intro_observer_error |= 32;
        return;
    }
    struct dac_step *step = &intro_dac_steps[shown][n];
    step->when = stamp();
    for (uint32_t k = 0; k < PALETTE; ++k) {
        step->dac[k] = shown ? amiga_colours[1 + k] >> 26 : rt_dac[k];
    }
    intro_dac_count[shown] = n + 1;
}

void intro_io_point(uint32_t point, uint32_t os_fields)
{
    uint32_t copy = intro_copy_count;
    if (intro_cut_index >= CUT_COUNT || copy != intro_cut_calls[intro_cut_index]) return;
    if (point >= INTRO_DETAIL_FIRST && point < INTRO_DETAIL_END &&
        intro_cut_index != INTRO_WIDE_HANGAR) return;
    if (intro_cut_count == MAX_CUT_EVENTS) {
        intro_observer_error |= 16;
        return;
    }
    struct stamp now = stamp();
    now.field += os_fields;
    intro_cuts[intro_cut_count++] = (struct cut_event){copy, now, point};
    if (point == INTRO_DAC_OUT) dac_step(0);
}

void intro_raw_begin(void) { intro_os_point(INTRO_RAW_FILE_IN); }
void intro_raw_end(void) { intro_os_point(INTRO_RAW_FILE_OUT); }
#else
void intro_io_point(uint32_t point, uint32_t os_fields) { (void)point; (void)os_fields; }
void intro_raw_begin(void) {}
void intro_raw_end(void) {}
#endif
#endif

/* The profile fixture stops at this seam in its own run only. */
void __attribute__((noinline)) intro_profile_mark(void)
{
    __asm__ volatile("" : : : "memory");
}

void intro_copy_point(uint32_t point)
{
#if defined(XWING_INTRO_CUTS) && !defined(XWING_INTRO_CUT_PROFILE)
    if (point >= 4) {
        intro_io_point(point - 4, 0);
        return;
    }
#endif
    struct stamp now = stamp();
    if (point < 2) {
        if (pending_site) intro_observer_error |= 1;
        copy_begin = now;
        pending_site = point + 1;
        return;
    }
    uint32_t n = intro_copy_count;
    if (n == MAX_COPIES || point - 1 != pending_site) {
        intro_observer_error |= 1;
        return;
    }
    intro_copies[n] = (struct copy){copy_begin, now, (uint16_t)amiga_io_frames, (uint16_t)(point - 2)};
    intro_copy_count = ++n;
    pending_site = 0;
#ifdef XWING_INTRO_SPRITE_CENSUS
    sprite_window(n);
#endif
#ifdef XWING_INTRO_CUTS
    if (intro_cut_index < CUT_COUNT) {
        uint32_t anchor = intro_cut_calls[intro_cut_index];
        if (n == anchor) intro_cut_mark();
        if (n == anchor + 1) ++intro_cut_index;
    }
#endif
    uint32_t shot = intro_shot_count;
    if (shot >= sizeof intro_shot_calls / sizeof *intro_shot_calls || n != intro_shot_calls[shot]) return;

    const uint8_t *window = rt_guest - 0xa0000;
    for (uint32_t i = 0; i < PIXELS; ++i) intro_screens[shot][i] = window[-(int32_t)i];
    for (uint32_t i = 0; i < PALETTE; ++i) intro_screens[shot][PIXELS + i] = rt_dac[i];
    intro_shot_count = shot + 1;
    intro_profile_mark();
}

void intro_display_queue(uint32_t serial)
{
    queued_serial = serial;
    queued_field = amiga_frames;
    queued_copy = intro_copy_count;
    uint32_t n = intro_conversion_count;
    if (n == MAX_SHOWS || serial != n + 1) {
        intro_observer_error |= 8;
        return;
    }
    conversion.copy = queued_copy;
    intro_conversions[n] = conversion;
    intro_conversion_count = n + 1;
}

void intro_ready(void)
{
    uint32_t n = intro_copy_count;
    if (!n || n == last_ready) return;
    intro_ready_stamps[n - 1] = stamp();
    last_ready = n;
}

void intro_convert_begin(void)
{
    conversion.begin = stamp();
}

void intro_convert_end(uint32_t pixels)
{
    conversion.end = stamp();
    conversion.pixels = pixels;
}

void intro_display_show(uint32_t serial)
{
    uint32_t n = intro_show_count;
    if (n == MAX_SHOWS || serial != queued_serial) {
        intro_observer_error |= 2;
        return;
    }
    intro_shows[n] = (struct shown){serial, queued_field, amiga_frames, queued_copy};
    intro_show_count = n + 1;
#if defined(XWING_INTRO_CUTS) && !defined(XWING_INTRO_CUT_PROFILE)
    dac_step(1);
#endif
}

void intro_sample(uint32_t field, uint32_t linear, uint32_t bytes, uint32_t rate, uint32_t replaced)
{
    uint32_t n = intro_sample_count;
    if (n == MAX_SAMPLES) {
        intro_observer_error |= 4;
        return;
    }
    /* The DSP has already accepted the block. Hash its original unsigned bytes,
     * like the DOS observer, before the guest can reuse the buffer. */
    const uint8_t *src = rt_guest - linear;
    uint64_t hash = UINT64_C(0xcbf29ce484222325);
    for (uint32_t i = 0; i < bytes; ++i) {
        hash ^= *src--;
        hash = (hash << 40) + hash * 435u;
    }
    intro_samples[n] = (struct sample){field, bytes, rate, replaced, (uint32_t)(hash >> 32), (uint32_t)hash};
    intro_sample_count = n + 1;
}
