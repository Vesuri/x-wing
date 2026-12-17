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
#define MAX_CUT_EVENTS 32768
struct cut_event { uint32_t copy; struct stamp when; uint32_t point; };
struct cut_event intro_cuts[MAX_CUT_EVENTS];
uint32_t intro_cut_count;

static void cut_point(uint32_t point)
{
    uint32_t copy = intro_copy_count;
    if (intro_cut_index >= CUT_COUNT || copy != intro_cut_calls[intro_cut_index]) return;
    if (intro_cut_count == MAX_CUT_EVENTS) {
        intro_observer_error |= 16;
        return;
    }
    intro_cuts[intro_cut_count++] = (struct cut_event){copy, stamp(), point - 4};
}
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
        cut_point(point);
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
